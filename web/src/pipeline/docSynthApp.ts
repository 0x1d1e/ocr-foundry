import express, { Express } from 'express';
import fs from 'node:fs';
import path from 'node:path';
import { Browser } from 'playwright-core';
import { DEGRADATION_CATALOG } from '../synth/captureMath';
import { FONT_CATALOG } from '../synth/fonts';
import {
  CAMERA_SENSOR_CATALOG,
  CameraSensorId,
  DEFAULT_SPECTRIFY_CONFIG,
  ILLUMINANT_CATALOG,
  IlluminantId,
  INK_MATERIAL_CATALOG,
  InkMaterialId,
  KHMER_STRESS_PRESETS,
  KhmerStressPresetId,
  PAPER_MATERIAL_CATALOG,
  PaperMaterialId,
  SpectrifyConfig,
} from '../synth/spectrify';
import { TEMPLATE_CATALOG } from '../synth/templates';
import { CaptureCliMode, CaptureMode, KhmerSelfTestReport, LanguageMode } from '../synth/types';
import { launchSynthesisBrowser } from './browser';
import { generateDataset, synthesizeSinglePage } from './generator';
import { runKhmerShapingSelfTest } from './selfTest';

const VALID_TEMPLATE_IDS = new Set(TEMPLATE_CATALOG.map((t) => t.id));
const VALID_KHMER_FONT_IDS = new Set(FONT_CATALOG.filter((f) => f.script === 'khmer').map((f) => f.id));
const VALID_LANGUAGE_MODES = new Set<LanguageMode>(['khmer', 'english', 'mixed']);
const VALID_CAPTURE_MODES = new Set<CaptureMode>(['clean', 'scan', 'photo']);
const VALID_CAPTURE_CLI_MODES = new Set<CaptureCliMode>(['clean', 'scan', 'photo', 'mixed']);
const VALID_ILLUMINANTS = new Set<IlluminantId>(ILLUMINANT_CATALOG.map((x) => x.id));
const VALID_PAPERS = new Set<PaperMaterialId>(PAPER_MATERIAL_CATALOG.map((x) => x.id));
const VALID_INKS = new Set<InkMaterialId>(INK_MATERIAL_CATALOG.map((x) => x.id));
const VALID_CAMERAS = new Set<CameraSensorId>(CAMERA_SENSOR_CATALOG.map((x) => x.id));
const VALID_STRESS_PRESETS = new Set<KhmerStressPresetId>([
  'none',
  ...KHMER_STRESS_PRESETS.map((p) => p.id),
]);

function clampNum(val: unknown, fallback: number, min: number, max: number): number {
  const n = typeof val === 'number' ? val : Number(val);
  if (!Number.isFinite(n)) return fallback;
  return Math.max(min, Math.min(max, n));
}

