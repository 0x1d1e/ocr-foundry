import React, { useEffect, useRef, useState } from 'react';
import { Loader2, Play, Rocket } from 'lucide-react';
import {
  CapabilitiesResponse,
  JobLaunchResponse,
  JobStatusResponse,
  LayoutPreviewResponse,
} from '../foundry/types';

interface FoundryLayoutLabProps {
  capabilities: CapabilitiesResponse | null;
}

const DEFAULT_CORPUS = [
  'ព្រះរាជាណាចក្រកម្ពុជា',
  'ជាតិ សាសនា ព្រះមហាក្សត្រ',
  'Invoice #INV-2026-0891 — Mekong Logistics Co.',
  'វិក្កយបត្រអាករលើតម្លៃបន្ថែម (VAT 10%)',
  'Item: Laser Printer Toner · Qty: 2 · $180.00',
  'កាលបរិច្ឆេទ៖ ថ្ងៃទី ១៥ ខែ មីនា ឆ្នាំ ២០២៦',
  'Total Amount Due: 1,420,000 KHR ($355.00)',
  'ស្ដ្រីខ្មែរ អភិវឌ្ឍន៍បច្ចេកវិទ្យា OCR ឆ្នាំ២០២៦',
].join('\n');

export const FoundryLayoutLab: React.FC<FoundryLayoutLabProps> = ({ capabilities }) => {
  const [corpusText, setCorpusText] = useState(DEFAULT_CORPUS);
  const [pageWidth, setPageWidth] = useState(1000);
  const [pageHeight, setPageHeight] = useState(1400);
  const [margin, setMargin] = useState(40);
  const [lineHeight, setLineHeight] = useState(48);
  const [lineSpacing, setLineSpacing] = useState(8);
  const [columns, setColumns] = useState(2);
  const [columnGap, setColumnGap] = useState(24);
  const [pageDirection, setPageDirection] = useState<'ltr' | 'rtl'>('ltr');
  const [writingMode, setWritingMode] = useState<'horizontal-tb' | 'vertical-rl' | 'vertical-lr'>('horizontal-tb');
  const [enableTables, setEnableTables] = useState(false);
  const [tableRows, setTableRows] = useState(3);
  const [tableColumns, setTableColumns] = useState(3);
  const [includeWords, setIncludeWords] = useState(true);
  const [includeBaseline, setIncludeBaseline] = useState(true);
  const [includePolygon, setIncludePolygon] = useState(true);
  const [hierarchy, setHierarchy] = useState(true);
  const [multilingual, setMultilingual] = useState(true);
  const [seed, setSeed] = useState(42);

  // Page transforms & degradations
  const [pageScale, setPageScale] = useState(1.0);
  const [pageRotation, setPageRotation] = useState(0);
  const [pageFlip, setPageFlip] = useState<'none' | 'horizontal' | 'vertical'>('none');
  const [perspectivePreset, setPerspectivePreset] = useState(false);
  const [pageElastic, setPageElastic] = useState(0);
  const [pageContrast, setPageContrast] = useState(1.0);
  const [pageNoise, setPageNoise] = useState(0);

  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [preview, setPreview] = useState<LayoutPreviewResponse | null>(null);
  const [showAnnotationJson, setShowAnnotationJson] = useState(false);

  const [jobOutputDir, setJobOutputDir] = useState('layout_batch');
  const [jobCorpusPath, setJobCorpusPath] = useState('');
  const [jobStatus, setJobStatus] = useState<JobStatusResponse | null>(null);
  const [jobError, setJobError] = useState<string | null>(null);
  const pollRef = useRef<number | null>(null);

  useEffect(() => {
    return () => {
      if (pollRef.current !== null) window.clearInterval(pollRef.current);
    };
  }, []);

  const buildLayoutPayload = () => ({
    corpus_text: corpusText,
    lines: corpusText.split('\n').map((s) => s.trim()).filter(Boolean),
    page_width: pageWidth,
    page_height: pageHeight,
    margin,
    line_height: lineHeight,
    line_spacing: lineSpacing,
    columns,
    column_gap: columnGap,
    page_direction: pageDirection,
    writing_mode: writingMode,
    enable_tables: enableTables,
    table_rows: tableRows,
    table_columns: tableColumns,
    include_words: includeWords,
    include_baseline: includeBaseline,
    include_polygon: includePolygon,
    hierarchy,
    multilingual,
    seed,
    page_scale: pageScale,
    page_rotation: pageRotation,
    page_flip: pageFlip,
    page_perspective: perspectivePreset ? [0.02, 0.01, 0.98, 0.02, 0.97, 0.98, 0.01, 0.97] : null,
    page_elastic_amplitude: pageElastic,
    page_contrast: pageContrast,
    page_noise: pageNoise,
  });

  const runPreview = async (e: React.FormEvent) => {
    e.preventDefault();
    setBusy(true);
    setError(null);
    try {
      const resp = await fetch('/api/foundry/layout/preview', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify(buildLayoutPayload()),
      });
      const data = await resp.json().catch(() => ({}));
      if (!resp.ok) throw new Error(data.error || `HTTP ${resp.status}`);
      setPreview(data as LayoutPreviewResponse);
    } catch (err) {
      setError(err instanceof Error ? err.message : String(err));
    } finally {
      setBusy(false);
    }
  };

  const launchLayoutJob = async () => {
    setJobError(null);
    try {
      const resp = await fetch('/api/foundry/jobs/layout', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({
          ...buildLayoutPayload(),
          output_dir: jobOutputDir,
          corpus_path: jobCorpusPath || undefined,
        }),
      });
      const data = await resp.json().catch(() => ({}));
      if (!resp.ok) throw new Error(data.error || `HTTP ${resp.status}`);
      const launched = data as JobLaunchResponse;
      const job = launched.job ?? (data as JobStatusResponse);
      const jobId = launched.job_id ?? job.id;
      setJobStatus(job);

      if (pollRef.current !== null) window.clearInterval(pollRef.current);
      pollRef.current = window.setInterval(async () => {
        const jr = await fetch(`/api/jobs/${encodeURIComponent(jobId)}`);
        if (!jr.ok) return;
        const updated = (await jr.json()) as JobStatusResponse;
        setJobStatus(updated);
        if (updated.status === 'completed' || updated.status === 'failed') {
          if (pollRef.current !== null) {
            window.clearInterval(pollRef.current);
            pollRef.current = null;
          }
        }
      }, 1000);
    } catch (err) {
      setJobError(err instanceof Error ? err.message : String(err));
    }
  };

  return (
    <div className="mx-auto max-w-[1400px] space-y-6 px-6 py-6">
      <div className="border-b border-slate-200 pb-4">
        <h1 className="text-xl font-bold text-slate-900">Page Layout Composer (`ocr-foundry layout`)</h1>
        <p className="mt-1 text-sm text-slate-600">
          Compose lines into multi-column pages or tables with <code className="font-mono text-xs">LayoutConfig</code>,
          horizontal/vertical writing modes, word/baseline/polygon annotations, and geometric/photometric warps.
        </p>
      </div>

      <div className="grid grid-cols-1 gap-6 lg:grid-cols-[380px_minmax(0,1fr)]">
        <form onSubmit={runPreview} className="space-y-4 rounded-lg border border-slate-200 bg-white p-5">
          <div>
            <label htmlFor="layout-corpus" className="block text-xs font-semibold text-slate-700">
              Page Lines (one line per row)
            </label>
            <textarea
              id="layout-corpus"
              rows={5}
              value={corpusText}
              onChange={(e) => setCorpusText(e.target.value)}
              className="mt-1 w-full rounded-md border border-slate-300 px-2.5 py-2 font-mono text-xs text-slate-900 focus:border-blue-600 focus:outline-none"
            />
          </div>

          <div className="grid grid-cols-3 gap-2.5 text-xs">
            <label>
              <span className="font-medium text-slate-700">Width</span>
              <input
                type="number"
                min={200}
                value={pageWidth}
                onChange={(e) => setPageWidth(Number(e.target.value))}
                className="mt-1 w-full rounded border border-slate-300 px-2 py-1.5 font-mono"
              />
            </label>
            <label>
              <span className="font-medium text-slate-700">Height</span>
              <input
                type="number"
                min={200}
                value={pageHeight}
                onChange={(e) => setPageHeight(Number(e.target.value))}
                className="mt-1 w-full rounded border border-slate-300 px-2 py-1.5 font-mono"
              />
            </label>
            <label>
              <span className="font-medium text-slate-700">Margin</span>
              <input
                type="number"
                min={0}
                value={margin}
                onChange={(e) => setMargin(Number(e.target.value))}
                className="mt-1 w-full rounded border border-slate-300 px-2 py-1.5 font-mono"
              />
            </label>
          </div>

          <div className="grid grid-cols-4 gap-2 text-xs">
            <label>
              <span className="font-medium text-slate-700">Line H</span>
              <input
                type="number"
                min={16}
                value={lineHeight}
                onChange={(e) => setLineHeight(Number(e.target.value))}
                className="mt-1 w-full rounded border border-slate-300 px-2 py-1.5 font-mono"
              />
            </label>
            <label>
              <span className="font-medium text-slate-700">Spacing</span>
              <input
                type="number"
                min={0}
                value={lineSpacing}
                onChange={(e) => setLineSpacing(Number(e.target.value))}
                className="mt-1 w-full rounded border border-slate-300 px-2 py-1.5 font-mono"
              />
            </label>
            <label>
              <span className="font-medium text-slate-700">Cols</span>
              <input
                type="number"
                min={1}
                max={6}
                value={columns}
                onChange={(e) => setColumns(Math.max(1, Number(e.target.value)))}
                className="mt-1 w-full rounded border border-slate-300 px-2 py-1.5 font-mono"
              />
            </label>
            <label>
              <span className="font-medium text-slate-700">Gap</span>
              <input
                type="number"
                min={0}
                value={columnGap}
                onChange={(e) => setColumnGap(Number(e.target.value))}
                className="mt-1 w-full rounded border border-slate-300 px-2 py-1.5 font-mono"
              />
            </label>
          </div>

          <div className="grid grid-cols-3 gap-2 text-xs">
            <label>
              <span className="font-medium text-slate-700">Writing Mode</span>
              <select
                value={writingMode}
                onChange={(e) => setWritingMode(e.target.value as typeof writingMode)}
                className="mt-1 w-full rounded border border-slate-300 bg-white px-2 py-1.5"
              >
                <option value="horizontal-tb">horizontal-tb</option>
                <option value="vertical-rl">vertical-rl</option>
                <option value="vertical-lr">vertical-lr</option>
              </select>
            </label>
            <label>
              <span className="font-medium text-slate-700">Direction</span>
              <select
                value={pageDirection}
                onChange={(e) => setPageDirection(e.target.value as typeof pageDirection)}
                className="mt-1 w-full rounded border border-slate-300 bg-white px-2 py-1.5"
              >
                <option value="ltr">ltr</option>
                <option value="rtl">rtl</option>
              </select>
            </label>
            <label>
              <span className="font-medium text-slate-700">Seed</span>
              <input
                type="number"
                value={seed}
                onChange={(e) => setSeed(Number(e.target.value))}
                className="mt-1 w-full rounded border border-slate-300 px-2 py-1.5 font-mono"
              />
            </label>
          </div>

          {/* Tables & Annotations */}
          <div className="space-y-2 rounded-md border border-slate-200 bg-slate-50/70 p-3 text-xs">
            <div className="flex items-center justify-between">
              <label className="inline-flex cursor-pointer items-center gap-2 font-semibold text-slate-800">
                <input
                  type="checkbox"
                  checked={enableTables}
                  onChange={(e) => setEnableTables(e.target.checked)}
                  className="h-3.5 w-3.5 rounded border-slate-300 text-blue-700"
                />
                <span>Enable Tables</span>
              </label>
              {enableTables && (
                <div className="flex items-center gap-2 font-mono">
                  <input
                    type="number"
                    min={1}
                    max={12}
                    value={tableRows}
                    onChange={(e) => setTableRows(Number(e.target.value))}
                    aria-label="Table rows"
                    className="w-12 rounded border border-slate-300 px-1.5 py-0.5 text-center"
                  />
                  <span>×</span>
                  <input
                    type="number"
                    min={1}
                    max={8}
                    value={tableColumns}
                    onChange={(e) => setTableColumns(Number(e.target.value))}
                    aria-label="Table columns"
                    className="w-12 rounded border border-slate-300 px-1.5 py-0.5 text-center"
                  />
                </div>
              )}
            </div>
            <div className="grid grid-cols-2 gap-1.5 pt-1">
              {(
                [
                  ['Words', includeWords, setIncludeWords],
                  ['Baselines', includeBaseline, setIncludeBaseline],
                  ['Polygons', includePolygon, setIncludePolygon],
                  ['Hierarchy', hierarchy, setHierarchy],
                  ['Multilingual', multilingual, setMultilingual],
                ] as const
              ).map(([lbl, checked, setter]) => (
                <label key={lbl} className="inline-flex cursor-pointer items-center gap-1.5 text-slate-700">
                  <input
                    type="checkbox"
                    checked={checked}
                    onChange={(e) => setter(e.target.checked)}
                    className="h-3.5 w-3.5 rounded border-slate-300 text-blue-700"
                  />
                  <span>{lbl}</span>
                </label>
              ))}
            </div>
          </div>

          {/* Page Warps & Photometric */}
          <div className="space-y-2 rounded-md border border-slate-200 bg-slate-50/70 p-3 text-xs">
            <div className="font-semibold text-slate-800">Page Warps &amp; Photometric Degradation</div>
            <div className="grid grid-cols-3 gap-2">
              <label>
                <span className="text-slate-600">Scale</span>
                <input
                  type="number"
                  step={0.05}
                  min={0.5}
                  max={1.5}
                  value={pageScale}
                  onChange={(e) => setPageScale(Number(e.target.value))}
                  className="mt-1 w-full rounded border border-slate-300 px-2 py-1 font-mono"
                />
              </label>
              <label>
                <span className="text-slate-600">Rot (deg)</span>
                <input
                  type="number"
                  step={0.5}
                  min={-25}
                  max={25}
                  value={pageRotation}
                  onChange={(e) => setPageRotation(Number(e.target.value))}
                  className="mt-1 w-full rounded border border-slate-300 px-2 py-1 font-mono"
                />
              </label>
              <label>
                <span className="text-slate-600">Flip</span>
                <select
                  value={pageFlip}
                  onChange={(e) => setPageFlip(e.target.value as typeof pageFlip)}
                  className="mt-1 w-full rounded border border-slate-300 bg-white px-1.5 py-1"
                >
                  <option value="none">none</option>
                  <option value="horizontal">horizontal</option>
                  <option value="vertical">vertical</option>
                </select>
              </label>
            </div>
            <div className="grid grid-cols-3 gap-2">
              <label>
                <span className="text-slate-600">Elastic</span>
                <input
                  type="number"
                  step={0.5}
                  min={0}
                  max={12}
                  value={pageElastic}
                  onChange={(e) => setPageElastic(Number(e.target.value))}
                  className="mt-1 w-full rounded border border-slate-300 px-2 py-1 font-mono"
                />
              </label>
              <label>
                <span className="text-slate-600">Contrast</span>
                <input
                  type="number"
                  step={0.05}
                  min={0.4}
                  max={1.8}
                  value={pageContrast}
                  onChange={(e) => setPageContrast(Number(e.target.value))}
                  className="mt-1 w-full rounded border border-slate-300 px-2 py-1 font-mono"
                />
              </label>
              <label>
                <span className="text-slate-600">Noise</span>
                <input
                  type="number"
                  min={0}
                  max={40}
                  value={pageNoise}
                  onChange={(e) => setPageNoise(Number(e.target.value))}
                  className="mt-1 w-full rounded border border-slate-300 px-2 py-1 font-mono"
                />
              </label>
            </div>
            <label className="inline-flex cursor-pointer items-center gap-1.5 pt-1 text-slate-700">
              <input
                type="checkbox"
                checked={perspectivePreset}
                onChange={(e) => setPerspectivePreset(e.target.checked)}
                className="h-3.5 w-3.5 rounded border-slate-300 text-blue-700"
              />
              <span>Apply mild 4-point page perspective</span>
            </label>
          </div>

          <button
            type="submit"
            disabled={busy}
            className="flex w-full items-center justify-center gap-2 rounded-md bg-blue-700 px-4 py-2.5 text-xs font-semibold text-white hover:bg-blue-800 disabled:opacity-60"
          >
            {busy ? <Loader2 className="h-4 w-4 animate-spin" /> : <Play className="h-3.5 w-3.5" />}
            {busy ? 'Composing Page...' : 'Preview Page Layout'}
          </button>

          {error && (
            <div role="alert" className="rounded border border-rose-200 bg-rose-50 p-3 text-xs text-rose-800">
              {error}
            </div>
          )}

          {/* Batch layout job */}
          <div className="space-y-2 border-t border-slate-200 pt-3 text-xs">
            <div className="font-semibold text-slate-800">Batch Layout Job ({capabilities?.workspace || './output'})</div>
            <div className="grid grid-cols-2 gap-2">
              <input
                type="text"
                value={jobOutputDir}
                onChange={(e) => setJobOutputDir(e.target.value)}
                placeholder="output subdir"
                className="rounded border border-slate-300 px-2 py-1 font-mono"
              />
              <input
                type="text"
                value={jobCorpusPath}
                onChange={(e) => setJobCorpusPath(e.target.value)}
                placeholder="corpus path (opt)"
                className="rounded border border-slate-300 px-2 py-1 font-mono"
              />
            </div>
            <button
              type="button"
              onClick={launchLayoutJob}
              className="inline-flex w-full items-center justify-center gap-1.5 rounded border border-slate-300 bg-white px-3 py-1.5 font-medium text-slate-800 hover:bg-slate-50"
            >
              <Rocket className="h-3.5 w-3.5" />
              Run Batch `layout` Job
            </button>
            {jobStatus && (
              <div className="font-mono text-[11px] text-slate-700">
                Job {jobStatus.id}: <strong>{jobStatus.status}</strong>
                {jobStatus.error ? ` (${jobStatus.error})` : ''}
              </div>
            )}
            {jobError && <div className="text-rose-700">{jobError}</div>}
          </div>
        </form>

        {/* Preview Panel */}
        <div className="rounded-lg border border-slate-200 bg-white p-5">
          {!preview ? (
            <div className="flex min-h-[460px] flex-col items-center justify-center text-center text-sm text-slate-500">
              <p className="font-medium text-slate-800">Configure layout geometry and click Preview Page Layout</p>
              <p className="mt-1 max-w-md text-xs text-slate-500">
                Uses <code className="font-mono">ocr_foundry.layout.generate_layout</code> for deterministic single-page composition.
              </p>
            </div>
          ) : (
            <div className="space-y-4">
              <div className="flex flex-wrap items-center justify-between gap-2 border-b border-slate-200 pb-3 text-xs">
                <div className="flex items-center gap-3 font-mono tabular-nums text-slate-700">
                  <span>{preview.pages_written} page</span>
                  <span>·</span>
                  <span>{preview.lines_written} lines</span>
                  <span>·</span>
                  <span>{preview.rejected_lines} rejected</span>
                </div>
                <button
                  type="button"
                  onClick={() => setShowAnnotationJson((v) => !v)}
                  className="rounded border border-slate-300 bg-white px-2.5 py-1 text-xs font-medium text-slate-700 hover:bg-slate-50"
                >
                  {showAnnotationJson ? 'Show Page Image' : 'Inspect Annotation JSON'}
                </button>
              </div>

              {showAnnotationJson ? (
                <pre className="max-h-[720px] overflow-auto rounded border border-slate-200 bg-slate-50 p-3 font-mono text-[11px] text-slate-800">
                  {JSON.stringify(preview.annotation, null, 2)}
                </pre>
              ) : (
                <div className="overflow-auto border border-slate-200 bg-slate-50 p-3">
                  <img
                    src={preview.image_data_url}
                    alt="Layout preview page"
                    className="mx-auto max-h-[740px] w-auto border border-slate-300 bg-white shadow-xs"
                  />
                </div>
              )}
            </div>
          )}
        </div>
      </div>
    </div>
  );
};
