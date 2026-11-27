import React, { useEffect, useMemo, useState } from 'react';
import {
  AlertCircle,
  ArrowRight,
  ChevronLeft,
  ChevronRight,
  Download,
  Link2,
  RefreshCw,
  Search,
  Table as TableIcon,
} from 'lucide-react';
import { CATEGORY_COLORS, DEFAULT_OVERLAY_OPTIONS, OverlayOptions } from '../synth/overlayRenderer';
import { TEMPLATE_CATALOG } from '../synth/templates';
import { DatasetMetadata, PageAnnotation } from '../synth/types';
import { ExportFoundryResponse } from '../foundry/types';
import { TableGridPreview } from './TableGridPreview';

type TemplateEntry = (typeof TEMPLATE_CATALOG)[number];
const TEMPLATE_BY_ID: Record<string, TemplateEntry> = Object.fromEntries(
  TEMPLATE_CATALOG.map((t) => [t.id, t])
);
const TEMPLATE_CATEGORIES = Array.from(new Set(TEMPLATE_CATALOG.map((t) => t.category)));
function formatCategory(cat: string): string {
  return cat
    .split('_')
    .map((w) => w.charAt(0).toUpperCase() + w.slice(1))
    .join(' ');
}

interface DatasetInspectorProps {
  metadata: DatasetMetadata | null;
  selectedId: string | null;
  pageAnnotation: PageAnnotation | null;
  loadingPage: boolean;
  pageError?: string | null;
  datasetError?: string | null;
  docSynthAvailable?: boolean;
  docSynthReason?: string;
  onRetryDataset?: () => void;
  onSelectPage: (id: string) => void;
  onOpenIn3DLab: (annotation: PageAnnotation, cleanUrl: string) => void;
}

type ViewMode = 'overlay' | 'captured' | 'clean' | 'split';
type GtTab = 'layout' | 'tables' | 'reading' | 'kie' | 'markdown' | 'degradations';

