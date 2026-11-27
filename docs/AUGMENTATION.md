# Augmentation Reference

`ocr-foundry` provides 28 augmentation methods in a unified registry.
Each augmented image receives **exactly one** method applied to a clean rendered canvas; effects are never stacked. Opt-in clean sampling and the minimum-height guard can emit an unaugmented render.

21 of the 28 methods run through a native Rust extension when available (falling back to
pure Python/OpenCV otherwise). The exceptions are `distortion`, `albu_noise`,
`gradient_illumination`, `extreme_resize`, `low_contrast_caption`, `luminous_halo`, and
`extrusion`.
See [RUST_ACCELERATION.md](RUST_ACCELERATION.md) for details.

## Architecture

```text
Clean canvas -> pick 1 method (weighted by prob) -> sample intensity ∈ [min, max] -> apply -> output
```

### Selection

From all methods with `prob > 0`, one is chosen with probability proportional to its `prob` weight:

```
P(method_i) = prob_i / Σ prob_j    (for all enabled methods j)
```

### Clean samples

`--clean-prob F` (YAML `clean-prob`, default `0`) is an absolute probability
of emitting the clean render before weighted augmentation selection. For
example, `0.25` emits clean images on 25% of draws; the remaining draws select
among eligible methods using their relative weights. Zero preserves the legacy
random draw sequence. New multilingual mode also emits clean when no method is
enabled. Legacy mode with no methods retains its existing no-image behavior
unless the height guard is enabled. Per-method preview and existing-image APIs
do not sample `clean-prob`; it controls one-image text generation only.

### Minimum text and glyph height guards

`--min-text-height-for-augmentation PX` (YAML `min-text-height-for-augmentation`, default `0`)
and `--min-glyph-height-for-augmentation PX` (YAML `min-glyph-height-for-augmentation`, default `0`)
enable opt-in size gates. Zero disables them and retains legacy augmentation behavior.
Negative or noninteger values are rejected. A positive threshold excludes destructive methods
**before method and intensity sampling**, and checks again before application:

`geo_warp`, `vertical_crop`, `blur`, `distortion`, `rotation`, `lowdpi`,
`extreme_resize`, `low_contrast_caption`, `perspective`, `elastic`, `random_crop`,
`online_blur`, `pixelation`, `morphological`, `anisotropic_dilation`, `luminous_halo`,
`extrusion`.

A binary `glyph_mask` is generated during rendering and resized synchronously with the text canvas.
`--min-glyph-height-for-augmentation` checks the active pixel height of this mask, measuring
the line's glyph-ink extent rather than the whole-line bounding box. This prevents text decorations
(such as underlines, shadow boxes, or halos) from artificially inflating the measured ink height
and bypassing the guard. It does not measure the height of each individual glyph or diacritic component.
For plain renders without decorations or masks, line-ink height is measured as the inclusive row
span of pixels darker than 128 on white.
For pre-existing images, `ImageRenderer.augment_image(img, enabled_methods, mask=...)` accepts an
explicit binary mask. When provided, glyph height is computed from the mask; otherwise, glyph
height is treated as unknown and blocks guarded methods conservatively.

Eligible methods keep their relative weights; color operations such as `hsv`,
`reverse`, `brightness_contrast` and `gradient_illumination` remain available.
Other unlisted methods, including noise, Sauvola and compression, are not gated.
If no enabled method is eligible, the opt-in path returns the clean image
rather than silently losing the sample. Kernel failures still fail normally;
they are not disguised as a clean fallback. Low-level augmentation functions
called outside `ImageRenderer` have no size contract.

This guard does not certify readability or label preservation: a sufficiently
tall line can still lose a distinguishing mark to a crop or severe blur, and
small glyphs in a tall mixed line remain vulnerable. It does not impose a lower
bound on intermediate downsample resolution, and does not gate render-time text
effects. The separate [realistic multilingual recipe](../configs/multilingual-realistic.yml)
disables foreground-cutting crops and uses mild settings. Calibrate against
real-document OCR/visual acceptance for each script. With `--record-metadata`,
one-image generation records `augmentation`, `augmentation_intensity`,
`augmentation_reason`, and measured `text_height` (null when unmeasured), beside
font/language and final canvas dimensions. `clean_probability` and
`no_eligible_method` distinguish the clean decisions.

