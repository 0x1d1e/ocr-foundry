"""Metric fixtures and strict pairing checks for offline OCR evaluation."""

from __future__ import annotations

import json
from typing import TYPE_CHECKING

import pytest

from ocr_foundry.evaluation import evaluate_files

if TYPE_CHECKING:
    from collections.abc import Sequence
    from pathlib import Path


def _write(path: Path, records: Sequence[object]) -> Path:
    path.write_text(
        "".join(json.dumps(record, ensure_ascii=False) + "\n" for record in records),
        encoding="utf-8",
    )
    return path


def _pair(tmp_path: Path, references: Sequence[object], predictions: Sequence[object]):
    return (
        _write(tmp_path / "reference.jsonl", references),
        _write(tmp_path / "prediction.jsonl", predictions),
    )


def test_corpus_cer_exact_lines_and_reference_language_grouping(tmp_path):
    paths = _pair(
        tmp_path,
        [
            {"id": "long", "text": "abcdefghij", "metadata": {"language": "en"}},
            {"id": "short", "text": "កា", "metadata": {"language": "km"}},
            {"id": "han", "text": "中文"},
        ],
        [
            {"id": "han", "text": "中文"},
            {"id": "short", "text": "ក", "metadata": {"language": "en"}},
            {"id": "long", "text": "abcdefghix", "metadata": {"language": "km"}},
        ],
    )
    result = evaluate_files(*paths)
    overall = result["raw"]["overall"]
    assert overall == {
        "samples": 3,
        "exact_lines": 1,
        "line_accuracy": 1 / 3,
        "empty_reference_lines": 0,
        "character_edits": 2,
        "reference_characters": 14,
        "cer": 2 / 14,
    }
    groups = result["raw"]["by_language"]
    assert groups["en"]["cer"] == 1 / 10
    assert groups["km"]["cer"] == 1 / 2
    assert groups["und"]["cer"] == 0
    assert result["normalization"] == "none"
    assert result["word_tokenization"] is None
    assert result["unicode_version"]
    assert "normalized" not in result
    assert "wer" not in overall
    json.dumps(result, allow_nan=False)


@pytest.mark.parametrize(
    "reference, prediction, distance",
    [("kitten", "sitting", 3), ("abcd", "acbd", 2), ("aaaa", "aa", 2)],
)
def test_unit_cost_alignment_fixtures(tmp_path, reference, prediction, distance):
    paths = _pair(
        tmp_path,
        [{"id": "a", "text": reference}],
        [{"id": "a", "text": prediction}],
    )
    metrics = evaluate_files(*paths)["raw"]["overall"]
    assert metrics["character_edits"] == distance
    assert metrics["cer"] == distance / len(reference)


def test_alignment_does_not_cross_line_boundaries(tmp_path):
    paths = _pair(
        tmp_path,
        [{"id": "a", "text": "ab"}, {"id": "b", "text": "c"}],
        [{"id": "a", "text": "a"}, {"id": "b", "text": "bc"}],
    )
    assert evaluate_files(*paths)["raw"]["overall"]["cer"] == 2 / 3


def test_ids_are_not_normalized_with_text(tmp_path):
    paths = _pair(
        tmp_path,
        [{"id": "é", "text": "a"}],
        [{"id": "é", "text": "a"}],
    )
    with pytest.raises(ValueError, match="sample ID mismatch"):
        evaluate_files(*paths, normalization="NFC")


def test_nfc_preserves_raw_and_counts_logical_codepoints(tmp_path):
    paths = _pair(
        tmp_path,
        [
            {"id": "accent", "text": "e\u0301", "metadata": {"language": "fr"}},
            {"id": "khmer", "text": "កា", "metadata": {"language": "km"}},
        ],
        [{"id": "accent", "text": "é"}, {"id": "khmer", "text": "ក"}],
    )
    raw = evaluate_files(*paths)["raw"]
    result = evaluate_files(*paths, normalization="NFC")
    assert result["raw"] == raw
    assert raw["overall"]["character_edits"] == 3
    assert raw["overall"]["reference_characters"] == 4
    assert raw["overall"]["cer"] == 3 / 4
    normalized = result["normalized"]
    assert normalized["overall"]["character_edits"] == 1
    assert normalized["overall"]["reference_characters"] == 3
    assert normalized["overall"]["cer"] == 1 / 3
    assert normalized["overall"]["line_accuracy"] == 1 / 2
    assert normalized["by_language"]["fr"]["line_accuracy"] == 1
    assert normalized["by_language"]["km"]["cer"] == 1 / 2


