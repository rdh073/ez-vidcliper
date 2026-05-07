import { useEffect, useRef, useState } from "react";

import type { AgentContextAttachment, AgentMultimodalAttachment } from "./types";

export interface ContextSource {
  kind: AgentContextAttachment["kind"];
  label: string;
  hint: string;
  disabled?: boolean;
  onCreate: () => Promise<AgentContextAttachment | null> | AgentContextAttachment | null;
}

interface Props {
  onSubmit: (
    text: string,
    contextAttachments: AgentContextAttachment[],
    attachments: AgentMultimodalAttachment[],
  ) => void;
  disabled?: boolean;
  onSlashOpen?: () => void;
  contextSources?: ContextSource[];
  contextAttachments?: AgentContextAttachment[];
  onAddContextAttachment?: (attachment: AgentContextAttachment) => void;
  onRemoveContextAttachment?: (id: string) => void;
  onClearContextAttachments?: () => void;
}

const MAX_INLINE_BYTES = 14 * 1024 * 1024;
const ACCEPTED_FILE_TYPES = [
  "image/*",
  "video/*",
  "application/pdf",
  "text/plain",
  "text/markdown",
  "text/csv",
  "application/json",
  ".pdf",
  ".txt",
  ".md",
  ".csv",
  ".json",
  ".doc",
  ".docx",
].join(",");

/**
 * Chat composer — Quiet Rail style.
 *
 * Paperclip is now only for real model attachments (image / video / docs).
 * Inspector snapshots live behind @ context mentions or "Send to chat" from
 * inspector panels, so prompt context and uploaded files stay visually distinct.
 */
