/**
 * Inspector — right-column panel when the agent is closed.
 *
 * Real implementation lands in the next iteration; this is a placeholder
 * so the layout doesn't collapse and the import resolves.
 */
export function Inspector() {
  return (
    <aside className="flex h-full flex-col rounded-vc border border-vc-border bg-vc-panel p-4">
      <p className="mb-3 text-[0.65rem] font-semibold uppercase tracking-[0.18em] text-vc-faint">
        Inspector
      </p>
      <p className="text-sm text-vc-muted">
        Coming up: job settings, brand templates, selected clip editor.
      </p>
    </aside>
  );
}
