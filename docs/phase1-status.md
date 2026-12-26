# Phase 1 checkpoint

## Implemented

- Removed account, authentication, profile, admin and Supabase application code and frontend dependency.
- Retired duplicate Streamlit app/root dependency manifest and Supabase migrations/operator script. Existing contents were archived locally under ignored `data/retired-phase1-*.zip`; no remote database changes.
- Preserved the React/FastAPI guest news-to-episode workflow, player and transcript.
- Added validated root configuration, explicit NewsData opt-in, backend-only credentials and configurable Ollama endpoint/model/timeout. Removed unused llama.cpp integration.
- Retained transitional gTTS/Windows speech until Phase 5 replacement acceptance. Ollama requests unload the dialogue model after generation to reduce contention with future TTS.
- Added dependency/model readiness checks, deterministic configuration/removal tests, pinned isolated speech dependencies, benchmark tooling, startup instructions and subsequent-phase API contracts.

## Speech gate: blocked, not passed

Hardware: about 16 GB RAM; Intel Arc 130T GPU. No NVIDIA CUDA device was identified. Python 3.10 and 3.14 are installed. CPU is the initial benchmark target; Python 3.10 is used in `.venv-tts`.

The public model configuration request for `ai4bharat/indic-parler-tts` returned HTTP 401 on 2026-12-24. The upstream model page requires accepting access conditions and sharing Hugging Face account information. This cannot be completed on the user's behalf without their action. No model weights or voice-quality measurements are claimed.

Next action: personally accept access at https://huggingface.co/ai4bharat/indic-parler-tts and supply `HF_TOKEN` only to the local benchmark process, then follow the README's preflight, ten-sample review and sustained test. The benchmark stores reports locally and never calls hosted inference. Keep model choice provisional until voices, memory and speed pass review; no paid fallback.

The cleanup/configuration milestone is independent of this gate. Phase 2 news work can proceed, but multilingual speech feasibility remains unaccepted until the access and listening checks pass.
