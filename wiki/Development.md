# Development

## Setup

```bash
git clone https://github.com/0x1d1e/ocr-foundry.git
cd ocr-foundry

uv sync --extra dev               # pytest, pytest-cov, ruff, ty; does not build Rust
uv sync --extra dev --extra rust  # also builds the Rust extension via maturin
```

`uv sync --extra dev` installs development tools without a Rust toolchain and does not build the extension.
Adding `--extra rust` resolves `ocr-foundry-core` from `rust/` as an editable path dependency and builds it.
The `rust` extra is source-only, not a PyPI extra. Rust builds in CI only when `rust-accel` is true.

## Everyday commands

```bash
uv run ruff check .      # lint
uv run ruff format .     # format
uv run pytest            # tests (addopts + coverage config from pyproject.toml)
uv run ty check          # type check (CI fails on diagnostics)
```

Run a single test file or test:

```bash
uv run pytest tests/test_rendering.py
uv run pytest tests/test_line_height.py -k sample
```

With coverage, as CI does:

```bash
uv run pytest --cov=ocr_foundry --cov-report=term-missing
```

## Code style

Ruff is configured in `pyproject.toml`:

| Setting | Value |
|---------|-------|
| `target-version` | `py312` |
| `line-length` | 100 |
| Enabled rules | `E`, `W`, `F`, `I`, `B`, `C4`, `UP`, `SIM`, `TCH`, `RUF` |
| Ignored | `E501` (line too long: handled by the formatter), `B008` |
| isort first-party | `ocr_foundry` |
| Format | double quotes, space indent, magic trailing comma preserved |

Because `E501` is ignored, the formatter decides line breaks, not the linter. Run
`uv run ruff format .` before committing.

## Tests

Tests live in `tests/` and are grouped by subsystem:

```text
tests/
├── test_augmentation.py      test_combine.py        test_config.py
├── test_config_loader.py     test_corpus.py         test_data_generator.py
├── test_errors.py            test_fonts.py          test_generate.py
├── test_line_height.py       test_lmdb_pack.py      test_normalizer.py
├── test_online_aug.py        test_parallel.py       test_rendering.py
├── test_text_decoration.py   test_text_effects.py
```

`pytest` is configured with `testpaths = ["tests"]` and `pythonpath = ["src"]`, so tests import the
working tree without an install. Coverage uses branch coverage over `src/ocr_foundry` and omits
`_rust_accel.py`.

When you add behaviour, add a test in the matching file. When you fix a bug, add the regression test
that would have caught it.

## Type checking

`ty` runs against `src` with `extra-paths = ["typings"]`. Its CI step fails on
diagnostics. Workflow checks become enforced merge requirements only through
repository/organization rulesets or branch protection; verify those settings separately.

## CI

`.github/workflows/ci.yml` runs on pushes to `main` and on pull requests targeting `main`.

### `python` job: matrix Python (3.12, 3.13, 3.14) x Rust (true, false) on Ubuntu 24.04

1. Install system packages (`libraqm-dev`, `libfribidi-dev`, `libfreetype6-dev`, `fonts-noto-core`, `fonts-noto-cjk`)
2. Set up font directories and compatibility symlinks
3. Install Rust toolchain (when `rust-accel: true`)
4. Install `uv 0.13.7` (cache keyed from `pyproject.toml`)
5. `uv sync --extra dev [--extra rust] --python <version>`
6. Assert native acceleration is active (`rust-accel: true`) or pure-Python fallback is active (`rust-accel: false`)
7. `uv run ruff check .`: **gate**
8. `uv run ty check`: **gate** (0 diagnostics required, no `continue-on-error`)
9. `uv run pytest --cov=ocr_foundry --cov-report=term-missing`: **gate**
10. CLI rendering smoke test (`ocr-foundry layout`) for words, tables, transforms, vertical CJK, and mixed fallback: **gate**

`fail-fast: false`, so all matrix combinations report even if one fails.

### `rust` job: Ubuntu 24.04

1. `cargo fmt --check`: **gate** (strictly enforced, no `continue-on-error`)
2. `cargo clippy --all-targets -- -D warnings`: **gate** (strictly enforced, no `continue-on-error`)
3. `cargo build --release`: **gate**

### `web` job: Ubuntu 24.04

`npm --prefix web ci`, then lint, test, and `npm --prefix web run build`.

`ty`, `cargo fmt --check`, and `cargo clippy --all-targets -- -D warnings` are gates. They are not `continue-on-error`. Rust is installed and built only when `rust-accel` is true.

All formatting and clippy diagnostics have been completely eliminated.
Local dependency resolution may create `uv.lock`, but the repository does not track
it. Record the exact dependency resolution separately when preparing a reproducible
release environment.

## Releasing

`.github/workflows/publish.yml` runs on any tag push or `workflow_dispatch`:

1. `npm --prefix web ci && npm --prefix web run build`
2. `uv build` (sdist and wheel)
3. `uv publish --token` from `PYPI_TOKEN`. An empty token exits 1. The step is not skipped.

The workflow does not depend on the CI workflow, does not check that the tag matches the package version, and does not create a GitHub Release.

This tree and the local tag `v0.2.2` (`372a429`) are version 0.2.2. Local tags `v0.2.0` and `v0.2.1` exist. `main` is `969f634`. This page does not record a checked PyPI upload or a checked GitHub Release. The finished transfer record is [RELEASE_0.2.md](https://github.com/0x1d1e/ocr-foundry/blob/main/docs/RELEASE_0.2.md). What 0.2.1 shipped is in the [0.2.1 release record](https://github.com/0x1d1e/ocr-foundry/blob/main/docs/RELEASE_0.2.1.md).

The changelog follows [Keep a Changelog](https://keepachangelog.com/en/1.0.0/) and the project
follows [Semantic Versioning](https://semver.org/spec/v2.0.0.html).

## Working on the Rust crate

See **[Rust Acceleration](Rust-Acceleration#iterating-on-the-rust-crate)**, in particular the
warning about `cd rust && uv run …` creating a stray `rust/.venv`, and about `uv sync` overwriting a
hand-built extension.

## Docs

`README.md` is the repository landing page. `README.pypi.md`, selected by `pyproject.toml`, is the
package description shown on PyPI. `docs/` contains in-repository references; this wiki is the
separately published user guide. Keep pages aligned when both describe the same behavior or option.

Update the landing pages when the quick start or project overview changes. For behavior, setup, or
configuration changes, update the references and wiki pages that cover them.

## See also

- **[Architecture](Architecture)**: module map and pipeline
- **[Rust Acceleration](Rust-Acceleration)**: native extension workflow
- **[Troubleshooting](Troubleshooting)**: when the dev loop misbehaves
