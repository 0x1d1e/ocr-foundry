import path from 'node:path';
import esbuild from 'esbuild';
import { Browser } from 'playwright-core';
import { PNG } from 'pngjs';
import {
  bboxOverlapRatio,
  buildPhoto3DCameraAndMatrix,
  computeIgnoreRegions,
  projectUvPolygon,
  sampleCaptureConfig,
} from '../synth/captureMath';
import { buildOverlaySvg, DEFAULT_OVERLAY_OPTIONS } from '../synth/overlayRenderer';
import { SeededRandom } from '../synth/prng';
import { KhmerStressPresetId, SpectrifyConfig } from '../synth/spectrify';
import {
  BBox,
  CaptureMode,
  DatasetSplit,
  PageAnnotation,
} from '../synth/types';
import { createSafePage } from './browser';
import { StageAResult } from './stageA';
import { WEB_ROOT_DIR } from './webRoot';

let cachedBundleCode: string | null = null;

async function getStageBBundle(rootDir = WEB_ROOT_DIR): Promise<string> {
  if (cachedBundleCode) return cachedBundleCode;
  const entry = path.resolve(rootDir, 'src/pipeline/stageBClient.ts');
  const res = await esbuild.build({
    entryPoints: [entry],
    bundle: true,
    write: false,
    format: 'iife',
    globalName: 'StageB',
    platform: 'browser',
    target: 'es2022',
    minify: false,
  });
  cachedBundleCode = res.outputFiles[0].text;
  return cachedBundleCode;
}

function dataUrlToBuffer(dataUrl: string): Buffer {
  const idx = dataUrl.indexOf(',');
  return Buffer.from(dataUrl.slice(idx + 1), 'base64');
}

export function cropPngFromDecoded(src: PNG, bbox: BBox, pad = 4): Buffer {
  const x0 = Math.max(0, Math.min(src.width - 1, Math.floor(bbox[0] - pad)));
  const y0 = Math.max(0, Math.min(src.height - 1, Math.floor(bbox[1] - pad)));
  const x1 = Math.max(x0 + 1, Math.min(src.width, Math.ceil(bbox[0] + bbox[2] + pad)));
  const y1 = Math.max(y0 + 1, Math.min(src.height, Math.ceil(bbox[1] + bbox[3] + pad)));
  const cw = Math.max(1, x1 - x0);
  const ch = Math.max(1, y1 - y0);

  const dst = new PNG({ width: cw, height: ch });
  PNG.bitblt(src, dst, x0, y0, cw, ch, 0, 0);
  return PNG.sync.write(dst);
}

export function cropPngRegion(pngBuffer: Buffer, bbox: BBox, pad = 4): Buffer {
  return cropPngFromDecoded(PNG.sync.read(pngBuffer), bbox, pad);
}

export interface StageBOutput {
  capturedPng: Buffer;
  overlayPng?: Buffer;
  tableCrops: Array<{ tableId: string; png: Buffer }>;
  annotation: PageAnnotation;
}

/**
 * Stage B: Applies deterministic capture simulation (clean / 2D scan / 3D Three.js phone photo),
 * transforms EVERY annotation polygon via exact shared captureMath, computes visibility/ignore flags,
 * crops table images, and optionally renders the debug overlay PNG.
 */
