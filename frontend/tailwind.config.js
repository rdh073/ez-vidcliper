/** @type {import('tailwindcss').Config} */
// "Studio Ops" tokens: neutral editing surfaces, teal execution state, and
// amber/orange scoring accents for a dense production dashboard.
export default {
  content: ["./index.html", "./src/**/*.{ts,tsx}"],
  theme: {
    extend: {
      colors: {
        vc: {
          bg: "#11130F",
          soft: "#171A15",
          panel: "#1E231C",
          raised: "#252B22",
          border: "#343C32",
          borderStrong: "#4B5848",

          text: "#F6F3EA",
          muted: "#B8B3A7",
          faint: "#94978C",

          accent: "#14B8A6",
          vital: "#F97316",

          score: "#F59E0B",
          progress: "#38BDF8",
          success: "#34D399",
          warn: "#EAB308",
          error: "#F87171",

          divider: "#2A3129",
          dividerActive: "#14B8A6",
          paneHeader: "#151914",
        },
      },
      fontFamily: {
        sans: ['"Plus Jakarta Sans"', "Inter", "ui-sans-serif", "system-ui"],
        display: ['"Plus Jakarta Sans"', "Inter", "ui-sans-serif", "system-ui"],
        mono: ['"JetBrains Mono"', "ui-monospace", "SFMono-Regular"],
      },
      boxShadow: {
        vc: "0 10px 30px rgba(0,0,0,.28)",
        "vc-flat": "0 1px 0 rgba(255,255,255,.05)",
      },
      borderRadius: {
        vc: "8px",
      },
    },
  },
  plugins: [],
};
