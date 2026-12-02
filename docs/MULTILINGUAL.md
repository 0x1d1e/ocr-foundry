# Multilingual whole-line generation

OCR Foundry is the product name for this generator. The package distribution is
`ocr-foundry`, with CLI executable `ocr-foundry`, Python package `ocr_foundry`,
optional Rust crate `ocr-foundry-core`, and `OCR_FOUNDRY_*` environment variables.

## Generate

```bash
ocr-foundry generate --config configs/multilingual-realistic.yml \
  --corpus /path/to/licensed-lines.txt --fonts /path/to/fonts --output /tmp/ocr-lines
```

This opt-in path renders a complete logical Unicode line with one font through
Pillow RAQM (HarfBuzz/FriBidi). Pillow must have RAQM support; missing support is a
startup error. Coverage is checked over every font path in the selected pool
before random selection, so a low retry limit cannot randomly miss the sole
covering font. `--font-mode all` emits only eligible whole-line fonts. Unsupported
lines fail font preflight with a rejected/total count and a reason, such as
missing Unicode codepoints or an unsupported control. Runtime generation reports
failed/skipped totals; zero generated samples returns a nonzero exit status.

`--language` labels the corpus language in metadata; it performs no detection and
is not a language allowlist. `--font-pool NAME` selects a top-level font directory.
Without an explicit pool, multilingual mode searches all discovered fonts. A
separate `--shaping-language TAG` optionally supplies a BCP-47 language to RAQM;
it can affect localized glyph forms. `--direction auto` lets RAQM infer the base
direction; `ltr` and `rtl` override it. Measurement and drawing use identical
shaping options. Labels retain logical UTF-8 order, including bidi controls;
never reverse Arabic or Hebrew labels into visual order.

### Single-font and cluster-aware font fallback

By default, multilingual mode renders each line with a single font from the pool
that covers every character in the line.

Enabling cluster-aware font fallback (`--cluster-font-fallback` / `cluster_font_fallback: true`)
relaxes the requirement that a single font cover every glyph. Text is segmented into
grapheme clusters using `split_grapheme_clusters`, ensuring combining marks (accents,
vowels, viramas, variation selectors) and Khmer coeng sequences (U+17D2 + consonant)
remain attached to their base character. If the primary font lacks glyphs for certain
clusters, fallback fonts from the pool are assigned to unsupported runs. Connected
cursive letters stay in one shaping span and one font, preserving Arabic joining
context. A font must cover the complete connected span. Preflight and rendering
reject the entire line if any visible cluster or connected span is unsupported by
the pool, or the text contains invalid controls. `--font-mode all` emits whole-line
eligible fonts where available, otherwise one fallback rendering.

Multi-run rendering resolves bidi levels across the complete logical line before
placing RAQM-shaped runs along a shared baseline. Mixed-font RTL text requires the
FriBidi shared library; a missing library is an error rather than guessed ordering.
A binary `glyph_mask` is generated in the same render and shares image resizing
and horizontal placement, including random padding.

**Ground-truth label invariant:** The label written to `labels.txt` and `metadata.jsonl`
always equals the normalized logical text in Unicode order (or raw text when normalization
leaves it unchanged). No visual reordering is applied to labels, including bidirectional or fallback text.

Vertical text, ruby, wrapping, page layout and reading order remain separate stages.
Coverage alone does not establish correct language shaping or legibility.

## Font pools and collections

Font discovery recurses beneath arbitrary top-level subdirectories, for example
`fonts/arabic/naskh/`, `fonts/devanagari/`, or `fonts/cjk/`. Existing `khmer/` and
`english/` pools and root-font fallback continue to work. Root fonts belong to the
`root` pool and both legacy pools. Fonts are registered lazily at standard sizes;
loaded font and cmap caches remain bounded. An unknown explicit pool is an error.

Discovery accepts `.ttf`, `.otf`, `.ttc`, `.otc`, `.woff`, and `.woff2`; actual
loading still depends on FreeType/Pillow support for the format. Collections use
**face index 0** for both Pillow rendering and fontTools cmap inspection, including
cache identity. Other collection faces are not selectable yet. A CJK collection's
first face may use Japanese localized forms; choose appropriate fonts and shaping
language for the target population rather than assuming identical forms.

## Normalization and controls

`--norm-policy` chooses one explicit policy:

| Policy | Behavior |
|---|---|
| `legacy-khmer` | `khmernormalizer` cleanup followed by SIL's Khmer syllable rules. Default without `--multilingual`. Can change accents, compatibility width and URLs. |
| `nfc` | Only Unicode NFC; default for CLI `--multilingual`. Preserves accents, width, URLs, joiners and bidi controls. |
| `none` | No normalization. |

`--norm-passthrough` skips normalization. Cleanup and Khmer language options
apply only to `legacy-khmer`. By default, Modern Khmer (`km`) preserves the coeng
da/ta distinction. Use `--norm-fold-coeng-da` to restore folding for Modern Khmer.
Use `--norm-khmer-language xhm` for Middle Khmer, which always preserves the
distinction. The optional Rust extension accelerates the same syllable rules
when it provides the Khmer normalizer.

Python `GenerationConfig` callers should pass `NormalizerConfig(policy="nfc")`
explicitly when creating a multilingual recipe; its default remains legacy for
compatibility. All normalizer options now survive worker serialization. Count-only
and parallel corpus counting use the configured policy.

The ordinary corpus reader still strips leading/trailing whitespace, skips blank
lines, and filters lengths; it does not truncate long lines. Embedded tabs are
converted to spaces before both rendering and label writing because `labels.txt`
is tab-delimited. Explicit external validation/test files retain the legacy
**pre-normalized reference** policy: their lines are stripped and tabs sanitized,
but no generation normalizer or length filter is applied. Prepare and version
these references deliberately; main-corpus normalization is not silently applied
to external test labels. Automatic text splits cannot enforce source/document
separation or prevent overlap with separately supplied files.

