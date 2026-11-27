#!/usr/bin/env tsx
import { launchSynthesisBrowser } from '../pipeline/browser';
import { generateDataset } from '../pipeline/generator';
import { runKhmerShapingSelfTest } from '../pipeline/selfTest';
import { KhmerStressPresetId } from '../synth/spectrify';
import { CaptureCliMode, DatasetSplit, LanguageMode } from '../synth/types';

function parseLanguages(raw?: string): Record<LanguageMode, number> {
  if (!raw) return { khmer: 0.4, english: 0.3, mixed: 0.3 };
  const weights: Record<LanguageMode, number> = { khmer: 0, english: 0, mixed: 0 };
  const parts = raw.split(',').map((p) => p.trim()).filter(Boolean);
  for (const part of parts) {
    if (part.includes(':')) {
      const [k, v] = part.split(':');
      const key = k.trim().toLowerCase() as LanguageMode;
      if (key in weights) weights[key] = Number(v) || 0;
    } else {
      const key = part.toLowerCase() as LanguageMode;
      if (key in weights) weights[key] = 1;
    }
  }
  const sum = weights.khmer + weights.english + weights.mixed;
  if (sum <= 0) return { khmer: 0.4, english: 0.3, mixed: 0.3 };
  return {
    khmer: Number((weights.khmer / sum).toFixed(3)),
    english: Number((weights.english / sum).toFixed(3)),
    mixed: Number((weights.mixed / sum).toFixed(3)),
  };
}

function parseArgs(argv: string[]) {
  const args: Record<string, string | boolean> = {};
  for (let i = 0; i < argv.length; i++) {
    const token = argv[i];
    if (!token.startsWith('--')) continue;
    const eqIdx = token.indexOf('=');
    if (eqIdx !== -1) {
      args[token.slice(2, eqIdx)] = token.slice(eqIdx + 1);
    } else {
      const key = token.slice(2);
      const next = argv[i + 1];
      if (!next || next.startsWith('--')) {
        args[key] = true;
      } else {
        args[key] = next;
        i++;
      }
    }
  }
  return args;
}

function printHelp() {
  console.log(`KhmerDoc Synth CLI — Synthetic Khmer & English Document OCR Dataset Generator

Usage:
  npm run generate -- [options]

Options:
  --count <n>          Number of pages to generate (default: 20)
  --seed <n>           Deterministic PRNG seed (default: 42)
  --out <dir>          Output directory (default: ./sample_output)
  --languages <spec>   Language mix, e.g. "khmer:0.4,english:0.3,mixed:0.3" or "khmer,mixed"
  --doc-types <list>   Comma-separated template IDs, doc types, or categories (default: all 66)
  --capture <mode>     clean | scan | photo | mixed (default: mixed)
  --split <split>      auto | train | val | test (default: auto = 75/15/10)
  --workers <n>        Parallel Chromium page workers (default: 2)
  --spectrify          Enable Spectrify 31-band physically-grounded camera/material rendering
  --khmer-stress <id>  Khmer OCR stress preset (subscripts_superscripts | diacritic_visibility | low_resolution | complex_clusters | tight_text_crops | reflective_uneven)
  --no-overlay         Skip rendering debug overlay PNGs
  --self-test-only     Run only the Chromium Khmer shaping self-test and exit
  --help               Show this help message
`);
}

async function main() {
  const args = parseArgs(process.argv.slice(2));
  if (args.help) {
    printHelp();
    return;
  }

  if (args['self-test-only']) {
    const browser = await launchSynthesisBrowser();
    try {
      const report = await runKhmerShapingSelfTest(browser);
      console.log(`Khmer shaping self-test PASSED (${report.clusters.length} cluster checks on Chromium ${report.chromiumVersion}).`);
      for (const c of report.clusters.slice(0, 6)) {
        console.log(`  ✓ [${c.font}] ${c.cluster} (${c.label}) — ratio=${c.widthRatio}, h=${c.inkHeight}px, ink=${c.inkPixels}`);
      }
    } finally {
      await browser.close();
    }
    return;
  }

  const count = Math.max(1, Number(args.count ?? 20));
  const seed = Number(args.seed ?? 42);
  const outDir = String(args.out ?? 'sample_output');
  const languages = parseLanguages(typeof args.languages === 'string' ? args.languages : undefined);
  const docTypes =
    typeof args['doc-types'] === 'string'
      ? args['doc-types'].split(',').map((s) => s.trim()).filter(Boolean)
      : undefined;
  const capture = (String(args.capture ?? 'mixed') as CaptureCliMode);
  const splitSpec = (String(args.split ?? 'auto') as DatasetSplit | 'auto');
  const workers = Math.max(1, Number(args.workers ?? 2));
  const renderOverlay = !args['no-overlay'];
  const spectrifyEnabled = Boolean(args.spectrify);
  const khmerStressPreset =
    typeof args['khmer-stress'] === 'string'
      ? (args['khmer-stress'] as KhmerStressPresetId)
      : undefined;

  console.log(
    `Starting KhmerDoc Synth: count=${count}, seed=${seed}, capture=${capture}, spectrify=${spectrifyEnabled || Boolean(khmerStressPreset)}, workers=${workers}, out=${outDir}`
  );
  const t0 = Date.now();
  const metadata = await generateDataset({
    count,
    seed,
    outDir,
    languages,
    docTypes,
    capture,
    splitSpec,
    workers,
    renderOverlay,
    spectrifyEnabled,
    khmerStressPreset,
    onProgress: (done, total, docId) => {
      console.log(`  [${done}/${total}] generated ${docId}`);
    },
  });

  const elapsedSec = ((Date.now() - t0) / 1000).toFixed(1);
  console.log(`\nCompleted ${metadata.count} pages in ${elapsedSec}s -> ${outDir}`);
  console.log(`  Self-test: ${metadata.self_test.passed ? 'PASSED' : 'FAILED'} (${metadata.self_test.clusters.length} checks)`);
  console.log(`  Templates used: ${metadata.templates_used.length} | Fonts used: ${metadata.fonts_used.length} | Degradations: ${metadata.degradations_used.length}`);
  console.log(`  Splits: train=${metadata.splits.train}, val=${metadata.splits.val}, test=${metadata.splits.test}`);
}

main().catch((err) => {
  console.error(err);
  process.exit(1);
});
