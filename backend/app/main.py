"""
FastAPI application for the News Podcast backend.
Provides endpoints for configuration options, news retrieval & ranking, and podcast audio generation.
"""

import logging
from typing import Dict, List, Any

from backend.app.core.settings import settings
from fastapi import FastAPI, HTTPException, status
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import StreamingResponse

from backend.app.core.constants import (
    CUSTOM_CATEGORIES,
    COUNTRIES,
    AUDIO_LANGUAGES,
    ACCENTS,
    INDIA_STATES_AND_UTS, DATE_WINDOWS,
)
from backend.app.schemas.news import (
    OptionItem, CountryItem,
    AccentItem,
    OptionsResponse,
    NewsRequest,
    NewsResponse,
    ArticleItem,
    MiniArticleItem,
    SentimentSummary,
    PodcastRequest,
)
from backend.app.services.nlp_service import (
    translate_to_target_lang,
    get_news_sentiment,
)
from backend.app.services.audio_service import (
    build_podcast_segments,
    generate_dual_host_audio,
)

logger = logging.getLogger(__name__)

from backend.app.core.runtime import lifespan, observe, record

app = FastAPI(
    lifespan=lifespan,
    title="News Podcast API",
    description="Backend REST API powering personalized news briefs and dual-host podcast audio generation.",
    version="0.1.0"
)

app.middleware("http")(observe)

app.add_middleware(
    CORSMiddleware,
    allow_origins=list(settings.frontend_origins),
    allow_credentials=False,
    allow_methods=["*"],
    allow_headers=["*"],
)


def get_newsdata_api_key() -> str:
    """
    Returns the NewsData.io API key from environment configuration.
    """
    return settings.newsdata_api_key if settings.newsdata_enabled else ""


@app.get("/api/health", tags=["System"])
def health_check():
    """
    Health check endpoint returning the status of the backend API.
    """
    return {
        "status": "healthy",
        "service": "news-podcast-backend",
        "version": "0.1.0"
    }


@app.get("/", tags=["System"])
def root():
    """
    Root endpoint directing users to the API documentation.
    """
    return {
        "message": "News Podcast API is running. Visit /docs for interactive Swagger API documentation."
    }


@app.get("/api/options", response_model=OptionsResponse, tags=["Configuration"])
def get_options():
    """
    Returns available news categories, supported countries, audio languages, and narrator accents.
    Preserves exact option values and labels from the application constants.
    """
    categories = list(CUSTOM_CATEGORIES.keys())

    countries = [
        CountryItem(name=label, code=code)
        for label, code in COUNTRIES.items()
    ]

    languages = [
        OptionItem(label=label, code=code)
        for label, code in AUDIO_LANGUAGES.items()
    ]

    accents = [
        AccentItem(label=label, tld=tld)
        for label, tld in ACCENTS.items()
    ]

    return OptionsResponse(
        categories=categories,
        states_uts=INDIA_STATES_AND_UTS,date_windows=DATE_WINDOWS,
        countries=countries,
        languages=languages,
        accents=accents
    )


@app.post("/api/news", response_model=NewsResponse, tags=["News"])
def get_news(request: NewsRequest):
    """Use the unified pipeline only; preserve its winner order and source context."""
    from backend.app.news_pipeline.models import BriefingRequest
    from backend.app.news_pipeline.compat import fetch_for_ui, pipeline_meta, public_diagnostics
    from backend.app.core.constants import ISO_COUNTRY_CODES
    import re
    try:
        category=BriefingRequest.category_name(request.category)
        categories=BriefingRequest.category_names(request.categories or [category])
    except ValueError:
        raise HTTPException(422,"Unsupported category") from None
    if request.country!="IN":
        raise HTTPException(422,"Unsupported country code")
    if not re.fullmatch(r"[a-z]{2}",request.language):
        raise HTTPException(422,"Unsupported language code")
    # Primary genre and category list must agree for every provider's native enum.
    category=categories[0]
    if len(categories)>1 and any(CUSTOM_CATEGORIES[c].get("match_all") for c in categories):
        raise HTTPException(422,"All Categories cannot be combined with individual categories")
    request=request.model_copy(update={"category":category,"categories":categories})
    raw_articles,diagnostics=fetch_for_ui(request)
    processed_main,processed_mini,ordered=[],[],[]
    failed=0
    from backend.app.services.nlp_service import summarize_text_concise
    for index,article in enumerate(raw_articles,1):
        title,body=article["title"],article["description"]
        sentiment=get_news_sentiment(title,body)
        summary=summarize_text_concise(title,body,body) if body else ""
        original_summary=summary
        translated_title=None
        status_label="not_requested"
        if request.auto_translate:
            # Discovery already requested the selected language. Keep source
            # headlines canonical, and avoid unnecessary English translation.
            status_label="source_language"
            if request.language!="en":
                try:
                    translated_title=translate_to_target_lang(title,request.language)
                    summary=translate_to_target_lang(summary,request.language)
                    status_label="language_verified"
                except ValueError:
                    failed+=1
                    translated_title=None
                    summary=original_summary
                    status_label="failed"
                    logger.warning("Display translation could not be verified for %s",request.language)
        fields=dict(match_scope=article.get("match_scope","exact"),match_reason=article.get("match_reason",""),
            effective_lookback_days=article.get("effective_lookback_days",request.lookback_days or 2),title=title,original_title=title,translated_title=translated_title,
            link=article["link"],source_id=article["source_id"],pub_date=article["pubDate"],
            score=article["score"],sentiment=sentiment,coverage=article["coverage"],
            translation_status=status_label,enriched_context=article["enriched_context"],
            context_sources=article["context_sources"],cluster_id=article.get("cluster_id",""),
            rank=article.get("rank",index),providers=article.get("providers",sorted({
                p for report in article["coverage"] for p in report.get("providers",[report["provider"]])})),
            domains=article.get("domains",[]),published_at=article.get("published_at",article["pubDate"]),
            source_name=article.get("source_name",article["source_id"]),
            context_characters=sum(map(len,article["enriched_context"])))
        if body:
            item=ArticleItem(**fields,summary=summary,country=", ".join(article["country"]) or "unknown")
            processed_main.append(item)
        else:
            item=MiniArticleItem(**fields)
            processed_mini.append(item)
        ordered.append(item)
    record("translation_failures",failed)
    diagnostics["translation_failures"]=failed
    diagnostics["requested_stories"]=request.max_articles
    diagnostics["returned_stories"]=len(ordered)
    from collections import Counter
    diagnostics["selected_by_provider"]=dict(Counter(p for story in ordered for p in story.providers))
    meta=pipeline_meta(raw_articles,diagnostics)
    public=public_diagnostics(diagnostics)
    if not ordered:
        states=set(diagnostics.get("providers",{}).values())
        unavailable=not bool(states & {"ok","cached"}) or bool(states & {"failed","quota_limited","unauthorized","enrichment_failed"})
        raise HTTPException(503 if unavailable else 404,detail=dict(
            message="No verified articles available for the selected country, region, category and dates. "
                    "Review provider status or try a wider publication window.",
            pipeline_meta=meta,**public))
    providers_used=diagnostics.get("article_providers",[])
    source=providers_used[0] if len(providers_used)==1 else "mixed" if providers_used else "unavailable"
    sentiments=[story.sentiment for story in ordered]
    partial=failed or len(ordered)<request.max_articles or any(
        value not in {"ok","cached","disabled","skipped","skipped_rich_context"} for value in diagnostics.get("providers",{}).values())
    return NewsResponse(status="partial" if partial else "success",diagnostics=public,
        pipeline_meta=meta,stories=ordered,source=source,category=", ".join(categories),
        country=request.country,language=request.language,total_main=len(processed_main),
        total_mini=len(processed_mini),main_articles=processed_main,mini_articles=processed_mini,
        sentiment_summary=SentimentSummary(positive=sentiments.count("Positive"),
            neutral=sentiments.count("Neutral"),negative=sentiments.count("Negative")))


