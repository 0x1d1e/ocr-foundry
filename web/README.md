# KhmerDoc Synth — Synthetic Khmer & English Document OCR Generator

A deterministic, two-stage synthetic document dataset generator and interactive visual verification studio for training document structure OCR and VLM parsing models (layout analysis, table structure recognition, multi-column reading order, KIE, and full-page Markdown/HTML parsing), focused on **Khmer**, **English**, and **mixed Khmer–English** documents.

---

## Architecture (Two Stages)

### Stage A — Document Synthesis (`src/pipeline/stageA.ts`)
- Generates parameterized HTML/CSS pages across **66 distinct document templates** using fictional corpora loaded from `data/corpus/*.json`.
- Renders with **Playwright/Chromium** using **20 locally bundled OFL fonts** (12 Khmer + 8 English/mono/handwriting via `@fontsource/*` WOFF2 embedded as data URIs) so Chromium's HarfBuzz engine shapes Khmer coeng subscripts (`្`), stacked vowels, and `U+200B` word breaks accurately.
- Extracts exact ground truth directly from the live DOM:
  - Element bounding boxes via `getBoundingClientRect()` (22 DocLayNet/COCO layout classes).
  - Line-level (primary Khmer unit) and word-level boxes via `Range.getClientRects()` with `U+200B` segmentation and Unicode NFC normalization.
  - Table cell matrices (`rowSpan`, `colSpan`, `<th>`/`<thead>` flags) reconstructed cell-for-cell into **clean HTML**, **PubTabNet/FinTabNet OTSL tokens** (`fcel`, `ecel`, `lcel`, `ucel`, `xcel`, `nl`), and **Markdown**.
  - Multi-column reading order with parent→child relations (`section_header → paragraph/list`, `figure/chart → caption`) and full-page Markdown/HTML parse targets.
  - Key-Value / KIE fields and explicit `key → value` links with entity types (`date`, `amount`, `name`, `address`, `id_number`, `phone`, `organization`).

### Stage B — Capture Simulation (`src/pipeline/stageB.ts`, `src/synth/captureMath.ts`, `src/synth/threeCapture.ts`)
- **Scan mode (2D)**: Deterministic mesh warp + skew, uneven scanner lamp gradient, book-spine/edge shadows, reverse-side bleed-through, Bayer halftone dithering, fax/photocopy binarization, platen dust & roller streaks, low-DPI resampling (96–300 DPI), paper yellowing/stains, and JPEG compression.
- **Phone-photo mode (3D Three.js)**: Deformed 3D paper `PlaneGeometry` with corner curl, tri-fold creases, and organic wrinkles, UV-mapped with the Stage A image, lit with `RoomEnvironment` + directional key & hemisphere fill on procedural oak/slate/linen/cutting-mat desks with 3D desk props (pen, coffee mug) and optional 3D thumb occlusion, photographed by a virtual `THREE.PerspectiveCamera`, followed by defocus, white-balance shift, ISO noise, and JPEG artifacts.
- **Exact Polygon Projection**: Every Stage A UV-space polygon (layout, table cells, lines, words, KIE) is subdivided and projected through the **exact same** `paperSurfacePoint(u, v)` + `PerspectiveCamera` (or 2D warp) math used to render the image, keeping polygon alignment within **< 1 px** (verified in unit tests and logged per page in `quality.max_projection_error_px`).

---

## Quick Start

### 1. Install Dependencies
```bash
npm install
```

### 2. Run Unit Tests & Startup Khmer Shaping Self-Test
```bash
npm test
npm run self-test
```
The startup self-test renders tricky Khmer clusters (`ស្ដ្រី`, `សង្គ្រាម`, `ក្ដី`, `ខ្ញុំ`, `ប្រទេស`, `អភិវឌ្ឍន៍`) across bundled OFL Khmer fonts in Chromium and fails fast if coeng subscript ligatures or vertical stacking break.

### 3. Generate a Dataset via CLI
```bash
npm run generate -- \
  --count 20 \
  --seed 42 \
  --out sample_output \
  --languages "khmer:0.4,english:0.3,mixed:0.3" \
  --capture mixed \
  --split auto \
  --workers 2
```

