$ErrorActionPreference = "Stop"
Write-Host "Local Voice Studio full setup (Windows)"
if (-not (Get-Command uv -ErrorAction SilentlyContinue)) {
    Write-Host "Install uv first from https://docs.astral.sh/uv/ then rerun this script."
    exit 1
}
uv python install 3.12
if (Test-Path .venv) { Remove-Item -Recurse -Force .venv }
uv venv --python 3.12 .venv
uv pip install --python .venv\Scripts\python.exe -r requirements.txt
uv pip install --python .venv\Scripts\python.exe -r requirements-extra-languages.txt
uv pip install --python .venv\Scripts\python.exe -r requirements-omnivoice.txt
uv pip install --python .venv\Scripts\python.exe "git+https://github.com/k2-fsa/OmniVoice.git"
Write-Host "Install eSpeak NG and FFmpeg if they are not already on PATH."
Write-Host "Run: .\.venv\Scripts\python.exe app.py"
