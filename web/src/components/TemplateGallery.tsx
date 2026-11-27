import React, { useMemo, useState } from 'react';
import { Box, Eye, Search, X } from 'lucide-react';
import { TEMPLATE_CATALOG } from '../synth/templates';
import { DatasetMetadata } from '../synth/types';

interface TemplateGalleryProps {
  metadata: DatasetMetadata | null;
  loading?: boolean;
  error?: string | null;
  onRetry?: () => void;
  selectedId: string | null;
  onInspectPage: (id: string) => void;
  onOpenPageIn3DLab: (id: string) => void;
}

type PreviewLayer = 'captured' | 'clean' | 'overlay';
type TemplateEntry = (typeof TEMPLATE_CATALOG)[number];

const TEMPLATE_BY_ID: Record<string, TemplateEntry> = Object.fromEntries(
  TEMPLATE_CATALOG.map((t) => [t.id, t])
);

const CATEGORY_ORDER = Array.from(new Set(TEMPLATE_CATALOG.map((t) => t.category)));

function formatCategory(cat: string): string {
  return cat
    .split('_')
    .map((w) => w.charAt(0).toUpperCase() + w.slice(1))
    .join(' ');
}

export const TemplateGallery: React.FC<TemplateGalleryProps> = ({
  metadata,
  loading = false,
  error = null,
  onRetry,
  selectedId,
  onInspectPage,
  onOpenPageIn3DLab,
}) => {
  const [search, setSearch] = useState('');
  const [categoryFilter, setCategoryFilter] = useState<string>('all');
  const [captureFilter, setCaptureFilter] = useState<'all' | 'photo' | 'scan' | 'clean'>('all');
  const [langFilter, setLangFilter] = useState<'all' | 'khmer' | 'english' | 'mixed'>('all');
  const [previewLayer, setPreviewLayer] = useState<PreviewLayer>('captured');
  const [brokenImages, setBrokenImages] = useState<Record<string, boolean>>({});

  const enrichedPages = useMemo(() => {
    if (!metadata) return [];
    return metadata.pages.map((p) => {
      const spec = TEMPLATE_BY_ID[p.template_id];
      return {
        ...p,
        templateName: spec?.name ?? p.template_id.replace(/_/g, ' '),
        category: spec?.category ?? p.document_type,
        orientation: spec?.orientation ?? 'portrait',
        columns: spec?.columns ?? 1,
        difficultCases: spec?.difficultCases ?? [],
      };
    });
  }, [metadata]);

  const categoryCounts = useMemo(() => {
    const counts: Record<string, number> = {};
    for (const p of enrichedPages) {
      counts[p.category] = (counts[p.category] || 0) + 1;
    }
    return counts;
  }, [enrichedPages]);

  const filteredPages = useMemo(() => {
    const q = search.trim().toLowerCase();
    return enrichedPages.filter((p) => {
      if (categoryFilter !== 'all' && p.category !== categoryFilter) return false;
      if (captureFilter !== 'all' && p.capture_mode !== captureFilter) return false;
      if (langFilter !== 'all' && p.language_mode !== langFilter) return false;
      if (
        q &&
        !p.id.toLowerCase().includes(q) &&
        !p.template_id.toLowerCase().includes(q) &&
        !p.templateName.toLowerCase().includes(q) &&
        !p.category.toLowerCase().includes(q) &&
        !p.document_type.toLowerCase().includes(q)
      ) {
        return false;
      }
      return true;
    });
  }, [enrichedPages, search, categoryFilter, captureFilter, langFilter]);

  const hasFilters =
    search.trim().length > 0 ||
    categoryFilter !== 'all' ||
    captureFilter !== 'all' ||
    langFilter !== 'all';

  if (error && !metadata) {
    return (
      <div className="mx-auto max-w-4xl px-6 py-16 text-center">
        <h1 className="font-display text-xl font-bold text-slate-900">
          Could Not Load Dataset Samples
        </h1>
        <p className="mt-2 text-sm text-rose-700">{error}</p>
        {onRetry && (
          <button
            type="button"
            onClick={onRetry}
            className="mt-4 rounded-md bg-blue-700 px-4 py-2 text-xs font-semibold text-white hover:bg-blue-800"
          >
            Retry Loading Dataset
          </button>
        )}
      </div>
    );
  }

  if (loading && !metadata) {
    return (
      <div className="mx-auto max-w-4xl px-6 py-16 text-center text-sm text-slate-500">
        Loading template gallery...
      </div>
    );
  }

  if (!metadata) {
    return (
      <div className="mx-auto max-w-4xl px-6 py-16 text-center">
        <h1 className="font-display text-xl font-bold text-slate-900">
          Template Samples Not Yet Generated
        </h1>
        <p className="mt-2 text-sm text-slate-600">
          Run <code className="font-mono">npm run generate -- --count {TEMPLATE_CATALOG.length} --seed 42</code> to
          build one sample for every template.
        </p>
      </div>
    );
  }

  return (
    <div className="flex min-h-screen flex-col">
      {/* Desktop Sticky Top Filter & View Toolbar (non-sticky on mobile to keep mobile chrome compact) */}
      <div className="border-b border-slate-200 bg-white px-6 py-4 lg:sticky lg:top-0 lg:z-20 lg:bg-white/95 lg:backdrop-blur-xs">
        <div className="flex flex-wrap items-baseline justify-between gap-4">
          <div>
            <h1 className="font-display text-lg font-bold tracking-tight text-slate-900">
              Template Sample Gallery
            </h1>
            <p className="mt-0.5 text-xs text-slate-500">
              One deterministic sample per template across all {TEMPLATE_CATALOG.length} layouts — click any card to inspect exact DOM ground truth or launch in 3D Capture Lab.
            </p>
          </div>

          <div className="flex flex-wrap items-center gap-3 text-xs text-slate-600 tabular-nums">
            <span>
              <strong className="font-mono text-slate-900">{filteredPages.length}</strong> of{' '}
              <strong className="font-mono text-slate-900">{metadata.count}</strong> samples
            </span>
            <span aria-hidden="true" className="text-slate-300">|</span>
            <span>
              <strong className="font-mono text-slate-900">{metadata.templates_used.length}/{TEMPLATE_CATALOG.length}</strong> templates
            </span>
            <span aria-hidden="true" className="text-slate-300">|</span>
            <span className="font-mono text-slate-500">seed {metadata.seed}</span>
          </div>
        </div>

        {/* Filter Controls Row */}
        <div className="mt-3.5 flex flex-wrap items-center gap-2.5">
          <div className="relative min-w-[210px] flex-1 max-w-xs">
            <Search className="pointer-events-none absolute top-2.5 left-2.5 h-3.5 w-3.5 text-slate-400" />
            <input
              type="search"
              value={search}
              onChange={(e) => setSearch(e.target.value)}
              placeholder="Search template name, category, ID..."
              aria-label="Search template gallery"
              className="w-full rounded-md border border-slate-300 bg-white py-1.5 pr-3 pl-8 text-xs text-slate-900 placeholder:text-slate-400 focus:border-blue-600 focus:outline-none"
            />
          </div>

          <select
            value={categoryFilter}
            onChange={(e) => setCategoryFilter(e.target.value)}
            aria-label="Filter by template category"
            className="rounded-md border border-slate-300 bg-white px-2.5 py-1.5 text-xs text-slate-900 focus:border-blue-600 focus:outline-none"
          >
            <option value="all">All Categories ({CATEGORY_ORDER.length})</option>
            {CATEGORY_ORDER.map((cat) => (
              <option key={cat} value={cat}>
                {formatCategory(cat)} ({categoryCounts[cat] ?? 0})
              </option>
            ))}
          </select>

          <div className="flex items-center rounded-md bg-slate-100 p-0.5">
            {(['all', 'photo', 'scan', 'clean'] as const).map((m) => (
              <button
                key={m}
                type="button"
                onClick={() => setCaptureFilter(m)}
                className={`whitespace-nowrap rounded px-2.5 py-1 text-[11px] font-medium capitalize transition-colors ${
                  captureFilter === m
                    ? 'bg-white text-slate-900 shadow-xs'
                    : 'text-slate-600 hover:text-slate-900'
                }`}
              >
                {m === 'photo' ? '3D Photo' : m}
              </button>
            ))}
          </div>

          <div className="flex items-center rounded-md bg-slate-100 p-0.5">
            {(['all', 'khmer', 'english', 'mixed'] as const).map((l) => (
              <button
                key={l}
                type="button"
                onClick={() => setLangFilter(l)}
                className={`whitespace-nowrap rounded px-2 py-1 text-[11px] font-medium capitalize transition-colors ${
                  langFilter === l
                    ? 'bg-white text-slate-900 shadow-xs'
                    : 'text-slate-600 hover:text-slate-900'
                }`}
              >
                {l}
              </button>
            ))}
          </div>

          <div className="ml-auto flex items-center gap-1.5">
            <span className="text-[11px] font-medium text-slate-500">Preview:</span>
            <div className="flex items-center rounded-md bg-slate-100 p-0.5">
              {(
                [
                  ['captured', 'Captured'],
                  ['clean', 'Stage A Clean'],
                  ['overlay', 'Overlay'],
                ] as const
              ).map(([layer, lbl]) => (
                <button
                  key={layer}
                  type="button"
                  onClick={() => setPreviewLayer(layer)}
                  className={`whitespace-nowrap rounded px-2.5 py-1 text-[11px] font-medium transition-colors ${
                    previewLayer === layer
                      ? 'bg-white text-slate-900 shadow-xs'
                      : 'text-slate-600 hover:text-slate-900'
                  }`}
                >
                  {lbl}
                </button>
              ))}
            </div>

            {hasFilters && (
              <button
                type="button"
                onClick={() => {
                  setSearch('');
                  setCategoryFilter('all');
                  setCaptureFilter('all');
                  setLangFilter('all');
                }}
                className="inline-flex items-center gap-1 rounded-md border border-slate-300 bg-white px-2 py-1 text-[11px] font-medium text-slate-700 hover:bg-slate-50"
              >
                <X className="h-3 w-3" />
                Reset
              </button>
            )}
          </div>
        </div>
      </div>

      {/* Main Gallery Grid */}
      <main className="flex-1 px-6 py-5">
        {filteredPages.length === 0 ? (
          <div className="rounded-lg border border-slate-200 bg-white py-16 text-center">
            <p className="text-sm font-medium text-slate-800">No template samples match the current filters.</p>
            <p className="mt-1 text-xs text-slate-500">
              Try clearing the search query or selecting All Categories.
            </p>
          </div>
        ) : (
          <div className="grid grid-cols-1 gap-4 sm:grid-cols-2 xl:grid-cols-3 2xl:grid-cols-4">
            {filteredPages.map((p) => {
              const imgPath =
                previewLayer === 'clean'
                  ? p.clean_image
                  : previewLayer === 'overlay' && p.overlay_image
                    ? p.overlay_image
                    : p.captured_image;
              const isSelected = p.id === selectedId;

              return (
                <article
                  key={p.id}
                  className={`group flex flex-col overflow-hidden rounded-lg border bg-white transition-colors ${
                    isSelected
                      ? 'border-blue-600 ring-1 ring-blue-600/20'
                      : 'border-slate-200 hover:border-slate-300'
                  }`}
                >
                  {/* Thumbnail Stage */}
                  <button
                    type="button"
                    onClick={() => onInspectPage(p.id)}
                    aria-label={`Inspect ${p.templateName} (${p.id})`}
                    className="relative flex h-56 w-full items-center justify-center overflow-hidden border-b border-slate-200 bg-slate-100/90 p-2.5 text-left"
                  >
                    {brokenImages[`${p.id}_${previewLayer}`] ? (
                      <div className="flex h-full w-full items-center justify-center rounded border border-dashed border-slate-300 bg-white text-xs text-slate-500">
                        Preview unavailable ({p.id})
                      </div>
                    ) : (
                      <img
                        src={`/sample_output/${imgPath}`}
                        alt={`${p.templateName} (${p.capture_mode}, ${p.language_mode})`}
                        loading="lazy"
                        referrerPolicy="no-referrer"
                        onError={() =>
                          setBrokenImages((prev) => ({ ...prev, [`${p.id}_${previewLayer}`]: true }))
                        }
                        className="max-h-full max-w-full border border-slate-200/80 bg-white object-contain shadow-xs transition-transform duration-150 group-hover:scale-[1.015]"
                      />
                    )}
                  </button>

                  {/* Card Details */}
                  <div className="flex flex-1 flex-col p-3.5">
                    <div className="flex items-center justify-between gap-2 text-[11px]">
                      <span className="font-mono font-semibold text-blue-800">{p.id}</span>
                      <span className="capitalize text-slate-500">
                        {p.capture_mode === 'photo' ? '3D Photo' : p.capture_mode} · {p.language_mode}
                      </span>
                    </div>

                    <h2
                      title={p.templateName}
                      className="mt-1 truncate text-[13px] font-semibold text-slate-900"
                    >
                      {p.templateName}
                    </h2>

                    <div className="mt-0.5 flex items-center justify-between gap-2 text-[11px] text-slate-500">
                      <span className="truncate">{formatCategory(p.category)}</span>
                      <span className="shrink-0 font-mono text-[10.5px] text-slate-400">
                        {p.orientation}
                      </span>
                    </div>

                    <div className="mt-2.5 flex flex-wrap items-center gap-x-2 gap-y-0.5 font-mono text-[10.5px] text-slate-500 tabular-nums">
                      <span>{p.element_count} els</span>
                      <span aria-hidden="true">·</span>
                      <span>{p.line_count} ln</span>
                      {p.table_count > 0 && (
                        <>
                          <span aria-hidden="true">·</span>
                          <span>{p.table_count} tbl</span>
                        </>
                      )}
                      {p.kie_link_count > 0 && (
                        <>
                          <span aria-hidden="true">·</span>
                          <span>{p.kie_link_count} KIE</span>
                        </>
                      )}
                      <span aria-hidden="true">·</span>
                      <span className="text-emerald-700">
                        err {p.max_projection_error_px.toFixed(2)}px
                      </span>
                    </div>

                    {/* Footer Actions */}
                    <div className="mt-3 flex items-center gap-2 border-t border-slate-100 pt-2.5">
                      <button
                        type="button"
                        onClick={() => onInspectPage(p.id)}
                        className="inline-flex flex-1 items-center justify-center gap-1.5 rounded-md border border-slate-300 bg-white px-2.5 py-1.5 text-xs font-medium text-slate-800 transition-colors hover:bg-slate-50"
                      >
                        <Eye className="h-3.5 w-3.5 text-slate-500" />
                        Inspect GT
                      </button>
                      <button
                        type="button"
                        onClick={() => onOpenPageIn3DLab(p.id)}
                        className="inline-flex items-center justify-center gap-1.5 rounded-md border border-slate-200 bg-slate-50 px-2.5 py-1.5 text-xs font-medium text-slate-700 transition-colors hover:border-slate-300 hover:bg-slate-100"
                      >
                        <Box className="h-3.5 w-3.5 text-slate-500" />
                        3D Lab
                      </button>
                    </div>
                  </div>
                </article>
              );
            })}
          </div>
        )}
      </main>
    </div>
  );
};
