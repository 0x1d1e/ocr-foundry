# Multilingual whole-line generation

OCR Foundry is the working product name for the multilingual direction of
`khocr-gen`. Install/import/distribution names, versioning, `khocr-gen-core`, and
`KHOCR_GEN_*` environment variables retain their existing identities. The additive
`ocr-foundry` executable calls the same CLI as `khocr-gen`. This is a local source
change, not a package rename or new publication.

## Generate

```bash
khocr-gen generate --config configs/multilingual-realistic.yml \
  --corpus /path/to/licensed-lines.txt --fonts /path/to/fonts --output /tmp/ocr-lines
# Equivalent executable
ocr-foundry generate --config configs/multilingual-realistic.yml \
  --corpus /path/to/licensed-lines.txt --fonts /path/to/fonts --output /tmp/other-lines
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

New mode currently accepts plain horizontal whole lines. Text decorations and
text effects are rejected, including sub/superscript options that split text by
codepoint, and `mixed-font-prob` must be zero. The legacy Khmer/ASCII span renderer
is not general bidi or font fallback. Use a font covering the complete line;
cluster-safe font fallback, vertical text, ruby, wrapping, page layout and reading
order are staged work. Coverage alone does not establish correct language
shaping or legibility.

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
| `legacy-khmer` | Existing `khmernormalizer` cleanup and its `--norm-*` knobs; default without `--multilingual`. Can change accents, compatibility width and URLs. |
| `nfc` | Only Unicode NFC; default for CLI `--multilingual`. Preserves accents, width, URLs, joiners and bidi controls. |
| `none` | No normalization. |

`--norm-passthrough` remains an override that skips normalization. Legacy cleanup
knobs, including `--norm-unicode-norm`, apply only to the legacy policy. Python
`GenerationConfig` callers should pass `NormalizerConfig(policy="nfc")`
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
| Han, Japanese, Korean | CJK `.ttc` face-0 coverage/render fixture | Locale-specific forms, vertical/ruby layouts and linguistic review |
| Other scripts/languages | Experimental when one font covers the line and RAQM supports shaping | Per-script fixtures, expert review and real heldout scoring |

Raster checks prove that images and logical labels are produced. They do not
certify linguistic correctness. Use the [offline evaluator](EVALUATION.md) with
frozen real-document references; report per-language denominators and raw plus
explicit NFC scores. Synthetic-only validation cannot establish production OCR
quality.

The [realistic recipe](../configs/multilingual-realistic.yml) disables rare
character oversampling and foreground-cutting crops, preserves complete lines
within its documented filter, includes clean samples, and enables a
[measured line-height guard](AUGMENTATION.md#minimum-text-height-guard). Mild
noise/contrast settings and a height threshold still require visual and OCR
acceptance for each target script. See the [migration roadmap](MULTILINGUAL_ROADMAP.md)
for provenance, evaluation, and future geometry milestones.
