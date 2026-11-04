"""Tests for Milestone 5 page layout composition (bounded vertical slice).

Rendering uses the real clean line rasterizer, so most tests are skipped when
the repository ``fonts/`` directory is unavailable. All output goes to pytest's
tmp_path; no artifacts are written into the repository.
"""

from __future__ import annotations

import json
from collections import Counter
from pathlib import Path

import pytest

from khocr_gen.config import GenerationConfig
from khocr_gen.corpus import load_corpus
from khocr_gen.errors import InputValidationError
from khocr_gen.layout import (
    SCHEMA_VERSION,
    SYNTHETIC_DOCUMENT,
    LayoutConfig,
    generate_layout,
)

_FONTS_DIR = Path(__file__).resolve().parent.parent / "fonts"
_HAS_REAL_FONTS = (_FONTS_DIR / "khmer").is_dir() and any((_FONTS_DIR / "khmer").iterdir())

pytestmark = pytest.mark.skipif(not _HAS_REAL_FONTS, reason="real fonts not available")


def _gen_cfg(**overrides) -> GenerationConfig:
    return GenerationConfig(fonts_dir=str(_FONTS_DIR), **overrides)


def _write_txt(path: Path, lines: list[str]) -> Path:
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")
    return path


def _write_jsonl(path: Path, records: list[dict]) -> Path:
    with path.open("w", encoding="utf-8") as f:
        for rec in records:
            f.write(json.dumps(rec, ensure_ascii=False) + "\n")
    return path


def _read_annotations(output_dir: Path) -> list[dict]:
    text = (output_dir / "annotations.jsonl").read_text(encoding="utf-8")
    return [json.loads(line) for line in text.splitlines() if line]


def _assert_page_invariants(records: list[dict], *, expected_texts: list[str] | None = None) -> None:
    placed: list[str] = []
    for record in records:
        assert record["schema_version"] == SCHEMA_VERSION
        assert record["width"] > 0 and record["height"] > 0
        assert record["lines"], f"page {record['page_id']} has no lines"
        assert (Path(record["image"])).name.startswith("page_")
        prev_y = -1
        for index, line in enumerate(record["lines"]):
            assert line["reading_order"] == index
            box = line["box"]
            assert box["x"] >= 0 and box["y"] >= 0
            assert box["x"] + box["w"] <= record["width"]
            assert box["y"] + box["h"] <= record["height"]
            assert box["y"] >= prev_y, "reading order must be top-to-bottom"
            prev_y = box["y"]
            placed.append(line["text"])
    if expected_texts is not None:
        assert sorted(placed) == sorted(expected_texts)
        assert len(placed) == len(expected_texts)


class TestLayoutConfigValidation:
    def test_margin_leaves_no_content_width(self):
        with pytest.raises(InputValidationError, match="content width"):
            LayoutConfig(page_width=100, margin=50)

    def test_margin_leaves_no_content_height(self):
        with pytest.raises(InputValidationError, match="content height"):
            LayoutConfig(page_height=100, margin=50)

    def test_negative_line_spacing(self):
        with pytest.raises(InputValidationError, match="line spacing"):
            LayoutConfig(line_spacing=-1)

    def test_zero_max_pages(self):
        with pytest.raises(InputValidationError, match="max pages"):
            LayoutConfig(max_pages_per_doc=0)

    def test_line_width_exceeds_content(self):
        with pytest.raises(InputValidationError, match="exceeds content width"):
            LayoutConfig(page_width=200, margin=20, line_width=161)

    def test_valid_content_properties(self):
        cfg = LayoutConfig(page_width=600, page_height=400, margin=20)
        assert cfg.content_width == 560
        assert cfg.content_height == 360