Coverage excludes these nonprinting shaping controls from standalone glyph
requirements while retaining them for RAQM and labels: soft hyphen U+00AD,
Arabic letter mark U+061C, U+200B–200F, U+202A–202E, word joiner U+2060,
U+2066–2069, BOM/zero-width no-break U+FEFF, and variation selectors U+FE00–FE0F
and U+E0100–E01EF. Other format/control/surrogate codepoints fail closed.
Unicode categories Zl and Zp (U+2028 LINE SEPARATOR and U+2029 PARAGRAPH
SEPARATOR) fail closed before glyph coverage and before corpus acceptance.
Multilingual preflight rejects the raw record, including a trailing separator
that `strip()` would otherwise hide and an internal separator that would be
copied into labels. Ordinary spaces and the shaping controls above stay
allowed. Variation selectors are not proof of support for every requested
variation sequence or emoji composition. Other whitespace needs no standalone
visible glyph; a line consisting only of whitespace/controls is rejected. Identical Python cmap
policy runs with or without Rust acceleration. The optional unshaped Rust text
renderer is not activated.

## Corpus manifests and provenance tracking

JSONL corpus files (`.jsonl`) support full provenance metadata ingestion. Each JSONL
record can supply 12 metadata fields: `source_id`, `source_group` (alias `doc_id`), `language`,
`script`, `domain`, `source_uri`, `license`, `retrieved_at`, `source_sha256`,
`normalization_policy`, `consent_or_restrictions`, and `raw_text`.

```json
{"text": "Bonjour le monde", "source_id": "src-01/p1", "source_group": "src-01", "language": "fr", "script": "Latn", "domain": "news", "source_uri": "https://example.org/corpus", "license": "CC-BY-4.0", "retrieved_at": "2026-01-15", "source_sha256": "abcdef...", "normalization_policy": "nfc", "consent_or_restrictions": "open access", "raw_text": "Bonjour le monde"}
```

Lines sharing the same `source_group` (or alias `doc_id`) are kept together in the
same split (train, val, or test), guaranteeing document-disjoint partitioning to prevent
cross-split leakage.

Corpus loading tracks skipped lines (`too_short`, `too_long`, `empty`, `separator`)
in `load_corpus_with_stats` and `count_corpus`.

When `--record-metadata` is enabled with a JSONL corpus, two sidecar files are produced
per split:
1. `metadata.jsonl`: Additive record containing image filename, text, bounding box dimensions,
   font path, font size, augmentation name and intensity, `text_height`, plus
   `font_sha256` (SHA-256 digest of the primary font file), `used_fonts` (SHA-256 and embedded
   licenses for all faces used in the line), `runtime_version` (generator package version),
   and `original_text` (written only on `metadata.jsonl`, and only when the raw text differs
   from the normalized label).
2. `provenance.jsonl`: Sidecar linking each generated image filename to manifest attributes
   that were supplied (`source_id`, `source_group`, `language`, `script`, `domain`,
   `source_uri`, `license`, `retrieved_at`, `source_sha256`, `normalization_policy`,
   `consent_or_restrictions`). `original_text` is not a `provenance.jsonl` field.
   Plain `.txt` corpora omit this file.

Every run also appends to `run_manifest.jsonl` at the dataset root and within each split.
Records include canonical recipe SHA-256, runtime versions, sampling configuration,
observed ingestion counts and font inventories.

## Validation scope

The implementation accepts extensible script capabilities rather than claiming
quality for every language. Integration fixtures use locally installed Noto
fonts and skip explicitly if fonts or RAQM are unavailable.

| Script coverage | Evidence | Still required |
|---|---|---|
| Latin, Greek, Cyrillic | Whole-line raster and Unicode label regression checks | Deployment font/domain evaluation and linguistic review |
| Khmer | Existing rendering tests plus multilingual raster checks | Real document CER and stacked-mark review across fonts |
| Arabic | RAQM RTL raster, logical label serial/worker checks; initial visual smoke observed connected text | Arabic linguistic review, mixed bidi and contextual-form evaluation |
| Devanagari, Bengali, Tamil | RAQM nonblank raster integration fixtures | Linguistic review of clusters, marks and font variants |
| Han, Japanese, Korean | CJK `.ttc` face-0 coverage/render fixture; native vertical CJK layout fixtures | Locale-specific forms, ruby layouts, linguistic review and real-document evaluation |
| Other scripts/languages | Experimental when one font covers the line and RAQM supports shaping | Per-script fixtures, expert review and real heldout scoring |

Raster checks prove that images and logical labels are produced. They do not
certify linguistic correctness. Use the [offline evaluator](EVALUATION.md) with
frozen real-document references; report per-language denominators and raw plus
explicit NFC scores. Synthetic-only validation cannot establish production OCR
quality.

The [realistic recipe](../configs/multilingual-realistic.yml) disables rare
character oversampling and foreground-cutting crops, preserves complete lines
within its documented filter, includes clean samples, and enables a
[measured line-height guard](AUGMENTATION.md#minimum-text-height-guard).
Flat keys for that path include `cluster-font-fallback`, `min-glyph-height-for-augmentation`,
and `script-intensity-scale`. Mild
noise/contrast settings and a height threshold still require visual and OCR
acceptance for each target script. See the [migration roadmap](MULTILINGUAL_ROADMAP.md)
for provenance, evaluation and the implemented geometry contracts. Word, table and
vertical layout use the opt-in [page schema v5](PAGE_LAYOUT.md#words-vertical-writing-and-tables-v5);
whitespace word annotations do not claim linguistic segmentation.
