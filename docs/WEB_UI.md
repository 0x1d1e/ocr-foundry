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

On narrow screens, select **Tools** in the sticky header to switch views.
Press **Escape** to close the list and return focus to **Tools**.

In **Line Lab**, enter text or load a sample and select **Render preview** to
compare the clean and augmented images. Open **Render settings** to change
rendering options. **Verify methods** and **Generate batch** open their panels.

| View | Purpose | Backend / Runtime |
|------|---------|-------------------|
| **Line Lab** | Interactive line rendering (`legacy-khmer` / `nfc` / `none` normalization, font/pool selection, line height & color/bg modes, 6 decorations, 12 effects, 28 augmentations), live clean vs. augmented preview, `ocr_foundry.diagnostics` script profile & CTC feasibility bounds, isolated MIN/MAX `verify` comparison across all 46 methods, and batch `generate` job launcher | Python (always available) |
| **Page Layout** | Interactive `LayoutConfig` preview (multi-column, tables, `horizontal-tb` / `vertical-rl` / `vertical-lr`, word/table boxes, scale/rotation/flip/perspective/elastic/contrast/noise) and batch `layout` job launcher | Python (always available) |
| **Evaluation & LMDB** | Paginated LMDB browser (`view`), n-way dataset merger (`combine`), offline CER / exact-line accuracy / WER + diagnostics evaluator (`evaluate`), and frozen benchmark suite inspector/comparer (`benchmark`) | Python (always available) |
| **Live Synthesis** | Generate single pages from parameterized HTML/CSS templates with DOM `Range.getClientRects()` extraction | Optional Node.js + Playwright Chromium worker |
| **Template Gallery** | Browse generated samples from 66 templates across 17 categories | Worker for sample data |
| **Dataset Inspector** | Inspect layout, tables/OTSL/Markdown, reading order, and KIE, and export OCR Foundry line crops (`labels.txt` + `metadata.jsonl`) | Worker for sample data |
| **Catalog & CLI** | Browse templates, bundled OFL fonts, and capture degradations, build CLI commands, and review the Khmer shaping self-test | Static reference in browser, worker for the live shaping self-test |
| **3D Capture Lab** | Interactive Three.js WebGL paper curl/tri-fold/wrinkle rig, camera FOV/pose controls, desk themes, thumb occlusion, lighting/glare/blur/aging, and live projected SVG polygon overlays | Browser (always available) |
| **Spectrify Optics** | 31-band (400–700 nm) spectral rendering comparing conventional vs. Spectrify RGB, false-color wavelength inspection, 4-camera CFA grids, and 6 Khmer OCR stress presets | Browser (always available) |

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

For Chromium installed outside the usual locations, set
`PLAYWRIGHT_CHROMIUM_EXECUTABLE_PATH` to the absolute path of the executable before
starting Studio or running the generator.

When Node, `web/` dependencies, or Chromium are absent, `GET /api/capabilities`
reports `doc_synth.available: false` (with `node_found`, `deps_installed`, and
`chromium_found` diagnostics), doc-synth server routes return HTTP `503` with
`code: "DOC_SYNTH_UNAVAILABLE"`. The other views are available when a frontend
bundle is present.

## Generate Template Gallery samples

With the optional worker setup above, run the PyPI entry point from the directory
where you launch Studio.

```bash
ocr-foundry doc-synth --count 66 --seed 42
```

Studio reads the completed sample dataset from `./output/doc_synth`. If you launch
Studio with a custom `--workspace`, pass the same path to `doc-synth`. Use
`--doc-synth-dir` to point both commands at a worker checkout elsewhere. Reload
Studio after generation finishes.

```bash
ocr-foundry doc-synth --count 66 --seed 42 --workspace ./gallery --doc-synth-dir /path/to/ocr-foundry/web
ocr-foundry web --workspace ./gallery --doc-synth-dir /path/to/ocr-foundry/web
```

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