#### CLI Options
| Flag | Description | Default |
|---|---|---|
| `--count <n>` | Number of pages to generate | `20` |
| `--seed <n>` | Deterministic master PRNG seed | `42` |
| `--out <dir>` | Output directory | `sample_output` |
| `--languages <spec>` | Mix weights, e.g. `khmer:0.4,english:0.3,mixed:0.3` | `40/30/30` |
| `--doc-types <list>` | Comma-separated template IDs, doc types, or categories | all 66 |
| `--capture <mode>` | `clean \| scan \| photo \| mixed` | `mixed` |
| `--split <split>` | `auto \| train \| val \| test` (`auto` = 75/15/10) | `auto` |
| `--workers <n>` | Parallel Chromium worker count (deterministic per-page seeds) | `2` |
| `--no-overlay` | Skip writing `overlays/*_overlay.png` | overlays on |
| `--self-test-only` | Run Chromium Khmer shaping self-test and exit | `false` |

### 4. Launch the Interactive Web Studio
```bash
npm run dev
```
Open `http://localhost:3000` to inspect the 20-page sample run with interactive overlays, manipulate the live Three.js 3D Capture Lab with real-time UV-projected polygons, synthesize custom pages live, or build CLI commands.

---

## Output Directory Layout

```text
sample_output/
  images/
    doc_0001_clean.png      # Stage A clean Chromium render
    doc_0001.png            # Stage B captured render (scan/photo/clean)
  overlays/
    doc_0001_overlay.png    # Debug overlay (layout boxes, reading-order arrows, table grids, KIE links)
  annotations/
    doc_0001.json           # Per-page DocLayNet-style JSON (layout, lines, words, reading order, tables, KIE, quality, degradations)
  coco_layout.json          # COCO-format dataset across splits
  tables/
    doc_0001_tbl_1.png      # Cropped captured table image
    doc_0001_tbl_1.html     # Cell-for-cell HTML with exact rowspan/colspan
    doc_0001_tbl_1.otsl.txt # PubTabNet/FinTabNet OTSL token sequence
    doc_0001_tbl_1.md       # Markdown table
    doc_0001_tbl_1.json     # Full cell polygons & grid metadata
  kie/
    doc_0001_kie.json       # Key-value entity fields and key -> value links
  markdown/
    doc_0001.md             # Full-page Markdown parse target in reading order
    doc_0001.html           # Full-page semantic HTML parse target in reading order
  metadata.json             # Run configuration, seed, self-test report, splits, template/font/degradation summary
```

---

## Extending the Generator

### Adding a New Template
1. Add a metadata entry to `TEMPLATE_CATALOG` in `src/synth/templates.ts` with a unique `id`, `docType`, `category`, `orientation`, and `difficultCases`.
2. Add its HTML/CSS branch in `renderTemplateDocument()`, attaching `data-el-id`, `data-category`, `data-col`, and `data-ro-band` to every structural block (and `data-kie-id` / `data-kie-role` / `data-kie-entity` / `data-kie-link` on form/invoice fields).
3. Run `npm test` to verify template coverage automatically.

### Adding a New OFL Font
1. Install the `@fontsource/<font-name>` OFL package (`npm install @fontsource/<font-name>`).
2. Register it in `FONT_CATALOG` in `src/synth/fonts.ts` with its `files` entries (`khmer` / `latin` `.woff2` filenames).
3. Stage A automatically embeds the WOFF2 files offline via `src/pipeline/fontCss.ts`.

### Expanding the Fictional Corpus
Edit the JSON files under `data/corpus/`:
- `data/corpus/entities.json`: Fictional Khmer & English names, companies, addresses, line items, menu dishes, and university courses.
- `data/corpus/khmer_corpus.json`: Khmer titles, section headers, paragraphs (insert `\u200b` zero-width spaces between Khmer words for natural line justification), list items, captions, and footnotes.
- `data/corpus/english_corpus.json`: English text, code blocks, and mathematical formulas.
