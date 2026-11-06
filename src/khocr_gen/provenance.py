"""Shared provenance, font licensing, run manifests, and execution metadata.

Extracts duplicated metadata and provenance sidecar record construction
between serial and parallel workers, caches font hashes and embedded
license name records (nameID 13/14), captures runtime software versions,
and persists run manifests with recipe identity.
"""

from __future__ import annotations

import datetime
import hashlib
import json
import logging
import sys
import unicodedata
from pathlib import Path
from typing import Any

import cv2
import fontTools
import numpy as np
import PIL
from fontTools.ttLib import TTFont
from PIL import features

from . import __version__
from . import _rust_accel as _ra
from .corpus import CorpusItem

_LOGGER = logging.getLogger("khocr_gen.provenance")

# Process-level immutable caches
_FONT_INFO_CACHE: dict[tuple[str, int], dict[str, Any]] = {}
_RUNTIME_VERSIONS_CACHE: dict[str, Any] | None = None

RIGHTS_DISCLAIMER = (
    "Embedded font name table entries (nameID 13/14) are reproduced verbatim "
    "from font binaries and do not constitute independent rights verification "
    "or legal clearance."
)


def extract_font_license_records(path: str | Path, face_index: int = 0) -> tuple[str | None, str | None]:
    """Read OpenType name table nameID 13 (license description) and 14 (license URL).

    Returns ``(license_description, license_url)``, with ``None`` for missing or unreadable records.
    Embedded claims are never rights verification.
    """

    desc: str | None = None
    url: str | None = None
    try:
        with TTFont(str(path), fontNumber=face_index, lazy=True) as tt:
            name_table = tt.get("name")
            if name_table is not None:
                for rec in name_table.names:
                    if rec.nameID == 13 and desc is None:
                        try:
                            desc = rec.toUnicode()
                        except Exception:
                            desc = rec.string.decode("latin1", errors="replace")
                    elif rec.nameID == 14 and url is None:
                        try:
                            url = rec.toUnicode()
                        except Exception:
                            url = rec.string.decode("latin1", errors="replace")
                    if desc is not None and url is not None:
                        break
    except Exception as exc:
        _LOGGER.debug("Could not inspect name table for font %s: %s", path, exc)
        return None, None

    return desc, url


def compute_file_sha256(path: str | Path) -> str:
    """Compute and return the hex SHA-256 digest of *path*."""
    digest = hashlib.sha256()
    with Path(path).open("rb") as f:
        for chunk in iter(lambda: f.read(65536), b""):
            digest.update(chunk)
    return digest.hexdigest()


def get_font_info(font_path: str | Path, face_index: int = 0) -> dict[str, Any]:
    """Return cached metadata for *font_path* including SHA-256 and embedded license records."""
    resolved = str(Path(font_path).resolve())
    key = (resolved, face_index)
    cached = _FONT_INFO_CACHE.get(key)
    if cached is not None:
        return cached if cached["path"] == str(font_path) else {**cached, "path": str(font_path)}

    sha256 = compute_file_sha256(resolved)
    lic_13, lic_14 = extract_font_license_records(resolved, face_index)

    info: dict[str, Any] = {
        "path": str(font_path),
        "resolved_path": resolved,
        "face_index": face_index,
        "sha256": sha256,
        "license_13": lic_13,
        "license_14": lic_14,
        "license_description": lic_13,
        "license_url": lic_14,
    }
    _FONT_INFO_CACHE[key] = info
    return info


def get_font_sha256(font_path: str | Path) -> str:
    """Compute and cache the SHA-256 hash of a font file."""
    return str(get_font_info(font_path)["sha256"])


def get_runtime_versions() -> dict[str, Any]:
    """Collect available runtime dependency versions once per process."""
    global _RUNTIME_VERSIONS_CACHE
    if _RUNTIME_VERSIONS_CACHE is not None:
        return _RUNTIME_VERSIONS_CACHE

    freetype_ver = features.version("freetype2")
    raqm_ver = features.version("raqm")
    harfbuzz_ver = features.version("harfbuzz")
    fribidi_ver = features.version("fribidi")

    versions: dict[str, Any] = {
        "khocr_gen": __version__,
        "python": sys.version.split()[0],
        "pillow": PIL.__version__,
        "unicode": unicodedata.unidata_version,
        "freetype": freetype_ver,
        "raqm": raqm_ver,
        "harfbuzz": harfbuzz_ver,
        "fribidi": fribidi_ver,
        "opencv": cv2.__version__,
        "numpy": np.__version__,
        "fonttools": fontTools.__version__,
        "rust_accel_available": _ra.HAS_RUST_ACCEL,
        "rust_accel_version": getattr(_ra._native, "__version__", None) if _ra.HAS_RUST_ACCEL else None,
    }
    _RUNTIME_VERSIONS_CACHE = versions
    return versions


def compute_recipe_sha256(recipe_dict: dict[str, Any]) -> str:
    """Compute a canonical configuration SHA-256 (recipe identity, not code revision)."""
    canonical_json = json.dumps(
        recipe_dict,
        sort_keys=True,
        separators=(",", ":"),
        ensure_ascii=True,
        default=str,
    )
    return hashlib.sha256(canonical_json.encode("utf-8")).hexdigest()


