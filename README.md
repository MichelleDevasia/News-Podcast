# AI News Podcast

Personal news discovery and multilingual podcast generation, running on Windows with React + Vite and Python + FastAPI. Guest listening and downloads require no account, database or Supabase setup.

## Current news and podcast workflow

The active news application is India-only: All India, 28 states and 8 union territories, with shared React/API/CLI filters and transparent progressive-fill labels. Discovery uses the configured unified provider pipeline, not a UI-only legacy fallback.

The website conversation mode now uses the separate hosted-free Audio Studio adapter and two Indian-English Edge voices. It receives the exact displayed news snapshot without re-running collection. See [Audio Studio setup and limits](audio_studio/README.md), including the private-key startup helper. Existing legacy audio endpoints remain available; article narration retains its original voice setup. Audio Studio requires a free LLM key in the backend process environment. It now supports background generation progress, validated source references, retry checkpoints, speaker-labelled transcript timing, measured MP3 duration and preservation of the previous episode during regeneration. The existing player and explicit article-narration mode remain.

**Current Audio Studio limitation:** English/en-IN is the only enabled conversation language; live generated-episode quality still needs review. The older narration setup has two working US-English Windows desktop voices. Neural Indic Parler-TTS access/setup is blocked, so full Malayalam, Tamil, Hindi and Kannada audio is not yet verified. Other accents are not silently substituted. Audio Studio estimates duration automatically from the selected story count. The retained legacy workflow uses 5/10/15/20/30-minute choices; the existing news form parameters are unchanged. Actual audio duration is measured and short episodes are labelled honestly.

See [legacy two-host podcast architecture, setup and limitations](docs/TWO_HOST_PODCAST.md). The existing neural benchmark instructions below remain applicable; access approval and listening review must precede claims of multilingual quality.

## Start on Windows

Run commands from the repository root. Python 3.10 or 3.11 is recommended for the isolated speech stack; do not install speech packages into system Python 3.14.

```powershell
py -3.10 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r backend/requirements.txt
npm.cmd --prefix frontend ci
.\.venv\Scripts\python.exe -m uvicorn backend.app.main:app --host 127.0.0.1 --port 8001
```

In another terminal:

```powershell
npm.cmd --prefix frontend run dev -- --host 127.0.0.1
```

Open http://127.0.0.1:5173. Vite forwards `/api` to port 8001. Install FFmpeg/FFprobe and make both available on PATH for episode validation. Audio Studio conversation mode needs its isolated environment and a free hosted-provider key, not Ollama. The retained legacy conversation endpoint needs Ollama at http://127.0.0.1:11434 with `gemma3:4b` if explicitly used. Existing Ollama installations do not need reinstalling.

## Configuration

Defaults work without a `.env`. To customize them, copy `.env.example` to the root `.env` and edit locally; never commit credentials. The backend loads only that root file, once, without overriding process environment variables. Invalid URLs, switches and positive integer settings fail startup. Secret values are excluded from settings representations.

| Setting | Default/purpose |
| --- | --- |
| `OLLAMA_URL`, `OLLAMA_MODEL` | Local origin and `gemma3:4b`; remote origins are rejected. |
| `OLLAMA_TIMEOUT_SECONDS` | 1200 seconds per model request. |
| `NEWSDATA_ENABLED`, `NEWSDATA_API_KEY` | Disabled by default; a key alone does not enable requests. Enable only for an approved free account. |
| `FRONTEND_ORIGINS` | localhost and 127.0.0.1 on port 5173; comma-separated HTTP(S) origins. |
| `LOCAL_TTS_MODEL`, `LOCAL_TTS_REVISION` | Indic Parler-TTS and `main`; benchmark reports record the resolved commit for subsequent pinning. Local neural worker integrated; access, dependencies and listening review are still required. |
| `LOCAL_TTS_DEVICE`, `LOCAL_TTS_PYTHON` | CPU; defaults to `.venv-tts/Scripts/python.exe`. |
| `ARTIFACT_DIRECTORY`, `ARTIFACT_RETENTION_HOURS` | `data`, 24 hours. Background episode jobs expire automatically; CLI smoke artifacts are separate local files. |
| `WINDOWS_US_VOICES` | false; controls legacy narration. Conversation auto-selects the installed US pair when that accent is requested. |

