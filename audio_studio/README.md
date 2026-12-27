# Audio Studio - standalone Dispatch conversation pipeline

Saved news JSON -> evidence-backed fact brief -> hosted free LLM Q&A -> two Edge voices -> ordered PCM WAV -> local FFmpeg mastering. CPU-only. No local LLM, GPU framework, news retrieval, database server or paid API is used. Python 3.11+; tested on Windows/Python 3.14.

The CLI/library remains standalone. React conversation mode now connects through the separate `/api/audio-studio/` job adapter; legacy narration and news collection retain their original routes. No collector/search behavior was changed. A live LLM/TTS quality review remains necessary before publishing; passing mocks is not a naturalness or factual-fidelity certificate. Free remote services have no uptime guarantee. Edge service licensing is not established for commercial publishing.

## Setup in PowerShell

Run from the repository root (the path may contain spaces):

```powershell
Set-Location 'C:\Users\Miche\OneDrive\Desktop\CU5\news pr'
python -m venv audio_studio/.venv
& '.\audio_studio\.venv\Scripts\python.exe' -m pip install -r audio_studio/requirements.txt
winget install Gyan.FFmpeg
# Reopen PowerShell after FFmpeg installation, then verify:
ffmpeg -version
```

FFmpeg is already installed on the inspected laptop. Only edge-tts and its small networking dependencies are installed in the isolated environment. No model weights are downloaded. Use the virtual environment's Python explicitly; activation is optional.

The program **never reads `.env` files**. `.env.example` lists optional environment variable names only. Existing keys in the root app's `.env` are deliberately not imported. Enter keys privately into the current process environment, without literal secrets in shell history:

```powershell
$secureKey = Read-Host 'Groq API key' -AsSecureString
$keyPointer = [Runtime.InteropServices.Marshal]::SecureStringToBSTR($secureKey)
try { $env:GROQ_API_KEY = [Runtime.InteropServices.Marshal]::PtrToStringBSTR($keyPointer) }
finally { [Runtime.InteropServices.Marshal]::ZeroFreeBSTR($keyPointer) }
Remove-Variable secureKey, keyPointer
```

Create a no-card FREE account at https://console.groq.com and an API key there. Optional fallback accounts: Cloudflare Workers **Free** with Workers AI Read/Edit token and account ID; OpenRouter free key, no top-up, free models only. Set their variables using the same private-input method. Do not enable billing or add a card. Account quotas and region/access requirements can change; if signup demands payment, skip that provider. Never paste credentials into a story file or issue report.

## Commands

### Estimate only - zero HTTP, zero TTS, zero quota

```powershell
& '.\audio_studio\.venv\Scripts\python.exe' -m audio_studio.build_episode --input-dir audio_studio/stories --limit 1 --estimate-only
# --dry-run is an alias. Run either module or python audio_studio/build_episode.py.
```

### One-story live Athimanoharam re-test, bypassing caches

```powershell
& '.\audio_studio\.venv\Scripts\python.exe' -m audio_studio.build_episode --from-api-json audio_studio/stories/story1.json --provider-order groq,cloudflare,openrouter --no-cache --seed 42 --out 'audio_studio/out/athimanoharam-retest'
# Inspect/review scripts without speech:
& '.\audio_studio\.venv\Scripts\python.exe' -m audio_studio.script_gen --from-api-json audio_studio/stories/story1.json --no-cache --seed 42 --out 'audio_studio/out/script-review'
```

### Verify en-IN voices, audition, then render a reviewed script without more LLM calls

```powershell
& '.\audio_studio\.venv\Scripts\python.exe' -m audio_studio.tts_mix --list-voices
& '.\audio_studio\.venv\Scripts\python.exe' -m audio_studio.tts_mix --audition --out 'audio_studio/out/audition/voices.m4a'
& '.\audio_studio\.venv\Scripts\python.exe' -m audio_studio.tts_mix --script 'audio_studio/out/script-review/episode_script.json' --out 'audio_studio/out/clean/episode.mp3' --voice-a en-IN-NeerjaNeural --voice-b en-IN-PrabhatNeural --rate-a=+0% --rate-b=+0% --pitch-a=+0Hz --pitch-b=+0Hz
```

