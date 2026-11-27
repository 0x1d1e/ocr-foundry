"""Tests for DatasetGenerator split orchestration.

generate_split is monkeypatched to avoid real font rendering: these tests exercise
the split-selection logic in generate_dataset / _split_lines_without_text_overlap,
not the rendering pipeline.
"""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from ocr_foundry.config import GenerationConfig, TextDecorationConfig
from ocr_foundry.corpus import CorpusItem
from ocr_foundry.data_generator import DatasetGenerator
from ocr_foundry.errors import InputValidationError

_FONTS_DIR = Path(__file__).resolve().parent.parent / "fonts"
_HAS_REAL_FONTS = (_FONTS_DIR / "khmer").is_dir() and any((_FONTS_DIR / "khmer").iterdir())


class TestSplitLinesWithoutTextOverlap:
    def test_no_overlap_between_splits(self):
        lines = [f"line-{i}" for i in range(100)]
        train, val, test = DatasetGenerator._split_lines_without_text_overlap(
            lines, val_ratio=0.2, test_ratio=0.1, seed=42
        )
        train_set, val_set, test_set = set(train), set(val), set(test)
        assert not (train_set & val_set)
        assert not (train_set & test_set)
        assert not (val_set & test_set)
        assert train_set | val_set | test_set == set(lines)

    def test_zero_test_ratio_yields_empty_test_and_keeps_all_lines(self):
        lines = [f"line-{i}" for i in range(50)]
        train, val, test = DatasetGenerator._split_lines_without_text_overlap(
            lines, val_ratio=0.2, test_ratio=0.0, seed=42
        )
        assert test == []
        assert set(train) | set(val) == set(lines)

    def test_ratio_clamping_when_val_plus_test_exceeds_one(self):
        lines = [f"line-{i}" for i in range(20)]
        train, _val, _test = DatasetGenerator._split_lines_without_text_overlap(
            lines, val_ratio=0.7, test_ratio=0.6, seed=1
        )
        # Train must never go empty/negative even when ratios sum > 1.
        assert len(train) >= 1

    def test_duplicate_text_stays_in_one_split(self):
        lines = ["dup", "dup", "dup", "unique-a", "unique-b", "unique-c", "unique-d"]
        train, val, test = DatasetGenerator._split_lines_without_text_overlap(
            lines, val_ratio=0.2, test_ratio=0.2, seed=7
        )
        # all 3 "dup" copies must land in the same split
        counts_present = sum(1 for split in (train, val, test) if "dup" in split)
        assert counts_present == 1

    def test_empty_input(self):
        assert DatasetGenerator._split_lines_without_text_overlap([], 0.1, 0.1) == ([], [], [])

    @pytest.mark.parametrize("empty_group", ["", "   "])
    def test_blank_source_group_falls_back_to_text_disjoint(self, empty_group):
        lines = [CorpusItem(f"line-{i}", source_group=empty_group) for i in range(50)]
        train, val, test = DatasetGenerator._split_lines_without_text_overlap(
            lines, val_ratio=0.2, test_ratio=0.2, seed=42
        )
        # A single collapsed bucket would send everything to train; text-disjoint
        # fallback must still populate all three splits.
        assert len(train) + len(val) + len(test) == len(lines)
        assert val
        assert test


def _make_generator(tmp_path: Path) -> DatasetGenerator:
    cfg = GenerationConfig()
    cfg.fonts_dir = str(tmp_path / "fonts")
    return DatasetGenerator(cfg)


