# CLI Reference

OCR Foundry is the display name and `ocr-foundry` is the CLI executable,
calling `ocr_foundry.cli:main`. `ocr-foundry --version` prints
`OCR Foundry <version> (ocr-foundry <version>)`. The distribution is
`ocr-foundry`, the import package is `ocr_foundry`, the optional Rust extension
is `ocr-foundry-core`, and environment variables use the `OCR_FOUNDRY_*`
namespace. See [branding](BRANDING.md).

Commands: `evaluate`, `benchmark`, `generate`, `combine`, `layout`, `verify`, `view`, `web`, `doc-synth`.
Global flags: `-h, --help`, `-v, --version`.

## `ocr-foundry evaluate`

```bash
ocr-foundry evaluate --reference reference.jsonl --predictions predictions.jsonl \
  --normalization NFC
```

Scores supplied predictions offline, keyed by string `id` in UTF-8 JSONL.
Required flags are `--reference FILE` and `--predictions FILE`.
`--normalization {none,NFC}` defaults to raw-only `none`; NFC adds a separate
normalized report. `--word-tokenization whitespace` opts into WER with explicit
limitations for unspaced scripts. JSON goes to stdout; errors go to stderr with
status 2. No model or fonts are loaded. See [schema, metrics and real-document
protocol](EVALUATION.md).

## `ocr-foundry benchmark`

Offline harness for frozen benchmark suites. It runs no OCR, decodes no images
and downloads nothing; it hashes manifest files and scores supplied prediction
files with the `evaluate` metrics. The tracked `real_doc_v1` suite includes 103
references, placeholder crop bytes and a Tesseract 5.5.4 prediction baseline;
the placeholder files cannot be used to rerun OCR.

```bash
ocr-foundry benchmark freeze  --manifest suite/manifest.json [--lock NAME.json]
ocr-foundry benchmark verify  --lock suite/benchmark.lock.json \
  [--expect-dataset-fingerprint HASH] [--expect-suite-fingerprint HASH]
ocr-foundry benchmark compare --lock suite/benchmark.lock.json \
  [--split {train,dev,test}] [--baseline NAME] [--normalization {none,NFC}] \
  [--word-tokenization whitespace] [--format {text,json,markdown}] \
  [--expect-dataset-fingerprint HASH] [--expect-suite-fingerprint HASH]

`freeze` validates a manifest and writes a new lock beside it (default
`benchmark.lock.json`; `--lock` is a bare file name and an existing lock is never
overwritten). `verify` rebuilds the lock from the files it names and checks
leakage rules. Add `--check-near-duplicates` to `verify` for cross-split character trigram
Jaccard checking; `--near-duplicate-threshold` defaults to `0.8`. `compare` verifies first,
then scores every named run on the frozen references (`--split` is repeatable, default `test`).
Strata cover language, script, domain, and resolution. `--format {text,json,markdown}` controls output
(default `text`, emitting JSON; `markdown` outputs a formatted table). New OCR
runs require externally obtained rights-reviewed crops and predictions. Run metadata
is operator-declared and may nest at most 32 JSON container levels; deeper
metadata is rejected. Errors go to stderr with exit status 2 and nothing on stdout. See
[manifest, lock, runnable suite commands and report details](EVALUATION.md#frozen-benchmark-suites).

## `ocr-foundry layout`

Compose clean corpus lines into document-disjoint pages, with optional columns,
RTL flow, word geometry, table hierarchy and native vertical text.

```bash
ocr-foundry layout --corpus corpus.txt --fonts fonts --output pages \
  --columns 2 --page-direction rtl --hierarchy \
  --page-scale 1.25 --page-rotation 5
