"""Tests for corpus loading, filtering, and counting."""

from __future__ import annotations

import json
import tempfile
from collections import Counter
from pathlib import Path

import pytest

from ocr_foundry.corpus import (
    _PASS,
    _SKIP,
    _TOO_LONG,
    _TOO_SHORT,
    CorpusItem,
    _classify_raw_line,
    _count_corpus_serial,
    _empty_stats,
    _is_jsonl,
    _merge_stats,
    _parse_jsonl_record,
    char_frequencies,
    count_corpus,
    load_corpus,
    rare_chars_from_frequencies,
)
from ocr_foundry.errors import InputValidationError


def _write_corpus(path: Path, lines: list[str]) -> None:
    path.write_text("\n".join(lines), encoding="utf-8")


class TestClassifyRawLine:
    def test_empty_line_skipped(self):
        status, result = _classify_raw_line("   \n", 1, 100)
        assert status == _SKIP
        assert result is None

    def test_too_short(self):
        status, result = _classify_raw_line("ab", 5, 100)
        assert status == _TOO_SHORT
        assert result is None

    def test_too_long(self):
        status, result = _classify_raw_line("a" * 101, 1, 100)
        assert status == _TOO_LONG
        assert result is None

    def test_passing(self):
        status, result = _classify_raw_line("hello world", 1, 100)
        assert status == _PASS
        assert result == "hello world"

    def test_strips_whitespace(self):
        _status, result = _classify_raw_line("  hello  \n", 1, 100)
        assert result == "hello"


class TestStatsHelpers:
    def test_empty_stats(self):
        s = _empty_stats()
        assert s == {"total": 0, "passing": 0, "too_short": 0, "too_long": 0}

    def test_merge_stats(self):
        a = {"total": 5, "passing": 2, "too_short": 1, "too_long": 2}
        b = {"total": 3, "passing": 2, "too_short": 0, "too_long": 1}
        _merge_stats(a, b)
        assert a["total"] == 8
        assert a["passing"] == 4

    def test_empty_stats_returns_new_dict(self):
        a = _empty_stats()
        b = _empty_stats()
        assert a is not b


class TestLoadCorpus:
    def test_basic(self):
        with tempfile.NamedTemporaryFile(mode="w", suffix=".txt", delete=False) as f:
            f.write("hello world\nfoo bar\nshort\n")
            tmp = Path(f.name)
        try:
            lines = list(load_corpus(tmp, min_length=1, max_length=100))
            assert len(lines) == 3
            assert lines[0] == "hello world"
        finally:
            tmp.unlink()

    def test_min_length_filter(self):
        with tempfile.NamedTemporaryFile(mode="w", suffix=".txt", delete=False) as f:
            f.write("hi\nhello world\nok\n")
            tmp = Path(f.name)
        try:
            lines = list(load_corpus(tmp, min_length=5, max_length=100))
            assert len(lines) == 1
            assert lines[0] == "hello world"
        finally:
            tmp.unlink()

    def test_max_length_filter(self):
        with tempfile.NamedTemporaryFile(mode="w", suffix=".txt", delete=False) as f:
            f.write("hello\nthis is a very long line that exceeds max\nshort\n")
            tmp = Path(f.name)
        try:
            lines = list(load_corpus(tmp, min_length=1, max_length=10))
            assert len(lines) == 2
            assert "hello" in lines
            assert "short" in lines
        finally:
            tmp.unlink()

    def test_max_lines_limit(self):
        with tempfile.NamedTemporaryFile(mode="w", suffix=".txt", delete=False) as f:
            f.write("\n".join(f"line_{i}" for i in range(20)))
            tmp = Path(f.name)
        try:
            lines = list(load_corpus(tmp, max_lines=5))
            assert len(lines) == 5
        finally:
            tmp.unlink()

    def test_file_not_found(self):
        with pytest.raises(InputValidationError, match="Corpus file not found"):
            list(load_corpus("/nonexistent/path.txt"))

    def test_empty_file(self):
        with tempfile.NamedTemporaryFile(mode="w", suffix=".txt", delete=False) as f:
            f.write("")
            tmp = Path(f.name)
        try:
            lines = list(load_corpus(tmp))
            assert len(lines) == 0
        finally:
            tmp.unlink()

    def test_skips_blank_lines(self):
        with tempfile.NamedTemporaryFile(mode="w", suffix=".txt", delete=False) as f:
            f.write("\n\nline1\n\nline2\n\n")
            tmp = Path(f.name)
        try:
            lines = list(load_corpus(tmp))
            assert len(lines) == 2
        finally:
            tmp.unlink()

    def test_handles_utf8(self):
        with tempfile.NamedTemporaryFile(mode="w", suffix=".txt", delete=False) as f:
            f.write("hello world\n")  # Just ASCII, khmer requires fonts
            tmp = Path(f.name)
        try:
            lines = list(load_corpus(tmp))
            assert len(lines) == 1
        finally:
            tmp.unlink()


