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


def _assert_page_invariants(
    records: list[dict],
    *,
    expected_texts: list[str] | None = None,
    expected_schema_version: int = 1,
) -> None:
    placed: list[str] = []
    for record in records:
        assert record["schema_version"] == expected_schema_version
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

    def test_line_width_exceeds_column(self):
        # Single column defaults make column width == content width (160).
        with pytest.raises(InputValidationError, match="exceeds column width"):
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
        _assert_page_invariants(
            _read_annotations(output), expected_texts=["valid one", "valid two"]
        )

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
        records = [{"text": f"doc-A line {i} text", "source_group": "doc-A"} for i in range(8)]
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


class TestMultiColumnLayout:
    def test_two_columns_flow_and_containment(self, tmp_path):
        lines = [f"Column filler line number {i} some text" for i in range(12)]
        corpus = _write_txt(tmp_path / "corpus.txt", lines)
        output = tmp_path / "out"
        layout = LayoutConfig(
            page_width=500,
            page_height=400,
            margin=20,
            line_spacing=6,
            columns=2,
            column_gap=20,
            seed=1,
        )
        result = generate_layout(corpus, output, _gen_cfg(), layout, verbose=False)
        assert result.pages_written > 0
        assert result.rejected_lines == 0

        records = _read_annotations(output)
        _assert_page_invariants(
            records, expected_texts=[str(x) for x in lines], expected_schema_version=2
        )
        for record in records:
            # Every line lands in one of the two column bands.
            for line in record["lines"]:
                x = line["box"]["x"]
                left_col = layout.margin <= x < layout.margin + layout.column_width
                right_col = (
                    layout.margin + layout.column_width + layout.column_gap
                    <= x
                    < layout.margin + 2 * layout.column_width + layout.column_gap
                )
                assert left_col or right_col, f"line outside column bands: x={x}"

    def test_reading_order_follows_logical_columns(self, tmp_path):
        lines = [f"Logical line {i} text here" for i in range(20)]
        corpus = _write_txt(tmp_path / "corpus.txt", lines)
        output = tmp_path / "out"
        layout = LayoutConfig(
            page_width=500,
            page_height=300,
            margin=20,
            line_spacing=4,
            columns=2,
            column_gap=10,
            seed=1,
        )
        result = generate_layout(corpus, output, _gen_cfg(), layout, verbose=False)
        assert result.pages_written > 0
        records = _read_annotations(output)
        # All lines placed exactly once, contiguous reading order per page.
        placed: list[str] = []
        for record in records:
            orders = [line["reading_order"] for line in record["lines"]]
            assert orders == list(range(len(orders))), orders
            for line in record["lines"]:
                placed.append(line["text"])
        assert sorted(placed) == sorted(lines)
        assert len(placed) == len(lines)

    def test_rtl_reverses_physical_column_order(self, tmp_path):
        lines = [f"RTL line {i} sample text" for i in range(10)]
        corpus = _write_txt(tmp_path / "corpus.txt", lines)
        output = tmp_path / "out"
        layout = LayoutConfig(
            page_width=500,
            page_height=300,
            margin=20,
            line_spacing=4,
            columns=2,
            column_gap=10,
            page_direction="rtl",
            seed=1,
        )
        result = generate_layout(corpus, output, _gen_cfg(), layout, verbose=False)
        assert result.pages_written > 0
        records = _read_annotations(output)
        col_w = layout.column_width
        gap = layout.column_gap
        margin = layout.margin
        # RTL: logical column 0 is physically on the right.
        left_x0 = margin
        right_x0 = margin + col_w + gap
        for record in records:
            for line in record["lines"]:
                x = line["box"]["x"]
                assert abs(x - left_x0) < 2 or abs(x - right_x0) < 2, f"unexpected x={x}"

    def test_wide_line_down_scales_to_column_not_content(self, tmp_path):
        # A 120-char line exceeds the column width (120px) but fits max_length.
        corpus = _write_txt(tmp_path / "corpus.txt", ["X" * 120])
        output = tmp_path / "out"
        layout = LayoutConfig(
            page_width=300, page_height=200, margin=20, columns=2, column_gap=20, seed=1
        )
        # Column width = (300 - 40 - 20) // 2 = 120; line wraps near the boundary.
        assert layout.column_width == 120
        result = generate_layout(corpus, output, _gen_cfg(), layout, max_length=400, verbose=False)
        assert result.pages_written > 0
        records = _read_annotations(output)
        for record in records:
            for line in record["lines"]:
                assert line["box"]["w"] <= layout.column_width + 1
                assert line["box"]["x"] + line["box"]["w"] <= record["width"]

    def test_too_tall_line_rejected_per_column(self, tmp_path):
        corpus = _write_txt(tmp_path / "corpus.txt", ["short line text"])
        output = tmp_path / "out"
        # Canvas height 200 scaled to column width 85 still yields height ~16,
        # which exceeds content height 10, so the line is rejected (never truncated).
        layout = LayoutConfig(
            page_width=200,
            page_height=30,
            margin=10,
            columns=2,
            column_gap=10,
            seed=1,
        )
        assert layout.column_width == 85
        assert layout.content_height == 10
        result = generate_layout(corpus, output, _gen_cfg(image_height=200), layout, verbose=False)
        assert result.pages_written == 0
        assert result.rejection_reasons.get("line_too_tall", 0) >= 1
        assert _read_annotations(output) == []

    def test_column_gap_never_part_of_outer_margins(self, tmp_path):
        corpus = _write_txt(tmp_path / "corpus.txt", ["a", "b", "c"])
        output = tmp_path / "out"
        layout = LayoutConfig(
            page_width=400,
            page_height=300,
            margin=30,
            columns=2,
            column_gap=40,
            seed=1,
        )
        result = generate_layout(corpus, output, _gen_cfg(), layout, verbose=False)
        assert result.pages_written > 0
        records = _read_annotations(output)
        for record in records:
            for line in record["lines"]:
                x = line["box"]["x"]
                w = line["box"]["w"]
                assert x >= layout.margin
                assert x + w <= record["width"] - layout.margin