class TestGenerateDatasetTestFilePrecedence:
    """Regression test: an explicit test_file must be the sole source of the test
    split; the disjoint ratio-based split must not also carve out a test set
    (previously both wrote into output_dir/test and the counts["test"] silently
    reflected only the second, file-sourced call).
    """

    def test_explicit_test_file_is_sole_source_when_ratio_also_set(self, tmp_path, monkeypatch):
        corpus_path = tmp_path / "corpus.txt"
        corpus_path.write_text(
            "\n".join(f"train-or-val-{i}" for i in range(20)) + "\n", encoding="utf-8"
        )
        test_file = tmp_path / "test.txt"
        test_file.write_text("held-out-a\nheld-out-b\nheld-out-c\n", encoding="utf-8")

        output_dir = tmp_path / "data"
        generator = _make_generator(tmp_path)

        calls: list[tuple[str, int]] = []

        def fake_generate_split(self, text_file, output_dir, split_name, **kwargs):
            lines = [
                line for line in Path(text_file).read_text(encoding="utf-8").splitlines() if line
            ]
            calls.append((split_name, len(lines)))
            return len(lines)

        monkeypatch.setattr(DatasetGenerator, "generate_split", fake_generate_split)

        counts = generator.generate_dataset(
            corpus_path=corpus_path,
            output_dir=output_dir,
            test_file=test_file,
            val_ratio=0.2,
            test_ratio=0.3,  # would otherwise also carve a disjoint test split
            min_length=1,
            max_length=1000,
        )

        test_calls = [c for c in calls if c[0] == "test"]
        # generate_split must be invoked for the "test" split exactly once (file-sourced).
        assert len(test_calls) == 1
        assert test_calls[0][1] == 3  # the 3 lines in test_file
        assert counts["test"] == 3

    def test_disjoint_split_used_when_no_test_file(self, tmp_path, monkeypatch):
        corpus_path = tmp_path / "corpus.txt"
        corpus_path.write_text("\n".join(f"line-{i}" for i in range(30)) + "\n", encoding="utf-8")
        output_dir = tmp_path / "data"
        generator = _make_generator(tmp_path)

        calls: list[str] = []

        def fake_generate_split(self, text_file, output_dir, split_name, **kwargs):
            lines = [
                line for line in Path(text_file).read_text(encoding="utf-8").splitlines() if line
            ]
            calls.append(split_name)
            return len(lines)

        monkeypatch.setattr(DatasetGenerator, "generate_split", fake_generate_split)

        counts = generator.generate_dataset(
            corpus_path=corpus_path,
            output_dir=output_dir,
            val_ratio=0.2,
            test_ratio=0.2,
            min_length=1,
            max_length=1000,
        )

        assert calls.count("test") == 1
        assert counts["train"] + counts["val"] + counts["test"] == 30


@pytest.mark.skipif(not _HAS_REAL_FONTS, reason="project fonts/ directory not available")
class TestVariableHeightGenerateSplit:
    """End-to-end (real fonts, single process) coverage that variable-height
    generation preserves the labels.txt format and optionally writes a
    metadata.jsonl sidecar."""

    def _make_generator(self, cfg_overrides: dict) -> DatasetGenerator:
        cfg = GenerationConfig(fonts_dir=str(_FONTS_DIR), **cfg_overrides)
        return DatasetGenerator(cfg)

    def test_labels_format_unchanged_with_variable_height(self, tmp_path):
        text_file = tmp_path / "lines.txt"
        text_file.write_text("Hello World\nAnother line of text\n", encoding="utf-8")
        output_dir = tmp_path / "train"
        (output_dir / "images").mkdir(parents=True)

        generator = self._make_generator(
            {
                "line_height_mode": "variable",
                "min_line_height": 32,
                "max_line_height": 96,
            }
        )
        count = generator.generate_split(
            text_file=text_file,
            output_dir=output_dir,
            split_name="train",
            copies=1,
            workers=1,
        )
        assert count > 0
        labels_text = (output_dir / "labels.txt").read_text(encoding="utf-8")
        for line in labels_text.splitlines():
            filename, _, text = line.partition("\t")
            assert filename.startswith("train_") and filename.endswith(".jpg")
            assert text

    def test_metadata_sidecar_written_when_enabled(self, tmp_path):
        text_file = tmp_path / "lines.txt"
        text_file.write_text("Hello World\n", encoding="utf-8")
        output_dir = tmp_path / "train"
        (output_dir / "images").mkdir(parents=True)

        generator = self._make_generator(
            {
                "line_height_mode": "variable",
                "min_line_height": 32,
                "max_line_height": 96,
                "record_metadata": True,
            }
        )
        count = generator.generate_split(
            text_file=text_file,
            output_dir=output_dir,
            split_name="train",
            copies=2,
            workers=1,
        )
        assert count > 0
        meta_path = output_dir / "metadata.jsonl"
        assert meta_path.exists()
        records = [json.loads(line) for line in meta_path.read_text(encoding="utf-8").splitlines()]
        assert len(records) == count
        for record in records:
            assert 32 <= record["height"] <= 96
            assert record["width"] > 0
            assert record["text"] == "Hello World"

    def test_no_metadata_file_when_disabled(self, tmp_path):
        text_file = tmp_path / "lines.txt"
        text_file.write_text("Hello World\n", encoding="utf-8")
        output_dir = tmp_path / "train"
        (output_dir / "images").mkdir(parents=True)

        generator = self._make_generator({"line_height_mode": "fixed"})
        generator.generate_split(
            text_file=text_file, output_dir=output_dir, split_name="train", copies=1, workers=1
        )
        assert not (output_dir / "metadata.jsonl").exists()


