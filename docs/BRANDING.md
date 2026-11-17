# OCR Foundry branding and compatibility

OCR Foundry is the product name for this synthetic OCR training data generator.
Use `ocr-foundry` for new command examples. The existing `khocr-gen` executable
continues to call the same CLI with the same subcommands, options, YAML loading,
exit codes and output formats.

## Install and run

The v0.2 installable distribution is `ocr-foundry`, which supplies both executables:

```bash
pip install ocr-foundry
ocr-foundry --help
ocr-foundry --version

# Existing scripts continue to work.
khocr-gen --help
khocr-gen --version
```

`ocr-foundry` 0.2.1 is the release in this tree, and `khocr-gen` on PyPI is the
deprecated redirect. `khocr-gen` 0.2.0 contains no code and depends on
`ocr-foundry`; `khocr-gen==0.1.13` is the last standalone release. If 0.1.13 is
installed, upgrade or remove it before installing `ocr-foundry`, because both
distributions would otherwise provide the `khocr-gen` command.
Both commands dispatch to `khocr_gen.cli:main`. Help and parser errors use the
invoked command name. `python -m khocr_gen.cli` also works and displays
`ocr-foundry` in usage. Both top-level help pages describe OCR Foundry.

`ocr-foundry --version` reports `OCR Foundry 0.2.1 (ocr-foundry 0.2.1)`.
For compatibility with existing scripts, `khocr-gen --version` still reports
exactly `khocr-gen 0.2.1`. Both versions come from the installed `ocr-foundry`
distribution (with fallback to `khocr-gen`).

## Compatibility contracts

| Surface | Name or behavior |
| --- | --- |
| Product and primary command | OCR Foundry / `ocr-foundry` |
| Existing executable | `khocr-gen`, same CLI target |
| Python distribution and dependency declarations | `ocr-foundry`; `khocr-gen` on PyPI is the deprecated redirect |
| Python imports and source directory | `khocr_gen` / `src/khocr_gen/` |
| Python version lookup | `importlib.metadata.version("ocr-foundry")` (with fallback to `"khocr-gen"`) and `khocr_gen.__version__` |
| Optional Rust distribution and crate | `khocr-gen-core` |
| Native module and Python fallback boundary | `_rust_accel` / `khocr_gen._rust_accel` |
| Runtime environment settings | Existing `KHOCR_GEN_*` names, including `KHOCR_GEN_MP_START_METHOD` |
| Repository and wiki base URL | `https://github.com/0x1d1e/ocr-foundry` |
| Existing configs, datasets and labels | Same schemas and semantics; no migration required for the name change |

To migrate a shell script, replace only its executable token:

```bash
# Existing invocation
khocr-gen generate --config configs/generate.yml
# Preferred invocation
ocr-foundry generate --config configs/generate.yml
```

Existing pipelines can update to `pip install ocr-foundry`. Review old `khocr-gen`
dependency pins explicitly. `khocr-gen==0.1.13` stays the last standalone release;
an unpinned install gets the 0.2.0 metadata-only redirect. The two PyPI projects
are not the same distribution. Python imports (`khocr_gen`) and environment variable names
(`KHOCR_GEN_*`) stay unchanged. Historical `khocr-gen` commands remain usable
through the executable installed by `ocr-foundry`.

## Scope of the name change

The repository and wiki base URL is `https://github.com/0x1d1e/ocr-foundry`.
Transfer and rename are complete. `ocr-foundry` 0.2.1 is the release in this tree,
and `khocr-gen` on PyPI is the deprecated redirect. See the
[0.2 release plan](RELEASE_0.2.md) and the
[0.2.1 release record](RELEASE_0.2.1.md).
Python imports remain `khocr_gen`, the optional Rust crate remains `khocr-gen-core`,
and environment variables remain `KHOCR_GEN_*`.
Source wiki edits take effect on the public wiki only after a separately authorized publication.
The name does not broaden rendering guarantees. Khmer/English behavior and
opt-in multilingual whole-line RAQM rendering retain their existing limits;
rendering fixtures do not establish language-wide OCR quality. Consult the
[capability matrix](MULTILINGUAL.md) and validate the target data separately.
