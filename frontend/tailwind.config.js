/** @type {import('tailwindcss').Config} */
// Studio Graphite — restrained dark creator-tool palette tuned for hour-3
// editing comfort. Off-black bg (never pure #000), one lavender accent,
// sage success / warm warn / muted coral error. AA contrast on every text
// token; primary headings hit AAA. See docs / synthesize spec for rationale.
export default {
  content: ["./index.html", "./src/**/*.{ts,tsx}"],
  theme: {
    extend: {
      colors: {
        vc: {
          // surfaces
          bg:           "#0E0E12",
          soft:         "#13131A",
          panel:        "#15151B",
          raised:       "#1C1C24",
          sunken:       "#0A0A0E",
          paneHeader:   "#13131A",

          // strokes
          border:       "#262630",
          borderStrong: "#3A3A48",
          divider:      "#1F1F28",
          dividerActive:"#9D7BFF",

          // text — every token verified ≥ 4.5:1 on bg unless flagged
          text:    "#F2F2F5",  // 16.5:1 on bg — AAA
          body:    "#D4D4DA",  // 12.5:1 — AAA
          muted:   "#9F9FAB",  //  6.8:1 — AAA normal
          faint:   "#6B6B78",  //  3.6:1 — large text only (≥18px)

          // single saturated accent — soft lavender, less aggressive than indigo
          accent:      "#9D7BFF",   // 6.5:1 — AA normal, AAA large
          accentHover: "#B59CFF",
          accentFg:    "#0E0E12",
          accentSoft:  "rgba(157,123,255,0.12)",

          // decorative-only — assistant-message vertical guide. ~3:1 vs bg,
          // never carries meaning; agent pane "Quiet Rail" redesign.
          gutterRule:  "rgba(157,123,255,0.22)",

          // status — color-blind safe (luminance + hue both differ)
          success: "#3FB984",
          warn:    "#E0A663",
          error:   "#E26471",
          vital:   "#E26471",   // alias kept for ClipCard score chips
          score:   "#E0A663",   // alias kept for virality score
          progress:"#9D7BFF",   // progress bar uses the accent
        },
      },
      fontFamily: {
        sans:    ['Inter', 'ui-sans-serif', 'system-ui', 'sans-serif'],
        display: ['"Inter Tight"', 'Inter', 'ui-sans-serif', 'system-ui'],
        mono:    ['"JetBrains Mono"', 'ui-monospace', 'SFMono-Regular', 'monospace'],
        serif:   ['"Instrument Serif"', 'ui-serif', 'Georgia', 'serif'],
      },
      fontSize: {
        // [size, { lineHeight, letterSpacing }] — base 14, ratio 1.2
        caption:      ['12px', { lineHeight: '1.5',  letterSpacing: '0.01em' }],
        'body-sm':    ['13px', { lineHeight: '1.5'  }],
        body:         ['14px', { lineHeight: '1.55' }],
        'body-lg':    ['16px', { lineHeight: '1.55' }],
        subhead:      ['18px', { lineHeight: '1.4',  letterSpacing: '-0.005em' }],
        heading:      ['24px', { lineHeight: '1.25', letterSpacing: '-0.01em'  }],
        'heading-lg': ['32px', { lineHeight: '1.2',  letterSpacing: '-0.015em' }],
        display:      ['48px', { lineHeight: '1.05', letterSpacing: '-0.025em' }],
      },
      borderRadius: {
        sm:   '4px',
        md:   '8px',
        lg:   '14px',
        xl:   '24px',
        vc:   '8px',  // alias for legacy callers
      },
      boxShadow: {
        // exactly two — flat highlight for raised cards, pop for menus
        'vc-flat': 'inset 0 1px 0 rgba(255,255,255,0.04)',
        'vc-pop':  '0 8px 24px rgba(0,0,0,0.40), 0 2px 6px rgba(0,0,0,0.30)',
        // legacy alias kept so existing shadow-vc callers don't break
        vc:        '0 8px 24px rgba(0,0,0,0.40), 0 2px 6px rgba(0,0,0,0.30)',
      },
      keyframes: {
        // Modal/sheet enter — used by JobFormSheet on compact viewports.
        // Static fade only; reduced-motion users get the static state via
        // motion-safe: classes at the call site.
        fadeIn: {
          '0%':   { opacity: '0' },
          '100%': { opacity: '1' },
        },
      },
      transitionDuration: {
        DEFAULT: '150ms',
        slow:    '200ms',
      },
      transitionTimingFunction: {
        DEFAULT: 'cubic-bezier(0.2, 0, 0, 1)',
      },
      maxWidth: { prose: '70ch' },
    },
  },
  plugins: [],
};
