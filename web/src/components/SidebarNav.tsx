import React from 'react';
import {
  Aperture,
  BookOpen,
  Box,
  Database,
  FileSearch,
  LayoutGrid,
  LayoutTemplate,
  Plus,
  SlidersHorizontal,
  Type,
} from 'lucide-react';
import { CapabilitiesResponse } from '../foundry/types';
import { FONT_CATALOG } from '../synth/fonts';
import { TEMPLATE_CATALOG } from '../synth/templates';
import { DatasetMetadata, KhmerSelfTestReport } from '../synth/types';

export type StudioView =
  | 'foundry-line'
  | 'foundry-layout'
  | 'foundry-eval'
  | 'gallery'
  | 'dataset'
  | 'capture3d'
  | 'spectrify'
  | 'synthesize'
  | 'catalog';

interface SidebarNavProps {
  activeView: StudioView;
  onNavigate: (view: StudioView) => void;
  capabilities: CapabilitiesResponse | null;
  metadata: DatasetMetadata | null;
  selfTest: KhmerSelfTestReport | null;
  selectedId: string | null;
}

const FOUNDRY_ITEMS: Array<{
  id: StudioView;
  label: string;
  shortLabel: string;
  icon: React.ComponentType<{ className?: string }>;
}> = [
  { id: 'foundry-line', label: 'Line & Verify Lab', shortLabel: 'Line Lab', icon: Type },
  { id: 'foundry-layout', label: 'Layout Composer', shortLabel: 'Layout', icon: LayoutTemplate },
  { id: 'foundry-eval', label: 'LMDB & Eval Suite', shortLabel: 'Eval/LMDB', icon: Database },
];

const DOC_SYNTH_ITEMS: Array<{
  id: StudioView;
  label: string;
  shortLabel: string;
  icon: React.ComponentType<{ className?: string }>;
}> = [
  { id: 'gallery', label: 'Template Gallery', shortLabel: 'Gallery', icon: LayoutGrid },
  { id: 'dataset', label: 'Dataset Inspector', shortLabel: 'Inspector', icon: FileSearch },
  { id: 'capture3d', label: '3D Capture Lab', shortLabel: '3D Lab', icon: Box },
  { id: 'spectrify', label: 'Spectrify Optics', shortLabel: 'Spectrify', icon: Aperture },
  { id: 'synthesize', label: 'Live Synthesize', shortLabel: 'Synthesize', icon: SlidersHorizontal },
];

const REFERENCE_ITEMS: Array<{
  id: StudioView;
  label: string;
  shortLabel: string;
  icon: React.ComponentType<{ className?: string }>;
}> = [{ id: 'catalog', label: 'Catalog & CLI', shortLabel: 'Catalog', icon: BookOpen }];

