#!/usr/bin/env bash
# One-shot dev runner — works on a freshly cloned repo.
#
#   bash scripts/dev.sh
#
# Idempotent: re-running on an already-set-up tree just starts the servers.
# What it does:
#   1. Checks system deps (ffmpeg, ffprobe, python3, node, npm).
#   2. Creates ./venv and pip-installs requirements.txt if missing or stale.
#   3. Runs `npm install` in frontend/ if node_modules is missing.
#   4. Starts uvicorn (backend) + vite (frontend) in parallel.
#   5. Ctrl+C cleanly tears both down.
#
# Override defaults:
#   CLIPER_BACKEND_PORT (default 8000)
#   CLIPER_FRONTEND_PORT (default 5173 — vite default)
#   CLIPER_PYTHON  (path to python interpreter, default python3)
#   CLIPER_SKIP_INSTALL=1  to skip dep installs (faster restarts)
set -euo pipefail

REPO_ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$REPO_ROOT"

# ── Pretty output ──────────────────────────────────────────────────────────────
if [[ -t 1 ]]; then
    C_RESET=$'\033[0m'; C_BOLD=$'\033[1m'
    C_BLUE=$'\033[34m'; C_GREEN=$'\033[32m'; C_YELLOW=$'\033[33m'; C_RED=$'\033[31m'
else
    C_RESET=""; C_BOLD=""; C_BLUE=""; C_GREEN=""; C_YELLOW=""; C_RED=""
fi
log() { printf '%s[dev]%s %s\n' "$C_BLUE" "$C_RESET" "$1"; }
ok()  { printf '%s[ok]%s  %s\n'  "$C_GREEN" "$C_RESET" "$1"; }
warn(){ printf '%s[warn]%s %s\n' "$C_YELLOW" "$C_RESET" "$1"; }
die() { printf '%s[fail]%s %s\n' "$C_RED" "$C_RESET" "$1" >&2; exit 1; }

# ── Config ─────────────────────────────────────────────────────────────────────
BACKEND_PORT="${CLIPER_BACKEND_PORT:-8000}"
FRONTEND_PORT="${CLIPER_FRONTEND_PORT:-5173}"
PYTHON_BIN="${CLIPER_PYTHON:-python3}"
SKIP_INSTALL="${CLIPER_SKIP_INSTALL:-0}"

VENV="$REPO_ROOT/venv"
PIP_HASH_FILE="$VENV/.requirements.sha256"

# ── Preflight: system dependencies ─────────────────────────────────────────────
log "Checking system dependencies"
for bin in ffmpeg ffprobe "$PYTHON_BIN" node npm; do
    command -v "$bin" >/dev/null 2>&1 || die "$bin not found in PATH"
done
ok "system deps present"

# ── Python venv + requirements ─────────────────────────────────────────────────
if [[ "$SKIP_INSTALL" == "1" ]]; then
    log "Skipping installs (CLIPER_SKIP_INSTALL=1)"
else
    if [[ ! -d "$VENV" ]]; then
        log "Creating venv at $VENV"
        "$PYTHON_BIN" -m venv "$VENV"
    fi

    REQ_HASH="$(sha256sum requirements.txt | cut -d' ' -f1)"
    if [[ ! -f "$PIP_HASH_FILE" || "$(cat "$PIP_HASH_FILE" 2>/dev/null)" != "$REQ_HASH" ]]; then
        log "Installing Python deps (requirements.txt changed or first run)"
        "$VENV/bin/pip" install --upgrade pip --quiet
        "$VENV/bin/pip" install -r requirements.txt --quiet
        echo "$REQ_HASH" > "$PIP_HASH_FILE"
        ok "python deps installed"
    else
        ok "python deps up to date"
    fi

    if [[ ! -d "frontend/node_modules" ]]; then
        log "Installing frontend deps (first run)"
        (cd frontend && npm install --silent)
        ok "frontend deps installed"
    elif [[ "frontend/package.json" -nt "frontend/node_modules" ]]; then
        log "package.json newer than node_modules — running npm install"
        (cd frontend && npm install --silent)
        ok "frontend deps refreshed"
    else
        ok "frontend deps up to date"
    fi
fi

# ── .env warning ───────────────────────────────────────────────────────────────
if [[ ! -f .env ]]; then
    if [[ -f .env.example ]]; then
        warn ".env not found — copying .env.example for you (fill in keys before running jobs)"
        cp .env.example .env
    else
        warn ".env not found and no .env.example to copy from"
    fi
fi

# ── Run servers ────────────────────────────────────────────────────────────────
backend_pid=""
frontend_pid=""

cleanup() {
    log "Shutting down…"
    if [[ -n "$backend_pid" ]] && kill -0 "$backend_pid" 2>/dev/null; then
        kill "$backend_pid" 2>/dev/null || true
        wait "$backend_pid" 2>/dev/null || true
    fi
    if [[ -n "$frontend_pid" ]] && kill -0 "$frontend_pid" 2>/dev/null; then
        kill "$frontend_pid" 2>/dev/null || true
        wait "$frontend_pid" 2>/dev/null || true
    fi
    ok "stopped"
}
trap cleanup EXIT INT TERM

log "Starting backend on http://localhost:$BACKEND_PORT"
"$VENV/bin/uvicorn" backend.app:app \
    --host 0.0.0.0 --port "$BACKEND_PORT" \
    --reload \
    2>&1 | sed -u "s/^/${C_BLUE}[backend]${C_RESET} /" &
backend_pid=$!

log "Starting frontend on http://localhost:$FRONTEND_PORT"
(cd frontend && CLIPER_BACKEND_PORT="$BACKEND_PORT" npm run dev -- --port "$FRONTEND_PORT") \
    2>&1 | sed -u "s/^/${C_GREEN}[frontend]${C_RESET} /" &
frontend_pid=$!

ok "Both servers running. Press Ctrl+C to stop."
printf '  %sBackend:%s  http://localhost:%s\n' "$C_BOLD" "$C_RESET" "$BACKEND_PORT"
printf '  %sFrontend:%s http://localhost:%s\n' "$C_BOLD" "$C_RESET" "$FRONTEND_PORT"

# Wait on whichever exits first; cleanup will tear down the other.
wait -n "$backend_pid" "$frontend_pid"