@app.post("/api/podcast", tags=["Podcast"])
def generate_podcast(request: PodcastRequest):
    """
    Generates a dual-host modulated MP3 audio briefing for the supplied articles.
    Returns in-memory audio/mpeg binary stream.
    """
    # 1. Validate Language
    valid_lang_codes = set(AUDIO_LANGUAGES.values())
    if request.language not in valid_lang_codes:
        raise HTTPException(
            status_code=422,
            detail=f"Unsupported audio language '{request.language}'. Must be one of: {list(valid_lang_codes)}"
        )

    # 2. Validate Accent
    valid_accents = set(ACCENTS.values())
    if request.accent not in valid_accents:
        raise HTTPException(
            status_code=422,
            detail=f"Unsupported accent '{request.accent}'. Must be one of: {list(valid_accents)}"
        )

    # 3. Ensure Articles are Provided
    if not request.main_articles and not request.mini_articles:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="At least one article (main or mini) is required to synthesize a podcast."
        )

    # 4. Convert Pydantic payloads to dictionaries for audio_service
    main_dicts = [
        {"title": a.title, "summary": a.summary or ""}
        for a in request.main_articles
    ]
    mini_dicts = [
        {"title": a.title}
        for a in request.mini_articles
    ]

    # 5. Build Script Segments (Host 0 and Host 1 alternation)
    segments = build_podcast_segments(
        main_articles=main_dicts,
        mini_articles=mini_dicts,
        category=request.category,
        audio_lang_code=request.language
    )

    # 6. Synthesize Dual-Host Audio
    audio_buffer = generate_dual_host_audio(
        segments=segments,
        lang_code=request.language,
        accent_tld=request.accent
    )

    if not audio_buffer or len(audio_buffer.getvalue()) == 0:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Failed to synthesize podcast audio. Text-to-speech service may be temporarily unavailable."
        )

    # Safe filename for Content-Disposition
    clean_cat = "".join(c for c in request.category if c.isalnum() or c in ("_", "-")).lower() or "news"
    filename = f"podcast_{clean_cat}_{request.language}.mp3"

    return StreamingResponse(
        audio_buffer,
        media_type="audio/mpeg",
        headers={
            "Content-Disposition": f'inline; filename="{filename}"',
            "Cache-Control": "no-cache"
        }
    )

from backend.app.services.episode_service import router as episode_router
app.include_router(episode_router)

from backend.app.core.readiness import router as readiness_router
app.include_router(readiness_router)

from backend.app.services.episode_jobs import router as episode_jobs_router
app.include_router(episode_jobs_router)

from backend.app.news_pipeline.models import BriefingRequest
from backend.app.news_pipeline.orchestrator import run_pipeline

@app.post("/api/briefing/preview", tags=["News"])
def preview_briefing(request: BriefingRequest):
    clusters, diagnostics = run_pipeline(request)
    return {"clusters": clusters, "diagnostics": diagnostics}

# Audio-only bridge; existing news routes, options and provider pipeline are unchanged.
from backend.app.services.audio_studio_jobs import router as audio_studio_router
app.include_router(audio_studio_router)
