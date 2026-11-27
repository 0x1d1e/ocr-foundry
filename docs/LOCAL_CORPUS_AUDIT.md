# Local Corpus Audit and Evaluation Inventory

This document records the audit of external OCR corpora and generated evaluation artifacts held outside version control under the environment-specific local root `/nixcord/data/ocr/`.

**Scope and repository boundary:**
- Logical paths below (such as `data/rec/`, `benchmarks/holdout-line-v2/`, `reports/marker-layout-baseline.json`, and `tools/`) are relative to the environment-specific root `/nixcord/data/ocr/`. They are **not** public repository artifacts.
- No external dataset bytes, images, PDFs, or model checkpoints are committed to `ocr-foundry`. The only benchmark fixture tracked inside this repository remains `benchmarks/real_doc_v1/` (103 lines with placeholder crop bytes).
- Numbers below were verified against the JSON reports, locks, and manifests on disk on 2026-11-15. All reported local scores measure **agreement against non-human-verified references** (unverified PDF text layers, `source=llm` `reviewed=false` machine labels, single-annotator or unknown-provenance upstream labels), and all wall-clock timings are informal local CPU runs that do not claim `cpu-profile/1.0`.

## 1. Audited Local Source Corpora (`data/`)

### 1.1 Line Recognition TSVs (`data/rec/`)

Split row counts and bucket breakdown observed in `data/rec/{train,val,test}.txt` (`dict.txt` has 286 single-character entries and excludes `U+0020`):

| Split | Total rows | Synthetic (`fintech_*`) | `wildkhmer_cropped` | `wildkhmer_warped` | `khmerst_cropped` | Total scene rows |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| `train.txt` | 559,054 | 506,515 | 21,963 | 27,138 | 3,438 | 52,539 |
| `val.txt` | 41,551 | 38,383 | 2,268 | 840 | 60 | 3,168 |
| `test.txt` | 45,052 | 38,292 | 5,221 | 1,474 | 65 | 6,760 |

Measured leakage and provenance limits:
- **Exact-byte cross-split synthetic duplicates:** SHA-256 hashing across `data/rec/` images finds exact-byte cross-split leakage exclusively in synthetic `fintech_*` buckets: `train` vs `test` shares 180 SHA-256 hashes, `val` vs `test` shares 26, and `train` vs `val` shares 214.
- **Scene exact-byte separation:** Scene buckets (`wildkhmer_cropped`, `wildkhmer_warped`, `khmerst_cropped`) have zero cross-split exact-byte SHA-256 duplicates. Within `test` (`wild-scene-v1`), `wildkhmer_warped` overlaps `wildkhmer_cropped` on 258 of 1,474 image basenames with differing image bytes; differing bytes do not prove independent original scenes.
- **Shared reference words vs training leakage:** Verbatim reference strings from `test` scene rows also occur in `data/rec/train.txt` (`wildkhmer_cropped`: 4,449 / 5,221 = 85.2%; `wildkhmer_warped`: 711 / 1,474 = 48.2%; `khmerst_cropped`: 30 / 65 = 46.2%), and 1,113 of 6,760 scene references contain `U+0020` (absent from `dict.txt`). Shared words/strings alone do not prove model training leakage or inflated accuracy; external model exposure remains unknown.
- **Lineage and rights:** Original scene source lineage and redistribution/license clearance have not completed audit. Scene transcripts and dataset-card attributes are inherited verbatim from upstream packaging.

### 1.2 Document Layout Corpus (`data/layout/`)