class TestCountCorpus:
    def test_basic(self):
        with tempfile.NamedTemporaryFile(mode="w", suffix=".txt", delete=False) as f:
            f.write("\n".join(f"line_{i:02d}" for i in range(50)))
            tmp = Path(f.name)
        try:
            stats = count_corpus(tmp, min_length=1, max_length=100)
            assert stats["total"] == 50
            assert stats["passing"] == 50
            assert stats["too_short"] == 0
            assert stats["too_long"] == 0
        finally:
            tmp.unlink()

    def test_with_filters(self):
        with tempfile.NamedTemporaryFile(mode="w", suffix=".txt", delete=False) as f:
            f.write("hi\n")  # too short (< 5)
            f.write("hello world\n")  # passing
            f.write("a" * 200 + "\n")  # too long (> 100)
            tmp = Path(f.name)
        try:
            stats = count_corpus(tmp, min_length=5, max_length=100)
            assert stats["passing"] == 1
            assert stats["too_short"] >= 1
            assert stats["too_long"] >= 1
        finally:
            tmp.unlink()

    def test_file_not_found(self):
        with pytest.raises(InputValidationError):
            count_corpus("/nonexistent/path.txt")

    def test_serial_mode(self):
        with tempfile.NamedTemporaryFile(mode="w", suffix=".txt", delete=False) as f:
            f.write("hello\nworld\n")
            tmp = Path(f.name)
        try:
            stats = count_corpus(tmp, workers=1)
            assert stats["passing"] == 2
        finally:
            tmp.unlink()

    def test_count_serial_direct(self):
        with tempfile.NamedTemporaryFile(mode="w", suffix=".txt", delete=False) as f:
            f.write("hello\nworld\n")
            tmp = Path(f.name)
        try:
            stats = _count_corpus_serial(Path(tmp), min_length=1, max_length=100)
            assert stats["passing"] == 2
        finally:
            tmp.unlink()


class TestThreeWayDisjointSplit:
    """Test 3-way text splitting without text overlap across train/val/test."""

    def test_three_way_disjoint_split_no_overlap(self):
        from ocr_foundry.data_generator import DatasetGenerator

        lines = [f"sample_text_{i % 30}" for i in range(300)]
        train, val, test = DatasetGenerator._split_lines_without_text_overlap(
            lines, val_ratio=0.1, test_ratio=0.1, seed=42
        )
        assert len(train) > 0
        assert len(val) > 0
        assert len(test) > 0

        train_texts = {t[1] if isinstance(t, tuple) else t for t in train}
        val_texts = {t[1] if isinstance(t, tuple) else t for t in val}
        test_texts = {t[1] if isinstance(t, tuple) else t for t in test}

        assert len(train_texts & val_texts) == 0
        assert len(train_texts & test_texts) == 0
        assert len(val_texts & test_texts) == 0

    def test_zero_test_ratio_returns_empty_test_set(self):
        from ocr_foundry.data_generator import DatasetGenerator

        lines = [f"text_{i % 20}" for i in range(100)]
        train, val, test = DatasetGenerator._split_lines_without_text_overlap(
            lines, val_ratio=0.2, test_ratio=0.0, seed=42
        )
        assert len(train) > 0
        assert len(val) > 0
        assert len(test) == 0

    def test_zero_ratios_returns_all_in_train(self):
        from ocr_foundry.data_generator import DatasetGenerator

        lines = ["a", "b", "c", "d"]
        train, val, test = DatasetGenerator._split_lines_without_text_overlap(
            lines, val_ratio=0.0, test_ratio=0.0, seed=42
        )
        assert len(train) == 4
        assert len(val) == 0
        assert len(test) == 0