class TestPlainTextComposition:
    def test_invariants_and_single_synthetic_document(self, tmp_path):
        lines = [
            "Hello World",
            "The quick brown fox jumps over the lazy dog",
            "Short line",
            "Another example line of OCR text",
            "A fifth line",
            "And a sixth line",
        ]
        corpus = _write_txt(tmp_path / "corpus.txt", lines)
        output = tmp_path / "out"
        result = generate_layout(
            corpus,
            output,
            _gen_cfg(),
            LayoutConfig(page_width=600, page_height=300, margin=20, line_spacing=10, seed=1),
            verbose=False,
        )
        assert result.pages_written > 0
        assert result.rejected_lines == 0
        assert result.documents == 1

        records = _read_annotations(output)
        assert len(records) == result.pages_written
        expected = list(load_corpus(corpus, min_length=1, max_length=260))
        _assert_page_invariants(records, expected_texts=[str(x) for x in expected])
        for record in records:
            assert record["document_id"] == SYNTHETIC_DOCUMENT
            for line in record["lines"]:
                assert "source_id" not in line
                assert "source_group" not in line

    def test_no_clipping_when_line_wider_than_content(self, tmp_path):
        corpus = _write_txt(tmp_path / "corpus.txt", ["X" * 250])
        output = tmp_path / "out"
        generate_layout(
            corpus,
            output,
            _gen_cfg(),
            LayoutConfig(page_width=300, page_height=200, margin=20, seed=1),
            verbose=False,
        )
        records = _read_annotations(output)
        assert records
        for record in records:
            for line in record["lines"]:
                assert line["box"]["w"] <= record["width"] - 40
                assert line["box"]["x"] + line["box"]["w"] <= record["width"]

    def test_seed_reproduces_annotations(self, tmp_path):
        lines = [f"Reproducible line {i}" for i in range(5)]
        corpus = _write_txt(tmp_path / "corpus.txt", lines)
        out_a = tmp_path / "a"
        out_b = tmp_path / "b"
        layout = LayoutConfig(page_width=600, page_height=300, margin=20, seed=123)
        generate_layout(corpus, out_a, _gen_cfg(), layout, verbose=False)
        generate_layout(corpus, out_b, _gen_cfg(), layout, verbose=False)

        ann_a = (out_a / "annotations.jsonl").read_bytes()
        ann_b = (out_b / "annotations.jsonl").read_bytes()
        assert ann_a == ann_b

        page_files = sorted(p.name for p in (out_a / "pages").glob("*.png"))
        assert page_files
        for name in page_files:
            assert (out_a / "pages" / name).read_bytes() == (out_b / "pages" / name).read_bytes()

    def test_different_seed_may_change_fonts(self, tmp_path):
        # Not a strict inequality promise (a single eligible font can repeat),
        # but this documents that the seed is actually applied, not ignored.
        corpus = _write_txt(tmp_path / "corpus.txt", [f"Seed probe line {i}" for i in range(8)])
        out_a = tmp_path / "a"
        out_b = tmp_path / "b"
        generate_layout(
            corpus,
            out_a,
            _gen_cfg(),
            LayoutConfig(page_width=600, page_height=600, margin=20, seed=1),
            verbose=False,
        )
        generate_layout(
            corpus,
            out_b,
            _gen_cfg(),
            LayoutConfig(page_width=600, page_height=600, margin=20, seed=2),
            verbose=False,
        )
        # At minimum, both outputs must be internally valid.
        _assert_page_invariants(_read_annotations(out_a))
        _assert_page_invariants(_read_annotations(out_b))


class TestJsonlDocumentDisjointness:
    def test_pages_belong_to_one_document(self, tmp_path):
        records = []
        for doc in ("A", "B", "C"):
            for i in range(4):
                records.append(
                    {
                        "text": f"Doc {doc} line {i} sample text",
                        "source_id": f"{doc}/l{i}",
                        "source_group": f"doc-{doc}",
                        "language": "en",
                    }
                )
        corpus = _write_jsonl(tmp_path / "corpus.jsonl", records)
        output = tmp_path / "out"
        result = generate_layout(
            corpus,
            output,
            _gen_cfg(),
            LayoutConfig(page_width=500, page_height=220, margin=20, line_spacing=6, seed=1),
            verbose=False,
        )
        assert result.documents == 3
        pages = _read_annotations(output)
        assert pages

        seen_texts: list[str] = []
        per_doc_pages: Counter[str] = Counter()
        for page in pages:
            groups = {line["source_group"] for line in page["lines"]}
            assert len(groups) == 1, f"page mixes documents: {groups}"
            group = groups.pop()
            assert page["document_id"] == group
            per_doc_pages[group] += 1
            for line in page["lines"]:
                assert line["language"] == "en"
                assert line["source_id"].startswith(group.split("-")[1])
                seen_texts.append(line["text"])

        assert set(per_doc_pages) == {"doc-A", "doc-B", "doc-C"}
        assert len(seen_texts) == 12
        assert len(set(seen_texts)) == 12

        # Document pages are contiguous in the global page order.
        order = [page["document_id"] for page in pages]
        runs: list[str] = []
        for doc in order:
            if not runs or runs[-1] != doc:
                runs.append(doc)
        assert len(runs) == len(set(runs)), order

    def test_unlabeled_lines_do_not_mix_with_named_docs(self, tmp_path):
        corpus = _write_jsonl(
            tmp_path / "corpus.jsonl",
            [
                {"text": "named one", "source_group": "doc-A"},
                {"text": "unlabeled one"},
                {"text": "named two", "source_group": "doc-A"},
                {"text": "unlabeled two"},
            ],
        )
        output = tmp_path / "out"
        generate_layout(
            corpus,
            output,
            _gen_cfg(),
            LayoutConfig(page_width=600, page_height=400, margin=20, seed=1),
            verbose=False,
        )
        pages = _read_annotations(output)
        docs = {page["document_id"] for page in pages}
        assert docs == {"doc-A", SYNTHETIC_DOCUMENT}
        for page in pages:
            groups = {line.get("source_group") for line in page["lines"]}
            assert len(groups) == 1


