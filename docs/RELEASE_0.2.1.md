# 0.2.1 release record

Version **0.2.1** of `ocr-foundry`, dated 2026-11-17 in [the changelog](../CHANGELOG.md).
This page records what the tree ships and the gates a publication must pass.

No release tag has been pushed, no 0.2.1 package has been uploaded to PyPI,
and GitHub Actions has not verified the exact release commit.

## What ships

One line per changelog entry under `0.2.1`:

- Added: `extrusion` augmentation (28 methods in the registry) — raised 3D lettering
  on a yaw/pitch-tilted page, geometry-only pinhole projection with ~10 ink slices
  and a cast shadow, configurable through `--extrusion-*` flags and flat YAML keys,
  plus `configs/extrusion-3d.yml` as a combined recipe.
- Added: `extrusion-pose-fit` knob (`--extrusion-pose-fit {damp,zoom}`, YAML
  `extrusion-pose-fit`), where `zoom` spends glyph height on the sampled pose
  instead of damping the tilt.
- Added: [LOCAL_CORPUS_AUDIT.md](LOCAL_CORPUS_AUDIT.md) and updates to
  [TODO.md](../TODO.md), [EVALUATION.md](EVALUATION.md) and [README.md](README.md)
  recording the external local corpus inventory, provenance audit and lock-verified
  local Tesseract baseline scores.
- Added: standard-library-only `khocr_gen.layout_eval` with
  [LAYOUT_EVAL_SPEC.md](LAYOUT_EVAL_SPEC.md) (`layout-eval/1.0`) and
  [CPU_PROFILING_SPEC.md](CPU_PROFILING_SPEC.md) (`cpu-profile/1.0`).
- Added: standard-library-only `khocr_gen.diagnostics` with
  [DIAGNOSTICS_SPEC.md](DIAGNOSTICS_SPEC.md) (`khmer-script-diagnostics/1.0`).
- Added: opt-in cluster bootstrap uncertainty in `khocr-gen benchmark compare`
  (`--bootstrap-replicates/-seed/-cluster/-confidence`), off by default.
- Changed: the `extrusion` wall depth is capped at half the line's narrowest interior
  ink-free column gap, so `--extrusion-depth` is an upper bound rather than a literal
  wall height; `configs/extrusion-3d.yml` uses `extrusion-depth: 0.12`.
- Fixed: `vertical_crop` handles top and bottom crops on RGB images, preserving
  shape and dtype and padding with the estimated per-channel background colour.

## Compatibility

- No CLI or YAML break: every new flag and key is additive, and every existing flag,
  key, exit code and output format keeps its meaning. `GenerationConfig.from_dict`
  still accepts payloads that never mention the new keys.
- `extrusion` is disabled by default (`--extrusion-prob 0`); existing recipes render
  as before unless they opt in.
- Older configs and `from_dict` payloads without `extrusion-pose-fit` keep `damp`,
  the 0.2.0 fitting behaviour.
- `--extrusion-depth` keeps its name and unit. Because the effective wall is now
  capped, an existing depth value can render a shallower wall than it did before;
  the RNG draw sequence is unchanged, so seeded poses are unchanged.
- Bootstrap uncertainty stays off (`--bootstrap-replicates 0`), leaving existing
  compare JSON output unchanged.
- `khocr-gen-core` is unchanged and the new modules (`layout_eval`, `diagnostics`)
  are pure Python. The `khocr-gen` PyPI redirect stays at 0.2.0 and is not part of
  this release.

## Gates before and after publication

Before the type-check fixes, the local candidate passed 1,154 tests on Python 3.14
without Rust acceleration, plus Rust formatting, Clippy and release build checks.
The candidate wheel and sdist installed in fresh environments, both CLI names
reported `0.2.1`, and horizontal and vertical layout rendering smoke tests passed.
These runs do not verify the exact release commit.

- Tag `v0.2.1` matches `pyproject.toml` (`version = "0.2.1"`), the installed
  distribution metadata, `khocr_gen.__version__` and the `0.2.1` changelog heading.
- CI is green on the exact release commit (Python matrix, native and pure-Python
  lanes, Rust checks and the CLI rendering smoke commands), not on an earlier commit.
- Built wheel metadata reads `Version: 0.2.1`, both console entry points target
  `khocr_gen.cli:main`, and the sdist builds and installs outside the checkout.
- The PyPI upload is verified by reading the project back (version, wheel/sdist
  filenames, hashes) and installing it in a fresh environment, rather than inferred
  from a green publish workflow.
