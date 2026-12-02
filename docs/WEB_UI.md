# Web UI (`ocr-foundry web`)

OCR Foundry includes a browser interface (**OCR Foundry Studio**) served
by the built-in Python server. The views are line lab, layout, eval, gallery,
inspector, 3D capture, spectrify, synthesize, and catalog. Studio chrome follows
the Living Notebook palette: paper `#F7F7F2`, ink `#17191B`, cobalt `#485BFF`,
Instrument Sans and Instrument Serif, IBM Plex Mono, and square borders.

## Quick start

```bash
ocr-foundry web
```

By default this starts the server on `http://127.0.0.1:8000` using `./output` as the
workspace directory. Pass `--open` to launch your default browser automatically.

## CLI flags

```bash
ocr-foundry web [--host HOST] [--port PORT] [--workspace DIR] [--doc-synth-dir DIR] [--open]
```

| Flag | Type | Default | Description |
|------|------|---------|-------------|
| `--host HOST` | str | `127.0.0.1` | Bind address for the HTTP server |
| `--port PORT` | int | `8000` | TCP port to listen on |
| `--workspace DIR` | str | `./output` | Workspace root directory; job outputs, LMDB reads, and exports are confined inside it |
| `--doc-synth-dir DIR` | str | *auto* | Optional path to the `web/` directory containing `doc_synth_worker.ts` |
| `--open` | flag | false | Open the Web UI URL in the default browser after startup |

## Studio views

OCR Foundry Studio brings together line-level generation, page composition,
evaluation tooling, and synthetic document capture in one interface:

| View | Purpose | Backend / Runtime |
|------|---------|-------------------|
| **Line & Verify Lab** | Interactive line rendering (`legacy-khmer` / `nfc` / `none` normalization, font/pool selection, line height & color/bg modes, 6 decorations, 12 effects, 28 augmentations), live clean vs. augmented preview, `ocr_foundry.diagnostics` script profile & CTC feasibility bounds, isolated MIN/MAX `verify` comparison across all 46 methods, and batch `generate` job launcher | Python (always available) |
| **Layout Composer** | Interactive `LayoutConfig` preview (multi-column, tables, `horizontal-tb` / `vertical-rl` / `vertical-lr`, word/table boxes, scale/rotation/flip/perspective/elastic/contrast/noise) and batch `layout` job launcher | Python (always available) |
| **LMDB / Combine / Eval / Benchmark Suite** | Paginated LMDB browser (`view`), n-way dataset merger (`combine`), offline CER / exact-line accuracy / WER + diagnostics evaluator (`evaluate`), and frozen benchmark suite inspector/comparer (`benchmark`) | Python (always available) |
| **Document Synthesis (66 Templates)** | Template gallery (66 parameterized HTML/CSS templates across 17 categories, 20 bundled OFL fonts), live single-page synthesis & batch generator with DOM `Range.getClientRects()` extraction, Khmer shaping self-test, dataset inspector (layout, tables/OTSL/Markdown, reading order, KIE), and export to OCR Foundry line crops (`labels.txt` + `metadata.jsonl`) | Optional Node.js + Playwright Chromium worker |
| **3D Capture Lab** | Interactive Three.js WebGL paper curl/tri-fold/wrinkle rig, camera FOV/pose controls, desk themes, thumb occlusion, lighting/glare/blur/aging, and live projected SVG polygon overlays | Browser (always available) |
| **Spectrify Physics Lab** | 31-band (400–700 nm) spectral rendering comparing conventional vs. Spectrify RGB, false-color wavelength inspection, 4-camera CFA grids, and 6 Khmer OCR stress presets | Browser (always available) |

## Requirements and optional Node / Chromium support

The Python backend uses only the Python standard library (`http.server.ThreadingHTTPServer`)
and OCR Foundry's existing Python dependencies. Pre-built static SPA assets are
packaged in `src/ocr_foundry/web/static/` inside release wheels.

- **Release wheel:** The bundled frontend runs without Node.js or npm.
- **Source checkout:** Install Node.js (20.19+ or 22.12+) and npm, then run
  `uv run ocr-foundry web`. On startup, the CLI uses `npm ci` when frontend
  dependencies need installing in its private workspace, builds missing or stale
  Vite assets, and reuses a current bundle from `dist/.ocr-foundry-build/` at the repository root.
  Build errors appear in the terminal. The server uses an existing bundle when available
  or serves the API status page.
- **Optional server-side Document Synthesis (`doc_synth`):** Install Node.js,
  the worker's separate `web/` npm dependencies, and Playwright Chromium.

To enable server-side Document Synthesis from a source checkout:

```bash
npm --prefix web install
npm exec --prefix web -- playwright-core install chromium
uv run ocr-foundry web --doc-synth-dir ./web
```

When Node, `web/` dependencies, or Chromium are absent, `GET /api/capabilities`
reports `doc_synth.available: false` (with `node_found`, `deps_installed`, and
`chromium_found` diagnostics), doc-synth server routes return HTTP `503` with
`code: "DOC_SYNTH_UNAVAILABLE"`. The other views are available when a frontend
bundle is present.

## Development workflow

For hot-reloading UI development, run the Python backend and Vite dev server
together (`web/vite.config.ts` proxies `/api` and `/sample_output` to
`http://127.0.0.1:8000`):

```bash
# Terminal 1: Python API + static/bridge server
uv run ocr-foundry web --port 8000

# Terminal 2: Vite HMR dev server
npm --prefix web run dev
```

To build the static bundle for wheel packaging:

```bash
npm --prefix web run build
```

This writes the compiled bundle to `src/ocr_foundry/web/static/` (gitignored;
bundled into wheels at release time by `.github/workflows/publish.yml`).
