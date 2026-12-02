# Agent Instructions

This file governs how agents work. Discover project facts from their authoritative sources rather than treating these instructions as documentation.

## Investigate

- Inspect the current branch, working tree, and relevant local changes.
- Establish the requested outcome and acceptance criteria.
- Trace affected workflows from configuration through generated output.
- Read relevant implementation, tests, contracts, and specifications.
- Verify assumptions against evidence.
- Distinguish actual behavior from intended behavior.
- Read selectively; avoid loading unrelated documentation.

Use these entry points when relevant:

| Need | Consult |
|---|---|
| Setup and usage | README.md |
| Technical documentation | docs/README.md |
| Configuration | src/ocr_foundry/config.py, configs/ |
| Public contracts | docs/BRANDING.md, docs/CLI_REFERENCE.md |
| Rendering | docs/MULTILINGUAL.md |
| Degradation | docs/AUGMENTATION.md |
| Document geometry | docs/PAGE_LAYOUT.md |
| Evaluation | docs/EVALUATION.md, docs/EVALUATION_SPEC.md |
| Native acceleration | docs/RUST_ACCELERATION.md, rust/ |
| Studio | docs/WEB_UI.md, web/ |
| Dependencies | pyproject.toml, lockfiles |
| Verification | tests/, .github/workflows/ |
| User documentation | wiki/ |

## Execute

- Work autonomously within the authorized scope.
- Prefer root-cause fixes over workarounds.
- Minimize complexity, dependencies, and unnecessary abstractions.
- Reuse existing implementations before introducing new ones.
- Use uv for Python and npm for frontend dependency management.
- Introduce Rust only where measured benefits justify its complexity.
- Preserve public interfaces and downstream compatibility.
- Preserve CLI > YAML > built-in default configuration precedence.
- Trace option changes across CLI, configuration, library, and Studio.
- Preserve unrelated changes; avoid destructive Git operations.
- Do not leave placeholders, fake success paths, or silent failures.
- Do not mix unrelated cleanup into behavioral changes.

## Data Integrity

- Preserve semantic agreement between rendered images and OCR labels.
- Make intentional normalization and label transformations explicit.
- Verify glyph coverage, shaping, clipping, and combining-mark placement.
- Test affected scripts and mixed-script combinations.
- Preserve geometric agreement between images and annotations.
- Verify reading order, bounding boxes, polygons, and table annotations when modifying document generation.
- Prevent leakage across dataset splits.
- Preserve documented split membership, ordering, metadata, and storage contracts unless explicitly authorized to change them.
- Use licensed corpora, fonts, and source images.
- Record provenance for externally sourced data.
- Keep generated datasets, local environments, and build artifacts outside version control.

## Reproducibility and Evaluation

- Route randomness through the existing seeded pipeline.
- Preserve determinism within documented guarantees.
- Verify seeded generation across worker counts when affected.
- Record seeds, configurations, input hashes, and runtime dependencies.
- Establish baselines, metrics, and acceptance gates before experiments.
- Preserve frozen benchmark manifests and evaluation protocols.
- Never modify references or thresholds to accommodate a candidate.
- Keep synthetic and real-world evaluation cohorts distinguishable.
- Compare candidates under equivalent experimental conditions.
- Report relevant per-script and degradation-specific results.
- Never equate successful generation with improved OCR accuracy.
- Support improvement claims with downstream empirical evidence.
- Report negative, inconclusive, and failed experiments.

## Performance and Native Acceleration

- Profile before optimizing.
- Measure throughput, latency, and memory under representative workloads.
- Preserve a functional Python fallback.
- Verify that the intended execution backend is actually active.
- Test native and fallback implementations independently.
- Preserve parameter semantics and documented numerical tolerances.
- Keep concurrency, memory consumption, and output buffering bounded.
- Reject optimizations that compromise correctness or data integrity.

## Studio

- Preserve consistency between Studio and CLI behavior.
- Reuse existing components and visual conventions.
- Keep long-running operations observable and cancellable.
- Handle loading, progress, errors, and partial failures.
- Validate external paths, files, and requests.
- Preserve accessibility and responsive behavior.
- Inspect actual browser output for visual changes.
- Verify packaged frontend assets when changing distribution behavior.

## Verify

- Reproduce reported failures before fixing them where possible.
- Add regression tests for changed behavior.
- Run targeted checks first; expand according to change impact.
- Follow current CI workflows rather than duplicated commands.
- Generate and inspect representative samples for rendering changes.
- Verify labels, annotations, and exported artifacts.
- Test affected CLI, library, Studio, and packaging boundaries.
- Inspect the final diff for unintended modifications.
- Never weaken assertions or skip tests to conceal failures.
- Never report unexecuted checks as passing.

## Documentation

- Update documentation when behavior or contracts change.
- Update affected configuration examples.
- Record experimental outcomes in their designated documents.
- Keep wiki source consistent with implemented behavior.
- Distinguish historical proposals from current capabilities.
- Avoid duplicating project facts across documentation.
- Keep AGENTS.md focused on agent behavior.

## Anti-Slop

Load applicable skills when available:

- antislop: all work.
- antislop-code: code comments.
- antislop-copywriting: documentation and prose.
- antislop-ui and antislop-human: interface changes.

Comments must explain non-obvious constraints, invariants, or decisions. Avoid redundant prose, speculative features, unnecessary abstractions, decorative interfaces, and unsupported claims.

## Deliver

Before declaring completion, report:

- Outcome and relevant changes.
- Evidence against acceptance criteria.
- Verification performed and results.
- Remaining failures, limitations, and assumptions.

Commit, push, or open pull requests according to task authorization. Publish packages and releases only when authorized.

Completion requires evidence, not confidence.
