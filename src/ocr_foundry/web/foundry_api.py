"""Backend service adapters wrapping ocr-foundry Python APIs for the Web UI."""

from __future__ import annotations

import base64
import datetime
import io
import json
import random
import shutil
import threading
import uuid
from dataclasses import dataclass, field, fields
from pathlib import Path
from tempfile import TemporaryDirectory
from typing import TYPE_CHECKING, Any

import cv2
import numpy as np
from PIL import Image

from .. import _rust_accel as _ra
from ..augmentation import _RGB_PREFERRED_METHODS, _RUST_ACCEL_FUNCTIONS, AUG_METHODS
from ..benchmark import DEFAULT_LOCK, format_comparison_markdown
from ..benchmark import compare as benchmark_compare
from ..combine import combine_datasets
from ..config import (
    TEXT_EFFECT_NAMES,
    AugMethodConfig,
    GenerationConfig,
    TextDecorationConfig,
    TextEffectConfig,
)
from ..data_generator import DatasetGenerator
from ..diagnostics import (
    diagnose_pair,
    evaluate_ctc_feasibility,
    extract_script_profile,
    stratify_by_features,
)
from ..evaluation import evaluate_files
from ..fonts import FontManager
from ..layout import LayoutConfig, generate_layout
from ..lmdb_pack import pack_lmdb
from ..normalizer import NormalizerConfig, normalize
from ..provenance import get_font_info
from ..rendering import ImageRenderer
from ..verify import (
    _FALLBACK_TEXTS,
    _PIXEL_HEIGHT_METHODS,
    _TEXT_PROB_METHODS,
    _apply_at_intensity,
    _make_comparison_grid,
    _render_with_single_prob,
    _stack_images,
)

if TYPE_CHECKING:
    from collections.abc import Callable


class PathConfinementError(PermissionError):
    """Raised when a user-supplied path escapes its allowed root directory."""


_DECO_DESCRIPTIONS: dict[str, str] = {
    "color": "Single random text color across the line (RGB mode)",
    "underline": "Underline drawn beneath the whole line",
    "subscript": "Lower 1-2 random ASCII characters as subscript",
    "superscript": "Raise 1-2 random ASCII characters as superscript",
    "italic": "Real italic/oblique font variant when available",
    "bold": "Real bold font variant when available",
}

_EFFECT_DESCRIPTIONS: dict[str, str] = {
    "background": "Highlight box behind the line",
    "echo": "Faint offset duplicate (echo/ghost) copies",
    "glitch": "Small offset colour-split glitch look",
    "glow": "Soft blurred glow halo behind the text",
    "hollow": "Outline-only glyphs with background-colour interior",
    "huge": "Oversized text relative to the canvas",
    "neon": "Bright neon-sign fill and glow",
    "outline": "Solid fill with contrasting stroke outline",
    "pixel": "Blocky/pixelated glyph edges",
    "shadow": "Offset blurred drop shadow",
    "tiny": "Undersized text relative to the canvas",
    "transparent": "Partially see-through fill",
}


def resolve_within(root: Path, raw_path: str | Path, *, allow_root: bool = True) -> Path:
    """Resolve *raw_path* inside *root* and reject directory-traversal escapes."""
    raw_str = str(raw_path).strip()
    if "\x00" in raw_str:
        raise PathConfinementError("Path contains null byte")
    if not raw_str:
        if allow_root:
            return root.resolve()
        raise PathConfinementError("Path must be non-empty")

    root_resolved = root.resolve()
    candidate = Path(raw_str)
    resolved = (
        candidate.resolve() if candidate.is_absolute() else (root_resolved / candidate).resolve()
    )
    if not resolved.is_relative_to(root_resolved):
        raise PathConfinementError(f"Path {raw_str!r} escapes allowed root {root_resolved}")
    if not allow_root and resolved == root_resolved:
        raise PathConfinementError("Operation cannot target the workspace root directly")
    return resolved


def _encode_png_data_url(img: np.ndarray) -> str:
    """Encode an RGB or grayscale uint8 array into a PNG data URL."""
    arr = np.asarray(img, dtype=np.uint8)
    buf = io.BytesIO()
    Image.fromarray(arr).save(buf, format="PNG")
    encoded = base64.b64encode(buf.getvalue()).decode("ascii")
    return f"data:image/png;base64,{encoded}"


def _encode_jpeg_data_url(jpeg_bytes: bytes) -> str:
    """Encode raw JPEG (or PNG) bytes into a data URL."""
    mime = "image/png" if jpeg_bytes.startswith(b"\x89PNG\r\n\x1a\n") else "image/jpeg"
    encoded = base64.b64encode(jpeg_bytes).decode("ascii")
    return f"data:{mime};base64,{encoded}"


def _utc_now_iso() -> str:
    return datetime.datetime.now(datetime.UTC).isoformat()


def _serialize_for_json(value: Any) -> Any:
    if isinstance(value, Path):
        return str(value)
    if isinstance(value, dict):
        return {k: _serialize_for_json(v) for k, v in value.items()}
    if isinstance(value, (list, tuple)):
        return [_serialize_for_json(v) for v in value]
    return value


@dataclass
class JobRecord:
    """In-memory status record for an asynchronous background job."""

    id: str
    kind: str
    status: str = "queued"
    created_at: str = field(default_factory=_utc_now_iso)
    started_at: str | None = None
    finished_at: str | None = None
    progress: dict[str, Any] = field(default_factory=dict)
    result: dict[str, Any] | None = None
    error: str | None = None

    def to_dict(self) -> dict[str, Any]:
        return {
            "id": self.id,
            "kind": self.kind,
            "status": self.status,
            "created_at": self.created_at,
            "started_at": self.started_at,
            "finished_at": self.finished_at,
            "progress": self.progress,
            "result": self.result,
            "error": self.error,
        }


class JobManager:
    """Thread-safe background job runner for long-running foundry operations."""

    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._jobs: dict[str, JobRecord] = {}

    def submit(
        self,
        kind: str,
        fn: Callable[[Callable[[dict[str, Any]], None]], dict[str, Any]],
    ) -> dict[str, Any]:
        job_id = uuid.uuid4().hex[:12]
        record = JobRecord(id=job_id, kind=kind, status="queued")
        with self._lock:
            self._jobs[job_id] = record

        def _update_progress(progress: dict[str, Any]) -> None:
            with self._lock:
                record.progress = dict(progress)

        def _worker() -> None:
            with self._lock:
                record.status = "running"
                record.started_at = _utc_now_iso()
            try:
                res = fn(_update_progress)
            except Exception as exc:
                with self._lock:
                    record.status = "failed"
                    record.error = str(exc)
                    record.finished_at = _utc_now_iso()
                return
            with self._lock:
                record.status = "completed"
                record.result = _serialize_for_json(res)
                record.finished_at = _utc_now_iso()

        thread = threading.Thread(target=_worker, daemon=True, name=f"foundry-job-{job_id}")
        thread.start()
        return record.to_dict()

    def get(self, job_id: str) -> dict[str, Any] | None:
        with self._lock:
            rec = self._jobs.get(job_id)
            return rec.to_dict() if rec is not None else None

    def list_jobs(self) -> list[dict[str, Any]]:
        with self._lock:
            return [rec.to_dict() for rec in reversed(list(self._jobs.values()))]


def _resolve_fonts_dir(raw: str | None, workspace: Path, repo_root: Path) -> Path:
    if raw is None or not str(raw).strip():
        for candidate in (workspace / "fonts", repo_root / "fonts", Path.cwd() / "fonts"):
            if candidate.is_dir():
                return candidate.resolve()
        return (repo_root / "fonts").resolve()

    p = Path(str(raw).strip()).expanduser()
    if p.is_absolute():
        return p.resolve()
    for base in (workspace, repo_root, Path.cwd()):
        candidate = (base / p).resolve()
        if candidate.is_dir():
            return candidate
    return (workspace / p).resolve()


