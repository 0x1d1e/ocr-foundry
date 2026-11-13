# Evaluation and annotation specification

Policy ID/version: `printed-line-pilot/1.0`. This written policy is distinct from
runtime `schema_version: 1`. No authentic sources, release environment, annotation
team, retained corpus, or release freeze are established by this document.
Policy changes require a new policy version and hash before the next release.

The [evaluation guide](EVALUATION.md) remains the API/CLI reference. This policy
uses the existing scorer and benchmark parsers without code changes. The historical
`benchmarks/real_doc_v1/` fixture and its byte-opaque verification remain unchanged.

## Scope and selection

The primary task is recognition of supplied authentic printed Khmer, English, and
mixed Khmer-English line crops from publications, administrative forms, historical
scans, and rasterizations of digital vector PDFs. Detection, segmentation, reading
order, layout, and table structure are separate tasks; line CER cannot measure them.
Scene text, handwriting, and synthetic diagnostics require separate collections and
scores. Printed text inside a table can qualify as a supplied line, without a claim
about table extraction. Exclude cropped-off/unreadable text under the rules below.

Use a coverage-directed convenience pilot, aiming at approximately 25–50 independent
documents and 500–1000 verified lines. These are adjustable collection targets,
not minimum power requirements. Record the actual selection procedure and counts
by document category, capture method, language, document, and source group; list
unfilled categories and unknown resolution/font/capture attributes explicitly.
The initial accessible subset, rights, coverage, and independence remain pending
until audited sources exist. No national distribution, font prevalence, or deployment
population is established. Overall CER is the unweighted corpus edit/reference
ratio, descriptive of this collected corpus; it has no prevalence or population
weighting. Long references supply more denominator codepoints by definition.

## Identity, ancestry, and geometry

Assign immutable registry IDs before deriving crops or variants. `document_id`
identifies an acquired document; `page_id` identifies a particular page image;
`line_id` identifies its candidate physical line; `subcrop_id` identifies a new
readable derivative. Allocate opaque IDs, never text hashes, row numbers, or
current reading-order positions. JSONL `id` is the registry's globally unique
sample ID within the release; illustrative hierarchical IDs below are permitted
only when each component is assigned once and never renumbered after filtering.

Record original source bytes/revision/checksum, ancestor document/page IDs and
derivation history in the proposed sidecar below. A `source_group` is the split
isolation cluster: keep the same book/template family, related editions, rescans,
revisions, KHOB capture variants, and all derived crops together. Assign each group
to exactly one `train`, `dev`, or `test` split before producing descendants.
Uncertain ancestry is unresolved audit work, not evidence of independence.

Use page pixel coordinates: origin top-left, x right, y down, half-open
`[x0,y0,x1,y1]`, integer nonnegative bounds, `x0 < x1`, `y0 < y1`, within recorded
page width/height. Preserve the page image, dimensions, orientation, rasterization
settings, crop dimensions, and any transform mapping to source geometry. Subcrop
bounds remain in page coordinates. Retain all printed marks in a kept line without
clipping adjacent glyphs. V1 checks numeric bounds and hashes opaque bytes; it
does not decode images, enforce page bounds, or validate these geometry semantics.

## Existing v1 inputs and proposed sidecars

