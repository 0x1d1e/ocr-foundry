# OCR Foundry

[![PyPI](https://img.shields.io/pypi/v/ocr-foundry.svg)](https://pypi.org/project/ocr-foundry/)

Synthetic OCR training data generator with a legacy Khmer/English path and opt-in
multilingual whole-line rendering. Use the **`ocr-foundry`** command; existing
`khocr-gen` commands keep working through the same CLI. Install the `ocr-foundry`
distribution (with `khocr-gen` supported for backwards compatibility) and keep using
`khocr_gen` in Python.

See [branding and compatibility](docs/BRANDING.md) for the name transition,
version output, and compatibility contracts.

It renders corpus text with configurable fonts and layouts, applies OCR-oriented degradation, and writes datasets as raw images, LMDB, or both.

## Features

- Mixed Khmer/English rendering with per-span font selection.
- Variable and bucketed line heights without glyph clipping.
- Text decorations, visual effects, and 27 augmentation methods.
- Khmer text normalization with `khmernormalizer`.
- Multiprocess generation and deterministic dataset splitting.
- Optional Rust acceleration through `khocr-gen-core`.

## Install

```bash
pip install ocr-foundry
```

For backwards compatibility with existing environments, `pip install khocr-gen` remains supported.

Python 3.12+ is required.

To work from source:

```bash
git clone https://github.com/LazyGreed/ocr-foundry.git
cd ocr-foundry
uv sync --extra dev               # pure-Python dev tools
uv sync --extra dev --extra rust  # with optional native Rust extension
```

The `rust` extra builds the optional native acceleration extension.

## Generate a dataset

Prepare fonts:

```text
fonts/
├── khmer/
└── english/
```

Prepare a UTF-8 corpus with one sample per line:

```text
សួស្តី
Hello World
ស្វាគមន៍ Welcome
```

Then run:

```bash
ocr-foundry generate \
  --corpus corpus/corpus.txt \
  --fonts fonts \
  --output data \
  --storage lmdb
```

For reproducible runs, start from the included config:

```bash
ocr-foundry generate --config configs/generate.yml
```

CLI flags override values loaded from YAML.

## Multilingual generation and real evaluation

```bash
ocr-foundry generate --config configs/multilingual-realistic.yml \
  --corpus /path/to/licensed-lines.txt --fonts /path/to/fonts --output /tmp/multilingual
ocr-foundry evaluate --reference reference.jsonl --predictions predictions.jsonl \
  --normalization NFC
```

Multilingual mode requires Pillow RAQM, supports cluster-aware font fallback
(`--cluster-font-fallback`) with grapheme cluster segmentation preserving combining
marks and Khmer coeng sequences, aligns multi-run segments to a shared baseline,
and guarantees the logical label equals the raw input text without visual reordering.
Arbitrary font pools, explicit NFC/no-normalization policies, and RTL direction are supported.
JSONL corpus manifests ingest up to 10 metadata fields (`script`, `domain`, `source_uri`,
`license`, `retrieved_at`, `source_sha256`, `normalization_policy`, `consent_or_restrictions`),
propagate complete provenance into `provenance.jsonl` sidecars, track skipped lines,
and record `font_sha256`, `runtime_version`, and `original_text` in `metadata.jsonl`.

The realistic recipe includes clean samples, disables rare oversampling and
foreground crops, and gates destructive methods by actual glyph ink height
(`--min-glyph-height-for-augmentation`) using a binary glyph mask rather than
whole-line bounding box. Script intensity scaling (`--script-intensity-scale`)
adjusts degradation per ISO 15924 script.

Evaluation tooling provides an offline scoring harness (`evaluate` and `benchmark freeze|verify|compare`)
with stratified scoring across language, script, domain, and resolution, near-duplicate
cross-split leakage detection, and Markdown table output. Note that the benchmark harness
is offline; real evaluation requires user-provided rights-reviewed datasets and OCR model
predictions.

Page layout composition (`ocr-foundry layout`) supports document-disjoint pages,
multi-column/RTL flow, glyph-positioned whitespace word annotations, native RAQM
vertical writing and paginated table/cell hierarchy. All geometry follows affine,
perspective and elastic page transforms. New modes are opt-in; an explicit
`--config configs/layout.yml` demonstrates their options.

See the [capability matrix](docs/MULTILINGUAL.md), [page layout contract](docs/PAGE_LAYOUT.md),
[evaluation protocol](docs/EVALUATION.md), and [migration roadmap](docs/MULTILINGUAL_ROADMAP.md).

## Commands

```bash
ocr-foundry evaluate   # score supplied OCR predictions offline
ocr-foundry benchmark  # freeze, verify and compare offline benchmark suites
ocr-foundry generate   # generate a dataset
ocr-foundry combine    # merge generated datasets
ocr-foundry layout     # compose document pages with geometry annotations
ocr-foundry verify     # render augmentation samples
ocr-foundry view       # inspect or extract LMDB data
```

Run `ocr-foundry <command> --help` for command-specific options.

## Development

```bash
uv sync --extra dev               # pure-Python development
uv sync --extra dev --extra rust  # or with native Rust acceleration

uv run ruff check .
uv run pytest --cov=khocr_gen --cov-report=term-missing
uv run ty check
```

For the Rust extension:

```bash
cd rust
cargo fmt --check
cargo clippy --all-targets -- -D warnings
cargo build --release
```

Python 3.12 and 3.13 are covered by CI. `ty`, Rust formatting, and Rust clippy are currently informational; Python lint/tests and the Rust release build are merge gates.

## Documentation

- [Documentation index](docs/README.md)
- [Getting Started](https://github.com/LazyGreed/ocr-foundry/wiki/Getting-Started)
- [Configuration](docs/CONFIG.md)
- [CLI Reference](docs/CLI_REFERENCE.md)
- [Augmentation](docs/AUGMENTATION.md)
- [Rust acceleration](docs/RUST_ACCELERATION.md)
- [GitHub wiki](https://github.com/LazyGreed/ocr-foundry/wiki)

Wiki source lives in `wiki/` and can be published with:

```bash
./scripts/publish_wiki.sh
```

## License

MIT
