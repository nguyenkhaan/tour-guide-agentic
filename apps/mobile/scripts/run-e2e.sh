#!/usr/bin/env bash
set -euo pipefail

MOBILE_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$MOBILE_DIR"

PORT="${EXPO_WEB_PORT:-8092}"
LOG_FILE="${EXPO_WEB_LOG:-/tmp/expo-web-e2e-${PORT}.log}"
export EXPO_WEB_PORT="$PORT"

cleanup() {
  if [[ -n "${SERVER_PID:-}" ]]; then
    if [[ "${OS:-}" == "Windows_NT" ]] && command -v taskkill.exe >/dev/null 2>&1; then
      # Git Bash PID differs from the native PID; stop only our Expo process tree.
      native_pid="$(ps -p "$SERVER_PID" | awk 'NR == 2 {print $4}')"
      if [[ "$native_pid" =~ ^[0-9]+$ ]]; then
        MSYS2_ARG_CONV_EXCL='*' taskkill.exe /PID "$native_pid" /T /F >/dev/null 2>&1 || true
      fi
    fi
    pkill -9 -P "$SERVER_PID" 2>/dev/null || true
    kill -9 "$SERVER_PID" 2>/dev/null || true
  fi
}
trap cleanup EXIT INT TERM

if curl -sf "http://127.0.0.1:${PORT}" >/dev/null 2>&1 || curl -sf "http://localhost:${PORT}" >/dev/null 2>&1; then
  echo "Port ${PORT} is already in use; set EXPO_WEB_PORT to a free port." >&2
  exit 1
fi

bunx expo start --web --port "$PORT" > "$LOG_FILE" 2>&1 &
SERVER_PID=$!

READY=0
for _ in $(seq 1 45); do
  if curl -sf "http://localhost:${PORT}" >/dev/null 2>&1; then
    READY=1
    break
  fi
  sleep 1
done

if [[ "$READY" -eq 0 ]]; then
  echo "ERROR: Expo Web failed to boot within 45s on port ${PORT}. Log tail:" >&2
  tail -n 40 "$LOG_FILE" >&2 || true
  exit 1
fi

bunx playwright test --config e2e/playwright.config.ts --reporter=list "$@"