```
`--include-words` exports Unicode-whitespace tokens with code point offsets into
the logical line label (unspaced Khmer stays one token; U+200B stays inside).
`--writing-mode {horizontal-tb,vertical-rl,vertical-lr}` defaults to horizontal;
vertical modes use native RAQM `ttb`, with a named canvas centerline heuristic.
Words/vertical require shared libraqm with linked FreeType and RAQM-enabled Pillow.
`--enable-tables` uses `--table-rows 3`, `--table-columns 3` (`--table-cols`),
`--table-border-width 1` and `--table-padding 6`; cells expand/fit and overflow
paginate, including a final partial row. Words/tables/vertical select schema v5
and share every page transform. `--cluster-font-fallback` allows font ranges.
Use `--config configs/layout.yml` for explicit YAML; CLI flags override it and
layout never auto-loads a recipe.


`--page-scale FACTOR` defaults to 1 and must be positive and finite.
`--page-rotation DEGREES` defaults to 0, must be finite, and rotates visually
counterclockwise when positive. `--page-crop X Y W H` optionally crops the
expanded rotated output at integer coordinates.
`--page-flip {none,horizontal,vertical,both}` (default `none`) flips raster and coordinates after rotation and crop.
`--page-scale-range MIN MAX` and `--page-rotation-range MIN MAX` sample scale and rotation
deterministically per page from uniform ranges using page seeds.
Order: resize → expanded rotation → crop → flip. All annotations move with pixels; labels, source metadata and
logical reading order stay fixed. A crop that removes any line canvas (including
padding), geometry or nonwhite raster pixel fails with exit 2. The export is transactional: pages and annotations are staged in a hidden
sibling directory and published with one rename only after every write succeeds,
so a failed or zero-page run leaves the destination absent or empty. `--output`
must be absent or an empty directory. Forced termination can leave a hidden
staging directory; see [PAGE_LAYOUT.md](PAGE_LAYOUT.md) for destination, metadata
and crash limits.

Page transforms select schema v3 with float canvas polygons and transform
provenance. With transforms disabled, historical v1/v2 bytes stay unchanged.
All options also accept explicit layout YAML; augmentation sampling is separate.

`--page-perspective TLX TLY TRX TRY BRX BRY BLX BLY` (corner offsets, each within
10% of the smaller expanded page dimension; absent or all zeros is a no-op),
`--page-elastic-amplitude PX` (default 0; seeded 5x5 piecewise-affine mesh, at
most 10% of the smaller mesh cell), `--page-contrast FACTOR` (default 1, within
`[0.75, 1]`) and `--page-noise N` (default 0, integer `0..8`) select the v4
contract. Geometry runs resize → rotation → perspective → elastic mesh → crop;
contrast and noise are pointwise and run after the crop. Any effective v4 option
selects schema v4 (affine-only stays v3); neutral values keep earlier bytes.
Unsafe perspective, mesh folds, oversize pages and crops that would drop
geometry or nonwhite pixels exit 2 and, like any later-page failure, roll back
the whole transactional export (no partial destination remains). Seeded
streams make output reproducible, with or without the Rust extension.
See [page geometry, coordinate conventions and output schema](PAGE_LAYOUT.md).

## `ocr-foundry generate`

Generate a synthetic OCR dataset from a text corpus.

```bash
ocr-foundry generate [OPTIONS]
```

### Quick examples

```bash
# Minimal generation
ocr-foundry generate --corpus corpus/corpus.txt --fonts fonts --output data

# With YAML config
ocr-foundry generate --config configs/generate.yml

# Override specific values from YAML
ocr-foundry generate --config configs/generate.yml --copies 5 --height 64

# Count-only mode (no generation)
ocr-foundry generate --corpus corpus/corpus.txt --count-only

# Enable specific augmentation
ocr-foundry generate --blur-prob 0.5 --blur-min 0.1 --blur-max 0.9

# Pack to LMDB after generation (using --storage)
ocr-foundry generate --corpus corpus/corpus.txt --storage lmdb

