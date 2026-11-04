"""Provenance sidecar (provenance.jsonl) for JSONL corpora.

Covers: per-split rows that match generated image filenames; JSONL
source_id/source_group/language round-trip in the serial and parallel
generation paths; plain .txt corpora write no provenance.jsonl; zero-image
JSONL splits write an empty provenance.jsonl; reruns reproduce identical
provenance when sample order is identical.
"""

from __future__ import annotations

import json
import os
import subprocess
import sys
from pathlib import Path

import pytest

import khocr_gen.data_generator as dg
from khocr_gen.config import GenerationConfig
from khocr_gen.corpus import CorpusItem
from khocr_gen.data_generator import DatasetGenerator
from khocr_gen.parallel import _init_render_worker, _render_sample_batch
from khocr_gen.rendering import ImageRenderer

_FONTS_DIR = Path(__file__).resolve().parent.parent / "fonts"
_HAS_REAL_FONTS = (_FONTS_DIR / "khmer").is_dir() and any((_FONTS_DIR / "khmer").iterdir())

_RECORDS = [
    {"text": "Text number zero here", "source_id": "s0", "source_group": "doc-A", "language": "en"},
    {"text": "Text number one here", "source_id": "s1", "source_group": "doc-B", "language": "km"},
    {"text": "Text number two here", "source_id": "s2", "source_group": "doc-A", "language": "en"},
    {"text": "Text number three here", "source_id": "s3", "source_group": "doc-C", "language": "en"},
    {"text": "Text number four here", "source_id": "s4", "source_group": "doc-B", "language": "km"},
    {"text": "Text number five here", "source_id": "s5", "source_group": "doc-A", "language": "en"},
]


def _write_jsonl(path: Path, records: list[dict]) -> None:
    with path.open("w", encoding="utf-8") as f:
        for rec in records:
            f.write(json.dumps(rec) + "\n")


def _make_generator(tmp_path: Path, **overrides) -> DatasetGenerator:
    return DatasetGenerator(
        GenerationConfig(fonts_dir=str(_FONTS_DIR), record_metadata=True, **overrides)
    )


def _read_labels(output_dir: Path) -> dict[str, str]:
    labels: dict[str, str] = {}
    for line in (output_dir / "labels.txt").read_text(encoding="utf-8").splitlines():
        filename, _, text = line.partition("\t")
        labels[filename] = text
    return labels


def _read_provenance(output_dir: Path) -> list[dict] | None:
    path = output_dir / "provenance.jsonl"
    if not path.exists():
        return None
    return [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines()]


def _assert_provenance_matches_labels(
    output_dir: Path, expected_split: str, corpus_by_text: dict[str, dict]
) -> None:
    labels = _read_labels(output_dir)
    rows = _read_provenance(output_dir)
    assert rows is not None, "provenance.jsonl missing for JSONL corpus with record_metadata"
    assert len(rows) == len(labels), "provenance row count != generated image count"
    assert {row["image"] for row in rows} == set(labels), "provenance images != labels filenames"
    for row in rows:
        assert set(row) == {"image", "source_id", "source_group", "language", "split"}
        assert row["split"] == expected_split
        rec = corpus_by_text[labels[row["image"]]]
        assert row["source_id"] == rec["source_id"]
        assert row["source_group"] == rec["source_group"]
        assert row["language"] == rec["language"]