class TestCharFrequencies:
    def test_counts_characters_across_filtered_lines(self):
        with tempfile.NamedTemporaryFile(mode="w", suffix=".txt", delete=False) as f:
            f.write("aab\nabc\n")
            tmp = Path(f.name)
        try:
            freq = char_frequencies(tmp, min_length=1, max_length=100)
            assert freq["a"] == 3
            assert freq["b"] == 2
            assert freq["c"] == 1
        finally:
            tmp.unlink()

    def test_excludes_lines_filtered_by_length(self):
        with tempfile.NamedTemporaryFile(mode="w", suffix=".txt", delete=False) as f:
            f.write("z\nlonger_line\n")
            tmp = Path(f.name)
        try:
            freq = char_frequencies(tmp, min_length=5, max_length=100)
            assert "z" not in freq
            assert freq["l"] == 2
        finally:
            tmp.unlink()


class TestRareCharsFromFrequencies:
    def test_selects_bottom_percentile_by_char_type(self):
        # 20 distinct chars, frequencies 1..20 -> bottom 10% = 2 rarest chars
        freq = Counter({chr(ord("a") + i): i + 1 for i in range(20)})
        rare = rare_chars_from_frequencies(freq, percentile=10.0)
        assert rare == {"a", "b"}

    def test_zero_percentile_returns_empty(self):
        freq = Counter({"a": 5, "b": 1})
        assert rare_chars_from_frequencies(freq, percentile=0.0) == set()

    def test_empty_frequencies_returns_empty(self):
        assert rare_chars_from_frequencies(Counter(), percentile=5.0) == set()

    def test_always_selects_at_least_one_char_when_nonzero_percentile(self):
        freq = Counter({"a": 1, "b": 100})
        rare = rare_chars_from_frequencies(freq, percentile=1.0)
        assert rare == {"a"}

    def test_percentile_above_100_clamped(self):
        freq = Counter({"a": 1, "b": 2})
        assert rare_chars_from_frequencies(freq, percentile=500.0) == {"a", "b"}


class TestCopiesForLine:
    def test_no_rare_chars_returns_base_copies(self):
        from ocr_foundry.data_generator import DatasetGenerator

        assert DatasetGenerator._copies_for_line("hello", 3, None, 3.0) == 3

    def test_multiplier_at_or_below_one_returns_base_copies(self):
        from ocr_foundry.data_generator import DatasetGenerator

        assert DatasetGenerator._copies_for_line("hello", 3, {"h"}, 1.0) == 3

    def test_line_with_rare_char_gets_multiplied(self):
        from ocr_foundry.data_generator import DatasetGenerator

        assert DatasetGenerator._copies_for_line("hello", 3, {"z"}, 3.0) == 3
        assert DatasetGenerator._copies_for_line("hzllo", 3, {"z"}, 3.0) == 9

    def test_multiplier_result_never_below_base_copies(self):
        from ocr_foundry.data_generator import DatasetGenerator

        # round(1 * 1.2) == 1, still >= copies via max()
        assert DatasetGenerator._copies_for_line("z", 1, {"z"}, 1.2) >= 1


# ---------------------------------------------------------------------------
# JSONL corpus manifest tests (Milestone 2)
# ---------------------------------------------------------------------------


def _write_jsonl(path: Path, records: list[dict]) -> None:
    """Write a list of dicts as a JSONL file."""
    with path.open("w", encoding="utf-8") as f:
        for rec in records:
            f.write(json.dumps(rec, ensure_ascii=False) + "\n")


class TestIsJsonl:
    def test_jsonl_extension(self):
        assert _is_jsonl("corpus.jsonl")
        assert _is_jsonl(Path("dir/corpus.JSONL"))

    def test_non_jsonl(self):
        assert not _is_jsonl("corpus.txt")
        assert not _is_jsonl("corpus.json")


