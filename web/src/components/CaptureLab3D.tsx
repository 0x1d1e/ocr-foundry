import React, { useEffect, useMemo, useRef, useState } from 'react';
import * as THREE from 'three';
import { ChevronDown, ChevronUp, RotateCcw } from 'lucide-react';
import {
  buildPhoto3DCameraAndMatrix,
  Photo3DParams,
  projectUvPolygon,
} from '../synth/captureMath';
import { CATEGORY_COLORS } from '../synth/overlayRenderer';
import {
  createThreeCaptureRig,
  detectSoftwareWebGL,
  ThreeCaptureRig,
} from '../synth/threeCapture';
import {
  CAMERA_SENSOR_CATALOG,
  CameraSensorId,
  DEFAULT_SPECTRIFY_CONFIG,
  ILLUMINANT_CATALOG,
  IlluminantId,
  PAPER_MATERIAL_CATALOG,
  PaperMaterialId,
  SpectrifyConfig,
} from '../synth/spectrify';
import { TEMPLATE_CATALOG } from '../synth/templates';
import { DatasetMetadata, PageAnnotation } from '../synth/types';

const TEMPLATE_NAME_BY_ID: Record<string, string> = Object.fromEntries(
  TEMPLATE_CATALOG.map((t) => [t.id, t.name])
);

interface CaptureLab3DProps {
  annotation: PageAnnotation | null;
  cleanImageUrl: string;
  pages?: DatasetMetadata['pages'];
  onSelectPage?: (id: string) => void;
  spectrifyConfig?: SpectrifyConfig;
  spectrifyEnabled?: boolean;
  onToggleSpectrify?: (enabled: boolean) => void;
  onChangeSpectrifyConfig?: (cfg: SpectrifyConfig) => void;
}

const DEFAULT_3D_PARAMS: Photo3DParams = {
  mode: 'photo',
  outWidth: 960,
  outHeight: 680,
  paperWidthWorld: 1.464,
  paperHeightWorld: 2.0,
  curlStrength: 0.52,
  curlCorner: 2,
  foldCount: 1,
  foldAngle: 0.28,
  foldPosV: 0.48,
  creaseSharpness: 0.65,
  wrinkleAmp: 0.22,
  wrinkleFreq: 3.1,
  wrinklePhase: 1.1,
  cameraFov: 38,
  cameraDist: 3.92,
  cameraPitchDeg: 15,
  cameraYawDeg: 16,
  cameraRollDeg: -3,
  cameraShiftX: 0,
  cameraShiftY: 0.16,
  deskTheme: 'oak_wood',
  hasFingerOcclusion: false,
  fingerSide: 'right',
  fingerV: 0.58,
  shadowAngleDeg: 45,
  shadowStrength: 0.28,
  glareStrength: 0.18,
  glareU: 0.62,
  glareV: 0.34,
  blurRadiusPx: 0,
  motionBlurAngle: 0,
  sensorNoise: 0.02,
  wbTempShift: 0.1,
  jpegQuality: 84,
  agedYellowing: 0.06,
  tornCorner: false,
  stainEnabled: false,
  stainU: 0.72,
  stainV: 0.26,
  stainRadius: 0.09,
  clutterSeed: 42,
};

