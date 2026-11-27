# Page layout composition (`ocr-foundry layout`)

Composes corpus lines into page images with versioned annotations. Defaults use
the existing clean line rasterizer. Word and vertical modes shape one paragraph
with RAQM and rasterize its positioned FreeType glyphs. Labels remain logical
text after the configured corpus normalization and layout tab-to-space cleanup.

## CLI

```text
ocr-foundry layout --corpus FILE [--fonts DIR] [--output DIR]
    [--page-width PX] [--page-height PX] [--margin PX]
    [--line-spacing PX] [--max-pages-per-doc N] [--seed N]
    [--width PX] [--line-height PX] [--color-mode {1,3}]
    [--columns N] [--column-gap PX] [--page-direction {ltr,rtl}]
    [--include-baseline] [--include-polygon] [--hierarchy]
    [--include-words] [--writing-mode {horizontal-tb,vertical-rl,vertical-lr}]
    [--enable-tables] [--table-rows N] [--table-columns N]
    [--table-border-width PX] [--table-padding PX] [--config FILE]
    [--page-scale FACTOR] [--page-rotation DEGREES] [--page-crop X Y W H]
    [--page-flip {none,horizontal,vertical,both}]
    [--page-scale-range MIN MAX] [--page-rotation-range MIN MAX]
    [--page-perspective TLX TLY TRX TRY BRX BRY BLX BLY]
    [--page-elastic-amplitude PX] [--page-contrast FACTOR] [--page-noise N]
    [--min-length N] [--max-length N] [--lines N]
    [--multilingual] [--language TAG] [--font-pool DIR]
    [--direction {auto,ltr,rtl}] [--shaping-language TAG]
    [--cluster-font-fallback]
    [normalizer flags...]
```

- `--corpus` auto-detects `.jsonl` manifests versus plain `.txt` by extension.
- `--output` must be absent or an empty directory. Existing files, nonempty
  directories and symlinks (including dangling symlinks) are refused.
- Exit codes: `0` (published export), `1` (occupied/unsupported destination),
  `2` (invalid configuration, missing inputs, export error or zero pages).

## Words, vertical writing and tables (v5)

`--include-words`, a vertical `--writing-mode`, or `--enable-tables` selects
schema v5. With these options off, historical v1-v4 output stays unchanged.
The transform's own `contract_version` still describes its affine/mesh model.
Every layout option can be supplied in an explicit `--config FILE`, using flat
underscore or dash keys; CLI flags override YAML. Layout does not auto-load a
recipe. See `configs/layout.yml` for an example.

| Option | Default | Contract |
|---|---|---|
| `include_words` | `false` | Add `words` to each line, from glyph clusters and raster bounds. |
| `writing_mode` | `horizontal-tb` | Also accepts `vertical-rl` and `vertical-lr`. |
| `enable_tables` | `false` | Fill cells with complete corpus lines. |
| `table_rows` | `3` | Positive maximum rows per page table; overflow starts another page. |
| `table_columns` (`--table-cols` alias) | `3` | Positive cell count per row. |
| `table_border_width` | `1` | Nonnegative integer border width in pixels; zero hides borders. |
| `table_padding` | `6` | Nonnegative integer inset in addition to the border. |

