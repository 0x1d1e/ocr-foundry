"""Tests for font, script, and degradation diagnostics."""

from __future__ import annotations

from types import MappingProxyType

import pytest

from ocr_foundry.diagnostics import (
    ScriptProfile,
    calculate_ctc_min_bounds,
    calculate_edit_distance,
    count_coeng_stacks,
    count_grapheme_clusters,
    count_independent_vowels,
    count_latin_digits,
    count_latin_punct,
    count_marks_diacritics,
    count_multiple_coeng_stacks,
    count_script_transitions,
    diagnose_pair,
    evaluate_ctc_feasibility,
    extract_script_profile,
    stratify_by_features,
)


def test_script_profile_khmer_monolingual():
    # សួស្តី: base, vowel mark 1, base, coeng, subconsonant, vowel mark 2
    text = "សួស្តី"
    profile = extract_script_profile(text)
    assert isinstance(profile, ScriptProfile)
    assert profile.char_count == 6
    assert profile.token_count == 1
    assert profile.cluster_count == 2
    assert profile.coeng_stacks == 1
    assert profile.multiple_coeng_stacks == 0
    assert profile.marks_diacritics == 2  # ួ, ី
    assert profile.independent_vowels == 0
    assert profile.khmer_digits == 0
    assert profile.latin_digits == 0
    assert profile.khmer_punct == 0
    assert profile.latin_punct == 0
    assert profile.script_transitions == 0
    assert profile.ctc_min_frames == 6

    # Test dictionary conversion and subscripting
    p_dict = profile.to_dict()
    assert p_dict["char_count"] == 6
    assert profile["coeng_stacks"] == 1


def test_script_profile_khmer_with_digits_and_punct():
    # កម្ពុជា ១២៣។ (Cambodia 123.)
    text = "កម្ពុជា ១២៣។"
    profile = extract_script_profile(text)
    assert profile.coeng_stacks == 1  # ម្ព
    assert profile.marks_diacritics == 2  # ុ, ា
    assert profile.khmer_digits == 3  # ១, ២, ៣
    assert profile.khmer_punct == 1  # ។
    assert profile.latin_digits == 0
    assert profile.latin_punct == 0
    assert profile.script_transitions == 0


def test_script_profile_independent_vowels():
    # ឧត្តម (U+17A7 is independent vowel QAQ)
    text = "ឧត្តម"
    profile = extract_script_profile(text)
    assert profile.independent_vowels == 1
    assert count_independent_vowels(text) == 1


def test_script_profile_latin_monolingual():
    text = "Hello world"
    profile = extract_script_profile(text)
    assert profile.char_count == 11
    assert profile.token_count == 2
    assert profile.cluster_count == 11
    assert profile.coeng_stacks == 0
    assert profile.multiple_coeng_stacks == 0
    assert profile.marks_diacritics == 0
    assert profile.script_transitions == 0
    # "ll" is a repeat: 11 + 1 = 12
    assert profile.ctc_min_frames == 12


def test_script_profile_latin_with_digits_and_punct():
    text = "Test 123, done!"
    profile = extract_script_profile(text)
    assert profile.latin_digits == 3  # 1, 2, 3
    assert profile.latin_punct == 2  # comma, exclamation
    assert profile.khmer_digits == 0
    assert profile.khmer_punct == 0
    assert profile.script_transitions == 0
    assert count_latin_digits(text) == 3
    assert count_latin_punct(text) == 2


def test_script_profile_latin_diacritics():
    # Combining mark: Cafe\u0301
    decomposed = "Cafe\u0301"
    p_dec = extract_script_profile(decomposed)
    assert p_dec.marks_diacritics == 1
    assert count_marks_diacritics(decomposed) == 1
    assert p_dec.script_transitions == 0
    assert count_script_transitions(decomposed) == 0

    # Precomposed mark: Café (U+00E9)
    precomposed = "Café"
    p_pre = extract_script_profile(precomposed)
    assert p_pre.marks_diacritics == 1
    assert count_marks_diacritics(precomposed) == 1
    assert p_pre.script_transitions == 0
    assert count_script_transitions(precomposed) == 0

    # Multiple diacritics
    naive = "na\u0308ive"
    assert count_marks_diacritics(naive) == 1
    assert count_script_transitions(naive) == 0
    assert count_script_transitions("naïve") == 0
    assert count_script_transitions("សួស្តី Cafe\u0301") == 1


