from __future__ import annotations

import os
import platform
import re
import sqlite3
import subprocess
import sys
import threading
import uuid
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
from pathlib import Path

from flask import Flask, jsonify, request, send_from_directory
from dotenv import load_dotenv

from tts_engine import (
    OMNIVOICE_GEORGIAN_MODEL_ID,
    command_exists,
    convert_to_mp3,
    discover_piper_models,
    generate_georgian_omnivoice,
    generate_kokoro,
    generate_piper,
)
from voices import (
    GEORGIAN_LANGUAGE,
    GEORGIAN_PRESETS,
    KOKORO_LANGUAGES,
    KOKORO_VOICES,
    PIPER_GEORGIAN_VOICE,
    VOICE_LABELS,
    VOICE_TO_LANG,
    OMNIVOICE_INSTRUCT_CATEGORIES,
    validate_omnivoice_instruct,
)

BASE_DIR = Path(__file__).resolve().parent
load_dotenv(BASE_DIR / ".env")
STATIC_DIR = BASE_DIR / "static"
OUTPUT_DIR = BASE_DIR / "outputs"
PIPER_DIR = BASE_DIR / "models" / "piper"
DB_PATH = BASE_DIR / "voice_studio.db"

OUTPUT_DIR.mkdir(exist_ok=True)
PIPER_DIR.mkdir(parents=True, exist_ok=True)

MAX_TEXT_CHARS = int(os.getenv("MAX_TEXT_CHARS", "50000"))
MAX_WORKERS = int(os.getenv("TTS_WORKERS", "1"))

app = Flask(__name__, static_folder=str(STATIC_DIR), static_url_path="/static")
executor = ThreadPoolExecutor(max_workers=MAX_WORKERS, thread_name_prefix="tts")
jobs: dict[str, dict] = {}
jobs_lock = threading.Lock()



def normalize_georgian_mkhedruli(text: str) -> str:
    """Convert Georgian Mtavruli Unicode capitals to standard Mkhedruli."""
    out = []
    for ch in text:
        cp = ord(ch)
        if 0x1C90 <= cp <= 0x1CBF:
            out.append(chr(cp - 0xBC0))
        else:
            out.append(ch)
    return "".join(out)

def utc_now() -> str:
    return datetime.now(timezone.utc).isoformat()


def db_connect():
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    return conn


def init_db():
    with db_connect() as conn:
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS generations (
                id TEXT PRIMARY KEY,
                created_at TEXT NOT NULL,
                engine TEXT NOT NULL,
                voice TEXT NOT NULL,
                language TEXT NOT NULL DEFAULT '',
                gender TEXT NOT NULL DEFAULT '',
                text_preview TEXT NOT NULL,
                characters INTEGER NOT NULL,
                speed REAL NOT NULL,
                format TEXT NOT NULL,
                duration REAL,
                filename TEXT NOT NULL,
                sample_rate INTEGER
            )
            """
        )
        # Upgrade older databases from previous Local Voice Studio versions.
        existing = {row[1] for row in conn.execute("PRAGMA table_info(generations)")}
        if "language" not in existing:
            conn.execute("ALTER TABLE generations ADD COLUMN language TEXT NOT NULL DEFAULT ''")
        if "gender" not in existing:
            conn.execute("ALTER TABLE generations ADD COLUMN gender TEXT NOT NULL DEFAULT ''")


def save_history(job: dict):
    with db_connect() as conn:
        conn.execute(
            """
            INSERT OR REPLACE INTO generations (
                id, created_at, engine, voice, language, gender, text_preview,
                characters, speed, format, duration, filename, sample_rate
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                job["id"], job["created_at"], job["engine"], job["voice"],
                job.get("language", ""), job.get("gender", ""), job["text"][:180],
                len(job["text"]), job["speed"], job["format"], job.get("duration"),
                job["filename"], job.get("sample_rate"),
            ),
        )


def public_job(job: dict) -> dict:
    allowed = {
        "id", "status", "progress", "stage", "error", "created_at", "engine",
        "voice", "language", "gender", "speed", "format", "duration",
        "sample_rate", "filename", "segments", "instruct",
    }
    payload = {k: v for k, v in job.items() if k in allowed}
    if job.get("status") == "done":
        payload["audio_url"] = f"/api/audio/{job['filename']}"
        payload["download_url"] = f"/api/audio/{job['filename']}?download=1"
    return payload


