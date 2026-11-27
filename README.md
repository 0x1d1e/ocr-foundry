# OCR Foundry

[![PyPI](https://img.shields.io/pypi/v/ocr-foundry.svg)](https://pypi.org/project/ocr-foundry/)

Synthetic OCR training data generator with a legacy Khmer/English path and opt-in
multilingual whole-line rendering. Use the **`ocr-foundry`** command; existing
`khocr-gen` commands keep working through the same CLI. The v0.2 distribution
`ocr-foundry` installs both executables; Python imports remain `khocr_gen`.

See [branding and compatibility](docs/BRANDING.md) for the name transition,
version output, and compatibility contracts. Links to
`https://github.com/0x1d1e/ocr-foundry` are current. `ocr-foundry` 0.2.2 is the
version in this tree, and `khocr-gen` on PyPI is the deprecated redirect at 0.2.0.
See the [v0.2 release plan](docs/RELEASE_0.2.md) and the
[v0.2.1 release record](docs/RELEASE_0.2.1.md).

It renders corpus text with configurable fonts and layouts, applies OCR-oriented degradation, and writes datasets as raw images, LMDB, or both.

## Features

- Mixed Khmer/English rendering with per-span font selection.
- Variable and bucketed line heights without glyph clipping.
- Text decorations, visual effects, and 28 augmentation methods.
- Khmer text normalization with `khmernormalizer`.
- Multiprocess generation and deterministic dataset splitting.
- Optional Rust acceleration through `khocr-gen-core`.
- Unified Web UI (`ocr-foundry web`) for line synthesis, `verify` inspection, page layout composition, LMDB/eval/benchmark tools, 3D Capture Lab, Spectrify Physics Lab, and optional Node/Chromium 66-template Document Synthesis.

## Install

```bash
pip install ocr-foundry
```

`khocr-gen` on PyPI is the deprecated redirect: release 0.2.0 contains no code and
depends on `ocr-foundry`, while `khocr-gen==0.1.13` is the last standalone release.
If 0.1.13 is installed, upgrade or remove it before installing `ocr-foundry`,
because both distributions would otherwise provide the `khocr-gen` command.

Python 3.12+ is required.

To work from source:

```bash
git clone https://github.com/0x1d1e/ocr-foundry.git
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

For a seeded run with your own licensed corpus and fonts, use the calibrated
multilingual recipe (run from the repository root):

```bash
ocr-foundry generate --config configs/multilingual-realistic.yml \
  --corpus /path/to/licensed-lines.txt --fonts /path/to/fonts --output /tmp/multilingual
```

The recipe sets `seed: 42`, 25% clean samples, a 12 px glyph-ink height guard,
script intensity factors `Khmr: 0.75` and `Latn: 0.90`, and mild rotation
(`0.05`) and morphological (`0.08`) method weights. `--seed N` controls both
splitting and per-sample rendering/augmentation, including variable heights;
for fixed inputs, fonts, configuration, and software/runtime, output images and
labels are reproducible across worker counts. Seeded generation uses Python
augmentation fallbacks instead of native Rust methods. `--seed none` disables
per-sample seeding; a seed alone cannot guarantee identical bytes across changed
fonts or dependency versions. CLI flags override YAML values.

## Multilingual generation and real evaluation

```bash
ocr-foundry evaluate --reference reference.jsonl --predictions predictions.jsonl \
  --normalization NFC
ocr-foundry benchmark verify --lock benchmarks/real_doc_v1/benchmark.lock.json
ocr-foundry benchmark compare --lock benchmarks/real_doc_v1/benchmark.lock.json \
  --baseline tesseract-5.5.4 --format markdown
```

Multilingual mode requires Pillow RAQM. Optional cluster-aware font fallback
(`--cluster-font-fallback`) preserves combining marks and Khmer coeng sequences
and aligns multi-run text to a shared baseline. The logical label follows the
selected normalization policy (NFC in the calibrated recipe), without visual
reordering; it need not equal the raw input bytes. Arbitrary font pools and RTL
direction are supported.
JSONL corpus manifests ingest up to 10 metadata fields (`script`, `domain`, `source_uri`,
`license`, `retrieved_at`, `source_sha256`, `normalization_policy`, `consent_or_restrictions`),
propagate complete provenance into `provenance.jsonl` sidecars, track skipped lines,
and record `font_sha256`, `runtime_version`, and `original_text` in `metadata.jsonl`.

The realistic recipe disables rare oversampling and foreground crops. Its
glyph-mask height guard measures ink rather than the whole-line bounding box;
script intensity factors adjust degradation per ISO 15924 script.

The offline evaluator scores externally produced, ID-matched OCR predictions;
it does not include a recognizer. The frozen `real_doc_v1` suite has 103 lines
from six documents (including one digital vector baseline), with a Tesseract
5.5.4 prediction baseline. Its tracked crop paths are small placeholder bytes,
not runnable scan images. To freeze the suite again, use an unused temporary
path and remove the lock only in the copy:

```bash
cp -a benchmarks/real_doc_v1 /tmp/real_doc_v1
rm /tmp/real_doc_v1/benchmark.lock.json
ocr-foundry benchmark freeze --manifest /tmp/real_doc_v1/manifest.json
```

Freeze refuses to overwrite the tracked lock.

The separately reported Model Version 6 experiment scored 757 fixed real crops
with a pretrained-model baseline and synthetic continuation arms; it is not a
run in `real_doc_v1`, and its CERs are not comparable to the Tesseract baseline
across those disjoint cohorts. To evaluate your own OCR system, obtain
rights-reviewed crops and run it externally to write predictions for every ID.
See the [evaluation protocol and suite commands](docs/EVALUATION.md).

Page layout composition (`ocr-foundry layout`) supports document-disjoint pages,
multi-column/RTL flow, glyph-positioned whitespace word annotations, native RAQM
vertical writing and paginated table/cell hierarchy. All geometry follows affine,
perspective and elastic page transforms. New modes are opt-in; an explicit
`--config configs/layout.yml` demonstrates their options.

See the [capability matrix](docs/MULTILINGUAL.md), [page layout contract](docs/PAGE_LAYOUT.md),
[evaluation protocol](docs/EVALUATION.md), and [experiment details](docs/MULTILINGUAL_ROADMAP.md).

## Commands

```bash
ocr-foundry evaluate   # score supplied OCR predictions offline
ocr-foundry benchmark  # freeze, verify and compare offline benchmark suites
ocr-foundry generate   # generate a dataset
ocr-foundry combine    # merge generated datasets
ocr-foundry layout     # compose document pages with geometry annotations
ocr-foundry verify     # render augmentation samples
ocr-foundry view       # inspect or extract LMDB data
ocr-foundry web        # launch the unified OCR Foundry Studio Web UI
```

Run `ocr-foundry <command> --help` for command-specific options.

## Web UI

Launch OCR Foundry Studio with:

```bash
ocr-foundry web --workspace ./output --open
```

Line & Verify Lab, Layout Composer, LMDB/Combine/Eval/Benchmark tools, the
Three.js 3D Capture Lab, and the 31-band Spectrify Physics Lab work out of the
box with Python alone. Server-side 66-template Document Synthesis additionally
requires Node.js, `npm --prefix web install`, and Playwright Chromium
(`--doc-synth-dir ./web`). See [the Web UI guide](docs/WEB_UI.md).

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

CI tests Python 3.12, 3.13, and 3.14 with native Rust acceleration and pure-Python
fallbacks. Ruff, `ty`, Rust formatting, Clippy, tests, and the Rust release build
are enforced by the workflow. Repository rulesets and required-check settings
must be verified separately before release.

## Documentation

- [Documentation index](docs/README.md)
- [Repository transfer and v0.2 release plan](docs/RELEASE_0.2.md)
- [Getting Started](https://github.com/0x1d1e/ocr-foundry/wiki/Getting-Started)
- [Configuration](docs/CONFIG.md)
- [CLI Reference](docs/CLI_REFERENCE.md)
- [Web UI](docs/WEB_UI.md)
- [Offline evaluation and benchmark suites](docs/EVALUATION.md)
- [Augmentation](docs/AUGMENTATION.md)
- [Rust acceleration](docs/RUST_ACCELERATION.md)
- [GitHub wiki](https://github.com/0x1d1e/ocr-foundry/wiki)

Wiki source lives in `wiki/` and can be published with:

```bash
./scripts/publish_wiki.sh
```

## License

MIT