Holdout layout assets under `data/layout/holdout` and `benchmarks/layout-holdout-v1/`:
- **Asset volume:** 104 page assets across 90 Cambodian decree PDFs (`RDEC_OK_2026/*` and `SUBD_Word_Lyhourt/*`): 100 main-manifest pages plus 4 added table pages (`SUBD_Word_Lyhourt__26_SUBD_42_24_02_2022_p007`, `p008` and `SUBD_Word_Lyhourt__72_SUBD_149_05_09_2017_p004`, `p005`).
- **Annotation provenance:** Passes A and B cover 100 pages and are machine annotation passes (no A/B pass exists for the 4 table pages). `labels_final` (104 pages; 1,758 total reference regions, 1,731 on the 100 scored pages) resolves as pass B plus 9 listed page edits, with `evidence/adjudication_report.json` explicitly recording `source=llm` and `reviewed=false`. Independent human annotation, adjudication, or approval is not established.
- **Overlap with `data/layout/datalab`:** Comparing exact relative PDF paths against the current 568-page `datalab` training manifest shows 84 of 90 holdout PDF paths occur in `datalab` train (and 20 of 24 in the separately named `manifest_docdisjoint.json`), with zero `(file, page)` overlap. That establishes page-level separation only, **not** heldout documents. Subsequent SHA-256 comparison of source PDF bytes during `holdout-line-v2` construction confirmed 84 of 90 input PDFs (and 80 of 86 retained PDFs) match `datalab` source PDFs.

### 1.3 Khmer Sala Corpus (`data/khmer-sala-ocr-16k/`)

Upstream Hugging Face dataset (`CADT-IDRI/khmer-sala-ocr-16k`, dataset card header declares `CC BY-NC-4.0`) evaluated in two configs:
- **`default` (`test` split, packaged in `sala-gold-v1`):** 100 full-page textbook images across 55 books (`97 km`, `3 mixed`, 127,604 reference characters; LaTeX equations on 4 block / 8 inline pages; `(image|figure)` placeholder markers are permitted by policy but absent in this release — `pages_with_placeholder: 0`, versus ~0.02% of training pages quoted upstream). Upstream README claims single-annotator character-level human verification (no inter-annotator agreement). Splits were randomized by page: **all 55 test books also appear in `train`**, and test-page exposure of external models (including upstream LoRA checkpoints trained on `train`) is unknown. Intra-suite audit finds 1 duplicate image SHA-256 pair (2 rows).
- **`multi_font` config (packaged in `sala-multifont-v1`):** 393 full-page images across 10 Khmer OS fonts (`km: 393`, 638,259 reference characters including 86,037 `U+200B` ZWSP; 34 intra-suite duplicate text groups spanning 101 rows). Config-specific label and generation provenance are unknown (the upstream README does not state whether `multi_font` labels are Gemini-generated or human-verified), font names come from the parquet `font` column without independent audit, and no font-usage population survey has been performed.

### 1.4 Table Structure Corpus (`data/table/`)

Table collections under `data/table/`:
- **Original evaluated references (45 tables):** 13 `docx-real/real-test` (Word-derived with cell text, all `tbody`-only), 1 `docx-real/real-train`, and 31 `compendium/real-scan-test` (scanned tables with empty cell token lists; 25 with `<thead>`, 6 `tbody`-only).
- **Later deduplicated compendium (`compendium/dedup`):** 66 scanned tables partitioned across `35 real-scan-train`, `22 real-scan-test`, and `9 real-scan-select` (zero cell text tokens). Three `needs_review` candidates in the original compendium manifest lack split/filename assignments and are excluded from packaged images.
- **Deduplication basis:** 10 inherited near-duplicate pairs (7 unique test tables at 0.95 threshold) were flagged using structural S-TEDS similarity, **not** a calibrated perceptual image duplicate check.
- **Unreproducible prior model numbers:** Local `eval_*.json` summaries (`docx-real/eval_{stock,ft2,cls}.json`, `compendium/eval_{stock,ft2,cls}_{train,test}.json`) record aggregate `SLANet_plus` scores only and omit raw model predictions. Only ground-truth parser/grid identity checks and scorer convention/perturbation diagnostics (`reports/table_teds_crosscheck.json`, `reports/real-tables-v1-audit.json`) are reproducible from local files.

## 2. Generated Evaluation Artifacts and Status (`benchmarks/`, `reports/`)

