# Diagnostic Specification: khmer-script-diagnostics/1.0

## Policy ID
`khmer-script-diagnostics/1.0`

## Scope and Tooling Limits
This specification and the `ocr_foundry.diagnostics` module provide **tooling and written
policy only**. They incorporate **no authentic font usage survey, no measured degradation
calibration, no frozen numeric thresholds, and no heldout OCR results**.

The module extracts standard-library-only script, complexity, and CTC feasibility features
from Khmer, Latin, and mixed-script line transcripts (`ScriptProfile`, `diagnose_pair`,
`stratify_by_features`). Stage 1 annotation, exclusion, and adjudication policy in
[EVALUATION_SPEC.md](EVALUATION_SPEC.md) (`printed-line-pilot/1.0`) governs all dataset
exclusion and transcription decisions; this specification does not override it.

## Font Taxonomy Schema
The font taxonomy describes fonts used in OCR pipeline frames and rendering while keeping
family identity, specific font face, and source-attributed typographic style separate:

| Field | Type | Description |
|-------|------|-------------|
| `typeface_family` | `str` | The typeface family name (e.g., `"Noto Serif Khmer"`, `"Battambang"`). |
| `font_face` | `str` | Specific face identity (PostScript name, full font name, or file identity, not a style word). Use `"unknown"` when the specific face cannot be identified. |
| `typographic_style` | `str` (`chrieng` \| `chhor` \| `mul` \| `khom` \| `unknown`) | Style label **only as attributed by a named source**, with the attributing source recorded alongside it. `chrieng`, `chhor`, `mul`, and `khom` are **not** asserted as universally equivalent across sources or exhaustive of Khmer typography; `unknown` is a valid visible value rather than a failure. |
| `style_source` | `str` | Named source or authority (e.g., foundry catalog, reference taxonomy, or manual review source) supporting `typographic_style` when not `"unknown"`. |
| `taxonomy_id` | `str` | Stable identifier assigned to each `(typeface_family, font_face)` pair (e.g., derived from OpenType `name` records, font file hash, or a versioned registry). |
| `taxonomy_version` | `str` | Version of the taxonomy schema (`"1.0"`). |
| `attribution_confidence` | `float` in `[0.0, 1.0]` | Operator/rater confidence in the recorded attribution (`0.0` when unattributed). |

### Unseen Face vs. Unseen Family Holdout Rules
Holdout status is tracked separately from taxonomy identity so attribution metadata is never
erased:

- **Unseen face, known family:** When an evaluation face was not present in training or
  calibration but belongs to a known `typeface_family`, retain the attributed
  `typeface_family` and `font_face` (using `"unknown"` for `font_face` only if the face
  itself cannot be identified) and report the sample as **unseen-face**, never as
  unseen-family.
- **Unseen family:** When an evaluation family was not seen in training or calibration,
  **never overwrite `typeface_family` with `"unknown"`**. Keep the attributed
  `typeface_family` (and `font_face`, if identified) along with its `attribution_confidence`,
  and explicitly record that the family was **unseen** by training/calibration (reported
  under an unseen-family holdout/exposure stratum). Only genuinely unidentifiable fonts
  carry `"unknown"` in `typeface_family` or `font_face`.

## Degradation Tiers
Four operational labels (`D0` through `D3`) classify visual capture/rendering quality from
clean to severely degraded. These tiers are operational labels only: **no degradation
thresholds are currently frozen, and no authentic calibration has been performed**.

| Tier | Label | Operational Definition |
|------|-------|------------------------|
| `D0` | Clean | Clean rendering or capture with no intended degradation artifacts beyond normal glyph rasterization. |
| `D1` | Mild | Light visual artifacts (e.g., slight blur, noise, or ink variation) below the development-calibrated D2 boundary. |
| `D2` | Substantial | Noticeable visual degradation affecting stroke clarity or contrast, below the development-calibrated D3 boundary. |
| `D3` | Severe-but-transcribable | Heavy visual degradation where an annotator/adjudicator can still produce a defensible transcript under Stage 1 adjudication rules. |

### Development-Split Calibration
- D0-D3 boundaries **must** be calibrated on **development** source groups only, before any
  heldout test use, under Stage 2's tuning-isolation policy in
  [EVALUATION_SPEC.md](EVALUATION_SPEC.md).