export function Composer({
  onSubmit,
  disabled,
  onSlashOpen,
  contextSources = [],
  contextAttachments = [],
  onAddContextAttachment,
  onRemoveContextAttachment,
  onClearContextAttachments,
}: Props) {
  const ref = useRef<HTMLTextAreaElement | null>(null);
  const fileInputRef = useRef<HTMLInputElement | null>(null);
  const wasDisabledRef = useRef(Boolean(disabled));
  const [text, setText] = useState("");
  const [fileAttachments, setFileAttachments] = useState<AgentMultimodalAttachment[]>([]);
  const [contextOpen, setContextOpen] = useState(false);
  const [addingKind, setAddingKind] = useState<string | null>(null);
  const [fileError, setFileError] = useState<string | null>(null);

  const MIN_PX = 52;
  const MAX_PX = 240;

  function autoSize() {
    const el = ref.current;
    if (!el) return;
    el.style.height = "auto";
    el.style.height = `${Math.max(MIN_PX, Math.min(el.scrollHeight, MAX_PX))}px`;
  }

  useEffect(() => {
    autoSize();
  }, []);

  useEffect(() => {
    const wasDisabled = wasDisabledRef.current;
    const isDisabled = Boolean(disabled);
    wasDisabledRef.current = isDisabled;
    if (!wasDisabled || isDisabled) return;

    const frame = window.requestAnimationFrame(() => {
      ref.current?.focus();
    });
    return () => window.cancelAnimationFrame(frame);
  }, [disabled]);

  function handleKey(e: React.KeyboardEvent<HTMLTextAreaElement>) {
    if (e.key === "Enter" && !e.shiftKey) {
      e.preventDefault();
      submit();
      return;
    }
    if (e.key === "/" && text.length === 0) {
      e.preventDefault();
      onSlashOpen?.();
      return;
    }
    if (e.key === "@" && !e.ctrlKey && !e.metaKey && !e.altKey) {
      e.preventDefault();
      setContextOpen(true);
    }
  }

  function submit() {
    const hasContext = contextAttachments.length > 0;
    const hasFiles = fileAttachments.length > 0;
    const v = text.trim()
      || (hasContext ? "Use the attached inspector context." : "")
      || (hasFiles ? "Use the attached files." : "");
    if (!v || disabled) return;
    onSubmit(v, contextAttachments, fileAttachments);
    setText("");
    setFileAttachments([]);
    setContextOpen(false);
    setFileError(null);
    onClearContextAttachments?.();
    if (ref.current) ref.current.style.height = `${MIN_PX}px`;
  }

  async function addContext(source: ContextSource) {
    if (disabled || source.disabled || addingKind) return;
    setAddingKind(source.kind);
    try {
      const next = await source.onCreate();
      if (!next) return;
      onAddContextAttachment?.(next);
      setContextOpen(false);
      ref.current?.focus();
    } finally {
      setAddingKind(null);
    }
  }

  async function handleFilePicked(e: React.ChangeEvent<HTMLInputElement>) {
    const files = Array.from(e.target.files ?? []);
    e.target.value = "";
    if (files.length === 0) return;

    setFileError(null);
    try {
      const remaining = Math.max(0, 8 - fileAttachments.length);
      const next = await Promise.all(files.slice(0, remaining).map(fileToAttachment));
      setFileAttachments((prev) => {
        const merged = [...prev];
        for (const item of next) {
          const existing = merged.findIndex((old) =>
            old.filename === item.filename && old.size === item.size,
          );
          if (existing >= 0) merged.splice(existing, 1);
          merged.push(item);
        }
        return merged.slice(-8);
      });
    } catch (err) {
      setFileError(String(err instanceof Error ? err.message : err));
    }
  }

  const canSend =
    (text.trim().length > 0 || contextAttachments.length > 0 || fileAttachments.length > 0)
    && !disabled;
  const attachmentCount = contextAttachments.length + fileAttachments.length;

  return (
    <form
      onSubmit={(e) => { e.preventDefault(); submit(); }}
      className="shrink-0 border-t border-vc-divider bg-vc-panel/95 px-3 py-2.5 shadow-vc-flat"
    >
      <div className="mx-auto w-full max-w-[760px] rounded-md border border-vc-border bg-vc-sunken transition-colors focus-within:border-vc-accent">
        {(contextAttachments.length > 0 || fileAttachments.length > 0 || fileError) && (
          <div className="space-y-1.5 border-b border-vc-divider/70 px-2 py-2">
            {fileAttachments.length > 0 && (
              <div className="flex flex-wrap gap-1.5">
                {fileAttachments.map((item) => (
                  <AttachmentChip
                    key={item.id}
                    tone="file"
                    label={item.kind}
                    title={`${item.filename}${item.size ? ` (${fmtSize(item.size)})` : ""}`}
                    onRemove={() =>
                      setFileAttachments((prev) => prev.filter((x) => x.id !== item.id))
                    }
                  />
                ))}
              </div>
            )}
            {contextAttachments.length > 0 && (
              <div className="flex flex-wrap gap-1.5">
                {contextAttachments.map((item) => (
                  <AttachmentChip
                    key={item.id}
                    tone="context"
                    label={`@${item.kind}`}
                    title={item.title}
                    onRemove={() => onRemoveContextAttachment?.(item.id)}
                  />
                ))}
              </div>
            )}
            {fileError && (
              <p className="px-1 font-mono text-[10.5px] text-vc-error">{fileError}</p>
            )}
          </div>
        )}

        <textarea
          ref={ref}
          rows={3}
          value={text}
          onChange={(e) => { setText(e.target.value); autoSize(); }}
          onKeyDown={handleKey}
          name="agentPrompt"
          placeholder="Ask about jobs, clips, or paste a source URL. Type @ for inspector context."
          disabled={disabled}
          aria-label="Message agent"
          data-agent-composer="true"
          className="block w-full resize-none bg-transparent px-3 py-2.5 text-[14px] leading-[1.55] text-vc-text placeholder:text-vc-muted focus:outline-hidden disabled:cursor-not-allowed disabled:opacity-60"
          style={{ minHeight: `${MIN_PX}px`, maxHeight: `${MAX_PX}px` }}
        />

        <div className="flex items-center gap-2 border-t border-vc-divider/70 px-2 py-1.5">
          <button
            type="button"
            title="Slash commands"
            aria-label="Open slash commands"
            onClick={onSlashOpen}
            disabled={disabled}
            className="inline-flex h-8 w-8 items-center justify-center rounded-sm border border-vc-border bg-vc-soft font-mono text-[12px] text-vc-muted transition hover:border-vc-borderStrong hover:text-vc-text disabled:cursor-not-allowed disabled:opacity-50"
          >
            /
          </button>
          <div className="relative">
            <button
              type="button"
              title="Attach inspector context"
              aria-label="Attach inspector context"
              aria-haspopup="menu"
              aria-expanded={contextOpen}
              onClick={() => setContextOpen((v) => !v)}
              disabled={disabled || contextSources.length === 0}
              className="inline-flex h-8 w-8 items-center justify-center rounded-sm border border-vc-border bg-vc-soft font-mono text-[13px] text-vc-muted transition hover:border-vc-borderStrong hover:text-vc-text disabled:cursor-not-allowed disabled:opacity-50"
            >
              @
            </button>
            {contextOpen && (
              <>
                <button
                  type="button"
                  tabIndex={-1}
                  aria-label="Close context menu"
                  className="fixed inset-0 z-30"
                  onClick={() => setContextOpen(false)}
                />
                <div
                  role="menu"
                  className="absolute bottom-full left-0 z-40 mb-1 w-72 overflow-hidden rounded-md border border-vc-borderStrong bg-vc-panel p-1 shadow-vc"
                >
                  <div className="border-b border-vc-divider px-2 py-1.5">
                    <p className="font-mono text-[10px] uppercase tracking-[0.08em] text-vc-faint">
                      Inspector context
                    </p>
                  </div>
                  {contextSources.map((source) => (
                    <button
                      key={source.kind}
                      type="button"
                      role="menuitem"
                      disabled={disabled || source.disabled || addingKind !== null}
                      onClick={() => void addContext(source)}
                      className="flex w-full items-start gap-2 rounded px-2 py-2 text-left transition hover:bg-vc-raised disabled:cursor-not-allowed disabled:opacity-45"
                    >
                      <span className="mt-0.5 w-12 shrink-0 font-mono text-[10px] uppercase text-vc-accent">
                        @{source.kind}
                      </span>
                      <span className="min-w-0">
                        <span className="block text-xs text-vc-text">
                          {addingKind === source.kind ? "Attaching..." : source.label}
                        </span>
                        <span className="block text-[11px] leading-snug text-vc-muted">
                          {source.hint}
                        </span>
                      </span>
                    </button>
                  ))}
                </div>
              </>
            )}
          </div>
          <button
            type="button"
            title="Attach image, video, or document"
            aria-label="Attach image, video, or document"
            onClick={() => fileInputRef.current?.click()}
            disabled={disabled || fileAttachments.length >= 8}
            className="inline-flex h-8 w-8 items-center justify-center rounded-sm border border-vc-border bg-vc-soft text-vc-muted transition hover:border-vc-borderStrong hover:text-vc-text disabled:cursor-not-allowed disabled:opacity-50"
          >
            <PaperclipIcon />
          </button>
          <input
            ref={fileInputRef}
            type="file"
            multiple
            accept={ACCEPTED_FILE_TYPES}
            onChange={handleFilePicked}
            className="hidden"
          />
          <span className="font-mono text-[11px] text-vc-faint" aria-live="polite">
            {disabled ? "waiting" : `${text.trim().length}`}
            {attachmentCount > 0 ? ` / ${attachmentCount} attached` : ""}
          </span>
          <button
            type="submit"
            disabled={!canSend}
            className="ml-auto inline-flex h-8 items-center rounded-sm bg-vc-accent px-3 text-[12px] font-semibold text-vc-accentFg transition hover:bg-vc-accentHover disabled:cursor-not-allowed disabled:opacity-40"
          >
            Send
          </button>
        </div>
      </div>
    </form>
  );
}

