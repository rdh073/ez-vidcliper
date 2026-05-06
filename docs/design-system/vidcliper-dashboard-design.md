# VidCliper Dashboard Design System

## Preflight

| Check | Result |
| --- | --- |
| Mode | synthesize |
| Named brand | no |
| Top-ref coverage | VEED and Runway each cover about 45-55 percent; no single reference crossed the 70 percent brand-trace threshold |
| Two query shapes | yes: rationale query plus gallery query |
| Vision augment | yes: gallery search analyzed top 3 Mobbin screenshots |
| Anti-pattern search | yes: AI UX transparency/control and long-running progress UX |

## Reference Tier Table

| Reference | Tier | Date | Contribution |
| --- | --- | --- | --- |
| https://mobbin.com/explore/screens/d1773709-7b81-48c3-a107-ffd9586be59b | Tier 1 | date not listed | Runway editor screenshot: left tools, central canvas, right properties panel, bottom timeline |
| https://mobbin.com/explore/screens/a99e9f31-bfd6-4ce7-b5b0-6f15a2d4bf33 | Tier 1 | date not listed | VEED dashboard screenshot: sidebar, card grid, approachable AI creation entry points |
| https://mobbin.com/explore/screens/93cce5c1-3150-4535-936c-930a75693c85 | Tier 1 | date not listed | Lensa mobile editor screenshot: immersive preview, minimal controls, strong media-first hierarchy |
| https://www.behance.net/gallery/220383971/VidGen-AI-Video-Creation-UX-UI-Design-Dashboard | Tier 3 | 2025-03 | AI video creation dashboard concept for creators and marketers |
| https://dribbble.com/shots/25940048-ClipBot-AI-Video-Editing-Web-App | Tier 3 | 2025-04 | AI video editing entry flow and dark palette hints |
| https://pageflows.com/resources/progress-bar-ux/ | Tier 2 | 2024-07 | Progress bars make long-running work transparent and reassuring |
| https://mobbin.com/glossary/progress-indicator | Tier 2 | date not listed | Determinate vs indeterminate progress guidance for long tasks |
| https://pageflows.com/resources/dark-patterns/ | Tier 2 | 2025-01 | Avoid hidden costs, misleading actions, and buried critical information |

## Design Direction

VidCliper should feel like a focused creator workstation, not a generic SaaS dashboard. The interface should keep media and output clips visually dominant while making the AI pipeline legible: source, transcript, highlight selection, scene snap, face tracking, render, export.

The visual system keeps the current app's dark purple base, but sharpens it with high-contrast panels, yellow score/hook accents, and dense-but-readable creative-tool layouts inspired by Runway and VEED.

## Tokens

| Token | Value | Source |
| --- | --- | --- |
| `--bg` | `#080810` | Current app base and Runway dark editor convention |
| `--bg-soft` | `#0D0D18` | Current Streamlit panel tone |
| `--panel` | `#11111F` | VEED/Runway card and tool panel convention |
| `--panel-raised` | `#171729` | Inspector and active cards |
| `--border` | `#25253A` | Subtle editor borders from Mobbin references |
| `--border-strong` | `#3B3B5A` | Active/hover outlines |
| `--text` | `#F5F3FF` | High contrast text on dark UI |
| `--text-muted` | `#9A96B8` | Secondary metadata and helper text |
| `--text-faint` | `#65617F` | Disabled labels and separators |
| `--accent` | `#8B5CF6` | Existing VidCliper purple, VEED AI-card style |
| `--accent-2` | `#FACC15` | Karaoke active word and virality score highlight |
| `--accent-cyan` | `#22D3EE` | Processing/progress state |
| `--success` | `#34D399` | Completed clips and API checks |
| `--warn` | `#F59E0B` | Long-running warnings and quota notices |
| `--error` | `#F87171` | Failed jobs and invalid inputs |

## Typography

- Display/heading: `Inter Tight` 650-750 for compact dashboard hierarchy.
- Body/UI: `Inter` 400-600 for forms, cards, tabs, and metadata.
- Mono/logs: `JetBrains Mono` 400-600 for ffmpeg logs, timestamps, job IDs, and pipeline events.
- Google Fonts URL: `https://fonts.googleapis.com/css2?family=Inter:wght@400;500;600;700&family=Inter+Tight:wght@600;700&family=JetBrains+Mono:wght@400;500;600&display=swap`

## Style Rules

