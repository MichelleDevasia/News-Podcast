# Repository working rules

## Universal news retrieval and validation

- Keep changes compatible with every configured country, optional region, language and all 24 categories in backend/app/core/constants.py.
- Put regional vocabulary, translated category seeds, provider category mappings and genre-specific exclusions in declarative configuration. Do not add country, city or genre special-case branches in query or filtering code. Worldwide remains a semantic wildcard.
- Resolve every alias in a configured REGION_ALIASES group identically. Pass unknown regions through literally. Never substitute a different country's edition.
- Keep compact query_seeds separate from broad match_keywords for every category. Use translated_query_seeds and translated_match_keywords for native-script processing. Legacy keywords fields are compatibility data, not the discovery budget.
- Build queries from the selected categories, requested region, explicit user query and requested language. Do not inject English seeds into non-English queries. Put optional native-script seeds in category configuration.
- Keep global category seeds geographically neutral. Country-specific agencies, exchanges, leagues and regional film-industry names belong in optional regional data, outside global query seed lists.
- For every non-General category, require whole-term evidence in the headline or the first 300 characters of the leading snippet. Use the leading full text only when a snippet is absent. A buried body keyword, publisher location or targeted API query cannot establish category relevance.
- Apply category-specific homonym and legal/material-film guards only through the applicable category configuration. Do not let entertainment exclusions affect crime, law, politics, weather or General.
- Keep feed edition, publisher country, query scope and article subject geography distinct. Reject explicit conflicting subject geography unless requested-country or requested-region evidence supports the article. Accept matching scoped calls without inventing a verified subject country. Preserve explicit and query_scoped confidence tiers.
- Use escaped whole-word matching for country and region evidence. Debug rejection samples must identify conflicting place names and whether the requested region matched, without including secrets.
- Merge event paraphrases only with a shared distinctive subject and multiple shared event concepts in a bounded date window. Keep numerical/event distinctions and defer related follow-ups when distinct eligible stories exist. Deduplicate canonical article URLs without losing provider attribution or the richest source text.
- Preserve date normalization, strict discovery date windows, Exa publishedDate/highlights parsing, publisher-suffix cleanup, related-report clustering and Tavily ContextEvidence merging.
- Keep the working NewsCatcher endpoint https://api.newscatcherapi.com/news-api/search and its authentication contract. Do not silently switch endpoints.
- Limit Stage 3 enrichment to thin winners, preserve spending caps and provider cooldowns, and apply any background-date relaxation only to matching enrichment evidence. Never relax Stage 1 discovery dates.
- Never fabricate metadata or fill requested story counts with irrelevant news. Report fewer verified results honestly.

## Verification and secrets

- Run python scripts/run_unit_tests.py after backend changes. HTTP providers must be mocked for offline tests.
- Preserve the country/category matrix covering all 11 UI presets, with and without an unlisted region, and all 24 genres. Test provider locale parameters, topic isolation, leading-context validation, scoped unknown geography and conflicting foreign subjects.
- Exercise native-script query/matching seeds for ml, ta, hi and kn. Offline seed tests do not prove live translation, factual fidelity or multilingual TTS quality.
- Never read, print or log API keys or .env values during routine code inspection. Use fixture credentials in tests and sanitize diagnostic fields. Never collect request headers in debug traces.
- Use free solutions and existing dependencies wherever possible. Do not claim live success from mocked tests.
- Preserve the existing UI, Ollama and TTS workflow when making news-pipeline fixes.
- Do not commit, push, rewrite Git history or overwrite unrelated user work unless explicitly requested.
