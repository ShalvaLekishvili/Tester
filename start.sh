#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")"

if [ ! -x .venv/bin/python ]; then
  echo "Local Voice Studio is not installed yet."
  echo "Run: ./install-linux.sh"
  exit 1
fi

export PATH="$HOME/.local/bin:$PATH"
URL="http://127.0.0.1:5000"

echo "Starting Local Voice Studio..."
echo "Open in browser: $URL"
echo "Press Ctrl+C here to stop the server."
echo

.venv/bin/python app.py &
APP_PID=$!

cleanup() {
  if kill -0 "$APP_PID" >/dev/null 2>&1; then
    kill "$APP_PID" >/dev/null 2>&1 || true
  fi
}
trap cleanup EXIT INT TERM

for _ in $(seq 1 30); do
  if curl -fsS "$URL/api/health" >/dev/null 2>&1; then
    if command -v xdg-open >/dev/null 2>&1; then
      xdg-open "$URL" >/dev/null 2>&1 || true
    fi
    break
  fi
  sleep 0.5
done

wait "$APP_PID"