export const CaptureLab3D: React.FC<CaptureLab3DProps> = ({
  annotation,
  cleanImageUrl,
  pages,
  onSelectPage,
  spectrifyConfig = DEFAULT_SPECTRIFY_CONFIG,
  spectrifyEnabled = false,
  onToggleSpectrify,
  onChangeSpectrifyConfig,
}) => {
  const viewportRef = useRef<HTMLDivElement | null>(null);
  const canvasMountRef = useRef<HTMLDivElement | null>(null);
  const rendererRef = useRef<THREE.WebGLRenderer | null>(null);
  const rigRef = useRef<ThreeCaptureRig | null>(null);
  const isSoftRef = useRef<boolean>(false);
  const frameIdRef = useRef<number>(0);
  const renderBusyRef = useRef<boolean>(false);
  const renderDirtyRef = useRef<boolean>(false);
  const disposedRef = useRef<boolean>(false);
  const syncPollRef = useRef<number>(0);

  const [viewportSize, setViewportSize] = useState({ w: 960, h: 640 });
  const [dockOpen, setDockOpen] = useState(true);
  const [showPolygons, setShowPolygons] = useState(true);
  const [showTableCells, setShowTableCells] = useState(true);
  const [params, setParams] = useState<Photo3DParams>(DEFAULT_3D_PARAMS);
  const [localSpecOn, setLocalSpecOn] = useState(spectrifyEnabled);
  const [localSpecCfg, setLocalSpecCfg] = useState<SpectrifyConfig>(spectrifyConfig);
  const [contextLost, setContextLost] = useState(false);
  const [imgLoading, setImgLoading] = useState(false);
  const [imgError, setImgError] = useState<string | null>(null);
  const [restoreTick, setRestoreTick] = useState(0);

  useEffect(() => {
    setLocalSpecOn(spectrifyEnabled);
  }, [spectrifyEnabled]);

  useEffect(() => {
    setLocalSpecCfg(spectrifyConfig);
  }, [spectrifyConfig]);

  const activeSpecOn = onToggleSpectrify ? spectrifyEnabled : localSpecOn;
  const activeSpecCfg = onChangeSpectrifyConfig ? spectrifyConfig : localSpecCfg;

  const setSpecEnabled = (next: boolean) => {
    setLocalSpecOn(next);
    onToggleSpectrify?.(next);
  };

  const updateSpecCfg = <K extends keyof SpectrifyConfig>(key: K, val: SpectrifyConfig[K]) => {
    const next = { ...activeSpecCfg, [key]: val };
    setLocalSpecCfg(next);
    onChangeSpectrifyConfig?.(next);
  };

  // Sync paper aspect ratio when annotation changes
  useEffect(() => {
    if (!annotation) return;
    const aspect = annotation.clean_width / Math.max(1, annotation.clean_height);
    setParams((prev) => ({
      ...prev,
      paperWidthWorld: Number((2.0 * aspect).toFixed(4)),
      paperHeightWorld: 2.0,
    }));
  }, [annotation?.id, annotation?.clean_width, annotation?.clean_height]);

  const effectiveParams: Photo3DParams = useMemo(
    () => ({
      ...params,
      outWidth: viewportSize.w,
      outHeight: viewportSize.h,
      spectrify: activeSpecOn ? activeSpecCfg : undefined,
    }),
    [params, viewportSize, activeSpecOn, activeSpecCfg]
  );

  // Keep latest params in ref for on-demand WebGL render loop
  const paramsRef = useRef(effectiveParams);
  paramsRef.current = effectiveParams;

  // Coalesced on-demand WebGL render with fenceSync pacing on software WebGL
  const scheduleRender = () => {
    if (disposedRef.current) return;
    if (renderBusyRef.current) {
      renderDirtyRef.current = true;
      return;
    }
    const renderer = rendererRef.current;
    const rig = rigRef.current;
    if (!renderer || !rig) return;

    renderBusyRef.current = true;
    renderDirtyRef.current = false;

    const finishDraw = () => {
      renderBusyRef.current = false;
      if (renderDirtyRef.current && !disposedRef.current) {
        renderDirtyRef.current = false;
        scheduleRender();
      }
    };

    const afterDraw = () => {
      if (disposedRef.current) return;
      const gl = renderer.getContext();
      if (isSoftRef.current && typeof WebGL2RenderingContext !== 'undefined' && gl instanceof WebGL2RenderingContext) {
        const sync = gl.fenceSync(gl.SYNC_GPU_COMMANDS_COMPLETE, 0);
        if (sync) {
          gl.flush();
          const poll = () => {
            if (disposedRef.current) {
              gl.deleteSync(sync);
              return;
            }
            const status = gl.clientWaitSync(sync, 0, 0);
            if (status === gl.ALREADY_SIGNALED || status === gl.CONDITION_SATISFIED || status === gl.WAIT_FAILED) {
              gl.deleteSync(sync);
              finishDraw();
            } else {
              syncPollRef.current = requestAnimationFrame(poll);
            }
          };
          syncPollRef.current = requestAnimationFrame(poll);
          return;
        }
      }
      frameIdRef.current = requestAnimationFrame(finishDraw);
    };

    cancelAnimationFrame(frameIdRef.current);
    frameIdRef.current = requestAnimationFrame(() => {
      if (disposedRef.current) return;
      const curRenderer = rendererRef.current;
      const curRig = rigRef.current;
      if (!curRenderer || !curRig) {
        renderBusyRef.current = false;
        return;
      }
      curRig.updateParams(paramsRef.current);
      curRenderer.setSize(paramsRef.current.outWidth, paramsRef.current.outHeight, false);
      curRenderer.render(curRig.scene, curRig.camera);
      afterDraw();
    });
  };

  // Keyboard shortcut 'H' to toggle controls dock
  useEffect(() => {
    const onKeyDown = (e: KeyboardEvent) => {
      if (e.metaKey || e.ctrlKey || e.altKey) return;
      const target = e.target as HTMLElement | null;
      const tag = target?.tagName;
      if (tag === 'INPUT' || tag === 'SELECT' || tag === 'TEXTAREA' || target?.isContentEditable) return;
      if (e.key === 'h' || e.key === 'H') {
        setDockOpen((o) => !o);
      }
    };
    window.addEventListener('keydown', onKeyDown);
    return () => window.removeEventListener('keydown', onKeyDown);
  }, []);

  // Mount WebGLRenderer once
  useEffect(() => {
    const mount = canvasMountRef.current;
    const container = viewportRef.current;
    if (!mount || !container) return;

    disposedRef.current = false;
    const isSoft = detectSoftwareWebGL();
    isSoftRef.current = isSoft;

    const rect = container.getBoundingClientRect();
    const initW = Math.max(320, Math.round(rect.width));
    const initH = Math.max(320, Math.round(rect.height));
    setViewportSize({ w: initW, h: initH });

    const renderer = new THREE.WebGLRenderer({
      antialias: !isSoft,
      powerPreference: 'high-performance',
    });
    renderer.outputColorSpace = THREE.SRGBColorSpace;
    renderer.toneMapping = THREE.NeutralToneMapping;
    renderer.toneMappingExposure = 0.96;
    renderer.setPixelRatio(isSoft ? 1 : Math.min(window.devicePixelRatio, 2));
    renderer.shadowMap.enabled = !isSoft;
    renderer.shadowMap.type = THREE.PCFSoftShadowMap;
    renderer.setSize(initW, initH, false);
    renderer.domElement.style.width = '100%';
    renderer.domElement.style.height = '100%';
    renderer.domElement.style.display = 'block';

    const onContextLost = (e: Event) => {
      e.preventDefault();
      renderBusyRef.current = false;
      setContextLost(true);
    };
    const onContextRestored = () => {
      setContextLost(false);
      setRestoreTick((t) => t + 1);
    };
    renderer.domElement.addEventListener('webglcontextlost', onContextLost, false);
    renderer.domElement.addEventListener('webglcontextrestored', onContextRestored, false);

    mount.innerHTML = '';
    mount.appendChild(renderer.domElement);
    rendererRef.current = renderer;

    const ro = new ResizeObserver((entries) => {
      const e = entries[0];
      if (!e) return;
      const w = Math.max(320, Math.round(e.contentRect.width));
      const h = Math.max(320, Math.round(e.contentRect.height));
      setViewportSize((prev) => (prev.w === w && prev.h === h ? prev : { w, h }));
    });
    ro.observe(container);

    return () => {
      disposedRef.current = true;
      cancelAnimationFrame(frameIdRef.current);
      cancelAnimationFrame(syncPollRef.current);
      ro.disconnect();
      renderer.domElement.removeEventListener('webglcontextlost', onContextLost, false);
      renderer.domElement.removeEventListener('webglcontextrestored', onContextRestored, false);
      if (rigRef.current) {
        rigRef.current.dispose();
        rigRef.current = null;
      }
      renderer.dispose();
      renderer.forceContextLoss();
      rendererRef.current = null;
    };
  }, []);

  // Load clean Stage A image into the Three.js paper rig whenever cleanImageUrl changes
  useEffect(() => {
    const renderer = rendererRef.current;
    if (!renderer || !cleanImageUrl) return;
    let cancelled = false;
    setImgLoading(true);
    setImgError(null);

    const img = new Image();
    img.crossOrigin = 'anonymous';
    img.referrerPolicy = 'no-referrer';
    img.onload = () => {
      if (cancelled || !rendererRef.current) return;
      setImgLoading(false);
      if (rigRef.current) {
        rigRef.current.dispose();
      }
      const rig = createThreeCaptureRig(rendererRef.current, img, paramsRef.current, isSoftRef.current);
      rigRef.current = rig;
      scheduleRender();
    };
    img.onerror = () => {
      if (cancelled) return;
      setImgLoading(false);
      setImgError('Unable to load clean document texture for 3D rendering.');
    };
    img.src = cleanImageUrl;

    return () => {
      cancelled = true;
    };
  }, [cleanImageUrl, restoreTick]);

  // Re-render Three.js scene on parameter or viewport resize change (on-demand!)
  useEffect(() => {
    scheduleRender();
  }, [effectiveParams]);

  // Compute live exact UV-to-screen projected annotation polygons
  const projected = useMemo(() => {
    if (!annotation) return { elements: [], tableCells: [] };
    const cached3D = buildPhoto3DCameraAndMatrix(effectiveParams);
    const elements = annotation.elements
      .filter((el) => el.category !== 'watermark')
      .map((el) => ({
        id: el.id,
        category: el.category,
        reading_order: el.reading_order,
        ...projectUvPolygon(el.uv_polygon, effectiveParams, 5, cached3D),
      }));

    const tableCells = annotation.tables.flatMap((tbl) =>
      tbl.cells.map((c) => ({
        id: c.id,
        isHeader: c.is_header,
        ...projectUvPolygon(c.uv_polygon, effectiveParams, 3, cached3D),
      }))
    );
    return { elements, tableCells };
  }, [annotation, effectiveParams]);

  const update = <K extends keyof Photo3DParams>(key: K, val: Photo3DParams[K]) => {
    setParams((prev) => ({ ...prev, [key]: val }));
  };

  const applyPreset = (preset: 'desk_flat' | 'folded_handheld' | 'steep_tilt') => {
    if (preset === 'desk_flat') {
      setParams((p) => ({
        ...p,
        curlStrength: 0.16,
        foldCount: 0,
        foldAngle: 0,
        wrinkleAmp: 0.08,
        cameraPitchDeg: 6,
        cameraYawDeg: 4,
        cameraRollDeg: -1,
        hasFingerOcclusion: false,
        glareStrength: 0.08,
      }));
    } else if (preset === 'folded_handheld') {
      setParams((p) => ({
        ...p,
        curlStrength: 0.68,
        foldCount: 2,
        foldAngle: 0.36,
        wrinkleAmp: 0.32,
        cameraPitchDeg: 18,
        cameraYawDeg: -24,
        cameraRollDeg: 4,
        hasFingerOcclusion: true,
        glareStrength: 0.24,
      }));
    } else {
      setParams((p) => ({
        ...p,
        curlStrength: 0.45,
        foldCount: 1,
        foldAngle: 0.25,
        wrinkleAmp: 0.18,
        cameraPitchDeg: 28,
        cameraYawDeg: 32,
        cameraRollDeg: -6,
        hasFingerOcclusion: false,
        glareStrength: 0.3,
      }));
    }
  };

  return (
    <div
      ref={viewportRef}
      data-testid="capture-3d-viewport"
      className="relative h-screen w-full overflow-hidden bg-slate-900 select-none"
    >
      {/* Dedicated WebGL Mount Container */}
      <div ref={canvasMountRef} className="absolute inset-0 h-full w-full" />

      {/* Live Analytical UV -> 3D Camera Projected Polygon Overlay */}
      {annotation && (showPolygons || showTableCells) && (
        <svg
          viewBox={`0 0 ${viewportSize.w} ${viewportSize.h}`}
          className="pointer-events-none absolute inset-0 h-full w-full"
          aria-label="Live 3D projected annotation polygons"
        >
          {showPolygons &&
            projected.elements.map((el) => {
              const col = CATEGORY_COLORS[el.category] || '#38bdf8';
              return (
                <polygon
                  key={el.id}
                  points={el.polygon.map(([x, y]) => `${x},${y}`).join(' ')}
                  fill={col}
                  fillOpacity={0.11}
                  stroke={col}
                  strokeWidth={1.6}
                />
              );
            })}
          {showTableCells &&
            projected.tableCells.map((c) => (
              <polygon
                key={c.id}
                points={c.polygon.map(([x, y]) => `${x},${y}`).join(' ')}
                fill="none"
                stroke={c.isHeader ? '#f59e0b' : '#10b981'}
                strokeWidth={1.1}
              />
            ))}
        </svg>
      )}

      {/* WebGL Context Lost / Texture Error / Loading Feedback */}
      {(contextLost || imgError) && (
        <div
          role="alert"
          className="absolute inset-0 z-30 flex items-center justify-center bg-slate-950/85 p-6 text-center"
        >
          <div className="max-w-md rounded-lg border border-slate-700 bg-slate-900 p-5 text-xs text-slate-200">
            <div className="font-semibold text-white">
              {contextLost ? 'WebGL Context Interrupted' : 'Document Texture Unavailable'}
            </div>
            <p className="mt-1.5 text-slate-300">
              {contextLost
                ? 'The 3D graphics context was reset by the browser. Waiting for automatic restoration.'
                : imgError}
            </p>
          </div>
        </div>
      )}

      {/* Minimal Top-Left Viewport Spec Readout + Sample Switcher */}
      <div className="pointer-events-auto absolute top-4 left-5 max-w-[min(560px,90vw)] rounded-md border border-slate-700/80 bg-slate-950/92 px-3.5 py-2.5 text-xs text-slate-200">
        <div className="flex flex-wrap items-center justify-between gap-3">
          <div className="font-semibold text-white">
            Stage B · Three.js 3D Capture Simulator
          </div>
          {pages && pages.length > 0 && onSelectPage && (
            <select
              aria-label="Switch 3D Lab sample template"
              value={annotation?.id ?? ''}
              onChange={(e) => onSelectPage(e.target.value)}
              className="max-w-[260px] rounded border border-slate-700 bg-slate-900 px-2 py-0.5 text-[11px] text-slate-100 focus:border-blue-500 focus:outline-none"
            >
              {annotation && !pages.some((p) => p.id === annotation.id) && (
                <option value={annotation.id}>
                  {annotation.id} — {TEMPLATE_NAME_BY_ID[annotation.template_id] ?? annotation.template_id} (Live)
                </option>
              )}
              {pages.map((p) => (
                <option key={p.id} value={p.id}>
                  {p.id} — {TEMPLATE_NAME_BY_ID[p.template_id] ?? p.template_id}
                </option>
              ))}
            </select>
          )}
        </div>
        <div className="mt-1 font-mono text-[11px] text-slate-300 tabular-nums">
          <span>{annotation ? annotation.id : 'No document'}</span>
          <span aria-hidden="true"> · </span>
          <span>pitch {params.cameraPitchDeg}°</span>
          <span aria-hidden="true"> · </span>
          <span>yaw {params.cameraYawDeg}°</span>
          <span aria-hidden="true"> · </span>
          <span>curl {Math.round(params.curlStrength * 100)}%</span>
          <span aria-hidden="true"> · </span>
          <span>{imgLoading ? 'Loading texture…' : `${projected.elements.length} UV-projected polygons`}</span>
        </div>
        {activeSpecOn && (
          <div className="mt-0.5 font-mono text-[11px] text-sky-300">
            Spectrify active · {activeSpecCfg.illuminantId} · {activeSpecCfg.paperId}
          </div>
        )}
      </div>

      {/* Unified Collapsible Bottom Dock (no backdrop-filter over WebGL) */}
      <div className="absolute bottom-4 left-1/2 z-20 w-[min(940px,calc(100%-2rem))] -translate-x-1/2">
        <div className="flex justify-center">
          <button
            type="button"
            onClick={() => setDockOpen((o) => !o)}
            className="inline-flex items-center gap-1.5 rounded-t-md border border-b-0 border-slate-700 bg-slate-950/95 px-3.5 py-1 text-[11px] font-medium text-slate-200 hover:text-white"
          >
            {dockOpen ? <ChevronDown className="h-3.5 w-3.5" /> : <ChevronUp className="h-3.5 w-3.5" />}
            {dockOpen ? 'Hide Controls (H)' : 'Show Controls (H)'}
          </button>
        </div>

        {dockOpen && (
          <div className="rounded-lg border border-slate-700 bg-slate-950/95 px-5 py-3.5 text-xs text-slate-200 shadow-lg">
            {/* Row 1: Presets, Desk Surface, Toggles */}
            <div className="flex flex-wrap items-center justify-between gap-3 border-b border-slate-800 pb-3">
              <div className="flex items-center gap-1.5">
                <span className="text-[11px] text-slate-400">Presets:</span>
                <button
                  type="button"
                  onClick={() => applyPreset('desk_flat')}
                  className="whitespace-nowrap rounded bg-slate-800 px-2.5 py-1 text-[11px] font-medium text-slate-200 hover:bg-slate-700"
                >
                  Flat Desk
                </button>
                <button
                  type="button"
                  onClick={() => applyPreset('folded_handheld')}
                  className="whitespace-nowrap rounded bg-slate-800 px-2.5 py-1 text-[11px] font-medium text-slate-200 hover:bg-slate-700"
                >
                  Folded + Thumb
                </button>
                <button
                  type="button"
                  onClick={() => applyPreset('steep_tilt')}
                  className="whitespace-nowrap rounded bg-slate-800 px-2.5 py-1 text-[11px] font-medium text-slate-200 hover:bg-slate-700"
                >
                  Steep Perspective
                </button>
                <button
                  type="button"
                  onClick={() => setParams((p) => ({ ...DEFAULT_3D_PARAMS, paperWidthWorld: p.paperWidthWorld }))}
                  aria-label="Reset 3D camera and mesh"
                  className="inline-flex items-center gap-1 whitespace-nowrap rounded bg-slate-800 px-2 py-1 text-[11px] text-slate-300 hover:bg-slate-700"
                >
                  <RotateCcw className="h-3 w-3" />
                  Reset
                </button>
              </div>

              <div className="flex flex-wrap items-center gap-3">
                <label className="inline-flex items-center gap-1.5 text-[11px]">
                  <span className="text-slate-400">Desk</span>
                  <select
                    aria-label="Desk surface material"
                    value={params.deskTheme}
                    onChange={(e) => update('deskTheme', e.target.value as Photo3DParams['deskTheme'])}
                    className="rounded border border-slate-700 bg-slate-900 px-2 py-0.5 text-[11px] text-slate-100"
                  >
                    <option value="oak_wood">Oak Wood</option>
                    <option value="dark_slate">Dark Slate</option>
                    <option value="warm_linen">Warm Linen</option>
                    <option value="office_mat">Cutting Mat</option>
                  </select>
                </label>

                <label className="inline-flex cursor-pointer items-center gap-1.5 text-[11px]">
                  <input
                    type="checkbox"
                    checked={params.hasFingerOcclusion}
                    onChange={(e) => update('hasFingerOcclusion', e.target.checked)}
                    className="h-3.5 w-3.5 rounded border-slate-600 bg-slate-800"
                  />
                  <span>Thumb Occlusion</span>
                </label>

                <label className="inline-flex cursor-pointer items-center gap-1.5 text-[11px]">
                  <input
                    type="checkbox"
                    checked={showPolygons}
                    onChange={(e) => setShowPolygons(e.target.checked)}
                    className="h-3.5 w-3.5 rounded border-slate-600 bg-slate-800"
                  />
                  <span>UV Polygons</span>
                </label>

                <label className="inline-flex cursor-pointer items-center gap-1.5 text-[11px]">
                  <input
                    type="checkbox"
                    checked={showTableCells}
                    onChange={(e) => setShowTableCells(e.target.checked)}
                    className="h-3.5 w-3.5 rounded border-slate-600 bg-slate-800"
                  />
                  <span>Table Grid</span>
                </label>
              </div>
            </div>

            {/* Row 1.5: Spectrify 31-Band Physical Material, Illuminant & Camera Sensor Strip */}
            <div className="flex flex-wrap items-center justify-between gap-3 border-b border-slate-800 py-2.5">
              <label className="inline-flex cursor-pointer items-center gap-2 text-[11px] font-medium text-sky-300">
                <input
                  type="checkbox"
                  checked={activeSpecOn}
                  onChange={(e) => setSpecEnabled(e.target.checked)}
                  className="h-3.5 w-3.5 rounded border-slate-600 bg-slate-800 accent-sky-500"
                />
                <span>Spectrify Spectral Optics</span>
              </label>

              <div className={`flex flex-wrap items-center gap-2.5 ${activeSpecOn ? 'opacity-100' : 'opacity-45'}`}>
                <label className="inline-flex items-center gap-1.5 text-[11px]">
                  <span className="text-slate-400">Light</span>
                  <select
                    aria-label="3D Spectrify illuminant"
                    disabled={!activeSpecOn}
                    value={activeSpecCfg.illuminantId}
                    onChange={(e) => updateSpecCfg('illuminantId', e.target.value as IlluminantId)}
                    className="rounded border border-slate-700 bg-slate-900 px-2 py-0.5 text-[11px] text-slate-100"
                  >
                    {ILLUMINANT_CATALOG.map((il) => (
                      <option key={il.id} value={il.id}>
                        {il.name}
                      </option>
                    ))}
                  </select>
                </label>

                <label className="inline-flex items-center gap-1.5 text-[11px]">
                  <span className="text-slate-400">Paper</span>
                  <select
                    aria-label="3D Spectrify paper material"
                    disabled={!activeSpecOn}
                    value={activeSpecCfg.paperId}
                    onChange={(e) => updateSpecCfg('paperId', e.target.value as PaperMaterialId)}
                    className="rounded border border-slate-700 bg-slate-900 px-2 py-0.5 text-[11px] text-slate-100"
                  >
                    {PAPER_MATERIAL_CATALOG.map((pm) => (
                      <option key={pm.id} value={pm.id}>
                        {pm.name}
                      </option>
                    ))}
                  </select>
                </label>

                <label className="inline-flex items-center gap-1.5 text-[11px]">
                  <span className="text-slate-400">Sensor</span>
                  <select
                    aria-label="3D Spectrify camera sensor"
                    disabled={!activeSpecOn}
                    value={activeSpecCfg.cameraId}
                    onChange={(e) => updateSpecCfg('cameraId', e.target.value as CameraSensorId)}
                    className="rounded border border-slate-700 bg-slate-900 px-2 py-0.5 text-[11px] text-slate-100"
                  >
                    {CAMERA_SENSOR_CATALOG.map((cm) => (
                      <option key={cm.id} value={cm.id}>
                        {cm.name}
                      </option>
                    ))}
                  </select>
                </label>
              </div>
            </div>

            {/* Row 2: Sliders */}
            <div className="mt-3 grid grid-cols-2 gap-x-5 gap-y-2 sm:grid-cols-3 md:grid-cols-6">
              <label className="flex flex-col gap-1">
                <div className="flex justify-between text-[11px]">
                  <span className="text-slate-400">Page Curl</span>
                  <span className="font-mono tabular-nums">{Math.round(params.curlStrength * 100)}%</span>
                </div>
                <input
                  type="range"
                  min={0}
                  max={1}
                  step={0.02}
                  value={params.curlStrength}
                  onChange={(e) => update('curlStrength', Number(e.target.value))}
                  className="accent-blue-500"
                />
              </label>

              <label className="flex flex-col gap-1">
                <div className="flex justify-between text-[11px]">
                  <span className="text-slate-400">Fold Crease</span>
                  <span className="font-mono tabular-nums">{params.foldAngle.toFixed(2)}</span>
                </div>
                <input
                  type="range"
                  min={0}
                  max={0.55}
                  step={0.02}
                  value={params.foldAngle}
                  onChange={(e) => {
                    const v = Number(e.target.value);
                    setParams((p) => ({ ...p, foldAngle: v, foldCount: v > 0.02 ? Math.max(1, p.foldCount) : 0 }));
                  }}
                  className="accent-blue-500"
                />
              </label>

              <label className="flex flex-col gap-1">
                <div className="flex justify-between text-[11px]">
                  <span className="text-slate-400">Wrinkles</span>
                  <span className="font-mono tabular-nums">{Math.round(params.wrinkleAmp * 100)}%</span>
                </div>
                <input
                  type="range"
                  min={0}
                  max={0.6}
                  step={0.02}
                  value={params.wrinkleAmp}
                  onChange={(e) => update('wrinkleAmp', Number(e.target.value))}
                  className="accent-blue-500"
                />
              </label>

              <label className="flex flex-col gap-1">
                <div className="flex justify-between text-[11px]">
                  <span className="text-slate-400">Camera Pitch</span>
                  <span className="font-mono tabular-nums">{params.cameraPitchDeg}°</span>
                </div>
                <input
                  type="range"
                  min={0}
                  max={36}
                  step={1}
                  value={params.cameraPitchDeg}
                  onChange={(e) => update('cameraPitchDeg', Number(e.target.value))}
                  className="accent-blue-500"
                />
              </label>

              <label className="flex flex-col gap-1">
                <div className="flex justify-between text-[11px]">
                  <span className="text-slate-400">Camera Yaw</span>
                  <span className="font-mono tabular-nums">{params.cameraYawDeg}°</span>
                </div>
                <input
                  type="range"
                  min={-45}
                  max={45}
                  step={1}
                  value={params.cameraYawDeg}
                  onChange={(e) => update('cameraYawDeg', Number(e.target.value))}
                  className="accent-blue-500"
                />
              </label>

              <label className="flex flex-col gap-1">
                <div className="flex justify-between text-[11px]">
                  <span className="text-slate-400">Gloss Glare</span>
                  <span className="font-mono tabular-nums">{Math.round(params.glareStrength * 100)}%</span>
                </div>
                <input
                  type="range"
                  min={0}
                  max={0.5}
                  step={0.02}
                  value={params.glareStrength}
                  onChange={(e) => update('glareStrength', Number(e.target.value))}
                  className="accent-blue-500"
                />
              </label>
            </div>
          </div>
        )}
      </div>
    </div>
  );
};