### Intensity

Once a method is chosen, its intensity is sampled uniformly from its configured `[min, max]` range (both in [0, 1]
for every method except `extreme_resize`, whose `min`/`max` are absolute pixel heights; see below).
The method maps this to physical units:

| Method | intensity -> physical |
|--------|---------------------|
| blur | kernel size [3, 15] |
| rotation | degrees [0.5, 8.0] |
| salt_pepper | pixel density [0.001, 0.04] |
| jpeg_compression | quality [95, 25] (inverted) |
| sauvola | k value [0.05, 0.50] |
| geo_warp | corner displacement [0.5, 12] px |
| lowdpi | downsample ratio [0.15, 0.80] |
| luminous_halo | blur sigma `0.5 + intensity * 0.10 * min(h, w)` (capped), halo opacity [0.25, 0.80] |
| extrusion | pose strength `0.5 + 0.5 * intensity` of the configured `--extrusion-yaw`/`-pitch` maxima |

### Script intensity scaling

`--script-intensity-scale SCRIPT=FACTOR,...` (YAML `script_intensity_scales: {SCRIPT: FACTOR, ...}`)
scales sampled augmentation intensity deterministically by a per-script multiplier.
The line's script is detected matching ISO 15924 script codes (e.g. `Khmr=0.7,Latn=0.9`).
This combines multiplicatively with `--font-intensity-scale`. Normalized methods clamp
to `[0,1]`; `extreme_resize` keeps pixel units with a minimum of one pixel.
## Augmentation Methods (28 methods)

### `sauvola`: Sauvola Local Threshold Degradation

Simulates degraded binarization artifacts common in scanned documents.

- **Intensity -> k parameter** [0.05, 0.50]
- Uses adaptive window (25 px, capped by image size)
- Blends binary result with original via weighted alpha

### `geo_warp`: Geometric Perspective Warp

4-point perspective distortion simulating camera angle or page curl.

- **Intensity -> corner displacement** [0.5, 12] px
- Background color estimated from image border
- Border filled with estimated background

### `vertical_crop`: Vertical Crop

Crops and pads top or bottom edge, simulating misaligned scanning.

- **Intensity -> crop amount** [1, 8] px
- Crops from foreground region edge
- Pads with estimated background color

### `blur`: Blur (Motion/Median/Gaussian)

Uses Albumentations `OneOf` pipeline (falls back to OpenCV GaussianBlur).

- **Intensity -> kernel size** [3, 15] (odd)
- Random choice: MotionBlur, MedianBlur, or GaussianBlur
- Pure OpenCV fallback if Albumentations unavailable

### `distortion`: Distortion (Optical/Grid/Elastic)

Uses Albumentations `OneOf` pipeline (no-op fallback without Albumentations).

- **Intensity -> distort_limit** [0.05, 0.30]
- Random choice: OpticalDistortion, GridDistortion, or ElasticTransform
- Grid uses 5 steps; Elastic uses 20 sigma

### `albu_noise`: Noise (Gaussian/Multiplicative)

Uses Albumentations `OneOf` pipeline (OpenCV fallback available).

- **Intensity -> std deviation** [0.005, 0.20] normalized units
- Random choice: GaussNoise or MultiplicativeNoise
- Fallback: additive Gaussian noise σ [3, 25]

### `jpeg_compression`: JPEG Compression Artifacts

Encodes and decodes the image at configurable quality levels.

- **Intensity -> JPEG quality** [95, 25] (inverted: higher intensity = lower quality)
- Uses cv2.imencode/imdecode round-trip
- Handles both grayscale and RGB

### `rotation`: Random Rotation

Small-angle rotation with border fill.

