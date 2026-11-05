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
    [--page-scale FACTOR] [--page-rotation DEGREES] [--page-crop X Y W H]
    [--min-length N] [--max-length N] [--lines N]
    [--multilingual] [--language TAG] [--font-pool DIR]
    [--direction {auto,ltr,rtl}] [--shaping-language TAG]
    [normalizer flags...]
```

- `--corpus` auto-detects `.jsonl` manifests versus plain `.txt` by extension.
- `--output` must be absent or an empty directory. Existing files, nonempty
  directories and symlinks (including dangling symlinks) are refused.
- Exit codes: `0` (published export), `1` (occupied/unsupported destination),
  `2` (invalid configuration, missing inputs, export error or zero pages).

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

Order is resize → expanded rotation → crop. Scale and rotation are rasterized
once using OpenCV linear interpolation with a constant white border (255 in
every channel); crop is an exact integer slice. Parameters are fixed and consume
no random draws. These options belong to `layout`, with no YAML configuration
path. They are independent of line augmentation and optional Rust acceleration.
Nonlinear warps, flips, photometric changes and sampling ranges are outside this
contract. Transformed canvases are limited to 32,766 pixels per dimension and
64 million pixels; impossible sizes fail before allocation.

A nondefault scale, an effective rotation (not a multiple of 360°), or any
explicit crop selects schema v3. Defaults (including explicit scale 1/rotation 0)
keep v1/v2, with no resampling, additional fields or random draws.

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
Page transforms select `3` as described above.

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

Unsafe crops raise `InputValidationError` (CLI exit 2) before that page image or
annotation record is written. A crop must retain complete transformed canvas
polygons, including blank line padding, all optional geometry, and every raster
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

Line rendering is always clean. Supported page affine transforms run after
composition and move pixels and all annotations together. Augmentation-only
`generate` settings have no effect here; use `generate` for line augmentations.
