"""Lossless UI adapter over the same pipeline request and ordered winners as CLI."""
from backend.app.news_pipeline.models import BriefingRequest
from backend.app.news_pipeline.orchestrator import run_pipeline
from backend.app.news_pipeline.cluster_rank import representative
from backend.app.news_pipeline.cache import discovery_cache, enrichment_cache
from backend.app.news_pipeline.script_budget import word_budget
from backend.app.core.india import DATE_WINDOW_DAYS

def legacy_request(request):
    window=request.date_window
    categories=[BriefingRequest.category_name(c) for c in request.categories or []]
    category=categories[0] if categories else BriefingRequest.category_name(request.category)
    # One category has one canonical representation for CLI/cache/request parity.
    if categories==[category]:
        categories=[]
    return BriefingRequest(country=request.country,state=request.state,city_keyword=request.city_keyword.strip(),category=category,
        categories=categories,language=request.language,
        region_keywords=request.region_keywords,
        lookback_days=request.lookback_days or DATE_WINDOW_DAYS[window],
        num_stories=request.max_articles,target_minutes=request.target_minutes,
        query=(request.query or "").strip(),today=window=="today",
        strict_country=request.strict_country,strict_category=request.strict_category)

def fetch_for_ui(request):
    canonical=legacy_request(request)
    clusters,diagnostics=run_pipeline(canonical)
    return adapt_clusters(canonical,clusters,diagnostics)

def adapt_clusters(canonical,clusters,diagnostics):
    articles=[]
    for rank,cluster in enumerate(clusters,1):
        # Match the pipeline representative policy even for cached/older clusters.
        lead=representative(cluster.articles)
        providers=cluster.providers or sorted({p for a in cluster.articles for p in (a.providers or [a.provider])})
        context=list(cluster.enriched_context)
        coverage=[dict(title=a.title,summary=a.snippet,publisher=a.source_name,url=a.url,
            original_url=a.raw_metadata.get("original_url",a.url),published=a.published_at.isoformat(),
            match_scope=cluster.match_scope,match_reason=cluster.match_reason,provider=a.provider,providers=a.providers or [a.provider],
            countries=a.raw_metadata.get("verified_countries",[]),
            region_match=a.raw_metadata.get("region_match"),feed_region=a.raw_metadata.get("feed_region"),
            geo_match=a.raw_metadata.get("geo_match","unknown"),
            geography_confidence=a.raw_metadata.get("geography_confidence","unknown"))
            for a in cluster.articles]
        articles.append(dict(match_scope=cluster.match_scope,match_reason=cluster.match_reason,
            effective_lookback_days=cluster.effective_lookback_days,title=cluster.headline,
            description="\n".join(context) or lead.full_text or lead.snippet,
            source_id=lead.source_name,pubDate=lead.published_at.isoformat(),link=lead.url,
            country=lead.raw_metadata.get("verified_countries",[]),coverage=coverage,
            score=cluster.breakthrough_score,enriched_context=context,
            context_sources=cluster.context_sources,cluster_id=cluster.cluster_id,rank=rank,
            providers=providers,domains=sorted(cluster.unique_domains),
            published_at=lead.published_at.isoformat(),source_name=lead.source_name,
            context_characters=sum(map(len,context))))
    diagnostics["article_providers"]=sorted({p for article in articles for p in article["providers"]})
    diagnostics["requested_stories"]=canonical.num_stories
    diagnostics["returned_stories"]=len(articles)
    diagnostics["word_budget"]=diagnostics.get("word_budget") or word_budget(canonical.target_minutes,len(articles),canonical.num_stories)
    diagnostics["freshness_notice"]="Ranking measures coverage and freshness; it does not independently verify facts."
    return articles,diagnostics

def pipeline_meta(articles,diagnostics):
    """Public allowlist. Never return transport bodies, headers or provider configuration."""
    statuses=diagnostics.get("providers",{})
    warnings=[]
    if not articles:
        warnings.append("No verified stories matched this request.")
    requested=diagnostics.get("requested_stories",len(articles))
    if len(articles)<requested:
        warnings.append(f"Returned {len(articles)} verified stories out of {requested} requested.")
    unavailable=[name for name,state in statuses.items() if state not in {"ok","cached","disabled","skipped","skipped_rich_context"}]
    if unavailable:
        warnings.append("Unavailable or skipped providers: "+", ".join(unavailable)+".")
    cached=[name for name,state in statuses.items() if state=="cached"]
    if cached:
        warnings.append("Unexpired cached results used for: "+", ".join(cached)+". Dates are revalidated; expired cache entries are never reused.")
    legacy=sorted({p for a in articles for p in a.get("providers",[]) if p in {"gnews","newsdata"}})
    if legacy:
        warnings.append("Explicitly enabled legacy providers contributed: "+", ".join(legacy)+". Free-tier articles may be delayed.")
    if diagnostics.get("translation_failures"):
        warnings.append("Some display translations could not be verified; original source text is retained and marked failed.")
    from collections import Counter
    from backend.app.news_pipeline.fill import SCOPES
    tally=Counter(a.get("match_scope","exact") for a in articles)
    fill=diagnostics.get("fill_summary") or dict(requested=requested,returned=len(articles),
        shortfall=max(0,requested-len(articles)),**{scope:tally[scope] for scope in SCOPES},
        tiers_used=[scope for scope in SCOPES if tally[scope]])
    return dict(pipeline="multi_provider",fill_summary=fill,fill_attempts=diagnostics.get("fill_attempts",[]),
        excluded_count_basis="validation_attempts",providers=statuses,candidates=diagnostics.get("candidates",{}),
        excluded=diagnostics.get("excluded",{}),requested_stories=requested,returned_stories=len(articles),
        stories=[dict(match_scope=a.get("match_scope","exact"),match_reason=a.get("match_reason",""),
            effective_lookback_days=a.get("effective_lookback_days",2),cluster_id=a.get("cluster_id",""),rank=a.get("rank",i),headline=a["title"],
            url=a["link"],context_characters=sum(map(len,a.get("enriched_context",[]))),
            domains=a.get("domains",[]),providers=a.get("providers",[]),score=a["score"],
            published_at=a.get("published_at",a["pubDate"]),source_name=a["source_id"])
            for i,a in enumerate(articles,1)],
        attributions=diagnostics.get("attributions",[]),word_budget=diagnostics.get("word_budget",{}),
        cache_policy=dict(discovery_ttl_seconds=discovery_cache.ttl,
            enrichment_ttl_seconds=enrichment_cache.ttl,expired_entries_reused=False),warnings=warnings)

def public_diagnostics(diagnostics):
    names=("providers","candidates","excluded","requested_stories","returned_stories","attributions",
           "fill_summary","fill_attempts","word_budget","translation_failures","selected_by_provider","freshness_notice","quotas_remaining")
    return {name:diagnostics[name] for name in names if name in diagnostics}
