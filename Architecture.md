# AI News Audio Generator — Multi-Provider Architecture & Migration Spec

## 0. Instructions for Codex (Read First)
This is an EXISTING repository that currently fetches news using NewsData.io, GNews, and Google News RSS, then generates an audio briefing.

Before editing any code:
1. Inspect the repository structure, language/framework, existing news fetchers, script-generation logic, TTS pipeline, `.env`/config handling, and frontend/API request payload.
2. Preserve the existing UI/API contract, LLM script generator, and TTS audio generation flow.
3. Do NOT delete the existing `NewsData.io` and `GNews` integrations outright. Wrap them behind the same provider interface as **optional, disabled-by-default legacy fallback adapters** (controlled via env flags), because their free tiers have delays/short truncation.
4. Keep every API key strictly in environment variables (never hardcoded or logged). Every provider adapter MUST gracefully skip itself (returning `[]` with a structured warning log) if its API key is missing, rate-limited (HTTP 429), or quota-exhausted (HTTP 402).

---

## 1. Product Goal & Input Contract
Users request a hyper-local, real-time, single-genre audio news briefing:
- `country`: ISO 3166-1 alpha-2 code (e.g., `"IN"`) + display name (`"India"`)
- `region_keywords`: Optional sub-region / niche keywords (e.g., `["Kerala"]`, or `["Kerala", "Malayalam cinema"]`)
- `category`: Genre/topic (e.g., `"entertainment"`, `"technology"`, `"sports"`)
- `language`: ISO 639-1 code (default `"en"`)
- `lookback_days`: Max age in days (typically `2` or `7`)
- `num_stories`: Exact number of top stories to cover (e.g., `5` or `10`)
- `target_minutes`: Desired audio length in minutes (e.g., `7` or `10`)

Example test case:
`India | Kerala | entertainment | en | lookback_days=2 | num_stories=5 | target_minutes=7`

Problem to solve:
1. Broad `country + category` APIs miss sub-state/hyper-local breaking news (e.g., a blockbuster film release in Kerala).
2. Free feeds do not rank which stories are the biggest breakthroughs.
3. Snippets alone are too short to script a rich 7-to-10-minute audio broadcast.

---

## 2. Environment Variables (`.env.example`)
Add these entries without breaking existing keys:
```env
# Primary 5-key free stack
NEWSCATCHER_API_KEY=
CURRENTS_API_KEY=
EXA_API_KEY=
TAVILY_API_KEY=
WORLD_NEWS_API_KEY=

# Optional provider toggles
ENABLE_NEWSCATCHER=true
ENABLE_CURRENTS=true
ENABLE_EXA=true
ENABLE_TAVILY=true
ENABLE_WORLD_NEWS=true
ENABLE_GDELT=true
ENABLE_GOOGLE_RSS=true

# Legacy providers kept as optional fallback only
NEWSDATA_API_KEY=
GNEWS_API_KEY=
ENABLE_LEGACY_NEWSDATA=false
ENABLE_LEGACY_GNEWS=false
```

---

## 3. Target Module Layout (Adapt to Existing Repo Conventions)
Organize the news ingestion layer cleanly inside the project's existing source directory:
```text
news_pipeline/
  models.py              # (or .ts) BriefingRequest, CanonicalArticle, StoryCluster, EnrichedStory
  orchestrator.py        # End-to-end 4-stage pipeline controller
  cache.py               # Lightweight TTL cache (in-memory or SQLite/JSON) keyed by request params
  quota.py               # Rate-limit spacing & quota-header tracking (e.g., X-API-Quota-Left)
  providers/
    base.py              # Shared NewsProvider / Enricher interfaces
    newscatcher.py       # Key 1: Primary volume news sweep & stories
    currents.py          # Key 2: Country/category structured feed
    exa.py               # Key 3: Semantic hyper-local discovery + page highlights/text
    world_news.py        # Key 5: Country /top-news clusters + /extract-news full text
    tavily.py            # Key 4: Fact/chunk grounding for winning N stories only
    gdelt.py             # Keyless bonus: DOC 2.0 real-time global sweep
    google_rss.py        # Keyless bonus: Upgraded existing Google News RSS adapter
    legacy_newsdata.py   # Wrapped existing NewsData.io code (fallback)
    legacy_gnews.py      # Wrapped existing GNews code (fallback)
  cluster_rank.py        # URL canonicalization, deduplication, clustering, breakthrough scoring
  script_budget.py       # Word-count budgeting from target_minutes + num_stories
```
(Translate filenames/extensions to TypeScript/JS/Go/etc. if the existing repo is not Python.)

---

## 4. Unified Data Models
All provider adapters must normalize raw responses into a single schema:

### `CanonicalArticle`
- `title: str`
- `url: str` (original publisher URL, tracking params stripped)
- `source_name: str`
- `source_domain: str`
- `published_at: datetime` (UTC, timezone-aware)
- `snippet: str | None`
- `full_text: str | None`
- `provider: str` (`"newscatcher" | "currents" | "exa" | "world_news" | "gdelt" | "google_rss" | "newsdata" | "gnews"`)
- `external_cluster_id: str | None` (populated when API returns native grouping, e.g., NewsCatcher `story` or World News `/top-news`)
- `raw_metadata: dict` (optional provider score, language, country)