export function sanitizeSpectrifyConfig(raw: unknown): SpectrifyConfig | undefined {
  if (!raw || typeof raw !== 'object') return undefined;
  const obj = raw as Record<string, unknown>;
  const illuminantId = VALID_ILLUMINANTS.has(obj.illuminantId as IlluminantId)
    ? (obj.illuminantId as IlluminantId)
    : DEFAULT_SPECTRIFY_CONFIG.illuminantId;
  const paperId = VALID_PAPERS.has(obj.paperId as PaperMaterialId)
    ? (obj.paperId as PaperMaterialId)
    : DEFAULT_SPECTRIFY_CONFIG.paperId;
  const inkId = VALID_INKS.has(obj.inkId as InkMaterialId)
    ? (obj.inkId as InkMaterialId)
    : DEFAULT_SPECTRIFY_CONFIG.inkId;
  const cameraId = VALID_CAMERAS.has(obj.cameraId as CameraSensorId)
    ? (obj.cameraId as CameraSensorId)
    : DEFAULT_SPECTRIFY_CONFIG.cameraId;
  const stressPreset = VALID_STRESS_PRESETS.has(obj.stressPreset as KhmerStressPresetId)
    ? (obj.stressPreset as KhmerStressPresetId)
    : 'none';

  return {
    illuminantId,
    paperId,
    inkId,
    cameraId,
    stressPreset,
    lowResStrength: clampNum(obj.lowResStrength, DEFAULT_SPECTRIFY_CONFIG.lowResStrength, 0, 1),
    specularGlare: clampNum(obj.specularGlare, DEFAULT_SPECTRIFY_CONFIG.specularGlare, 0, 1),
    surfaceUnevenness: clampNum(obj.surfaceUnevenness, DEFAULT_SPECTRIFY_CONFIG.surfaceUnevenness, 0, 1),
    chromaticDispersion: clampNum(obj.chromaticDispersion, DEFAULT_SPECTRIFY_CONFIG.chromaticDispersion, 0, 2.5),
    sensorNoiseScale: clampNum(obj.sensorNoiseScale, DEFAULT_SPECTRIFY_CONFIG.sensorNoiseScale, 0, 2.5),
    tightCropPadPx: Math.round(clampNum(obj.tightCropPadPx, DEFAULT_SPECTRIFY_CONFIG.tightCropPadPx, 0, 14)),
    wbAdaptation: clampNum(obj.wbAdaptation, DEFAULT_SPECTRIFY_CONFIG.wbAdaptation, 0, 1),
  };
}

export interface DocSynthAppHandle {
  app: Express;
  closeBrowser: () => Promise<void>;
}

