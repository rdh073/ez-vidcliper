/**
 * Brand template manager: list / create / edit / delete saved caption styles.
 *
 * Templates are sent as `template_id` on the next job submission (handled by
 * JobForm) and applied at render time. This panel is the editor for them; it
 * does not modify currently-rendering jobs.
 */
import { useEffect, useState } from "react";

import { brandTemplateContextAttachment } from "../../lib/agent-context-attachments";
import { api } from "../../lib/api";
import { useAgentStore } from "../../store/useAgentStore";
import { useAppStore } from "../../store/useAppStore";
import type { BrandTemplate } from "../../types";
import { SearchableCombobox } from "../SearchableCombobox";

const LOGO_POSITION_OPTIONS: Array<{ value: BrandTemplate["logo_position"]; label: string }> = [
  { value: "top-left", label: "Top-left" },
  { value: "top-right", label: "Top-right" },
  { value: "bottom-left", label: "Bottom-left" },
  { value: "bottom-right", label: "Bottom-right" },
];

export function BrandTemplatePanel() {
  const setError = useAppStore((s) => s.setError);
  const addDraftContextAttachment = useAgentStore((s) => s.addDraftContextAttachment);
  const [templates, setTemplates] = useState<BrandTemplate[]>([]);
  const [loading, setLoading] = useState(true);
  const [editing, setEditing] = useState<BrandTemplate | null>(null);
  const [creating, setCreating] = useState(false);

  useEffect(() => {
    let cancelled = false;
    api.listTemplates()
      .then((r) => { if (!cancelled) setTemplates(r.templates); })
      .catch((e) => setError(String(e)))
      .finally(() => { if (!cancelled) setLoading(false); });
    return () => { cancelled = true; };
  }, [setError]);

  async function refresh() {
    try {
      const r = await api.listTemplates();
      setTemplates(r.templates);
    } catch (e) {
      setError(String(e));
    }
  }

  async function handleDelete(id: number) {
    if (!confirm("Delete this template?")) return;
    try {
      await api.deleteTemplate(id);
      setTemplates((prev) => prev.filter((t) => t.id !== id));
      if (editing?.id === id) setEditing(null);
    } catch (e) {
      setError(String(e));
    }
  }

  if (loading) {
    return <p className="text-xs text-vc-muted">Loading templates...</p>;
  }

  if (creating) {
    return (
      <TemplateEditor
        template={null}
        onSave={async () => { await refresh(); setCreating(false); }}
        onCancel={() => setCreating(false)}
      />
    );
  }

  if (editing) {
    return (
      <TemplateEditor
        template={editing}
        onSave={async () => { await refresh(); setEditing(null); }}
        onCancel={() => setEditing(null)}
      />
    );
  }

  return (
    <div className="space-y-3">
      <div className="flex items-center justify-between gap-2">
        <button
          type="button"
          onClick={() => setCreating(true)}
          className="min-w-0 flex-1 rounded-md border border-dashed border-vc-borderStrong px-3 py-3 text-sm text-vc-muted transition hover:border-vc-accent hover:text-vc-accent"
        >
          New brand template
        </button>
      </div>

      {templates.length === 0 && (
        <p className="text-[0.78rem] text-vc-faint">
          No templates yet. Save a caption style here to apply it across runs.
        </p>
      )}

      <ul className="space-y-1.5">
        {templates.map((t) => (
          <li key={t.id}>
            <div className="flex items-center justify-between gap-2 rounded-md border border-vc-border bg-vc-soft p-3">
              <div className="flex min-w-0 items-center gap-3">
                <Swatch hex={ass2css(t.caption_primary_color)} />
                <div className="min-w-0">
                  <p className="truncate text-sm text-vc-text">{t.name}</p>
                  <p className="truncate font-mono text-[0.65rem] text-vc-faint">
                    {t.caption_font_name}, {Math.round(t.caption_font_size_pct * 1000) / 10}%
                  </p>
                </div>
              </div>
              <div className="flex shrink-0 gap-1">
                <button
                  type="button"
                  onClick={() => addDraftContextAttachment(brandTemplateContextAttachment(t))}
                  className="rounded-sm border border-vc-border bg-vc-bg px-2 py-1 font-mono text-[0.62rem] uppercase text-vc-muted transition hover:border-vc-accent hover:text-vc-accent"
                >
                  Send
                </button>
                <button
                  type="button"
                  onClick={() => setEditing(t)}
                  className="rounded-md border border-vc-border bg-vc-bg px-2 py-1 text-[0.7rem] text-vc-muted transition hover:border-vc-borderStrong hover:text-vc-text"
                >
                  Edit
                </button>
                <button
                  type="button"
                  onClick={() => handleDelete(t.id)}
                  className="rounded-md border border-vc-border bg-vc-bg px-2 py-1 text-[0.7rem] text-vc-muted transition hover:border-vc-error/40 hover:text-vc-error"
                >
                  Delete
                </button>
              </div>
            </div>
          </li>
        ))}
      </ul>
    </div>
  );
}

