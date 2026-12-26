# Unified news pipeline migration

The architecture in Architecture.md is implemented under backend/app/news_pipeline.
The UI continues to call POST /api/news with its existing fields. It can additionally
send region_keywords, lookback_days, and target_minutes. POST /api/briefing/preview
accepts the canonical BriefingRequest and returns clusters plus diagnostics.

The migration retains the old fetchers as adapters. NewsData.io and GNews now run
only when ENABLE_LEGACY_NEWSDATA or ENABLE_LEGACY_GNEWS is explicitly true, and only
when validated unique discovery URLs fall below twice the requested story count.
NEWSDATA_ENABLED is an older flag and does not enable the unified adapter.

## Modules and flow

- services/news_service.py retains NewsData.io and Google RSS parsing, country/category
  validation, and the old callable filtering helper.
- services/providers.py retains the GNews fetcher and its older cache for compatibility.
- news_pipeline/providers implements the NewsProvider/Enricher contracts and safe HTTP
  boundaries. Missing keys, authorization failures, 402 and 429 skip the adapter with
  provider/reason logging. A failure does not discard other providers' articles.
- news_pipeline/orchestrator.py runs discovery concurrently, checks dates/geography,
  uses legacy fallbacks if enabled, selects ranked clusters, then enriches winners.
- news_pipeline/compat.py serializes the clusters back to the existing UI contract.
- services/episode_service.py still calls local Ollama and dispatches the same ordered
  transcript to the existing audio service. Enriched context now travels through
  /api/news -> React -> /api/episode. The script budget is 140 words per target minute.
- services/audio_service.py and services/windows_voice.py retain speech synthesis.
  scripts/benchmark_tts.py remains an isolated local TTS evaluation, not the live synthesis path.

## Configuration and zero-cost operation

The project-root .env and .env.example have the new variables. Existing values were
preserved. Discovery defaults enable the new stack and the keyless providers.
Legacy adapters default off, as requested by Architecture.md. This supersedes the
earlier temporary RSS-off configuration.

Keys are backend-only. Missing keys are safe and appear in diagnostics.
Keep automatic billing/top-ups disabled in provider dashboards. Code cannot detect
whether a user has attached a card or enabled paid overages on an external account.

NewsCatcher's current documented News API uses
https://api.newscatcherapi.com/news-api/search and x-api-key authentication.
Leaving NEWSCATCHER_BASE_URL empty selects that API. A v3 account can explicitly set
https://v3-api.newscatcherapi.com/api, which uses x-api-token and the v3 response shape.
These product families are distinct. Verify your key tier in your dashboard.

Exa remains metered. EXA_FREE_CREDITS_CONFIRMED defaults false and prevents requests
until you confirm free credits and no automatic top-up in your account. The adapter
uses Lite only. It never automatically upgrades to Auto or a more expensive search.
Tavily uses Basic, never auto_parameters or Advanced, only for selected winners.
World News extraction runs only when a prior quota header reports at least two
points, the winner lacks 400 characters of context, and the report is not a Google
redirect. World News requests are serialized and spaced by one second. Its required
attribution appears below the news results when its data is used.
GDELT is spaced by five seconds. Its DOC seendate is an indexing observation, not a
verified publication date. Such candidates are diagnosed and excluded from strict
publication-date results; they are never relabelled as newly published news.

## Caching, scoring and limitations

Discovery caches normalized requests for 15 minutes. Enrichment caches by story and
request for 30 minutes. Both caches are bounded and process-local. Quota headers and
402/429 responses trigger cooldowns. Provider request retries are deliberately not
automatic, avoiding repeated credit charges. Restarting or using multiple workers
resets/duplicates in-memory quota tracking. Use a single backend worker for the
current portfolio implementation.

