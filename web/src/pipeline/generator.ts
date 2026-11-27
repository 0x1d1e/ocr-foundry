import fs from 'node:fs';
import path from 'node:path';
import { Browser } from 'playwright-core';
import { loadCorpusFromDisk } from '../synth/corpus';
import { derivePageSeed, SeededRandom } from '../synth/prng';
import { KhmerStressPresetId, SpectrifyConfig } from '../synth/spectrify';
import { TEMPLATE_CATALOG } from '../synth/templates';
import {
  CaptureCliMode,
  CaptureMode,
  CocoDataset,
  DatasetMetadata,
  DatasetSplit,
  DegradationType,
  LanguageMode,
  LAYOUT_CLASSES,
  PageAnnotation,
} from '../synth/types';
import { launchSynthesisBrowser } from './browser';
import { runKhmerShapingSelfTest } from './selfTest';
import { runStageA } from './stageA';
import { runStageB } from './stageB';

export interface GenerateDatasetOptions {
  count: number;
  seed: number;
  outDir: string;
  languages: Record<LanguageMode, number>;
  docTypes?: string[]; // template IDs or docType names
  capture: CaptureCliMode;
  splitSpec: DatasetSplit | 'auto';
  workers: number;
  renderOverlay: boolean;
  spectrifyEnabled?: boolean;
  khmerStressPreset?: KhmerStressPresetId;
  browser?: Browser;
  onProgress?: (completed: number, total: number, docId: string) => void;
}

export interface SinglePageSynthesisRequest {
  seed: number;
  templateId: string;
  languageMode: LanguageMode;
  captureMode: CaptureMode;
  forcedKhmerFontId?: string;
  renderOverlay?: boolean;
  spectrifyEnabled?: boolean;
  spectrifyConfig?: SpectrifyConfig;
  khmerStressPreset?: KhmerStressPresetId;
}

export function pickSplitForIndex(index: number, total: number, splitSpec: DatasetSplit | 'auto'): DatasetSplit {
  if (splitSpec !== 'auto') return splitSpec;
  if (total <= 3) return index === 0 ? 'train' : index === 1 ? 'val' : 'test';
  const ratio = index / total;
  if (ratio < 0.75) return 'train';
  if (ratio < 0.9) return 'val';
  return 'test';
}

export function pickCaptureMode(rng: SeededRandom, mode: CaptureCliMode, index: number): CaptureMode {
  if (mode !== 'mixed') return mode;
  // Deterministic balanced mix ensuring clean, scan, and 3D photo all appear even in small 20-page runs
  const cycle: CaptureMode[] = ['photo', 'scan', 'photo', 'clean', 'scan'];
  return rng.bool(0.75) ? cycle[index % cycle.length] : rng.pick(['clean', 'scan', 'photo']);
}

export function buildCocoDataset(annotations: ReadonlyArray<PageAnnotation>, seed: number): CocoDataset {
  const categories = LAYOUT_CLASSES.map((name, i) => ({
    id: i + 1,
    name,
    supercategory:
      name === 'table'
        ? 'table'
        : name === 'figure' || name === 'chart' || name === 'logo'
          ? 'graphic'
          : name === 'stamp' || name === 'signature' || name === 'barcode_qr'
            ? 'mark'
            : 'text',
  }));

  const images: CocoDataset['images'] = [];
  const cocoAnns: CocoDataset['annotations'] = [];
  let annId = 1;

  annotations.forEach((page, idx) => {
    const imgId = idx + 1;
    images.push({
      id: imgId,
      file_name: page.captured_image,
      clean_file_name: page.clean_image,
      width: page.width,
      height: page.height,
      doc_id: page.id,
      split: page.split,
      capture_mode: page.capture_mode,
      language_mode: page.language_mode,
      template_id: page.template_id,
    });

    for (const el of page.elements) {
      const flatSeg: number[] = [];
      for (const [x, y] of el.polygon) {
        flatSeg.push(x, y);
      }
      cocoAnns.push({
        id: annId++,
        image_id: imgId,
        category_id: el.category_id,
        bbox: el.bbox,
        segmentation: [flatSeg],
        area: el.area,
        iscrowd: 0,
        reading_order: el.reading_order,
        parent_id: el.parent_id,
        language: el.language,
        ignore: el.ignore ? 1 : 0,
      });
    }
  });

  return {
    info: {
      description: 'KhmerDoc Synth — Synthetic Khmer & English Document Structure Dataset (COCO / DocLayNet format)',
      version: '1.0.0',
      seed,
      generated_at: new Date().toISOString(),
    },
    categories,
    images,
    annotations: cocoAnns,
  };
}