- Radius: `16px` for main cards, `12px` for controls, `999px` for status pills.
- Borders: use 1px borders more than shadows; this should feel like a pro tool, not a soft marketing page.
- Shadows: use only on floating previews or active modals: `0 24px 70px rgba(0,0,0,.42)`.
- Transitions: 140-180ms for hover/focus, 240ms for drawer/panel reveals.
- Density: medium-dense. More compact than a landing page, less cramped than a DAW/NLE timeline.
- Motion: progress shimmer and small panel transitions only. Avoid decorative AI sparkles during render.
- Icon style: thin-line icons with filled status dots for pipeline states.
- Copy tone: direct pipeline language: `Transcribing`, `Scoring highlights`, `Rendering clip 2/5`, not vague `AI magic happening`.

## Tailwind Config

```js
// tailwind.config.js
export default {
  theme: {
    extend: {
      colors: {
        vc: {
          bg: '#080810',
          soft: '#0D0D18',
          panel: '#11111F',
          raised: '#171729',
          border: '#25253A',
          borderStrong: '#3B3B5A',
          text: '#F5F3FF',
          muted: '#9A96B8',
          faint: '#65617F',
          accent: '#8B5CF6',
          score: '#FACC15',
          progress: '#22D3EE',
          success: '#34D399',
          warn: '#F59E0B',
          error: '#F87171',
        },
      },
      fontFamily: {
        sans: ['Inter', 'ui-sans-serif', 'system-ui'],
        display: ['Inter Tight', 'Inter', 'ui-sans-serif', 'system-ui'],
        mono: ['JetBrains Mono', 'ui-monospace', 'SFMono-Regular'],
      },
      boxShadow: {
        vc: '0 24px 70px rgba(0,0,0,.42)',
      },
      borderRadius: {
        vc: '16px',
      },
    },
  },
};
```

## CSS Imports

```css
@import url('https://fonts.googleapis.com/css2?family=Inter:wght@400;500;600;700&family=Inter+Tight:wght@600;700&family=JetBrains+Mono:wght@400;500;600&display=swap');
```

## Layout Preview

Desktop:

```text
┌────────────────────────────────────────────────────────────────────────────┐
│ Top bar: VidCliper AI | New Job | API status | Settings                   │
├──────────────┬──────────────────────────────────────┬──────────────────────┤
│ Pipeline     │ Main workspace                       │ Inspector            │
│              │                                      │                      │
│ 1 Source     │ ┌ Upload / URL card ───────────────┐ │ Job settings         │
│ 2 Audio      │ │ URL input, local upload, presets  │ │ clips, duration      │
│ 3 Transcript │ └──────────────────────────────────┘ │ reframe, toggles     │
│ 4 Highlights │                                      │                      │
│ 5 Render     │ ┌ Progress + event log ────────────┐ │ Brand template       │
│              │ │ stage percent, current action     │ │ caption style        │
│ Job history  │ └──────────────────────────────────┘ │ hook overlay         │
│              │                                      │                      │
│              │ ┌ Clip gallery ────────────────────┐ │ Selected clip        │
│              │ │ score cards, video previews, SRT  │ │ title, hook, times   │
│              │ └──────────────────────────────────┘ │ rerender button      │
└──────────────┴──────────────────────────────────────┴──────────────────────┘
```

Mobile:

```text
┌─────────────────────────────┐
│ Top bar + New Job           │
├─────────────────────────────┤
│ Source / settings accordion │
├─────────────────────────────┤
│ Progress stepper            │
├─────────────────────────────┤
│ Clip card 01                │
│ video preview               │
│ score, hook, downloads      │
├─────────────────────────────┤
│ Clip card 02                │
└─────────────────────────────┘
```

## HTML/Tailwind Wireframe Stub