- **Intensity -> max degrees** [0.5, 8.0]
- Direction: random clockwise or counter-clockwise
- Border filled with estimated background color

### `salt_pepper`: Salt-and-Pepper Noise

Impulse noise: random white (salt) and black (pepper) pixels.

- **Intensity -> pixel density** [0.001, 0.04]
- Equal distribution of salt and pepper
- Works on both grayscale and RGB

### `background_texture`: Background Texture Overlay

Procedural paper-like texture with three modes:

1. **Fine grain**: per-pixel Gaussian noise
2. **Coarse blotches**: low-resolution noise upscaled and blurred
3. **Streaks**: horizontal line artifacts (scanner streaks)

- **Intensity -> blend alpha** [0.05, 0.30]
- Texture suppressed over dark ink regions (preserves text legibility)

### `lowdpi`: Low-DPI Simulation

Downscale-then-upscale using NEAREST for downsample and LANCZOS4 for upsample.

- **Intensity -> downsample ratio** [0.15, 0.80] (inverted: higher = smaller = lower DPI)
- Minimum output dimension: 2 px

### `oversample`: Oversample Rendering

Post-hoc sharpening filter (the rendering-mode oversample is handled in
the renderer, not here).

- **Intensity -> sharpen strength** [1.0, 1.5]
- Uses a 3×3 unsharp mask kernel

### `extreme_resize`: Extreme Source-Resolution Simulation

Isotropically resizes the clean canvas to a sampled target height in pixels
(width scales with it) before the pipeline resizes it back to line height,
simulating a tiny/pixelated source (small end of the range, e.g. `8`) or a
huge scan later shrunk down (large end, e.g. `1920`).

- **Intensity is an absolute pixel height, not a `[0, 1]` fraction**. This is the
  only method where that's true. Default range `min=8`, `max=1920`
  (`ExtremeResizeConfig`); disabled by default (`prob: 0.0`).
- Downscale uses `INTER_AREA`, upscale uses `INTER_LINEAR`
- CLI: `--extreme-resize-prob/-min/-max`

### `low_contrast_caption`: Low-Contrast Small Caption Text

Simulates faded, small-point captions/footnotes common in scanned documents:
dynamic range compresses toward mid-gray and fine stroke detail softens as if
the text were rendered at a small point size.

- **Intensity -> contrast compression** [0.15, 0.65]
- **Intensity -> downscale ratio** [0.85, 0.45] (inverted: higher intensity = smaller = softer)
- Compression blends pixel values toward `0.6 × background + 0.4 × neutral gray`
- Detail loss via `INTER_AREA` downscale followed by `INTER_LINEAR` upscale

---

## Training-time Augmentations

These methods simulate augmentations typically applied during OCR training.
They are disabled by default (`prob: 0.0`); enable them individually to include them.

### `perspective`: Online Perspective Warp

Mild perspective distortion via OpenCV `getPerspectiveTransform`.

- **Intensity -> max displacement fraction** [0.02, 0.12] of image size
- Border filled with gray (128)

### `elastic`: Online Elastic Distortion

Displacement-field-based elastic deformation.

- **Intensity -> displacement sigma** [0.02×size, 0.12×size]
- Coarse grid scaled to full resolution

### `random_crop`: Online Random Height Crop

Crop top or bottom and resize back to original dimensions.

- **Intensity -> crop fraction** [0.01, 0.08] of height

### `online_blur`: Online Blur

Gaussian or Motion blur.

- **Intensity -> kernel size** [3, 7] (odd)
- 50% chance of MotionBlur if Albumentations available

### `online_noise`: Online Gaussian Noise

Additive Gaussian noise.

- **Intensity -> noise sigma** [3, 30]

### `hsv`: HSV Color Jitter

Saturation and value adjustments (grayscale images pass through unchanged).

- **Intensity -> jitter factor** [0.60, 0.95]
- Independent random multiplier for S and V channels

### `reverse`: Color Reversal

