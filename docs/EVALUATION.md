# Offline OCR evaluation

`khocr_gen.evaluation.evaluate_files()` scores supplied reference transcripts and
OCR predictions offline. It uses only the Python standard library, downloads
nothing, and has no model dependency. It does not run recognition or invent an OCR
benchmark. Supply real heldout line crops, their reviewed transcripts, and the
predictions from the OCR system being evaluated.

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
from khocr_gen.evaluation import evaluate_files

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
khocr-gen evaluate --reference reference.jsonl --predictions predictions.jsonl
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
benchmark result. No model or real benchmark has been evaluated by this change.