Canonical URLs remove tracking parameters. Same-provider native story IDs are
preferred for grouping; conservative title/number/entity checks handle other reports.
The score is the formula in Architecture.md: domains, provider count, freshness,
region matches, top-news flag. This estimates prominence, not factual truth.
Independent APIs may index the same publisher or syndicated material.
Country evidence remains heuristic. Semantic Exa matches soften only the region
keyword check, never country, category or date validation. Valid results can be
fewer than requested. Enrichment results must match an already selected event.
Publisher extraction may be blocked or omit dates. Missing dates are not invented.
Long-form text availability and translation quality require live verification.
No provider is claimed to guarantee real-time completeness.

## Verification and opt-in smoke test

From the project root:

    python scripts/run_unit_tests.py
    npm --prefix frontend test
    npm --prefix frontend run build

The CLI defaults to a no-network preview:

    python scripts/test_pipeline.py

After configuring the provider keys/flags, run the opt-in discovery/enrichment check:

    python scripts/test_pipeline.py --live

Defaults are IN, Kerala, entertainment, two days, five stories, seven minutes.
It prints counts, quotas, cluster scores, source domains and word budget. It does not
invoke an LLM or TTS. Exit 2 means fewer verified stories than requested.
Existing /api/episode remains the path for script/audio generation.

## Official references checked during implementation

- https://www.newscatcherapi.com/docs/llms.txt
- https://www.newscatcherapi.com/docs/resources/migrate-from-v3
- https://www.newscatcherapi.com/pricing
- https://currentsapi.services/en/product/price
- https://currentsapi.services/en/docs/
- https://exa.ai/docs/reference/search
- https://exa.ai/pricing
- https://docs.tavily.com/documentation/api-reference/endpoint/search
- https://docs.tavily.com/documentation/api-credits
- https://worldnewsapi.com/pricing
- https://worldnewsapi.com/docs/top-news/
- https://worldnewsapi.com/docs/extract-news/

Published free tiers and provider docs do not establish a particular account's
entitlements. Adapters are tested against mocked HTTP schemas. Live key/tier
compatibility and actual context yield remain to be checked by the smoke test.


## Targeted regional diagnostics correction

Use --live --debug to see each enabled provider's sanitized request endpoint, non-secret
parameters, HTTP status, and failure response preview. Request headers are never recorded.
Known environment secrets and credential-shaped response fields are redacted before
logging/printing. Exceptions report their type rather than their potentially secret URL.
Response previews are bounded to 2,000 characters.

Zero-candidate successes report raw and normalized counts. Exa diagnostics name Lite
explicitly and report the free-credit confirmation state. A missing confirmation is a
skip, not a successful empty search. No automatic upgrade or endpoint probing is done.
NewsCatcher diagnostics identify current News API versus v3; 401/403 requires checking
the account entitlement for that specific endpoint.

Currents v1 now sends a Boolean regional query (regional alternatives joined by OR)
and the legacy v1 category separately. It does not send India, Kerala and entertainment
as mandatory keywords. Dates remain strict RFC3339.
Exa uses a short natural-language regional query and stays on Lite.
Google RSS uses regional alternatives and entertainment terms. No structured category
tag is required. Entertainment validation recognizes film/movie/cinema/box office,
trailer, actor/actress/director, OTT, theatre, music, song and series. Release by itself
does not establish entertainment relevance.

Kerala region alternatives include Malayalam, Mollywood, Kochi, Thiruvananthapuram,
Trivandrum, Kozhikode and Thrissur. Text evidence uses title, snippet and available full
text. A matching region still does not bypass country, date, keyword or category gates.

World News uses /search-news for regional requests (one bounded 20-result call,
documented cost 1 + 0.01 per result, up to 1.2 points). National requests retain
/top-news. Quota headers, cooldown and minimum remaining-point checks still apply.
The pipeline records up to five excluded headlines with provider names per reason.
When no winners exist, the word budget divides across the requested story count.

## Entertainment normalization, clustering and enrichment corrections

Exa's camelCase publishedDate is accepted, including fractional seconds with Z.
String highlights populate both snippet and available context. RSS publisher
suffixes are removed before clustering and before forming enrichment queries.