export async function synthesizeSinglePage(
  browser: Browser,
  req: SinglePageSynthesisRequest
): Promise<{
  cleanPng: Buffer;
  capturedPng: Buffer;
  overlayPng?: Buffer;
  annotation: PageAnnotation;
  tableCrops: Array<{ tableId: string; png: Buffer }>;
}> {
  const corpus = loadCorpusFromDisk();
  const pageSeed = req.seed >>> 0;
  const stageARng = new SeededRandom(derivePageSeed(pageSeed, 0, 'stageA'));
  const stageBRng = new SeededRandom(derivePageSeed(pageSeed, 0, 'stageB'));

  const stageA = await runStageA(browser, {
    templateId: req.templateId,
    languageMode: req.languageMode,
    rng: stageARng,
    corpus,
    forcedKhmerFontId: req.forcedKhmerFontId,
  });

  const docId = `live_${pageSeed}_${req.templateId.slice(0, 12)}`;
  const stageB = await runStageB(browser, stageA, {
    docId,
    seed: pageSeed,
    split: 'val',
    captureMode: req.captureMode,
    rng: stageBRng,
    renderOverlay: req.renderOverlay ?? true,
    spectrifyEnabled: req.spectrifyEnabled,
    spectrifyConfig: req.spectrifyConfig,
    khmerStressPreset: req.khmerStressPreset,
  });

  return {
    cleanPng: stageA.cleanPng,
    capturedPng: stageB.capturedPng,
    overlayPng: stageB.overlayPng,
    annotation: stageB.annotation,
    tableCrops: stageB.tableCrops,
  };
}

/**
 * Generates a full synthetic dataset on disk with deterministic per-page seeding,
 * startup Khmer shaping self-test, parallel worker pool, COCO layout JSON,
 * table crops + HTML/OTSL/Markdown, KIE JSON, full-page Markdown/HTML, overlays, and metadata.json.
 */
