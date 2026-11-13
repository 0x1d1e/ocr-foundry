"""Controlled font, script, and degradation diagnostics.

Provides standard-library-only feature extraction, script profiling, CTC
temporal bounds feasibility analysis, paired prediction diagnosis, and
strata evaluation for Khmer, Latin, and mixed-script OCR lines.
"""

from __future__ import annotations

import math
import re
import string
import unicodedata
from collections.abc import Mapping
from dataclasses import asdict, dataclass
from typing import Any

# ---------------------------------------------------------------------------
# Feature extraction patterns and constants
# ---------------------------------------------------------------------------

_COENG_RE = re.compile(r"\u17D2[\u1780-\u17A2]")


def count_grapheme_clusters(text: str) -> int:
    """Count grapheme clusters in *text* per Indic/Khmer UAX #29 rules.

    Combines base consonants with subsequent virama/coeng sequences,
    dependent vowel signs, diacritics, and joiners (ZWJ/ZWNJ) without
    severing orthographic syllables.
    """
    if not text:
        return 0
    count = 0
    curr = False
    prev_is_virama = False
    prev_char = ""
    for c in text:
        if not curr:
            curr = True
            count += 1
            prev_char = c
            prev_is_virama = unicodedata.combining(c) == 9 or c == "\u17D2"
            continue
        # CRLF sequence
        if prev_char == "\r" and c == "\n":
            prev_char = c
            prev_is_virama = False
            continue
        cat = unicodedata.category(c)
        comb = unicodedata.combining(c)
        # Virama sequence binding (e.g. Khmer coeng followed by consonant)
        if prev_is_virama and (cat.startswith("L") or ("\u1780" <= c <= "\u17A2")):
            prev_is_virama = False
            prev_char = c
            continue
        # Combining marks, joiners, or nonspacing characters extend cluster
        if cat in ("Mn", "Mc", "Me") or c in ("\u200c", "\u200d") or comb > 0:
            prev_is_virama = comb == 9 or c == "\u17D2"
            prev_char = c
            continue
        # New base cluster starts
        count += 1
        prev_is_virama = comb == 9 or c == "\u17D2"
        prev_char = c
    return count


def count_coeng_stacks(text: str) -> int:
    """Count Khmer subscript consonant sequences (r"\\u17D2[\\u1780-\\u17A2]")."""
    return len(_COENG_RE.findall(text))


def count_multiple_coeng_stacks(text: str) -> int:
    """Count sequences of two or more coeng sequences without intervening base consonants."""
    matches = list(_COENG_RE.finditer(text))
    if len(matches) < 2:
        return 0

    multiple_count = 0
    current_run_len = 1

    for i in range(len(matches) - 1):
        gap = text[matches[i].end() : matches[i + 1].start()]
        # An intervening base consonant is any Khmer consonant not preceded by coeng
        has_base_consonant = any("\u1780" <= c <= "\u17A2" for c in gap)
        has_break = any(c.isspace() or unicodedata.category(c).startswith("P") for c in gap)
        if not has_base_consonant and not has_break:
            current_run_len += 1
        else:
            if current_run_len >= 2:
                multiple_count += 1
            current_run_len = 1

    if current_run_len >= 2:
        multiple_count += 1
    return multiple_count


def count_marks_diacritics(text: str) -> int:
    """Count Khmer vowel signs/diacritics and Latin combining/diacritic marks.

    Includes Khmer dependent vowels (U+17B6..U+17C5), Khmer signs (U+17C6..U+17D1,
    U+17D3), combining marks (Mn, Mc, Me), and Latin diacritical blocks/decompositions,
    excluding the Khmer coeng virama sign U+17D2 which is tracked under coeng stacks.
    """
    count = 0
    for c in text:
        cp = ord(c)
        # Khmer dependent vowels and diacritics
        if (0x17B6 <= cp <= 0x17C5) or (0x17C6 <= cp <= 0x17D1) or (cp == 0x17D3):
            count += 1
            continue
        # Exclude coeng sign U+17D2
        if cp == 0x17D2:
            continue
        # Standard combining marks or diacritical blocks
        cat = unicodedata.category(c)
        if (
            cat in ("Mn", "Mc", "Me")
            or (0x02B0 <= cp <= 0x02FF)  # Spacing Modifier Letters
            or (0x0300 <= cp <= 0x036F)  # Combining Diacritical Marks
            or (0x1AB0 <= cp <= 0x1AFF)  # Combining Diacritical Marks Extended
            or (0x1DC0 <= cp <= 0x1DFF)  # Combining Diacritical Marks Supplement
            or (0x20D0 <= cp <= 0x20FF)  # Combining Diacritical Marks for Symbols
            or cp in (0x00A8, 0x00AF, 0x00B4, 0x00B7, 0x00B8)
        ):
            count += 1
            continue
        # Precomposed Latin letters with diacritics
        decomp = unicodedata.decomposition(c)
        if decomp and not decomp.startswith("<"):
            parts = decomp.split()
            for part in parts:
                d_cp = int(part, 16)
                if (
                    (0x0300 <= d_cp <= 0x036F)
                    or (0x1AB0 <= d_cp <= 0x1AFF)
                    or (0x1DC0 <= d_cp <= 0x1DFF)
                    or (0x20D0 <= d_cp <= 0x20FF)
                    or (unicodedata.category(chr(d_cp)) in ("Mn", "Mc", "Me"))
                ):
                    count += 1
    return count


