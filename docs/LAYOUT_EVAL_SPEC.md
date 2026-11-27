# Layout Evaluation Specification: layout-eval/1.0

## Policy ID
`layout-eval/1.0`

## Scope and Explicit Non-Claims
This specification defines the offline region correspondence, reading-order, and
table-structure scoring contracts implemented in `ocr_foundry.layout_eval`.

- **No detector or OCR execution:** `ocr_foundry.layout_eval` runs no layout
  detector, layout generator, image decoder, or OCR model. It scores supplied
  region boxes and table cell grids only.
- **Separate metric axes:** Layout localization, text recognition (CER/exact-line),
  reading order, and table structure are reported as separate scores. Distinguish
  recognition over supplied ground-truth regions from predicted regions and
  end-to-end full-page pipelines.
- **No split/merge classes in v1:** Secondary overlaps (one-to-many splits or
  many-to-one merges) are not scored as separate error classes under
  `greedy-iou/1.0`; unmatched regions remain `omissions` or `spurious`.
- **Not Zhang-Shasha tree edit distance:** `teds-struct-token/1.0` is a flat
  token Levenshtein approximation over sorted cell tags, not a tree edit
  distance over HTML DOM trees.
- **No content TEDS:** `teds-struct-token/1.0` evaluates table cell grid
  structure only and ignores cell text. Content+structure TEDS is out of scope
  for this version.
- **No population inference:** Computed scores describe the supplied annotated
  pages only and do not support population inference to unseen documents.
- **No authentic page annotations:** This repository currently contains no
  authentic heldout page layout annotations; synthetic fixtures and unit tests do
  not supply real-document layout scores.

## Region Box Schema and IoU
Each region is an axis-aligned rectangle mapping with required integer keys `x`,
`y`, `w`, `h` (`w > 0`, `h > 0`), optional integer `reading_order` (defaulting to
`0` when omitted or `None`), optional nonempty string `id`, and optional
nonempty string `class`. Non-integer values, booleans, or nonpositive `w`/`h`
raise `ValueError`.

`iou(a, b)` computes exact axis-aligned intersection-over-union and returns
`0.0` when the boxes do not overlap (including edge-touching boxes).

## Region Correspondence: `greedy-iou/1.0`
`match_regions(ground_truth, predictions, *, iou_threshold=0.5)` produces a
deterministic one-to-one correspondence between ground-truth and predicted
regions:

- **Algorithm version:** `greedy-iou/1.0`
- **Default IoU threshold:** `0.5` (validated within `[0.0, 1.0]`)
- **Eligible class rule:** If both the ground-truth region and the prediction
  specify a non-`None` `class`, they must match (`gt["class"] == pred["class"]`).
  If either omits `class` (or sets it to `None`), the pair remains eligible on
  overlap.
- **Eligibility threshold:** Only pairs with `iou(gt, pred) >= iou_threshold`
  enter the candidate list.
- **Deterministic tie-break order:** Candidate pairs are sorted in ascending
  order of:
  `(-iou, gt reading_order or 0, pred reading_order or 0, gt_index, pred_index)`
  and assigned greedily so each ground-truth region and each predicted region
  appears in at most one matched pair.
- **Unmatched-region handling:** Unmatched ground-truth indices are returned in
  `omissions` (sorted ascending); unmatched prediction indices are returned in
  `spurious` (sorted ascending). Secondary overlaps outside the chosen greedy
  one-to-one pairing are not separately scored as split/merge events in v1.

## Reading-Order Scoring
`reading_order_metrics(ground_truth, predictions, match)` evaluates reading-order
agreement using the correspondence returned by `match_regions`:

- **Matched subset:** Pairs in `match["matched"]` ($K = |\text{matched}|$) are
  ordered by ground-truth `reading_order` (with deterministic `(gt_index,
  pred_index)` tie-breaking).
- **Kendall tau-a and inversion rate:** Over all $\binom{K}{2} = K(K - 1)/2$
  matched pairs $(i, j)$ with $i < j$:
  - `concordant`: pairs where $(r^{\text{gt}}_j - r^{\text{gt}}_i)(r^{\text{pred}}_j - r^{\text{pred}}_i) > 0$.
  - `discordant`: pairs where $(r^{\text{gt}}_j - r^{\text{gt}}_i)(r^{\text{pred}}_j - r^{\text{pred}}_i) < 0$.
  - `kendall_tau_a = (concordant - discordant) / (K * (K - 1) / 2)`.
  - `inversion_rate = discordant / (K * (K - 1) / 2)`.
  - When $K < 2$, both `kendall_tau_a` and `inversion_rate` are `None`.
- **Sequence construction and edit distance:**
  - `gt_sequence`: the matched ground-truth region `id` values, which must be
    unique after default assignment, ordered by ground-truth `reading_order`
    (using a deterministic synthetic ID when `id` is omitted).
  - `pred_sequence`: the **same** matched ground-truth region `id` values
    ordered by the matched prediction's `reading_order`.
  - `sequence_edit_distance`: unit-cost Levenshtein distance between
    `gt_sequence` and `pred_sequence`.
  - `sequence_edit_rate = sequence_edit_distance / max(K, 1)`.
- **Omission and spurious penalties:** Omissions and spurious detections are
  retained from `match["omissions"]` and `match["spurious"]` rather than dropped:
  - `penalized_edit_rate = (sequence_edit_distance + omissions + spurious) / max(len(ground_truth) + len(predictions), 1)`.

## Table Structure Similarity: `teds-struct-token/1.0`
`table_structure_teds(reference_cells, predicted_cells)` measures structure-only
cell grid agreement:

- **Method identifier:** `teds-struct-token/1.0`
- **Cell schema:** Each cell requires nonnegative integer `row` and `col`, plus
  integer `row_span` and `col_span` defaulting to `1` (both `>= 1`). Any extra
  keys (such as `text`) are ignored.
- **Canonical token sequence:** Cells are sorted by `(row, col, row_span,
  col_span)`. Each cell emits `<td`, optional `rowspan=N` (omitted when `1`),
  optional `colspan=N` (omitted when `1`), and `>`.
- **Score formula:**
  `score = 1.0 - levenshtein(ref_tokens, pred_tokens) / max(len(ref_tokens), len(pred_tokens), 1)`.
- **Scope reminder:** This is a flat token TEDS-Struct approximation, not
  Zhang-Shasha tree edit distance, and does not score cell text. Table
  detection/localization remains separate from table structure scoring.
