# Khmer-English OCR Benchmark Plan

FinTech OCR is an arbitrary project name, with no financial-domain restriction. Scope covers ~1M-parameter CPU line recognition, layout blocks, reading order (OrderNet), and tables. Model training and inference remain external, including ONNX Runtime and optional `fintech_ocr_rs`; OCR-Foundry owns synthesis, dataset packaging, and offline scoring.

Extend the existing evaluator and benchmark harness incrementally. Preserve existing outputs, `unicode_version`, regression tests, and frozen artifacts. This document changes no code and claims no executed tests, authentic corpus collection, or measured baseline results.

## Existing foundation (inspected, not test-executed)

| Foundation | Supported behavior to reuse |
| --- | --- |
| [evaluation.py](src/ocr_foundry/evaluation.py) | `schema_version: 1`, `unicode_version = unicodedata.unidata_version`; raw logical-codepoint corpus CER, exact-line accuracy, optional separate NFC report, reference-language grouping; exact ID pairing with errors instead of partial scores. |
| [benchmark.py](src/ocr_foundry/benchmark.py) | Deterministic, relocatable freeze/verify/compare; opaque source/crop byte hashes; one split per `source_group`; cross-split identical source/crop rejection; prediction failure and empty-output counts. |
| [docs/EVALUATION.md](docs/EVALUATION.md) | Existing individual language/script/domain/resolution strata, text/JSON/Markdown reports, input/failure contracts and offline CLI usage. New font/complexity axes and joint strata need explicit extensions. |
| [benchmark.py leakage checks](src/ocr_foundry/benchmark.py) | Optional text near-duplicate checking: character-trigram Jaccard, default threshold 0.8. Plain freeze/verify/compare enforce exact-byte leakage rules only; perceptual image checks are new work. |
| [test_evaluation.py](tests/test_evaluation.py) | Existing corpus CER/reference-language grouping, unit-cost alignment, NFC/raw codepoint counting, case/whitespace/zero-width preservation, and ID-mismatch regression fixtures. |
| [test_benchmark.py](tests/test_benchmark.py) | Existing deterministic/relocatable freeze and identical source/crop cross-split leakage fixtures, plus harness contract coverage. |

`benchmarks/real_doc_v1/` remains an unmodified historical 103-line fixture with placeholder crop bytes. Its declared `data_kind: real_document` and verified hashes cannot certify an authentic image benchmark.

## Evidence and candidate sources

These references support experimental direction; they do not freeze numeric thresholds or establish universal font popularity or OCR accuracy.

