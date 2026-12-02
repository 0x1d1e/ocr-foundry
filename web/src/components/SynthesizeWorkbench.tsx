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
import { StudioSelect, StudioSelectGroup, StudioSelectOption } from './StudioSelect';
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
    <div className="studio-page">
      <header className="studio-page-header mb-5">
        <div>
          <h1 id="studio-view-title" tabIndex={-1} className="studio-title">Live Synthesis</h1>
          <p>Generate a document from a template and seed, then inspect its clean render, simulated scan, or 3D photo.</p>
        </div>
      </header>

      {!docSynthAvailable && (
        <div role="status" className="mb-5 border border-ink bg-paper-alt px-4 py-3 text-xs text-ink">
          <strong>Doc-Synth server worker unavailable:</strong>{' '}
          {docSynthReason || 'Node, npm dependencies, or Chromium were not detected.'} All OCR Foundry views,
          client-side 3D Capture Lab, Spectrify Optics, and static catalog remain active.
        </div>
      )}

      <div className="grid grid-cols-1 gap-6 lg:grid-cols-[340px_minmax(0,1fr)]">
        {/* Synthesis Form */}
        <form
          onSubmit={runSynthesis}
          className="studio-panel studio-form h-fit space-y-4"
        >
          <div>
            <label htmlFor="synth-template" className="block text-xs font-semibold text-ink">
              Document Template ({TEMPLATE_CATALOG.length} available)
            </label>
            <StudioSelect
              id="synth-template"
              aria-label={`Document Template (${TEMPLATE_CATALOG.length} available)`}
              value={templateId}
              onValueChange={setTemplateId}
              className="mt-1.5 w-full"
            >
              {Array.from(new Set(TEMPLATE_CATALOG.map((t) => t.category))).map((cat) => (
                <StudioSelectGroup key={cat} label={formatCategory(cat)}>
                  {TEMPLATE_CATALOG.filter((t) => t.category === cat).map((t) => (
                    <StudioSelectOption key={t.id} value={t.id}>
                      {t.name} ({t.docType})
                    </StudioSelectOption>
                  ))}
                </StudioSelectGroup>
              ))}
            </StudioSelect>
          </div>

          <div>
            <span className="block text-xs font-semibold text-ink">Language Mode</span>
            <div className="mt-1.5 grid grid-cols-3 gap-1 bg-paper-alt p-1">
              {(['khmer', 'english', 'mixed'] as const).map((l) => (
                <button
                  key={l}
                  type="button"
                  aria-pressed={languageMode === l}
                  onClick={() => setLanguageMode(l)}
                  className={` py-1.5 text-xs font-medium capitalize transition-colors ${
 languageMode === l ? 'bg-paper text-ink ' : 'text-graphite hover:text-ink'
 }`}
                >
                  {l}
                </button>
              ))}
            </div>
          </div>

          <div>
            <span className="block text-xs font-semibold text-ink">Stage B Capture Mode</span>
            <div className="mt-1.5 grid grid-cols-3 gap-1 bg-paper-alt p-1">
              {(['photo', 'scan', 'clean'] as const).map((m) => (
                <button
                  key={m}
                  type="button"
                  aria-pressed={captureMode === m}
                  onClick={() => setCaptureMode(m)}
                  className={` py-1.5 text-xs font-medium capitalize transition-colors ${
 captureMode === m ? 'bg-paper text-ink ' : 'text-graphite hover:text-ink'
 }`}
                >
                  {m === 'photo' ? '3D Photo' : m}
                </button>
              ))}
            </div>
          </div>

          <div>
            <label htmlFor="synth-khmer-font" className="block text-xs font-semibold text-ink">
              Khmer Body Font (OFL)
            </label>
            <StudioSelect
              id="synth-khmer-font"
              aria-label="Khmer Body Font (OFL)"
              value={khmerFont}
              onValueChange={setKhmerFont}
              className="mt-1.5 w-full"
            >
              <StudioSelectOption value="">Randomized from seed (12 Khmer OFL fonts)</StudioSelectOption>
              {KHMER_FONTS.map((f) => (
                <StudioSelectOption key={f.id} value={f.id}>
                  {f.family} ({f.style})
                </StudioSelectOption>
              ))}
            </StudioSelect>
          </div>

          <div>
            <label htmlFor="synth-seed" className="block text-xs font-semibold text-ink">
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
                className="w-full border border-rules px-3 py-1.5 font-mono text-xs text-ink "
              />
              <button
                type="button"
                aria-label="Randomize seed"
                onClick={() => setSeedInput(String(Math.floor(Math.random() * 99999) + 1))}
                className=" border border-rules bg-paper-alt px-2.5 text-ink hover:bg-paper-alt"
              >
                <Shuffle aria-hidden="true" className="h-3.5 w-3.5" />
              </button>
            </div>
          </div>

          {captureMode === 'photo' && (
            <div className="space-y-2.5 border border-rules bg-paper-alt p-3">
              <label className="flex cursor-pointer items-center gap-2 text-xs font-semibold text-ink">
                <input
                  type="checkbox"
                  checked={spectrifyEnabled}
                  onChange={(e) => setSpectrifyEnabled(e.target.checked)}
                  className="h-3.5 w-3.5 border-rules text-deep-cobalt"
                />
                <span>Spectrify Physical Optics (31-Band)</span>
              </label>

              {spectrifyEnabled && (
                <div>
                  <label htmlFor="synth-stress-preset" className="block text-[11px] font-medium text-graphite">
                    Optical / Khmer Stress Profile
                  </label>
                  <StudioSelect
                    id="synth-stress-preset"
                    aria-label="Optical / Khmer Stress Profile"
                    value={stressSelection === 'lab_profile' && !activeSpectrifyConfig ? 'none' : stressSelection}
                    onValueChange={setStressSelection}
                    className="mt-1 w-full"
                  >
                    <StudioSelectOption value="none">Seeded Material, Illuminant &amp; Camera</StudioSelectOption>
                    {activeSpectrifyConfig && (
                      <StudioSelectOption value="lab_profile">
                        Active Spectrify Lab ({activeSpectrifyConfig.illuminantId} / {activeSpectrifyConfig.paperId})
                      </StudioSelectOption>
                    )}
                    {KHMER_STRESS_PRESETS.map((p) => (
                      <StudioSelectOption key={p.id} value={p.id}>Khmer Stress: {p.name}</StudioSelectOption>
                    ))}
                  </StudioSelect>
                </div>
              )}
            </div>
          )}

          <button
            type="submit"
            disabled={busy}
            className="btn-primary w-full"
          >
            {busy ? <Loader2 aria-hidden="true" className="h-4 w-4 animate-spin" /> : <Play aria-hidden="true" className="h-3.5 w-3.5" />}
            {busy ? 'Rendering in Chromium + Three.js...' : 'Generate Page'}
          </button>

          {error && (
            <div role="alert" className=" border border-cobalt bg-paper-alt p-3 text-xs text-ink">
              {error}
            </div>
          )}
        </form>

        {/* Live Synthesis Output */}
        <div className=" border border-rules bg-paper p-5">
          {!result ? (
            <div className="flex min-h-[460px] flex-col items-center justify-center text-center text-sm text-graphite">
              <p className="font-medium text-ink">Ready to synthesize on demand</p>
              <p className="mt-1 max-w-md text-xs text-graphite">
                Select a template, language mix, capture mode, and seed, then click Generate Page to run the full Chromium + Three.js pipeline live.
              </p>
            </div>
          ) : (
            <div>
              <div className="mb-4 flex flex-wrap items-center justify-between gap-3 border-b border-rules pb-3">
                <div className="flex items-center gap-1 bg-paper-alt p-0.5">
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
                      className={`whitespace-nowrap px-3 py-1 text-xs font-medium ${
 previewTab === t ? 'bg-paper text-ink ' : 'text-graphite'
 }`}
                    >
                      {lbl}
                    </button>
                  ))}
                </div>

                <div className="flex flex-wrap items-center gap-2.5 text-xs text-graphite tabular-nums">
                  <span>{result.annotation.elements.length} elements</span>
                  <span aria-hidden="true">·</span>
                  <span>{result.annotation.lines.length} lines</span>
                  <span aria-hidden="true">·</span>
                  <span>{result.annotation.tables.length} tables</span>
                  <span aria-hidden="true">·</span>
                  <span className="font-mono text-ink">
                    err ≤ {(result.annotation.quality.max_projection_error_px ?? 0).toFixed(2)} px
                  </span>
                  <button
                    type="button"
                    onClick={downloadActivePng}
                    className="inline-flex items-center gap-1 border border-rules bg-paper px-2.5 py-1 text-xs font-medium text-ink hover:bg-paper-alt"
                  >
                    <Download aria-hidden="true" className="h-3 w-3" />
                    PNG
                  </button>
                  <button
                    type="button"
                    onClick={downloadAnnotationJson}
                    className="inline-flex items-center gap-1 border border-rules bg-paper px-2.5 py-1 text-xs font-medium text-ink hover:bg-paper-alt"
                  >
                    <Download aria-hidden="true" className="h-3 w-3" />
                    JSON
                  </button>
                  <button
                    type="button"
                    onClick={() => onOpenIn3DLab(result.annotation, result.cleanDataUrl)}
                    className=" border border-rules bg-paper px-2.5 py-1 text-xs font-medium text-ink hover:bg-paper-alt"
                  >
                    Inspect in 3D Lab
                  </button>
                </div>
              </div>

              <div className="grid grid-cols-1 gap-5 xl:grid-cols-[minmax(0,1fr)_340px]">
                <div className="overflow-hidden border border-rules bg-paper-alt">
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
                    <div className="font-semibold text-ink">Applied Degradations</div>
                    <div className="mt-1.5 space-y-1">
                      {result.annotation.degradations.length === 0 ? (
                        <div className="text-graphite">Clean digital render</div>
                      ) : (
                        result.annotation.degradations.map((d, idx) => (
                          <div key={idx} className=" border border-rules px-2.5 py-1.5 font-mono text-[11px]">
                            <span className="font-semibold text-ink">{d.type}</span>{' '}
                            <span className="text-graphite">
                              ({Object.entries(d.params).map(([k, v]) => `${k}=${v}`).join(', ')})
                            </span>
                          </div>
                        ))
                      )}
                    </div>
                  </div>

                  {result.annotation.tables.length > 0 && (
                    <div>
                      <div className="font-semibold text-ink">
                        Table #1 Reconstruction ({result.annotation.tables[0].n_rows}×{result.annotation.tables[0].n_cols})
                      </div>
                      <TableGridPreview
                        table={result.annotation.tables[0]}
                        className="mt-1.5 max-h-52 border border-rules p-1.5"
                      />
                    </div>
                  )}

                  <div>
                    <div className="font-semibold text-ink">Full-Page Markdown Target</div>
                    <pre className="mt-1.5 max-h-64 overflow-auto border border-rules bg-paper-alt p-2.5 font-mono text-[10.5px] leading-relaxed text-ink whitespace-pre-wrap">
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
