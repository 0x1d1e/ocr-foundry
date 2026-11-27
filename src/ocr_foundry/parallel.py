"""Parallel data generation workers.

Each worker process renders text lines from a corpus
and applies exactly one augmentation method per rendered image (isolated augmentation model).
"""

from __future__ import annotations

import ast
import contextlib
import hashlib
import json
import logging
import os
import random
import sys
from pathlib import Path
from typing import Any

import cv2
import numpy as np

from .augmentation import write_output_image
from .config import AugMethodConfig, GenerationConfig
from .fonts import FontManager
from .provenance import build_sample_records
from .rendering import ImageRenderer
from .text_support import detect_script

_LOGGER = logging.getLogger("ocr_foundry.parallel")
_AUTO_PARALLEL_MIN_SAMPLES = 2_048
_DEFAULT_RENDER_CHUNK_SIZE = 64
_MAX_RENDER_CHUNK_SIZE = 256


def derive_sample_seed(
    master_seed: int,
    sample_index: int,
    sample_id: str | int,
) -> int:
    """Deterministically derive a 64-bit integer seed for a single sample.

    Stable hashing (SHA-256) over (master_seed, sample_index, sample_id) ensures
    the derived seed is independent of worker allocation, chunking, and scheduling.
    """
    key = f"ocr-foundry-sample-seed/{master_seed}/{sample_index}/{sample_id}".encode()
    digest = hashlib.sha256(key).digest()
    return int.from_bytes(digest[:8], byteorder="big", signed=False)


def seed_sample_generators(
    master_seed: int | None,
    sample_index: int,
    sample_id: str | int,
) -> int | None:
    """Seed Python and NumPy random generators for a single sample if master_seed is set.

    Returns the derived seed when active, or None when master_seed is None.
    """
    if master_seed is None:
        return None
    sample_seed = derive_sample_seed(master_seed, sample_index, sample_id)
    random.seed(sample_seed)
    np.random.seed(sample_seed % (2**32))
    return sample_seed

