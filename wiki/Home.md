# OCR Foundry

[![PyPI](https://img.shields.io/pypi/v/ocr-foundry.svg)](https://pypi.org/project/ocr-foundry/)
[![License: MIT](https://img.shields.io/badge/License-MIT-yellow.svg)](https://github.com/0x1d1e/ocr-foundry/blob/main/LICENSE)

**Synthetic OCR training data with Khmer/English and opt-in multilingual rendering.**

Use `ocr-foundry` for new commands. Existing `khocr-gen` commands use the same CLI;
the v0.2 `ocr-foundry` distribution installs both executables and keeps `khocr_gen`
Python imports. `ocr-foundry` 0.2.2 is the version in the tree and will be tagged
`v0.2.2` when it is published; `khocr-gen` on PyPI is the deprecated redirect. See
[branding and compatibility](https://github.com/0x1d1e/ocr-foundry/blob/main/docs/BRANDING.md)
for the technical identities and version output.

`khocr-gen` 0.2.0 contains no code and depends on `ocr-foundry`. `khocr-gen==0.1.13`
is the last standalone release. If 0.1.13 is installed, upgrade or remove it before
installing `ocr-foundry`, because both distributions would otherwise provide the
`khocr-gen` command. See the
[v0.2 release plan](https://github.com/0x1d1e/ocr-foundry/blob/main/docs/RELEASE_0.2.md).

OCR Foundry renders corpus lines onto canvases with per-span font selection,
variable heights and optional text effects. Generation selects at most one
augmentation from a 28-method registry per image; the calibrated multilingual
recipe also emits clean samples. Raw images, LMDB, or both can be written.

```text
UTF-8 corpus                                                       training data
text lines  ──▶  font selection ──▶  render ──▶  decorate/effect ──▶  ≤1 augmentation ──▶  images + labels.txt (+ LMDB)
                  (Khmer/English)     (clean     (per line,          (28 methods,
                                       canvas)     optional)          isolated)
```

## Quick start

```bash
# 1. Install
pip install ocr-foundry

# 2. Lay out fonts and a corpus
#    fonts/khmer/*.ttf     fonts/english/*.ttf
#    corpus/corpus.txt     (one UTF-8 string per line)

# 3. Generate
ocr-foundry generate --corpus corpus/corpus.txt --fonts fonts --output data --copies 3 --storage lmdb

# 4. Inspect what you built
ocr-foundry view --lmdb data/train/lmdb --summary

# 5. Eyeball the augmentations
ocr-foundry verify --fonts fonts --output verify_output

# 6. Or launch the unified Web UI
ocr-foundry web --workspace ./output --open
```

New here? Start with **[Getting Started](Getting-Started)**.

## Feature overview

| Area | What you get |
|------|--------------|
| **Rendering** | Mixed-script (Khmer + English) line rendering with per-span font selection |
| **Fonts** | `khmer/` and `english/` font pools, real bold/italic variant detection, glyph-coverage checks |
| **Variable line height** | `fixed` / `variable` / `bucketed` canvas heights with proportional font sizing and random padding; glyphs are never clipped |
| **Text decorations** | Per-line color, underline, subscript/superscript, italic, bold; combinable |
| **Text effects** | Canva-style huge/tiny, transparent, shadow, glow, outline, hollow, echo, background, neon, glitch, pixel; mutually exclusive |
| **Backgrounds** | 6 colour palettes (paper tones, pastels, dark mode, gradient, random) and 8 procedural paper textures |
| **Augmentation** | 28 methods in one registry, one effect per image, configurable `[min, max]` intensity |
| **Rust acceleration** | 21/28 augmentation methods plus font glyph checking via a native PyO3 extension, with pure-Python fallback |
| **Throughput** | Multiprocess generation with auto worker/chunk sizing |
| **Storage** | Raw images, LMDB, or both; n-way dataset merging with `combine` |
| **Text handling** | Khmer normalization, filtering by length, rare-character oversampling, seeded splitting and per-sample rendering |
| **Web UI (`ocr-foundry web`)** | Unified OCR Foundry Studio: Line & Verify Lab, Layout Composer, LMDB/Combine/Eval/Benchmark suite, 3D Capture Lab, Spectrify Physics Lab, and optional Node/Chromium 66-template Document Synthesis |

With a fixed corpus, fonts, configuration and runtime, `generate --seed 42`
(the default) seeds per-sample rendering and augmentation independently of
worker count. Seeded augmentation uses Python methods in place of native Rust.
See [Configuration](Configuration) for the calibrated multilingual recipe and
[Corpus and Normalization](Corpus-and-Normalization) for split and seed limits.

`benchmark` is an offline scorer, not a recognizer. The tracked
[`real_doc_v1` suite](Evaluation) has 103 reference lines from six declared
documents (one digital render) and a Tesseract prediction baseline; its crop
paths contain placeholder bytes, not usable images. A separate Model Version 6
experiment reported results on 757 real crops with a pretrained-model baseline.
See [Evaluation](Evaluation) for commands and the distinction between cohorts.

## Documentation map

### Using it

| Page | Contents |
|------|----------|
| **[Getting Started](Getting-Started)** | Install → fonts → corpus → first dataset, end to end |
| **[Installation](Installation)** | PyPI, source, `uv`, Rust toolchain, optional extras |
| **[CLI Reference](CLI-Reference)** | Commands and flags: `generate`, `combine`, `layout`, `verify`, `view`, `evaluate`, `benchmark`, `web` |
| **[Web UI](Web-UI)** | Unified studio interface, CLI flags, and optional Node/Chromium setup |
| **[Evaluation](Evaluation)** | Offline scoring, tracked benchmark lock, and the separate Model Version 6 report |
| **[Configuration](Configuration)** | YAML recipes, precedence rules, full key reference |
| **[Corpus and Normalization](Corpus-and-Normalization)** | Corpus format, filtering, splits, rare-character oversampling |
| **[Fonts](Fonts)** | Directory layout, script selection, bold/italic variants, coverage checks |
| **[Variable Line Height](Variable-Line-Height)** | Height modes, proportional font sizing, padding, metadata sidecar |
| **[Text Decorations and Effects](Text-Decorations-and-Effects)** | All `--text-deco-*` and `--text-effect-*` options |
| **[Augmentation](Augmentation)** | The 28 methods, selection rules, intensity → physical-unit mapping |
| **[Output and Storage](Output-and-Storage)** | Dataset layout, `labels.txt`, `vocab.json`, `metadata.jsonl`, LMDB, `combine` |

### Understanding and extending it

| Page | Contents |
|------|----------|
| **[Architecture](Architecture)** | Module map, generation pipeline, parallelism model |
| **[Rust Acceleration](Rust-Acceleration)** | What is accelerated, how the extension is built, how to iterate on `rust/` |
| **[Page Layout](Page-Layout)** | Document pages, tables, transforms and geometry annotations |
| **[Development](Development)** | Dev setup, lint/test/type-check, CI, releasing |
| **[FAQ](FAQ)** | Common questions answered briefly |
| **[Troubleshooting](Troubleshooting)** | Symptom → cause → fix |

## Project links

- **Repository:** <https://github.com/0x1d1e/ocr-foundry>
- **Issues:** <https://github.com/0x1d1e/ocr-foundry/issues>
- **PyPI:** <https://pypi.org/project/ocr-foundry/>
- **Changelog:** [CHANGELOG.md](https://github.com/0x1d1e/ocr-foundry/blob/main/CHANGELOG.md)

## Requirements

- Python **≥ 3.12**
- Rust toolchain (`cargo` / `rustc`, edition 2021), only to build the optional acceleration extension
- No GPU required; generation is CPU-bound image work

## License

MIT. See [LICENSE](https://github.com/0x1d1e/ocr-foundry/blob/main/LICENSE).
