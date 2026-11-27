"""Offline, stdlib-only layout, reading-order, and table-structure evaluation.

Provides deterministic axis-aligned region IoU, greedy one-to-one region
matching (``greedy-iou/1.0``), reading-order agreement (Kendall tau-a,
inversion rate, sequence edit distance, and omission/spurious-penalized edit
rate), and a flat token TEDS-Struct structure-only table similarity
approximation (``teds-struct-token/1.0``).

This module runs no layout generator, image decoder, or OCR model. Secondary
overlaps (split/merge) are not scored as separate classes in v1, and
``table_structure_teds`` is a flat token approximation rather than Zhang-Shasha
tree edit distance and does not score cell text.
"""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from typing import Any

ALGORITHM_VERSION = "greedy-iou/1.0"
TEDS_METHOD_VERSION = "teds-struct-token/1.0"


@dataclass(frozen=True)
class _Region:
    x: int
    y: int
    w: int
    h: int
    reading_order: int
    region_id: str
    region_class: str | None


@dataclass(frozen=True)
class _MatchedPair:
    gt_index: int
    pred_index: int
    gt_order: int
    pred_order: int
    gt_id: str


@dataclass(frozen=True)
class _Cell:
    row: int
    col: int
    row_span: int
    col_span: int


def _require_int(value: object, field: str, context: str) -> int:
    if isinstance(value, bool) or not isinstance(value, int):
        raise ValueError(f"{context}: {field} must be an integer")
    return value


def _parse_region(region: object, index: int, role: str) -> _Region:
    context = f"{role}[{index}]"
    if not isinstance(region, Mapping):
        raise ValueError(f"{context}: region must be a mapping")

    x = _require_int(region.get("x"), "x", context)
    y = _require_int(region.get("y"), "y", context)
    w = _require_int(region.get("w"), "w", context)
    h = _require_int(region.get("h"), "h", context)
    if w <= 0 or h <= 0:
        raise ValueError(f"{context}: w and h must be positive integers, got w={w}, h={h}")

    raw_order = region.get("reading_order")
    reading_order = 0 if raw_order is None else _require_int(raw_order, "reading_order", context)

    raw_id = region.get("id")
    if raw_id is None:
        region_id = f"__{role}_{index}"
    elif isinstance(raw_id, str) and raw_id != "":
        region_id = raw_id
    else:
        raise ValueError(f"{context}: id must be a nonempty string when present")

    raw_class = region.get("class")
    if raw_class is None:
        region_class: str | None = None
    elif isinstance(raw_class, str) and raw_class != "":
        region_class = raw_class
    else:
        raise ValueError(f"{context}: class must be a nonempty string when present")

    return _Region(
        x=x,
        y=y,
        w=w,
        h=h,
        reading_order=reading_order,
        region_id=region_id,
        region_class=region_class,
    )

def _require_unique_ground_truth_ids(regions: Sequence[_Region]) -> None:
    """Reject equal ground-truth ids after synthetic default assignment."""
    seen: set[str] = set()
    for region in regions:
        if region.region_id in seen:
            raise ValueError(f"duplicate ground-truth region id: {region.region_id}")
        seen.add(region.region_id)


def _levenshtein(reference: Sequence[str], prediction: Sequence[str]) -> int:
    """Unit-cost Levenshtein distance over token sequences."""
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


def iou(a: Mapping[str, Any], b: Mapping[str, Any]) -> float:
    """Compute intersection-over-union for two axis-aligned region boxes.

    Boxes require integer ``x``, ``y``, ``w``, ``h`` keys with ``w > 0`` and
    ``h > 0``. Returns ``0.0`` when the boxes are disjoint.
    """
    ra = _parse_region(a, 0, "a")
    rb = _parse_region(b, 0, "b")

    ix0 = max(ra.x, rb.x)
    iy0 = max(ra.y, rb.y)
    ix1 = min(ra.x + ra.w, rb.x + rb.w)
    iy1 = min(ra.y + ra.h, rb.y + rb.h)
    if ix1 <= ix0 or iy1 <= iy0:
        return 0.0

    intersection = (ix1 - ix0) * (iy1 - iy0)
    union = (ra.w * ra.h) + (rb.w * rb.h) - intersection
    return intersection / union


