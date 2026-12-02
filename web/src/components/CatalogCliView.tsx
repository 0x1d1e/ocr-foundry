import React, { useEffect, useMemo, useRef, useState } from 'react';
import { Check, Copy, RefreshCw } from 'lucide-react';
import { CapabilitiesResponse, FoundryInfoResponse } from '../foundry/types';
import { DEGRADATION_CATALOG } from '../synth/captureMath';
import { FONT_CATALOG } from '../synth/fonts';
import { KHMER_STRESS_PRESETS, KhmerStressPresetId } from '../synth/spectrify';
import { TEMPLATE_CATALOG } from '../synth/templates';
import { KhmerSelfTestReport } from '../synth/types';

interface CatalogCliViewProps {
  selfTest: KhmerSelfTestReport | null;
  onRefreshSelfTest: () => Promise<void>;
  refreshingSelfTest: boolean;
  sampleByTemplate?: Record<string, string>;
  onInspectSample?: (docId: string) => void;
  capabilities?: CapabilitiesResponse | null;
  foundryInfo?: FoundryInfoResponse | null;
}

type FoundryCliSubcmd = 'generate' | 'layout' | 'verify' | 'view' | 'combine' | 'evaluate' | 'benchmark' | 'web';

const FOUNDRY_CLI_TEMPLATES: Record<FoundryCliSubcmd, string> = {
  generate: 'ocr-foundry generate --config configs/generate.yml --corpus corpus/corpus.txt --fonts fonts/ --output output/lines --storage both',
  layout: 'ocr-foundry layout --config configs/layout.yml --corpus corpus/corpus.txt --fonts fonts/ --output output/layout --enable-tables',
  verify: 'ocr-foundry verify --fonts fonts/ --output-dir output/verify --min 0.1 --max 0.9 --count 5',
  view: 'ocr-foundry view --lmdb output/lines/train/lmdb --summary',
  combine: 'ocr-foundry combine --config configs/combine.yml',
  evaluate: 'ocr-foundry evaluate --reference ref.jsonl --predictions pred.jsonl --normalization NFC --word-tokenization',
  benchmark: 'ocr-foundry benchmark compare --suite benchmarks/sample --normalization NFC --format markdown',
  web: 'ocr-foundry web --host 127.0.0.1 --port 8000 --workspace ./output --open',
};

