# OCR Foundry documentation

`src/ocr_foundry/` and the tests define current behavior. These guides describe how to use and change the project. This tree and the local tag `v0.2.2` (`372a429`) are version 0.2.2. `main` is `969f634`.

## In-repository references

- [Branding and compatibility](BRANDING.md): OCR Foundry commands and compatibility contracts.
- [Repository transfer record](RELEASE_0.2.md): transfer finished 2026-11-11. It landed at 0.2.1. The current tree is 0.2.2. The page is that record, not a new release announcement.
- [0.2.1 release record](RELEASE_0.2.1.md): what 0.2.1 shipped. Local tags `v0.2.0`, `v0.2.1`, and `v0.2.2` exist.
- [Multilingual whole-line generation](MULTILINGUAL.md): shaping, normalization, fonts, and capability limits.
- [Multilingual migration roadmap](MULTILINGUAL_ROADMAP.md): calibrated recipe and the separately reported 757-crop Model Version 6 experiment.
- [Offline OCR evaluation](EVALUATION.md): scorer contract, runnable `real_doc_v1` freeze/verify/compare commands, and the limits of its tracked placeholder crop bytes.
- [Local corpus audit and evaluation inventory](LOCAL_CORPUS_AUDIT.md): audit of external local OCR corpora and generated evaluation artifacts under `/nixcord/data/ocr/` (outside git), exact CLI reproduction commands, and open human/rights/calibration gates.
- [Evaluation and annotation specification](EVALUATION_SPEC.md): Stage 1 ground-truth annotation policy, sample schemas, metric definitions, and heldout pilot criteria.
- [Page layout](PAGE_LAYOUT.md): page geometry, transforms, and transactional export.
- [CLI reference](CLI_REFERENCE.md): commands and flags.
- [Web UI](WEB_UI.md): OCR Foundry Studio server, views, and optional Node/Chromium requirements.
- [Configuration](CONFIG.md): YAML keys and precedence.
- [Augmentation](AUGMENTATION.md): augmentation methods and intensity ranges.
- [Rust acceleration](RUST_ACCELERATION.md): the native extension and Python fallback.
- [Diagnostics specification](DIAGNOSTICS_SPEC.md): khmer-script-diagnostics/1.0 font taxonomy, degradation tiers, script axes, and CTC feasibility screen.
- [Layout evaluation specification](LAYOUT_EVAL_SPEC.md): `layout-eval/1.0` greedy IoU matching, reading-order metrics, and flat token TEDS-Struct rules.
- [CPU profiling specification](CPU_PROFILING_SPEC.md): `cpu-profile/1.0` external CPU inference profiling metadata, timing scope, and latency/RSS protocol.

The [wiki source](../wiki/README.md) covers installation, getting started, fonts, corpus handling, variable line height, output formats, [evaluation](../wiki/Evaluation.md), and troubleshooting. The tracked wiki files are not published automatically.

[Archived design notes](archive/README.md) are historical proposals, not current behavior references.
