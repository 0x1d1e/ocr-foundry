import React, { useEffect, useMemo, useRef, useState } from 'react';
import {
  Activity,
  AlertCircle,
  CheckCircle2,
  FlaskConical,
  Loader2,
  Play,
  Rocket,
  Sliders,
} from 'lucide-react';
import {
  CapabilitiesResponse,
  DEFAULT_AUG_METHODS,
  DEFAULT_TEXT_DECOS,
  DEFAULT_TEXT_EFFECTS,
  FoundryAugMeta,
  FoundryDecoEffectMeta,
  FoundryInfoResponse,
  JobLaunchResponse,
  JobStatusResponse,
  LinePreviewResponse,
  VerifyResponse,
} from '../foundry/types';

interface FoundryLineLabProps {
  capabilities: CapabilitiesResponse | null;
  foundryInfo: FoundryInfoResponse | null;
}

const SAMPLE_LINES = [
  'ព្រះរាជាណាចក្រកម្ពុជា — Kingdom of Cambodia',
  'វិក្កយបត្រអាករ #INV-2026-0042 ($1,500.00)',
  'ស្ដ្រីខ្មែរ អភិវឌ្ឍន៍បច្ចេកវិទ្យា OCR ឆ្នាំ២០២៦',
  'Mixed: Khmer ភាសាខ្មែរ & English 12345',
];

const BG_COLOR_MODES = ['default', 'paper_tones', 'colored', 'dark_mode', 'gradient', 'random'];

