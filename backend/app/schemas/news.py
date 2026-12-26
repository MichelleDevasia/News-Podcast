"""
Pydantic schemas for News and Podcast API endpoints.
Validates input constraints, supported languages/categories, and formats responses.
"""

from typing import List, Optional, Dict, Literal
from pydantic import BaseModel, Field, field_validator, model_validator


# --- Options Models ---
class OptionItem(BaseModel):
    label: str
    code: str

class AccentItem(BaseModel):
    label: str
    tld: str

class CountryItem(BaseModel):
    code: Literal["IN"] = "IN"
    name: str = "India"

class StateUTItem(BaseModel):
    code: str
    label: str
    type: Literal["all","state","ut"]
    capital: str
    aliases: List[str]

class DateWindowItem(BaseModel):
    code: str
    label: str
    days: int

class OptionsResponse(BaseModel):
    states_uts: List[StateUTItem]
    date_windows: List[DateWindowItem]
    categories: List[str]
    countries: List[CountryItem]
    languages: List[OptionItem]
    accents: List[AccentItem]


# --- News Models ---
class NewsRequest(BaseModel):
    @field_validator("country",mode="before")
    @classmethod
    def lowercase_country(cls,value):
        if not isinstance(value,str) or value.strip().upper()!="IN":
            raise ValueError("India-only briefing: select India (IN) or reload the page")
        return "IN"

    @field_validator("region_keywords")
    @classmethod
    def validate_regions(cls, values):
        if any(not v.strip() or len(v)>100 for v in values):
            raise ValueError("Region keywords must contain 1-100 characters")
        return [v.strip() for v in values]

    @field_validator("state")
    @classmethod
    def state_code(cls,value):
        from backend.app.core.india import resolve_state
        return resolve_state(value)["code"]

    @field_validator("language")
    @classmethod
    def language_code(cls,value):
        from backend.app.core.constants import AUDIO_LANGUAGES
        if value not in AUDIO_LANGUAGES.values():
            raise ValueError("Unsupported language code: use en, ml, ta, hi or kn")
        return value

    state: str = ""
    city_keyword: str = Field("",max_length=200)
    region_keywords: List[str] = Field(default_factory=list, max_length=8)
    lookback_days: Optional[int] = Field(None, ge=1, le=30)
    target_minutes: int = Field(5, ge=1, le=30)
    categories: Optional[List[str]] = Field(None,min_length=1,max_length=24)
    date_window: Literal['today','24h','48h','72h','7d','14d','30d'] = '48h'
    country: Literal["IN"] = Field(
        default="IN",
        description="India-only country code IN"
    )
    category: str = Field(
        default="General",
        description="News category name matching CUSTOM_CATEGORIES"
    )
    query: Optional[str] = Field(
        default="",
        max_length=200,
        description="Optional keyword search string"
    )
    max_articles: int = Field(
        default=5,
        ge=1,
        le=50,
        description="Maximum articles to return (between 1 and 50)"
    )
    language: str = Field(
        default="en",
        description="Output language code ('en', 'ml', 'ta', 'hi', 'kn')"
    )
    strict_country: Literal[True] = Field(
        default=True,
        description="Strictly match the specified country"
    )
    strict_category: Literal[True] = Field(
        default=True,
        description="Strictly filter by category keywords"
    )
    auto_translate: bool = Field(
        default=True,
        description="Translate titles and summaries to the target language"
    )


class Provenance(BaseModel):
    match_scope: Literal["exact","expanded_window","india_fallback","india_top_news_fallback"] = "exact"
    match_reason: str = ""
    effective_lookback_days: int = 2
    cluster_id: str = ""
    rank: int = 0
    original_title: str = ""
    translated_title: Optional[str] = None
    providers: List[str] = Field(default_factory=list)
    domains: List[str] = Field(default_factory=list)
    published_at: str = ""
    source_name: str = ""
    context_characters: int = 0
    enriched_context: List[str] = Field(default_factory=list)
    context_sources: List[dict] = Field(default_factory=list)
    coverage: List[dict] = Field(default_factory=list)
    translation_status: str

