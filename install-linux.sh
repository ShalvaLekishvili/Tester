#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")"

export PATH="$HOME/.local/bin:$PATH"

banner() {
  printf '\n============================================================\n'
  printf ' Local Voice Studio — Clean Installer\n'
  printf ' Fully local TTS · Kokoro · Georgian OmniVoice · Piper\n'
  printf ' No API keys · No credits · No cloud TTS billing\n'
  printf '============================================================\n\n'
}

banner

if ! command -v apt-get >/dev/null 2>&1; then
  echo "This installer currently targets Kali/Debian/Ubuntu systems."
  exit 1
fi

echo "[1/10] Installing Linux system dependencies..."
sudo apt-get update
sudo apt-get install -y \
  curl ca-certificates git \
  build-essential pkg-config \
  espeak-ng ffmpeg libsndfile1

echo "[2/10] Installing uv Python manager if needed..."
if ! command -v uv >/dev/null 2>&1; then
  curl -LsSf https://astral.sh/uv/install.sh | sh
  export PATH="$HOME/.local/bin:$PATH"
fi
command -v uv >/dev/null 2>&1 || {
  echo "uv was installed but is not on PATH."
  echo 'Run: export PATH="$HOME/.local/bin:$PATH"'
  exit 1
}

echo "[3/10] Installing isolated Python 3.12..."
uv python install 3.12

echo "[4/10] Creating a clean project virtual environment..."
rm -rf .venv
uv venv --python 3.12 .venv

echo "[5/10] Installing Local Voice Studio + Kokoro + Piper..."
uv pip install --python .venv/bin/python -r requirements.txt

echo "[6/10] Installing Kokoro Japanese/Mandarin helpers..."
uv pip install --python .venv/bin/python -r requirements-extra-languages.txt

echo "[7/10] Installing Torch 2.8 / Torchaudio 2.8 for Georgian OmniVoice..."
TORCH_MODE="cpu"
if command -v nvidia-smi >/dev/null 2>&1 && nvidia-smi -L >/dev/null 2>&1; then
  TORCH_MODE="cuda"
fi

if [ "$TORCH_MODE" = "cuda" ]; then
  echo "Working NVIDIA driver detected — trying CUDA 12.8 PyTorch wheels..."
  if ! uv pip install --python .venv/bin/python \
      --index-url https://download.pytorch.org/whl/cu128 \
      'torch==2.8.0' 'torchaudio==2.8.0'; then
    echo "CUDA PyTorch installation failed; falling back to CPU wheels..."
    uv pip uninstall --python .venv/bin/python torch torchaudio >/dev/null 2>&1 || true
    uv pip install --python .venv/bin/python \
      --index-url https://download.pytorch.org/whl/cpu \
      'torch==2.8.0' 'torchaudio==2.8.0'
    TORCH_MODE="cpu"
  fi
else
  echo "No working NVIDIA driver detected — installing CPU PyTorch wheels..."
  uv pip install --python .venv/bin/python \
    --index-url https://download.pytorch.org/whl/cpu \
    'torch==2.8.0' 'torchaudio==2.8.0'
fi

echo "[8/10] Installing Georgian model support dependencies..."
uv pip install --python .venv/bin/python \
  'accelerate>=1.0' 'huggingface-hub>=0.30'

echo "[9/10] Installing current OmniVoice from its official source..."
uv pip install --python .venv/bin/python 'git+https://github.com/k2-fsa/OmniVoice.git'

echo "[10/10] Finalizing and verifying installation..."
if [ ! -f .env ]; then
  cp .env.example .env
fi
mkdir -p outputs models/piper

.venv/bin/python - <<'PY'
import sys
import flask
import kokoro
import piper
import torch
import torchaudio
import soundfile
from dotenv import load_dotenv
from omnivoice import OmniVoice

print()
print("Verification")
print("------------")
print("Python:", sys.version.split()[0])
print("Flask: OK")
print("Kokoro: OK")
print("Piper: OK")
print("OmniVoice: OK")
print("SoundFile: OK")
print("Torch:", torch.__version__)
print("Torchaudio:", torchaudio.__version__)
print("CUDA available:", torch.cuda.is_available())
if torch.cuda.is_available():
    print("GPU:", torch.cuda.get_device_name(0))
else:
    print("GPU: not used — Georgian OmniVoice will run on CPU and be slower")
PY

echo
echo "============================================================"
echo " Installation complete"
echo "============================================================"
echo
echo "Start the application with:"
echo "  ./start.sh"
echo
echo "It will open:"
echo "  http://127.0.0.1:5000"
echo
echo "Optional: pre-download Georgian model files for offline reuse:"
echo "  ./download-models.sh"
echo
