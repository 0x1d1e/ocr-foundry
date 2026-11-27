import React, { useEffect, useRef, useState } from 'react';
import {
  ChevronLeft,
  ChevronRight,
  Database,
  FileBarChart2,
  GitMerge,
  Loader2,
  ShieldCheck,
} from 'lucide-react';
import {
  BenchmarkCompareResponse,
  BenchmarksListResponse,
  CapabilitiesResponse,
  EvaluateResponse,
  JobLaunchResponse,
  JobStatusResponse,
  LmdbBrowseResponse,
  WorkspaceDatasetsResponse,
} from '../foundry/types';

interface FoundryEvalSuiteProps {
  capabilities: CapabilitiesResponse | null;
}

type EvalSubTab = 'lmdb' | 'combine' | 'evaluate' | 'benchmarks';

const DEFAULT_REF_JSONL = [
  '{"id":"s1","text":"ព្រះរាជាណាចក្រកម្ពុជា","metadata":{"language":"km"}}',
  '{"id":"s2","text":"Invoice #1234 Total $50.00","metadata":{"language":"en"}}',
  '{"id":"s3","text":"ស្ដ្រីខ្មែរ OCR Test ២០២៦","metadata":{"language":"mixed"}}',
].join('\n');

const DEFAULT_PRED_JSONL = [
  '{"id":"s1","text":"ព្រះរាជាណាចក្រកម្ពុជា"}',
  '{"id":"s2","text":"Invoice #1234 Total $50.0"}',
  '{"id":"s3","text":"ស្ដ្រីខ្មែរ OCR Test ២០២៦"}',
].join('\n');

