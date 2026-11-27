"""Offline, stdlib-only scoring of explicitly paired OCR JSONL transcripts.

See docs/EVALUATION.md for the input schema, metric semantics, and heldout protocol.
This module neither runs an OCR model nor loads synthetic generation dependencies.
"""

from __future__ import annotations

import json
import unicodedata
from dataclasses import dataclass
from pathlib import Path
from typing import TYPE_CHECKING, Any

if TYPE_CHECKING:
    from collections.abc import Mapping, Sequence
    from os import PathLike


@dataclass(frozen=True)
class _Sample:
    text: str
    language: str


def _string(value: object, field: str, context: str, *, nonempty: bool = False) -> str:
    if not isinstance(value, str) or (nonempty and not value.strip()):
        qualifier = "nonempty " if nonempty else ""
        raise ValueError(f"{context}: {field} must be a {qualifier}string")
    try:
        value.encode("utf-8")
    except UnicodeEncodeError as exc:
        raise ValueError(f"{context}: {field} contains an unpaired Unicode surrogate") from exc
    return value


def _invalid_constant(value: str) -> None:
    raise ValueError(f"invalid JSON constant {value}")


def _read_samples(path: str | PathLike[str], *, reference: bool) -> dict[str, _Sample]:
    samples: dict[str, _Sample] = {}
    role = "reference" if reference else "prediction"
    try:
        with Path(path).open(encoding="utf-8") as stream:
            for line_number, line in enumerate(stream, 1):
                context = f"{role} {path}:{line_number}"
                try:
                    record = json.loads(line, parse_constant=_invalid_constant)
                except ValueError as exc:
                    raise ValueError(f"{context}: invalid JSON: {exc}") from exc
                if not isinstance(record, dict):
                    raise ValueError(f"{context}: each record must be a JSON object")
                sample_id = _string(record.get("id"), "id", context, nonempty=True)
                if sample_id in samples:
                    raise ValueError(f"{context}: duplicate id {sample_id!r}")
                text = _string(record.get("text"), "text", context)
                language = "und"
                if reference:
                    metadata = record.get("metadata", {})
                    if not isinstance(metadata, dict):
                        raise ValueError(f"{context}: metadata must be a JSON object")
                    language = _string(
                        metadata.get("language", "und"),
                        "metadata.language",
                        context,
                        nonempty=True,
                    )
                samples[sample_id] = _Sample(text, language)
    except UnicodeDecodeError as exc:
        raise ValueError(f"{role} {path}: invalid UTF-8: {exc}") from exc
    if not samples:
        raise ValueError(f"{role} {path}: empty corpus")
    return samples


def _edit_distance(reference: Sequence[str], prediction: Sequence[str]) -> int:
    """Unit-cost Levenshtein distance, with memory linear in the shorter sequence."""
    if len(reference) < len(prediction):
        reference, prediction = prediction, reference
    previous = list(range(len(prediction) + 1))
    for row, expected in enumerate(reference, 1):
        current = [row]
        for column, actual in enumerate(prediction, 1):
            current.append(
                min(
                    previous[column] + 1,
                    current[column - 1] + 1,
                    previous[column - 1] + (expected != actual),
                )
            )
        previous = current
    return previous[-1]


@dataclass
class _Counts:
    samples: int = 0
    exact_lines: int = 0
    empty_reference_lines: int = 0
    character_edits: int = 0
    reference_characters: int = 0
    word_edits: int = 0
    reference_words: int = 0

    def metrics(self, *, words: bool) -> dict[str, Any]:
        result = {
            "samples": self.samples,
            "exact_lines": self.exact_lines,
            "line_accuracy": self.exact_lines / self.samples,
            "empty_reference_lines": self.empty_reference_lines,
            "character_edits": self.character_edits,
            "reference_characters": self.reference_characters,
            "cer": (
                self.character_edits / self.reference_characters
                if self.reference_characters
                else None
            ),
        }
        if words:
            result.update(
                word_edits=self.word_edits,
                reference_words=self.reference_words,
                wer=self.word_edits / self.reference_words if self.reference_words else None,
            )
        return result


