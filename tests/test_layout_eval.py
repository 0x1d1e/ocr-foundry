"""Tests for offline layout, reading-order, and table-structure evaluation."""

from __future__ import annotations

import json

import pytest

from ocr_foundry.layout_eval import (
    iou,
    match_regions,
    reading_order_metrics,
    table_structure_teds,
)


def test_iou_perfect_partial_and_disjoint():
    box = {"x": 10, "y": 20, "w": 100, "h": 50}
    assert iou(box, dict(box)) == 1.0

    # Overlap region: x in [60, 110] -> 50, y in [20, 70] -> 50; inter=2500
    # Union: 5000 + 5000 - 2500 = 7500 -> 1/3
    partial = {"x": 60, "y": 20, "w": 100, "h": 50}
    assert iou(box, partial) == pytest.approx(2500 / 7500)

    # Touching edge only -> disjoint -> 0.0
    touching = {"x": 110, "y": 20, "w": 40, "h": 50}
    assert iou(box, touching) == 0.0

    disjoint = {"x": 500, "y": 500, "w": 20, "h": 20}
    assert iou(box, disjoint) == 0.0


def test_match_regions_greedy_ties_class_threshold_omissions_spurious():
    gt = [
        {"id": "gt-late", "x": 0, "y": 0, "w": 100, "h": 100, "reading_order": 5, "class": "text"},
        {"id": "gt-early", "x": 0, "y": 0, "w": 100, "h": 100, "reading_order": 1, "class": "text"},
        {"id": "gt-table", "x": 200, "y": 0, "w": 80, "h": 80, "reading_order": 2, "class": "table"},
        {"id": "gt-omitted", "x": 400, "y": 0, "w": 50, "h": 50, "reading_order": 3, "class": "text"},
    ]
    preds = [
        {"x": 0, "y": 0, "w": 100, "h": 100, "reading_order": 2, "class": "text"},
        # Same box & class as gt-table? No, class mismatch -> excluded even with IoU 1.0
        {"x": 200, "y": 0, "w": 80, "h": 80, "reading_order": 0, "class": "figure"},
        # Weak overlap with gt-omitted: 10x50 overlap = 500, union = 2500+2500-500 = 4500 -> IoU ~0.111 < 0.5
        {"x": 440, "y": 0, "w": 50, "h": 50, "reading_order": 1, "class": "text"},
    ]

    result = match_regions(gt, preds, iou_threshold=0.5)
    assert result["algorithm"] == "greedy-iou/1.0"
    assert result["iou_threshold"] == 0.5
    # Tie on IoU 1.0 broken deterministically in favor of smaller gt reading_order (index 1: gt-early)
    assert result["matched"] == [{"gt_index": 1, "pred_index": 0, "iou": 1.0}]
    assert result["omissions"] == [0, 2, 3]
    assert result["spurious"] == [1, 2]
    json.dumps(result, allow_nan=False)


def test_match_regions_allows_optional_class_when_one_side_omits_it():
    gt = [{"x": 0, "y": 0, "w": 50, "h": 50, "class": "text"}]
    preds = [{"x": 0, "y": 0, "w": 50, "h": 50}]
    result = match_regions(gt, preds)
    assert result["matched"] == [{"gt_index": 0, "pred_index": 0, "iou": 1.0}]
    assert result["omissions"] == []
    assert result["spurious"] == []


