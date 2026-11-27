import React, { useEffect, useState } from 'react';
import { Download, Loader2, Play, Shuffle } from 'lucide-react';
import { FONT_CATALOG } from '../synth/fonts';
import {
  KHMER_STRESS_PRESETS,
  KhmerStressPresetId,
  SpectrifyConfig,
} from '../synth/spectrify';
import { TEMPLATE_CATALOG } from '../synth/templates';
import { CaptureMode, LanguageMode, PageAnnotation } from '../synth/types';
import { TableGridPreview } from './TableGridPreview';

function formatCategory(cat: string): string {
  return cat
    .split('_')
    .map((w) => w.charAt(0).toUpperCase() + w.slice(1))
    .join(' ');
}

interface SynthesizeWorkbenchProps {
  onOpenIn3DLab: (annotation: PageAnnotation, cleanDataUrl: string) => void;
  activeSpectrifyConfig?: SpectrifyConfig;
  defaultSpectrifyEnabled?: boolean;
  docSynthAvailable?: boolean;
  docSynthReason?: string;
}

interface LiveSynthesisResponse {
  annotation: PageAnnotation;
  cleanDataUrl: string;
  capturedDataUrl: string;
  overlayDataUrl?: string;
  tableCrops: Array<{ tableId: string; dataUrl: string }>;
}

const KHMER_FONTS = FONT_CATALOG.filter((f) => f.script === 'khmer');