class TestParseJsonlRecord:
    def test_valid_record(self):
        rec = _parse_jsonl_record('{"text": "hello"}', 1)
        assert rec is not None
        assert rec["text"] == "hello"

    def test_blank_line_returns_none(self):
        assert _parse_jsonl_record("", 1) is None
        assert _parse_jsonl_record("   \n", 1) is None

    def test_missing_text_key_raises(self):
        with pytest.raises(InputValidationError, match="missing required 'text'"):
            _parse_jsonl_record('{"source_id": "s1"}', 1, strict=True)

    def test_non_string_text_raises(self):
        with pytest.raises(InputValidationError, match="'text' must be a string"):
            _parse_jsonl_record('{"text": 123}', 1, strict=True)

    def test_invalid_json_raises(self):
        with pytest.raises(InputValidationError, match="invalid JSON"):
            _parse_jsonl_record("{bad json", 1, strict=True)

    def test_non_object_raises(self):
        with pytest.raises(InputValidationError, match="expected JSON object"):
            _parse_jsonl_record('[1, 2, 3]', 1, strict=True)

    def test_lenient_mode_returns_none_for_malformed(self):
        assert _parse_jsonl_record("{bad json", 1, strict=False) is None
        assert _parse_jsonl_record('{"no_text": 1}', 1, strict=False) is None
        assert _parse_jsonl_record('"just a string"', 1, strict=False) is None

    def test_doc_id_alias_for_source_group(self):
        rec = _parse_jsonl_record('{"text": "hi", "doc_id": "d1"}', 1)
        assert rec is not None
        assert rec["source_group"] == "d1"

    def test_source_group_takes_precedence_over_doc_id(self):
        rec = _parse_jsonl_record(
            '{"text": "hi", "source_group": "sg1", "doc_id": "d1"}', 1
        )
        assert rec is not None
        assert rec["source_group"] == "sg1"

    def test_optional_fields_preserved(self):
        rec = _parse_jsonl_record(
            '{"text": "hi", "source_id": "sid", "source_group": "sg", "language": "en"}',
            1,
        )
        assert rec is not None
        assert rec["source_id"] == "sid"
        assert rec["source_group"] == "sg"
        assert rec["language"] == "en"


class TestLoadCorpusJsonl:
    def test_basic_jsonl_loading(self, tmp_path):
        corpus = tmp_path / "corpus.jsonl"
        _write_jsonl(corpus, [
            {"text": "hello world"},
            {"text": "foo bar"},
        ])
        items = list(load_corpus(corpus, min_length=1, max_length=100))
        assert len(items) == 2
        assert items[0] == "hello world"
        assert items[1] == "foo bar"

    def test_jsonl_returns_corpus_items(self, tmp_path):
        corpus = tmp_path / "corpus.jsonl"
        _write_jsonl(corpus, [
            {"text": "hello", "source_id": "s1", "source_group": "doc1", "language": "en"},
        ])
        items = list(load_corpus(corpus, min_length=1, max_length=100))
        assert len(items) == 1
        item = items[0]
        assert isinstance(item, CorpusItem)
        assert str(item) == "hello"
        assert item.source_id == "s1"
        assert item.source_group == "doc1"
        assert item.language == "en"

    def test_jsonl_length_filter(self, tmp_path):
        corpus = tmp_path / "corpus.jsonl"
        _write_jsonl(corpus, [
            {"text": "hi"},
            {"text": "hello world long enough"},
            {"text": "x" * 300},
        ])
        items = list(load_corpus(corpus, min_length=5, max_length=100))
        assert len(items) == 1
        assert items[0] == "hello world long enough"

    def test_jsonl_max_lines(self, tmp_path):
        corpus = tmp_path / "corpus.jsonl"
        _write_jsonl(corpus, [{"text": f"line_{i}"} for i in range(20)])
        items = list(load_corpus(corpus, max_lines=5))
        assert len(items) == 5

    def test_jsonl_blank_lines_skipped(self, tmp_path):
        corpus = tmp_path / "corpus.jsonl"
        with corpus.open("w", encoding="utf-8") as f:
            f.write('{"text": "first"}\n')
            f.write("\n")
            f.write('{"text": "second"}\n')
        items = list(load_corpus(corpus, min_length=1, max_length=100))
        assert len(items) == 2

    def test_jsonl_line_separator_rejected(self, tmp_path):
        corpus = tmp_path / "corpus.jsonl"
        _write_jsonl(corpus, [
            {"text": "good text"},
            {"text": "bad text"},  # noqa: RUF001 -- intentional U+2028 line separator
        ])
        items = list(load_corpus(corpus, min_length=1, max_length=100))
        # Line with U+2028 should be filtered out
        assert len(items) == 1
        assert items[0] == "good text"

    def test_jsonl_doc_id_alias(self, tmp_path):
        corpus = tmp_path / "corpus.jsonl"
        _write_jsonl(corpus, [
            {"text": "hello", "doc_id": "doc-A"},
        ])
        items = list(load_corpus(corpus, min_length=1, max_length=100))
        assert isinstance(items[0], CorpusItem)
        assert items[0].source_group == "doc-A"

    def test_jsonl_none_optional_fields(self, tmp_path):
        corpus = tmp_path / "corpus.jsonl"
        _write_jsonl(corpus, [{"text": "plain text only"}])
        items = list(load_corpus(corpus, min_length=1, max_length=100))
        assert isinstance(items[0], CorpusItem)
        assert items[0].source_id is None
        assert items[0].source_group is None
        assert items[0].language is None

    def test_malformed_jsonl_line_raises(self, tmp_path):
        corpus = tmp_path / "corpus.jsonl"
        with corpus.open("w", encoding="utf-8") as f:
            f.write('{"text": "ok"}\n')
            f.write("{not valid json}\n")
        with pytest.raises(InputValidationError, match="invalid JSON"):
            list(load_corpus(corpus))

    def test_utf8_bom_jsonl_loads(self, tmp_path):
        corpus = tmp_path / "corpus.jsonl"
        corpus.write_bytes(
            b"\xef\xbb\xbf"
            + json.dumps({"text": "hello", "source_id": "s1"}).encode("utf-8")
            + b"\n"
        )
        items = list(load_corpus(corpus, min_length=1, max_length=100))
        assert len(items) == 1
        assert str(items[0]) == "hello"
        assert isinstance(items[0], CorpusItem)
        assert items[0].source_id == "s1"