```html
<main class="min-h-screen bg-vc-bg text-vc-text font-sans">
  <header class="flex items-center justify-between border-b border-vc-border px-5 py-4">
    <div>
      <p class="font-mono text-xs uppercase tracking-[0.2em] text-vc-score">VidCliper AI</p>
      <h1 class="font-display text-xl font-bold">Auto-clip workstation</h1>
    </div>
    <button class="rounded-xl bg-vc-accent px-4 py-2 text-sm font-semibold text-white">New job</button>
  </header>

  <section class="grid gap-4 p-4 lg:grid-cols-[220px_minmax(0,1fr)_320px]">
    <aside class="rounded-vc border border-vc-border bg-vc-panel p-4">
      <p class="mb-3 text-xs font-semibold uppercase tracking-[0.14em] text-vc-faint">Pipeline</p>
      <ol class="space-y-2 text-sm text-vc-muted">
        <li class="rounded-lg bg-vc-raised px-3 py-2 text-vc-text">1. Source</li>
        <li class="px-3 py-2">2. Transcribe</li>
        <li class="px-3 py-2">3. Score</li>
        <li class="px-3 py-2">4. Render</li>
      </ol>
    </aside>

    <div class="space-y-4">
      <section class="rounded-vc border border-vc-border bg-vc-panel p-5">
        <label class="text-sm font-medium text-vc-muted">Video URL or local file</label>
        <div class="mt-3 flex gap-2">
          <input class="min-w-0 flex-1 rounded-xl border border-vc-border bg-vc-soft px-4 py-3 text-sm outline-none focus:border-vc-accent" placeholder="https://youtube.com/watch?v=..." />
          <button class="rounded-xl border border-vc-borderStrong px-4 py-3 text-sm font-semibold">Start</button>
        </div>
      </section>

      <section class="rounded-vc border border-vc-border bg-vc-panel p-5">
        <div class="mb-3 flex items-center justify-between">
          <h2 class="font-display text-lg font-semibold">Rendering clip 2/5</h2>
          <span class="rounded-full bg-vc-progress/10 px-3 py-1 font-mono text-xs text-vc-progress">64%</span>
        </div>
        <div class="h-2 overflow-hidden rounded-full bg-vc-soft">
          <div class="h-full w-2/3 rounded-full bg-vc-progress"></div>
        </div>
        <pre class="mt-4 max-h-32 overflow-auto rounded-xl bg-vc-soft p-3 font-mono text-xs text-vc-muted">[4/7] Memilih highlight viral...
[5/7] Mendeteksi scene boundaries...
[6/7] Rendering clip_02.mp4...</pre>
      </section>

      <section class="grid gap-4 xl:grid-cols-2">
        <article class="rounded-vc border border-vc-border bg-vc-panel p-4">
          <div class="aspect-[9/16] rounded-xl bg-vc-soft"></div>
          <div class="mt-3 flex items-start justify-between gap-3">
            <div>
              <p class="font-mono text-xs text-vc-score">SCORE 94</p>
              <h3 class="font-semibold">This changed everything</h3>
              <p class="text-sm text-vc-muted">Hook: WATCH THIS FIRST</p>
            </div>
            <button class="rounded-lg border border-vc-border px-3 py-2 text-xs">Download</button>
          </div>
        </article>
      </section>
    </div>

    <aside class="rounded-vc border border-vc-border bg-vc-panel p-4">
      <p class="mb-3 text-xs font-semibold uppercase tracking-[0.14em] text-vc-faint">Inspector</p>
      <div class="space-y-3 text-sm">
        <label class="block text-vc-muted">Reframe</label>
        <select class="w-full rounded-xl border border-vc-border bg-vc-soft px-3 py-2 text-vc-text">
          <option>Face-tracked 9:16</option>
        </select>
        <label class="block text-vc-muted">Caption style</label>
        <button class="w-full rounded-xl border border-vc-borderStrong px-3 py-2 text-left">Yellow karaoke pop</button>
      </div>
    </aside>
  </section>
</main>
```

## UX Rules From References

- Keep the media preview central. Runway and Lensa patterns make the actual visual output the highest-priority element.
- Use a persistent inspector for settings instead of burying render options in modals.
- Expose progress as stages, not only percent. Video jobs have meaningful phases users understand.
- Use determinate progress when the pipeline knows clip count or step number; use indeterminate only for external API waits.
- Keep AI controls explicit: prompt, model/provider, clip count, duration range, reframe mode, karaoke, hook overlay.
- Make generated output editable before download: title, hook, start/end, caption style.
- Treat logs as a secondary expandable panel. They are critical for this technical user base but should not dominate normal usage.
- On mobile, prioritize job submission, progress, and clip preview. Move inspector controls into accordions.

## Visual Signal Classification

| Signal | Classification | Decision |
| --- | --- | --- |
| Left sidebar + central workspace + right inspector | Convergence | Use on desktop |
| Bottom timeline | Convergence for editors, divergence for clip generators | Defer full timeline until clip review phase |
| Card-based creation dashboard | Convergence | Use for job history and generated clips |
| Full-bleed preview | Convergence | Use inside clip cards and selected clip view |
| Bright playful AI gradients | Divergence | Keep restrained; use accent glow only for active state |
| Whimsical/mascot branding | Outlier | Avoid for pro local-first tool |
| Hidden minimalist controls | Anti-convention for this repo | Avoid because users need diagnostic control |

## Anti-Patterns To Avoid