class TestMetadataRecordDecorations:
    @pytest.mark.skipif(not _HAS_REAL_FONTS, reason="real fonts not available")
    def test_metadata_sidecar_records_decorations(self, tmp_path):
        text_file = tmp_path / "lines.txt"
        text_file.write_text("Hello World\n", encoding="utf-8")
        output_dir = tmp_path / "train"
        (output_dir / "images").mkdir(parents=True)

        generator = DatasetGenerator(
            GenerationConfig(
                fonts_dir=str(_FONTS_DIR),
                record_metadata=True,
                # underline_prob=1.0 fires on every line, so each record must carry it
                text_deco=TextDecorationConfig(underline_prob=1.0),
            )
        )
        count = generator.generate_split(
            text_file=text_file,
            output_dir=output_dir,
            split_name="train",
            copies=2,
            workers=1,
        )
        assert count > 0
        meta_lines = (output_dir / "metadata.jsonl").read_text(encoding="utf-8").splitlines()
        assert meta_lines
        for line in meta_lines:
            record = json.loads(line)
            assert "decorations" in record
            assert "underline" in record["decorations"]


# ---------------------------------------------------------------------------
# Document-disjoint splitting tests (Milestone 2)
# ---------------------------------------------------------------------------


class TestDocumentDisjointSplit:
    """When CorpusItem lines carry source_group, the split must keep all lines
    from the same source_group together in a single split."""

    def test_source_group_disjoint(self):
        """Lines sharing a source_group must never be split across train/val/test."""
        lines = [
            CorpusItem(f"line-{i}-from-doc-{g}", source_group=f"doc-{g}")
            for g in range(20)
            for i in range(5)
        ]
        train, val, test = DatasetGenerator._split_lines_without_text_overlap(
            lines, val_ratio=0.2, test_ratio=0.2, seed=42
        )
        assert len(train) > 0
        assert len(val) > 0
        assert len(test) > 0

        # Collect source_groups per split
        train_groups = {item.source_group for item in train}
        val_groups = {item.source_group for item in val}
        test_groups = {item.source_group for item in test}

        # No group appears in more than one split
        assert not (train_groups & val_groups), "train/val share groups"
        assert not (train_groups & test_groups), "train/test share groups"
        assert not (val_groups & test_groups), "val/test share groups"

        # All groups accounted for
        assert train_groups | val_groups | test_groups == {f"doc-{g}" for g in range(20)}

    def test_source_group_keeps_all_lines_together(self):
        """Even with duplicate text across groups, all lines from a group stay together."""
        lines = [
            # Same text "shared-text" appears in two documents
            CorpusItem("shared-text", source_group="doc-A"),
            CorpusItem("shared-text", source_group="doc-B"),
            CorpusItem("unique-A", source_group="doc-A"),
            CorpusItem("unique-B", source_group="doc-B"),
            CorpusItem("extra-1", source_group="doc-C"),
            CorpusItem("extra-2", source_group="doc-D"),
            CorpusItem("extra-3", source_group="doc-E"),
        ]
        train, val, test = DatasetGenerator._split_lines_without_text_overlap(
            lines, val_ratio=0.2, test_ratio=0.2, seed=42
        )

        def groups_for_split(split):
            return {item.source_group for item in split}

        tg = groups_for_split(train)
        vg = groups_for_split(val)
        teg = groups_for_split(test)

        # shared-text in doc-A and doc-B should NOT be treated as same group
        assert not (tg & vg)
        assert not (tg & teg)
        assert not (vg & teg)

    def test_fallback_to_text_disjoint_without_source_group(self):
        """Without source_group, falls back to text-based grouping (existing behavior)."""
        lines = [f"line-{i}" for i in range(100)]
        train, val, test = DatasetGenerator._split_lines_without_text_overlap(
            lines, val_ratio=0.2, test_ratio=0.1, seed=42
        )
        train_set = set(train)
        val_set = set(val)
        test_set = set(test)
        assert not (train_set & val_set)
        assert not (train_set & test_set)
        assert not (val_set & test_set)

    def test_mixed_corpus_item_and_plain_str(self):
        """Mix of CorpusItem (with source_group) and plain str uses correct grouping."""
        lines = [
            CorpusItem("item-1", source_group="doc-A"),
            CorpusItem("item-2", source_group="doc-A"),
            "plain-1",
            "plain-2",
            CorpusItem("item-3", source_group="doc-B"),
            "plain-3",
        ]
        train, val, test = DatasetGenerator._split_lines_without_text_overlap(
            lines, val_ratio=0.2, test_ratio=0.2, seed=42
        )
        # All items from doc-A must be in the same split
        doc_a_items = [x for x in (train + val + test) if hasattr(x, 'source_group') and x.source_group == "doc-A"]
        splits_containing_doc_a = sum(
            1 for split in (train, val, test)
            if any(hasattr(x, 'source_group') and x.source_group == "doc-A" for x in split)
        )
        assert len(doc_a_items) == 2
        assert splits_containing_doc_a == 1


