# OCR Foundry

Synthetic OCR training data for mixed Khmer and English text, with an opt-in multilingual line path.

[![PyPI](https://img.shields.io/pypi/v/ocr-foundry.svg)](https://pypi.org/project/ocr-foundry/)
[![Python](https://img.shields.io/badge/python-%3E%3D3.12-blue?style=flat-square)](https://www.python.org/)
[![License: MIT](https://img.shields.io/badge/license-MIT-blue?style=flat-square)](LICENSE)

[Install](#install) · [Commands](#commands) · [Generate](#generate) · [Limitations](#limitations) · [Documentation](#documentation)

## What it does

OCR Foundry renders corpus lines with the fonts you supply, applies OCR-oriented degradation, and writes images, LMDB, or both. The executable is `ocr-foundry` (`ocr_foundry.cli:main`). The import package is `ocr_foundry`. Runtime settings use the `OCR_FOUNDRY_*` prefix.

## Install

Python `>=3.12`. This tree and the local tag `v0.2.2` (`372a429`) are version 0.2.2. Local tags `v0.2.0` and `v0.2.1` are present. `main` is `969f634`. `--version` prints `OCR Foundry <version> (ocr-foundry <version>)`. This page does not record a checked PyPI upload or a checked GitHub Release.

```bash
pip install ocr-foundry
```

From a source checkout:

```bash
git clone https://github.com/0x1d1e/ocr-foundry.git
cd ocr-foundry
uv sync --extra dev               # pytest, pytest-cov, ruff, ty; does not build Rust
uv sync --extra dev --extra rust  # also builds the extension from this checkout
```

The `rust` extra is source-only, not a PyPI extra. `dev` does not include it. CI runs Python 3.12, 3.13, and 3.14, each with and without Rust, plus a `web` job. See [wiki/Development.md](wiki/Development.md).

## Commands

- `benchmark`: freeze, verify, and compare offline benchmark suites.
- `evaluate`: score predictions you supply. It is not a recognizer.
- `generate`: render a dataset. Auto-loads `configs/generate.yml` when that file exists.
- `combine`: merge datasets. Auto-loads `configs/combine.yml` when that file exists.
- `layout`: compose pages with columns, RTL, words, tables, and vertical text. YAML loads only with `--config`.
- `verify`: render augmentation samples at fixed minimum and maximum intensity.
- `view`: inspect or extract an LMDB dataset.
- `web`: open OCR Foundry Studio.

`ocr-foundry <command> --help` lists that command's flags. CLI flags override YAML. YAML overrides built-in defaults. Only `generate` and `combine` auto-load `configs/<command>.yml`.

## Generate

```bash
ocr-foundry generate \
  --corpus corpus/corpus.txt \
  --fonts fonts \
  --output data
```

Default `output_format` is `jpg`. Image files are `{split}_{index:06d}.{output_format}`. A train image at index 1 is `data/train/images/train_000001.jpg`. `labels.txt` stores that bare filename, a tab, and the label:

```text
train_000001.jpg	សួស្តី
```

A fresh split starts at index `000000` (`train_000000.jpg`).

For a seeded multilingual run from the repository root, with your own licensed corpus and fonts:

```bash
ocr-foundry generate --config configs/multilingual-realistic.yml \
  --corpus /path/to/licensed-lines.txt --fonts /path/to/fonts --output /tmp/multilingual
```

## Limitations

- One generated image receives one augmentation method, or none when clean sampling selects a clean canvas. Methods are not stacked. Seeded generation uses the Python augmentation fallbacks, not the native Rust methods.
- `evaluate` and `benchmark` score external predictions. They do not recognize text.
- `benchmarks/real_doc_v1` has 6 documents and 103 records, with a Tesseract 5.5.4 prediction run. The in-tree crops are placeholders.
- Layout is not single-column only. `--columns`, RTL, words, tables, and vertical modes are separate options.
- The Rust extension is absent unless you build it from a source checkout. Pure Python remains the fallback.
- A seed does not freeze image bytes across font or dependency changes.

## Documentation

| Guide | Contents |
| --- | --- |
| [docs/README.md](docs/README.md) | In-repository index |
| [docs/BRANDING.md](docs/BRANDING.md) | Names, entry point, environment prefix |
| [docs/CLI_REFERENCE.md](docs/CLI_REFERENCE.md) | Commands and flags |
| [docs/CONFIG.md](docs/CONFIG.md) | YAML keys and precedence |
| [docs/MULTILINGUAL.md](docs/MULTILINGUAL.md) | Whole-line rendering and the 12 corpus fields |
| [docs/WEB_UI.md](docs/WEB_UI.md) | Studio views |
| [docs/EVALUATION.md](docs/EVALUATION.md) | Offline scoring |
| [docs/AUGMENTATION.md](docs/AUGMENTATION.md) | Degradation methods |
| [docs/PAGE_LAYOUT.md](docs/PAGE_LAYOUT.md) | Page geometry |
| [docs/RUST_ACCELERATION.md](docs/RUST_ACCELERATION.md) | Native extension and Python fallback |
| [docs/RELEASE_0.2.md](docs/RELEASE_0.2.md) | Transfer record, finished 2026-11-11 |
| [docs/RELEASE_0.2.1.md](docs/RELEASE_0.2.1.md) | What 0.2.1 shipped |
| [wiki/Home.md](wiki/Home.md) | User guide source |

Wiki source in `wiki/` is published separately with `./scripts/publish_wiki.sh`.

## License

MIT. Repository: <https://github.com/0x1d1e/ocr-foundry>.