- Do not hide long-running job state behind a spinner; show stage, percent, and last event.
- Do not use vague AI copy like `making magic`; use exact operations such as `Transcribing with Groq Whisper`.
- Do not let decorative gradients reduce video preview contrast.
- Do not make every generated clip look equally important; virality score and hook quality must drive hierarchy.
- Do not bury failure details. FFmpeg/API failures need actionable messages and log snippets.
- Do not copy generic neon cyberpunk AI aesthetics. The current product is an editor/workstation, not a hacker-themed toy.
- Do not overbuild a full timeline before single-clip trim/rerender works.

## Pre-Delivery Checklist

- [ ] Job submission works with URL and local file paths.
- [ ] Each pipeline stage has a visible state: pending, active, complete, failed.
- [ ] The clip gallery sorts by `virality_score` by default.
- [ ] Every clip exposes MP4 and SRT download actions.
- [ ] Settings use labels that match CLI flags: clips, min duration, max duration, reframe, karaoke, hook.
- [ ] Keyboard focus rings are visible on dark panels.
- [ ] Yellow score text reaches readable contrast on dark background.
- [ ] Reduced-motion mode disables progress shimmer and panel slide animations.
- [ ] Mobile layout does not require a three-column editor.
- [ ] Error states include the failing stage and next diagnostic action.

## Confidence

Medium-high — three Tier 1 Mobbin gallery references with vision analysis converge on the creative-tool layout, and Tier 2 progress UX sources support the job-state decisions. Confidence is not fully high because the best AI video dashboard references outside Mobbin are mostly Behance/Dribbble concepts rather than shipped product case studies.

---

# Sidebar Agent Assistant (extension)

The dashboard gains an inline AI assistant panel that lives on the right edge of the workspace. It is the operator's command surface: ask questions about the current job ("why was clip 3 scored 92?"), trigger tool runs ("re-render clip 2 with `--reframe blur`"), edit pipeline settings ("set min duration to 45"), and read agent reasoning inline. This section extends the base design system — it does NOT introduce a new palette.

## Preflight

| Check | Result |
| --- | --- |
| Mode | synthesize (extension) |
| Named brand | no — generic AI-sidebar pattern |
| Top-ref coverage | strong — Cursor + Raycast + Linear converge on restraint pattern |
| Two query shapes | yes — rationale (Refero design-system case studies) + gallery (Mobbin Airbnb dashboard with sidebar pattern) |
| Vision-augment | yes — top 3 results from each query analyzed via vision.py |
| Anti-pattern hunt | yes — Page Flows chatbot UI + dark-patterns + Dribbble UX-failure sources |

## Reference tier table

| Reference | Tier | Date | Contribution |
| --- | --- | --- | --- |
| https://styles.refero.design/style/4e3b4717…/cursor — Cursor | Tier 1 | 2025-11 | Warm-ivory studio aesthetic; orange accent **only on outlined borders**, never solid fill — establishes restraint pattern |
| https://styles.refero.design/style/3b6a17f0…/raycast — Raycast | Tier 1 | 2025-11 | Obsidian command-terminal palette; depth via shadow-layering not color; brand red **only as status signal**, primary CTA is inverted near-white pill |
| https://styles.refero.design/style/a5cc9b0f…/linear-changelog — Linear | Tier 1 | 2025-11 | Frosted-glass dark layering; 9999px radius for interactive pills, 8px for cards — two-radius system |
| https://styles.refero.design/style/3b83dfe4…/xai — xAI | Tier 1 | 2025-11 | "Electric blue accent reserved for interactive input states. **Do not promote it to the primary CTA color.**" — directly informs our agent-input-focus rule |
| https://styles.refero.design/style/50aa2b8e…/v0 — v0 by Vercel | Tier 1 | 2025-11 | Mono headline with tight tracking; "user input is the only source of color" — agent panel takes its color from the user, not from chrome |
| https://mobbin.com/explore/screens/cfcc8412 — Airbnb Web Task Dashboard | Tier 1 | 2025-05 | Sidebar + central card + secondary surface — the 3-region container-shape we're integrating into |
| https://pageflows.com/resources/chatbot-ui/ — Page Flows | Tier 2 | 2024-11 | Function-vs-personality balance, error handling, conversation flow rules |
| https://pageflows.com/resources/dark-patterns/ — Page Flows | Tier 2 | 2025-01 | Dark-pattern catalog → translates to "show token cost, never hide AI failure mode" |
| https://www.behance.net/gallery/185753617 — Andres Gonzalez ChatGPT redesign | Tier 3 | 2023-11 | Jakob's Law application + visual-hierarchy reasoning for sidebar nav |

## Design Direction

The sidebar agent should feel like **a quiet operator inside the workstation, not a chatbot bolted on**. Three rules from the references that drive every other decision:

