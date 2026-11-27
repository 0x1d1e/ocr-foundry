# Preserve OCR ground truth

paths: src/ocr_foundry/**, rust/**

Rendering, effects, and augmentation must not silently make the stored OCR label disagree with the intended text. Any intentional label transformation must be explicit and tested.

# Keep configuration behavior compatible

paths: src/ocr_foundry/config.py, src/ocr_foundry/config_loader.py, src/ocr_foundry/cli.py, configs/**

Don't silently rename, remove, or reinterpret CLI flags or YAML keys. CLI values must continue to override YAML, and YAML must continue to override built-in defaults.

# Keep Rust acceleration optional

paths: src/ocr_foundry/_rust_accel.py, src/ocr_foundry/augmentation.py, src/ocr_foundry/fonts.py, rust/**

Changes to accelerated behavior must preserve a usable Python fallback unless removal of that fallback is explicitly part of the task.

# Preserve reproducibility

paths: src/ocr_foundry/**

Don't introduce uncontrolled randomness into seeded generation. New random behavior must use the pipeline's seeded randomness and have regression coverage where practical.

# Protect dataset semantics

paths: src/ocr_foundry/corpus.py, src/ocr_foundry/data_generator.py, src/ocr_foundry/lmdb_pack.py, src/ocr_foundry/combine.py

Don't silently change split membership, labels, metadata, ordering guarantees, or storage formats relied on by existing datasets and training pipelines.

# Don't hide incomplete work

Don't make failures disappear with skipped tests, broad exception swallowing, fake success paths, placeholder implementations, or untracked TODOs.

# Verify behavioral changes

paths: src/**, rust/**

Add or update focused tests for changed behavior. Run the relevant lint, tests, type checks, and Rust checks before claiming the change is complete.

# Keep documentation tied to reality

paths: README.md, docs/**, wiki/**, configs/**, AGENTS.md, pi-warden.md

Document behavior that exists in the code. Keep examples, commands, config names, and links synchronized with the implementation.

# Keep edits scoped

Avoid unrelated refactors, formatting churn, dependency changes, or documentation rewrites outside the task being solved.