### `StoryCluster`
- `cluster_id: str`
- `headline: str` (best representative title)
- `articles: list[CanonicalArticle]`
- `unique_domains: set[str]`
- `provider_count: int`
- `latest_published_at: datetime`
- `breakthrough_score: float`
- `enriched_context: list[str]` (populated ONLY in Stage 3 for winning `num_stories`)

---

## 5. Provider Contracts & Verified API Specs

### Key 1 — NewsCatcher API (`providers/newscatcher.py`)
- **Role:** Primary high-volume candidate pool with AI summaries/story IDs.
- **Auth:** `x-api-token: <NEWSCATCHER_API_KEY>` (verify active base URL/SDK against user's key tier: newer API docs at `https://www.newscatcherapi.com/docs/get-started/overview` expose `/search`, `/stories/{story_id}`, `/articles`; Enterprise v3 reference uses `https://v3-api.newscatcherapi.com/api`).
- **Behavior:** Use keyword/boolean query combining `region_keywords` + `category` + `country` + `language` + `lookback_days`. Keep effort level minimal to conserve the 10,000 credits / 30 days allowance. Handle HTTP 401/429 gracefully.

### Key 2 — Currents API (`providers/currents.py`)
- **Role:** Zero-delay structured country + category + keyword feed (250 req/day, max 20 items/req, max 7-day window per request).
- **Auth:** Header `Authorization: Bearer <CURRENTS_API_KEY>`
- **Endpoints:**
  - `GET https://api.currentsapi.services/v1/search` — params: `keywords` OR Boolean `query` (do NOT send both; `keywords` takes priority), `language`, `country` (2-letter), `category`, `page_number=1`, `page_size=20`, `start_date`, `end_date`.
    - **CRITICAL:** `start_date` and `end_date` MUST be strict RFC 3339 format (e.g., `2026-12-23T00:00:00Z`). Bare `YYYY-MM-DD` returns HTTP 400.
  - `GET https://api.currentsapi.services/v1/latest-news` — optional fallback when `region_keywords` is empty.
- **Response parsing:** Iterate `response["news"]`. Note previews are short — never feed Currents alone directly to TTS script generation.

### Key 3 — Exa Search API (`providers/exa.py`)
- **Role:** Hyper-local semantic discovery (`region_keywords` + niche genre) AND extracted highlights/text in a single call.
- **Auth:** Header `x-api-key: <EXA_API_KEY>`, `Content-Type: application/json`
- **Endpoint:** `POST https://api.exa.ai/search`
- **Request body:**
  ```json
  {
    "query": "major Kerala entertainment cinema movie news last 48 hours",
    "type": "lite",
    "category": "news",
    "numResults": 10,
    "userLocation": "IN",
    "startPublishedDate": "2026-12-23T00:00:00Z",
    "contents": { "highlights": true }
  }
  ```
- **Quota optimization:** Default to `type: "lite"` ($4/1k; ~$10/mo free credits). Only escalate to `"auto"` if Lite returns < 3 relevant hits.

### Key 4 — Tavily Search API (`providers/tavily.py`) — *Stage 3 Enricher Only*
- **Role:** Ground winning `num_stories` clusters with fresh, chunked facts right before script generation (1,000 credits/mo; 1 credit basic, 2 advanced).
- **Auth:** Header `Authorization: Bearer <TAVILY_API_KEY>`, `Content-Type: application/json`
- **Endpoint:** `POST https://api.tavily.com/search`
- **Request body params:** `query` (winning story headline + key entity), `search_depth` (`"basic"` by default), `topic` (verify `"news"` vs `"general"` in current Tavily API ref), `time_range` / `start_date` / `end_date`, `max_results` (3–5), `chunks_per_source`.
- **Rule:** NEVER run Tavily during Stage 1 broad candidate fetching. Run it ONLY for the final selected `num_stories` (5–10) to preserve monthly credits.

### Key 5 — World News API (`providers/world_news.py`) — *Top-News + Selective Extractor*
- **Role:** Country-level daily story clusters + full article text extraction (50 points/day, resets 00:00 UTC, **strictly 1 req/sec, 1 concurrent**).
- **Auth:** Header `x-api-key: <WORLD_NEWS_API_KEY>`
- **Quota tracking:** Read `X-API-Quota-Request`, `X-API-Quota-Used`, `X-API-Quota-Left` headers on every response. Stop calling if remaining points < 2 or on HTTP 402.
- **Endpoints:**
  - Stage 1 (1 point): `GET https://api.worldnewsapi.com/top-news?source-country=in&language=en&max-news-per-cluster=2` (optional `date=YYYY-MM-DD`).
  - Stage 3 (2 points, optional): `GET https://api.worldnewsapi.com/extract-news?url=<publisher_url>` (leave `analyze=false` to save the +2 point charge). Use only for top winning stories that still lack rich text after Exa + Tavily.
- **Attribution note:** Free tier requires displaying a backlink to `worldnewsapi.com` in the app UI/credits footer.

### Keyless Bonus A — GDELT DOC 2.0 (`providers/gdelt.py`)
- **Endpoint:** `GET https://api.gdeltproject.org/api/v2/doc/doc`
- **Rate limit:** Strictly throttle to **max 1 request every 5 seconds** (otherwise HTTP 429). Skip/retry softly on timeout or 429.
- **Params:** `query`, `mode=ArtList`, `timespan` (`2d` or `7d`), `maxrecords=25`, `format=json` (plus `sort=HybridRel` if supported by query).

### Keyless Bonus B — Google News RSS (`providers/google_rss.py`)
- Upgrade the existing RSS parser query string to pass `when:<lookback_days>d` (use `h` or `d`), `hl`, `gl`, and `ceid` matching the requested `country` and `language`. Cache aggressively to prevent HTTP 429.

---

## 6. Four-Stage Execution Pipeline

### Stage 1 — Parallel Discovery (with Caching)
1. Check TTL cache (recommended: 15–30 min keyed by normalized `(country, region_keywords, category, language, lookback_days)`).
2. Run **enabled discovery adapters concurrently** (with per-provider timeout, e.g., 8–10s, using `gather` / `Promise.allSettled`):
   - `newscatcher`, `currents`, `exa`, `world_news` (`/top-news` only), `gdelt` (rate-limited), `google_rss`.
3. Only if total unique candidates < `num_stories * 2`, trigger enabled legacy fallbacks (`legacy_newsdata`, `legacy_gnews`).
4. Filter strictly to `published_at >= now_utc - lookback_days`. (If `region_keywords` are provided, keep articles matching keywords OR returned by semantic `exa` search, flagging soft vs exact matches.)

### Stage 2 — Deduplicate, Cluster & Score Breakthroughs (`cluster_rank.py`)
1. Normalize URLs (strip `utm_*`, `fbclid`, trailing slashes, fragments) and drop exact duplicate URLs.
2. Group articles describing the same story into a `StoryCluster`:
   - First merge articles sharing a non-null `external_cluster_id`.
   - Then merge near-duplicate headlines (normalized token Jaccard / fuzzy similarity / embedding similarity, configurable threshold).
3. Score every cluster with an explicit, tunable formula:
   ```text
   breakthrough_score =
     (2.5 * log1p(len(unique_domains)))       # Multi-outlet coverage = real breakthrough
     + (1.5 * provider_count)                 # Confirmed across independent APIs
     + (2.0 * recency_decay(latest_published_at, lookback_days))  # Newer ranks higher
     + (1.5 * keyword_match_boost)            # Rewards exact region/keyword match
     + (1.0 * is_top_news_cluster)            # Flagged by World News /top-news
   ```
4. Select the top `num_stories` clusters.

### Stage 3 — Targeted Context Enrichment (Winners Only)
For EACH of the top `num_stories` clusters (bounded concurrency, cache results by `cluster_id`):
1. Reuse any `full_text` or Exa `highlights` already fetched in Stage 1.
2. Call **Tavily** (`basic` search, 1 credit) on the winning headline to pull crisp verified facts/numbers/quotes into `cluster.enriched_context`.
3. Only if a winning cluster still has fewer than ~400 characters of usable context AND `world_news` quota remaining >= 2, call **World News API `/extract-news`** on its highest-ranked non-Google-redirect publisher URL.

### Stage 4 — Word-Budgeted Script & Audio Generation
Wire the enriched `StoryCluster[]` into the existing LLM script writer and TTS step:
- Target spoken pace: **~135–145 words per minute** (`target_words = target_minutes * 140`).
- Budget allocation:
  - Intro (~8%): greet listener with location, genre, timeframe, and top story tease.
  - Each story (~84% / `num_stories`): headline hook, key verified facts/numbers, why it matters locally, natural transition.
  - Outro (~8%): brief sign-off + attribution note (include source names and `worldnewsapi.com` credit when used).
- Include factual grounding prompt instruction: use ONLY facts present in `enriched_context`/snippets; do not invent box-office numbers, dates, or quotes.

---

## 7. Implementation & Verification Checklist
1. Implement all modules cleanly matching repo conventions and add unit tests with mocked HTTP responses (no live keys needed for tests) covering:
   - URL normalization and clustering deduplication
   - `breakthrough_score` ordering (multi-outlet fresh story beats single old blog)
   - Strict RFC 3339 timestamps sent to Currents API
   - Graceful skip on missing key, HTTP 402 (World News quota exhaustion), and HTTP 429 (GDELT/NewsCatcher rate limit)
   - Stage 3 only calls Tavily/Extract for top `num_stories`
2. Add a small CLI smoke script (e.g., `scripts/test_pipeline`) that prints per-provider counts, remaining quotas, top `num_stories` clusters with scores + source domains, and word-count budget for the test query (`IN`, `["Kerala"]`, `entertainment`, `lookback_days=2`, `num_stories=5`, `target_minutes=7`).
3. Keep the diff focused — do not alter unrelated UI styling or audio voice settings unless required to display attributions or new env status.