def test_whitespace_wer_is_explicit_and_corpus_weighted(tmp_path):
    paths = _pair(
        tmp_path,
        [
            {"id": "en", "text": "one two three"},
            {"id": "zh", "text": "中文"},
            {"id": "spaces", "text": " \t"},
        ],
        [
            {"id": "en", "text": "one\ttwo\nTHREE"},
            {"id": "zh", "text": "中"},
            {"id": "spaces", "text": "inserted"},
        ],
    )
    metrics = evaluate_files(*paths, word_tokenization="whitespace")["raw"]["overall"]
    assert metrics["word_edits"] == 3
    assert metrics["reference_words"] == 4
    assert metrics["wer"] == 3 / 4
    assert metrics["line_accuracy"] == 0
    assert metrics["reference_characters"] == 17


def test_nfc_applies_to_explicit_wer_too(tmp_path):
    paths = _pair(
        tmp_path,
        [{"id": "a", "text": "e\u0301 word"}],
        [{"id": "a", "text": "é word"}],
    )
    result = evaluate_files(*paths, normalization="NFC", word_tokenization="whitespace")
    assert result["raw"]["overall"]["wer"] == 1 / 2
    assert result["normalized"]["overall"]["wer"] == 0


@pytest.mark.parametrize("prediction, edits, accuracy", [("", 0, 1), ("abc", 3, 0)])
def test_all_empty_references_have_undefined_rates(tmp_path, prediction, edits, accuracy):
    paths = _pair(tmp_path, [{"id": "a", "text": ""}], [{"id": "a", "text": prediction}])
    result = evaluate_files(*paths, normalization="NFC", word_tokenization="whitespace")
    for report in (result["raw"], result["normalized"]):
        metrics = report["overall"]
        assert metrics["cer"] is None
        assert metrics["wer"] is None
        assert metrics["reference_characters"] == 0
        assert metrics["character_edits"] == edits
        assert metrics["word_edits"] == (1 if prediction else 0)
        assert metrics["empty_reference_lines"] == 1
        assert metrics["line_accuracy"] == accuracy
        assert report["by_language"]["und"] == metrics
    json.dumps(result, allow_nan=False)


def test_empty_reference_insertions_contribute_to_corpus_cer_over_one(tmp_path):
    paths = _pair(
        tmp_path,
        [
            {"id": "empty", "text": "", "metadata": {"language": "km"}},
            {"id": "a", "text": "a", "metadata": {"language": "en"}},
        ],
        [{"id": "empty", "text": "extra"}, {"id": "a", "text": ""}],
    )
    result = evaluate_files(*paths)["raw"]
    assert result["overall"]["cer"] == 6
    assert result["overall"]["empty_reference_lines"] == 1
    assert result["by_language"]["km"]["cer"] is None
    assert result["by_language"]["km"]["character_edits"] == 5


def test_raw_preserves_case_whitespace_and_zero_width_characters(tmp_path):
    paths = _pair(
        tmp_path,
        [{"id": "a", "text": " A\u200b "}],
        [{"id": "a", "text": "a"}],
    )
    result = evaluate_files(*paths, normalization="NFC")
    assert result["raw"]["overall"]["cer"] == 1
    assert result["normalized"] == result["raw"]


@pytest.mark.parametrize("side", [0, 1], ids=["reference", "prediction"])
def test_duplicate_ids_fail(tmp_path, side):
    records = [{"id": "a", "text": "a"}]
    inputs = [records.copy(), records.copy()]
    inputs[side].append({"id": "a", "text": "other"})
    with pytest.raises(ValueError, match="duplicate id 'a'"):
        evaluate_files(*_pair(tmp_path, *inputs))


@pytest.mark.parametrize(
    "predictions, message",
    [
        ([{"id": "a", "text": "a"}], "missing prediction IDs \\['b'\\]"),
        (
            [{"id": "a", "text": "a"}, {"id": "b", "text": "b"}, {"id": "c", "text": "c"}],
            "extra prediction IDs \\['c'\\]",
        ),
        ([{"id": "c", "text": "c"}], "missing prediction IDs \\['a', 'b'\\]"),
    ],
)
def test_id_mismatches_fail_instead_of_scoring_partial_corpus(tmp_path, predictions, message):
    references = [{"id": "a", "text": "a"}, {"id": "b", "text": "b"}]
    with pytest.raises(ValueError, match=message):
        evaluate_files(*_pair(tmp_path, references, predictions))


