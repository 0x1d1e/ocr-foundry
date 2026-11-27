# Augmentation

`ocr-foundry` provides 28 augmentation methods in a unified registry. Each generated image
receives at most one augmentation, applied to a clean rendered canvas. Effects are never
stacked. Legacy defaults select one method; opt-in clean sampling and height gating can emit clean images.

21 of the 28 methods run through the native Rust extension when it is available (falling back to
pure Python/OpenCV otherwise). The seven that are not accelerated are `distortion`, `albu_noise`,
`gradient_illumination`, `extreme_resize`, `low_contrast_caption`, `luminous_halo`, and `extrusion`
(see **[Rust Acceleration](Rust-Acceleration)**).

## How it works

```text
clean canvas ──▶ pick 1 method (weighted by prob) ──▶ sample intensity ∈ [min, max] ──▶ apply ──▶ output
```

### Selection

From all methods with `prob > 0`, one is chosen with probability proportional to its `prob` weight:

```text
P(method_i) = prob_i / Σ prob_j        (over all enabled methods j)
```

A method with `blur-prob: 0.4` is selected twice as often as one with `sauvola-prob: 0.2`. Setting
its `-prob` to `0.0` disables a method entirely. Keys are written `<method>-prob`,
`<method>-min`, `<method>-max`. See **[Configuration](Configuration)**.

### Clean samples and degradation guards

`--clean-prob F` (YAML `clean-prob`, default `0`) is an absolute clean-image
probability before weighted method selection in one-image text generation.

`--min-text-height-for-augmentation PX` (YAML spelling identical, default `0`)
and `--min-glyph-height-for-augmentation PX` (YAML `min_glyph_height_for_augmentation`,
default `0`) opt into destructive-method size gates. Zero disables them.

During rendering, a binary `glyph_mask` is generated alongside the text canvas and resized
synchronously with the line. The glyph height guard inspects the active pixel height of
this mask, measuring the line's glyph-ink extent rather than the whole-line bounding box.
This prevents text decorations (underlines, halos, highlight boxes) from artificially inflating
measured ink and bypassing the size guard. It does not measure the height of each individual
glyph or component. For plain renders without decorations or masks, line-ink height is
measured as the row span of pixels darker than 128 on white.
Guarded methods are `geo_warp`, `vertical_crop`, `blur`, `distortion`, `rotation`,
`lowdpi`, `extreme_resize`, `low_contrast_caption`, `perspective`, `elastic`,
`random_crop`, `online_blur`, `pixelation`, `morphological`, `anisotropic_dilation`,
`luminous_halo`, and `extrusion`. Filtering occurs before method/intensity sampling and before
application, including Rust. Color methods remain eligible. Unlisted noise,
compression and Sauvola operations are not gated.

For pre-existing images (image-dir mode), `ImageRenderer.augment_image(img, enabled_methods, mask=...)`
accepts an optional binary mask. If provided, glyph height is computed directly from the mask;
otherwise glyph height is treated as unknown and blocks guarded methods conservatively.
If no enabled method remains eligible, the guard emits the clean image.

