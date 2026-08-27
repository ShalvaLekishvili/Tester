#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")"
export PATH="$HOME/.local/bin:$PATH"
sudo apt-get update
sudo apt-get install -y curl ca-certificates espeak-ng ffmpeg libsndfile1
if ! command -v uv >/dev/null 2>&1; then curl -LsSf https://astral.sh/uv/install.sh | sh; export PATH="$HOME/.local/bin:$PATH"; fi
uv python install 3.12
rm -rf .venv
uv venv --python 3.12 .venv
uv pip install --python .venv/bin/python -r requirements.txt
uv pip install --python .venv/bin/python -r requirements-extra-languages.txt
echo "Lite install complete: Kokoro + Piper."
echo "Male/female Georgian OmniVoice is NOT installed in lite mode."