export const SidebarNav: React.FC<SidebarNavProps> = ({
  activeView,
  onNavigate,
  capabilities,
  metadata,
  selfTest,
  selectedId,
}) => {
  const totalTemplates = TEMPLATE_CATALOG.length;
  const coveredTemplates = metadata?.templates_used.length ?? 0;
  const totalPages = metadata?.count ?? 0;
  const shapingPassed = selfTest?.passed ?? false;
  const shapingTotal = selfTest?.clusters.length ?? 0;
  const version = capabilities?.version ?? '0.2.2';
  const docSynthAvailable = capabilities?.doc_synth?.available ?? true;

  const renderNavItem = (item: {
    id: StudioView;
    label: string;
    shortLabel: string;
    icon: React.ComponentType<{ className?: string }>;
  }) => {
    const Icon = item.icon;
    const active = activeView === item.id;
    const trailing =
      item.id === 'foundry-line'
        ? '46'
        : item.id === 'gallery' && totalPages > 0
          ? String(totalPages)
          : item.id === 'dataset' && selectedId
            ? selectedId.replace('doc_', '#')
            : item.id === 'spectrify'
              ? '31λ'
              : item.id === 'catalog'
                ? String(totalTemplates)
                : null;

    return (
      <button
        key={item.id}
        type="button"
        aria-current={active ? 'page' : undefined}
        onClick={() => onNavigate(item.id)}
        className={`flex w-full items-center justify-between gap-2 rounded-md px-2.5 py-2 text-[13px] transition-colors ${
          active
            ? 'bg-blue-50 font-semibold text-blue-900'
            : 'font-medium text-slate-600 hover:bg-slate-50 hover:text-slate-900'
        }`}
      >
        <span className="flex items-center gap-2.5 truncate">
          <Icon className={`h-4 w-4 shrink-0 ${active ? 'text-blue-700' : 'text-slate-400'}`} />
          <span className="truncate">{item.label}</span>
        </span>
        {trailing && (
          <span
            className={`font-mono text-[11px] tabular-nums ${
              active ? 'text-blue-700' : 'text-slate-400'
            }`}
          >
            {trailing}
          </span>
        )}
      </button>
    );
  };

  return (
    <>
      {/* Mobile Compact Navigation Bar (< lg) */}
      <header className="sticky top-0 z-30 border-b border-slate-200 bg-white lg:hidden">
        <div className="flex items-center justify-between gap-3 px-4 py-2.5">
          <button
            type="button"
            onClick={() => onNavigate('foundry-line')}
            className="flex items-center gap-2 text-left"
          >
            <span className="flex h-7 w-7 items-center justify-center rounded bg-slate-900 text-white">
              <svg viewBox="0 0 20 20" className="h-4 w-4" fill="none" aria-hidden="true">
                <rect x="3" y="2.5" width="14" height="15" rx="1.5" stroke="currentColor" strokeWidth="1.6" />
                <line x1="6" y1="6.5" x2="14" y2="6.5" stroke="currentColor" strokeWidth="1.5" />
                <line x1="6" y1="10" x2="11" y2="10" stroke="currentColor" strokeWidth="1.5" />
                <rect x="6" y="12.5" width="8" height="2.5" stroke="#60a5fa" strokeWidth="1.3" />
              </svg>
            </span>
            <span className="font-display text-sm font-bold tracking-tight text-slate-900">
              OCR Foundry Studio
            </span>
          </button>

          <button
            type="button"
            onClick={() => onNavigate('synthesize')}
            className="inline-flex items-center gap-1 rounded-md bg-blue-700 px-2.5 py-1.5 text-xs font-semibold text-white"
          >
            <Plus className="h-3.5 w-3.5" />
            Synthesize
          </button>
        </div>

        <nav
          aria-label="Mobile workspace navigation"
          className="flex items-center gap-1 overflow-x-auto border-t border-slate-100 px-3 py-1.5"
        >
          {[...FOUNDRY_ITEMS, ...DOC_SYNTH_ITEMS, ...REFERENCE_ITEMS].map((item) => {
            const Icon = item.icon;
            const active = activeView === item.id;
            return (
              <button
                key={item.id}
                type="button"
                aria-current={active ? 'page' : undefined}
                onClick={() => onNavigate(item.id)}
                className={`inline-flex shrink-0 items-center gap-1.5 rounded-md px-2.5 py-1.5 text-xs font-medium transition-colors ${
                  active
                    ? 'bg-blue-50 text-blue-800'
                    : 'text-slate-600 hover:bg-slate-100 hover:text-slate-900'
                }`}
              >
                <Icon className="h-3.5 w-3.5" />
                {item.shortLabel}
              </button>
            );
          })}
        </nav>
      </header>

      {/* Desktop Fixed Vertical Navigation Rail (lg+) */}
      <aside className="hidden w-[240px] shrink-0 border-r border-slate-200 bg-white lg:sticky lg:top-0 lg:flex lg:h-screen lg:flex-col">
        {/* Brand Block */}
        <div className="border-b border-slate-200 px-4 py-4">
          <button
            type="button"
            onClick={() => onNavigate('foundry-line')}
            className="flex w-full items-center gap-2.5 text-left"
          >
            <span className="flex h-8 w-8 shrink-0 items-center justify-center rounded-md bg-slate-900 text-white">
              <svg viewBox="0 0 20 20" className="h-4 w-4" fill="none" aria-hidden="true">
                <rect x="3" y="2.5" width="14" height="15" rx="1.5" stroke="currentColor" strokeWidth="1.6" />
                <line x1="6" y1="6.5" x2="14" y2="6.5" stroke="currentColor" strokeWidth="1.5" />
                <line x1="6" y1="10" x2="11" y2="10" stroke="currentColor" strokeWidth="1.5" />
                <rect x="6" y="12.5" width="8" height="2.5" stroke="#60a5fa" strokeWidth="1.3" />
              </svg>
            </span>
            <div className="min-w-0">
              <div className="font-display truncate text-[15px] font-bold tracking-tight text-slate-900">
                OCR Foundry
              </div>
              <div className="truncate font-mono text-[11px] text-slate-500">
                Studio v{version}
              </div>
            </div>
          </button>

          <button
            type="button"
            onClick={() => onNavigate('synthesize')}
            className="mt-3.5 flex w-full items-center justify-center gap-1.5 rounded-md bg-blue-700 px-3 py-2 text-xs font-semibold text-white transition-colors hover:bg-blue-800"
          >
            <Plus className="h-3.5 w-3.5" />
            Synthesize Page
          </button>
        </div>

        {/* Vertical Primary Navigation */}
        <nav aria-label="Primary vertical navigation" className="flex-1 overflow-y-auto px-2.5 py-4">
          <div className="px-2.5 text-[11px] font-medium text-slate-400">OCR Foundry</div>
          <div className="mt-1.5 space-y-0.5">{FOUNDRY_ITEMS.map(renderNavItem)}</div>

          <div className="mt-5 flex items-center justify-between px-2.5 text-[11px] font-medium text-slate-400">
            <span>Doc-Synth &amp; Optics</span>
            {!docSynthAvailable && (
              <span
                title={capabilities?.doc_synth?.reason || 'Doc-Synth worker unavailable'}
                className="rounded bg-amber-100 px-1.5 py-0.5 font-mono text-[9.5px] text-amber-800"
              >
                offline
              </span>
            )}
          </div>
          <div className="mt-1.5 space-y-0.5">{DOC_SYNTH_ITEMS.map(renderNavItem)}</div>

          <div className="mt-5 px-2.5 text-[11px] font-medium text-slate-400">Reference</div>
          <div className="mt-1.5 space-y-0.5">{REFERENCE_ITEMS.map(renderNavItem)}</div>
        </nav>

        {/* Bottom Pinned Runtime & Dataset Summary */}
        <div className="border-t border-slate-200 bg-slate-50/70 px-4 py-3.5 text-xs">
          <div className="text-[11px] font-medium text-slate-500">Runtime &amp; Coverage</div>
          <dl className="mt-2 space-y-1.5 tabular-nums">
            <div className="flex items-center justify-between">
              <dt className="text-slate-500">Foundry Core</dt>
              <dd className="font-mono font-semibold text-emerald-700">
                {capabilities?.foundry?.rust_accel ? 'Rust+Py' : 'Python'}
              </dd>
            </div>
            <div className="flex items-center justify-between">
              <dt className="text-slate-500">Doc-Synth</dt>
              <dd
                className={`font-mono font-semibold ${
                  docSynthAvailable ? 'text-emerald-700' : 'text-amber-700'
                }`}
              >
                {docSynthAvailable ? 'READY' : 'UNAVAIL'}
              </dd>
            </div>
            <div className="flex items-center justify-between">
              <dt className="text-slate-500">Templates</dt>
              <dd className="font-mono font-semibold text-slate-900">
                {coveredTemplates}/{totalTemplates} ({totalPages}p)
              </dd>
            </div>
            <div className="flex items-center justify-between">
              <dt className="text-slate-500">Bundled OFL</dt>
              <dd className="font-mono font-semibold text-slate-900">{FONT_CATALOG.length} fonts</dd>
            </div>
            <div className="flex items-center justify-between">
              <dt className="text-slate-500">Khmer Shaping</dt>
              <dd
                className={`font-mono font-semibold ${
                  selfTest ? (shapingPassed ? 'text-emerald-700' : 'text-rose-700') : 'text-slate-500'
                }`}
              >
                {selfTest ? `${shapingTotal}/${shapingTotal} ${shapingPassed ? 'PASS' : 'FAIL'}` : '—'}
              </dd>
            </div>
          </dl>
        </div>
      </aside>
    </>
  );
};
