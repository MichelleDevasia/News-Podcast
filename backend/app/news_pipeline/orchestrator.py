"""Four-stage ingestion. Provider failures never discard another provider's results."""
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone, timedelta
import os
from hashlib import sha256
from backend.app.news_pipeline.cache import discovery_cache, enrichment_cache
from backend.app.news_pipeline.cluster_rank import cluster_rank, context_assessment, diverse_selection
from backend.app.news_pipeline.providers.base import QUOTAS
from backend.app.news_pipeline.providers.currents import Currents
from backend.app.news_pipeline.providers.exa import Exa
from backend.app.news_pipeline.providers.newscatcher import NewsCatcher
from backend.app.news_pipeline.providers.gdelt import GDELT
from backend.app.news_pipeline.providers.google_rss import GoogleRSS
from backend.app.news_pipeline.providers.world_news import WorldNews
from backend.app.news_pipeline.providers.tavily import Tavily
from backend.app.news_pipeline.providers.legacy_gnews import LegacyGNews
from backend.app.news_pipeline.providers.legacy_newsdata import LegacyNewsData
from backend.app.news_pipeline.script_budget import word_budget
from backend.app.services.news_service import select_stories
from backend.app.news_pipeline.relevance import region_match, request_regions, targeted_request, category_matches, language_mismatch, category_evidence

PROVIDERS = [(NewsCatcher, "ENABLE_NEWSCATCHER"), (Currents, "ENABLE_CURRENTS"),
    (Exa, "ENABLE_EXA"), (WorldNews, "ENABLE_WORLD_NEWS"), (GDELT, "ENABLE_GDELT"),
    (GoogleRSS, "ENABLE_GOOGLE_RSS"), (LegacyNewsData, "ENABLE_LEGACY_NEWSDATA"),
    (LegacyGNews, "ENABLE_LEGACY_GNEWS")]

def enabled(env, flag, default=True):
    return env.get(flag, str(default)).lower() in {"true", "1"}

def build_providers(env):
    return [cls(env) for cls, flag in PROVIDERS if enabled(env, flag, not cls.legacy)]

def eligible(articles, request, excluded, samples=None):
    now = datetime.now(timezone.utc)
    start = now-timedelta(days=request.lookback_days)
    if request.today:
        start = now.replace(hour=0, minute=0, second=0, microsecond=0)
    output = []
    def reject(reason,article,details=None):
        excluded[reason]=excluded.get(reason,0)+1
        if samples is not None:
            examples=samples.setdefault(reason,[])
            if len(examples)<5:
                examples.append({"headline":article.title,"provider":article.provider,**(details or {})})
    for a in articles:
        if a.raw_metadata.get("date_basis")=="first_seen":
            reject("unverified_publication_date",a)
            continue
        if not start<=a.published_at<=now:
            reject("outside_window",a)
            continue
        text=a.title+" "+a.snippet+" "+a.full_text
        if language_mismatch(a.title+" "+a.snippet,request.language):
            reject("language_mismatch",a)
            continue
        regions=request_regions(request)
        exact=region_match(regions,text)
        targeted=targeted_request(a,request)
        if regions and not exact and not targeted:
            reject("region_mismatch",a)
            continue
        a.raw_metadata["region_match"]="expanded" if exact else "query_supported"
        if not category_matches(request,category_evidence(a.title,a.snippet,a.full_text),a.title,a.source_domain,targeted):
            reject("category_mismatch",a)
            continue
        row=dict(title=a.title,description=a.snippet+" "+a.full_text,source_id=a.source_name,
                 link=a.url,pubDate=a.published_at.isoformat(),provider=a.provider,
                 scope_country=a.raw_metadata.get("scope_country"),language=request.language,snippet=a.snippet or a.full_text[:300],
                 requested_regions=regions)
        reasons={}
        details={}
        a.raw_metadata["keyword_match"]="query_scoped" if targeted else "text"
        selected=select_stories([row],["General"],request.country,"" if targeted else request.query,"30d",now,reasons,exclusion_details=details)
        if selected:
            a.raw_metadata["verified_countries"]=selected[0]["country"]
            a.raw_metadata["geo_match"]=selected[0]["geo_match"]
            a.raw_metadata["geography_confidence"]=selected[0]["geo_match"]
            output.append(a)
        else:
            for reason in reasons or {"keyword_mismatch":1}:
                reject(reason,a,details.get(reason))
    return output

