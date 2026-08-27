#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")"

echo "This removes only the Python virtual environment and reinstalls dependencies."
echo "Downloaded models, outputs, and history are preserved."
rm -rf .venv
exec ./install-linux.sh
