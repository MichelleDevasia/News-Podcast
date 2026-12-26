# React and pipeline parity report

## Audit findings and fixes

| Area | Finding | Result |
| --- | --- | --- |
| Entry point | Valid /api/news calls already used compat.fetch_for_ui and run_pipeline. The route docstring incorrectly described an old RSS fallback. | The route now describes and uses only the unified pipeline. Empty/failing calls return explicit 404/503 responses with safe pipeline metadata. |
| Legacy providers | The shared pipeline can invoke newsdata/gnews only when their legacy enable flags are explicitly enabled. This behavior also applies to CLI. | Preserved shared CLI behavior. Any contributing legacy provider is named in pipeline_meta.warnings and the status line, with a free-tier delay notice. There is no UI-only legacy fallback. |
| Cache | Discovery has a 900-second TTL and enrichment an 1800-second TTL. Request-keyed entries expire and discovery dates are revalidated. There is no route-level reuse of an old result after a failed new request. | Cache policy and cached provider states are exposed. Expired entries are not reused as fallback. React clears prior results/metadata and retains cancellation/version guards. |
| Region | UI and TypeScript request omitted region_keywords although the backend supported it. | Added one existing-class text input. Commas split into trimmed entries. Blank means country-wide. Limits are eight entries and 100 characters per entry. |
| Category | UI supported multiple categories; CLI exposed one. Alias normalization differed. A category list without a matching primary category could make a provider use the wrong native genre. | CLI gains --categories. API aliases share the pipeline normalizer, primary genre follows the first selected category, and single-category representations match. All Categories cannot be combined with specific categories. |
| Date | UI had four date windows. CLI had lookback_days but no Today control. | UI sends mapped lookback_days plus date_window. CLI gains --date-window including Today (UTC). An explicit lookback_days is preserved, and Today still applies its UTC boundary. |
| Duration | Form submission already sent minutes correctly. Initial category-navigation requests omitted target_minutes and could use API default 7 while UI held 5. | All React request entry points normalize target_minutes and date/region fields. Navigation preserves submitted story count and preferences. |
| Strictness | UI booleans were accepted but silently discarded before the pipeline. | Both strict flags reach BriefingRequest. They are explicitly true-only under repository rules. Attempts to disable strict filtering return 422. |
| Ranking | API sorted by score after diverse_selection and split main/mini arrays. | API preserves raw winner order and exposes an ordered stories list with rank and cluster ID. Compatibility arrays remain available. UI and episode payloads use stories. |
| Context | enriched_context already survived the adapter, but summaries used the representative snippet even when richer merged text existed. Episode metadata was missing from payload schemas, and contexts were capped at 20. | Summaries use merged context. Context arrays remain exact. Episode input carries identity/provider metadata and all context entries through the existing model_dump boundary. |
| Links | The pipeline already prefers direct publisher articles. | Adapter uses the same representative policy. Direct URLs, original coverage URLs, clean canonical headlines, scores, domains, providers, source names and dates are exposed without inventing a direct URL for RSS-only coverage. |
| Translation | Optional presentation translation could change canonical headlines and remove selected stories on failure. | Canonical title/original_title and count remain stable. Successful translated titles have a separate field. Failed optional translation retains original source text with translation_status=failed and warnings. English discovery no longer incurs redundant translation calls. |
| Diagnostics | Rich diagnostics included transport details; compact browser metadata was absent. Warning assignments overwrote one another. | API returns a public allowlist plus pipeline_meta. It includes no request headers, raw provider bodies or configuration secrets. Warnings accumulate. Error metadata is preserved by ApiError and displayed without stale articles. |
| Display | Single modern providers could be mislabeled Google RSS. | Cards/status show actual source and merged providers. Added one plain status line and a collapsed JSON details block. No CSS changes or layout redesign. |
| Options and transport | The actual helper is src/services/api.ts, not src/api.ts. Vite proxies /api to port 8001. CORS uses configured frontend origins. Options are derived from constants. | Defaults already agree and were verified by tests. Client origin overrides have trailing slashes removed. The nine-item editorial ribbon remains a curated subset; the form exposes all 24 backend categories. |

## Field mapping