def run_pipeline(request, providers=None, enrichers=None, env=None, use_cache=True):
    env = dict(os.environ if env is None else env)
    providers = providers if providers is not None else build_providers(env)
    statuses = {cls.name: "disabled" for cls, flag in PROVIDERS if not enabled(env, flag, not cls.legacy)}
    counts, excluded, samples = {}, {}, {}
    articles = []
    def discover(provider):
        if provider.key_name and not provider.key:
            return provider.skip("missing_key")
        cache_key = ("discovery-v6",provider.name, sha256(provider.key.encode()).hexdigest(), request.model_dump_json(exclude={"num_stories","target_minutes","country_name"}), provider.env.get("NEWSCATCHER_BASE_URL"),
                     provider.env.get("EXA_FREE_CREDITS_CONFIRMED"))
        hit = discovery_cache.get(cache_key) if use_cache else None
        if hit is not None:
            provider.status = "cached"
            return hit
        result = provider.fetch(request)
        if use_cache and provider.status == "ok":
            discovery_cache.put(cache_key, result)
        return result
    def collect(batch):
        with ThreadPoolExecutor(max_workers=6) as executor:
            for provider, result in zip(batch, executor.map(discover, batch)):
                statuses[provider.name] = provider.status
                counts[provider.name] = len(result)
                articles.extend(result)
    collect([p for p in providers if not p.legacy])
    valid = eligible(articles, request, excluded, samples)
    if len({a.url for a in valid}) < request.num_stories*2:
        collect([p for p in providers if p.legacy])
        excluded, samples = {}, {}
        valid = eligible(articles, request, excluded, samples)
    winners = diverse_selection(cluster_rank(valid,request),request.num_stories)
    if enrichers is None:
        enrichers = []
        if enabled(env, "ENABLE_TAVILY"):
            enrichers.append(Tavily(env))
        enrichers.extend(p for p in providers if isinstance(p, WorldNews))
    extraction_calls=0
    for winner in winners:
        winner.enriched_context = list(dict.fromkeys(a.full_text or a.snippet for a in winner.articles if a.full_text or a.snippet))
        for enricher in enrichers:
            from backend.app.services.news_service import clean
            if len(clean(" ".join(winner.enriched_context)))>=600:
                enricher.diagnostics["skipped_rich_context"]=enricher.diagnostics.get("skipped_rich_context",0)+1
                continue
            key = ("context-v4",enricher.name, winner.cluster_id, request.model_dump_json(exclude={"num_stories","target_minutes","country_name"}))
            result = enrichment_cache.get(key) if use_cache else None
            if result is None:
                if isinstance(enricher,WorldNews):
                    if extraction_calls>=2:
                        enricher.diagnostics["extraction_budget_exhausted"]=True
                        continue
                    remaining=enricher.quota.remaining
                    if remaining is None or remaining<4:
                        continue
                    if not any(a.source_domain not in {"news.google.com","google.com"} for a in winner.articles):
                        continue
                    extraction_calls+=1
                result = enricher.enrich(request, winner)
                if result and use_cache:
                    enrichment_cache.put(key, result)
            if result and enricher.status == "pending":
                enricher.status = "cached"
            enrichment_counts=enricher.diagnostics.setdefault("context_merge",{"received":0,"accepted":0,"unrelated":0,"outside_window":0})
            enrichment_counts["received"]+=len(result)
            for context in result:
                assessments=[context_assessment(context,report) for report in winner.articles] if context else []
                if not any(result[0] for result in assessments):
                    enrichment_counts["unrelated"]+=1
                    rejected=enricher.diagnostics.setdefault("rejected_samples",[])
                    if context and len(rejected)<3:
                        best=max(assessments,key=lambda result:result[1],default=(False,0,"empty_context"))
                        rejected.append({"headline":context.title,"domain":context.source_domain,
                                         "overlap_score":best[1],"reason":best[2]})
                    continue
                # Matching Tavily background may predate the selected breaking story.
                # This allowance applies only here, never to discovery candidates.
                context_days=max(request.lookback_days,7) if enricher.name=="tavily" and context.provider=="tavily" else request.lookback_days
                context_now=datetime.now(timezone.utc)
                if context.published_at is not None and not context_now-timedelta(days=context_days)<=context.published_at<=context_now:
                    enrichment_counts["outside_window"]+=1
                    rejected=enricher.diagnostics.setdefault("rejected_samples",[])
                    if len(rejected)<3:
                        rejected.append({"headline":context.title,"domain":context.source_domain,
                                         "overlap_score":max(result[1] for result in assessments),"reason":"outside_window"})
                    continue
                fact = context.full_text or context.snippet
                if fact and fact not in winner.enriched_context:
                    enrichment_counts["accepted"]+=1
                    winner.enriched_context.append(fact)
                    winner.context_sources.append({"url": context.url, "publisher": context.source_name, "provider": context.provider,
                        "publication_date_status":"verified" if context.published_at else "unverified"})
            statuses[enricher.name] = enricher.status if enricher.status != "pending" else "skipped"
    return winners, {"provider_details": {p.name:p.diagnostics for p in [*providers,*enrichers]},
        "excluded_samples":samples,"providers": statuses, "candidates": counts, "excluded": excluded,
        "quotas_remaining": {p.name: p.quota.remaining for p in providers},
        "extract_attempts":extraction_calls,"requested_stories": request.num_stories, "returned_stories": len(winners),
        "attributions": ["https://worldnewsapi.com"] if any(a.provider=="world_news" for w in winners for a in w.articles) or any(w.context_sources and any(c["provider"]=="world_news" for c in w.context_sources) for w in winners) else [],
        "word_budget": word_budget(request.target_minutes, len(winners), request.num_stories)}
