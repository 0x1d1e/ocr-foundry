"""Run-level provenance, font licensing and shared serial/worker metadata."""

from __future__ import annotations

import hashlib
import json
from pathlib import Path
from typing import Any

import pytest
from fontTools.ttLib import TTFont
from PIL import features

from ocr_foundry import __version__, _rust_accel
from ocr_foundry.config import GenerationConfig
from ocr_foundry.corpus import CorpusItem
from ocr_foundry.data_generator import DatasetGenerator
from ocr_foundry.normalizer import NormalizerConfig
from ocr_foundry.parallel import _init_render_worker, _render_sample_batch
from ocr_foundry.provenance import (
    build_sample_records,
    compute_recipe_sha256,
    extract_font_license_records,
    get_font_info,
    get_runtime_versions,
    record_run_manifest,
)


def _resolve_times_font() -> Path:
    p = Path(__file__).resolve().parent.parent / "fonts" / "english" / "times.ttf"
    if p.is_file():
        return p
    for cand in [
        Path("/usr/share/fonts/noto/NotoSans-Regular.ttf"),
        Path("/usr/share/fonts/truetype/noto/NotoSans-Regular.ttf"),
    ]:
        if cand.is_file():
            return cand
    return p


_FONT = _resolve_times_font()


def _rows(path: Path) -> list[dict]:
    return [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines()]


def _generator(tmp_path: Path, **kwargs) -> DatasetGenerator:
    if not _FONT.is_file():
        pytest.skip("Times fixture font unavailable")
    fonts = tmp_path / "fonts"
    fonts.mkdir(exist_ok=True)
    (fonts / _FONT.name).symlink_to(_FONT)
    return DatasetGenerator(GenerationConfig(
        fonts_dir=str(fonts), language="en", clean_prob=1,
        normalizer=NormalizerConfig(policy="nfc"), **kwargs,
    ))


def test_recipe_hash_is_canonical_configuration_identity(tmp_path):
    cfg = GenerationConfig()
    first = record_run_manifest(tmp_path, config=cfg, invocation_overrides={"copies": 1, "workers": 2})
    second = record_run_manifest(tmp_path, config=cfg, invocation_overrides={"workers": 2, "copies": 1})
    assert first["recipe_sha256"] == second["recipe_sha256"]
    assert first["recipe_sha256"] == compute_recipe_sha256({
        "config": cfg.to_dict(), "overrides": {"copies": 1, "workers": 2},
    })
    changed = record_run_manifest(tmp_path, config=cfg, invocation_overrides={"copies": 2, "workers": 2})
    assert changed["recipe_sha256"] != first["recipe_sha256"]
    assert _rows(tmp_path / "run_manifest.jsonl") == [first, second, changed]
    assert first["package_version"] == __version__
    assert first["available_fonts"] == first["used_fonts"] == []


def test_runtime_versions_come_from_loaded_dependencies():
    runtime = get_runtime_versions()
    assert runtime["freetype"] == features.version("freetype2")
    assert runtime["raqm"] == features.version("raqm")
    assert runtime["harfbuzz"] == features.version("harfbuzz")
    assert runtime["fribidi"] == features.version("fribidi")
    assert runtime["rust_accel_available"] is _rust_accel.HAS_RUST_ACCEL
    expected_native = getattr(_rust_accel._native, "__version__", None) if _rust_accel.HAS_RUST_ACCEL else None
    assert runtime["rust_accel_version"] == expected_native


@pytest.mark.skipif(not _FONT.is_file(), reason="Times fixture font unavailable")
def test_embedded_font_license_records_and_absence(tmp_path):
    licensed = tmp_path / "licensed.ttf"
    missing = tmp_path / "missing.ttf"
    with TTFont(_FONT) as font:
        names = font["name"]
        names.names = [record for record in names.names if record.nameID not in {13, 14}]
        font.save(missing)
        names.setName("Fixture license text", 13, 3, 1, 0x409)
        names.setName("https://example.org/font-license", 14, 3, 1, 0x409)
        font.save(licensed)
    assert extract_font_license_records(missing) == (None, None)
    assert extract_font_license_records(licensed) == (
        "Fixture license text", "https://example.org/font-license",
    )
    info = get_font_info(licensed)
    assert info["sha256"] == hashlib.sha256(licensed.read_bytes()).hexdigest()
    assert info["license_description"] == "Fixture license text"
    record = record_run_manifest(tmp_path, config=GenerationConfig(), used_font_paths=[str(missing)])
    assert record["used_fonts"][0]["license_description"] is None
    assert record["used_fonts"][0]["license_url"] is None
    assert "do not constitute independent rights verification" in record["rights_disclaimer"]


