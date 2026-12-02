import React, { useEffect, useLayoutEffect, useMemo, useRef, useState } from 'react';
import { StudioSelect, StudioSelectOption } from './StudioSelect';
import {
  Activity,
  AlertCircle,
  CheckCircle2,
  FlaskConical,
  Loader2,
  Play,
  Rocket,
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
  const verifyHeading = useRef<HTMLHeadingElement>(null);
  const batchHeading = useRef<HTMLHeadingElement>(null);

  useLayoutEffect(() => {
    if (verifyOpen) verifyHeading.current?.focus();
  }, [verifyOpen]);

  useLayoutEffect(() => {
    if (batchOpen) batchHeading.current?.focus();
  }, [batchOpen]);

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
  const activeFontPath = availableFonts.find((font) => font.path === fontPath)?.path ?? null;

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

  const runPreview = async (e: React.FormEvent) => {
    e.preventDefault();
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
          font_path: activeFontPath,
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
    <div className="studio-page space-y-5">
      <header className="studio-page-header">
        <div>
          <h1 id="studio-view-title" tabIndex={-1} className="studio-title">Line Lab</h1>
          <p>Render a Khmer or English line, compare the clean and augmented images, and check the OCR label.</p>
        </div>

        <div className="flex flex-wrap gap-2">
          <button
            type="button"
            aria-expanded={verifyOpen}
            aria-controls="line-verification"
            onClick={() => setVerifyOpen((v) => !v)}
            className="btn"
          >
            <FlaskConical aria-hidden="true" className="size-4" />
            Verify methods
          </button>
          <button
            type="button"
            aria-expanded={batchOpen}
            aria-controls="line-batch"
            onClick={() => setBatchOpen((v) => !v)}
            className="btn"
          >
            <Rocket aria-hidden="true" className="size-4" />
            Generate batch
          </button>
        </div>
      </header>

      <form
        onSubmit={runPreview}
        onInvalidCapture={(event) => {
          let details = (event.target as HTMLElement).closest('details');
          while (details) {
            details.open = true;
            details = details.parentElement?.closest('details') ?? null;
          }
        }}
        className="line-workspace studio-form"
      >
        <div className="studio-panel space-y-3">
          <div className="flex flex-wrap items-center justify-between gap-2">
              <label htmlFor="line-text" className="font-semibold text-ink">
                Text to render
              </label>
              <StudioSelect
                aria-label="Load sample line"
                value=""
                onValueChange={(value) => {
                  if (value) setText(value);
                }}
                className="w-40"
              >
                <StudioSelectOption value="">Load sample…</StudioSelectOption>
                {SAMPLE_LINES.map((sample) => (
                  <StudioSelectOption key={sample} value={sample}>{sample}</StudioSelectOption>
                ))}
              </StudioSelect>
          </div>
          <textarea
            id="line-text"
            rows={3}
            value={text}
            onChange={(e) => setText(e.target.value)}
            className="block w-full px-3 py-2"
          />
          <button type="submit" disabled={previewBusy} className="btn-primary w-full">
            {previewBusy ? <Loader2 aria-hidden="true" className="size-4 animate-spin" /> : <Play aria-hidden="true" className="size-4" />}
            {previewBusy ? 'Rendering…' : 'Render preview'}
          </button>
          {previewError && (
            <p role="alert" className="border border-rules bg-paper-alt p-3 text-sm">{previewError}</p>
          )}
        </div>

        <div className="line-settings studio-panel order-last">
          <h2 className="studio-section-title mb-2">Render settings</h2>
          <details>
            <summary>Language, font &amp; image</summary>
            <div className="space-y-3 pb-3">
              <div className="grid grid-cols-2 gap-3">
                <label className="text-xs">
                  <span className="font-semibold text-ink">Normalizer</span>
                  <StudioSelect
                    aria-label="Normalizer"
                    value={normalizer}
                    onValueChange={(value) => setNormalizer(value as typeof normalizer)}
                    className="mt-1 w-full"
                  >
                    {(foundryInfo?.normalizers?.length
                      ? foundryInfo.normalizers
                      : [
                          { id: 'legacy-khmer', label: 'legacy-khmer' },
                          { id: 'nfc', label: 'nfc' },
                          { id: 'none', label: 'none' },
                        ]
                    ).map((n) => (
                      <StudioSelectOption key={n.id} value={n.id}>{n.label || n.id}</StudioSelectOption>
                    ))}
                  </StudioSelect>
                </label>
                <label className="text-xs">
                  <span className="font-semibold text-ink">Language Pool</span>
                  <StudioSelect
                    aria-label="Language Pool"
                    value={language}
                    onValueChange={(value) => setLanguage(value as typeof language)}
                    className="mt-1 w-full"
                  >
                    <StudioSelectOption value="mixed">mixed</StudioSelectOption>
                    <StudioSelectOption value="khmer">khmer</StudioSelectOption>
                    <StudioSelectOption value="english">english</StudioSelectOption>
                  </StudioSelect>
                </label>
              </div>

              <div className="grid grid-cols-2 gap-3">
                <label className="text-xs">
                  <span className="font-semibold text-ink">Font Pool</span>
                  <StudioSelect
                    aria-label="Font Pool"
                    value={fontPool}
                    onValueChange={(value) => {
                      setFontPool(value);
                      setFontPath('');
                    }}
                    className="mt-1 w-full"
                  >
                    <StudioSelectOption value="">Auto ({language})</StudioSelectOption>
                    {poolNames.map((p) => (
                      <StudioSelectOption key={p} value={p}>{p}</StudioSelectOption>
                    ))}
                  </StudioSelect>
                </label>
                <label className="text-xs">
                  <span className="font-semibold text-ink">Font Override</span>
                  <StudioSelect
                    aria-label="Font Override"
                    value={activeFontPath ?? ''}
                    onValueChange={setFontPath}
                    className="mt-1 w-full"
                  >
                    <StudioSelectOption value="">Random ({availableFonts.length})</StudioSelectOption>
                    {availableFonts.map((f) => (
                      <StudioSelectOption key={f.path} value={f.path}>
                        {f.name || f.path.split('/').pop()}
                      </StudioSelectOption>
                    ))}
                  </StudioSelect>
                </label>
              </div>

              <div className="grid grid-cols-2 gap-3 sm:grid-cols-3">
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
                  <StudioSelect
                    aria-label="Color Mode"
                    value={colorMode}
                    onValueChange={(value) => setColorMode(Number(value) as 1 | 3)}
                    className="mt-1 w-full"
                  >
                    <StudioSelectOption value={3}>RGB (3ch)</StudioSelectOption>
                    <StudioSelectOption value={1}>Gray (1ch)</StudioSelectOption>
                  </StudioSelect>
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
                  <StudioSelect aria-label="Background Mode" value={bgColorMode} onValueChange={setBgColorMode} className="mt-1 w-full">
                    {(foundryInfo?.bg_color_modes?.length ? foundryInfo.bg_color_modes : BG_COLOR_MODES).map((m) => (
                      <StudioSelectOption key={m} value={m}>{m}</StudioSelectOption>
                    ))}
                  </StudioSelect>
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

            </div>
          </details>

          <details>
            <summary>Decorations &amp; text effects</summary>
            <div className="space-y-2.5 pb-3">
              <div className="grid grid-cols-2 gap-x-2 gap-y-1">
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
                      <span className="capitalize">{d.name}</span>
                    </label>
                  );
                })}
              </div>
              <div className="border-t border-rules pt-2">
                <div className="mb-1 text-sm text-graphite">The first selected effect is applied.</div>
                <div className="grid grid-cols-2 gap-x-2 gap-y-1">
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
                        <span className="capitalize">{ef.name}</span>
                      </label>
                    );
                  })}
                </div>
              </div>
            </div>
          </details>

          <details>
            <summary>
              Augmentations <span className="ml-1 text-xs font-normal text-graphite">({Object.values(augState).filter((s) => s.enabled).length} active)</span>
            </summary>
            <div className="max-h-80 space-y-2 overflow-y-auto px-1 pb-3">
              {augCatalog.map((m) => {
                const st = augState[m.name] ?? { enabled: false, prob: 0.3, min: m.default_min, max: m.default_max };
                const step = m.range_unit === 'px' || m.range_unit === 'pixels' ? 1 : 0.05;
                return (
                  <div key={m.name} className="space-y-1 border border-rules bg-paper-alt px-2.5 py-2" title={m.description}>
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
                      <div className="grid grid-cols-3 gap-2 text-graphite">
                        <label className="grid gap-1">Probability
                        <input
                          aria-label={`${m.name} probability`}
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
                          className="w-full px-1.5 font-mono"
                        />
                        </label>
                        <label className="grid gap-1">Min
                        <input
                          aria-label={`${m.name} minimum intensity`}
                          type="number"
                          step={step}
                          value={st.min}
                          onChange={(e) =>
                            setAugState((prev) => ({
                              ...prev,
                              [m.name]: { ...st, min: Number(e.target.value) },
                            }))
                          }
                          className="w-full px-1.5 font-mono"
                        />
                        </label>
                        <label className="grid gap-1">Max
                        <input
                          aria-label={`${m.name} maximum intensity`}
                          type="number"
                          step={step}
                          value={st.max}
                          onChange={(e) =>
                            setAugState((prev) => ({
                              ...prev,
                              [m.name]: { ...st, max: Number(e.target.value) },
                            }))
                          }
                          className="w-full px-1.5 font-mono"
                        />
                        </label>
                      </div>
                    )}
                  </div>
                );
              })}
            </div>
          </details>

        </div>

        <section aria-labelledby="line-preview-title" className="line-preview studio-panel">
          <div className="mb-4 flex flex-wrap items-center justify-between gap-x-3 gap-y-1 border-b border-rules pb-3">
            <h2 id="line-preview-title" className="studio-section-title">Preview</h2>
            <span role="status" className="text-sm text-graphite">
              {previewBusy ? 'Rendering line…' : preview && !previewError ? 'Preview ready' : ''}
            </span>
          </div>
          {!preview ? (
            <div className="flex min-h-36 items-center justify-center border border-dashed border-rules bg-paper-alt px-4 py-6 text-center text-sm text-graphite">
              Clean and augmented images will appear here when you render the line.
            </div>
          ) : (
            <div className="studio-enter space-y-4">
              <div className="flex flex-wrap items-center justify-between gap-3 border-b border-rules pb-3 text-xs">
                <div className="flex flex-wrap items-center gap-2">
                  <span className="font-semibold text-ink">Label:</span>
                  <code className="min-w-0 max-w-full bg-paper-alt px-2 py-0.5 font-mono text-sm [overflow-wrap:anywhere] text-ink">{preview.label}</code>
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

              <div className="grid gap-3">
                <figure className="min-w-0 border border-rules bg-paper-alt p-3">
                  <figcaption className="mb-2 text-sm font-semibold">Clean</figcaption>
                  <div className="flex min-h-[84px] items-center justify-center border border-rules bg-paper p-2">
                    <img src={preview.clean_data_url} alt="Line before augmentation" className="max-w-full" />
                  </div>
                </figure>
                <figure className="min-w-0 border border-rules bg-paper-alt p-3">
                  <figcaption className="mb-2 text-sm font-semibold">
                    Augmented {preview.applied_augmentation ? `(${preview.applied_augmentation})` : '(no augmentation applied)'}
                  </figcaption>
                  <div className="flex min-h-[84px] items-center justify-center border border-rules bg-paper p-2">
                    <img src={preview.augmented_data_url} alt="Line after the augmentation step" className="max-w-full" />
                  </div>
                </figure>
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
        </section>
      </form>

      <div id="line-verification" hidden={!verifyOpen}>
        {verifyOpen && (
          <section aria-labelledby="line-verify-title" className="studio-panel studio-form studio-enter">
            <div className="flex flex-wrap items-center justify-between gap-3 border-b border-rules pb-3">
              <div>
                <h2 ref={verifyHeading} tabIndex={-1} id="line-verify-title" className="studio-section-title line-followup-title">
                  Verify methods
                </h2>
                <p className="text-sm text-graphite">
                  Compare each selected method at minimum and maximum intensity. {verifySelected.size} of {allVerifyMethods.length} selected.
                </p>
              </div>
              <div className="flex flex-wrap items-center gap-2 text-xs">
                <StudioSelect
                  aria-label="Filter verification methods"
                  value={verifyFilter}
                  onValueChange={(value) => setVerifyFilter(value as typeof verifyFilter)}
                >
                  <StudioSelectOption value="all">All methods</StudioSelectOption>
                  <StudioSelectOption value="aug">Augmentations</StudioSelectOption>
                  <StudioSelectOption value="text_deco">Decorations</StudioSelectOption>
                  <StudioSelectOption value="text_effect">Text effects</StudioSelectOption>
                </StudioSelect>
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
                  className="btn"
                >
                  Select visible
                </button>
                <button
                  type="button"
                  disabled={verifyBusy || verifySelected.size === 0}
                  onClick={runVerifyStrip}
                  className="btn-primary"
                >
                  {verifyBusy && <Loader2 aria-hidden="true" className="size-4 animate-spin" />}
                  {verifyBusy ? 'Verifying…' : 'Run verification'}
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
                    aria-pressed={checked}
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
          </section>
        )}
      </div>

      <div id="line-batch" hidden={!batchOpen}>
        {batchOpen && (
          <form aria-labelledby="line-batch-title" onSubmit={launchGenerateJob} className="studio-panel studio-form studio-enter">
            <div className="border-b border-rules pb-3">
              <h2 ref={batchHeading} tabIndex={-1} id="line-batch-title" className="studio-section-title line-followup-title">
                Generate a batch
              </h2>
              <p className="text-sm break-words text-graphite">
                Generate a dataset using the line above or a corpus file. Output goes under{' '}
                <code className="font-mono">{capabilities?.workspace || './output'}</code>.
              </p>
            </div>
            <div className="mt-3 grid grid-cols-2 gap-3 sm:grid-cols-3 xl:grid-cols-5">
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
                <StudioSelect
                  aria-label="Storage"
                  value={batchStorage}
                  onValueChange={(value) => setBatchStorage(value as typeof batchStorage)}
                  className="mt-1 w-full"
                >
                  <StudioSelectOption value="both">both (raw+lmdb)</StudioSelectOption>
                  <StudioSelectOption value="raw">raw</StudioSelectOption>
                  <StudioSelectOption value="lmdb">lmdb</StudioSelectOption>
                </StudioSelect>
              </label>
            </div>
            <div className="mt-3 flex flex-wrap items-center gap-3">
              <button type="submit" className="btn-primary">
                <Rocket aria-hidden="true" className="size-4" />
                Start batch job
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
  );
};