function AttachmentChip({
  label,
  title,
  tone,
  onRemove,
}: {
  label: string;
  title: string;
  tone: "context" | "file";
  onRemove: () => void;
}) {
  return (
    <span
      className="inline-flex min-w-0 max-w-full items-center gap-1.5 rounded-sm border border-vc-border bg-vc-soft px-2 py-1 font-mono text-[11px] text-vc-text"
      title={title}
    >
      <span className={`shrink-0 uppercase ${tone === "file" ? "text-vc-progress" : "text-vc-accent"}`}>
        {label}
      </span>
      <span className="min-w-0 truncate">{title}</span>
      <button
        type="button"
        aria-label={`Remove ${title}`}
        onClick={onRemove}
        className="shrink-0 text-vc-muted transition hover:text-vc-text"
      >
        x
      </button>
    </span>
  );
}

async function fileToAttachment(file: File): Promise<AgentMultimodalAttachment> {
  const kind = attachmentKindFor(file);
  if (!kind) {
    throw new Error(`${file.name} is not an image, video, or document.`);
  }
  if (file.size > MAX_INLINE_BYTES) {
    throw new Error(`${file.name} is larger than the 14 MB inline chat limit.`);
  }

  const mediaType = file.type || fallbackMediaType(file.name);
  return {
    id: `file:${file.name}:${file.size}:${file.lastModified}:${Date.now()}`,
    kind,
    filename: file.name,
    mediaType,
    dataBase64: await readBase64(file),
    size: file.size,
  };
}