| Artifact (`benchmarks/` / `reports/`) | Current status | Verified scope and limits |
| --- | --- | --- |
| `benchmarks/holdout-line-v1/` | **Archived / superseded (`DO NOT USE`)** | Confirmed wider-box denominator bug in crop/reference construction: the reference file contains 12,104 records total, of which 11,168 overlap another record and 9,198 are more than 50% covered by another, so the count must not be read as 12,104 independent line examples; 3,860 references retain duplicate-vowel sequences despite prior claim; `source=llm` / `reviewed=false` boxes + unverified PDF text-layer labels; oracle reference-language Tesseract routing (`54.3355%` CER on flawed construction, not an ordinary baseline) and identity `self` echo run. Notice: `reports/holdout-line-v1-CORRECTIONS.md`. |
| `benchmarks/holdout-line-v2/` + `reports/holdout-line-v2-tesseract{,-diagnostics}.json` | **Complete; scored and bootstrap-intervaled** | Rebuilt with candidate-relative containment (`width-desc-greedy-candidate-overlap/2.0`) and cleaned text: `2,917` lines across `86` documents / `97` pages / `86` source groups; `4` retained dup-vowel lines (`0.1371%`) vs `3,860` in v1; labels remain unverified PDF text-layer (`stage1_met: false`). Sole run `tesseract-fixed` (fixed `khm+eng` `psm 7`, `reference_text_used: false`): **CER `0.452674`** (`71,785` edits / `158,580` ref chars), 95% source-group bootstrap CI **[0.441112, 0.463286]** (2000 replicates, seed 0, 86 PDF-SHA clusters), exact line accuracy `0.007542` (`22/2,917`), `0` failed, `5` successful-empty, wall `191.09 s` (informal). NFC changes zero records. Verified `strict-image-v1` lock: dataset `6f6057cb77e760cf75c922dd2f2eec0e7cdf39a35dab5c879fff286881ca5da3`, suite `b90aeb3019f87d1ff37c7047cce54e2324c87139cbd7b2c7ad4a2f09e247372e`. `84/90` input and `80/86` retained PDFs overlap `datalab` by source SHA-256 (page-level separation only). |
| `benchmarks/wild-scene-v1/` + `reports/wild-scene-v1-tesseract{,-diagnostics}.json` | **Complete; fixed-language baseline + preserved oracle ablation** | 6,760 scene crops (`5,221` cropped, `1,474` warped, `65` khmerst; 3 documents). Baseline `tesseract-5.5.4-fixed-khm-eng` (fixed `khm+eng` `psm 7`): **CER `0.612680`**, line accuracy `0.174704`, `0` failed, `2,189` successful-empty, wall `993.8 s` (informal). Ablation `tesseract-5.5.4-oracle-language` (reference-derived language routing, historical diagnostic only, not a deployment baseline): CER `0.582089`; oracle-minus-fixed delta `-0.030590` CER / `+0.003107` accuracy. Bootstrap 2000/seed 0 over the only 3 aggregate collection clusters carries explicit limitation `only_three_aggregate_collection_clusters_not_independent_scenes`. No `self` run remains; the original lock and predictions are archived at `tools/baseline/archive/wild-scene-v1-original/`. Verified lock: dataset `d10c742c0aa858068d7047f1d853a7b018c774d0e710bd4be346e1432b125794`, suite `ca32af80c87235cd4d9a7b635ba85d9752e1397cbe15678549f25a0d0f55ee58`. |
| `benchmarks/sala-gold-v1/` + `reports/sala-gold-v1-tesseract{,-verification}.json` | **Complete; scored and bootstrap-intervaled** | 100 full-page textbook references / 55 books. Sole run `tesseract-5.5.4-khm-eng-psm3`: **CER `0.236897`** (`30,229` edits / `127,604` chars), 95% CI **[0.185427, 0.292517]** (2000 replicates, seed 0, 55 book clusters), page-level exact accuracy `0.0` (whole-page unit, not line accuracy), `0` failed / `0` empty, wall `63.2 s` (informal). Exposure evidence states book-level overlap with the public train split is known (`55/55` books) and test-page model exposure unknown. Verified lock: dataset `339160ba1d445274f9f29285975a7f2ffb8c593c58c60e4009a8ac9f22986c53`, suite `7a5e99fc7efa68a2498b131ab03bebebc042f8dd4f4d89114b70b5f4b90f2613`. |
| `benchmarks/sala-multifont-v1/` + `reports/sala-multifont-v1-tesseract{,-verification}.json` | **Complete; scored (bootstrap intentionally disabled)** | 393 full-page references / 10 Khmer OS fonts. Sole run `tesseract-5.5.4-khm-eng-psm3`: **CER `0.283631`** (`181,030` edits / `638,259` chars), `0` failed / `0` empty, wall `274.2 s` (informal). Bootstrap intentionally disabled: `source_group` is font, a diagnostic grouping with text repeated across fonts, not independent documents. `label_provenance` explicitly unknown (the upstream README does not assign a generator to `multi_font`; absence of `label_source` is not evidence of one). Verified lock: dataset `7f56eca4060873e62c9a74c1b5c5ea548ad8526b6eef1ddae009ed07508c9405`, suite `aaaf3e8f79b7fa8121721793900e4ef3d73a869fc41d663f588e85cac4adc130`. |
| `benchmarks/layout-holdout-v1/` + `reports/marker-layout-baseline.json` | **Documentation-only inventory + stored-output diagnostic** | `frozen: false`, `status: documentation_only` (not `strict-image-v1`; no copied images; no `benchmark.freeze` closure). `reports/marker-layout-baseline.json` evaluates pre-existing Marker outputs (version/checkpoint/settings/exposure unknown) against machine-generated `labels_final` (`source=llm`, `reviewed=false`) on the 100 main-manifest pages using a first-HTML-tag category heuristic. See measured numbers below. |
| `benchmarks/real-tables-v1/` + `reports/real-tables-v1-audit.json` | **Packaged & hash-verified (`status: PASS`; no learned baseline)** | `package_schema_version: 1`, `task: table_structure` (not `strict-image-v1` / no `benchmark.freeze`). Packages 80 main images (`14 docx-real` + `66 compendium/dedup`) plus 66 legacy `compendium/original` images (146 total), 171-file SHA-256 closure (`inventory_sha256: 27c8931846fc25fc140ee75092a9377ee0563f214ccbfe22bc77d3a618608169`, `package_lock_sha256: 59ff33c84e30c4ad09d32a19a9ca05472707382ea54ee65a2024ffd9546a5045`). `gt_parser_smoke: PASS`; `learned_baseline: NOT RUN` (raw predictions absent). |

