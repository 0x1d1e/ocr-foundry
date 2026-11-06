# OCR Foundry

[![PyPI](https://img.shields.io/pypi/v/ocr-foundry.svg)](https://pypi.org/project/ocr-foundry/)
[![License: MIT](https://img.shields.io/badge/License-MIT-yellow.svg)](https://github.com/LazyGreed/ocr-foundry/blob/main/LICENSE)

**Synthetic OCR training data with Khmer/English and opt-in multilingual rendering.**

Use `ocr-foundry` for new commands. Existing `khocr-gen` commands use the same CLI;
install the `ocr-foundry` distribution (or legacy `khocr-gen` alias) and keep `khocr_gen` Python imports. See
[branding and compatibility](https://github.com/LazyGreed/ocr-foundry/blob/main/docs/BRANDING.md)
for the technical identities and version output.

OCR Foundry turns a plain text corpus into a labelled image dataset in one command. It renders
each line of text onto a clean canvas with per-span font selection, samples variable canvas
heights, decorations and Canva-style text effects, then applies exactly one augmentation from a
27-method registry, optionally packing the result straight into LMDB for training.

```text
UTF-8 corpus                                                       training data
text lines  ──▶  font selection ──▶  render ──▶  decorate/effect ──▶  1 augmentation  ──▶  images + labels.txt (+ LMDB)
                  (Khmer/English)     (clean     (per line,          (27 methods,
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
| **Augmentation** | 27 methods in one registry, one effect per image, configurable `[min, max]` intensity |
| **Rust acceleration** | 21/27 augmentation methods plus font glyph checking via a native PyO3 extension, with pure-Python fallback |
| **Throughput** | Multiprocess generation with auto worker/chunk sizing |
| **Storage** | Raw images, LMDB, or both; n-way dataset merging with `combine` |
| **Text handling** | Khmer normalization, filtering by length, rare-character oversampling, deterministic 3-way splits |

## Documentation map

### Using it

| Page | Contents |
|------|----------|
| **[Getting Started](Getting-Started)** | Install → fonts → corpus → first dataset, end to end |
| **[Installation](Installation)** | PyPI, source, `uv`, Rust toolchain, optional extras |
| **[CLI Reference](CLI-Reference)** | Every command and flag: `generate`, `verify`, `view`, `combine` |
| **[Configuration](Configuration)** | YAML recipes, precedence rules, full key reference |
| **[Corpus and Normalization](Corpus-and-Normalization)** | Corpus format, filtering, splits, rare-character oversampling |
| **[Fonts](Fonts)** | Directory layout, script selection, bold/italic variants, coverage checks |
| **[Variable Line Height](Variable-Line-Height)** | Height modes, proportional font sizing, padding, metadata sidecar |
| **[Text Decorations and Effects](Text-Decorations-and-Effects)** | All `--text-deco-*` and `--text-effect-*` options |
| **[Augmentation](Augmentation)** | The 27 methods, selection rules, intensity → physical-unit mapping |
| **[Output and Storage](Output-and-Storage)** | Dataset layout, `labels.txt`, `vocab.json`, `metadata.jsonl`, LMDB, `combine` |

### Understanding and extending it

| Page | Contents |
|------|----------|
| **[Architecture](Architecture)** | Module map, generation pipeline, parallelism model |
| **[Rust Acceleration](Rust-Acceleration)** | What is accelerated, how the extension is built, how to iterate on `rust/` |
| **[Development](Development)** | Dev setup, lint/test/type-check, CI, releasing |
| **[FAQ](FAQ)** | Common questions answered briefly |
| **[Troubleshooting](Troubleshooting)** | Symptom → cause → fix |

## Project links

- **Repository:** <https://github.com/LazyGreed/ocr-foundry>
- **Issues:** <https://github.com/LazyGreed/ocr-foundry/issues>
- **PyPI:** <https://pypi.org/project/ocr-foundry/>
- **Changelog:** [CHANGELOG.md](https://github.com/LazyGreed/ocr-foundry/blob/main/CHANGELOG.md)

## Requirements

- Python **≥ 3.12**
- Rust toolchain (`cargo` / `rustc`, edition 2021), only to build the optional acceleration extension
- No GPU required; generation is CPU-bound image work

## License

MIT. See [LICENSE](https://github.com/LazyGreed/ocr-foundry/blob/main/LICENSE).