function attachmentKindFor(file: File): AgentMultimodalAttachment["kind"] | null {
  const type = file.type.toLowerCase();
  const name = file.name.toLowerCase();
  if (type.startsWith("image/")) return "image";
  if (type.startsWith("video/")) return "video";
  if (
    type === "application/pdf"
    || type.startsWith("text/")
    || type === "application/json"
    || type === "application/msword"
    || type === "application/vnd.openxmlformats-officedocument.wordprocessingml.document"
    || /\.(pdf|txt|md|csv|json|doc|docx)$/.test(name)
  ) {
    return "document";
  }
  return null;
}

function fallbackMediaType(filename: string): string {
  const name = filename.toLowerCase();
  if (name.endsWith(".pdf")) return "application/pdf";
  if (name.endsWith(".json")) return "application/json";
  if (name.endsWith(".csv")) return "text/csv";
  if (name.endsWith(".md")) return "text/markdown";
  if (name.endsWith(".txt")) return "text/plain";
  if (name.endsWith(".doc")) return "application/msword";
  if (name.endsWith(".docx")) {
    return "application/vnd.openxmlformats-officedocument.wordprocessingml.document";
  }
  return "application/octet-stream";
}

function readBase64(file: File): Promise<string> {
  return new Promise((resolve, reject) => {
    const reader = new FileReader();
    reader.onerror = () => reject(new Error(`Failed to read ${file.name}`));
    reader.onload = () => {
      const result = String(reader.result || "");
      const comma = result.indexOf(",");
      if (comma < 0) {
        reject(new Error(`Failed to encode ${file.name}`));
        return;
      }
      resolve(result.slice(comma + 1));
    };
    reader.readAsDataURL(file);
  });
}

function fmtSize(bytes: number): string {
  if (bytes < 1024) return `${bytes} B`;
  if (bytes < 1024 * 1024) return `${(bytes / 1024).toFixed(1)} KB`;
  return `${(bytes / 1024 / 1024).toFixed(1)} MB`;
}

function PaperclipIcon() {
  return (
    <svg
      aria-hidden="true"
      viewBox="0 0 24 24"
      className="h-3.5 w-3.5"
      fill="none"
      stroke="currentColor"
      strokeWidth="2"
      strokeLinecap="round"
      strokeLinejoin="round"
    >
      <path d="m21.4 11.6-8.8 8.8a6 6 0 0 1-8.5-8.5l9.9-9.9a4 4 0 0 1 5.7 5.7l-9.9 9.9a2 2 0 0 1-2.8-2.8l8.8-8.8" />
    </svg>
  );
}
