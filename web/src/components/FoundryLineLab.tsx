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
      <div className="flex flex-wrap items-baseline justify-between gap-4 border-b border-rules pb-4">
        <div>
          <div className="flex items-center gap-2.5">
            <h1 id="studio-view-title" tabIndex={-1} className="studio-title text-xl font-bold text-ink">Line Synthesis &amp; Verify Lab</h1>
            <span className=" bg-paper-alt px-2 py-0.5 font-mono text-[11px] font-medium text-ink">
              {capabilities?.foundry?.rust_accel ? 'Rust + Python' : 'Pure Python'}
            </span>
          </div>
          <p className="mt-1 text-sm text-graphite">
            Interactive <code className="font-mono text-xs">ImageRenderer</code> playground with Khmer normalization,
            CTC feasibility bounds, isolated 46-method verification, and batch dataset launcher.
          </p>
        </div>

        <div className="flex items-center gap-2">
          <button
            type="button"
            onClick={() => setVerifyOpen((v) => !v)}
            className={`inline-flex items-center gap-1.5 border px-3 py-1.5 text-xs font-medium transition-colors ${
 verifyOpen ? 'border-cobalt bg-paper-alt text-deep-cobalt' : 'border-rules bg-paper text-ink hover:bg-paper-alt'
 }`}
          >
            <FlaskConical aria-hidden="true" className="h-3.5 w-3.5" />
            Verify Strip (46)
          </button>
          <button
            type="button"
            onClick={() => setBatchOpen((v) => !v)}
            className={`inline-flex items-center gap-1.5 border px-3 py-1.5 text-xs font-medium transition-colors ${
 batchOpen ? 'border-cobalt bg-paper-alt text-deep-cobalt' : 'border-rules bg-paper text-ink hover:bg-paper-alt'
 }`}
          >
            <Rocket aria-hidden="true" className="h-3.5 w-3.5" />
            Batch Generate
          </button>
        </div>
      </div>

      {/* Main Split: Controls + Live Clean/Augmented Preview & Diagnostics */}
      <div className="grid grid-cols-1 gap-6 lg:grid-cols-[380px_minmax(0,1fr)]">
        <form onSubmit={runPreview} className="space-y-4 border border-rules bg-paper p-5">
          <div>
            <div className="flex items-center justify-between">
              <label htmlFor="line-text" className="text-xs font-semibold text-ink">
                Input Text Line
              </label>
              <select
                aria-label="Load sample line"
                value=""
                onChange={(e) => {
                  if (e.target.value) setText(e.target.value);
                }}
                className=" border border-rules bg-paper-alt px-2 py-0.5 text-[11px] text-graphite"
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
              className="mt-1.5 w-full border border-rules px-3 py-2 text-sm text-ink "
            />
          </div>

          <div className="grid grid-cols-2 gap-3">
            <label className="text-xs">
              <span className="font-semibold text-ink">Normalizer</span>
              <select
                value={normalizer}
                onChange={(e) => setNormalizer(e.target.value as typeof normalizer)}
                className="mt-1 w-full border border-rules bg-paper px-2.5 py-1.5 text-xs"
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
              <span className="font-semibold text-ink">Language Pool</span>
              <select
                value={language}
                onChange={(e) => setLanguage(e.target.value as typeof language)}
                className="mt-1 w-full border border-rules bg-paper px-2.5 py-1.5 text-xs"
              >
                <option value="mixed">mixed</option>
                <option value="khmer">khmer</option>
                <option value="english">english</option>
              </select>
            </label>
          </div>

          <div className="grid grid-cols-2 gap-3">
            <label className="text-xs">
              <span className="font-semibold text-ink">Font Pool</span>
              <select
                value={fontPool}
                onChange={(e) => {
                  setFontPool(e.target.value);
                  setFontPath('');
                }}
                className="mt-1 w-full border border-rules bg-paper px-2.5 py-1.5 text-xs"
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
              <span className="font-semibold text-ink">Font Override</span>
              <select
                value={fontPath}
                onChange={(e) => setFontPath(e.target.value)}
                className="mt-1 w-full border border-rules bg-paper px-2.5 py-1.5 text-xs"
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
              <span className="font-semibold text-ink">Height (px)</span>
              <input
                type="number"
                min={16}
                max={256}
                value={imageHeight}
                onChange={(e) => setImageHeight(Math.max(16, Number(e.target.value)))}
                className="mt-1 w-full border border-rules px-2.5 py-1.5 font-mono text-xs"
              />
            </label>
            <label className="text-xs">
              <span className="font-semibold text-ink">Color Mode</span>
              <select
                value={colorMode}
                onChange={(e) => setColorMode(Number(e.target.value) as 1 | 3)}
                className="mt-1 w-full border border-rules bg-paper px-2 py-1.5 text-xs"
              >
                <option value={3}>RGB (3ch)</option>
                <option value={1}>Gray (1ch)</option>
              </select>
            </label>
            <label className="text-xs">
              <span className="font-semibold text-ink">Seed</span>
              <input
                type="number"
                value={seed}
                onChange={(e) => setSeed(Number(e.target.value))}
                className="mt-1 w-full border border-rules px-2.5 py-1.5 font-mono text-xs"
              />
            </label>
          </div>

          <div className="grid grid-cols-2 gap-3">
            <label className="text-xs">
              <span className="font-semibold text-ink">Background Mode</span>
              <select
                value={bgColorMode}
                onChange={(e) => setBgColorMode(e.target.value)}
                className="mt-1 w-full border border-rules bg-paper px-2.5 py-1.5 text-xs"
              >
                {(foundryInfo?.bg_color_modes?.length ? foundryInfo.bg_color_modes : BG_COLOR_MODES).map((m) => (
                  <option key={m} value={m}>
                    {m}
                  </option>
                ))}
              </select>
            </label>
            <label className="mt-5 flex cursor-pointer items-center gap-2 text-xs text-ink">
              <input
                type="checkbox"
                checked={multilingual}
                onChange={(e) => setMultilingual(e.target.checked)}
                className="h-3.5 w-3.5 border-rules text-deep-cobalt"
              />
              <span>Multilingual RAQM</span>
            </label>
          </div>

          {/* Decorations & Text Effects */}
          <details className=" border border-rules bg-paper-alt p-3">
            <summary className="cursor-pointer text-xs font-semibold text-ink">
              Decorations ({decoCatalog.length}) &amp; Text Effects ({effectCatalog.length})
            </summary>
            <div className="mt-2.5 space-y-2.5 text-xs">
              <div className="grid grid-cols-2 gap-1.5">
                {decoCatalog.map((d) => {
                  const active = (decoProb[d.name] ?? 0) > 0;
                  return (
                    <label key={d.name} className="flex items-center gap-1.5 text-ink" title={d.description}>
                      <input
                        type="checkbox"
                        checked={active}
                        onChange={(e) =>
                          setDecoProb((prev) => ({ ...prev, [d.name]: e.target.checked ? 1.0 : 0.0 }))
                        }
                        className="h-3.5 w-3.5 border-rules text-deep-cobalt"
                      />
                      <span className="truncate capitalize">{d.name}</span>
                    </label>
                  );
                })}
              </div>
              <div className="border-t border-rules pt-2">
                <div className="mb-1 text-[11px] font-medium text-graphite">Text Effect (first hit wins)</div>
                <div className="grid grid-cols-3 gap-1.5">
                  {effectCatalog.map((ef) => {
                    const active = (effectProb[ef.name] ?? 0) > 0;
                    return (
                      <label key={ef.name} className="flex items-center gap-1 text-[11px] text-ink" title={ef.description}>
                        <input
                          type="checkbox"
                          checked={active}
                          onChange={(e) =>
                            setEffectProb((prev) => ({ ...prev, [ef.name]: e.target.checked ? 1.0 : 0.0 }))
                          }
                          className="h-3 w-3 border-rules text-deep-cobalt"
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
          <details className=" border border-rules bg-paper-alt p-3" open>
            <summary className="flex cursor-pointer items-center justify-between text-xs font-semibold text-ink">
              <span className="inline-flex items-center gap-1.5">
                <Sliders aria-hidden="true" className="h-3.5 w-3.5 text-graphite" />
                Isolated Augmentations ({augCatalog.length})
              </span>
              <span className="font-mono text-[11px] text-graphite">
                {Object.values(augState).filter((s) => s.enabled).length} active
              </span>
            </summary>
            <div className="mt-2.5 max-h-60 space-y-1.5 overflow-y-auto pr-1 text-[11px]">
              {augCatalog.map((m) => {
                const st = augState[m.name] ?? { enabled: false, prob: 0.3, min: m.default_min, max: m.default_max };
                const step = m.range_unit === 'px' || m.range_unit === 'pixels' ? 1 : 0.05;
                return (
                  <div key={m.name} className=" border border-rules bg-paper px-2 py-1.5" title={m.description}>
                    <div className="flex items-center justify-between gap-2">
                      <label className="flex cursor-pointer items-center gap-1.5 font-medium text-ink">
                        <input
                          type="checkbox"
                          checked={st.enabled}
                          onChange={(e) =>
                            setAugState((prev) => ({
                              ...prev,
                              [m.name]: { ...st, enabled: e.target.checked },
                            }))
                          }
                          className="h-3.5 w-3.5 border-rules text-deep-cobalt"
                        />
                        <span className="font-mono">{m.name}</span>
                      </label>
                      {st.enabled && (
                        <div className="flex items-center gap-1 font-mono text-[10.5px] text-graphite">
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
                            className="w-12 border border-rules px-1 py-0.5 text-right"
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
                            className="w-12 border border-rules px-1 py-0.5 text-right"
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
                            className="w-12 border border-rules px-1 py-0.5 text-right"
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
            className="btn flex w-full items-center justify-center gap-2 px-4 py-2.5 text-xs font-semibold text-ink transition-colors disabled:opacity-60"
          >
            {previewBusy ? <Loader2 aria-hidden="true" className="h-4 w-4 animate-spin" /> : <Play aria-hidden="true" className="h-3.5 w-3.5" />}
            {previewBusy ? 'Rendering Line...' : 'Render Clean vs Augmented'}
          </button>

          {previewError && (
            <div role="alert" className=" border border-cobalt bg-paper-alt p-3 text-xs text-ink">
              {previewError}
            </div>
          )}
        </form>

        {/* Right Output Canvas & Diagnostics */}
        <div className="space-y-5">
          <div className=" border border-rules bg-paper p-5">
            {!preview ? (
              <div className="flex min-h-[260px] flex-col items-center justify-center text-center text-sm text-graphite">
                <p className="font-medium text-ink">Render a line to compare Clean vs Augmented output</p>
                <p className="mt-1 max-w-md text-xs text-graphite">
                  Adjust normalizer, font pool, decorations, or isolated augmentations on the left and click Render.
                </p>
              </div>
            ) : (
              <div className="space-y-4">
                <div className="flex flex-wrap items-center justify-between gap-3 border-b border-rules pb-3 text-xs">
                  <div className="flex flex-wrap items-center gap-2">
                    <span className="font-semibold text-ink">Label:</span>
                    <code className=" bg-paper-alt px-2 py-0.5 font-mono text-ink">{preview.label}</code>
                    {preview.applied_augmentation && (
                      <span className=" bg-paper-alt px-2 py-0.5 font-mono font-medium text-deep-cobalt">
                        {preview.applied_augmentation}
                        {preview.augmentation_intensity != null ? ` @ ${preview.augmentation_intensity.toFixed(2)}` : ''}
                      </span>
                    )}
                  </div>
                  <div className="font-mono text-graphite tabular-nums">
                    {preview.width}×{preview.height} px
                    {preview.font ? ` · ${preview.font.split('/').pop()}` : ''}
                  </div>
                </div>

                <div className="grid grid-cols-1 gap-4 md:grid-cols-2">
                  <div className=" border border-rules bg-paper-alt p-3">
                    <div className="mb-2 text-xs font-semibold text-ink">Clean Render</div>
                    <div className="flex min-h-[84px] items-center justify-center overflow-auto border border-rules bg-paper p-2">
                      <img src={preview.clean_data_url} alt="Clean line render" className="max-w-full" />
                    </div>
                  </div>
                  <div className=" border border-rules bg-paper-alt p-3">
                    <div className="mb-2 text-xs font-semibold text-ink">
                      Augmented Render {preview.applied_augmentation ? `(${preview.applied_augmentation})` : '(clean fallback)'}
                    </div>
                    <div className="flex min-h-[84px] items-center justify-center overflow-auto border border-rules bg-paper p-2">
                      <img src={preview.augmented_data_url} alt="Augmented line render" className="max-w-full" />
                    </div>
                  </div>
                </div>

                {profile && ctc && (
                  <div className="grid grid-cols-1 gap-4 border-t border-rules pt-4 xl:grid-cols-2">
                    <div>
                      <div className="mb-2 flex items-center gap-1.5 text-xs font-semibold text-ink">
                        <Activity aria-hidden="true" className="h-3.5 w-3.5 text-deep-cobalt" />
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
                          <div key={String(lbl)} className=" border border-rules bg-paper-alt px-2.5 py-1.5">
                            <div className="font-mono text-sm font-bold text-ink">{val}</div>
                            <div className="text-[11px] text-graphite">{lbl}</div>
                          </div>
                        ))}
                      </div>
                    </div>

                    <div>
                      <div className="mb-2 flex items-center justify-between text-xs font-semibold text-ink">
                        <span>CTC Temporal Feasibility (stride {ctc.stride ?? 4})</span>
                        <span
                          className="inline-flex items-center gap-1 font-mono text-ink"
                        >
                          {ctc.feasible ? (
                            <CheckCircle2 aria-hidden="true" className="h-3.5 w-3.5" />
                          ) : (
                            <AlertCircle aria-hidden="true" className="h-3.5 w-3.5" />
                          )}
                          {ctc.feasible ? 'FEASIBLE' : 'UNDERFLOW'}
                        </span>
                      </div>
                      <div className="grid grid-cols-3 gap-2 text-xs tabular-nums">
                        <div className=" border border-rules bg-paper-alt px-2.5 py-1.5">
                          <div className="font-mono text-sm font-bold text-ink">{ctc.ctc_min_frames}</div>
                          <div className="text-[11px] text-graphite">Min Frames</div>
                        </div>
                        <div className=" border border-rules bg-paper-alt px-2.5 py-1.5">
                          <div className="font-mono text-sm font-bold text-ink">{ctc.available_frames}</div>
                          <div className="text-[11px] text-graphite">Avail Frames</div>
                        </div>
                        <div className=" border border-rules bg-paper-alt px-2.5 py-1.5">
                          <div className="font-mono text-sm font-bold text-ink">
                            {ctc.headroom >= 0 ? '+' : ''}
                            {ctc.headroom}
                          </div>
                          <div className="text-[11px] text-graphite">Headroom</div>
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
            <div className=" border border-rules bg-paper p-5">
              <div className="flex flex-wrap items-center justify-between gap-3 border-b border-rules pb-3">
                <div>
                  <h2 className="text-sm font-bold text-ink">
                    Isolated MIN/MAX Verification ({verifySelected.size} selected / {allVerifyMethods.length} total)
                  </h2>
                  <p className="text-xs text-graphite">
                    28 augmentations + 6 text_deco_* + 12 text_effect_* verified one at a time.
                  </p>
                </div>
                <div className="flex flex-wrap items-center gap-2 text-xs">
                  <select
                    value={verifyFilter}
                    onChange={(e) => setVerifyFilter(e.target.value as typeof verifyFilter)}
                    className=" border border-rules bg-paper px-2 py-1"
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
                      className="w-14 border border-rules px-1.5 py-1 font-mono"
                    />
                  </label>
                  <label className="inline-flex items-center gap-1">
                    <span>MAX</span>
                    <input
                      type="number"
                      step={0.1}
                      value={verifyMax}
                      onChange={(e) => setVerifyMax(Number(e.target.value))}
                      className="w-14 border border-rules px-1.5 py-1 font-mono"
                    />
                  </label>
                  <button
                    type="button"
                    onClick={() => setVerifySelected(new Set(filteredVerifyMethods.map((m) => m.id)))}
                    className=" border border-rules px-2 py-1 hover:bg-paper-alt"
                  >
                    Select Visible
                  </button>
                  <button
                    type="button"
                    disabled={verifyBusy || verifySelected.size === 0}
                    onClick={runVerifyStrip}
                    className="btn inline-flex items-center gap-1.5 px-3 py-1 font-semibold text-ink disabled:opacity-50"
                  >
                    {verifyBusy && <Loader2 aria-hidden="true" className="h-3.5 w-3.5 animate-spin" />}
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
                      className={` border px-2 py-0.5 font-mono text-[11px] ${
 checked
 ? 'border-cobalt bg-paper-alt font-semibold text-deep-cobalt'
 : 'border-rules bg-paper-alt text-graphite hover:bg-paper-alt'
 }`}
                    >
                      {m.id}
                    </button>
                  );
                })}
              </div>

              {verifyError && (
                <div role="alert" className="mt-3 border border-cobalt bg-paper-alt p-2.5 text-xs text-ink">
                  {verifyError}
                </div>
              )}

              {verifyResults.length > 0 && (
                <div className="mt-4 grid grid-cols-1 gap-3 md:grid-cols-2">
                  {verifyResults.map((res) => (
                    <div key={res.method} className=" border border-rules bg-paper-alt p-2.5">
                      <div className="mb-1.5 flex items-center justify-between text-xs">
                        <span className="font-mono font-semibold text-ink">{res.method}</span>
                        <span className="font-mono text-[11px] text-graphite">
                          MIN {res.local_min} / MAX {res.local_max}
                        </span>
                      </div>
                      <img src={res.comparison_data_url} alt={`Verify ${res.method}`} className="w-full border border-rules bg-paper" />
                    </div>
                  ))}
                </div>
              )}
            </div>
          )}

          {/* Batch Generate Launcher */}
          {batchOpen && (
            <form onSubmit={launchGenerateJob} className=" border border-rules bg-paper p-5">
              <div className="border-b border-rules pb-3">
                <h2 className="text-sm font-bold text-ink">Batch `generate` Job Launcher</h2>
                <p className="text-xs text-graphite">
                  Launches background <code className="font-mono">DatasetGenerator.generate_dataset</code> inside workspace{' '}
                  <code className="font-mono">{capabilities?.workspace || './output'}</code>.
                </p>
              </div>
              <div className="mt-3 grid grid-cols-2 gap-3 text-xs sm:grid-cols-5">
                <label>
                  <span className="font-medium text-ink">Output Subdir</span>
                  <input
                    type="text"
                    value={batchOutputDir}
                    onChange={(e) => setBatchOutputDir(e.target.value)}
                    className="mt-1 w-full border border-rules px-2 py-1.5 font-mono"
                  />
                </label>
                <label>
                  <span className="font-medium text-ink">Corpus Path (opt)</span>
                  <input
                    type="text"
                    value={batchCorpusPath}
                    onChange={(e) => setBatchCorpusPath(e.target.value)}
                    placeholder="uses input line if empty"
                    className="mt-1 w-full border border-rules px-2 py-1.5 font-mono"
                  />
                </label>
                <label>
                  <span className="font-medium text-ink">Copies</span>
                  <input
                    type="number"
                    min={1}
                    max={20}
                    value={batchCopies}
                    onChange={(e) => setBatchCopies(Math.max(1, Number(e.target.value)))}
                    className="mt-1 w-full border border-rules px-2 py-1.5 font-mono"
                  />
                </label>
                <label>
                  <span className="font-medium text-ink">Max Lines</span>
                  <input
                    type="number"
                    min={1}
                    value={batchMaxLines}
                    onChange={(e) => setBatchMaxLines(Math.max(1, Number(e.target.value)))}
                    className="mt-1 w-full border border-rules px-2 py-1.5 font-mono"
                  />
                </label>
                <label>
                  <span className="font-medium text-ink">Storage</span>
                  <select
                    value={batchStorage}
                    onChange={(e) => setBatchStorage(e.target.value as typeof batchStorage)}
                    className="mt-1 w-full border border-rules bg-paper px-2 py-1.5"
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
                  className="btn inline-flex items-center gap-1.5 px-3.5 py-1.5 text-xs font-semibold text-ink "
                >
                  <Rocket aria-hidden="true" className="h-3.5 w-3.5" />
                  Start Generate Job
                </button>
                {batchJob && (
                  <span className="font-mono text-xs text-ink">
                    Job {batchJob.id}: <strong>{batchJob.status}</strong>
                    {batchJob.result?.output_dir ? ` -> ${String(batchJob.result.output_dir)}` : ''}
                    {batchJob.error ? ` (${batchJob.error})` : ''}
                  </span>
                )}
              </div>
              {batchError && (
                <div role="alert" className="mt-2 border border-cobalt bg-paper-alt p-2 text-xs text-ink">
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
