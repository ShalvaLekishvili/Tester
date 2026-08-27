#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")"

if [ ! -x .venv/bin/python ]; then
  echo "Missing .venv. Run ./install-linux.sh first."
  exit 1
fi

echo "[1/2] Downloading/caching Georgian OmniVoice model..."
.venv/bin/python - <<'PY'
from huggingface_hub import snapshot_download
path = snapshot_download("NMikka/omnivoice-finetuned-ka")
print("Cached at:", path)
PY

echo "[2/2] Downloading Piper Georgian Natia voice..."
.venv/bin/python -m piper.download_voices --download-dir models/piper ka_GE-natia-medium

echo
echo "Local model download complete."
echo "Generation can now reuse these cached model files without a paid TTS API."