@pytest.mark.skipif(not _HAS_REAL_FONTS, reason="real fonts not available")
class TestJsonlProvenanceSerial:
    def test_provenance_rows_match_generated_images(self, tmp_path: Path) -> None:
        text_file = tmp_path / "lines.jsonl"
        _write_jsonl(text_file, _RECORDS)
        output_dir = tmp_path / "train"
        (output_dir / "images").mkdir(parents=True)

        generator = _make_generator(tmp_path)
        count = generator.generate_split(
            text_file=text_file,
            output_dir=output_dir,
            split_name="train",
            copies=2,
            workers=1,
        )
        assert count > 0
        corpus_by_text = {rec["text"]: rec for rec in _RECORDS}
        _assert_provenance_matches_labels(output_dir, "train", corpus_by_text)

        # metadata.jsonl is additive: one record per image with the pre-existing
        # fields; provenance lives only in the sidecar.
        meta = [
            json.loads(line)
            for line in (output_dir / "metadata.jsonl").read_text(encoding="utf-8").splitlines()
        ]
        assert len(meta) == count
        for record in meta:
            assert {"image", "text", "width", "height"} <= set(record)

    def test_missing_language_writes_null_key(self, tmp_path: Path) -> None:
        text_file = tmp_path / "lines.jsonl"
        _write_jsonl(text_file, [{"text": "No language recorded here", "source_id": "s0"}])
        output_dir = tmp_path / "train"
        (output_dir / "images").mkdir(parents=True)

        generator = _make_generator(tmp_path)
        count = generator.generate_split(
            text_file=text_file, output_dir=output_dir, split_name="val", copies=1, workers=1
        )
        assert count > 0
        rows = _read_provenance(output_dir)
        assert rows is not None and len(rows) == count
        for row in rows:
            assert row["language"] is None
            assert "language" in row

    def test_render_sample_batch_provenance_lines(self, tmp_path: Path) -> None:
        """Worker side: the parallel batch worker emits provenance lines
        mirroring metadata lines (no multiprocessing involved here)."""
        images_dir = tmp_path / "images"
        images_dir.mkdir()
        cfg = GenerationConfig(fonts_dir=str(_FONTS_DIR), record_metadata=True)
        _init_render_worker({
            **cfg.to_dict(),
            "split_name": "val",
            "output_images_dir": str(images_dir),
            "font_mode": "random",
            "retry_limit": 3,
            "record_metadata": True,
            "output_format": "jpg",
            "jpeg_quality": 90,
        })
        item = CorpusItem("Worker provenance here", source_id="s9", source_group="doc-W", language="fr")
        _labels, _attempted, success, _errors, meta_lines, prov_lines, _heights = _render_sample_batch(
            [(0, item, None)]
        )
        assert success == 1
        assert len(prov_lines) == 1
        row = json.loads(prov_lines[0])
        assert row == {
            "image": "val_000000.jpg",
            "source_id": "s9",
            "source_group": "doc-W",
            "language": "fr",
            "split": "val",
        }
        meta = json.loads(meta_lines[0])
        assert meta["image"] == row["image"]


@pytest.mark.skipif(not _HAS_REAL_FONTS, reason="real fonts not available")
class TestParallelProvenanceSubprocess:
    """End-to-end parallel path (real multiprocessing, run in a guarded
    subprocess to stay safe under pytest — forking the pytest process itself
    is unsafe)."""

    @staticmethod
    def _gen_script(tmp_path: Path, corpus_path: Path, output_dir: Path) -> Path:
        body = [
            "from khocr_gen.config import GenerationConfig",
            "from khocr_gen.data_generator import DatasetGenerator",
            f"cfg = GenerationConfig(fonts_dir={str(_FONTS_DIR)!r}, record_metadata=True)",
            "DatasetGenerator(cfg).generate_dataset(",
            f"    {str(corpus_path)!r},",
            f"    {str(output_dir)!r},",
            "    copies=1,",
            "    workers=2,",
            "    val_ratio=0.0,",
            "    test_ratio=0.0,",
            "    min_length=1,",
            "    max_length=1000,",
            ")",
        ]
        script = tmp_path / "gen_parallel_provenance.py"
        script.write_text(
            "def main():\n"
            + "\n".join("    " + line for line in body)
            + "\n\nif __name__ == \"__main__\":\n    main()\n",
            encoding="utf-8",
        )
        return script

    def test_workers_write_provenance_sidecar(self, tmp_path: Path) -> None:
        corpus_path = tmp_path / "corpus.jsonl"
        _write_jsonl(corpus_path, _RECORDS)
        output_dir = tmp_path / "data"

        script = self._gen_script(tmp_path, corpus_path, output_dir)
        env = os.environ.copy()
        env["KHOCR_GEN_MP_START_METHOD"] = "fork"
        repo_root = Path(__file__).resolve().parent.parent
        env["PYTHONPATH"] = str(repo_root / "src") + os.pathsep + env.get("PYTHONPATH", "")
        completed = subprocess.run(
            [sys.executable, str(script)],
            cwd=tmp_path,
            capture_output=True,
            text=True,
            timeout=180,
            env=env,
        )
        assert completed.returncode == 0, completed.stdout + completed.stderr

        corpus_by_text = {rec["text"]: rec for rec in _RECORDS}
        _assert_provenance_matches_labels(output_dir / "train", "train", corpus_by_text)


@pytest.mark.skipif(not _HAS_REAL_FONTS, reason="real fonts not available")
class TestPlainTxtNoProvenance:
    def test_txt_corpus_writes_metadata_but_no_provenance(self, tmp_path: Path) -> None:
        text_file = tmp_path / "lines.txt"
        text_file.write_text("Hello World\nAnother line here\n", encoding="utf-8")
        output_dir = tmp_path / "train"
        (output_dir / "images").mkdir(parents=True)

        generator = _make_generator(tmp_path)
        count = generator.generate_split(
            text_file=text_file, output_dir=output_dir, split_name="train", copies=2, workers=1
        )
        assert count > 0
        assert (output_dir / "metadata.jsonl").exists()
        assert not (output_dir / "provenance.jsonl").exists()