export async function generateDataset(options: GenerateDatasetOptions): Promise<DatasetMetadata> {
  const outRoot = path.resolve(options.outDir);
  const dirs = ['images', 'overlays', 'annotations', 'tables', 'kie', 'markdown'];
  for (const d of dirs) {
    fs.mkdirSync(path.join(outRoot, d), { recursive: true });
  }

  const corpus = loadCorpusFromDisk();
  const eligibleTemplates =
    options.docTypes && options.docTypes.length > 0
      ? TEMPLATE_CATALOG.filter(
          (t) =>
            options.docTypes!.includes(t.id) ||
            options.docTypes!.includes(t.docType) ||
            options.docTypes!.includes(t.category)
        )
      : [...TEMPLATE_CATALOG];

  if (eligibleTemplates.length === 0) {
    throw new Error(`No templates matched --doc-types: ${options.docTypes?.join(', ')}`);
  }

  const ownsBrowser = !options.browser;
  const browser = options.browser ?? (await launchSynthesisBrowser());
  try {
    // Mandatory startup Khmer shaping self-test (fails fast if broken)
    const selfTest = await runKhmerShapingSelfTest(browser);

    // Pre-plan every page deterministically from base seed so worker scheduling never changes output
    const planRng = new SeededRandom(options.seed);
    const shuffledTemplates = planRng.shuffle(eligibleTemplates);

    const tasks = Array.from({ length: options.count }, (_, idx) => {
      const pageSeed = derivePageSeed(options.seed, idx, 'doc');
      const taskRng = new SeededRandom(pageSeed);
      const template = shuffledTemplates[idx % shuffledTemplates.length];
      const languageMode = taskRng.pickWeighted<LanguageMode>([
        { item: 'khmer', weight: options.languages.khmer },
        { item: 'english', weight: options.languages.english },
        { item: 'mixed', weight: options.languages.mixed },
      ]);
      const captureMode = pickCaptureMode(taskRng, options.capture, idx);
      const split = pickSplitForIndex(idx, options.count, options.splitSpec);
      const docId = `doc_${String(idx + 1).padStart(4, '0')}`;
      return { idx, docId, pageSeed, templateId: template.id, languageMode, captureMode, split };
    });

    const results: PageAnnotation[] = new Array(tasks.length);
    let nextTask = 0;
    let completed = 0;
    const workerCount = Math.max(1, Math.min(options.workers, tasks.length));

    const workerLoop = async () => {
      while (true) {
        const current = nextTask++;
        if (current >= tasks.length) break;
        const t = tasks[current];

        const stageARng = new SeededRandom(derivePageSeed(t.pageSeed, t.idx, 'stageA'));
        const stageBRng = new SeededRandom(derivePageSeed(t.pageSeed, t.idx, 'stageB'));

        const stageA = await runStageA(browser, {
          templateId: t.templateId,
          languageMode: t.languageMode,
          rng: stageARng,
          corpus,
        });

        const stageB = await runStageB(browser, stageA, {
          docId: t.docId,
          seed: t.pageSeed,
          split: t.split,
          captureMode: t.captureMode,
          rng: stageBRng,
          renderOverlay: options.renderOverlay,
          spectrifyEnabled: options.spectrifyEnabled,
          khmerStressPreset: options.khmerStressPreset,
        });

        // Write per-page outputs
        fs.writeFileSync(path.join(outRoot, 'images', `${t.docId}_clean.png`), stageA.cleanPng);
        fs.writeFileSync(path.join(outRoot, 'images', `${t.docId}.png`), stageB.capturedPng);
        if (stageB.overlayPng) {
          fs.writeFileSync(path.join(outRoot, 'overlays', `${t.docId}_overlay.png`), stageB.overlayPng);
        }

        fs.writeFileSync(
          path.join(outRoot, 'annotations', `${t.docId}.json`),
          JSON.stringify(stageB.annotation, null, 2),
          'utf-8'
        );

        // Export tables (crop PNG + HTML + OTSL + Markdown + JSON)
        stageB.annotation.tables.forEach((tbl, tIdx) => {
          const baseName = `${t.docId}_tbl_${tIdx + 1}`;
          const crop = stageB.tableCrops.find((c) => c.tableId === baseName);
          if (crop) {
            fs.writeFileSync(path.join(outRoot, 'tables', `${baseName}.png`), crop.png);
          }
          fs.writeFileSync(path.join(outRoot, 'tables', `${baseName}.html`), tbl.html, 'utf-8');
          fs.writeFileSync(path.join(outRoot, 'tables', `${baseName}.otsl.txt`), tbl.otsl.join(' '), 'utf-8');
          fs.writeFileSync(path.join(outRoot, 'tables', `${baseName}.md`), tbl.markdown, 'utf-8');
          fs.writeFileSync(path.join(outRoot, 'tables', `${baseName}.json`), JSON.stringify(tbl, null, 2), 'utf-8');
        });

        // Export KIE JSON
        fs.writeFileSync(
          path.join(outRoot, 'kie', `${t.docId}_kie.json`),
          JSON.stringify(
            {
              doc_id: t.docId,
              template_id: stageB.annotation.template_id,
              fields: stageB.annotation.kie_fields,
              links: stageB.annotation.kie_links,
            },
            null,
            2
          ),
          'utf-8'
        );

        // Export full-page Markdown & HTML parse targets
        fs.writeFileSync(path.join(outRoot, 'markdown', `${t.docId}.md`), stageB.annotation.markdown, 'utf-8');
        fs.writeFileSync(path.join(outRoot, 'markdown', `${t.docId}.html`), stageB.annotation.html, 'utf-8');

        results[current] = stageB.annotation;
        completed++;
        options.onProgress?.(completed, tasks.length, t.docId);
      }
    };

    await Promise.all(Array.from({ length: workerCount }, () => workerLoop()));

    // Write COCO layout JSON
    const coco = buildCocoDataset(results, options.seed);
    fs.writeFileSync(path.join(outRoot, 'coco_layout.json'), JSON.stringify(coco, null, 2), 'utf-8');

    // Aggregate metadata.json
    const splits: Record<DatasetSplit, number> = { train: 0, val: 0, test: 0 };
    const templatesSet = new Set<string>();
    const fontsSet = new Set<string>();
    const degradationsSet = new Set<DegradationType>();

    const pagesSummary = results.map((p) => {
      splits[p.split]++;
      templatesSet.add(p.template_id);
      p.fonts_used.forEach((f) => fontsSet.add(f));
      p.degradations.forEach((d) => degradationsSet.add(d.type));
      return {
        id: p.id,
        seed: p.seed,
        split: p.split,
        template_id: p.template_id,
        document_type: p.document_type,
        language_mode: p.language_mode,
        capture_mode: p.capture_mode,
        clean_image: p.clean_image,
        captured_image: p.captured_image,
        overlay_image: p.overlay_image,
        annotation_path: `annotations/${p.id}.json`,
        markdown_path: `markdown/${p.id}.md`,
        element_count: p.elements.length,
        table_count: p.tables.length,
        kie_link_count: p.kie_links.length,
        line_count: p.lines.length,
        degradation_count: p.degradations.length,
        max_projection_error_px: p.quality.max_projection_error_px ?? 0,
      };
    });

    const metadata: DatasetMetadata = {
      generator: 'KhmerDoc Synth',
      version: '1.0.0',
      seed: options.seed,
      count: results.length,
      capture_mode: options.capture,
      language_weights: options.languages,
      splits,
      templates_used: Array.from(templatesSet).sort(),
      fonts_used: Array.from(fontsSet).sort(),
      degradations_used: Array.from(degradationsSet).sort(),
      self_test: selfTest,
      pages: pagesSummary,
    };

    fs.writeFileSync(path.join(outRoot, 'metadata.json'), JSON.stringify(metadata, null, 2), 'utf-8');
    return metadata;
  } finally {
    if (ownsBrowser) {
      await browser.close();
    }
  }
}