export const DatasetInspector: React.FC<DatasetInspectorProps> = ({
  metadata,
  selectedId,
  pageAnnotation,
  loadingPage,
  pageError = null,
  datasetError = null,
  docSynthAvailable = true,
  docSynthReason,
  onRetryDataset,
  onSelectPage,
  onOpenIn3DLab,
}) => {
  const [viewMode, setViewMode] = useState<ViewMode>('overlay');
  const [gtTab, setGtTab] = useState<GtTab>('layout');
  const [search, setSearch] = useState('');
  const [categoryFilter, setCategoryFilter] = useState<string>('all');
  const [captureFilter, setCaptureFilter] = useState<'all' | 'clean' | 'scan' | 'photo'>('all');
  const [langFilter, setLangFilter] = useState<'all' | 'khmer' | 'english' | 'mixed'>('all');
  const [zoomLevel, setZoomLevel] = useState<'fit' | '100' | '150'>('fit');
  const [overlays, setOverlays] = useState<OverlayOptions>(DEFAULT_OVERLAY_OPTIONS);
  const [hoveredElId, setHoveredElId] = useState<string | null>(null);
  const [pinnedElId, setPinnedElId] = useState<string | null>(null);
  const [selectedTableIdx, setSelectedTableIdx] = useState(0);
  const [imgError, setImgError] = useState(false);
  const [cropImgError, setCropImgError] = useState(false);
  const [exportingFoundry, setExportingFoundry] = useState(false);
  const [exportStatus, setExportStatus] = useState<{ ok: boolean; text: string } | null>(null);

  const handleExportFoundryLines = async () => {
    setExportingFoundry(true);
    setExportStatus(null);
    try {
      const resp = await fetch('/api/doc-synth/export-foundry', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({
          image_source: 'clean',
          normalizer: 'nfc',
          overwrite: true,
        }),
      });
      const body = await resp.json().catch(() => ({}));
      if (!resp.ok) {
        throw new Error(body.error || `HTTP ${resp.status}`);
      }
      const res = body as ExportFoundryResponse;
      setExportStatus({
        ok: true,
        text: `Exported ${res.exported_count} line crops -> ${res.output_dir}`,
      });
    } catch (err) {
      setExportStatus({
        ok: false,
        text: err instanceof Error ? err.message : String(err),
      });
    } finally {
      setExportingFoundry(false);
    }
  };

  useEffect(() => {
    setSelectedTableIdx(0);
    setPinnedElId(null);
    setHoveredElId(null);
    setImgError(false);
    setCropImgError(false);
  }, [pageAnnotation?.id]);

  useEffect(() => {
    setImgError(false);
  }, [viewMode]);

  useEffect(() => {
    setCropImgError(false);
  }, [selectedTableIdx]);

  const activeElId = hoveredElId ?? pinnedElId;

  const filteredPages = useMemo(() => {
    if (!metadata) return [];
    const q = search.trim().toLowerCase();
    return metadata.pages.filter((p) => {
      const spec = TEMPLATE_BY_ID[p.template_id];
      const cat = spec?.category ?? p.document_type;
      const name = spec?.name ?? p.template_id;
      if (categoryFilter !== 'all' && cat !== categoryFilter) return false;
      if (captureFilter !== 'all' && p.capture_mode !== captureFilter) return false;
      if (langFilter !== 'all' && p.language_mode !== langFilter) return false;
      if (
        q &&
        !p.id.toLowerCase().includes(q) &&
        !p.template_id.toLowerCase().includes(q) &&
        !name.toLowerCase().includes(q) &&
        !cat.toLowerCase().includes(q) &&
        !p.document_type.toLowerCase().includes(q)
      ) {
        return false;
      }
      return true;
    });
  }, [metadata, search, categoryFilter, captureFilter, langFilter]);

  const currentIndex = useMemo(
    () => filteredPages.findIndex((p) => p.id === selectedId),
    [filteredPages, selectedId]
  );

  const toggleOverlay = (key: keyof OverlayOptions) => {
    setOverlays((prev) => ({ ...prev, [key]: !prev[key] }));
  };

  if (!metadata) {
    return (
      <div className="mx-auto max-w-2xl px-6 py-16 text-center">
        {datasetError ? (
          <div role="alert" className="rounded-lg border border-rose-200 bg-rose-50 p-6">
            <AlertCircle className="mx-auto h-6 w-6 text-rose-600" />
            <h1 className="mt-2 text-lg font-semibold text-rose-900">
              {docSynthAvailable ? 'Unable to Load Sample Dataset' : 'Doc-Synth Dataset Unavailable'}
            </h1>
            <p className="mt-1 text-sm text-rose-800">
              {docSynthAvailable
                ? datasetError
                : docSynthReason || datasetError}
            </p>
            {onRetryDataset && (
              <button
                type="button"
                onClick={onRetryDataset}
                className="mt-4 inline-flex items-center gap-1.5 rounded-md bg-rose-700 px-3.5 py-2 text-xs font-semibold text-white hover:bg-rose-800"
              >
                <RefreshCw className="h-3.5 w-3.5" />
                Retry Connection
              </button>
            )}
          </div>
        ) : (
          <>
            <h1 className="text-xl font-semibold text-slate-900">Sample Dataset Not Yet Generated</h1>
            <p className="mt-2 text-sm text-slate-600">
              Run the CLI generator (<code className="font-mono text-xs">npm run generate -- --count 20 --seed 42</code>) or open the Live Synthesize tab to generate pages.
            </p>
          </>
        )}
      </div>
    );
  }

  const cleanUrl = pageAnnotation ? `/sample_output/${pageAnnotation.clean_image}` : '';
  const capturedUrl = pageAnnotation ? `/sample_output/${pageAnnotation.captured_image}` : '';

  const activeTable = pageAnnotation?.tables[selectedTableIdx] ?? pageAnnotation?.tables[0] ?? null;

  return (
    <div className="grid min-h-screen grid-cols-1 lg:h-screen lg:grid-cols-[248px_minmax(0,1fr)_368px] lg:overflow-hidden">
      {/* Left Sidebar: Sample Page Queue */}
      <aside className="flex min-h-0 flex-col border-r border-slate-200 bg-white lg:overflow-hidden">
        <div className="shrink-0 border-b border-slate-200 p-4">
          <div className="flex items-baseline justify-between">
            <h2 className="text-sm font-semibold text-slate-900">
              Sample Queue ({filteredPages.length}/{metadata.count})
            </h2>
            <span className="font-mono text-xs text-slate-500">seed {metadata.seed}</span>
          </div>
          <div className="mt-1 text-xs text-slate-500 tabular-nums">
            <span>Train {metadata.splits.train}</span>
            <span aria-hidden="true"> · </span>
            <span>Val {metadata.splits.val}</span>
            <span aria-hidden="true"> · </span>
            <span>Test {metadata.splits.test}</span>
          </div>

          <div className="relative mt-3">
            <Search className="pointer-events-none absolute top-2.5 left-2.5 h-3.5 w-3.5 text-slate-400" />
            <input
              type="search"
              value={search}
              onChange={(e) => setSearch(e.target.value)}
              placeholder="Filter template or doc ID..."
              aria-label="Filter pages"
              className="w-full rounded-md border border-slate-200 bg-slate-50 py-1.5 pr-2.5 pl-8 text-xs text-slate-900 placeholder:text-slate-400 focus:border-blue-600 focus:bg-white focus:outline-none"
            />
          </div>

          <select
            value={categoryFilter}
            onChange={(e) => setCategoryFilter(e.target.value)}
            aria-label="Filter queue by category"
            className="mt-2 w-full rounded-md border border-slate-200 bg-slate-50 px-2.5 py-1.5 text-xs text-slate-800 focus:border-blue-600 focus:bg-white focus:outline-none"
          >
            <option value="all">All categories ({TEMPLATE_CATEGORIES.length})</option>
            {TEMPLATE_CATEGORIES.map((cat) => (
              <option key={cat} value={cat}>
                {formatCategory(cat)}
              </option>
            ))}
          </select>

          <div className="mt-2 flex items-center gap-1 rounded-md bg-slate-100 p-0.5">
            {(['all', 'photo', 'scan', 'clean'] as const).map((m) => (
              <button
                key={m}
                type="button"
                onClick={() => setCaptureFilter(m)}
                className={`flex-1 whitespace-nowrap rounded px-2 py-1 text-[11px] font-medium capitalize transition-colors ${
                  captureFilter === m
                    ? 'bg-white text-slate-900 shadow-xs'
                    : 'text-slate-600 hover:text-slate-900'
                }`}
              >
                {m}
              </button>
            ))}
          </div>

          <div className="mt-1.5 flex items-center gap-1 rounded-md bg-slate-100 p-0.5">
            {(['all', 'khmer', 'english', 'mixed'] as const).map((l) => (
              <button
                key={l}
                type="button"
                onClick={() => setLangFilter(l)}
                className={`flex-1 whitespace-nowrap rounded px-1.5 py-1 text-[11px] font-medium capitalize transition-colors ${
                  langFilter === l
                    ? 'bg-white text-slate-900 shadow-xs'
                    : 'text-slate-600 hover:text-slate-900'
                }`}
              >
                {l}
              </button>
            ))}
          </div>
        </div>

        <div className="flex-1 overflow-y-auto divide-y divide-slate-100">
          {filteredPages.map((p) => {
            const active = p.id === selectedId;
            const spec = TEMPLATE_BY_ID[p.template_id];
            return (
              <button
                key={p.id}
                type="button"
                onClick={() => {
                  setSelectedTableIdx(0);
                  onSelectPage(p.id);
                }}
                className={`flex w-full items-start justify-between gap-2 px-4 py-2.5 text-left transition-colors ${
                  active ? 'bg-blue-50/70' : 'hover:bg-slate-50'
                }`}
              >
                <div className="min-w-0 flex-1">
                  <div className="flex items-center justify-between gap-2">
                    <span className={`font-mono text-xs font-semibold ${active ? 'text-blue-800' : 'text-slate-900'}`}>
                      {p.id}
                    </span>
                    <span className="text-[11px] text-slate-500 capitalize">
                      {p.capture_mode === 'photo' ? '3D photo' : p.capture_mode}
                    </span>
                  </div>
                  <div className="mt-0.5 truncate text-xs font-medium text-slate-800">
                    {spec?.name ?? p.template_id.replace(/_/g, ' ')}
                  </div>
                  <div className="mt-0.5 text-[11px] text-slate-500 tabular-nums">
                    <span>{p.language_mode}</span>
                    <span aria-hidden="true"> · </span>
                    <span>{p.element_count} els</span>
                    {p.table_count > 0 && (
                      <>
                        <span aria-hidden="true"> · </span>
                        <span>{p.table_count} tbl</span>
                      </>
                    )}
                    {p.kie_link_count > 0 && (
                      <>
                        <span aria-hidden="true"> · </span>
                        <span>{p.kie_link_count} KIE</span>
                      </>
                    )}
                  </div>
                </div>
              </button>
            );
          })}
          {filteredPages.length === 0 && (
            <div className="p-6 text-center text-xs text-slate-500">
              No pages match the active filters.
            </div>
          )}
        </div>
      </aside>

      {/* Center Stage: High-Precision Document + Interactive Vector Ground Truth Overlay */}
      <main className="flex min-h-0 flex-col bg-slate-100/80 lg:overflow-hidden">
        {/* Document Controls Bar */}
        <div className="flex shrink-0 flex-wrap items-center justify-between gap-2 border-b border-slate-200 bg-white px-4 py-2">
          <div className="flex items-center rounded-md bg-slate-100 p-0.5">
            {(
              [
                ['overlay', 'Overlay'],
                ['captured', 'Captured'],
                ['clean', 'Clean'],
                ['split', 'Split'],
              ] as const
            ).map(([m, label]) => (
              <button
                key={m}
                type="button"
                onClick={() => setViewMode(m)}
                className={`whitespace-nowrap rounded px-2.5 py-1 text-xs font-medium transition-colors ${
                  viewMode === m ? 'bg-white text-slate-900 shadow-xs' : 'text-slate-600 hover:text-slate-900'
                }`}
              >
                {label}
              </button>
            ))}
          </div>

          <div className="flex flex-wrap items-center gap-2">
            {viewMode !== 'split' && (
              <div className="flex items-center rounded-md bg-slate-100 p-0.5" aria-label="Document zoom">
                {(
                  [
                    ['fit', 'Fit'],
                    ['100', '100%'],
                    ['150', '150%'],
                  ] as const
                ).map(([z, lbl]) => (
                  <button
                    key={z}
                    type="button"
                    onClick={() => setZoomLevel(z)}
                    className={`whitespace-nowrap rounded px-2 py-1 font-mono text-[11px] font-medium transition-colors ${
                      zoomLevel === z ? 'bg-white text-slate-900 shadow-xs' : 'text-slate-600 hover:text-slate-900'
                    }`}
                  >
                    {lbl}
                  </button>
                ))}
              </div>
            )}

            {pageAnnotation && (
              <button
                type="button"
                onClick={() => onOpenIn3DLab(pageAnnotation, cleanUrl)}
                className="whitespace-nowrap rounded-md border border-slate-300 bg-white px-2.5 py-1 text-xs font-medium text-slate-800 transition-colors hover:bg-slate-50"
              >
                3D Lab
              </button>
            )}
            <button
              type="button"
              disabled={exportingFoundry}
              onClick={() => void handleExportFoundryLines()}
              className="whitespace-nowrap rounded-md bg-blue-700 px-2.5 py-1 text-xs font-semibold text-white transition-colors hover:bg-blue-800 disabled:opacity-50"
            >
              {exportingFoundry ? 'Exporting...' : 'Export to OCR Foundry Lines'}
            </button>
            <div className="flex items-center gap-1">
              <button
                type="button"
                aria-label="Previous page"
                disabled={currentIndex <= 0}
                onClick={() => currentIndex > 0 && onSelectPage(filteredPages[currentIndex - 1].id)}
                className="rounded border border-slate-200 bg-white p-1 text-slate-700 hover:bg-slate-50 disabled:opacity-40"
              >
                <ChevronLeft className="h-3.5 w-3.5" />
              </button>
              <span className="px-1 font-mono text-xs text-slate-600 tabular-nums">
                {currentIndex >= 0 ? `${currentIndex + 1}/${filteredPages.length}` : '—'}
              </span>
              <button
                type="button"
                aria-label="Next page"
                disabled={currentIndex < 0 || currentIndex >= filteredPages.length - 1}
                onClick={() =>
                  currentIndex >= 0 &&
                  currentIndex < filteredPages.length - 1 &&
                  onSelectPage(filteredPages[currentIndex + 1].id)
                }
                className="rounded border border-slate-200 bg-white p-1 text-slate-700 hover:bg-slate-50 disabled:opacity-40"
              >
                <ChevronRight className="h-3.5 w-3.5" />
              </button>
            </div>
          </div>
        </div>

        {/* Interactive Overlay Layer Toggles (only when Debug Overlay active) */}
        {exportStatus && (
          <div
            role="status"
            className={`shrink-0 border-b px-4 py-1.5 text-xs ${
              exportStatus.ok
                ? 'border-emerald-200 bg-emerald-50 text-emerald-900'
                : 'border-rose-200 bg-rose-50 text-rose-900'
            }`}
          >
            {exportStatus.text}
          </div>
        )}
        {viewMode === 'overlay' && (
          <div className="flex shrink-0 flex-wrap items-center gap-x-3.5 gap-y-1.5 border-b border-slate-200 bg-slate-50 px-4 py-1.5 text-xs text-slate-700">
            <span className="font-medium text-slate-500">Overlay layers:</span>
            {(
              [
                ['showLayout', 'Layout Polygons'],
                ['showReadingOrder', 'Reading Order'],
                ['showTableGrid', 'Table Grid'],
                ['showKie', 'KIE Links'],
                ['showLines', 'Text Lines'],
                ['showIgnore', 'Ignore Masks'],
              ] as const
            ).map(([k, label]) => (
              <label key={k} className="inline-flex cursor-pointer items-center gap-1.5 whitespace-nowrap">
                <input
                  type="checkbox"
                  checked={overlays[k]}
                  onChange={() => toggleOverlay(k)}
                  className="h-3.5 w-3.5 rounded border-slate-300 text-blue-700 focus:ring-blue-600"
                />
                <span>{label}</span>
              </label>
            ))}
          </div>
        )}

        {/* Document Canvas Viewport */}
        <div className="flex-1 overflow-auto p-5">
          {pageError && !loadingPage ? (
            <div role="alert" className="mx-auto max-w-lg rounded-lg border border-rose-200 bg-rose-50 p-5 text-center">
              <AlertCircle className="mx-auto h-5 w-5 text-rose-600" />
              <div className="mt-2 text-sm font-semibold text-rose-900">Failed to load page annotations</div>
              <p className="mt-1 text-xs text-rose-800">{pageError}</p>
              {selectedId && (
                <button
                  type="button"
                  onClick={() => onSelectPage(selectedId)}
                  className="mt-3 inline-flex items-center gap-1.5 rounded-md bg-rose-700 px-3 py-1.5 text-xs font-semibold text-white hover:bg-rose-800"
                >
                  <RefreshCw className="h-3.5 w-3.5" />
                  Retry
                </button>
              )}
            </div>
          ) : loadingPage || !pageAnnotation ? (
            <div className="flex h-96 items-center justify-center text-sm text-slate-500">
              Loading document annotations...
            </div>
          ) : viewMode === 'split' ? (
            <div className="mx-auto grid max-w-5xl grid-cols-1 gap-4 md:grid-cols-2">
              <div className="border border-slate-200 bg-white p-3">
                <div className="mb-2 flex items-center justify-between text-xs text-slate-600">
                  <span className="font-semibold text-slate-900">Stage A — Clean Chromium Render</span>
                  <span className="font-mono tabular-nums">
                    {pageAnnotation.clean_width}×{pageAnnotation.clean_height}
                  </span>
                </div>
                <img
                  src={cleanUrl}
                  alt={`${pageAnnotation.id} clean Stage A`}
                  referrerPolicy="no-referrer"
                  className="w-full border border-slate-200"
                />
              </div>
              <div className="border border-slate-200 bg-white p-3">
                <div className="mb-2 flex items-center justify-between text-xs text-slate-600">
                  <span className="font-semibold text-slate-900">
                    Stage B — Captured ({pageAnnotation.capture_mode})
                  </span>
                  <span className="font-mono tabular-nums">
                    err ≤ {(pageAnnotation.quality.max_projection_error_px ?? 0).toFixed(2)} px
                  </span>
                </div>
                <img
                  src={capturedUrl}
                  alt={`${pageAnnotation.id} captured Stage B`}
                  referrerPolicy="no-referrer"
                  className="w-full border border-slate-200"
                />
              </div>
            </div>
          ) : (
            <div
              className={
                zoomLevel === '150'
                  ? 'mx-auto w-[1340px] max-w-none'
                  : zoomLevel === '100'
                    ? 'mx-auto w-[960px] max-w-none'
                    : 'mx-auto max-w-[740px]'
              }
            >
              {/* Metadata strip (zero-pill unboxed typography) */}
              <div className="mb-2.5 flex flex-wrap items-center justify-between gap-2 text-xs text-slate-600">
                <div>
                  <span className="font-mono font-semibold text-slate-900">{pageAnnotation.id}</span>
                  <span aria-hidden="true"> · </span>
                  <span className="font-medium text-slate-800">
                    {TEMPLATE_BY_ID[pageAnnotation.template_id]?.name ?? pageAnnotation.template_id}
                  </span>
                  <span aria-hidden="true"> · </span>
                  <span className="capitalize">{pageAnnotation.language_mode}</span>
                  <span aria-hidden="true"> · </span>
                  <span className="capitalize">{pageAnnotation.capture_mode}</span>
                </div>
                <div className="font-mono tabular-nums">
                  <span>{pageAnnotation.width}×{pageAnnotation.height}</span>
                  <span aria-hidden="true"> · </span>
                  <span>err ≤ {(pageAnnotation.quality.max_projection_error_px ?? 0).toFixed(2)} px</span>
                  <span aria-hidden="true"> · </span>
                  <span>vis {(pageAnnotation.quality.visibility_score * 100).toFixed(0)}%</span>
                </div>
              </div>

              <div className="relative overflow-hidden border border-slate-300 bg-white shadow-sm">
                {imgError ? (
                  <div className="flex h-96 flex-col items-center justify-center bg-slate-50 p-6 text-center text-xs text-slate-500">
                    <AlertCircle className="mb-2 h-5 w-5 text-slate-400" />
                    Preview image could not be loaded for {pageAnnotation.id}.
                  </div>
                ) : (
                  <img
                    src={viewMode === 'clean' ? cleanUrl : capturedUrl}
                    alt={`${pageAnnotation.id} document preview`}
                    referrerPolicy="no-referrer"
                    onError={() => setImgError(true)}
                    className="block h-auto w-full select-none"
                  />
                )}

                {viewMode === 'overlay' && !imgError && (
                  <svg
                    viewBox={`0 0 ${pageAnnotation.width} ${pageAnnotation.height}`}
                    className="pointer-events-none absolute inset-0 h-full w-full"
                    aria-label="Ground truth annotation overlay"
                  >
                    <defs>
                      <marker
                        id="ui-ro-arrow"
                        viewBox="0 0 10 10"
                        refX="8"
                        refY="5"
                        markerWidth="6"
                        markerHeight="6"
                        orient="auto-start-reverse"
                      >
                        <path d="M 0 1 L 10 5 L 0 9 z" fill="#e11d48" />
                      </marker>
                    </defs>

                    {overlays.showLayout &&
                      pageAnnotation.elements.map((el) => {
                        if (el.category === 'watermark') return null;
                        const col = CATEGORY_COLORS[el.category] || '#1d4ed8';
                        const isHov = activeElId === el.id;
                        const pts = el.polygon.map(([x, y]) => `${x},${y}`).join(' ');
                        const lx = Math.max(2, Math.min(pageAnnotation.width - 96, el.bbox[0]));
                        const ly = Math.max(13, el.bbox[1] - 2);
                        const lbl = `${el.reading_order !== null ? `#${el.reading_order + 1} ` : ''}${el.category}`;
                        return (
                          <g key={el.id}>
                            <polygon
                              points={pts}
                              fill={col}
                              fillOpacity={isHov ? 0.28 : 0.09}
                              stroke={col}
                              strokeWidth={isHov ? 2.6 : 1.5}
                              className="pointer-events-auto cursor-pointer transition-opacity"
                              onMouseEnter={() => setHoveredElId(el.id)}
                              onMouseLeave={() => setHoveredElId(null)}
                              onClick={() => setPinnedElId((prev) => (prev === el.id ? null : el.id))}
                            >
                              <title>{`${lbl}${el.text ? `: ${el.text.slice(0, 80)}` : ''}`}</title>
                            </polygon>
                            <rect
                              x={lx}
                              y={ly - 11}
                              width={Math.min(130, lbl.length * 6 + 8)}
                              height={13}
                              rx={2}
                              fill={col}
                              fillOpacity={0.9}
                              className="pointer-events-none"
                            />
                            <text
                              x={lx + 4}
                              y={ly - 1.5}
                              fontSize="9.5"
                              fontFamily="IBM Plex Mono, monospace"
                              fontWeight="600"
                              fill="#ffffff"
                              className="pointer-events-none"
                            >
                              {lbl}
                            </text>
                          </g>
                        );
                      })}

                    {overlays.showTableGrid &&
                      pageAnnotation.tables.map((tbl) =>
                        tbl.cells.map((c) => {
                          const col = c.is_header ? '#d97706' : '#059669';
                          return (
                            <polygon
                              key={c.id}
                              points={c.polygon.map(([x, y]) => `${x},${y}`).join(' ')}
                              fill={col}
                              fillOpacity={c.is_header ? 0.14 : 0.05}
                              stroke={col}
                              strokeWidth={1.1}
                              strokeDasharray={c.row_span > 1 || c.col_span > 1 ? '4 2' : undefined}
                            />
                          );
                        })
                      )}

                    {overlays.showLines &&
                      pageAnnotation.lines.map((ln) => (
                        <polygon
                          key={ln.id}
                          points={ln.polygon.map(([x, y]) => `${x},${y}`).join(' ')}
                          fill="none"
                          stroke="#0284c7"
                          strokeWidth={0.9}
                          strokeOpacity={0.75}
                        />
                      ))}

                    {overlays.showKie && (
                      <g>
                        {pageAnnotation.kie_fields.map((kf) => (
                          <polygon
                            key={kf.id}
                            points={kf.polygon.map(([x, y]) => `${x},${y}`).join(' ')}
                            fill={kf.role === 'key' ? '#7c3aed' : '#db2777'}
                            fillOpacity={0.14}
                            stroke={kf.role === 'key' ? '#7c3aed' : '#db2777'}
                            strokeWidth={1.3}
                          />
                        ))}
                        {pageAnnotation.kie_links.map((lk) => {
                          const k = pageAnnotation.kie_fields.find((f) => f.id === lk.key_id);
                          const v = pageAnnotation.kie_fields.find((f) => f.id === lk.value_id);
                          if (!k || !v) return null;
                          return (
                            <line
                              key={`${lk.key_id}_${lk.value_id}`}
                              x1={k.bbox[0] + k.bbox[2] / 2}
                              y1={k.bbox[1] + k.bbox[3] / 2}
                              x2={v.bbox[0] + v.bbox[2] / 2}
                              y2={v.bbox[1] + v.bbox[3] / 2}
                              stroke="#db2777"
                              strokeWidth={1.5}
                              strokeDasharray="3 2"
                            />
                          );
                        })}
                      </g>
                    )}

                    {overlays.showReadingOrder &&
                      pageAnnotation.reading_order.map((id, idx) => {
                        if (idx >= pageAnnotation.reading_order.length - 1) return null;
                        const a = pageAnnotation.elements.find((e) => e.id === id);
                        const b = pageAnnotation.elements.find((e) => e.id === pageAnnotation.reading_order[idx + 1]);
                        if (!a || !b) return null;
                        return (
                          <line
                            key={`${id}_to_${b.id}`}
                            x1={a.bbox[0] + a.bbox[2] / 2}
                            y1={a.bbox[1] + a.bbox[3] / 2}
                            x2={b.bbox[0] + b.bbox[2] / 2}
                            y2={b.bbox[1] + b.bbox[3] / 2}
                            stroke="#e11d48"
                            strokeWidth={1.6}
                            strokeOpacity={0.76}
                            markerEnd="url(#ui-ro-arrow)"
                          />
                        );
                      })}

                    {overlays.showIgnore &&
                      pageAnnotation.quality.ignore_regions.map((ig) => (
                        <polygon
                          key={ig.id}
                          points={ig.polygon.map(([x, y]) => `${x},${y}`).join(' ')}
                          fill="#ef4444"
                          fillOpacity={0.24}
                          stroke="#b91c1c"
                          strokeWidth={2}
                          strokeDasharray="6 3"
                        />
                      ))}
                  </svg>
                )}
              </div>
            </div>
          )}
        </div>
      </main>

      {/* Right Panel: Structured Ground Truth Inspector */}
      <aside className="flex min-h-0 flex-col border-l border-slate-200 bg-white lg:overflow-hidden">
        <div className="shrink-0 border-b border-slate-200 px-4 pt-3 pb-2">
          <div className="flex items-center justify-between">
            <h2 className="text-sm font-semibold text-slate-900">Ground Truth Inspector</h2>
            {pageAnnotation && (
              <a
                href={`/sample_output/annotations/${pageAnnotation.id}.json`}
                download={`${pageAnnotation.id}.json`}
                className="inline-flex items-center gap-1 text-xs font-medium text-blue-700 hover:underline"
              >
                <Download className="h-3.5 w-3.5" />
                JSON
              </a>
            )}
          </div>

          <div className="mt-2.5 flex flex-wrap gap-1 rounded-md bg-slate-100 p-0.5">
            {(
              [
                ['layout', 'Layout'],
                ['tables', 'Tables'],
                ['reading', 'Order'],
                ['kie', 'KIE'],
                ['markdown', 'Markdown'],
                ['degradations', 'Capture'],
              ] as const
            ).map(([t, label]) => (
              <button
                key={t}
                type="button"
                onClick={() => setGtTab(t)}
                className={`flex-1 whitespace-nowrap rounded px-2 py-1 text-[11px] font-medium transition-colors ${
                  gtTab === t ? 'bg-white text-slate-900 shadow-xs' : 'text-slate-600 hover:text-slate-900'
                }`}
              >
                {label}
              </button>
            ))}
          </div>
        </div>

        <div className="flex-1 overflow-y-auto p-4 text-xs">
          {!pageAnnotation ? (
            <div className="py-10 text-center text-slate-500">Select a page to inspect annotations.</div>
          ) : gtTab === 'layout' ? (
            <div>
              <div className="mb-3 grid grid-cols-3 gap-2 border-b border-slate-200 pb-3 text-center">
                <div>
                  <div className="font-mono text-base font-semibold text-slate-900 tabular-nums">
                    {pageAnnotation.elements.length}
                  </div>
                  <div className="text-[11px] text-slate-500">Elements</div>
                </div>
                <div>
                  <div className="font-mono text-base font-semibold text-slate-900 tabular-nums">
                    {pageAnnotation.lines.length}
                  </div>
                  <div className="text-[11px] text-slate-500">Text Lines</div>
                </div>
                <div>
                  <div className="font-mono text-base font-semibold text-slate-900 tabular-nums">
                    {pageAnnotation.words.length}
                  </div>
                  <div className="text-[11px] text-slate-500">Words</div>
                </div>
              </div>

              <div className="space-y-1.5">
                {pageAnnotation.elements.map((el) => {
                  const active = activeElId === el.id;
                  return (
                    <button
                      key={el.id}
                      type="button"
                      onMouseEnter={() => setHoveredElId(el.id)}
                      onMouseLeave={() => setHoveredElId(null)}
                      onFocus={() => setHoveredElId(el.id)}
                      onBlur={() => setHoveredElId(null)}
                      onClick={() => setPinnedElId((prev) => (prev === el.id ? null : el.id))}
                      aria-pressed={pinnedElId === el.id}
                      className={`block w-full rounded border p-2 text-left transition-colors focus:outline-none focus:ring-2 focus:ring-blue-600/40 ${
                        active
                          ? 'border-blue-500 bg-blue-50/40'
                          : 'border-slate-200 bg-white hover:border-slate-300'
                      }`}
                    >
                      <div className="flex items-center justify-between gap-2">
                        <span className="font-mono font-semibold text-slate-900">
                          {el.reading_order !== null ? `#${el.reading_order + 1} ` : ''}
                          {el.category}
                        </span>
                        <span className="font-mono text-[11px] text-slate-500 tabular-nums">
                          {el.language} · col {el.column_index} · [{el.bbox.map((n) => Math.round(n)).join(', ')}]
                        </span>
                      </div>
                      {el.text && (
                        <p className="mt-1 line-clamp-2 text-[11.5px] leading-relaxed text-slate-700">
                          {el.text}
                        </p>
                      )}
                    </button>
                  );
                })}
              </div>
            </div>
          ) : gtTab === 'tables' ? (
            pageAnnotation.tables.length === 0 ? (
              <div className="py-10 text-center text-slate-500">
                <TableIcon className="mx-auto mb-2 h-5 w-5 text-slate-400" />
                This page template has no tables. Select an invoice, transcript, schedule, or nested matrix page.
              </div>
            ) : (
              <div className="space-y-4">
                {pageAnnotation.tables.length > 1 && (
                  <div className="flex gap-1">
                    {pageAnnotation.tables.map((t, idx) => (
                      <button
                        key={t.id}
                        type="button"
                        onClick={() => setSelectedTableIdx(idx)}
                        className={`rounded border px-2.5 py-1 text-xs font-medium ${
                          selectedTableIdx === idx
                            ? 'border-blue-600 bg-blue-50 text-blue-800'
                            : 'border-slate-200 text-slate-700'
                        }`}
                      >
                        Table {idx + 1}
                      </button>
                    ))}
                  </div>
                )}

                {activeTable && (
                  <>
                    <div className="text-[11px] text-slate-600 tabular-nums">
                      <span>{activeTable.n_rows} rows × {activeTable.n_cols} cols</span>
                      <span aria-hidden="true"> · </span>
                      <span>{activeTable.cells.length} cells</span>
                      <span aria-hidden="true"> · </span>
                      <span>{activeTable.borderless ? 'Borderless' : 'Ruled grid'}</span>
                    </div>

                    {activeTable.crop_path && !cropImgError && (
                      <div>
                        <div className="mb-1 font-medium text-slate-700">Cropped Captured Table</div>
                        <img
                          src={`/sample_output/${activeTable.crop_path}`}
                          alt="Cropped table"
                          referrerPolicy="no-referrer"
                          onError={() => setCropImgError(true)}
                          className="max-h-48 w-full border border-slate-200 object-contain bg-slate-50"
                        />
                      </div>
                    )}

                    <div>
                      <div className="mb-1 font-medium text-slate-700">Reconstructed Table (Cell-for-Cell)</div>
                      <TableGridPreview
                        table={activeTable}
                        className="border border-slate-200 p-1.5"
                      />
                    </div>

                    <div>
                      <div className="mb-1 font-medium text-slate-700">OTSL Sequence (PubTabNet / FinTabNet)</div>
                      <pre className="overflow-x-auto rounded border border-slate-200 bg-slate-50 p-2 font-mono text-[11px] leading-relaxed text-slate-800 whitespace-pre-wrap">
                        {activeTable.otsl.join(' ')}
                      </pre>
                    </div>

                    <div>
                      <div className="mb-1 font-medium text-slate-700">Markdown Table</div>
                      <pre className="overflow-x-auto rounded border border-slate-200 bg-slate-50 p-2 font-mono text-[11px] text-slate-800">
                        {activeTable.markdown}
                      </pre>
                    </div>
                  </>
                )}
              </div>
            )
          ) : gtTab === 'reading' ? (
            <div className="space-y-1.5">
              <div className="mb-2 text-[11px] text-slate-500">
                Global reading sequence ({pageAnnotation.reading_order.length} elements) with parent → child hierarchy.
              </div>
              {pageAnnotation.reading_order.map((id, idx) => {
                const el = pageAnnotation.elements.find((e) => e.id === id);
                if (!el) return null;
                const active = activeElId === id;
                return (
                  <button
                    key={id}
                    type="button"
                    onMouseEnter={() => setHoveredElId(id)}
                    onMouseLeave={() => setHoveredElId(null)}
                    onFocus={() => setHoveredElId(id)}
                    onBlur={() => setHoveredElId(null)}
                    onClick={() => setPinnedElId((prev) => (prev === id ? null : id))}
                    aria-pressed={pinnedElId === id}
                    className={`block w-full rounded border p-2 text-left transition-colors focus:outline-none focus:ring-2 focus:ring-blue-600/40 ${
                      active
                        ? 'border-blue-500 bg-blue-50/40'
                        : el.parent_id
                          ? 'ml-4 border-slate-200 bg-slate-50/70 hover:border-slate-300'
                          : 'border-slate-200 bg-white hover:border-slate-300'
                    }`}
                  >
                    <div className="flex items-center justify-between gap-2">
                      <span className="font-mono font-semibold text-slate-900">
                        {idx + 1}. {el.category}
                      </span>
                      <span className="font-mono text-[10.5px] text-slate-500">
                        col {el.column_index}
                        {el.parent_id ? ` ← ${el.parent_id}` : ''}
                      </span>
                    </div>
                    {el.text && <div className="mt-0.5 line-clamp-2 text-slate-700">{el.text}</div>}
                  </button>
                );
              })}
            </div>
          ) : gtTab === 'kie' ? (
            pageAnnotation.kie_links.length === 0 ? (
              <div className="py-10 text-center text-slate-500">
                <Link2 className="mx-auto mb-2 h-5 w-5 text-slate-400" />
                No key-value KIE pairs on this template. Inspect an invoice, receipt, form, letter, or statement.
              </div>
            ) : (
              <div className="space-y-2">
                <div className="text-[11px] text-slate-500">
                  {pageAnnotation.kie_links.length} key → value entity links extracted from DOM.
                </div>
                {pageAnnotation.kie_links.map((lk) => (
                  <div key={`${lk.key_id}_${lk.value_id}`} className="rounded border border-slate-200 p-2.5">
                    <div className="flex items-center justify-between text-[11px] text-slate-500">
                      <span className="font-mono font-semibold text-blue-800">{lk.entity_type}</span>
                      <span className="font-mono">{lk.key_id} → {lk.value_id}</span>
                    </div>
                    <div className="mt-1 flex items-baseline gap-1.5 text-slate-900">
                      <span className="font-medium text-slate-600">{lk.key_text}</span>
                      <ArrowRight className="h-3 w-3 shrink-0 text-slate-400" />
                      <span className="font-semibold">{lk.value_text}</span>
                    </div>
                  </div>
                ))}
              </div>
            )
          ) : gtTab === 'markdown' ? (
            <div className="space-y-3">
              <div className="text-[11px] text-slate-500">
                Full-page Markdown parse target in reading order (for VLM end-to-end training).
              </div>
              <pre className="max-h-[65vh] overflow-auto rounded border border-slate-200 bg-slate-50 p-3 font-mono text-[11px] leading-relaxed text-slate-800 whitespace-pre-wrap">
                {pageAnnotation.markdown}
              </pre>
            </div>
          ) : (
            <div className="space-y-3">
              <div className="grid grid-cols-2 gap-2 border-b border-slate-200 pb-3 text-[11px] tabular-nums">
                <div>
                  <span className="text-slate-500">Capture Mode:</span>{' '}
                  <strong className="capitalize text-slate-900">{pageAnnotation.capture_mode}</strong>
                </div>
                <div>
                  <span className="text-slate-500">Effective DPI:</span>{' '}
                  <strong className="font-mono text-slate-900">{pageAnnotation.quality.dpi_effective}</strong>
                </div>
                <div>
                  <span className="text-slate-500">Skew / Roll:</span>{' '}
                  <strong className="font-mono text-slate-900">{pageAnnotation.quality.skew_angle_deg}°</strong>
                </div>
                <div>
                  <span className="text-slate-500">Blur Level:</span>{' '}
                  <strong className="font-mono text-slate-900">{pageAnnotation.quality.blur_level}</strong>
                </div>
                <div>
                  <span className="text-slate-500">Visibility:</span>{' '}
                  <strong className="font-mono text-slate-900">
                    {(pageAnnotation.quality.visibility_score * 100).toFixed(1)}%
                  </strong>
                </div>
                <div>
                  <span className="text-slate-500">Max Poly Err:</span>{' '}
                  <strong className="font-mono text-emerald-700">
                    {(pageAnnotation.quality.max_projection_error_px ?? 0).toFixed(2)} px
                  </strong>
                </div>
              </div>

              <div>
                <div className="mb-1.5 font-medium text-slate-700">Fonts Used (OFL)</div>
                <div className="text-slate-600">{pageAnnotation.fonts_used.join(' · ')}</div>
              </div>

              <div>
                <div className="mb-1.5 font-medium text-slate-700">
                  Applied Degradations ({pageAnnotation.degradations.length})
                </div>
                {pageAnnotation.degradations.length === 0 ? (
                  <div className="text-slate-500">Clean digital render (no capture degradations).</div>
                ) : (
                  <div className="space-y-1.5">
                    {pageAnnotation.degradations.map((deg, idx) => (
                      <div key={`${deg.type}_${idx}`} className="rounded border border-slate-200 p-2">
                        <div className="font-mono font-semibold text-slate-900">{deg.type}</div>
                        <div className="mt-0.5 font-mono text-[10.5px] text-slate-600">
                          {Object.entries(deg.params)
                            .map(([k, v]) => `${k}=${v}`)
                            .join(' · ')}
                        </div>
                      </div>
                    ))}
                  </div>
                )}
              </div>

              {pageAnnotation.quality.ignore_regions.length > 0 && (
                <div>
                  <div className="mb-1 font-medium text-rose-700">Ignore / Occluded Regions</div>
                  {pageAnnotation.quality.ignore_regions.map((ig) => (
                    <div key={ig.id} className="rounded border border-rose-200 bg-rose-50/50 p-2 font-mono text-[11px]">
                      {ig.reason} · [{ig.bbox.map((n) => Math.round(n)).join(', ')}]
                    </div>
                  ))}
                </div>
              )}
            </div>
          )}
        </div>
      </aside>
    </div>
  );
};