@pytest.mark.skipif(not _HAS_REAL_FONTS, reason="real fonts not available")
class TestZeroImageSplit:
    def test_zero_images_writes_empty_provenance_file(self, tmp_path: Path, monkeypatch) -> None:
        text_file = tmp_path / "lines.jsonl"
        _write_jsonl(text_file, [{"text": "Render failure here", "source_id": "s0", "source_group": "doc-Z"}])
        output_dir = tmp_path / "train"
        (output_dir / "images").mkdir(parents=True)

        monkeypatch.setattr(ImageRenderer, "render_with_one_augmentation", lambda *a, **k: None)

        generator = _make_generator(tmp_path)
        count = generator.generate_split(
            text_file=text_file, output_dir=output_dir, split_name="train", copies=1, workers=1
        )
        assert count == 0
        assert (output_dir / "provenance.jsonl").exists()
        assert _read_provenance(output_dir) == []
        assert (output_dir / "labels.txt").read_text(encoding="utf-8") == ""


@pytest.mark.skipif(not _HAS_REAL_FONTS, reason="real fonts not available")
class TestRerunReproducible:
    def test_rerun_reproduces_identical_provenance(self, tmp_path: Path, monkeypatch) -> None:
        # Pin sample order so image filenames map to the same sources across runs.
        monkeypatch.setattr(dg.random, "shuffle", lambda seq: None)

        text_file = tmp_path / "lines.jsonl"
        _write_jsonl(text_file, _RECORDS)

        runs: list[bytes] = []
        for run_dir in ("run-1", "run-2"):
            output_dir = tmp_path / run_dir / "train"
            (output_dir / "images").mkdir(parents=True)
            generator = _make_generator(tmp_path)
            generator.generate_split(
                text_file=text_file,
                output_dir=output_dir,
                split_name="train",
                copies=2,
                workers=1,
            )
            runs.append((output_dir / "provenance.jsonl").read_bytes())

        assert runs[0] == runs[1]
        rows = [json.loads(line) for line in runs[0].decode("utf-8").splitlines()]
        assert len(rows) == len({row["image"] for row in rows})


@pytest.mark.skipif(not _HAS_REAL_FONTS, reason="real fonts not available")
class TestGenerateDatasetPerSplitProvenance:
    def test_per_split_files_and_round_trip(self, tmp_path: Path) -> None:
        corpus_path = tmp_path / "corpus.jsonl"
        records = []
        for doc in range(6):
            for line in range(2):
                records.append({
                    "text": f"Doc {doc} line {line} content",
                    "source_id": f"d{doc}/l{line}",
                    "source_group": f"doc-{doc}",
                    "language": "en" if doc % 2 == 0 else "km",
                })
        _write_jsonl(corpus_path, records)
        corpus_by_text = {rec["text"]: rec for rec in records}

        output_dir = tmp_path / "data"
        generator = _make_generator(tmp_path)
        counts = generator.generate_dataset(
            corpus_path=corpus_path,
            output_dir=output_dir,
            copies=1,
            workers=1,
            val_ratio=0.25,
            test_ratio=0.25,
            min_length=1,
            max_length=1000,
        )
        assert counts["train"] > 0
        assert sum(counts.values()) == 12
        assert not list(output_dir.glob("temp_*"))

        for split in ("train", "val", "test"):
            split_dir = output_dir / split
            assert (split_dir / "provenance.jsonl").exists(), f"{split}: provenance.jsonl missing"
            _assert_provenance_matches_labels(split_dir, split, corpus_by_text)

    def test_txt_corpus_generate_dataset_writes_no_provenance(self, tmp_path: Path) -> None:
        corpus_path = tmp_path / "corpus.txt"
        corpus_path.write_text(
            "\n".join(f"Plain text line number {i} here" for i in range(8)) + "\n",
            encoding="utf-8",
        )
        output_dir = tmp_path / "data"
        generator = _make_generator(tmp_path)
        counts = generator.generate_dataset(
            corpus_path=corpus_path,
            output_dir=output_dir,
            copies=1,
            workers=1,
            val_ratio=0.2,
            test_ratio=0.2,
            min_length=1,
            max_length=1000,
        )
        assert sum(counts.values()) == 8
        for split in ("train", "val", "test"):
            split_dir = output_dir / split
            assert (split_dir / "labels.txt").exists()
            assert not (split_dir / "provenance.jsonl").exists(), f"{split}: unexpected provenance.jsonl"
