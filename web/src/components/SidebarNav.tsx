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
        className="nav-item"
      >
        <span className="flex min-w-0 items-center gap-2.5">
          <Icon aria-hidden="true" className="h-4 w-4 shrink-0" />
          <span className="truncate">{item.label}</span>
        </span>
        {trailing && (
          <span className="font-mono text-[11px] tabular-nums">
            {trailing}
          </span>
        )}
      </button>
    );
  };

  return (
    <>
      {/* Mobile Compact Navigation Bar (< lg) */}
      <header className="sticky top-0 z-30 border-b border-rules bg-paper lg:hidden">
        <div className="flex items-center justify-between gap-3 px-4 py-2.5">
          <button
            type="button"
            onClick={() => onNavigate('foundry-line')}
            className="flex min-h-11 items-center gap-2 border-0 bg-transparent px-0 text-left text-ink hover:text-cobalt"
          >
            <span className="flex h-7 w-7 items-center justify-center border border-ink text-ink">
              <svg viewBox="0 0 20 20" className="h-4 w-4" fill="none" aria-hidden="true">
                <rect x="3" y="2.5" width="14" height="15" stroke="currentColor" strokeWidth="1.6" />
                <line x1="6" y1="6.5" x2="14" y2="6.5" stroke="currentColor" strokeWidth="1.5" />
                <line x1="6" y1="10" x2="11" y2="10" stroke="currentColor" strokeWidth="1.5" />
                <rect x="6" y="12.5" width="8" height="2.5" stroke="#485BFF" strokeWidth="1.3" />
              </svg>
            </span>
            <span className="font-sans text-sm font-semibold tracking-tight text-ink">
              OCR <span className="font-serif italic font-normal">Foundry</span>
            </span>
          </button>

          <button
            type="button"
            onClick={() => onNavigate('synthesize')}
            className="btn inline-flex items-center gap-1 px-2.5 py-1.5 text-xs font-semibold text-ink"
          >
            <Plus aria-hidden="true" className="h-3.5 w-3.5" />
            Synthesize
          </button>
        </div>

        <nav aria-label="Mobile workspace navigation" className="nav-row">
          {[...FOUNDRY_ITEMS, ...DOC_SYNTH_ITEMS, ...REFERENCE_ITEMS].map((item) => {
            const Icon = item.icon;
            const active = activeView === item.id;
            return (
              <button
                key={item.id}
                type="button"
                aria-current={active ? 'page' : undefined}
                onClick={() => onNavigate(item.id)}
                className="nav-item nav-item-inline"
              >
                <Icon aria-hidden="true" className="h-3.5 w-3.5" />
                {item.shortLabel}
              </button>
            );
          })}
        </nav>
      </header>

      {/* Desktop Fixed Vertical Navigation Rail (lg+) */}
      <aside className="hidden w-[240px] shrink-0 border-r border-rules bg-paper lg:sticky lg:top-0 lg:flex lg:h-screen lg:flex-col">
        {/* Brand Block */}
        <div className="border-b border-rules px-4 py-4">
          <button
            type="button"
            onClick={() => onNavigate('foundry-line')}
            className="flex min-h-11 w-full items-center gap-2.5 border-0 bg-transparent px-0 text-left text-ink hover:text-cobalt"
          >
            <span className="flex h-8 w-8 shrink-0 items-center justify-center border border-ink text-ink">
              <svg viewBox="0 0 20 20" className="h-4 w-4" fill="none" aria-hidden="true">
                <rect x="3" y="2.5" width="14" height="15" stroke="currentColor" strokeWidth="1.6" />
                <line x1="6" y1="6.5" x2="14" y2="6.5" stroke="currentColor" strokeWidth="1.5" />
                <line x1="6" y1="10" x2="11" y2="10" stroke="currentColor" strokeWidth="1.5" />
                <rect x="6" y="12.5" width="8" height="2.5" stroke="#485BFF" strokeWidth="1.3" />
              </svg>
            </span>
            <div className="min-w-0">
              <div className="truncate font-sans text-[15px] font-semibold tracking-tight text-ink">
                OCR <span className="font-serif italic font-normal">Foundry</span>
              </div>
              <div className="truncate font-mono text-[11px] text-graphite">
                Studio v{version}
              </div>
            </div>
          </button>

          <button
            type="button"
            onClick={() => onNavigate('synthesize')}
            className="btn mt-3.5 flex w-full items-center justify-center gap-1.5 px-3 py-2 text-xs font-semibold text-ink transition-colors "
          >
            <Plus aria-hidden="true" className="h-3.5 w-3.5" />
            Synthesize Page
          </button>
        </div>

        {/* Vertical Primary Navigation */}
        <nav aria-label="Primary vertical navigation" className="flex-1 overflow-y-auto px-2.5 py-4">
          <div className="section-label px-2.5">OCR Foundry</div>
          <div className="mt-1.5 space-y-0.5">{FOUNDRY_ITEMS.map(renderNavItem)}</div>

          <div className="section-label mt-5 flex items-center justify-between gap-2 px-2.5">
            <span>Doc-Synth &amp; Optics</span>
            {!docSynthAvailable && (
              <span
                title={capabilities?.doc_synth?.reason || 'Doc-Synth worker unavailable'}
                className="border border-ink bg-paper-alt px-1.5 py-0.5 font-mono text-[10px] tracking-[0.08em] text-ink"
              >
                offline
              </span>
            )}
          </div>
          <div className="mt-1.5 space-y-0.5">{DOC_SYNTH_ITEMS.map(renderNavItem)}</div>

          <div className="section-label mt-5 px-2.5">Reference</div>
          <div className="mt-1.5 space-y-0.5">{REFERENCE_ITEMS.map(renderNavItem)}</div>
        </nav>

        {/* Bottom Pinned Runtime & Dataset Summary */}
        <div className="border-t border-rules bg-paper-alt px-4 py-3.5 text-xs">
          <div className="section-label">Runtime &amp; Coverage</div>
          <dl className="mt-2 space-y-1.5 tabular-nums">
            <div className="flex items-center justify-between">
              <dt className="text-graphite">Foundry Core</dt>
              <dd className="font-mono font-semibold text-ink">
                {capabilities?.foundry?.rust_accel ? 'Rust+Py' : 'Python'}
              </dd>
            </div>
            <div className="flex items-center justify-between">
              <dt className="text-graphite">Doc-Synth</dt>
              <dd className="font-mono font-semibold text-ink">
                {docSynthAvailable ? 'READY' : 'UNAVAIL'}
              </dd>
            </div>
            <div className="flex items-center justify-between">
              <dt className="text-graphite">Templates</dt>
              <dd className="font-mono font-semibold text-ink">
                {coveredTemplates}/{totalTemplates} ({totalPages}p)
              </dd>
            </div>
            <div className="flex items-center justify-between">
              <dt className="text-graphite">Bundled OFL</dt>
              <dd className="font-mono font-semibold text-ink">{FONT_CATALOG.length} fonts</dd>
            </div>
            <div className="flex items-center justify-between">
              <dt className="text-graphite">Khmer Shaping</dt>
              <dd
                className={`font-mono font-semibold ${
 selfTest ? 'text-ink' : 'text-graphite'
 }`}
              >
                {selfTest ? `${shapingTotal}/${shapingTotal} ${shapingPassed ? 'PASS' : 'FAIL'}` : 'n/a'}
              </dd>
            </div>
          </dl>
        </div>
      </aside>
    </>
  );
};
