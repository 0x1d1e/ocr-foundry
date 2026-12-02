# Installation

The distribution is `ocr-foundry`, providing the `ocr-foundry` executable, the
`ocr_foundry` Python package, optional `ocr-foundry-core` Rust acceleration, and
`OCR_FOUNDRY_*` environment settings. See
[branding](https://github.com/0x1d1e/ocr-foundry/blob/main/docs/BRANDING.md).

## Requirements

| Requirement | Version | Needed for |
|-------------|---------|------------|
| Python | **≥ 3.12** | everything |
| pip | any recent | PyPI install |
| Rust toolchain (`cargo`, `rustc`) | edition 2021 | building the optional `_rust_accel` extension |
| `uv` | any recent | recommended for development |

No GPU is required. Generation is CPU-bound image work.

## From PyPI

```bash
pip install ocr-foundry
```

This installs the Python package. The Rust acceleration extension is **not** included in the
PyPI wheel; without it every accelerated code path transparently falls back to pure
Python/OpenCV. See **[Rust Acceleration](Rust-Acceleration)**.

Verify the install:

```bash
ocr-foundry --version
ocr-foundry --help
```

## From source

```bash
git clone https://github.com/0x1d1e/ocr-foundry.git
cd ocr-foundry
pip install .
```

## From source with `uv` (recommended for development)

```bash
uv sync --extra dev               # pure-Python development tools
uv sync --extra dev --extra rust  # also build and install the native Rust acceleration extension
```

The `rust` extra pulls in `ocr-foundry-core`, the native extension declared as an editable path
dependency in `pyproject.toml`:

```toml
[tool.uv.sources]
ocr-foundry-core = { path = "rust", editable = true }
```

`uv sync --extra rust` therefore **compiles the Rust crate via maturin** as part of dependency resolution. The
Python package then imports the extension as `ocr_foundry._rust_accel`.

Check whether acceleration is active:

```bash
uv run python -c "from ocr_foundry import _rust_accel as ra; print(ra.HAS_RUST_ACCEL)"
```

`HAS_RUST_ACCEL` is detected once at import time. `True` means the native extension loaded.

### If you don't have Rust

`uv sync --extra dev` does not build the Rust extension and does not require Rust. `uv sync --extra dev --extra rust` builds it from a source checkout. The `rust` extra is source-only, not a PyPI extra. `dev` is pytest, pytest-cov, ruff, and ty.

## Optional extras

| Extra | Adds |
|-------|------|
| `rust` | `ocr-foundry-core` only: the native acceleration extension |
| `dev` | `pytest`, `pytest-cov`, `ruff`, `ty` (no Rust dependency) |

```bash
uv sync --extra rust      # acceleration without the test/lint toolchain
uv sync --extra dev       # pure-Python development environment
```

## Runtime dependencies

| Package | Purpose |
|---------|---------|
| `opencv-python-headless` | image processing and augmentation kernels |
| `numpy` | array operations |
| `pillow` | font rendering and image creation |
| `albumentations` | augmentation primitives for `blur`, `distortion`, `albu_noise` |
| `tqdm` | progress bars |
| `khmernormalizer` | Khmer text normalization |
| `pyyaml` | `--config` YAML loading |
| `lmdb` | LMDB packing and reading |

## Platform notes

- **Linux / macOS / Windows** are all supported for the Python package.
- The Rust extension builds on all three; building requires a working C toolchain
  (`cc`/`link.exe`) in addition to `cargo`.
- On headless servers, `opencv-python-headless` avoids pulling GUI libraries.

## Next steps

- **[Getting Started](Getting-Started)**: first dataset end to end
- **[Rust Acceleration](Rust-Acceleration)**: building and iterating on `rust/`
- **[Development](Development)**: running the test suite and CI checks locally
