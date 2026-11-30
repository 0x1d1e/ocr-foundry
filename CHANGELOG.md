# Changelog

All notable changes to this project will be documented in this file.

The format is based on [Keep a Changelog](https://keepachangelog.com/en/1.0.0/),
and this project adheres to [Semantic Versioning](https://semver.org/spec/v2.0.0.html).

## [Unreleased]

## [0.2.2]

### Added
- `ocr-foundry web` CLI subcommand (`--host`, `--port`,
  `--workspace`, `--doc-synth-dir`, `--open`) backed by a zero-dependency Python
  stdlib HTTP server (`src/ocr_foundry/web/`).
- Unified **OCR Foundry Studio** Web UI (`web/`, built into
  `src/ocr_foundry/web/static/` for release wheels) combining:
  - **Line & Verify Lab**: live line rendering with normalization, decorations,
    effects, augmentations, `diagnostics` script profile / CTC bounds, isolated
    46-method `verify` comparisons, and batch `generate` jobs.
  - **Layout Composer**: interactive `LayoutConfig` preview and batch `layout` jobs.
  - **LMDB / Combine / Eval / Benchmark Suite**: LMDB viewer, n-way dataset
    merger, offline CER/accuracy/WER evaluator, and frozen benchmark comparison.
  - **66-Template Document Synthesis** (`doc_synth_worker.ts` bridge when
    Node.js + Playwright Chromium are available): 66 HTML/CSS templates, 20
    bundled `@fontsource/*` fonts, DOM `Range.getClientRects()` extraction, Khmer
    shaping self-test, and export to OCR Foundry line crops + `labels.txt`.
  - **3D Capture Lab** (Three.js WebGL paper deformation and projected polygon
    overlays) and **Spectrify Physics Lab** (31-band 400–700 nm spectral
    rendering and Khmer OCR stress presets), both running client-side.
- CI `web` job (`.github/workflows/ci.yml`) running `npm --prefix web ci`,
  `lint`, `test`, and `build`; release workflow (`.github/workflows/publish.yml`)
  building the Web UI bundle before `uv build`; and [docs/WEB_UI.md](docs/WEB_UI.md)
  / [wiki/Web-UI.md](wiki/Web-UI.md).

### Changed
- Bumped package version to `0.2.2` in `pyproject.toml` and `src/ocr_foundry/__init__.py`.
- Updated `pyproject.toml` (`[tool.hatch.build]` artifacts) to bundle
  `src/ocr_foundry/web/static/**` in release archives when built while keeping
  pure-Python builds working when absent.
- Updated `legacy-khmer` to use SIL's Khmer syllable rules after the existing
  cleanup. Coeng da and coeng ta stay distinct by default. Select Middle Khmer
  with `--norm-khmer-language xhm`, or enable Modern Khmer folding with
  `--norm-fold-coeng-da`. Updated rules can change generated labels.
- Renamed the Python package from `khocr_gen` to `ocr_foundry`, the runtime
  environment prefix from `KHOCR_GEN_*` to `OCR_FOUNDRY_*` (including
  `OCR_FOUNDRY_MP_START_METHOD`), and the optional Rust distribution and crate
  from `khocr-gen-core` to `ocr-foundry-core`. The Rust extra remains source-only.
  See [migration instructions](docs/BRANDING.md#migrating-from-021).
- Updated `.gitignore` to exclude `/web/node_modules/`, `/web/dist/`,
  `/web/sample_output/`, `/src/ocr_foundry/web/static/`, and `/output/`.

### Fixed
- Document Synthesis line crop export rejects invalid annotation page IDs
  before creating or replacing output and confines crop writes to each split's
  images directory.
- Document Synthesis returns HTTP 503 if the worker exits or times out before
  readiness.

### Removed
- The `khocr-gen` console alias. Use `ocr-foundry` in scripts and CI jobs.

## [0.2.1] - 2026-11-17

### Added
- `extrusion` augmentation (28 methods total): raised 3D lettering on a page tilted
  by a sampled yaw/pitch pose. Geometry-only pinhole projection with ~10 extruded
  ink slices and a cast shadow, configured through `--extrusion-prob/-min/-max` plus
  `--extrusion-depth/-yaw/-pitch/-shadow/-face-color` (flat YAML keys of the same
  names). The plate is fitted to the canvas height inside its 2% border, so the
  pipeline's fit-to-height step is ~1:1, and the pose is damped until the page-centre
  glyph scale clears 85% of the clean height (post-pipeline median glyph height
  0.87-0.90x clean, measured at 48 px height, intensities 0.5/0.8/0.9 and widths
  371/900), while the tilt fades as the aspect grows (measured median |baseline slope|
  0.0016 at 371 px vs 0.0004 at 3632 px); lines at 4096:1 or wider are left untouched. Method config classes
  may now carry knobs beyond `prob`/`min`/`max`; the renderer forwards them to the
  augmentation function as keyword arguments, so every value of an existing knob is
  settable from CLI flags and YAML keys (adding a new knob still needs code). Adds
  `configs/extrusion-3d.yml` as a combined recipe (extrusion 61.1%, blur 22.2%,
  JPEG 16.7% of augmented draws; 10% clean). Python only; included in the
  text-height guard set.
- `extrusion-pose-fit` knob (`--extrusion-pose-fit {damp,zoom}`, YAML
  `extrusion-pose-fit`): `damp` (default) keeps the existing behaviour exactly --
  the tilt fades so post-pipeline glyph height stays 0.87-0.90x clean;
  `zoom` keeps the sampled pose at full strength and spends glyph size on it
  instead, while the canvas height and margin stay unchanged. Measured post-pipeline
  at `h=48`, `w=900`, intensity `0.9`: `damp` glyph `0.90x`/|baseline slope|
  `0.0019`, `zoom` glyph `0.40x`/slope `0.0702`; at `w=371`, intensity `0.5`:
  `damp` `0.87x`/`0.0001`, `zoom` `0.65x`/`0.0368`. `configs/extrusion-3d.yml`
  now selects `zoom`. Older configs and `from_dict` payloads without the key
  keep `damp`.
- Added [docs/LOCAL_CORPUS_AUDIT.md](docs/LOCAL_CORPUS_AUDIT.md) and updated [TODO.md](TODO.md), [docs/EVALUATION.md](docs/EVALUATION.md), and [docs/README.md](docs/README.md) with the inventory, provenance audit, and final scored status of external local corpora and evaluation artifacts under `/nixcord/data/ocr/` (outside git; no datasets added and no authentic heldout benchmark release claimed). The audit records completed, lock-verified local Tesseract runs (`holdout-line-v2` CER 0.452674, `wild-scene-v1` fixed-language CER 0.612680, `sala-gold-v1` page CER 0.236897, `sala-multifont-v1` CER 0.283631) as agreement against non-human-verified references with informal CPU timings, plus the documentation-only layout inventory and hash-verified table package.
- Standard-library-only `ocr_foundry.layout_eval` module (`iou`, `match_regions`, `reading_order_metrics`, `table_structure_teds`), [docs/LAYOUT_EVAL_SPEC.md](docs/LAYOUT_EVAL_SPEC.md) (`layout-eval/1.0`), and [docs/CPU_PROFILING_SPEC.md](docs/CPU_PROFILING_SPEC.md) (`cpu-profile/1.0`) for offline greedy IoU region correspondence, reading-order scoring, flat token TEDS-Struct table similarity, and external CPU profiling requirements; no authentic layout scores or CPU measurements are included.
- Standard-library-only `ocr_foundry.diagnostics` module (`ScriptProfile`, `extract_script_profile`, `calculate_ctc_min_bounds`, `evaluate_ctc_feasibility`, `diagnose_pair`, `stratify_by_features`) and [docs/DIAGNOSTICS_SPEC.md](docs/DIAGNOSTICS_SPEC.md) policy `khmer-script-diagnostics/1.0` (font taxonomy schema, operational D0-D3 degradation tiers, script complexity axes, CTC feasibility screen, and stratification).
  - Tooling and written policy only: no authentic font usage survey, measured degradation threshold calibration, or heldout OCR results are included.
- Additive optional cluster bootstrap uncertainty in `ocr-foundry benchmark compare` (`ocr_foundry.benchmark.compare` and CLI):
  - Flags: `--bootstrap-replicates N` (default `0`/off, $\ge 2$ when enabled), `--bootstrap-seed` (non-boolean int, default `0`), `--bootstrap-cluster {source_group,document}` (default `source_group`), and `--bootstrap-confidence` (default `0.95`).
  - Resamples independent clusters with replacement (source group by default; document only when requested), keeping all lines within a cluster intact.
  - Recomputes overall corpus CER ($\sum \text{character\_edits} / \sum \text{reference\_characters}$) and exact-line accuracy ($\text{exact\_lines} / \text{total\_samples}$) across identical paired cluster draws for candidate and baseline runs.
  - Computes empirical percentile confidence intervals (Type 7 linear interpolation) for raw (and normalized when NFC is selected) metrics and candidate-minus-baseline deltas.
  - Excludes draws with zero reference characters with a counted warning rather than fabricating zero CER; reports null intervals with explicit `insufficient_independent_clusters` limitation when fewer than 2 eligible clusters exist while retaining point estimates.
  - Fully backward compatible: bootstrap is disabled by default, leaving existing compare JSON output and tests unchanged.

### Changed
- `extrusion` wall depth is now a *legibility-bounded* knob: `--extrusion-depth`
  (YAML `extrusion-depth`) remains the upper bound, but the effective wall height in
  pixels is capped at half the line's narrowest interior ink-free column gap, measured
  from the ink mask. Deeper walls met the neighbouring glyph's walls and fused dense
  Khmer lines into single blobs while the label still matched; the cap preserves
  connected components, does not draw from the RNG (seeded pose sequences are
  unchanged), and leaves `damp`/`zoom` fitting, the guards and the label-integrity
  invariant untouched. Measured on four Khmer corpus lines at `h=64`, seed 21,
  component retention vs the clean render: `zoom` depth `0.22`
  `0.88 / 0.08 / 0.40 / 0.75` -> `1.00 / 0.31 / 0.80 / 1.00`; `damp` depth `0.22`
  `1.00 / 0.46 / 0.80 / 1.50` -> `1.00 / 0.69 / 0.80 / 1.00` (the `1.50` is extra
  shadow-split blobs, not glyphs). Depth `0.12` was already closer to the cap:
  `zoom` is unchanged at `1.00 / 0.31 / 0.80 / 1.00`, `damp` improves from
  `1.00 / 0.54 / 0.80 / 1.00` to `1.00 / 0.69 / 0.80 / 1.00`.
  `configs/extrusion-3d.yml` now uses `extrusion-depth: 0.12` because deeper walls
  merge adjacent glyphs on dense scripts.

### Fixed
- `vertical_crop` now works on RGB images when cropping either edge. It preserves
  the input shape and dtype and pads the opposite edge with the estimated
  background colour for each channel.

## [0.2.0] - 2026-11-11

This is the published release.

### Added
- Separately reported Model Version 6 continuation-training comparison (Conv-SE CTC, 1.03M parameters, 96px window height, 1-channel grayscale, downsample-stride 4, vocab size 284) on 757 fixed real document crops (`eval/synth_arms_20261105_wka37nvf/`): calibrated Arm C reported 50.02% CER (4.89% exact; 50.15% CER best validation), the lowest reported CER among these synthetic continuation arms, versus 52.21% baseline (`v6_stride4`), 52.12% plain continuation (Arm A), and 50.75% uncalibrated augmentation (Arm B). Reported diagnostics include Latin CER 90.79% baseline to 66.48% best validation / 70.29% epoch 5 (24.31 / 20.50 percentage points); deletion rates 18.09% Arm C versus 25.55% Arm B; inverted CER 53.31% versus 55.85% baseline and non-inverted CER 47.54% versus 49.46%; real-data fine-tuning reference CER 21.71%. Inputs, predictions and checkpoints are not tracked here, so these are reported cohort-specific results, not a reproducible release benchmark or a general quality ranking ([details](docs/MULTILINGUAL_ROADMAP.md#end-to-end-model-version-6-retraining--benchmark-comparison)).
- Rendering documentation describes Khmer subscript clusters (coeng), bidi reordering and cluster fallback font resolution. The previously cited temporary visual-review catalog is not a durable release artifact; independent visual approval remains unverified.
- Empirical calibration recipe in `configs/multilingual-realistic.yml`: `min-glyph-height-for-augmentation: 12` (motivated by reported 6-10px coeng subscripts), `script-intensity-scale: {Khmr: 0.75, Latn: 0.90}` (Khmer stacking versus single-tier Latin), `morphological-prob: 0.08` (toner spread), and `rotation-prob: 0.05` (scanner skew). These settings do not guarantee individual-component legibility or downstream OCR quality.
- Frozen `real_doc_v1` offline benchmark fixture in `benchmarks/real_doc_v1/`: 103 heldout reference lines across six documents (Khmer political scans, legal analysis, Seattle labor standards multilingual ordinance, English CFR regulations, and education vocabulary scans), SHA-256 lock (`benchmark.lock.json`) and Tesseract 5.5.4 prediction baseline. Tracked crop paths contain placeholder bytes, not runnable scan images; freeze/verify demonstrates the harness, not a rerun of real OCR.
- Singular aliases `script_intensity_scale` and `font_intensity_scale` supported in `GenerationConfig.from_dict` matching YAML config keys and CLI arguments.
- Cluster-aware font fallback (`--cluster-font-fallback` CLI flag, `cluster_font_fallback: true` in YAML): segments lines into grapheme clusters via `split_grapheme_clusters` (preserving combining marks and Khmer coeng sequences), resolves fallback fonts across the pool, and renders multi-run RAQM segments aligned to a common baseline.
- Ground-truth labels preserve normalized logical text without visual reordering; raw source text remains separate when normalization changes it.
- JSONL corpus manifest ingestion supports source identity, language/script, domain, source URI/license, retrieval time, content hash, normalization policy, restrictions and raw text.
- Run records persist observed ingestion/filter counts, including explicit external splits; unread records beyond a passing-line cap are not counted.
- Per-image provenance sidecar: `provenance.jsonl` propagates all manifest attributes per generated image when `record_metadata=True`.
- Additive `metadata.jsonl` fields: `font_sha256`, `runtime_version`, and `original_text` (recorded when NFC normalization modifies input text).
- Mask-aware degradation guard: binary `glyph_mask` generated during rendering and resized synchronously with the text canvas.
- Glyph-mask height guard: `--min-glyph-height-for-augmentation` measures the line's glyph-ink extent after resizing, excluding decorations. It does not measure the smallest individual glyph/component.
- External mask support in `ImageRenderer.augment_image(img, enabled_methods, mask=...)` for evaluating or augmenting external images.
- Script-aware intensity scaling: `--script-intensity-scale SCRIPT=FACTOR,...` (YAML `script_intensity_scales: {SCRIPT: FACTOR, ...}`) scales augmentation intensity deterministically based on detected ISO 15924 script codes.
- Per-font calibration: `--font-intensity-scale` accepts exact paths or unique filenames, combines with script factors, and uses the primary font for mixed/cluster lines. Pixel-height methods retain pixel units.
- Append-only root/split `run_manifest.jsonl` records canonical configuration SHA-256, effective settings, runtime versions, ingestion counts and font inventories. Font license nameID 13/14 values are embedded claims, with null for absent records.
- Benchmark strata expansion: added `"resolution"` to benchmark strata alongside language, script, and domain.
- Opt-in cross-split near-duplicate leakage detection: `benchmark verify --check-near-duplicates` checks character trigram Jaccard similarity (`--near-duplicate-threshold`, default `0.8`).
- Comparison report formatting: `ocr-foundry benchmark compare --format {text,json,markdown}` supports Markdown table output via `format_comparison_markdown`.
- Note on evaluation tooling: the benchmark suite is an offline comparison harness; real-document evaluation requires user-provided rights-reviewed datasets and external OCR model predictions.
- Page flips in layout pipeline: `--page-flip {none,horizontal,vertical,both}` transforms raster pixels and all polygon/baseline coordinates together.
- Page transform sampling ranges: `--page-scale-range MIN MAX` and `--page-rotation-range MIN MAX` sample scale and rotation deterministically per page from uniform ranges.
- Opt-in layout schema v5: RAQM glyph-positioned Unicode-whitespace word annotations with logical code point offsets; native top-to-bottom vertical writing; paginated tables with cell/line hierarchy and partial final rows. Word/table/cell polygons follow affine, perspective and mesh transforms, with conservative crop validation. Explicit layout YAML and `configs/layout.yml` cover the option surface. Shared libraqm with linked FreeType and RAQM-enabled Pillow are required for word/vertical modes.
- OCR Foundry display identity with the `ocr-foundry` executable, `ocr_foundry`
  import package, `ocr-foundry-core` Rust crate, and `OCR_FOUNDRY_*` environment
  namespace ([BRANDING.md](docs/BRANDING.md)). The version output format is
  `OCR Foundry <version> (ocr-foundry <version>)`.
- `benchmark freeze|verify|compare`: offline frozen-suite harness with a deterministic
  lock, exact-hash leakage checks and scoring through the `evaluate` metrics. It runs
  no OCR; run metadata is limited to 32 nesting levels
  ([EVALUATION.md](docs/EVALUATION.md#frozen-benchmark-suites)).
- `layout` page schema v4 with fixed CLI options `--page-perspective` (eight corner
  offsets), `--page-elastic-amplitude` (seeded bounded 5x5 piecewise-affine mesh),
  `--page-contrast` and `--page-noise` (pointwise, after the crop). Annotations move
  with the pixels, any effective option selects schema v4 (affine-only stays v3), and
  neutral values keep earlier bytes. Unsafe geometry fails with exit 2 and, like any
  later-page failure, rolls back the transactional export. Geometric and photometric
  effects are covered by rendering tests; these fixtures do not establish real-document
  or language-wide OCR quality ([PAGE_LAYOUT.md](docs/PAGE_LAYOUT.md)).

### Changed
- Decoupled `dev` from `rust` optional packaging extras in `pyproject.toml`: `dev` installs pure-Python development and testing tools without requiring a Rust toolchain; `rust` builds and installs native acceleration crate `ocr-foundry-core`.
- CI workflow on Ubuntu 24.04: Python 3.12, 3.13, and 3.14 x Rust acceleration (native vs. pure-Python fallback); linter (`ruff`), type checker (`ty`), formatter (`cargo fmt`), and Clippy steps fail on errors (no `continue-on-error`); CLI rendering smoke tests cover word boxes, tables, geometric transforms, vertical CJK, and mixed font fallback. Whether repository rulesets require these checks is a separate configuration check.
- Repository now lives at `https://github.com/0x1d1e/ocr-foundry`.
- The v0.2 build uses distribution name `ocr-foundry` (PyPI project `ocr-foundry`),
  installing the `ocr-foundry` executable, `ocr_foundry` Python package,
  optional `ocr-foundry-core` Rust crate, and `OCR_FOUNDRY_*` environment variables.
- `layout` exports are transactional: pages and annotations are staged in a hidden
  sibling directory and published with one rename, so a failed or zero-page run no
  longer leaves partial output. The destination must be absent or an empty directory
  ([PAGE_LAYOUT.md](docs/PAGE_LAYOUT.md)).

### Fixed
- Resolved all strict Rust Clippy warnings across `rust/src/utils.rs`, `rust/src/lib.rs`, and `rust/src/augmentation.rs` (slice iterators, integer parity checks, division fallbacks, closure cleanup, and 8x8 matrix elimination).
- Resolved all Python `ty` type checker diagnostics across `benchmark.py`, `rendering.py`, and `augmentation.py`.
- Generalized system font path resolution across Ubuntu Noble (`/usr/share/fonts/truetype/noto`, `/usr/share/fonts/opentype/noto`) and Arch (`/usr/share/fonts/noto`, `/usr/share/fonts/noto-cjk`) paths in multilingual, layout, and parallel test suites.
- Mixed-script font fallback passes generation and layout preflight while rejecting uncovered clusters and invalid controls. Whole-line bidi resolution preserves visual ordering across font boundaries.
- Decorated images and glyph masks come from one render and share resize/padding geometry without extra random draws.
- Script scaling preserves pixel-height units for `extreme_resize`; YAML mappings and glyph-height validation match the CLI contract.
- JSONL rereading preserves explicit normalization policy. Markdown benchmark reports retain fixture evidence disclaimers.
### Removed
- Removed unwired prototype `rust/src/rendering.rs`.
- Removed unused native font manager/face bindings and their `fontdue`/`ttf-parser` dependencies; live native span splitting remains in `utils.rs`.
- Removed the unused DPI rendering selector; `lowdpi` and `oversample` augmentations remain available.
- Removed unreferenced Rust acceleration bindings and helpers: `apply_hsv`, `clamp_u8`, `image_is_blank_rust`, and `write_image_rust`.

## [0.1.13] - 2026-10-27

### Added
- `luminous_halo` augmentation method: post-render near-white fill plus a soft colored
  bloom (mostly green; cyan or magenta sometimes). The hue needs `color-mode: 3`;
  grayscale keeps the dark core. Disabled by default (`prob: 0.0`); `configs/generate.yml`
  enables it at `prob: 0.3` (min `0.1`, max `0.75`). Python-only. 27 methods in the
  unified registry, 21 of them Rust-accelerated.
- Tagged pushes now publish `ocr-foundry` to PyPI automatically via a new GitHub Actions
  workflow (`.github/workflows/publish.yml`); the publish step is skipped gracefully
  when the `PYPI_TOKEN` secret isn't configured instead of failing the run.

## [0.1.12] - 2026-09-07

### Added
- `extreme_resize` augmentation method: isotropically resizes the clean canvas to a
  sampled target height in pixels (width scales with it) before the pipeline resizes
  it back to line height — simulating a tiny/pixelated source (small end of the
  range, e.g. `8`) or a huge scan later shrunk down (large end, e.g. `1920`). Unlike
  every other method, its `min`/`max` are absolute pixel heights rather than `[0, 1]`
  fractions (`ExtremeResizeConfig`); wired through `--extreme-resize-prob/-min/-max`
  (disabled by default, `prob: 0.0`) and `configs/generate.yml`. 26 methods in the
  unified registry now.
- `ocr-foundry verify --method extreme_resize` support: since its min/max are pixel
  heights, verify uses its own configured default range (8/1920) unless `--min`/
  `--max` are passed explicitly (then taken as literal pixel heights, not clamped to
  `[0, 1]`), and renormalizes its output back to line height before building the
  comparison grid — mirroring what the real generation pipeline does — so the MAX
  column shows the actual post-normalization artifact instead of a literal
  1920px-tall image.
- `ocr-foundry verify --method <name>` now also accepts each individual `text_deco_*`
  and `text_effect_*` probability name (e.g. `text_deco_bold`, `text_effect_glow`),
  re-rendering with just that one probability pinned to the fixed intensity (all
  others at 0) instead of applying a post-hoc augmentation function to a clean canvas.

## [0.1.11] - 2026-09-03

### Changed
- `ocr-foundry verify` now takes `--min` / `--max` (floats in `[0, 1]`, default `0.0`
  and `1.0`) to set the fixed intensity used for each comparison column, instead of
  the hard-coded endpoints. Each column applies exactly its intensity — never a
  value sampled at random from the range — and the RNG is reseeded per image before
  each method runs so pure-Python methods reproduce across runs (Rust-accelerated
  methods keep their own thread RNG). Column labels now show the intensity value.
- `configs/generate.yml` example config: trimmed the now-redundant "all optional"
  header comments and retuned several sample values (`height` 64→48, `mixed-font-prob`
  0.5→0.6, `max-line-height` 96→64, `min-font-scale` 0.4→0.65, `max-length` 120→25,
  `rare-char-percentile` 5→20, every `text-effect-*-prob` 0.05→0.1). Documentation
  defaults only — no code behavior change.

## [0.1.10] - 2026-08-13

### Added
- Canva-style per-line text effects (`TextEffectConfig`, `rendering.py`): huge/tiny
  sizing, transparency, drop shadow, glow, outline, hollow, echo, background
  highlight, neon, and glitch/pixel looks, sampled at render time alongside the
  existing text decorations. Effects are mutually exclusive with each other (each
  probability is rolled independently in a fixed order, first hit wins — mirroring a
  single-select effects panel) but combine freely with `--text-deco-*`. New
  `--text-effect-{background,echo,glitch,glow,hollow,huge,neon,outline,pixel,shadow,
  tiny,transparent}-prob` CLI flags (default 0, disabled), YAML-configurable, and
  recorded in the `decorations` metadata field alongside bold/italic/etc. Every effect
  is constrained to keep the underlying glyph shapes legible, since the rendered text
  is still the ground-truth OCR label.
- `ocr-foundry combine` now also merges vocabularies: `combine_datasets` (`combine.py`)
  accumulates every character written to each split's merged `labels.txt` (no extra
  read pass) and writes a merged `vocab.json` to the output directory, matching the
  `<unk>: 0`-reserved format `DatasetGenerator._build_vocab` produces for `generate`.
  New `--vocab FILE` (defaults to `OUTPUT/vocab.json`) and `--skip-vocab` flags on the
  `combine` CLI, both YAML-configurable via `configs/combine.yml`. Previously, combined
  datasets had no `vocab.json` at all even though every input dataset had one.

## [0.1.9] - 2026-08-13

### Fixed
- `FontManager.get_font_by_path_and_size` (`fonts.py`): dynamically-sized fonts (used by
  `font-size-mode: proportional`) were cached forever in `_font_lookup`, keyed by
  `(font_path, size)`. Since proportional sizing samples a near-continuous scale
  (`round(target_height * random.uniform(min_scale, max_scale))`), almost every render
  produced a fresh cache key, so each worker process pinned an ever-growing number of
  loaded FreeType faces in memory for the life of the run — measured at 12GB+ peak RSS
  across a 6-worker run generating just 6,000 images, still climbing when the run ended.
  Dynamically-sized fonts now go through a bounded LRU cache (`_dynamic_font_cache`,
  default 1,024 entries, configurable via the new `dynamic_font_cache_size` constructor
  arg) instead; fonts loaded at startup (used by `font-mode: all` via `get_font_by_ref`)
  are unaffected and still cached permanently. Verified per-worker memory now plateaus
  instead of growing with total images generated.

### Changed
- `FontManager.__init__` takes a new `verbose: bool = True` param gating the
  font-loading/summary `print()` calls; worker processes (`parallel._init_render_worker`)
  now construct it with `verbose=False` so parallel runs no longer print a duplicate
  font summary per worker.

## [0.1.8] - 2026-08-12

### Added
- `low_contrast_caption` augmentation method: simulates faded, small-point
  caption/footnote text by compressing dynamic range toward mid-gray and
  softening fine stroke detail via a downscale/upscale pass. Disabled by
  default (`prob: 0.0`); enable with `--low-contrast-caption-prob`. 25
  methods in the unified registry now (21/25 Rust-accelerated).

### Fixed
- `ty check` diagnostics from `ImageFont.getname()` returning `str | None`:
  `FontManager._detect_font_style` (`fonts.py`) and the bold-variant test
  in `test_text_decoration.py` now guard the style-name lookup against
  `None` before calling `.lower()`; `ImageRenderer._render_decorated`
  (`rendering.py`) narrows `path` alongside `variant` in the same `if` so
  the subsequent `_style_tags(path)` call type-checks.

## [0.1.7] - 2026-08-11

### Added
- Per-line text decorations: `--text-deco-color-prob` (random line color, RGB only),
  `--text-deco-underline-prob`, `--text-deco-subscript-prob` / `--text-deco-superscript-prob`
  (1-2 random ASCII chars lowered/raised), `--text-deco-italic-prob` / `--text-deco-bold-prob`
  (real italic/bold variant fonts; skipped when no variant exists). Decorations are
  rendering attributes sampled per image on the clean canvas (can combine, isolated
  from augmentations) and recorded in `metadata.jsonl` via the `decorations` key.

## [0.1.6] - 2026-08-04

### Added
- Rare-character oversampling for training splits: `--oversample-rare-chars` renders extra
  copies of corpus lines that contain infrequently-seen characters, so the model sees enough
  examples of them despite `--copies` otherwise applying uniform multiplicity to every line.
  `--rare-char-percentile` (default 5.0) sets what counts as rare — the least-frequent N% of
  distinct characters in the corpus, by character type not occurrence count.
  `--rare-char-multiplier` (default 3.0) sets the copies multiplier applied to a line
  containing at least one rare character. Only affects the train split; val/test stay at
  uniform `copies` so evaluation reflects natural corpus frequency. New `corpus.py` helpers
  `char_frequencies()` and `rare_chars_from_frequencies()`.

## [0.1.5] - 2026-07-27

### Fixed
- `GenerationConfig.from_args()` (`config.py`): CLI/YAML overrides for every multi-word
  augmentation method's `--<name>-prob`/`--<name>-min`/`--<name>-max` flags (`geo_warp`,
  `vertical_crop`, `albu_noise`, `jpeg_compression`, `salt_pepper`, `background_texture`,
  `random_crop`, `online_blur`, `online_noise`, `brightness_contrast`,
  `gradient_illumination`, `anisotropic_dilation`) were silently ignored. The lookup built its
  `getattr` key by re-dashing `attr_name` (e.g. `background-texture_min`), but argparse's
  `dest` for `--background-texture-min` is the underscored `background_texture_min` — a dash
  can never appear in a real attribute name, so the lookup always missed and fell back to the
  `AugMethodConfig` dataclass default regardless of what was configured in `generate.yml` or
  passed on the CLI. Single-word methods (`sauvola`, `blur`, `rotation`, etc.) were unaffected.
  Added a regression test (`test_from_args_parses_multi_word_aug_method`) covering a
  multi-word method name.

## [0.1.4] - 2026-07-27

### Fixed
- `ImageRenderer._render_mixed_font`: spans were vertically positioned by top-aligning each
  span's ink bounding box (`offset_y = -bbox[1]`) to a shared `y_base`, instead of aligning on
  a common baseline. Because Khmer glyphs (stacked diacritics, tall consonants) and Latin
  glyphs have very different ascent-to-ink-top ratios, this left non-Khmer spans floating well
  above the Khmer baseline in mixed-script lines (e.g. Khmer text with an embedded English
  word). Spans are now positioned using each font's `getmetrics()` ascent so every span shares
  the same true baseline, with the canvas still sized from each span's actual ink extent so
  nothing clips.

## [0.1.3] - 2026-07-24

### Fixed
- `apply_hsv` / `apply_brightness_contrast` (Rust acceleration, `rust/src/augmentation.rs`):
  at `intensity == 0.0` (the MIN-intensity case exercised by `ocr-foundry verify`), the sampled
  `rand::gen_range` bounds collapsed to a single point (e.g. `1.0..1.0` for `hsv`'s saturation/
  value multiplier, `0.0..0.0` for `brightness_contrast`'s beta offset). `rand` panics on an
  empty range, and since the crate builds with `panic = "abort"`, this crashed the whole
  process (SIGABRT) rather than raising a catchable Python exception — `ocr-foundry verify`
  aborted partway through generating comparison images. Both call sites now fall back to the
  degenerate point directly instead of sampling when the range is empty.
- `apply_gradient_illumination` (`augmentation.py`): the gradient array was shaped `(1, w)`/
  `(h, 1)` for grayscale broadcasting, but the method is RGB-preferred and always receives
  `(h, w, 3)` arrays from the renderer/`verify`, causing a `ValueError` on the multiply that
  `verify.py` silently swallowed and reported as "failed to apply augmentation; skipping."
  Added a trailing channel axis so the gradient broadcasts correctly against RGB input.
- `_wrap_grayscale_rust_fn`'s inner wrapper (`augmentation.py`) was annotated to always return
  `np.ndarray` but could return `None` (already handled correctly by callers); widened the
  return type to `np.ndarray | None` to fix a `ty check` diagnostic with no behavior change.

## [0.1.2] - 2026-07-24

### Added
- Variable line-height generation: `--line-height-mode {fixed,variable,bucketed}` samples a
  per-image canvas height from `--min-line-height`/`--max-line-height` (optionally aligned to
  `--line-height-step`, with a `uniform` or `triangular` distribution). `--font-size-mode
  proportional` and `--vertical-padding-mode random` let glyph scale and top/bottom padding
  scale with the sampled height instead of the previous fixed-pixel behavior. Height sampling
  is deterministic under a given RNG seed, every generated canvas is scaled (never cropped) to
  its target height so Khmer diacritics are never clipped, and `labels.txt` is unaffected —
  variable height is encoded purely in image dimensions. Optional `--record-metadata` writes a
  `metadata.jsonl` sidecar (image/text/width/height/font/font_size) per split, and each split's
  generation summary now reports the observed height range. Default behavior (`--line-height-mode
  fixed`) is unchanged. See [docs/CLI_REFERENCE.md](docs/CLI_REFERENCE.md#variable-line-height)
  and [docs/CONFIG.md](docs/CONFIG.md).
- GitHub Actions CI (`.github/workflows/ci.yml`):
  a `python` job (3.12/3.13 matrix) running `ruff check`, `ruff format --check`, `pytest --cov`,
  and a non-blocking `ty check`;
  a `rust` job building the `ocr-foundry-core` crate (`cargo build --release`),
  with non-blocking `cargo fmt --check`/`clippy` until the existing Rust source is brought in line separately.
- `ty` added to the `dev` extra as the project's type checker
  (config for it already existed in `pyproject.toml` but was unused).
- Warning/debug-level logging around augmentation failures
  (`rendering._apply_augmentation`, and the Albumentations fallback paths in `augmentation.py`)
  so a systematically failing augmentation is now observable in logs instead of silently degrading samples.
- Test coverage for previously untested modules: `data_generator` split orchestration,
  `generate.run()`, `combine_datasets` (mixed raw/LMDB merge, skipped-split handling),
  and expanded `lmdb_pack` round-trip/commit-boundary tests.

### Fixed
- `DatasetGenerator.generate_dataset`: when `--test-file` was combined with a nonzero
  `--test-percent`/`--split-ratios` test ratio, the disjoint ratio-based split *also* carved
  out a test set and both writers wrote into the same `test/` directory, silently mixing
  samples and overwriting the reported count. An explicit `--test-file` now always disables
  the ratio-based test split (mirrors existing `val_file` precedence).
- `ImageRenderer._sample_bg_and_text_colors`: the default-mode RGB text color was built via
  `(random.randint(0, 30),) * 3`, which `ty` flagged as untyped as an exact 3-tuple. Sampled
  once into a local and repeated explicitly instead, fixing the type error with no behavior
  change.

## [0.1.1] - 2026-07-23

### Added
- 3-way disjoint dataset splitting (`train`/`val`/`test`) with configurable ratios (`--test-percent`, `--split-ratios`, `--test-file`) and clear ratio resolution logic.
- Expanded procedural background textures in `apply_background_texture()` with 5 new modes (document creases/folds, watermarks/stains, antique parchment, lined/grid paper, scanner dust speckles).
- Background color palette modes (`--bg-color-mode {default, paper_tones, colored, dark_mode, gradient, random}`) supporting warm paper tones, soft pastels, dark mode (invert), and brightness gradients.
- Real-time `tqdm` progress bars for LMDB packing (`pack_lmdb`), dataset merging (`combine`),
  LMDB image extraction (`view --output-dir`), and corpus filtering during train/val split generation,
  replacing periodic/no-op print statements.
- `configs/combine.yml`: example config file for `ocr-foundry combine`, documented in [docs/CONFIG.md](docs/CONFIG.md).

### Fixed
- `ocr-foundry combine --config FILE` crashed with `unrecognized arguments: --config`
  because the `combine` subcommand never registered a `-c`/`--config` flag,
  even though it was documented and handled as config-capable by the CLI's YAML-loading logic.
- [docs/CLI_REFERENCE.md](docs/CLI_REFERENCE.md): corrected the `verify` options table
  (it documented a nonexistent `--text` flag and omitted `--corpus`, `--count`, `--repeats`,
  `--method`, `--show`), the `view` table (wrong default for `--lmdb`, missing `--count`/
  `--max-count`), the `combine` table (missing `--overwrite`/`--verbose`, wrong default
  output directory), and the `generate` LMDB table (missing `--lmdb-verbose`).

## [0.1.0] - Unreleased

### Added
- Initial release: synthetic OCR dataset generation for Khmer/English text
- `generate` command: render text corpus to training images with augmentations
- `combine` command: merge multiple datasets into one
- `verify` command: render augmentation comparison grids for QA
- `view` command: preview LMDB dataset contents
- Configurable augmentation pipeline with min/max/prob per method
- Multi-process parallel rendering
- LMDB output packing
- Khmer text normalization via khmernormalizer
- Rust acceleration extension (`ocr-foundry-core`, in `rust/`): native implementations of 21/24 augmentation methods,
  O(1) cmap-based font glyph checking (`FontFace`), and script-span splitting, with automatic pure-Python fallback when unavailable.
  Built and installed automatically by `uv sync` via a `[tool.uv.sources]` path dependency.
  See [docs/RUST_ACCELERATION.md](docs/RUST_ACCELERATION.md).

### Fixed
- `ImageRenderer._render_mixed_font` passed a `(text, script)` tuple to `draw.text()` instead of the span's text string,
  which would have crashed any mixed-font render (dead code path prior to this fix, since `mixed_font_prob` defaults to `0.0`).