### 2.1 Measured Layout Diagnostic (`reports/marker-layout-baseline.json`)

Evaluated offline with `ocr_foundry.layout_eval` (`greedy-iou/1.0`, `iou_threshold=0.5`) across the 100 main-manifest pages of `layout-holdout-v1`:
- **Geometry-only matching:** 717 matched pairs out of 1,731 GT regions and 1,029 predicted regions, with 1,014 omissions, 312 spurious detections, mean matched IoU `0.845121` (`0.8451208027014949`), and heuristic first-HTML-tag class agreement `60.11%` (`0.601115760111576`).
- **Class-gated matching:** 431 matched pairs, 1,300 omissions, 598 spurious detections (mean matched IoU `0.873921`).
- **Reading order:** Kendall `tau_a = 1.0` conditioned on the 92 pages with $\ge 2$ matches (8 pages undefined) and mean `sequence_edit_rate = 0.0`, while `mean_penalized_edit_rate = 0.495178` (`0.4951781242145167`) when retaining omissions and spurious detections.
- **Interpretation:** This measures **machine-label agreement on pre-existing stored outputs under a first-HTML-tag heuristic**, not human-annotated model accuracy. `greedy-iou/1.0` does not separately score split/merge events.

### 2.2 Table Scorer Crosscheck (`reports/table_teds_crosscheck.json`)