def test_automatic_ingestion_counts_and_append_history(tmp_path):
    generator = _generator(tmp_path, record_metadata=False)
    corpus = tmp_path / "corpus.txt"
    corpus.write_text("Hello world\nx\n" + "L" * 40 + "\n\nbad\u2028line\n", encoding="utf-8")
    output = tmp_path / "data"
    options: dict[str, Any] = {"copies": 1, "workers": 1, "min_length": 5, "max_length": 30, "val_ratio": 0, "test_ratio": 0}
    assert generator.generate_dataset(corpus, output, **options) == {"train": 1}
    assert generator.generate_dataset(corpus, output, existing_mode="append", **options) == {"train": 1}
    roots = _rows(output / "run_manifest.jsonl")
    assert len(roots) == len(_rows(output / "train" / "run_manifest.jsonl")) == 2
    counts = roots[-1]["ingestion"]["corpus"]["counts"]
    assert {key: counts[key] for key in ("passing", "too_short", "too_long", "blank", "separator")} == {
        "passing": 1, "too_short": 1, "too_long": 1, "blank": 1, "separator": 1,
    }
    assert roots[-1]["ingestion"]["corpus"]["length_filters_applied"] is True
    assert roots[-1]["used_fonts"][0]["sha256"] == hashlib.sha256(_FONT.read_bytes()).hexdigest()
    assert not (output / "train" / "metadata.jsonl").exists()


def test_explicit_split_counts_and_empty_run_are_observed(tmp_path):
    generator = _generator(tmp_path, record_metadata=True)
    paths = []
    for split in ("train", "val", "test"):
        path = tmp_path / f"{split}.jsonl"
        path.write_text(
            '\n{"text":""}\n{"text":"   "}\n' + json.dumps({"text": "x", "source_id": split}) + "\n",
            encoding="utf-8",
        )
        paths.append(path)
    output = tmp_path / "data"
    counts = generator.generate_dataset(
        paths[0], output, val_file=paths[1], test_file=paths[2], copies=1, workers=1,
        min_length=50, max_length=100,
    )
    assert counts == {"train": 1, "val": 1, "test": 1}
    run = _rows(output / "run_manifest.jsonl")[0]
    for split in counts:
        ingestion = run["ingestion"][split]
        assert ingestion["path"] == str(tmp_path / f"{split}.jsonl")
        assert ingestion["length_filters_applied"] is False
        assert ingestion["counts"] == {"total": 3, "passing": 1, "blank": 1, "empty": 2, "malformed": 0}
        assert "too_short" not in ingestion["counts"]
    empty = tmp_path / "empty.jsonl"
    empty.write_text('\n{"text":""}\n', encoding="utf-8")
    empty_output = tmp_path / "empty"
    assert generator.generate_split(empty, empty_output, "empty", copies=1, workers=1) == 0
    empty_run = _rows(empty_output / "run_manifest.jsonl")[0]
    assert empty_run["outcomes"] == {"attempted": 0, "generated": 0, "failed_or_skipped": 0}
    assert empty_run["used_fonts"] == []


@pytest.mark.skipif(not _FONT.is_file(), reason="Times fixture font unavailable")
def test_shared_metadata_accounts_for_every_used_face(tmp_path):
    second = tmp_path / "other.ttf"
    second.symlink_to(_FONT)
    text = CorpusItem("Café", source_id="line", raw_text="Cafe\u0301")
    record, provenance = build_sample_records(
        img_filename="train.jpg", text=text, width=100, height=48, split_name="train",
        meta={"font": str(_FONT), "fonts": [str(_FONT), str(second), str(_FONT)]},
        default_language="en",
    )
    # Symlinks identify the same binary but keep both reported rendering paths.
    assert len(record["used_fonts"]) == 2
    assert all(font["sha256"] == record["font_sha256"] for font in record["used_fonts"])
    assert record["original_text"] == "Cafe\u0301"
    assert provenance is not None and "original_text" not in provenance


@pytest.mark.parametrize("record_metadata", [False, True])
def test_worker_reports_actual_faces_for_run_inventory(tmp_path, record_metadata):
    generator = _generator(tmp_path, record_metadata=record_metadata)
    _init_render_worker({
        **generator._cfg.to_dict(), "split_name": "train", "output_images_dir": str(tmp_path),
        "font_mode": "random", "retry_limit": 3,
    })
    result = _render_sample_batch([(0, "Hello world", None)])
    assert result[2] == 1
    metadata = json.loads(result[4][0])
    assert metadata["fonts"]
    if record_metadata:
        assert metadata["used_fonts"][0]["sha256"] == hashlib.sha256(_FONT.read_bytes()).hexdigest()
        assert metadata["runtime_version"] == __version__
