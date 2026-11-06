# OCR Foundry branding and compatibility

OCR Foundry is the product name for this synthetic OCR training data generator.
Use `ocr-foundry` for new command examples. The existing `khocr-gen` executable
continues to call the same CLI with the same subcommands, options, YAML loading,
exit codes and output formats.

## Install and run

The installable distribution is `ocr-foundry` (with `khocr-gen` retained as a backwards-compatible alias):

```bash
pip install ocr-foundry
ocr-foundry --help
ocr-foundry --version

# Existing scripts continue to work.
khocr-gen --help
khocr-gen --version
```

For backwards compatibility with existing environments and scripts, `pip install khocr-gen` remains supported.
Both commands dispatch to `khocr_gen.cli:main`. Help and parser errors use the
invoked command name. `python -m khocr_gen.cli` also works and displays
`ocr-foundry` in usage. Both top-level help pages describe OCR Foundry.

`ocr-foundry --version` reports `OCR Foundry 0.2.0 (ocr-foundry 0.2.0)`.
For compatibility with existing scripts, `khocr-gen --version` still reports
exactly `khocr-gen 0.2.0`. Both versions come from the installed `ocr-foundry`
distribution (with fallback to `khocr-gen`).

## Compatibility contracts

| Surface | Name or behavior |
| --- | --- |
| Product and primary command | OCR Foundry / `ocr-foundry` |
| Existing executable | `khocr-gen`, same CLI target |
| Python distribution and dependency declarations | `ocr-foundry` (`khocr-gen` retained as backwards-compatible alias) |
| Python imports and source directory | `khocr_gen` / `src/khocr_gen/` |
| Python version lookup | `importlib.metadata.version("ocr-foundry")` (with fallback to `"khocr-gen"`) and `khocr_gen.__version__` |
| Optional Rust distribution and crate | `khocr-gen-core` |
| Native module and Python fallback boundary | `_rust_accel` / `khocr_gen._rust_accel` |
| Runtime environment settings | Existing `KHOCR_GEN_*` names, including `KHOCR_GEN_MP_START_METHOD` |
| Repository and wiki URLs | `https://github.com/LazyGreed/ocr-foundry` |
| Existing configs, datasets and labels | Same schemas and semantics; no migration required for the name change |

To migrate a shell script, replace only its executable token:

```bash
# Existing invocation
khocr-gen generate --config configs/generate.yml
# Preferred invocation
ocr-foundry generate --config configs/generate.yml
```

Existing pipelines can update to `pip install ocr-foundry`, while `pip install khocr-gen`,
dependency pins, Python imports (`khocr_gen`) and environment variable names
(`KHOCR_GEN_*`) remain supported as they are. Existing documentation and historical references
using `khocr-gen` commands remain usable through the compatible executable.

## Scope of the name change

Starting with version 0.2.0, the repository URL is `https://github.com/LazyGreed/ocr-foundry`
and the PyPI package distribution name is `ocr-foundry`. Python imports remain `khocr_gen`,
the optional Rust crate remains `khocr-gen-core`, and environment variables remain `KHOCR_GEN_*`.
Source wiki edits take effect on the public wiki only after a separately authorized publication.
The name does not broaden rendering guarantees. Khmer/English behavior and
opt-in multilingual whole-line RAQM rendering retain their existing limits;
rendering fixtures do not establish language-wide OCR quality. Consult the
[capability matrix](MULTILINGUAL.md) and validate the target data separately.
