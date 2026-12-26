# Local two-host podcast implementation

The current conversation path uses the exact ordered stories and merged enriched_context submitted by React. News discovery and its India/state/category rules are unchanged. No paid API, subscription or hosted inference has been added.

## Architecture and operation

- React submits conversation requests to POST /api/episode/jobs, then polls GET /api/episode/jobs/{opaque_id} and retrieves GET /api/episode/jobs/{opaque_id}/result only after completion. POST /api/episode/jobs/{opaque_id}/retry resumes a failed/interrupted immutable request. Keep job IDs private: they are temporary bearer capabilities, not public sharing links.
- The existing POST /api/episode remains compatible for synchronous callers and explicit legacy article narration. Synchronous temporary calls do not provide resumable job storage; the React conversation path uses background jobs. Legacy gTTS narration is not represented as two distinct local AI voices.
- GET /api/episode/capabilities reports actual installed language/accent execution availability, candidate voices and unverified quality. GET /api/readiness distinguishes the installed dialogue model and speech engines.
- Valid durations are exactly 5, 10, 15, 20 and 30 minutes. Target_minutes and minutes must agree. Languages are en, ml, ta, hi and kn.
- An evidence packet preserves report order, IDs, source URLs, publishers, publication dates and scope labels. The internal model context is bounded; source text sent to the API remains intact. Richer reports receive larger editorial budgets.
- Gemma writes a two-host introduction/highlights, main discussions, other updates and closing. Host A anchors; Host B probes and explains. All requests use a brief introduction, one source-constrained discussion per selected story and a closing; each section is generated and checkpointed separately. Scripts are not editable in the UI.
- Structured output requires source IDs. Validation checks coverage, source ranges, alternating hosts, repeated turns, language/script, host word balance, upper word budget and unsupported numeric figures. Citation markers are converted to supplied publisher names instead of spoken indices. A bounded local-model repair can remove unsupported figures without discarding valid turns.
- These checks do NOT independently verify every factual claim, quotation, inference or translation. A small local model can still make mistakes. Human review remains necessary, particularly for native-language fidelity and pronunciation.
- Validated sections and source-fingerprinted drafts are checkpointed. Speech follows script completion and attempts to unload Gemma before a neural TTS model is loaded.
- Speech text is split without losing words. The transcript uses the exact synthesis text. WAV chunks are ordered, decoded/validated, normalized to mono PCM, given small pauses, concatenated and encoded as one MP3. FFprobe duration and full FFmpeg decoding must pass. Approximate chunk/turn timing highlights transcript sections; word-level alignment is not claimed.
- If speech fails, completed chunks remain for a retry. Failed regeneration preserves the previous successful browser episode. New generation creates a new script/job; retry resumes the same job.
- Measured duration and an explicit shorter/longer warning are returned. No looping, invented filler, truncation or speed manipulation is used to claim the requested duration. Per-language word rates are initial estimates, not verified duration guarantees.

## Voices and present limitations

English has two installed Windows en-US voices on this computer: Microsoft David Desktop and Microsoft Zira Desktop. The system explicitly identifies this engine as windows_desktop. It is not neural speech. Select English and United States (English) for this path.

The optional neural adapter is ai4bharat/indic-parler-tts, invoked through the isolated Python environment. Candidate pairs are English Thoma/Mary; Malayalam Anjali/Harish; Tamil Kavitha/Jaya; Hindi Rohit/Divya; Kannada Suresh/Anu. Candidate availability is not quality certification. Tamil's second voice particularly needs review.

The actual preflight returned blocked_model_access. Neural weights/dependencies are not currently ready for application execution. Malayalam, Tamil, Hindi and Kannada correctly report HTTP 503 instead of silently returning English or a speed-shifted single voice.

The five existing English accent choices remain. Windows desktop speech enables US English only. The neural adapter initially enables Indian English only; other requested accents are explicitly rejected until properly verified. For non-English speech, English accents are not applied.

Official model information and access conditions: https://huggingface.co/ai4bharat/indic-parler-tts

## Neural setup (no paid inference)

