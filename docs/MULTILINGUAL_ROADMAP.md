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
| 1. Line-first multilingual core | Opt-in RAQM horizontal whole-line rendering; recursive named font pools; shared fail-closed cmap policy; explicit normalization and direction; logical labels; serial/worker propagation | Fixtures cover several scripts and collection face 0. Grow the [capability matrix](MULTILINGUAL.md#validation-scope) with expert-reviewed samples. Whole-line single-font only; stage cluster-aware fallback and mixed bidi decoration separately. |
| 2. Provenance and realistic sampling | Separate realistic recipe disables rare oversampling and foreground crops, includes clean samples, preserves complete filtered lines; metadata records font, language and augmentation decision; per-split `provenance.jsonl` sidecar maps generated image filenames to `source_id`/`source_group`/`language` from the JSONL manifest | **Done**: JSONL corpus manifest ingestion (`text`, optional `source_id`/`source_group`/`language`, `doc_id` alias), document-disjoint splitting by `source_group`, and `source_id`/`source_group` propagated into `metadata.jsonl`; `provenance.jsonl` is now written per split (train/val/test) when `record_metadata=True` and the source is a JSONL corpus — rows map `image` -> filename plus `source_id`, `source_group`, `language`, and `split`; plain `.txt` corpora and image-dir mode write no `provenance.jsonl`, zero-image JSONL splits write an empty one, and `metadata.jsonl` format is unchanged. Curate licensed deployment corpora and fonts next. |
| 3. Measured degradation | Opt-in minimum line-ink height after resizing filters destructive methods before sampling and application; unknown height blocks them; clean fallback | Height is not smallest-glyph size or readability certification. Carry actual glyph masks through decorations and external-image paths; calibrate intensities per script/font using OCR and visual checks. |
| 4. Real-document evaluation | Offline ID-keyed JSONL evaluator reports corpus CER, exact-line accuracy, language groups, explicit raw/NFC scores and optional whitespace WER. `benchmark freeze/verify/compare` adds an offline frozen-suite harness: byte-deterministic lock, exact-hash split/leakage checks, failed attempts kept in fixed denominators, run metadata limited to 32 nesting levels ([details](EVALUATION.md#frozen-benchmark-suites)) | Freeze a rights-reviewed real-document test set and OCR predictions. Record denominators and failed attempts. The harness runs no OCR and decodes no images; no real OCR benchmark result is claimed, and fixture suites do not establish OCR quality. Near-duplicate and template leakage still need manual review. |
| 5. Hierarchy, geometry and reading order | `layout` composes document-disjoint pages with multi-column/RTL flow, optional ink baseline/polygon and block/line-span hierarchy (v1/v2). Fixed page scale, expanded rotation and conservative crop move pixels and all geometry together (v3), preserving logical order, labels and IDs; exports record the affine matrix and operation provenance. Opt-in v4 adds perspective, a bounded seeded piecewise-affine elastic mesh and pointwise contrast/noise, with annotations transformed exactly and mesh/crop safety checks. No-transform v1/v2 bytes stay unchanged. | See [page coordinate and transform contract](PAGE_LAYOUT.md). Flips, transform sampling ranges, word geometry, tables and vertical layout remain outside this phase. The v4 effects are checked on synthetic fixtures only: nothing is validated on real documents or across languages, and no real OCR benchmark results exist. Crops reject loss of full line canvases or nonwhite pixels. Exports are transactional (staged, then published by one rename), so a failed or zero-page run publishes nothing; crash and power-loss recovery are outside that guarantee. |

Evidence lives with the implementation: `tests/test_multilingual.py` exercises
coverage, RAQM, logical labels and worker boundaries;
`tests/test_augmentation_height_guard.py` checks below/equal/above thresholds and
clean fallback; `tests/test_evaluation.py` and `tests/test_evaluate_cli.py` check
known metric fixtures and errors. These are capability checks, not universal
language-quality evidence. Independent smoke/review evidence must name its font,
script, runtime and scope when attached to a release or experiment.

## Corpus provenance contract to establish

Keep a versioned corpus manifest beside source text. The following is a proposed
curation contract, **not an input format currently consumed by generation**:

```json
{"source_id":"collection-A/doc-17/line-3","text":"Café","language":"fr","script":"Latn","domain":"letters","source_group":"collection-A/doc-17","source_uri":"https://example.org/document","license":"document-specific rights statement","retrieved_at":"YYYY-MM-DD","source_sha256":"...","normalization_policy":"nfc","consent_or_restrictions":"..."}
```

Track original and normalized text where they differ, removal/filter reasons,
font file hashes and licenses, recipe revision, generator/runtime versions and
sampling policy. Avoid storing personal data without a documented basis. Keep
source/document groups disjoint before line extraction; text-disjoint splitting
alone cannot prevent document, writer or near-duplicate leakage. Generated image
IDs now carry original source IDs: with `record_metadata=True` and a JSONL
corpus, each split directory gets a `provenance.jsonl` sidecar mapping
`image` -> filename plus `source_id`, `source_group`, `language`, and `split`
(see `tests/test_provenance.py`). Plain `.txt` corpora write none;
`metadata.jsonl` remains additive with its font/language/augmentation fields
plus `source_id`/`source_group`, a useful foundation rather than a complete
provenance manifest. The manifest contract below stays a curation target, not
an input format consumed by generation.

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

## Geometry decision before page work

Do not infer page boxes from a line canvas height or fabricate reading order from
label file order. Future page generation must preserve a document hierarchy with
stable IDs, parent/child relations, polygons and baseline coordinates tied to the
actual layout. Define coordinate spaces and transformation rules for every
resize, warp and crop. Reading order needs explicit relations and validation for
RTL/LTR mixtures, columns, tables and vertical scripts. Ground-truth exports can
follow only after rendering and augmentation propagate these annotations and
check semantic consistency.
