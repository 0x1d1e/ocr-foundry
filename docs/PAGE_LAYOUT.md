# Page layout composition (`khocr-gen layout`)

Composes cleanly rendered corpus lines into page images with versioned
line-level annotations. It reuses the existing line rasterizer and normalizer so
annotation text matches the pixels that were drawn.

## CLI

```text
khocr-gen layout --corpus FILE [--fonts DIR] [--output DIR]
    [--page-width PX] [--page-height PX] [--margin PX]
    [--line-spacing PX] [--max-pages-per-doc N] [--seed N]
    [--width PX] [--line-height PX] [--color-mode {1,3}]
    [--columns N] [--column-gap PX] [--page-direction {ltr,rtl}]
    [--include-baseline] [--include-polygon] [--hierarchy]
    [--min-length N] [--max-length N] [--lines N]
    [--multilingual] [--language TAG] [--font-pool DIR]
    [--direction {auto,ltr,rtl}] [--shaping-language TAG]
    [normalizer flags...]
```

- `--corpus` auto-detects `.jsonl` manifests versus plain `.txt` by extension.
- `--output` must be absent or empty; the command refuses to overwrite.
- Non-zero exit codes: `1` (usage/refusal), `2` (refusal/zero pages/missing inputs).

### Page geometry flags

| Flag | Default | Meaning |
|------|---------|---------|
| `--columns` | `1` | Number of page columns. Content width is split evenly across columns. |
| `--column-gap` | `20` | Pixel gap between adjacent columns; never part of the outer margins. |
| `--page-direction` | `ltr` | Physical column emission order: `ltr` or `rtl`. Reading order always follows logical columns (top-to-bottom within a column, then the next column). |
| `--include-baseline` | off | Add a heuristic per-line baseline (row of heaviest ink) to each line annotation. |
| `--include-polygon` | off | Add a heuristic per-line ink bounding-box polygon to each line annotation. |
| `--hierarchy` | off | Add page-level `blocks`/`spans` hierarchy (blocks group spans by column via `line_orders` indices). |

All new flags default to values that keep single-column LTR output byte-identical
to the previous implementation.

## Coordinate space

Page pixel grid, origin top-left, y down. Boxes are post-scale final pixel boxes
around the full clean-rendered line canvas. Coordinates are integers.

## Output

```
<output>/
  pages/page_000000.png ...
  annotations.jsonl
```

Each `annotations.jsonl` record:

```json
{
  "schema_version": 2,
  "page_id": "page_000000",
  "image": "pages/page_000000.png",
  "width": 1000,
  "height": 1400,
  "document_id": "__unlabeled__",
  "lines": [
    {
      "reading_order": 0,
      "text": "Hello World",
      "box": {"x": 40, "y": 40, "w": 215, "h": 48},
      "font": "fonts/english/KhmerOS_muol.ttf",
      "font_size": 28,
      "source_id": "...",
      "source_group": "...",
      "language": "en"
    }
  ]
}
```

`schema_version` stays `1` when all new geometry flags are at defaults, and bumps
to `2` when any flag is set (`columns>1`, `page-direction=rtl`,
`--include-baseline`, `--include-polygon`, `--hierarchy`).

`source_id`/`source_group`/`language` are omitted when absent.

### Optional per-line geometry

When `--include-baseline` is set, each line record gains a `baseline` key:
the absolute page-y row of the heaviest ink band (horizontal projection peak of
the line's ink mask), approximated as the line baseline on which most glyphs sit.

When `--include-polygon` is set, each line record gains a `polygon` key: the
clockwise bounding-box polygon of the line's ink mask, origin top-left y down,
as four `[x, y]` corners `[[x0,y0],[x1,y0],[x1,y1],[x0,y1]]`.

Baseline and polygon are computed from the rendered line's ink mask (dark pixels
below threshold 128 on the clean canvas) and shifted by the line's box origin.
They are omitted entirely when their flags are off.

### Optional page-level hierarchy

When `--hierarchy` is set, the page record gains `blocks` and `spans`:

- `spans`: one entry per line with `reading_order`, `text`, and `box`.
- `blocks`: one block per column, each with an `id` (`block_000`, ...) and
  `line_orders` listing the span `reading_order` indices in that column
  (top-to-bottom). This expresses block > span via stable `line_orders` indices.

`blocks`/`spans` are omitted entirely when `--hierarchy` is off.

## Invariants (tested)

- Every box/baseline/polygon point lies fully inside its page.
- Lines are uniformly scaled down to fit column width; nothing is clipped. A
  line too tall for a column's content height is rejected (reported in
  `rejection_reasons`) and never truncated.
- Annotation `text` equals the rendered line text exactly.
- `reading_order` indices are contiguous (`0..n-1`) per page, following logical
  column order (column-aware and RTL-aware).
- Every input line is placed exactly once across pages, never dropped or
  duplicated.
- Identical seed + config reproduces identical annotations and identical page
  image bytes.
- Never fabricate geometry when flags are off (keys omitted entirely).
- Augmentation stays disabled (clean-only rendering).

## Document grouping

Plain `.txt` lines share one synthetic document named `__unlabeled__`. JSONL
lines are grouped by `source_group`; lines without one join `__unlabeled__`,
kept separate from named documents. Every page belongs to exactly one document,
and a document's pages are contiguous. `--max-pages-per-doc` skips whole
documents exceeding the cap (reported as rejections) rather than truncating.

## Rendering

Rendering is always clean (no geometric augmentation). Augmentation would
invalidate the box-to-pixels relationship, so it must stay disabled for geometry
validity. Augmentation-only generation settings have no effect here; use
`generate` for augmented training images.
