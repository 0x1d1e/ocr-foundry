# Offline OCR evaluation

`ocr_foundry.evaluation.evaluate_files()` scores supplied reference transcripts and
OCR predictions offline. It uses only the Python standard library, downloads
nothing, and has no model dependency. It does not run recognition or invent an OCR
benchmark. Supply real heldout line crops, their reviewed transcripts, and the
predictions from the OCR system being evaluated.

For the Stage 1 annotation specification, ground-truth transcription rules,
whole-line exclusion/subcrop policy, and heldout pilot criteria, see
[EVALUATION_SPEC.md](EVALUATION_SPEC.md).
For per-script/complexity diagnostic axes, font taxonomy, degradation tiers, and
CTC feasibility screening, see [DIAGNOSTICS_SPEC.md](DIAGNOSTICS_SPEC.md).
For offline region matching, reading-order agreement, and structure-only table
scoring (`ocr_foundry.layout_eval`), see [LAYOUT_EVAL_SPEC.md](LAYOUT_EVAL_SPEC.md).

## Input contract

Both files are UTF-8 JSONL: one JSON object per physical line, with a nonempty
string `id` and a string `text`. IDs are explicit stable sample identifiers, not
row positions; file order may differ. IDs are matched exactly, without stripping
or Unicode normalization. Empty text is allowed; missing text is an error. Encode
any newline inside text as JSON `\n`. Blank physical lines are errors.

Reference records can include a `metadata` object. Its optional nonempty string
`language` supplies the report group; missing language defaults to `und`
(undetermined). Other metadata is retained in your source manifest but ignored by
the scorer. Prediction metadata is ignored, including any language claim. There
is no automatic language detection or script inference. Assign mixed lines a
frozen, documented label such as `km-en` rather than changing the policy between
experiments.

Example reference records (illustrative fixtures, not benchmark data):

```jsonl
{"id":"doc-001/line-01","text":"សួស្តី","metadata":{"language":"km","script":"Khmr","domain":"forms","source_group":"collection-A"}}
{"id":"doc-002/line-01","text":"Café","metadata":{"language":"fr","script":"Latn","domain":"letters","source_group":"collection-B"}}
```

Matching prediction records:

```jsonl
{"id":"doc-002/line-01","text":"Cafe"}
{"id":"doc-001/line-01","text":"សួស្តី"}
```

Both files must contain at least one record and exactly the same ID set.
Duplicate IDs in either file, missing/extra IDs, malformed JSON, invalid UTF-8,
unpaired Unicode surrogates, and malformed required field types fail explicitly.
A present reference `metadata` must be an object; a present `metadata.language`
must be a nonempty string. File access failures raise `OSError`; invalid content,
options, or pairing raise `ValueError`. No partial score is returned.

A failed OCR attempt must still have an explicit prediction record with the same
ID and `text: ""`. That counts deletions against a nonempty reference. Never omit
failed samples or substitute their reference text. An entirely absent prediction
file/corpus is an error, never a perfect score.

## API and CLI integration

```python
import json
from ocr_foundry.evaluation import evaluate_files

report = evaluate_files(
    "/tmp/reference.jsonl",
    "/tmp/prediction.jsonl",
    normalization="NFC",          # default: "none"; supported: "none", "NFC"
    word_tokenization=None,        # opt in with "whitespace" only
)
print(json.dumps(report, ensure_ascii=False, allow_nan=False, indent=2))
```

Paths may be strings or `os.PathLike` objects. The function returns a
JSON-serializable dictionary and performs no writes or printing. All supplied
options are explicit: lowercase `nfc`, compatibility normalization, and implicit
word segmentation are unsupported.

The installed CLI emits the report as JSON to stdout and returns zero on success:

```bash
ocr-foundry evaluate --reference reference.jsonl --predictions predictions.jsonl
ocr-foundry evaluate --reference reference.jsonl --predictions predictions.jsonl \
  --normalization NFC --word-tokenization whitespace
```