# Pack to LMDB and keep raw files
ocr-foundry generate --corpus corpus/corpus.txt --storage both
```

### Options

#### Multilingual options

| Flag | Default | Behavior |
|---|---|---|
| `--multilingual` | false | Require RAQM; plain horizontal whole-line generation |
| `--cluster-font-fallback` | false | Enable grapheme cluster font fallback with multi-run RAQM baseline alignment |
| `--language TAG` | mixed | Corpus language metadata; legacy font-pool alias |
| `--font-pool NAME` | auto | Select a named top-level fonts subdirectory; multilingual auto searches all fonts |
| `--direction {auto,ltr,rtl}` | auto | Base direction passed identically to RAQM measurement/drawing |
| `--shaping-language TAG` | unset | Optional BCP-47 shaping language |
| `--norm-policy {legacy-khmer,nfc,none}` | legacy-khmer; nfc with multilingual | Explicit text normalization policy |
| `--clean-prob F` | 0 | Absolute probability of clean output before weighted method selection |
| `--min-text-height-for-augmentation PX` | 0 | Minimum visible line-ink height for destructive methods; 0 disables guard |
| `--min-glyph-height-for-augmentation PX` | 0 | Minimum actual glyph ink height for destructive methods using binary glyph mask; 0 disables guard |
| `--script-intensity-scale SCRIPT=FACTOR,...` | unset | Per-script intensity scaling (e.g. Khmr=0.7,Latn=0.9) |

See [multilingual limits, controls and font coverage](MULTILINGUAL.md) and the
[exact guarded methods and height semantics](AUGMENTATION.md#minimum-text-height-guard).
Unsupported whole lines produce actionable preflight errors; missing RAQM or
zero multilingual output returns nonzero. Mixed-font spans and decorations/effects
are currently rejected in multilingual mode.

#### Rendering

| Flag | Type | Default | Description |
|------|------|---------|-------------|
| `--fonts DIR` | str | `fonts/` | Root fonts directory: `<dir>/khmer/` and `<dir>/english/` |
| `--height PX` | int | 48 | Image height in pixels |
| `--width PX` | int | *auto* | Fixed image width; omit for variable width |
| `--color-mode {1,3}` | int | 1 | Output colour channels: 1=grayscale, 3=RGB |
| `--random-align-when-padded` | flag | false | Random left/center/right alignment with fixed `--width` |
| `--font-mode` | str | `random` | `random` = N augmented copies; `all` = one image per font per line |
| `--copies N` | int | 3 | Augmented copies per text line (font-mode=random) |
| `--mixed-font-prob F` | float | 0.0 | Probability of per-span font for mixed Khmer/English |
| `--retry-limit N` | int | 10 | Font selection retries when font lacks glyphs |
| `--text-deco-color-prob F` | float | 0 | Probability of a single random text color for the whole line (RGB only; requires `--color-mode 3`) |
| `--text-deco-underline-prob F` | float | 0 | Probability of underlining the whole line |
| `--text-deco-subscript-prob F` | float | 0 | Probability of lowering 1–2 random ASCII chars |
| `--text-deco-superscript-prob F` | float | 0 | Probability of raising 1–2 random ASCII chars |
| `--text-deco-italic-prob F` | float | 0 | Probability of italic rendering via a real italic/oblique variant font (skipped when none exists) |
| `--text-deco-bold-prob F` | float | 0 | Probability of bold rendering via a real bold variant font (skipped when none exists) |
| `--text-effect-background-prob F` | float | 0 | Probability of a highlight box behind the line |
| `--text-effect-echo-prob F` | float | 0 | Probability of faint offset duplicate (echo/ghost) copies |
| `--text-effect-glitch-prob F` | float | 0 | Probability of a small offset colour-split glitch look |
| `--text-effect-glow-prob F` | float | 0 | Probability of a soft blurred glow halo behind the text |
| `--text-effect-hollow-prob F` | float | 0 | Probability of outline-only glyphs with a background-colour interior |
| `--text-effect-huge-prob F` | float | 0 | Probability of oversized text relative to the canvas |
| `--text-effect-neon-prob F` | float | 0 | Probability of a bright neon-sign fill and glow |
| `--text-effect-outline-prob F` | float | 0 | Probability of a solid fill with a contrasting stroke outline |
| `--text-effect-pixel-prob F` | float | 0 | Probability of blocky/pixelated glyph edges |
| `--text-effect-shadow-prob F` | float | 0 | Probability of an offset blurred drop shadow |
| `--text-effect-tiny-prob F` | float | 0 | Probability of undersized text relative to the canvas |
| `--text-effect-transparent-prob F` | float | 0 | Probability of a partially see-through fill |

Text effects are mutually exclusive (Canva-style effects panel:
one effect at a time, first probability hit wins) but combine freely with the
`--text-deco-*` decorations above.

#### Variable line height

| Flag | Type | Default | Description |
|------|------|---------|-------------|
| `--line-height-mode {fixed,variable,bucketed}` | str | `fixed` | `fixed` = every image uses `--height` (backward compatible). `variable` = sample a height per image from the min/max range. `bucketed` = sample from the fixed set of heights spaced by `--line-height-step`. |
| `--min-line-height PX` | int | 32 | Minimum sampled line height |
| `--max-line-height PX` | int | 96 | Maximum sampled line height |
| `--line-height-step PX` | int | 8 | Align sampled/bucketed heights to a multiple of this many pixels |
| `--line-height-distribution {uniform,triangular}` | str | `uniform` | Shape of the `variable`-mode distribution; `triangular` clusters around `--default-line-height` |
| `--default-line-height PX` | int | *(range midpoint)* | Peak height for the triangular distribution |
| `--font-size-mode {fixed,proportional}` | str | `fixed` | `fixed` = choose from the preloaded font sizes. `proportional` = size the font relative to the sampled canvas height |
| `--min-font-scale F` | float | 0.65 | Minimum glyph height as a fraction of canvas height (font-size-mode=proportional) |
| `--max-font-scale F` | float | 0.9 | Maximum glyph height as a fraction of canvas height (font-size-mode=proportional) |
| `--vertical-padding-mode {fixed,random}` | str | `fixed` | `random` samples top/bottom padding as a ratio of canvas height instead of a constant pixel amount |
| `--min-vertical-padding-ratio F` | float | 0.04 | Minimum vertical padding as a fraction of canvas height |
| `--max-vertical-padding-ratio F` | float | 0.18 | Maximum vertical padding as a fraction of canvas height |
| `--record-metadata` | flag | false | Write `metadata.jsonl` (with `font_sha256`, `runtime_version`, and `original_text`) and `provenance.jsonl` (for JSONL corpora) per split |

Every generated image is produced by rendering onto a clean canvas at its
natural size and then uniformly *resizing* (never cropping) to the sampled
target height, so glyphs (including Khmer diacritics) are never clipped
regardless of which height gets sampled. `labels.txt` is unaffected: variable
height is encoded entirely in the image dimensions.

```bash
# Sample heights in [32, 96], aligned to 8px steps
ocr-foundry generate --corpus corpus/corpus.txt \
  --line-height-mode variable --min-line-height 32 --max-line-height 96 --line-height-step 8