The complete spoken transcript is already normalized ASCII English. The standalone engine currently supports **English with two verified en-IN voices**; it does not silently substitute language/accent. It does not claim the parent project's other four languages are implemented here. Runtime voice-list verification is mandatory; service changes/network errors fail clearly.

### Prepare your Bengaluru ambience recording and mix it locally

Record 3-5 minutes of a quiet balcony/side street on your phone. Prefer distant traffic, stable recording level, little wind and no close horns. Avoid identifiable conversations and music; own the recording and obtain permissions where needed. Merely recording something yourself does not establish rights to third-party music/conversations within it.

```powershell
& '.\audio_studio\.venv\Scripts\python.exe' -m audio_studio.prepare_ambience --input 'C:\Recordings\Bengaluru balcony.m4a' --crossfade 4.5 --out 'audio_studio/ambience/bengaluru_loop.wav'
& '.\audio_studio\.venv\Scripts\python.exe' -m audio_studio.tts_mix --script 'audio_studio/out/script-review/episode_script.json' --out 'audio_studio/out/mixed/episode.m4a' --ambience 'audio_studio/ambience/bengaluru_loop.wav' --amb-volume 0.045
```

Preparation crossfades the final 4.5 seconds into the opening 4.5 seconds and reorders the middle so the final boundary is continuous. Original recording is preserved. Listen across the seam. No recording is bundled and no fake horns are synthesized. A missing optional recording produces clean voice-only audio with a warning. The builder auto-uses `ambience/bengaluru_loop.wav` if it exists; the direct mixer with no `--ambience` stays voice-only.

Mixing uses 48 kHz stereo, highpass 100 Hz, -3 dB EQ at 2.2 kHz, volume 0.025-0.06 (default .045), gentle speech-driven ducking and two-pass -16 LUFS / LRA 11 / -1.5 dBTP loudnorm. `.045` is about -27 dB relative to the recording's original amplitude, **not a guarantee of a particular speech/background loudness difference**. Listen and adjust the recording/volume. Non-finite or unparseable measurement falls back to one-pass with an explicit warning. M4A=AAC 192 kbps; MP3=LAME 192 kbps; final sample rate 48 kHz. Entire output is decoded and checked before publication.

### Five-story batch from an exported /api/news response

Save the existing POST response as a UTF-8 JSON file; no collector code change or API call by this tool is needed.

```powershell
& '.\audio_studio\.venv\Scripts\python.exe' -m audio_studio.build_episode --from-api-json 'audio_studio/stories/saved-news-response.json' --limit 5 --estimate-only
& '.\audio_studio\.venv\Scripts\python.exe' -m audio_studio.build_episode --from-api-json 'audio_studio/stories/saved-news-response.json' --limit 5 --dedupe-input --provider-order groq,cloudflare,openrouter --seed 42 --ambience 'audio_studio/ambience/bengaluru_loop.wav' --out 'audio_studio/out/five-story'
```

The file must actually contain five distinct usable stories. Dedupe may reduce the count; the tool never invents replacements or calls the collector. Without `--dedupe-input`, similar events cause warnings and are preserved. Duplicate matching is a conservative title-token/canonical-URL heuristic, not semantic event detection. Limit is applied after optional deduplication. All source files remain unchanged.

## Inputs and options

Accepts one story object, a JSON array, a folder of individual story JSONs, or arrays under `stories`, `clusters`, `articles`, `main_articles` (first available key; aliases are never combined). Supports `headline/title`, `body_text/enriched_context/full_text/context/content/summary/snippet`, `source_name/source_id/domains`, `url/link/original_url`, `published_at/pub_date/date`, and `story_id/cluster_id/id`. Lists of context strings and text/content evidence objects are joined. Source URLs and additional report attributions are retained. Source text is capped at 6,000 characters on a word boundary. BOM is tolerated on input; outputs are UTF-8 without BOM. Nonempty headline/body are required; invalid supplied URLs are rejected. Missing publication dates are retained as unknown rather than invented.

Public function:

```python
from audio_studio.build_episode import EpisodeOptions, generate_episode_from_stories
result = generate_episode_from_stories(raw_story_dicts, EpisodeOptions(out=output_path))
# result['status'] is complete only after all audio validates; script_only with --skip-tts.
```

`--input-dir`, `--from-api-json`, `--limit`, `--dedupe-input`, `--provider-order`, `--enable-grounding`, `--memory-db [PATH]`, `--skip-tts`, `--tts-engine edge|kokoro|piper`, `--voice-a/b`, `--rate-a/b`, `--pitch-a/b`, `--ambience`, `--amb-volume`, `--out`, `--format m4a|mp3`, `--no-cache`, `--seed`, `--estimate-only/--dry-run`, `--target-story-seconds` and `--model` are available. There is no total-minute selector. `--out` names an output directory in the builder, and an audio filename in the mixer. Use `--rate-a=-5%` for negative argparse values. Shorter target-story-seconds can reduce budgets; larger values never force source padding. All inputs remain English in this standalone release.

## Facts, dialogue and honest duration

Stage 1 extracts facts with verbatim evidence, named attributions and optional compatible-metric arithmetic. Python computes arithmetic using Decimal; no evaluation of generated code. For the actual 124-word fixture, source facts include Mohanlal, director Tharun Moorthy, tracker Sacnilk, worldwide gross 41.90 crore and opening day 20.85 crore, enabling the **21.05 crore** difference. Currency/metric/period interpretation still needs editorial review; arithmetic validity alone cannot prove an appropriate comparison.

Stage 2 uses Ananya's facts and Karthik's responsive questions, not an alternating narration template. First turn combines the Python handoff/source credit with the lead facts. Consecutive same-speaker draft turns merge; invalid speakers, missing evidence references, omitted attributions, unsupported digits, repeated sentences and banned phrasing trigger at most **one dialogue repair**. Invalid repaired scripts fail rather than reaching TTS. These checks are not a semantic proof: spelled-out unsupported claims, subtle inaccuracies and source misinformation can escape. Human listening/editorial review is essential; a live qualitative test has not been performed in this pass.

Source >=180 words: target 180-205 spoken words, repair band 165-220. Short source: target 145-175, repair band 135-185. The draft reserves words for the handoff/source credit, so the final complete story stays inside the repair band; the final word count includes that framing. Missing details support honest questions, not fictional local crowds, sales, reviews or projections. Final framing includes a neutral daily welcome, AI disclosure at the start, exact IST date spoken by Python, and short outro. Default calibrated rate is 135 WPM; `AUDIO_CALIBRATED_WPM` can be updated from actual voice timing. Rough product estimate is **0.75 + 1.5*N minutes**: one story 2.25 minutes; five stories 8.25. Short briefs often run shorter. Audio is never truncated, stretched or padded to fake that target.

Seeded pauses use reaction 200-350 ms, handoff 250-400 ms, substantive answer 450-650 ms and story boundary 900-1,400 ms, each with +/-50 ms jitter. Actual pause frames are exact at 48 kHz. The final JSON manifest reports per-turn words, decoded segment seconds, inserted pause seconds and speech-segment WPM. Segment time includes any silence naturally produced by TTS; no voice-activity detector is claimed.

## Free provider policy and quota math (verified December 26-27, 2026)

| Provider | Policy / local cap | Notes |
|---|---|---|
| Groq | 10 RPM, 100 RPD, 8,000 TPM, 200,000 TPD per model | gpt-oss-120b default; reviewed 20b and qwen/qwen3.8-27b options. Low reasoning, 3,500 completion-token cap, custom UA/Accept. |
| Cloudflare Workers AI | 10,000 neurons/day on Workers Free | Only reviewed `source=hosted`, free-tier allowlist entries. Default llama-3.3-70b-instruct-fp8-fast. No proxy/Gateway/paid-only model. |
| OpenRouter | 20 RPM, 50 RPD without top-up | Only :free or openrouter/free; fallback models array, zero-price provider constraint, key pre-check once/batch. |
| Gemini grounding | OFF; daily cap 0 | No active free-grounding model is assumed. See gating below. |