def count_independent_vowels(text: str) -> int:
    """Count Khmer independent vowels (U+17A3..U+17B3)."""
    return sum(1 for c in text if 0x17A3 <= ord(c) <= 0x17B3)


def count_khmer_digits(text: str) -> int:
    """Count Khmer digits (U+17E0..U+17E9)."""
    return sum(1 for c in text if 0x17E0 <= ord(c) <= 0x17E9)


def count_latin_digits(text: str) -> int:
    """Count standard ASCII/Latin digits (U+0030..U+0039)."""
    return sum(1 for c in text if "0" <= c <= "9")


def count_khmer_punct(text: str) -> int:
    """Count Khmer punctuation marks (U+17D4..U+17DA)."""
    return sum(1 for c in text if 0x17D4 <= ord(c) <= 0x17DA)


def count_latin_punct(text: str) -> int:
    """Count standard Latin and general punctuation, excluding Khmer punctuation."""
    return sum(
        1
        for c in text
        if (not (0x17D4 <= ord(c) <= 0x17DA))
        and (c in string.punctuation or unicodedata.category(c).startswith("P"))
    )


def _get_char_script(c: str) -> str:
    """Determine script classification for character *c*, separating neutral elements."""
    cp = ord(c)
    cat = unicodedata.category(c)
    if cat.startswith(("Z", "P", "C", "S")) or c in ("\u200c", "\u200d"):
        return "Neutral"
    if "0" <= c <= "9":
        return "Neutral"
    # Khmer Unicode block
    if (0x1780 <= cp <= 0x17FF) or (0x19E0 <= cp <= 0x19FF):
        return "Khmr"
    if cat.startswith("M"):
        return "Neutral"
    name = unicodedata.name(c, "")
    if name.startswith("LATIN "):
        return "Latn"
    if cat.startswith("L"):
        return name.split()[0] if name else "Other"
    return "Neutral"


def count_script_transitions(text: str) -> int:
    """Count code-switching transitions between Khmer, Latin, and other non-neutral scripts."""
    current_script: str | None = None
    transitions = 0
    for c in text:
        s = _get_char_script(c)
        if s == "Neutral":
            continue
        if current_script is not None and s != current_script:
            transitions += 1
        current_script = s
    return transitions


# ---------------------------------------------------------------------------
# CTC temporal bounds calculation
# ---------------------------------------------------------------------------


def calculate_ctc_min_bounds(text: str) -> int:
    """Calculate minimum CTC output frames required to emit target *text*.

    Formula:
        T_min = L + sum_{i=1}^{L-1} I[y_i == y_{i+1}]
    where L is the label length, and consecutive identical labels require at
    least one separating blank/transition frame under standard CTC collapse.
    """
    if not text:
        return 0
    repeats = sum(1 for i in range(len(text) - 1) if text[i] == text[i + 1])
    return len(text) + repeats


def evaluate_ctc_feasibility(text: str, width: int, stride: int = 4) -> dict[str, Any]:
    """Evaluate whether an input crop of *width* pixels can represent *text* under CTC.

    Args:
        text: Target label sequence.
        width: Image crop width in pixels.
        stride: Temporal downsampling factor of the feature encoder (default: 4).

    Returns:
        Dictionary with ctc_min_frames, available_frames, headroom, and feasible flag.
    """
    if stride <= 0:
        raise ValueError("stride must be a positive integer")
    ctc_min = calculate_ctc_min_bounds(text)
    available = max(0, math.floor(width / stride))
    headroom = available - ctc_min
    return {
        "ctc_min_frames": ctc_min,
        "available_frames": available,
        "headroom": headroom,
        "feasible": headroom >= 0,
    }