export function createDocSynthApp(
  sampleOutDir: string,
  { standalone = false } = {},
): DocSynthAppHandle {
  const resolvedOutDir = path.resolve(sampleOutDir);
  let sharedBrowser: Browser | null = null;
  let sharedBrowserPromise: Promise<Browser> | null = null;
  let cachedSelfTest: KhmerSelfTestReport | null = null;
  let batchInProgress = false;

  async function getBrowser(): Promise<Browser> {
    if (sharedBrowser && sharedBrowser.isConnected()) {
      return sharedBrowser;
    }
    if (!sharedBrowserPromise) {
      sharedBrowserPromise = launchSynthesisBrowser()
        .then((b) => {
          sharedBrowser = b;
          b.on('disconnected', () => {
            if (sharedBrowser === b) sharedBrowser = null;
          });
          return b;
        })
        .finally(() => {
          sharedBrowserPromise = null;
        });
    }
    return sharedBrowserPromise;
  }

  const app = express();
  app.use(express.json({ limit: '4mb' }));

  app.get('/api/health', (_req, res) => {
    res.json({ ok: true, service: 'doc-synth' });
  });

  // Serve generated sample dataset assets (images, overlays, tables, annotations, markdown)
  app.use('/sample_output', (req, res, next) => {
    if (!fs.existsSync(resolvedOutDir)) {
      res.status(404).json({ error: 'Sample output directory not initialized yet.' });
      return;
    }
    express.static(resolvedOutDir)(req, res, next);
  });

  // API: Catalog of templates, OFL fonts, degradation types, and Spectrify spectral profiles
  app.get('/api/catalog', (_req, res) => {
    res.json({
      templates: TEMPLATE_CATALOG,
      fonts: FONT_CATALOG,
      degradations: DEGRADATION_CATALOG,
      spectrify: {
        illuminants: ILLUMINANT_CATALOG,
        papers: PAPER_MATERIAL_CATALOG,
        inks: INK_MATERIAL_CATALOG,
        cameras: CAMERA_SENSOR_CATALOG,
        khmerStressPresets: KHMER_STRESS_PRESETS,
      },
    });
  });

  // API: Sample dataset metadata
  app.get('/api/dataset', (_req, res) => {
    const metaPath = path.join(resolvedOutDir, 'metadata.json');
    const datasetContext = { outDir: resolvedOutDir, ...(standalone ? { standalone: true } : {}) };
    if (!fs.existsSync(metaPath)) {
      res.json({ ready: false, metadata: null, ...datasetContext });
      return;
    }
    try {
      const metadata = JSON.parse(fs.readFileSync(metaPath, 'utf-8'));
      res.json({ ready: true, metadata, ...datasetContext });
    } catch (err) {
      res.status(500).json({ error: err instanceof Error ? err.message : String(err) });
    }
  });

  // API: Per-page full annotation JSON (path-confined)
  app.get('/api/dataset/page/:id', (req, res) => {
    const safeId = String(req.params.id || '').replace(/[^a-zA-Z0-9_-]/g, '');
    if (!safeId) {
      res.status(400).json({ error: 'Invalid page identifier' });
      return;
    }
    const annDir = path.resolve(resolvedOutDir, 'annotations');
    const annPath = path.resolve(annDir, `${safeId}.json`);
    if (!annPath.startsWith(annDir + path.sep)) {
      res.status(400).json({ error: 'Invalid annotation path' });
      return;
    }
    if (!fs.existsSync(annPath)) {
      res.status(404).json({ error: `Annotation not found for ${safeId}` });
      return;
    }
    res.sendFile(annPath);
  });

  // API: Run or return Khmer shaping self-test
  app.get('/api/self-test', async (req, res) => {
    try {
      const force = req.query.force === '1';
      if (!force && cachedSelfTest) {
        res.json(cachedSelfTest);
        return;
      }
      if (!force) {
        const metaPath = path.join(resolvedOutDir, 'metadata.json');
        if (fs.existsSync(metaPath)) {
          try {
            const meta = JSON.parse(fs.readFileSync(metaPath, 'utf-8'));
            if (meta?.self_test) {
              cachedSelfTest = meta.self_test;
              res.json(cachedSelfTest);
              return;
            }
          } catch {
            // Fall through to live self-test if metadata.json is malformed
          }
        }
      }
      const browser = await getBrowser();
      cachedSelfTest = await runKhmerShapingSelfTest(browser);
      res.json(cachedSelfTest);
    } catch (err) {
      res.status(500).json({ error: err instanceof Error ? err.message : String(err) });
    }
  });

  // API: Live single-page synthesis (Stage A Chromium + Stage B Scan/3D Three.js)
  app.post('/api/synthesize', async (req, res) => {
    try {
      const body = (req.body && typeof req.body === 'object' ? req.body : {}) as Record<string, unknown>;
      const rawSeed = body.seed === undefined || body.seed === '' ? 1042 : Number(body.seed);
      const seed = Number.isFinite(rawSeed) ? Math.trunc(rawSeed) : 1042;

      const templateId =
        typeof body.templateId === 'string' && body.templateId.trim()
          ? body.templateId.trim()
          : TEMPLATE_CATALOG[0].id;
      if (!VALID_TEMPLATE_IDS.has(templateId)) {
        res.status(400).json({ error: `Unknown templateId: ${templateId}` });
        return;
      }

      const languageMode = (typeof body.languageMode === 'string' ? body.languageMode : 'mixed') as LanguageMode;
      if (!VALID_LANGUAGE_MODES.has(languageMode)) {
        res.status(400).json({ error: `Invalid languageMode: ${String(body.languageMode)}` });
        return;
      }

      const captureMode = (typeof body.captureMode === 'string' ? body.captureMode : 'photo') as CaptureMode;
      if (!VALID_CAPTURE_MODES.has(captureMode)) {
        res.status(400).json({ error: `Invalid captureMode: ${String(body.captureMode)}` });
        return;
      }

      let forcedKhmerFontId: string | undefined;
      if (typeof body.forcedKhmerFontId === 'string' && body.forcedKhmerFontId.trim()) {
        const fid = body.forcedKhmerFontId.trim();
        if (!VALID_KHMER_FONT_IDS.has(fid)) {
          res.status(400).json({ error: `Unknown Khmer font ID: ${fid}` });
          return;
        }
        forcedKhmerFontId = fid;
      }

      let khmerStressPreset: KhmerStressPresetId | undefined;
      if (body.khmerStressPreset !== undefined) {
        if (!VALID_STRESS_PRESETS.has(body.khmerStressPreset as KhmerStressPresetId)) {
          res.status(400).json({ error: `Invalid khmerStressPreset: ${String(body.khmerStressPreset)}` });
          return;
        }
        khmerStressPreset = body.khmerStressPreset as KhmerStressPresetId;
      }

      const spectrifyConfig = sanitizeSpectrifyConfig(body.spectrifyConfig);

      const browser = await getBrowser();
      const result = await synthesizeSinglePage(browser, {
        seed,
        templateId,
        languageMode,
        captureMode,
        forcedKhmerFontId,
        spectrifyEnabled: Boolean(body.spectrifyEnabled),
        spectrifyConfig,
        khmerStressPreset,
        renderOverlay: true,
      });

      res.json({
        annotation: result.annotation,
        cleanDataUrl: `data:image/png;base64,${result.cleanPng.toString('base64')}`,
        capturedDataUrl: `data:image/png;base64,${result.capturedPng.toString('base64')}`,
        overlayDataUrl: result.overlayPng
          ? `data:image/png;base64,${result.overlayPng.toString('base64')}`
          : undefined,
        tableCrops: result.tableCrops.map((c) => ({
          tableId: c.tableId,
          dataUrl: `data:image/png;base64,${c.png.toString('base64')}`,
        })),
      });
    } catch (err) {
      res.status(500).json({ error: err instanceof Error ? err.message : String(err) });
    }
  });

  // API: Regenerate batch dataset into configured output directory
  app.post('/api/generate-batch', async (req, res) => {
    if (batchInProgress) {
      res.status(409).json({ error: 'A batch generation job is already in progress.' });
      return;
    }
    const body = (req.body && typeof req.body === 'object' ? req.body : {}) as Record<string, unknown>;
    const capture = (typeof body.capture === 'string' ? body.capture : 'mixed') as CaptureCliMode;
    if (!VALID_CAPTURE_CLI_MODES.has(capture)) {
      res.status(400).json({ error: `Invalid capture mode: ${String(body.capture)}` });
      return;
    }
    const rawCount = Number(body.count ?? 6);
    const count = Number.isFinite(rawCount) ? Math.max(1, Math.min(20, Math.trunc(rawCount))) : 6;
    const rawSeed = body.seed === undefined || body.seed === '' ? 42 : Number(body.seed);
    const seed = Number.isFinite(rawSeed) ? Math.trunc(rawSeed) : 42;
    const spectrifyEnabled = Boolean(body.spectrifyEnabled);
    const khmerStressPreset =
      typeof body.khmerStressPreset === 'string' && VALID_STRESS_PRESETS.has(body.khmerStressPreset as KhmerStressPresetId)
        ? (body.khmerStressPreset as KhmerStressPresetId)
        : undefined;

    batchInProgress = true;
    try {
      fs.mkdirSync(resolvedOutDir, { recursive: true });
      const browser = await getBrowser();
      const metadata = await generateDataset({
        count,
        seed,
        outDir: resolvedOutDir,
        languages: { khmer: 0.4, english: 0.3, mixed: 0.3 },
        capture,
        splitSpec: 'auto',
        workers: 2,
        renderOverlay: true,
        spectrifyEnabled,
        khmerStressPreset,
        browser,
      });
      cachedSelfTest = metadata.self_test;
      res.json({ ok: true, metadata, outDir: resolvedOutDir });
    } catch (err) {
      res.status(500).json({ error: err instanceof Error ? err.message : String(err) });
    } finally {
      batchInProgress = false;
    }
  });

  return {
    app,
    closeBrowser: async () => {
      if (sharedBrowser) {
        const b = sharedBrowser;
        sharedBrowser = null;
        await b.close().catch(() => {});
      }
    },
  };
}
