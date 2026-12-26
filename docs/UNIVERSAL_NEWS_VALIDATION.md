# Universal news validation audit

All 24 category configurations were reviewed. Optional geography and category variations live in constants.py. Provider authentication, the working NewsCatcher endpoint, Ollama, TTS and React were preserved.

## Matching policy

Every non-General category requires evidence in the headline or the first 300 characters of the leading snippet. The first 300 characters of full text are used only when a snippet is absent. Query scope does not bypass category matching. Long source bodies remain available for context and script generation.

Entertainment material-film and legal guards remain restricted to Entertainment & Cinema and Pop Culture & Celebrity. Short targeted entertainment terms still need to occur near the headline. Sports provenance cannot make a technology story relevant.

Global seeds no longer include NASA, ISRO, Nifty, Sensex, Mollywood, Malayalam cinema or Nvidia. Cricket remains a sports matching term outside the first eight discovery seeds. Space, SpaceX, Space X and Starship are explicit science evidence. Geographical names are retained in optional region/country evidence data.

Subject geography is evaluated in the headline and leading context using escaped whole-term matching. Requested regions can supply supporting evidence from the available source text. Scoped calls without conflicting evidence keep query_scoped confidence and do not invent a verified country. Conflicting-geography samples include conflicting_place, conflicting_countries and matched_requested_region.

Tavily already requested include_published_date=true. Debug diagnostics now retain that field. Its Stage 3 background allowance remains at max(lookback_days, 7) days, rejects future/older dates and unrelated context, and never changes discovery date eligibility.

## Configuration coverage

| Category | First eight English discovery seeds |
| --- | --- |
| General | All topics |
| Politics & Governance | politics, election, political party, assembly, policy, government scheme, minister, parliament |
| Crime & Public Safety | crime, police, investigation, scam, arrest, law enforcement, safety, threat |
| Legal & Judiciary | court, verdict, trial, judge, supreme court, high court, lawsuit, judicial |
| Defense & National Security | military, army, defense, border, geopolitical, national security, weapons, warfare |
| International & World News | global, foreign policy, diplomacy, international, conflict, summit, treaty, world news |
| Business & Corporate | corporate, company, merger, startup, acquisition, board, ceo, revenue |
| Finance & Markets | stock, market, finance, mutual fund, commodity, inflation, central bank, interest rate |
| Economy & Trade | economy, GDP, trade, budget, tariff, fiscal, exports, imports |
| Technology & Software | software, technology, computing, AI, semiconductor, cybersecurity, mobile app, software app |
| Science & Space Exploration | science, scientist, scientists, research, study, laboratory, space, spacecraft |
| Health & Medicine | health, medicine, healthcare, epidemic, pharma, clinical, disease, vaccine |
| Education & Careers | education, exam, university, curriculum, career, admission, school, board exam |
| Environment & Climate Change | climate, green energy, warming, wildlife, conservation, pollution, carbon, environment |
| Weather & Natural Disasters | weather, storm, earthquake, forecast, rain, flood, cyclone, disaster |
| Infrastructure & Real Estate | infrastructure, real estate, highway, transit, metro, property, building, construction |
| Sports & Athletics | football, team, coach, match, tournament, league, athlete, championship |
| Entertainment & Cinema | cinema, movie, film, box office, trailer, actor, OTT, music |
| Pop Culture & Celebrity | celebrity, pop culture, viral, fashion, showbiz, influencer, trend |
| Lifestyle & Wellness | lifestyle, wellness, fitness, diet, nutrition, mental health, relationship, yoga |
| Travel & Tourism | travel, tourism, destination, hotel, resort, flight, aviation, vacation |
| Food & Culinary Arts | food, culinary, restaurant, recipe, chef, cooking, cuisine, agriculture |
| Human Interest & Profiles | story, profile, community, hero, obituary, inspiring, feature story, tribute |
| Artificial Intelligence & Automation | AI, artificial intelligence, LLM, automation, robot, chip, GPU, machine learning |

All 23 non-General configurations have small declarative ml/ta/hi/kn seed sets. General deliberately injects no keywords. Unsupported seed languages do not fall back to English. Provider-native category enums remain API parameters, not translated search keywords. Optional user-supplied English terms are preserved.

## Verification

Run python scripts/run_unit_tests.py with outbound HTTP blocked by the runner.

The universal matrix covers all 11 UI presets including Worldwide, both country-wide mode and an unlisted region, and all 24 categories, for 528 cases. Each case checks five mocked provider transports, exact country/locale fields, category query isolation, deep-body false positives and applicable geography rejections. Additional 96 native-language/category combinations verify query construction, matching and provider parameter plumbing.

The ARC grants, fungi habitats, SpaceX/Starship, Christmas flooding, entertainment-guard isolation and sanitized Tavily date-flag regressions are included. Existing Exa date, publisher suffix, clustering, enrichment, rate-limit and quota tests remain in the suite.

One older German fixture asserted acceptance from query provenance without any category evidence. It now explicitly asserts rejection. The existing Munich geography fixture now includes a football snippet so it tests geography independently of the stricter category gate. Indian crime-location evidence now uses the same generic matched-place evidence as every country.

## Limits

This is conservative lexical evidence, not a multilingual semantic classifier or complete geographic entity resolver. Morphological variants, ambiguous place names, sparse snippets and languages without configured seeds can cause omissions. Scoped geography is weaker than explicit subject geography. Worldwide still uses the configured UK RSS edition and is not comprehensive global coverage.

No live provider calls, model runs or new paid dependencies are required for this change. Live ARC rejection cannot be reconstructed without its original source context. The new rejection samples make the exact matched places inspectable in the next debug run without exposing credentials.

Final offline run completed with 134 tests run, 132 passed and two live-only tests skipped. No live calls were made.

## Query/matching and event polish

Each of the 24 category configurations now has query_seeds (at most eight English discovery terms) and broader match_keywords. translated_query_seeds and translated_match_keywords serve the native-script path without English fallback. The original keywords and translated_keywords fields remain for compatibility. Discovery adapters, including legacy adapters, use the query fields. Shared category validation uses matching fields and the existing headline/300-character context boundary.

All categories received a neutral synonym review. Technology matching includes chipmakers, breaches, autonomous systems, hardware and cloud infrastructure. Politics masks social-party phrases before looking for independent political evidence. Science masks science-fiction and film-festival phrases but permits independent scientific evidence. Entertainment can still recognize a film festival normally. These guards are configuration data and have no country-specific branches.

The clusterer retains its existing similarity and numeric safeguards and adds a shared-subject/multiple-event-concept path for paraphrased reports within 24 hours. A generic subject such as Researchers does not qualify as a distinctive entity. Follow-ups are deferred when distinct eligible clusters remain, and remain available if no distinct alternatives exist. The concept lexicon is heuristic, primarily English, and cannot prove event identity.

Canonical URLs occur once per cluster. Richer text wins representative selection. Article and cluster providers lists preserve all contributing provider names, and provider_count is computed from that union. Original provider identities remain in metadata and UI coverage/CLI diagnostics retain the merged attribution. Explicit publisher/domain evidence now strips Exa suffixes such as ABC News without removing arbitrary trailing title phrases.

Verified with python scripts/run_unit_tests.py. The final run had 144 tests, 142 passed and two live-only tests skipped. The existing 528-case country/category/region matrix and 96 native-language/category combinations passed. Ten added test methods cover the requested synonyms, scoped homonyms, AI-bill/GSDF paraphrases, distinct-event deferral, rich URL deduplication and suffix safety. No live HTTP calls, API credits or new dependencies were used.