| React / HTTP | Pipeline / CLI | Behavior |
| --- | --- | --- |
| country | country / --country | Lowercase canonical ISO code or worldwide |
| region_keywords | region_keywords / repeated --region | Empty list is country-wide |
| category and categories | category, topics() / --category or --categories | Canonical labels and supported aliases |
| query | query / --query | Empty string when absent, surrounding whitespace trimmed |
| language | language / --language | All five UI language codes pass through unchanged |
| date_window, lookback_days | today, lookback_days / --date-window, --lookback-days | Today uses UTC, otherwise selected day window |
| max_articles | num_stories / --num-stories | Strictly validated maximum, never filled with unrelated stories |
| target_minutes | target_minutes / --target-minutes | Selected duration, including navigation/retry requests |
| strict_country, strict_category | same fields | true-only, never silently ignored |
| auto_translate | API presentation only | Not a discovery/provider parameter; does not change selected source identity |

Defaults remain explicit product choices. UI starts at General, 7 days, 5 stories, 5 minutes. Bare HTTP defaults to General, 7 days, 20 stories, 7 minutes. CLI defaults to entertainment, 2 days, 5 stories, 7 minutes. Supply equivalent preferences for identical requests. CLI equivalence for a Texas technology form with 7 days, 5 stories and 5 minutes is:

    python scripts/test_pipeline.py --live --country US --region Texas --category technology --date-window 7d --num-stories 5 --target-minutes 5 --language en

Running with --live consumes configured free-provider quota. No live requests were made during this implementation.

Vite's default proxy targets http://127.0.0.1:8001. For a direct API-origin override, configure VITE_API_ORIGIN with an origin only (no /api suffix) and include the frontend origin in the backend FRONTEND_ORIGINS configuration. No environment values were read or displayed during the audit.

## Verification

- python scripts/run_unit_tests.py ? 154 tests run, 152 passed, 2 live-only tests skipped.
- The existing 528-case country/category/optional-region matrix and 96 native-language/category combinations passed.
- Ten new backend parity test methods cover real HTTP-mocked discovery/enrichment, exact ranked headlines/direct URLs/provider unions/context arrays/context lengths/scores for IN/Kerala/entertainment, US/Texas/technology and JP/country-wide/politics, mixed main/mini ordering, empty/failure responses, all-country/category request conversion, all five language codes, CORS/options, CLI Today/multiple categories, strict flags and explicit cache/legacy warnings.
- Existing /api/episode input was inspected with create_script mocked to stop before model/audio execution. Exact source order, context arrays and provider metadata were retained. Ollama, TTS and audio service implementations were not modified.
- npx tsc -b --noEmit ? passed.
- npm run build ? passed.
- npm run lint ? passed.
- npm test ? 9 Chrome tests passed with mocked API responses, including all five language inputs, region/date/duration payloads, metadata display, pipeline order/context transfer, initial category-navigation duration, and existing MP3 decoding/playback/seek/speed/volume/download behavior using the local fixture.
- Remaining pre-existing warnings are the 536 KB Three.js chunk and THREE.Clock deprecation. Neither blocks the build or tests.
- Tests verify plumbing and controlled responses. They do not verify live news availability or model/TTS quality in five languages.

## Exact files changed in this wiring pass

    backend/app/main.py
    backend/app/schemas/news.py
    backend/app/news_pipeline/models.py
    backend/app/news_pipeline/orchestrator.py
    backend/app/news_pipeline/compat.py
    backend/tests/test_integrity.py
    backend/tests/test_ui_pipeline_parity.py
    scripts/test_pipeline.py
    frontend/src/App.tsx
    frontend/src/components/BriefingForm.tsx
    frontend/src/components/NewsSection.tsx
    frontend/src/components/FeaturedHero.tsx
    frontend/src/components/PipelineStatus.tsx
    frontend/src/services/api.ts
    frontend/src/services/pipeline.ts
    frontend/src/types/news.ts
    frontend/tests/reader.spec.ts
    docs/FRONTEND_PIPELINE_PARITY.md

All changes remain uncommitted. Existing unrelated work was preserved. No commit, push, reset, staging or Git-history modification commands were used in this wiring pass.

Restart an existing backend process if it does not reload source changes, then reload the Vite page before manual Chrome review.