export const FoundryLineLab: React.FC<FoundryLineLabProps> = ({ capabilities, foundryInfo }) => {
  const augCatalog: FoundryAugMeta[] = foundryInfo?.augmentations?.length
    ? foundryInfo.augmentations
    : DEFAULT_AUG_METHODS;
  const decoCatalog: FoundryDecoEffectMeta[] = foundryInfo?.text_decorations?.length
    ? foundryInfo.text_decorations
    : DEFAULT_TEXT_DECOS;
  const effectCatalog: FoundryDecoEffectMeta[] = foundryInfo?.text_effects?.length
    ? foundryInfo.text_effects
    : DEFAULT_TEXT_EFFECTS;

  const [text, setText] = useState<string>(SAMPLE_LINES[0]);
  const [normalizer, setNormalizer] = useState<'legacy-khmer' | 'nfc' | 'none'>('legacy-khmer');
  const [language, setLanguage] = useState<'mixed' | 'khmer' | 'english'>('mixed');
  const [fontPool, setFontPool] = useState<string>('');
  const [fontPath, setFontPath] = useState<string>('');
  const [imageHeight, setImageHeight] = useState<number>(48);
  const [colorMode, setColorMode] = useState<1 | 3>(3);
  const [bgColorMode, setBgColorMode] = useState<string>('paper_tones');
  const [multilingual, setMultilingual] = useState<boolean>(false);
  const [seed, setSeed] = useState<number>(42);

  const [augState, setAugState] = useState<Record<string, { enabled: boolean; prob: number; min: number; max: number }>>(() => {
    const init: Record<string, { enabled: boolean; prob: number; min: number; max: number }> = {};
    for (const m of DEFAULT_AUG_METHODS) {
      init[m.name] = {
        enabled: m.default_prob > 0,
        prob: m.default_prob > 0 ? m.default_prob : 0.3,
        min: m.default_min,
        max: m.default_max,
      };
    }
    return init;
  });
  const [decoProb, setDecoProb] = useState<Record<string, number>>({});
  const [effectProb, setEffectProb] = useState<Record<string, number>>({});

  const [previewBusy, setPreviewBusy] = useState(false);
  const [previewError, setPreviewError] = useState<string | null>(null);
  const [preview, setPreview] = useState<LinePreviewResponse | null>(null);

  const [verifyOpen, setVerifyOpen] = useState(false);
  const [verifyFilter, setVerifyFilter] = useState<'all' | 'aug' | 'text_deco' | 'text_effect'>('all');
  const [verifySelected, setVerifySelected] = useState<Set<string>>(
    () => new Set(['sauvola', 'geo_warp', 'blur', 'extrusion', 'text_deco_bold', 'text_effect_shadow'])
  );
  const [verifyMin, setVerifyMin] = useState<number>(0.1);
  const [verifyMax, setVerifyMax] = useState<number>(0.9);
  const [verifyBusy, setVerifyBusy] = useState(false);
  const [verifyError, setVerifyError] = useState<string | null>(null);
  const [verifyResults, setVerifyResults] = useState<VerifyResponse['results']>([]);

  const [batchOpen, setBatchOpen] = useState(false);
  const [batchOutputDir, setBatchOutputDir] = useState<string>('lines_batch');
  const [batchCorpusPath, setBatchCorpusPath] = useState<string>('');
  const [batchCopies, setBatchCopies] = useState<number>(2);
  const [batchMaxLines, setBatchMaxLines] = useState<number>(100);
  const [batchStorage, setBatchStorage] = useState<'raw' | 'lmdb' | 'both'>('both');
  const [batchJob, setBatchJob] = useState<JobStatusResponse | null>(null);
  const [batchError, setBatchError] = useState<string | null>(null);
  const pollRef = useRef<number | null>(null);

  useEffect(() => {
    return () => {
      if (pollRef.current !== null) window.clearInterval(pollRef.current);
    };
  }, []);

  const availableFonts = useMemo(() => {
    if (!foundryInfo?.fonts) return [];
    if (fontPool) {
      if (foundryInfo.fonts.by_pool?.[fontPool]) {
        return foundryInfo.fonts.by_pool[fontPool];
      }
      return foundryInfo.fonts.all.filter((f) => f.pool === fontPool);
    }
    if (language === 'khmer') return foundryInfo.fonts.khmer;
    if (language === 'english') return foundryInfo.fonts.english;
    return foundryInfo.fonts.all;
  }, [foundryInfo, fontPool, language]);

  const poolNames = useMemo(() => {
    const pools = foundryInfo?.fonts?.pools;
    if (Array.isArray(pools) && pools.length > 0) return pools;
    return Object.keys(foundryInfo?.fonts?.by_pool ?? {});
  }, [foundryInfo]);

  const buildAugPayload = () => {
    const out: Record<string, { prob: number; min: number; max: number }> = {};
    for (const m of augCatalog) {
      const st = augState[m.name] ?? { enabled: false, prob: 0, min: m.default_min, max: m.default_max };
      out[m.name] = {
        prob: st.enabled ? st.prob : 0,
        min: st.min,
        max: st.max,
      };
    }
    return out;
  };

  const buildDecoPayload = () => {
    const out: Record<string, number> = {};
    for (const d of decoCatalog) {
      out[`${d.name}_prob`] = decoProb[d.name] ?? 0;
    }
    return out;
  };

  const buildEffectPayload = () => {
    const out: Record<string, number> = {};
    for (const ef of effectCatalog) {
      out[`${ef.name}_prob`] = effectProb[ef.name] ?? 0;
    }
    return out;
  };

  const runPreview = async (e?: React.FormEvent) => {
    e?.preventDefault();
    setPreviewBusy(true);
    setPreviewError(null);
    try {
      const resp = await fetch('/api/foundry/preview-line', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({
          text,
          normalizer,
          language,
          font_pool: fontPool || null,
          font_path: fontPath || null,
          image_height: imageHeight,
          color_mode: colorMode,
          bg_color_mode: bgColorMode,
          multilingual,
          seed,
          augmentations: buildAugPayload(),
          text_deco: buildDecoPayload(),
          text_effect: buildEffectPayload(),
        }),
      });
      const body = await resp.json().catch(() => ({}));
      if (!resp.ok) {
        throw new Error(body.error || `HTTP ${resp.status}`);
      }
      setPreview(body as LinePreviewResponse);
    } catch (err) {
      setPreviewError(err instanceof Error ? err.message : String(err));
    } finally {
      setPreviewBusy(false);
    }
  };

  const allVerifyMethods = useMemo(() => {
    const items: Array<{ id: string; label: string; kind: 'aug' | 'text_deco' | 'text_effect' }> = [];
    for (const m of augCatalog) items.push({ id: m.name, label: m.name, kind: 'aug' });
    for (const d of decoCatalog) items.push({ id: `text_deco_${d.name}`, label: `text_deco_${d.name}`, kind: 'text_deco' });
    for (const ef of effectCatalog) items.push({ id: `text_effect_${ef.name}`, label: `text_effect_${ef.name}`, kind: 'text_effect' });
    return items;
  }, [augCatalog, decoCatalog, effectCatalog]);

  const filteredVerifyMethods = useMemo(() => {
    if (verifyFilter === 'all') return allVerifyMethods;
    return allVerifyMethods.filter((m) => m.kind === verifyFilter);
  }, [allVerifyMethods, verifyFilter]);

  const runVerifyStrip = async () => {
    if (verifySelected.size === 0) return;
    setVerifyBusy(true);
    setVerifyError(null);
    try {
      const resp = await fetch('/api/foundry/verify', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({
          methods: Array.from(verifySelected),
          texts: [text],
          min_intensity: verifyMin,
          max_intensity: verifyMax,
          height: imageHeight,
          seed,
        }),
      });
      const body = await resp.json().catch(() => ({}));
      if (!resp.ok) throw new Error(body.error || `HTTP ${resp.status}`);
      setVerifyResults((body as VerifyResponse).results ?? []);
    } catch (err) {
      setVerifyError(err instanceof Error ? err.message : String(err));
    } finally {
      setVerifyBusy(false);
    }
  };

  const launchGenerateJob = async (e: React.FormEvent) => {
    e.preventDefault();
    setBatchError(null);
    try {
      const resp = await fetch('/api/foundry/jobs/generate', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({
          output_dir: batchOutputDir,
          corpus_path: batchCorpusPath || undefined,
          corpus_text: batchCorpusPath ? undefined : text,
          normalizer,
          language,
          font_pool: fontPool || null,
          image_height: imageHeight,
          color_mode: colorMode,
          bg_color_mode: bgColorMode,
          copies: batchCopies,
          max_lines: batchMaxLines,
          storage: batchStorage,
          seed,
          augmentations: buildAugPayload(),
          text_deco: buildDecoPayload(),
          text_effect: buildEffectPayload(),
        }),
      });
      const data = await resp.json().catch(() => ({}));
      if (!resp.ok) throw new Error(data.error || `HTTP ${resp.status}`);
      const launched = data as JobLaunchResponse;
      const job = launched.job ?? (data as JobStatusResponse);
      const jobId = launched.job_id ?? job.id;
      setBatchJob(job);

      if (pollRef.current !== null) window.clearInterval(pollRef.current);
      pollRef.current = window.setInterval(async () => {
        const jr = await fetch(`/api/jobs/${encodeURIComponent(jobId)}`);
        if (!jr.ok) return;
        const updated = (await jr.json()) as JobStatusResponse;
        setBatchJob(updated);
        if (updated.status === 'completed' || updated.status === 'failed') {
          if (pollRef.current !== null) {
            window.clearInterval(pollRef.current);
            pollRef.current = null;
          }
        }
      }, 1000);
    } catch (err) {
      setBatchError(err instanceof Error ? err.message : String(err));
    }
  };

  const profile = preview?.diagnostics?.profile;
  const ctc = preview?.diagnostics?.ctc;

  return (
    <div className="mx-auto max-w-[1400px] space-y-6 px-6 py-6">
      <div className="flex flex-wrap items-baseline justify-between gap-4 border-b border-slate-200 pb-4">
        <div>
          <div className="flex items-center gap-2.5">
            <h1 className="text-xl font-bold text-slate-900">Line Synthesis &amp; Verify Lab</h1>
            <span className="rounded bg-slate-100 px-2 py-0.5 font-mono text-[11px] font-medium text-slate-700">
              {capabilities?.foundry?.rust_accel ? 'Rust + Python' : 'Pure Python'}
            </span>
          </div>
          <p className="mt-1 text-sm text-slate-600">
            Interactive <code className="font-mono text-xs">ImageRenderer</code> playground with Khmer normalization,
            CTC feasibility bounds, isolated 46-method verification, and batch dataset launcher.
          </p>
        </div>

        <div className="flex items-center gap-2">
          <button
            type="button"
            onClick={() => setVerifyOpen((v) => !v)}
            className={`inline-flex items-center gap-1.5 rounded-md border px-3 py-1.5 text-xs font-medium transition-colors ${
              verifyOpen ? 'border-blue-600 bg-blue-50 text-blue-800' : 'border-slate-300 bg-white text-slate-700 hover:bg-slate-50'
            }`}
          >
            <FlaskConical className="h-3.5 w-3.5" />
            Verify Strip (46)
          </button>
          <button
            type="button"
            onClick={() => setBatchOpen((v) => !v)}
            className={`inline-flex items-center gap-1.5 rounded-md border px-3 py-1.5 text-xs font-medium transition-colors ${
              batchOpen ? 'border-blue-600 bg-blue-50 text-blue-800' : 'border-slate-300 bg-white text-slate-700 hover:bg-slate-50'
            }`}
          >
            <Rocket className="h-3.5 w-3.5" />
            Batch Generate
          </button>
        </div>
      </div>

      {/* Main Split: Controls + Live Clean/Augmented Preview & Diagnostics */}
      <div className="grid grid-cols-1 gap-6 lg:grid-cols-[380px_minmax(0,1fr)]">
        <form onSubmit={runPreview} className="space-y-4 rounded-lg border border-slate-200 bg-white p-5">
          <div>
            <div className="flex items-center justify-between">
              <label htmlFor="line-text" className="text-xs font-semibold text-slate-700">
                Input Text Line
              </label>
              <select
                aria-label="Load sample line"
                value=""
                onChange={(e) => {
                  if (e.target.value) setText(e.target.value);
                }}
                className="rounded border border-slate-200 bg-slate-50 px-2 py-0.5 text-[11px] text-slate-600"
              >
                <option value="">Load preset...</option>
                {SAMPLE_LINES.map((s, idx) => (
                  <option key={idx} value={s}>
                    {s.slice(0, 36)}
                  </option>
                ))}
              </select>
            </div>
            <textarea
              id="line-text"
              rows={2}
              value={text}
              onChange={(e) => setText(e.target.value)}
              className="mt-1.5 w-full rounded-md border border-slate-300 px-3 py-2 text-sm text-slate-900 focus:border-blue-600 focus:outline-none"
            />
          </div>

          <div className="grid grid-cols-2 gap-3">
            <label className="text-xs">
              <span className="font-semibold text-slate-700">Normalizer</span>
              <select
                value={normalizer}
                onChange={(e) => setNormalizer(e.target.value as typeof normalizer)}
                className="mt-1 w-full rounded-md border border-slate-300 bg-white px-2.5 py-1.5 text-xs"
              >
                {(foundryInfo?.normalizers?.length
                  ? foundryInfo.normalizers
                  : [
                      { id: 'legacy-khmer', label: 'legacy-khmer' },
                      { id: 'nfc', label: 'nfc' },
                      { id: 'none', label: 'none' },
                    ]
                ).map((n) => (
                  <option key={n.id} value={n.id}>
                    {n.label || n.id}
                  </option>
                ))}
              </select>
            </label>
            <label className="text-xs">
              <span className="font-semibold text-slate-700">Language Pool</span>
              <select
                value={language}
                onChange={(e) => setLanguage(e.target.value as typeof language)}
                className="mt-1 w-full rounded-md border border-slate-300 bg-white px-2.5 py-1.5 text-xs"
              >
                <option value="mixed">mixed</option>
                <option value="khmer">khmer</option>
                <option value="english">english</option>
              </select>
            </label>
          </div>

          <div className="grid grid-cols-2 gap-3">
            <label className="text-xs">
              <span className="font-semibold text-slate-700">Font Pool</span>
              <select
                value={fontPool}
                onChange={(e) => {
                  setFontPool(e.target.value);
                  setFontPath('');
                }}
                className="mt-1 w-full rounded-md border border-slate-300 bg-white px-2.5 py-1.5 text-xs"
              >
                <option value="">Auto ({language})</option>
                {poolNames.map((p) => (
                  <option key={p} value={p}>
                    {p}
                  </option>
                ))}
              </select>
            </label>
            <label className="text-xs">
              <span className="font-semibold text-slate-700">Font Override</span>
              <select
                value={fontPath}
                onChange={(e) => setFontPath(e.target.value)}
                className="mt-1 w-full rounded-md border border-slate-300 bg-white px-2.5 py-1.5 text-xs"
              >
                <option value="">Random ({availableFonts.length})</option>
                {availableFonts.map((f) => (
                  <option key={f.path} value={f.path}>
                    {f.name || f.path.split('/').pop()}
                  </option>
                ))}
              </select>
            </label>
          </div>

          <div className="grid grid-cols-3 gap-2.5">
            <label className="text-xs">
              <span className="font-semibold text-slate-700">Height (px)</span>
              <input
                type="number"
                min={16}
                max={256}
                value={imageHeight}
                onChange={(e) => setImageHeight(Math.max(16, Number(e.target.value)))}
                className="mt-1 w-full rounded-md border border-slate-300 px-2.5 py-1.5 font-mono text-xs"
              />
            </label>
            <label className="text-xs">
              <span className="font-semibold text-slate-700">Color Mode</span>
              <select
                value={colorMode}
                onChange={(e) => setColorMode(Number(e.target.value) as 1 | 3)}
                className="mt-1 w-full rounded-md border border-slate-300 bg-white px-2 py-1.5 text-xs"
              >
                <option value={3}>RGB (3ch)</option>
                <option value={1}>Gray (1ch)</option>
              </select>
            </label>
            <label className="text-xs">
              <span className="font-semibold text-slate-700">Seed</span>
              <input
                type="number"
                value={seed}
                onChange={(e) => setSeed(Number(e.target.value))}
                className="mt-1 w-full rounded-md border border-slate-300 px-2.5 py-1.5 font-mono text-xs"
              />
            </label>
          </div>

          <div className="grid grid-cols-2 gap-3">
            <label className="text-xs">
              <span className="font-semibold text-slate-700">Background Mode</span>
              <select
                value={bgColorMode}
                onChange={(e) => setBgColorMode(e.target.value)}
                className="mt-1 w-full rounded-md border border-slate-300 bg-white px-2.5 py-1.5 text-xs"
              >
                {(foundryInfo?.bg_color_modes?.length ? foundryInfo.bg_color_modes : BG_COLOR_MODES).map((m) => (
                  <option key={m} value={m}>
                    {m}
                  </option>
                ))}
              </select>
            </label>
            <label className="mt-5 flex cursor-pointer items-center gap-2 text-xs text-slate-700">
              <input
                type="checkbox"
                checked={multilingual}
                onChange={(e) => setMultilingual(e.target.checked)}
                className="h-3.5 w-3.5 rounded border-slate-300 text-blue-700"
              />
              <span>Multilingual RAQM</span>
            </label>
          </div>

          {/* Decorations & Text Effects */}
          <details className="rounded-md border border-slate-200 bg-slate-50/70 p-3">
            <summary className="cursor-pointer text-xs font-semibold text-slate-800">
              Decorations ({decoCatalog.length}) &amp; Text Effects ({effectCatalog.length})
            </summary>
            <div className="mt-2.5 space-y-2.5 text-xs">
              <div className="grid grid-cols-2 gap-1.5">
                {decoCatalog.map((d) => {
                  const active = (decoProb[d.name] ?? 0) > 0;
                  return (
                    <label key={d.name} className="flex items-center gap-1.5 text-slate-700" title={d.description}>
                      <input
                        type="checkbox"
                        checked={active}
                        onChange={(e) =>
                          setDecoProb((prev) => ({ ...prev, [d.name]: e.target.checked ? 1.0 : 0.0 }))
                        }
                        className="h-3.5 w-3.5 rounded border-slate-300 text-blue-700"
                      />
                      <span className="truncate capitalize">{d.name}</span>
                    </label>
                  );
                })}
              </div>
              <div className="border-t border-slate-200 pt-2">
                <div className="mb-1 text-[11px] font-medium text-slate-500">Text Effect (first hit wins)</div>
                <div className="grid grid-cols-3 gap-1.5">
                  {effectCatalog.map((ef) => {
                    const active = (effectProb[ef.name] ?? 0) > 0;
                    return (
                      <label key={ef.name} className="flex items-center gap-1 text-[11px] text-slate-700" title={ef.description}>
                        <input
                          type="checkbox"
                          checked={active}
                          onChange={(e) =>
                            setEffectProb((prev) => ({ ...prev, [ef.name]: e.target.checked ? 1.0 : 0.0 }))
                          }
                          className="h-3 w-3 rounded border-slate-300 text-blue-700"
                        />
                        <span className="truncate capitalize">{ef.name}</span>
                      </label>
                    );
                  })}
                </div>
              </div>
            </div>
          </details>

          {/* 28 Isolated Augmentations */}
          <details className="rounded-md border border-slate-200 bg-slate-50/70 p-3" open>
            <summary className="flex cursor-pointer items-center justify-between text-xs font-semibold text-slate-800">
              <span className="inline-flex items-center gap-1.5">
                <Sliders className="h-3.5 w-3.5 text-slate-500" />
                Isolated Augmentations ({augCatalog.length})
              </span>
              <span className="font-mono text-[11px] text-slate-500">
                {Object.values(augState).filter((s) => s.enabled).length} active
              </span>
            </summary>
            <div className="mt-2.5 max-h-60 space-y-1.5 overflow-y-auto pr-1 text-[11px]">
              {augCatalog.map((m) => {
                const st = augState[m.name] ?? { enabled: false, prob: 0.3, min: m.default_min, max: m.default_max };
                const step = m.range_unit === 'px' || m.range_unit === 'pixels' ? 1 : 0.05;
                return (
                  <div key={m.name} className="rounded border border-slate-200 bg-white px-2 py-1.5" title={m.description}>
                    <div className="flex items-center justify-between gap-2">
                      <label className="flex cursor-pointer items-center gap-1.5 font-medium text-slate-800">
                        <input
                          type="checkbox"
                          checked={st.enabled}
                          onChange={(e) =>
                            setAugState((prev) => ({
                              ...prev,
                              [m.name]: { ...st, enabled: e.target.checked },
                            }))
                          }
                          className="h-3.5 w-3.5 rounded border-slate-300 text-blue-700"
                        />
                        <span className="font-mono">{m.name}</span>
                      </label>
                      {st.enabled && (
                        <div className="flex items-center gap-1 font-mono text-[10.5px] text-slate-600">
                          <span>p</span>
                          <input
                            type="number"
                            step={0.05}
                            min={0}
                            max={1}
                            value={st.prob}
                            onChange={(e) =>
                              setAugState((prev) => ({
                                ...prev,
                                [m.name]: { ...st, prob: Number(e.target.value) },
                              }))
                            }
                            className="w-12 rounded border border-slate-300 px-1 py-0.5 text-right"
                          />
                          <span>min</span>
                          <input
                            type="number"
                            step={step}
                            value={st.min}
                            onChange={(e) =>
                              setAugState((prev) => ({
                                ...prev,
                                [m.name]: { ...st, min: Number(e.target.value) },
                              }))
                            }
                            className="w-12 rounded border border-slate-300 px-1 py-0.5 text-right"
                          />
                          <span>max</span>
                          <input
                            type="number"
                            step={step}
                            value={st.max}
                            onChange={(e) =>
                              setAugState((prev) => ({
                                ...prev,
                                [m.name]: { ...st, max: Number(e.target.value) },
                              }))
                            }
                            className="w-12 rounded border border-slate-300 px-1 py-0.5 text-right"
                          />
                        </div>
                      )}
                    </div>
                  </div>
                );
              })}
            </div>
          </details>

          <button
            type="submit"
            disabled={previewBusy}
            className="flex w-full items-center justify-center gap-2 rounded-md bg-blue-700 px-4 py-2.5 text-xs font-semibold text-white transition-colors hover:bg-blue-800 disabled:opacity-60"
          >
            {previewBusy ? <Loader2 className="h-4 w-4 animate-spin" /> : <Play className="h-3.5 w-3.5" />}
            {previewBusy ? 'Rendering Line...' : 'Render Clean vs Augmented'}
          </button>

          {previewError && (
            <div role="alert" className="rounded-md border border-rose-200 bg-rose-50 p-3 text-xs text-rose-800">
              {previewError}
            </div>
          )}
        </form>

        {/* Right Output Canvas & Diagnostics */}
        <div className="space-y-5">
          <div className="rounded-lg border border-slate-200 bg-white p-5">
            {!preview ? (
              <div className="flex min-h-[260px] flex-col items-center justify-center text-center text-sm text-slate-500">
                <p className="font-medium text-slate-800">Render a line to compare Clean vs Augmented output</p>
                <p className="mt-1 max-w-md text-xs text-slate-500">
                  Adjust normalizer, font pool, decorations, or isolated augmentations on the left and click Render.
                </p>
              </div>
            ) : (
              <div className="space-y-4">
                <div className="flex flex-wrap items-center justify-between gap-3 border-b border-slate-200 pb-3 text-xs">
                  <div className="flex flex-wrap items-center gap-2">
                    <span className="font-semibold text-slate-900">Label:</span>
                    <code className="rounded bg-slate-100 px-2 py-0.5 font-mono text-slate-900">{preview.label}</code>
                    {preview.applied_augmentation && (
                      <span className="rounded bg-blue-50 px-2 py-0.5 font-mono font-medium text-blue-800">
                        {preview.applied_augmentation}
                        {preview.augmentation_intensity != null ? ` @ ${preview.augmentation_intensity.toFixed(2)}` : ''}
                      </span>
                    )}
                  </div>
                  <div className="font-mono text-slate-600 tabular-nums">
                    {preview.width}×{preview.height} px
                    {preview.font ? ` · ${preview.font.split('/').pop()}` : ''}
                  </div>
                </div>

                <div className="grid grid-cols-1 gap-4 md:grid-cols-2">
                  <div className="rounded border border-slate-200 bg-slate-50 p-3">
                    <div className="mb-2 text-xs font-semibold text-slate-700">Clean Render</div>
                    <div className="flex min-h-[84px] items-center justify-center overflow-auto border border-slate-200 bg-white p-2">
                      <img src={preview.clean_data_url} alt="Clean line render" className="max-w-full" />
                    </div>
                  </div>
                  <div className="rounded border border-slate-200 bg-slate-50 p-3">
                    <div className="mb-2 text-xs font-semibold text-slate-700">
                      Augmented Render {preview.applied_augmentation ? `(${preview.applied_augmentation})` : '(clean fallback)'}
                    </div>
                    <div className="flex min-h-[84px] items-center justify-center overflow-auto border border-slate-200 bg-white p-2">
                      <img src={preview.augmented_data_url} alt="Augmented line render" className="max-w-full" />
                    </div>
                  </div>
                </div>

                {profile && ctc && (
                  <div className="grid grid-cols-1 gap-4 border-t border-slate-200 pt-4 xl:grid-cols-2">
                    <div>
                      <div className="mb-2 flex items-center gap-1.5 text-xs font-semibold text-slate-800">
                        <Activity className="h-3.5 w-3.5 text-blue-700" />
                        Script Complexity Profile
                      </div>
                      <div className="grid grid-cols-3 gap-2 text-xs tabular-nums">
                        {[
                          ['Chars', profile.char_count],
                          ['Clusters', profile.cluster_count],
                          ['Coeng Stacks', profile.coeng_stacks],
                          ['Multi-Coeng', profile.multiple_coeng_stacks],
                          ['Marks/Vowels', profile.marks_diacritics],
                          ['Transitions', profile.script_transitions],
                        ].map(([lbl, val]) => (
                          <div key={String(lbl)} className="rounded border border-slate-200 bg-slate-50 px-2.5 py-1.5">
                            <div className="font-mono text-sm font-bold text-slate-900">{val}</div>
                            <div className="text-[11px] text-slate-500">{lbl}</div>
                          </div>
                        ))}
                      </div>
                    </div>

                    <div>
                      <div className="mb-2 flex items-center justify-between text-xs font-semibold text-slate-800">
                        <span>CTC Temporal Feasibility (stride {ctc.stride ?? 4})</span>
                        <span
                          className={`inline-flex items-center gap-1 font-mono ${
                            ctc.feasible ? 'text-emerald-700' : 'text-rose-700'
                          }`}
                        >
                          {ctc.feasible ? (
                            <CheckCircle2 className="h-3.5 w-3.5" />
                          ) : (
                            <AlertCircle className="h-3.5 w-3.5" />
                          )}
                          {ctc.feasible ? 'FEASIBLE' : 'UNDERFLOW'}
                        </span>
                      </div>
                      <div className="grid grid-cols-3 gap-2 text-xs tabular-nums">
                        <div className="rounded border border-slate-200 bg-slate-50 px-2.5 py-1.5">
                          <div className="font-mono text-sm font-bold text-slate-900">{ctc.ctc_min_frames}</div>
                          <div className="text-[11px] text-slate-500">Min Frames</div>
                        </div>
                        <div className="rounded border border-slate-200 bg-slate-50 px-2.5 py-1.5">
                          <div className="font-mono text-sm font-bold text-slate-900">{ctc.available_frames}</div>
                          <div className="text-[11px] text-slate-500">Avail Frames</div>
                        </div>
                        <div className="rounded border border-slate-200 bg-slate-50 px-2.5 py-1.5">
                          <div className="font-mono text-sm font-bold text-slate-900">
                            {ctc.headroom >= 0 ? '+' : ''}
                            {ctc.headroom}
                          </div>
                          <div className="text-[11px] text-slate-500">Headroom</div>
                        </div>
                      </div>
                    </div>
                  </div>
                )}
              </div>
            )}
          </div>

          {/* Isolated Verify MIN/MAX Method Strip */}
          {verifyOpen && (
            <div className="rounded-lg border border-slate-200 bg-white p-5">
              <div className="flex flex-wrap items-center justify-between gap-3 border-b border-slate-200 pb-3">
                <div>
                  <h2 className="text-sm font-bold text-slate-900">
                    Isolated MIN/MAX Verification ({verifySelected.size} selected / {allVerifyMethods.length} total)
                  </h2>
                  <p className="text-xs text-slate-500">
                    28 augmentations + 6 text_deco_* + 12 text_effect_* verified one at a time.
                  </p>
                </div>
                <div className="flex flex-wrap items-center gap-2 text-xs">
                  <select
                    value={verifyFilter}
                    onChange={(e) => setVerifyFilter(e.target.value as typeof verifyFilter)}
                    className="rounded border border-slate-300 bg-white px-2 py-1"
                  >
                    <option value="all">All (46)</option>
                    <option value="aug">Augmentations (28)</option>
                    <option value="text_deco">Decorations (6)</option>
                    <option value="text_effect">Text Effects (12)</option>
                  </select>
                  <label className="inline-flex items-center gap-1">
                    <span>MIN</span>
                    <input
                      type="number"
                      step={0.1}
                      value={verifyMin}
                      onChange={(e) => setVerifyMin(Number(e.target.value))}
                      className="w-14 rounded border border-slate-300 px-1.5 py-1 font-mono"
                    />
                  </label>
                  <label className="inline-flex items-center gap-1">
                    <span>MAX</span>
                    <input
                      type="number"
                      step={0.1}
                      value={verifyMax}
                      onChange={(e) => setVerifyMax(Number(e.target.value))}
                      className="w-14 rounded border border-slate-300 px-1.5 py-1 font-mono"
                    />
                  </label>
                  <button
                    type="button"
                    onClick={() => setVerifySelected(new Set(filteredVerifyMethods.map((m) => m.id)))}
                    className="rounded border border-slate-300 px-2 py-1 hover:bg-slate-50"
                  >
                    Select Visible
                  </button>
                  <button
                    type="button"
                    disabled={verifyBusy || verifySelected.size === 0}
                    onClick={runVerifyStrip}
                    className="inline-flex items-center gap-1.5 rounded bg-blue-700 px-3 py-1 font-semibold text-white hover:bg-blue-800 disabled:opacity-50"
                  >
                    {verifyBusy && <Loader2 className="h-3.5 w-3.5 animate-spin" />}
                    Run Verify
                  </button>
                </div>
              </div>

              <div className="mt-3 flex max-h-32 flex-wrap gap-1.5 overflow-y-auto">
                {filteredVerifyMethods.map((m) => {
                  const checked = verifySelected.has(m.id);
                  return (
                    <button
                      key={m.id}
                      type="button"
                      onClick={() =>
                        setVerifySelected((prev) => {
                          const next = new Set(prev);
                          if (next.has(m.id)) next.delete(m.id);
                          else next.add(m.id);
                          return next;
                        })
                      }
                      className={`rounded border px-2 py-0.5 font-mono text-[11px] ${
                        checked
                          ? 'border-blue-600 bg-blue-50 font-semibold text-blue-800'
                          : 'border-slate-200 bg-slate-50 text-slate-600 hover:bg-slate-100'
                      }`}
                    >
                      {m.id}
                    </button>
                  );
                })}
              </div>

              {verifyError && (
                <div role="alert" className="mt-3 rounded border border-rose-200 bg-rose-50 p-2.5 text-xs text-rose-800">
                  {verifyError}
                </div>
              )}

              {verifyResults.length > 0 && (
                <div className="mt-4 grid grid-cols-1 gap-3 md:grid-cols-2">
                  {verifyResults.map((res) => (
                    <div key={res.method} className="rounded border border-slate-200 bg-slate-50 p-2.5">
                      <div className="mb-1.5 flex items-center justify-between text-xs">
                        <span className="font-mono font-semibold text-slate-900">{res.method}</span>
                        <span className="font-mono text-[11px] text-slate-500">
                          MIN {res.local_min} / MAX {res.local_max}
                        </span>
                      </div>
                      <img src={res.comparison_data_url} alt={`Verify ${res.method}`} className="w-full rounded border border-slate-200 bg-white" />
                    </div>
                  ))}
                </div>
              )}
            </div>
          )}

          {/* Batch Generate Launcher */}
          {batchOpen && (
            <form onSubmit={launchGenerateJob} className="rounded-lg border border-slate-200 bg-white p-5">
              <div className="border-b border-slate-200 pb-3">
                <h2 className="text-sm font-bold text-slate-900">Batch `generate` Job Launcher</h2>
                <p className="text-xs text-slate-500">
                  Launches background <code className="font-mono">DatasetGenerator.generate_dataset</code> inside workspace{' '}
                  <code className="font-mono">{capabilities?.workspace || './output'}</code>.
                </p>
              </div>
              <div className="mt-3 grid grid-cols-2 gap-3 text-xs sm:grid-cols-5">
                <label>
                  <span className="font-medium text-slate-700">Output Subdir</span>
                  <input
                    type="text"
                    value={batchOutputDir}
                    onChange={(e) => setBatchOutputDir(e.target.value)}
                    className="mt-1 w-full rounded border border-slate-300 px-2 py-1.5 font-mono"
                  />
                </label>
                <label>
                  <span className="font-medium text-slate-700">Corpus Path (opt)</span>
                  <input
                    type="text"
                    value={batchCorpusPath}
                    onChange={(e) => setBatchCorpusPath(e.target.value)}
                    placeholder="uses input line if empty"
                    className="mt-1 w-full rounded border border-slate-300 px-2 py-1.5 font-mono"
                  />
                </label>
                <label>
                  <span className="font-medium text-slate-700">Copies</span>
                  <input
                    type="number"
                    min={1}
                    max={20}
                    value={batchCopies}
                    onChange={(e) => setBatchCopies(Math.max(1, Number(e.target.value)))}
                    className="mt-1 w-full rounded border border-slate-300 px-2 py-1.5 font-mono"
                  />
                </label>
                <label>
                  <span className="font-medium text-slate-700">Max Lines</span>
                  <input
                    type="number"
                    min={1}
                    value={batchMaxLines}
                    onChange={(e) => setBatchMaxLines(Math.max(1, Number(e.target.value)))}
                    className="mt-1 w-full rounded border border-slate-300 px-2 py-1.5 font-mono"
                  />
                </label>
                <label>
                  <span className="font-medium text-slate-700">Storage</span>
                  <select
                    value={batchStorage}
                    onChange={(e) => setBatchStorage(e.target.value as typeof batchStorage)}
                    className="mt-1 w-full rounded border border-slate-300 bg-white px-2 py-1.5"
                  >
                    <option value="both">both (raw+lmdb)</option>
                    <option value="raw">raw</option>
                    <option value="lmdb">lmdb</option>
                  </select>
                </label>
              </div>
              <div className="mt-3 flex items-center gap-3">
                <button
                  type="submit"
                  className="inline-flex items-center gap-1.5 rounded bg-blue-700 px-3.5 py-1.5 text-xs font-semibold text-white hover:bg-blue-800"
                >
                  <Rocket className="h-3.5 w-3.5" />
                  Start Generate Job
                </button>
                {batchJob && (
                  <span className="font-mono text-xs text-slate-700">
                    Job {batchJob.id}: <strong>{batchJob.status}</strong>
                    {batchJob.result?.output_dir ? ` -> ${String(batchJob.result.output_dir)}` : ''}
                    {batchJob.error ? ` (${batchJob.error})` : ''}
                  </span>
                )}
              </div>
              {batchError && (
                <div role="alert" className="mt-2 rounded border border-rose-200 bg-rose-50 p-2 text-xs text-rose-800">
                  {batchError}
                </div>
              )}
            </form>
          )}
        </div>
      </div>
    </div>
  );
};