# Also vary font scale and padding, and record per-sample metadata
ocr-foundry generate --corpus corpus/corpus.txt \
  --line-height-mode variable --min-line-height 32 --max-line-height 96 \
  --font-size-mode proportional --min-font-scale 0.65 --max-font-scale 0.9 \
  --vertical-padding-mode random --min-vertical-padding-ratio 0.04 --max-vertical-padding-ratio 0.18 \
  --record-metadata
```

#### Corpus

| Flag | Type | Default | Description |
|------|------|---------|-------------|
| `--corpus FILE` | str | `corpus/corpus.txt` | Path to plain text corpus |
| `--min-length N` | int | 1 | Minimum character length |
| `--max-length N` | int | 260 | Maximum character length |
| `--lines N` | int | 0 | Max lines to use (0 = all) |
| `--seed N` | int or `none` | 42 | Controls split shuffling and per-sample rendering/augmentation across worker counts; `none` disables per-sample seeding. Fixed inputs, fonts and runtime are needed for byte reproducibility; seeded augmentation uses Python instead of native Rust. |
| `--val-percent PCT` | float | *(10.0 if unset)* | Validation split percentage [0, 100). If only this is set, test=0. |
| `--test-percent PCT` | float | *(10.0 if unset)* | Test split percentage [0, 100). If only this is set, val=0. |
| `--split-ratios TRAIN VAL TEST` | float×3 | *none* | Explicit ratios (e.g. `80 10 10`), normalised to sum to 1.0. Overrides `--val-percent`/`--test-percent`. Use `100 0 0` to disable splitting. |
| `--test-file FILE` | str | *none* | Separate test corpus file. When set, it is the sole source of the test split. The ratio-based split does not also carve one out. |
| `--count-only` | flag | - | Print filter stats and estimated image count, then exit |
| `--image-dir DIR` | str | *none* | Path to existing images (bypass text rendering) |

#### Output

| Flag | Type | Default | Description |
|------|------|---------|-------------|
| `--output DIR` | str | `data/` | Output directory |
| `--append` | flag | - | Append new samples if output exists |
| `--overwrite` | flag | - | Delete and recreate if output exists |
| `--vocab FILE` | str | *auto* | Path for vocab.json |
| `--skip-vocab` | flag | false | Do not build vocab.json |
| `--output-format` | str | `jpg` | Output image format: `png`, `jpg`, or `tiff` |
| `--jpeg-quality N` | int | 90 | JPEG quality for jpg output (0–100) |
| `--storage` | str | `raw` | Storage mode: `raw` (image files), `lmdb` (pack + delete), `both` (save + pack + keep) |

#### LMDB Packing

The preferred way to control storage is `--storage {raw,lmdb,both}` (see Output section above).
The legacy flags below are still supported:

| Flag | Type | Default | Description |
|------|------|---------|-------------|
| `--pack-lmdb` | flag | - | *(legacy)* Pack generated dataset into LMDB |
| `--keep-raw` | flag | - | *(legacy)* Keep raw image files after LMDB packing |
| `--lmdb-jpeg-quality N` | int | 90 | JPEG quality for LMDB-stored images |
| `--lmdb-map-size-gb N` | int | 256 | LMDB map size in GiB |
| `--lmdb-verbose` | flag | - | Print skipped/corrupt image warnings during LMDB packing |

#### Workers

| Flag | Type | Default | Description |
|------|------|---------|-------------|
| `--workers N` | int | 0 | Worker processes; 0 = auto, 1 = serial |
| `--worker-timeout SEC` | int | 300 | Seconds before a worker batch times out |

#### Text Normalization

The language and cleanup options apply to `--norm-policy legacy-khmer`. Use the
flat YAML keys `norm_khmer_language` and `norm_fold_coeng_da` to set these options
in a recipe. The paired fold flags override the YAML value in either direction.

| Flag | Type | Default | Description |
|------|------|---------|-------------|
| `--norm-khmer-language {km,xhm}` | str | `km` | Use Modern Khmer (`km`) or Middle Khmer (`xhm`) syllable rules |
| `--norm-fold-coeng-da` / `--no-norm-fold-coeng-da` | flag | off | Fold coeng da to coeng ta in Modern Khmer only |
| `--norm-unicode-norm` | str | `NFKC` | Unicode normalization form |
| `--norm-emoji-replacement STR` | str | `""` | Replacement string for emoji |
| `--norm-url-replacement STR` | str | `""` | Replacement string for URLs |
| `--norm-no-remove-zwsp` | flag | - | Keep zero-width spaces |
| `--norm-no-fix-encoding` | flag | - | Disable ftfy encoding fixes |
| `--norm-no-uncurl-quotes` | flag | - | Disable quote uncurling |
| `--norm-no-fix-line-breaks` | flag | - | Disable line break normalization |
| `--norm-passthrough` | flag | - | Skip all normalization |

#### Augmentation Methods

Each method has three flags: `--<name>-prob`, `--<name>-min`, `--<name>-max`.
`extrusion` additionally has geometry flags listed after the table below.

`--font-intensity-scale FONT=FACTOR,...` (YAML `font_intensity_scales`) multiplies
the script factor by a font factor. Use an exact font path or a unique filename
including its extension; duplicate filenames require paths. Paths take precedence.
Mixed/cluster-font lines use the primary font's factor for the whole line.
Factors must be finite and non-negative. Normalized intensities clamp to `[0,1]`;
`extreme_resize` keeps pixel-height units with a minimum of one pixel.


| Method | Prob | Min | Max | Description |
|--------|------|-----|-----|-------------|
| `sauvola` | 0.2 | 0.1 | 0.9 | Sauvola local-threshold degradation |
| `geo-warp` | 0.2 | 0.1 | 0.9 | 4-point perspective warp |
| `vertical-crop` | 0.0 | 0.1 | 0.9 | Random vertical crop |
| `blur` | 0.4 | 0.1 | 0.9 | Motion/Median/Gaussian blur |
| `distortion` | 0.3 | 0.1 | 0.9 | Optical/Grid/Elastic distortion |
| `albu-noise` | 0.4 | 0.1 | 0.9 | Gaussian/Multiplicative noise |
| `jpeg-compression` | 0.4 | 0.1 | 0.9 | JPEG compression artifacts |
| `rotation` | 0.0 | 0.1 | 0.9 | Random rotation |
| `salt-pepper` | 0.15 | 0.1 | 0.9 | Salt-and-pepper impulse noise |
| `background-texture` | 0.35 | 0.1 | 0.9 | Procedural paper texture |
| `lowdpi` | 0.0 | 0.1 | 0.9 | Low-DPI rendering simulation |
| `oversample` | 0.0 | 0.1 | 0.9 | Oversample rendering |
| `extreme-resize` | 0.0 | 8 | 1920 | Extreme source-resolution simulation (`min`/`max` are pixel heights, not `[0, 1]`) |
| `low-contrast-caption` | 0.0 | 0.1 | 0.9 | Low-contrast small caption text |
| `perspective` | 0.0 | 0.1 | 0.9 | Perspective warp |
| `elastic` | 0.0 | 0.1 | 0.9 | Elastic distortion |
| `random-crop` | 0.0 | 0.1 | 0.9 | Random height crop |
| `online-blur` | 0.0 | 0.1 | 0.9 | Gaussian/Motion blur |
| `online-noise` | 0.0 | 0.1 | 0.9 | Additive Gaussian noise |
| `hsv` | 0.0 | 0.1 | 0.9 | HSV color jitter |
| `reverse` | 0.0 | 0.0 | 1.0 | Color reversal |
| `brightness-contrast` | 0.0 | 0.1 | 0.9 | Brightness/contrast jitter |
| `pixelation` | 0.0 | 0.1 | 0.9 | Pixelation (downscale-upscale) |
| `gradient-illumination` | 0.0 | 0.1 | 0.9 | Gradient illumination overlay |
| `morphological` | 0.0 | 0.1 | 0.9 | Morphological erode/dilate |
| `anisotropic-dilation` | 0.0 | 0.1 | 0.9 | Anisotropic dilation |
| `luminous-halo` | 0.0 | 0.1 | 0.75 | Near-white fill with a soft colored bloom (color needs `--color-mode 3`) |
| `extrusion` | 0.0 | 0.3 | 0.9 | Raised (extruded) lettering on a tilted page; extra geometry flags below |

#### Extrusion flags

`extrusion` is the first method with knobs beyond `--<name>-prob/-min/-max`.
Each is forwarded to the augmentation as a keyword argument and is validated at
config-build time; omitted flags keep their defaults.

| Flag | Type | Default | Description |
|------|------|---------|-------------|
| `--extrusion-depth F` | float | 0.12 | Extrusion depth as a fraction of ink height, `(0, 0.5]`. Upper bound: walls are capped at half the line's narrowest interior ink-free column gap so dense scripts do not fuse neighbouring glyphs |
| `--extrusion-yaw DEG` | float | 26 | Maximum absolute page yaw in degrees, `[0, 60)` |
| `--extrusion-pitch DEG` | float | 18 | Maximum absolute page pitch in degrees, `[0, 60)` |
| `--extrusion-shadow F` | float | 0.55 | Cast-shadow opacity, `[0, 1]` |
| `--extrusion-face-color {auto,ink}` | str | `auto` | Top-face colour: `auto` samples the ink colour, `ink` keeps rendered pixels |
| `--extrusion-pose-fit {damp,zoom}` | str | `damp` | `damp` fades the tilt to keep glyph size; `zoom` uses the full sampled tilt and lets glyphs shrink. Canvas height is unchanged in both |

---

## `ocr-foundry verify`

Render every augmentation method at two fixed intensities on clean canvases. The
two intensities default to `0.0` and `1.0` and are settable via `--min` / `--max`;
each column uses exactly that intensity rather than a value sampled at random from
the range.

Each individual `text_deco_*` (bold, italic, underline, color, subscript,
superscript) and `text_effect_*` (background, echo, glitch, glow, hollow, huge,
neon, outline, pixel, shadow, tiny, transparent) probability is also verifiable
the same way, one at a time. Pass e.g. `--method text_deco_bold` or `--method
text_effect_glow`, which pins just that probability to the fixed intensity (all
others at 0) and re-renders, rather than applying an augmentation function to
a clean canvas.

```bash
ocr-foundry verify [OPTIONS]
```

### Options

| Flag | Type | Default | Description |
|------|------|---------|-------------|
| `--fonts DIR` | str | `fonts/` | Root fonts directory |
| `--corpus FILE` | str | *none* | Optional corpus file to draw sample texts from (falls back to built-in samples) |
| `--output-dir DIR`, `--output` | str | `verify_output/` | Directory for comparison PNG images |
| `--height PX` | int | 48 | Image height in pixels |
| `--width PX` | int | *auto* | Fixed image width; omit for variable width |
| `--count N` | int | 6 | Number of sample texts per method |
| `--min F` | float | 0.0 | Fixed intensity in `[0, 1]` for the MIN column. For `--method extreme_resize` this is a pixel height instead (default: 8) |
| `--max F` | float | 1.0 | Fixed intensity in `[0, 1]` for the MAX column. For `--method extreme_resize` this is a pixel height instead (default: 1920) |
| `--repeats N` | int | 2 | Augmentation repeats per text, for variety |
| `--method NAME [NAME ...]` | str | *all* | Restrict verification to specific method(s), including `text_deco_*`/`text_effect_*` names |
| `--show` | flag | - | Display each comparison interactively |

### Examples

```bash
# Verify every method using built-in sample texts
ocr-foundry verify --fonts fonts/ --output-dir verify_output/