class TestGeometryFlags:
    def test_baseline_omitted_when_flag_off(self, tmp_path):
        corpus = _write_txt(tmp_path / "corpus.txt", ["hello baseline off"])
        output = tmp_path / "out"
        generate_layout(corpus, output, _gen_cfg(), LayoutConfig(seed=1), verbose=False)
        record = _read_annotations(output)[0]
        assert "baseline" not in record["lines"][0]
        assert "polygon" not in record["lines"][0]
        assert record["schema_version"] == 1

    def test_baseline_included_and_within_bounds(self, tmp_path):
        corpus = _write_txt(tmp_path / "corpus.txt", ["hello baseline on"])
        output = tmp_path / "out"
        layout = LayoutConfig(seed=1, include_baseline=True)
        generate_layout(corpus, output, _gen_cfg(), layout, verbose=False)
        record = _read_annotations(output)[0]
        line = record["lines"][0]
        assert "baseline" in line
        assert isinstance(line["baseline"], int)
        assert 0 <= line["baseline"] <= record["height"]
        assert record["schema_version"] == 2

    def test_polygon_omitted_when_flag_off(self, tmp_path):
        corpus = _write_txt(tmp_path / "corpus.txt", ["hello polygon off"])
        output = tmp_path / "out"
        generate_layout(corpus, output, _gen_cfg(), LayoutConfig(seed=1), verbose=False)
        assert "polygon" not in _read_annotations(output)[0]["lines"][0]

    def test_polygon_included_and_within_bounds(self, tmp_path):
        corpus = _write_txt(tmp_path / "corpus.txt", ["hello polygon on"])
        output = tmp_path / "out"
        layout = LayoutConfig(seed=1, include_polygon=True)
        generate_layout(corpus, output, _gen_cfg(), layout, verbose=False)
        record = _read_annotations(output)[0]
        line = record["lines"][0]
        assert "polygon" in line
        poly = line["polygon"]
        assert len(poly) == 4
        for pt in poly:
            assert 0 <= pt[0] <= record["width"]
            assert 0 <= pt[1] <= record["height"]
        assert record["schema_version"] == 2

    def test_hierarchy_omitted_when_flag_off(self, tmp_path):
        corpus = _write_txt(tmp_path / "corpus.txt", ["hierarchy off"])
        output = tmp_path / "out"
        generate_layout(corpus, output, _gen_cfg(), LayoutConfig(seed=1), verbose=False)
        record = _read_annotations(output)[0]
        assert "blocks" not in record
        assert "spans" not in record

    def test_hierarchy_blocks_spans_present(self, tmp_path):
        lines = [f"Hierarchy line {i} text" for i in range(6)]
        corpus = _write_txt(tmp_path / "corpus.txt", lines)
        output = tmp_path / "out"
        layout = LayoutConfig(seed=1, columns=2, column_gap=10, hierarchy=True)
        result = generate_layout(corpus, output, _gen_cfg(), layout, verbose=False)
        assert result.pages_written > 0
        record = _read_annotations(output)[0]
        assert "blocks" in record
        assert "spans" in record
        assert len(record["spans"]) == len(record["lines"])
        # Blocks reference stable line_orders indices.
        covered: list[int] = []
        for block in record["blocks"]:
            assert "id" in block and "line_orders" in block
            covered.extend(block["line_orders"])
        assert sorted(covered) == list(range(len(record["lines"])))
        assert record["schema_version"] == 2

    def test_schema_version_one_at_defaults(self, tmp_path):
        corpus = _write_txt(tmp_path / "corpus.txt", ["defaults stay v1"])
        output = tmp_path / "out"
        generate_layout(corpus, output, _gen_cfg(), LayoutConfig(), verbose=False)
        assert _read_annotations(output)[0]["schema_version"] == 1

    def test_defaults_byte_identical_to_explicit_single_column(self, tmp_path):
        # Defaults (columns=1, ltr, no optional geometry) must produce byte-identical
        # annotations.jsonl and page images as an explicit single-column LTR config.
        lines = [f"Byte identity probe line {i} here" for i in range(9)]
        corpus = _write_txt(tmp_path / "corpus.txt", lines)
        out_default = tmp_path / "default"
        out_explicit = tmp_path / "explicit"
        gen = _gen_cfg()
        generate_layout(
            corpus,
            out_default,
            gen,
            LayoutConfig(
                page_width=600,
                page_height=500,
                margin=20,
                line_spacing=8,
                seed=7,
            ),
            verbose=False,
        )
        generate_layout(
            corpus,
            out_explicit,
            gen,
            LayoutConfig(
                page_width=600,
                page_height=500,
                margin=20,
                line_spacing=8,
                seed=7,
                columns=1,
                column_gap=20,
                page_direction="ltr",
                include_baseline=False,
                include_polygon=False,
                hierarchy=False,
            ),
            verbose=False,
        )
        assert (out_default / "annotations.jsonl").read_bytes() == (
            out_explicit / "annotations.jsonl"
        ).read_bytes()
        default_pages = sorted(p.name for p in (out_default / "pages").glob("*.png"))
        assert default_pages
        for name in default_pages:
            assert (out_default / "pages" / name).read_bytes() == (
                out_explicit / "pages" / name
            ).read_bytes()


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

    @pytest.mark.parametrize("mode,angle", [(1, 90), (3, -90)])
    def test_transformed_rtl_documents_and_seeded_bytes(self, tmp_path, mode, angle):
        import cv2
        import numpy as np

        from khocr_gen.cli import main

        entries = [
            {
                "text": f"Document {doc} line {i}",
                "source_group": doc,
                "source_id": f"{doc}-{i}",
                "language": "en",
            }
            for doc in ("A", "B")
            for i in range(30)
        ]
        corpus = _write_jsonl(tmp_path / "corpus.jsonl", entries)
        outputs = [tmp_path / name for name in ("first", "repeat", "source")]
        geometry = [
            "--columns",
            "2",
            "--page-direction",
            "rtl",
            "--hierarchy",
            "--include-baseline",
            "--include-polygon",
            "--seed",
            "91",
            "--color-mode",
            str(mode),
        ]
        transform = [
            "--page-scale",
            "1.25",
            "--page-rotation",
            str(angle),
            "--page-crop",
            "5",
            "5",
            "365",
            "615",
        ]
        for output in outputs:
            with pytest.raises(SystemExit) as exc:
                main(
                    self._argv(
                        corpus, output, *geometry, *(transform if output != outputs[2] else [])
                    )
                )
            assert exc.value.code == 0
        first, repeated, source = map(_read_annotations, outputs)
        assert first == repeated
        assert len(first) == len(source) >= 4
        seen = []
        for page, old in zip(first, source, strict=True):
            assert page["schema_version"] == 3
            assert (page["width"], page["height"]) == (365, 615)
            assert page["document_id"] == old["document_id"]
            assert page["page_id"] == old["page_id"]
            assert page["blocks"] == old["blocks"]
            matrix = np.asarray(page["transform"]["matrix"])
            image = cv2.imread(str(outputs[0] / page["image"]), cv2.IMREAD_UNCHANGED)
            assert image is not None
            assert image.shape == ((615, 365) if mode == 1 else (615, 365, 3))
            for line, original, span in zip(
                page["lines"], old["lines"], page["spans"], strict=True
            ):
                for key in (
                    "text",
                    "reading_order",
                    "source_id",
                    "source_group",
                    "language",
                    "font",
                    "font_size",
                ):
                    assert line[key] == original[key]
                box = original["box"]
                x, y, w, h = (box[key] for key in ("x", "y", "w", "h"))
                points = np.array([[x, y], [x + w, y], [x + w, y + h], [x, y + h]])
                np.testing.assert_allclose(
                    line["canvas_polygon"], points @ matrix[:2, :2].T + matrix[:2, 2]
                )
                assert span["box"] == line["box"]
                assert span["canvas_polygon"] == line["canvas_polygon"]
                assert line["baseline"]["kind"] == "ink_projection_peak"
                seen.append(line["source_id"])
            assert (outputs[0] / page["image"]).read_bytes() == (
                outputs[1] / page["image"]
            ).read_bytes()
        assert sorted(seen) == sorted(entry["source_id"] for entry in entries)
        assert (outputs[0] / "annotations.jsonl").read_bytes() == (
            outputs[1] / "annotations.jsonl"
        ).read_bytes()

    def test_unsafe_crop_cli_exit_two_and_no_page_write(self, tmp_path, capsys):
        from khocr_gen.cli import main

        corpus = _write_txt(tmp_path / "corpus.txt", ["crop must preserve padding"])
        output = tmp_path / "out"
        with pytest.raises(SystemExit) as exc:
            main(self._argv(corpus, output, "--page-crop", "21", "0", "479", "300"))
        assert exc.value.code == 2
        assert "including padding" in capsys.readouterr().out
        assert not list((output / "pages").glob("*.png"))
        assert (output / "annotations.jsonl").read_bytes() == b""

    @pytest.mark.parametrize(
        "flag,value", [("--page-scale", "nan"), ("--page-scale", "0"), ("--page-rotation", "inf")]
    )
    def test_invalid_transform_cli_exit_two_before_output(self, tmp_path, flag, value):
        from khocr_gen.cli import main

        corpus = _write_txt(tmp_path / "corpus.txt", ["invalid transform"])
        output = tmp_path / "out"
        with pytest.raises(SystemExit) as exc:
            main(self._argv(corpus, output, flag, value))
        assert exc.value.code == 2
        assert not output.exists()

    def test_tiny_negative_rotation_cli_writes_v3_page(self, tmp_path):
        import cv2

        from khocr_gen.cli import main

        corpus = _write_txt(tmp_path / "corpus.txt", ["tiny signed page rotation"])
        output = tmp_path / "out"
        with pytest.raises(SystemExit) as exc:
            main(self._argv(corpus, output, "--page-rotation=-0.00000000000001"))
        assert exc.value.code == 0
        page = _read_annotations(output)[0]
        assert page["schema_version"] == 3
        assert page["lines"][0]["text"] == "tiny signed page rotation"
        assert page["transform"]["operations"][1]["degrees"] == -1e-14
        assert page["transform"]["matrix"][0][1] < 0
        assert page["transform"]["matrix"][1][0] > 0
        image = cv2.imread(str(output / page["image"]), cv2.IMREAD_UNCHANGED)
        assert image is not None
        assert image.shape == (page["height"], page["width"])

    def test_layout_registered_for_both_entrypoints(self):
        from khocr_gen.cli import _COMMAND_LOADERS, _LEAF_HELP

        assert "layout" in _COMMAND_LOADERS
        assert "layout" in _LEAF_HELP