`--normalization {none,NFC}` defaults to `none`; `--word-tokenization whitespace`
is optional. Invalid input/options or file access failures print `error: ...` to
stderr and return status 2 with no partial JSON. Evaluation does not load generation
YAML, fonts, image libraries or an OCR model.

## Metric semantics

Reports contain `schema_version: 1`, the selected `normalization`,
`word_tokenization`, Python's Unicode database version (`unicode_version`), and
`raw`. Selecting NFC adds a separate `normalized` report; it never overwrites raw
metrics. Both reports contain `overall` and a `by_language` mapping built only
from reference metadata. Each metric block includes sample count, exact line
count, empty reference line count, edit totals, reference totals, and rates.

- **CER** is the sum of unit-cost Levenshtein character edit distances over all
  paired lines divided by the sum of reference character counts. It is a corpus
  ratio, not a mean of per-line CERs. Insertions, deletions, and substitutions each
  cost one. Errors are aligned within each line, never across line boundaries.
- A character is a **Unicode logical codepoint** in Python's string order, not a
  rendered glyph, grapheme cluster, visual order unit, or UTF-8 byte. Khmer
  combining signs and other combining codepoints are counted individually.
  For example, raw `é` versus `é` has two edits over two reference
  codepoints; NFC makes this pair equal with one reference codepoint.
- **Exact-line accuracy** (`line_accuracy`) is the fraction of paired lines with
  identical strings under that report's normalization. Raw mode preserves all
  whitespace, case, punctuation, zero-width characters, and combining sequences.
  NFC applies only `unicodedata.normalize("NFC", text)` to both sides. It does not
  invoke the generation normalizer, strip spaces, case-fold, remove controls, or
  perform compatibility normalization.
- **WER** is omitted unless `word_tokenization="whitespace"` is explicitly
  selected. It uses Python `str.split()` (Unicode whitespace, runs collapsed) and
  the same corpus edit-total/reference-total ratio over those tokens. It is not
  linguistic word segmentation. Unspaced Khmer, Chinese, Japanese, and Thai text
  can become a single token; these scores cannot be compared as word-level
  linguistic quality across scripts. Record this limitation beside every WER
  result. Exact-line accuracy and CER still preserve whitespace differences.
- Empty reference strings are deliberate: predictions against them contribute
  insertion errors; empty/empty pairs are exact matches. Their reference length
  is zero. A corpus or language group with **zero reference characters** gets
  `cer: null`, even for empty/empty matches; its counts and line accuracy remain
  visible. WER likewise returns `null` when there are zero reference tokens,
  including whitespace-only references. Empty reference insertions still enter
  corpus numerators when other lines provide a denominator. CER/WER may exceed
  1; rates are never clamped. No NaN, infinity, or artificial zero rate represents
  an undefined denominator.

For example, one correct ten-codepoint line and one single-codepoint deletion
produce CER `1/11`, not `(0 + 1)/2`. Include denominators and line counts beside
rates, especially when comparing small language groups.

## Real heldout evaluation protocol

1. **Define the intended population.** Choose actual deployment scripts,
   languages, domains, capture devices, resolutions, and document types. Acquire
   real documents and line crops with permission. Keep a provenance manifest
   linking each stable sample ID to its original source, document, crop bounds,
   language/script/domain labels, and annotation policy. Preserve privacy and
   licensing constraints in the source record.
2. **Isolate sources before cropping or tuning.** Assign whole documents and
   related source groups to train, development, or heldout partitions. Keep
   repeated templates, rescans, duplicate pages, revisions, writers, and other
   correlated source material together according to the leakage risks of the
   deployment. Do not randomly split neighboring lines from the same document.
   Check hashes and near-duplicates across partitions. Document the chosen
   document/template/source-group isolation policy and any unavoidable overlap.
3. **Freeze the evaluation release.** Review reference text against each real
   crop with a written transcription policy; adjudicate ambiguous marks and
   declare exclusion criteria before scoring. Freeze crop bytes, reference
   JSONL, source-group manifest, licenses/provenance, checksums, and a versioned
   release identifier. Predeclare raw/NFC reporting and any WER tokenization.
   Keep heldout references out of model training, synthetic corpus construction,
   augmentation selection, and hyperparameter tuning. Use development data for
   iteration; reusing heldout outcomes for tuning changes their status.