def test_script_profile_bilingual_code_switching():
    assert count_script_transitions("Hello world") == 0
    assert count_script_transitions("សួស្តីកម្ពុជា") == 0
    assert count_script_transitions("សួស្តី Hello") == 1
    assert count_script_transitions("Hello សួស្តី") == 1
    assert count_script_transitions("សួស្តី Hello ពិភពលោក") == 2
    # Neutral numbers/spaces between scripts do not mask code-switch transition
    assert count_script_transitions("សួស្តី 123 Hello") == 1
    assert count_script_transitions("Cambodia (កម្ពុជា) - 2026") == 1
    assert count_script_transitions("សួស្តី Alpha បាទ Beta") == 3


def test_coeng_and_multiple_coeng_stacks():
    # Single coeng
    assert count_coeng_stacks("កម្ពុជា") == 1
    assert count_multiple_coeng_stacks("កម្ពុជា") == 0

    # Double coeng under one base consonant (សង្គ្រាម: \u17D2\u1782 and \u17D2\u179រ)
    assert count_coeng_stacks("សង្គ្រាម") == 2
    assert count_multiple_coeng_stacks("សង្គ្រាម") == 1

    # Two separate words with one coeng each
    text_two_singles = "កម្ពុជា និង តេស្ត"
    assert count_coeng_stacks(text_two_singles) == 2
    assert count_multiple_coeng_stacks(text_two_singles) == 0

    # Two words with double coeng stacks each
    text_two_doubles = "សង្គ្រាម និង សង្គ្រាម"
    assert count_coeng_stacks(text_two_doubles) == 4
    assert count_multiple_coeng_stacks(text_two_doubles) == 2

    # Triple stack under one consonant
    triple_stack = "\u1780\u17D2\u1780\u17D2\u1781\u17D2\u1782"
    assert count_coeng_stacks(triple_stack) == 3
    assert count_multiple_coeng_stacks(triple_stack) == 1

    # Intervening base consonant breaks multiple stack
    intervening = "\u1780\u17D2\u1780\u1781\u17D2\u1782"
    assert count_coeng_stacks(intervening) == 2
    assert count_multiple_coeng_stacks(intervening) == 0


def test_grapheme_clusters():
    assert count_grapheme_clusters("") == 0
    assert count_grapheme_clusters("a") == 1
    assert count_grapheme_clusters("abc") == 3
    assert count_grapheme_clusters("សួស្តី") == 2
    assert count_grapheme_clusters("សង្គ្រាម") == 3
    assert count_grapheme_clusters("Cafe\u0301") == 4
    assert count_grapheme_clusters("Café") == 4


def test_ctc_bounds_calculation():
    assert calculate_ctc_min_bounds("") == 0
    assert calculate_ctc_min_bounds("a") == 1
    assert calculate_ctc_min_bounds("abc") == 3
    assert calculate_ctc_min_bounds("aa") == 3  # 2 chars + 1 repeat
    assert calculate_ctc_min_bounds("aaa") == 5  # 3 chars + 2 repeats
    assert calculate_ctc_min_bounds("book") == 5  # 4 chars + 1 repeat ('oo')
    assert calculate_ctc_min_bounds("committee") == 12  # 9 chars + 3 repeats ('mm', 'tt', 'ee')


