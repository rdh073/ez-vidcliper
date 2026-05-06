/** @type {import('tailwindcss').Config} */
// Tokens taken straight from docs/design-system/vidcliper-dashboard-design.md
export default {
  content: ["./index.html", "./src/**/*.{ts,tsx}"],
  theme: {
    extend: {
      colors: {
        vc: {
          bg: "#080810",
          soft: "#0D0D18",
          panel: "#11111F",
          raised: "#171729",
          border: "#25253A",
          borderStrong: "#3B3B5A",
          text: "#F5F3FF",
          muted: "#9A96B8",
          faint: "#65617F",
          accent: "#8B5CF6",
          score: "#FACC15",
          progress: "#22D3EE",
          success: "#34D399",
          warn: "#F59E0B",
          error: "#F87171",
        },
      },
      fontFamily: {
        sans: ["Inter", "ui-sans-serif", "system-ui"],
        display: ["Inter Tight", "Inter", "ui-sans-serif", "system-ui"],
        mono: ["JetBrains Mono", "ui-monospace", "SFMono-Regular"],
      },
      boxShadow: {
        vc: "0 24px 70px rgba(0,0,0,.42)",
      },
      borderRadius: {
        vc: "16px",
      },
    },
  },
  plugins: [],
};
