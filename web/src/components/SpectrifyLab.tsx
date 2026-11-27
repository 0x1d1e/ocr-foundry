import React, { useEffect, useMemo, useRef, useState } from 'react';
import { ArrowUpRight, RotateCcw } from 'lucide-react';
import {
  CAMERA_SENSOR_CATALOG,
  CameraSensorId,
  computeSpectralTelemetry,
  DEFAULT_SPECTRIFY_CONFIG,
  getCameraSensor,
  getIlluminant,
  getInkMaterial,
  getPaperMaterial,
  ILLUMINANT_CATALOG,
  IlluminantId,
  INK_MATERIAL_CATALOG,
  InkMaterialId,
  KHMER_STRESS_PRESETS,
  PAPER_MATERIAL_CATALOG,
  PaperMaterialId,
  SpectrifyConfig,
  wavelengthNmToRgb,
} from '../synth/spectrify';
import {
  buildKhmerStressSheetCanvas,
  KhmerProbeLine,
  renderSpectrifyDocumentCanvas,
} from '../synth/spectrifyCanvas';
import { TEMPLATE_CATALOG } from '../synth/templates';
import { DatasetMetadata, PageAnnotation } from '../synth/types';
import { SpectrifyChart } from './SpectrifyChart';

const TEMPLATE_NAME_BY_ID: Record<string, string> = Object.fromEntries(
  TEMPLATE_CATALOG.map((t) => [t.id, t.name])
);

type LabViewMode = 'compare' | 'hyperspectral' | 'multicam' | 'crops';

interface SpectrifyLabProps {
  config: SpectrifyConfig;
  onChangeConfig: (next: SpectrifyConfig) => void;
  metadata: DatasetMetadata | null;
  activeAnnotation: PageAnnotation | null;
  onSelectPage: (id: string) => void;
  onApplyTo3DLab: (cfg: SpectrifyConfig) => void;
  onApplyToSynthesize: (cfg: SpectrifyConfig) => void;
}

const MULTICAM_SENSORS: readonly CameraSensorId[] = [
  'iphone_cmos',
  'sony_imx_mobile',
  'budget_android',
  'flatbed_cis_led',
];

const WAVELENGTH_LANDMARKS: ReadonlyArray<{ nm: number; label: string }> = [
  { nm: 440, label: '440nm OBA' },
  { nm: 480, label: '480nm Cyan' },
  { nm: 550, label: '550nm Green' },
  { nm: 610, label: '610nm Red' },
  { nm: 680, label: '680nm Far-Red' },
];