def match_regions(
    ground_truth: Sequence[Mapping[str, Any]],
    predictions: Sequence[Mapping[str, Any]],
    *,
    iou_threshold: float = 0.5,
) -> dict[str, Any]:
    """Deterministic greedy one-to-one region matching (``greedy-iou/1.0``).

    Eligible pairs share the same optional ``class`` when both regions specify
    it and have ``iou(gt, pred) >= iou_threshold``. Candidate pairs are sorted
    by ``(-iou, gt_reading_order, pred_reading_order, gt_index, pred_index)``
    with missing ``reading_order`` defaulting to ``0``, then assigned greedily
    so each region is matched at most once.

    Secondary overlap (split/merge) is not scored as separate classes in v1.
    Ground-truth ids must be unique after default assignment; prediction ids
    may repeat.
    """
    if isinstance(iou_threshold, bool) or not isinstance(iou_threshold, (int, float)):
        raise ValueError("iou_threshold must be a finite number in [0.0, 1.0]")
    threshold = float(iou_threshold)
    if not (0.0 <= threshold <= 1.0):
        raise ValueError("iou_threshold must be between 0.0 and 1.0 inclusive")

    gt_regions = [_parse_region(box, idx, "ground_truth") for idx, box in enumerate(ground_truth)]
    _require_unique_ground_truth_ids(gt_regions)
    pred_regions = [_parse_region(box, idx, "predictions") for idx, box in enumerate(predictions)]

    candidates: list[tuple[float, int, int, int, int]] = []
    for gt_idx, gt in enumerate(gt_regions):
        for pred_idx, pred in enumerate(pred_regions):
            if (
                gt.region_class is not None
                and pred.region_class is not None
                and gt.region_class != pred.region_class
            ):
                continue
            ix0 = max(gt.x, pred.x)
            iy0 = max(gt.y, pred.y)
            ix1 = min(gt.x + gt.w, pred.x + pred.w)
            iy1 = min(gt.y + gt.h, pred.y + pred.h)
            if ix1 <= ix0 or iy1 <= iy0:
                score = 0.0
            else:
                inter = (ix1 - ix0) * (iy1 - iy0)
                score = inter / ((gt.w * gt.h) + (pred.w * pred.h) - inter)
            if score >= threshold:
                candidates.append(
                    (-score, gt.reading_order, pred.reading_order, gt_idx, pred_idx)
                )

    candidates.sort()

    used_gt: set[int] = set()
    used_pred: set[int] = set()
    matched: list[dict[str, Any]] = []
    for neg_score, _, _, gt_idx, pred_idx in candidates:
        if gt_idx in used_gt or pred_idx in used_pred:
            continue
        used_gt.add(gt_idx)
        used_pred.add(pred_idx)
        matched.append(
            {
                "gt_index": gt_idx,
                "pred_index": pred_idx,
                "iou": -neg_score,
            }
        )

    omissions = [idx for idx in range(len(gt_regions)) if idx not in used_gt]
    spurious = [idx for idx in range(len(pred_regions)) if idx not in used_pred]

    return {
        "matched": matched,
        "omissions": omissions,
        "spurious": spurious,
        "algorithm": ALGORITHM_VERSION,
        "iou_threshold": threshold,
    }


def reading_order_metrics(
    ground_truth: Sequence[Mapping[str, Any]],
    predictions: Sequence[Mapping[str, Any]],
    match: Mapping[str, Any],
) -> dict[str, Any]:
    """Compute reading-order agreement and penalized edit rate from a match result.

    Restricts order comparisons to matched pairs, reports Kendall tau-a and
    inversion rate (``None`` when fewer than two matched pairs exist), computes
    unit-cost Levenshtein distance between the matched GT ID sequence in GT
    reading order and the same matched GT IDs ordered by predicted reading
    order, and reports ``penalized_edit_rate`` incorporating unmatched
    ``omissions`` and ``spurious`` counts. Ground-truth ids must be unique
    after default assignment.
    """
    gt_regions = [_parse_region(box, idx, "ground_truth") for idx, box in enumerate(ground_truth)]
    _require_unique_ground_truth_ids(gt_regions)
    pred_regions = [_parse_region(box, idx, "predictions") for idx, box in enumerate(predictions)]

    raw_matched = match.get("matched")
    raw_omissions = match.get("omissions")
    raw_spurious = match.get("spurious")
    if not isinstance(raw_matched, Sequence) or isinstance(raw_matched, (str, bytes)):
        raise ValueError("match.matched must be a sequence")
    if not isinstance(raw_omissions, Sequence) or isinstance(raw_omissions, (str, bytes)):
        raise ValueError("match.omissions must be a sequence")
    if not isinstance(raw_spurious, Sequence) or isinstance(raw_spurious, (str, bytes)):
        raise ValueError("match.spurious must be a sequence")

    pairs: list[_MatchedPair] = []
    seen_gt: set[int] = set()
    seen_pred: set[int] = set()
    for item_idx, item in enumerate(raw_matched):
        if not isinstance(item, Mapping):
            raise ValueError(f"match.matched[{item_idx}] must be a mapping")
        gt_idx = _require_int(item.get("gt_index"), "gt_index", f"match.matched[{item_idx}]")
        pred_idx = _require_int(
            item.get("pred_index"), "pred_index", f"match.matched[{item_idx}]"
        )
        if not (0 <= gt_idx < len(gt_regions)):
            raise ValueError(f"match.matched[{item_idx}]: gt_index {gt_idx} out of range")
        if not (0 <= pred_idx < len(pred_regions)):
            raise ValueError(f"match.matched[{item_idx}]: pred_index {pred_idx} out of range")
        if gt_idx in seen_gt or pred_idx in seen_pred:
            raise ValueError(f"match.matched[{item_idx}]: duplicate region index in match")
        seen_gt.add(gt_idx)
        seen_pred.add(pred_idx)
        pairs.append(
            _MatchedPair(
                gt_index=gt_idx,
                pred_index=pred_idx,
                gt_order=gt_regions[gt_idx].reading_order,
                pred_order=pred_regions[pred_idx].reading_order,
                gt_id=gt_regions[gt_idx].region_id,
            )
        )

    gt_sorted = sorted(pairs, key=lambda pair: (pair.gt_order, pair.gt_index, pair.pred_index))
    pred_sorted = sorted(pairs, key=lambda pair: (pair.pred_order, pair.pred_index, pair.gt_index))

    matched_count = len(gt_sorted)
    total_pairs = matched_count * (matched_count - 1) // 2
    concordant = 0
    discordant = 0
    for i in range(matched_count):
        left = gt_sorted[i]
        for j in range(i + 1, matched_count):
            right = gt_sorted[j]
            gt_diff = right.gt_order - left.gt_order
            pred_diff = right.pred_order - left.pred_order
            product = gt_diff * pred_diff
            if product > 0:
                concordant += 1
            elif product < 0:
                discordant += 1

    if matched_count < 2:
        kendall_tau_a: float | None = None
        inversion_rate: float | None = None
    else:
        kendall_tau_a = (concordant - discordant) / total_pairs
        inversion_rate = discordant / total_pairs

    gt_sequence = [pair.gt_id for pair in gt_sorted]
    pred_sequence = [pair.gt_id for pair in pred_sorted]
    sequence_distance = _levenshtein(gt_sequence, pred_sequence)
    sequence_edit_rate = sequence_distance / max(len(gt_sequence), 1)

    omissions_count = len(raw_omissions)
    spurious_count = len(raw_spurious)
    penalized_edit_rate = (
        sequence_distance + omissions_count + spurious_count
    ) / max(len(gt_regions) + len(pred_regions), 1)

    return {
        "matched_count": matched_count,
        "concordant_pairs": concordant,
        "discordant_pairs": discordant,
        "total_pairs": total_pairs,
        "kendall_tau_a": kendall_tau_a,
        "inversion_rate": inversion_rate,
        "sequence_edit_distance": sequence_distance,
        "sequence_edit_rate": sequence_edit_rate,
        "omissions": omissions_count,
        "spurious": spurious_count,
        "penalized_edit_rate": penalized_edit_rate,
    }