Word tokens split **only on explicit Unicode whitespace** (`str.isspace`, as
used by Python's Unicode `\S+`). Thus `Hello world` gives two tokens and unspaced
Khmer gives one. U+200B ZERO WIDTH SPACE is **not** Unicode whitespace: it remains
inside a token, as do joiners and combining marks. These are whitespace tokens,
not linguistic Khmer word segmentation. `start` and `end` are zero-based,
half-open **Unicode code point offsets into the line's exported `text`**:
`line.text[start:end] == word.text`. They are neither UTF-8 byte offsets nor
grapheme counts, and need not index raw input when normalization changed it.

Each word has a stable page/line-derived `id`, `line_id`, logical page-wide
`reading_order`, `text`, offsets, continuous pixel-edge `polygon`, and an
outward-rounded integer `box`. Glyphs are shaped once across the entire logical
paragraph, including font ranges and bidi context. The raster uses those same
glyph indices and positions. Word rectangles enclose their actual glyph
bitmaps; a token spanning disjoint bidi runs can enclose intervening content.
Decorative underlines are line decoration, excluded from word glyph bounds.
No word is independently rendered or located using pixel gaps or prefix widths.
The rounded resize factors and actual padding displacement move both pixels and
word geometry, followed by the page placement and transform.

Word/vertical modes require a **shared libraqm** exposing its glyph API and linked
public FreeType API, plus RAQM-enabled Pillow. Install your OS's libraqm package
if the startup check fails; bundled Pillow RAQM alone may not expose this API.
The direct ctypes binding uses public FreeType ABI structure prefixes and C
scalar types; rasterization and shaping share that library's FreeType instance.
The exercised platform is Linux x86-64; other loader/ABI combinations require
their own runtime checks. Missing symbols fail with an actionable error.
The optional Rust extension is not required. Fonts must cover the logical text;
`--cluster-font-fallback` assigns connected/grapheme-safe font ranges before the
whole paragraph is shaped. This is runtime capability, not uniform platform or
language-quality certification.

Vertical writing uses native RAQM `ttb` shaping, including font vertical
substitutions/metrics, and never rotates a horizontal raster. Each line runs
top-to-bottom; successive complete lines fill columns right-to-left (`vertical-rl`)
or left-to-right (`vertical-lr`), then paginate. `line_height` controls column
thickness in vertical modes; `width` is a horizontal-mode fixed canvas width.
Lines scale uniformly to fit page content without clipping. Vertical
`baseline.kind` is `vertical_canvas_centerline`, explicitly a canvas centerline
heuristic rather than a glyph baseline. Horizontal baselines retain the
documented ink-projection heuristic. Labels stay in logical source order.

Tables use the content rectangle. Complete input lines fill cells row-major,
physically left-to-right or right-to-left according to `page_direction`. Cell
rows expand to the tallest fitted line; oversized lines scale uniformly to fit
the available cell width and maximum page height. Height overflow and the row
limit start another table page. Final partial rows export empty cells with empty
line links. A table never crosses document groups. Vertical text uses the same
cell fitter and native shaper. Table mode determines the grid instead of the
ordinary multi-column page flow; within each cell, `writing_mode` controls text.

`tables` records have `id`, `reading_order`, `polygon`, `box`, logical `cell_ids`
and `line_orders`. Each cell has `id`, `table_id`, physical zero-based `row` and
`col`, `row_span`/`col_span` (both 1), logical `reading_order`, polygon/box and
`line_ids`/`line_orders`. Lines link back through `table_id`/`cell_id`. With
`hierarchy`, table blocks link the table, cells and lines; spans remain one per
line. All words, tables and cells use the same affine/perspective/elastic/crop
transform as the raster. Polygon edges split at every intersected mesh edge;
their AABBs include all split vertices. The existing conservative crop contract
also retains empty cells and table borders. Invalid settings or unsafe crops,
including a failure on a later page, publish no partial export.

### Page geometry flags

| Flag | Default | Meaning |
|------|---------|---------|
| `--columns` | `1` | Number of page columns. Content width is split evenly across columns. |
| `--column-gap` | `20` | Pixel gap between adjacent columns; never part of the outer margins. |
| `--page-direction` | `ltr` | Physical column emission order: `ltr` or `rtl`. Reading order always follows logical columns (top-to-bottom within a column, then the next column). |
| `--include-baseline` | off | Add a heuristic per-line baseline (row of heaviest ink) to each line annotation. |
| `--include-polygon` | off | Add a heuristic per-line ink bounding-box polygon to each line annotation. |
| `--hierarchy` | off | Add page-level `blocks`/`spans` hierarchy (blocks group spans by column via `line_orders` indices). |

With page transforms disabled, existing v1/v2 output bytes are unchanged.

### Fixed page transforms (v3)

| Flag | Default | Meaning |
|------|---------|---------|
| `--page-scale FACTOR` | `1` | Positive finite scale. Round scaled page dimensions with Python `round` (ties to even); use the actual width/height ratios. Reject dimensions below one pixel. |
| `--page-rotation DEGREES` | `0` | Finite signed degrees; positive rotates visually counterclockwise. Expand the canvas to contain the rotated page. |
| `--page-crop X Y W H` | absent | Positive integer rectangle inside the expanded output; retain all line canvases, optional geometry and nonwhite raster pixels. |
| `--page-flip {none,horizontal,vertical,both}` | `none` | Flip mode applied after rotation and crop. Horizontally, vertically, or both flips raster pixels and all polygon/baseline coordinates. |
| `--page-scale-range MIN MAX` | absent | Positive finite range `(min, max)` with `min <= max`. Samples scale uniformly per page using deterministic page-seeded pseudorandomness. Overrides `--page-scale`. |
| `--page-rotation-range MIN MAX` | absent | Finite range `(min, max)` with `min <= max` in degrees. Samples rotation uniformly per page using deterministic page-seeded pseudorandomness. Overrides `--page-rotation`. |

Order is resize → expanded rotation → crop → flip. Scale and rotation are rasterized
once using OpenCV linear interpolation with a constant white border (255 in
every channel); crop is an exact integer slice; flip reflects pixels and coordinates.
When sampling ranges are provided, parameters are sampled deterministically per page
via SHAKE-256 streams keyed by seed, page id, and transform stage. These options
belong to `layout` and can also be set in an explicit layout YAML recipe. They
are independent of line augmentation and optional Rust acceleration. Perspective,
a bounded elastic mesh and photometric effects use the v4 transform contract below.
Transformed canvases are limited to 32,766 pixels per dimension and
64 million pixels; impossible sizes fail before allocation.

A nondefault scale, an effective rotation (not a multiple of 360°), an active flip,
configured sampling ranges, or any explicit crop selects schema v3. Defaults
(including explicit scale 1/rotation 0/flip none) keep v1/v2, with no resampling,
additional fields or random draws.

### Perspective, elastic mesh and photometric degradation (v4)

| Flag | Default | Meaning |
|------|---------|---------|
| `--page-perspective` (eight floats) | absent | Pixel offsets of the expanded rotated page's corners in order TL, TR, BR, BL (`x y` each). Each absolute offset is at most 10% of the smaller expanded page dimension. Absent or all zeros is a no-op. |
| `--page-elastic-amplitude PX` | `0` | Seeded piecewise-affine mesh displacement bound; at most 10% of the smaller mesh cell dimension. `0` disables the mesh. |
| `--page-contrast FACTOR` | `1` | Finite factor in `[0.75, 1]`: `255 - FACTOR * (255 - pixel)`. `1` is a no-op. |
| `--page-noise N` | `0` | Integer `0..8`: uniform integer noise in `[-N, N]`, one sample per pixel shared by all channels. `0` is a no-op. |

Any effective v4 option selects schema v4 (or v5 when M5 features are enabled)
and transform `contract_version: 2`. Affine-only output stays v3 unless v5 is
selected. Neutral values keep earlier bytes. Options also accept explicit layout
YAML and are independent of line augmentation and optional Rust acceleration.

Order: source → actual resize → expanded rotation → perspective → support
expansion → elastic mesh → integer crop → photometric degradation. Geometry uses
float64 pixel-edge coordinates. Resize, rotation, perspective and the support
translation compose into one homography `H`; division by the third coordinate is
mandatory. Pixels come from inverse mapping: each destination pixel center
`(i+.5, j+.5)` goes through the exact inverse mesh, then `H^-1`, then `-0.5` for
`cv2.remap`, with linear interpolation and a constant white border (255 in every
channel). Maps are built in strips and cast to float32 only at the OpenCV
boundary. Crop is an exact slice.

**Perspective.** The four corner offsets define a homography of the expanded
rotated page. A plan is rejected when offsets exceed the bound, the target
quadrilateral is not convex and orientation-preserving, the matrix is
non-finite, singular or ill conditioned, the corners do not reproject, or the
homogeneous denominator is not positive and well away from zero over the source
**support** (the bilinear footprint of the source canvas, including its
half-pixel fringe). The output grows to the outward integer bounds of the
transformed support; the size guard above runs before allocation. Source
positions outside the transformed support are never evaluated through the
inverse homography.

**Elastic mesh.** A fixed 5×5 vertex grid (4×4 cells, each split along the same
diagonal, 32 triangles) covers the pre-mesh canvas. Boundary vertices are fixed;
the nine interior vertices each get an independent seeded x and y displacement
within the amplitude. A draw is rejected, never clamped or redrawn, unless every
triangle keeps at least 0.25 of its source signed area (positive orientation).
Forward and inverse maps are exact per triangle.

**Annotations.** Closed canvas-polygon and optional polygon edges, and open
baseline edges, are split at every source mesh-edge crossing and every resulting
point is mapped. The stored geometry is therefore the exact image of the
piecewise-linear shape and may have more than four polygon or two baseline
points. `box` is the outward integer AABB of all those vertices. Spans copy the
matching line's complete `box` and `canvas_polygon`. Labels, IDs, blocks and
reading order are unchanged. Optional `polygon` and `baseline` keep their
earlier meaning and stay omitted for lines without ink; the baseline object
keeps `kind: "ink_projection_peak"` with a `points` polyline.

**Crop safety.** A crop must retain every line canvas polygon (with padding),
all optional geometry and every nonwhite pixel of the clean warped raster in
every channel, including interpolation fringes. Photometric degradation runs
after the crop, so noise in discarded margins cannot affect the validation.

**Failures.** An unsafe perspective, a folded mesh draw, an oversize page or an
unsafe crop raises `InputValidationError` (CLI exit 2). v4 pages are written inside
the same staged container as every other page, so a failure on any page, including
a later one, removes the staging directory and publishes nothing: the destination
stays absent or empty, per the transactional export contract below.

**Photometric degradation.** Pointwise only: no pixel moves, so geometry is
identical with or without it, and photometric-only pages use identity geometry
with no resampling. Contrast gives `floor(255 - f * (255 - p) + 0.5)`; one
integer noise sample per pixel is then added and the result saturates to
`[0, 255]`.

**Randomness.** Each effect has its own SHAKE-256 stream keyed by
`(seed, page_id, operation, contract version)`; Python `hash()`, global `random`
and numpy's global generator are not used. Enabling noise cannot change the
mesh, and identical seeds reproduce identical bytes, including with the Rust
extension unavailable. Pages differ because the page id is part of the key.

**Provenance.** Transform `contract_version: 2` records `model`
(`homography` or `piecewise_affine_mesh`), source and output sizes, ordered
operations, `interpolation` (`"linear"` when resampled, `"none"` when identity
or integer crop only), and `raster` (`method` is `"inverse_map_remap"` for
perspective/mesh warps, `"warp_affine"` for affine-plus-photometric resampling,
`"crop_slice"` for crop-plus-photometric, or `"identity"` for photometric-only).
`border` (`{"mode": "constant", "value": 255}`) is recorded whenever resampling
runs (`interpolation: "linear"`) and omitted when `interpolation: "none"`.
`support` is recorded on perspective/mesh warps (where support expansion runs)
and omitted on unwarped v4 pages. A homography model records the full
source-to-output `matrix`. A mesh model records `pre_mesh_matrix` and an
`elastic` object (seed, stream key, amplitude, the 25 source and destination
vertices, the 32 triangles and the crop translation) and has no global
`matrix`, because none exists. Enabled contrast or noise adds a top-level
`degradation` object (`contract_version`, `stage: "after_crop"`, `order`,
`seed`, `rounding` and an `effects` map holding only the enabled effects'
parameters, including the noise stream key).

These are geometric and photometric page effects with a tested annotation
contract. They make no claim about recognizer accuracy, readability or script
coverage.

## Coordinate space

Origin top-left, x right, y down. Historical v1/v2 integer geometry is unchanged.
In v3, continuous pixel-edge coordinates span `[0,W] × [0,H]`; pixel `(i,j)` has
center `(i+0.5,j+0.5)`. One float64 homogeneous 3×3 source-to-output matrix `M`
maps every annotation. Scaled dimensions use actual ratios; rotation is about
the scaled page center, then translated so transformed page minima are zero.
Expanded dimensions are the ceiling of the rotated extents. Crop contributes a
final translation `(-X,-Y)`. For OpenCV integer centers only, the raster matrix
is `T(-0.5,-0.5) M_expanded T(0.5,0.5)`, where `M_expanded` excludes the crop
translation; the raster is then cropped exactly once. Annotation coordinates keep
float precision; values within `1e-9` pixels of an integer snap to that integer
solely to correct floating-point error before bounds checks and outward rounding.

Each v3 line gains `canvas_polygon`, the four transformed full line-canvas
corners in original corner order. `box` is their outward-rounded integer AABB.
Neither geometry nor labels are clipped, and reading order is never recomputed
from transformed position.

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

With page transforms off, `schema_version` stays `1` when existing geometry flags
are at defaults, and bumps to `2` when any is set (`columns>1`,
`page-direction=rtl`, `--include-baseline`, `--include-polygon`, `--hierarchy`).
Page affine transforms select `3` as described above; perspective, elastic mesh,
contrast or noise select `4`.

`source_id`/`source_group`/`language` are omitted when absent.

Schema v3 adds a page-level `transform` object: `contract_version: 1`,
`coordinate_convention`, the full `matrix`, `source_size` and `output_size`
(`[width,height]`), ordered `operations`, `interpolation: "linear"`, and
`border: {"mode": "constant", "value": 255}`. Resize records requested `scale`,
actual `size` and `actual_scale`; rotation records requested `degrees` and
`expanded_size`; an optional crop records `rectangle: [X,Y,W,H]`. Source text,
reading order, document/page/source IDs, language, font and `font_size` are
preserved (`font_size` describes the source rendering). Page dimensions describe
the final image. Counts and document grouping are unchanged.

Unsafe crops raise `InputValidationError` (CLI exit 2); because the export is
transactional (below), nothing from the failed run is published. A crop must
retain complete transformed canvas polygons, including blank line padding, all optional geometry, and every raster
pixel that differs from white in any channel, including interpolation fringes.
The entire export is transactional: pages and annotations are written into a
hidden temporary sibling directory, then published with one directory rename
only after all writes close successfully. A later-page crop, rendering, image,
annotation or promotion error removes the staging directory. An absent output
stays absent; a preexisting empty output directory stays empty and retains its
identity on failure. The Python API enforces the same destination rules as the
CLI, and `LayoutResult.output_dir` always names the requested final destination.

Zero-page runs return their rejection statistics from the Python API, publish
nothing and leave the destination untouched; the CLI exits 2 without advertising
output artifacts. Nonempty destinations are never merged into or overwritten,
including content created by another process during generation or immediately
before promotion. On success an existing empty directory may be replaced by the
completed export. The operational destination is made absolute and lexically
normalized (`.` and `x/..` are supported) without following a destination symlink;
`LayoutResult.output_dir` keeps the requested path spelling. Replacing the current
working directory leaves an API caller's cwd referring to the old directory inode;
change to the absolute output path before using relative paths afterward.

A fresh output uses normal `mkdir` permissions, process umask, inherited group and
default ACLs; the library does not change the process umask. For an existing empty
destination, Linux exports copy and verify owner, group, permission/special bits,
and all readable extended attributes (including access/default POSIX ACLs) before
creating children, preserving group and ACL inheritance. Failure to read, copy or
verify this metadata aborts export. Platforms without this Linux metadata support
reject replacement of existing directories; absent destinations remain supported.
Directory identity and timestamps are not retained on success. Filesystem flags
and access rules outside these Linux attributes are not replicated. Concurrent
changes to destination identity or access metadata detected before promotion abort
export; callers must serialize access-metadata changes through publication.

The parent must be writable/searchable for sibling staging and rename, even when
the existing output directory itself is writable. Mountpoint replacement and
cross-device rename may be rejected by the filesystem; such errors abort export
without falling back to non-atomic writes. Output parent directories created for
staging may remain after a failed or zero-page run.

Cleanup covers normal Python exceptions. Forced process termination or a system
crash can leave a hidden staging directory; crash recovery and power-loss durability
are outside this contract.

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

In v3, the optional `polygon` transforms the source ink bounding pixel **cell
edges** (last pixel index + 1), unlike the v2 last-pixel-index convention. The
optional `baseline` becomes `{"kind": "ink_projection_peak", "points": [[x0,y0],
[x1,y1]]}`: transformed endpoints at the first/last source canvas pixel centers
and the heaviest-ink row center. It is a source ink heuristic, not a typographic
baseline, and is never recalculated after rotation. Both optional heuristics are
omitted for a line with no dark ink. The existing v2 scalar baseline is unchanged.

### Optional page-level hierarchy

When `--hierarchy` is set, the page record gains `blocks` and `spans`:

- `spans`: one entry per line with `reading_order`, `text`, and `box`.
- `blocks`: one block per column, each with an `id` (`block_000`, ...) and
  `line_orders` listing the span `reading_order` indices in that column
  (top-to-bottom). This expresses block > span via stable `line_orders` indices.

`blocks`/`spans` are omitted entirely when `--hierarchy` is off. In v3, each span
copies its matching line's transformed `box` and `canvas_polygon`. Spans remain
one per line, not word geometry; block IDs and `line_orders` remain unchanged.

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

Line rendering is always clean. Supported page transforms (affine, perspective,
elastic mesh) run after composition and move pixels and all annotations
together; photometric degradation then changes only pixel values. Augmentation-only
`generate` settings have no effect here; use `generate` for line augmentations.