Inverts pixel values (dark <-> light). Common for handling negative/white-on-black text.

- **Intensity ignored**: binary on/off effect
- `255 - pixel` for every pixel

### `brightness_contrast`: Brightness/Contrast Jitter

Alpha (contrast) and beta (brightness) adjustments via `cv2.convertScaleAbs`.

- **Intensity -> contrast spread** [0.02, 0.25], brightness [0, ±30]

### `pixelation`: Pixelation

Downscale then upscale to produce blocky/pixelated artifacts.

- **Intensity -> scale fraction** [0.2, 0.9] (inverted: higher = more pixelated)
- Random interpolation: NEAREST or LINEAR

### `gradient_illumination`: Gradient Illumination

Linear gradient overlay simulating uneven lighting.

- **Intensity -> gradient strength** [0.1, 0.6]
- Random direction: horizontal or vertical, left-to-right or right-to-left

### `morphological`: Morphological Operations

Erosion or dilation with a small kernel.

- **Intensity 0.0–0.5 -> kernel size 2**; **0.5–1.0 -> kernel size 3**
- Khmer-aware mode: 70% erode, 30% horizontal dilate
- English mode: 50/50 erode/dilate with square kernel

### `anisotropic_dilation`: Anisotropic Dilation

Directional dilation simulating dot-matrix printer spread.

- **Intensity 0.0–0.5 -> kernel size 2**; **0.5–1.0 -> kernel size 3 or 4**
- Random direction: horizontal or vertical kernel

### `luminous_halo`: Luminous Halo

Post-render image effect: a soft outer bloom. On RGB, the glyph core is also filled near-white. Not the render-time `glow`, `neon`, `outline`, or `hollow` strokes (those are hard edges or a same-color halo, and they have no min/max).

- **Intensity -> blur sigma** `0.5 + intensity * 0.10 * min(height, width)`, capped at 40% of the gap from the ink box to the image border. The bloom fades out instead of clipping into a hard rim. Canvas size does not change.
- **Halo opacity** `0.25 + 0.55 * intensity`
- Hue comes from `random` (the same seed as the rest of generation): mostly green, otherwise cyan or magenta
- Ink is pixels that deviate from the border background. Counters stay holes. On RGB, the ink mask is painted near-white only when background luminance is at least 128. Darker pages keep the original fill so the line is not inverted. Grayscale keeps the dark core
- Colored bloom needs `color-mode: 3`. Grayscale gets a light fringe outside the core, not a white fill. The method is not in `_RGB_PREFERRED_METHODS`, because that path converts the result back to gray and would drop the hue
- Disabled by default (`prob` 0.0, intensity range 0.1–0.75). Python only

### `extrusion`: Raised (Extruded) Lettering

Post-render 3D effect: "raised lettering on a card tilted in space". The clean
page is projected through a pinhole camera after a sampled yaw/pitch/roll pose,
the ink silhouette is extruded toward the camera in height slices, and a cast
shadow is dropped on the page. Geometry only: glyph count, order and shapes are
preserved -- the projective warp, walls and shading are the only changes, so the
line stays a valid OCR label. Not the render-time `shadow`/`echo` effects (those
are stylised text fills with no perspective).

- **Knobs** (CLI `--extrusion-<knob>`, YAML `extrusion-<knob>`):
  - `depth` `(0, 0.5]`, default `0.12` -- extrusion depth as a fraction of ink height, an *upper bound* (see the legibility clamp below)
  - `yaw` `[0, 60)`, default `26` -- maximum absolute yaw in degrees
  - `pitch` `[0, 60)`, default `18` -- maximum absolute pitch in degrees
  - `shadow` `[0, 1]`, default `0.55` -- cast-shadow opacity
  - `face-color` `auto|ink`, default `auto` -- `auto` samples one ink colour for the top face, `ink` keeps the rendered per-pixel ink
  - `pose-fit` `damp|zoom`, default `damp` -- which side of the canvas-height tradeoff pays: `damp` fades the tilt to keep glyph size, `zoom` keeps the sampled tilt and lets glyphs shrink (numbers below)
