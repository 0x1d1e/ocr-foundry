"""Regression tests for deterministic per-sample rendering reproducibility across worker counts."""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from ocr_foundry.config import GenerationConfig
from ocr_foundry.data_generator import DatasetGenerator
from ocr_foundry.parallel import derive_sample_seed, seed_sample_generators

_FONTS_DIR = Path(__file__).resolve().parent.parent / "fonts"
_HAS_REAL_FONTS = (_FONTS_DIR / "khmer").is_dir() and any((_FONTS_DIR / "khmer").iterdir())


class TestDeriveSampleSeed:
    """Unit tests for the stable 64-bit per-sample seed derivation function."""

    def test_deterministic(self) -> None:
        s1 = derive_sample_seed(42, 0, "train_000000")
        s2 = derive_sample_seed(42, 0, "train_000000")
        assert s1 == s2
        assert isinstance(s1, int)
        assert s1 >= 0

    def test_distinct_master_seed(self) -> None:
        s1 = derive_sample_seed(42, 0, "train_000000")
        s2 = derive_sample_seed(43, 0, "train_000000")
        assert s1 != s2

    def test_distinct_sample_index(self) -> None:
        s1 = derive_sample_seed(42, 0, "train_000000")
        s2 = derive_sample_seed(42, 1, "train_000000")
        assert s1 != s2

    def test_distinct_sample_id(self) -> None:
        s1 = derive_sample_seed(42, 0, "train_000000")
        s2 = derive_sample_seed(42, 0, "val_000000")
        assert s1 != s2

    def test_seed_sample_generators_none_noop(self) -> None:
        result = seed_sample_generators(None, 0, "train_000000")
        assert result is None

    def test_seed_sample_generators_active(self) -> None:
        result = seed_sample_generators(42, 5, "train_000005")
        assert isinstance(result, int)
        assert result == derive_sample_seed(42, 5, "train_000005")