Use UTF-8 JSONL, one object per physical line, with non-whitespace-empty string
IDs and string `text` (empty allowed). No blank rows, duplicate IDs/JSON keys,
surrogates, nonfinite constants, or missing fields. Match reference/prediction ID
sets exactly; ordering is irrelevant. [V1 details](EVALUATION.md#manifest):

| File | Existing fields and constraints |
| --- | --- |
| Benchmark reference row | `id`, `text`, object `metadata`; required nonempty strings `metadata.language`, `script`, `domain`, `document_id`; `metadata.crop.path` is a unique relative POSIX path within the suite; `metadata.crop.bounds` is four nonnegative integers (not booleans), with positive width/height. `document_id` names a declared document. |
| Optional reference resolution | `metadata.resolution`, falling back to `metadata.dpi` when absent/null, then `unknown`; parser converts a supplied value to a string. It does not verify DPI. |
| Benchmark prediction row | `id`, `text`, `status` (`ok` or `failed`); failed rows require nonempty string `reason` and empty text. For `ok`, omit `reason` (parser also accepts null). Successful empty output remains `ok`. |
| Manifest | Exactly `schema_version`, `release_id`, `data_kind`, `references`, nonempty `documents`, nonempty `runs`. Each document has exactly `id`, `source_group`, `split`, `source`, `provenance`, `rights`; each run exactly `name`, `role`, `predictions`, `metadata`. Run metadata permits only `model`, `checkpoint`, `training`, `recipe`, `inference`, `seed`, `environment`. |

Manifest/document/run unknown fields are rejected. Reference/prediction parsers
currently ignore extra JSONL fields; do not rely on that for evidence. Keep all
supplemental records in separate proposed sidecars, outside the runtime schema.
Every declared document needs a retained reference; every run covers all references.
Release/run names, path confinement, choices, and depth limits follow the guide.
The standalone `evaluate` API only needs `id`/`text`, optionally reference
`metadata.language`; it ignores prediction status and supplies no failure counts.
Use `benchmark compare` for the status-aware release report.

Policy label vocabulary: `km`/`Khmr`, `en`/`Latn`, `km-en`/`Khmr+Latn`; use `und`
and `unknown` where genuinely undetermined, with a sidecar reason. Digits/punctuation
alone do not establish language; bilingual words establish `km-en`, English names
alone remain `en`, other/uncertain languages require review or `und`. Domain labels
are `publications`, `forms`, `historical`, `vector_pdf`; choose one acquisition
category per document and record overlapping attributes separately. Freeze these
reference labels before scoring; the parser does not infer their meaning.

Stage 3 implements evidence-manifest and SHA-256 hash closure for the
`strict-image-v1` profile. Strict manifests require an `evidence` object with exactly
seven relative paths: `annotation_policy`, `annotations`, `exclusions`, `rights`,
`lineage`, `duplicate_audit`, and `exposure`. Freeze and verify calculate SHA-256
hashes of all seven files, record them in the lock, and verify closure against the
suite root, rejecting missing, changed, or unreadable evidence. Legacy manifests and
locks remain byte-opaque and do not validate or require evidence sidecars.

Illustrative storage conventions for the seven evidence files: `evidence/annotations.jsonl`
records exact candidate/retained IDs, raw transcripts, annotator IDs, policy version,
codepoint differences, adjudicator, final text, decision rationale, dates, and disposition.
`evidence/lineage.jsonl` records source/group/split, document/page/line/subcrop IDs,
parent mappings, page geometry, transforms, and hashes. `evidence/duplicate_audit.json`
records cross-split near-duplicate checks and manual adjudication. `evidence/rights.md`
and `evidence/exposure.json` record underlying document permissions and model training
exposure disclosures.

Illustrative parser fixtures only, not authentic images, labels, or measured OCR.
Reference JSONL:

```jsonl
{"id":"doc-a/page-a/line-a","text":"កា ABC","metadata":{"language":"km-en","script":"Khmr+Latn","domain":"publications","document_id":"doc-a","crop":{"path":"crops/a.png","bounds":[10,20,180,60]},"resolution":"unknown"}}
{"id":"doc-a/page-a/line-b","text":"Café","metadata":{"language":"en","script":"Latn","domain":"publications","document_id":"doc-a","crop":{"path":"crops/b.png","bounds":[10,65,180,105]}}}
{"id":"doc-a/page-a/line-c","text":"","metadata":{"language":"und","script":"unknown","domain":"publications","document_id":"doc-a","crop":{"path":"crops/c.png","bounds":[10,110,180,150]}}}
```

Matching predictions (including one failed attempt and one successful empty output):

```jsonl
{"id":"doc-a/page-a/line-c","text":"","status":"ok"}
{"id":"doc-a/page-a/line-a","text":"","status":"failed","reason":"recognizer failed"}
{"id":"doc-a/page-a/line-b","text":"Cafe\u0301","status":"ok"}
```

## Annotation procedure

1. Train two qualified Khmer/English annotators on development examples and this
   policy. Freeze keyboard/input settings; disable automatic correction/normalization.
   Each transcribes independently from crop and page context without the other's
   text, OCR suggestions, extracted PDF text, or model predictions. Preserve each
   original submission. Digital text may be consulted only during adjudication
   with a recorded provenance/encoding rationale, after independent passes.
2. Compare exact raw codepoints, showing escaped controls and `U+XXXX` sequences.
   Never normalize first. Record initial agreement, discrepancy counts, and denominator
   (all candidate pairs); agreement alone does not prove correctness.
3. An adjudicator reviews every discrepancy against the image, including spaces,
   combining marks, and controls; record alternatives, final codepoints, and rationale.
   Review 100% of retained lines against images, including agreeing pairs. No unresolved
   discrepancy enters references. Exclude or make independently reviewed subcrops.
4. Log each policy clarification/version and apply it to all affected labels before
   freeze. Preserve old submissions and the decision trail; do not silently clean text.

Transcribe literal printed content, including spelling errors, case, punctuation,
abbreviations, and line-end hyphens; never expand, modernize, or join wrapped words.
Each crop is one physical line, no added terminal newline. Split multi-line crops
into separately registered lines before annotation. JSON escapes represent actual
codepoints (`\n`, `\t`, `\u200b`), not literal backslash text; this pilot does not
introduce tabs/newlines to reproduce layout.

For images, encode each clearly separated printed word/phrase gap as one U+0020;
do not encode margin whitespace or infer repeated spaces/tabs from gap width.
If multiple encoded spaces are independently evidenced at adjudication, preserve
them and log the source evidence. Distinguish printed dashes/marks only when the
image and reviewed policy support the codepoint choice; ambiguous cases require
adjudication rather than a typographic guess.

Enter Khmer in Unicode logical order, not visual glyph position; COENG U+17D2 and
its following consonant are separate codepoints. This policy does not invent a
universal cluster ordering or expert syllable segmentation. Native-language
adjudication must resolve complex sequences and document reusable examples.
An image usually cannot establish ZWSP U+200B, ZWJ U+200D, or ZWNJ U+200C encoding.
Do not infer them from presumed word boundaries. Default to no unverified invisible
control; preserve independently evidenced controls only with an adjudication record.
If competing encodings cannot be resolved under this policy, exclude/subcrop.
Raw labels must never pass through NFC, case folding, generation normalization,
whitespace collapse, regex cleanup, or spelling correction. Deliberate adjudicated
changes require recorded codepoints and reasons. NFC is a scoring view only.

Empty references are permitted solely for intentionally selected, image-verified
blank crops reviewed by both annotators; record why the blank sample was selected.
Unreadable, missing, or damaged text is never an empty-reference placeholder.

## Exclusions and retained corpus

Exclude a whole candidate line when any printed content cannot be resolved, or
replace it with separately identified readable subcrops containing only verifiable
text. Preserve the excluded parent's exact ID, geometry, reason, reviewers, and
mapping to each new subcrop. Subcrops inherit full ancestry/source-group/split and
undergo independent dual transcription and complete review. Avoid overlapping
retained derivatives that count the same printed content twice.

Freeze the exact retained ID set before predictions/scoring. Keep attempted parent
lines, retained full lines, excluded parents, retained subcrops, blank crops,
documents/groups, and exclusion reasons as distinct counts. Report scored sample
count and raw/NFC reference-codepoint denominators; excluded text has no inferred
denominator. Require exactly paired predictions for retained IDs, preserving failed
recognition and successful empty output. Never delete unknown characters from a
full-crop reference or insert unreadable tags. Future masks require a versioned
alignment contract for insertion attribution, denominators, and exact-line semantics.

## Metrics and reporting

For fixed paired IDs i=1..N, let T be identity for raw or exactly Python
`unicodedata.normalize("NFC", text)` for NFC. Compute unit insertion/deletion/
substitution Levenshtein distance d within each line over logical codepoints:
`CER_T = sum_i d(T(ref_i), T(pred_i)) / sum_i len(T(ref_i))`.
`line_accuracy_T = sum_i [T(ref_i) == T(pred_i)] / N`.
Never average per-line CER or align across lines. Retain raw even with NFC selected;
preserve case, punctuation, whitespace, combining sequences, and zero-width controls.
This measures codepoints, not glyphs, bytes, graphemes, or Khmer syllables.

Empty/empty is exact with zero edits; a nonempty prediction against an empty
reference contributes insertions. Empty output against nonempty reference contributes
deletions regardless of `failed` versus `ok`. Benchmark counts `attempted`,
`succeeded`, `failed`, and successful `empty_output` separately. Zero reference
codepoints means `cer: null`, never artificial zero, NaN, or infinity; line accuracy
still uses N and can be fractional. CER can exceed 1. A zero-record corpus, duplicate
IDs, malformed fields/encoding, or missing/extra paired IDs errors instead of partial
scores. Content errors are `ValueError`; file access errors are `OSError` (CLI exit 2).

NFC has its own transformed denominator; visually equivalent renderings/nonstandard
Khmer sequences need not compare equal after NFC. Generic extended grapheme clusters
are not expert Khmer orthographic syllables; defer syllable metrics until a reviewed,
versioned segmentation contract. Optional Latin/mixed whitespace WER uses `str.split()`
and token edit/reference totals (null with no reference tokens); Khmer text can become
one token, so it is not linguistic Khmer WER or comparable word quality across scripts.
Default pilot reporting has no WER or other diagnostics. Explicit opt-in WER must
carry that limitation; future case/space/Khmer diagnostics need separate names/versions
without modifying raw/NFC. Report counts and denominators with every stratum.

Reuse existing behavior tests, especially `test_corpus_cer_exact_lines_and_reference_language_grouping`,
`test_unit_cost_alignment_fixtures`, `test_nfc_preserves_raw_and_counts_logical_codepoints`,
`test_raw_preserves_case_whitespace_and_zero_width_characters`, and
`test_id_mismatches_fail_instead_of_scoring_partial_corpus`. No new runtime behavior
or regression suite is needed for this written policy.

## Release gates and remaining prerequisites

All release fields below are requirements, not currently pinned values. Before scoring:

1. Audit real accessible sources, privacy, underlying document rights, redistribution
   permissions, revisions/checksums, and lineage. Dataset/repository licensing alone
   does not clear document rights. Record actual collection coverage and omissions.
2. Assign groups/splits; reserve development groups for fonts, models/checkpoints,
   synthetic recipes, preprocessing/decoders, duplicate/degradation thresholds, and
   all tuning/calibration. Log test inspections, date, actor, and use. Once test
   outcomes inform tuning, a fresh independent heldout release is required for
   subsequent heldout claims. Disclose external exposure per model as confirmed
   training/tuning, confirmed heldout with evidence, or unknown, including font/text
   tuning. Post-training crop creation alone does not prove source text was unseen.
3. Complete ancestry/duplicate audits and the annotation/exclusion rules above.
   Existing exact-byte cross-split checks are mandatory. Calibrate and freeze any
   opt-in trigram text near-duplicate threshold on development groups (runtime
   default 0.8 is not pilot calibration). Log flags/results. A perceptual image,
   rescan/revision/PDF audit needs an identified algorithm/version, development
   calibration, threshold, and manual decisions; this is unresolved Stage 2 work.
4. Record exact release Python patch version, `unicodedata.unidata_version`, scorer
   package/revision and dirty patch if applicable, policy ID/version/SHA-256,
   normalization callable/options and its Python/UCD implementation versions.
   Preserve report `unicode_version`. Archive SHA-256 of manifest, references,
   source/page/crop inputs, predictions, reports, and evidence plus lock fingerprints;
   record exact working-root-relative commands/options and retained selection digest.
   Pin external model/checkpoint, inference recipe, environment, and failure records.
5. Use a new release ID; manually validate image decodability, geometry and annotation
   truth, run existing freeze/verify/compare commands from the guide, and archive
   outputs. Legacy v1 validates byte closure only. Strict publication requires
   Stage 3's implemented `strict-image-v1` profile, enforcing image decodability,
   page/crop geometry checks, and SHA-256 closure over the evidence manifest and
   every referenced artifact. For restricted evidence, record custodian, access
   constraints/procedure, frozen hashes and authorized-review method; public
   reproduction cannot certify unavailable evidence. Stage 4 implements source-group
   cluster bootstrap uncertainty analysis for benchmark comparison (optional,
   deterministic resampling analysis of the collected corpus); authentic baseline
   execution and published scores remain pending authentic real-document collection.

Scoped repository inventory found only placeholder crops/source descriptors in
`benchmarks/real_doc_v1/`, text/HTML in `corpus/` (including scene-text filenames and
transcripts without corresponding images/rights/geometry), and absent referenced
`eval/synth_arms_20261105_wka37nvf/` and `models/v6_stride4/model.safetensors` artifacts.
No authentic decodable image collection with rights, lineage, and adjudication
evidence was identified in those inspected paths; this is not a whole-machine audit.
Next collection prerequisites are audited source access and selection, named
annotators/adjudicator, image/cropping tools and reviewer time, page geometry,
independence/overlap audit, and real raw dual annotations. Release naming, actual
pilot size/coverage, cluster unit, and development calibration remain unresolved.
No fixed DPI minimum, authentic collection, human approval, measured baseline,
or completed release freeze is asserted by this specification.