export async function runStageB(
  browser: Browser,
  stageA: StageAResult,
  options: {
    docId: string;
    seed: number;
    split: DatasetSplit;
    captureMode: CaptureMode;
    rng: SeededRandom;
    renderOverlay: boolean;
    rootDir?: string;
    spectrifyEnabled?: boolean;
    spectrifyConfig?: SpectrifyConfig;
    khmerStressPreset?: KhmerStressPresetId;
  }
): Promise<StageBOutput> {
  const cap = sampleCaptureConfig(options.rng, options.captureMode, stageA.width, stageA.height, {
    spectrifyEnabled: options.spectrifyEnabled,
    spectrifyConfig: options.spectrifyConfig,
    khmerStressPreset: options.khmerStressPreset,
  });
  const cached3D = cap.params.mode === 'photo' ? buildPhoto3DCameraAndMatrix(cap.params) : undefined;
  const ignoreRegions = computeIgnoreRegions(cap.params, cached3D);

  // Transform all Stage A UV-space polygons through the exact capture transform
  const subDivs = cap.params.mode === 'photo' ? 5 : cap.params.mode === 'scan' ? 3 : 1;

  const transformedElements = stageA.elements.map((el) => {
    const proj = projectUvPolygon(el.uv_polygon, cap.params, subDivs, cached3D);
    let maxOcc = 0;
    for (const ig of ignoreRegions) {
      maxOcc = Math.max(maxOcc, bboxOverlapRatio(proj.bbox, ig.bbox));
    }
    const vis = Number(Math.max(0, 1 - maxOcc).toFixed(3));
    return {
      ...el,
      bbox: proj.bbox,
      polygon: proj.polygon,
      area: Number((proj.bbox[2] * proj.bbox[3]).toFixed(1)),
      visibility: vis,
      ignore: vis < 0.45,
    };
  });

  const transformedLines = stageA.lines.map((ln) => {
    const proj = projectUvPolygon(ln.uv_polygon!, cap.params, Math.min(3, subDivs), cached3D);
    let maxOcc = 0;
    for (const ig of ignoreRegions) {
      maxOcc = Math.max(maxOcc, bboxOverlapRatio(proj.bbox, ig.bbox));
    }
    return {
      ...ln,
      bbox: proj.bbox,
      polygon: proj.polygon,
      visible: maxOcc < 0.55,
      ignore: maxOcc >= 0.55 ? true : undefined,
    };
  });

  const transformedWords = stageA.words.map((wd) => {
    const proj = projectUvPolygon(wd.uv_polygon!, cap.params, 1, cached3D);
    return {
      ...wd,
      bbox: proj.bbox,
      polygon: proj.polygon,
    };
  });

  const transformedTables = stageA.tables.map((tbl, tIdx) => {
    const tProj = projectUvPolygon(tbl.uv_polygon, cap.params, subDivs, cached3D);
    const cells = tbl.cells.map((c) => {
      const cProj = projectUvPolygon(c.uv_polygon, cap.params, Math.min(3, subDivs), cached3D);
      return {
        ...c,
        bbox: cProj.bbox,
        polygon: cProj.polygon,
      };
    });
    return {
      ...tbl,
      bbox: tProj.bbox,
      polygon: tProj.polygon,
      cells,
      crop_path: `tables/${options.docId}_tbl_${tIdx + 1}.png`,
    };
  });

  const transformedKieFields = stageA.kieFields.map((kf) => {
    const proj = projectUvPolygon(kf.uv_polygon, cap.params, Math.min(3, subDivs), cached3D);
    return {
      ...kf,
      bbox: proj.bbox,
      polygon: proj.polygon,
    };
  });

  const avgVis =
    transformedElements.length > 0
      ? transformedElements.reduce((s, e) => s + e.visibility, 0) / transformedElements.length
      : 1;

  // Render captured image inside Chromium (WebGL Three.js for 'photo', 2D Canvas mesh warp for 'scan')
  let capturedPng: Buffer = stageA.cleanPng;
  let maxProjErr = 0;
  let overlayPng: Buffer | undefined;

  const needsBrowserStageB = cap.params.mode !== 'clean' || options.renderOverlay;
  const page = needsBrowserStageB
    ? await createSafePage(browser, {
        width: stageA.width,
        height: stageA.height,
      })
    : null;

  try {
    if (page) {
      const bundleCode = await getStageBBundle(options.rootDir);
      await page.setContent(
        '<!doctype html><html><head><script>window.__name=function(f){return f;};</script></head><body style="margin:0;background:#111;"></body></html>'
      );
      await page.addScriptTag({ content: bundleCode });

      const cleanDataUrl = `data:image/png;base64,${stageA.cleanPng.toString('base64')}`;

      if (cap.params.mode === 'photo') {
        const res = await page.evaluate(
          ({ imgUrl, p, s }) => (window as unknown as { StageB: typeof import('./stageBClient') }).StageB.renderPhoto3D(imgUrl, p, s),
          { imgUrl: cleanDataUrl, p: cap.params, s: options.seed }
        );
        capturedPng = dataUrlToBuffer(res.pngDataUrl);
        maxProjErr = res.maxMeshCheckErrPx;
      } else if (cap.params.mode === 'scan') {
        const res = await page.evaluate(
          ({ imgUrl, p, s }) => (window as unknown as { StageB: typeof import('./stageBClient') }).StageB.renderScan2D(imgUrl, p, s),
          { imgUrl: cleanDataUrl, p: cap.params, s: options.seed }
        );
        capturedPng = dataUrlToBuffer(res.pngDataUrl);
        maxProjErr = res.maxMeshCheckErrPx;
      }
    }

    const annotation: PageAnnotation = {
      id: options.docId,
      seed: options.seed,
      split: options.split,
      template_id: stageA.templateId,
      document_type: stageA.docType,
      language_mode: stageA.languageMode,
      capture_mode: options.captureMode,
      fonts_used: stageA.fontsUsed,
      clean_image: `images/${options.docId}_clean.png`,
      captured_image: `images/${options.docId}.png`,
      overlay_image: options.renderOverlay ? `overlays/${options.docId}_overlay.png` : undefined,
      width: cap.params.outWidth,
      height: cap.params.outHeight,
      clean_width: stageA.width,
      clean_height: stageA.height,
      elements: transformedElements,
      reading_order: stageA.readingOrder,
      lines: transformedLines,
      words: transformedWords,
      tables: transformedTables,
      kie_fields: transformedKieFields,
      kie_links: stageA.kieLinks,
      markdown: stageA.markdown,
      html: stageA.html,
      quality: {
        visibility_score: Number(avgVis.toFixed(3)),
        blur_level: cap.blurLevel,
        skew_angle_deg: cap.skewAngleDeg,
        dpi_effective: cap.dpiEffective,
        has_occlusion: ignoreRegions.length > 0,
        ignore_regions: ignoreRegions,
        max_projection_error_px: maxProjErr,
      },
      degradations: cap.degradations,
      capture_params: cap.params as unknown as Record<string, unknown>,
    };

    if (options.renderOverlay && page) {
      const svg = buildOverlaySvg(annotation, DEFAULT_OVERLAY_OPTIONS);
      const capDataUrl = `data:image/png;base64,${capturedPng.toString('base64')}`;
      const ovUrl = await page.evaluate(
        ({ cUrl, s }) => (window as unknown as { StageB: typeof import('./stageBClient') }).StageB.renderOverlayPng(cUrl, s),
        { cUrl: capDataUrl, s: svg }
      );
      overlayPng = dataUrlToBuffer(ovUrl);
    }

    const decodedCaptured = transformedTables.length > 0 ? PNG.sync.read(capturedPng) : null;
    const tableCrops = decodedCaptured
      ? transformedTables.map((tbl, idx) => ({
          tableId: `${options.docId}_tbl_${idx + 1}`,
          png: cropPngFromDecoded(decodedCaptured, tbl.bbox, 6),
        }))
      : [];

    return {
      capturedPng,
      overlayPng,
      tableCrops,
      annotation,
    };
  } finally {
    if (page) {
      await page.close();
    }
  }
}
