#!/usr/bin/env bash
set -euo pipefail

REPO_ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"

trap 'kill $(jobs -p) 2>/dev/null || true' EXIT SIGINT SIGTERM

echo "Khởi động Backend API trên cổng 4000..."
(cd "$REPO_ROOT/apps/backend" && uv run python main.py) &

echo "Khởi động Mobile Expo Bundler..."
(cd "$REPO_ROOT/apps/mobile" && bun run start) &

# Wait for the first process to exit, then trigger cleanup
wait -n