- [Font-specific OCR performance](https://arxiv.org/html/2506.23963): model/font results from a Pytesseract experiment, not a population font ranking.
- [KHOB](https://github.com/EKYCSolutions/khmer-ocr-benchmark-dataset): candidate documents; related scan variants require shared ancestry.
- [KEPTA](https://huggingface.co/datasets/SoyVitou/KEPTA): candidate packaged as a single train split, not independent evaluation evidence.
- [WildKhmerST](https://doi.org/10.1007/978-3-032-04630-7_20): candidate scene-text collection and capture attributes; access and lineage require audit.
- [End-to-End Khmer OCR with Font Awareness](https://seanghay.com/assets/End-to-End-Khmer-OCR-2026.pdf): project report on within-line styles; self-split validation is not independent benchmark evidence or an accuracy target.
- [Khmer Typography Styles](https://www.khmerfonts.info/styles.php): source-specific terminology, requiring attributed taxonomy rather than a universal style list.
- [Unicode UAX #29](https://www.unicode.org/reports/tr29/): generic text segmentation, not an expert Khmer orthographic-syllable specification.
- [OmniDocBench](https://github.com/opendatalab/OmniDocBench): document evaluation and structure methodology.
- [ImageNet-C](https://arxiv.org/abs/1903.12261): classification-corruption analogy for systematic experiments, not calibrated OCR degradation thresholds.

## Stage 1: Evaluation specification

- [x] Write the [Stage 1 evaluation/annotation policy](docs/EVALUATION_SPEC.md): printed Khmer/English/mixed line crops from publications, forms, historical scans, and vector PDFs; coverage-directed convenience selection and descriptive unweighted corpus edit/reference ratio.
- [ ] Select the initial authentic accessible subset and document its actual rights, capture/category/language coverage, exclusions, and remaining population gaps. No authentic source/release freeze has occurred.
- [x] Specify existing v1 reference/prediction fields and separate proposed evidence sidecars; stable document/page/line/subcrop IDs, ancestry/splits, page geometry, language labels, dual independent human transcription, adjudication, blank crops, whole-line exclusions and readable subcrops.
- [ ] Freeze actual source registry, image geometry, final annotations, exclusion/subcrop mappings and exact retained IDs before scoring the authentic release.
- [x] Specify raw/NFC logical-codepoint unit-edit corpus CER, exact-line accuracy, failures/successful empty outputs, pairing errors, null denominators and CER above 1. Raw case/whitespace/punctuation/combining sequences and ZWSP/ZWJ/ZWNJ remain preserved; NFC is a separate scoring view.
- [x] Keep future case-folding, whitespace-collapse and Khmer normalization diagnostics separately named/versioned; require exact release Python/UCD/scorer/policy/normalization provenance and retain `unicode_version`.
- [ ] Pin the actual release environment, policy hash, input/prediction hashes and reproduction commands when authentic artifacts exist.
- [x] Document NFC limitations, distinguish generic extended grapheme clusters from expert Khmer orthographic syllables, and defer syllable metrics pending reviewed versioned segmentation.
- [x] Declare optional whitespace WER for Latin/mixed diagnostics and its limitations for Khmer; default pilot diagnostics remain disabled.
- [x] Reuse existing behavior tests; add regression tests only for later new runtime behavior. Preserve `test_corpus_cer_exact_lines_and_reference_language_grouping`, `test_unit_cost_alignment_fixtures`, `test_nfc_preserves_raw_and_counts_logical_codepoints`, `test_raw_preserves_case_whitespace_and_zero_width_characters`, and `test_id_mismatches_fail_instead_of_scoring_partial_corpus`.

## Stage 2: Authentic real-document pilot

- [ ] Plan approximately 25-50 independent documents / 500-1000 verified lines across Khmer, English, mixed text, digital rendering, and scans.
  This is an adjustable collection target, not a power minimum or an assertion that the corpus already exists; record coverage gaps against Stage 1's population.
- [ ] Establish independent dual human transcription, review, discrepancy adjudication, and an auditable decision record.
  The current evaluator scores complete strings without masked-span alignment. For the initial pilot, freeze whole-line exclusions for unreadable content or create separately identified readable subcrops with independently verified transcripts before scoring.
  Preserve each subcrop's ancestor/source-group split lineage and crop coordinates; freeze the retained ID set and require exactly paired references/predictions for those IDs. Record excluded parent/line IDs, reasons, subcrop mappings, retained/excluded counts, and scoring denominators; never remove characters only from reference strings or inject literal unreadable tags into CER.
  Retain failed recognitions and empty outputs under the existing contract. Any future partial-span scoring requires an explicitly versioned alignment/scoring contract defining masks, insertion attribution, denominators, and exact-line semantics before use; it must never silently alter raw/NFC semantics.
- [ ] Assign stable source/page/crop ancestry and source/book/template groups before producing variants, crops, or train/dev/test partitions.
  Keep related rescans, revisions, templates, and KHOB capture variants under one ancestor and split; retain page context and crop coordinates.
- [ ] Reserve development source groups for choosing fonts, degradation/duplicate thresholds, models/checkpoints, synthetic recipes, preprocessing/decoders, and all other tuning; freeze choices before scoring heldout test groups.
  Test outcomes must not guide tuning while retaining a heldout claim. Log any test inspection or tuning exposure and its use; once test outcomes inform tuning, require a fresh independent heldout release for subsequent heldout claims.
- [ ] Audit candidate access, privacy, source rights, redistribution permissions, lineage, and overlap; pin source revisions/checksums.
  Public repository/dataset licensing does not clear underlying document rights. KEPTA's single train packaging supplies no heldout evidence; audit optional KhmerST/WildKhmerST separately.
  - [x] Local corpus inventory and split/overlap audit recorded in [LOCAL_CORPUS_AUDIT.md](docs/LOCAL_CORPUS_AUDIT.md) (`rec` TSVs: `559,054` train / `41,551` val / `45,052` test; `layout`: `104` pages / `90` PDFs, `84/90` datalab path overlap; `khmer-sala-ocr-16k`: `100` gold pages across `55` train-overlapping books + `393` `multi_font` pages; `table`: `45` original / `66` dedup compendium + `14` `docx-real`); original rights clearance, source lineage verification, and independent human annotation remain open.
- [ ] Disclose contamination per external model as confirmed training/tuning exposure, confirmed heldout with evidence, or unknown; include font and text tuning history as well as training.
  Do not label unknown exposure "unseen". External black boxes may prevent proof of heldout status; retain that limitation in every comparison.
- [ ] Reuse existing exact-byte and opt-in text near-duplicate checks; choose and document their use in the pilot protocol.
  Add a new perceptual image/rescan/revision/near-identical-PDF audit with algorithm/version, calibrated threshold, and manual adjudication evidence; text similarity is not image duplicate detection.
  - [x] Executed exact-byte cross-split hash audit on local `rec` images (synthetic leaks: `180` train/test, `26` val/test, `214` train/val; zero scene cross-split byte duplicates) and source PDF SHA-256 overlap checks in `holdout-line-v2` (`80/86` retained PDFs overlap `datalab` train); calibrated perceptual image deduplication remains open.

## Stage 3: Versioned strict integrity

- [x] Specify a versioned integrity policy in lock/schema versions or equivalent explicit profile metadata, with deterministic compatibility rules.
  Legacy locks retain original byte-opaque hash semantics even for `data_kind: real_document`; never infer strict validation from a suite name or declared kind.
- [ ] Preserve `real_doc_v1`, its frozen artifacts, and historical fixture tests unchanged; publish authentic data under a new release/version.
  Historical verification establishes byte integrity only and cannot certify real-image validity or annotation truth.
- [x] Require a new strict publishable profile: image decoding, dimensions, allowed color modes, crop bounds against page geometry, transcript coverage, rights evidence, and lineage/group validation.
  State that decodability establishes technical image validity, not semantic transcription truth; retain human review/adjudication requirements.
- [x] Define a versioned evidence manifest covering annotation policy, adjudication records, exclusions or future masks, rights evidence, lineage/duplicate audits, and model training/tuning exposure disclosures.
  Freeze and SHA-256 hash that manifest and every referenced evidence artifact as part of the strict release closure; strict verification must reject missing, changed, or unreadable evidence. This extends only the new strict profile, leaving legacy locks and `real_doc_v1` byte-opaque closure unchanged.
  For evidence that cannot be redistributed, record access limitations, custodians/access procedures, and how authorized reviewers obtain the frozen bytes and verify their hashes. Public verification cannot certify unavailable evidence; do not claim that restricted evidence is publicly reproducible.
- [x] At implementation, demonstrate unchanged legacy verification and rejection of invalid image bytes under the new strict profile.
  Reuse deterministic/relocatable freeze and identical source/crop leakage regressions; add focused checks for the new profile and validation failures without weakening old tests.

## Stage 4: First authentic LINE benchmark and uncertainty

- [ ] Freeze external baseline choices using development groups before running independent external baselines on identical frozen real test line crops; archive model/checkpoint, exposure disclosure, preprocessing, decoder, and prediction-generation details.
  Use existing exact-ID contracts: failed attempts stay present with empty text; benchmark failures retain `status: failed` and reason, distinct from successful empty output.
- [ ] Reuse existing raw/NFC CER, exact-line accuracy, counts, and individual language/script/domain/resolution strata; retain all edit and reference totals.
  Report attempts, successes, failures, empty outputs, lines, documents, and source groups. Do not publish uncollected baseline scores.
- [x] Add source-group cluster uncertainty: resample independent documents only when justified; use book/template clusters when those induce correlation.
  Implemented deterministic source-group and document cluster bootstrap uncertainty in `ocr_foundry.benchmark.compare` and CLI (`--bootstrap-replicates`, `--bootstrap-seed`, `--bootstrap-cluster`, `--bootstrap-confidence`). Recomputes total edits / total reference characters per draw; pairs candidate and baseline on identical draws; reports percentile intervals, zero-denominator exclusions, and sparse-cluster limitations. Verified with focused unit/regression tests. External Tesseract baselines have since been executed and reported on the local suites inventoried in [LOCAL_CORPUS_AUDIT.md](docs/LOCAL_CORPUS_AUDIT.md) (`holdout-line-v2`, `wild-scene-v1`, `sala-gold-v1`, `sala-multifont-v1`); because their references are not independently adjudicated and several suites overlap training sources, this does not satisfy the authentic heldout release requirement.
- [ ] Publish actual decodable licensed images, adjudicated references, dataset manifest/lock, Stage 3's frozen evidence manifest and redistributable evidence, scorer/environment revisions, prediction checksums, and offline reproduction commands.
  Disclose restricted evidence and authorized-review hash verification procedures under Stage 3's access policy; distinguish public reproduction from checks requiring authorized access. Label recognition as scoring supplied ground-truth line crops; full detection/recognition performance is a distinct later evaluation.

## Stage 5: Controlled font, script, and degradation diagnostics

- [ ] Measure font usage in a named, dated collection: document frequency, running-text share, and body/heading/title roles; report collection-specific evidence without universal rankings.
- [ ] Define `typeface_family`, `font_face`, `typographic_style`, taxonomy ID/version, attribution confidence, and explicit unknowns.
  Support multiple attributed taxonomies; distinguish Chrieng/Khom/Mul and Chhor according to the specific source rather than asserting a universal equivalence or exhaustive list.
- [ ] Record font version/hash, rights, renderer/rasterization parameters, HarfBuzz/shaping versions, and legacy encoding independently of visual style.
  Keep non-Unicode legacy visual substitutions separate from Unicode typeface/style labels.
- [ ] Annotate within-line spans and intended versus actual fallback fonts; compare single fonts, same-script font mixtures, and Khmer-English switch transitions.
  Design comparisons on development groups, then freeze matched heldout text, size, shaping, and degradation for evaluation; inspect coeng/mark shaping at transitions on development groups and retain identical intended transcription.
- [ ] Record font-family versus related-face holdouts and training/tuning exposure. A heldout face from a known family is not an unseen-family result.
  Add version-compatible font/complexity axes and prespecified joint strata beyond the existing individual strata; keep unknown attribution visible.
- [ ] Define independent script/text axes: coeng stacks, marks/diacritics, independent vowels, Khmer/Latin/Roman numerals, punctuation, code-switching, token length, and line length.
  - [x] Implemented Khmer/Latin text-axis extraction (`coeng_stacks`, `marks_diacritics`, `independent_vowels`, Khmer/Latin numerals and punctuation, `script_transitions`, `token_count`, `char_count`, `cluster_count`) in `ocr_foundry.diagnostics`; Roman numerals and per-token length distributions remain open (software/spec only; authentic data pending)
  - [x] Ran complexity profiling across external local suites (`holdout-line-v2`, `wild-scene-v1`, `sala-gold-v1`, `sala-multifont-v1`; environment-specific `/nixcord/data/ocr/reports/*-profile.json`, not tracked in git); font population survey and D0-D3 calibration remain open.
- [ ] Record original resolution and actual pixel geometry, post-resize height/width, aspect distortion, width distribution, and physical context.
  Audit vocabulary/tokenizer coverage, CTC label lengths/repeats against output-frame `T` bounds, encoder downsampling, and width caps on long Khmer lines.
  - [x] CTC bounds audit support (`calculate_ctc_min_bounds`, `evaluate_ctc_feasibility`, and `khmer-script-diagnostics/1.0` screen) (software/spec only; authentic data pending)
- [ ] Label natural capture/scene blur, lighting, curvature, occlusion, reflection, and background separately from synthetic parameter values and severity.
- [ ] Calibrate degradation-only D0 clean / D1 mild / D2 substantial / D3 severe-but-transcribable tiers using only pilot development source groups; freeze thresholds before heldout scoring under Stage 2's tuning policy.
  Calibrate duplicate thresholds on development groups as well. Do not impose universal DPI/CER cutoffs or assign font/script complexity to degradation tiers; include clean complex stacks and clean controls for every font.
  - [x] Degradation tier D0-D3 definitions and development-split calibration rules in [DIAGNOSTICS_SPEC.md](docs/DIAGNOSTICS_SPEC.md) (software/spec only; authentic data pending)
- [ ] Freeze seeds and deterministic generation order; test one factor first (blur, contrast, noise, skew, bleed-through), then limited prespecified interactions.
  Include font x size, marks x blur, JPEG x blur, and script x length; review transcribability across degradation levels.
- [ ] Keep clean/degraded descendants under the same ancestor and split, paired within bootstrap draws; maintain synthetic diagnostics separately from real headline results.
  Handwriting and scene text are optional modalities with separate scores; layout and table structure remain separate complexity axes.
- [ ] Report raw/NFC CER and exact-line accuracy per font, mixture/transition, script, degradation, and capture attribute, with line/document/group counts and uncertainty.
  Distinguish balanced per-font weighting from measured prevalence weighting and state each denominator; optional font-classifier accuracy stays separate and never becomes a requirement.

## Stage 6: Layout, OrderNet, tables, and CPU profiling

- [x] Freeze deterministic v1 one-to-one region correspondence (`greedy-iou/1.0`) before reading-order scoring: IoU threshold, tie-breaks, eligible classes, and unmatched-region penalties (`omissions`, `spurious`, and `penalized_edit_rate`) implemented in `ocr_foundry.layout_eval` and [LAYOUT_EVAL_SPEC.md](docs/LAYOUT_EVAL_SPEC.md) (software/spec only; authentic human layout annotations pending).
  - [ ] Define dedicated split, merge, and duplicate-overlap error classes beyond v1 one-to-one `omissions`/`spurious` penalties (still open; omitted and spurious regions are already penalized in `penalized_edit_rate`).
- [x] Separate layout localization, reading-order, and structure-only table token metrics in v1 offline tooling (`ocr_foundry.layout_eval`; stored-output machine-label agreement diagnostic recorded in `marker-layout-baseline.json`, while recognition/full-page pipeline integration and independent human layout annotations remain pending).
- [ ] Define full table correspondence/localization and content+structure TEDS separately from flat structure-only scoring; pin DOM-tree canonicalization and full TEDS versions.
  - [x] Implemented `teds-struct-token/1.0` flat token structure-only approximation (`ocr_foundry.layout_eval.table_structure_teds`, [LAYOUT_EVAL_SPEC.md](docs/LAYOUT_EVAL_SPEC.md)) and verified ground-truth grid parsing/convention diagnostics on local tables (`real-tables-v1-audit.json`, `table_teds_crosscheck.json`).
  - [ ] Implement table localization correspondence, Zhang-Shasha DOM-tree TEDS, and cell content+structure TEDS (still open; `teds-struct-token/1.0` ignores `<thead>`/`<tbody>` and cell text, and local table summaries lack raw predictions).
- [ ] Pin processor, OS/hardware settings, ONNX Runtime version/provider, ONNX opset, graph/model checksum, and relevant runtime/Rust versions for external CPU profiling.
  Record actual threads, decoder, preprocessing/postprocessing, warmup, batch size, input geometry/width distributions, and timing scope (recognizer versus full pipeline).
- [ ] Measure p50/p95 latency, peak RSS, model size/parameter count, and FP32/INT8 accuracy alongside thread and dynamic-width behavior.
  A ~1M-parameter model alone guarantees neither CPU latency nor memory/accuracy suitability; measure full-page layout overhead explicitly.
  - [x] Protocol written in [CPU_PROFILING_SPEC.md](docs/CPU_PROFILING_SPEC.md) (`cpu-profile/1.0`); no profiled CPU model run exists in this repository.

## Release acceptance and open decisions

- [ ] Freeze the release gate: strict-profile decodable licensed images, adjudicated references, audited lineage/exposure, Stage 3's SHA-256 closure over the evidence manifest and all referenced evidence, reproducible baseline predictions, uncertainty, and offline commands.
  Require development-only tuning and independent heldout test groups for heldout claims under Stage 2's exposure policy; retain external-training unknowns explicitly. Record coverage/exclusions, known script/model failures, sparse strata, annotation limits, and restricted-evidence access/verification limits; do not claim public reproducibility for unavailable evidence. Fixtures and synthetic diagnostics cannot substitute for authentic evidence.
- [ ] During implementation, update only affected docs/wiki/config interfaces and tests when contracts change; preserve existing interfaces and fixtures through explicit versioning.
- [ ] Resolve release ID/naming, authentic source access and measured coverage, actual pilot size, annotation staffing and policy training, cluster unit, and development-pilot calibration of degradation/duplicate thresholds. The written agreement/adjudication policy is in [EVALUATION_SPEC.md](docs/EVALUATION_SPEC.md#annotation-procedure); actual annotations and adjudication remain pending.
- [ ] Next action: resolve remaining human, rights, calibration, and ONNX profiling gates before claiming an authentic heldout release. The external local corpus at `/nixcord/data/ocr/` (not tracked in git; zero datasets added) has been inventoried and audited in [LOCAL_CORPUS_AUDIT.md](docs/LOCAL_CORPUS_AUDIT.md): `rec` (`559,054` train / `41,551` val / `45,052` test with `38,292` synthetic + `6,760` scene test rows, exact-byte synthetic cross-split leaks, and zero scene cross-split byte duplicates), `layout` (`104` pages / `90` PDFs with `source=llm`, `reviewed=false` labels and `84/90` `datalab` overlap), `khmer-sala-ocr-16k` (`100` gold pages across `55` train-overlapping books; `393` `multi_font` pages across 10 fonts with unknown label provenance), and `table` (`45` original / `66` dedup compendium + `14` `docx-real`, lacking raw prior model predictions). All local suite updates are finished and lock-verified: `holdout-line-v1` is archived/superseded (do not use); `holdout-line-v2` (`2,917` lines / `86` docs / `97` pages, sole run `tesseract-fixed` fixed `khm+eng` `psm 7`) scored CER `0.452674` (95% CI `[0.441112, 0.463286]`, 2000 replicates seed 0 over 86 PDF clusters), line accuracy `0.007542`, with unverified PDF text-layer labels (`stage1_met: false`) and `80/86` retained-PDF `datalab` overlap; `wild-scene-v1` baseline `tesseract-5.5.4-fixed-khm-eng` scored CER `0.612680` / accuracy `0.174704` on `6,760` crops with the oracle-language run preserved as a diagnostic ablation (CER `0.582089`) and a 3-cluster bootstrap limitation; `sala-gold-v1` `khm+eng psm 3` scored page CER `0.236897` (CI `[0.185427, 0.292517]`, 55 book clusters, page-level exact accuracy `0.0`); `sala-multifont-v1` scored CER `0.283631` with bootstrap intentionally disabled (font groups are not independent documents). Every score is agreement against non-human-verified references on informal local CPU timings (`cpu-profile/1.0` not claimed); `self` identity runs are removed from all active suites. `layout-holdout-v1` remains a documentation-only asset inventory with stored-output `marker-layout-baseline.json` (`717/1,731` GT vs `1,029` pred, IoU `0.845121`, class-gated `431`, tau-a `1.0` on `92` pages, penalized edit rate `0.495178`; machine-label agreement only); `real-tables-v1` is packaged and hash/grid-verified (`status: PASS`; reproduced table figures are parser checks, not model scores). Remaining open gates: independent dual human transcription/adjudication, source rights/redistribution clearance, document-disjoint authentic heldout freeze, D0-D3 and perceptual duplicate calibration on dev splits, font-usage population survey, dedicated split/merge and DOM/content TEDS, and real ONNX Runtime CPU profiling (`cpu-profile/1.0`).
