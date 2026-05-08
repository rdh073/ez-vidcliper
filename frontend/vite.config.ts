import { defineConfig } from "vite";
import react from "@vitejs/plugin-react";

declare const process: {
  env: Record<string, string | undefined>;
};

// scripts/dev.sh sets CLIPER_BACKEND_PORT when running on non-default ports.
// docker-compose sets CLIPER_BACKEND_HOST=backend so the /api proxy hits
// the backend service across the docker network. Default localhost:8000
// keeps "vite dev" working standalone outside docker too.
const backendHost = process.env.CLIPER_BACKEND_HOST ?? "localhost";
const backendPort = process.env.CLIPER_BACKEND_PORT ?? "8000";

export default defineConfig({
  plugins: [react()],
  server: {
    port: 5173,
    proxy: {
      "/api": {
        target: `http://${backendHost}:${backendPort}`,
        changeOrigin: true,
        rewrite: (path) => path.replace(/^\/api/, ""),
      },
    },
  },
});
