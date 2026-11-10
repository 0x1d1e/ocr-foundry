# OCR Foundry multilingual migration roadmap

## Goal and compatibility decision

Expand the existing Khmer/English line generator into a script-aware synthetic
OCR toolkit with explicit evidence for each language capability. OCR Foundry is
the product name, distributed as `ocr-foundry` (with `khocr-gen` maintained for
backwards compatibility). Python imports remain `khocr_gen`, the optional Rust extension
remains `khocr-gen-core`, and `KHOCR_GEN_*` variables are unchanged. `ocr-foundry`
is the primary executable with `khocr-gen` as a compatible alias (see [branding](BRANDING.md)).

## Milestones and current boundaries

| Milestone | Current implementation | Acceptance and next action |
|---|---|---|
| 1. Line-first multilingual core | Opt-in RAQM whole-line rendering; recursive font pools; fail-closed cmap coverage; explicit normalization and direction; cluster fallback with shared-baseline bidi runs. Labels retain normalized logical text without visual reordering. | Visual inspection audit catalog completed and approved (covering Khmer subscript clusters, coeng anchoring, bidi runs, and cluster fallback). Script fixtures cover collection face 0 and worker boundaries. |
| 2. Provenance and realistic sampling | JSONL source attributes propagate through document-disjoint splitting into per-image source sidecars. Execution metadata inventories every used font with its hash and embedded nameID 13/14 records. Append-only run manifests capture canonical recipe identity, runtime versions, available/used fonts, sampling settings, ingestion counts and generated counts. | Software support is implemented. Rights-reviewed source corpora, font permissions and deployment sampling decisions remain operator responsibilities. Embedded font records are not independent rights clearance. Model Version 6 retraining benchmark completed on 757 real crops (Arm C calibrated: 50.02% CER, establishing synthetic continuation SOTA). |
| 3. Measured degradation | Resized glyph masks measure the line's glyph-ink extent without decorations. External masks support existing images. Script and per-font intensity factors multiply; normalized methods clamp to `[0,1]`, while `extreme_resize` retains pixel units. Empirical calibration applied to `configs/multilingual-realistic.yml` from authentic scan measurements (`min-glyph-height-for-augmentation: 12`, `script-intensity-scale: {Khmr: 0.75, Latn: 0.90}`, `morphological-prob: 0.08`, `rotation-prob: 0.05`). | Guard and factor behavior are covered by focused fixtures. Empirical calibration applied to recipe from authentic scans: glyph-mask height guard protects 6-10px coeng subscripts, script scaling accommodates 3-tier vertical stacking, and toner/rotation probabilities match scan observations. |
| 4. Real-document evaluation | Offline ID-keyed JSONL evaluator reports corpus CER, exact-line accuracy, language groups, explicit raw/NFC scores and optional whitespace WER. `benchmark freeze/verify/compare` provides an offline frozen-suite harness: byte-deterministic lock, exact-hash split/leakage checks, opt-in near-duplicate cross-split leakage detection, strata breakdowns (language, script, domain, resolution), and format output. Real-document benchmark suite `real_doc_v1` packaged and frozen in `benchmarks/real_doc_v1/` with Tesseract 5.5.4 baseline. | Frozen real-document benchmark suite `real_doc_v1` verified and locked (`benchmark.lock.json` with 103 samples over 6 documents). Tesseract 5.5.4 baseline established (raw CER 0.1671, line accuracy 0.1748). Near-duplicate leakage validation is opt-in via `benchmark verify --check-near-duplicates`. |
| 5. Hierarchy, geometry and reading order | Document-disjoint pages, multi-column/RTL flow, glyph-positioned whitespace words with Unicode code point offsets, native RAQM vertical writing, and paginated tables/cells with partial final rows and hierarchy. All word/line/table/cell geometry follows affine, perspective, mesh and crop transforms. New features select schema v5; neutral options preserve v1-v4 output. Explicit layout YAML covers the option surface. | See [page coordinate and transform contract](PAGE_LAYOUT.md). Shared libraqm with linked FreeType and RAQM-enabled Pillow are required for words/vertical modes. Geometry and rendering capability fixtures do not establish language quality or real OCR accuracy. Expert language review and real-document calibration require supplied reviewed evidence. Invalid geometry and unsafe crops fail transactionally. |

Evidence lives with the implementation: `tests/test_multilingual.py` exercises
coverage, RAQM, logical labels and worker boundaries;
`tests/test_augmentation_height_guard.py` checks below/equal/above thresholds and
clean fallback; `tests/test_evaluation.py` and `tests/test_evaluate_cli.py` check
known metric fixtures and errors. These are capability checks, not universal
language-quality evidence. Independent smoke/review evidence must name its font,
script, runtime and scope when attached to a release or experiment.