@pytest.mark.skipif(not _HAS_REAL_FONTS, reason="real fonts not available")
class TestParallelWorkerReproducibility:
    """Integration tests verifying byte-identical outputs regardless of worker count."""

    def test_workers_1_vs_workers_4_byte_identical(self, tmp_path: Path) -> None:
        corpus_path = tmp_path / "corpus.txt"
        corpus_path.write_text(
            "សួស្តី ពិភពលោក\n"
            "Hello world OCR test\n"
            "កម្ពុជា ប្រទេសខ្ញុំ\n"
            "Sample text line 1234\n"
            "អក្សរសិល្ប៍ ខ្មែរ\n"
            "Testing line generation reproducibility\n",
            encoding="utf-8",
        )

        out_w1 = tmp_path / "out_w1"
        out_w4 = tmp_path / "out_w4"

        cfg1 = GenerationConfig(
            fonts_dir=str(_FONTS_DIR),
            seed=42,
            copies=2,
            record_metadata=True,
            min_length=1,
        )
        gen1 = DatasetGenerator(cfg1)
        gen1.generate_split(corpus_path, out_w1, "train", workers=1, retry_limit=5)

        cfg4 = GenerationConfig(
            fonts_dir=str(_FONTS_DIR),
            seed=42,
            copies=2,
            record_metadata=True,
            min_length=1,
        )
        gen4 = DatasetGenerator(cfg4)
        gen4.generate_split(corpus_path, out_w4, "train", workers=4, retry_limit=5)

        # 1. Labels file must be byte-identical
        labels1 = (out_w1 / "labels.txt").read_bytes()
        labels4 = (out_w4 / "labels.txt").read_bytes()
        assert labels1 == labels4, "labels.txt differed between workers=1 and workers=4"

        # 2. Metadata file must be byte-identical
        meta1 = (out_w1 / "metadata.jsonl").read_bytes()
        meta4 = (out_w4 / "metadata.jsonl").read_bytes()
        assert meta1 == meta4, "metadata.jsonl differed between workers=1 and workers=4"

        # 3. Every single image file must be byte-identical
        imgs1 = sorted((out_w1 / "images").iterdir())
        imgs4 = sorted((out_w4 / "images").iterdir())
        assert len(imgs1) == len(imgs4) and len(imgs1) > 0

        for f1, f4 in zip(imgs1, imgs4, strict=True):
            assert f1.name == f4.name
            b1 = f1.read_bytes()
            b4 = f4.read_bytes()
            assert b1 == b4, f"Image {f1.name} differs between workers=1 and workers=4"

    def test_jsonl_provenance_byte_identical_across_workers(self, tmp_path: Path) -> None:
        corpus_path = tmp_path / "corpus.jsonl"
        items = [
            {"text": "សួស្តី ពិភពលោក", "source_id": "doc1/0", "source_group": "groupA"},
            {"text": "Hello world provenance", "source_id": "doc1/1", "source_group": "groupA"},
            {"text": "កម្ពុជា ប្រទេសខ្ញុំ", "source_id": "doc2/0", "source_group": "groupB"},
            {"text": "Line with rare character ឦ", "source_id": "doc2/1", "source_group": "groupB"},
        ]
        corpus_path.write_text(
            "\n".join(json.dumps(item, ensure_ascii=False) for item in items) + "\n",
            encoding="utf-8",
        )

        out_w1 = tmp_path / "prov_w1"
        out_w3 = tmp_path / "prov_w3"

        cfg1 = GenerationConfig(
            fonts_dir=str(_FONTS_DIR),
            seed=77,
            copies=1,
            record_metadata=True,
            min_length=1,
        )
        DatasetGenerator(cfg1).generate_split(corpus_path, out_w1, "train", workers=1)

        cfg3 = GenerationConfig(
            fonts_dir=str(_FONTS_DIR),
            seed=77,
            copies=1,
            record_metadata=True,
            min_length=1,
        )
        DatasetGenerator(cfg3).generate_split(corpus_path, out_w3, "train", workers=3)

        prov1 = (out_w1 / "provenance.jsonl").read_bytes()
        prov3 = (out_w3 / "provenance.jsonl").read_bytes()
        assert prov1 == prov3, "provenance.jsonl differed between workers=1 and workers=3"

        labels1 = (out_w1 / "labels.txt").read_bytes()
        labels3 = (out_w3 / "labels.txt").read_bytes()
        assert labels1 == labels3

    def test_variable_height_reproducibility(self, tmp_path: Path) -> None:
        corpus_path = tmp_path / "corpus.txt"
        corpus_path.write_text(
            "Sample text for variable height\n"
            "Another line with different glyphs\n"
            "Testing bucketed distribution\n",
            encoding="utf-8",
        )

        out_w1 = tmp_path / "var_w1"
        out_w2 = tmp_path / "var_w2"

        cfg1 = GenerationConfig(
            fonts_dir=str(_FONTS_DIR),
            seed=101,
            copies=2,
            line_height_mode="variable",
            min_line_height=32,
            max_line_height=64,
            line_height_step=8,
            record_metadata=True,
            min_length=1,
        )
        DatasetGenerator(cfg1).generate_split(corpus_path, out_w1, "train", workers=1)

        cfg2 = GenerationConfig(
            fonts_dir=str(_FONTS_DIR),
            seed=101,
            copies=2,
            line_height_mode="variable",
            min_line_height=32,
            max_line_height=64,
            line_height_step=8,
            record_metadata=True,
            min_length=1,
        )
        DatasetGenerator(cfg2).generate_split(corpus_path, out_w2, "train", workers=2)

        meta1 = (out_w1 / "metadata.jsonl").read_text(encoding="utf-8").splitlines()
        meta2 = (out_w2 / "metadata.jsonl").read_text(encoding="utf-8").splitlines()
        assert meta1 == meta2

        imgs1 = sorted((out_w1 / "images").iterdir())
        imgs2 = sorted((out_w2 / "images").iterdir())
        for f1, f2 in zip(imgs1, imgs2, strict=True):
            assert f1.read_bytes() == f2.read_bytes()

    def test_different_seeds_produce_different_images(self, tmp_path: Path) -> None:
        corpus_path = tmp_path / "corpus.txt"
        corpus_path.write_text("Hello deterministic world\n", encoding="utf-8")

        out_a = tmp_path / "seed_a"
        out_b = tmp_path / "seed_b"

        cfg_a = GenerationConfig(fonts_dir=str(_FONTS_DIR), seed=42, copies=1, min_length=1)
        DatasetGenerator(cfg_a).generate_split(corpus_path, out_a, "train", workers=1)

        cfg_b = GenerationConfig(fonts_dir=str(_FONTS_DIR), seed=999, copies=1, min_length=1)
        DatasetGenerator(cfg_b).generate_split(corpus_path, out_b, "train", workers=1)

        img_a = next((out_a / "images").iterdir()).read_bytes()
        img_b = next((out_b / "images").iterdir()).read_bytes()
        # Different seeds select different fonts/padding/augmentations
        assert img_a != img_b
