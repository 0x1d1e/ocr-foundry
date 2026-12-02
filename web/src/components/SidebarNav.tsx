import { useEffect, useRef, type MouseEvent } from 'react';
import {
  Aperture,
  BookOpen,
  Box,
  ChevronDown,
  Database,
  FileSearch,
  LayoutGrid,
  LayoutTemplate,
  SlidersHorizontal,
  Type,
} from 'lucide-react';
import type { CapabilitiesResponse } from '../foundry/types';

const TOOL_GROUPS = [
  {
    label: 'Generate',
    tools: [
      { id: 'foundry-line', label: 'Line Lab', icon: Type },
      { id: 'foundry-layout', label: 'Page Layout', icon: LayoutTemplate },
      { id: 'synthesize', label: 'Live Synthesis', icon: SlidersHorizontal },
    ],
  },
  {
    label: 'Inspect',
    tools: [
      { id: 'gallery', label: 'Template Gallery', icon: LayoutGrid },
      { id: 'dataset', label: 'Dataset Inspector', icon: FileSearch },
      { id: 'capture3d', label: '3D Capture Lab', icon: Box },
      { id: 'spectrify', label: 'Spectrify Optics', icon: Aperture },
    ],
  },
  {
    label: 'Evaluate & Reference',
    tools: [
      { id: 'foundry-eval', label: 'Evaluation & LMDB', icon: Database },
      { id: 'catalog', label: 'Catalog & CLI', icon: BookOpen },
    ],
  },
] as const;

const TOOLS = TOOL_GROUPS.flatMap(({ tools }) => [...tools]);
export type StudioView = (typeof TOOLS)[number]['id'];

export function readStudioView(): StudioView {
  const requested = new URLSearchParams(window.location.search).get('view');
  return TOOLS.find(({ id }) => id === requested)?.id ?? 'foundry-line';
}

export function studioHref(view: StudioView): string {
  const url = new URL(window.location.href);
  url.searchParams.set('view', view);
  return `${url.pathname}${url.search}`;
}

interface SidebarNavProps {
  activeView: StudioView;
  onNavigate: (view: StudioView) => void;
  capabilities: CapabilitiesResponse | null;
  open: boolean;
  onOpenChange: (open: boolean) => void;
}

export function SidebarNav({ activeView, onNavigate, capabilities, open, onOpenChange }: SidebarNavProps) {
  const headerRef = useRef<HTMLElement>(null);
  const triggerRef = useRef<HTMLButtonElement>(null);
  const activeLabel = TOOLS.find(({ id }) => id === activeView)?.label;

  useEffect(() => {
    if (!open) return;
    const isOutside = (target: EventTarget | null) => target instanceof Node && !headerRef.current?.contains(target);
    const onPointerDown = (event: PointerEvent) => {
      if (!isOutside(event.target)) return;
      if (!isOutside(document.activeElement)) triggerRef.current?.focus();
      onOpenChange(false);
    };
    const onFocusIn = (event: FocusEvent) => {
      if (isOutside(event.target)) onOpenChange(false);
    };
    const onKeyDown = (event: KeyboardEvent) => {
      if (event.key !== 'Escape' || !triggerRef.current?.getClientRects().length) return;
      event.preventDefault();
      triggerRef.current.focus();
      onOpenChange(false);
    };
    document.addEventListener('pointerdown', onPointerDown);
    document.addEventListener('focusin', onFocusIn);
    document.addEventListener('keydown', onKeyDown);
    return () => {
      document.removeEventListener('pointerdown', onPointerDown);
      document.removeEventListener('focusin', onFocusIn);
      document.removeEventListener('keydown', onKeyDown);
    };
  }, [open, onOpenChange]);

  const followTool = (event: MouseEvent<HTMLAnchorElement>, view: StudioView) => {
    if (event.defaultPrevented || event.button !== 0 || event.metaKey || event.ctrlKey || event.shiftKey || event.altKey) return;
    event.preventDefault();
    onNavigate(view);
  };

  return (
    <header ref={headerRef} className="studio-sidebar" data-tools-open={open}>
      <div className="studio-sidebar-brand">
        <a href={studioHref('foundry-line')} onClick={(event) => followTool(event, 'foundry-line')} className="studio-brand">
          OCR <span>Foundry</span>
        </a>
        <span className="studio-current-tool">{activeLabel}</span>
      </div>

      <button
        ref={triggerRef}
        type="button"
        className="btn studio-tools-trigger"
        aria-expanded={open}
        aria-controls="studio-tools"
        onClick={() => onOpenChange(!open)}
      >
        Tools <ChevronDown aria-hidden="true" className="size-4" />
      </button>

      <nav id="studio-tools" aria-label="Studio tools" className="studio-tools">
        {TOOL_GROUPS.map(({ label, tools }) => (
          <div className="studio-tool-group" key={label}>
            <p className="section-label">{label}</p>
            <ul>
              {tools.map(({ id, label, icon: Icon }) => (
                <li key={id}>
                  <a
                    href={studioHref(id)}
                    aria-current={activeView === id ? 'page' : undefined}
                    onClick={(event) => followTool(event, id)}
                    className="nav-item"
                  >
                    <Icon aria-hidden="true" className="size-4 shrink-0" />
                    {label}
                  </a>
                </li>
              ))}
            </ul>
          </div>
        ))}
      </nav>

      {capabilities && (
        <div className="studio-runtime">
          <span>Foundry {capabilities.version}</span>
          {capabilities.doc_synth && <span>Doc-Synth worker {capabilities.doc_synth.available ? 'ready' : 'offline'}</span>}
        </div>
      )}
    </header>
  );
}
