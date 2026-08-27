# Local Voice Studio — Clean Full Build

A fully local audio-only TTS web application with a redesigned interface.

- Kokoro for supported international languages
- Georgian OmniVoice with male/female Voice Design presets
- Piper Georgian Natia as a lightweight fallback
- WAV/MP3 output, waveform preview, history and local downloads
- Python 3.12 isolated from Kali's system Python
- No TTS API keys, credits, per-minute charges or per-character billing

## Clean Kali install

```bash
chmod +x *.sh
./install-linux.sh
./start.sh
```

Open `http://127.0.0.1:5000` if the browser does not open automatically.

See `FIRST_RUN.txt` for the shortest setup guide.

---


A self-hosted, audio-only text-to-speech web application with **no paid TTS APIs and no credit system**.

## Engines

- **Kokoro 0.9.4** — local general-language TTS.
- **OmniVoice Georgian** (`NMikka/omnivoice-finetuned-ka`) — local Georgian TTS with male and female voice-design presets.
- **Piper** — optional lightweight local TTS; includes the Georgian `ka_GE-natia-medium` female voice as a fallback.
- **FFmpeg** — local WAV-to-MP3 conversion.

The application never contains JSON2Video, ElevenLabs, Azure, Google TTS, or another metered TTS provider.

## Georgian presets

The names below are **Local Voice Studio UI presets**, not claimed real/pretrained speaker identities. Each maps to a descriptive OmniVoice voice-design instruction.

### Male

- **Giorgi** — adult, calm, professional, medium-low pitch
- **Dato** — mature, deep, confident narrator
- **Luka** — young adult, friendly, conversational

### Female

- **Nino** — adult, calm, professional
- **Mariam** — young adult, warm, conversational
- **Ana** — mature, clear, educational narrator

The Advanced panel lets you override the preset with a custom instruction such as:

```text
male, adult, calm, professional, clear
```

or:

```text
female, young adult, warm, conversational
```

## Request format

Georgian:

```json
{
  "type": "voice",
  "model": "omnivoice-georgian",
  "language": "ka-GE",
  "voice": "ka_male_professional",
  "gender": "male",
  "text": "გამარჯობა. ეს არის ქართული ტექსტიდან ხმის გენერაციის ტესტი.",
  "speed": 1.0,
  "format": "mp3"
}
```

English/Kokoro:

```json
{
  "type": "voice",
  "model": "kokoro",
  "language": "en-US",
  "voice": "af_heart",
  "gender": "female",
  "text": "This audio is generated locally.",
  "speed": 1.0,
  "format": "wav"
}
```

## Kali Linux / Debian / Ubuntu — full installation

The installer intentionally uses **project-local Python 3.12** because Kokoro 0.9.4 does not support Python 3.13+. It does not replace Kali's system Python.

```bash
cd local-voice-studio
chmod +x *.sh
./install-linux.sh
```

The full installer installs:

- Python 3.12 via `uv`
- Flask
- Kokoro 0.9.4
- Piper
- PyTorch 2.8.0 + torchaudio 2.8.0
- OmniVoice from the official k2-fsa source repository
- eSpeak NG
- FFmpeg
- libsndfile

Then start:

```bash
./start.sh
```

Open:

```text
http://127.0.0.1:5000
```

## Pre-download models for offline use

The Python packages are installed by `install-linux.sh`, but large model files are downloaded only when used.

To pre-cache the Georgian OmniVoice model and Piper Natia voice:

```bash
./download-models.sh
```

Kokoro downloads its required model/voice assets when a Kokoro voice is first used. Run each Kokoro voice/language once before disconnecting the machine if you need a fully offline deployment.

## Lightweight installation

If the computer is too slow for the 600M-parameter Georgian OmniVoice model:

```bash
./install-lite.sh
```

This gives you Kokoro + Piper. Then download Natia from the System page or:

```bash
.venv/bin/python -m piper.download_voices --download-dir models/piper ka_GE-natia-medium
```

The lite configuration supports Georgian through Natia, but **male Georgian presets require OmniVoice**.

## Hardware

OmniVoice Georgian works on CPU, but the model author recommends a GPU. Around 3 GB VRAM is sufficient for fp16 inference according to the model card. The app automatically uses `cuda:0` when PyTorch detects CUDA; otherwise it uses CPU/float32.

Kokoro and Piper are substantially lighter and are good CPU options.