Cross-provider headline matching uses a 0.65 token threshold with date, number and
film-subject checks. Direct publisher URLs and richer text take priority for the
representative article. Google redirects are not counted as another publisher when
a direct source is already present. Native same-provider story identifiers retain
their existing precedence.

Material-film phrases (sunblock, tint, window, plastic, thin, protective, solar)
are removed from entertainment evidence. Legal/crime headlines need a strong
entertainment subject in the headline, so a Kerala motor-vehicle case cannot qualify
on the word film alone. Keralam is recognized as a Kerala regional alias.

A region-targeted RSS or Exa entertainment result may use explicit query provenance
when the headline/snippet lacks a place. This is marked query_inferred, keeps its
verified countries empty and cannot override explicit conflicting geography.
It is weaker evidence than an explicit event location.

Final selection gives distinct named box-office film subjects first preference.
Actual collection reports precede advance-booking follow-ups for the same subject;
otherwise newer follow-ups win. Deferred follow-ups remain available if there are
not enough distinct subjects. This is deliberately a limited topic heuristic.

Tavily context without a published_date can enrich a matching dated story but can
never become a dated discovery candidate. It is labelled unverified in context
source metadata. Related content must match a source URL or share a distinctive
subject and substantial headline overlap. Conflicting explicit day numbers are
rejected. Cache hits pass through exactly the same merge and matching logic.
Diagnostics now count received, accepted, unrelated and out-of-window context.
Discovery/enrichment cache versions were bumped to avoid older normalized entries.

GDELT uses regional OR groups plus a short topic OR group and a 15-second read
timeout. Its failure remains isolated. This correction does not change the working
NewsCatcher endpoint or its authentication.


## Generic relevance refactor

Region aliases now live in REGION_ALIASES in core/constants.py. Any alias resolves to
the whole group; unknown regions are literal. All 24 CUSTOM_CATEGORIES supply query
and match terms. Noise patterns belong only to Entertainment and Pop Culture config.
Non-English requests use optional translated_keywords data and never fall back to
English topic seeds. Structured provider category fields can still carry category
codes. No translated keyword catalog was invented. Providers lacking translated
seeds and structured categories may return fewer verified results.

Country-scoped requests record scope_country separately from text evidence. Conflicting
explicit geography rejects a story. Missing text geography may pass as query_scoped
for supported scoped providers. Only actual text evidence populates verified countries.
Provider/topic provenance is also recorded; a national World News top-news request
does not claim to have searched a selected category.

The discovery request accepts ISO alpha-2 country codes and two-letter language codes.
The UI country/language presets and the speech capabilities remain their previous
lists. Accepting a discovery language code does not establish that a particular
external provider, translator or voice supports it. Script detection rejects clearly
incompatible text as language_mismatch; it is not a complete language classifier.

The existing episode-length selector now sends target_minutes in /api/news. No
additional controls were added. The CLI accepts --query, --language and --no-region.
No --region means country-wide discovery; --region "" also means no region. A known
alias inside free-text query provides region scope without a UI region field.


## Cross-country ranking and context corrections

Technology seeds now use technology, computing, software, AI, semiconductor and
qualified app phrases. Short tech/app seeds are removed. Sports queries prioritize
global terms in the eight-term budget; cricket remains available to matching but
does not crowd that query budget. Athletics-only headlines cannot qualify for a
different category on provenance alone. Actual non-sports evidence, such as a
software project or a criminal charge, still permits the appropriate category.

Selection applies soft entity diversity in every genre, including repeat proper
phrases or three shared rare title tokens. Repeated entities receive a two-point
selection penalty. Raw cluster scores remain visible; the penalty changes selection,
not the evidence score. The existing film collection/advance-booking preference is
retained. Context completeness adds 0.5 for a direct report with at least 400
characters, or 0.8 for at least 1,000. Google-only redirects below 200 characters lose
0.4. These modest adjustments do not replace coverage/provider corroboration.