The threshold does not certify readability, protect every small glyph inside a
tall line, or constrain intermediate downsample size. Foreground-cutting crops
can still invalidate labels above the threshold; the separate
[realistic multilingual recipe](https://github.com/0x1d1e/ocr-foundry/blob/main/configs/multilingual-realistic.yml)
disables them. `--record-metadata` records method, intensity, decision reason,
line-ink height and language for one-image text generation. Full semantics and
limits are in the [reference](https://github.com/0x1d1e/ocr-foundry/blob/main/docs/AUGMENTATION.md#minimum-text-height-guard).

### Intensity

Once a method is chosen, its intensity is sampled uniformly from its configured `[min, max]`
range. Both ends are in `[0, 1]` for every method except `extreme_resize`, whose `min`/`max` are
absolute pixel heights. The method maps the normalized value to physical units:

| Method | intensity → physical |
|--------|---------------------|
| `blur` | kernel size [3, 15] |
| `rotation` | degrees [0.5, 8.0] |
| `salt_pepper` | pixel density [0.001, 0.04] |
| `jpeg_compression` | quality [95, 25] (inverted: higher intensity = lower quality) |
| `sauvola` | k value [0.05, 0.50] |
| `geo_warp` | corner displacement [0.5, 12] px |
| `lowdpi` | downsample ratio [0.15, 0.80] |
| `luminous_halo` | blur sigma `0.5 + intensity × 0.10 × min(h, w)` (capped), halo opacity [0.25, 0.80] |
| `extrusion` | pose strength `0.5 + 0.5 × intensity` of the configured yaw/pitch maxima |
Individual methods' mappings are listed below.

### Script intensity scaling

`--script-intensity-scale SCRIPT=FACTOR,...` (YAML `script_intensity_scales: {SCRIPT: FACTOR, ...}`)
scales the sampled augmentation intensity deterministically by a per-script multiplier.
The script of the rendered line is detected automatically matching ISO 15924 script codes
(e.g. `Khmr=0.7,Latn=0.9`). This combines multiplicatively with `--font-intensity-scale`.
Normalized methods clamp to `[0,1]`; `extreme_resize` retains pixel units with a minimum
height of one pixel.
---

## Scanner / camera degradations

### `sauvola` — Sauvola local threshold degradation

Simulates degraded binarization artifacts common in scanned documents.

- **Intensity → k parameter** [0.05, 0.50]
- Adaptive window (25 px, capped by image size)
- Blends the binary result with the original via a weighted alpha

### `geo_warp` — Geometric perspective warp

4-point perspective distortion simulating camera angle or page curl.

- **Intensity → corner displacement** [0.5, 12] px
- Background colour estimated from the image border; the border is filled with it

### `vertical_crop` — Vertical crop

Crops and pads the top or bottom edge, simulating misaligned scanning.

- **Intensity → crop amount** [1, 8] px
- Crops from the foreground region edge; pads with the estimated background colour

### `blur` — Blur (motion / median / gaussian)

Uses an Albumentations `OneOf` pipeline (falls back to OpenCV `GaussianBlur`).

- **Intensity → kernel size** [3, 15] (odd)
- Random choice of MotionBlur, MedianBlur or GaussianBlur
- Pure OpenCV fallback when Albumentations is unavailable

### `distortion` — Distortion (optical / grid / elastic)

Uses an Albumentations `OneOf` pipeline (no-op fallback without Albumentations).

- **Intensity → `distort_limit`** [0.05, 0.30]
- Random choice of OpticalDistortion, GridDistortion or ElasticTransform
- Grid uses 5 steps; elastic uses sigma 20

### `albu_noise` — Noise (gaussian / multiplicative)

Uses an Albumentations `OneOf` pipeline (OpenCV fallback available).

- **Intensity → standard deviation** [0.005, 0.20] normalized units
- Random choice of GaussNoise or MultiplicativeNoise
- Fallback: additive Gaussian noise, σ [3, 25]

### `jpeg_compression` — JPEG compression artifacts

Encodes and decodes the image at configurable quality levels.

- **Intensity → JPEG quality** [95, 25] (inverted)
- `cv2.imencode` / `cv2.imdecode` round-trip
- Handles both grayscale and RGB

### `rotation` — Random rotation

Small-angle rotation with border fill.

- **Intensity → max degrees** [0.5, 8.0]
- Direction: random clockwise or counter-clockwise
- Border filled with the estimated background colour

### `salt_pepper` — Salt-and-pepper noise

Impulse noise: random white (salt) and black (pepper) pixels.

- **Intensity → pixel density** [0.001, 0.04]
- Equal distribution of salt and pepper
- Works on grayscale and RGB

### `background_texture` — Background texture overlay

Procedural paper-like texture with three modes:

1. **Fine grain**: per-pixel Gaussian noise
2. **Coarse blotches**: low-resolution noise upscaled and blurred
3. **Streaks**: horizontal line artifacts (scanner streaks)

- **Intensity → blend alpha** [0.05, 0.30]
- Texture is suppressed over dark ink regions to preserve legibility

### `lowdpi` — Low-DPI simulation

Downscale-then-upscale using NEAREST to downsample and LANCZOS4 to upsample.

- **Intensity → downsample ratio** [0.15, 0.80] (inverted: higher = smaller = lower DPI)
- Minimum output dimension: 2 px

### `oversample` — Oversample rendering

Post-hoc sharpening filter (the *rendering-mode* oversample is handled in the renderer, not here).

- **Intensity → sharpen strength** [1.0, 1.5]
- Uses a 3×3 unsharp mask kernel

### `extreme_resize` — Extreme source-resolution simulation

Isotropically resizes the clean canvas to a sampled target height in pixels (width scales with it)
before the pipeline resizes it back to line height. That simulates a tiny/pixelated source (small
end of the range, e.g. `8`) or a huge scan later shrunk down (large end, e.g. `1920`).

- **Intensity is an absolute pixel height, not a `[0, 1]` fraction**. It's the only method where
  this is true. Default range `min=8`, `max=1920`; disabled by default (`prob: 0.0`).
- Downscale uses `INTER_AREA`, upscale uses `INTER_LINEAR`
- CLI: `--extreme-resize-prob` / `-min` / `-max`

### `low_contrast_caption` — Low-contrast small caption text

Simulates faded, small-point captions/footnotes common in scanned documents: dynamic range
compresses toward mid-gray and fine stroke detail softens as if the text were rendered at a small
point size.

- **Intensity → contrast compression** [0.15, 0.65]
- **Intensity → downscale ratio** [0.85, 0.45] (inverted)
- Compression blends pixel values toward `0.6 × background + 0.4 × neutral gray`
- Detail loss via `INTER_AREA` downscale followed by `INTER_LINEAR` upscale

---

## Training-time augmentations

These simulate augmentations typically applied *during* OCR training. They are disabled by default
(`prob: 0.0`) but can be enabled to make generated data more closely match training-time
conditions.

### `perspective` — Online perspective warp

Mild perspective distortion via `cv2.getPerspectiveTransform`.

- **Intensity → max displacement fraction** [0.02, 0.12] of image size
- Border filled with gray (128)

### `elastic` — Online elastic distortion

Displacement-field-based elastic deformation.

- **Intensity → displacement sigma** [0.02×size, 0.12×size]
- Coarse grid scaled to full resolution

### `random_crop` — Online random height crop

Crop top or bottom and resize back to the original dimensions.

- **Intensity → crop fraction** [0.01, 0.08] of height

### `online_blur` — Online blur

Gaussian or motion blur.

- **Intensity → kernel size** [3, 7] (odd)
- 50% chance of MotionBlur when Albumentations is available

### `online_noise` — Online Gaussian noise

Additive Gaussian noise.

- **Intensity → noise sigma** [3, 30]

### `hsv` — HSV color jitter

Saturation and value adjustments (grayscale images pass through unchanged).

- **Intensity → jitter factor** [0.60, 0.95]
- Independent random multiplier for the S and V channels

### `reverse` — Color reversal

Inverts pixel values (dark ↔ light). Common for handling negative / white-on-black text.

- **Intensity ignored**: binary on/off effect
- `255 - pixel` for every pixel

### `brightness_contrast` — Brightness/contrast jitter

Alpha (contrast) and beta (brightness) adjustments via `cv2.convertScaleAbs`.

- **Intensity → contrast spread** [0.02, 0.25], brightness [0, ±30]

### `pixelation` — Pixelation

Downscale then upscale to produce blocky artifacts.

- **Intensity → scale fraction** [0.2, 0.9] (inverted: higher = more pixelated)
- Random interpolation: NEAREST or LINEAR

### `gradient_illumination` — Gradient illumination

Linear gradient overlay simulating uneven lighting.

- **Intensity → gradient strength** [0.1, 0.6]
- Random direction: horizontal or vertical, either way round

### `morphological` — Morphological operations

Erosion or dilation with a small kernel.

- **Intensity 0.0–0.5 → kernel size 2; 0.5–1.0 → kernel size 3**
- Khmer-aware mode: 70% erode, 30% horizontal dilate
- English mode: 50/50 erode/dilate with a square kernel

### `anisotropic_dilation` — Anisotropic dilation

Directional dilation simulating dot-matrix printer spread.

- **Intensity 0.0–0.5 → kernel size 2; 0.5–1.0 → kernel size 3 or 4**
- Random direction: horizontal or vertical kernel

### `luminous_halo` — Luminous halo

Post-render image effect: a soft outer bloom. On RGB, the glyph core is also filled near-white. Not the render-time `glow`, `neon`, `outline`, or `hollow` strokes (those are hard edges or a same-color halo, and they have no min/max).

- **Intensity → blur sigma** `0.5 + intensity × 0.10 × min(height, width)`, capped at 40% of the gap from the ink box to the image border. The bloom fades out instead of clipping into a hard rim. Canvas size does not change.
- **Halo opacity** `0.25 + 0.55 × intensity`
- Hue comes from `random` (the same seed as the rest of generation): mostly green, otherwise cyan or magenta
- Ink is pixels that deviate from the border background. Counters stay holes. On RGB, the ink mask is painted near-white only when background luminance is at least 128. Darker pages keep the original fill so the line is not inverted. Grayscale keeps the dark core
- Colored bloom needs `color-mode: 3`. Grayscale gets a light fringe outside the core, not a white fill. The method is not in `_RGB_PREFERRED_METHODS`, because that path converts the result back to gray and would drop the hue
- Disabled by default (`prob` 0.0, intensity range 0.1–0.75). Python only

### `extrusion` — Raised (extruded) lettering

Post-render 3D effect: "raised lettering on a card tilted in space". The clean page is
projected through a pinhole camera after a sampled yaw/pitch/roll pose, the ink silhouette
is extruded toward the camera in height slices, and a cast shadow is dropped on the page.
Geometry only: glyph count, order and shapes are preserved — the projective warp, walls and
shading are the only changes, so the line stays a valid OCR label. Not the render-time
`shadow`/`echo` effects (those are stylised text fills with no perspective).

- **Knobs** (CLI `--extrusion-<knob>`, YAML `extrusion-<knob>`):
  - `depth` `(0, 0.5]`, default `0.12` — extrusion depth as a fraction of ink height, an
    *upper bound* (see the legibility clamp below)
  - `yaw` `[0, 60)`, default `26` — maximum absolute yaw in degrees
  - `pitch` `[0, 60)`, default `18` — maximum absolute pitch in degrees
  - `shadow` `[0, 1]`, default `0.55` — cast-shadow opacity
  - `face-color` `auto|ink`, default `auto` — `auto` samples one ink colour for the top face,
    `ink` keeps the rendered per-pixel ink
  - `pose-fit` `damp|zoom`, default `damp` — which side of the canvas-height tradeoff pays:
    `damp` fades the tilt to keep glyph size, `zoom` keeps the sampled tilt and lets glyphs
    shrink (numbers below)
- **Intensity → pose strength** `0.5 + 0.5 × intensity` of the configured yaw/pitch maxima.
  The sign of yaw and pitch is drawn independently per image (plus a small roll), so the page
  can fall away in any direction. Same seed, same pose
- Composited far to near: paper (ink footprint erased), cast shadow at height 0, ~10 wall
  slices tinted from dark at the page to lighter toward the face, then the top face. Each
  slice has its own projected quad, so the walls converge with the plane
- **Canvas and glyph scale.** The plate is fitted to the height *inside* its border
  (`h - 2 × margin`), so the returned canvas is the line's own height (occasionally one
  pixel taller from the `ceil`) in **both** `pose-fit` modes, and the pipeline's
  fit-to-line-height step is ~1:1 instead of adding a second shrink. Because the pipeline
  always resizes to canvas height, a tilted plate that rises across a very wide line cannot
  keep both its glyph size and its full tilt; `pose-fit` chooses which side pays.
  - `damp` (default): the sampled pose is halved until the glyph scale at the page centre
    clears 85% of the clean height (and the projected plate stays inside 1.10 × the line
    height). Glyph size wins, so the tilt fades as the aspect grows. Measured on the whole
    pipeline at `h=48`, intensity 0.9, `w=900`: median component height 0.90× clean and
    median |baseline slope| 0.0019; at intensity 0.5, `w=371`: 0.87× and 0.0001.
  - `zoom`: the sampled pose is used at full strength and only the plate's bounding box is
    fitted, so the canvas height and memory bound are the same as `damp` and the pose spends
    glyph size instead of tilt. Measured at the same inputs: glyph 0.40× and slope 0.0702 at
    `h=48`, intensity 0.9, `w=900` (36.9× the damp tilt); glyph 0.65× and slope 0.0368 at
    intensity 0.5, `w=371`. The two modes are a straight swap at one canvas height: `zoom`
    never grows the canvas, it only resamples the line smaller.
  - Medians across seeds agree with the single-seed numbers above: at `h=48`, intensity 0.9,
    `w=900`, `damp` is 0.87×/0.0012 and `zoom` 0.44×/0.0638 over seeds 0–9. Taller canvases
    spend a smaller share of their height on the border, so more tilt survives: a 128 px
    canvas keeps the configured pose (baseline slope > 0.02 at intensity 1.0 with `yaw=30`,
    `pitch=22`).
- **Legibility clamp on wall depth.** `depth` is an upper bound, not the exact wall
  height. The wall depth in pixels is capped at **half the line's narrowest interior
  ink-free column gap**, measured from the ink mask; leading and trailing page margins
  are not gaps. Why: a wall moves the silhouette by about its depth, so a wall deeper
  than half a gap meets the neighbouring glyph's wall and fuses the pair into one
  connected blob. Dense scripts (Khmer stacks and diacritics) leave only 1–2 px between
  marks, where the configured depth bridges them: on four Khmer corpus lines at `h=64`,
  seed 21, `zoom`/`depth 0.22` kept `0.88 / 0.08 / 0.40 / 0.75` of the clean connected
  components, and the fix raises that to `1.00 / 0.31 / 0.80 / 1.00` (`damp`:
  `1.00 / 0.46 / 0.80 / 1.50` to `1.00 / 0.69 / 0.80 / 1.00`; the `1.50` is extra
  shadow-split blobs, not glyphs). The label never changes either way, so this is a
  legibility bound, not a label one. If no interior gap is measurable (one touching
  blob), the configured depth is used unchanged. The clamp draws no RNG, so the seeded
  pose sequence is identical with and without it; `damp`/`zoom` fitting, the guards and
  the RNG draw order are unchanged. Appearance gives way, not the sample.
- **Margin** is 2% of the *short* side, minimum 3 px and capped at 24 px (it does not grow
  with the line), and nothing is clipped at the border: the plate sits entirely inside the
  canvas. On a 48 px canvas the two 3 px borders are inside the fitted height, which is why
  even a frontal pose tops out near 0.88× clean glyph height
- Grayscale input returns grayscale; RGB stays RGB. `face-color: ink` needs the rendered
  pixels and is the only path that keeps per-pixel ink colours
- No-op guards return the input unchanged, and only these: an unsupported channel count, a
  side shorter than 6 px, no ink, a mostly-ink page (>90%), ink shorter than 6 px, a line at
  least 4096 times wider than tall, a projection that would clip the near plane, or a quad
  that loses convex orientation. Realistic wide lines are posed rather than passed through;
  only the 4096:1 bound skips one. In `damp` mode, if eight halvings still miss the
  span/glyph budget (not reachable for realistic crops), the input is returned unchanged
  rather than downscaled; in `zoom` mode the full pose either projects inside the near plane
  or is returned untouched. The only size guard left is a memory bound
  (`out_w × out_h > 16 × h × w`), which realistic lines never reach in either mode
- Disabled by default (`prob` 0.0, intensity range 0.3–0.9). Python only — not in the Rust
  dispatch set

---

## Verifying augmentations

Render every method at fixed MIN and MAX intensity on clean canvases:

```bash
ocr-foundry verify --fonts fonts --output verify_output
```

This produces one PNG per method showing the clean canvas with the method applied at the MIN
intensity (left) and the MAX intensity (right). Restrict to specific methods with `--method`:

```bash
ocr-foundry verify --fonts fonts --method blur rotation salt_pepper

# extreme_resize: --min/--max are pixel heights here, not [0, 1]
ocr-foundry verify --fonts fonts --method extreme_resize --min 16 --max 800
```

See **[CLI Reference](CLI-Reference#ocr-foundry-verify)** for all `verify` options.

## Configuring augmentations

Via CLI, each method has three flags:

```bash
ocr-foundry generate --blur-prob 0.5 --blur-min 0.1 --blur-max 0.9
```

Via YAML (flat keys; nested mappings are skipped):

```yaml
blur-prob: 0.5
blur-min: 0.1
blur-max: 0.9
```

See **[Configuration](Configuration)** for the full key list and precedence rules.