def test_evaluate_ctc_feasibility():
    text = "book"  # ctc_min_frames = 5
    # Stride 4:
    # width 40 -> available = 10, headroom = 5 (feasible)
    res = evaluate_ctc_feasibility(text, width=40, stride=4)
    assert res["ctc_min_frames"] == 5
    assert res["available_frames"] == 10
    assert res["headroom"] == 5
    assert res["feasible"] is True

    # width 24 -> available = 6, headroom = 1 (tight, feasible)
    res_tight = evaluate_ctc_feasibility(text, width=24, stride=4)
    assert res_tight["available_frames"] == 6
    assert res_tight["headroom"] == 1
    assert res_tight["feasible"] is True

    # width 20 -> available = 5, headroom = 0 (tight, feasible)
    res_zero = evaluate_ctc_feasibility(text, width=20, stride=4)
    assert res_zero["available_frames"] == 5
    assert res_zero["headroom"] == 0
    assert res_zero["feasible"] is True

    # width 16 -> available = 4, headroom = -1 (infeasible)
    res_infeasible = evaluate_ctc_feasibility(text, width=16, stride=4)
    assert res_infeasible["available_frames"] == 4
    assert res_infeasible["headroom"] == -1
    assert res_infeasible["feasible"] is False

    # Negative width handled gracefully
    res_neg = evaluate_ctc_feasibility(text, width=-10, stride=4)
    assert res_neg["available_frames"] == 0
    assert res_neg["headroom"] == -5
    assert res_neg["feasible"] is False

    # Zero width handled gracefully as infeasible
    res_zero_width = evaluate_ctc_feasibility(text, width=0, stride=4)
    assert res_zero_width["available_frames"] == 0
    assert res_zero_width["headroom"] == -5
    assert res_zero_width["feasible"] is False

    # Non-positive stride raises ValueError
    with pytest.raises(ValueError, match="stride must be a positive integer"):
        evaluate_ctc_feasibility(text, width=40, stride=0)


def test_calculate_edit_distance():
    assert calculate_edit_distance("", "") == 0
    assert calculate_edit_distance("abc", "abc") == 0
    assert calculate_edit_distance("abc", "abd") == 1
    assert calculate_edit_distance("abc", "") == 3
    assert calculate_edit_distance("", "abcd") == 4
    assert calculate_edit_distance("kitten", "sitting") == 3


def test_diagnose_pair_exact_match():
    ref = "សួស្តី"
    pred = "សួស្តី"
    diag = diagnose_pair(ref, pred, width=64, stride=4)
    assert diag["edit_distance"] == 0
    assert diag["exact_match"] is True
    assert diag["errors_by_feature"]["coeng_stacks"] == 0
    assert diag["errors_by_feature"]["marks_diacritics"] == 0
    assert diag["ctc_feasibility"] is not None
    assert diag["ctc_feasibility"]["feasible"] is True


def test_diagnose_pair_substitutions():
    ref = "សួស្តី"  # 1 coeng, 2 marks
    pred = "សួស្ត"  # deleted mark 'ី'
    diag = diagnose_pair(ref, pred)
    assert diag["edit_distance"] == 1
    assert diag["exact_match"] is False
    assert diag["errors_by_feature"]["marks_diacritics"] == 1
    assert diag["errors_by_feature"]["coeng_stacks"] == 0
    assert diag["ctc_feasibility"] is None