# ---------------------------------------------------------------------------
# Profile dataclass and extractor
# ---------------------------------------------------------------------------


@dataclass(frozen=True)
class ScriptProfile:
    """Diagnostic profile detailing typographic, script, and CTC characteristics."""

    char_count: int
    token_count: int
    cluster_count: int
    coeng_stacks: int
    multiple_coeng_stacks: int
    marks_diacritics: int
    independent_vowels: int
    khmer_digits: int
    latin_digits: int
    khmer_punct: int
    latin_punct: int
    script_transitions: int
    ctc_min_frames: int

    def to_dict(self) -> dict[str, int]:
        """Convert profile to serializable dictionary."""
        return asdict(self)

    def __getitem__(self, key: str) -> int:
        """Allow subscript access to profile metrics."""
        return getattr(self, key)


def extract_script_profile(text: str) -> ScriptProfile:
    """Extract full script and complexity profile for a line transcript."""
    return ScriptProfile(
        char_count=len(text),
        token_count=len(text.split()),
        cluster_count=count_grapheme_clusters(text),
        coeng_stacks=count_coeng_stacks(text),
        multiple_coeng_stacks=count_multiple_coeng_stacks(text),
        marks_diacritics=count_marks_diacritics(text),
        independent_vowels=count_independent_vowels(text),
        khmer_digits=count_khmer_digits(text),
        latin_digits=count_latin_digits(text),
        khmer_punct=count_khmer_punct(text),
        latin_punct=count_latin_punct(text),
        script_transitions=count_script_transitions(text),
        ctc_min_frames=calculate_ctc_min_bounds(text),
    )


# ---------------------------------------------------------------------------
# Edit distance and pairwise diagnosis
# ---------------------------------------------------------------------------


def calculate_edit_distance(reference: str, prediction: str) -> int:
    """Unit-cost Levenshtein distance between *reference* and *prediction*."""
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


def diagnose_pair(
    ref_text: str, pred_text: str, width: int | None = None, stride: int = 4
) -> dict[str, Any]:
    """Diagnose differences between reference transcript and OCR prediction.

    Args:
        ref_text: Ground truth reference text.
        pred_text: OCR model predicted text.
        width: Optional line crop width in pixels for CTC headroom diagnosis.
        stride: Downsampling stride for CTC calculation (default: 4).

    Returns:
        Dictionary with edit distance, exact match status, reference profile,
        errors broken down by diagnostic feature axis, and CTC feasibility.
    """
    ref_prof = extract_script_profile(ref_text)
    pred_prof = extract_script_profile(pred_text)
    edit_dist = calculate_edit_distance(ref_text, pred_text)

    feature_keys = (
        "coeng_stacks",
        "multiple_coeng_stacks",
        "marks_diacritics",
        "independent_vowels",
        "khmer_digits",
        "latin_digits",
        "khmer_punct",
        "latin_punct",
        "script_transitions",
    )
    errors_by_feature = {k: abs(getattr(ref_prof, k) - getattr(pred_prof, k)) for k in feature_keys}

    ctc_feasibility = (
        evaluate_ctc_feasibility(ref_text, width, stride=stride) if width is not None else None
    )

    return {
        "edit_distance": edit_dist,
        "exact_match": ref_text == pred_text,
        "reference_profile": ref_prof,
        "profile": ref_prof,
        "prediction_profile": pred_prof,
        "errors_by_feature": errors_by_feature,
        "ctc_feasibility": ctc_feasibility,
    }


# ---------------------------------------------------------------------------
# Corpus stratification
# ---------------------------------------------------------------------------


@dataclass
class _BucketCounts:
    """Accumulator for evaluation metrics within a discrete stratum bucket."""

    samples: int = 0
    exact_lines: int = 0
    character_edits: int = 0
    reference_characters: int = 0

    def to_dict(self) -> dict[str, Any]:
        return {
            "samples": self.samples,
            "exact_lines": self.exact_lines,
            "line_accuracy": (self.exact_lines / self.samples) if self.samples > 0 else 0.0,
            "character_edits": self.character_edits,
            "reference_characters": self.reference_characters,
            "cer": (
                (self.character_edits / self.reference_characters)
                if self.reference_characters > 0
                else None
            ),
        }