class TestWriteAndReadJsonlRoundTrip:
    """_write_lines and _read_non_empty_lines preserve CorpusItem metadata through
    the JSONL temp file round-trip used during ratio-based splitting."""

    def test_corpus_item_round_trip(self, tmp_path):
        items = [
            CorpusItem("hello", source_id="s1", source_group="doc-1", language="en"),
            CorpusItem("world", source_id="s2", source_group="doc-2", language="fr"),
        ]
        path = tmp_path / "temp.jsonl"
        DatasetGenerator._write_lines(path, items)

        # Re-read
        reloaded = DatasetGenerator._read_non_empty_lines(path)
        assert len(reloaded) == 2
        assert isinstance(reloaded[0], CorpusItem)
        assert str(reloaded[0]) == "hello"
        assert reloaded[0].source_id == "s1"
        assert reloaded[0].source_group == "doc-1"
        assert reloaded[0].language == "en"
        assert str(reloaded[1]) == "world"
        assert isinstance(reloaded[1], CorpusItem)
        assert reloaded[1].source_id == "s2"

    def test_plain_str_round_trip_unchanged(self, tmp_path):
        lines = ["hello", "world"]
        path = tmp_path / "temp.txt"
        DatasetGenerator._write_lines(path, lines)
        reloaded = DatasetGenerator._read_non_empty_lines(path)
        assert reloaded == ["hello", "world"]
        assert type(reloaded[0]) is str


class TestReadNonEmptyLinesJsonlValidation:
    """_read_non_empty_lines uses strict JSONL parsing shared with corpus loading."""

    @staticmethod
    def _write_lines(path: Path, raws: list[str]) -> Path:
        path.write_text("\n".join(raws) + "\n", encoding="utf-8")
        return path

    def test_doc_id_alias_becomes_source_group(self, tmp_path):
        path = self._write_lines(
            tmp_path / "lines.jsonl", [json.dumps({"text": "hello", "doc_id": "doc-A"})]
        )
        lines = DatasetGenerator._read_non_empty_lines(path)
        assert len(lines) == 1
        assert isinstance(lines[0], CorpusItem)
        assert lines[0].source_group == "doc-A"

    @pytest.mark.parametrize(
        "raw",
        [
            "{not valid json}",
            "[1, 2, 3]",
            json.dumps({"text": 123}),
            json.dumps({"source_id": "s1"}),
        ],
    )
    def test_invalid_jsonl_raises_input_validation_error(self, tmp_path, raw):
        path = self._write_lines(tmp_path / "lines.jsonl", [raw])
        with pytest.raises(InputValidationError):
            DatasetGenerator._read_non_empty_lines(path)

    def test_utf8_bom_jsonl_loads(self, tmp_path):
        path = tmp_path / "lines.jsonl"
        path.write_bytes(
            b"\xef\xbb\xbf" + json.dumps({"text": "hello"}).encode("utf-8") + b"\n"
        )
        lines = DatasetGenerator._read_non_empty_lines(path)
        assert [str(line) for line in lines] == ["hello"]

    @pytest.mark.parametrize("text", ["", "   ", "\t", "\n", " \t "])
    def test_blank_record_text_skipped(self, tmp_path, text):
        path = self._write_lines(tmp_path / "lines.jsonl", [json.dumps({"text": text})])
        assert DatasetGenerator._read_non_empty_lines(path) == []

    def test_record_text_is_stripped(self, tmp_path):
        path = self._write_lines(tmp_path / "lines.jsonl", [json.dumps({"text": "  hello\t"})])
        lines = DatasetGenerator._read_non_empty_lines(path)
        assert [str(line) for line in lines] == ["hello"]

    def test_escaped_line_separator_rejected(self, tmp_path):
        path = self._write_lines(
            tmp_path / "lines.jsonl",
            [json.dumps({"text": "good"}), json.dumps({"text": "bad\u2028text"})],
        )
        with pytest.raises(InputValidationError, match="U\\+2028"):
            DatasetGenerator._read_non_empty_lines(path)