export const CatalogCliView: React.FC<CatalogCliViewProps> = ({
  selfTest,
  onRefreshSelfTest,
  refreshingSelfTest,
  sampleByTemplate,
  onInspectSample,
  capabilities,
  foundryInfo,
}) => {
  const [foundryCmd, setFoundryCmd] = useState<FoundryCliSubcmd>('generate');
  const [foundryCustomCmd, setFoundryCustomCmd] = useState<string>(FOUNDRY_CLI_TEMPLATES.generate);
  const [copiedFoundry, setCopiedFoundry] = useState(false);
  const [count, setCount] = useState(200);
  const [seed, setSeed] = useState(42);
  const [capture, setCapture] = useState<'mixed' | 'photo' | 'scan' | 'clean'>('mixed');
  const [workers, setWorkers] = useState(4);
  const [split, setSplit] = useState<'auto' | 'train' | 'val' | 'test'>('auto');
  const [outDir, setOutDir] = useState('./dataset_out');
  const [kmWeight, setKmWeight] = useState(40);
  const [enWeight, setEnWeight] = useState(30);
  const [mixWeight, setMixWeight] = useState(30);
  const [cliSpectrify, setCliSpectrify] = useState(true);
  const [cliStress, setCliStress] = useState<KhmerStressPresetId>('none');
  const [copied, setCopied] = useState(false);
  const [templateQuery, setTemplateQuery] = useState('');
  const [templateCat, setTemplateCat] = useState('all');
  const [selfTestFont, setSelfTestFont] = useState('all');
  const copyTimerRef = useRef<number | null>(null);

  useEffect(() => {
    return () => {
      if (copyTimerRef.current !== null) {
        window.clearTimeout(copyTimerRef.current);
      }
    };
  }, []);

  const selfTestFonts = useMemo(() => {
    if (!selfTest) return [];
    return Array.from(new Set(selfTest.clusters.map((c) => c.font)));
  }, [selfTest]);

  const filteredClusters = useMemo(() => {
    if (!selfTest) return [];
    if (selfTestFont === 'all') return selfTest.clusters;
    return selfTest.clusters.filter((c) => c.font === selfTestFont);
  }, [selfTest, selfTestFont]);

  const templateCategories = useMemo(
    () => Array.from(new Set(TEMPLATE_CATALOG.map((t) => t.category))),
    []
  );

  const filteredTemplates = useMemo(() => {
    const q = templateQuery.trim().toLowerCase();
    return TEMPLATE_CATALOG.filter((t) => {
      if (templateCat !== 'all' && t.category !== templateCat) return false;
      if (
        q &&
        !t.id.toLowerCase().includes(q) &&
        !t.name.toLowerCase().includes(q) &&
        !t.docType.toLowerCase().includes(q) &&
        !t.difficultCases.some((c) => c.toLowerCase().includes(q))
      ) {
        return false;
      }
      return true;
    });
  }, [templateQuery, templateCat]);

  const weightSum = kmWeight + enWeight + mixWeight;

  const cliCommand = useMemo(() => {
    const norm = weightSum > 0 ? weightSum : 100;
    const langSpec = `khmer:${(kmWeight / norm).toFixed(2)},english:${(enWeight / norm).toFixed(2)},mixed:${(mixWeight / norm).toFixed(2)}`;
    const specFlag = cliSpectrify ? ' --spectrify' : '';
    const stressFlag = cliStress !== 'none' ? ` --khmer-stress ${cliStress}` : '';
    return `npm run generate -- --count ${count} --seed ${seed} --out ${outDir} --languages "${langSpec}" --capture ${capture} --split ${split} --workers ${workers}${specFlag}${stressFlag}`;
  }, [count, seed, outDir, kmWeight, enWeight, mixWeight, weightSum, capture, split, workers, cliSpectrify, cliStress]);

  const copyCommand = async () => {
    let ok = false;
    try {
      if (navigator.clipboard?.writeText) {
        await navigator.clipboard.writeText(cliCommand);
        ok = true;
      }
    } catch {
      ok = false;
    }
    if (!ok) {
      const ta = document.createElement('textarea');
      ta.value = cliCommand;
      ta.style.position = 'fixed';
      ta.style.opacity = '0';
      document.body.appendChild(ta);
      ta.select();
      try {
        document.execCommand('copy');
      } finally {
        document.body.removeChild(ta);
      }
    }
    setCopied(true);
    if (copyTimerRef.current !== null) {
      window.clearTimeout(copyTimerRef.current);
    }
    copyTimerRef.current = window.setTimeout(() => {
      setCopied(false);
      copyTimerRef.current = null;
    }, 1800);
  };

  return (
    <div className="mx-auto max-w-[1360px] space-y-8 px-6 py-6">
      <h1 id="studio-view-title" tabIndex={-1} className="studio-title text-xl font-semibold text-ink">
        Catalog and CLI
      </h1>
      <section className="grid grid-cols-2 gap-4 border-b border-rules pb-6 md:grid-cols-4">
        <div className=" border border-rules bg-paper p-4">
          <div className="font-mono text-2xl font-bold text-ink tabular-nums">{TEMPLATE_CATALOG.length}</div>
          <div className="mt-0.5 text-xs font-medium text-graphite">Document Templates</div>
        </div>
        <div className=" border border-rules bg-paper p-4">
          <div className="font-mono text-2xl font-bold text-ink tabular-nums">{FONT_CATALOG.length}</div>
          <div className="mt-0.5 text-xs font-medium text-graphite">Bundled OFL Fonts (12 Khmer + 8 Latin)</div>
        </div>
        <div className=" border border-rules bg-paper p-4">
          <div className="font-mono text-2xl font-bold text-ink tabular-nums">{DEGRADATION_CATALOG.length}</div>
          <div className="mt-0.5 text-xs font-medium text-graphite">Capture Degradations (Scan + 3D Photo)</div>
        </div>
        <div className=" border border-rules bg-paper p-4">
          <div className="font-mono text-2xl font-bold text-ink tabular-nums">
            {selfTest ? (selfTest.passed ? `${selfTest.clusters.length}/${selfTest.clusters.length}` : 'FAIL') : 'n/a'}
          </div>
          <div className="mt-0.5 text-xs font-medium text-graphite">Khmer Shaping Self-Test Checks</div>
        </div>
      </section>

      {/* Section 1: Startup Khmer Shaping Self-Test Report */}
      <section className=" border border-rules bg-paper p-5">
        {capabilities && !capabilities.doc_synth?.available && (
          <div className="mb-3 border border-ink bg-paper-alt px-3 py-2 text-xs text-ink">
            <strong>Doc-Synth worker unavailable:</strong>{' '}
            {capabilities.doc_synth?.reason || 'Node/Chromium worker offline'}. Live Chromium self-test requires Node + Playwright Chromium.
          </div>
        )}
        <div className="flex flex-wrap items-center justify-between gap-3 border-b border-rules pb-3">
          <div>
            <h2 className="text-base font-bold text-ink">Chromium Khmer Shaping Self-Test</h2>
            <p className="mt-0.5 text-xs text-graphite">
              Verifies HarfBuzz coeng subscripts, double subscripts, and stacked vowels before any batch starts.
              {selfTest ? ` Chromium ${selfTest.chromiumVersion}.` : ''}
            </p>
          </div>
          <div className="flex flex-wrap items-center gap-2">
            {selfTest && selfTestFonts.length > 1 && (
              <select
                aria-label="Filter self-test clusters by font"
                value={selfTestFont}
                onChange={(e) => setSelfTestFont(e.target.value)}
                className=" border border-rules bg-paper px-2.5 py-1.5 text-xs text-ink "
              >
                <option value="all">All fonts ({selfTest.clusters.length})</option>
                {selfTestFonts.map((f) => (
                  <option key={f} value={f}>
                    {f}
                  </option>
                ))}
              </select>
            )}
            <button
              type="button"
              disabled={refreshingSelfTest}
              onClick={onRefreshSelfTest}
              className="inline-flex items-center gap-1.5 border border-rules bg-paper px-3 py-1.5 text-xs font-medium text-ink hover:bg-paper-alt disabled:opacity-50"
            >
              <RefreshCw aria-hidden="true" className={`h-3.5 w-3.5 ${refreshingSelfTest ? 'animate-spin' : ''}`} />
              Re-run Self-Test
            </button>
          </div>
        </div>

        {selfTest ? (
          <div className="mt-3 max-h-[420px] overflow-auto">
            <table className="w-full text-left text-xs">
              <thead className="sticky top-0 bg-paper">
                <tr className="border-b border-rules text-graphite">
                  <th className="py-2 pr-4 font-medium">Cluster</th>
                  <th className="py-2 pr-4 font-medium">Font</th>
                  <th className="py-2 pr-4 font-medium">Description</th>
                  <th className="py-2 pr-4 text-right font-medium">Shaped / Decomposed</th>
                  <th className="py-2 pr-4 text-right font-medium">Ink Height</th>
                  <th className="py-2 text-right font-medium">Result</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-rules">
                {filteredClusters.map((c, idx) => (
                  <tr key={`${c.font}_${c.cluster}_${idx}`} className="hover:bg-paper-alt">
                    <td className="py-2 pr-4 text-base font-semibold text-ink">{c.cluster}</td>
                    <td className="py-2 pr-4 text-ink">{c.font}</td>
                    <td className="py-2 pr-4 text-graphite">{c.label}</td>
                    <td className="py-2 pr-4 text-right font-mono tabular-nums text-ink">
                      {c.shapedWidth} / {c.decomposedWidth} ({c.widthRatio})
                    </td>
                    <td className="py-2 pr-4 text-right font-mono tabular-nums text-ink">{c.inkHeight}px</td>
                    <td
                      className="py-2 text-right font-mono font-semibold text-ink"
                    >
                      {c.passed ? 'PASS' : 'FAIL'}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        ) : (
          <div className="py-6 text-center text-xs text-graphite">Loading self-test report...</div>
        )}
      </section>

      {/* Section 2A: OCR Foundry CLI Builder */}
      <section className=" border border-rules bg-paper p-5">
        <div className="flex flex-wrap items-center justify-between gap-3">
          <div>
            <h2 className="text-base font-bold text-ink">OCR Foundry CLI Builder</h2>
            <p className="mt-0.5 text-xs text-graphite">
              All 8 <code className="font-mono">ocr-foundry</code> subcommands.
            </p>
          </div>
          <div className="flex flex-wrap gap-1 bg-paper-alt p-1">
            {(['generate', 'layout', 'verify', 'view', 'combine', 'evaluate', 'benchmark', 'web'] as const).map(
              (sub) => (
                <button
                  key={sub}
                  type="button"
                  onClick={() => {
                    setFoundryCmd(sub);
                    setFoundryCustomCmd(FOUNDRY_CLI_TEMPLATES[sub]);
                  }}
                  className={` px-2.5 py-1 font-mono text-xs font-medium transition-colors ${
 foundryCmd === sub ? 'bg-paper text-ink ' : 'text-graphite hover:text-ink'
 }`}
                >
                  {sub}
                </button>
              )
            )}
          </div>
        </div>

        <div className="mt-3 flex items-center gap-2">
          <input
            type="text"
            value={foundryCustomCmd}
            onChange={(e) => setFoundryCustomCmd(e.target.value)}
            aria-label="OCR Foundry CLI command"
            className="flex-1 border border-ink bg-paper px-3.5 py-2.5 font-mono text-xs text-ink "
          />
          <button
            type="button"
            onClick={() => {
              void navigator.clipboard?.writeText(foundryCustomCmd).catch(() => {});
              setCopiedFoundry(true);
              window.setTimeout(() => setCopiedFoundry(false), 1600);
            }}
            className="btn inline-flex shrink-0 items-center gap-1.5 bg-paper-alt px-3 py-2.5 text-xs font-medium text-ink"
          >
            {copiedFoundry ? <Check aria-hidden="true" className="h-3.5 w-3.5 text-cobalt" /> : <Copy aria-hidden="true" className="h-3.5 w-3.5" />}
            {copiedFoundry ? 'Copied' : 'Copy'}
          </button>
        </div>

        {foundryInfo?.configs && foundryInfo.configs.length > 0 && (
          <details className="mt-3 border border-rules bg-paper-alt p-3 text-xs">
            <summary className="cursor-pointer font-semibold text-ink">
              Bundled YAML Recipes ({foundryInfo.configs.length})
            </summary>
            <div className="mt-2 grid grid-cols-1 gap-2 md:grid-cols-2">
              {foundryInfo.configs.map((c) => (
                <div key={c.name} className=" border border-rules bg-paper p-2.5">
                  <div className="font-mono font-semibold text-ink">{c.name}</div>
                  <pre className="mt-1 max-h-28 overflow-auto font-mono text-[10.5px] text-graphite">
                    {c.content}
                  </pre>
                </div>
              ))}
            </div>
          </details>
        )}
      </section>

      {/* Section 2: Doc-Synth Interactive CLI Command Builder */}
      <section className=" border border-rules bg-paper p-5">
        <h2 className="text-base font-bold text-ink">Doc-Synth Batch CLI Builder</h2>
        <p className="mt-0.5 text-xs text-graphite">
          Outputs images/, overlays/, annotations/, coco_layout.json, tables/ (cropped PNG + HTML + OTSL + MD), kie/, markdown/, and metadata.json.
        </p>

        <div className="mt-4 grid grid-cols-2 gap-4 sm:grid-cols-3 lg:grid-cols-6">
          <label className="text-xs">
            <span className="font-medium text-ink">Pages (--count)</span>
            <input
              type="number"
              min={1}
              value={count}
              onChange={(e) => setCount(Math.max(1, Number(e.target.value)))}
              className="mt-1 w-full border border-rules px-2.5 py-1.5 font-mono text-xs"
            />
          </label>
          <label className="text-xs">
            <span className="font-medium text-ink">Seed (--seed)</span>
            <input
              type="number"
              value={seed}
              onChange={(e) => setSeed(Number(e.target.value))}
              className="mt-1 w-full border border-rules px-2.5 py-1.5 font-mono text-xs"
            />
          </label>
          <label className="text-xs">
            <span className="font-medium text-ink">Capture (--capture)</span>
            <select
              value={capture}
              onChange={(e) => setCapture(e.target.value as typeof capture)}
              className="mt-1 w-full border border-rules bg-paper px-2 py-1.5 text-xs"
            >
              <option value="mixed">mixed</option>
              <option value="photo">photo (3D)</option>
              <option value="scan">scan (2D)</option>
              <option value="clean">clean</option>
            </select>
          </label>
          <label className="text-xs">
            <span className="font-medium text-ink">Split (--split)</span>
            <select
              value={split}
              onChange={(e) => setSplit(e.target.value as typeof split)}
              className="mt-1 w-full border border-rules bg-paper px-2 py-1.5 text-xs"
            >
              <option value="auto">auto (75/15/10)</option>
              <option value="train">train</option>
              <option value="val">val</option>
              <option value="test">test</option>
            </select>
          </label>
          <label className="text-xs">
            <span className="font-medium text-ink">Workers (--workers)</span>
            <input
              type="number"
              min={1}
              max={16}
              value={workers}
              onChange={(e) => setWorkers(Math.max(1, Number(e.target.value)))}
              className="mt-1 w-full border border-rules px-2.5 py-1.5 font-mono text-xs"
            />
          </label>
          <label className="text-xs">
            <span className="font-medium text-ink">Out Dir (--out)</span>
            <input
              type="text"
              value={outDir}
              onChange={(e) => setOutDir(e.target.value)}
              className="mt-1 w-full border border-rules px-2.5 py-1.5 font-mono text-xs"
            />
          </label>
        </div>

        <div className="mt-3 flex flex-wrap items-center gap-4 text-xs text-ink">
          <span className="font-medium">Language mix (%):</span>
          <label className="inline-flex items-center gap-1.5">
            <span>Khmer</span>
            <input
              type="number"
              min={0}
              max={100}
              value={kmWeight}
              onChange={(e) => setKmWeight(Number(e.target.value))}
              className="w-16 border border-rules px-2 py-1 font-mono"
            />
          </label>
          <label className="inline-flex items-center gap-1.5">
            <span>English</span>
            <input
              type="number"
              min={0}
              max={100}
              value={enWeight}
              onChange={(e) => setEnWeight(Number(e.target.value))}
              className="w-16 border border-rules px-2 py-1 font-mono"
            />
          </label>
          <label className="inline-flex items-center gap-1.5">
            <span>Mixed</span>
            <input
              type="number"
              min={0}
              max={100}
              value={mixWeight}
              onChange={(e) => setMixWeight(Number(e.target.value))}
              className="w-16 border border-rules px-2 py-1 font-mono"
            />
          </label>
          <span
            className={`font-mono text-[11px] tabular-nums ${
 weightSum === 100 ? 'text-graphite' : 'text-ink'
 }`}
          >
            Sum: {weightSum}%{weightSum !== 100 ? ' (auto-normalized)' : ''}
          </span>
          <span aria-hidden="true" className="text-graphite">|</span>
          <label className="inline-flex cursor-pointer items-center gap-1.5">
            <input
              type="checkbox"
              checked={cliSpectrify}
              onChange={(e) => setCliSpectrify(e.target.checked)}
              className="h-3.5 w-3.5 border-rules text-deep-cobalt"
            />
            <span className="font-medium text-ink">Spectrify (--spectrify)</span>
          </label>
          <label className="inline-flex items-center gap-1.5">
            <span>Khmer Stress</span>
            <select
              aria-label="CLI Khmer stress preset"
              value={cliStress}
              onChange={(e) => setCliStress(e.target.value as KhmerStressPresetId)}
              className=" border border-rules bg-paper px-2 py-1 text-xs"
            >
              <option value="none">None (varied)</option>
              {KHMER_STRESS_PRESETS.map((p) => (
                <option key={p.id} value={p.id}>
                  {p.name}
                </option>
              ))}
            </select>
          </label>
        </div>

        <div className="mt-4 flex items-center justify-between gap-3 border border-ink bg-paper px-4 py-3 font-mono text-xs text-ink">
          <code className="overflow-x-auto whitespace-nowrap">{cliCommand}</code>
          <button
            type="button"
            onClick={copyCommand}
            className="btn inline-flex shrink-0 items-center gap-1.5 bg-paper-alt px-2.5 py-1 text-[11px] font-medium text-ink"
          >
            {copied ? <Check aria-hidden="true" className="h-3.5 w-3.5 text-cobalt" /> : <Copy aria-hidden="true" className="h-3.5 w-3.5" />}
            {copied ? 'Copied' : 'Copy'}
          </button>
        </div>
      </section>

      {/* Section 3: 66 Templates Table */}
      <section className=" border border-rules bg-paper p-5">
        <div className="flex flex-wrap items-center justify-between gap-3">
          <h2 className="text-base font-bold text-ink">
            Document Templates ({filteredTemplates.length} / {TEMPLATE_CATALOG.length})
          </h2>
          <div className="flex flex-wrap items-center gap-2">
            <input
              type="search"
              value={templateQuery}
              onChange={(e) => setTemplateQuery(e.target.value)}
              placeholder="Search template, type, or case..."
              aria-label="Search templates"
              className="w-56 border border-rules bg-paper px-2.5 py-1.5 text-xs text-ink placeholder:text-graphite "
            />
            <select
              value={templateCat}
              onChange={(e) => setTemplateCat(e.target.value)}
              aria-label="Filter template category"
              className=" border border-rules bg-paper px-2.5 py-1.5 text-xs text-ink "
            >
              <option value="all">All categories ({templateCategories.length})</option>
              {templateCategories.map((c) => (
                <option key={c} value={c}>
                  {c.replace(/_/g, ' ')}
                </option>
              ))}
            </select>
          </div>
        </div>
        <div className="mt-3 max-h-[520px] overflow-auto">
          <table className="w-full text-left text-xs">
            <thead className="sticky top-0 bg-paper">
              <tr className="border-b border-rules text-graphite">
                <th className="py-2 pr-4 font-medium">Template ID</th>
                <th className="py-2 pr-4 font-medium">Name</th>
                <th className="py-2 pr-4 font-medium">Category</th>
                <th className="py-2 pr-4 text-right font-medium">Cols</th>
                <th className="py-2 pr-4 font-medium">Orientation</th>
                <th className="py-2 pr-4 font-medium">Difficult Cases</th>
                <th className="py-2 text-right font-medium">Sample</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-rules">
              {filteredTemplates.map((t) => {
                const sampleId = sampleByTemplate?.[t.id];
                return (
                  <tr key={t.id} className="hover:bg-paper-alt">
                    <td className="py-2 pr-4 font-mono text-[11px] text-ink">{t.id}</td>
                    <td className="py-2 pr-4 font-medium text-ink">{t.name}</td>
                    <td className="py-2 pr-4 text-graphite">{t.category.replace(/_/g, ' ')}</td>
                    <td className="py-2 pr-4 text-right font-mono tabular-nums text-ink">{t.columns}</td>
                    <td className="py-2 pr-4 text-graphite">{t.orientation}</td>
                    <td className="py-2 pr-4 text-graphite">{t.difficultCases.join(' · ')}</td>
                    <td className="py-2 text-right">
                      {sampleId && onInspectSample ? (
                        <button
                          type="button"
                          onClick={() => onInspectSample(sampleId)}
                          className="font-mono text-[11px] font-semibold text-deep-cobalt hover:underline"
                        >
                          {sampleId}
                        </button>
                      ) : (
                        <span className="font-mono text-[11px] text-graphite">:</span>
                      )}
                    </td>
                  </tr>
                );
              })}
            </tbody>
          </table>
        </div>
      </section>

      {/* Section 4: 20 OFL Fonts + 18 Degradations */}
      <div className="grid grid-cols-1 gap-6 lg:grid-cols-2">
        <section className=" border border-rules bg-paper p-5">
          <h2 className="text-base font-bold text-ink">Bundled OFL Fonts ({FONT_CATALOG.length})</h2>
          <div className="mt-3 divide-y divide-rules text-xs">
            {FONT_CATALOG.map((f) => (
              <div key={f.id} className="flex items-center justify-between py-2">
                <div>
                  <span className="font-semibold text-ink">{f.family}</span>
                  <span className="ml-2 text-graphite">
                    {f.script} · {f.style} · {f.license}
                  </span>
                </div>
                <span className="font-mono text-[11px] text-graphite">{f.weights.join('/')}</span>
              </div>
            ))}
          </div>
        </section>

        <section className=" border border-rules bg-paper p-5">
          <h2 className="text-base font-bold text-ink">Capture Degradations ({DEGRADATION_CATALOG.length})</h2>
          <div className="mt-3 divide-y divide-rules text-xs">
            {DEGRADATION_CATALOG.map((d) => (
              <div key={d.type} className="py-2">
                <div className="flex items-center justify-between">
                  <span className="font-semibold text-ink">{d.label}</span>
                  <span className="font-mono text-[11px] text-graphite">{d.mode}</span>
                </div>
                <p className="mt-0.5 text-graphite">{d.description}</p>
              </div>
            ))}
          </div>
        </section>
      </div>
    </div>
  );
};