- **Flat-token approximation:** `ocr_foundry.layout_eval.table_structure_teds` (`teds-struct-token/1.0`) emits flat `<td`, optional `rowspan=N`, optional `colspan=N`, and `>` tokens sorted by `(row, col, row_span, col_span)`. It ignores `<thead>`/`<tbody>`, omits explicit grid coordinates in emitted tokens, ignores cell text, and is **not** Zhang-Shasha DOM-tree TEDS or content+structure TEDS.
- **Reproducible checks:** All 45 originally evaluated GT tables (`13 docx-real/real-test`, `1 docx-real/real-train`, `31 compendium/real-scan-test`) parse cleanly and self-score `1.0` under both `strict` and `ignore_head_body` replays because `teds-struct-token/1.0` absorbs section-tag differences by construction. These are **parser and grid checks only**, not model scores: prior `SLANet_plus` figures in corpus JSON summaries cannot be reproduced without raw predictions, and no learned baseline was run.

### 2.3 Identity Smoke Runs (`self`)

`self` runs echoed reference text as predictions (`CER = 0` by construction) purely to satisfy manifest/profiler parser contracts. They are **contract smoke checks, never model baselines or improvement deltas**. `self` has been removed from the `holdout-line-v2`, `wild-scene-v1`, `sala-gold-v1`, and `sala-multifont-v1` manifests and locks; archived copies live outside the active suites (for example `tools/baseline/archive/wild-scene-v1-original/self.jsonl`). Only the superseded `holdout-line-v1` suite retains a `self` run in its frozen closure, alongside its correction notice.

## 3. Exact CLI Reproduction Commands (Verified Local Frozen Artifacts)

Run from the repository root (`/home/k/OCR/ocr-foundry` or equivalent checkout with `/nixcord/data/ocr/` mounted):

```bash
# Tracked repository fixture (placeholder crop bytes)
uv run ocr-foundry benchmark verify --lock benchmarks/real_doc_v1/benchmark.lock.json
uv run ocr-foundry benchmark compare --lock benchmarks/real_doc_v1/benchmark.lock.json \
  --baseline tesseract-5.5.4 --format markdown

# Verified local holdout-line-v2 suite (pinned fingerprints; CI matches the recorded
# 2000-replicate seed-0 source_group bootstrap over 86 PDF clusters)
uv run ocr-foundry benchmark verify \
  --lock /nixcord/data/ocr/benchmarks/holdout-line-v2/benchmark.lock.json \
  --expect-dataset-fingerprint 6f6057cb77e760cf75c922dd2f2eec0e7cdf39a35dab5c879fff286881ca5da3 \
  --expect-suite-fingerprint b90aeb3019f87d1ff37c7047cce54e2324c87139cbd7b2c7ad4a2f09e247372e
uv run ocr-foundry benchmark compare \
  --lock /nixcord/data/ocr/benchmarks/holdout-line-v2/benchmark.lock.json \
  --baseline tesseract-fixed --format json \
  --bootstrap-replicates 2000 --bootstrap-seed 0 --bootstrap-cluster source_group

# Verified local wild-scene-v1 suite (fixed-language baseline vs oracle-language ablation)
uv run ocr-foundry benchmark verify \
  --lock /nixcord/data/ocr/benchmarks/wild-scene-v1/benchmark.lock.json \
  --expect-dataset-fingerprint d10c742c0aa858068d7047f1d853a7b018c774d0e710bd4be346e1432b125794 \
  --expect-suite-fingerprint ca32af80c87235cd4d9a7b635ba85d9752e1397cbe15678549f25a0d0f55ee58
uv run ocr-foundry benchmark compare \
  --lock /nixcord/data/ocr/benchmarks/wild-scene-v1/benchmark.lock.json \
  --baseline tesseract-5.5.4-fixed-khm-eng --format json \
  --bootstrap-replicates 2000 --bootstrap-seed 0 --bootstrap-cluster source_group

# Verified local sala suites (whole-page psm 3 run; multifont has no bootstrap by design)
uv run ocr-foundry benchmark verify \
  --lock /nixcord/data/ocr/benchmarks/sala-gold-v1/benchmark.lock.json \
  --expect-dataset-fingerprint 339160ba1d445274f9f29285975a7f2ffb8c593c58c60e4009a8ac9f22986c53 \
  --expect-suite-fingerprint 7a5e99fc7efa68a2498b131ab03bebebc042f8dd4f4d89114b70b5f4b90f2613
uv run ocr-foundry benchmark verify \
  --lock /nixcord/data/ocr/benchmarks/sala-multifont-v1/benchmark.lock.json \
  --expect-dataset-fingerprint 7f56eca4060873e62c9a74c1b5c5ea548ad8526b6eef1ddae009ed07508c9405 \
  --expect-suite-fingerprint aaaf3e8f79b7fa8121721793900e4ef3d73a869fc41d663f588e85cac4adc130
uv run ocr-foundry benchmark compare \
  --lock /nixcord/data/ocr/benchmarks/sala-gold-v1/benchmark.lock.json \
  --baseline tesseract-5.5.4-khm-eng-psm3 --format json \
  --bootstrap-replicates 2000 --bootstrap-seed 0 --bootstrap-cluster source_group
uv run ocr-foundry benchmark compare \
  --lock /nixcord/data/ocr/benchmarks/sala-multifont-v1/benchmark.lock.json \
  --baseline tesseract-5.5.4-khm-eng-psm3 --format json

# Verified local table package closure and GT grid audit (read-only)
uv run python -I /nixcord/data/ocr/benchmarks/real-tables-v1/tools/build_package.py verify \
  --package /nixcord/data/ocr/benchmarks/real-tables-v1

# Stored-output layout and table crosscheck diagnostics
uv run python -I /nixcord/data/ocr/tools/layoutbaseline/score_marker_baseline.py
uv run python -I /nixcord/data/ocr/tools/layoutrepro/repro.py
uv run python -I /nixcord/data/ocr/tools/tablecheck/crosscheck_teds.py
```

