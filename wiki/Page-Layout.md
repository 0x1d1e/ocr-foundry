# `khocr-gen layout` — page composition with line annotations

Milestone 5, bounded vertical slice. Composes cleanly rendered corpus lines into
single-column page images with versioned line-level annotations. It reuses the
existing line rasterizer and normalizer so annotation text matches the pixels
that were drawn.

## Command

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

`--corpus` auto-detects `.jsonl` manifests versus plain `.txt` by extension.
`--output` must be absent or empty; the command refuses to overwrite.
Exit codes: `1` usage/refusal, `2` refusal/zero pages/missing inputs.

## Output

```
<output>/
  pages/page_000000.png ...
  annotations.jsonl
```

Annotation record (`schema_version=1`):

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
axis-aligned rectangles around the clean-rendered line canvas, in pixels.

## Invariants (tested)

- Boxes lie fully inside their page and nothing is clipped; oversized lines are
  uniformly scaled down to fit.
- Annotation `text` equals the rendered line text exactly.
- `reading_order` is contiguous and monotonic top-to-bottom per page.
- Every input line is placed exactly once; nothing is dropped or duplicated.
- Identical seed + config reproduces identical annotations and page image bytes.

## Document grouping

Plain `.txt` lines form one synthetic document (`__unlabeled__`). JSONL lines
group by `source_group`; lines without one join `__unlabeled__`, kept separate
from named documents. Every page belongs to exactly one document; `--max-pages-per-doc`
skips whole oversized documents and reports them.

## Limitations

Line-level boxes only: no word/span, baseline or polygon geometry. Clean
rendering only — augmentation would break the box-to-pixels relationship.
Single column, top-to-bottom, left-aligned; multi-column, RTL page flow,
blocks, baselines, polygons and augmentation-transformed annotations are
planned, not implemented. See **[Page Layout](../docs/PAGE_LAYOUT.md)**.