def set_job(job_id: str, **changes):
    with jobs_lock:
        if job_id in jobs:
            jobs[job_id].update(changes)


def job_progress(job_id: str, value: int, stage: str):
    set_job(job_id, progress=max(0, min(100, int(value))), stage=stage)


def run_generation(job_id: str):
    with jobs_lock:
        job = dict(jobs[job_id])

    wav_path = OUTPUT_DIR / f"{job_id}.wav"
    final_path = wav_path

    try:
        set_job(job_id, status="running", stage="Starting local engine…", progress=3)

        if job["engine"] == "kokoro":
            metadata = generate_kokoro(
                text=job["text"], voice=job["voice"], speed=job["speed"],
                wav_path=wav_path, progress=lambda p, s: job_progress(job_id, p, s),
            )
        elif job["engine"] == "piper":
            metadata = generate_piper(
                text=job["text"], model_path=PIPER_DIR / f"{job['voice']}.onnx",
                speed=job["speed"], wav_path=wav_path,
                progress=lambda p, s: job_progress(job_id, p, s),
            )
        elif job["engine"] == "omnivoice-georgian":
            metadata = generate_georgian_omnivoice(
                text=job["text"], preset_id=job["voice"], speed=job["speed"],
                wav_path=wav_path, progress=lambda p, s: job_progress(job_id, p, s),
                custom_instruct=job.get("custom_instruct") or None,
            )
        else:
            raise ValueError("Unsupported engine.")

        if job["format"] == "mp3":
            job_progress(job_id, 94, "Encoding MP3 locally with FFmpeg…")
            final_path = OUTPUT_DIR / f"{job_id}.mp3"
            convert_to_mp3(wav_path, final_path)
            try:
                wav_path.unlink()
            except OSError:
                pass

        set_job(
            job_id,
            status="done", progress=100, stage="Complete", filename=final_path.name,
            duration=metadata.get("duration"), sample_rate=metadata.get("sample_rate"),
            segments=metadata.get("segments"), instruct=metadata.get("instruct"),
        )
        with jobs_lock:
            completed = dict(jobs[job_id])
        save_history(completed)

    except Exception as exc:
        for path in [wav_path, OUTPUT_DIR / f"{job_id}.mp3"]:
            try:
                if path.exists():
                    path.unlink()
            except OSError:
                pass
        set_job(
            job_id,
            status="error", progress=0, stage="Generation failed",
            error=f"{type(exc).__name__}: {exc}",
        )


@app.get("/")
def index():
    return send_from_directory(STATIC_DIR, "index.html")


@app.get("/api/config")
def config():
    kokoro_voices = []
    for lang_code, language in KOKORO_LANGUAGES.items():
        for voice in KOKORO_VOICES[lang_code]:
            kokoro_voices.append({
                "id": voice,
                "label": VOICE_LABELS.get(voice, voice),
                "lang_code": lang_code,
                "language_id": language["id"],
                "language": language["name"],
                "flag": language["flag"],
                "gender": "female" if len(voice) > 1 and voice[1] == "f" else "male",
            })

    def module_installed(name: str) -> bool:
        try:
            __import__(name)
            return True
        except Exception:
            return False

    piper_models = discover_piper_models(PIPER_DIR)
    piper_geo_ready = any(x["id"] == PIPER_GEORGIAN_VOICE["id"] for x in piper_models)

    cuda_available = False
    cuda_name = None
    try:
        import torch
        cuda_available = bool(torch.cuda.is_available())
        if cuda_available:
            cuda_name = torch.cuda.get_device_name(0)
    except Exception:
        pass

    return jsonify({
        "app": "Local Voice Studio",
        "max_text_chars": MAX_TEXT_CHARS,
        "languages": [
            *[
                {"id": v["id"], "name": v["name"], "flag": v["flag"], "kokoro_code": k}
                for k, v in KOKORO_LANGUAGES.items()
            ],
            {**GEORGIAN_LANGUAGE, "kokoro_code": None},
        ],
        "engines": {
            "kokoro": {
                "installed": module_installed("kokoro"),
                "voices": kokoro_voices,
            },
            "omnivoice-georgian": {
                "installed": module_installed("omnivoice"),
                "model_id": OMNIVOICE_GEORGIAN_MODEL_ID,
                "voices": [
                    {"id": key, **{k: v for k, v in preset.items() if k != "instruct"}}
                    for key, preset in GEORGIAN_PRESETS.items()
                ],
                "valid_instruct": {k: sorted(v) for k, v in OMNIVOICE_INSTRUCT_CATEGORIES.items()},
            },
            "piper": {
                "installed": module_installed("piper"),
                "voices": piper_models,
                "georgian_voice": PIPER_GEORGIAN_VOICE,
                "georgian_ready": piper_geo_ready,
            },
        },
        "system": {
            "python": sys.version.split()[0],
            "platform": platform.platform(),
            "ffmpeg": command_exists("ffmpeg"),
            "espeak_ng": command_exists("espeak-ng") or command_exists("espeak"),
            "cuda": cuda_available,
            "cuda_name": cuda_name,
        },
    })


