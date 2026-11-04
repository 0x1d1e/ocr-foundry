# Page layout composition (`khocr-gen layout`)

Milestone 5, bounded vertical slice. Composes cleanly rendered corpus lines into
single-column page images with versioned line-level annotations. It reuses the
existing line rasterizer and normalizer so annotation text matches the pixels
that were drawn.

## CLI

```text
khocr-gen layout --corpus FILE [--fonts DIR] [--output DIR]
    [--page-width PX] [--page-height PX] [--margin PX]
    [--line-spacing PX] [--max-pages-per-doc N] [--seed N]
    [--width PX] [--line-height PX] [--color-mode {1,3}]
    [--min-length N] [--max-length N] [--lines N]
    [--multilingual] [--language TAG] [--font-pool DIR]
    [--direction {auto,ltr,rtl}] [--shaping-language TAG]
    [normalizer flags...]
```

- `--corpus` auto-detects `.jsonl` manifests versus plain `.txt` by extension.
- `--output` must be absent or empty; the command refuses to overwrite.
- Non-zero exit codes: `1` (usage/refusal), `2` (refusal/zero pages/missing inputs).

## Output

```
<output>/
  pages/page_000000.png ...
  annotations.jsonl
```

Each `annotations.jsonl` record:

```json
{
  "schema_version": 1,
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

`source_id`/`source_group`/`language` are omitted when absent. Boxes are
axis-aligned rectangles around the full clean-rendered line canvas, in pixels.

## Invariants (tested)

- Every box lies fully inside its page: `x >= 0`, `y >= 0`, `x + w <= width`,
  `y + h <= height`. Lines are uniformly scaled down to fit content width;
  nothing is clipped.
- Annotation `text` equals the rendered line text exactly.
- `reading_order` indices are contiguous (`0..n-1`) and boxes advance
  monotonically top-to-bottom within a page.
- Every input line is placed exactly once across pages, never dropped or
  duplicated.
- Identical seed + config reproduces identical annotations and identical page
  image bytes.

## Document grouping

Plain `.txt` lines share one synthetic document named `__unlabeled__`. JSONL
lines are grouped by `source_group`; lines without one join `__unlabeled__`,
kept separate from named documents. Every page belongs to exactly one document,
and a document's pages are contiguous. `--max-pages-per-doc` skips whole
documents exceeding the cap (reported as rejections) rather than truncating.

## Limitations

- Boxes are line-level only: no word/span, baseline or polygon geometry.
- Rendering is always clean (no geometric augmentation). Augmentation would
  break the box-to-pixels relationship, so it must stay disabled for geometry
  validity.
- Single column, top-to-bottom, left-aligned. Multi-column flow, RTL page flow,
  blocks, baselines, polygons and augmentation-transformed annotations are
  planned, not implemented.
- Augmentation-only generation settings have no effect here; use `generate` for
  augmented training images.