export const SpectrifyLab: React.FC<SpectrifyLabProps> = ({
  config,
  onChangeConfig,
  metadata,
  activeAnnotation,
  onSelectPage,
  onApplyTo3DLab,
  onApplyToSynthesize,
}) => {
  const [viewMode, setViewMode] = useState<LabViewMode>('compare');
  const [sourceMode, setSourceMode] = useState<'stress_chart' | 'dataset_page'>('stress_chart');
  const [wavelengthNm, setWavelengthNm] = useState<number>(440);
  const [bandFalseColor, setBandFalseColor] = useState<boolean>(true);
  const [sourceTick, setSourceTick] = useState<number>(0);
  const [probeLines, setProbeLines] = useState<KhmerProbeLine[]>([]);
  const [sourceLoading, setSourceLoading] = useState<boolean>(false);
  const [sourceError, setSourceError] = useState<string | null>(null);

  const sourceCanvasRef = useRef<HTMLCanvasElement | null>(null);

  const convCanvasRef = useRef<HTMLCanvasElement | null>(null);
  const specCanvasRef = useRef<HTMLCanvasElement | null>(null);
  const bandCanvasRef = useRef<HTMLCanvasElement | null>(null);
  const multiCamRefs = useRef<Record<string, HTMLCanvasElement | null>>({});
  const cropRefs = useRef<Record<string, HTMLCanvasElement | null>>({});

  const illuminant = useMemo(() => getIlluminant(config.illuminantId), [config.illuminantId]);
  const paper = useMemo(() => getPaperMaterial(config.paperId), [config.paperId]);
  const ink = useMemo(() => getInkMaterial(config.inkId), [config.inkId]);
  const camera = useMemo(() => getCameraSensor(config.cameraId), [config.cameraId]);
  const telemetry = useMemo(() => computeSpectralTelemetry(config), [config]);

  const activePreset = useMemo(
    () => KHMER_STRESS_PRESETS.find((p) => p.id === config.stressPreset) ?? null,
    [config.stressPreset]
  );

  // Build or load clean Stage A source image into offscreen sourceCanvasRef
  useEffect(() => {
    let cancelled = false;

    const buildChart = () => {
      const built = buildKhmerStressSheetCanvas(760, 980);
      sourceCanvasRef.current = built.canvas;
      setProbeLines(built.lines);
      setSourceLoading(false);
      setSourceError(null);
      setSourceTick((t) => t + 1);
    };

    if (sourceMode === 'stress_chart' || !activeAnnotation) {
      setSourceLoading(true);
      setSourceError(null);
      // Wait for bundled Khmer OFL fonts before drawing stress chart so coeng subscripts shape cleanly
      if (typeof document !== 'undefined' && document.fonts?.ready) {
        document.fonts.ready.then(() => {
          if (!cancelled) buildChart();
        });
      } else {
        buildChart();
      }
      return () => {
        cancelled = true;
      };
    }

    setSourceLoading(true);
    setSourceError(null);
    const img = new Image();
    img.crossOrigin = 'anonymous';
    img.referrerPolicy = 'no-referrer';
    img.onload = () => {
      if (cancelled) return;
      const c = document.createElement('canvas');
      c.width = 760;
      c.height = Math.max(540, Math.round((img.height / Math.max(1, img.width)) * 760));
      const ctx = c.getContext('2d', { willReadFrequently: true })!;
      ctx.fillStyle = '#ffffff';
      ctx.fillRect(0, 0, c.width, c.height);
      ctx.drawImage(img, 0, 0, c.width, c.height);
      sourceCanvasRef.current = c;

      // Extract up to 6 Khmer/mixed text lines from the real document annotation for tight-crop testing
      const kmLines = activeAnnotation.lines
        .filter((l) => l.text.trim().length >= 4 && (l.language === 'km' || l.language === 'mixed'))
        .slice(0, 6);
      const fallbackLines = kmLines.length > 0 ? kmLines : activeAnnotation.lines.slice(0, 6);

      const nextLines: KhmerProbeLine[] = fallbackLines.map((ln, idx) => {
        const uv = ln.uv_polygon;
        if (uv && uv.length >= 4) {
          const xs = uv.map((p) => p[0] * c.width);
          const ys = uv.map((p) => p[1] * c.height);
          const x0 = Math.min(...xs);
          const y0 = Math.min(...ys);
          const wBox = Math.max(24, Math.max(...xs) - x0);
          const hBox = Math.max(14, Math.max(...ys) - y0);
          return {
            id: ln.id,
            label: `Line #${idx + 1} (${ln.language.toUpperCase()})`,
            category: activeAnnotation.document_type,
            text: ln.text,
            bbox: [x0, y0, wBox, hBox],
          };
        }
        const scaleX = c.width / Math.max(1, activeAnnotation.clean_width);
        const scaleY = c.height / Math.max(1, activeAnnotation.clean_height);
        return {
          id: ln.id,
          label: `Line #${idx + 1} (${ln.language.toUpperCase()})`,
          category: activeAnnotation.document_type,
          text: ln.text,
          bbox: [
            ln.bbox[0] * scaleX,
            ln.bbox[1] * scaleY,
            Math.max(24, ln.bbox[2] * scaleX),
            Math.max(14, ln.bbox[3] * scaleY),
          ],
        };
      });

      setProbeLines(nextLines);
      setSourceLoading(false);
      setSourceTick((t) => t + 1);
    };
    img.onerror = () => {
      if (cancelled) return;
      setSourceLoading(false);
      setSourceError(`Could not load clean document image for ${activeAnnotation.id}.`);
    };
    img.src = `/sample_output/${activeAnnotation.clean_image}`;

    return () => {
      cancelled = true;
    };
  }, [sourceMode, activeAnnotation?.id, activeAnnotation?.clean_image]);

  // Re-render active visual viewport canvas(es) coalesced on requestAnimationFrame
  useEffect(() => {
    const src = sourceCanvasRef.current;
    if (!src) return;

    const rafId = requestAnimationFrame(() => {
      const aspect = src.height / Math.max(1, src.width);

      if (viewMode === 'compare') {
        const targetW = 460;
        const targetH = Math.round(targetW * aspect);
        if (convCanvasRef.current) {
          convCanvasRef.current.width = targetW;
          convCanvasRef.current.height = targetH;
          renderSpectrifyDocumentCanvas(src, convCanvasRef.current, config, {
            mode: 'conventional_rgb',
            seed: 101,
          });
        }
        if (specCanvasRef.current) {
          specCanvasRef.current.width = targetW;
          specCanvasRef.current.height = targetH;
          renderSpectrifyDocumentCanvas(src, specCanvasRef.current, config, {
            mode: 'spectrify_rgb',
            seed: 101,
          });
        }
      } else if (viewMode === 'hyperspectral') {
        const targetW = 540;
        const targetH = Math.round(targetW * aspect);
        if (bandCanvasRef.current) {
          bandCanvasRef.current.width = targetW;
          bandCanvasRef.current.height = targetH;
          renderSpectrifyDocumentCanvas(src, bandCanvasRef.current, config, {
            mode: 'hyperspectral_band',
            wavelengthNm,
            bandFalseColor,
            seed: 101,
          });
        }
      } else if (viewMode === 'multicam') {
        const targetW = 340;
        const targetH = Math.round(targetW * aspect);
        for (const camId of MULTICAM_SENSORS) {
          const c = multiCamRefs.current[camId];
          if (!c) continue;
          c.width = targetW;
          c.height = targetH;
          renderSpectrifyDocumentCanvas(
            src,
            c,
            { ...config, cameraId: camId, wbAdaptation: getCameraSensor(camId).awbStrength },
            { mode: 'spectrify_rgb', seed: 202 }
          );
        }
      } else if (viewMode === 'crops') {
        // First render full Spectrify document into an offscreen buffer at source resolution,
        // then extract tight OCR line crops at the user's tightCropPadPx!
        const rendered = document.createElement('canvas');
        rendered.width = src.width;
        rendered.height = src.height;
        renderSpectrifyDocumentCanvas(src, rendered, config, {
          mode: 'spectrify_rgb',
          seed: 303,
        });

        const pad = config.tightCropPadPx;
        for (const ln of probeLines) {
          const dst = cropRefs.current[ln.id];
          if (!dst) continue;
          const [bx, by, bw, bh] = ln.bbox;
          const sx = Math.max(0, Math.floor(bx - pad));
          const sy = Math.max(0, Math.floor(by - pad));
          const sw = Math.max(24, Math.min(rendered.width - sx, Math.ceil(bw + pad * 2)));
          const sh = Math.max(16, Math.min(rendered.height - sy, Math.ceil(bh + pad * 2)));

          // Render zoomed 1.8x crisp inspection strip
          const outW = 520;
          const outH = Math.max(46, Math.min(110, Math.round((sh / sw) * outW)));
          dst.width = outW;
          dst.height = outH;
          const dCtx = dst.getContext('2d', { willReadFrequently: true })!;
          dCtx.fillStyle = '#f8fafc';
          dCtx.fillRect(0, 0, outW, outH);
          dCtx.imageSmoothingEnabled = config.lowResStrength < 0.65;
          dCtx.drawImage(rendered, sx, sy, sw, sh, 0, 0, outW, outH);

          // Draw subtle inner boundary guides showing exact tight-crop edge risk
          if (pad <= 2) {
            dCtx.strokeStyle = 'rgba(225, 29, 72, 0.72)';
            dCtx.lineWidth = 2;
            dCtx.setLineDash([5, 3]);
            dCtx.strokeRect(1, 1, outW - 2, outH - 2);
          }
        }
      }
    });

    return () => cancelAnimationFrame(rafId);
  }, [config, viewMode, wavelengthNm, bandFalseColor, sourceTick, probeLines]);

  const update = <K extends keyof SpectrifyConfig>(key: K, value: SpectrifyConfig[K]) => {
    onChangeConfig({ ...config, [key]: value });
  };

  const [bandR, bandG, bandB] = wavelengthNmToRgb(wavelengthNm);

  return (
    <div className="grid min-h-screen grid-cols-1 lg:h-screen lg:grid-cols-[348px_minmax(0,1fr)] lg:overflow-hidden">
      {/* Left Calibration & Khmer Stress Rail */}
      <aside className="flex min-h-0 flex-col border-r border-slate-200 bg-white lg:overflow-hidden">
        <div className="border-b border-slate-200 px-5 py-4">
          <div className="flex items-baseline justify-between gap-2">
            <h1 className="font-display text-base font-bold tracking-tight text-slate-900">
              Spectrify Optical Lab
            </h1>
            <button
              type="button"
              onClick={() => onChangeConfig(DEFAULT_SPECTRIFY_CONFIG)}
              className="inline-flex items-center gap-1 rounded border border-slate-200 px-2 py-1 text-[11px] font-medium text-slate-600 hover:bg-slate-50 hover:text-slate-900"
            >
              <RotateCcw className="h-3 w-3" />
              Reset
            </button>
          </div>
          <p className="mt-1 text-xs leading-relaxed text-slate-600">
            Wavelength-aware 31-band (400–700 nm) light transport, material reflectance, and camera CFA projection for Khmer OCR.
          </p>
        </div>

        <div className="flex-1 space-y-5 overflow-y-auto px-5 py-4 text-xs">
          {/* Document Source Selector */}
          <div>
            <div className="mb-1.5 flex items-center justify-between">
              <span className="font-semibold text-slate-800">Optical Target Document</span>
            </div>
            <div className="grid grid-cols-2 gap-1 rounded-md bg-slate-100 p-0.5">
              <button
                type="button"
                onClick={() => setSourceMode('stress_chart')}
                className={`rounded py-1.5 text-[11px] font-medium transition-colors ${
                  sourceMode === 'stress_chart'
                    ? 'bg-white text-slate-900 shadow-xs'
                    : 'text-slate-600 hover:text-slate-900'
                }`}
              >
                Khmer Stress Chart
              </button>
              <button
                type="button"
                onClick={() => setSourceMode('dataset_page')}
                className={`rounded py-1.5 text-[11px] font-medium transition-colors ${
                  sourceMode === 'dataset_page'
                    ? 'bg-white text-slate-900 shadow-xs'
                    : 'text-slate-600 hover:text-slate-900'
                }`}
              >
                Dataset Sample
              </button>
            </div>
            {sourceMode === 'dataset_page' && metadata && metadata.pages.length > 0 && (
              <select
                aria-label="Select dataset sample page for Spectrify"
                value={activeAnnotation?.id ?? metadata.pages[0].id}
                onChange={(e) => onSelectPage(e.target.value)}
                className="mt-2 w-full rounded-md border border-slate-300 bg-white px-2.5 py-1.5 text-xs text-slate-900 focus:border-blue-600 focus:outline-none"
              >
                {metadata.pages.map((p) => (
                  <option key={p.id} value={p.id}>
                    {p.id} — {TEMPLATE_NAME_BY_ID[p.template_id] ?? p.template_id}
                  </option>
                ))}
              </select>
            )}
          </div>

          {/* 6 Targeted Khmer OCR Stress Presets */}
          <div className="border-t border-slate-100 pt-4">
            <div className="flex items-baseline justify-between">
              <span className="font-semibold text-slate-800">Khmer OCR Stress Presets</span>
              <span className="font-mono text-[11px] text-slate-500">6 conditions</span>
            </div>
            <div className="mt-2 grid grid-cols-2 gap-1.5">
              {KHMER_STRESS_PRESETS.map((preset) => {
                const active = config.stressPreset === preset.id;
                return (
                  <button
                    key={preset.id}
                    type="button"
                    onClick={() => onChangeConfig({ ...preset.config })}
                    className={`rounded-md border px-2.5 py-2 text-left text-[11.5px] font-medium transition-colors ${
                      active
                        ? 'border-blue-600 bg-blue-50 text-blue-900'
                        : 'border-slate-200 bg-white text-slate-700 hover:border-slate-300 hover:bg-slate-50'
                    }`}
                  >
                    {preset.shortLabel}
                  </button>
                );
              })}
            </div>
            {activePreset && (
              <div className="mt-2.5 rounded-md border border-slate-200 bg-slate-50 p-2.5 text-[11px] leading-relaxed text-slate-700">
                <div className="font-semibold text-slate-900">{activePreset.name}</div>
                <p className="mt-0.5 text-slate-600">{activePreset.targetChallenge}</p>
                <div className="mt-1.5 font-medium text-slate-900">{activePreset.khmerFocus}</div>
              </div>
            )}
          </div>

          {/* Physical Scene Components: Illuminant, Paper, Ink, Camera */}
          <div className="space-y-3 border-t border-slate-100 pt-4">
            <div className="font-semibold text-slate-800">Physical Light Transport</div>

            <label className="block">
              <div className="flex items-baseline justify-between">
                <span className="text-[11px] font-medium text-slate-700">Illuminant Spectrum I(λ)</span>
                <span className="font-mono text-[10.5px] text-slate-500 tabular-nums">
                  {illuminant.cctK}K · CRI {illuminant.cri}
                </span>
              </div>
              <select
                aria-label="Illuminant spectrum"
                value={config.illuminantId}
                onChange={(e) => update('illuminantId', e.target.value as IlluminantId)}
                className="mt-1 w-full rounded-md border border-slate-300 bg-white px-2.5 py-1.5 text-xs text-slate-900 focus:border-blue-600 focus:outline-none"
              >
                {ILLUMINANT_CATALOG.map((il) => (
                  <option key={il.id} value={il.id}>
                    {il.name.includes('K)') ? il.name : `${il.name} (${il.cctK}K)`}
                  </option>
                ))}
              </select>
            </label>

            <label className="block">
              <div className="flex items-baseline justify-between">
                <span className="text-[11px] font-medium text-slate-700">Paper Substrate R(λ)</span>
                <span className="font-mono text-[10.5px] text-slate-500 tabular-nums">
                  rough {paper.roughness.toFixed(2)} · IOR {paper.ior.toFixed(2)}
                </span>
              </div>
              <select
                aria-label="Paper material reflectance"
                value={config.paperId}
                onChange={(e) => update('paperId', e.target.value as PaperMaterialId)}
                className="mt-1 w-full rounded-md border border-slate-300 bg-white px-2.5 py-1.5 text-xs text-slate-900 focus:border-blue-600 focus:outline-none"
              >
                {PAPER_MATERIAL_CATALOG.map((pm) => (
                  <option key={pm.id} value={pm.id}>
                    {pm.name}
                  </option>
                ))}
              </select>
            </label>

            <label className="block">
              <div className="flex items-baseline justify-between">
                <span className="text-[11px] font-medium text-slate-700">Ink Absorption R_ink(λ)</span>
                <span className="font-mono text-[10.5px] text-slate-500 tabular-nums">
                  OD {ink.opticalDensity.toFixed(2)}
                </span>
              </div>
              <select
                aria-label="Ink absorption spectrum"
                value={config.inkId}
                onChange={(e) => update('inkId', e.target.value as InkMaterialId)}
                className="mt-1 w-full rounded-md border border-slate-300 bg-white px-2.5 py-1.5 text-xs text-slate-900 focus:border-blue-600 focus:outline-none"
              >
                {INK_MATERIAL_CATALOG.map((im) => (
                  <option key={im.id} value={im.id}>
                    {im.name}
                  </option>
                ))}
              </select>
            </label>

            <label className="block">
              <div className="flex items-baseline justify-between">
                <span className="text-[11px] font-medium text-slate-700">Camera Sensor CFA S(λ)</span>
                <span className="font-mono text-[10.5px] text-slate-500 tabular-nums">
                  CA {camera.chromaticAberrationPx.toFixed(2)}px
                </span>
              </div>
              <select
                aria-label="Camera sensor response"
                value={config.cameraId}
                onChange={(e) => {
                  const nextCam = e.target.value as CameraSensorId;
                  onChangeConfig({
                    ...config,
                    cameraId: nextCam,
                    wbAdaptation: getCameraSensor(nextCam).awbStrength,
                  });
                }}
                className="mt-1 w-full rounded-md border border-slate-300 bg-white px-2.5 py-1.5 text-xs text-slate-900 focus:border-blue-600 focus:outline-none"
              >
                {CAMERA_SENSOR_CATALOG.map((cm) => (
                  <option key={cm.id} value={cm.id}>
                    {cm.name}
                  </option>
                ))}
              </select>
            </label>
          </div>

          {/* Fine Optical & Surface Sliders */}
          <div className="space-y-2.5 border-t border-slate-100 pt-4">
            <div className="font-semibold text-slate-800">Optical &amp; Surface Controls</div>

            <label className="block">
              <div className="flex justify-between text-[11px]">
                <span className="text-slate-600">Specular Glare (Fresnel)</span>
                <span className="font-mono tabular-nums text-slate-900">{Math.round(config.specularGlare * 100)}%</span>
              </div>
              <input
                type="range"
                min={0}
                max={1}
                step={0.02}
                value={config.specularGlare}
                onChange={(e) => update('specularGlare', Number(e.target.value))}
                className="mt-1 w-full accent-blue-700"
              />
            </label>

            <label className="block">
              <div className="flex justify-between text-[11px]">
                <span className="text-slate-600">Surface Unevenness / Fold Shade</span>
                <span className="font-mono tabular-nums text-slate-900">{Math.round(config.surfaceUnevenness * 100)}%</span>
              </div>
              <input
                type="range"
                min={0}
                max={1}
                step={0.02}
                value={config.surfaceUnevenness}
                onChange={(e) => update('surfaceUnevenness', Number(e.target.value))}
                className="mt-1 w-full accent-blue-700"
              />
            </label>

            <label className="block">
              <div className="flex justify-between text-[11px]">
                <span className="text-slate-600">Low-Res Optical MTF Blur</span>
                <span className="font-mono tabular-nums text-slate-900">{telemetry.effectiveDpi} DPI</span>
              </div>
              <input
                type="range"
                min={0}
                max={0.95}
                step={0.02}
                value={config.lowResStrength}
                onChange={(e) => update('lowResStrength', Number(e.target.value))}
                className="mt-1 w-full accent-blue-700"
              />
            </label>

            <label className="block">
              <div className="flex justify-between text-[11px]">
                <span className="text-slate-600">Lateral Chromatic Dispersion</span>
                <span className="font-mono tabular-nums text-slate-900">{telemetry.chromaticFringePx.toFixed(2)} px</span>
              </div>
              <input
                type="range"
                min={0}
                max={2.5}
                step={0.05}
                value={config.chromaticDispersion}
                onChange={(e) => update('chromaticDispersion', Number(e.target.value))}
                className="mt-1 w-full accent-blue-700"
              />
            </label>

            <label className="block">
              <div className="flex justify-between text-[11px]">
                <span className="text-slate-600">Shot + Read Sensor Noise</span>
                <span className="font-mono tabular-nums text-slate-900">{config.sensorNoiseScale.toFixed(2)}×</span>
              </div>
              <input
                type="range"
                min={0}
                max={2.5}
                step={0.05}
                value={config.sensorNoiseScale}
                onChange={(e) => update('sensorNoiseScale', Number(e.target.value))}
                className="mt-1 w-full accent-blue-700"
              />
            </label>

            <label className="block">
              <div className="flex justify-between text-[11px]">
                <span className="text-slate-600">Auto White Balance (von Kries)</span>
                <span className="font-mono tabular-nums text-slate-900">{Math.round(config.wbAdaptation * 100)}%</span>
              </div>
              <input
                type="range"
                min={0}
                max={1}
                step={0.02}
                value={config.wbAdaptation}
                onChange={(e) => update('wbAdaptation', Number(e.target.value))}
                className="mt-1 w-full accent-blue-700"
              />
            </label>

            <label className="block">
              <div className="flex justify-between text-[11px]">
                <span className="text-slate-600">Tight Text Crop Padding</span>
                <span className="font-mono tabular-nums text-slate-900">{config.tightCropPadPx} px</span>
              </div>
              <input
                type="range"
                min={0}
                max={12}
                step={1}
                value={config.tightCropPadPx}
                onChange={(e) => update('tightCropPadPx', Number(e.target.value))}
                className="mt-1 w-full accent-blue-700"
              />
            </label>
          </div>
        </div>

        {/* Bottom Action Footer */}
        <div className="space-y-2 border-t border-slate-200 bg-slate-50 px-5 py-3.5">
          <button
            type="button"
            onClick={() => onApplyTo3DLab(config)}
            className="flex w-full items-center justify-center gap-1.5 rounded-md bg-blue-700 px-3.5 py-2 text-xs font-semibold text-white transition-colors hover:bg-blue-800"
          >
            Open Profile in 3D Capture Lab
            <ArrowUpRight className="h-3.5 w-3.5" />
          </button>
          <button
            type="button"
            onClick={() => onApplyToSynthesize(config)}
            className="flex w-full items-center justify-center gap-1.5 rounded-md border border-slate-300 bg-white px-3.5 py-1.5 text-xs font-medium text-slate-800 transition-colors hover:bg-slate-50"
          >
            Synthesize Document with Profile
          </button>
        </div>
      </aside>

      {/* Main Optical Stage + Spectral Curve & Quantitative Telemetry */}
      <main className="flex min-h-0 min-w-0 flex-col bg-[#f7f8fa] lg:overflow-hidden">
        {/* Top Calibration Toolbar */}
        <div className="flex flex-wrap items-center justify-between gap-3 border-b border-slate-200 bg-white px-6 py-3">
          <div className="flex items-center gap-1 rounded-md bg-slate-100 p-0.5">
            {(
              [
                ['compare', 'RGB vs Spectrify'],
                ['hyperspectral', '31-Band Hyperspectral'],
                ['multicam', 'Multi-Camera Grid'],
                ['crops', 'Khmer Stress Crops'],
              ] as const
            ).map(([m, label]) => (
              <button
                key={m}
                type="button"
                onClick={() => setViewMode(m)}
                className={`whitespace-nowrap rounded px-3 py-1.5 text-xs font-medium transition-colors ${
                  viewMode === m ? 'bg-white text-slate-900 shadow-xs' : 'text-slate-600 hover:text-slate-900'
                }`}
              >
                {label}
              </button>
            ))}
          </div>

          <div className="flex flex-wrap items-center gap-3 text-xs text-slate-600 tabular-nums">
            <span>{illuminant.name}</span>
            <span aria-hidden="true">·</span>
            <span>{camera.name}</span>
            <span aria-hidden="true">·</span>
            <span
              className={`font-mono font-semibold ${
                telemetry.difficultyTier === 'Severe'
                  ? 'text-rose-700'
                  : telemetry.difficultyTier === 'Challenging'
                    ? 'text-amber-700'
                    : 'text-emerald-700'
              }`}
            >
              OCR Difficulty: {telemetry.difficultyTier}
            </span>
          </div>
        </div>

        {/* Quantitative Optical Telemetry Strip */}
        <div className="grid grid-cols-2 gap-px border-b border-slate-200 bg-slate-200 sm:grid-cols-3 xl:grid-cols-6">
          <div className="bg-white px-4 py-2.5">
            <div className="text-[11px] text-slate-500">Ink–Paper Contrast</div>
            <div className="mt-0.5 font-mono text-base font-bold text-slate-900 tabular-nums">
              {(telemetry.inkPaperContrast * 100).toFixed(1)}
              <span className="ml-1 text-[11px] font-normal text-slate-400">%</span>
            </div>
          </div>
          <div className="bg-white px-4 py-2.5">
            <div className="text-[11px] text-slate-500">Diacritic Visibility</div>
            <div
              className={`mt-0.5 font-mono text-base font-bold tabular-nums ${
                telemetry.diacriticVisibilityPct < 60
                  ? 'text-rose-700'
                  : telemetry.diacriticVisibilityPct < 78
                    ? 'text-amber-700'
                    : 'text-emerald-700'
              }`}
            >
              {telemetry.diacriticVisibilityPct}
              <span className="ml-1 text-[11px] font-normal text-slate-400">%</span>
            </div>
          </div>
          <div className="bg-white px-4 py-2.5">
            <div className="text-[11px] text-slate-500">Subscript MTF</div>
            <div className="mt-0.5 font-mono text-base font-bold text-slate-900 tabular-nums">
              {telemetry.subscriptMtfPct}
              <span className="ml-1 text-[11px] font-normal text-slate-400">%</span>
            </div>
          </div>
          <div className="bg-white px-4 py-2.5">
            <div className="text-[11px] text-slate-500">Chromatic Fringe</div>
            <div className="mt-0.5 font-mono text-base font-bold text-slate-900 tabular-nums">
              {telemetry.chromaticFringePx.toFixed(2)}
              <span className="ml-1 text-[11px] font-normal text-slate-400">px</span>
            </div>
          </div>
          <div className="bg-white px-4 py-2.5">
            <div className="text-[11px] text-slate-500">Sensor SNR</div>
            <div className="mt-0.5 font-mono text-base font-bold text-slate-900 tabular-nums">
              {telemetry.sensorSnrDb.toFixed(1)}
              <span className="ml-1 text-[11px] font-normal text-slate-400">dB</span>
            </div>
          </div>
          <div className="bg-white px-4 py-2.5">
            <div className="text-[11px] text-slate-500">Fresnel Glare Risk</div>
            <div className="mt-0.5 font-mono text-base font-bold text-slate-900 tabular-nums">
              {telemetry.specularGlareRiskPct}
              <span className="ml-1 text-[11px] font-normal text-slate-400">%</span>
            </div>
          </div>
        </div>

        {/* Main Scrollable Stage Content */}
        <div className="flex-1 space-y-5 overflow-y-auto p-6">
          {sourceError && (
            <div role="alert" className="rounded-md border border-rose-200 bg-rose-50 px-4 py-3 text-xs text-rose-800">
              {sourceError}
            </div>
          )}
          {sourceLoading && !sourceError && (
            <div className="rounded-md border border-slate-200 bg-white px-4 py-2 text-xs text-slate-500">
              Loading optical target document...
            </div>
          )}
          {/* View Mode 1: Side-by-Side Conventional RGB vs Spectrify Physically-Grounded RGB */}
          {viewMode === 'compare' && (
            <div className="grid grid-cols-1 gap-5 xl:grid-cols-2">
              <section className="rounded-lg border border-slate-200 bg-white p-4">
                <div className="mb-3 flex flex-wrap items-baseline justify-between gap-2 border-b border-slate-100 pb-2">
                  <div>
                    <h2 className="text-sm font-semibold text-slate-900">Conventional 3-Channel RGB</h2>
                    <p className="text-[11px] text-slate-500">
                      Approximate lighting &amp; flat material albedo (synthetic-to-real domain gap)
                    </p>
                  </div>
                  <span className="font-mono text-[11px] text-slate-500 tabular-nums">
                    paper rgb({telemetry.conventionalPaperSrgb.join(',')})
                  </span>
                </div>
                <div className="flex justify-center overflow-hidden border border-slate-200 bg-slate-50 p-2">
                  <canvas
                    ref={convCanvasRef}
                    data-testid="spectrify-conventional-canvas"
                    className="max-h-[540px] w-auto max-w-full object-contain"
                  />
                </div>
              </section>

              <section className="rounded-lg border border-slate-200 bg-white p-4">
                <div className="mb-3 flex flex-wrap items-baseline justify-between gap-2 border-b border-slate-100 pb-2">
                  <div>
                    <h2 className="text-sm font-semibold text-slate-900">
                      Spectrify Physically-Grounded RGB Projection
                    </h2>
                    <p className="text-[11px] text-slate-500">
                      Pre-integrated 31-band I(λ)·R(λ)·S(λ) + Fresnel glare + lateral CA + shot/read noise
                    </p>
                  </div>
                  <span className="font-mono text-[11px] text-blue-800 tabular-nums">
                    paper rgb({telemetry.paperSrgb.join(',')})
                  </span>
                </div>
                <div className="flex justify-center overflow-hidden border border-slate-200 bg-slate-50 p-2">
                  <canvas
                    ref={specCanvasRef}
                    data-testid="spectrify-physical-canvas"
                    className="max-h-[540px] w-auto max-w-full object-contain"
                  />
                </div>
              </section>
            </div>
          )}

          {/* View Mode 2: 31-Band Hyperspectral Wavelength Slice Explorer */}
          {viewMode === 'hyperspectral' && (
            <section className="rounded-lg border border-slate-200 bg-white p-5">
              <div className="flex flex-wrap items-center justify-between gap-4 border-b border-slate-200 pb-3.5">
                <div>
                  <h2 className="text-sm font-semibold text-slate-900">
                    Hyperspectral Narrow-Band Slice — λ = {wavelengthNm} nm
                  </h2>
                  <p className="mt-0.5 text-xs text-slate-600">
                    Inspect single-wavelength reflected radiance L(x, y, λ) = I(λ) · R(x, y, λ). Notice how optical brighteners peak at 440 nm, aged lignin absorbs blue light, and red stamps fade at 650+ nm.
                  </p>
                </div>

                <label className="inline-flex cursor-pointer items-center gap-2 text-xs text-slate-700">
                  <input
                    type="checkbox"
                    checked={bandFalseColor}
                    onChange={(e) => setBandFalseColor(e.target.checked)}
                    className="h-3.5 w-3.5 rounded border-slate-300 text-blue-700"
                  />
                  <span>Wavelength color tint</span>
                </label>
              </div>

              <div className="mt-4 flex flex-wrap items-center gap-4">
                <div className="min-w-[260px] flex-1">
                  <div className="mb-1 flex items-center justify-between text-xs">
                    <span className="font-medium text-slate-700">Wavelength Band Scrubber</span>
                    <span className="inline-flex items-center gap-2 font-mono font-semibold text-slate-900 tabular-nums">
                      <span
                        className="inline-block h-3 w-3 rounded-xs border border-slate-300"
                        style={{ backgroundColor: `rgb(${bandR}, ${bandG}, ${bandB})` }}
                      />
                      {wavelengthNm} nm (Band {Math.round((wavelengthNm - 400) / 10) + 1} / 31)
                    </span>
                  </div>
                  <input
                    type="range"
                    aria-label="Hyperspectral wavelength in nanometers"
                    min={400}
                    max={700}
                    step={10}
                    value={wavelengthNm}
                    onChange={(e) => setWavelengthNm(Number(e.target.value))}
                    className="w-full accent-blue-700"
                  />
                </div>

                <div className="flex flex-wrap items-center gap-1.5">
                  {WAVELENGTH_LANDMARKS.map((lm) => (
                    <button
                      key={lm.nm}
                      type="button"
                      onClick={() => setWavelengthNm(lm.nm)}
                      className={`whitespace-nowrap rounded border px-2.5 py-1 font-mono text-[11px] transition-colors ${
                        wavelengthNm === lm.nm
                          ? 'border-blue-600 bg-blue-50 font-semibold text-blue-900'
                          : 'border-slate-200 bg-white text-slate-700 hover:bg-slate-50'
                      }`}
                    >
                      {lm.label}
                    </button>
                  ))}
                </div>
              </div>

              <div className="mt-4 flex justify-center overflow-hidden border border-slate-200 bg-slate-900 p-3">
                <canvas
                  ref={bandCanvasRef}
                  data-testid="spectrify-hyperspectral-canvas"
                  className="max-h-[420px] w-auto max-w-full object-contain"
                />
              </div>
            </section>
          )}

          {/* View Mode 3: Multi-Camera Sensor Projection Grid */}
          {viewMode === 'multicam' && (
            <section className="rounded-lg border border-slate-200 bg-white p-5">
              <div className="mb-4 border-b border-slate-200 pb-3">
                <h2 className="text-sm font-semibold text-slate-900">
                  Single Hyperspectral Scene Projected into 4 Camera Sensors
                </h2>
                <p className="mt-0.5 text-xs text-slate-600">
                  Identical physical document, paper substrate ({paper.name}), and illuminant ({illuminant.name}) projected through four distinct camera spectral sensitivity curves S_R/G/B(λ), chromatic aberration optics, and noise floors.
                </p>
              </div>
              <div className="grid grid-cols-1 gap-4 md:grid-cols-2 xl:grid-cols-4">
                {MULTICAM_SENSORS.map((camId) => {
                  const cm = getCameraSensor(camId);
                  const camTel = computeSpectralTelemetry({
                    ...config,
                    cameraId: camId,
                    wbAdaptation: cm.awbStrength,
                  });
                  return (
                    <div key={camId} className="flex flex-col rounded-md border border-slate-200 bg-slate-50/50 p-3">
                      <div className="flex min-h-[34px] items-start justify-between gap-2">
                        <div className="text-xs font-semibold leading-snug text-slate-900">{cm.name}</div>
                        <button
                          type="button"
                          onClick={() => {
                            onChangeConfig({ ...config, cameraId: camId, wbAdaptation: cm.awbStrength });
                            setViewMode('compare');
                          }}
                          className="shrink-0 text-[11px] font-medium text-blue-700 hover:underline"
                        >
                          Use
                        </button>
                      </div>
                      <div className="mt-1 min-h-[28px] font-mono text-[10.5px] leading-tight text-slate-500 tabular-nums">
                        SNR {camTel.sensorSnrDb} dB · CA {camTel.chromaticFringePx}px · Diac {camTel.diacriticVisibilityPct}%
                      </div>
                      <div className="mt-2.5 overflow-hidden border border-slate-200 bg-white">
                        <canvas
                          ref={(el) => {
                            multiCamRefs.current[camId] = el;
                          }}
                          className="block h-auto w-full"
                        />
                      </div>
                    </div>
                  );
                })}
              </div>
            </section>
          )}

          {/* View Mode 4: Khmer OCR Stress Tight-Crop Grid */}
          {viewMode === 'crops' && (
            <section className="rounded-lg border border-slate-200 bg-white p-5">
              <div className="mb-4 flex flex-wrap items-baseline justify-between gap-3 border-b border-slate-200 pb-3">
                <div>
                  <h2 className="text-sm font-semibold text-slate-900">
                    Khmer OCR Tight-Crop &amp; Diacritic Stress Inspector
                  </h2>
                  <p className="mt-0.5 text-xs text-slate-600">
                    Zoomed tight text crops rendered through active Spectrify optics with {config.tightCropPadPx} px crop margin. Dashed red border flags tight-crop vertical clipping risk for stacked Khmer coeng subscripts and upper vowels.
                  </p>
                </div>
                <div className="font-mono text-xs tabular-nums">
                  <span className="text-slate-500">Padding:</span>{' '}
                  <strong className="text-slate-900">{config.tightCropPadPx} px</strong>
                  <span aria-hidden="true"> · </span>
                  <span className="text-slate-500">Clipping Risk:</span>{' '}
                  <strong
                    className={
                      telemetry.cropClippingRisk === 'High'
                        ? 'text-rose-700'
                        : telemetry.cropClippingRisk === 'Moderate'
                          ? 'text-amber-700'
                          : 'text-emerald-700'
                    }
                  >
                    {telemetry.cropClippingRisk}
                  </strong>
                </div>
              </div>

              <div className="grid grid-cols-1 gap-4 lg:grid-cols-2">
                {probeLines.map((ln) => (
                  <div key={ln.id} className="rounded-md border border-slate-200 bg-slate-50/40 p-3">
                    <div className="flex items-baseline justify-between gap-2 text-xs">
                      <span className="font-semibold text-slate-900">{ln.label}</span>
                      <span className="font-mono text-[10.5px] text-slate-500">{ln.category}</span>
                    </div>
                    <div className="mt-2 overflow-hidden border border-slate-200 bg-white">
                      <canvas
                        ref={(el) => {
                          cropRefs.current[ln.id] = el;
                        }}
                        className="block h-auto w-full"
                      />
                    </div>
                    <div className="mt-2 truncate text-xs text-slate-700" title={ln.text}>
                      GT: <span className="font-medium text-slate-900">{ln.text}</span>
                    </div>
                  </div>
                ))}
              </div>
            </section>
          )}

          {/* Calibrated 31-Band Spectral Curve Chart */}
          <SpectrifyChart
            illuminant={illuminant}
            paper={paper}
            ink={ink}
            camera={camera}
            paperRadiance={telemetry.paperRadiance}
            inkRadiance={telemetry.inkRadiance}
            activeWavelengthNm={wavelengthNm}
            onSelectWavelengthNm={(nm) => {
              setWavelengthNm(nm);
            }}
          />
        </div>
      </main>
    </div>
  );
};
