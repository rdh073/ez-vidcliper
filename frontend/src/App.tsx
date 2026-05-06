import { useCallback, useEffect, useRef } from "react";

import { Header } from "./components/Header";
import { JobForm } from "./components/JobForm";
import { ProgressPanel } from "./components/ProgressPanel";
import { ClipGallery } from "./components/ClipGallery";
import { PipelineSidebar } from "./components/PipelineSidebar";
import { Inspector } from "./components/Inspector";
import { AgentPanel } from "./components/agent";
import { useCmdK } from "./hooks/useCmdK";
import { api } from "./lib/api";
import { useAppStore, useLastEvent } from "./store/useAppStore";
import type { Clip, CreateJobRequest, SortMode } from "./types";

// JobHistory was inlined into PipelineSidebar; the standalone component is no
// longer rendered but stays exported from its file for legacy imports.

export default function App() {
  const setJobs = useAppStore((s) => s.setJobs);
  const activeJobId = useAppStore((s) => s.activeJobId);
  const activeJob = useAppStore((s) => s.activeJob);
  const clips = useAppStore((s) => s.clips);
  const events = useAppStore((s) => s.events);
  const view = useAppStore((s) => s.view);
  const sort = useAppStore((s) => s.sort);
  const agentOpen = useAppStore((s) => s.agentOpen);
  const error = useAppStore((s) => s.error);
  const setActiveJob = useAppStore((s) => s.setActiveJob);
  const setClips = useAppStore((s) => s.setClips);
  const upsertClip = useAppStore((s) => s.upsertClip);
  const setSort = useAppStore((s) => s.setSort);
  const appendEvent = useAppStore((s) => s.appendEvent);
  const resetEvents = useAppStore((s) => s.resetEvents);
  const setView = useAppStore((s) => s.setView);
  const toggleAgent = useAppStore((s) => s.toggleAgent);
  const setAgentOpen = useAppStore((s) => s.setAgentOpen);
  const setError = useAppStore((s) => s.setError);

  const lastEvent = useLastEvent();
  const unsubRef = useRef<(() => void) | null>(null);

  // ⌘K toggles the agent panel from anywhere in the app
  useCmdK(useCallback(() => toggleAgent(), [toggleAgent]));

  // Initial + periodic job-list refresh
  useEffect(() => {
    let cancelled = false;
    async function refresh() {
      try {
        const r = await api.listJobs();
        if (!cancelled) setJobs(r.jobs);
      } catch {
        // ignore — backend may not be up yet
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

  // When activeId changes: subscribe to SSE + load detail
  useEffect(() => {
    unsubRef.current?.();
    resetEvents();
    if (!activeJobId) return;

    loadJob(activeJobId, sort).catch((e) => setError(String(e)));

    const unsub = api.subscribeProgress(activeJobId, (event) => {
      appendEvent(event);
      // Reload clips when terminal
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
    // Per design system pre-delivery: agent panel closes when user clicks "New job"
    // so the new submission sees the Inspector.
    setAgentOpen(false);
  }, [setActiveJob, setView, setAgentOpen]);

  const showForm = view === "form" || !activeJobId;
  const completed = lastEvent?.status === "completed" || activeJob?.status === "completed";

  // Layout grid columns shift based on which right-side surface is active
  const gridClass = agentOpen
    ? "lg:grid-cols-[260px_minmax(0,1fr)_360px]"
    : "lg:grid-cols-[260px_minmax(0,1fr)_340px]";

  return (
    <main className="min-h-screen bg-vc-bg text-vc-text">
      <Header
        onNewJob={handleNewJob}
        onToggleAgent={toggleAgent}
        agentOpen={agentOpen}
      />

      <div className={`mx-auto grid max-w-[1400px] gap-4 p-4 ${gridClass}`}>
        <PipelineSidebar onSelectJob={handleSelectJob} />

        <div className="space-y-4">
          {error && (
            <div className="rounded-vc border border-vc-error/40 bg-vc-error/10 px-4 py-3 text-sm text-vc-error">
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

        {/* Right column: Agent (if open) else Inspector */}
        <div className="hidden h-[calc(100vh-7rem)] sticky top-20 lg:block">
          {agentOpen ? (
            <AgentPanel jobId={activeJobId} onClose={() => setAgentOpen(false)} />
          ) : (
            <Inspector />
          )}
        </div>
      </div>

      {/* Mobile bottom-sheet variant of the agent — slides up to 80vh */}
      {agentOpen && (
        <div className="fixed inset-x-0 bottom-0 z-40 h-[80vh] border-t border-vc-borderStrong bg-vc-raised shadow-vc lg:hidden">
          <AgentPanel jobId={activeJobId} onClose={() => setAgentOpen(false)} />
        </div>
      )}
    </main>
  );
}
