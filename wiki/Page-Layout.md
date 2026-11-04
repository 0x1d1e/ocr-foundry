# `khocr-gen layout` — page composition with line annotations

Composes cleanly rendered corpus lines into page images with versioned
line-level annotations. It reuses the existing line rasterizer and normalizer so
annotation text matches the pixels that were drawn.

## Command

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

`--corpus` auto-detects `.jsonl` manifests versus plain `.txt` by extension.
`--output` must be absent or empty; the command refuses to overwrite.
Exit codes: `1` usage/refusal, `2` refusal/zero pages/missing inputs.

### Geometry flags

- `--columns N` (default 1): split content width into N columns.
- `--column-gap PX` (default 20): gap between columns (never outer margins).
- `--page-direction {ltr,rtl}` (default ltr): physical column emission order;
  reading order always follows logical columns.
- `--include-baseline`: add heuristic ink-mask baseline row to each line.
- `--include-polygon`: add heuristic ink-mask bounding-box polygon to each line.
- `--hierarchy`: add page-level `blocks` (grouped by column) and `spans`.

## Output

```
<output>/
  pages/page_000000.png ...
  annotations.jsonl
```

Annotation record (`schema_version=1` at defaults, bumps to `2` when any geometry flag is used):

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

`source_id`/`source_group`/`language` are omitted when absent. Boxes are
axis-aligned rectangles around the clean-rendered line canvas, in pixels.
`baseline` and `polygon` are present only when their flags are set.
`blocks` and `spans` are present only when `--hierarchy` is set.

## Invariants (tested)

- Boxes and geometry points lie fully inside their page and nothing is clipped;
  oversized lines are uniformly scaled down to column width. Lines too tall for
  a column are rejected, never truncated.
- Annotation `text` equals the rendered line text exactly.
- `reading_order` is contiguous and monotonic within each column, then across columns.
- Every input line is placed exactly once; nothing is dropped or duplicated.
- Identical seed + config reproduces identical annotations and page image bytes.
- Clean-only rendering; augmentation stays disabled.

## Document grouping

Plain `.txt` lines form one synthetic document (`__unlabeled__`). JSONL lines
group by `source_group`; lines without one join `__unlabeled__`, kept separate
from named documents. Every page belongs to exactly one document; `--max-pages-per-doc`
skips whole oversized documents and reports them.

See **[Page Layout](../docs/PAGE_LAYOUT.md)** for full reference.