- **Intensity -> pose strength** `0.5 + 0.5 * intensity` of the configured yaw/pitch maxima. The sign of yaw and pitch is drawn independently per image (plus a small roll), so the page can fall away in any direction. Same seed, same pose
- Composited far to near: paper (ink footprint erased), cast shadow at height 0, ~10 wall slices tinted from dark at the page to lighter toward the face, then the top face. Each slice has its own projected quad, so the walls converge with the plane
- **Canvas and glyph scale.** The plate is fitted to the height *inside* its
  border (`h - 2 * margin`), so the returned canvas is the line's own height
  (occasionally one pixel taller from the `ceil`) in **both** `pose-fit` modes,
  and the pipeline's fit-to-line-height step is ~1:1 instead of adding a second
  shrink. Because the pipeline always resizes to canvas height, a tilted plate
  that rises across a very wide line cannot keep both its glyph size and its
  full tilt; `pose-fit` chooses which side pays.
  - `damp` (default): the sampled pose is halved until the glyph scale at the
    page centre clears 85% of the clean height (and the projected plate stays
    inside 1.10 x the line height). Glyph size wins, so the tilt fades as the
    aspect grows. Measured on the whole pipeline at `h=48`, intensity `0.9`,
    `w=900`: median component height `0.90x` clean and median `|baseline
    slope|` `0.0019`; at intensity `0.5`, `w=371`: `0.87x` and `0.0001`.
  - `zoom`: the sampled pose is used at full strength and only the plate's
    bounding box is fitted, so the canvas height and memory bound are the same
    as `damp` and the pose spends glyph size instead of tilt. Measured at the
    same inputs: glyph `0.40x` and slope `0.0702` at `h=48`, intensity `0.9`,
    `w=900` (36.9x the damp tilt); glyph `0.65x` and slope `0.0368` at
    intensity `0.5`, `w=371`. The two modes are a straight swap at one canvas
    height: `zoom` never grows the canvas, it only resamples the line smaller.
  - Medians across seeds agree with the single-seed numbers above: at
    `h=48`, intensity `0.9`, `w=900`, `damp` is `0.87x`/`0.0012` and `zoom`
    `0.44x`/`0.0638` over seeds 0-9. Taller canvases spend a smaller share of
    their height on the border, so more tilt survives: a 128 px canvas keeps
    the configured pose (baseline slope > 0.02 at intensity 1.0 with `yaw=30`,
    `pitch=22`).
- **Legibility clamp on wall depth.** `depth` is an upper bound, not the exact
  wall height. The wall depth in pixels is capped at **half the line's
  narrowest interior ink-free column gap**, measured from the ink mask;
  leading and trailing page margins are not gaps. Why: a wall moves the
  silhouette by about its depth, so a wall deeper than half a gap meets the
  neighbouring glyph's wall and fuses the pair into one connected blob. Dense
  scripts (Khmer stacks and diacritics) leave only 1-2 px between marks, where
  the configured depth bridges them: measured at `h=64`/seed 21,
  `zoom`/`depth 0.22` kept `0.88 / 0.08 / 0.40 / 0.75` of the clean connected
  components on four Khmer corpus lines, and the fix raises that to
  `1.00 / 0.31 / 0.80 / 1.00` (`damp`: `1.00 / 0.46 / 0.80 / 1.50` to
  `1.00 / 0.69 / 0.80 / 1.00`; the `1.50` is extra shadow-split blobs, not
  glyphs). The shipped `configs/extrusion-3d.yml` now renders at 128 px,
  where the same four lines keep `1.41 / 0.69 / 1.00 / 3.25` (values above 1
  are cast shadow counted as extra components; the worst line goes `0.31` ->
  `0.69`). The line's label never changes either way -- the label-integrity
  invariant is untouched -- so this is a legibility bound, not a label one.
  If no interior gap is measurable (one touching blob), the configured depth
  is used unchanged. The clamp draws no RNG, so the seeded pose sequence is
  identical with and without it; `damp`/`zoom` fitting, the guards and the
  RNG draw order are unchanged. Appearance gives way, not the sample.