Frontend configuration contains only optional `VITE_API_ORIGIN` (default empty, using the proxy). Vite reads `frontend/.env` at startup/build time. No credential belongs in a `VITE_` variable.

## Health and readiness

- `/api/health`: process health, independent of provider availability.
- `/api/readiness`: read-only checks for Ollama/model, FFmpeg, FFprobe, isolated speech packages and local model files. It never loads a model, downloads weights or synthesizes audio. Readiness can pass through the installed US-English desktop pair. Per-language/accent capability and quality flags remain separate; `local_tts_integrated=true` means the adapter exists, not that multilingual voices passed review.
- `/docs`: existing FastAPI routes. Account, profile, library and admin routes are retired.

## Speech feasibility gate

Use the approved local model only. The model currently requires accepting access terms at https://huggingface.co/ai4bharat/indic-parler-tts. Accept them personally and configure a read token as `HF_TOKEN` in the local benchmark terminal. Never paste tokens into chat. No paid inference provider is used.

```powershell
py -3.10 -m venv .venv-tts
.\.venv-tts\Scripts\python.exe -m pip install -r backend/requirements-tts.txt
.\.venv-tts\Scripts\python.exe scripts/benchmark_tts.py --check
.\.venv-tts\Scripts\python.exe scripts/benchmark_tts.py --run
```

`--check` reports gated access or missing dependencies without downloading weights. `--run` downloads model assets into `data/tts-benchmark/model-cache` and produces two WAV samples for each of the five languages. Reports record Python/package versions, resolved model/tokenizer revisions, model-load time, peak process RAM, audio duration and synthesis real-time factor. Lower real-time factor is faster; 10 means ten seconds of synthesis per second of audio. Intel Arc is not CUDA; use CPU for this first compatibility check.

Listen to every sample with fluent speakers. Assess intelligibility, naturalness, consistent and distinguishable hosts, pronunciation and missing/repeated words. Tamil's two listed voices especially need review. Generated files and successful decoding are not quality approval. When all samples pass, set `human_review` to `passed` in the generated `report.json`, then run:

```powershell
.\.venv-tts\Scripts\python.exe scripts/benchmark_tts.py --run --sustained --language en
```

This repeatedly synthesizes new turns until at least five minutes of audio has been generated; it does not merely duplicate WAV bytes. Run for the other languages as needed. Keep reports local and record measured feasibility in `docs/phase1-status.md`. If model access or hardware fails, do not claim speech acceptance or switch providers silently.

## Verification

```powershell
python scripts/run_unit_tests.py
npm.cmd --prefix frontend run build
npm.cmd --prefix frontend run lint
npm.cmd --prefix frontend test
```

Backend tests mock external providers by default. The two historical live RSS/gTTS checks require `RUN_LIVE_PROVIDER_TESTS=1`. Browser tests mock news and episode responses and verify Chrome playback using a fixture; they do not establish live multilingual quality.

## Structure and retirement

`backend/app/core` holds configuration/runtime/readiness; `schemas` holds API types; `services` holds news, NLP, dialogue and transitional audio. `frontend/src` keeps the existing form, news and player components. `scripts` contains manually invoked benchmarks. `data` and `.venv-tts` are ignored.

Retired Streamlit/account/admin/Supabase files are preserved in a timestamped local `data/retired-phase1-*.zip` before removal. Remote Supabase resources and data are untouched. Windows voices and gTTS remain until Phase 5 acceptance. No commits or deployment are performed automatically.
