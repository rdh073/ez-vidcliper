/** @type {import('tailwindcss').Config} */
// "Twilight Studio" tokens — synthesized from ui-ux-inspire-max research
// (Frame.io + Descript + Krea references). See research output for rationale.
export default {
  content: ["./index.html", "./src/**/*.{ts,tsx}"],
  theme: {
    extend: {
      colors: {
        vc: {
          // Surface stack — slightly bluer, warmer than the previous near-black.
          bg: "#0A0A14",
          soft: "#10111C",
          panel: "#13141F",
          raised: "#1A1B2A",
          border: "#262842",
          borderStrong: "#3D406A",

          // Text stack
          text: "#F4F1FA",
          muted: "#A6A2C0",
          faint: "#9491AC",   // 5.10:1 on panel, AA clear

          // Two-accent discipline:
          //   accent (electric indigo) — primary CTA, links, focus ring
          //   vital  (coral)           — RESERVED for clips with virality_score
          //                              ≥ 80 + the primary "Generate" record-class CTA
          accent: "#6366F1",  // white→4.83:1 ✅ AA
          vital:  "#F94358",  // Descript-style "on-air light" — use sparingly

          // Status palette
          score: "#FBBF24",     // gold for general scores
          progress: "#22D3EE",  // cyan for in-flight
          success: "#34D399",
          warn: "#F59E0B",
          error: "#F87171",

          // Pane / IDE-layout tokens
          divider: "#1F2138",       // 1px lines between panes
          dividerActive: "#6366F1", // splitter during drag (matches accent)
          paneHeader: "#0E0F1A",    // chyron strip background
        },
      },
      fontFamily: {
        sans: ["Inter", "ui-sans-serif", "system-ui"],
        // Display = Instrument Serif italic for h1 + clip titles — adds a
        // craft signal (Descript move), differentiates from the all-sans
        // "AI tool" cliché.
        display: ['"Instrument Serif"', "Inter Tight", "ui-serif", "Georgia"],
        mono: ['"JetBrains Mono"', "ui-monospace", "SFMono-Regular"],
      },
      boxShadow: {
        // Hover-state subtle indigo glow, not always-on heavy drop shadow.
        vc: "0 8px 24px rgba(99,102,241,.15)",
        // At-rest hairline that lifts cards without darkening the surface.
        "vc-flat": "0 1px 0 rgba(255,255,255,.04)",
      },
      borderRadius: {
        // Mixed-radius rhythm (Krea move): 4 chips · 8 inputs/buttons ·
        // 12 cards · 16 panels. `vc` legacy alias = 12.
        vc: "12px",
      },
    },
  },
  plugins: [],
};
