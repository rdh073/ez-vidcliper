/**
 * JobStatusPill — accessible status indicator that carries icon + text + color.
 *
 * Color is decoration only; semantics live in the icon and the text. Works for
 * red/green colorblind users and for screen readers (the text is the
 * accessible name; the icon is aria-hidden).
 *
 * Used everywhere a job/clip/pipeline-stage status is rendered (sidebar rows,
 * job history, header status pip, progress panel chip).
 */
import type { Job, ProgressEvent } from "../types";

export type StatusKind = Job["status"] | ProgressEvent["status"];

interface Props {
  status: StatusKind;
  /** Optional override label — defaults to humanized status. */
  label?: string;
  /** Optional trailing slot (e.g. progress %). */
  trailing?: string;
  /** Visual size; defaults to "sm". */
  size?: "xs" | "sm" | "md";
}

const LABEL: Record<StatusKind, string> = {
  queued:     "Queued",
  processing: "Processing",
  completed:  "Completed",
  failed:     "Failed",
};

/** Tailwind text/border tone — color is decorative, not semantic. */
const TONE: Record<StatusKind, string> = {
  queued:     "text-vc-muted border-vc-border",
  processing: "text-vc-accent border-vc-accent/40",
  completed:  "text-vc-success border-vc-success/40",
  failed:     "text-vc-error border-vc-error/40",
};

export function JobStatusPill({ status, label, trailing, size = "sm" }: Props) {
  const text = label ?? LABEL[status];
  const padding = size === "xs" ? "px-2 py-0.5" : size === "md" ? "px-3 py-1" : "px-2.5 py-0.5";
  const fontSize = size === "xs" ? "text-[10px]" : size === "md" ? "text-body-sm" : "text-caption";

  return (
    <span
      role="status"
      aria-label={`Status: ${text}${trailing ? ` (${trailing})` : ""}`}
      className={`inline-flex items-center gap-1.5 rounded-full border bg-transparent font-medium ${padding} ${fontSize} ${TONE[status]}`}
    >
      <StatusIcon status={status} />
      <span>{text}</span>
      {trailing && <span className="font-mono opacity-80">· {trailing}</span>}
    </span>
  );
}

/** Each status gets its own glyph so color-blind users still distinguish them. */
function StatusIcon({ status }: { status: StatusKind }) {
  switch (status) {
    case "queued":
      return (
        <svg aria-hidden width="10" height="10" viewBox="0 0 10 10" fill="none">
          <circle cx="5" cy="5" r="3.5" stroke="currentColor" strokeWidth="1.2" />
        </svg>
      );
    case "processing":
      return (
        <svg
          aria-hidden width="10" height="10" viewBox="0 0 10 10" fill="none"
          className="motion-safe:animate-spin"
          style={{ animationDuration: "1.4s" }}
        >
          <circle cx="5" cy="5" r="3.5" stroke="currentColor" strokeWidth="1.2" opacity="0.3" />
          <path d="M5 1.5 A3.5 3.5 0 0 1 8.5 5" stroke="currentColor" strokeWidth="1.2" strokeLinecap="round" />
        </svg>
      );
    case "completed":
      return (
        <svg aria-hidden width="10" height="10" viewBox="0 0 10 10" fill="none">
          <path d="M2 5.2 L4.2 7.4 L8 3.5" stroke="currentColor" strokeWidth="1.4" strokeLinecap="round" strokeLinejoin="round" />
        </svg>
      );
    case "failed":
      return (
        <svg aria-hidden width="10" height="10" viewBox="0 0 10 10" fill="none">
          <path d="M3 3 L7 7 M7 3 L3 7" stroke="currentColor" strokeWidth="1.4" strokeLinecap="round" />
        </svg>
      );
  }
}
