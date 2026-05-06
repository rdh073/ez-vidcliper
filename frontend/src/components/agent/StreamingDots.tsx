/**
 * 3-dot pulse animator — the only motion allowed for "agent is thinking".
 * Honors prefers-reduced-motion via Tailwind's motion-safe variant.
 */
export function StreamingDots() {
  return (
    <div
      className="flex items-center gap-1 text-vc-progress"
      role="status"
      aria-label="Agent is responding"
    >
      <span className="h-1.5 w-1.5 rounded-full bg-vc-progress/80 motion-safe:animate-pulse" />
      <span className="h-1.5 w-1.5 rounded-full bg-vc-progress/60 motion-safe:animate-pulse [animation-delay:120ms]" />
      <span className="h-1.5 w-1.5 rounded-full bg-vc-progress/40 motion-safe:animate-pulse [animation-delay:240ms]" />
    </div>
  );
}