class ArticleItem(Provenance):
    title: str
    summary: str
    link: str
    country: str
    source_id: str
    pub_date: str
    score: float
    sentiment: str


class MiniArticleItem(Provenance):
    title: str
    link: str
    source_id: str
    pub_date: str
    score: float
    sentiment: str


class SentimentSummary(BaseModel):
    positive: int
    neutral: int
    negative: int


class FillSummary(BaseModel):
    requested: int
    returned: int
    shortfall: int
    exact: int
    expanded_window: int
    india_fallback: int
    india_top_news_fallback: int
    tiers_used: List[Literal["exact","expanded_window","india_fallback","india_top_news_fallback"]]

class PipelineStoryMeta(BaseModel):
    match_scope: Literal["exact","expanded_window","india_fallback","india_top_news_fallback"]
    match_reason: str
    effective_lookback_days: int
    cluster_id: str
    rank: int
    headline: str
    url: str
    context_characters: int
    domains: List[str]
    providers: List[str]
    score: float
    published_at: str
    source_name: str

class PipelineMeta(BaseModel):
    fill_attempts: List[dict] = Field(default_factory=list)
    excluded_count_basis: Literal["validation_attempts"] = "validation_attempts"
    fill_summary: FillSummary
    pipeline: Literal["multi_provider"] = "multi_provider"
    providers: Dict[str,str]
    candidates: Dict[str,int]
    excluded: Dict[str,int]
    requested_stories: int
    returned_stories: int
    stories: List[PipelineStoryMeta]
    attributions: List[str]
    word_budget: dict
    cache_policy: dict
    warnings: List[str]

class NewsResponse(BaseModel):
    pipeline_meta: PipelineMeta
    stories: List[ArticleItem | MiniArticleItem]
    diagnostics: dict
    status: str
    source: str
    category: str
    country: Literal["IN"]
    language: str
    total_main: int
    total_mini: int
    main_articles: List[ArticleItem]
    mini_articles: List[MiniArticleItem]
    sentiment_summary: SentimentSummary


# --- Podcast Models ---
class StoryIdentity(BaseModel):
    match_scope: Literal["exact","expanded_window","india_fallback","india_top_news_fallback"] = "exact"
    match_reason: str = ""
    url: str = ""
    headline: str = ""
    cluster_id: str = ""
    link: str = ""
    source_name: str = ""
    published_at: str = ""
    providers: List[str] = Field(default_factory=list)
    domains: List[str] = Field(default_factory=list)

class ArticlePayload(StoryIdentity):
    enriched_context: List[str] = Field(default_factory=list)
    title: str = Field(..., min_length=1, max_length=500)
    summary: Optional[str] = Field(default="", max_length=2500)


class MiniArticlePayload(StoryIdentity):
    enriched_context: List[str] = Field(default_factory=list)
    title: str = Field(..., min_length=1, max_length=500)


class PodcastRequest(BaseModel):
    target_minutes: Optional[int] = Field(None,ge=1,le=30)

    @model_validator(mode="after")
    def matching_duration(self):
        if self.target_minutes is not None and hasattr(self,"minutes"):
            if "minutes" in self.model_fields_set and self.minutes!=self.target_minutes:
                raise ValueError("minutes and target_minutes must match")
            self.minutes=self.target_minutes
        return self

    category: str = Field(
        default="General",
        max_length=100,
        description="Category name for podcast intro and title"
    )
    language: str = Field(
        default="en",
        description="Audio language code ('en', 'ml', 'ta', 'hi', 'kn')"
    )
    accent: str = Field(
        default="com",
        description="Accent TLD for English voice modulation ('com', 'co.in', 'co.uk', 'ca', 'com.au')"
    )
    main_articles: List[ArticlePayload] = Field(
        default_factory=list,
        max_length=50,
        description="Main featured stories with summaries"
    )
    mini_articles: List[MiniArticlePayload] = Field(
        default_factory=list,
        max_length=20,
        description="Quick bullet updates without summaries"
    )