export const SynthesizeWorkbench: React.FC<SynthesizeWorkbenchProps> = ({
  onOpenIn3DLab,
  activeSpectrifyConfig,
  defaultSpectrifyEnabled = false,
  docSynthAvailable = true,
  docSynthReason,
}) => {
  const [templateId, setTemplateId] = useState<string>(TEMPLATE_CATALOG[6].id); // Commercial VAT Invoice
  const [languageMode, setLanguageMode] = useState<LanguageMode>('mixed');
  const [captureMode, setCaptureMode] = useState<CaptureMode>('photo');
  const [khmerFont, setKhmerFont] = useState<string>('');
  const [seedInput, setSeedInput] = useState<string>('2026');
  const [spectrifyEnabled, setSpectrifyEnabled] = useState<boolean>(defaultSpectrifyEnabled);
  const [stressSelection, setStressSelection] = useState<string>(defaultSpectrifyEnabled ? 'lab_profile' : 'none');
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [result, setResult] = useState<LiveSynthesisResponse | null>(null);
  const [previewTab, setPreviewTab] = useState<'overlay' | 'captured' | 'clean'>('overlay');

  useEffect(() => {
    if (defaultSpectrifyEnabled) {
      setSpectrifyEnabled(true);
      setCaptureMode('photo');
      setStressSelection('lab_profile');
    }
  }, [defaultSpectrifyEnabled, activeSpectrifyConfig]);

  const parseSeed = (raw: string): number => {
    const trimmed = raw.trim();
    if (trimmed === '') return 2026;
    const n = Number(trimmed);
    return Number.isFinite(n) ? Math.trunc(n) : 2026;
  };

  const runSynthesis = async (e: React.FormEvent) => {
    e.preventDefault();
    const numericSeed = parseSeed(seedInput);
    setSeedInput(String(numericSeed));
    setBusy(true);
    setError(null);
    try {
      const useLabProfile = spectrifyEnabled && stressSelection === 'lab_profile' && activeSpectrifyConfig;
      const presetId: KhmerStressPresetId | undefined =
        spectrifyEnabled && stressSelection !== 'lab_profile' && stressSelection !== 'none'
          ? (stressSelection as KhmerStressPresetId)
          : undefined;

      const resp = await fetch('/api/synthesize', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({
          seed: numericSeed,
          templateId,
          languageMode,
          captureMode,
          forcedKhmerFontId: khmerFont || undefined,
          spectrifyEnabled: captureMode === 'photo' && spectrifyEnabled,
          spectrifyConfig: captureMode === 'photo' && useLabProfile ? activeSpectrifyConfig : undefined,
          khmerStressPreset: captureMode === 'photo' ? presetId : undefined,
        }),
      });
      if (!resp.ok) {
        const errBody = await resp.json().catch(() => ({ error: resp.statusText }));
        throw new Error(errBody.error || `HTTP ${resp.status}`);
      }
      const data = (await resp.json()) as LiveSynthesisResponse;
      setResult(data);
    } catch (err) {
      setError(err instanceof Error ? err.message : String(err));
    } finally {
      setBusy(false);
    }
  };

  const downloadAnnotationJson = () => {
    if (!result) return;
    const blob = new Blob([JSON.stringify(result.annotation, null, 2)], { type: 'application/json' });
    const url = URL.createObjectURL(blob);
    const a = document.createElement('a');
    a.href = url;
    a.download = `${result.annotation.id}.json`;
    a.click();
    setTimeout(() => URL.revokeObjectURL(url), 1000);
  };

  const downloadActivePng = () => {
    if (!result) return;
    const dataUrl =
      previewTab === 'clean'
        ? result.cleanDataUrl
        : previewTab === 'captured'
          ? result.capturedDataUrl
          : result.overlayDataUrl || result.capturedDataUrl;
    const a = document.createElement('a');
    a.href = dataUrl;
    a.download = `${result.annotation.id}_${previewTab}.png`;
    a.click();
  };

  return (
    <div className="mx-auto max-w-[1380px] px-6 py-6">
      <div className="mb-5 flex flex-wrap items-baseline justify-between gap-4 border-b border-slate-200 pb-4">
        <div>
          <h1 className="text-xl font-bold text-slate-900">Live Document Synthesis Workbench</h1>
          <p className="mt-1 text-sm text-slate-600">
            Runs Stage A (Chromium HarfBuzz shaping + DOM Range extraction) and Stage B (2D Scan or Three.js 3D capture) deterministically for any seed.
          </p>
        </div>
      </div>

      {!docSynthAvailable && (
        <div role="status" className="mb-5 rounded-lg border border-amber-200 bg-amber-50 px-4 py-3 text-xs text-amber-900">
          <strong>Doc-Synth server worker unavailable:</strong>{' '}
          {docSynthReason || 'Node, npm dependencies, or Chromium were not detected.'} All OCR Foundry views,
          client-side 3D Capture Lab, Spectrify Optics, and static catalog remain active.
        </div>
      )}

      <div className="grid grid-cols-1 gap-6 lg:grid-cols-[340px_minmax(0,1fr)]">
        {/* Synthesis Form */}
        <form
          onSubmit={runSynthesis}
          className="h-fit space-y-4 rounded-lg border border-slate-200 bg-white p-5"
        >
          <div>
            <label htmlFor="synth-template" className="block text-xs font-semibold text-slate-700">
              Document Template ({TEMPLATE_CATALOG.length} available)
            </label>
            <select
              id="synth-template"
              value={templateId}
              onChange={(e) => setTemplateId(e.target.value)}
              className="mt-1.5 w-full rounded-md border border-slate-300 bg-white px-2.5 py-2 text-xs text-slate-900 focus:border-blue-600 focus:outline-none"
            >
              {Array.from(new Set(TEMPLATE_CATALOG.map((t) => t.category))).map((cat) => (
                <optgroup key={cat} label={formatCategory(cat)}>
                  {TEMPLATE_CATALOG.filter((t) => t.category === cat).map((t) => (
                    <option key={t.id} value={t.id}>
                      {t.name} ({t.docType})
                    </option>
                  ))}
                </optgroup>
              ))}
            </select>
          </div>

          <div>
            <span className="block text-xs font-semibold text-slate-700">Language Mode</span>
            <div className="mt-1.5 grid grid-cols-3 gap-1 rounded-md bg-slate-100 p-1">
              {(['khmer', 'english', 'mixed'] as const).map((l) => (
                <button
                  key={l}
                  type="button"
                  onClick={() => setLanguageMode(l)}
                  className={`rounded py-1.5 text-xs font-medium capitalize transition-colors ${
                    languageMode === l ? 'bg-white text-slate-900 shadow-xs' : 'text-slate-600 hover:text-slate-900'
                  }`}
                >
                  {l}
                </button>
              ))}
            </div>
          </div>

          <div>
            <span className="block text-xs font-semibold text-slate-700">Stage B Capture Mode</span>
            <div className="mt-1.5 grid grid-cols-3 gap-1 rounded-md bg-slate-100 p-1">
              {(['photo', 'scan', 'clean'] as const).map((m) => (
                <button
                  key={m}
                  type="button"
                  onClick={() => setCaptureMode(m)}
                  className={`rounded py-1.5 text-xs font-medium capitalize transition-colors ${
                    captureMode === m ? 'bg-white text-slate-900 shadow-xs' : 'text-slate-600 hover:text-slate-900'
                  }`}
                >
                  {m === 'photo' ? '3D Photo' : m}
                </button>
              ))}
            </div>
          </div>

          <div>
            <label htmlFor="synth-khmer-font" className="block text-xs font-semibold text-slate-700">
              Khmer Body Font (OFL)
            </label>
            <select
              id="synth-khmer-font"
              value={khmerFont}
              onChange={(e) => setKhmerFont(e.target.value)}
              className="mt-1.5 w-full rounded-md border border-slate-300 bg-white px-2.5 py-2 text-xs text-slate-900 focus:border-blue-600 focus:outline-none"
            >
              <option value="">Randomized from seed (12 Khmer OFL fonts)</option>
              {KHMER_FONTS.map((f) => (
                <option key={f.id} value={f.id}>
                  {f.family} ({f.style})
                </option>
              ))}
            </select>
          </div>

          <div>
            <label htmlFor="synth-seed" className="block text-xs font-semibold text-slate-700">
              Deterministic Seed
            </label>
            <div className="mt-1.5 flex gap-2">
              <input
                id="synth-seed"
                type="text"
                inputMode="numeric"
                value={seedInput}
                onChange={(e) => setSeedInput(e.target.value.replace(/[^\d-]/g, ''))}
                onBlur={() => setSeedInput(String(parseSeed(seedInput)))}
                className="w-full rounded-md border border-slate-300 px-3 py-1.5 font-mono text-xs text-slate-900 focus:border-blue-600 focus:outline-none"
              />
              <button
                type="button"
                aria-label="Randomize seed"
                onClick={() => setSeedInput(String(Math.floor(Math.random() * 99999) + 1))}
                className="rounded-md border border-slate-300 bg-slate-50 px-2.5 text-slate-700 hover:bg-slate-100"
              >
                <Shuffle className="h-3.5 w-3.5" />
              </button>
            </div>
          </div>

          {captureMode === 'photo' && (
            <div className="space-y-2.5 rounded-md border border-slate-200 bg-slate-50/80 p-3">
              <label className="flex cursor-pointer items-center gap-2 text-xs font-semibold text-slate-800">
                <input
                  type="checkbox"
                  checked={spectrifyEnabled}
                  onChange={(e) => setSpectrifyEnabled(e.target.checked)}
                  className="h-3.5 w-3.5 rounded border-slate-300 text-blue-700"
                />
                <span>Spectrify Physical Optics (31-Band)</span>
              </label>

              {spectrifyEnabled && (
                <div>
                  <label htmlFor="synth-stress-preset" className="block text-[11px] font-medium text-slate-600">
                    Optical / Khmer Stress Profile
                  </label>
                  <select
                    id="synth-stress-preset"
                    value={stressSelection}
                    onChange={(e) => setStressSelection(e.target.value)}
                    className="mt-1 w-full rounded-md border border-slate-300 bg-white px-2 py-1.5 text-xs text-slate-900 focus:border-blue-600 focus:outline-none"
                  >
                    <option value="none">Seeded Material, Illuminant &amp; Camera</option>
                    {activeSpectrifyConfig && (
                      <option value="lab_profile">
                        Active Spectrify Lab ({activeSpectrifyConfig.illuminantId} / {activeSpectrifyConfig.paperId})
                      </option>
                    )}
                    {KHMER_STRESS_PRESETS.map((p) => (
                      <option key={p.id} value={p.id}>
                        Khmer Stress: {p.name}
                      </option>
                    ))}
                  </select>
                </div>
              )}
            </div>
          )}

          <button
            type="submit"
            disabled={busy}
            className="flex w-full items-center justify-center gap-2 rounded-md bg-blue-700 px-4 py-2.5 text-xs font-semibold text-white transition-colors hover:bg-blue-800 disabled:opacity-60"
          >
            {busy ? <Loader2 className="h-4 w-4 animate-spin" /> : <Play className="h-3.5 w-3.5" />}
            {busy ? 'Rendering in Chromium + Three.js...' : 'Generate Page'}
          </button>

          {error && (
            <div role="alert" className="rounded-md border border-rose-200 bg-rose-50 p-3 text-xs text-rose-800">
              {error}
            </div>
          )}
        </form>

        {/* Live Synthesis Output */}
        <div className="rounded-lg border border-slate-200 bg-white p-5">
          {!result ? (
            <div className="flex min-h-[460px] flex-col items-center justify-center text-center text-sm text-slate-500">
              <p className="font-medium text-slate-800">Ready to synthesize on demand</p>
              <p className="mt-1 max-w-md text-xs text-slate-500">
                Select a template, language mix, capture mode, and seed, then click Generate Page to run the full Chromium + Three.js pipeline live.
              </p>
            </div>
          ) : (
            <div>
              <div className="mb-4 flex flex-wrap items-center justify-between gap-3 border-b border-slate-200 pb-3">
                <div className="flex items-center gap-1 rounded-md bg-slate-100 p-0.5">
                  {(
                    [
                      ['overlay', 'Debug Overlay'],
                      ['captured', 'Stage B Captured'],
                      ['clean', 'Stage A Clean'],
                    ] as const
                  ).map(([t, lbl]) => (
                    <button
                      key={t}
                      type="button"
                      onClick={() => setPreviewTab(t)}
                      className={`whitespace-nowrap rounded px-3 py-1 text-xs font-medium ${
                        previewTab === t ? 'bg-white text-slate-900 shadow-xs' : 'text-slate-600'
                      }`}
                    >
                      {lbl}
                    </button>
                  ))}
                </div>

                <div className="flex flex-wrap items-center gap-2.5 text-xs text-slate-600 tabular-nums">
                  <span>{result.annotation.elements.length} elements</span>
                  <span aria-hidden="true">·</span>
                  <span>{result.annotation.lines.length} lines</span>
                  <span aria-hidden="true">·</span>
                  <span>{result.annotation.tables.length} tables</span>
                  <span aria-hidden="true">·</span>
                  <span className="font-mono text-emerald-700">
                    err ≤ {(result.annotation.quality.max_projection_error_px ?? 0).toFixed(2)} px
                  </span>
                  <button
                    type="button"
                    onClick={downloadActivePng}
                    className="inline-flex items-center gap-1 rounded border border-slate-300 bg-white px-2.5 py-1 text-xs font-medium text-slate-800 hover:bg-slate-50"
                  >
                    <Download className="h-3 w-3" />
                    PNG
                  </button>
                  <button
                    type="button"
                    onClick={downloadAnnotationJson}
                    className="inline-flex items-center gap-1 rounded border border-slate-300 bg-white px-2.5 py-1 text-xs font-medium text-slate-800 hover:bg-slate-50"
                  >
                    <Download className="h-3 w-3" />
                    JSON
                  </button>
                  <button
                    type="button"
                    onClick={() => onOpenIn3DLab(result.annotation, result.cleanDataUrl)}
                    className="rounded border border-slate-300 bg-white px-2.5 py-1 text-xs font-medium text-slate-800 hover:bg-slate-50"
                  >
                    Inspect in 3D Lab
                  </button>
                </div>
              </div>

              <div className="grid grid-cols-1 gap-5 xl:grid-cols-[minmax(0,1fr)_340px]">
                <div className="overflow-hidden border border-slate-200 bg-slate-50">
                  <img
                    src={
                      previewTab === 'clean'
                        ? result.cleanDataUrl
                        : previewTab === 'captured'
                          ? result.capturedDataUrl
                          : result.overlayDataUrl || result.capturedDataUrl
                    }
                    alt="Synthesized document output"
                    referrerPolicy="no-referrer"
                    className="mx-auto max-h-[760px] w-auto object-contain"
                  />
                </div>

                <div className="space-y-4 text-xs">
                  <div>
                    <div className="font-semibold text-slate-900">Applied Degradations</div>
                    <div className="mt-1.5 space-y-1">
                      {result.annotation.degradations.length === 0 ? (
                        <div className="text-slate-500">Clean digital render</div>
                      ) : (
                        result.annotation.degradations.map((d, idx) => (
                          <div key={idx} className="rounded border border-slate-200 px-2.5 py-1.5 font-mono text-[11px]">
                            <span className="font-semibold text-slate-900">{d.type}</span>{' '}
                            <span className="text-slate-500">
                              ({Object.entries(d.params).map(([k, v]) => `${k}=${v}`).join(', ')})
                            </span>
                          </div>
                        ))
                      )}
                    </div>
                  </div>

                  {result.annotation.tables.length > 0 && (
                    <div>
                      <div className="font-semibold text-slate-900">
                        Table #1 Reconstruction ({result.annotation.tables[0].n_rows}×{result.annotation.tables[0].n_cols})
                      </div>
                      <TableGridPreview
                        table={result.annotation.tables[0]}
                        className="mt-1.5 max-h-52 border border-slate-200 p-1.5"
                      />
                    </div>
                  )}

                  <div>
                    <div className="font-semibold text-slate-900">Full-Page Markdown Target</div>
                    <pre className="mt-1.5 max-h-64 overflow-auto rounded border border-slate-200 bg-slate-50 p-2.5 font-mono text-[10.5px] leading-relaxed text-slate-800 whitespace-pre-wrap">
                      {result.annotation.markdown}
                    </pre>
                  </div>
                </div>
              </div>
            </div>
          )}
        </div>
      </div>
    </div>
  );
};