export const FoundryEvalSuite: React.FC<FoundryEvalSuiteProps> = ({ capabilities }) => {
  const [tab, setTab] = useState<EvalSubTab>('lmdb');
  const [workspaceDatasets, setWorkspaceDatasets] = useState<WorkspaceDatasetsResponse | null>(null);

  // LMDB Browser state
  const [lmdbPath, setLmdbPath] = useState('');
  const [lmdbOffset, setLmdbOffset] = useState(0);
  const [lmdbLimit] = useState(24);
  const [lmdbBusy, setLmdbBusy] = useState(false);
  const [lmdbError, setLmdbError] = useState<string | null>(null);
  const [lmdbData, setLmdbData] = useState<LmdbBrowseResponse | null>(null);

  // Combine state
  const [combineInputs, setCombineInputs] = useState('');
  const [combineOutput, setCombineOutput] = useState('combined_lmdb');
  const [combineKeepRaw, setCombineKeepRaw] = useState(false);
  const [combineJob, setCombineJob] = useState<JobStatusResponse | null>(null);
  const [combineError, setCombineError] = useState<string | null>(null);
  const pollRef = useRef<number | null>(null);

  // Evaluate state
  const [refJsonl, setRefJsonl] = useState(DEFAULT_REF_JSONL);
  const [predJsonl, setPredJsonl] = useState(DEFAULT_PRED_JSONL);
  const [evalNorm, setEvalNorm] = useState<'none' | 'NFC'>('NFC');
  const [evalWords, setEvalWords] = useState(true);
  const [evalDiag, setEvalDiag] = useState(true);
  const [evalBusy, setEvalBusy] = useState(false);
  const [evalError, setEvalError] = useState<string | null>(null);
  const [evalResult, setEvalResult] = useState<EvaluateResponse | null>(null);

  // Benchmarks state
  const [benchmarks, setBenchmarks] = useState<BenchmarksListResponse['suites']>([]);
  const [benchBusy, setBenchBusy] = useState(false);
  const [benchError, setBenchError] = useState<string | null>(null);
  const [selectedSuite, setSelectedSuite] = useState('');
  const [compareResult, setCompareResult] = useState<BenchmarkCompareResponse | null>(null);
  const [compareBusy, setCompareBusy] = useState(false);

  useEffect(() => {
    fetch('/api/foundry/datasets')
      .then((r) => (r.ok ? r.json() : null))
      .then((data: WorkspaceDatasetsResponse | null) => {
        if (data) {
          setWorkspaceDatasets(data);
          const lmdbs = data.lmdbs ?? data.lmdb_dirs ?? [];
          if (!lmdbPath && lmdbs.length > 0) {
            setLmdbPath(lmdbs[0]);
          }
        }
      })
      .catch(() => {});

    return () => {
      if (pollRef.current !== null) window.clearInterval(pollRef.current);
    };
  }, []);

  const loadLmdb = async (targetPath = lmdbPath, offset = lmdbOffset) => {
    if (!targetPath.trim()) return;
    setLmdbBusy(true);
    setLmdbError(null);
    try {
      const qs = new URLSearchParams({
        path: targetPath.trim(),
        offset: String(offset),
        limit: String(lmdbLimit),
      });
      const resp = await fetch(`/api/foundry/lmdb?${qs.toString()}`);
      const data = await resp.json().catch(() => ({}));
      if (!resp.ok) throw new Error(data.error || `HTTP ${resp.status}`);
      setLmdbData(data as LmdbBrowseResponse);
      setLmdbOffset(offset);
    } catch (err) {
      setLmdbError(err instanceof Error ? err.message : String(err));
    } finally {
      setLmdbBusy(false);
    }
  };

  const launchCombine = async (e: React.FormEvent) => {
    e.preventDefault();
    setCombineError(null);
    const inputs = combineInputs
      .split('\n')
      .map((s) => s.trim())
      .filter(Boolean);
    if (inputs.length === 0) {
      setCombineError('Enter at least one workspace dataset directory.');
      return;
    }
    try {
      const resp = await fetch('/api/foundry/jobs/combine', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({
          input_dirs: inputs,
          output_dir: combineOutput,
          keep_raw: combineKeepRaw,
        }),
      });
      const data = await resp.json().catch(() => ({}));
      if (!resp.ok) throw new Error(data.error || `HTTP ${resp.status}`);
      const launched = data as JobLaunchResponse;
      const job = launched.job ?? (data as JobStatusResponse);
      const jobId = launched.job_id ?? job.id;
      setCombineJob(job);

      if (pollRef.current !== null) window.clearInterval(pollRef.current);
      pollRef.current = window.setInterval(async () => {
        const jr = await fetch(`/api/jobs/${encodeURIComponent(jobId)}`);
        if (!jr.ok) return;
        const updated = (await jr.json()) as JobStatusResponse;
        setCombineJob(updated);
        if (updated.status === 'completed' || updated.status === 'failed') {
          if (pollRef.current !== null) {
            window.clearInterval(pollRef.current);
            pollRef.current = null;
          }
        }
      }, 1000);
    } catch (err) {
      setCombineError(err instanceof Error ? err.message : String(err));
    }
  };

  const runEvaluate = async (e: React.FormEvent) => {
    e.preventDefault();
    setEvalBusy(true);
    setEvalError(null);
    try {
      const resp = await fetch('/api/foundry/evaluate', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({
          reference_jsonl: refJsonl,
          predictions_jsonl: predJsonl,
          normalization: evalNorm,
          word_tokenization: evalWords ? 'whitespace' : null,
          include_diagnostics: evalDiag,
        }),
      });
      const data = await resp.json().catch(() => ({}));
      if (!resp.ok) throw new Error(data.error || `HTTP ${resp.status}`);
      setEvalResult(data as EvaluateResponse);
    } catch (err) {
      setEvalError(err instanceof Error ? err.message : String(err));
    } finally {
      setEvalBusy(false);
    }
  };

  const loadBenchmarks = async () => {
    setBenchBusy(true);
    setBenchError(null);
    try {
      const resp = await fetch('/api/foundry/benchmarks');
      const data = await resp.json().catch(() => ({}));
      if (!resp.ok) throw new Error(data.error || `HTTP ${resp.status}`);
      const list = (data as BenchmarksListResponse).suites ?? [];
      setBenchmarks(list);
      if (list.length > 0 && !selectedSuite) setSelectedSuite(list[0].id || list[0].name);
    } catch (err) {
      setBenchError(err instanceof Error ? err.message : String(err));
    } finally {
      setBenchBusy(false);
    }
  };

  useEffect(() => {
    if (tab === 'benchmarks' && benchmarks.length === 0) {
      void loadBenchmarks();
    }
  }, [tab]);

  const runBenchmarkCompare = async () => {
    if (!selectedSuite) return;
    setCompareBusy(true);
    setBenchError(null);
    try {
      const resp = await fetch('/api/foundry/benchmarks/compare', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ suite: selectedSuite, normalization: 'NFC' }),
      });
      const data = await resp.json().catch(() => ({}));
      if (!resp.ok) throw new Error(data.error || `HTTP ${resp.status}`);
      setCompareResult(data as BenchmarkCompareResponse);
    } catch (err) {
      setBenchError(err instanceof Error ? err.message : String(err));
    } finally {
      setCompareBusy(false);
    }
  };

  const lmdbDirs = workspaceDatasets?.lmdbs ?? workspaceDatasets?.lmdb_dirs ?? [];
  const evalMetrics = evalResult
    ? (evalResult.report.normalized ??
        evalResult.report.raw ??
        (evalResult.report.overall
          ? { overall: evalResult.report.overall, by_language: evalResult.report.by_language ?? {} }
          : null))
    : null;

  return (
    <div className="mx-auto max-w-[1400px] space-y-6 px-6 py-6">
      <div className="flex flex-wrap items-baseline justify-between gap-4 border-b border-slate-200 pb-4">
        <div>
          <h1 className="text-xl font-bold text-slate-900">LMDB, Merge, Evaluate &amp; Benchmarks</h1>
          <p className="mt-1 text-sm text-slate-600">
            Inspect packed LMDB shards (<code className="font-mono text-xs">view</code>), merge datasets (<code className="font-mono text-xs">combine</code>),
            score transcripts (<code className="font-mono text-xs">evaluate</code>), and verify frozen benchmark suites.
          </p>
        </div>

        <div className="flex flex-wrap gap-1 rounded-md bg-slate-100 p-1 text-xs">
          {(
            [
              ['lmdb', 'LMDB Browser', Database],
              ['combine', 'Merge Datasets', GitMerge],
              ['evaluate', 'Offline Evaluate', FileBarChart2],
              ['benchmarks', 'Benchmarks', ShieldCheck],
            ] as const
          ).map(([id, label, Icon]) => (
            <button
              key={id}
              type="button"
              onClick={() => setTab(id)}
              className={`inline-flex items-center gap-1.5 rounded px-3 py-1.5 font-medium transition-colors ${
                tab === id ? 'bg-white text-slate-900 shadow-xs' : 'text-slate-600 hover:text-slate-900'
              }`}
            >
              <Icon className="h-3.5 w-3.5" />
              {label}
            </button>
          ))}
        </div>
      </div>

      {/* LMDB Browser */}
      {tab === 'lmdb' && (
        <div className="space-y-4 rounded-lg border border-slate-200 bg-white p-5">
          <div className="flex flex-wrap items-end gap-3">
            <label className="min-w-[280px] flex-1 text-xs">
              <span className="font-semibold text-slate-700">
                LMDB Path (confined to workspace {capabilities?.workspace || './output'})
              </span>
              <input
                type="text"
                value={lmdbPath}
                onChange={(e) => setLmdbPath(e.target.value)}
                placeholder="e.g. lines_batch/train/lmdb"
                className="mt-1 w-full rounded-md border border-slate-300 px-3 py-1.5 font-mono text-xs"
              />
            </label>
            {lmdbDirs.length > 0 && (
              <select
                aria-label="Discovered LMDB directories"
                value={lmdbPath}
                onChange={(e) => {
                  setLmdbPath(e.target.value);
                  void loadLmdb(e.target.value, 0);
                }}
                className="rounded-md border border-slate-300 bg-white px-2.5 py-1.5 font-mono text-xs"
              >
                <option value="">Discovered LMDBs ({lmdbDirs.length})...</option>
                {lmdbDirs.map((d) => (
                  <option key={d} value={d}>
                    {d}
                  </option>
                ))}
              </select>
            )}
            <button
              type="button"
              disabled={lmdbBusy || !lmdbPath.trim()}
              onClick={() => void loadLmdb(lmdbPath, 0)}
              className="inline-flex items-center gap-1.5 rounded-md bg-blue-700 px-4 py-1.5 text-xs font-semibold text-white hover:bg-blue-800 disabled:opacity-50"
            >
              {lmdbBusy && <Loader2 className="h-3.5 w-3.5 animate-spin" />}
              Load LMDB
            </button>
          </div>

          {lmdbError && (
            <div role="alert" className="rounded border border-rose-200 bg-rose-50 p-3 text-xs text-rose-800">
              {lmdbError}
            </div>
          )}

          {lmdbData && (
            <div className="space-y-3">
              <div className="flex items-center justify-between border-b border-slate-200 pb-2 text-xs text-slate-600">
                <span className="font-mono">
                  {lmdbData.path} · {lmdbData.total.toLocaleString()} samples
                </span>
                <div className="flex items-center gap-1.5">
                  <button
                    type="button"
                    disabled={lmdbOffset <= 0 || lmdbBusy}
                    onClick={() => void loadLmdb(lmdbPath, Math.max(0, lmdbOffset - lmdbLimit))}
                    className="rounded border border-slate-300 p-1 hover:bg-slate-50 disabled:opacity-40"
                  >
                    <ChevronLeft className="h-3.5 w-3.5" />
                  </button>
                  <span className="font-mono tabular-nums">
                    {lmdbOffset + 1}–{Math.min(lmdbData.total, lmdbOffset + lmdbData.samples.length)} / {lmdbData.total}
                  </span>
                  <button
                    type="button"
                    disabled={lmdbOffset + lmdbLimit >= lmdbData.total || lmdbBusy}
                    onClick={() => void loadLmdb(lmdbPath, lmdbOffset + lmdbLimit)}
                    className="rounded border border-slate-300 p-1 hover:bg-slate-50 disabled:opacity-40"
                  >
                    <ChevronRight className="h-3.5 w-3.5" />
                  </button>
                </div>
              </div>

              <div className="grid grid-cols-1 gap-3 sm:grid-cols-2 lg:grid-cols-3">
                {lmdbData.samples.map((s) => (
                  <div key={s.index} className="rounded border border-slate-200 bg-slate-50 p-2.5 text-xs">
                    <div className="mb-1.5 flex items-center justify-between font-mono text-[11px] text-slate-500">
                      <span>#{s.index}</span>
                      <span>
                        {s.width && s.height ? `${s.width}×${s.height}` : ''}
                        {s.byte_size ? ` · ${s.byte_size}B` : ''}
                      </span>
                    </div>
                    <img src={s.data_url} alt={s.label} className="mb-2 max-h-20 w-full border border-slate-200 bg-white object-contain" />
                    <div className="truncate font-medium text-slate-900" title={s.label}>
                      {s.label}
                    </div>
                  </div>
                ))}
              </div>
            </div>
          )}
        </div>
      )}

      {/* Dataset Merger */}
      {tab === 'combine' && (
        <form onSubmit={launchCombine} className="space-y-4 rounded-lg border border-slate-200 bg-white p-5">
          <div className="grid grid-cols-1 gap-4 md:grid-cols-2 text-xs">
            <label>
              <span className="font-semibold text-slate-700">Input Dataset Directories (one per line)</span>
              <textarea
                rows={4}
                value={combineInputs}
                onChange={(e) => setCombineInputs(e.target.value)}
                placeholder={'lines_batch\ndoc_synth_lines'}
                className="mt-1 w-full rounded-md border border-slate-300 p-2.5 font-mono"
              />
            </label>
            <div className="space-y-3">
              <label className="block">
                <span className="font-semibold text-slate-700">Merged Output Subdir</span>
                <input
                  type="text"
                  value={combineOutput}
                  onChange={(e) => setCombineOutput(e.target.value)}
                  className="mt-1 w-full rounded-md border border-slate-300 px-3 py-1.5 font-mono"
                />
              </label>
              <label className="inline-flex cursor-pointer items-center gap-2 text-slate-700">
                <input
                  type="checkbox"
                  checked={combineKeepRaw}
                  onChange={(e) => setCombineKeepRaw(e.target.checked)}
                  className="h-3.5 w-3.5 rounded border-slate-300 text-blue-700"
                />
                <span>Keep intermediate raw images alongside LMDB (`--keep-raw`)</span>
              </label>
            </div>
          </div>

          <div className="flex items-center gap-3">
            <button
              type="submit"
              className="inline-flex items-center gap-1.5 rounded-md bg-blue-700 px-4 py-2 text-xs font-semibold text-white hover:bg-blue-800"
            >
              <GitMerge className="h-3.5 w-3.5" />
              Run `combine` Job
            </button>
            {combineJob && (
              <span className="font-mono text-xs text-slate-700">
                Job {combineJob.id}: <strong>{combineJob.status}</strong>
                {combineJob.error ? ` (${combineJob.error})` : ''}
              </span>
            )}
          </div>
          {combineError && (
            <div role="alert" className="rounded border border-rose-200 bg-rose-50 p-3 text-xs text-rose-800">
              {combineError}
            </div>
          )}
        </form>
      )}

      {/* Offline Evaluator */}
      {tab === 'evaluate' && (
        <div className="space-y-5">
          <form onSubmit={runEvaluate} className="space-y-4 rounded-lg border border-slate-200 bg-white p-5">
            <div className="grid grid-cols-1 gap-4 md:grid-cols-2 text-xs">
              <label>
                <span className="font-semibold text-slate-700">Reference JSONL</span>
                <textarea
                  rows={6}
                  value={refJsonl}
                  onChange={(e) => setRefJsonl(e.target.value)}
                  className="mt-1 w-full rounded-md border border-slate-300 p-2.5 font-mono"
                />
              </label>
              <label>
                <span className="font-semibold text-slate-700">Predictions JSONL</span>
                <textarea
                  rows={6}
                  value={predJsonl}
                  onChange={(e) => setPredJsonl(e.target.value)}
                  className="mt-1 w-full rounded-md border border-slate-300 p-2.5 font-mono"
                />
              </label>
            </div>

            <div className="flex flex-wrap items-center gap-4 text-xs">
              <label className="inline-flex items-center gap-2">
                <span className="font-semibold text-slate-700">Normalization</span>
                <select
                  value={evalNorm}
                  onChange={(e) => setEvalNorm(e.target.value as typeof evalNorm)}
                  className="rounded border border-slate-300 bg-white px-2 py-1"
                >
                  <option value="NFC">NFC</option>
                  <option value="none">none</option>
                </select>
              </label>
              <label className="inline-flex cursor-pointer items-center gap-1.5">
                <input
                  type="checkbox"
                  checked={evalWords}
                  onChange={(e) => setEvalWords(e.target.checked)}
                  className="h-3.5 w-3.5 rounded border-slate-300 text-blue-700"
                />
                <span>Compute WER (whitespace words)</span>
              </label>
              <label className="inline-flex cursor-pointer items-center gap-1.5">
                <input
                  type="checkbox"
                  checked={evalDiag}
                  onChange={(e) => setEvalDiag(e.target.checked)}
                  className="h-3.5 w-3.5 rounded border-slate-300 text-blue-700"
                />
                <span>Include Khmer/Latin Script Diagnostics</span>
              </label>
              <button
                type="submit"
                disabled={evalBusy}
                className="ml-auto inline-flex items-center gap-1.5 rounded-md bg-blue-700 px-4 py-1.5 font-semibold text-white hover:bg-blue-800 disabled:opacity-50"
              >
                {evalBusy && <Loader2 className="h-3.5 w-3.5 animate-spin" />}
                Score Predictions
              </button>
            </div>

            {evalError && (
              <div role="alert" className="rounded border border-rose-200 bg-rose-50 p-3 text-xs text-rose-800">
                {evalError}
              </div>
            )}
          </form>

          {evalResult && evalMetrics && (
            <div className="space-y-4 rounded-lg border border-slate-200 bg-white p-5">
              <div className="grid grid-cols-2 gap-4 sm:grid-cols-4 tabular-nums">
                <div className="rounded border border-slate-200 bg-slate-50 p-3">
                  <div className="font-mono text-xl font-bold text-slate-900">
                    {evalMetrics.overall.cer !== null
                      ? `${(evalMetrics.overall.cer * 100).toFixed(2)}%`
                      : '—'}
                  </div>
                  <div className="text-xs text-slate-500">Overall CER</div>
                </div>
                <div className="rounded border border-slate-200 bg-slate-50 p-3">
                  <div className="font-mono text-xl font-bold text-emerald-700">
                    {(evalMetrics.overall.line_accuracy * 100).toFixed(2)}%
                  </div>
                  <div className="text-xs text-slate-500">Line Accuracy</div>
                </div>
                <div className="rounded border border-slate-200 bg-slate-50 p-3">
                  <div className="font-mono text-xl font-bold text-slate-900">
                    {evalMetrics.overall.wer !== undefined && evalMetrics.overall.wer !== null
                      ? `${(evalMetrics.overall.wer * 100).toFixed(2)}%`
                      : '—'}
                  </div>
                  <div className="text-xs text-slate-500">Overall WER</div>
                </div>
                <div className="rounded border border-slate-200 bg-slate-50 p-3">
                  <div className="font-mono text-xl font-bold text-slate-900">
                    {evalMetrics.overall.exact_lines}/{evalMetrics.overall.samples}
                  </div>
                  <div className="text-xs text-slate-500">Exact Lines</div>
                </div>
              </div>

              <div className="overflow-x-auto">
                <table className="w-full text-left text-xs">
                  <thead>
                    <tr className="border-b border-slate-200 text-slate-500">
                      <th className="py-2 pr-4 font-medium">Language</th>
                      <th className="py-2 pr-4 text-right font-medium">Samples</th>
                      <th className="py-2 pr-4 text-right font-medium">Line Acc</th>
                      <th className="py-2 pr-4 text-right font-medium">CER</th>
                      <th className="py-2 text-right font-medium">WER</th>
                    </tr>
                  </thead>
                  <tbody className="divide-y divide-slate-100 font-mono tabular-nums">
                    {Object.entries(evalMetrics.by_language).map(([lang, m]) => (
                      <tr key={lang}>
                        <td className="py-2 pr-4 font-semibold text-slate-900">{lang}</td>
                        <td className="py-2 pr-4 text-right">{m.samples}</td>
                        <td className="py-2 pr-4 text-right">{(m.line_accuracy * 100).toFixed(2)}%</td>
                        <td className="py-2 pr-4 text-right">{m.cer !== null ? `${(m.cer * 100).toFixed(2)}%` : '—'}</td>
                        <td className="py-2 text-right">
                          {m.wer !== undefined && m.wer !== null ? `${(m.wer * 100).toFixed(2)}%` : '—'}
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>

              {evalResult.diagnostics && (
                <details className="rounded border border-slate-200 bg-slate-50 p-3 text-xs">
                  <summary className="cursor-pointer font-semibold text-slate-800">
                    Script &amp; Complexity Diagnostics JSON
                  </summary>
                  <pre className="mt-2 max-h-64 overflow-auto font-mono text-[11px] text-slate-700">
                    {JSON.stringify(evalResult.diagnostics, null, 2)}
                  </pre>
                </details>
              )}
            </div>
          )}
        </div>
      )}

      {/* Frozen Benchmarks */}
      {tab === 'benchmarks' && (
        <div className="space-y-4 rounded-lg border border-slate-200 bg-white p-5">
          <div className="flex flex-wrap items-center justify-between gap-3 border-b border-slate-200 pb-3">
            <div>
              <h2 className="text-sm font-bold text-slate-900">Frozen Benchmark Suites (`ocr-foundry benchmark`)</h2>
              <p className="text-xs text-slate-500">Discovers local benchmark suites &amp; SHA-256 lock manifests.</p>
            </div>
            <button
              type="button"
              onClick={() => void loadBenchmarks()}
              disabled={benchBusy}
              className="rounded border border-slate-300 bg-white px-3 py-1.5 text-xs font-medium text-slate-800 hover:bg-slate-50"
            >
              {benchBusy ? 'Refreshing...' : 'Refresh Suites'}
            </button>
          </div>

          {benchError && (
            <div role="alert" className="rounded border border-rose-200 bg-rose-50 p-3 text-xs text-rose-800">
              {benchError}
            </div>
          )}

          {benchmarks.length === 0 ? (
            <div className="py-8 text-center text-xs text-slate-500">
              No frozen benchmark suites found in <code className="font-mono">benchmarks/</code> or workspace.
            </div>
          ) : (
            <div className="space-y-3">
              <div className="flex flex-wrap items-center gap-3 text-xs">
                <select
                  value={selectedSuite}
                  onChange={(e) => setSelectedSuite(e.target.value)}
                  className="rounded border border-slate-300 bg-white px-2.5 py-1.5 font-mono"
                >
                  {benchmarks.map((s) => {
                    const suiteKey = s.id || s.name;
                    return (
                      <option key={s.path || suiteKey} value={suiteKey}>
                        {s.name} ({s.data_kind || 'suite'})
                      </option>
                    );
                  })}
                </select>
                <button
                  type="button"
                  disabled={compareBusy || !selectedSuite}
                  onClick={() => void runBenchmarkCompare()}
                  className="inline-flex items-center gap-1.5 rounded bg-blue-700 px-3.5 py-1.5 font-semibold text-white hover:bg-blue-800 disabled:opacity-50"
                >
                  {compareBusy && <Loader2 className="h-3.5 w-3.5 animate-spin" />}
                  Compare Suite Runs
                </button>
              </div>

              {compareResult && (
                <pre className="max-h-96 overflow-auto rounded border border-slate-200 bg-slate-50 p-3 font-mono text-[11px] text-slate-800">
                  {compareResult.markdown || JSON.stringify(compareResult.report, null, 2)}
                </pre>
              )}
            </div>
          )}
        </div>
      )}
    </div>
  );
};