def _parse_cell(cell: object, index: int, role: str) -> _Cell:
    context = f"{role}[{index}]"
    if not isinstance(cell, Mapping):
        raise ValueError(f"{context}: cell must be a mapping")

    row = _require_int(cell.get("row"), "row", context)
    col = _require_int(cell.get("col"), "col", context)
    if row < 0 or col < 0:
        raise ValueError(f"{context}: row and col must be nonnegative integers")

    raw_row_span = cell.get("row_span", 1)
    raw_col_span = cell.get("col_span", 1)
    row_span = 1 if raw_row_span is None else _require_int(raw_row_span, "row_span", context)
    col_span = 1 if raw_col_span is None else _require_int(raw_col_span, "col_span", context)
    if row_span < 1 or col_span < 1:
        raise ValueError(f"{context}: row_span and col_span must be >= 1")

    return _Cell(row=row, col=col, row_span=row_span, col_span=col_span)


def _cell_tokens(cells: Sequence[_Cell]) -> list[str]:
    ordered = sorted(cells, key=lambda cell: (cell.row, cell.col, cell.row_span, cell.col_span))
    tokens: list[str] = []
    for cell in ordered:
        tokens.append("<td")
        if cell.row_span != 1:
            tokens.append(f"rowspan={cell.row_span}")
        if cell.col_span != 1:
            tokens.append(f"colspan={cell.col_span}")
        tokens.append(">")
    return tokens


def table_structure_teds(
    reference_cells: Sequence[Mapping[str, Any]],
    predicted_cells: Sequence[Mapping[str, Any]],
) -> dict[str, Any]:
    """Compute flat token TEDS-Struct similarity for table cell grids.

    This is a flat token TEDS-Struct approximation (``teds-struct-token/1.0``),
    not Zhang-Shasha tree edit distance, and it does not score cell text.
    Cells require nonnegative integer ``row`` and ``col`` plus ``row_span`` and
    ``col_span`` defaulting to ``1`` (both ``>= 1``).
    """
    ref_parsed = [_parse_cell(cell, idx, "reference_cells") for idx, cell in enumerate(reference_cells)]
    pred_parsed = [_parse_cell(cell, idx, "predicted_cells") for idx, cell in enumerate(predicted_cells)]

    ref_tokens = _cell_tokens(ref_parsed)
    pred_tokens = _cell_tokens(pred_parsed)
    distance = _levenshtein(ref_tokens, pred_tokens)
    denom = max(len(ref_tokens), len(pred_tokens), 1)
    score = 1.0 - (distance / denom)

    return {
        "score": score,
        "distance": distance,
        "reference_token_count": len(ref_tokens),
        "predicted_token_count": len(pred_tokens),
        "method": TEDS_METHOD_VERSION,
    }
