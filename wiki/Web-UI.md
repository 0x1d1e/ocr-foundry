# Web UI

Launch **OCR Foundry Studio**. Views: line lab, layout, eval, gallery, inspector,
3D capture, spectrify, synthesize, and catalog. Studio chrome follows the Living
Notebook palette: paper `#F7F7F2`, ink `#17191B`, cobalt `#485BFF`, Instrument Sans
and Instrument Serif, IBM Plex Mono, and square borders.

```bash
ocr-foundry web --workspace ./output --open
```

## CLI options

```bash
ocr-foundry web [--host HOST] [--port PORT] [--workspace DIR] [--doc-synth-dir DIR] [--open]
```

| Flag | Type | Default | Description |
|------|------|---------|-------------|
| `--host HOST` | str | `127.0.0.1` | Bind address for the HTTP server |
| `--port PORT` | int | `8000` | TCP port to listen on |
| `--workspace DIR` | str | `./output` | Workspace directory for job outputs, LMDB reads, and doc-synth exports |
| `--doc-synth-dir DIR` | str | *auto* | Optional path to `web/` containing `doc_synth_worker.ts` |
| `--open` | flag | false | Open the Web UI URL in the default browser |

## Studio tabs and tools

- **Line & Verify Lab**: Interactive line rendering (`legacy-khmer`, `nfc`, `none`),
  font/pool selection, line height and color/background modes, 6 text decorations,
  12 text effects, 28 augmentations, live clean vs. augmented preview,
  `ocr_foundry.diagnostics` script profile and CTC feasibility bounds, isolated
  MIN/MAX `verify` strips across all 46 methods, and batch `generate` jobs.
- **Layout Composer**: Interactive `LayoutConfig` composer supporting columns,
  tables, `horizontal-tb` / `vertical-rl` / `vertical-lr` writing modes, word/table
  annotations, and page transforms/warps, plus batch `layout` jobs.
- **LMDB / Combine / Eval / Benchmark Suite**: Paginated LMDB browser (`view`),
  n-way dataset merger (`combine`), offline CER/line-accuracy/WER evaluator
  (`evaluate`), and frozen benchmark suite comparator (`benchmark`).
- **Document Synthesis (66 Templates)**: 66 HTML/CSS templates across 17 categories,
  20 bundled OFL `@fontsource/*` fonts, DOM `Range.getClientRects()` extraction,
  Khmer shaping self-test, dataset inspector (layout, tables/OTSL/Markdown,
  reading order, KIE), and one-click export to OCR Foundry line crops + `labels.txt`.
- **3D Capture Lab**: Client-side Three.js WebGL paper curl/tri-fold/wrinkle rig,
  camera pose controls, desk themes, thumb occlusion, and projected polygon overlays.
- **Spectrify Physics Lab**: Client-side 31-band (400–700 nm) spectral renderer
  comparing conventional RGB vs. Spectrify RGB, false-color bands, 4-camera CFA
  grids, and 6 Khmer OCR stress presets.

## Requirements

- **Pure-Python install (`pip install ocr-foundry`)**: Line & Verify Lab, Layout
  Composer, LMDB/Combine/Eval/Benchmark suite, 3D Capture Lab, and Spectrify
  Physics Lab all work with no Node.js or Chromium installation. Release wheels
  bundle the compiled frontend assets under `src/ocr_foundry/web/static/`.
- **Optional Document Synthesis (`doc_synth`)**: Server-side 66-template page
  rendering and Khmer shaping self-tests require Node.js, `web/` npm packages,
  and Playwright Chromium:

```bash
npm --prefix web install
npx --prefix web playwright install chromium
ocr-foundry web --doc-synth-dir ./web
```

When those optional tools are not installed, `/api/capabilities` reports
`doc_synth.available: false`, doc-synth server routes return HTTP `503`
(`DOC_SYNTH_UNAVAILABLE`), and all other studio views remain active.

## Development mode

Run the Python backend and Vite dev server side by side for HMR:

```bash
uv run ocr-foundry web --port 8000
npm --prefix web run dev
```

Rebuild static assets into `src/ocr_foundry/web/static/` with:

```bash
npm --prefix web run build
```

See **[CLI Reference](CLI-Reference)** for all subcommands.