# Draw sample texts from a corpus, restrict to two methods
ocr-foundry verify --fonts fonts/ --corpus corpus/corpus.txt --method blur rotation

# More samples per method, shown interactively
ocr-foundry verify --fonts fonts/ --count 10 --show

# Compare two intensities from the middle of the range
ocr-foundry verify --fonts fonts/ --min 0.3 --max 0.6

# extreme_resize: --min/--max are pixel heights here, not [0, 1] fractions
ocr-foundry verify --fonts fonts/ --method extreme_resize --min 16 --max 800
```

Output: one PNG per augmentation method, showing the MIN intensity (left) vs the MAX intensity (right) side-by-side on a clean canvas. The RNG is reseeded per image so pure-Python methods reproduce across runs (Rust-accelerated methods keep their own thread RNG and still vary).

---

## `ocr-foundry view`

Preview and extract images from LMDB databases.

```bash
ocr-foundry view [OPTIONS]
```

### Options

| Flag | Type | Default | Description |
|------|------|---------|-------------|
| `--lmdb DIR` | str | *required* | Path to LMDB directory (containing `data.mdb`) |
| `--summary` | flag | - | Print summary (count, key stats) |
| `--count N` | int | 0 | Number of samples to read (0 = all, capped by `--max-count`) |
| `--max-count N` | int | 100 | Default max samples read when `--count` is not given |
| `--output-dir DIR`, `-o` | str | *none* | Extract all read samples to a directory |
| `--labels-only` | flag | - | Print labels only, no images |

### Examples

```bash
# View summary
ocr-foundry view --lmdb data/train/lmdb/ --summary