def test_stratify_by_features_comprehensive():
    s4_text = "Welcome to Cambodia and our school សាលារៀន"
    s5_text = "Hello សាលារៀន World សាលារៀន Today សាលារៀន Always សាលារៀន Forever!"

    references: dict[str, tuple[str, dict[str, object]]] = {
        # Sample 1: 0 coeng, 0 transitions, length 1-10, feasible CTC
        "s1": ("Hello", {"width": 80}),
        # Sample 2: 1 coeng, 0 transitions, length 1-10, tight CTC (ctc_min=6, width=28 -> avail=7, headroom=1)
        "s2": ("សួស្តី", {"width": 28}),
        # Sample 3: 2+ coeng, 0 transitions, length 11-25, infeasible CTC (ctc_min=19, width=24 -> avail=6, headroom=-13)
        "s3": ("សង្គ្រាមនិងសង្គ្រាម", {"width": 24}),
        # Sample 4: 0 coeng, 1 transition, length 26-50, feasible CTC
        "s4": (s4_text, {"width": 300}),
        # Sample 5: 0 coeng, 2+ transitions, length 51+, feasible CTC
        "s5": (s5_text, {"width": 500}),
    }

    predictions: dict[str, str] = {
        "s1": "Hello",  # exact match
        "s2": "សួស្ត",  # 1 edit
        "s3": "សង្គ្រាម",  # 11 edits
        "s4": s4_text,  # exact match
        "s5": "Hello world",  # truncated, edits
    }

    report = stratify_by_features(references, predictions, stride=4)

    # 1. Check Coeng Buckets
    coeng = report["coeng_buckets"]
    assert coeng["0"]["samples"] == 3  # s1, s4, s5
    assert coeng["1"]["samples"] == 1  # s2
    assert coeng["2+"]["samples"] == 1  # s3
    assert coeng["0"]["exact_lines"] == 2  # s1 and s4 exact
    assert coeng["1"]["exact_lines"] == 0
    assert coeng["2+"]["exact_lines"] == 0

    # 2. Check Script Transition Buckets
    trans = report["script_transition_buckets"]
    assert trans["0"]["samples"] == 3  # s1, s2, s3
    assert trans["1"]["samples"] == 1  # s4
    assert trans["2+"]["samples"] == 1  # s5
    assert trans["1"]["exact_lines"] == 1  # s4 exact

    # 3. Check Length Buckets
    length = report["length_buckets"]
    assert length["1-10"]["samples"] == 2  # s1 (5), s2 (6)
    assert length["11-25"]["samples"] == 1  # s3 (19)
    assert length["26-50"]["samples"] == 1  # s4 (42)
    assert length["51+"]["samples"] == 1  # s5 (65)
    assert length["1-10"]["exact_lines"] == 1  # s1

    # 4. Check CTC Headroom Status
    ctc = report["ctc_headroom_status"]
    assert ctc["feasible"]["samples"] == 3  # s1, s4, s5
    assert ctc["tight"]["samples"] == 1  # s2 (headroom 1)
    assert ctc["infeasible"]["samples"] == 1  # s3 (headroom -13)
    assert ctc["feasible"]["exact_lines"] == 2
    assert ctc["tight"]["exact_lines"] == 0
    assert ctc["infeasible"]["exact_lines"] == 0

    # 5. Check CER calculations and aliases
    assert report["coeng_stacks"] is report["coeng_buckets"]
    assert report["script_transitions"] is report["script_transition_buckets"]
    assert report["length"] is report["length_buckets"]
    assert report["ctc_headroom"] is report["ctc_headroom_status"]

    for bucket in ("0", "1", "2+"):
        b_data = coeng[bucket]
        if b_data["samples"] > 0:
            assert b_data["line_accuracy"] == b_data["exact_lines"] / b_data["samples"]
            assert b_data["cer"] == b_data["character_edits"] / b_data["reference_characters"]


def test_stratify_by_features_edge_cases():
    # Non-positive stride raises ValueError even on empty references
    with pytest.raises(ValueError, match="stride must be a positive integer"):
        stratify_by_features({}, {}, stride=0)
    with pytest.raises(ValueError, match="stride must be a positive integer"):
        stratify_by_features({}, {}, stride=-2)

    # Non-dict Mapping inputs and zero width / image_width -> infeasible
    references = MappingProxyType(
        {
            "w0": ("abc", MappingProxyType({"width": 0, "image_width": 200})),
            "iw0": ("xyz", MappingProxyType({"image_width": 0})),
            "empty_ref": ("", MappingProxyType({"width": 40})),
        }
    )
    predictions = MappingProxyType(
        {
            "w0": "abc",
            "iw0": "xyz",
            "empty_ref": "spurious",
        }
    )

    report = stratify_by_features(references, predictions, stride=4)

    ctc = report["ctc_headroom_status"]
    assert ctc["infeasible"]["samples"] == 2
    assert ctc["infeasible"]["exact_lines"] == 2
    assert ctc["feasible"]["samples"] == 1
    assert ctc["feasible"]["exact_lines"] == 0
    assert ctc["feasible"]["character_edits"] == len("spurious")
    assert ctc["feasible"]["reference_characters"] == 0
    assert ctc["feasible"]["cer"] is None

    # Empty ref with non-empty pred in length/coeng/transition buckets yields cer=None
    empty_only = stratify_by_features({"e1": ""}, {"e1": "extra"})
    b_len = empty_only["length_buckets"]["1-10"]
    assert b_len["samples"] == 1
    assert b_len["exact_lines"] == 0
    assert b_len["line_accuracy"] == 0.0
    assert b_len["character_edits"] == 5
    assert b_len["reference_characters"] == 0
    assert b_len["cer"] is None