def _bucket_coeng(count: int) -> str:
    if count == 0:
        return "0"
    if count == 1:
        return "1"
    return "2+"


def _bucket_transitions(count: int) -> str:
    if count == 0:
        return "0"
    if count == 1:
        return "1"
    return "2+"


def _bucket_length(length: int) -> str:
    if length <= 10:
        return "1-10"
    if length <= 25:
        return "11-25"
    if length <= 50:
        return "26-50"
    return "51+"


def _bucket_ctc(headroom: int) -> str:
    if headroom < 0:
        return "infeasible"
    if headroom <= 2:
        return "tight"
    return "feasible"


def stratify_by_features(
    references: Mapping[str, tuple[str, Mapping[str, Any]] | str],
    predictions: Mapping[str, str],
    stride: int = 4,
) -> dict[str, Any]:
    """Stratify OCR evaluation across script, length, and CTC complexity axes.

    Args:
        references: Mapping from sample ID to (ref_text, metadata_dict) or ref_text.
        predictions: Mapping from sample ID to predicted text.
        stride: CTC downsampling stride for headroom calculation.

    Returns:
        Strata breakdown across coeng buckets (0, 1, 2+), script transition
        buckets (0, 1, 2+), length buckets (1-10, 11-25, 26-50, 51+), and
        CTC headroom status (feasible, tight, infeasible).
    """
    if stride <= 0:
        raise ValueError("stride must be a positive integer")
    coeng_strata = {k: _BucketCounts() for k in ("0", "1", "2+")}
    trans_strata = {k: _BucketCounts() for k in ("0", "1", "2+")}
    length_strata = {k: _BucketCounts() for k in ("1-10", "11-25", "26-50", "51+")}
    ctc_strata = {k: _BucketCounts() for k in ("feasible", "tight", "infeasible")}

    for sample_id, ref_val in references.items():
        if isinstance(ref_val, tuple):
            ref_text = ref_val[0]
            meta: Mapping[str, Any] = (
                ref_val[1] if len(ref_val) > 1 and isinstance(ref_val[1], Mapping) else {}
            )
        else:
            ref_text = str(ref_val)
            meta = {}

        pred_text = predictions.get(sample_id, "")
        edits = calculate_edit_distance(ref_text, pred_text)
        exact = ref_text == pred_text
        ref_len = len(ref_text)

        prof = extract_script_profile(ref_text)

        # 1. Coeng bucket
        c_bucket = _bucket_coeng(prof.coeng_stacks)
        c_acc = coeng_strata[c_bucket]
        c_acc.samples += 1
        c_acc.exact_lines += int(exact)
        c_acc.character_edits += edits
        c_acc.reference_characters += ref_len

        # 2. Script transition bucket
        t_bucket = _bucket_transitions(prof.script_transitions)
        t_acc = trans_strata[t_bucket]
        t_acc.samples += 1
        t_acc.exact_lines += int(exact)
        t_acc.character_edits += edits
        t_acc.reference_characters += ref_len

        # 3. Length bucket
        l_bucket = _bucket_length(ref_len)
        l_acc = length_strata[l_bucket]
        l_acc.samples += 1
        l_acc.exact_lines += int(exact)
        l_acc.character_edits += edits
        l_acc.reference_characters += ref_len

        # 4. CTC headroom status (if width is specified)
        width = meta.get("width")
        if width is None:
            width = meta.get("image_width")
        if width is not None:
            feasibility = evaluate_ctc_feasibility(ref_text, int(width), stride=stride)
            ctc_b = _bucket_ctc(feasibility["headroom"])
            ctc_acc = ctc_strata[ctc_b]
            ctc_acc.samples += 1
            ctc_acc.exact_lines += int(exact)
            ctc_acc.character_edits += edits
            ctc_acc.reference_characters += ref_len

    coeng_dict = {b: acc.to_dict() for b, acc in coeng_strata.items()}
    trans_dict = {b: acc.to_dict() for b, acc in trans_strata.items()}
    length_dict = {b: acc.to_dict() for b, acc in length_strata.items()}
    ctc_dict = {b: acc.to_dict() for b, acc in ctc_strata.items()}

    return {
        "coeng_buckets": coeng_dict,
        "coeng_stacks": coeng_dict,
        "script_transition_buckets": trans_dict,
        "script_transitions": trans_dict,
        "length_buckets": length_dict,
        "length": length_dict,
        "ctc_headroom_status": ctc_dict,
        "ctc_headroom": ctc_dict,
    }