- Once frozen for a benchmark release, boundaries must not be adjusted after inspecting
  heldout test outcomes.
- Current status: **no thresholds are frozen and no authentic calibration has been performed**.

### Exclusion and Transcribability Policy
- Stage 1 policy in [EVALUATION_SPEC.md](EVALUATION_SPEC.md) (`printed-line-pilot/1.0`)
  governs all line exclusions, subcrops, and discrepancy adjudication; this document does not
  override it.
- A line is excluded when an annotator or adjudicator cannot produce a defensible
  transcript from the image and page context, and the exclusion reason is recorded in the
  exclusion log.
- There is **no numeric transcribability floor** (no percentage character-transcribability
  rule) and **no universal DPI or CER cutoff**.

### Independence from Font and Script Complexity
- Degradation tier assignment reflects visual capture/rendering quality only and is **not**
  determined by the presence of coeng stacks, independent vowels, diacritics, or script
  transitions.
- Clean (`D0`) lines include complex coeng stacks as well as simpler controls across every
  represented font.

## Detailed Definitions of Diagnostic Axes

`ScriptProfile` exposes thirteen integer fields: the three base sequence counts below plus
axes 1 through 10.

### Base Sequence Counts (`char_count`, `token_count`, `cluster_count`)
- `char_count` (int): `len(text)` (Python Unicode codepoint count).
- `token_count` (int): `len(text.split())` (whitespace-delimited token count).
- `cluster_count` (int): `count_grapheme_clusters(text)` (Indic/Khmer-aware grapheme cluster
  count binding CRLF, virama/coeng `U+17D2` plus consonant sequences, combining marks
  `Mn`/`Mc`/`Me`, joiners `U+200C`/`U+200D`, and nonzero combining-class marks to the preceding
  base).

### 1. `coeng_stacks` (int)
Count of Khmer subscript consonant sequences matching `r"\u17D2[\u1780-\u17A2]"`.
Each occurrence of the coeng sign (`U+17D2`) followed by a Khmer consonant (`U+1780..U+17A2`)
is counted.

### 2. `multiple_coeng_stacks` (int)
Count of runs of two or more consecutive coeng sequences (`\u17D2[\u1780-\u17A2]`) where
the gap between consecutive matches contains neither an intervening Khmer consonant
(`U+1780..U+17A2`) nor whitespace or Unicode punctuation (`P*`).

### 3. `marks_diacritics` (int)
Count of marks and diacritics across:
- Khmer dependent vowels (`U+17B6..U+17C5`) and signs (`U+17C6..U+17D1`, `U+17D3`),
  excluding `U+17D2` (tracked under `coeng_stacks`).
- Unicode combining mark categories (`Mn`, `Mc`, `Me`).
- Spacing Modifier Letters (`U+02B0..U+02FF`), Combining Diacritical Marks
  (`U+0300..U+036F`), Extended (`U+1AB0..U+1AFF`), Supplement (`U+1DC0..U+1DFF`), and
  Symbols (`U+20D0..U+20FF`), plus standalone diacritic codepoints (`U+00A8`, `U+00AF`,
  `U+00B4`, `U+00B7`, `U+00B8`).
- Combining marks discovered via canonical Unicode decomposition (`unicodedata.decomposition`
  without `<` compatibility tag).

### 4. `independent_vowels` (int)
Count of Khmer independent vowel codepoints (`U+17A3..U+17B3`).

### 5. `khmer_digits` (int)
Count of Khmer digit codepoints (`U+17E0..U+17E9`).

### 6. `latin_digits` (int)
Count of ASCII digit codepoints (`U+0030..U+0039`).

### 7. `khmer_punct` (int)
Count of Khmer punctuation codepoints (`U+17D4..U+17DA`).

### 8. `latin_punct` (int)
Count of characters outside `U+17D4..U+17DA` that belong to `string.punctuation` or have
Unicode general category starting with `P`.

### 9. `script_transitions` (int)
Number of script changes between consecutive non-neutral characters in the line:
- `Neutral` characters are skipped: Unicode categories `Z*`, `P*`, `C*`, `S*`, joiners
  (`U+200C`, `U+200D`), ASCII digits (`0`..`9`), non-Khmer combining marks (`M*`), and any
  remaining non-`L*` characters.
