# Subsequent phase contracts

This is the agreed target interface, not a claim that the job system is already implemented. Phase 1 preserves `/api/news`, `/api/podcast` and `/api/episode` for current playback. Replace the two synchronous audio routes only after the new workflow passes acceptance.

## News selection (Phase 2)

Extend `POST /api/news` with `location: {country, state?, city_or_region?}` while accepting the current `country` field during migration. Keep `categories` as an array, plus keywords/query, language, publication window and article limit. Return a snapshot ID and stable article/source IDs alongside existing results and provider diagnostics. Preserve source URLs, publication times and location evidence. Explicitly report insufficient or uncertain results.

## Episodes (Phases 4–6)

- `POST /api/episodes`: `{snapshot_id, article_ids, language, minutes}`. Minutes is one of 5, 10, 15, 20, 30. Return HTTP 202 with job ID; 409 if the single worker is busy. Backend-held article snapshots are authoritative.
- `GET /api/episodes/{id}`: status (`queued`, `running`, `completed`, `failed`, `cancelled`), stage, actionable error code/message and, on success, requested/actual seconds plus audio/transcript URLs. Stages are collecting, preparing, scripting, synthesizing, assembling, validating. Do not invent completion percentages.
- `DELETE /api/episodes/{id}`: cancel between bounded work units, or delete completed artifacts.
- `GET /api/episodes/{id}/audio`: complete MP3 with seeking/range support.
- `GET /api/episodes/{id}/transcript`: JSON turns with host, exact spoken text, source IDs and start/end seconds. Add a text-download representation.

Turn timing describes final encoded audio, including any tempo adjustment. A successful episode must meet ±30 seconds, preserve all selected-story coverage and pass decode validation. Insufficient evidence produces a recoverable result asking for an explicit shorter duration or broader search. Never manufacture content or silently change preferences.

Store local job metadata/artifacts for 24 hours, with explicit deletion. Mark interrupted jobs failed after restart; preserve completed artifacts until expiry. No user identity, database or remote storage is required. Readiness is separate from process health.