// Editor

interface EditorProps {
  template: BrandTemplate | null;
  onSave: () => void;
  onCancel: () => void;
}

function TemplateEditor({ template, onSave, onCancel }: EditorProps) {
  const setError = useAppStore((s) => s.setError);
  const [name, setName] = useState(template?.name ?? "");
  const [primary, setPrimary] = useState(ass2css(template?.caption_primary_color ?? "&H0000FFFF"));
  const [outline, setOutline] = useState(ass2css(template?.caption_outline_color ?? "&H00000000"));
  const [fontPct, setFontPct] = useState((template?.caption_font_size_pct ?? 0.05).toFixed(3));
  const [outlineW, setOutlineW] = useState(String(template?.caption_outline_width ?? 6));
  // Phase 4 fields
  const [logoPath, setLogoPath] = useState(template?.logo_path ?? "");
  const [logoPos, setLogoPos] = useState(template?.logo_position ?? "top-right");
  const [logoScale, setLogoScale] = useState(String(template?.logo_scale_pct ?? 0.08));
  const [logoOpacity, setLogoOpacity] = useState(String(template?.logo_opacity ?? 0.85));
  const [ctaText, setCtaText] = useState(template?.cta_text ?? "");
  const [ctaDur, setCtaDur] = useState(String(template?.cta_duration_s ?? 3));
  const [introPath, setIntroPath] = useState(template?.intro_path ?? "");
  const [outroPath, setOutroPath] = useState(template?.outro_path ?? "");
  const [busy, setBusy] = useState(false);

  async function save() {
    if (!name.trim()) {
      setError("Template name is required");
      return;
    }
    setBusy(true);
    setError(null);
    try {
      const payload = {
        name: name.trim(),
        caption_primary_color: css2ass(primary),
        caption_outline_color: css2ass(outline),
        caption_font_size_pct: parseFloat(fontPct),
        caption_outline_width: parseInt(outlineW, 10),
        // Empty strings tell the renderer to skip the overlay.
        logo_path: logoPath.trim(),
        logo_position: logoPos,
        logo_scale_pct: parseFloat(logoScale) || 0.08,
        logo_opacity: parseFloat(logoOpacity) || 0.85,
        cta_text: ctaText.trim(),
        cta_duration_s: parseFloat(ctaDur) || 3,
        intro_path: introPath.trim(),
        outro_path: outroPath.trim(),
      };
      if (template) {
        await api.patchTemplate(template.id, payload);
      } else {
        await api.createTemplate(payload);
      }
      onSave();
    } catch (e) {
      setError(String(e));
    } finally {
      setBusy(false);
    }
  }

  return (
    <div className="space-y-3">
      <Field label="Name">
        <input
          autoFocus
          value={name}
          onChange={(e) => setName(e.target.value)}
          maxLength={80}
          placeholder="e.g. Hormozi Pop"
          className="block w-full rounded-md border border-vc-border bg-vc-soft px-3 py-2 text-sm focus:border-vc-accent focus:ring-2 focus:ring-vc-accent/20"
        />
      </Field>

      <div className="grid grid-cols-2 gap-2">
        <Field label="Primary color">
          <input
            type="color"
            value={primary}
            onChange={(e) => setPrimary(e.target.value)}
            className="block h-10 w-full cursor-pointer rounded-md border border-vc-border bg-vc-soft"
          />
        </Field>
        <Field label="Outline color">
          <input
            type="color"
            value={outline}
            onChange={(e) => setOutline(e.target.value)}
            className="block h-10 w-full cursor-pointer rounded-md border border-vc-border bg-vc-soft"
          />
        </Field>
      </div>

      <div className="grid grid-cols-2 gap-2">
        <Field label="Font size %">
          <input
            type="number"
            step="0.005"
            min="0.01"
            max="0.49"
            value={fontPct}
            onChange={(e) => setFontPct(e.target.value)}
            className="block w-full rounded-md border border-vc-border bg-vc-soft px-3 py-2 font-mono text-sm focus:border-vc-accent focus:ring-2 focus:ring-vc-accent/20"
          />
        </Field>
        <Field label="Outline width">
          <input
            type="number"
            step="1"
            min="0"
            max="20"
            value={outlineW}
            onChange={(e) => setOutlineW(e.target.value)}
            className="block w-full rounded-md border border-vc-border bg-vc-soft px-3 py-2 font-mono text-sm focus:border-vc-accent focus:ring-2 focus:ring-vc-accent/20"
          />
        </Field>
      </div>

      {/* Preview */}
      <div className="rounded-md border border-vc-border bg-vc-bg p-4 text-center">
        <p
          className="inline-block font-bold uppercase"
          style={{
            color: primary,
            WebkitTextStroke: `${parseInt(outlineW, 10) || 1}px ${outline}`,
            fontSize: "1.25rem",
            letterSpacing: "0",
          }}
        >
          PREVIEW
        </p>
      </div>

      {/* Branding overlays */}
      <details className="rounded-md border border-vc-border bg-vc-bg p-3 text-xs [&>summary::-webkit-details-marker]:hidden">
        <summary className="cursor-pointer select-none font-mono text-[0.65rem] uppercase text-vc-faint">
          Logo + CTA + intro/outro
        </summary>
        <div className="mt-3 space-y-3">
          <Field label="Logo path (PNG with transparency works best)">
            <input
              value={logoPath}
              onChange={(e) => setLogoPath(e.target.value)}
              placeholder="/abs/path/to/logo.png (leave blank to disable)"
              className="block w-full rounded-md border border-vc-border bg-vc-soft px-3 py-2 font-mono text-[0.78rem] focus:border-vc-accent focus:ring-2 focus:ring-vc-accent/20"
            />
          </Field>

          <div className="grid grid-cols-3 gap-2">
            <div className="block">
              <span className="mb-1 block font-mono text-[0.6rem] uppercase text-vc-faint">
                Position
              </span>
              <SearchableCombobox
                value={logoPos}
                onChange={(next) => setLogoPos(next as BrandTemplate["logo_position"])}
                options={LOGO_POSITION_OPTIONS}
                allowCustom={false}
                allowClear={false}
                placeholder="Pick position"
              />
            </div>
            <Field label="Scale %">
              <input
                type="number" step="0.01" min="0.01" max="0.49"
                value={logoScale}
                onChange={(e) => setLogoScale(e.target.value)}
                className="block w-full rounded-md border border-vc-border bg-vc-soft px-2 py-2 font-mono text-xs focus:border-vc-accent"
              />
            </Field>
            <Field label="Opacity">
              <input
                type="number" step="0.05" min="0" max="1"
                value={logoOpacity}
                onChange={(e) => setLogoOpacity(e.target.value)}
                className="block w-full rounded-md border border-vc-border bg-vc-soft px-2 py-2 font-mono text-xs focus:border-vc-accent"
              />
            </Field>
          </div>

          <div className="grid grid-cols-[1fr_auto] gap-2">
            <Field label="CTA text (last N seconds)">
              <input
                value={ctaText}
                onChange={(e) => setCtaText(e.target.value)}
                placeholder="e.g. FOLLOW @CLIPER"
                maxLength={120}
                className="block w-full rounded-md border border-vc-border bg-vc-soft px-3 py-2 text-sm focus:border-vc-accent focus:ring-2 focus:ring-vc-accent/20"
              />
            </Field>
            <Field label="Duration (s)">
              <input
                type="number" step="0.5" min="0" max="15"
                value={ctaDur}
                onChange={(e) => setCtaDur(e.target.value)}
                className="block w-20 rounded-md border border-vc-border bg-vc-soft px-2 py-2 font-mono text-xs focus:border-vc-accent"
              />
            </Field>
          </div>

          <Field label="Intro file (mp4, optional)">
            <input
              value={introPath}
              onChange={(e) => setIntroPath(e.target.value)}
              placeholder="/abs/path/to/intro.mp4"
              className="block w-full rounded-md border border-vc-border bg-vc-soft px-3 py-2 font-mono text-[0.78rem] focus:border-vc-accent focus:ring-2 focus:ring-vc-accent/20"
            />
          </Field>
          <Field label="Outro file (mp4, optional)">
            <input
              value={outroPath}
              onChange={(e) => setOutroPath(e.target.value)}
              placeholder="/abs/path/to/outro.mp4"
              className="block w-full rounded-md border border-vc-border bg-vc-soft px-3 py-2 font-mono text-[0.78rem] focus:border-vc-accent focus:ring-2 focus:ring-vc-accent/20"
            />
          </Field>
        </div>
      </details>

      <div className="flex gap-2 pt-1">
        <button
          type="button"
          onClick={save}
          disabled={busy}
          className="flex-1 rounded-md bg-vc-accent px-3 py-2 text-xs font-semibold text-vc-accentFg transition-colors hover:bg-vc-accentHover disabled:opacity-40"
        >
          {busy ? "Saving..." : template ? "Save" : "Create"}
        </button>
        <button
          type="button"
          onClick={onCancel}
          className="rounded-md border border-vc-border bg-vc-soft px-3 py-2 text-xs text-vc-muted transition hover:border-vc-borderStrong hover:text-vc-text"
        >
          Cancel
        </button>
      </div>
    </div>
  );
}

