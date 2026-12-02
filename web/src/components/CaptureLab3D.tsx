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
import { StudioSelect, StudioSelectOption } from './StudioSelect';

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
      if (tag === 'INPUT' || tag === 'TEXTAREA' || target?.isContentEditable
        || target?.closest('.studio-select-trigger, .studio-select-content')) return;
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
      className="relative h-screen w-full overflow-hidden bg-paper select-none"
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
                stroke={c.isHeader ? '#d97706' : '#059669'}
                strokeWidth={1.1}
              />
            ))}
        </svg>
      )}

      {/* WebGL Context Lost / Texture Error / Loading Feedback */}
      {(contextLost || imgError) && (
        <div
          role="alert"
          className="absolute inset-0 z-30 flex items-center justify-center bg-paper p-6 text-center"
        >
          <div className="max-w-md border border-ink bg-paper p-5 text-xs text-ink">
            <div className="font-semibold text-ink">
              {contextLost ? 'WebGL Context Interrupted' : 'Document Texture Unavailable'}
            </div>
            <p className="mt-1.5 text-graphite">
              {contextLost
                ? 'The 3D graphics context was reset by the browser. Waiting for automatic restoration.'
                : imgError}
            </p>
          </div>
        </div>
      )}

      {/* Minimal Top-Left Viewport Spec Readout + Sample Switcher */}
      <div className="pointer-events-auto absolute top-4 left-5 max-w-[min(560px,90vw)] border border-ink bg-paper px-3.5 py-2.5 text-xs text-ink">
        <div className="flex flex-wrap items-center justify-between gap-3">
          <div>
            <p className="section-label">Stage B</p>
            <h1 id="studio-view-title" tabIndex={-1} className="studio-title studio-title-compact text-ink">
              3D Capture Lab
            </h1>
          </div>
          {pages && pages.length > 0 && onSelectPage && (
            <StudioSelect
              aria-label="Switch 3D Lab sample template"
              value={annotation?.id}
              placeholder="Select sample template…"
              onValueChange={onSelectPage}
              className="studio-select-compact w-[min(100%,260px)]"
            >
              {annotation && !pages.some((p) => p.id === annotation.id) && (
                <StudioSelectOption value={annotation.id}>
                  {annotation.id} : {TEMPLATE_NAME_BY_ID[annotation.template_id] ?? annotation.template_id} (Live)
                </StudioSelectOption>
              )}
              {pages.map((p) => (
                <StudioSelectOption key={p.id} value={p.id}>
                  {p.id} : {TEMPLATE_NAME_BY_ID[p.template_id] ?? p.template_id}
                </StudioSelectOption>
              ))}
            </StudioSelect>
          )}
        </div>
        <div className="mt-1 font-mono text-[11px] text-graphite tabular-nums">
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
          <div className="mt-0.5 font-mono text-[11px] text-cobalt">
            Spectrify active · {activeSpecCfg.illuminantId} · {activeSpecCfg.paperId}
          </div>
        )}
      </div>

      {/* Unified Collapsible Bottom Dock (no backdrop-filter over WebGL) */}
      <div className="capture-hud absolute bottom-4 left-1/2 z-20 w-[min(940px,calc(100%-2rem))] -translate-x-1/2">
        <div className="flex justify-center">
          <button
            type="button"
            aria-expanded={dockOpen}
            onClick={() => setDockOpen((o) => !o)}
            className="inline-flex items-center gap-1.5 border border-b-0 border-ink bg-paper px-3.5 py-1 text-[11px] font-medium text-ink hover:text-cobalt"
          >
            {dockOpen ? <ChevronDown aria-hidden="true" className="h-3.5 w-3.5" /> : <ChevronUp aria-hidden="true" className="h-3.5 w-3.5" />}
            {dockOpen ? 'Hide Controls (H)' : 'Show Controls (H)'}
          </button>
        </div>

        {dockOpen && (
          <div className="capture-controls border border-ink bg-paper px-3 py-3.5 text-xs text-ink sm:px-5">
            {/* Row 1: Presets, Desk Surface, Toggles */}
            <div className="flex flex-wrap items-center justify-between gap-3 border-b border-ink pb-3">
              <div className="flex min-w-0 flex-wrap items-center gap-1.5">
                <span className="text-[11px] text-graphite">Presets:</span>
                <button
                  type="button"
                  onClick={() => applyPreset('desk_flat')}
                  className="whitespace-nowrap bg-paper-alt px-2.5 py-1 text-[11px] font-medium text-ink"
                >
                  Flat Desk
                </button>
                <button
                  type="button"
                  onClick={() => applyPreset('folded_handheld')}
                  className="whitespace-nowrap bg-paper-alt px-2.5 py-1 text-[11px] font-medium text-ink"
                >
                  Folded + Thumb
                </button>
                <button
                  type="button"
                  onClick={() => applyPreset('steep_tilt')}
                  className="whitespace-nowrap bg-paper-alt px-2.5 py-1 text-[11px] font-medium text-ink"
                >
                  Steep Perspective
                </button>
                <button
                  type="button"
                  onClick={() => setParams((p) => ({ ...DEFAULT_3D_PARAMS, paperWidthWorld: p.paperWidthWorld }))}
                  aria-label="Reset 3D camera and mesh"
                  className="inline-flex items-center gap-1 whitespace-nowrap bg-paper-alt px-2 py-1 text-[11px] text-graphite"
                >
                  <RotateCcw aria-hidden="true" className="h-3 w-3" />
                  Reset
                </button>
              </div>

              <div className="flex flex-wrap items-center gap-3">
                <label className="inline-flex items-center gap-1.5 text-[11px]">
                  <span className="text-graphite">Desk</span>
                  <StudioSelect
                    aria-label="Desk surface material"
                    value={params.deskTheme}
                    onValueChange={(value) => update('deskTheme', value as Photo3DParams['deskTheme'])}
                    className="studio-select-compact"
                  >
                    <StudioSelectOption value="oak_wood">Oak Wood</StudioSelectOption>
                    <StudioSelectOption value="dark_slate">Dark Slate</StudioSelectOption>
                    <StudioSelectOption value="warm_linen">Warm Linen</StudioSelectOption>
                    <StudioSelectOption value="office_mat">Cutting Mat</StudioSelectOption>
                  </StudioSelect>
                </label>

                <label className="inline-flex cursor-pointer items-center gap-1.5 text-[11px]">
                  <input
                    type="checkbox"
                    checked={params.hasFingerOcclusion}
                    onChange={(e) => update('hasFingerOcclusion', e.target.checked)}
                    className="h-3.5 w-3.5 border-rules bg-paper-alt"
                  />
                  <span>Thumb Occlusion</span>
                </label>

                <label className="inline-flex cursor-pointer items-center gap-1.5 text-[11px]">
                  <input
                    type="checkbox"
                    checked={showPolygons}
                    onChange={(e) => setShowPolygons(e.target.checked)}
                    className="h-3.5 w-3.5 border-rules bg-paper-alt"
                  />
                  <span>UV Polygons</span>
                </label>

                <label className="inline-flex cursor-pointer items-center gap-1.5 text-[11px]">
                  <input
                    type="checkbox"
                    checked={showTableCells}
                    onChange={(e) => setShowTableCells(e.target.checked)}
                    className="h-3.5 w-3.5 border-rules bg-paper-alt"
                  />
                  <span>Table Grid</span>
                </label>
              </div>
            </div>

            {/* Row 1.5: Spectrify 31-Band Physical Material, Illuminant & Camera Sensor Strip */}
            <div className="flex flex-wrap items-center justify-between gap-3 border-b border-ink py-2.5">
              <label className="inline-flex cursor-pointer items-center gap-2 text-[11px] font-medium text-ink">
                <input
                  type="checkbox"
                  checked={activeSpecOn}
                  onChange={(e) => setSpecEnabled(e.target.checked)}
                  className="h-3.5 w-3.5 border-rules bg-paper-alt accent-cobalt"
                />
                <span>Spectrify Spectral Optics</span>
              </label>

              <div className={`flex flex-wrap items-center gap-2.5 ${activeSpecOn ? 'opacity-100' : 'opacity-45'}`}>
                <label className="inline-flex items-center gap-1.5 text-[11px]">
                  <span className="text-graphite">Light</span>
                  <StudioSelect
                    aria-label="3D Spectrify illuminant"
                    disabled={!activeSpecOn}
                    value={activeSpecCfg.illuminantId}
                    onValueChange={(value) => updateSpecCfg('illuminantId', value as IlluminantId)}
                    className="studio-select-compact"
                  >
                    {ILLUMINANT_CATALOG.map((il) => (
                      <StudioSelectOption key={il.id} value={il.id}>{il.name}</StudioSelectOption>
                    ))}
                  </StudioSelect>
                </label>

                <label className="inline-flex items-center gap-1.5 text-[11px]">
                  <span className="text-graphite">Paper</span>
                  <StudioSelect
                    aria-label="3D Spectrify paper material"
                    disabled={!activeSpecOn}
                    value={activeSpecCfg.paperId}
                    onValueChange={(value) => updateSpecCfg('paperId', value as PaperMaterialId)}
                    className="studio-select-compact"
                  >
                    {PAPER_MATERIAL_CATALOG.map((pm) => (
                      <StudioSelectOption key={pm.id} value={pm.id}>{pm.name}</StudioSelectOption>
                    ))}
                  </StudioSelect>
                </label>

                <label className="inline-flex items-center gap-1.5 text-[11px]">
                  <span className="text-graphite">Sensor</span>
                  <StudioSelect
                    aria-label="3D Spectrify camera sensor"
                    disabled={!activeSpecOn}
                    value={activeSpecCfg.cameraId}
                    onValueChange={(value) => updateSpecCfg('cameraId', value as CameraSensorId)}
                    className="studio-select-compact"
                  >
                    {CAMERA_SENSOR_CATALOG.map((cm) => (
                      <StudioSelectOption key={cm.id} value={cm.id}>{cm.name}</StudioSelectOption>
                    ))}
                  </StudioSelect>
                </label>
              </div>
            </div>

            {/* Row 2: Sliders */}
            <div className="mt-3 grid grid-cols-2 gap-x-5 gap-y-2 sm:grid-cols-3 md:grid-cols-6">
              <label className="flex flex-col gap-1">
                <div className="flex justify-between text-[11px]">
                  <span className="text-graphite">Page Curl</span>
                  <span className="font-mono tabular-nums">{Math.round(params.curlStrength * 100)}%</span>
                </div>
                <input
                  type="range"
                  min={0}
                  max={1}
                  step={0.02}
                  value={params.curlStrength}
                  onChange={(e) => update('curlStrength', Number(e.target.value))}
                  className="accent-cobalt"
                />
              </label>

              <label className="flex flex-col gap-1">
                <div className="flex justify-between text-[11px]">
                  <span className="text-graphite">Fold Crease</span>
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
                  className="accent-cobalt"
                />
              </label>

              <label className="flex flex-col gap-1">
                <div className="flex justify-between text-[11px]">
                  <span className="text-graphite">Wrinkles</span>
                  <span className="font-mono tabular-nums">{Math.round(params.wrinkleAmp * 100)}%</span>
                </div>
                <input
                  type="range"
                  min={0}
                  max={0.6}
                  step={0.02}
                  value={params.wrinkleAmp}
                  onChange={(e) => update('wrinkleAmp', Number(e.target.value))}
                  className="accent-cobalt"
                />
              </label>

              <label className="flex flex-col gap-1">
                <div className="flex justify-between text-[11px]">
                  <span className="text-graphite">Camera Pitch</span>
                  <span className="font-mono tabular-nums">{params.cameraPitchDeg}°</span>
                </div>
                <input
                  type="range"
                  min={0}
                  max={36}
                  step={1}
                  value={params.cameraPitchDeg}
                  onChange={(e) => update('cameraPitchDeg', Number(e.target.value))}
                  className="accent-cobalt"
                />
              </label>

              <label className="flex flex-col gap-1">
                <div className="flex justify-between text-[11px]">
                  <span className="text-graphite">Camera Yaw</span>
                  <span className="font-mono tabular-nums">{params.cameraYawDeg}°</span>
                </div>
                <input
                  type="range"
                  min={-45}
                  max={45}
                  step={1}
                  value={params.cameraYawDeg}
                  onChange={(e) => update('cameraYawDeg', Number(e.target.value))}
                  className="accent-cobalt"
                />
              </label>

              <label className="flex flex-col gap-1">
                <div className="flex justify-between text-[11px]">
                  <span className="text-graphite">Gloss Glare</span>
                  <span className="font-mono tabular-nums">{Math.round(params.glareStrength * 100)}%</span>
                </div>
                <input
                  type="range"
                  min={0}
                  max={0.5}
                  step={0.02}
                  value={params.glareStrength}
                  onChange={(e) => update('glareStrength', Number(e.target.value))}
                  className="accent-cobalt"
                />
              </label>
            </div>
          </div>
        )}
      </div>
    </div>
  );
};
