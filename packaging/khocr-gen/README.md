# khocr-gen

Deprecated. This PyPI project is a metadata-only redirect to `ocr-foundry`.

Release 0.2.0 contains no Python modules and no console scripts. It depends on
`ocr-foundry>=0.2.0`. Installing it does not shadow the `khocr_gen` package or
the `khocr-gen` command provided by `ocr-foundry`.

`khocr-gen==0.1.13` is the last standalone release. That release is not yanked.
An unpinned install of `khocr-gen` gets this 0.2.0 redirect. If `khocr-gen==0.1.13`
is already installed, upgrade or remove it before installing `ocr-foundry`,
because both distributions would otherwise provide the `khocr-gen` command.

Install the maintained package instead:

```bash
pip install ocr-foundry
```

`ocr-foundry` provides both the `ocr-foundry` and `khocr-gen` commands.

The `rust` extra is not installable from PyPI because `khocr-gen-core` is not
published. Native use is a source checkout of
<https://github.com/0x1d1e/ocr-foundry> with `uv sync --extra dev --extra rust`.

## License

MIT