def _parse_normalizer(raw: Any, *, remove_zwsp: bool = True) -> NormalizerConfig:
    if isinstance(raw, dict):
        return NormalizerConfig.from_dict(raw)
    policy = str(raw or "legacy-khmer").strip().lower()
    if policy not in {"legacy-khmer", "nfc", "none"}:
        raise ValueError(f"Invalid normalizer policy {policy!r}; use legacy-khmer, nfc, or none")
    return NormalizerConfig(policy=policy, remove_zwsp=remove_zwsp)


def _build_gen_config_from_payload(
    payload: dict[str, Any],
    *,
    fonts_dir: Path,
) -> GenerationConfig:
    defaults = GenerationConfig()
    norm_cfg = _parse_normalizer(
        payload.get("normalizer", "legacy-khmer"),
        remove_zwsp=bool(payload.get("remove_zwsp", True)),
    )

    deco_raw = payload.get("text_deco") or {}
    if not isinstance(deco_raw, dict):
        raise ValueError("text_deco must be an object")
    text_deco = TextDecorationConfig(
        color_prob=float(deco_raw.get("color_prob", 0.0)),
        underline_prob=float(deco_raw.get("underline_prob", 0.0)),
        subscript_prob=float(deco_raw.get("subscript_prob", 0.0)),
        superscript_prob=float(deco_raw.get("superscript_prob", 0.0)),
        italic_prob=float(deco_raw.get("italic_prob", 0.0)),
        bold_prob=float(deco_raw.get("bold_prob", 0.0)),
    )

    effect_raw = payload.get("text_effect") or {}
    if not isinstance(effect_raw, dict):
        raise ValueError("text_effect must be an object")
    effect_kwargs = {
        f"{name}_prob": float(effect_raw.get(f"{name}_prob", effect_raw.get(name, 0.0)))
        for name in TEXT_EFFECT_NAMES
    }
    text_effect = TextEffectConfig(**effect_kwargs)

    width_raw = payload.get("image_width")
    image_width = int(width_raw) if width_raw not in (None, "", 0) else None
    seed_raw = payload.get("seed", 42)
    seed = int(seed_raw) if seed_raw is not None else None

    cfg = GenerationConfig(
        image_height=int(payload.get("image_height", 48)),
        image_width=image_width,
        color_mode=int(payload.get("color_mode", 3)),
        random_align_when_padded=bool(payload.get("random_align_when_padded", False)),
        line_height_mode=str(payload.get("line_height_mode", "fixed")),
        min_line_height=int(payload.get("min_line_height", 32)),
        max_line_height=int(payload.get("max_line_height", 96)),
        line_height_step=int(payload.get("line_height_step", 8)),
        line_height_distribution=str(payload.get("line_height_distribution", "uniform")),
        font_size_mode=str(payload.get("font_size_mode", "fixed")),
        min_font_scale=float(payload.get("min_font_scale", 0.65)),
        max_font_scale=float(payload.get("max_font_scale", 0.9)),
        vertical_padding_mode=str(payload.get("vertical_padding_mode", "fixed")),
        language=str(payload.get("language", "mixed")),
        multilingual=bool(payload.get("multilingual", False)),
        cluster_font_fallback=bool(payload.get("cluster_font_fallback", False)),
        font_pool=payload.get("font_pool") or None,
        direction=str(payload.get("direction", "auto")),
        shaping_language=payload.get("shaping_language") or None,
        fonts_dir=str(fonts_dir),
        mixed_font_prob=float(payload.get("mixed_font_prob", 0.0)),
        font_mode=str(payload.get("font_mode", "random")),
        copies=int(payload.get("copies", 3)),
        min_length=int(payload.get("min_length", 1)),
        max_length=int(payload.get("max_length", 260)),
        max_lines=int(payload.get("max_lines", 0)),
        seed=seed,
        output_format=str(payload.get("output_format", "jpg")),
        jpeg_quality=int(payload.get("jpeg_quality", 90)),
        storage=str(payload.get("storage", "raw")),
        bg_color_mode=str(payload.get("bg_color_mode", "paper_tones")),
        workers=int(payload.get("workers", 1)),
        clean_prob=float(payload.get("clean_prob", 0.0)),
        normalizer=norm_cfg,
        text_deco=text_deco,
        text_effect=text_effect,
    )

    augs_raw = payload.get("augmentations") or {}
    if isinstance(augs_raw, dict):
        for attr_name, _ in GenerationConfig._AUG_METHODS:
            if attr_name in augs_raw and isinstance(augs_raw[attr_name], dict):
                cfg_cls = GenerationConfig._AUG_METHOD_CLASSES.get(attr_name, AugMethodConfig)
                default_val: AugMethodConfig = getattr(defaults, attr_name)
                merged = {
                    "prob": default_val.prob,
                    "min": default_val.min,
                    "max": default_val.max,
                    **augs_raw[attr_name],
                }
                setattr(cfg, attr_name, GenerationConfig._aug_config_from_dict(cfg_cls, merged))
    return cfg