- **Margin** is 2% of the *short* side, minimum 3 px and capped at 24 px (it does not grow with the line), and nothing is clipped at the border: the plate sits entirely inside the canvas. On a 48 px canvas the two 3 px borders are inside the fitted height, which is why even a frontal pose tops out near 0.88x clean glyph height
- Grayscale input returns grayscale; RGB stays RGB. `face-color: ink` needs the rendered pixels and is the only path that keeps per-pixel ink colours
- No-op guards return the input unchanged, and only these: an unsupported channel count, a side shorter than 6 px, no ink, a mostly-ink page (>90%), ink shorter than 6 px, a line at least 4096 times wider than tall, a projection that would clip the near plane, or a quad that loses convex orientation. Realistic wide lines are posed rather than passed through; only the 4096:1 bound skips one. In `damp` mode, if eight halvings still miss the span/glyph budget (not reachable for realistic crops), the input is returned unchanged rather than downscaled; in `zoom` mode the full pose either projects inside the near plane or is returned untouched. The only size guard left is a memory bound (`out_w * out_h > 16 * h * w`), which realistic lines never reach in either mode
- Disabled by default (`prob` 0.0, intensity range 0.3–0.9). Python only -- not in the Rust dispatch set

---

## Combining augmentations via config

The pipeline invariant does not change: **each image receives exactly one
augmentation**. "Combining" means mixing varieties across a dataset, entirely
through config:

- every method with `prob > 0` gets a weighted share `P(method_i) = prob_i / Σ prob_j`
- `clean-prob` takes its absolute slice first, so a run can include untouched renders
- a method's own knobs (e.g. extrusion's `depth`/`yaw`/`pitch`/`shadow`/`face-color`/`pose-fit`) fan out within its share

One flat YAML file can therefore define a mixture of extruded, blurred,
JPEG-degraded and clean samples with no code:

```yaml
extrusion-prob: 0.55     # raised lettering on a tilted page
extrusion-depth: 0.12    # upper bound; walls are capped at half the min glyph gap
extrusion-yaw: 30
extrusion-pitch: 20
extrusion-shadow: 0.6
extrusion-face-color: auto
extrusion-pose-fit: zoom   # full sampled tilt; glyphs shrink instead
blur-prob: 0.2           # motion/median/Gaussian blur
jpeg-compression-prob: 0.15
clean-prob: 0.1
```

With those weights -- and the other methods muted, which is what
[configs/extrusion-3d.yml](../configs/extrusion-3d.yml) does (including
`albu-noise` and `hsv`) -- 61.1% of augmented draws are extruded, 22.2%
blurred and 16.7% JPEG-compressed (0.55/0.90, 0.20/0.90, 0.15/0.90), and 10%
of all draws are clean. Mixing the same recipe into the shipped
`configs/generate.yml` defaults, which enable other methods too, leaves
extrusion at about 27% of augmented draws.

The same mechanism keeps a method's own variety configurable without touching
code once the knob exists: a method's config class may carry extra fields
beyond `prob`/`min`/`max`, and the renderer forwards them to the augmentation
function as keyword arguments (`ExtrusionConfig` -> `apply_extrusion(depth=...,
yaw=...)`), so every value of every existing knob is settable from CLI flags and
YAML keys. Adding a *new* knob is still a code change -- the field, its
validation, its `--<method>-<knob>` argument and its YAML key all have to be
declared. Methods whose config is the plain `prob`/`min`/`max` triple receive no
keyword arguments and behave exactly as before.

---

## Verify Command

To see every method at min and max intensity on a clean canvas:

```bash
ocr-foundry verify --fonts fonts --output verify_output
```

This produces one PNG per method showing the clean canvas with the method applied at intensity 0.0 (left half) and 1.0 (right half).