1. Personally review and accept the model download-access conditions on Hugging Face. This acceptance cannot be performed by the application.
2. Configure HF_TOKEN privately for the benchmark terminal; never paste it into chat or a frontend variable. Do not print its value.
3. Use Python 3.10/3.11 and the isolated .venv-tts environment. Install backend/requirements-tts.txt there if needed, following the existing README instructions.
4. Run .\.venv-tts\Scripts\python.exe scripts/benchmark_tts.py --check, then --run when access and dependencies pass. The benchmark downloads local assets and records their revision/path. Application speech workers run offline and do not download models automatically.
5. Listen to both voices in all five languages with fluent speakers. Record human_review as described in README, then run sustained benchmarks. Check memory, speed, omissions, repeated words, proper names, figures and accents.
6. Refresh the application to reload capability information. Unsupported configurations fail explicitly.

## Jobs, reliability and local retention

Only one conversation is admitted at a time, shared with the synchronous endpoint. HTTP 429 is a concurrency safeguard, not a daily quota. Provider/model failures are reported through job status, never as successful incomplete MP3s. Worker execution and model calls have bounded timeouts and retries.

Temporary requests, drafts, source context, transcripts, WAVs and MP3s live below data/episode-jobs with opaque IDs. ARTIFACT_RETENTION_HOURS defaults to 24. Startup, request-time and periodic cleanup remove expired inactive jobs. After a server restart a running snapshot is reported interrupted and can resume from validated files. This is local temporary storage, not an account library or durable deployment service.

Keep the backend bound to 127.0.0.1 for this desktop workflow. There is no account authorization in this project. Do not expose job IDs or treat the local job API as a hardened public deployment. Multi-process generation/locks and remote durable job infrastructure are not implemented.

## Verification commands

```powershell
python scripts/run_unit_tests.py
cd frontend
npx tsc --noEmit -p tsconfig.app.json
npm run build
npm run lint
npm test
```

To test actual model/speech using a saved POST /api/news response:

```powershell
python scripts/check_episode.py --news-json data/podcast-live-news.json --language en --minutes 5 --accent com --output data/episode-smoke/english-5 --live
```

Use a separate output directory for each source/language/duration test. The script records measured results and fails honestly when prerequisites or validation fail. --script-only tests dialogue without claiming speech support. It never fetches news or prints API keys.

## Changed files for this podcast implementation

- AGENTS.md; README.md; docs/TWO_HOST_PODCAST.md
- backend/app/main.py; backend/app/core/runtime.py; backend/app/core/readiness.py
- backend/app/services/speech_config.py (new); conversation.py (new); episode_audio.py (new); episode_jobs.py (new); speech_segments.ps1 (new); episode_service.py
- scripts/local_tts_worker.py (new); scripts/check_episode.py (new)
- backend/tests/test_episode.py; backend/tests/test_podcast_workflow.py (new); backend/tests/test_news_pipeline.py
- frontend/src/App.tsx; frontend/src/services/api.ts; frontend/src/types/news.ts; frontend/src/components/PodcastPlayer.tsx; frontend/tests/reader.spec.ts

News provider adapters, credentials, CSS, accounts, databases and deployment were not changed. No Git commands were run.

## Verification record (2026-12-26)

- Offline backend suite passes with outbound HTTP blocked; the latest exact count is recorded in the task report. All India news regressions remain included.
- Frontend TypeScript, production build and lint passed. Twelve Chrome regressions passed, including existing player controls, immutable story handoff, generation progress, failed-regeneration preservation and transcript timing.
- Actual local speech: David/Zira generated ordered playable WAV/MP3 audio. A real five-story Gemma conversation, with a real model correction for a flagged claim and source spot-check, produced a 335.05-second (5:35) English MP3 at the desktop voices' normal rate. The sample is 689 words/21 chunks, within the application's explicit +/-15% duration range for a five-minute request. This is approximate duration, not exactly five minutes.
- The recovered draft's final synthesis/validation took 18.78 seconds. This is NOT the entire model generation time: earlier model generations took several minutes, failed coverage/figure checks, and one structured repair hit Ollama's token-repeat limit. The implementation was corrected; no failed/incomplete audio was published as successful.
- A source spot-check caught a non-numerical inference that the numeric guard could not establish. A successfully generated source-only model response replaced it before the final sample was published. This demonstrates why automated numeric/source-ID checks are not a complete fact checker or a human quality approval.
- Script generation now requires source fields, constrains valid IDs, uses source-only regeneration of invalid numerical turns, smaller context budgets, private draft checkpoints and engine-aware rate estimates. Exact runtime and output quality still depend on local memory and the model.
- The computer had approximately 0.8 GB free physical RAM during part of testing; Ollama reported CPU execution. Long-generation speed is not guaranteed.
- Actual readiness checks for Malayalam/Tamil/Hindi/Kannada return blocked rather than English audio. Full native-language script+neural-speech workflows and 10/15/20/30-minute real episodes have NOT been verified. Mocked request/section tests do not establish that support.
- The existing large Three.js chunk warning remains. No unrelated visual redesign or provider migration was made.

