# BhashaDub AI: AI-Powered Video Dubbing (English to Indian Regional Languages)

> **PROJECT ID: PRJ_226**  
> **Topic**: Developing Software for Dubbing Videos from English to Other Indian Regional Languages

---

## 1. Problem Statement & Objective

Educational lectures, digital tutorials, governmental public-service announcements, and e-learning resources are overwhelmingly produced in the English language. This creates a significant communication and comprehension barrier for millions of students, professionals, and citizens across India whose primary language is an Indian regional language.

**BhashaDub AI** is an end-to-end, production-style web application designed to break these language barriers. It accepts an English source video uploaded by the user, automatically extracts the audio, transcribes English speech with precise sentence-level boundary timestamps, translates the transcript into an Indian regional language, synthesizes natural regional-language speech, synchronizes the synthesized audio along the original video timeline with silence preservation, and produces a finalized downloadable dubbed video.

---

## 2. Core Architecture Pipeline

```mermaid
flowchart LR
    A[English Input Video] --> B[FFmpeg Audio Extraction]
    B --> C[Whisper ASR]
    C --> D[English Transcript + Timestamps]
    D --> E[IndicTrans2 Translation]
    E --> F[Regional Language Text]
    F --> G[Indic-TTS / Neural TTS]
    G --> H[Regional Speech Audio]
    H --> I[Timestamp Synchronization]
    I --> J[FFmpeg Audio Video Merge]
    J --> K[Dubbed Output Video]
    K --> L[Optional AI Lip Synchronization]
```

### Stage Breakdown:
1. **Video Upload & Validation**: Validates video integrity, format (MP4, MKV, AVI, MOV, WEBM), and file size.
2. **Audio Extraction**: FFmpeg extracts 16kHz mono 16-bit linear PCM WAV, normalizes volume, and verifies audio stream presence.
3. **Speech Recognition (ASR)**: OpenAI Whisper transcribes English dialogue into structured JSON segments with start and end timestamps.
4. **Machine Translation (NMT)**: AI4Bharat IndicTrans2 architecture translates text while strictly preserving timestamp ranges.
5. **Speech Synthesis (TTS)**: Regional voice synthesis with duration-aware speed adaptation to prevent speech overlap or robotic distortion.
6. **Audio-Video Synchronization**: Places synthesized audio segments at exact timeline offsets, padding with silence during pauses.
7. **Video Merging**: FFmpeg remuxes video frames (`-c:v copy`) with new AAC regional audio for fast, lossless output.
8. **Optional Lip Sync**: Pluggable Wav2Lip architecture with graceful fallback.

---

## 3. Supported Indian Languages

BhashaDub AI supports 6 major Indian languages out-of-the-box, with an extensible configuration system:

| Language | Native Script | Script Code | Primary Neural Voice |
| :--- | :--- | :--- | :--- |
| **Hindi** | हिन्दी | `hin_Deva` | `hi-IN-MadhurNeural` |
| **Tamil** | தமிழ் | `tam_Taml` | `ta-IN-ValluvarNeural` |
| **Telugu** | తెలుగు | `tel_Telu` | `te-IN-MohanNeural` |
| **Kannada** | ಕನ್ನಡ | `kan_Knda` | `kn-IN-GaganNeural` |
| **Marathi** | मराठी | `mar_Deva` | `mr-IN-ManoharNeural` |
| **Bengali** | বাংলা | `ben_Beng` | `bn-IN-BashkarNeural` |

*Additional languages (Gujarati, Malayalam, Odia, Punjabi) can be added simply by appending to `Config.SUPPORTED_LANGUAGES` in `config.py`.*

---

## 4. Technology Stack

- **Frontend**: HTML5, CSS3, JavaScript (ES6+), Bootstrap 5.3, Bootstrap Icons, Glassmorphic SaaS Dark Theme
- **Backend**: Python 3.13+, Flask 3.1, Werkzeug, SQLite3
- **Speech Recognition (ASR)**: OpenAI Whisper (`tiny`, `base`, `small`) with acoustic energy segmentation fallback
- **Machine Translation (NMT)**: AI4Bharat IndicTrans2 adapter / Deep-Translator multi-lingual provider
- **Text-to-Speech (TTS)**: Indic-TTS adapter, Microsoft Neural Edge-TTS, Google TTS (gTTS) fallback
- **Audio & Video Processing**: FFmpeg 7.1, PyDub, Subprocess streaming
- **Testing**: Pytest

---

## 5. Directory Structure

