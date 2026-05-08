# Frontend image — Vite dev server.
#
# Bind-mounts source from the host so HMR picks up edits without
# rebuilding. node_modules lives on a named volume to dodge host
# platform-mismatch (esbuild binaries differ Linux/Mac).
FROM node:20-alpine

WORKDIR /app

# Pre-install deps in the layer so first `up` after a fresh clone is fast.
# package.json + package-lock.json are bind-mounted at runtime, but having
# them in the image lets the npm-install step cache cleanly between builds.
COPY package.json package-lock.json* ./
RUN npm ci

EXPOSE 5174

# --host 0.0.0.0 so the Vite dev server is reachable from outside the
# container. CLIPER_BACKEND_HOST + _PORT route the /api proxy at the
# backend service over the docker network (see vite.config.ts).
CMD ["npm", "run", "dev", "--", "--host", "0.0.0.0", "--port", "5174"]