def test_reading_order_metrics_kendall_identical_reversed_and_single():
    gt = [
        {"id": "a", "x": 0, "y": 0, "w": 20, "h": 20, "reading_order": 0},
        {"id": "b", "x": 30, "y": 0, "w": 20, "h": 20, "reading_order": 1},
        {"id": "c", "x": 60, "y": 0, "w": 20, "h": 20, "reading_order": 2},
    ]

    # Identical order
    preds_same = [
        {"x": 0, "y": 0, "w": 20, "h": 20, "reading_order": 0},
        {"x": 30, "y": 0, "w": 20, "h": 20, "reading_order": 1},
        {"x": 60, "y": 0, "w": 20, "h": 20, "reading_order": 2},
    ]
    m_same = match_regions(gt, preds_same)
    ro_same = reading_order_metrics(gt, preds_same, m_same)
    assert ro_same["kendall_tau_a"] == 1.0
    assert ro_same["inversion_rate"] == 0.0
    assert ro_same["sequence_edit_distance"] == 0
    assert ro_same["sequence_edit_rate"] == 0.0
    assert ro_same["penalized_edit_rate"] == 0.0

    # Fully reversed order
    preds_rev = [
        {"x": 0, "y": 0, "w": 20, "h": 20, "reading_order": 2},
        {"x": 30, "y": 0, "w": 20, "h": 20, "reading_order": 1},
        {"x": 60, "y": 0, "w": 20, "h": 20, "reading_order": 0},
    ]
    m_rev = match_regions(gt, preds_rev)
    ro_rev = reading_order_metrics(gt, preds_rev, m_rev)
    assert ro_rev["kendall_tau_a"] == -1.0
    assert ro_rev["inversion_rate"] == 1.0
    # ["a", "b", "c"] vs ["c", "b", "a"] -> 2 substitutions
    assert ro_rev["sequence_edit_distance"] == 2
    assert ro_rev["sequence_edit_rate"] == pytest.approx(2 / 3)
    assert ro_rev["penalized_edit_rate"] == pytest.approx(2 / 6)

    # K = 1 returns None for Kendall tau-a and inversion_rate
    m_one = match_regions(gt[:1], preds_same[:1])
    ro_one = reading_order_metrics(gt[:1], preds_same[:1], m_one)
    assert ro_one["matched_count"] == 1
    assert ro_one["kendall_tau_a"] is None
    assert ro_one["inversion_rate"] is None
    assert ro_one["sequence_edit_distance"] == 0
    assert ro_one["penalized_edit_rate"] == 0.0


def test_penalized_edit_rate_increases_on_omission():
    gt = [
        {"id": "r1", "x": 0, "y": 0, "w": 40, "h": 20, "reading_order": 0},
        {"id": "r2", "x": 0, "y": 30, "w": 40, "h": 20, "reading_order": 1},
    ]
    preds_full = [
        {"x": 0, "y": 0, "w": 40, "h": 20, "reading_order": 0},
        {"x": 0, "y": 30, "w": 40, "h": 20, "reading_order": 1},
    ]
    preds_omitted = [
        {"x": 0, "y": 0, "w": 40, "h": 20, "reading_order": 0},
    ]

    ro_full = reading_order_metrics(gt, preds_full, match_regions(gt, preds_full))
    ro_omitted = reading_order_metrics(gt, preds_omitted, match_regions(gt, preds_omitted))

    assert ro_full["omissions"] == 0
    assert ro_full["penalized_edit_rate"] == 0.0
    assert ro_omitted["omissions"] == 1
    assert ro_omitted["penalized_edit_rate"] == pytest.approx(1 / 3)
    assert ro_omitted["penalized_edit_rate"] > ro_full["penalized_edit_rate"]


