# OCR Foundry branding and compatibility

OCR Foundry is the product name for this synthetic OCR training data generator.
Use `ocr-foundry` for new command examples. The existing `khocr-gen` executable
continues to call the same CLI with the same subcommands, options, YAML loading,
exit codes and output formats.

## Install and run

The installable distribution is still `khocr-gen`:

```bash
pip install khocr-gen
ocr-foundry --help
ocr-foundry --version

# Existing scripts continue to work.
khocr-gen --help
khocr-gen --version
```

These examples describe the source version containing this transition. If an
older installed release lacks `ocr-foundry`, keep using `khocr-gen` or install
this source version. The product name does not identify a separate PyPI package.

Both commands dispatch to `khocr_gen.cli:main`. Help and parser errors use the
invoked command name. `python -m khocr_gen.cli` also works and displays
`ocr-foundry` in usage. Both top-level help pages describe OCR Foundry.

`ocr-foundry --version` reports `OCR Foundry <version> (khocr-gen <version>)`.
For compatibility with existing scripts, `khocr-gen --version` still reports
exactly `khocr-gen <version>`. Both versions come from the installed `khocr-gen`
distribution; this branding change does not bump the version.

## Compatibility contracts

| Surface | Name or behavior |
| --- | --- |
| Product and primary command | OCR Foundry / `ocr-foundry` |
| Existing executable | `khocr-gen`, same CLI target |
| Python distribution and dependency declarations | `khocr-gen` |
| Python imports and source directory | `khocr_gen` / `src/khocr_gen/` |
| Python version lookup | `importlib.metadata.version("khocr-gen")` and `khocr_gen.__version__` |
| Optional Rust distribution and crate | `khocr-gen-core` |
| Native module and Python fallback boundary | `_rust_accel` / `khocr_gen._rust_accel` |
| Runtime environment settings | Existing `KHOCR_GEN_*` names, including `KHOCR_GEN_MP_START_METHOD` |
| Repository and wiki URLs | Existing `https://github.com/LazyGreed/khocr-gen` URLs |
| Existing configs, datasets and labels | Same schemas and semantics; no migration required for the name change |

To migrate a shell script, replace only its executable token:

```bash
# Existing invocation
khocr-gen generate --config configs/generate.yml
# Preferred invocation
ocr-foundry generate --config configs/generate.yml
```

Keep `pip install khocr-gen`, dependency pins, Python imports and environment
variable names as they are. Existing documentation and historical references
using `khocr-gen` commands remain usable through the compatible executable.

## Scope of the name change

The name is chosen locally. This change does not reserve a package namespace,
publish a package, rename a remote repository or wiki, or change the Rust crate
or Python import namespace. Source wiki edits take effect on the public wiki
only after a separately authorized publication.

The name does not broaden rendering guarantees. Khmer/English behavior and
opt-in multilingual whole-line RAQM rendering retain their existing limits;
rendering fixtures do not establish language-wide OCR quality. Consult the
[capability matrix](MULTILINGUAL.md) and validate the target data separately.
