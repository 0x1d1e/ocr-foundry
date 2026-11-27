# Rust Acceleration

`ocr-foundry` ships an optional native extension, `_rust_accel`, that speeds up the hottest
paths in the generation pipeline: pixel-level augmentation and font glyph checking. It is
built with [PyO3](https://pyo3.rs)/[maturin](https://www.maturin.rs) from the `rust/` crate
(package name `ocr-foundry-core`) and installed as a regular editable dependency of the
`ocr-foundry` Python project, so no separate build step is required.

Every accelerated code path has a pure-Python fallback, so the project works with or
without a Rust toolchain. Acceleration is detected once at import time via
`ocr_foundry._rust_accel.HAS_RUST_ACCEL`.

## Installation

```bash
uv sync                           # install runtime dependencies (pure-Python)
uv sync --extra dev               # development dependencies (pytest, ruff, ty)
uv sync --extra dev --extra rust  # development dependencies + compile and install ocr-foundry-core
```

Building `ocr-foundry-core` requires a Rust toolchain (`cargo`/`rustc`, edition 2021) on
`PATH`. If you do not have a Rust toolchain installed, syncing with `--extra dev` alone
succeeds without compiling `ocr-foundry-core`, and pure-Python fallbacks will be used.
Installing Rust (https://rustup.rs) enables building the `--extra rust` acceleration backend.

```bash
uv run python -c "from ocr_foundry import _rust_accel as ra; print(ra.HAS_RUST_ACCEL)"
```

### Manual iteration on the Rust crate

For fast edit/build/test cycles on `rust/src/*.rs` without going through `uv sync`
each time, build directly against the project's existing `.venv`:

```bash
VIRTUAL_ENV=/path/to/ocr-foundry/.venv uv run --with maturin maturin develop --release --manifest-path rust/Cargo.toml
```

**Do not** `cd rust && uv run --with maturin maturin develop`. `rust/pyproject.toml`
declares its own (maturin) project, so a bare `uv run` from inside `rust/` treats it as
a separate project root and creates a stray `rust/.venv`. The extension gets installed
there instead of the real project environment, and it silently looks like the build
"isn't taking effect." Always pin `VIRTUAL_ENV` to the top-level `.venv` (or run from the
repo root with `--manifest-path`) when building manually.

Also note: `uv sync` re-resolves and re-installs declared dependencies on every
invocation. If you hand-build with `maturin develop` for a quick iteration, a later
`uv sync` may reinstall its own cached build of `ocr-foundry-core` over yours. Run
`uv cache clean ocr-foundry-core` if `uv sync` seems to reinstall a stale binary (e.g. a
build missing a class/function you just added).

## What's accelerated

### Augmentation (21 of 28 methods)

`ocr_foundry.augmentation.AUG_METHODS` transparently swaps in the native implementation for
each method below when `HAS_RUST_ACCEL` is true; otherwise the pure-Python/OpenCV
implementation is used. See [AUGMENTATION.md](AUGMENTATION.md) for what each method does.

Accelerated: `sauvola`, `geo_warp`, `vertical_crop`, `blur`, `jpeg_compression`,
`rotation`, `salt_pepper`, `background_texture`, `lowdpi`, `oversample`, `perspective`,
`elastic`, `random_crop`, `online_blur`, `online_noise`, `hsv`, `reverse`,
`brightness_contrast`, `pixelation`, `morphological`, `anisotropic_dilation`.

Not accelerated (pure Python/Albumentations only): `distortion`, `albu_noise` (thin
wrappers around Albumentations' own compiled pipeline, no native win to be had),
`gradient_illumination` (the Rust implementation is grayscale-only, but the renderer may
pass RGB arrays through `_RGB_PREFERRED_METHODS`, so it's excluded until an RGB path is
added), `extreme_resize`, `low_contrast_caption` (no native implementation yet),
`luminous_halo` (colored bloom is Python-only; a grayscale native path would drop the hue),
and `extrusion` (pinhole projection, per-slice homographies and compositing are Python-only).

**Constraint before adding a method to `_RUST_METHODS`.** The native dispatch path takes
only `(image, intensity)`. `_wrap_grayscale_rust_fn` accepts `**kwargs` and silently
discards them, so a method whose config carries extra knobs (`ExtrusionConfig.depth` and
friends) would lose those knobs on every seeded run -- `_apply_augmentation` drops back to
`PYTHON_AUG_METHODS` when a seed is set, but the unseeded path would call the wrapper. Do
not add a knob-carrying method to `_RUST_METHODS` until `_wrap_grayscale_rust_fn` forwards
kwargs to the native function (or the Rust signature is widened). Methods that take only
`intensity` are unaffected.

### Font coverage

Font registration, cached file hashes and embedded license records live in Python.
Multilingual coverage uses fontTools cmap inspection and fails closed on unreadable
faces; Pillow/RAQM performs shaping and rendering. Legacy mode keeps its cached
raster/tofu checks. These paths work with or without the Rust extension.

### Script-span splitting (`split_text_spans`)

`ImageRenderer._render_mixed_font` uses `_rust_accel.split_text_spans` to split mixed
Khmer/English text into contiguous per-script spans, instead of the equivalent
pure-Python `ImageRenderer._split_text_into_spans` (kept as the fallback implementation).

### Utilities

`estimate_bg` (background-color estimation) has a native implementation wired
into `augmentation.py`'s helper calls.
## Module layout

```text
rust/
├── Cargo.toml           # crate: ocr-foundry-core, cdylib, PyO3 abi3-py312
├── pyproject.toml       # maturin build config (module-name = "_rust_accel")
└── src/
    ├── lib.rs           # PyO3 bindings + #[pymodule] registration (the only file Python sees)
    ├── augmentation.rs  # 20 accelerated augmentation methods + RGB variants
    └── utils.rs         # background estimation, text span splitting and kernel helpers
```

`pyproject.toml` (project root) declares `ocr-foundry-core` as a path dependency via
`[tool.uv.sources]`, pointing at `rust/` with `editable = true`, under both the `rust`
and `dev` optional-dependency extras. That's what makes `uv sync` build and keep it
installed automatically.
