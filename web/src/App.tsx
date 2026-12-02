/**
 * @license
 * SPDX-License-Identifier: Apache-2.0
 */

import { useCallback, useEffect, useMemo, useRef, useState } from 'react';
import { flushSync } from 'react-dom';
import { CaptureLab3D } from './components/CaptureLab3D';
import { CatalogCliView } from './components/CatalogCliView';
import { DatasetInspector } from './components/DatasetInspector';
import { FoundryEvalSuite } from './components/FoundryEvalSuite';
import { FoundryLayoutLab } from './components/FoundryLayoutLab';
import { FoundryLineLab } from './components/FoundryLineLab';
import { SidebarNav, StudioView } from './components/SidebarNav';
import { SpectrifyLab } from './components/SpectrifyLab';
import { SynthesizeWorkbench } from './components/SynthesizeWorkbench';
import { TemplateGallery } from './components/TemplateGallery';
import { CapabilitiesResponse, FoundryInfoResponse } from './foundry/types';
import { DEFAULT_SPECTRIFY_CONFIG, SpectrifyConfig } from './synth/spectrify';
import { DatasetMetadata, KhmerSelfTestReport, PageAnnotation } from './synth/types';

const STUDIO_VIEW_TITLES: Record<StudioView, string> = {
  'foundry-line': 'Line and Verify Lab',
  'foundry-layout': 'Page Layout Composer',
  'foundry-eval': 'LMDB and Eval',
  gallery: 'Template Gallery',
  dataset: 'Dataset Inspector',
  capture3d: '3D Capture Lab',
  spectrify: 'Spectrify Optics',
  synthesize: 'Live Synthesize',
  catalog: 'Catalog and CLI',
};