- Khmer (`U+1780..U+17FF`, `U+19E0..U+19FF`, excluding `P*`/`S*` characters already classified
  as `Neutral`) maps to `"Khmr"`; non-Khmer `L*` characters whose Unicode name begins with
  `"LATIN "` map to `"Latn"`; other `L*` characters map to the first word of their Unicode
  name (or `"Other"`).
- Each transition where the current non-neutral script differs from the previous non-neutral
  script increments `script_transitions` by `1`.

### 10. `ctc_min_frames` (int)
Minimum number of CTC output frames needed to emit the label sequence under standard CTC
collapse rules:

```text
T_min = L + count of adjacent equal label pairs (y_i == y_{i+1})
```

where `L` is the label sequence length. Examples:
- `"book"` -> `L=4`, 1 adjacent repeat (`oo`) -> `T_min = 5`
- `"committee"` -> `L=9`, 3 adjacent repeats (`mm`, `tt`, `ee`) -> `T_min = 12`
- `"a"` -> `L=1`, 0 repeats -> `T_min = 1`

Assumptions and scope:
- This calculation assumes the **label sequence equals Python characters (codepoints)**, not
  grapheme clusters or multi-codepoint tokens.
- It is a **necessary-condition feasibility screen** for a fixed encoder stride, **not** a
  proof or sufficiency guarantee of OCR decodability.

### 11. CTC Headroom (`evaluate_ctc_feasibility`)
Given an input crop width `width` (pixels) and positive integer encoder `stride`
(default `4`):

```text
available = max(0, floor(width / stride))
headroom = available - T_min
```

`evaluate_ctc_feasibility` reports `"feasible": headroom >= 0` (the necessary-condition
screen passes when available frames are at least `T_min`). For corpus stratification,
`headroom` is partitioned into three discrete status buckets (`"feasible"`, `"tight"`,
`"infeasible"`; see Stratification below).

## Stratification
`stratify_by_features(references, predictions, stride=4)` stratifies paired evaluation
results across four axes implemented in `src/ocr_foundry/diagnostics.py`:

### Coeng Buckets (`coeng_buckets`, alias `coeng_stacks`)
- `"0"`: `coeng_stacks == 0`
- `"1"`: `coeng_stacks == 1`
- `"2+"`: `coeng_stacks >= 2`

### Script Transition Buckets (`script_transition_buckets`, alias `script_transitions`)
- `"0"`: `script_transitions == 0`
- `"1"`: `script_transitions == 1`
- `"2+"`: `script_transitions >= 2`

### Length Buckets (`length_buckets`, alias `length`)
Based on reference character count `len(ref_text)`:
- `"1-10"`: `len(ref_text) <= 10` (includes empty strings of length 0)
- `"11-25"`: `11 <= len(ref_text) <= 25`
- `"26-50"`: `26 <= len(ref_text) <= 50`
- `"51+"`: `len(ref_text) >= 51`

### CTC Headroom Status (`ctc_headroom_status`, alias `ctc_headroom`)
Computed for samples whose metadata supplies `width` or `image_width`:
- `"feasible"`: `headroom >= 3`
- `"tight"`: `headroom` in `{0, 1, 2}`
- `"infeasible"`: `headroom < 0`

### Per-Bucket Metrics
Each bucket dictionary contains:
- `samples`: number of lines in the bucket
- `exact_lines`: number of lines with `ref_text == pred_text`
- `line_accuracy`: `exact_lines / samples` (`0.0` when `samples == 0`)
- `character_edits`: sum of unit-cost Levenshtein character edits in the bucket
- `reference_characters`: sum of `len(ref_text)` in the bucket
- `cer`: `character_edits / reference_characters` when `reference_characters > 0`, or `None`
  when `reference_characters == 0`

## Implementation Constraints
- Standard library only (`collections.abc`, `dataclasses`, `math`, `re`, `string`,
  `typing`, `unicodedata`); no external dependencies, font rasterization, or image decoding.
- CTC headroom screening assumes a fixed positive integer `stride` (default `4`) and crop
  pixel `width`; it screens frame capacity only and does not verify visual legibility or
  model decodability.
- No authentic font usage data, calibrated degradation boundaries, or heldout OCR benchmark
  numbers are embedded in or implied by this specification or `ocr_foundry.diagnostics`.