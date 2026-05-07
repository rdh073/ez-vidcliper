import { useEffect, useId, useMemo, useRef, useState } from "react";

import type { SettingsOption } from "../lib/api";

interface Props {
  value: string;
  onChange: (v: string) => void;
  options: Array<string | SettingsOption>;
  placeholder?: string;
  disabled?: boolean;
  /** Allow committing arbitrary typed text that isn't in the catalog
   *  (true for language codes / custom HF model tags). */
  allowCustom?: boolean;
  /** Strict closed-list pickers should not expose an empty clear action. */
  allowClear?: boolean;
}

interface NormOpt {
  value: string;
  label: string;
  kind?: "local" | "external";
  unconfigured?: boolean;
}

function normalize(opts: Array<string | SettingsOption>): NormOpt[] {
  return opts.map((o) => {
    if (typeof o === "string") return { value: o, label: o };
    return {
      value: o.value,
      label: o.label ?? o.value,
      kind: o.kind,
      unconfigured: !!o.unconfigured,
    };
  });
}

/**
 * Searchable dropdown with rich rows. Built to the WAI-ARIA combobox
 * pattern (role=combobox, aria-expanded, aria-controls, aria-activedescendant
 * on the input; role=listbox + role=option in the popup). DOM focus stays
 * on the input the whole time — typeahead and filtering keep working
 * while the active option is tracked via aria-activedescendant.
 *
 * Replaces native dropdown surfaces where the browser-controlled option
 * popup would visually drift from the dark app shell.
 */