class FoundryService:
    """High-level facade exposing ocr-foundry operations for HTTP endpoints."""

    def __init__(self, workspace: Path, *, repo_root: Path | None = None) -> None:
        self.workspace = Path(workspace).resolve()
        self.workspace.mkdir(parents=True, exist_ok=True)
        self.repo_root = (
            Path(repo_root).resolve() if repo_root else Path(__file__).resolve().parents[3]
        )
        self.jobs = JobManager()

    # ------------------------------------------------------------------
    # Metadata & discovery
    # ------------------------------------------------------------------

    def get_info(self, fonts_dir: str | None = None) -> dict[str, Any]:
        resolved_fonts = _resolve_fonts_dir(fonts_dir, self.workspace, self.repo_root)
        fonts_exists = resolved_fonts.is_dir()

        khmer_fonts: list[dict[str, Any]] = []
        english_fonts: list[dict[str, Any]] = []
        all_fonts: list[dict[str, Any]] = []
        pools: list[str] = []
        by_pool: dict[str, list[dict[str, Any]]] = {}

        if fonts_exists:
            fm = FontManager(language="mixed", fonts_dir=str(resolved_fonts), verbose=False)
            pools = sorted(name for name, entries in fm.pools.items() if entries)

            def _dedup_pool(
                entries: list[tuple[str, int, Any]], pool_label: str | None
            ) -> list[dict[str, Any]]:
                seen: set[str] = set()
                items: list[dict[str, Any]] = []
                for fpath, _, _ in entries:
                    if fpath in seen:
                        continue
                    seen.add(fpath)
                    info = dict(get_font_info(fpath))
                    info["name"] = Path(fpath).name
                    info["stem"] = Path(fpath).stem
                    if pool_label is not None:
                        info["pool"] = pool_label
                    items.append(info)
                return sorted(items, key=lambda item: item["name"].lower())

            khmer_fonts = _dedup_pool(fm.khmer_fonts, "khmer")
            english_fonts = _dedup_pool(fm.english_fonts, "english")
            all_fonts = _dedup_pool(fm.all_fonts, None)
            by_pool = {
                pool_name: _dedup_pool(entries, pool_name)
                for pool_name, entries in fm.pools.items()
                if entries
            }

        defaults = GenerationConfig()
        augmentations: list[dict[str, Any]] = []
        for attr_name, description in GenerationConfig._AUG_METHODS:
            cfg_val: AugMethodConfig = getattr(defaults, attr_name)
            extra_fields = {
                f.name: getattr(cfg_val, f.name)
                for f in fields(cfg_val)
                if f.name not in ("prob", "min", "max")
            }
            augmentations.append(
                {
                    "name": attr_name,
                    "description": description,
                    "default_prob": cfg_val.prob,
                    "default_min": cfg_val.min,
                    "default_max": cfg_val.max,
                    "range_unit": (
                        "pixels"
                        if attr_name in GenerationConfig._PIXEL_RANGE_METHODS
                        else "fraction"
                    ),
                    "rgb_preferred": attr_name in _RGB_PREFERRED_METHODS,
                    "rust_accelerated": (
                        _ra.HAS_RUST_ACCEL and AUG_METHODS.get(attr_name) in _RUST_ACCEL_FUNCTIONS
                    ),
                    "extra_fields": extra_fields,
                }
            )

        text_decorations = [
            {
                "name": name,
                "flag": f"--text-deco-{name}-prob",
                "default_prob": 0.0,
                "description": _DECO_DESCRIPTIONS[name],
            }
            for name in ("color", "underline", "subscript", "superscript", "italic", "bold")
        ]

        text_effects = [
            {
                "name": name,
                "flag": f"--text-effect-{name}-prob",
                "default_prob": 0.0,
                "description": _EFFECT_DESCRIPTIONS.get(name, ""),
            }
            for name in TEXT_EFFECT_NAMES
        ]

        configs: list[dict[str, Any]] = []
        configs_dir = self.repo_root / "configs"
        if configs_dir.is_dir():
            for yml in sorted(configs_dir.glob("*.yml")):
                try:
                    content = yml.read_text(encoding="utf-8")
                except OSError:
                    continue
                configs.append(
                    {
                        "name": yml.name,
                        "path": f"configs/{yml.name}",
                        "content": content,
                    }
                )

        return {
            "fonts_dir": str(resolved_fonts),
            "fonts_dir_exists": fonts_exists,
            "fonts": {
                "khmer": khmer_fonts,
                "english": english_fonts,
                "all": all_fonts,
                "pools": pools,
                "by_pool": by_pool,
            },
            "augmentations": augmentations,
            "text_decorations": text_decorations,
            "text_effects": text_effects,
            "normalizers": [
                {"id": "legacy-khmer", "label": "Khmer cleanup and syllable normalization", "default": True},
                {"id": "nfc", "label": "Unicode NFC", "default": False},
                {"id": "none", "label": "None (passthrough)", "default": False},
            ],
            "bg_color_modes": [
                "default",
                "paper_tones",
                "colored",
                "dark_mode",
                "gradient",
                "random",
            ],
            "configs": configs,
        }

    # ------------------------------------------------------------------
    # Live Line Preview & Isolated Verification
    # ------------------------------------------------------------------

    def preview_line(self, payload: dict[str, Any]) -> dict[str, Any]:
        raw_text = payload.get("text")
        if not isinstance(raw_text, str) or not raw_text.strip():
            raise ValueError("text must be a non-empty string")

        fonts_dir = _resolve_fonts_dir(payload.get("fonts_dir"), self.workspace, self.repo_root)
        if not fonts_dir.is_dir():
            raise FileNotFoundError(f"Fonts directory not found: {fonts_dir}")

        cfg = _build_gen_config_from_payload(payload, fonts_dir=fonts_dir)
        normalized_text = normalize(raw_text, cfg.normalizer)
        if not normalized_text.strip():
            raise ValueError("Text became empty after normalization")

        fm = FontManager(
            language=cfg.language,
            fonts_dir=str(fonts_dir),
            verbose=False,
            multilingual=cfg.multilingual,
            font_pool=cfg.font_pool,
        )
        if not fm.all_fonts:
            raise FileNotFoundError(f"No font files found in {fonts_dir}")

        renderer = ImageRenderer(fm, cfg)
        specific_font: tuple[str, int] | None = None
        if payload.get("font_path"):
            font_path = str(payload["font_path"])
            known_paths = {entry[0] for entry in fm.all_fonts}
            if font_path not in known_paths:
                raise ValueError(f"Unknown font_path not in loaded font manager: {font_path}")
            font_size = int(payload.get("font_size") or 36)
            specific_font = (font_path, font_size)

        seed = cfg.seed if cfg.seed is not None else 42
        random.seed(seed)
        np.random.seed(seed)

        clean_res = renderer.render_clean_with_meta(
            normalized_text,
            specific_font=specific_font,
            retry_limit=cfg.retry_limit,
        )
        if clean_res is None:
            reason = renderer.last_rejection or "No font could render the supplied text"
            raise ValueError(reason)

        clean_img, target_height, meta = clean_res
        clean_h, clean_w = int(clean_img.shape[0]), int(clean_img.shape[1])

        aug_method = payload.get("aug_method")
        aug_intensity_raw = payload.get("aug_intensity")
        applied_method = "clean"
        applied_intensity: float | None = None
        aug_img = clean_img

        if isinstance(aug_method, str) and aug_method.strip() and aug_method != "clean":
            method_name = aug_method.strip()
            if method_name not in AUG_METHODS:
                raise ValueError(f"Unknown augmentation method: {method_name}")
            method_cfg: AugMethodConfig = getattr(cfg, method_name)
            intensity = (
                float(aug_intensity_raw)
                if aug_intensity_raw is not None
                else method_cfg.sample_intensity()
            )
            random.seed(seed)
            np.random.seed(seed)
            rendered_aug = renderer._apply_augmentation(
                clean_img,
                method_name,
                intensity,
                target_height,
                method_cfg=method_cfg,
            )
            if rendered_aug is not None:
                aug_img = rendered_aug
                applied_method = method_name
                applied_intensity = intensity
        elif isinstance(payload.get("augmentations"), dict) and cfg.enabled_aug_methods():
            random.seed(seed)
            np.random.seed(seed)
            one_res = renderer.render_with_one_augmentation(
                normalized_text,
                cfg.enabled_aug_methods(),
                specific_font=specific_font,
                retry_limit=cfg.retry_limit,
            )
            if one_res is not None:
                applied_method, aug_img, aug_meta = one_res
                applied_intensity = aug_meta.get("augmentation_intensity")
                meta = aug_meta

        stride = int(payload.get("stride", 4))
        profile = extract_script_profile(normalized_text)
        ctc = evaluate_ctc_feasibility(normalized_text, int(aug_img.shape[1]), stride=stride)

        return {
            "input_text": raw_text,
            "normalized_text": normalized_text,
            "label": normalized_text,
            "clean_data_url": _encode_png_data_url(clean_img),
            "augmented_data_url": _encode_png_data_url(aug_img),
            "width": int(aug_img.shape[1]),
            "height": int(aug_img.shape[0]),
            "clean_width": clean_w,
            "clean_height": clean_h,
            "applied_augmentation": applied_method,
            "augmentation_intensity": applied_intensity,
            "font": meta.get("font"),
            "font_size": meta.get("font_size"),
            "decorations": meta.get("decorations", []),
            "diagnostics": {
                "profile": profile.to_dict(),
                "ctc": ctc,
            },
        }

    def verify_methods(self, payload: dict[str, Any]) -> dict[str, Any]:
        fonts_dir = _resolve_fonts_dir(payload.get("fonts_dir"), self.workspace, self.repo_root)
        if not fonts_dir.is_dir():
            raise FileNotFoundError(f"Fonts directory not found: {fonts_dir}")

        fm = FontManager(language="mixed", fonts_dir=str(fonts_dir), verbose=False)
        if not fm.all_fonts:
            raise FileNotFoundError(f"No font files found in {fonts_dir}")

        raw_min = float(payload.get("min_intensity", 0.0))
        raw_max = float(payload.get("max_intensity", 1.0))
        min_intensity = float(min(max(raw_min, 0.0), 1.0))
        max_intensity = float(min(max(raw_max, 0.0), 1.0))
        if max_intensity < min_intensity:
            min_intensity, max_intensity = max_intensity, min_intensity

        height = int(payload.get("height", 48))
        width_raw = payload.get("width")
        width = int(width_raw) if width_raw not in (None, "", 0) else None
        repeats = max(1, min(5, int(payload.get("repeats", 1))))
        seed = int(payload.get("seed", 42))

        texts_raw = payload.get("texts")
        if isinstance(texts_raw, list) and texts_raw:
            texts = [str(t) for t in texts_raw if str(t).strip()]
        else:
            texts = list(_FALLBACK_TEXTS[:3])
        if not texts:
            raise ValueError("At least one non-empty text sample is required")

        all_method_names = sorted({*AUG_METHODS, *_TEXT_PROB_METHODS})
        req_methods = payload.get("methods")
        if isinstance(req_methods, list) and req_methods:
            unknown = [m for m in req_methods if m not in all_method_names]
            if unknown:
                raise ValueError(f"Unknown verify methods: {', '.join(unknown)}")
            method_names = [str(m) for m in req_methods]
        else:
            method_names = all_method_names

        cfg = GenerationConfig(
            fonts_dir=str(fonts_dir),
            image_height=height,
            image_width=width,
            seed=seed,
        )
        renderer = ImageRenderer(fm, cfg)

        clean_images: list[np.ndarray] = []
        for idx, text in enumerate(texts):
            for _ in range(repeats):
                random.seed(seed + idx)
                np.random.seed(seed + idx)
                img = renderer.render(text, augment=False)
                if img is not None:
                    clean_images.append(img)

        results: list[dict[str, Any]] = []
        errors: list[dict[str, str]] = []

        for method_name in method_names:
            local_min, local_max = min_intensity, max_intensity
            if method_name in _PIXEL_HEIGHT_METHODS:
                local_min = raw_min if raw_min != 0.0 else cfg.extreme_resize.min
                local_max = raw_max if raw_max != 1.0 else cfg.extreme_resize.max
                if local_max < local_min:
                    local_min, local_max = local_max, local_min

            if method_name in _TEXT_PROB_METHODS:
                deco_attr, effect_attr = _TEXT_PROB_METHODS[method_name]
                kind = "text_deco" if deco_attr else "text_effect"
                min_images = _render_with_single_prob(
                    renderer,
                    cfg,
                    texts,
                    repeats,
                    local_min,
                    deco_attr=deco_attr,
                    effect_attr=effect_attr,
                )
                max_images = _render_with_single_prob(
                    renderer,
                    cfg,
                    texts,
                    repeats,
                    local_max,
                    deco_attr=deco_attr,
                    effect_attr=effect_attr,
                )
            else:
                kind = "augmentation"
                if not clean_images:
                    errors.append({"method": method_name, "error": "No clean images rendered"})
                    continue
                aug_fn = AUG_METHODS[method_name]
                min_images = _apply_at_intensity(aug_fn, method_name, clean_images, local_min)
                max_images = _apply_at_intensity(aug_fn, method_name, clean_images, local_max)
                if method_name in _PIXEL_HEIGHT_METHODS:
                    min_images = [renderer._resize_to_target(img) for img in min_images]
                    max_images = [renderer._resize_to_target(img) for img in max_images]

            if not min_images or not max_images:
                errors.append({"method": method_name, "error": "Method produced no images"})
                continue

            target_w = width or max(
                max(int(img.shape[1]) for img in min_images),
                max(int(img.shape[1]) for img in max_images),
            )
            low_grid = _stack_images(min_images, target_w)
            high_grid = _stack_images(max_images, target_w)
            comparison = _make_comparison_grid(
                low_grid, high_grid, method_name, target_w, local_min, local_max
            )

            results.append(
                {
                    "method": method_name,
                    "kind": kind,
                    "local_min": local_min,
                    "local_max": local_max,
                    "comparison_data_url": _encode_png_data_url(comparison),
                    "min_data_url": _encode_png_data_url(low_grid),
                    "max_data_url": _encode_png_data_url(high_grid),
                    "width": int(comparison.shape[1]),
                    "height": int(comparison.shape[0]),
                }
            )

        return {
            "min_intensity": min_intensity,
            "max_intensity": max_intensity,
            "results": results,
            "errors": errors,
        }

    # ------------------------------------------------------------------
    # Page Layout Composer
    # ------------------------------------------------------------------

    @staticmethod
    def _build_layout_configs(
        payload: dict[str, Any], fonts_dir: Path
    ) -> tuple[GenerationConfig, LayoutConfig]:
        norm_cfg = _parse_normalizer(
            payload.get("normalizer", "legacy-khmer"),
            remove_zwsp=bool(payload.get("remove_zwsp", True)),
        )
        line_height = int(payload.get("line_height", 48))
        line_width_raw = payload.get("line_width")
        line_width = int(line_width_raw) if line_width_raw not in (None, "", 0) else None
        color_mode = int(payload.get("color_mode", 1))

        gen_cfg = GenerationConfig(
            image_height=line_height,
            image_width=line_width,
            color_mode=color_mode,
            fonts_dir=str(fonts_dir),
            language=str(payload.get("language", "mixed")),
            multilingual=bool(payload.get("multilingual", False)),
            font_pool=payload.get("font_pool") or None,
            direction=str(payload.get("direction", "auto")),
            shaping_language=payload.get("shaping_language") or None,
            cluster_font_fallback=bool(payload.get("cluster_font_fallback", False)),
            normalizer=norm_cfg,
            mixed_font_prob=0.0,
            clean_prob=0.0,
            line_height_mode="fixed",
            font_size_mode="fixed",
            vertical_padding_mode="fixed",
            bg_color_mode="default",
        )

        perspective_raw = payload.get("page_perspective")
        perspective = (
            tuple(float(v) for v in perspective_raw) if perspective_raw is not None else None
        )
        crop_raw = payload.get("page_crop")
        page_crop: tuple[int, int, int, int] | None = None
        if crop_raw is not None:
            if not isinstance(crop_raw, (list, tuple)) or len(crop_raw) != 4:
                raise ValueError("page_crop must be a 4-element list [x, y, w, h]")
            page_crop = (int(crop_raw[0]), int(crop_raw[1]), int(crop_raw[2]), int(crop_raw[3]))

        layout_cfg = LayoutConfig(
            page_width=int(payload.get("page_width", 900)),
            page_height=int(payload.get("page_height", 1200)),
            margin=int(payload.get("margin", 40)),
            line_spacing=int(payload.get("line_spacing", 8)),
            max_pages_per_doc=int(payload.get("max_pages_per_doc", 100)),
            seed=int(payload.get("seed", 42)),
            line_height=line_height,
            line_width=line_width,
            output_format=str(payload.get("output_format", "png")),
            columns=int(payload.get("columns", 1)),
            column_gap=int(payload.get("column_gap", 20)),
            page_direction=str(payload.get("page_direction", "ltr")),
            include_baseline=bool(payload.get("include_baseline", False)),
            include_polygon=bool(payload.get("include_polygon", False)),
            hierarchy=bool(payload.get("hierarchy", False)),
            include_words=bool(payload.get("include_words", False)),
            writing_mode=str(payload.get("writing_mode", "horizontal-tb")),
            enable_tables=bool(payload.get("enable_tables", False)),
            table_rows=int(payload.get("table_rows", 3)),
            table_columns=int(payload.get("table_columns", 3)),
            table_border_width=int(payload.get("table_border_width", 1)),
            table_padding=int(payload.get("table_padding", 6)),
            page_scale=float(payload.get("page_scale", 1.0)),
            page_rotation=float(payload.get("page_rotation", 0.0)),
            page_flip=str(payload.get("page_flip", "none")),
            page_crop=page_crop,
            page_perspective=perspective,
            page_elastic_amplitude=float(payload.get("page_elastic_amplitude", 0.0)),
            page_contrast=float(payload.get("page_contrast", 1.0)),
            page_noise=int(payload.get("page_noise", 0)),
        )
        return gen_cfg, layout_cfg

    def layout_preview(self, payload: dict[str, Any]) -> dict[str, Any]:
        fonts_dir = _resolve_fonts_dir(payload.get("fonts_dir"), self.workspace, self.repo_root)
        if not fonts_dir.is_dir():
            raise FileNotFoundError(f"Fonts directory not found: {fonts_dir}")

        lines_raw = payload.get("lines")
        corpus_text = payload.get("corpus_text")
        if isinstance(lines_raw, list) and lines_raw:
            lines = [str(ln) for ln in lines_raw if str(ln).strip()]
        elif isinstance(corpus_text, str) and corpus_text.strip():
            lines = [ln for ln in corpus_text.splitlines() if ln.strip()]
        else:
            lines = list(_FALLBACK_TEXTS[:4])

        if not lines:
            raise ValueError("Provide at least one non-empty line for layout preview")

        gen_cfg, layout_cfg = self._build_layout_configs(payload, fonts_dir)
        with TemporaryDirectory(prefix="foundry-layout-preview-") as tmpdir:
            tmp_root = Path(tmpdir)
            corpus_file = tmp_root / "corpus.txt"
            corpus_file.write_text("\n".join(lines) + "\n", encoding="utf-8")
            out_dir = tmp_root / "out"

            result = generate_layout(
                corpus_path=corpus_file,
                output_dir=out_dir,
                gen_cfg=gen_cfg,
                layout=layout_cfg,
                min_length=int(payload.get("min_length", 1)),
                max_length=int(payload.get("max_length", 260)),
                max_lines=int(payload.get("max_lines", 0)),
                verbose=False,
            )

            if result.pages_written == 0:
                raise ValueError(
                    f"No pages were composed (rejection reasons: {result.rejection_reasons})"
                )

            annotations_path = out_dir / "annotations.jsonl"
            first_ann = json.loads(annotations_path.read_text(encoding="utf-8").splitlines()[0])
            page_rel = first_ann["image"]
            page_path = out_dir / page_rel
            bgr = cv2.imread(str(page_path), cv2.IMREAD_UNCHANGED)
            if bgr is None:
                raise RuntimeError(f"Failed to read rendered page: {page_path}")
            rgb = cv2.cvtColor(bgr, cv2.COLOR_BGR2RGB) if bgr.ndim == 3 else bgr

            return {
                "image_data_url": _encode_png_data_url(rgb),
                "annotation": first_ann,
                "pages_written": result.pages_written,
                "lines_written": result.lines_written,
                "rejected_lines": result.rejected_lines,
                "rejection_reasons": result.rejection_reasons,
            }

    # ------------------------------------------------------------------
    # Background Jobs (generate, layout, combine)
    # ------------------------------------------------------------------

    def start_generate_job(self, payload: dict[str, Any]) -> dict[str, Any]:
        output_rel = payload.get("output_dir") or f"generate_{uuid.uuid4().hex[:8]}"
        output_dir = resolve_within(self.workspace, str(output_rel), allow_root=False)

        fonts_dir = _resolve_fonts_dir(payload.get("fonts_dir"), self.workspace, self.repo_root)
        if not fonts_dir.is_dir():
            raise FileNotFoundError(f"Fonts directory not found: {fonts_dir}")

        corpus_text = payload.get("corpus_text")
        lines_raw = payload.get("lines")
        corpus_path_raw = payload.get("corpus_path")
        inline_lines: list[str] = []
        if isinstance(lines_raw, list):
            inline_lines = [str(x) for x in lines_raw if str(x).strip()]
        if not corpus_text and not inline_lines and not corpus_path_raw:
            raise ValueError("Provide corpus_text, lines, or corpus_path")

        resolved_corpus_path: Path | None = None
        if corpus_path_raw:
            resolved_corpus_path = resolve_within(self.workspace, str(corpus_path_raw))
            if not resolved_corpus_path.is_file():
                raise FileNotFoundError(f"Corpus file not found: {resolved_corpus_path}")

        cfg = _build_gen_config_from_payload(payload, fonts_dir=fonts_dir)
        overwrite = bool(payload.get("overwrite", False))
        append = bool(payload.get("append", False))
        existing_mode = "append" if append else ("overwrite" if overwrite else "error")

        if output_dir.exists() and any(output_dir.iterdir()) and existing_mode == "error":
            raise FileExistsError(f"Output directory already exists and is non-empty: {output_dir}")

        def _run(update_progress: Callable[[dict[str, Any]], None]) -> dict[str, Any]:
            update_progress({"stage": "initializing"})
            with TemporaryDirectory(prefix="foundry-corpus-") as tmpdir:
                if resolved_corpus_path is not None:
                    corpus_file = resolved_corpus_path
                elif inline_lines:
                    corpus_file = Path(tmpdir) / "corpus.txt"
                    corpus_file.write_text("\n".join(inline_lines) + "\n", encoding="utf-8")
                else:
                    corpus_file = Path(tmpdir) / "corpus.txt"
                    corpus_file.write_text(str(corpus_text), encoding="utf-8")

                _train_ratio, val_ratio, test_ratio = cfg.resolve_split_ratios()
                gen = DatasetGenerator(cfg)
                update_progress({"stage": "generating"})
                counts = gen.generate_dataset(
                    corpus_path=corpus_file,
                    output_dir=output_dir,
                    copies=cfg.copies,
                    font_mode=cfg.font_mode,
                    retry_limit=cfg.retry_limit,
                    existing_mode=existing_mode,
                    workers=cfg.workers,
                    split_seed=cfg.seed,
                    val_ratio=val_ratio,
                    test_ratio=test_ratio,
                    min_length=cfg.min_length,
                    max_length=cfg.max_length,
                    max_lines=cfg.max_lines,
                )

                if not cfg.skip_vocab:
                    labels_files = [
                        str(output_dir / s / "labels.txt")
                        for s in ("train", "val", "test")
                        if (output_dir / s / "labels.txt").exists()
                    ]
                    if labels_files:
                        vocab_path = output_dir / "vocab.json"
                        if not vocab_path.exists():
                            DatasetGenerator._build_vocab(
                                labels_files=labels_files, output_path=str(vocab_path)
                            )

                lmdb_counts: dict[str, int] = {}
                if cfg.storage in ("lmdb", "both") or cfg.pack_lmdb:
                    update_progress({"stage": "packing_lmdb"})
                    keep_raw = cfg.storage == "both" or cfg.keep_raw
                    for split in ("train", "val", "test"):
                        labels_file = output_dir / split / "labels.txt"
                        if not labels_file.exists():
                            continue
                        images_dir = output_dir / split / "images"
                        lmdb_dir = output_dir / split / "lmdb"
                        lmdb_dir.mkdir(parents=True, exist_ok=True)
                        lmdb_counts[split] = pack_lmdb(
                            labels_file=str(labels_file),
                            images_dir=str(images_dir),
                            out_dir=str(lmdb_dir),
                            jpeg_quality=cfg.lmdb_jpeg_quality,
                            map_size_gb=cfg.lmdb_map_size_gb,
                            verbose=False,
                        )
                        if images_dir.exists() and not keep_raw:
                            shutil.rmtree(images_dir)

                return {
                    "output_dir": str(output_dir.relative_to(self.workspace)),
                    "counts": counts,
                    "lmdb_counts": lmdb_counts,
                }

        return self.jobs.submit("generate", _run)

    def start_layout_job(self, payload: dict[str, Any]) -> dict[str, Any]:
        output_rel = payload.get("output_dir") or f"layout_{uuid.uuid4().hex[:8]}"
        output_dir = resolve_within(self.workspace, str(output_rel), allow_root=False)
        if output_dir.exists() and any(output_dir.iterdir()):
            raise FileExistsError(f"Output directory must be absent or empty: {output_dir}")

        fonts_dir = _resolve_fonts_dir(payload.get("fonts_dir"), self.workspace, self.repo_root)
        if not fonts_dir.is_dir():
            raise FileNotFoundError(f"Fonts directory not found: {fonts_dir}")

        corpus_text = payload.get("corpus_text")
        lines_raw = payload.get("lines")
        corpus_path_raw = payload.get("corpus_path")
        if not corpus_text and not lines_raw and not corpus_path_raw:
            raise ValueError("Provide corpus_text, lines, or corpus_path")

        resolved_corpus_path: Path | None = None
        if corpus_path_raw:
            resolved_corpus_path = resolve_within(self.workspace, str(corpus_path_raw))
            if not resolved_corpus_path.is_file():
                raise FileNotFoundError(f"Corpus file not found: {resolved_corpus_path}")

        gen_cfg, layout_cfg = self._build_layout_configs(payload, fonts_dir)
        min_length = int(payload.get("min_length", 1))
        max_length = int(payload.get("max_length", 260))
        max_lines = int(payload.get("max_lines", 0))

        def _run(update_progress: Callable[[dict[str, Any]], None]) -> dict[str, Any]:
            update_progress({"stage": "composing"})
            with TemporaryDirectory(prefix="foundry-layout-corpus-") as tmpdir:
                if resolved_corpus_path is not None:
                    corpus_file = resolved_corpus_path
                elif isinstance(lines_raw, list) and lines_raw:
                    corpus_file = Path(tmpdir) / "corpus.txt"
                    corpus_file.write_text(
                        "\n".join(str(x) for x in lines_raw if str(x).strip()) + "\n",
                        encoding="utf-8",
                    )
                else:
                    corpus_file = Path(tmpdir) / "corpus.txt"
                    corpus_file.write_text(str(corpus_text), encoding="utf-8")

                result = generate_layout(
                    corpus_path=corpus_file,
                    output_dir=output_dir,
                    gen_cfg=gen_cfg,
                    layout=layout_cfg,
                    min_length=min_length,
                    max_length=max_length,
                    max_lines=max_lines,
                    verbose=False,
                )
                return {
                    "output_dir": str(output_dir.relative_to(self.workspace)),
                    "documents": result.documents,
                    "pages_written": result.pages_written,
                    "lines_written": result.lines_written,
                    "rejected_lines": result.rejected_lines,
                    "rejected_documents": result.rejected_documents,
                    "rejection_reasons": result.rejection_reasons,
                }

        return self.jobs.submit("layout", _run)

    def start_combine_job(self, payload: dict[str, Any]) -> dict[str, Any]:
        input_dirs_raw = payload.get("input_dirs")
        if not isinstance(input_dirs_raw, list) or not input_dirs_raw:
            raise ValueError("input_dirs must be a non-empty list of workspace paths")

        input_dirs: list[str | Path] = [
            resolve_within(self.workspace, str(d)) for d in input_dirs_raw
        ]
        for d in input_dirs:
            if not Path(d).is_dir():
                raise FileNotFoundError(f"Input dataset directory not found: {d}")

        output_rel = payload.get("output_dir") or f"combined_{uuid.uuid4().hex[:8]}"
        output_dir = resolve_within(self.workspace, str(output_rel), allow_root=False)
        overwrite = bool(payload.get("overwrite", False))
        if output_dir.exists() and any(output_dir.iterdir()) and not overwrite:
            raise FileExistsError(f"Output directory already exists: {output_dir}")

        keep_raw = bool(payload.get("keep_raw", False))
        jpeg_quality = int(payload.get("jpeg_quality", 90))
        build_vocab = bool(payload.get("build_vocab", True))

        def _run(update_progress: Callable[[dict[str, Any]], None]) -> dict[str, Any]:
            update_progress({"stage": "combining"})
            if output_dir.exists() and overwrite:
                shutil.rmtree(output_dir)
            counts = combine_datasets(
                input_dirs=input_dirs,
                output_dir=output_dir,
                keep_raw=keep_raw,
                jpeg_quality=jpeg_quality,
                build_vocab=build_vocab,
                verbose=False,
            )
            return {
                "output_dir": str(output_dir.relative_to(self.workspace)),
                "counts": counts,
            }

        return self.jobs.submit("combine", _run)

    # ------------------------------------------------------------------
    # Workspace & LMDB Viewer
    # ------------------------------------------------------------------

    def list_datasets(self) -> dict[str, Any]:
        """Discover datasets, LMDBs, and doc-synth exports inside workspace."""
        lmdbs: list[str] = []
        datasets: list[dict[str, Any]] = []
        doc_synth_dirs: list[str] = []

        if self.workspace.is_dir():
            for child in sorted(self.workspace.iterdir()):
                if not child.is_dir():
                    continue
                rel = str(child.relative_to(self.workspace))
                if (child / "metadata.json").is_file() and (child / "annotations").is_dir():
                    doc_synth_dirs.append(rel)
                splits = [
                    s
                    for s in ("train", "val", "test")
                    if (child / s / "labels.txt").is_file()
                    or (child / s / "lmdb" / "data.mdb").is_file()
                ]
                if splits or (child / "labels.txt").is_file():
                    datasets.append({"name": child.name, "path": rel, "splits": splits})
                if (child / "data.mdb").is_file():
                    lmdbs.append(rel)
                for mdb in sorted(child.rglob("data.mdb")):
                    mdb_rel = str(mdb.parent.relative_to(self.workspace))
                    if mdb_rel not in lmdbs:
                        lmdbs.append(mdb_rel)

        return {
            "workspace": str(self.workspace),
            "datasets": datasets,
            "lmdbs": lmdbs,
            "doc_synth_dirs": doc_synth_dirs,
        }

    def read_lmdb(self, path_param: str, offset: int = 0, limit: int = 24) -> dict[str, Any]:
        import lmdb  # type: ignore[import-untyped]

        if not path_param or not path_param.strip():
            raise ValueError("Query parameter 'path' is required")

        target = resolve_within(self.workspace, path_param)
        if not target.exists():
            raise FileNotFoundError(f"LMDB path not found: {path_param}")

        if target.is_file() and target.name == "data.mdb":
            lmdb_dir = target.parent
        elif (target / "data.mdb").is_file():
            lmdb_dir = target
        elif (target / "lmdb" / "data.mdb").is_file():
            lmdb_dir = target / "lmdb"
        else:
            raise FileNotFoundError(f"No data.mdb found under {path_param}")

        safe_offset = max(0, int(offset))
        safe_limit = max(1, min(100, int(limit)))

        env = lmdb.open(str(lmdb_dir), readonly=True, lock=False, readahead=False, meminit=False)
        samples: list[dict[str, Any]] = []
        total = 0
        try:
            with env.begin(write=False, buffers=True) as txn:
                raw_count = txn.get(b"num-samples")
                if raw_count is not None:
                    total = int(bytes(raw_count).decode("utf-8"))
                    start_idx = safe_offset + 1
                    end_idx = min(total, safe_offset + safe_limit)
                    for i in range(start_idx, end_idx + 1):
                        img_raw = txn.get(f"image-{i:09d}".encode())
                        lbl_raw = txn.get(f"label-{i:09d}".encode())
                        if img_raw is None:
                            continue
                        img_bytes = bytes(img_raw)
                        label = bytes(lbl_raw).decode("utf-8") if lbl_raw else ""
                        arr = np.frombuffer(img_bytes, dtype=np.uint8)
                        decoded = cv2.imdecode(arr, cv2.IMREAD_UNCHANGED)
                        h, w, c = (0, 0, 0)
                        if decoded is not None:
                            h, w = int(decoded.shape[0]), int(decoded.shape[1])
                            c = int(decoded.shape[2]) if decoded.ndim == 3 else 1
                        samples.append(
                            {
                                "index": i,
                                "label": label,
                                "data_url": _encode_jpeg_data_url(img_bytes),
                                "width": w,
                                "height": h,
                                "channels": c,
                                "byte_size": len(img_bytes),
                            }
                        )
        finally:
            env.close()

        return {
            "path": str(lmdb_dir.relative_to(self.workspace)),
            "total": total,
            "offset": safe_offset,
            "limit": safe_limit,
            "samples": samples,
        }

    # ------------------------------------------------------------------
    # Offline Evaluation & Benchmarks
    # ------------------------------------------------------------------

    def evaluate(self, payload: dict[str, Any]) -> dict[str, Any]:
        normalization = str(payload.get("normalization", "none"))
        word_tok_raw = payload.get("word_tokenization")
        if isinstance(word_tok_raw, bool):
            word_tokenization = "whitespace" if word_tok_raw else None
        else:
            word_tokenization = str(word_tok_raw) if word_tok_raw else None
        include_diagnostics = bool(payload.get("include_diagnostics", True))
        stride = int(payload.get("stride", 4))

        ref_jsonl = payload.get("reference_jsonl")
        pred_jsonl = payload.get("predictions_jsonl")
        ref_path_raw = payload.get("reference_path")
        pred_path_raw = payload.get("predictions_path")

        with TemporaryDirectory(prefix="foundry-eval-") as tmpdir:
            tmp_root = Path(tmpdir)
            if ref_jsonl is not None:
                ref_path = tmp_root / "references.jsonl"
                ref_path.write_text(str(ref_jsonl), encoding="utf-8")
            elif ref_path_raw:
                ref_path = resolve_within(self.workspace, str(ref_path_raw))
                if not ref_path.is_file():
                    raise FileNotFoundError(f"Reference file not found: {ref_path_raw}")
            else:
                raise ValueError("Provide reference_jsonl or reference_path")

            if pred_jsonl is not None:
                pred_path = tmp_root / "predictions.jsonl"
                pred_path.write_text(str(pred_jsonl), encoding="utf-8")
            elif pred_path_raw:
                pred_path = resolve_within(self.workspace, str(pred_path_raw))
                if not pred_path.is_file():
                    raise FileNotFoundError(f"Predictions file not found: {pred_path_raw}")
            else:
                raise ValueError("Provide predictions_jsonl or predictions_path")

            report = evaluate_files(
                ref_path,
                pred_path,
                normalization=normalization,
                word_tokenization=word_tokenization,
            )

            diagnostics_out: dict[str, Any] | None = None
            if include_diagnostics:
                refs_map: dict[str, tuple[str, dict[str, Any]]] = {}
                preds_map: dict[str, str] = {}
                for line in ref_path.read_text(encoding="utf-8").splitlines():
                    if not line.strip():
                        continue
                    rec = json.loads(line)
                    refs_map[rec["id"]] = (rec["text"], rec.get("metadata", {}))
                for line in pred_path.read_text(encoding="utf-8").splitlines():
                    if not line.strip():
                        continue
                    rec = json.loads(line)
                    preds_map[rec["id"]] = rec["text"]

                strata = stratify_by_features(refs_map, preds_map, stride=stride)
                sample_diags: list[dict[str, Any]] = []
                for sid, (ref_text, meta) in list(refs_map.items())[:200]:
                    pred_text = preds_map[sid]
                    width_val = meta.get("width") if isinstance(meta, dict) else None
                    diag = diagnose_pair(
                        ref_text,
                        pred_text,
                        width=int(width_val) if width_val is not None else None,
                        stride=stride,
                    )
                    sample_diags.append(
                        {
                            "id": sid,
                            "reference": ref_text,
                            "prediction": pred_text,
                            "edit_distance": diag["edit_distance"],
                            "exact_match": diag["exact_match"],
                            "reference_profile": diag["reference_profile"].to_dict(),
                            "errors_by_feature": diag["errors_by_feature"],
                            "ctc_feasibility": diag["ctc_feasibility"],
                        }
                    )
                diagnostics_out = {
                    "strata": strata,
                    "samples": sample_diags,
                }

        return {
            "report": report,
            "diagnostics": diagnostics_out,
        }

    def list_benchmarks(self) -> dict[str, Any]:
        suites: list[dict[str, Any]] = []
        roots = [
            ("repo", self.repo_root / "benchmarks"),
            ("workspace", self.workspace / "benchmarks"),
        ]
        seen: set[Path] = set()
        for origin, bench_root in roots:
            if not bench_root.is_dir():
                continue
            for entry in sorted(bench_root.iterdir()):
                if not entry.is_dir():
                    continue
                resolved = entry.resolve()
                if resolved in seen:
                    continue
                seen.add(resolved)
                lock_file = entry / DEFAULT_LOCK
                manifest_file = entry / "manifest.json"
                if not lock_file.is_file() and not manifest_file.is_file():
                    continue

                info: dict[str, Any] = {
                    "id": entry.name,
                    "name": entry.name,
                    "origin": origin,
                    "path": f"benchmarks/{entry.name}",
                    "lock_path": f"benchmarks/{entry.name}/{DEFAULT_LOCK}"
                    if lock_file.is_file()
                    else None,
                    "has_lock": lock_file.is_file(),
                    "has_manifest": manifest_file.is_file(),
                }
                meta_path = lock_file if lock_file.is_file() else manifest_file
                try:
                    meta = json.loads(meta_path.read_text(encoding="utf-8"))
                    info["release_id"] = meta.get("release_id")
                    info["data_kind"] = meta.get("data_kind")
                    info["runs"] = meta.get("runs", [])
                    if isinstance(meta.get("documents"), list):
                        info["splits"] = sorted(
                            {str(d.get("split")) for d in meta["documents"] if d.get("split")}
                        )
                    elif isinstance(meta.get("splits"), dict):
                        info["splits"] = sorted(meta["splits"].keys())
                    else:
                        info["splits"] = ["test"]
                    if isinstance(meta.get("references"), dict):
                        info["reference_count"] = meta["references"].get("count")
                except Exception:
                    pass
                suites.append(info)
        return {"suites": suites}

    def _resolve_benchmark_lock(self, payload: dict[str, Any]) -> Path:
        suite_name = payload.get("suite")
        lock_path_raw = payload.get("lock_path")
        allowed_roots = [self.repo_root / "benchmarks", self.workspace]

        if suite_name:
            name = str(suite_name).strip()
            if "/" in name or "\\" in name or ".." in name:
                raise PathConfinementError(f"Invalid benchmark suite name: {name!r}")
            for root in (self.repo_root / "benchmarks", self.workspace / "benchmarks"):
                candidate = (root / name / DEFAULT_LOCK).resolve()
                if candidate.is_file() and candidate.is_relative_to(root.resolve()):
                    return candidate
            raise FileNotFoundError(f"Benchmark suite {name!r} not found")

        if lock_path_raw:
            raw = str(lock_path_raw).strip()
            for root in (self.repo_root, self.workspace):
                try:
                    candidate = resolve_within(root, raw)
                except PathConfinementError:
                    continue
                if (
                    any(
                        candidate.is_relative_to(allowed.resolve())
                        for allowed in allowed_roots
                        if allowed.exists()
                    )
                    and candidate.is_file()
                ):
                    return candidate
            raise PathConfinementError(
                f"Benchmark lock path must live inside benchmarks/ or workspace: {raw!r}"
            )

        raise ValueError("Provide either suite or lock_path")

    def compare_benchmark(self, payload: dict[str, Any]) -> dict[str, Any]:
        lock_file = self._resolve_benchmark_lock(payload)
        splits = payload.get("splits") or ["test"]
        if not isinstance(splits, list):
            raise ValueError("splits must be a list of split names")

        bootstrap: dict[str, Any] | None = None
        replicates = int(payload.get("bootstrap_replicates", 0))
        if replicates != 0:
            bootstrap = {
                "replicates": replicates,
                "seed": int(payload.get("bootstrap_seed", 0)),
                "cluster": str(payload.get("bootstrap_cluster", "source_group")),
                "confidence": float(payload.get("bootstrap_confidence", 0.95)),
            }

        report = benchmark_compare(
            lock_file,
            splits=[str(s) for s in splits],
            baseline=payload.get("baseline") or None,
            normalization=str(payload.get("normalization", "none")),
            word_tokenization=payload.get("word_tokenization") or None,
            bootstrap=bootstrap,
        )
        return {
            "report": report,
            "markdown": format_comparison_markdown(report),
        }

    # ------------------------------------------------------------------
    # Doc-Synth -> OCR Foundry line crop export
    # ------------------------------------------------------------------

    def export_doc_synth_to_foundry(self, payload: dict[str, Any]) -> dict[str, Any]:
        source_rel = payload.get("source_dir") or "doc_synth"
        output_rel = payload.get("output_dir") or "doc_synth_lines"
        image_source = str(payload.get("image_source", "captured")).strip().lower()
        if image_source not in {"captured", "clean"}:
            raise ValueError("image_source must be 'captured' or 'clean'")

        include_ignored = bool(payload.get("include_ignored", False))
        overwrite = bool(payload.get("overwrite", False))
        padding = max(0, min(32, int(payload.get("padding", 2))))
        norm_cfg = _parse_normalizer(payload.get("normalizer", "none"))

        source_dir = resolve_within(self.workspace, str(source_rel))
        if not source_dir.is_dir():
            raise FileNotFoundError(f"Doc-synth directory not found: {source_rel}")
        output_dir = resolve_within(self.workspace, str(output_rel), allow_root=False)
        replace_output = output_dir.exists() and any(output_dir.iterdir())
        if replace_output:
            if not overwrite:
                raise FileExistsError(
                    f"Output directory already exists and is non-empty: {output_dir}"
                )
            if source_dir.is_relative_to(output_dir) or output_dir.is_relative_to(source_dir):
                raise PathConfinementError("Overwriting export output requires disjoint directories")

        annotation_files: list[Path] = []
        meta_file = source_dir / "metadata.json"
        if meta_file.is_file():
            meta = json.loads(meta_file.read_text(encoding="utf-8"))
            for page_entry in meta.get("pages", []):
                ann_rel = page_entry.get("annotation_path")
                if ann_rel:
                    ann_path = resolve_within(source_dir, str(ann_rel))
                    if ann_path.is_file():
                        annotation_files.append(ann_path)

        if not annotation_files:
            ann_dir = source_dir / "annotations"
            if ann_dir.is_dir():
                annotation_files = sorted(ann_dir.glob("*.json"))

        if not annotation_files:
            raise FileNotFoundError(f"No doc-synth annotation files found under {source_rel}")

        annotations: list[tuple[str, dict[str, Any]]] = []
        for ann_path in annotation_files:
            ann = json.loads(ann_path.read_text(encoding="utf-8"))
            page_id = str(ann.get("id") or ann_path.stem)
            if page_id in {".", ".."} or any(
                ch in '/\\:*?"<>|' or ord(ch) < 32 or 127 <= ord(ch) <= 159 for ch in page_id
            ):
                raise PathConfinementError("Annotation page ID must be a single filename component")
            annotations.append((page_id, ann))

        if replace_output:
            if resolve_within(self.workspace, output_dir, allow_root=False) != output_dir:
                raise PathConfinementError("Export output directory changed during validation")
            shutil.rmtree(output_dir)

        split_counts: dict[str, int] = {}
        exported_count = 0
        skipped_count = 0
        sample_labels: list[dict[str, Any]] = []

        open_files: dict[str, tuple[Any, Any]] = {}
        try:
            for page_id, ann in annotations:
                split = str(ann.get("split") or "train")
                if split not in {"train", "val", "test"}:
                    split = "train"

                img_candidates: list[str] = []
                if image_source == "clean":
                    if ann.get("clean_image"):
                        img_candidates.append(str(ann["clean_image"]))
                    img_candidates.extend(
                        [
                            f"clean/{page_id}.png",
                            f"images/{page_id}_clean.png",
                        ]
                    )
                else:
                    if ann.get("captured_image"):
                        img_candidates.append(str(ann["captured_image"]))
                    img_candidates.append(f"images/{page_id}.png")

                img_path: Path | None = None
                for cand in img_candidates:
                    try:
                        resolved_cand = resolve_within(source_dir, cand)
                    except PathConfinementError:
                        continue
                    if resolved_cand.is_file():
                        img_path = resolved_cand
                        break

                if img_path is None:
                    skipped_count += len(ann.get("lines", []))
                    continue

                page_img = cv2.imread(str(img_path), cv2.IMREAD_COLOR)
                if page_img is None:
                    skipped_count += len(ann.get("lines", []))
                    continue
                page_h, page_w = page_img.shape[:2]

                split_dir = output_dir / split
                images_dir = split_dir / "images"
                if split not in open_files:
                    if resolve_within(self.workspace, images_dir, allow_root=False) != images_dir:
                        raise PathConfinementError(
                            "Export images directory resolves to another path"
                        )
                    images_dir.mkdir(parents=True, exist_ok=True)
                    lf = (split_dir / "labels.txt").open("w", encoding="utf-8")
                    mf = (split_dir / "metadata.jsonl").open("w", encoding="utf-8")
                    open_files[split] = (lf, mf)
                    split_counts[split] = 0

                labels_fh, meta_fh = open_files[split]

                for line_idx, line in enumerate(ann.get("lines", [])):
                    raw_text = str(line.get("text") or "")
                    text = normalize(raw_text, norm_cfg).replace("\t", " ").strip()
                    if not text:
                        skipped_count += 1
                        continue
                    if not include_ignored and (line.get("ignore") or line.get("visible") is False):
                        skipped_count += 1
                        continue

                    poly = line.get("polygon")
                    bbox = line.get("bbox")
                    if isinstance(poly, list) and len(poly) >= 3:
                        xs = [float(pt[0]) for pt in poly]
                        ys = [float(pt[1]) for pt in poly]
                        x1 = max(0, int(np.floor(min(xs))) - padding)
                        y1 = max(0, int(np.floor(min(ys))) - padding)
                        x2 = min(page_w, int(np.ceil(max(xs))) + padding)
                        y2 = min(page_h, int(np.ceil(max(ys))) + padding)
                    elif isinstance(bbox, list) and len(bbox) == 4:
                        bx, by, bw, bh = (float(v) for v in bbox)
                        x1 = max(0, int(np.floor(bx)) - padding)
                        y1 = max(0, int(np.floor(by)) - padding)
                        x2 = min(page_w, int(np.ceil(bx + bw)) + padding)
                        y2 = min(page_h, int(np.ceil(by + bh)) + padding)
                    else:
                        skipped_count += 1
                        continue

                    if x2 <= x1 or y2 <= y1:
                        skipped_count += 1
                        continue

                    crop = page_img[y1:y2, x1:x2]
                    if crop.size == 0:
                        skipped_count += 1
                        continue

                    split_counts[split] += 1
                    exported_count += 1
                    crop_name = f"{page_id}_{line_idx:04d}.png"
                    crop_path = resolve_within(
                        self.workspace, images_dir / crop_name, allow_root=False
                    )
                    if not crop_path.is_relative_to(images_dir) or crop_path == images_dir:
                        raise PathConfinementError(
                            "Line crop resolves outside its split images directory"
                        )
                    ok = cv2.imwrite(str(crop_path), crop)
                    if not ok:
                        raise RuntimeError(f"Failed to write line crop: {crop_path}")

                    labels_fh.write(f"{crop_name}\t{text}\n")
                    record = {
                        "image": crop_name,
                        "text": text,
                        "width": int(crop.shape[1]),
                        "height": int(crop.shape[0]),
                        "split": split,
                        "source_page": page_id,
                        "line_id": line.get("id"),
                        "language": line.get("language"),
                        "image_source": image_source,
                        "bbox": [x1, y1, x2 - x1, y2 - y1],
                    }
                    meta_fh.write(json.dumps(record, ensure_ascii=False) + "\n")
                    if len(sample_labels) < 10:
                        sample_labels.append({"image": f"{split}/images/{crop_name}", "text": text})
        finally:
            for labels_fh, meta_fh in open_files.values():
                labels_fh.close()
                meta_fh.close()

        return {
            "output_dir": str(output_dir.relative_to(self.workspace)),
            "exported_count": exported_count,
            "skipped_count": skipped_count,
            "splits": split_counts,
            "sample_labels": sample_labels,
        }