1. **Restrained accent (xAI rule).** The cyan input-focus glow is the only saturated color the agent panel may use. The panel itself sits in `--panel-raised` (`#171729`) — 6 lumens above the workspace, signaling context without contrast.
2. **No chat-bubble cliché (Cursor / v0 rule).** Assistant messages render as flowing prose on the panel ground; user messages get a faint `--soft` left-margin block to mark turn ownership. We borrow Linear's frosted-glass layering instead of generic chat-app bubbles.
3. **Tool transparency (Raycast rule).** Every model call, tool invocation, and token counter is visible in mono with restraint — the user always knows what the agent did and what it cost. This is the design-side anti-dark-pattern.

## Extended Tokens

These extend `:root` from the base design system. All values resolve to existing `vc-*` tokens — no new hues.

| Token | Value | Source / Why |
| --- | --- | --- |
| `--agent-surface` | `var(--panel-raised)` `#171729` | Slightly elevated panel — signals "agent context" (Linear layering) |
| `--agent-surface-2` | `var(--soft)` `#0D0D18` | Inset blocks (user message background, code blocks) |
| `--agent-border` | `var(--border-strong)` `#3B3B5A` | One-pixel border between panel and workspace (1px > shadow rule) |
| `--agent-rail` | `rgba(139, 92, 246, 0.08)` | 4px-wide vertical accent rail on the panel's left edge — the only purple bleed |
| `--agent-input-focus` | `var(--accent-cyan)` `#22D3EE` | Cyan glow at composer focus state — **only saturated color in the panel** |
| `--agent-thinking` | `var(--accent-cyan)` 50% | Streaming indicator dot color, soft pulse |
| `--user-msg-bg` | `var(--soft)` `#0D0D18` | Subtle inset for user turns |
| `--user-msg-border-l` | `var(--accent)` 40% | 2px left rule on user message — "this side is yours" |
| `--agent-msg-fg` | `var(--text)` `#F5F3FF` | Plain prose, no bubble |
| `--tool-call-bg` | `var(--bg)` `#080810` | Tool/code blocks darker than panel — recess, not elevation |
| `--tool-call-border` | `var(--border)` `#25253A` | Hairline border on tool cards |
| `--token-counter-fg` | `var(--text-faint)` `#65617F` | Cost transparency — visible but quiet |

## Typography Rules (agent-specific)

