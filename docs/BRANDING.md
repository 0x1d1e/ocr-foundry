# OCR Foundry branding

**OCR Foundry** is the sole product name, PyPI distribution (`ocr-foundry`), and
CLI executable (`ocr-foundry`) for this synthetic OCR training data generator.

## Install and run

```bash
pip install ocr-foundry
ocr-foundry --help
ocr-foundry --version
```

`ocr-foundry` dispatches to `ocr_foundry.cli:main` (also runnable via
`python -m ocr_foundry.cli`). `ocr-foundry --version` reports
`OCR Foundry <version> (ocr-foundry <version>)` using metadata from the
`ocr-foundry` distribution. This tree and the local tag `v0.2.2` (`372a429`)
are version 0.2.2. `main` is `969f634`. This page does not record a checked
PyPI upload or a checked GitHub Release.

## Technical surface

| Surface | Name or behavior |
| --- | --- |
| Product, distribution, and CLI executable | OCR Foundry / `ocr-foundry` |
| Python imports and source directory | `ocr_foundry` / `src/ocr_foundry/` |
| Python version lookup | `importlib.metadata.version("ocr-foundry")` and `ocr_foundry.__version__` |
| Optional Rust distribution and crate | `ocr-foundry-core` |
| Native module and Python fallback boundary | `_rust_accel` / `ocr_foundry._rust_accel` |
| Runtime environment namespace | `OCR_FOUNDRY_*` (including `OCR_FOUNDRY_MP_START_METHOD`) |
| Repository and wiki base URL | `https://github.com/0x1d1e/ocr-foundry` |

## Migrating from 0.2.1

- Replace the removed `khocr-gen` console alias with `ocr-foundry` in scripts
  and CI jobs.
- Change Python imports and module invocations from `khocr_gen` to `ocr_foundry`.
- Rename `KHOCR_GEN_*` environment variables to `OCR_FOUNDRY_*`. For example,
  use `OCR_FOUNDRY_MP_START_METHOD` in place of `KHOCR_GEN_MP_START_METHOD`.
- Update references to the optional Rust distribution and crate from
  `khocr-gen-core` to `ocr-foundry-core`. The Rust extra remains source-only.
  Run `uv sync --extra dev --extra rust` from the repository root.

## Scope

Source wiki edits in `wiki/` take effect on the public wiki only after
publication. The `ocr-foundry` identity does not broaden rendering guarantees;
Khmer/English behavior and opt-in multilingual whole-line RAQM rendering retain
their documented limits. Consult the [capability matrix](MULTILINGUAL.md) and
validate target data separately.
