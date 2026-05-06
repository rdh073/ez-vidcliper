import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import { Header } from "./components/Header";
import { JobForm } from "./components/JobForm";
import { ProgressPanel } from "./components/ProgressPanel";
import { ClipGallery } from "./components/ClipGallery";
import { JobHistory } from "./components/JobHistory";
import { AgentPanel } from "./components/agent";
import { useCmdK } from "./hooks/useCmdK";
import { api } from "./lib/api";
import type {
  Clip,
  CreateJobRequest,
  Job,
  ProgressEvent,
  SortMode,
} from "./types";

type View = "form" | "running";

export default function App() {
  const [view, setView] = useState<View>("form");
  const [jobs, setJobs] = useState<Job[]>([]);
  const [activeId, setActiveId] = useState<string | null>(null);
  const [activeJob, setActiveJob] = useState<Job | null>(null);
  const [clips, setClips] = useState<Clip[]>([]);
  const [events, setEvents] = useState<ProgressEvent[]>([]);
  const [sort, setSort] = useState<SortMode>("score");
  const [error, setError] = useState<string | null>(null);
  const [agentOpen, setAgentOpen] = useState(false);
  const unsubRef = useRef<(() => void) | null>(null);

  // ⌘K toggles the agent panel from anywhere in the app
  useCmdK(useCallback(() => setAgentOpen((v) => !v), []));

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
  }, []);

  const loadJob = useCallback(async (id: string, sortMode: SortMode) => {
    const detail = await api.getJob(id, sortMode);
    setActiveJob(detail.job);
    setClips(detail.clips);
  }, []);

  // When activeId changes: subscribe to SSE + load detail
  useEffect(() => {
    unsubRef.current?.();
    setEvents([]);
    if (!activeId) return;

    loadJob(activeId, sort).catch((e) => setError(String(e)));

    const unsub = api.subscribeProgress(activeId, (event) => {
      setEvents((prev) => {
        const last = prev[prev.length - 1];
        if (last && last.progress === event.progress && last.message === event.message) {
          return prev;
        }
        return [...prev, event];
      });
      // Reload clips when terminal
      if (event.status === "completed" || event.status === "failed") {
        loadJob(activeId, sort).catch(() => undefined);
      }
    });
    unsubRef.current = unsub;
    return () => {
      unsub();
      unsubRef.current = null;
    };
  }, [activeId, sort, loadJob]);

  const handleSubmit = useCallback(async (req: CreateJobRequest) => {
    setError(null);
    try {
      const r = await api.createJob(req);
      setActiveId(r.job_id);
      setView("running");
    } catch (e) {
      setError(String(e));
    }
  }, []);

  const handleSelectJob = useCallback((id: string) => {
    setActiveId(id);
    setView("running");
  }, []);

  const handleClipUpdated = useCallback((clip: Clip) => {
    setClips((prev) => prev.map((c) => (c.id === clip.id ? clip : c)));
  }, []);

  const showForm = view === "form" || !activeId;
  const lastEvent = useMemo(() => events[events.length - 1], [events]);
  const completed = lastEvent?.status === "completed" || activeJob?.status === "completed";

  // Layout grid: history (left) | workspace (center) | agent (right, when open)
  const gridClass = agentOpen
    ? "lg:grid-cols-[260px_minmax(0,1fr)_360px]"
    : "lg:grid-cols-[260px_minmax(0,1fr)]";

  return (
    <main className="min-h-screen bg-vc-bg text-vc-text">
      <Header
        onNewJob={() => { setActiveId(null); setView("form"); }}
        onToggleAgent={() => setAgentOpen((v) => !v)}
        agentOpen={agentOpen}
      />

      <div className={`mx-auto grid max-w-[1400px] gap-4 p-4 ${gridClass}`}>
        <JobHistory jobs={jobs} activeId={activeId} onSelect={handleSelectJob} />

        <div className="space-y-4">
          {error && (
            <div className="rounded-vc border border-vc-error/40 bg-vc-error/10 px-4 py-3 text-sm text-vc-error">
              {error}
            </div>
          )}

          {showForm ? (
            <JobForm onSubmit={handleSubmit} />
          ) : (
            <ProgressPanel jobId={activeId!} events={events} />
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

        {agentOpen && (
          <div className="hidden h-[calc(100vh-7rem)] sticky top-20 lg:block">
            <AgentPanel jobId={activeId} onClose={() => setAgentOpen(false)} />
          </div>
        )}
      </div>

      {/* Mobile bottom-sheet variant — slides up to 80vh */}
      {agentOpen && (
        <div className="fixed inset-x-0 bottom-0 z-40 h-[80vh] border-t border-vc-borderStrong bg-vc-raised shadow-vc lg:hidden">
          <AgentPanel jobId={activeId} onClose={() => setAgentOpen(false)} />
        </div>
      )}
    </main>
  );
}
