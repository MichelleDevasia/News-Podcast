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
from backend.app.news_pipeline.relevance import region_match, request_regions, targeted_request, category_matches, language_mismatch, category_evidence, state_conflict

PROVIDERS = [(NewsCatcher, "ENABLE_NEWSCATCHER"), (Currents, "ENABLE_CURRENTS"),
    (Exa, "ENABLE_EXA"), (WorldNews, "ENABLE_WORLD_NEWS"), (GDELT, "ENABLE_GDELT"),
    (GoogleRSS, "ENABLE_GOOGLE_RSS"), (LegacyNewsData, "ENABLE_LEGACY_NEWSDATA"),
    (LegacyGNews, "ENABLE_LEGACY_GNEWS")]

def enabled(env, flag, default=True):
    return env.get(flag, str(default)).lower() in {"true", "1"}

def build_providers(env):
    return [cls(env) for cls,flag in PROVIDERS if not cls.legacy and enabled(env,flag,flag!="ENABLE_GDELT")]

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
        exact=region_match(regions,text,request)
        targeted=targeted_request(a,request)
        if state_conflict(request,category_evidence(a.title,a.snippet,a.full_text)) or (regions and not exact and not targeted):
            reject("region_mismatch",a)
            continue
        a.raw_metadata["region_match"]="country_wide" if not regions else "expanded" if exact else "query_supported"
        if not category_matches(request,category_evidence(a.title,a.snippet,a.full_text),a.title,a.source_domain,targeted):
            reject("category_mismatch",a)
            continue
        from backend.app.core.india import focus_query,INDIA_FILM_ALIASES
        from backend.app.core.constants import CUSTOM_CATEGORIES
        from backend.app.services.news_service import matches
        film_evidence=[]
        if any(CUSTOM_CATEGORIES[t].get("entertainment_guard") for t in request.topics()):
            film_evidence=[alias for group in INDIA_FILM_ALIASES.values() for alias in group
                           if matches(alias,category_evidence(a.title,a.snippet,a.full_text))]
        india_terms=[term for topic in request.topics() for term in CUSTOM_CATEGORIES[topic].get("india_entity_terms",[])
                     if matches(term,category_evidence(a.title,a.snippet,a.full_text))]
        foreign_terms={}
        for topic in request.topics():
            for code,terms in CUSTOM_CATEGORIES[topic].get("foreign_entity_terms",{}).items():
                foreign_terms.setdefault(code,[]).extend(term for term in terms if matches(term,category_evidence(a.title,a.snippet,a.full_text)))
        row=dict(title=a.title,description=a.snippet+" "+a.full_text,source_id=a.source_name,
                 link=a.url,pubDate=a.published_at.isoformat(),provider=a.provider,
                 scope_country=str(a.raw_metadata.get("scope_country","")).lower(),language=request.language,snippet=a.snippet or a.full_text[:300],
                 requested_regions=regions,industry_india_evidence=film_evidence+india_terms,foreign_entity_evidence=foreign_terms)
        reasons={}
        details={}
        a.raw_metadata["keyword_match"]="query_scoped" if targeted else "text"
        selected=select_stories([row],["General"],request.country,"" if targeted else focus_query(request),"30d",now,reasons,strict_country=request.strict_country,exclusion_details=details)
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
    from backend.app.news_pipeline.fill import (
        requests_for_fill,available_clusters,select_append,fill_summary)
    from backend.app.news_pipeline.providers.base import canonical_url
    env=dict(os.environ if env is None else env)
    providers=providers if providers is not None else build_providers(env)
    # The India pipeline never enables legacy adapters, even through old flags.
    providers=[p for p in providers if not p.legacy]
    statuses={cls.name:"disabled" for cls,flag in PROVIDERS
              if cls.legacy or not enabled(env,flag,flag!="ENABLE_GDELT")}
    counts,excluded,samples={},{},{}
    pool={}
    winners=[]
    winning_requests={}
    attempts=[]
    blocked=set()
    def discover(provider,pass_request):
        if provider.name in blocked:
            return []
        if provider.key_name and not provider.key:
            blocked.add(provider.name)
            return provider.skip("missing_key")
        key=("india-discovery-v1",provider.name,sha256(provider.key.encode()).hexdigest(),
             pass_request.model_dump_json(exclude={"num_stories","target_minutes","country_name"}),
             provider.env.get("NEWSCATCHER_BASE_URL"),provider.env.get("EXA_FREE_CREDITS_CONFIRMED"))
        hit=discovery_cache.get(key) if use_cache else None
        if hit is not None:
            provider.status="cached"
            return hit
        provider.status="pending"
        try:
            result=provider.fetch(pass_request)
        except Exception as exc:
            provider.diagnostics["exception_type"]=type(exc).__name__
            result=provider.skip("failed")
        if provider.status=="pending":
            provider.status="ok"
        if provider.status not in {"ok","cached"}:
            blocked.add(provider.name)
        if use_cache and provider.status=="ok":
            discovery_cache.put(key,result)
        return result
    for scope,pass_request in requests_for_fill(request):
        if len(winners)>=request.num_stories:
            break
        before=len(winners)
        local_excluded,local_samples={},{}
        valid=eligible(list(pool.values()),pass_request,local_excluded,local_samples)
        ranked=cluster_rank(valid,pass_request)
        deficit=request.num_stories-len(winners)
        fetched=False
        requests_before=sum(len(p.diagnostics.get("requests",[])) for p in providers)
        if len(available_clusters(ranked,winners,pass_request))<deficit:
            healthy=[p for p in providers if p.name not in blocked]
            if healthy:
                fetched=True
                with ThreadPoolExecutor(max_workers=6) as executor:
                    results=executor.map(lambda provider:discover(provider,pass_request),healthy)
                    for provider,result in zip(healthy,results):
                        statuses[provider.name]=provider.status
                        counts[provider.name]=counts.get(provider.name,0)+len(result)
                        for article in result:
                            identity=(canonical_url(article.url),article.provider,article.title,article.published_at.isoformat())
                            old=pool.get(identity)
                            if old is None or len(article.full_text or article.snippet)>len(old.full_text or old.snippet):
                                pool[identity]=article
            local_excluded,local_samples={},{}
            valid=eligible(list(pool.values()),pass_request,local_excluded,local_samples)
            ranked=cluster_rank(valid,pass_request)
        select_append(winners,ranked,scope,pass_request,request.num_stories,winning_requests)
        for reason,count in local_excluded.items():
            excluded[reason]=excluded.get(reason,0)+count
            examples=samples.setdefault(reason,[])
            examples.extend(local_samples.get(reason,[])[:max(0,5-len(examples))])
        attempts.append(dict(scope=scope,state=pass_request.state,category=pass_request.category,
            lookback_days=pass_request.lookback_days,retrieved_pool=len(pool),eligible=len(valid),
            added=len(winners)-before,discovery_attempted=fetched,
            network_discovery=sum(len(p.diagnostics.get("requests",[])) for p in providers)>requests_before,
            excluded=local_excluded))
    # Enrich once, after all fill tiers. The existing two-extract briefing cap
    # and rich-context guard apply to the whole selection, never once per tier.
    if enrichers is None:
        enrichers = []
        if enabled(env, "ENABLE_TAVILY"):
            enrichers.append(Tavily(env))
        enrichers.extend(p for p in providers if isinstance(p, WorldNews))
    extraction_calls=0
    for winner in winners:
        effective_request=winning_requests.get(winner.cluster_id,request)
        winner.enriched_context = list(dict.fromkeys(a.full_text or a.snippet for a in winner.articles if a.full_text or a.snippet))
        for enricher in enrichers:
            from backend.app.services.news_service import clean
            if len(clean(" ".join(winner.enriched_context)))>=600:
                enricher.diagnostics["skipped_rich_context"]=enricher.diagnostics.get("skipped_rich_context",0)+1
                continue
            key = ("india-context-v1",enricher.name, winner.cluster_id, effective_request.model_dump_json(exclude={"num_stories","target_minutes","country_name"}))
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
                result = enricher.enrich(effective_request, winner)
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
                context_days=max(effective_request.lookback_days,7) if enricher.name=="tavily" and context.provider=="tavily" else effective_request.lookback_days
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
    for enricher in enrichers:
        statuses.setdefault(enricher.name,enricher.status if enricher.status!="pending" else
            "skipped_rich_context" if enricher.diagnostics.get("skipped_rich_context") else "skipped")
    return winners, {"provider_details": {p.name:p.diagnostics for p in [*providers,*enrichers]},
        "excluded_samples":samples,"providers": statuses, "candidates": counts, "excluded": excluded,
        "quotas_remaining": {p.name: p.quota.remaining for p in providers},
        "fill_summary":fill_summary(winners,request.num_stories),"fill_attempts":attempts,"extract_attempts":extraction_calls,"requested_stories": request.num_stories, "returned_stories": len(winners),
        "attributions": ["https://worldnewsapi.com"] if any("world_news" in (a.providers or [a.provider]) for w in winners for a in w.articles) or any(w.context_sources and any(c["provider"]=="world_news" for c in w.context_sources) for w in winners) else [],
        "word_budget": word_budget(request.target_minutes, len(winners), request.num_stories)}