# Extract all images
ocr-foundry view --lmdb data/train/lmdb/ --output-dir extracted/

# Print labels only
ocr-foundry view --lmdb data/train/lmdb/ --labels-only
```

---

## `ocr-foundry combine`

Merge multiple datasets into one (n-way merge).

```bash
ocr-foundry combine DATASET [DATASET ...] [OPTIONS]
```

Each input dataset may have `train/` and/or `val/` subdirectories, and each split
can be raw (`labels.txt` + `images/`) or LMDB (`lmdb/`).
The merged output is always LMDB. A merged `vocab.json`, covering every
character across all merged splits, is written to the output directory too.

### Options

| Flag | Type | Default | Description |
|------|------|---------|-------------|
| `--output DIR`, `-o` | str | `data_combined` | Output directory |
| `--overwrite` | flag | - | Overwrite existing output directory without prompting |
| `--keep-raw` | flag | - | Keep raw images after LMDB packing |
| `--jpeg-quality N` | int | 90 | JPEG quality |
| `--map-size-gb N` | int | 256 | LMDB map size in GiB |
| `--vocab FILE` | str | `OUTPUT/vocab.json` | Path to write merged vocab.json |
| `--skip-vocab` | flag | - | Do not build a merged vocab.json |
| `--verbose` | flag | - | Print merge and LMDB packing progress |

### Examples

```bash
# Combine 3 datasets
ocr-foundry combine data_run1/ data_run2/ data_run3/ --output data_merged/