## First Georgian generation

1. Open Studio.
2. Choose `🇬🇪 ქართული — Georgian`.
3. Engine automatically becomes `OmniVoice Georgian · Male/Female`.
4. Choose `Male` or `Female`.
5. Choose a preset.
6. Paste Georgian text.
7. Select WAV or MP3.
8. Click **Generate audio**.

Example:

```text
გამარჯობა. ეს არის სრულიად ლოკალური ქართული ტექსტიდან ხმის გენერაციის ტესტი.
```

On the first OmniVoice request, loading can take longer because model weights may need to be downloaded and cached.

## Features

- local male/female Georgian synthesis
- automatic language → engine selection
- Kokoro multi-language voices
- Piper Georgian fallback
- configurable voice gender
- synthetic Georgian voice presets
- optional custom voice-design instruction
- speed control
- WAV output
- local MP3 encoding
- real background generation jobs
- progress status
- audio playback
- downloads
- SQLite history
- delete local outputs
- responsive UI
- local system/GPU status
- live JSON payload
- no API keys
- no TTS credits

## Local architecture

```text
Browser
   |
   | POST /api/jobs
   v
Flask backend
   |
   +-- non-Georgian ----> Kokoro ------------------+
   |                                               |
   +-- Georgian --------> OmniVoice Georgian ------+--> WAV
   |       male/female voice design                |     |
   |                                               |     +--> FFmpeg --> MP3
   +-- Georgian lite ---> Piper Natia -------------+
```

## Security/network behavior

The server binds to `127.0.0.1` by default. Keep it that way for a personal workstation.

If you later expose it on a LAN or Internet-facing server, add authentication, TLS, request-size limits and per-user job quotas first. Neural TTS endpoints can consume significant CPU/GPU resources.

## Environment options

Copy:

```bash
cp .env.example .env
```

Supported values:

```env
VOICE_STUDIO_HOST=127.0.0.1
VOICE_STUDIO_PORT=5000
VOICE_STUDIO_DEBUG=0
MAX_TEXT_CHARS=50000
TTS_WORKERS=1
```

## Project layout

```text
local-voice-studio/
├── app.py
├── tts_engine.py
├── voices.py
├── requirements.txt
├── requirements-omnivoice.txt
├── requirements-extra-languages.txt
├── install-linux.sh
├── install-lite.sh
├── download-models.sh
├── start.sh
├── repair-kali-python312.sh
├── setup-windows.ps1
├── .env.example
├── static/
│   ├── index.html
│   ├── styles.css
│   └── app.js
├── models/
│   └── piper/
└── outputs/
```

## API

### Config

```http
GET /api/config
```

### Create generation

```http
POST /api/jobs
Content-Type: application/json
```

### Job progress

```http
GET /api/jobs/{job_id}
```

### Audio history

```http
GET /api/history
```

### Health

```http
GET /api/health
```

## Notes on licensing

The included application code does not bundle the model weights themselves. Review the upstream licenses for each engine/model before redistribution or commercial packaging. Kokoro and the Georgian OmniVoice model publish Apache-2.0 licensing; the current Piper engine repository is GPL-3.0, and voice files may carry their own metadata/licenses.

## OmniVoice Voice Design attributes

OmniVoice Voice Design does **not** accept free-form style prose. The current supported
English attributes are categorical:

- Gender: `male`, `female`
- Age: `child`, `teenager`, `young adult`, `middle-aged`, `elderly`
- Pitch: `very low pitch`, `low pitch`, `moderate pitch`, `high pitch`, `very high pitch`
- Style: `whisper`
- English accents: supported by OmniVoice, but only effective for English synthesis

For Georgian presets this project intentionally uses only gender + age + pitch, for example:

```text
male, middle-aged, low pitch
female, young adult, moderate pitch
```

The backend validates custom instructions before starting a generation job, so unsupported
items are now returned as a clear HTTP 400 error instead of failing deep inside OmniVoice.

## Georgian text normalization

When Georgian is selected, the browser and backend automatically convert Georgian
Mtavruli capitals (for example `ᲕᲘᲜ ᲮᲐᲠ?`) to standard Mkhedruli (`ვინ ხარ?`).
This conversion affects only the Georgian Mtavruli Unicode range; Latin uppercase
text such as `SOC`, `API`, URLs, IP addresses, and acronyms are preserved.