4. **Run the recognizer externally.** Freeze model weights/version, training
   data version, preprocessing, decoder settings, environment, and relevant
   seeds. Feed the frozen real line crops to that recognizer; export one
   prediction per stable ID, preserving failures as empty strings. Keep its
   prediction file and checksum. This scorer consumes text files only, so record
   this external execution evidence separately.
5. **Score and report coverage honestly.** Archive raw and selected normalized
   reports, scorer commit, Python/Unicode versions, options, input checksums,
   sample counts, exclusions, and all error denominators. Report overall and
   per-language results. Also report per-script and per-domain strata by making
   matching reference/prediction subsets from the frozen manifest and running
   the same scorer on each nonempty stratum; do not infer script/domain from the
   hypothesis or silently drop failed recognition. This API groups by language
   only. Include intersections where useful, small-group limitations, and
   source/document coverage so a large easy stratum cannot hide regressions.
6. **Compare fixed conditions.** Compare candidates on the identical frozen
   crops, transcripts, grouping policy, and scoring options. For uncertainty
   estimates, resample independent document/source groups rather than correlated
   lines using a separately documented analysis. Inspect errors by script and
   domain before attributing a change to multilingual synthetic training.

Generation's synthetic `--test-file` is a corpus used to render synthetic test
images. It is useful for generation checks but does not establish recognition
quality on real heldout documents. Synthetic splits, scorer fixture tests, and
successful scoring of supplied predictions are not evidence of a real OCR
benchmark result without heldout authentic data.

### Separately reported experiment: Model Version 6 (757 crops)

