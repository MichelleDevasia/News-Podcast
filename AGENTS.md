# Repository working rules

## Permanent India-only news contract

- Active application scope is strictly India, country="IN", All India plus all 28 states and 8 union territories, all 24 CUSTOM_CATEGORIES and configured languages en/ml/ta/hi/kn.
- INDIA_STATES_AND_UTS is the sole authority for state/UT options, codes, labels, capitals, aliases, former names, cities and demonyms. All India is an explicit country-wide sentinel, not a state or UT.
- Never add state-specific if/elif branches. Derive region aliases and Indian PLACES automatically from registry data. Foreign-place vocabulary is only for rejecting foreign-only stories, not enabling foreign requests.
- Keep film-industry aliases scoped declaratively to Entertainment & Cinema and Pop Culture & Celebrity. Do not inject mollywood, kollywood, sandalwood, tollywood or bollywood into other genres.
- Separate compact query_seeds from broad match_keywords. Category evidence is a whole-term hit in the headline or leading source snippet (about 300 characters), never a buried body keyword or query provenance alone. Keep homonym guards local to the applicable category.
- Do not inject English category/film seed expansion into non-English requests. Use localized seed data where available. Do not claim language/model/TTS quality from input-plumbing tests.
- Feed edition and publisher country do not prove article subject geography. Strip publisher attributions before geography checks. Explicit foreign-only evidence is rejected, even from an Indian publisher or country-scoped provider.
- Keep the working NewsCatcher endpoint https://api.newscatcherapi.com/news-api/search and authentication headers unchanged.

## Selection, backfill and one-to-one UI parity

- Run one shared pipeline for CLI, /api/news and React. No legacy newsdata/gnews fallback, no stale-cache fallback and no post-pipeline sorting, deduplication or clipping that hides winners.
- Fill in strict order: exact requested scope/date/category, same-scope expanded windows, All India same category, then explicitly tagged All India top/general headlines. Preserve earlier tiers at the top. Never conceal broadened geography, category or date windows.
- Deduplicate across tiers by canonical URL and same_event. Preserve distinct reports, direct publisher URLs, richest source text and merged provider names. Do not fabricate stories, publication dates or Indian attribution to meet a count.
- Return N when the available retrieved pool contains N distinct valid Indian stories allowed by the four tiers. Provider reachability alone cannot guarantee data supply. Expose any residual shortfall honestly.
- Tag every selected cluster/report with match_scope and match_reason. Expose accurate fill_summary, counts, ranking, context lengths, sources, providers, attribution, score and word_budget in the public pipeline_meta.
- Keep World News process-wide sequential spacing (1.1 seconds), at most two extract-news calls per briefing and minimum remaining-quota checks. Enrich thin winners only; skip Tavily/extraction for context at least 600 characters. Cooldowns/failing providers must not block healthy providers.
- Defaults are India, All India, General, 48h, five stories, five minutes and English. All options and input fields derive from/shared with backend configuration, including states_uts and date_windows.
- React must render all ordered stories, their tier labels and safe debug metadata using existing CSS/layout. The episode boundary receives exact selected source order, contexts, identities and scope metadata. Do not modify Ollama generation or TTS synthesis without explicit authorization.

## Verification, safety and work preservation

- Run python scripts/run_unit_tests.py with outbound HTTP blocked, including the 36-state/UT by 24-category registry/query/filter matrix, minimum-N fill regressions and API/direct-pipeline parity.
- Run frontend TypeScript checks, production build and relevant Chrome tests. Do not mark untested provider/model/language behavior complete.
- Never inspect, print, log or expose API keys, tokens, request headers or .env contents. Use fixture credentials and public diagnostic allowlists.
- Use genuinely free solutions and existing dependencies. No automatic upgrades, paid APIs or quota bypass.
- Do not run Git commands. The user commits manually in Antigravity. Preserve unrelated work and user data.
