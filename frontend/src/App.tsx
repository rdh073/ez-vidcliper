import { useCallback, useEffect, useRef, useState } from "react";
import { useShallow } from "zustand/react/shallow";

import { Header } from "./components/Header";
import { JobForm } from "./components/JobForm";
import { JobFormSheet } from "./components/JobFormSheet";
import { SettingsModal } from "./components/SettingsModal";
import { ProgressPanel } from "./components/ProgressPanel";
import { ClipGallery } from "./components/ClipGallery";
import { PipelineSidebar } from "./components/PipelineSidebar";
import { Inspector } from "./components/Inspector";
import { StatusBar } from "./components/StatusBar";
import { AgentPanel } from "./components/agent";
import { PaneSplitter } from "./components/layout/PaneSplitter";
import { PaneHeader } from "./components/layout/PaneHeader";
import { PaneStrip } from "./components/layout/PaneStrip";
import { useAgentProviderCatalog } from "./hooks/useAgentProviderCatalog";
import { useCmdK } from "./hooks/useCmdK";
import { useKeyboardShortcuts } from "./hooks/useKeyboardShortcuts";
import { useThemeMode } from "./hooks/useThemeMode";
import { api } from "./lib/api";
import { useAgentStore } from "./store/useAgentStore";
import { useAppStore, useLastEvent } from "./store/useAppStore";
import { PANE_BOUNDS, buildGridTemplate, usePaneLayout } from "./store/usePaneLayout";
import type { Clip, CreateJobRequest, SortMode } from "./types";