// Helpers

function Field({ label, children }: { label: string; children: React.ReactNode }) {
  return (
    <label className="block">
      <span className="mb-1 block font-mono text-[0.6rem] uppercase text-vc-faint">
        {label}
      </span>
      {children}
    </label>
  );
}

function Swatch({ hex }: { hex: string }) {
  return (
    <span
      aria-hidden="true"
      className="block h-7 w-7 shrink-0 rounded-md border border-vc-borderStrong"
      style={{ background: hex }}
    />
  );
}

/** Convert ASS BGR (`&HAABBGGRR`) to CSS RGB (`#RRGGBB`). */
function ass2css(ass: string): string {
  const m = ass.match(/^&H([0-9A-Fa-f]{2})([0-9A-Fa-f]{2})([0-9A-Fa-f]{2})([0-9A-Fa-f]{2})$/);
  if (!m) return "#FFFFFF";
  const [, , bb, gg, rr] = m;  // alpha ignored for swatch display
  return `#${rr}${gg}${bb}`.toUpperCase();
}

/** Convert CSS RGB (`#RRGGBB`) back to ASS BGR (`&H00BBGGRR`, alpha=00). */
function css2ass(css: string): string {
  const m = css.match(/^#([0-9A-Fa-f]{2})([0-9A-Fa-f]{2})([0-9A-Fa-f]{2})$/);
  if (!m) return "&H00FFFFFF";
  const [, rr, gg, bb] = m;
  return `&H00${bb}${gg}${rr}`.toUpperCase();
}