class TestGenerateDatasetJsonlCorpus:
    """End-to-end test with a JSONL corpus, monkeypatching rendering."""

    def test_jsonl_corpus_disjoint_split(self, tmp_path, monkeypatch):
        corpus_path = tmp_path / "corpus.jsonl"
        records = []
        for doc in range(10):
            for line in range(3):
                records.append({
                    "text": f"doc{doc}-line{line}",
                    "source_id": f"doc{doc}/line{line}",
                    "source_group": f"doc{doc}",
                })
        with corpus_path.open("w", encoding="utf-8") as f:
            for rec in records:
                f.write(json.dumps(rec) + "\n")

        output_dir = tmp_path / "data"
        generator = _make_generator(tmp_path)

        calls: list[tuple[str, list[str]]] = []

        def fake_generate_split(self, text_file, output_dir, split_name, **kwargs):
            lines = DatasetGenerator._read_non_empty_lines(text_file)
            texts = [str(line) for line in lines]
            calls.append((split_name, texts))
            return len(lines)

        monkeypatch.setattr(DatasetGenerator, "generate_split", fake_generate_split)

        counts = generator.generate_dataset(
            corpus_path=corpus_path,
            output_dir=output_dir,
            val_ratio=0.2,
            test_ratio=0.2,
            min_length=1,
            max_length=1000,
        )

        # Check that splits happened
        assert "train" in counts
        assert counts["train"] > 0

        # Check document-disjoint: no doc group appears in multiple splits
        split_groups: dict[str, set[str]] = {}
        for split_name, texts in calls:
            groups = set()
            for text in texts:
                # Extract doc group from text pattern "docN-lineM"
                doc_part = text.split("-")[0]
                groups.add(doc_part)
            split_groups[split_name] = groups

        for name_a, groups_a in split_groups.items():
            for name_b, groups_b in split_groups.items():
                if name_a >= name_b:
                    continue
                overlap = groups_a & groups_b
                assert not overlap, f"{name_a}/{name_b} share groups: {overlap}"