def resolve_worker_count(workers: int, sample_count: int) -> int:
    """Determine how many worker processes to use.

    Returns 1 when auto-resolve decides parallelism isn't worthwhile.
    """
    requested = max(0, int(workers))
    cpu_count = os.cpu_count() or 1

    if sample_count <= 0 or cpu_count <= 1:
        return 1
    if requested == 1:
        return 1
    if requested > 1:
        return min(requested, cpu_count)
    if sample_count < _AUTO_PARALLEL_MIN_SAMPLES:
        return 1
    return max(1, cpu_count // 2)


def resolve_chunk_size(sample_count: int, workers: int) -> int:
    """Pick a batch size that balances load across workers."""
    if sample_count <= 0:
        return _DEFAULT_RENDER_CHUNK_SIZE
    if workers <= 1:
        return _DEFAULT_RENDER_CHUNK_SIZE

    target = sample_count // max(1, workers * 32)
    return max(16, min(_MAX_RENDER_CHUNK_SIZE, max(_DEFAULT_RENDER_CHUNK_SIZE, target)))


def resolve_mp_context() -> tuple[Any, str]:
    """Pick a multiprocessing context that stays safe after other threads exist.

    ``ProcessPoolExecutor`` starts workers from its own thread. ``fork`` from
    that thread can deadlock once the parent holds locks from Pillow, OpenCV,
    or coverage. Linux therefore uses ``forkserver``: a fresh single-threaded
    server forks the workers, without re-importing the pipeline for each one.
    macOS / Windows use ``spawn``. Override with ``OCR_FOUNDRY_MP_START_METHOD``
    (``forkserver``, ``fork``, or ``spawn``).
    """
    import multiprocessing as mp

    requested = os.environ.get("OCR_FOUNDRY_MP_START_METHOD", "").strip().lower()
    available = set(mp.get_all_start_methods())

    if requested:
        if requested in available:
            return mp.get_context(requested), requested
        return mp.get_context("spawn"), "spawn"

    if sys.platform == "linux" and "forkserver" in available:
        return mp.get_context("forkserver"), "forkserver"

    return mp.get_context("spawn"), "spawn"


def _is_dunder_main_comparison(test: ast.expr) -> bool:
    """True when *test* is exactly ``__name__ == "__main__"`` (either order)."""
    if not isinstance(test, ast.Compare) or len(test.ops) != 1 or len(test.comparators) != 1:
        return False
    if not isinstance(test.ops[0], ast.Eq):
        return False
    left, right = test.left, test.comparators[0]
    pair = (
        (
            isinstance(left, ast.Name)
            and left.id == "__name__"
            and isinstance(right, ast.Constant)
            and right.value == "__main__"
        ),
        (
            isinstance(right, ast.Name)
            and right.id == "__name__"
            and isinstance(left, ast.Constant)
            and left.value == "__main__"
        ),
    )
    return any(pair)


def _has_executable_main_guard(source: str) -> bool:
    """True only for a module-level guard that runs on import.

    A textual match is not enough. The ``if`` must be a direct module
    statement, so a quoted copy, a function body, or a dead ``if False:``
    branch cannot hide the re-import.
    """
    try:
        tree = ast.parse(source)
    except SyntaxError:
        return False
    return any(
        isinstance(node, ast.If) and _is_dunder_main_comparison(node.test) for node in tree.body
    )


def ensure_worker_main_guard(start_method: str, main_module: Any | None = None) -> None:
    """Refuse forkserver/spawn when importing ``__main__`` would start another pool.

    An unguarded script re-executes on worker startup. The child then raises
    ``RuntimeError`` during bootstrap, and the parent only sees
    ``BrokenProcessPool``. ``fork`` does not re-import ``__main__`` and stays
    available through ``OCR_FOUNDRY_MP_START_METHOD``. ``python -c`` and
    interactive sessions have no script file to re-import. The guard is parsed
    from the AST: it must be an executable module-level comparison, not text
    inside a string or a branch that does not run.
    """
    if start_method == "fork":
        return
    if main_module is None:
        main_module = sys.modules.get("__main__")
    if main_module is None:
        return
    main_file = getattr(main_module, "__file__", None)
    if not main_file:
        return
    try:
        source = Path(main_file).read_text(encoding="utf-8")
    except (OSError, UnicodeError):
        return
    if _has_executable_main_guard(source):
        return
    raise RuntimeError(
        f"Refusing to start {start_method} workers because {main_file} has no "
        '`if __name__ == "__main__":` guard. Wrap generation in that guard so '
        "workers can import the script without starting another pool. Without "
        "it, the child dies during bootstrap and the parent only reports "
        "BrokenProcessPool. Set OCR_FOUNDRY_MP_START_METHOD=fork to keep the "
        "previous start method when the parent is still single-threaded."
    )


# Per-process worker state
_WORKER_STATE: dict[str, Any] = {}


def _init_render_worker(config_dict: dict[str, Any]) -> None:
    """Initialise a worker process with its own renderer and config."""
    global _WORKER_STATE

    # Limit OpenCV threads in worker processes
    with contextlib.suppress(Exception):
        cv2.setNumThreads(1)
    with contextlib.suppress(Exception):
        cv2.ocl.setUseOpenCL(False)

    # Derive a per-worker seed from os.urandom
    seed = int.from_bytes(os.urandom(8), "little") ^ (os.getpid() << 16)
    random.seed(seed)
    np.random.seed(seed % (2**32))

    # Reconstruct GenerationConfig from serialised dict
    gen_cfg = GenerationConfig.from_dict(config_dict)

    font_manager = FontManager(
        language=gen_cfg.language,
        fonts_dir=gen_cfg.fonts_dir,
        verbose=False,
        multilingual=gen_cfg.multilingual,
        font_pool=gen_cfg.font_pool,
    )
    renderer = ImageRenderer(font_manager, gen_cfg)

    _WORKER_STATE = {
        "renderer": renderer,
        "split_name": config_dict["split_name"],
        "output_images_dir": config_dict["output_images_dir"],
        "font_mode": config_dict["font_mode"],
        "retry_limit": config_dict["retry_limit"],
        "image_dir": config_dict.get("image_dir"),
        "output_format": config_dict.get("output_format", "jpg"),
        "jpeg_quality": config_dict.get("jpeg_quality", 90),
        "storage": config_dict.get("storage", "raw"),
        "record_metadata": config_dict.get("record_metadata", False),
        "seed": gen_cfg.seed,
    }


def _render_sample_batch(
    batch: list[tuple[int, str, Any]],
) -> tuple[list[str], int, int, list[str], list[str], list[str], list[int]]:
    """Render a batch of samples in the worker process.

    Each sample is rendered to a clean canvas,
    then exactly one augmentation method is applied (chosen probabilistically from the enabled methods).

    Returns:
        (labels_lines, attempted_count, success_count, error_messages, metadata_lines,
         provenance_lines, heights)
    """
    renderer: ImageRenderer = _WORKER_STATE["renderer"]
    split_name: str = _WORKER_STATE["split_name"]
    output_images_dir = Path(_WORKER_STATE["output_images_dir"])
    font_mode: str = _WORKER_STATE["font_mode"]
    retry_limit: int = _WORKER_STATE["retry_limit"]
    record_metadata: bool = _WORKER_STATE.get("record_metadata", False)
    current_retry_limit = 1 if font_mode == "all" else retry_limit

    labels: list[str] = []
    meta_lines: list[str] = []
    prov_lines: list[str] = []
    heights: list[int] = []
    error_messages: list[str] = []
    success_count = 0

    image_dir = _WORKER_STATE.get("image_dir")

    # Get enabled augmentation methods once per batch
    enabled_methods: list[tuple[str, AugMethodConfig]] = renderer._cfg.enabled_aug_methods()

    master_seed = _WORKER_STATE.get("seed")
    for current_idx, text, font_ref_or_image in batch:
        sample_id = f"{split_name}_{current_idx:06d}"
        seed_sample_generators(master_seed, current_idx, sample_id)
        try:
            meta: dict[str, Any] = {}
            if image_dir:
                # Image-dir mode: augment an existing image
                img_path = Path(image_dir) / font_ref_or_image
                img_array = cv2.imread(str(img_path))
                if img_array is None:
                    raise RuntimeError(f"Could not read image: {img_path}")

                if img_array.ndim == 3 and img_array.shape[2] == 3:
                    img_array = cv2.cvtColor(img_array, cv2.COLOR_BGR2RGB)

                # Apply one augmentation probabilistically
                result = renderer.render_with_one_augmentation(
                    text,
                    enabled_methods,
                    specific_font=font_ref_or_image,
                    retry_limit=current_retry_limit,
                )
                if result is None:
                    # Fallback: augment existing image directly
                    aug_results = renderer.augment_image(
                        img_array, enabled_methods, script=detect_script(text)
                    )
                    if not aug_results:
                        continue
                    _, img = aug_results[0]
                else:
                    _, img, meta = result
            else:
                # Text-rendering mode
                result = renderer.render_with_one_augmentation(
                    text,
                    enabled_methods,
                    specific_font=font_ref_or_image,
                    retry_limit=current_retry_limit,
                )
                if result is None:
                    continue
                _, img, meta = result

            if img is None:
                continue

            output_fmt = _WORKER_STATE.get("output_format", "jpg")
            jpeg_q = _WORKER_STATE.get("jpeg_quality", 90)
            img_filename = f"{split_name}_{current_idx:06d}.{output_fmt}"
            img_path = output_images_dir / img_filename
            write_ok = write_output_image(img_path, img, fmt=output_fmt, jpeg_quality=jpeg_q)
            if not write_ok:
                raise RuntimeError(f"cv2.imwrite failed for output path: {img_path}")

            labels.append(f"{img_filename}\t{text}\n")
            heights.append(int(img.shape[0]))
            if record_metadata:
                record, prov_row = build_sample_records(
                    img_filename=img_filename,
                    text=text,
                    width=img.shape[1],
                    height=img.shape[0],
                    split_name=split_name,
                    meta=meta,
                    default_language=renderer._cfg.language,
                )
                if prov_row is not None:
                    prov_lines.append(json.dumps(prov_row, ensure_ascii=False) + "\n")
                meta_lines.append(json.dumps(record, ensure_ascii=False) + "\n")
            else:
                paths = [path for path in meta.get("fonts", [meta.get("font")]) if path]
                if paths:
                    meta_lines.append(json.dumps({"fonts": paths}) + "\n")
            success_count += 1
        except Exception as exc:
            if len(error_messages) < 3:
                short_text = text[:30] if len(text) > 30 else text
                error_messages.append(f"    Failed for '{short_text}...': {exc}")

    return (
        labels,
        len(batch),
        success_count,
        error_messages,
        meta_lines,
        prov_lines,
        heights,
    )