The [multilingual roadmap](MULTILINGUAL_ROADMAP.md#end-to-end-model-version-6-retraining--benchmark-comparison)
records aggregate results from a separate Model Version 6 continuation-training
experiment on 757 fixed real-document crops. The pretrained checkpoint was its
baseline; plain, uncalibrated and calibrated synthetic continuation arms and a
real-data fine-tuning reference were compared on that cohort. Calibrated Arm C
reported 50.02% CER at epoch 5 versus 52.21% for the pretrained baseline.
Those crops, predictions and model checkpoints are not tracked here. This is
not the 103-line `real_doc_v1` suite, whose Tesseract baseline uses different
references. Do not compare the two CERs as if they shared an evaluation set.

## Frozen benchmark suites

`ocr-foundry benchmark` (module `ocr_foundry.benchmark`) wraps the scorer above
with a verifiable suite. It uses only the standard library, runs no OCR, decodes
no images and downloads nothing; source and crop files are hashed as opaque
bytes. The tracked `benchmarks/real_doc_v1/` release has 103 reference lines
from six declared documents (one is a digital vector render) and a Tesseract
5.5.4 baseline prediction file. Its `sources/*.txt` files are descriptors and
its `crops/*.png` files contain small text placeholders, **not scan images**.
The lock verifies these bytes and scores the tracked predictions; it does not
verify document provenance, OCR execution or the reported origin of the text.
`data_kind: real_document` is a manifest declaration, not proof that real
images ship. To rerun recognition or evaluate another model, supply
rights-reviewed real crops and predictions from an external OCR system; freeze
a new suite after updating its manifest and assets. `data_kind: fixture` suites
exercise the harness; every `compare` report carries an `evidence_note` about
the declared kind.

```bash
ocr-foundry benchmark freeze  --manifest suite/manifest.json [--lock NAME.json]
ocr-foundry benchmark verify  --lock suite/benchmark.lock.json
ocr-foundry benchmark compare --lock suite/benchmark.lock.json \
  [--split test ...] [--baseline NAME] [--normalization NFC] [--word-tokenization whitespace] \
  [--format {text,json,markdown}] \
  [--bootstrap-replicates N] [--bootstrap-seed SEED] \
  [--bootstrap-cluster {source_group,document}] [--bootstrap-confidence CONF]
```
The lock is written directly beside the manifest (default `benchmark.lock.json`);
`--lock` is a bare file name, and a nested name such as `locks/x.json` is rejected
before anything is written because `verify` treats the lock's directory as the suite
root.

`verify` and `compare` also accept `--expect-dataset-fingerprint` and
`--expect-suite-fingerprint` to pin an exact release. Failures print `error: ...` to
stderr and exit 2 with nothing on stdout; `freeze` writes no lock on failure.

From the repository root, check and score the tracked baseline without changing
the lock:

```bash
ocr-foundry benchmark verify --lock benchmarks/real_doc_v1/benchmark.lock.json
ocr-foundry benchmark compare --lock benchmarks/real_doc_v1/benchmark.lock.json \
  --baseline tesseract-5.5.4 --format markdown
```

To reproduce the freeze operation from the repository root, use an unused
temporary path and delete `benchmark.lock.json` **only in the copy**:

```bash
cp -a benchmarks/real_doc_v1 /tmp/real_doc_v1
rm /tmp/real_doc_v1/benchmark.lock.json
ocr-foundry benchmark freeze --manifest /tmp/real_doc_v1/manifest.json
ocr-foundry benchmark verify --lock /tmp/real_doc_v1/benchmark.lock.json
```

`freeze` rejects an existing lock, including the tracked one. The suite's
fingerprints are documented in the [roadmap](MULTILINGUAL_ROADMAP.md#frozen-benchmark-release-real_doc_v1).

### Environment-specific local suites (outside git)

A separate audit of external corpora and generated evaluation artifacts held
outside version control under `/nixcord/data/ocr/` is documented in
[LOCAL_CORPUS_AUDIT.md](LOCAL_CORPUS_AUDIT.md). No dataset bytes, images, PDFs,
or model weights from that local root are committed to this repository.

Current status of local artifacts (all updates finished and lock-verified
2026-11-15; scores are agreement against non-human-verified references, and
timings are informal local CPU runs, not `cpu-profile/1.0`):

- `holdout-line-v1` is archived and superseded (`reports/holdout-line-v1-CORRECTIONS.md`);
  do not cite it as an ordinary baseline.
- `holdout-line-v2` (2,917 lines, 86 documents, 97 pages) is frozen under a
  verified `strict-image-v1` lock; its sole run `tesseract-fixed` (fixed
  `khm+eng`, `psm 7`) scores CER 0.452674 with 95% source-group bootstrap CI
  [0.441112, 0.463286] (2,000 replicates, seed 0, 86 PDF clusters) and line
  accuracy 0.007542. Labels remain unverified PDF text-layer extraction
  (`stage1_met: false`), and 80/86 retained PDFs overlap the local `datalab`
  training corpus by source SHA-256.
- `wild-scene-v1` (6,760 scene crops) carries the finished fixed-language
  baseline `tesseract-5.5.4-fixed-khm-eng` (CER 0.612680, line accuracy
  0.174704) plus the reference-derived `tesseract-5.5.4-oracle-language` run
  preserved as a diagnostic ablation (CER 0.582089), never a deployment
  baseline. Its bootstrap spans only three aggregate collection clusters and
  carries that explicit limitation.
- `sala-gold-v1` (100 whole-page references, 55 books) and
  `sala-multifont-v1` (393 pages, 10 fonts) each hold one finished
  `tesseract-5.5.4-khm-eng-psm3` run: CER 0.236897 (CI [0.185427, 0.292517],
  55 book clusters; page-level exact accuracy 0.0) and CER 0.283631
  (bootstrap intentionally disabled: font groups are diagnostic, not
  independent documents). All 55 gold-test books also appear in the upstream
  train split; test-page model exposure is unknown.
- Identity `self` echo runs are contract smoke checks only, never model
  baselines or improvement deltas; they have been removed from every active
  local suite manifest and lock.
- `layout-holdout-v1` is a documentation-only inventory (`frozen: false`); its
  stored-output Marker diagnostic (`reports/marker-layout-baseline.json`) reflects
  machine-label agreement (`source=llm`, `reviewed=false`), not human accuracy.
- `real-tables-v1` is packaged and hash/grid-verified (`status: PASS`, no
  learned baseline); the reproduced compendium/table figures are parser and
  grid checks, not model scores, and `teds-struct-token/1.0` in
  `ocr_foundry.layout_eval` is a flat-token structure approximation, not
  Zhang-Shasha full or content TEDS ([LAYOUT_EVAL_SPEC.md](LAYOUT_EVAL_SPEC.md)).

When `/nixcord/data/ocr/` is present, reproduce verification and scoring on the
verified local frozen suites from the repository root:

```bash
uv run ocr-foundry benchmark verify \
  --lock /nixcord/data/ocr/benchmarks/holdout-line-v2/benchmark.lock.json \
  --expect-dataset-fingerprint 6f6057cb77e760cf75c922dd2f2eec0e7cdf39a35dab5c879fff286881ca5da3 \
  --expect-suite-fingerprint b90aeb3019f87d1ff37c7047cce54e2324c87139cbd7b2c7ad4a2f09e247372e
uv run ocr-foundry benchmark compare \
  --lock /nixcord/data/ocr/benchmarks/holdout-line-v2/benchmark.lock.json \
  --baseline tesseract-fixed --format json \
  --bootstrap-replicates 2000 --bootstrap-seed 0 --bootstrap-cluster source_group
uv run ocr-foundry benchmark verify \
  --lock /nixcord/data/ocr/benchmarks/wild-scene-v1/benchmark.lock.json \
  --expect-dataset-fingerprint d10c742c0aa858068d7047f1d853a7b018c774d0e710bd4be346e1432b125794 \
  --expect-suite-fingerprint ca32af80c87235cd4d9a7b635ba85d9752e1397cbe15678549f25a0d0f55ee58
uv run ocr-foundry benchmark verify \
  --lock /nixcord/data/ocr/benchmarks/sala-gold-v1/benchmark.lock.json \
  --expect-dataset-fingerprint 339160ba1d445274f9f29285975a7f2ffb8c593c58c60e4009a8ac9f22986c53 \
  --expect-suite-fingerprint 7a5e99fc7efa68a2498b131ab03bebebc042f8dd4f4d89114b70b5f4b90f2613
uv run ocr-foundry benchmark verify \
  --lock /nixcord/data/ocr/benchmarks/sala-multifont-v1/benchmark.lock.json \
  --expect-dataset-fingerprint 7f56eca4060873e62c9a74c1b5c5ea548ad8526b6eef1ddae009ed07508c9405 \
  --expect-suite-fingerprint aaaf3e8f79b7fa8121721793900e4ef3d73a869fc41d663f588e85cac4adc130
uv run python -I /nixcord/data/ocr/benchmarks/real-tables-v1/tools/build_package.py verify \
  --package /nixcord/data/ocr/benchmarks/real-tables-v1
```

The full artifact status table with every CER, confidence interval, wall time,
and fingerprint is in [LOCAL_CORPUS_AUDIT.md](LOCAL_CORPUS_AUDIT.md).

### Manifest and profiles

A suite manifest may specify an optional `profile`. Two profiles are supported:

1. **Legacy profile (`legacy-v1`, default when `profile` is omitted):** standard-library only.
   Files are hashed as opaque bytes; no images are decoded and no evidence closure is enforced.
   Specifying `profile: "legacy-v1"` normalizes to profile absence in the lock, producing
   byte-identical legacy locks.
2. **Strict profile (`strict-image-v1`):** requires `data_kind: "real_document"`, a top-level
   `evidence` object with seven relative path keys, declared document `pages` geometry, and
   reference `page_id` plus blank-crop metadata. Lazily loads Pillow to fully decode and
   validate every page image and line crop.

Strict validation is never inferred from suite names or `data_kind`; it requires explicit
`profile: "strict-image-v1"`.

#### Legacy manifest example

The manifest's directory is the suite root. Every path is a relative POSIX path
confined to that root (no absolute, `..`, backslash or drive paths; symlinks that
resolve outside are rejected). Unknown fields are errors.

```json
{
  "schema_version": 1,
  "release_id": "heldout-2026-01",
  "data_kind": "real_document",
  "references": "refs.jsonl",
  "documents": [
    {"id": "doc-001", "source_group": "collection-A", "split": "test",
     "source": "sources/doc-001.pdf",
     "provenance": "operator-declared: scanned 2025-11 from ...",
     "rights": "operator-declared: permission granted by ..."}
  ],
  "runs": [
    {"name": "baseline-v1", "role": "baseline", "predictions": "predictions/baseline-v1.jsonl",
     "metadata": {"model": "...", "checkpoint": "...", "training": "...",
                  "recipe": "...", "inference": "...", "seed": 1, "environment": "..."}}
  ]
}
```

- `data_kind` is `fixture` or `real_document`; `split` is `train`, `dev` or `test`;
  run `role` is `baseline`, `recipe` or `ablation`. Run names use letters, digits,
  `.`, `_`, `-` and are unique. `provenance`, `rights` and run `metadata` are
  operator-declared text that is recorded and hashed, never verified.
- Reference JSONL keeps `id`, `text` and `metadata`, with required
  `metadata.language`, `script`, `domain`, `document_id`, optional `metadata.resolution`
  (or fallback `dpi`, default `"unknown"`), and
  `metadata.crop = {"path": ..., "bounds": [x0, y0, x1, y1]}` (nonnegative integers,
  `x1 > x0`, `y1 > y0`). Each crop path is used once. Empty `text` is allowed.
- Prediction JSONL rows require `id`, `text` and `status` (`ok` or `failed`). A
  `failed` row needs a nonempty `reason` and empty `text`; `ok` rows have no
  `reason`. An `ok` row with empty text is a successful empty output and is counted
  separately from failures. Every run must cover exactly the reference IDs, so a
  failed attempt stays in the fixed denominator and is never omitted.

#### Strict profile manifest example (`strict-image-v1`)

```json
{
  "schema_version": 1,
  "profile": "strict-image-v1",
  "release_id": "heldout-strict-2026-01",
  "data_kind": "real_document",
  "references": "refs.jsonl",
  "evidence": {
    "annotation_policy": "evidence/annotation_policy.md",
    "annotations": "evidence/annotations.jsonl",
    "exclusions": "evidence/exclusions.jsonl",
    "rights": "evidence/rights.md",
    "lineage": "evidence/lineage.jsonl",
    "duplicate_audit": "evidence/duplicate_audit.json",
    "exposure": "evidence/exposure.json"
  },
  "documents": [
    {
      "id": "doc-001",
      "source_group": "collection-A",
      "split": "test",
      "source": "sources/doc-001.pdf",
      "provenance": "operator-declared: scanned 2025-11 ...",
      "rights": "operator-declared: permission granted by ...",
      "pages": [
        {"id": "p001", "image": "pages/doc-001-p001.png", "width": 2480, "height": 3508}
      ]
    }
  ],
  "runs": [
    {
      "name": "baseline-v1",
      "role": "baseline",
      "predictions": "predictions/baseline-v1.jsonl",
      "metadata": {"model": "m0", "seed": 1}
    }
  ]
}
```

Strict manifest rules:

- `profile` must be exactly `"strict-image-v1"`.
- `data_kind` must be `"real_document"`. `"fixture"` is rejected under the strict profile.
- `evidence` must contain exactly the seven required keys (`annotation_policy`, `annotations`,
  `exclusions`, `rights`, `lineage`, `duplicate_audit`, `exposure`). Each value is a relative
  suite path to an existing regular file.
- Each document requires a nonempty `pages` list of objects with `id`, `image`, `width`, and
  `height`. `id` is a nonempty string unique within the document; `image` is a suite-relative
  path unique across all pages in the suite; `width` and `height` are positive non-boolean
  integers.
- Strict references require `metadata.page_id` naming a declared page in that document.
- Strict references require `metadata.blank: true` if and only if `text` is empty (`""`).
  When `metadata.blank` is true, a nonempty string `metadata.blank_reason` is required.
  When `text` is nonempty, `metadata.blank` must be false (or omitted, defaulting to false)
  and `metadata.blank_reason` is forbidden.
- Extra JSONL fields in references and predictions remain ignored for backward compatibility,
  but strict validation inspects and validates `page_id`, `blank`, and `blank_reason`.

#### Strict image validation rules

Freeze and verify lazily import Pillow once via a cached helper. Both page and crop images are
fully loaded into memory via `Image.open(...).load()`.

- Undecodable, truncated, corrupted, or non-image files raise a contextual `ValueError`.
- Allowed image formats are exactly: `PNG`, `JPEG`, `TIFF`, `WEBP`, `BMP`.
- Allowed decoded modes are exactly: `1`, `L`, `LA`, `P`, `RGB`, `RGBA`.
- Decoded page pixel dimensions must equal declared page `width` and `height`.
- Each crop's decoded pixel width and height must equal bounds `x1 - x0` and `y1 - y0`.
- Crop bounds must lie within the declared page dimensions: `x0 >= 0`, `y0 >= 0`,
  `x1 <= page.width`, `y1 <= page.height`, with positive width (`x1 > x0`) and height (`y1 > y0`).

#### Evidence closure and limits

Under `strict-image-v1`, `freeze` hashes every evidence file using SHA-256 and records each
path and hash in `lock["evidence"]`. Document pages (with image hash and decoded metadata) and
crops (with decoded metadata, `page_id`, `blank`, and `blank_reason`) are stored in the lock
and bound into `dataset_fingerprint`. `verify` re-checks evidence hashes, page images, crop
images, and declared dimensions.

Explicit limits:

1. **Technical validity versus transcription truth:** decoding and dimension checks confirm
   that image bytes decode cleanly and geometry aligns with declared bounds. They do not verify
   that reference text accurately transcribes printed marks or that OCR predictions are genuine.
2. **Evidence hashing versus evidence truth:** SHA-256 evidence hashing confirms that the
   referenced policy, rights, lineage, and audit files have not changed since freeze. It does not
   certify that rights grants are legally sufficient or that lineage claims are factual.
3. **Legacy compatibility:** legacy locks remain byte-opaque hash closures without Pillow or
   image decoding. Existing legacy suites (including `benchmarks/real_doc_v1/`) verify and
   re-freeze byte-for-byte identically.
### Lock, closure and leakage

`freeze` validates and writes a sorted-key, byte-deterministic lock (never
overwriting an existing one) holding SHA256 of the reference file, each source, each
crop and each prediction file. It contains no absolute paths or timestamps, so a
suite directory can be copied anywhere and still verify. `dataset_fingerprint`
covers release, kind, references, documents and crops; `suite_fingerprint` adds the
runs. Adding a run keeps the dataset fingerprint and changes the suite fingerprint.

`verify` (run first by `compare`) parses the lock, rebuilds a fresh lock from the
files it names, and requires every field to match by value and JSON type (`1` is not
`1.0`; key order and whitespace are not significant, so a reformatted lock still
verifies). Any changed, missing or unreadable file in the frozen closure (references,
declared sources, reference crops, prediction files, and evidence/pages under
`strict-image-v1`), or any fingerprint mismatch fails verification. Only files the
lock names are checked: unrelated or unreferenced files in the suite directory are ignored.
It also enforces: unique document IDs, reference IDs,
run names and prediction paths; every reference names a declared document and every
document has references; a `source_group` lives in exactly one split; and no identical
source bytes or crop bytes appear in different splits.

Near-duplicate text checking is opt-in because it compares lines across splits.
Run `ocr-foundry benchmark verify --lock benchmark.lock.json --check-near-duplicates`
to reject cross-split near-duplicate lines using character trigram Jaccard similarity.
`--near-duplicate-threshold` sets the similarity threshold (default `0.8`).
Plain `verify`, `freeze`, and `compare` enforce exact byte leakage rules only.

### Compare

`compare` selects splits (default `test`) and scores every named run on the same
frozen references and options, using the scorer's metric code via
`evaluation.score_records`. Per run it reports `raw` (and `normalized` with NFC)
blocks for `overall`, `by_language`, `by_script`, `by_domain`, and `by_resolution`; each block has
`counts` (`attempted`, `succeeded`, `failed`, `empty_output`) beside the scorer's
`metrics` with their edit and reference denominators. Output format is selectable via
`--format {text,json,markdown}` (default `text`, emitting JSON); `markdown` emits a formatted
summary table with CER, line accuracy, and deltas via `format_comparison_markdown`. `deltas` hold candidate minus
counts; a delta whose either side is undefined (zero denominator) is `null`. The
baseline is `--baseline` or the single `baseline`-role run. The report also records
the lock hashes and fingerprints, per-run metadata, the sorted selection digest,
options, and Python, Unicode database and package versions. WER keeps the
whitespace-tokenization limitation described above.

#### Cluster bootstrap uncertainty

`compare` supports optional deterministic cluster bootstrap uncertainty estimation,
disabled by default (`--bootstrap-replicates 0`). When enabled, it computes percentile
confidence intervals for overall CER, exact-line accuracy, and candidate-minus-baseline
deltas on raw (and normalized when NFC is selected) views.

CLI flags:
- `--bootstrap-replicates N`: number of bootstrap resamples (default `0`, off; must be an integer $\ge 2$ when enabled).
- `--bootstrap-seed SEED`: random seed for deterministic cluster draws (non-boolean integer, default `0`).
- `--bootstrap-cluster {source_group,document}`: cluster unit for resampling (default `source_group`).
- `--bootstrap-confidence CONF`: confidence level in $(0, 1)$ (default `0.95` for 95% intervals).

Python API: pass `bootstrap={"replicates": int, "seed": int, "cluster": "source_group"|"document", "confidence": float}` to `compare()`.

Statistical details:
- **Resampling unit and cluster structure:** In each replicate, independent clusters are resampled **with replacement** (`source_group` by default; `document` when requested). Lines within a cluster are never resampled or partitioned.
- **Exact statistics:** Corpus CER is recomputed for each draw as $\sum \text{character\_edits} / \sum \text{reference\_characters}$ from per-line reference and prediction text. Exact-line accuracy is recomputed as $\text{exact\_lines} / \text{total\_samples}$.
- **Paired-draw rule for deltas:** A local deterministic RNG is seeded once per `compare` call, generating cluster draw indices independent of run order. For each replicate, candidate and baseline runs are evaluated on the exact same cluster draw, so candidate-minus-baseline deltas ($\Delta\text{CER} = \text{CER}_{\text{candidate}} - \text{CER}_{\text{baseline}}$, $\Delta\text{Acc} = \text{Acc}_{\text{candidate}} - \text{Acc}_{\text{baseline}}$) reflect paired differences across identical resampled line sets.
- **Percentile intervals:** Confidence intervals use empirical percentiles with linear interpolation (Type 7 / standard linear method) at $\alpha/2$ and $1 - \alpha/2$ (e.g. 2.5% and 97.5% for 95% confidence).
- **Zero-denominator handling:** Any bootstrap draw whose total reference characters sum to zero is excluded from CER intervals rather than fabricating zeros; the count of excluded draws is recorded under `zero_denominator_draws` alongside a counted warning in `warnings`.
- **Sparse clusters:** If fewer than 2 eligible clusters exist in the chosen splits, resampling is skipped; `uncertainty` reports null intervals (`lower: null`, `upper: null`), retains point estimates, and emits an explicit limitation `"insufficient_independent_clusters"`.
- **Scope and limitation:** This is a resampling analysis of the collected corpus and its cluster structure, **not population inference** to unseen external documents, unrepresented fonts, or unmeasured deployment distributions.