All suite updates are finished: `holdout-line-v2`, `wild-scene-v1`, `sala-gold-v1`, and `sala-multifont-v1` locks verify against the pinned fingerprints recorded above (re-run `ocr-foundry benchmark verify --expect-dataset-fingerprint ... --expect-suite-fingerprint ...` after any local file change).

## 4. Remaining Human, Rights, and Calibration Gates

None of the local corpora currently satisfy all Stage 1-6 release requirements:
1. **Independent human annotation and adjudication:** `holdout-line-v2` (unverified PDF text-layer labels + `source=llm` / `reviewed=false` boxes), `layout-holdout-v1` (`source=llm`, `reviewed=false`), `sala-gold-v1` (single-annotator upstream claim, no IAA), `sala-multifont-v1` (unknown label provenance), `wild-scene-v1` (inherited dataset-card labels), and `real-tables-v1` (`status=ok` without independent review) still require independent dual human transcription/annotation and adjudication for authentic heldout claims.
2. **Rights and redistribution clearance:** Original source permissions and redistribution rights remain unresolved for local PDFs, scene crops, and table scans (`sala-*` upstream cards carry `CC BY-NC-4.0`, and `real-tables-v1` / `holdout-line-v2` record rights as unknown).
3. **Document-level isolation and authentic heldout release:** `layout-holdout-v1` / `holdout-line-v2` share 80/86 retained PDFs with `datalab` train, `sala-gold-v1` shares 55/55 test books with `train`, and synthetic `rec` splits share exact image bytes across splits. An authentic, document-disjoint, rights-cleared heldout release has not been frozen.
4. **Calibration and population surveys:** D0-D3 degradation and perceptual image duplicate thresholds remain uncalibrated on development splits, and no named, dated font-usage population survey has been completed.
5. **Layout split/merge, DOM/content TEDS, and ONNX CPU profiling:** Dedicated split/merge scoring beyond `greedy-iou/1.0` omissions/spurious, Zhang-Shasha DOM-tree and content+structure TEDS, and real ONNX Runtime CPU profiling (`cpu-profile/1.0`) remain open.