@pytest.mark.skipif(not _HAS_REAL_FONTS, reason="real fonts not available")
class TestJsonlMetadataProvenance:
    """Render a JSONL corpus and confirm source_id/source_group reach metadata.jsonl."""

    def _make_generator(self, tmp_path: Path) -> DatasetGenerator:
        return DatasetGenerator(
            GenerationConfig(
                fonts_dir=str(_FONTS_DIR),
                record_metadata=True,
            )
        )

    def test_serial_metadata_contains_provenance(self, tmp_path):
        text_file = tmp_path / "lines.jsonl"
        with text_file.open("w", encoding="utf-8") as f:
            f.write(json.dumps({
                "text": "Hello World",
                "source_id": "src-1",
                "source_group": "doc-A",
            }) + "\n")
        output_dir = tmp_path / "train"
        (output_dir / "images").mkdir(parents=True)

        generator = self._make_generator(tmp_path)
        count = generator.generate_split(
            text_file=text_file,
            output_dir=output_dir,
            split_name="train",
            copies=1,
            workers=1,
        )
        assert count > 0
        records = [
            json.loads(line)
            for line in (output_dir / "metadata.jsonl").read_text(encoding="utf-8").splitlines()
        ]
        assert records
        for record in records:
            assert record["text"] == "Hello World"
            assert record["source_id"] == "src-1"
            assert record["source_group"] == "doc-A"

    def test_serial_metadata_omits_absent_provenance(self, tmp_path):
        text_file = tmp_path / "lines.jsonl"
        with text_file.open("w", encoding="utf-8") as f:
            f.write(json.dumps({"text": "Plain line"}) + "\n")
        output_dir = tmp_path / "train"
        (output_dir / "images").mkdir(parents=True)

        generator = self._make_generator(tmp_path)
        count = generator.generate_split(
            text_file=text_file,
            output_dir=output_dir,
            split_name="train",
            copies=1,
            workers=1,
        )
        assert count > 0
        records = [
            json.loads(line)
            for line in (output_dir / "metadata.jsonl").read_text(encoding="utf-8").splitlines()
        ]
        for record in records:
            assert "source_id" not in record
            assert "source_group" not in record

    def test_parallel_metadata_contains_provenance(self, tmp_path):
        """The parallel worker path must also propagate provenance fields."""
        text_file = tmp_path / "lines.jsonl"
        with text_file.open("w", encoding="utf-8") as f:
            for i in range(4):
                f.write(json.dumps({
                    "text": f"Hello line {i}",
                    "source_id": f"src-{i}",
                    "source_group": f"doc-{i // 2}",
                }) + "\n")
        output_dir = tmp_path / "train"
        (output_dir / "images").mkdir(parents=True)

        generator = self._make_generator(tmp_path)
        # Force parallel path: resolve_worker_count falls back to serial for tiny
        # sample sets, so this exercises whichever path the runtime selects.
        generator.generate_split(
            text_file=text_file,
            output_dir=output_dir,
            split_name="train",
            copies=2,
            workers=2,
        )
        records = [
            json.loads(line)
            for line in (output_dir / "metadata.jsonl").read_text(encoding="utf-8").splitlines()
        ]
        assert records
        for record in records:
            assert "source_id" in record
            assert "source_group" in record
            # "Hello line 0" -> source_id "src-0", source_group "doc-0"
            line_num = record["text"].rsplit(" ", 1)[1]
            assert record["source_id"] == f"src-{line_num}"
            assert record["source_group"] == f"doc-{int(line_num) // 2}"

    def test_generate_dataset_jsonl_round_trip(self, tmp_path):
        """Full generate_dataset flow: JSONL corpus -> ratio split -> JSONL temp
        files -> render -> metadata keeps provenance and splits stay disjoint."""
        corpus_path = tmp_path / "corpus.jsonl"
        with corpus_path.open("w", encoding="utf-8") as f:
            for doc in range(6):
                for line in range(2):
                    f.write(json.dumps({
                        "text": f"Doc{doc} line{line}",
                        "source_id": f"d{doc}/l{line}",
                        "source_group": f"doc-{doc}",
                    }) + "\n")

        output_dir = tmp_path / "data"
        generator = DatasetGenerator(
            GenerationConfig(fonts_dir=str(_FONTS_DIR), record_metadata=True)
        )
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
        assert counts["train"] > 0
        assert counts["train"] + counts["val"] + counts["test"] == 12

        # No temp files left behind
        assert not list(output_dir.glob("temp_*"))

        # Provenance and document-disjointness in metadata
        split_groups: dict[str, set[str]] = {}
        for split in ("train", "val", "test"):
            meta_path = output_dir / split / "metadata.jsonl"
            if not meta_path.exists():
                continue
            groups = set()
            for line in meta_path.read_text(encoding="utf-8").splitlines():
                record = json.loads(line)
                assert "source_id" in record
                assert "source_group" in record
                groups.add(record["source_group"])
            split_groups[split] = groups

        split_names = list(split_groups)
        for i, a in enumerate(split_names):
            for b in split_names[i + 1 :]:
                assert not (split_groups[a] & split_groups[b]), (
                    f"{a}/{b} share source groups: {split_groups[a] & split_groups[b]}"
                )