export default function App() {
  const [activeView, setActiveView] = useState<StudioView>('foundry-line');
  const [capabilities, setCapabilities] = useState<CapabilitiesResponse | null>(null);
  const [foundryInfo, setFoundryInfo] = useState<FoundryInfoResponse | null>(null);

  const [metadata, setMetadata] = useState<DatasetMetadata | null>(null);
  const [loadingDataset, setLoadingDataset] = useState(true);
  const [datasetError, setDatasetError] = useState<string | null>(null);

  const [selectedId, setSelectedId] = useState<string | null>(null);
  const [pageAnnotation, setPageAnnotation] = useState<PageAnnotation | null>(null);
  const [loadingPage, setLoadingPage] = useState(false);
  const [pageError, setPageError] = useState<string | null>(null);

  const [labAnnotation, setLabAnnotation] = useState<PageAnnotation | null>(null);
  const [labCleanUrl, setLabCleanUrl] = useState<string>('');
  const [spectrifyConfig, setSpectrifyConfig] = useState<SpectrifyConfig>(DEFAULT_SPECTRIFY_CONFIG);
  const [spectrifyEnabledIn3D, setSpectrifyEnabledIn3D] = useState<boolean>(false);
  const [spectrifyEnabledInSynth, setSpectrifyEnabledInSynth] = useState<boolean>(false);

  const [selfTest, setSelfTest] = useState<KhmerSelfTestReport | null>(null);
  const [refreshingSelfTest, setRefreshingSelfTest] = useState(false);

  const pageReqSeqRef = useRef(0);
  const pageAbortRef = useRef<AbortController | null>(null);

  const fetchPageAnnotation = useCallback(async (id: string) => {
    const seq = ++pageReqSeqRef.current;
    pageAbortRef.current?.abort();
    const controller = new AbortController();
    pageAbortRef.current = controller;

    setLoadingPage(true);
    setPageError(null);
    try {
      const resp = await fetch(`/api/dataset/page/${encodeURIComponent(id)}`, {
        signal: controller.signal,
      });
      if (!resp.ok) {
        throw new Error(`Failed to load ${id} (HTTP ${resp.status})`);
      }
      const ann = (await resp.json()) as PageAnnotation;
      if (seq !== pageReqSeqRef.current) return null;
      setPageAnnotation(ann);
      setLabAnnotation(ann);
      setLabCleanUrl(`/sample_output/${ann.clean_image}`);
      return ann;
    } catch (err) {
      if (err instanceof DOMException && err.name === 'AbortError') return null;
      if (seq === pageReqSeqRef.current) {
        setPageError(err instanceof Error ? err.message : 'Failed to load page annotations.');
      }
      return null;
    } finally {
      if (seq === pageReqSeqRef.current) {
        setLoadingPage(false);
      }
    }
  }, []);

  const loadFoundryContext = useCallback(async () => {
    try {
      const [capResp, infoResp] = await Promise.all([
        fetch('/api/capabilities').catch(() => null),
        fetch('/api/foundry/info').catch(() => null),
      ]);
      if (capResp?.ok) {
        setCapabilities((await capResp.json()) as CapabilitiesResponse);
      }
      if (infoResp?.ok) {
        setFoundryInfo((await infoResp.json()) as FoundryInfoResponse);
      }
    } catch {
      // Non-fatal: UI still loads static catalogs & client-side labs
    }
  }, []);

  const loadDataset = useCallback(async () => {
    setLoadingDataset(true);
    setDatasetError(null);
    try {
      const resp = await fetch('/api/dataset');
      if (resp.status === 503) {
        const body = await resp.json().catch(() => ({}));
        if (body.code === 'DOC_SYNTH_UNAVAILABLE') {
          setMetadata(null);
          setDatasetError(body.error || 'Doc-Synth worker is unavailable.');
          return;
        }
      }
      if (!resp.ok) {
        throw new Error(`Unable to load dataset metadata (HTTP ${resp.status})`);
      }
      const data = (await resp.json()) as { ready: boolean; metadata: DatasetMetadata | null };
      if (data.ready && data.metadata) {
        setMetadata(data.metadata);
        setSelfTest(data.metadata.self_test ?? null);
        if (data.metadata.pages.length > 0) {
          const firstId = data.metadata.pages[0].id;
          setSelectedId(firstId);
          void fetchPageAnnotation(firstId);
        }
      } else {
        setMetadata(null);
      }
    } catch (err) {
      setDatasetError(err instanceof Error ? err.message : 'Failed to connect to studio backend.');
    } finally {
      setLoadingDataset(false);
    }
  }, [fetchPageAnnotation]);

  useEffect(() => {
    document.title = `${STUDIO_VIEW_TITLES[activeView]} | OCR Foundry Studio`;
  }, [activeView]);

  useEffect(() => {
    void loadFoundryContext();
    void loadDataset();
    return () => {
      pageAbortRef.current?.abort();
    };
  }, [loadFoundryContext, loadDataset]);

  const sampleByTemplate = useMemo(() => {
    const map: Record<string, string> = {};
    if (!metadata) return map;
    for (const p of metadata.pages) {
      if (!map[p.template_id]) {
        map[p.template_id] = p.id;
      }
    }
    return map;
  }, [metadata]);

  const handleSelectPage = useCallback(
    (id: string) => {
      setSelectedId(id);
      void fetchPageAnnotation(id);
    },
    [fetchPageAnnotation]
  );

  const navigateStudio = useCallback((view: StudioView) => {
    if (view === activeView) return;
    const trigger = document.activeElement;
    const outlet = document.getElementById('studio-main');
    const triggerInsideOutgoing =
      trigger instanceof HTMLElement && outlet instanceof HTMLElement && outlet.contains(trigger);

    const commit = () => {
      flushSync(() => {
        setActiveView(view);
      });
      if (!triggerInsideOutgoing) return;
      const heading = document.getElementById('studio-view-title');
      if (heading instanceof HTMLElement) {
        heading.focus({ focusVisible: true });
      }
    };

    const reduceMotion = window.matchMedia('(prefers-reduced-motion: reduce)').matches;
    if (typeof document.startViewTransition === 'function' && !reduceMotion) {
      document.startViewTransition(() => {
        commit();
      });
    } else {
      commit();
    }
  }, [activeView]);

  const handleInspectPage = useCallback(
    (id: string) => {
      setSelectedId(id);
      if (pageAnnotation?.id !== id) {
        void fetchPageAnnotation(id);
      }
      navigateStudio('dataset');
    },
    [pageAnnotation?.id, fetchPageAnnotation, navigateStudio]
  );

  const handleOpenIn3DLab = useCallback((ann: PageAnnotation, cleanUrl: string) => {
    setLabAnnotation(ann);
    setLabCleanUrl(cleanUrl);
    navigateStudio('capture3d');
  }, [navigateStudio]);

  const handleOpenDocIdIn3DLab = useCallback(
    async (id: string) => {
      setSelectedId(id);
      navigateStudio('capture3d');
      if (pageAnnotation?.id === id) {
        setLabAnnotation(pageAnnotation);
        setLabCleanUrl(`/sample_output/${pageAnnotation.clean_image}`);
        return;
      }
      if (labAnnotation?.id !== id) {
        await fetchPageAnnotation(id);
      }
    },
    [labAnnotation?.id, pageAnnotation, fetchPageAnnotation, navigateStudio]
  );

  const handleRefreshSelfTest = async () => {
    setRefreshingSelfTest(true);
    try {
      const resp = await fetch('/api/self-test?force=1');
      if (resp.ok) {
        const report = (await resp.json()) as KhmerSelfTestReport;
        setSelfTest(report);
      }
    } finally {
      setRefreshingSelfTest(false);
    }
  };

  const docSynthAvailable = capabilities?.doc_synth?.available ?? true;
  const docSynthReason = capabilities?.doc_synth?.reason;

  return (
    <div className="min-h-screen bg-paper text-ink selection:bg-cobalt/15 selection:text-ink lg:flex">
      <a className="skip-link" href="#studio-view-title">
        Skip to studio
      </a>
      <SidebarNav
        activeView={activeView}
        onNavigate={navigateStudio}
        capabilities={capabilities}
        metadata={metadata}
        selfTest={selfTest}
        selectedId={selectedId}
      />

      <main id="studio-main" className="studio-main min-w-0 flex-1">
        {activeView === 'foundry-line' && (
          <FoundryLineLab capabilities={capabilities} foundryInfo={foundryInfo} />
        )}

        {activeView === 'foundry-layout' && (
          <FoundryLayoutLab capabilities={capabilities} />
        )}

        {activeView === 'foundry-eval' && (
          <FoundryEvalSuite capabilities={capabilities} />
        )}

        {activeView === 'gallery' && (
          <TemplateGallery
            metadata={metadata}
            loading={loadingDataset}
            error={datasetError}
            onRetry={loadDataset}
            selectedId={selectedId}
            onInspectPage={handleInspectPage}
            onOpenPageIn3DLab={handleOpenDocIdIn3DLab}
          />
        )}

        {activeView === 'dataset' && (
          <DatasetInspector
            metadata={metadata}
            selectedId={selectedId}
            pageAnnotation={pageAnnotation}
            loadingPage={loadingPage}
            pageError={pageError}
            datasetError={datasetError}
            docSynthAvailable={docSynthAvailable}
            docSynthReason={docSynthReason}
            onRetryDataset={loadDataset}
            onSelectPage={handleSelectPage}
            onOpenIn3DLab={handleOpenIn3DLab}
          />
        )}

        {activeView === 'capture3d' && (
          <CaptureLab3D
            annotation={labAnnotation ?? pageAnnotation}
            cleanImageUrl={
              labCleanUrl || (pageAnnotation ? `/sample_output/${pageAnnotation.clean_image}` : '')
            }
            pages={metadata?.pages}
            onSelectPage={handleSelectPage}
            spectrifyConfig={spectrifyConfig}
            spectrifyEnabled={spectrifyEnabledIn3D}
            onToggleSpectrify={setSpectrifyEnabledIn3D}
            onChangeSpectrifyConfig={setSpectrifyConfig}
          />
        )}

        {activeView === 'spectrify' && (
          <SpectrifyLab
            config={spectrifyConfig}
            onChangeConfig={setSpectrifyConfig}
            metadata={metadata}
            activeAnnotation={pageAnnotation}
            onSelectPage={handleSelectPage}
            onApplyTo3DLab={(cfg) => {
              setSpectrifyConfig(cfg);
              setSpectrifyEnabledIn3D(true);
              navigateStudio('capture3d');
            }}
            onApplyToSynthesize={(cfg) => {
              setSpectrifyConfig(cfg);
              setSpectrifyEnabledInSynth(true);
              navigateStudio('synthesize');
            }}
          />
        )}

        {activeView === 'synthesize' && (
          <SynthesizeWorkbench
            onOpenIn3DLab={handleOpenIn3DLab}
            activeSpectrifyConfig={spectrifyConfig}
            defaultSpectrifyEnabled={spectrifyEnabledInSynth}
            docSynthAvailable={docSynthAvailable}
            docSynthReason={docSynthReason}
          />
        )}

        {activeView === 'catalog' && (
          <CatalogCliView
            selfTest={selfTest}
            onRefreshSelfTest={handleRefreshSelfTest}
            refreshingSelfTest={refreshingSelfTest}
            sampleByTemplate={sampleByTemplate}
            onInspectSample={handleInspectPage}
            capabilities={capabilities}
            foundryInfo={foundryInfo}
          />
        )}
      </main>
    </div>
  );
}