@app.post("/api/jobs")
def create_job():
    data = request.get_json(silent=True) or {}
    text = str(data.get("text", "")).strip()
    engine = str(data.get("model", data.get("engine", "kokoro"))).strip().lower()
    voice = str(data.get("voice", "af_heart")).strip()
    language = str(data.get("language", "en-US")).strip()
    gender = str(data.get("gender", "")).strip().lower()
    output_format = str(data.get("format", "wav")).strip().lower()
    custom_instruct = str(data.get("instruct", "")).strip()

    try:
        speed = float(data.get("speed", 1.0))
    except (TypeError, ValueError):
        return jsonify(error="speed must be a number."), 400

    if not text:
        return jsonify(error="text is required."), 400
    if len(text) > MAX_TEXT_CHARS:
        return jsonify(error=f"text exceeds the {MAX_TEXT_CHARS:,}-character local limit."), 400
    if engine not in {"kokoro", "piper", "omnivoice-georgian"}:
        return jsonify(error="Unsupported local TTS engine."), 400
    if output_format not in {"wav", "mp3"}:
        return jsonify(error="format must be 'wav' or 'mp3'."), 400
    if not 0.5 <= speed <= 2.0:
        return jsonify(error="speed must be between 0.5 and 2.0."), 400

    if engine == "kokoro":
        if voice not in VOICE_TO_LANG:
            return jsonify(error="Unknown Kokoro voice."), 400
        language = KOKORO_LANGUAGES[VOICE_TO_LANG[voice]]["id"]
        gender = "female" if len(voice) > 1 and voice[1] == "f" else "male"

    elif engine == "omnivoice-georgian":
        preset = GEORGIAN_PRESETS.get(voice)
        if not preset:
            return jsonify(error="Unknown Georgian voice preset."), 400
        language = "ka-GE"
        gender = preset["gender"]
        if len(custom_instruct) > 240:
            return jsonify(error="Custom voice instruction is too long."), 400
        if custom_instruct:
            custom_instruct, instruct_errors = validate_omnivoice_instruct(custom_instruct)
            if instruct_errors:
                return jsonify(
                    error="Invalid OmniVoice voice instruction.",
                    details=instruct_errors,
                    valid_attributes={k: sorted(v) for k, v in OMNIVOICE_INSTRUCT_CATEGORIES.items()},
                ), 400

    elif engine == "piper":
        if not re.fullmatch(r"[A-Za-z0-9_.-]+", voice):
            return jsonify(error="Invalid Piper voice name."), 400
        if not (PIPER_DIR / f"{voice}.onnx").exists():
            return jsonify(error="Selected Piper model is not downloaded locally."), 400
        if voice == PIPER_GEORGIAN_VOICE["id"]:
            language = "ka-GE"
            gender = "female"

    # Normalize Georgian uppercase Mtavruli to standard Mkhedruli before TTS.
    # This also protects direct API clients and pasted text, not only the browser UI.
    if language == "ka-GE":
        text = normalize_georgian_mkhedruli(text)

    if output_format == "mp3" and not command_exists("ffmpeg"):
        return jsonify(error="MP3 requires local FFmpeg. Choose WAV or install FFmpeg."), 400

    job_id = uuid.uuid4().hex
    job = {
        "id": job_id, "status": "queued", "progress": 0, "stage": "Queued", "error": None,
        "created_at": utc_now(), "engine": engine, "voice": voice, "language": language,
        "gender": gender, "text": text, "speed": speed, "format": output_format,
        "custom_instruct": custom_instruct, "filename": "",
    }
    with jobs_lock:
        jobs[job_id] = job
    executor.submit(run_generation, job_id)
    return jsonify(public_job(job)), 202