Requested-region/alias matches now count as supporting geography for the selected
country, even when another country is mentioned. Unknown-city reports from scoped
queries remain query_scoped when the requested region is absent. This is a
request-relative interpretation, not an exhaustive place disambiguation model.

Tavily matching now considers distinctive headline and short factual-sentence
overlap after removing publisher words and common news terms. Matching subject names
alone do not suffice. Day/year conflicts remain guarded. Up to three rejected
context examples are available in provider_details.<provider>.rejected_samples,
including headline, domain, overlap_score and reason. Cached context goes through
the same matching and date gates. The enrichment cache version is context-v3.
A successful HTTP request does not guarantee enrichment acceptance.
Tavily uses day for up to two days, week up to seven, otherwise month. Dated
results are checked against the precise request window; undated supporting context
remains explicitly marked unverified.

Regional/query World News searches include the mapped supported categories from
WORLD_NEWS_CATEGORY_MAP. The adapter does not automatically retry a zero-result
search, conserving the free daily quota. Extraction still skips Google redirects,
honors remaining points and records timeout failures without failing the briefing.
NewsCatcher's working endpoint/authentication is unchanged; read timeout is 15
seconds without automatic retries. GDELT read timeout is nine seconds and its
failure remains non-fatal.

References checked for parameters:
https://worldnewsapi.com/docs/search-news/
https://docs.tavily.com/documentation/api-reference/endpoint/search


## Enrichment budgets and country-subject protection

Stage 3 skips all enrichment for winners with at least 600 characters of clean
discovery context. Once enrichment reaches that threshold, subsequent providers
are skipped as well. World News extraction has a per-run limit of two attempts,
requires a non-Google direct URL and a known remaining balance of at least four
points. Cache hits do not consume extraction attempts. The prior 400-character
threshold is superseded by 600.

Tavily now defaults to Basic general search with week/month time windows (minimum
week). It adds the documented country-name boost when a supported display name is
known. Discovery dates are not inherited from undated Tavily evidence. Dated
enrichment is still checked against the exact lookback. Publisher suffixes and
surrounding quotation marks/punctuation are removed from the query. There is no
automatic extra news/general retry, conserving credits.

World News has an additional process-wide threading gate across all adapter
instances and endpoints, with 1.1 seconds between request completion and the next
request. The implementation uses a threading lock because all provider HTTP is
synchronous, including FastAPI worker-thread calls. It is not an inter-process
lock: a separate CLI process or second backend worker/account client can still
compete for the provider's account-wide concurrency limit. Run one backend worker
and avoid simultaneous smoke runs for that account.
An empty successful top-news response falls back once to search-news with country,
language, earliest publication time and mapped categories.

Country-subject aliases are optional data in COUNTRY_SUBJECT_ALIASES, covering
additional countries, capitals and nationalities. A scoped publisher is not an
explicit story-subject match. Country-wide syndicated URL paths without requested
country evidence are rejected, even if no other country can be inferred.
Explicit region matches retain their earlier precedence for cross-border stories.
Human-interest markers on NewsCatcher/World News results need textual topic
evidence for non-General categories instead of qualifying from query provenance
alone. Requested Human Interest remains eligible. Country-subject evidence also
adds a modest 0.3 ranking bonus. This dictionary approach remains heuristic.

Google RSS detects HTTP 429 and automated-query/unusual-traffic pages. It sets a
process-memory cooldown of at least 15 minutes, honoring a longer Retry-After,
and skips subsequent immediate calls. Neither quota keys nor request headers are
printed. A restart clears this in-memory cooldown.

Regression coverage includes 600-character skipping, the two-extract cap,
process-wide serial requests/spacing, empty top-news fallback, foreign-wire
subject rejection, Google 429/CAPTCHA cooldown, and general/week Tavily query
cleanup. Tests use mocked HTTP and do not consume provider credits.