@pytest.mark.parametrize(
    "record, message",
    [
        ([], "JSON object"),
        (None, "JSON object"),
        ({"text": "a"}, "id must be a nonempty string"),
        ({"id": 1, "text": "a"}, "id must be a nonempty string"),
        ({"id": True, "text": "a"}, "id must be a nonempty string"),
        ({"id": " ", "text": "a"}, "id must be a nonempty string"),
        ({"id": "a"}, "text must be a string"),
        ({"id": "a", "text": None}, "text must be a string"),
        ({"id": "a", "text": 1}, "text must be a string"),
        ({"id": "a", "text": ["a"]}, "text must be a string"),
        ({"id": "a", "text": "a", "metadata": None}, "metadata must be a JSON object"),
        (
            {"id": "a", "text": "a", "metadata": {"language": 1}},
            "metadata.language must be a nonempty string",
        ),
        (
            {"id": "a", "text": "a", "metadata": {"language": ""}},
            "metadata.language must be a nonempty string",
        ),
    ],
)
def test_malformed_reference_types_fail_with_file_and_line(tmp_path, record, message):
    paths = _pair(tmp_path, [record], [{"id": "a", "text": "a"}])
    with pytest.raises(ValueError, match=message) as error:
        evaluate_files(*paths)
    assert "reference.jsonl:1:" in str(error.value)


@pytest.mark.parametrize("text", [None, 1, False, ["a"], {"text": "a"}])
def test_malformed_prediction_text_fails(tmp_path, text):
    paths = _pair(tmp_path, [{"id": "a", "text": "a"}], [{"id": "a", "text": text}])
    with pytest.raises(ValueError, match=r"prediction.*text must be a string"):
        evaluate_files(*paths)


@pytest.mark.parametrize("side", [0, 1], ids=["reference", "prediction"])
def test_empty_corpus_fails(tmp_path, side):
    inputs = [[{"id": "a", "text": "a"}], [{"id": "a", "text": "a"}]]
    inputs[side] = []
    with pytest.raises(ValueError, match="empty corpus"):
        evaluate_files(*_pair(tmp_path, *inputs))


@pytest.mark.parametrize("content", ['{"id":', "\n", "[]\n", '{"id":"a","text":NaN}\n'])
def test_invalid_jsonl_fails(tmp_path, content):
    paths = _pair(tmp_path, [{"id": "a", "text": "a"}], [{"id": "a", "text": "a"}])
    paths[1].write_text(content, encoding="utf-8")
    with pytest.raises(ValueError, match=r"prediction.*:1:"):
        evaluate_files(*paths)


def test_invalid_utf8_is_value_error(tmp_path):
    paths = _pair(tmp_path, [{"id": "a", "text": "a"}], [{"id": "a", "text": "a"}])
    paths[1].write_bytes(b"\xff\n")
    with pytest.raises(ValueError, match="invalid UTF-8"):
        evaluate_files(*paths)


def test_unpaired_surrogate_is_value_error(tmp_path):
    paths = _pair(tmp_path, [{"id": "a", "text": "a"}], [{"id": "a", "text": "a"}])
    paths[1].write_text('{"id":"a","text":"\\ud800"}\n', encoding="utf-8")
    with pytest.raises(ValueError, match="unpaired Unicode surrogate"):
        evaluate_files(*paths)


def test_file_access_failure_remains_oserror(tmp_path):
    with pytest.raises(OSError):
        evaluate_files(tmp_path / "missing.jsonl", tmp_path / "also-missing.jsonl")


@pytest.mark.parametrize(
    "options, message",
    [
        ({"normalization": "NFKC"}, "normalization"),
        ({"normalization": "nfc"}, "normalization"),
        ({"normalization": None}, "normalization"),
        ({"word_tokenization": "auto"}, "word_tokenization"),
        ({"word_tokenization": False}, "word_tokenization"),
    ],
)
def test_options_are_explicit(tmp_path, options, message):
    with pytest.raises(ValueError, match=message):
        evaluate_files(tmp_path / "missing.jsonl", tmp_path / "missing.jsonl", **options)