@app.get("/api/jobs/<job_id>")
def get_job(job_id):
    with jobs_lock:
        job = jobs.get(job_id)
        if not job:
            return jsonify(error="Job not found. In-memory jobs reset when the server restarts."), 404
        return jsonify(public_job(job))


@app.get("/api/history")
def history():
    try:
        limit = min(max(int(request.args.get("limit", 30)), 1), 100)
    except ValueError:
        limit = 30
    with db_connect() as conn:
        rows = conn.execute(
            "SELECT * FROM generations ORDER BY created_at DESC LIMIT ?", (limit,)
        ).fetchall()

    items = []
    for row in rows:
        item = dict(row)
        path = OUTPUT_DIR / item["filename"]
        if path.exists():
            item["audio_url"] = f"/api/audio/{item['filename']}"
            item["download_url"] = f"/api/audio/{item['filename']}?download=1"
            items.append(item)
    return jsonify(items)


@app.get("/api/audio/<filename>")
def audio(filename):
    if not re.fullmatch(r"[a-f0-9]{32}\.(wav|mp3)", filename):
        return jsonify(error="Invalid audio filename."), 400
    if not (OUTPUT_DIR / filename).exists():
        return jsonify(error="Audio file not found."), 404
    return send_from_directory(
        OUTPUT_DIR, filename, as_attachment=request.args.get("download") == "1"
    )


@app.delete("/api/history/<job_id>")
def delete_history(job_id):
    if not re.fullmatch(r"[a-f0-9]{32}", job_id):
        return jsonify(error="Invalid generation ID."), 400
    with db_connect() as conn:
        row = conn.execute("SELECT filename FROM generations WHERE id = ?", (job_id,)).fetchone()
        if row:
            path = OUTPUT_DIR / row["filename"]
            try:
                if path.exists():
                    path.unlink()
            except OSError:
                pass
            conn.execute("DELETE FROM generations WHERE id = ?", (job_id,))
    return jsonify(success=True)


@app.post("/api/piper/download-georgian")
def download_piper_georgian():
    if not re.fullmatch(r"[A-Za-z0-9_.-]+", PIPER_GEORGIAN_VOICE["id"]):
        return jsonify(error="Invalid bundled Piper voice id."), 500
    try:
        import piper  # noqa: F401
    except Exception:
        return jsonify(error="Piper is not installed. Run the full installer first."), 400

    try:
        proc = subprocess.run(
            [
                sys.executable, "-m", "piper.download_voices", "--download-dir", str(PIPER_DIR),
                PIPER_GEORGIAN_VOICE["id"],
            ],
            capture_output=True, text=True, timeout=420,
        )
    except subprocess.TimeoutExpired:
        return jsonify(error="Piper Georgian voice download timed out."), 504

    if proc.returncode != 0:
        return jsonify(
            error="Piper Georgian voice download failed.",
            details=(proc.stderr or proc.stdout)[-1800:],
        ), 500
    return jsonify(success=True, voice=PIPER_GEORGIAN_VOICE["id"], models=discover_piper_models(PIPER_DIR))


@app.get("/api/health")
def health():
    return jsonify(
        status="ok", local_only=True,
        active_jobs=sum(1 for j in jobs.values() if j.get("status") in {"queued", "running"}),
    )


init_db()

if __name__ == "__main__":
    host = os.getenv("VOICE_STUDIO_HOST", "172.23.48.88")
    port = int(os.getenv("VOICE_STUDIO_PORT", "5000"))
    debug = os.getenv("VOICE_STUDIO_DEBUG", "0") == "1"
    app.run(host=host, port=port, debug=debug, threaded=True)