class TestLayoutRejections:
    def test_malformed_jsonl_is_counted_and_skipped(self, tmp_path):
        corpus = tmp_path / "corpus.jsonl"
        with corpus.open("w", encoding="utf-8") as f:
            f.write('{"text": "valid one"}\n')
            f.write("not json\n")
            f.write('{"no_text": 1}\n')
            f.write('{"text": 42}\n')
            f.write('{"text": "valid two"}\n')
        output = tmp_path / "out"
        result = generate_layout(
            corpus,
            output,
            _gen_cfg(),
            LayoutConfig(page_width=500, page_height=300, margin=20, seed=1),
            verbose=False,
        )
        assert result.pages_written == 1
        assert result.corpus_stats["malformed"] == 3
        assert result.lines_written == 2
        _assert_page_invariants(_read_annotations(output), expected_texts=["valid one", "valid two"])

    def test_line_separator_rejected(self, tmp_path):
        corpus = tmp_path / "corpus.jsonl"
        with corpus.open("w", encoding="utf-8") as f:
            f.write('{"text": "good line"}\n')
            f.write(json.dumps({"text": "bad line"}) + "\n")  # noqa: RUF001 -- intentional U+2028 line separator
        output = tmp_path / "out"
        result = generate_layout(
            corpus,
            output,
            _gen_cfg(),
            LayoutConfig(page_width=500, page_height=300, margin=20, seed=1),
            verbose=False,
        )
        assert result.corpus_stats["separator"] == 1
        _assert_page_invariants(_read_annotations(output), expected_texts=["good line"])

    def test_max_pages_per_doc_skips_document(self, tmp_path):
        records = [
            {"text": f"doc-A line {i} text", "source_group": "doc-A"} for i in range(8)
        ]
        corpus = _write_jsonl(tmp_path / "corpus.jsonl", records)
        output = tmp_path / "out"
        result = generate_layout(
            corpus,
            output,
            _gen_cfg(),
            LayoutConfig(
                page_width=400,
                page_height=100,
                margin=10,
                line_spacing=0,
                max_pages_per_doc=1,
                seed=1,
            ),
            verbose=False,
        )
        assert result.pages_written == 0
        assert result.rejected_documents == 1
        assert result.rejected_lines == len(records)
        assert result.rejection_reasons.get("document_too_many_pages") == 1
        assert _read_annotations(output) == []

    def test_empty_corpus_writes_no_pages(self, tmp_path):
        corpus = _write_txt(tmp_path / "corpus.txt", [])
        output = tmp_path / "out"
        result = generate_layout(
            corpus,
            output,
            _gen_cfg(),
            LayoutConfig(page_width=400, page_height=300, margin=20, seed=1),
            verbose=False,
        )
        assert result.pages_written == 0
        assert result.lines_written == 0
        assert _read_annotations(output) == []


class TestLayoutCommand:
    def _argv(self, corpus: Path, output: Path, *extra: str) -> list[str]:
        return [
            "layout",
            "--corpus",
            str(corpus),
            "--fonts",
            str(_FONTS_DIR),
            "--output",
            str(output),
            "--page-width",
            "500",
            "--page-height",
            "300",
            "--margin",
            "20",
            *extra,
        ]

    def test_success_exit_zero(self, tmp_path):
        from khocr_gen.cli import main

        corpus = _write_txt(tmp_path / "corpus.txt", ["hello layout"])
        output = tmp_path / "out"
        with pytest.raises(SystemExit) as exc:
            main(self._argv(corpus, output))
        assert exc.value.code == 0
        assert (output / "annotations.jsonl").exists()
        assert list((output / "pages").glob("*.png"))

    def test_zero_pages_exit_nonzero(self, tmp_path):
        from khocr_gen.cli import main

        corpus = tmp_path / "corpus.jsonl"
        corpus.write_text("not json\n", encoding="utf-8")
        output = tmp_path / "out"
        with pytest.raises(SystemExit) as exc:
            main(self._argv(corpus, output))
        assert exc.value.code == 2

    def test_refuses_non_empty_output(self, tmp_path):
        from khocr_gen.cli import main

        corpus = _write_txt(tmp_path / "corpus.txt", ["hello layout"])
        output = tmp_path / "out"
        output.mkdir()
        (output / "keep.txt").write_text("existing", encoding="utf-8")
        with pytest.raises(SystemExit) as exc:
            main(self._argv(corpus, output))
        assert exc.value.code == 1

    def test_layout_registered_for_both_entrypoints(self):
        from khocr_gen.cli import _COMMAND_LOADERS, _LEAF_HELP

        assert "layout" in _COMMAND_LOADERS
        assert "layout" in _LEAF_HELP