```
video-dubbing/
├── app.py                      # Flask entry point & application factory
├── config.py                   # Centralized configuration & FFmpeg resolver
├── requirements.txt            # Project dependencies
├── .env.example                # Sample environment variables
├── .gitignore                  # Git exclusions
├── README.md                   # Comprehensive documentation
│
├── models/                     # Modular AI Model Interfaces & Adapters
│   ├── __init__.py
│   ├── whisper_model.py        # OpenAI Whisper ASR & fallback
│   ├── translation_model.py    # IndicTrans2 & DirectTranslator NMT
│   └── tts_model.py            # Indic-TTS, Edge-TTS & gTTS
│
├── services/                   # Business Logic & Core Pipeline
│   ├── __init__.py
│   ├── audio_extractor.py      # FFmpeg 16kHz mono audio extraction
│   ├── transcription_service.py# Segment-level transcription
│   ├── translation_service.py  # Regional translation preserving timestamps
│   ├── tts_service.py          # Regional speech synthesis
│   ├── synchronization_service.py # Timeline audio alignment & duration fitting
│   ├── video_service.py        # FFmpeg audio-video merging & SRT subtitles
│   ├── lip_sync_service.py     # Optional Wav2Lip adapter
│   ├── evaluation_service.py   # WER, BLEU, MOS & Sync Offset calculator
│   └── pipeline_manager.py     # Async background pipeline coordinator & SSE
│
├── routes/                     # HTTP Web Endpoints
│   ├── __init__.py
│   ├── main_routes.py          # Views (Home, Studio, Processing, Transcript, Result)
│   └── api_routes.py           # REST APIs (Upload, Start, Status, SSE Stream, Download)
│
├── database/                   # Data Persistence
│   ├── schema.sql              # SQLite schema (jobs, segments, outputs)
│   └── db.py                   # Thread-safe SQLite CRUD helpers
│
├── templates/                  # Jinja2 Frontend Templates
│   ├── base.html               # Master layout with navbar & footer
│   ├── index.html              # Landing page with workflow & tech stack
│   ├── dubbing.html            # Upload & Language selection studio
│   ├── processing.html         # Real-time 8-stage stepper & live SSE terminal
│   ├── transcript.html         # Interactive transcript editor & re-dub trigger
│   ├── result.html             # Dual video player, metrics & download
│   └── history.html            # Past dubbing jobs table
│
├── static/                     # Static UI Assets
│   ├── css/style.css           # Modern dark SaaS styling
│   └── js/app.js               # Client-side upload, SSE stream & transcript logic
│
├── uploads/                    # Stored user video files
├── processing/                 # Temporary extracted WAVs and segment audios
├── outputs/                    # Final dubbed MP4 videos and SRT subtitles
│
└── tests/                      # Automated Test Suite
    ├── test_audio.py           # Audio extraction tests
    ├── test_translation.py     # NMT tests across 6 Indian languages
    ├── test_tts.py             # TTS synthesis & duration tests
    ├── test_video.py           # Video merging & metadata tests
    ├── test_api.py             # REST API tests
    └── test_integration.py     # Complete end-to-end dubbing pipeline test
```

---

## 6. Installation & Setup Guide

### 1. Prerequisites
- **Python 3.10+** (tested on Python 3.13)
- **Windows / Linux / macOS**

### 2. FFmpeg Setup
FFmpeg is automatically provided via the precompiled `imageio-ffmpeg` package bundled in the requirements. Alternatively, you can use system FFmpeg:
- On Windows: `winget install Gyan.FFmpeg`
- On Ubuntu/Debian: `sudo apt install ffmpeg`

### 3. Clone and Setup Environment
```powershell
# Navigate to project directory
cd video-dubbing

# Create virtual environment (optional but recommended)
python -m venv venv
.\venv\Scripts\Activate.ps1

# Install requirements
python -m pip install -r requirements.txt
```

### 4. Configuration
Copy the sample environment file:
```powershell
cp .env.example .env
```

---

## 7. Running the Application

### Option A: Production WSGI Server (Recommended)
Using Waitress multi-threaded production WSGI server:
```powershell
python wsgi.py
```
*(Or double-click `run.bat` / run `.\run.ps1`)*

### Option B: Development Server
```powershell
python app.py
```

Open your browser and navigate to:
```
http://localhost:5000
```

---

## 8. API Reference

| Endpoint | Method | Description |
| :--- | :--- | :--- |
| `/api/upload` | `POST` | Upload English video; returns `job_id` and metadata |
| `/api/dubbing/start` | `POST` | Launch background processing pipeline |
| `/api/dubbing/status/<job_id>` | `GET` | Get current stage and progress percentage |
| `/api/dubbing/stream/<job_id>` | `GET` | Live Server-Sent Events (SSE) progress stream |
| `/api/dubbing/transcript/<job_id>` | `GET` / `POST` | View or update timestamped transcript segments |
| `/api/dubbing/redub/<job_id>` | `POST` | Re-synthesize and re-merge video after editing |
| `/api/dubbing/result/<job_id>` | `GET` | Get final video metadata and evaluation metrics |
| `/api/dubbing/download/<job_id>` | `GET` | Download or stream the finalized dubbed video |
| `/api/dubbing/subtitles/<job_id>` | `GET` | Download generated `.srt` subtitles |
| `/api/dubbing/cancel/<job_id>` | `POST` | Cancel active processing job |
| `/api/languages` | `GET` | List supported Indian languages |
| `/api/system/health` | `GET` | System diagnostics (FFmpeg, disk, models) |

---

## 9. Evaluation Metrics

The system calculates automated quantitative benchmarks stored with each dubbing job:

1. **Word Error Rate (WER)**: Evaluates speech recognition accuracy against transcription references.
2. **BLEU Score**: Measures n-gram precision between source text and regional translation.
3. **Mean Opinion Score (MOS)**: Acoustic naturalness score (1.0 to 5.0) based on segment continuity and timing.
4. **Audio-Video Synchronization Offset (ms)**: Temporal variance in milliseconds between audio segment boundaries and video visual timeline.
5. **End-to-End Processing Time**: Real wall-clock duration broken down per pipeline stage.

---

## 10. Automated Testing

Run the full pytest suite:
```powershell
pytest tests/ -v
```
All unit tests and end-to-end integration tests will execute, generating a sample synthetic test video, transcribing, translating to Kannada, synthesizing speech, synchronizing, and exporting the final dubbed video.