Sources: [Groq limits](https://console.groq.com/docs/rate-limits), [Cloudflare free/pricing](https://developers.cloudflare.com/workers-ai/platform/pricing/), [reviewed hosted model](https://developers.cloudflare.com/workers-ai/models/llama-3.3-70b-instruct-fp8-fast/), [OpenRouter limits](https://openrouter.ai/docs/api_reference/limits), [OpenRouter free router](https://openrouter.ai/collections/free-models), [Gemini pricing](https://ai.google.dev/gemini-api/docs/pricing). Account-specific limits prevail. Recheck before changing model policy. The suggested Cloudflare 8B fp8-fast URL reported unavailable during inspection, so it is not enabled merely because a name was suggested. Free allocation does not make every hosted model free-access; unknown and paid-only models are blocked.

There are **2*N baseline LLM calls**, because framing is Python, not another LLM call. Five stories normally use 10 calls (10% of 100 RPD), or 11 with one repair (11%). A worst-case repair per story means 15 calls; HTTP/model retries and grounding add more. Thus the request-only primary-model maximum is 10 five-story episodes/day without retries or 9 at 11 calls each, NOT a guaranteed allowance. Estimated tokens vary with input, evidence and output; the estimator prints the current batch math instead of claiming a fixed 6.5%. Other apps sharing a key consume quota too. Free fallback models have independent availability and are not used to circumvent provider policies.

Groq has >=11.5s start spacing; OpenRouter >=3.5s. **Spacing alone does not guarantee 8K TPM**. A persistent SQLite rolling-minute token reservation includes estimated input plus full completion allowance, reconciled to returned usage. This can impose longer waits. Attempts count against daily safety budgets, including failures; Cloudflare neuron estimates include a 15% margin and are not refunded. SQLite transactions coordinate local processes. Retry-After/reset/remaining headers are honored with bounded waits; daily caps or long cooldowns fail over, never upgrade. The local ledger does not see calls made by other apps or other computers. Never delete it to bypass a limit. No API error bodies/headers/keys are printed.

Optional Groq variables: `GROQ_MODEL`, `GROQ_FALLBACK_MODELS` (comma-separated; empty disables model fallback), `GROQ_MIN_INTERVAL` (cannot reduce below 11.5). Cloudflare: `CF_ACCOUNT_ID`, `CF_API_TOKEN`, `CF_MODEL` (reviewed allowlist only). OpenRouter: `OPENROUTER_API_KEY`, `OPENROUTER_FREE_MODELS` (comma-separated; default openrouter/free). No paid ID is accepted. Set optional voice variables `AUDIO_VOICE_A/B`. Provider account privacy/retention terms apply to submitted news text.

### Optional grounding and memory limitations

`--enable-grounding` requests one micro-lookup only when Stage 1 says needs_context. It remains **skipped** unless GEMINI_API_KEY, GEMINI_MODEL, GEMINI_DAILY_CAP>0 and GEMINI_FREE_GROUNDING_CONFIRMED=1 are explicitly supplied. That flag is an operator attestation, not proof of account pricing. Do not enable it unless the exact active model **and Google Search grounding** are confirmed free in a no-card account; some models' free text tier does not include grounding. No deprecated Flash model is hardcoded. The code never enables billing or buys credits.

Search sources/research are saved with citations for **human review**. They are deliberately not automatically promoted into the spoken facts; source-only dialogue remains the safe default. Automatic background fact acceptance is incomplete. Grounding has a persistent local daily cap; failed/rejected requests still count. `--memory-db` is optional lightweight SQLite keyword history, retrieving at most two genuinely overlapping recent remembered stories. It may support a continuity question, never a fabricated historical claim. Remembered-at time is not proof of publication time. No vector models, GPU or compulsory database is involved.

## Audio, caching, recovery and files

`edge-tts` is an [unofficial online wrapper](https://github.com/rany2/edge-tts), requiring internet but no API key. Its code license is not a license to Microsoft's hosted voice service or commercial publication. It has no production SLA, and may change/block access. Treat it as a personal prototype; before commercial publishing implement TTSEngine for a license-verified Piper voice or Kokoro-82M ONNX. Their hooks deliberately fail with an honest setup message; no models/runtimes are installed and those engines are not claimed implemented.

- `.cache/`: per-story prompt/model/content hashes, independently saved fact briefs, validated dialogue and persistent quota ledger. Model/order, budget, memory and grounding policy affect cache identity. No credentials stored.
- `.cache_audio/`: per-turn engine-version/voice/rate/pitch/normalized-text hash, atomic MP3 cache. Empty/corrupt synthesis retries up to three times; good turns survive reruns. Changing a voice/text only invalidates affected turns.
- `out/.runs/<id>/`: resumable script, progress and complete work products. PCM intermediates use temporary directories and are cleaned. Original stories/ambience are preserved.
- `out/episode_script.json` and `.txt`: exact normalized speech, both speaker names, provenance, sources, brief/comparisons, providers, word counts and AI flags.
- `out/episode.m4a` (or MP3) and `episode_manifest.json`: all validated turns in order, source links, timeline/WPM, mastering warnings and encoded metadata. Manifest is published last; publication failures attempt rollback of previous files. Inspect manifest after any filesystem failure.
- `out/generation_progress.json`: exact failed story/stage or completed status. `audio_failure.json` in the working directory identifies the failed turn and preserves cache.

Prior successful published bundles are not replaced until all required speech segments and final audio decode successfully. A script-only run explicitly publishes status script_only/audio_available=false; any older audio file is not part of that new run. SQLite output locks release automatically on process exit/crash. Use separate --out directories for concurrent episodes. CLI output publication is not a substitute for transactional object storage if you later expose it as a multi-user service. Working versions/caches are intentionally retained; remove them only after preserving needed outputs. No automatic quota-reset deletion.

## AI disclosure and publishing checklist

Reference: [MeitY notified G.S.R. 120(E), February 10, 2026](https://www.meity.gov.in/static/uploads/2026/02/f55fe52418b03f58b0669f6a8bc03b6d.pdf), effective February 20, 2026, and [official practical FAQ, especially audio SGI example](https://www.meity.gov.in/static/uploads/2026/02/49d4c4b42fc2d3dce00e0fdcf7ed1389.pdf). Applicability depends on role/platform/content; the program does not certify complete legal compliance.

- [x] Prefix the audio with an explicit synthetic-generation disclosure, followed by the AI/news-source explanation.
- [x] Include ai_voiced/disclosure flags, source list, episode ID and generator information in JSON sidecars; embed AI notice and episode ID in audio container comment metadata.
- [ ] Preserve the manifest/transcript and source links when distributing the audio; do not strip or misrepresent provenance.
- [ ] Select the publishing platform's AI/synthetic-content declaration and visible label where offered/required.
- [ ] Listen to the entire export, verify facts/figures/names, source rights, background recording and platform policy.
- [ ] Never clone or impersonate a real person's voice. Ananya/Karthik are fictional host labels, not claims that humans spoke.
- [ ] For public/commercial deployment, review the notified rules/platform obligations and use appropriately licensed TTS. Container tags can be stripped and are **not tamper-proof/permanent provenance**; the stronger provenance requirement is not fully solved here.

## Offline verification

```powershell
& '.\audio_studio\.venv\Scripts\python.exe' -m unittest discover -s audio_studio/tests -v
& '.\audio_studio\.venv\Scripts\python.exe' -m audio_studio.tests.benchmark_ffmpeg
```

Tests block outbound HTTP/socket connections and use fixture credentials only. LLM and speech providers are mocked. Real FFmpeg smoke tests use short generated diagnostic sine/silence WAVs, never downloaded audio; they skip if FFmpeg is absent. The full mocked-LLM/TTS -> real FFmpeg run verifies the script/transcript/manifest and a playable encoded file. This does **not** establish live Groq dialogue quality, live Edge voice availability/pronunciation or listener naturalness. No live request or quota was spent in this implementation pass.

Expected laptop resource use, not measured hosted-service guarantees: roughly 40-120 MB Python plus 50-250 MB FFmpeg, two FFmpeg threads, streamed PCM on disk (about 5.5 MiB/min mono). No GPU or local model RAM. Network/pacing dominate: allow roughly 1-4 minutes for a cold one-story episode and 4-10 minutes for five stories under healthy services, potentially longer on token waits/retries/failover. Actual spoken runtimes can differ from the automatic product estimate. The local mastering-only benchmark prints measured time for 135-second/495-second diagnostic inputs; it is not a live TTS benchmark.

## Existing-app integration: separate audio-only boundary

The website's AI conversation button now sends an immutable deep copy of `orderedStories(newsData)` to `POST /api/audio-studio/jobs`. Every displayed story and merged context/coverage/source link is preserved. It does not re-run /api/news, call run_pipeline, sort/filter or deduplicate the snapshot. Existing collector minutes/accent controls and their requests remain unchanged. The audio panel independently shows `0.75 + 1.5*N` minutes and explicitly uses Indian-English voices. English news can generate a conversation; other-language news remains readable and its Audio Studio button is disabled rather than silently speaking English. Existing article-narration mode retains the legacy route.

Endpoints: GET `/api/audio-studio/capabilities`; POST `/api/audio-studio/jobs`; GET `/api/audio-studio/jobs/{id}`; POST `/api/audio-studio/jobs/{id}/retry`; GET `/api/audio-studio/jobs/{id}/result`. Input includes `request_id` (opaque random 32-hex ID, optional for non-browser callers), `language: en`, category and the complete story array. Repeated identical IDs are idempotent; changing the payload under an existing ID is rejected. No keys, model settings or local paths are accepted from the browser. There is no public job listing or static file directory. Job IDs are bearer access tokens and redacted in access logs.

The backend adds only a router registration to main.py. The separate adapter launches `audio_studio.web_worker` with list-based subprocess arguments, using audio_studio/.venv by default (or an explicitly configured AUDIO_STUDIO_PYTHON path). Work stays in a background daemon thread; the independent worker persists five-second heartbeat/stage status and a terminal journal. It can finish after a backend restart; a stale/dead worker is labelled interrupted and can resume its validated checkpoints. Only one web Audio Studio job runs at once. A new successful generation gets a new script-cache namespace; retry keeps the same cache/snapshot. Shared provider quota state stays in the standalone ledger. Web TTS caches are separate from CLI caches and expire with the existing artifact-retention period. Snapshot/job cleanup never deletes an active worker's directory.

The worker validates exact ordered story coverage and turn/transcript correspondence, generates MP3 for the existing player, and publishes an input-hash/result-hash receipt. The result endpoint rejects incomplete, mismatched or altered results. Public data contains MP3, host-labelled turns, speech timing, sources, warnings and original/model context lengths; it contains no credentials, raw provider headers or local filesystem paths. The full source snapshot remains intact even when the model input is limited to 6,000 characters. Truncation and short source material are reported rather than hidden. Search errors and audio errors remain independent.

### Start the web backend with a private free Groq key

The worker only inherits process environment; it does not read `.env`. The current integration test environment had no configured free LLM provider, so a real generated news-conversation test was blocked. This is an honest readiness error, not a silent legacy fallback. To supply a key privately and restart the existing backend:

```powershell
& '.\audio_studio\start_web_backend.ps1'
```

Enter the key at the hidden terminal prompt, keep the backend terminal open, then open http://127.0.0.1:5173/#studio and click **Check Audio Studio** (or reload). The helper never writes the key to disk or prints it. It verifies the existing port-8001 process is a Python backend before stopping it; another application's process is left alone. An optional `-BackendPython 'path with spaces\python.exe'` selects your installed FastAPI interpreter. The frontend already uses its unchanged Vite /api proxy. No news API credentials need moving into Audio Studio.

To configure Cloudflare/OpenRouter instead, set the documented optional variables privately in the backend terminal before starting uvicorn. Do not paste keys into chat, source code or request JSON.

### Integration verification

The offline suite covers exact five-story snapshots and all metadata, zero collector/network calls, idempotent creation, single capacity, English gating, failed/restarted jobs, immutable retry, verified result receipts, expiry, and a mocked LLM/TTS worker with real FFmpeg output. Chrome covers exact payload equality for 5/10 stories, unchanged news target_minutes, automatic audio duration, no news refetch on failure, unsupported-language gating, setup failures, progress/retry, transcript timing, previous-version preservation and player seek/speed/volume/download. Naturalness and factual fidelity still require a live generated-episode listening review.

## Source files created/updated

Updated: `script_gen.py` (existing v1 -> v2). Added: `__init__.py`, `config.py`, `utils.py`, `story_loader.py`, `llm_providers.py`, `memory.py`, `tts_mix.py`, `prepare_ambience.py`, `build_episode.py`, `requirements.txt`, `.gitignore`, `.env.example`, this `README.md`, `ambience/README.md`, `tests/__init__.py`, `tests/test_pipeline.py`, `tests/benchmark_ffmpeg.py`. Existing `stories/`, generated folders and all outside collection/UI code are preserved. Isolated `.venv/` and runtime artifacts are ignored local files.

## Recorded verification results

- 80 network-blocked unit/integration tests passed, including recovery, quota boundaries, complete spoken budgets and real FFmpeg tests. The isolated environment has edge-tts 7.4.3 installed and importable; no live voice-list or synthesis call was made.
- Real FFmpeg mastering-only benchmark on the inspected approximately 15.4 GiB RAM / 14 logical processor Windows laptop: 135 seconds of diagnostic audio mastered/decoded in 19.934 seconds; 495 seconds in 69.402 seconds. Both used two-pass loudnorm and produced expected decoded durations (135.019 / 495.019 seconds). These are diagnostic-tone measurements, not live conversational audio quality tests.
- The requested real story estimate-only run completed with zero network: one story, automatic target 2.25 minutes, two baseline LLM calls, maximum three with a single dialogue repair, estimated 3,372 tokens, 2% of the conservative primary-model RPD cap.
- Protected-file SHA256 comparison: 49 collector/config/CLI/frontend source files unchanged. All authored code/docs for this task stay under audio_studio/. No Git commands were run.

## Web bridge test results (December 27, 2026)

- Full offline backend suite: 220 run, 218 passed and 2 skipped, including 19 audio-only API/worker tests and the existing news matrix/parity tests.
- Standalone Audio Studio suite: 84 passed after adding progress, metadata and job-cache tests.
- Chrome suite: 21 passed, covering exact snapshots, unchanged collection parameters, no refetch, language/setup gating, MP3 controls, history, source links, mismatched-result rejection and regeneration.
- A real Edge catalog call confirmed en-IN-NeerjaNeural (female) and en-IN-PrabhatNeural (male). A real two-voice intro audition completed and decoded as a 32.672-second MP3 at data/audio-studio-live-audition/voices.mp3. Some earlier service requests failed, so no uptime guarantee is implied. Chrome also loaded this exact MP3, advanced playback successfully and reported no page errors or news collection requests. This is an intro/voice test, not a generated news Q&A or a pronunciation/naturalness approval.
- The running backend reports no configured free LLM provider. Full live news-script generation is blocked until the private startup helper supplies an environment key. No news-provider requests or LLM quota were consumed by this integration's checks.
- Collector/config/CLI/form/API-serializer hashes and the frontend news-request/category-navigation functions remain unchanged. Only audio-specific UI logic and a separate router registration were added around them.

Additional bridge files: backend/app/services/audio_studio_jobs.py; backend/tests/test_audio_studio_bridge.py; audio_studio/events.py; audio_studio/job_protocol.py; audio_studio/web_worker.py; audio_studio/start_web_backend.ps1; frontend/src/services/audioStudio.ts; frontend/src/types/audioStudio.ts. Audio-only edits also touch App.tsx, the podcast action props in NewsSection.tsx, their browser tests, Audio Studio's progress/context helpers and documentation. There is no change to the collector or search form.


### Script failure diagnostics and HTTP 401

An interrupted episode now reports whether it failed during fact extraction, dialogue validation,
or provider access. A Groq HTTP 401 means the provider rejected the credential; changing voices,
re-fetching news or choosing another model on the same account will not fix it. Model fallback
stops for that rejected credential, while separately configured providers can still be tried.

From the repository root in PowerShell, run `& .\audio_studio\start_web_backend.ps1`
and enter a valid free-account Groq key at the hidden prompt. Paste only the key, with no quotes
or assignment text. The helper replaces only this application's backend on port 8001; keep its
terminal open. Never paste keys into chat or diagnostics. Return to the existing browser and use
**Retry Generation** to reuse the saved news snapshot and validated checkpoints.

Fact citations accept typographical differences (smart quotes, dash style and digit grouping)
while still requiring the same ordered words and numbers. Role-anchored attribution hints avoid
mistaking generic titles, publisher promotions, weekdays or place initials for mandatory people.
These checks are safeguards, not independent semantic fact verification. Invalid fact drafts and
sanitized failure codes are saved locally for diagnosis; invalid drafts are never synthesized.


### Save the Groq key once for web startup

Open `audio_studio/.env` locally and set `GROQ_API_KEY=your_key_here` (replace the placeholder).
Do not put this value in Python source, frontend variables, screenshots or chat. This local
file is covered by the repository's `.env` ignore pattern. It remains plaintext on your laptop.
Only `GROQ_API_KEY` is loaded from this audio-specific file; news credentials are unaffected.
An existing process environment value takes precedence over the file.

Start from the repository root using `& .\audio_studio\start_web_backend.ps1`.
The helper automatically loads the saved credential without prompting; a missing/blank key
falls back to a hidden prompt. Alternatively run `python -m audio_studio.start_backend` when
port 8001 is free. Restart using the helper after changing the key, then retry the saved episode.
The standalone audio CLI still uses process environment variables as documented above.


### Optional numerical comparisons

Unsupported derived calculations are omitted with a recorded `comparison_warnings` entry.
Source facts, quotations, numbers and mandatory attributions still undergo the same strict checks.
Separate investigations or populations must not be subtracted to imply a change. Rejected
comparisons are never provided to the dialogue model. Retrying an interrupted job can revalidate
its private fact draft and continue without repeating the fact-extraction API call. The raw draft
is diagnostic only; it is never spoken directly. Episode warnings report omitted calculations.


### Evidence-linked facts and summary fallback

Audio Studio assigns `S1`, `S2`, ... to exact source excerpts. The model returns paired
`facts: [{claim, source_refs}]`; Python resolves each reference and checks source numbers.
Several claims may reference the same excerpt. Older validated checkpoints remain readable.
One fact-repair call is allowed, followed by the existing bounded dialogue repair. These checks
are safeguards and do not independently establish semantic truth or pronunciation quality.

Web/CLI episode builds enable summary fallback by default. If a story's conversation fails,
Ananya and Karthik read its supplied summary; absent a summary they read the first complete
source sentences. This is announced in the spoken audio and recorded as `summary_reading` in
`generation_mode`, `story_modes`, episode warnings and the script sidecar. Mixed episodes keep
successful conversations in their original order. No failed AI draft is ever read aloud.
Summary reading can run without an AI credential, but still requires online Edge voices and
local FFmpeg. Missing voices, failed speech or corrupt/incomplete MP3 files remain errors.
Durations may be shorter; the output is never padded or cut to fit an estimate.

`EpisodeOptions(summary_fallback=False)` retains strict fail-on-script-error behavior for callers
that require conversation only. Fallback checkpoints are local to the job; retry reuses them,
while a new generation job can try conversations again. News collection is never called.


If Edge speech intermittently returns no audio or times out, saved scripts and successfully decoded
turns are retained. Online Edge retries use 15-second and 30-second recovery waits, with three
attempts maximum per turn. Retry Generation resumes at the missing turn; it does not re-fetch news
or regenerate completed scripts. A speech-service failure remains an error, even when the script
used summary fallback. No incomplete MP3 is published as complete.


### Avoid late catalog failures and mismatched audio

Both selected voices are verified before any AI script work, with bounded catalog retries.
The verified catalog is reused for the render, avoiding a second network lookup after a long
script-generation run. Actual speech and MP3 validation still run; voice discovery cannot prove
that the speech service will remain available throughout an episode.

Audio retries submit the complete current snapshot for server-side identity validation before
resuming a saved job. Conflicting snapshots get a new job rather than an old episode. Result
metadata echoes the category and ordered source titles/URLs/contexts for client checking.
Editing news filters blocks audio until Find my stories submits the updated filters. This changes
only audio eligibility and leaves collector requests, provider behavior and ranking untouched.
