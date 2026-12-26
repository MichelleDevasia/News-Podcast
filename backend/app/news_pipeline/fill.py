"""Deterministic progressive search and deduplicated, tier-preserving selection."""
from collections import Counter
from backend.app.core.india import scope_regions,resolve_state
from backend.app.news_pipeline.cluster_rank import (
    diverse_selection,same_event,unique_reports,representative)

SCOPES=("exact","expanded_window","india_fallback","india_top_news_fallback")

def requests_for_fill(request):
    yield "exact",request
    for days in (2,4,7,14):
        if days>request.lookback_days:
            yield "expanded_window",request.model_copy(update={"lookback_days":days,"today":False})
    if scope_regions(request) or request.city_keyword:
        for days in (7,14):
            yield "india_fallback",request.model_copy(update={
                "state":"","region_keywords":[],"city_keyword":"","lookback_days":days,"today":False})
    yield "india_top_news_fallback",request.model_copy(update={
        "state":"","region_keywords":[],"city_keyword":"","query":"",
        "category":"General","categories":[],"lookback_days":7,"today":False})

def reason_for(scope,request):
    region=resolve_state(request.state)["label"] if request.state else " / ".join(request.region_keywords) or "All India"
    if request.city_keyword:
        region+=" / "+request.city_keyword
    if scope=="india_top_news_fallback":
        return "All India ? Top news fallback"
    category=" / ".join(request.topics())
    if scope=="india_fallback":
        return "All India ? "+category
    if scope=="expanded_window":
        return region+" ? expanded to "+str(request.lookback_days)+"d"
    period=str(request.lookback_days*24)+"h" if request.lookback_days<=3 else str(request.lookback_days)+"d"
    if request.today:
        period="Today (UTC)"
    return region+" ? "+category+" ? "+period

def same_cluster(left,right,request):
    return any(a.url==b.url or same_event(a,b,scope_regions(request))
               for a in left.articles for b in right.articles)

def available_clusters(candidates,selected,request):
    return [c for c in candidates if not any(same_cluster(c,s,request) for s in selected)]

def select_append(selected,candidates,scope,request,total,winning_requests):
    # Preserve the selected tier's position, headline, score, ID and scope.
    # Later corroboration may improve direct-link coverage and source text.
    for candidate in candidates:
        previous=next((s for s in selected if same_cluster(candidate,s,request)),None)
        if previous:
            reports=unique_reports(previous.articles+candidate.articles)
            lead=representative(reports)
            previous.articles=[lead]+[a for a in reports if a is not lead]
            previous.providers=sorted({p for a in reports for p in (a.providers or [a.provider])})
            previous.provider_count=len(previous.providers)
            domains={a.source_domain for a in reports if a.source_domain not in {"news.google.com","google.com"}}
            previous.unique_domains=domains or {a.source_domain for a in reports}
    novel=available_clusters(candidates,selected,request)
    for candidate in diverse_selection(novel,len(novel)):
        if len(selected)>=total:
            break
        if any(same_cluster(candidate,s,request) for s in selected):
            continue
        candidate.match_scope=scope
        candidate.match_reason=reason_for(scope,request)
        candidate.effective_lookback_days=request.lookback_days
        for article in candidate.articles:
            article.match_scope=scope
            article.match_reason=candidate.match_reason
            article.raw_metadata.update(match_scope=scope,match_reason=candidate.match_reason)
        selected.append(candidate)
        winning_requests[candidate.cluster_id]=request
    # Corroborating articles inherit the selected event's earliest eligible tier.
    for candidate in selected:
        for article in candidate.articles:
            article.match_scope=candidate.match_scope
            article.match_reason=candidate.match_reason

def fill_summary(clusters,requested):
    counts=Counter(cluster.match_scope for cluster in clusters)
    return dict(requested=requested,returned=len(clusters),shortfall=max(0,requested-len(clusters)),
                **{scope:counts[scope] for scope in SCOPES},
                tiers_used=[scope for scope in SCOPES if counts[scope]])
