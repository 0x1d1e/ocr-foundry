# OCR Foundry

Synthetic OCR training data for mixed Khmer and English text, with an opt-in multilingual line path.

[![PyPI](https://img.shields.io/pypi/v/ocr-foundry.svg)](https://pypi.org/project/ocr-foundry/)
[![Python](https://img.shields.io/badge/python-%3E%3D3.12-485BFF?style=flat-square&labelColor=17191B)](https://www.python.org/)
[![License: MIT](https://img.shields.io/badge/license-MIT-485BFF?style=flat-square&labelColor=17191B)](LICENSE)

[Install](#install) · [Commands](#commands) · [Generate](#generate) · [Limitations](#limitations) · [Web](#web) · [Development](#development) · [Documentation](#documentation)

## What it does

OCR Foundry renders corpus lines with the fonts you supply, applies OCR-oriented degradation, and writes images, LMDB, or both. The executable is `ocr-foundry` (`ocr_foundry.cli:main`). The import package is `ocr_foundry`. Runtime settings use the `OCR_FOUNDRY_*` prefix.

## Install

Python `>=3.12`. This tree is version 0.2.2. Local tag `v0.2.2` is `372a429`. `--version` prints `OCR Foundry <version> (ocr-foundry <version>)`. PyPI publication and GitHub Releases were not checked.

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

Lay out fonts in two pools. Files dropped directly in `fonts/` join both pools as fallbacks.

```text
fonts/
├── khmer/
└── english/
```

A plain UTF-8 corpus is one string per line:

```text
សួស្តី
Hello World
ស្វាគមន៍ Welcome
```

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

`configs/multilingual-realistic.yml` sets `seed: 42`, `clean-prob: 0.25` (25% clean samples), `min-glyph-height-for-augmentation: 12`, `script-intensity-scale` `Khmr: 0.75` and `Latn: 0.90`, `rotation-prob: 0.05`, and `morphological-prob: 0.08`. The glyph-ink guard measures the line's ink, not the whole-line box. The recipe disables rare oversampling and foreground crops.

`--seed N` controls splitting and per-sample rendering and augmentation, including variable heights. For fixed inputs, fonts, configuration, and runtime, images and labels stay reproducible across worker counts. Seeded generation uses Python augmentation fallbacks instead of native Rust methods. `--seed none` disables per-sample seeding. A seed does not freeze bytes across font or dependency changes. CLI flags override YAML.

Multilingual mode requires Pillow RAQM. `--cluster-font-fallback` keeps combining marks and Khmer coeng sequences on their base and aligns multi-run text to one baseline. The label is the normalized logical text (NFC in this recipe), not a visual reordering, and it need not equal the raw input bytes.

## Limitations

- One generated image receives one augmentation method, or none when clean sampling selects a clean canvas. Methods are not stacked.
- `evaluate` and `benchmark` score external, ID-matched predictions. They do not recognize text.

```bash
ocr-foundry evaluate --reference reference.jsonl --predictions predictions.jsonl \
  --normalization NFC
ocr-foundry benchmark verify --lock benchmarks/real_doc_v1/benchmark.lock.json
ocr-foundry benchmark compare --lock benchmarks/real_doc_v1/benchmark.lock.json \
  --baseline tesseract-5.5.4 --format markdown
```

- `benchmarks/real_doc_v1` has 103 lines from 6 documents (one digital vector baseline) and a Tesseract 5.5.4 prediction baseline. The tracked crop paths are placeholder bytes, not scan images. Freeze only on a copy. The tracked lock must not be overwritten. Freeze refuses to overwrite it:

```bash
cp -a benchmarks/real_doc_v1 /tmp/real_doc_v1
rm /tmp/real_doc_v1/benchmark.lock.json
ocr-foundry benchmark freeze --manifest /tmp/real_doc_v1/manifest.json
```

- The separately reported Model Version 6 experiment scored 757 fixed real crops, with a pretrained-model baseline and synthetic continuation arms. It is not a run in `real_doc_v1`. Its CERs are not comparable to the Tesseract baseline across those disjoint cohorts. To score your own OCR system, obtain rights-reviewed crops and write one prediction per ID outside this package. See [docs/EVALUATION.md](docs/EVALUATION.md).
- Layout is not single-column only. It can compose document-disjoint pages with columns, RTL flow, whitespace word boxes, native RAQM vertical writing, and paginated tables. Those modes are opt-in. `layout` loads YAML only with an explicit `--config`, for example `configs/layout.yml`.
- The Rust extension is absent unless you build it from a source checkout. Pure Python remains the fallback.

## Web

```bash
ocr-foundry web --workspace ./output --open
```

Release wheels include the Studio frontend and can serve it with Python alone. From a source checkout, install Node.js and npm, then run `uv run ocr-foundry web`. The command installs frontend dependencies from the npm lockfile as needed and builds missing or stale assets. Server-side document synthesis requires a separate `npm --prefix web install` and Playwright Chromium (`--doc-synth-dir ./web`). See [docs/WEB_UI.md](docs/WEB_UI.md).

## Development

```bash
uv sync --extra dev               # pure-Python development
uv sync --extra dev --extra rust  # or with native Rust acceleration

uv run ruff check .
uv run pytest --cov=ocr_foundry --cov-report=term-missing
uv run ty check
```

For the Rust extension:

```bash
cd rust
cargo fmt --check
cargo clippy --all-targets -- -D warnings
cargo build --release
```

Ruff, `ty`, Rust formatting, Clippy, tests, and the Rust release build are enforced by the workflow. Whether repository rulesets require those checks is a separate setting.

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