Local artifacts (ignored, not source files): data/episode-smoke/english-5/episode.mp3, transcript.json, timeline.json and report.json; data/voice-smoke/language-readiness.json; the neural preflight under data/tts-benchmark. These are developer smoke artifacts, separate from the automatically expired application job directory.


The completed real English artifact also passed a Chrome transport-mocked playback check: five cards, 11 transcript turns, measured duration 335.046 seconds, seek to 100 seconds, speed 1.25, volume 0.4 and byte-identical 5,361,837-byte MP3 download, with zero page errors. News/model transport was mocked only for loading this already generated real artifact; this check does not claim a fresh model invocation through the browser.

The offline suite currently contains 194 tests (192 passed, two historical live-only checks skipped). The full 12-test Chrome regression suite, TypeScript, production build and lint passed. The latest script partitioning was additionally checked by targeted backend tests and the full offline suite; real generation can still fail the model/grounding checks and must be reported as failed rather than replaced by templates.


### Final source-constrained recovery run

The final seven-section path completed with all five source IDs covered by the dialogue and a real MP3 measured at 337.37 seconds (5:37), within the stated +/-15% five-minute tolerance. It uses the two normal-rate Windows US-English voices. Earlier validated discussions and audio were reused after failures; the final resume took 31.98 seconds and is NOT a cold-start total-generation benchmark. The original section-generation run and later validation/recovery are separate local reports. The latest successful sample is data/episode-smoke/english-5-sections-bounded/episode.mp3 with transcript.txt, transcript.json and timeline.json.

Actual model tests exposed and fixed optional/inline source references, mistaken quotation punctuation, spelled-out source count mismatches, repeat-prone repair schemas, incomplete JSON budgets, non-introductory repaired openings and overly strict minor-story allocations. The model can still fail, and failed jobs remain explicitly failed with checkpoints for retry. Manual listening and full factual review remain pending. No blanket claim of complete five-language or thirty-minute support is made.


Final checkpoint verification: all seven sections completed, both hosts reference each of the five selected stories, and the latest MP3 contains 24 turns with 26 timed chunks. After the introduction recovery and final validation, measured duration is 337.37 seconds (5:37); 654 words. The last resume/reassembly took 31.98 seconds using earlier checkpoints, not a full cold generation. All 194 offline tests passed except the two intentionally skipped historical live checks (192 passed, 2 skipped). No user application jobs were active during the final local backend restart.


### Worker-status correction

The reported interrupted attempt was created after the backend process started; no actual server restart was recorded during that attempt. The old code incorrectly inferred a restart from absence in an in-memory active set. Its terminal failure reason was not retained, so the original exception cannot be established retrospectively.

Polling and terminal-state publication now share a lock. In-memory snapshots retain true errors even if a progress-file write fails; unique atomic temporary files retry transient Windows sharing violations, and a separate terminal-state record survives a locked progress file. Worker ownership is recorded internally and removed from public responses. A stopped worker is never presented as proof of a server restart.

Five-second heartbeats and elapsed/step timers distinguish a live slow model from a stopped worker. Each local-model request is capped at 180 seconds (or the smaller configured timeout); a timed-out request returns an explicit resumable failure and is not automatically repeated. This is a per-call bound, not a promise that an entire episode finishes in three minutes.

Verification: 201 backend tests, 199 passed and two historical live checks skipped; 12 Chrome regressions passed; TypeScript, build and lint passed. Offline tests now use an isolated job directory, preserving real saved generations. Backend and frontend were restarted at the user's request and both returned HTTP 200. Saved requests and checkpoints were retained.
