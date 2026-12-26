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
)
from backend.app.schemas.news import (
    OptionItem,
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
        OptionItem(label=label, code=code)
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
        countries=countries,
        languages=languages,
        accents=accents
    )


@app.post("/api/news", response_model=NewsResponse, tags=["News"])
def get_news(request: NewsRequest):
    """
    Retrieves, deduplicates, scores, and optionally translates news articles matching user criteria.
    Falls back gracefully to Google News RSS if NewsData.io credentials are unavailable or return empty/error states.
    """
    # 1. Validate Category
    categories = request.categories or [request.category]
    if any(c not in CUSTOM_CATEGORIES for c in categories):
        raise HTTPException(
            status_code=422,
            detail=f"Unsupported category '{request.category}'. Must be one of: {list(CUSTOM_CATEGORIES.keys())}"
        )

    # 2. Validate Country
    from backend.app.core.constants import ISO_COUNTRY_CODES
    valid_country_codes = ISO_COUNTRY_CODES | {"worldwide"}
    if request.country not in valid_country_codes:
        raise HTTPException(
            status_code=422,
            detail=f"Unsupported country code '{request.country}'. Must be one of: {list(valid_country_codes)}"
        )

    # 3. Validate Language
    import re
    if not re.fullmatch(r"[a-z]{2}",request.language):
        raise HTTPException(
            status_code=422,
            detail=f"Unsupported language code '{request.language}'. Use a two-letter ISO language code."
        )

    from backend.app.news_pipeline.compat import fetch_for_ui
    raw_articles, diagnostics = fetch_for_ui(request)
    providers_used = diagnostics["article_providers"]
    source_used = providers_used[0] if len(providers_used)==1 else "mixed" if providers_used else "unavailable"
    final_main = [a for a in raw_articles if a["description"]]
    final_mini = [a for a in raw_articles if not a["description"]]

    processed_main, processed_mini = [], []
    failed = 0
    from backend.app.services.nlp_service import summarize_text_concise
    for article in sorted(final_main + final_mini,key=lambda a:a["score"],reverse=True):
        if len(processed_main)+len(processed_mini) >= request.max_articles:
            break
        title, body = article["title"], article["description"]
        sentiment = get_news_sentiment(title,body)
        summary = summarize_text_concise(title,body,body) if body else ""
        status_label = "not_requested"
        if request.auto_translate:
            try:
                title = translate_to_target_lang(title,request.language)
                summary = translate_to_target_lang(summary,request.language)
                status_label = "language_verified"
            except ValueError:
                failed += 1
                logger.warning("Rejected article translation for %s",request.language)
                continue
        fields = dict(title=title,link=article["link"],source_id=article["source_id"],
            pub_date=article["pubDate"],score=article["score"],sentiment=sentiment,
            coverage=article["coverage"],translation_status=status_label,
            enriched_context=article["enriched_context"],context_sources=article["context_sources"])
        if body:
            processed_main.append(ArticleItem(**fields,summary=summary,country=", ".join(article["country"]) or "unknown"))
        else:
            processed_mini.append(MiniArticleItem(**fields))
    record("translation_failures",failed)
    diagnostics["translation_failures"] = failed
    from collections import Counter
    diagnostics["selected_by_provider"]=dict(Counter(provider for story in processed_main+processed_mini
        for provider in {r["provider"] for r in story.coverage}))
    if not processed_main and not processed_mini:
        unavailable = failed or not any(v in {"ok","cached"} for v in diagnostics["providers"].values()) or bool({"failed","quota_limited","unauthorized","enrichment_failed"}.intersection(diagnostics["providers"].values()))
        raise HTTPException(503 if unavailable else 404,detail=dict(message=("The news providers returned no stories matching the selected country, category and dates. Try a wider publication window. "+("Some stories had no verifiable event location. " if diagnostics.get("excluded",{}).get("unverified_geography") else "")+"See provider status for availability."),**diagnostics))

    # 8. Compute Sentiment Profile
    all_sentiments = [a.sentiment for a in processed_main] + [a.sentiment for a in processed_mini]
    sentiment_summary = SentimentSummary(
        positive=all_sentiments.count("Positive"),
        neutral=all_sentiments.count("Neutral"),
        negative=all_sentiments.count("Negative")
    )

    return NewsResponse(
        status="partial" if failed or bool({"failed","quota_limited","unauthorized","enrichment_failed"}.intersection(diagnostics["providers"].values())) else "success",
        diagnostics=diagnostics,
        source=source_used,
        category=", ".join(categories),
        country=request.country,
        language=request.language,
        total_main=len(processed_main),
        total_mini=len(processed_mini),
        main_articles=processed_main,
        mini_articles=processed_mini,
        sentiment_summary=sentiment_summary
    )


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

from backend.app.news_pipeline.models import BriefingRequest
from backend.app.news_pipeline.orchestrator import run_pipeline

@app.post("/api/briefing/preview", tags=["News"])
def preview_briefing(request: BriefingRequest):
    clusters, diagnostics = run_pipeline(request)
    return {"clusters": clusters, "diagnostics": diagnostics}