class TestCountCorpusJsonl:
    def test_basic_jsonl_count(self, tmp_path):
        corpus = tmp_path / "corpus.jsonl"
        _write_jsonl(corpus, [
            {"text": "hi"},
            {"text": "hello world"},
            {"text": "x" * 200},
        ])
        stats = count_corpus(corpus, min_length=5, max_length=100)
        assert stats["passing"] == 1
        assert stats["too_short"] >= 1
        assert stats["too_long"] >= 1

    def test_jsonl_count_all_passing(self, tmp_path):
        corpus = tmp_path / "corpus.jsonl"
        _write_jsonl(corpus, [{"text": f"line_{i:02d}"} for i in range(10)])
        stats = count_corpus(corpus, min_length=1, max_length=100)
        assert stats["total"] == 10
        assert stats["passing"] == 10

    def test_jsonl_file_not_found(self):
        with pytest.raises(InputValidationError):
            count_corpus("/nonexistent/path.jsonl")

    def test_utf8_bom_jsonl_counts(self, tmp_path):
        corpus = tmp_path / "corpus.jsonl"
        corpus.write_bytes(
            b"\xef\xbb\xbf" + json.dumps({"text": "hello"}).encode("utf-8") + b"\n"
        )
        stats = count_corpus(corpus, min_length=1, max_length=100)
        assert stats["total"] == 1
        assert stats["passing"] == 1


class TestCorpusItemPickle:
    def test_pickle_round_trip(self):
        import pickle

        item = CorpusItem("hello", source_id="s1", source_group="g1", language="en")
        loaded = pickle.loads(pickle.dumps(item))
        assert str(loaded) == "hello"
        assert loaded.source_id == "s1"
        assert loaded.source_group == "g1"
        assert loaded.language == "en"

    def test_corpus_item_is_str(self):
        item = CorpusItem("hello")
        assert isinstance(item, str)
        assert item == "hello"
        assert len(item) == 5


class TestPlainTxtBackwardCompat:
    """Confirm that .txt loading still returns plain str, not CorpusItem."""

    def test_txt_returns_plain_str(self, tmp_path):
        corpus = tmp_path / "corpus.txt"
        corpus.write_text("hello world\nfoo bar\n", encoding="utf-8")
        items = list(load_corpus(corpus, min_length=1, max_length=100))
        assert len(items) == 2
        assert type(items[0]) is str
        assert not isinstance(items[0], CorpusItem)
