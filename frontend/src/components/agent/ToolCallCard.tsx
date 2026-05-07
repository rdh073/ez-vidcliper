import { useLayoutEffect, useRef } from "react";

import type { ToolCall } from "./types";

/**
 * Tool call — Quiet Rail single-line collapsible row.
 *
 * Default state: [● status_dot] tool_name (args summary)  · 142ms · ▸
 * Click anywhere on the summary → expand into raw args + result panes.
 *
 * Replaces the prior boxed card-in-card. Saves ~70% vertical space at
 * idle and keeps the latency / status surface in one row, which is the
 * convergent pattern across Cursor, Vercel v0, and Linear AI.
 */
interface Props {
  call: ToolCall;
  onDeferredToolDecision?: (
    toolCallId: string,
    action: "approve" | "deny",
    message?: string,
  ) => void;
}

export function ToolCallCard({ call, onDeferredToolDecision }: Props) {
  const detailsRef = useRef<HTMLDetailsElement | null>(null);
  const name = call.name || "unknown_tool";
  const argsSummary = summarizeArgs(call.argsJson);
  const isPendingApproval = call.status === "pending_approval" && call.approval?.status === "pending";
  const latencyText = typeof call.latencyMs === "number" && Number.isFinite(call.latencyMs)
    ? `${call.latencyMs}ms`
    : null;
  const costText = typeof call.costUsd === "number" && Number.isFinite(call.costUsd)
    ? `$${call.costUsd.toFixed(5)}`
    : null;

  const dotTone =
    call.status === "error"            ? "bg-vc-error" :
    call.status === "pending_approval" ? "bg-vc-accent" :
    call.status === "running"          ? "bg-vc-progress motion-safe:animate-pulse" :
    /* done */                  "bg-vc-success";
  const statusText =
    call.status === "pending_approval" ? "approval" :
    call.status === "running" ? "running" :
    call.status === "error" ? "blocked" :
    "done";

  useLayoutEffect(() => {
    if (isPendingApproval && detailsRef.current) {
      detailsRef.current.open = true;
    }
  }, [call.id, isPendingApproval]);

  return (
    <details
      ref={detailsRef}
      className="group mt-3 rounded-sm bg-vc-soft/60 hover:bg-vc-soft [&>summary::-webkit-details-marker]:hidden"
    >
      <summary className="flex cursor-pointer select-none items-center gap-2 px-2 py-1 font-mono text-[12.5px] leading-normal">
        <span aria-hidden="true" className={`h-1.5 w-1.5 shrink-0 rounded-full ${dotTone}`} />
        <span className="shrink-0 text-vc-text">{name}</span>
        {argsSummary && (
          <span className="min-w-0 flex-1 truncate text-vc-muted">{argsSummary}</span>
        )}
        <span className="ml-auto flex shrink-0 items-center gap-2 text-[11px] text-vc-muted">
          <span>{statusText}</span>
          {latencyText && <span>{latencyText}</span>}
          {costText && <span>{costText}</span>}
          <span aria-hidden="true" className="transition-transform group-open:rotate-90">▸</span>
        </span>
      </summary>

      <div className="space-y-2 border-t border-vc-divider/60 px-2 py-2 text-[12px]">
        {call.argsJson && <Block label="args" body={call.argsJson} />}
        {isPendingApproval && onDeferredToolDecision && (
          <div className="flex flex-wrap items-center gap-2 rounded-sm border border-vc-accent/35 bg-vc-accentSoft/70 px-2 py-2">
            <span className="min-w-0 flex-1 font-mono text-[11px] uppercase tracking-[0.04em] text-vc-muted">
              waiting for approval
            </span>
            <button
              type="button"
              onClick={() => onDeferredToolDecision(call.id, "deny", "Denied by user.")}
              className="rounded-sm border border-vc-border bg-vc-panel px-2 py-1 font-mono text-[11px] uppercase tracking-[0.04em] text-vc-muted transition hover:border-vc-error/60 hover:text-vc-error"
            >
              deny
            </button>
            <button
              type="button"
              onClick={() => onDeferredToolDecision(call.id, "approve")}
              className="rounded-sm border border-vc-accent/50 bg-vc-accent/10 px-2 py-1 font-mono text-[11px] uppercase tracking-[0.04em] text-vc-accent transition hover:border-vc-accent hover:text-vc-text"
            >
              approve
            </button>
          </div>
        )}
        {call.resultJson && call.status === "done" && (
          <Block label="result" body={call.resultJson} />
        )}
        {call.error && (
          <p
            role="alert"
            className="rounded-sm border border-vc-error/40 bg-vc-error/10 px-2 py-1.5 font-mono text-vc-error"
          >
            {call.error}
          </p>
        )}
      </div>
    </details>
  );
}

function Block({ label, body }: { label: string; body: string }) {
  return (
    <div>
      <p className="mb-1 font-mono text-[10.5px] uppercase tracking-[0.04em] text-vc-muted">
        {label}
      </p>
      <pre className="overflow-x-auto rounded-sm bg-vc-bg px-2 py-1.5 font-mono text-[12px] leading-normal text-vc-muted">
        {body}
      </pre>
    </div>
  );
}

function summarizeArgs(argsJson: string): string {
  // Args render in the collapsed row as a one-liner: e.g. {a:1,b:"x"} → (a=1, b="x").
  // Falls back to the raw string when parsing fails so users still see something useful.
  if (!argsJson || !argsJson.trim()) return "";
  let parsed: unknown;
  try {
    parsed = JSON.parse(argsJson);
  } catch {
    return collapseWhitespace(argsJson);
  }
  if (!parsed || typeof parsed !== "object" || Array.isArray(parsed)) {
    return collapseWhitespace(JSON.stringify(parsed));
  }
  const entries = Object.entries(parsed as Record<string, unknown>);
  if (entries.length === 0) return "";
  const parts = entries.map(([k, v]) => `${k}=${formatValue(v)}`);
  return `(${parts.join(", ")})`;
}

function formatValue(v: unknown): string {
  if (typeof v === "string") {
    return v.length > 40 ? `"${v.slice(0, 37)}…"` : `"${v}"`;
  }
  if (v === null) return "null";
  if (typeof v === "object") return Array.isArray(v) ? `[${v.length}]` : "{…}";
  return String(v);
}

function collapseWhitespace(s: string): string {
  return s.replace(/\s+/g, " ").trim();
}