- **User input** — Inter 400 / 14px / line-height 1.5
- **Assistant prose** — Inter 400 / 14px / line-height 1.65 (slightly looser than UI for readability)
- **Tool name + model name** — Inter Tight 600 / 11px / uppercase / letter-spacing 0.16em
- **Code, tool args, tool output** — JetBrains Mono 12.5px / line-height 1.55 (looser than v0's headline mono — these are for reading, not branding)
- **Token counter / cost** — JetBrains Mono 10.5px / `--text-faint`
- **Slash command names** — JetBrains Mono 13px / `--accent` 80% in palette, `--accent-cyan` on focus

## Layout Preview

### Desktop integration

The agent panel **replaces** the Inspector pane when toggled (`⌘K` or sidebar-toggle button). Inspector returns when agent is collapsed. There is never a 4-pane layout — operator focus is binary.

```text
┌────────────────────────────────────────────────────────────────────────────────┐
│ Top bar: VidCliper AI │ New Job │ ⌘K Ask Agent │ API status │                  │
├──────────────┬───────────────────────────────────┬─────────────────────────────┤
│ Pipeline     │ Main workspace                    │ ▎Agent ⚡ ⌘K          [✕] │
│              │                                   │ ▎─────────────────────────│
│ 1 Source ✓   │ ┌ Progress + log ──────────────┐  │ ▎ ⏼ Claude 4.7 · 2.4k tk │
│ 2 Audio  ✓   │ │ Rendering clip 3/5    74%    │  │ ▎─────────────────────────│
│ 3 Trans  ✓   │ │ ████████████████░░░░░        │  │ ▎ ‹you›                  │
│ 4 Score  ●   │ └─────────────────────────────-┘  │ ▎ ┃ why is clip 2 only   │
│ 5 Render ○   │                                   │ ▎ ┃ scored 71?           │
│              │ ┌ Clip gallery ────────────────┐  │ ▎                        │
│ History      │ │ ┌──────┐ ┌──────┐ ┌──────┐  │  │ ▎ Clip 2 lost points on │
│ ─ job_a8fd…  │ │ │ ⚡92 │ │ ⚡71 │ │ ⚡88 │  │  │ ▎ flow_score (52). The   │
│ ─ job_b201…  │ │ │ 9:16 │ │ 9:16 │ │ 9:16 │  │  │ ▎ clip cuts mid-sentence │
│              │ │ └──────┘ └──────┘ └──────┘  │  │ ▎ at 1:04. Want me to    │
│              │ └─────────────────────────────-┘  │ ▎ extend by +3s?         │
│              │                                   │ ▎                        │
│              │                                   │ ▎ ╭─ tool call ─────╮    │
│              │                                   │ ▎ │ get_clip(id=2)  │    │
│              │                                   │ ▎ │ ✓ 47ms · $0.00012│    │
│              │                                   │ ▎ ╰──────────────────╯    │
│              │                                   │ ▎─────────────────────────│
│              │                                   │ ▎ [/extend] [/rerender]   │
│              │                                   │ ▎ ┌─────────────────────┐│
│              │                                   │ ▎ │ Ask anything…  ⏎    ││
│              │                                   │ ▎ └─────────────────────┘│
└──────────────┴───────────────────────────────────┴─────────────────────────────┘
   220px               flexible                              360px
```

### Tablet (lg breakpoint, 1024–1279px)

Pipeline collapses into a left-icon rail; Agent panel narrows to 320px and supports a draggable resize handle.

### Mobile (≤768px)

Agent slides up as a **bottom sheet** at 80vh, dismissable. The dashboard content sits behind, gently dimmed (`bg/40` overlay). On mobile there is no Inspector — agent IS the inspector.

```text
┌─────────────────────────────┐
│ Top bar + ⌘K floating btn   │
├─────────────────────────────┤
│ Job content (scroll)        │
│ ─ progress                  │
│ ─ clip_01                   │
│ ─ clip_02                   │
├─────────────────────────────┤
│  ╭───────────────────────╮  │   ← ⌘K opens this sheet
│  │ ▌ Agent · Claude 4.7  │  │
│  │ ─────────────────────│  │
│  │ message stream …     │  │
│  │ ─────────────────────│  │
│  │ [/extend] [/rerender]│  │
│  │ ┌─────────────────┐  │  │
│  │ │ Ask anything ⏎  │  │  │
│  │ └─────────────────┘  │  │
│  ╰───────────────────────╯  │
└─────────────────────────────┘
```

## HTML / Tailwind Wireframe Stub

Paste-and-render reference. Uses the `vc-*` tokens already defined in the base config — no new tailwind keys.

```html
<!-- Right-docked agent panel — replaces Inspector when active -->
<aside class="flex h-full w-[360px] flex-col border-l border-vc-border bg-vc-raised">
  <!-- Left rail = the only purple bleed -->
  <div aria-hidden="true" class="absolute left-0 top-0 h-full w-[3px] bg-vc-accent/8"></div>

  <!-- Header: model selector + token counter + close -->
  <header class="flex items-center justify-between border-b border-vc-border px-4 py-3">
    <div class="flex items-center gap-2">
      <span class="h-2 w-2 rounded-full bg-vc-success"></span>
      <button class="font-display text-sm font-semibold text-vc-text">
        Claude 4.7 ⌄
      </button>
      <span class="font-mono text-[0.65rem] uppercase tracking-[0.18em] text-vc-faint">
        2.4k tk · $0.0036
      </span>
    </div>
    <div class="flex items-center gap-2">
      <button title="New chat" class="rounded-lg border border-vc-border px-2 py-1 text-xs text-vc-muted hover:border-vc-borderStrong">
        +
      </button>
      <button title="Close (⌘K)" class="rounded-lg px-2 py-1 text-vc-faint hover:text-vc-text">✕</button>
    </div>
  </header>

  <!-- Message stream — assistant prose, user inset -->
  <div class="flex-1 space-y-5 overflow-auto px-5 py-5 text-[0.875rem] leading-[1.65] text-vc-text">

    <!-- USER turn: subtle inset, left-rule, no balloon -->
    <div class="border-l-2 border-vc-accent/40 bg-vc-soft px-3 py-2 text-vc-text">
      <p class="font-mono text-[0.65rem] uppercase tracking-[0.18em] text-vc-faint mb-1">
        you
      </p>
      <p>why is clip 2 only scored 71?</p>
    </div>

    <!-- AGENT turn: plain prose on panel ground (no bubble) -->
    <article class="text-vc-text">
      <p>
        Clip 2 lost points on <strong class="text-vc-score">flow_score</strong> (52).
        The clip cuts mid-sentence at <span class="font-mono text-vc-progress">1:04</span>.
        Want me to extend by <span class="font-mono">+3s</span>?
      </p>

      <!-- Tool call card — recessed, mono, collapsed by default -->
      <details class="mt-3 rounded-xl border border-vc-border bg-vc-bg px-3 py-2">
        <summary class="cursor-pointer font-mono text-[0.72rem] text-vc-muted">
          ▶ tool · get_clip(id=2) · 47ms · $0.00012
        </summary>
        <pre class="mt-2 overflow-x-auto font-mono text-[0.72rem] text-vc-muted">
{
  "id": 2,
  "title": "Backup",
  "virality_score": 71,
  "scores": { "hook": 80, "flow": 52, "value": 75, "trend": 65 }
}</pre>
      </details>
    </article>

    <!-- Streaming indicator (when active) -->
    <div class="flex items-center gap-1 text-vc-progress">
      <span class="h-1.5 w-1.5 animate-pulse rounded-full bg-vc-progress/80"></span>
      <span class="h-1.5 w-1.5 animate-pulse rounded-full bg-vc-progress/60 [animation-delay:120ms]"></span>
      <span class="h-1.5 w-1.5 animate-pulse rounded-full bg-vc-progress/40 [animation-delay:240ms]"></span>
    </div>
  </div>

  <!-- Suggestion chips — horizontal scroll, never wrap -->
  <div class="flex gap-2 overflow-x-auto border-t border-vc-border px-4 py-3">
    <button class="shrink-0 rounded-full border border-vc-border bg-vc-soft px-3 py-1 font-mono text-xs text-vc-muted hover:border-vc-accent/50 hover:text-vc-accent">
      /extend +3s
    </button>
    <button class="shrink-0 rounded-full border border-vc-border bg-vc-soft px-3 py-1 font-mono text-xs text-vc-muted hover:border-vc-accent/50 hover:text-vc-accent">
      /rerender clip_02
    </button>
    <button class="shrink-0 rounded-full border border-vc-border bg-vc-soft px-3 py-1 font-mono text-xs text-vc-muted hover:border-vc-accent/50 hover:text-vc-accent">
      /retry with reframe=blur
    </button>
  </div>

  <!-- Composer — cyan glow only at focus -->
  <form class="border-t border-vc-border bg-vc-soft p-3">
    <label class="block">
      <textarea
        rows="2"
        placeholder="Ask anything, or type / for commands"
        class="block w-full resize-none bg-transparent text-sm text-vc-text placeholder:text-vc-faint outline-none focus:[box-shadow:0_0_0_2px_var(--accent-cyan)/30]"
      ></textarea>
    </label>
    <div class="mt-2 flex items-center justify-between">
      <div class="flex gap-1.5 text-vc-faint">
        <button type="button" title="Attach" class="rounded-md p-1 hover:text-vc-text">📎</button>
        <button type="button" title="Slash commands" class="rounded-md p-1 hover:text-vc-text font-mono text-xs">/</button>
      </div>
      <button type="submit"
              class="rounded-lg bg-vc-accent px-3 py-1.5 text-xs font-semibold text-white hover:opacity-90">
        Send ⏎
      </button>
    </div>
  </form>
</aside>
```

## UX Rules (sidebar agent)

| Rule | Why | Source |
| --- | --- | --- |
| Cyan glow appears **only** at composer focus state | Restraint preserves cyan as a high-signal indicator for "input is live" | xAI design system |
| Assistant prose uses **no chat balloon** | Bubbles infantilize the AI; flowing prose treats it as an operator | Cursor + v0 |
| User turns get a **2px left rule + soft bg**, not a bubble | Mark turn ownership minimally without re-introducing chat-cliché | Linear layering |
| Token counter is **always visible** in header | Anti-dark-pattern: cost transparency by default | Page Flows dark-pattern guide |
| Every tool call renders a **collapsed card** with name, latency, cost | Tool transparency builds trust; collapse keeps stream skimmable | Raycast tool-status pattern |
| Slash commands appear as **chips above composer** | Discoverability without modal interruption | Linear command-bar |
| `⌘K` opens / closes / focuses agent globally | Single keystroke is the operator's lifeline | Raycast convention |
| Streaming uses 3 dots in `--accent-cyan`, never spinning glyphs | Consistent with progress state in main workspace | Internal consistency |
| Long agent turns get a **sticky "scroll to bottom" pill** when scrolled up | Don't hijack scroll position when streaming | ChatGPT redesign post-Behance |
| Mobile = bottom-sheet at 80vh; desktop = right-docked replacing Inspector | Avoid 4-pane density on tablet/desktop | Mobbin Airbnb dashboard |
| Reduced-motion: disable streaming dot pulse + sheet slide-up | Accessibility | a11y baseline |

## Anti-Patterns (must avoid)

- ❌ **Saturated chat bubbles in `--accent` purple.** Every Tier-1 reference uses accent restraint; vibrant chatbot balloons read as 2022 chatbot. The agent is an operator, not a mascot.
- ❌ **Hidden token cost / model name.** Treat cost like a flight price — visible, never buried in a sub-menu. Hiding cost is the 2026 dark pattern.
- ❌ **Decorative "AI is thinking" sparkles, gradient shimmers, or particle effects.** Use the established 3-dot cyan pulse only.
- ❌ **Blocking modal "AI is busy" overlays.** The dashboard must remain interactive while the agent works — the user can still preview clips, edit titles, etc.
- ❌ **Fake progress bars during streaming.** Stream the tokens; if you can't, show the dots — never a fake bar.
- ❌ **Generic "How can I help you today?" empty state.** Replace with a concrete suggestion list scoped to the current job: "Why was clip 3 scored highest?", "Re-render clip 2 with blur background", "Add hashtags for tech-Twitter".
- ❌ **Tool calls hidden from the user.** Even when collapsed, the tool name and cost must be in the message stream. No invisible side-effects.
- ❌ **Auto-pop-up agent on first job complete.** Operator opens the agent when ready (`⌘K` or button); it should never steal focus.
- ❌ **Lime-green / phosphor / matrix code-rain styling.** The category cliché. Stay with established cyan-on-charcoal palette.
- ❌ **Right-aligned user bubbles.** Inherits chat-app cliché. Left-align everything; mark turn ownership via the 2px rule + label.

## Pre-Delivery Checklist

- [ ] Toggling `⌘K` opens, focuses, and closes the agent panel
- [ ] Inspector pane returns when agent is closed (no permanent loss of settings panel)
- [ ] Composer focus shows cyan ring; no other element uses saturated cyan in this panel
- [ ] Token counter updates after each agent turn and is visible without scrolling
- [ ] Every tool call renders a collapsible card with `name · latency · cost`
- [ ] User and agent turns are visually distinct without using bubble shapes
- [ ] Streaming indicator respects `prefers-reduced-motion`
- [ ] Mobile layout transitions to bottom-sheet at ≤768px
- [ ] Slash command chips are reachable via Tab and the keyboard arrow keys cycle them
- [ ] Empty-state replaced with at-most-3 job-scoped suggestions, not generic copy
- [ ] Agent panel closes when the user clicks "New job" so the new submission sees the Inspector
- [ ] Long messages get a "scroll to latest" pill once user scrolls > 200px from the bottom
- [ ] Failed tool call renders the error inline in `--error` with retry button — never silently swallowed

## Confidence

**High** — five Tier-1 case studies (Cursor, Raycast, Linear, xAI, v0) all dated within the last 60 days converge on the *restraint* pattern, and they explicitly call out the anti-patterns we'd otherwise drift toward (xAI: "do not promote accent to primary CTA"; Cursor: orange only on outlined borders; Linear: 9999px-radius pills). The token system extends the existing `vc-*` palette without introducing new hues, so visual coherence with the base dashboard is structurally guaranteed. Confidence is not "Highest" only because we vision-grounded refero screenshots rather than the live Cursor / Linear agent panels via chrome-devtools-mcp — minor pixel drift possible at ship time.

## Brand fidelity check

- **VidCliper signature preserved:** purple `#8B5CF6` accent + yellow `#FACC15` virality scores remain the brand mark. The agent panel introduces no new color, just elevation.
- **Category cliché to AVOID:** generic chatbot UI (saturated bubbles, gradient avatars, "Hi! I'm Cliper-bot 🤖" empty state, lime-green agent-thinking shimmer).
- **Differentiator we're preserving:** restraint inherited from the base dashboard ("editor/workstation, not hacker-themed toy" per the original anti-pattern list) — the agent extends that posture rather than breaking it.

## Suggested next step

**1.** Ship to `frontend-design` — produce a React component tree (`AgentPanel`, `MessageStream`, `ToolCallCard`, `Composer`, `SuggestionChips`, `CommandPalette`) from this spec.
**2.** Live-ground via `chrome-devtools-mcp` against Cursor.com and Linear.app to verify pixel-level fidelity before code.
**3.** Iterate one axis — reply with the change ("warmer accent on user rule", "remove suggestion chips", "fixed-width vs draggable resize", "split-view with Inspector instead of toggle").
**4.** Audit accessibility — `chrome-devtools-mcp:a11y-debugging` against the wireframe stub (focus order through composer→chips→stream→header).
**5.** Document only — fold the section into a separate `docs/design-system/sidebar-agent-design.md` if the doc grows unwieldy.

Reply with a number (or describe a different direction).