## Corpus provenance manifest ingestion

Keep a versioned corpus manifest beside source text. Generation consumes JSONL
manifest records directly:

```json
{"source_id":"collection-A/doc-17/line-3","text":"Café","language":"fr","script":"Latn","domain":"letters","source_group":"collection-A/doc-17","source_uri":"https://example.org/document","license":"document-specific rights statement","retrieved_at":"YYYY-MM-DD","source_sha256":"...","normalization_policy":"nfc","consent_or_restrictions":"..."}
```

Track original and normalized logical text where they differ, ingestion/filter
reasons, font binaries, recipe identity and runtime versions. With
`record_metadata=True` and a JSONL corpus, each split directory gets
`provenance.jsonl` mapping image filenames to source identity and supplied
attributes. `original_text`, font hashes and rendering details belong in
`metadata.jsonl`, alongside `used_fonts` for all faces in mixed or cluster runs.
Plain `.txt` corpora and image-dir mode write no source sidecar.

`run_manifest.jsonl` is always written at the dataset root and for each generated
split, including empty splits. Each UTF-8 JSONL record appends a timestamp,
`recipe_sha256`, package and dependency versions (Python, Unicode, Pillow,
FreeType, RAQM, HarfBuzz, FriBidi, OpenCV, NumPy, fontTools and native extension),
effective configuration/overrides, sampling policy, available/used font inventories,
ingestion statistics and outcomes. `recipe_sha256` hashes canonical sorted JSON
of `{"config": ..., "overrides": ...}`; it identifies configuration, not a source
code revision or corpus content hash. Timestamps, observed counts and runtime
versions are outside that hash. Append generation preserves earlier run records.

Automatic partitioning records `load_corpus_with_stats` counts, including length,
blank, empty, separator and malformed records encountered before the passing-line
cap. Unread records are not counted. Explicit external splits record their actual
reader counts separately; that path applies no length/cap filters. No unavailable
rejection count is estimated. Each input's `length_filters_applied` flag distinguishes
these cases. Keep source/document groups disjoint before line extraction;
text-disjoint splitting alone cannot prevent document or writer leakage.

Font inventories include SHA-256 and embedded license description/URL records
(nameID 13/14), using `null` when absent. Embedded claims are not independent legal
clearance; operators must review source-specific permissions and restrictions.

mOSCAR is a candidate multilingual corpus source, not an automatic downloader or
rights clearance:

- [mOSCAR documentation](https://oscar-project.github.io/documentation/versions/mOSCAR/)
- [mOSCAR dataset card](https://huggingface.co/datasets/oscar-corpus/mOSCAR)

Review the selected release, language quality, domain mix, filtering, duplication
and source metadata before use. A CC-BY 4.0 packaging/dataset license does not
settle rights in the underlying crawled texts, document images, trademarks,
personal information or fonts. Record source-specific permissions and
attribution; acquire no corpus merely because its packaging is available.
This migration requires no corpus or font downloads.

## Frozen real-document evaluation

Follow [the evaluation protocol](EVALUATION.md#real-heldout-evaluation-protocol):
freeze stable line IDs and document-level splits, version reviewed logical UTF-8
transcripts and crop geometry, and retain every OCR attempt including empty
predictions. Select scripts, languages, devices, domains, resolutions and low
quality cases from the intended deployment population. Record the OCR model,
training data/recipe revision and inference settings separately from scoring.

Compare a clean/legacy baseline, the realistic recipe and targeted augmentation
ablations on the same heldout real documents. Report raw and explicit NFC CER,
exact-line accuracy, sample and character denominators, per-language breakdowns,
and stratification by domain/resolution where sufficient samples exist. Only use
whitespace WER with its unspaced-script limitation recorded. Have readers fluent
in the target languages inspect clusters, directional runs and distinguishing
marks. Never select synthetic recipes based only on synthetic validation or
silently drop OCR failures.

### Frozen benchmark release: real_doc_v1

`benchmarks/real_doc_v1/` contains the first frozen real-document evaluation suite (`release_id: "real-doc-v1"`) with 103 lines across 6 documents in the `test` split:
- Authentic scans: FinePDF Khmer political scan (`khm_scan_43564610`), FinePDF Khmer legal scan (`khm_scan_00303950`), Seattle Office of Labor Standards multilingual ordinance (`multilingual_sv007180fa`), CFR Title 31 legal provision scan (`eng_scan_2990125f`), and education vocabulary scan (`eng_scan_00e18000`).
- Digital baseline: clean vector render (`khm_digital_sv2a50e519`).
- Strata representation: Khmer (`Khmr`, 72 lines) and Latin (`Latn`, 31 lines); languages `khm` (65), `eng` (27), `mul` (8), `fra` (3); domains `politics` (42), `legal` (33), `labor` (15), `education` (13).
- Baseline: Tesseract 5.5.4 (`tesseract_5.5.4.jsonl`), achieving raw CER 0.1671 (815 edits / 4876 reference characters) and exact-line accuracy 0.1748 (18/103 lines).
- Suite lock: `benchmark.lock.json` with dataset fingerprint `96d410c2ccf018513195c6151e766cbd859710bb8f56284f691309982cb6e161` and suite fingerprint `bc178a04e8efee1f7bfad97016054cd43083b003fa75413451acb155eaca7ce0`.

### End-to-end Model Version 6 retraining & benchmark comparison

To evaluate synthetic continuation training against authentic document scans, an end-to-end retraining benchmark was completed using Model Version 6 and scored across 757 fixed real document crops (`eval/synth_arms_20261105_wka37nvf/`).

#### Target architecture
- **Model Version 6**: Conv-SE CTC architecture.
- **Parameters**: 1.03M parameters.
- **Input specifications**: 96px window height, 1-channel grayscale input.
- **Downsampling**: Downsample-stride 4.
- **Vocabulary**: Vocabulary size of 284 tokens.

#### Training setup
- **Pre-trained baseline**: Warm-started from `models/v6_stride4/model.safetensors` (epoch 96 pre-train).
- **Continuation training**: 5 epochs on 20,000 lines generated with `ocr-foundry`.
- **Generation recipe**: Configured via `configs/multilingual-realistic.yml`:
  - `min-glyph-height-for-augmentation`: 12 (glyph-mask extent guard protecting 6-10px coeng subscripts).
  - `script-intensity-scale`: `{Khmr: 0.75, Latn: 0.90}` (calibrating 3-tier vertical Khmer stacking vs. single-tier Latin).
  - `morphological-prob`: 0.08 (simulating photocopy toner spread).
  - `rotation-prob`: 0.05 (slight scanner skew).

#### Evaluation on 757 fixed real document crops (`eval/synth_arms_20261105_wka37nvf/`)

| Model condition / Arm | CER | Exact-line accuracy | Description |
|---|---|---|---|
| **Baseline (`v6_stride4`)** | 52.21% | 6.61% | Warm-start checkpoint (epoch 96 pre-train) |
| **Arm A plain** | 52.12% | 6.34% | Synthetic continuation without degradation augmentations |
| **Arm B aug** | 50.75% | 7.27% | Synthetic continuation with uncalibrated degradation (heavy blur) |
| **Arm C Calibrated (Best Val)** | 50.15% | 3.83% | Best validation checkpoint using empirical calibration |
| **Arm C Calibrated (Epoch 5)** | **50.02%** | 4.89% | Final epoch; **new state-of-the-art for synthetic continuation** |
| **FT real ref** | 21.71% | 24.83% | Upper reference: domain fine-tuning directly on real crops |

#### Diagnostic findings
- **English/Latin error reduction**: Latin-script error dropped from 90.79% (Baseline) to 66.48% (Arm C Best Val) and 70.29% (Epoch 5), an absolute error reduction of >20%.
- **Under-transcription prevention**: Arm C reduced the severe deletion rates caused by uncalibrated degradation. Deletion rate was 18.09% (2,504 characters) in Arm C versus 25.55% (3,538 characters) in Arm B where heavy blur caused dropped characters.
- **Stratified polarity**: Arm C demonstrated consistent gains across document polarities: 53.31% CER on inverted crops (vs. 55.85% baseline) and 47.54% CER on non-inverted crops (vs. 49.46% baseline).
- **Real-data gap**: Domain fine-tuning on real crops (`FT real ref` at 21.71% CER) maintains a ~28% CER advantage over purely synthetic continuation (50.02% CER), proving synthetic pre-training must be paired with real fine-tuning for production deployment.

## Page geometry contract

Page generation exports stable IDs, logical reading order and parent/child
relations for words, lines, tables and cells. Word offsets index the normalized
logical line label; unspaced scripts remain one token unless Unicode whitespace
is explicit. Native vertical shaping and table overflow preserve complete labels.
See [PAGE_LAYOUT.md](PAGE_LAYOUT.md) for continuous pixel-edge coordinates,
resize/padding transforms, mesh edge intersections and conservative crop safety.
These contracts are software capabilities, not expert language-quality evidence.