def test_table_structure_teds_identical_colspan_and_text_ignored():
    ref_cells = [
        {"row": 0, "col": 1, "text": "Header B"},
        {"row": 0, "col": 0, "text": "Header A"},
        {"row": 1, "col": 0, "row_span": 1, "col_span": 2, "text": "Merged cell"},
    ]
    pred_same_diff_text = [
        {"row": 0, "col": 0, "text": "Completely different"},
        {"row": 0, "col": 1, "text": "សួស្តី"},
        {"row": 1, "col": 0, "col_span": 2, "text": ""},
    ]
    same_res = table_structure_teds(ref_cells, pred_same_diff_text)
    assert same_res["method"] == "teds-struct-token/1.0"
    assert same_res["distance"] == 0
    assert same_res["score"] == 1.0

    pred_diff_colspan = [
        {"row": 0, "col": 0, "text": "Header A"},
        {"row": 0, "col": 1, "text": "Header B"},
        {"row": 1, "col": 0, "col_span": 1, "text": "Merged cell"},
    ]
    diff_res = table_structure_teds(ref_cells, pred_diff_colspan)
    assert diff_res["distance"] == 1
    assert 0.0 < diff_res["score"] < 1.0
    assert diff_res["reference_token_count"] == 7
    assert diff_res["predicted_token_count"] == 6
    assert diff_res["score"] == pytest.approx(1.0 - 1 / 7)


@pytest.mark.parametrize(
    "bad_box",
    [
        {"x": 0, "y": 0, "w": 0, "h": 10},
        {"x": 0, "y": 0, "w": 10, "h": -1},
        {"x": 0.5, "y": 0, "w": 10, "h": 10},
        {"x": 0, "y": 0, "w": True, "h": 10},
        {"x": 0, "y": 0, "w": 10},
    ],
)
def test_invalid_boxes_raise_value_error(bad_box):
    valid = {"x": 0, "y": 0, "w": 10, "h": 10}
    with pytest.raises(ValueError):
        iou(bad_box, valid)
    with pytest.raises(ValueError):
        iou(valid, bad_box)
    with pytest.raises(ValueError):
        match_regions([bad_box], [valid])


@pytest.mark.parametrize(
    "bad_cell",
    [
        {"row": -1, "col": 0},
        {"row": 0, "col": -1},
        {"row": 0, "col": 0, "row_span": 0},
        {"row": 0, "col": 0, "col_span": 0},
        {"row": 0, "col": 0, "col_span": -2},
        {"row": True, "col": 0},
        {"row": 0, "col": "1"},
    ],
)
def test_invalid_table_cells_raise_value_error(bad_cell):
    valid_cell = {"row": 0, "col": 0}
    with pytest.raises(ValueError):
        table_structure_teds([bad_cell], [valid_cell])
    with pytest.raises(ValueError):
        table_structure_teds([valid_cell], [bad_cell])


def test_duplicate_ground_truth_ids_raise_value_error():
    preds = [
        {"id": "same-pred", "x": 0, "y": 0, "w": 10, "h": 10, "reading_order": 1},
        {"id": "same-pred", "x": 20, "y": 0, "w": 10, "h": 10, "reading_order": 0},
    ]
    hand_match = {"matched": [], "omissions": [0, 1], "spurious": [0, 1]}
    same_id = [
        {"id": "dup", "x": 0, "y": 0, "w": 10, "h": 10, "reading_order": 0},
        {"id": "dup", "x": 20, "y": 0, "w": 10, "h": 10, "reading_order": 1},
    ]
    with pytest.raises(ValueError, match="dup"):
        match_regions(same_id, preds)
    with pytest.raises(ValueError, match="dup"):
        reading_order_metrics(same_id, preds, hand_match)

    synthetic_collision = [
        {"id": "__ground_truth_1", "x": 0, "y": 0, "w": 10, "h": 10},
        {"x": 20, "y": 0, "w": 10, "h": 10},
    ]
    with pytest.raises(ValueError, match="__ground_truth_1"):
        match_regions(synthetic_collision, preds)
    with pytest.raises(ValueError, match="__ground_truth_1"):
        reading_order_metrics(synthetic_collision, preds, hand_match)

    unique_gt = [
        {"id": "a", "x": 0, "y": 0, "w": 10, "h": 10, "reading_order": 0},
        {"id": "b", "x": 20, "y": 0, "w": 10, "h": 10, "reading_order": 1},
    ]
    repeated_pred_match = match_regions(unique_gt, preds)
    reading_order_metrics(unique_gt, preds, repeated_pred_match)