export function SearchableCombobox({
  value,
  onChange,
  options,
  placeholder,
  disabled,
  allowCustom = true,
  allowClear = true,
}: Props) {
  const norms = useMemo(() => normalize(options), [options]);
  const listboxId = useId();
  const inputId = `${listboxId}-input`;
  const inputRef = useRef<HTMLInputElement>(null);
  const wrapRef = useRef<HTMLDivElement>(null);
  const listRef = useRef<HTMLUListElement>(null);

  const [open, setOpen] = useState(false);
  const [openUp, setOpenUp] = useState(false);
  const [query, setQuery] = useState("");
  const [queryDirty, setQueryDirty] = useState(false);
  const [active, setActive] = useState(-1);

  // The visible label for the current value (e.g. "id — Indonesian"
  // when value="id") so the trigger reads cleanly when closed. Falls
  // back to the raw value when it's outside the catalog.
  const displayLabel = useMemo(() => {
    const hit = norms.find((o) => o.value === value);
    return hit ? hit.label : value;
  }, [norms, value]);

  // Filtered options shown in the listbox. Empty query = full list.
  // Match against both value AND label so users can type "indo" or "id".
  const filtered = useMemo(() => {
    const filterText = queryDirty ? query : "";
    if (!filterText.trim()) return norms;
    const q = filterText.toLowerCase();
    return norms.filter(
      (o) => o.value.toLowerCase().includes(q) || o.label.toLowerCase().includes(q),
    );
  }, [norms, query, queryDirty]);

  // Close on outside click. Only attach when open so we're not leaking
  // a doc listener for every combobox on the page.
  useEffect(() => {
    if (!open) return;
    const onDoc = (ev: MouseEvent) => {
      if (!wrapRef.current?.contains(ev.target as Node)) closeMenu();
    };
    document.addEventListener("mousedown", onDoc);
    return () => document.removeEventListener("mousedown", onDoc);
  }, [open]);

  // Reset the active highlight when the filtered list changes — sticky
  // index would point at the wrong option after filtering.
  useEffect(() => {
    setActive(filtered.length > 0 ? 0 : -1);
  }, [filtered]);

  // Scroll the active option into view as the user arrows through.
  useEffect(() => {
    if (!open || active < 0 || !listRef.current) return;
    const list = listRef.current;
    const el = listRef.current.querySelector<HTMLElement>(
      `[data-idx="${active}"]`,
    );
    if (!el) return;

    const optionTop = el.offsetTop;
    const optionBottom = optionTop + el.offsetHeight;
    const viewTop = list.scrollTop;
    const viewBottom = viewTop + list.clientHeight;

    if (optionTop < viewTop) {
      list.scrollTop = optionTop;
    } else if (optionBottom > viewBottom) {
      list.scrollTop = optionBottom - list.clientHeight;
    }
  }, [active, open]);

  function commit(v: string) {
    onChange(v);
    closeMenu();
  }

  function closeMenu() {
    setOpen(false);
    setQuery("");
    setQueryDirty(false);
  }

  function openMenu(selectCurrent = false) {
    const rect = wrapRef.current?.getBoundingClientRect();
    setOpenUp(rect ? rect.top > window.innerHeight * 0.5 : false);
    setOpen(true);
    setQuery("");
    setQueryDirty(false);
    if (selectCurrent) {
      window.requestAnimationFrame(() => inputRef.current?.select());
    }
  }

  function handleKey(e: React.KeyboardEvent<HTMLInputElement>) {
    if (e.key === "ArrowDown") {
      e.preventDefault();
      if (!open) {
        openMenu();
        return;
      }
      setActive((i) => (filtered.length === 0 ? -1 : (i + 1) % filtered.length));
    } else if (e.key === "ArrowUp") {
      e.preventDefault();
      if (!open) {
        openMenu();
        return;
      }
      setActive((i) =>
        filtered.length === 0 ? -1 : (i - 1 + filtered.length) % filtered.length,
      );
    } else if (e.key === "Home") {
      if (open) {
        e.preventDefault();
        setActive(filtered.length > 0 ? 0 : -1);
      }
    } else if (e.key === "End") {
      if (open) {
        e.preventDefault();
        setActive(filtered.length > 0 ? filtered.length - 1 : -1);
      }
    } else if (e.key === "Enter") {
      e.preventDefault();
      if (open && active >= 0 && active < filtered.length) {
        commit(filtered[active].value);
      } else if (allowCustom) {
        commit(query.trim());
      }
    } else if (e.key === "Escape") {
      if (open) {
        e.preventDefault();
        closeMenu();
      }
    } else if (e.key === "Tab") {
      // Tab away — commit the typed value if free-text is allowed and
      // the user has typed something distinct, otherwise just close.
      if (open) closeMenu();
    }
  }

  const inputValue = open && queryDirty ? query : displayLabel;
  const activeId =
    open && active >= 0 && active < filtered.length
      ? `${listboxId}-opt-${active}`
      : undefined;

  return (
    <div ref={wrapRef} className="relative">
      <div
        role="combobox"
        aria-expanded={open}
        aria-haspopup="listbox"
        aria-controls={listboxId}
        className={`flex items-center gap-1 rounded-sm border border-vc-border bg-vc-sunken pl-2 pr-1 transition focus-within:border-vc-accent ${
          disabled ? "cursor-not-allowed opacity-50" : ""
        }`}
      >
        <svg
          aria-hidden="true"
          width="13"
          height="13"
          viewBox="0 0 24 24"
          fill="none"
          stroke="currentColor"
          strokeWidth="2"
          strokeLinecap="round"
          strokeLinejoin="round"
          className="shrink-0 text-vc-muted"
        >
          <circle cx="11" cy="11" r="7" />
          <path d="m21 21-4.3-4.3" />
        </svg>
        <input
          id={inputId}
          ref={inputRef}
          type="text"
          value={inputValue}
          onChange={(e) => {
            setQuery(e.target.value);
            setQueryDirty(true);
            if (!open) setOpen(true);
          }}
          onFocus={() => openMenu(true)}
          onKeyDown={handleKey}
          disabled={disabled}
          placeholder={placeholder}
          autoComplete="off"
          spellCheck={false}
          aria-autocomplete="list"
          aria-activedescendant={activeId}
          title="Type to search"
          className="min-w-0 flex-1 bg-transparent px-1.5 py-1.5 font-mono text-[12.5px] text-vc-text placeholder:text-vc-muted focus:outline-hidden disabled:cursor-not-allowed"
        />
        {!open && !value && (
          <span className="hidden shrink-0 font-mono text-[10px] text-vc-faint sm:inline">
            type to search
          </span>
        )}
        {allowClear && value && !disabled && (
          <button
            type="button"
            onClick={() => commit("")}
            aria-label="Clear"
            className="rounded-sm px-1 text-[11px] text-vc-muted transition hover:text-vc-text"
          >
            ×
          </button>
        )}
        <button
          type="button"
          onMouseDown={(e) => e.preventDefault()}
          onClick={() => {
            if (disabled) return;
            if (open) {
              closeMenu();
            } else {
              openMenu(true);
              inputRef.current?.focus();
            }
          }}
          aria-label={open ? "Close options" : "Open options"}
          tabIndex={-1}
          className="px-1 text-[10px] text-vc-muted transition hover:text-vc-text"
        >
          ▾
        </button>
      </div>

      {open && (
        <div
          className={`absolute left-0 right-0 z-30 overflow-hidden rounded-md border border-vc-border bg-vc-raised shadow-lg ${
            openUp ? "bottom-full mb-1" : "top-full mt-1"
          }`}
        >
        <ul
          ref={listRef}
          id={listboxId}
          role="listbox"
          className="max-h-56 overflow-y-auto py-1"
        >
          {filtered.length === 0 ? (
            <li className="px-2 py-1.5 font-mono text-[11.5px] text-vc-muted">
              {allowCustom ? "No match — press Enter to use what you typed" : "No matches"}
            </li>
          ) : (
            filtered.map((o, idx) => {
              const id = `${listboxId}-opt-${idx}`;
              const isActive = idx === active;
              const isSelected = o.value === value;
              return (
                <li
                  key={o.value}
                  id={id}
                  role="option"
                  aria-selected={isSelected}
                  data-idx={idx}
                  onMouseDown={(e) => {
                    // mousedown not click — click fires after blur which
                    // would close the popover before we can commit.
                    e.preventDefault();
                    commit(o.value);
                  }}
                  onMouseEnter={() => setActive(idx)}
                  className={`flex cursor-pointer items-center gap-2 px-2 py-1 font-mono text-[12px] ${
                    isActive ? "bg-vc-accent/15 text-vc-text" : "text-vc-text"
                  }`}
                >
                  <span className="min-w-0 flex-1 truncate">
                    {o.label}
                  </span>
                  {o.kind && (
                    <span
                      className={`shrink-0 rounded-full px-1.5 py-0.5 text-[9.5px] uppercase tracking-[0.04em] ${
                        o.kind === "local"
                          ? "bg-vc-success/15 text-vc-success"
                          : "bg-vc-warn/15 text-vc-warn"
                      }`}
                    >
                      {o.kind}
                    </span>
                  )}
                  {o.unconfigured && (
                    <span className="shrink-0 rounded-full bg-vc-muted/15 px-1.5 py-0.5 text-[9.5px] uppercase tracking-[0.04em] text-vc-muted">
                      needs setup
                    </span>
                  )}
                  {isSelected && !isActive && (
                    <span aria-hidden="true" className="shrink-0 text-[11px] text-vc-accent">
                      ✓
                    </span>
                  )}
                </li>
              );
            })
          )}
        </ul>
        <div className="flex items-center justify-between gap-2 border-t border-vc-divider bg-vc-sunken px-2 py-1 font-mono text-[10px] uppercase tracking-[0.04em] text-vc-faint">
          <span>Type to search</span>
          <button
            type="button"
            onMouseDown={(e) => {
              e.preventDefault();
              closeMenu();
            }}
            className="rounded-sm border border-vc-border px-1.5 py-0.5 text-vc-muted transition hover:border-vc-borderStrong hover:text-vc-text"
          >
            Keep current
          </button>
        </div>
        </div>
      )}
    </div>
  );
}
