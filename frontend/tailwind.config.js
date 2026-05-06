/** @type {import('tailwindcss').Config} */
// "Control Room" tokens: blue-graphite operational surfaces, cool execution
// accents, and warm attention states for a dense agent/workbench UI.
export default {
  content: ["./index.html", "./src/**/*.{ts,tsx}"],
  theme: {
    extend: {
      colors: {
        vc: {
          bg: "#0A0D12",
          soft: "#10151D",
          panel: "#111821",
          raised: "#17202B",
          border: "rgba(160,190,255,0.14)",
          borderStrong: "rgba(185,214,255,0.24)",

          text: "#EEF3FF",
          muted: "#A5AFC4",
          faint: "#6F7C94",

          accent: "#5B7EF8",
          accentHover: "#7A96FF",
          vital: "#F1BE64",

          score: "#F1BE64",
          progress: "#06B6D4",
          success: "#22C55E",
          warn: "#F1BE64",
          error: "#EF4444",

          divider: "rgba(160,190,255,0.08)",
          dividerActive: "#5B7EF8",
          paneHeader: "#0D1219",
        },
      },
      fontFamily: {
        sans: ['"Plus Jakarta Sans"', "Inter", "ui-sans-serif", "system-ui"],
        display: ['"Plus Jakarta Sans"', "Inter", "ui-sans-serif", "system-ui"],
        mono: ['"JetBrains Mono"', "ui-monospace", "SFMono-Regular"],
      },
      boxShadow: {
        vc: "0 18px 50px rgba(0,0,0,.34)",
        "vc-flat": "inset 0 1px 0 rgba(255,255,255,.04)",
      },
      borderRadius: {
        vc: "6px",
      },
    },
  },
  plugins: [],
};
