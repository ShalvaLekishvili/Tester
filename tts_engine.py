from __future__ import annotations

import re
import shutil
import subprocess
import threading
import wave
from pathlib import Path
from typing import Callable

import numpy as np
import soundfile as sf

from voices import GEORGIAN_PRESETS, VOICE_TO_LANG

SAMPLE_RATE = 24000
KOKORO_MODEL_ID = "hexgrad/Kokoro-82M"
OMNIVOICE_GEORGIAN_MODEL_ID = "NMikka/omnivoice-finetuned-ka"

_KOKORO_PIPELINES = {}
_KOKORO_LOCK = threading.Lock()
_PIPER_VOICES = {}
_PIPER_LOCK = threading.Lock()
_OMNIVOICE_MODEL = None
_OMNIVOICE_LOCK = threading.Lock()


def command_exists(name: str) -> bool:
    return shutil.which(name) is not None


def chunk_text(text: str, max_chars: int = 650) -> list[str]:
    """Split long narration at sentence/phrase boundaries."""
    text = re.sub(r"\r\n?", "\n", text).strip()
    if not text:
        return []

    paragraphs = [p.strip() for p in re.split(r"\n{2,}", text) if p.strip()]
    result: list[str] = []

    for paragraph in paragraphs:
        sentences = re.split(r"(?<=[.!?。！？])\s+", paragraph)
        current = ""

        for sentence in sentences:
            sentence = sentence.strip()
            if not sentence:
                continue

            clauses = re.split(r"(?<=[,;:])\s+", sentence) if len(sentence) > max_chars else [sentence]
            for clause in clauses:
                if len(clause) > max_chars:
                    words = clause.split()
                    piece = ""
                    for word in words:
                        candidate = f"{piece} {word}".strip()
                        if piece and len(candidate) > max_chars:
                            if current:
                                result.append(current)
                                current = ""
                            result.append(piece)
                            piece = word
                        else:
                            piece = candidate
                    if piece:
                        if current:
                            result.append(current)
                            current = ""
                        result.append(piece)
                    continue

                candidate = f"{current} {clause}".strip()
                if current and len(candidate) > max_chars:
                    result.append(current)
                    current = clause
                else:
                    current = candidate

        if current:
            result.append(current)

    return result or [text]


def _to_numpy(audio) -> np.ndarray:
    if hasattr(audio, "detach"):
        audio = audio.detach().cpu().float().numpy()
    return np.asarray(audio, dtype=np.float32).reshape(-1)


def _get_kokoro_pipeline(lang_code: str):
    with _KOKORO_LOCK:
        if lang_code not in _KOKORO_PIPELINES:
            from kokoro import KPipeline
            _KOKORO_PIPELINES[lang_code] = KPipeline(lang_code=lang_code)
        return _KOKORO_PIPELINES[lang_code]


def generate_kokoro(
    text: str,
    voice: str,
    speed: float,
    wav_path: Path,
    progress: Callable[[int, str], None],
) -> dict:
    lang = VOICE_TO_LANG.get(voice)
    if not lang:
        raise ValueError(f"Unknown Kokoro voice: {voice}")

    progress(8, "Loading Kokoro locally…")
    pipeline = _get_kokoro_pipeline(lang)
    segments = chunk_text(text)
    silence = np.zeros(int(SAMPLE_RATE * 0.16), dtype=np.float32)
    audio_parts: list[np.ndarray] = []

    for index, segment in enumerate(segments):
        progress(12 + int((index / max(len(segments), 1)) * 74),
                 f"Kokoro segment {index + 1} of {len(segments)}…")
        generator = pipeline(segment, voice=voice, speed=speed, split_pattern=r"\n+")
        segment_parts = []
        for _, _, audio in generator:
            arr = _to_numpy(audio)
            if arr.size:
                segment_parts.append(arr)

        if not segment_parts:
            raise RuntimeError(f"Kokoro produced no audio for segment {index + 1}.")
        if audio_parts:
            audio_parts.append(silence)
        audio_parts.append(np.concatenate(segment_parts))

    progress(90, "Writing WAV…")
    final_audio = np.concatenate(audio_parts)
    sf.write(str(wav_path), final_audio, SAMPLE_RATE, subtype="PCM_16")
    return {
        "sample_rate": SAMPLE_RATE,
        "duration": round(len(final_audio) / SAMPLE_RATE, 2),
        "segments": len(segments),
    }


def discover_piper_models(models_dir: Path) -> list[dict]:
    models = []
    for onnx in sorted(models_dir.glob("*.onnx")):
        config = Path(str(onnx) + ".json")
        models.append({
            "id": onnx.stem,
            "model_path": str(onnx),
            "config_present": config.exists(),
        })
    return models


