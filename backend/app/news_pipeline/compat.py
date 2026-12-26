from backend.app.news_pipeline.models import BriefingRequest
from backend.app.news_pipeline.orchestrator import run_pipeline

def legacy_request(request):
    window = request.date_window
    return BriefingRequest(country=request.country, category=request.category, categories=request.categories or [],
        language=request.language, region_keywords=request.region_keywords,
        lookback_days=request.lookback_days or {"today":1,"24h":1,"7d":7,"30d":30}[window],
        num_stories=request.max_articles, target_minutes=request.target_minutes,
        query=request.query or "", today=window=="today")

def fetch_for_ui(request):
    clusters, diagnostics = run_pipeline(legacy_request(request))
    articles = []
    for cluster in clusters:
        lead = cluster.articles[0]
        coverage = [dict(title=a.title, summary=a.snippet, publisher=a.source_name, url=a.url,
            original_url=a.raw_metadata.get("original_url",a.url), published=a.published_at.isoformat(),
            provider=a.provider, providers=a.providers or [a.provider], countries=a.raw_metadata.get("verified_countries",[]), region_match=a.raw_metadata.get("region_match"),
            feed_region=a.raw_metadata.get("feed_region"),geo_match=a.raw_metadata.get("geo_match","unknown"),geography_confidence=a.raw_metadata.get("geography_confidence","text_evidence")) for a in cluster.articles]
        articles.append(dict(title=cluster.headline, description=lead.snippet or lead.full_text,
            source_id=lead.source_name, pubDate=lead.published_at.isoformat(), link=lead.url,
            country=lead.raw_metadata.get("verified_countries",[]),
            coverage=coverage, score=cluster.breakthrough_score,
            enriched_context=cluster.enriched_context, context_sources=cluster.context_sources))
    diagnostics["article_providers"] = sorted({p for a in articles for r in a["coverage"] for p in r["providers"]})
    diagnostics["freshness_notice"] = "Story ranking measures coverage and freshness. It does not independently verify facts."
    if any(p in diagnostics["article_providers"] for p in ("gnews","newsdata")):
        diagnostics["freshness_notice"] += " Legacy free API articles may be delayed."
    return articles, diagnostics
