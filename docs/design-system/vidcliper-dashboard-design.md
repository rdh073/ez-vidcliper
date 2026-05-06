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