def _get_piper_voice(model_path: Path):
    key = str(model_path.resolve())
    with _PIPER_LOCK:
        if key not in _PIPER_VOICES:
            from piper import PiperVoice
            _PIPER_VOICES[key] = PiperVoice.load(str(model_path))
        return _PIPER_VOICES[key]


def generate_piper(
    text: str,
    model_path: Path,
    speed: float,
    wav_path: Path,
    progress: Callable[[int, str], None],
) -> dict:
    if not model_path.exists():
        raise FileNotFoundError(f"Piper model not found: {model_path.name}")

    progress(12, "Loading Piper voice…")
    voice = _get_piper_voice(model_path)

    try:
        from piper.config import SynthesisConfig
        synth_config = SynthesisConfig(length_scale=(1.0 / speed))
    except Exception:
        synth_config = None

    progress(35, "Synthesizing locally with Piper…")
    with wave.open(str(wav_path), "wb") as wav_file:
        if synth_config is None:
            voice.synthesize_wav(text, wav_file)
        else:
            voice.synthesize_wav(text, wav_file, syn_config=synth_config)

    with wave.open(str(wav_path), "rb") as wav_file:
        frames = wav_file.getnframes()
        rate = wav_file.getframerate()
        duration = frames / rate if rate else 0

    progress(90, "Finalizing WAV…")
    return {"sample_rate": rate, "duration": round(duration, 2), "segments": 1}


def _get_omnivoice_model(progress: Callable[[int, str], None]):
    global _OMNIVOICE_MODEL
    with _OMNIVOICE_LOCK:
        if _OMNIVOICE_MODEL is None:
            progress(7, "Loading Georgian OmniVoice model… first load may download weights")
            import torch
            from omnivoice import OmniVoice

            if torch.cuda.is_available():
                device_map = "cuda:0"
                dtype = torch.float16
            else:
                device_map = "cpu"
                dtype = torch.float32

            _OMNIVOICE_MODEL = OmniVoice.from_pretrained(
                OMNIVOICE_GEORGIAN_MODEL_ID,
                device_map=device_map,
                dtype=dtype,
                load_asr=False,
            )
        return _OMNIVOICE_MODEL


def _omnivoice_result_to_numpy(result) -> np.ndarray:
    # OmniVoice returns a list/tuple whose first item is an audio tensor.
    if isinstance(result, (list, tuple)):
        if not result:
            raise RuntimeError("OmniVoice returned an empty result.")
        result = result[0]
    return _to_numpy(result)


def generate_georgian_omnivoice(
    text: str,
    preset_id: str,
    speed: float,
    wav_path: Path,
    progress: Callable[[int, str], None],
    custom_instruct: str | None = None,
) -> dict:
    preset = GEORGIAN_PRESETS.get(preset_id)
    if not preset:
        raise ValueError(f"Unknown Georgian voice preset: {preset_id}")

    model = _get_omnivoice_model(progress)
    from omnivoice.models.omnivoice import OmniVoiceGenerationConfig

    instruct = (custom_instruct or preset["instruct"]).strip()
    # Shorter chunks reduce long-form pacing instability and keep progress meaningful.
    segments = chunk_text(text, max_chars=430)
    silence = np.zeros(int(SAMPLE_RATE * 0.18), dtype=np.float32)
    audio_parts: list[np.ndarray] = []

    for index, segment in enumerate(segments):
        progress(15 + int((index / max(len(segments), 1)) * 70),
                 f"Georgian voice segment {index + 1} of {len(segments)}…")
        result = model.generate(
            text=segment,
            language="Georgian",
            instruct=instruct,
            speed=speed,
            generation_config=OmniVoiceGenerationConfig(
                num_step=32,
                guidance_scale=2.0,
            ),
        )
        arr = _omnivoice_result_to_numpy(result)
        if not arr.size:
            raise RuntimeError(f"OmniVoice produced no audio for segment {index + 1}.")
        if audio_parts:
            audio_parts.append(silence)
        audio_parts.append(arr)

    progress(90, "Writing Georgian WAV…")
    final_audio = np.concatenate(audio_parts)
    sf.write(str(wav_path), final_audio, SAMPLE_RATE, subtype="PCM_16")
    return {
        "sample_rate": SAMPLE_RATE,
        "duration": round(len(final_audio) / SAMPLE_RATE, 2),
        "segments": len(segments),
        "instruct": instruct,
    }


def convert_to_mp3(wav_path: Path, mp3_path: Path) -> None:
    if not command_exists("ffmpeg"):
        raise RuntimeError("MP3 export requires local FFmpeg. Install FFmpeg or choose WAV.")
    subprocess.run(
        [
            "ffmpeg", "-hide_banner", "-loglevel", "error", "-y",
            "-i", str(wav_path), "-codec:a", "libmp3lame", "-b:a", "192k", str(mp3_path),
        ],
        check=True,
        timeout=300,
    )