export default function App() {
  const { theme, toggleTheme } = useThemeMode();
  const setJobs = useAppStore((s) => s.setJobs);
  const activeJobId = useAppStore((s) => s.activeJobId);
  const activeJob = useAppStore((s) => s.activeJob);
  const clips = useAppStore((s) => s.clips);
  const events = useAppStore((s) => s.events);
  const view = useAppStore((s) => s.view);
  const sort = useAppStore((s) => s.sort);
  const error = useAppStore((s) => s.error);
  const setActiveJob = useAppStore((s) => s.setActiveJob);
  const setClips = useAppStore((s) => s.setClips);
  const upsertClip = useAppStore((s) => s.upsertClip);
  const setSort = useAppStore((s) => s.setSort);
  const appendEvent = useAppStore((s) => s.appendEvent);
  const resetEvents = useAppStore((s) => s.resetEvents);
  const setView = useAppStore((s) => s.setView);
  const setError = useAppStore((s) => s.setError);

  // Pane layout (persisted). Pick exactly the fields App reads + the action
  // closures it dispatches; useShallow stabilizes the returned object so App
  // only re-renders when one of these specific values flips.
  const layout = usePaneLayout(
    useShallow((s) => ({
      pipelineW: s.pipelineW,
      inspectorW: s.inspectorW,
      agentW: s.agentW,
      pipelineCollapsed: s.pipelineCollapsed,
      inspectorCollapsed: s.inspectorCollapsed,
      agentCollapsed: s.agentCollapsed,
      agentVisible: s.agentVisible,
      agentFullscreen: s.agentFullscreen,
      setWidth: s.setWidth,
      setCollapsed: s.setCollapsed,
      setAgentVisible: s.setAgentVisible,
      toggleAgentFullscreen: s.toggleAgentFullscreen,
    })),
  );

  // Agent provider/model/builtinTools live in useAgentStore so the
  // selection survives a full page reload (persisted to localStorage)
  // and panel hide/reveal cycles. selectionTouched stays in-memory —
  // it's the "user manually picked" flag the catalog effect uses to
  // decide whether to auto-fill a default.
  const {
    providers: agentProviders,
    defaultProvider: agentDefaultProvider,
    defaultModel: agentDefaultModel,
  } = useAgentProviderCatalog();
  const agentProvider = useAgentStore((s) => s.provider);
  const agentModel = useAgentStore((s) => s.model);
  const agentBuiltinTools = useAgentStore((s) => s.builtinTools);
  const agentSelectionTouched = useAgentStore((s) => s.selectionTouched);
  const setAgentConfig = useAgentStore((s) => s.setConfig);
  const isDockedLayout = useMediaQuery("(min-width: 1400px)");

  // Compact viewports use the agent pane as the main surface and surface
  // the launch form behind a sheet — chat is the entry point. Docked
  // (≥1400px) keeps the inline JobForm in the workspace pane.
  const [formSheetOpen, setFormSheetOpen] = useState(false);

  // Settings modal — read/write API keys + provider defaults at runtime
  // without a backend restart. Triggered by the gear icon in Header.
  const [settingsOpen, setSettingsOpen] = useState(false);

  const lastEvent = useLastEvent();
  const unsubRef = useRef<(() => void) | null>(null);

  // Cmd/Ctrl+K toggles agent pane visibility. Pull the two fields it actually
  // depends on so the keydown listener only re-binds when those flip, not
  // on every pane drag (which mutates the bigger layout slice above).
  const agentVisible = usePaneLayout((s) => s.agentVisible);
  const setAgentVisible = usePaneLayout((s) => s.setAgentVisible);
  useCmdK(
    useCallback(() => setAgentVisible(!agentVisible), [agentVisible, setAgentVisible]),
  );

  // Pane refs so ⌘1/2/3/4 can imperatively focus each pane root.
  const pipelineRef = useRef<HTMLElement>(null);
  const workspaceRef = useRef<HTMLElement>(null);
  const inspectorRef = useRef<HTMLElement>(null);
  const agentRef = useRef<HTMLElement>(null);

  useKeyboardShortcuts({
    refs: { pipeline: pipelineRef, workspace: workspaceRef, inspector: inspectorRef, agent: agentRef },
    setCollapsed: layout.setCollapsed,
    isCollapsed: useCallback((pane) => {
      if (pane === "pipeline") return layout.pipelineCollapsed;
      if (pane === "inspector") return layout.inspectorCollapsed;
      return layout.agentCollapsed;
    }, [layout.pipelineCollapsed, layout.inspectorCollapsed, layout.agentCollapsed]),
    toggleInspectorCollapsed: useCallback(
      () => layout.setCollapsed("inspector", !layout.inspectorCollapsed),
      [layout],
    ),
  });

  useEffect(() => {
    if (agentSelectionTouched || agentDefaultProvider === "auto") return;

    const spec = agentProviders.find((p) => p.id === agentDefaultProvider);
    setAgentConfig({
      provider: agentDefaultProvider,
      model: agentDefaultModel || spec?.default_model || "",
      builtinTools: agentBuiltinTools,
    });
  }, [
    agentDefaultModel, agentDefaultProvider, agentProviders,
    agentSelectionTouched, agentBuiltinTools, setAgentConfig,
  ]);

  // Initial + periodic job-list refresh
  useEffect(() => {
    let cancelled = false;
    async function refresh() {
      try {
        const r = await api.listJobs();
        if (!cancelled) setJobs(r.jobs);
      } catch {
        // Ignore while the backend may not be up yet.
      }
    }
    refresh();
    const id = setInterval(refresh, 5000);
    return () => {
      cancelled = true;
      clearInterval(id);
    };
  }, [setJobs]);

  const loadJob = useCallback(
    async (id: string, sortMode: SortMode) => {
      const detail = await api.getJob(id, sortMode);
      setActiveJob(id, detail.job);
      setClips(detail.clips);
    },
    [setActiveJob, setClips],
  );

  useEffect(() => {
    unsubRef.current?.();
    resetEvents();
    if (!activeJobId) return;

    loadJob(activeJobId, sort).catch((e) => setError(String(e)));

    const unsub = api.subscribeProgress(activeJobId, (event) => {
      appendEvent(event);
      if (event.status === "completed" || event.status === "failed") {
        loadJob(activeJobId, sort).catch(() => undefined);
      }
    });
    unsubRef.current = unsub;
    return () => {
      unsub();
      unsubRef.current = null;
    };
  }, [activeJobId, sort, loadJob, appendEvent, resetEvents, setError]);

  const handleSubmit = useCallback(
    async (req: CreateJobRequest) => {
      setError(null);
      try {
        const r = await api.createJob(req);
        setActiveJob(r.job_id);
        setView("running");
        // Submitted from the compact sheet — close it; the main slot
        // flips to ProgressPanel via showForm becoming false.
        setFormSheetOpen(false);
      } catch (e) {
        setError(String(e));
      }
    },
    [setActiveJob, setView, setError],
  );

  const handleSelectJob = useCallback(
    (id: string) => {
      setActiveJob(id);
      setView("running");
    },
    [setActiveJob, setView],
  );

  const handleClipUpdated = useCallback((clip: Clip) => upsertClip(clip), [upsertClip]);

  const handleNewJob = useCallback(() => {
    setActiveJob(null);
    setView("form");
    // Compact viewports surface the form behind a sheet; the docked layout
    // already renders it inline in the workspace pane via showForm.
    if (!isDockedLayout) setFormSheetOpen(true);
  }, [setActiveJob, setView, isDockedLayout]);

  const showForm = view === "form" || !activeJobId;
  const completed = lastEvent?.status === "completed" || activeJob?.status === "completed";

  // Compute the grid-template-columns string from pane layout state.
  // Cursor-style: every track explicitly sized; splitters are 6px tracks.
  const gridTemplate = buildGridTemplate(layout);

  return (
    <main className="flex h-screen min-h-0 flex-col bg-vc-bg text-vc-text">
      <Header
        theme={theme}
        onToggleTheme={toggleTheme}
        onNewJob={handleNewJob}
        onOpenSettings={() => setSettingsOpen(true)}
      />

        {/* Wide desktop: IDE-style 4-pane grid driven by usePaneLayout. */}
      {isDockedLayout && (
        <div
          className="grid min-h-0 flex-1"
          style={{ gridTemplateColumns: gridTemplate }}
        >
          {/* Pipeline pane */}
          {layout.pipelineCollapsed ? (
            <PaneStrip
              label="Pipeline"
              onExpand={() => layout.setCollapsed("pipeline", false)}
            />
          ) : (
            <aside
              ref={pipelineRef}
              tabIndex={-1}
              aria-label="Pipeline"
              className="flex min-h-0 min-w-0 flex-col bg-vc-panel focus:outline-hidden"
            >
              <PaneHeader
                label="Pipeline"
                onCollapse={() => layout.setCollapsed("pipeline", true)}
              />
              <div className="flex-1 overflow-auto">
                <PipelineSidebar onSelectJob={handleSelectJob} />
              </div>
            </aside>
          )}

          {/* Splitter between Pipeline and Workspace */}
          <PaneSplitter
            label="Resize Pipeline"
            current={layout.pipelineW}
            min={PANE_BOUNDS.pipeline.min}
            max={PANE_BOUNDS.pipeline.max}
            onChange={(px) => layout.setWidth("pipeline", px)}
            direction="growsLeft"
          />

          {/* Workspace pane: center pane, always visible, gets `1fr`. */}
          <section
            ref={workspaceRef}
            tabIndex={-1}
            aria-label="Workspace"
            className="vc-stage-gradient flex min-h-0 min-w-0 flex-col focus:outline-hidden"
          >
            <PaneHeader label="Workspace" />
            <div className="flex-1 space-y-4 overflow-auto p-6">
              {error && (
                <div className="rounded-lg border border-vc-error/40 bg-vc-error/10 px-4 py-3 text-sm text-vc-error">
                  {error}
                </div>
              )}

              {showForm ? (
                <JobForm onSubmit={handleSubmit} />
              ) : (
                <ProgressPanel jobId={activeJobId!} events={events} />
              )}

              {!showForm && completed && (
                <ClipGallery
                  clips={clips}
                  sort={sort}
                  onSortChange={setSort}
                  onClipUpdated={handleClipUpdated}
                />
              )}
            </div>
          </section>

          {/* Splitter between Workspace and Inspector */}
          <PaneSplitter
            label="Resize Inspector"
            current={layout.inspectorW}
            min={PANE_BOUNDS.inspector.min}
            max={PANE_BOUNDS.inspector.max}
            onChange={(px) => layout.setWidth("inspector", px)}
            direction="growsRight"
          />

          {/* Inspector pane */}
          {layout.inspectorCollapsed ? (
            <PaneStrip
              label="Inspector"
              onExpand={() => layout.setCollapsed("inspector", false)}
            />
          ) : (
            <aside
              ref={inspectorRef}
              tabIndex={-1}
              aria-label="Inspector"
              className="flex min-h-0 min-w-0 flex-col bg-vc-panel focus:outline-hidden"
            >
              <PaneHeader
                label="Inspector"
                onCollapse={() => layout.setCollapsed("inspector", true)}
              />
              <div className="flex-1 overflow-auto">
                <Inspector />
              </div>
            </aside>
          )}

          {/* Agent pane: fourth pane, only when visible. */}
          {layout.agentVisible && (
            <>
              <PaneSplitter
                label="Resize Agent"
                current={layout.agentW}
                min={PANE_BOUNDS.agent.min}
                max={PANE_BOUNDS.agent.max}
                onChange={(px) => layout.setWidth("agent", px)}
                direction="growsRight"
              />

              {layout.agentCollapsed ? (
                <PaneStrip
                  label="Agent"
                  onExpand={() => layout.setCollapsed("agent", false)}
                />
              ) : (
                <aside
                  ref={agentRef}
                  tabIndex={-1}
                  aria-label={layout.agentFullscreen ? "Agent fullscreen" : "Agent"}
                  className={
                    layout.agentFullscreen
                      ? "fixed inset-0 z-50 flex h-[100dvh] w-[100dvw] min-h-0 min-w-0 flex-col overflow-hidden bg-vc-raised focus:outline-hidden"
                      : "flex min-h-0 min-w-0 flex-col bg-vc-raised focus:outline-hidden"
                  }
                >
                  <PaneHeader
                    label="Agent"
                    chip={activeJobId ? `Job ${activeJobId.slice(0, 6)}` : undefined}
                    onCollapse={() => layout.setCollapsed("agent", true)}
                  />
                  <div className="min-h-0 flex-1 overflow-hidden">
                    {/* Key by provider+model+builtin_tools so the agent session
                        is recreated from scratch when the user picks a different
                        LLM or toggles a built-in tool. */}
                    <AgentPanel
                      key={`${agentProvider}::${agentModel}::${agentBuiltinTools.slice().sort().join(",")}`}
                      jobId={activeJobId}
                      provider={agentProvider === "auto" ? undefined : agentProvider}
                      model={agentModel || undefined}
                      builtinTools={agentBuiltinTools}
                      fullscreen={layout.agentFullscreen}
                      onToggleFullscreen={layout.toggleAgentFullscreen}
                    />
                  </div>
                </aside>
              )}
            </>
          )}
        </div>
      )}

      {/* Compact screens: agent pane is the main surface — chat is the entry
          point. The launch form lives in JobFormSheet and is reachable via
          the header's "New job" CTA. When a job is active, the main slot
          flips to ProgressPanel and the agent moves to the auxiliary slot
          below so users can chat-while-watching. */}
      {!isDockedLayout && (
        <div className="flex flex-1 flex-col gap-4 overflow-auto p-4">
          {error && (
            <div className="rounded-lg border border-vc-error/40 bg-vc-error/10 px-4 py-3 text-sm text-vc-error">
              {error}
            </div>
          )}
          {showForm ? (
            <section
              aria-label="Agent main"
              className={
                layout.agentFullscreen
                  ? "fixed inset-0 z-50 flex h-[100dvh] w-[100dvw] min-h-0 min-w-0 flex-col overflow-hidden bg-vc-raised"
                  : "flex min-h-[60vh] min-w-0 flex-col overflow-hidden rounded-vc border border-vc-borderStrong bg-vc-raised"
              }
            >
              <AgentPanel
                key={`compact-main::${agentProvider}::${agentModel}::${agentBuiltinTools.slice().sort().join(",")}`}
                jobId={activeJobId}
                provider={agentProvider === "auto" ? undefined : agentProvider}
                model={agentModel || undefined}
                builtinTools={agentBuiltinTools}
                fullscreen={layout.agentFullscreen}
                onToggleFullscreen={layout.toggleAgentFullscreen}
              />
            </section>
          ) : (
            <ProgressPanel jobId={activeJobId!} events={events} />
          )}
          {!showForm && completed && (
            <ClipGallery
              clips={clips}
              sort={sort}
              onSortChange={setSort}
              onClipUpdated={handleClipUpdated}
            />
          )}
          <PipelineSidebar onSelectJob={handleSelectJob} />
          <Inspector />
          {/* Auxiliary agent only when there's an active job — keeps the chat
              accessible during/after a run. When showForm is true the agent
              is already the main slot, so no second instance. */}
          {!showForm && layout.agentVisible && (
            <section
              className={
                layout.agentFullscreen
                  ? "fixed inset-0 z-50 flex h-[100dvh] w-[100dvw] min-h-0 min-w-0 flex-col overflow-hidden bg-vc-raised"
                  : "flex min-h-[560px] min-w-0 flex-col overflow-hidden rounded-vc border border-vc-borderStrong bg-vc-raised"
              }
            >
              <AgentPanel
                key={`compact-aux::${agentProvider}::${agentModel}::${agentBuiltinTools.slice().sort().join(",")}`}
                jobId={activeJobId}
                provider={agentProvider === "auto" ? undefined : agentProvider}
                model={agentModel || undefined}
                builtinTools={agentBuiltinTools}
                fullscreen={layout.agentFullscreen}
                onToggleFullscreen={layout.toggleAgentFullscreen}
              />
            </section>
          )}
        </div>
      )}

      {/* Compact-only launch form sheet. Triggered by Header "New job".
          Docked layout keeps JobForm inline in the workspace pane. */}
      {!isDockedLayout && (
        <JobFormSheet
          open={formSheetOpen}
          onClose={() => setFormSheetOpen(false)}
          title="New job"
        >
          <JobForm onSubmit={handleSubmit} />
        </JobFormSheet>
      )}

      <SettingsModal open={settingsOpen} onClose={() => setSettingsOpen(false)} />
      <StatusBar />
    </main>
  );
}

function useMediaQuery(query: string): boolean {
  const [matches, setMatches] = useState(() => (
    typeof window === "undefined" ? false : window.matchMedia(query).matches
  ));

  useEffect(() => {
    const media = window.matchMedia(query);
    setMatches(media.matches);

    function handleChange(event: MediaQueryListEvent) {
      setMatches(event.matches);
    }

    media.addEventListener("change", handleChange);
    return () => media.removeEventListener("change", handleChange);
  }, [query]);

  return matches;
}