def build_sample_records(
    *,
    img_filename: str,
    text: str | CorpusItem,
    width: int,
    height: int,
    split_name: str,
    meta: dict[str, Any],
    default_language: str,
) -> tuple[dict[str, Any], dict[str, Any] | None]:
    """Assemble execution metadata record and optional provenance sidecar row.

    - ``metadata_record``: comprehensive technical execution record for ``metadata.jsonl``.
    - ``provenance_row``: source manifest identity and attributes for ``provenance.jsonl``
      (``None`` when *text* is a plain string rather than a :class:`CorpusItem`).
    """
    primary_font = meta.get("font")
    primary_sha = get_font_sha256(primary_font) if primary_font else None

    # Collect all used fonts (clean, decorated, cluster fallback, mixed, positioned)
    fonts_used = meta.get("fonts")
    if not fonts_used and primary_font:
        fonts_used = [primary_font]
    elif not fonts_used:
        fonts_used = []

    used_font_records: list[dict[str, Any]] = []
    seen_paths: set[str] = set()
    for fpath in fonts_used:
        if fpath and fpath not in seen_paths:
            seen_paths.add(fpath)
            used_font_records.append(get_font_info(fpath))

    metadata_record: dict[str, Any] = {
        "image": img_filename,
        "text": str(text),
        "width": int(width),
        "height": int(height),
        "font": primary_font,
        "font_size": meta.get("font_size"),
        "decorations": meta.get("decorations"),
        "language": getattr(text, "language", None) or default_language,
        "augmentation": meta.get("augmentation"),
        "augmentation_intensity": meta.get("augmentation_intensity"),
        "augmentation_reason": meta.get("augmentation_reason"),
        "text_height": meta.get("text_height"),
        "font_sha256": primary_sha,
        "runtime_version": __version__,
    }

    if used_font_records:
        metadata_record["fonts"] = [rec["path"] for rec in used_font_records]
        metadata_record["used_fonts"] = used_font_records

    prov_row: dict[str, Any] | None = None

    if isinstance(text, CorpusItem):
        if text.source_id is not None:
            metadata_record["source_id"] = text.source_id
        if text.source_group is not None:
            metadata_record["source_group"] = text.source_group
        if text.language is not None:
            metadata_record["language"] = text.language

        for field_name in (
            "script",
            "domain",
            "source_uri",
            "license",
            "retrieved_at",
            "source_sha256",
            "normalization_policy",
            "consent_or_restrictions",
        ):
            val = getattr(text, field_name, None)
            if val is not None:
                metadata_record[field_name] = val

        raw_t = getattr(text, "raw_text", None)
        if raw_t is not None and raw_t != str(text):
            metadata_record["original_text"] = raw_t

        prov_row = {
            "image": img_filename,
            "source_id": text.source_id,
            "source_group": text.source_group,
            "language": text.language,
            "split": split_name,
        }
        for field_name in (
            "script",
            "domain",
            "source_uri",
            "license",
            "retrieved_at",
            "source_sha256",
            "normalization_policy",
            "consent_or_restrictions",
        ):
            val = getattr(text, field_name, None)
            if val is not None:
                prov_row[field_name] = val

    return metadata_record, prov_row


def record_run_manifest(
    output_dir: str | Path,
    *,
    config: Any,
    invocation_overrides: dict[str, Any] | None = None,
    available_fonts: list[dict[str, Any]] | None = None,
    used_font_paths: list[str] | None = None,
    ingestion: dict[str, Any] | None = None,
    outcomes: dict[str, Any] | None = None,
    split_name: str | None = None,
) -> dict[str, Any]:
    """Persist an append-safe run record into ``run_manifest.jsonl`` under *output_dir*."""
    out_path = Path(output_dir)
    out_path.mkdir(parents=True, exist_ok=True)
    manifest_file = out_path / "run_manifest.jsonl"

    cfg_dict = config.to_dict() if hasattr(config, "to_dict") else dict(config)
    overrides = dict(invocation_overrides or {})

    effective_recipe: dict[str, Any] = {
        "config": cfg_dict,
        "overrides": overrides,
    }
    recipe_sha = compute_recipe_sha256(effective_recipe)

    sampling_policy: dict[str, Any] = {
        "font_mode": overrides.get("font_mode", getattr(config, "font_mode", "random")),
        "copies": overrides.get("copies", getattr(config, "copies", 3)),
        "min_length": overrides.get("min_length", getattr(config, "min_length", 1)),
        "max_length": overrides.get("max_length", getattr(config, "max_length", 260)),
        "max_lines": overrides.get("max_lines", getattr(config, "max_lines", 0)),
        "oversample_rare_chars": overrides.get("oversample_rare_chars", bool(overrides.get("rare_chars"))),
        "rare_char_percentile": overrides.get("rare_char_percentile", getattr(config, "rare_char_percentile", 5.0)),
        "rare_char_multiplier": overrides.get("rare_char_multiplier", getattr(config, "rare_char_multiplier", 3.0)),
        "clean_prob": getattr(config, "clean_prob", 0.0),
        "split_seed": overrides.get("split_seed", getattr(config, "seed", 42)),
        "split_grouping": overrides.get("split_grouping", "source_group_or_exact_text"),
        "seed_scope_note": (
            "split_seed controls deterministic train/val/test corpus partitioning; "
            "worker image generation uses independent worker-seeded PRNG and does not "
            "promise identical image outputs across multiprocessing worker configurations."
        ),
    }

    record: dict[str, Any] = {
        "timestamp": datetime.datetime.now(datetime.UTC).isoformat(),
        "recipe_sha256": recipe_sha,
        "package_version": __version__,
        "runtime": get_runtime_versions(),
        "sampling_policy": sampling_policy,
        "config": cfg_dict,
        "overrides": overrides,
        "rights_disclaimer": RIGHTS_DISCLAIMER,
    }
    if split_name is not None:
        record["split"] = split_name
    record["available_fonts"] = available_fonts or []
    record["used_fonts"] = [get_font_info(path) for path in used_font_paths or []]
    record["ingestion"] = ingestion or {}
    record["outcomes"] = outcomes or {}

    line = json.dumps(record, ensure_ascii=False, default=str) + "\n"
    with manifest_file.open("a", encoding="utf-8") as f:
        f.write(line)

    return record
