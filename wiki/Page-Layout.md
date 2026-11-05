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
    [--page-scale FACTOR] [--page-rotation DEGREES] [--page-crop X Y W H]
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

### Fixed page transforms

- `--page-scale FACTOR` (default 1): positive finite scale. Rounded output
  dimensions determine actual x/y scale; dimensions below one pixel fail.
- `--page-rotation DEGREES` (default 0): finite signed rotation, visually
  counterclockwise when positive; expand to contain the rotated page.
- `--page-crop X Y W H`: optional integer crop within the expanded page.

Order: resize → expanded rotation → crop. Scale and rotation use one linear
OpenCV resampling with white borders; crop is an exact slice. No random draws,
YAML options, line augmentation registry or Rust dependency are added. Limits:
32,766 pixels per dimension and 64 million pixels for transformed canvases.

Nondefault scale, effective rotation or explicit crop selects schema v3. With
transforms off, historical v1/v2 bytes stay unchanged. v3 coordinates use pixel
edges `[0,W] × [0,H]`, with centers `(i+0.5,j+0.5)`. Lines gain float
`canvas_polygon` corners and outward-rounded integer `box` bounds. Optional ink
`polygon` uses pixel cell edges. Optional `baseline` becomes an object with
`kind: "ink_projection_peak"` and two transformed source pixel-center endpoints;
blank lines omit both heuristics. This is not a typographic baseline. Each
hierarchy span copies its line's transformed box and canvas polygon; spans are
one per line, not word geometry. Text, reading order, IDs, document grouping and
source font metadata stay unchanged. Never sort by rotated position.

The page-level `transform` object records contract version, coordinate convention,
the full source-to-output 3×3 matrix, source/output `[W,H]`, ordered operations
with requested parameters and actual dimensions, interpolation and border policy.
Float precision is retained; only errors within `1e-9` pixels of integers snap.
See the full reference for the OpenCV half-pixel conversion and field names.

A crop must preserve full line canvases (even blank padding), optional geometry,
and every nonwhite pixel in every channel, including interpolation fringes.
Unsafe crops exit 2 before writing that page. Earlier valid pages may remain
after a later failure; the export is incomplete. No rollback is provided.

## Output

```
<output>/
  pages/page_000000.png ...
  annotations.jsonl
```

Annotation record (`schema_version=1` at defaults, `2` for existing geometry flags,
`3` for page transforms):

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