# Combine with YAML config
ocr-foundry combine --config configs/combine.yml data_run1/ data_run2/
```

---

## `ocr-foundry doc-synth`

Generate one page per template in the current Studio Template Gallery catalog.

```bash
ocr-foundry doc-synth --count 66 --seed 42
```

| Flag | Default | Description |
|------|---------|-------------|
| `--count N` | `20` | Number of document pages to generate |
| `--seed N` | `42` | Deterministic generation seed |
| `--workspace DIR` | `./output` | Use the same workspace as `ocr-foundry web` |
| `--doc-synth-dir DIR` | *auto* | Path to the optional `web/` worker checkout |

The command publishes the completed dataset to `<workspace>/doc_synth`. If that
directory already contains data, use a different workspace. The PyPI command requires
the optional `web/` checkout with Node.js, its npm dependencies, and Chromium installed.
[Setup instructions](WEB_UI.md#requirements-and-optional-node--chromium-support)

---

## `ocr-foundry web`

Start the unified OCR Foundry Studio Web UI server (`ocr-foundry web`).

```bash
ocr-foundry web [--host HOST] [--port PORT] [--workspace DIR] [--doc-synth-dir DIR] [--open]
```

### Options

| Flag | Type | Default | Description |
|------|------|---------|-------------|
| `--host HOST` | str | `127.0.0.1` | Bind address for the HTTP server |
| `--port PORT` | int | `8000` | TCP port to listen on |
| `--workspace DIR` | str | `./output` | Workspace root directory for generated outputs, LMDB reads, and exports |
| `--doc-synth-dir DIR` | str | *auto* | Optional path to `web/` for the Node/Playwright Document Synthesis worker |
| `--open` | flag | false | Open the Web UI URL in the default browser on startup |

Studio views are line lab, layout, eval, gallery, inspector, 3D capture, spectrify, synthesize, and catalog.
Release wheels bundle the Studio frontend and serve it with Python alone.
Source checkout startup uses Node.js and npm to build or refresh the frontend when needed.
Server-side 66-template document synthesis requires Node.js, a separate `npm --prefix web install`, and Playwright Chromium.
The catalog stays available when that worker is absent.
See [WEB_UI.md](WEB_UI.md) for routes, capabilities, and dev mode.

---

## YAML Configuration

`generate`, `combine` and `layout` support `--config FILE` for YAML defaults.
Layout loads only an explicit config; generate/combine also discover their default recipes.
CLI flags override YAML values.

```bash
# Auto-detects configs/generate.yml if present
ocr-foundry generate

# Explicit config path
ocr-foundry generate --config my_config.yml

# Override specific values
ocr-foundry generate --config my_config.yml --copies 10 --height 64
```

See [CONFIG.md](CONFIG.md) for detailed config file documentation.

---

## Environment Variables

| Variable | Description |
|----------|-------------|
| `OCR_FOUNDRY_MP_START_METHOD` | Override multiprocessing start method (`forkserver`, `fork`, or `spawn`). Linux defaults to `forkserver` so worker processes are not forked from a thread. Scripts that call generation with multiple workers must wrap that call in a module-level `if __name__ == "__main__":` that actually runs. A quoted copy, or the same `if` nested in a function or under `if False:`, does not count. Set this to `fork` only when the parent is still single-threaded and a guard is impractical. |