def _score(
    references: dict[str, _Sample],
    predictions: dict[str, _Sample],
    *,
    normalization: str,
    words: bool,
) -> dict[str, Any]:
    overall = _Counts()
    by_language: dict[str, _Counts] = {}
    for sample_id, reference in references.items():
        expected = reference.text
        actual = predictions[sample_id].text
        if normalization == "NFC":
            expected = unicodedata.normalize("NFC", expected)
            actual = unicodedata.normalize("NFC", actual)
        character_edits = _edit_distance(expected, actual)
        expected_words = expected.split() if words else []
        word_edits = _edit_distance(expected_words, actual.split()) if words else 0
        group = by_language.setdefault(reference.language, _Counts())
        for counts in (overall, group):
            counts.samples += 1
            counts.exact_lines += expected == actual
            counts.empty_reference_lines += not expected
            counts.character_edits += character_edits
            counts.reference_characters += len(expected)
            counts.word_edits += word_edits
            counts.reference_words += len(expected_words)
    return {
        "overall": overall.metrics(words=words),
        "by_language": {
            language: counts.metrics(words=words)
            for language, counts in sorted(by_language.items())
        },
    }


def score_records(
    references: Mapping[str, tuple[str, str]],
    predictions: Mapping[str, str],
    *,
    normalization: str = "none",
    word_tokenization: str | None = None,
) -> dict[str, Any]:
    """Score in-memory records with the same semantics as ``evaluate_files``.

    ``references`` maps each ID to ``(text, group label)``; ``predictions`` maps
    each ID to predicted text. The ID sets must match exactly and be nonempty.
    Returns the ``evaluate_files`` report; ``by_language`` is keyed by the supplied
    group labels, so callers may group by any reference attribute.
    """
    _check_options(normalization, word_tokenization)
    if not references:
        raise ValueError("reference records: empty corpus")
    missing = sorted(references.keys() - predictions.keys())
    extra = sorted(predictions.keys() - references.keys())
    if missing or extra:
        raise ValueError(
            f"sample ID mismatch: missing prediction IDs {missing!r}; "
            f"extra prediction IDs {extra!r}"
        )
    return _report(
        {key: _Sample(text, group) for key, (text, group) in references.items()},
        {key: _Sample(text, "und") for key, text in predictions.items()},
        normalization=normalization,
        word_tokenization=word_tokenization,
    )


def _check_options(normalization: str, word_tokenization: str | None) -> None:
    if normalization not in ("none", "NFC"):
        raise ValueError("normalization must be 'none' or 'NFC'")
    if word_tokenization not in (None, "whitespace"):
        raise ValueError("word_tokenization must be None or 'whitespace'")


def _report(
    references: dict[str, _Sample],
    predictions: dict[str, _Sample],
    *,
    normalization: str,
    word_tokenization: str | None,
) -> dict[str, Any]:
    words = word_tokenization == "whitespace"
    result: dict[str, Any] = {
        "schema_version": 1,
        "normalization": normalization,
        "word_tokenization": word_tokenization,
        "unicode_version": unicodedata.unidata_version,
        "raw": _score(references, predictions, normalization="none", words=words),
    }
    if normalization == "NFC":
        result["normalized"] = _score(references, predictions, normalization="NFC", words=words)
    return result


def evaluate_files(
    reference_path: str | PathLike[str],
    prediction_path: str | PathLike[str],
    *,
    normalization: str = "none",
    word_tokenization: str | None = None,
) -> dict[str, Any]:
    """Score UTF-8 JSONL files with identical explicit string IDs.

    Records require ``id`` and ``text`` strings. Reference ``metadata.language``
    supplies grouping (default ``und``); prediction metadata never supplies truth.
    ``normalization`` accepts ``none`` or ``NFC``. Raw metrics are always returned;
    NFC additionally returns a separate ``normalized`` report. WER is omitted
    unless ``word_tokenization='whitespace'`` is explicitly selected.

    CER/WER are corpus edit totals divided by reference totals, or None for a
    zero denominator. Empty reference lines still contribute insertion errors.
    A corpus with no records is an error. No text is stripped or case-folded.

    Return only JSON-serializable values, without writing files or printing.
    Raise ValueError for invalid options, encoding, records, or ID mismatches;
    raise OSError for file access failures. CLI adapters should catch both.
    """
    _check_options(normalization, word_tokenization)
    references = _read_samples(reference_path, reference=True)
    predictions = _read_samples(prediction_path, reference=False)
    missing = sorted(references.keys() - predictions.keys())
    extra = sorted(predictions.keys() - references.keys())
    if missing or extra:
        raise ValueError(
            f"sample ID mismatch: missing prediction IDs {missing!r}; "
            f"extra prediction IDs {extra!r}"
        )
    return _report(
        references, predictions, normalization=normalization, word_tokenization=word_tokenization
    )
