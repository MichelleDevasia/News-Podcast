"""Shared request and canonical article contracts."""
from datetime import datetime
from typing import Literal
from pydantic import BaseModel, Field, field_validator, model_validator
from backend.app.core.constants import COUNTRIES, CUSTOM_CATEGORIES, AUDIO_LANGUAGES

CATEGORY_ALIASES = {
    "entertainment": "Entertainment & Cinema", "technology": "Technology & Software",
    "sports": "Sports & Athletics", "politics": "Politics & Governance",
    "business": "Business & Corporate", "health": "Health & Medicine",
    "science": "Science & Space Exploration", "general": "General",
}
COUNTRY_NAMES = {code: label.split(" (")[0] for label, code in COUNTRIES.items()}

class BriefingRequest(BaseModel):
    country: Literal["IN"] = "IN"
    country_name: str = ""
    state: str = ""
    city_keyword: str = Field("",max_length=200)
    region_keywords: list[str] = Field(default_factory=list, max_length=8)
    category: str = "General"
    categories: list[str] = Field(default_factory=list, max_length=24)
    language: str = Field("en",pattern=r"^[a-z]{2}$")
    lookback_days: int = Field(2, ge=1, le=30)
    num_stories: int = Field(5, ge=1, le=50)
    target_minutes: int = Field(5, ge=1, le=30)
    query: str = Field("", max_length=200)
    today: bool = False
    strict_country: Literal[True] = True
    strict_category: Literal[True] = True

    @field_validator("country",mode="before")
    @classmethod
    def country_code(cls, value):
        if not isinstance(value,str) or value.strip().upper()!="IN":
            raise ValueError("India-only briefing: country must be IN")
        return "IN"

    @field_validator("state")
    @classmethod
    def state_code(cls,value):
        from backend.app.core.india import resolve_state
        return resolve_state(value)["code"]

    @field_validator("language")
    @classmethod
    def language_code(cls,value):
        if value not in AUDIO_LANGUAGES.values():
            raise ValueError("Use en, ml, ta, hi or kn")
        return value

    @model_validator(mode="after")
    def consistent_topics(self):
        if self.categories:
            if len(self.categories)>1 and any(CUSTOM_CATEGORIES[t].get("match_all") for t in self.categories):
                raise ValueError("All Categories cannot be combined with individual categories")
            self.category=self.categories[0]
            if self.categories==[self.category]:
                self.categories=[]
        return self

    @field_validator("category")
    @classmethod
    def category_name(cls, value):
        value = CATEGORY_ALIASES.get(value.lower(), value)
        if value not in CUSTOM_CATEGORIES:
            raise ValueError("Unsupported category")
        return value

    @field_validator("categories")
    @classmethod
    def category_names(cls, values):
        return [cls.category_name(value) for value in values]

    @field_validator("region_keywords")
    @classmethod
    def regions(cls, values):
        if any(not value.strip() or len(value) > 100 for value in values):
            raise ValueError("Region keywords must contain 1-100 characters")
        return [value.strip() for value in values]

    def topics(self):
        return self.categories or [self.category]

    def genre(self):
        return CUSTOM_CATEGORIES[self.category]["api_category"] or self.category.split(" &")[0].lower()

    def search_text(self):
        return " ".join([COUNTRY_NAMES.get(self.country,self.country_name or self.country.upper()), *self.region_keywords, self.genre(), self.query]).strip()

class CanonicalArticle(BaseModel):
    title: str
    url: str
    source_name: str
    source_domain: str
    published_at: datetime
    snippet: str = ""
    full_text: str = ""
    match_scope: Literal["exact","expanded_window","india_fallback","india_top_news_fallback"] = "exact"
    match_reason: str = ""
    provider: str
    providers: list[str] = Field(default_factory=list)
    external_cluster_id: str | None = None
    raw_metadata: dict = Field(default_factory=dict)

class StoryCluster(BaseModel):
    effective_lookback_days: int = 2
    match_scope: Literal["exact","expanded_window","india_fallback","india_top_news_fallback"] = "exact"
    match_reason: str = ""
    cluster_id: str
    headline: str
    articles: list[CanonicalArticle]
    unique_domains: set[str]
    provider_count: int
    providers: list[str] = Field(default_factory=list)
    latest_published_at: datetime
    breakthrough_score: float = 0
    enriched_context: list[str] = Field(default_factory=list)
    context_sources: list[dict] = Field(default_factory=list)

class EnrichedStory(StoryCluster):
    pass

class ContextEvidence(CanonicalArticle):
    # Search context without a date may support a selected, dated report, but can
    # never become a discovery candidate or establish the event's publication date.
    published_at: datetime | None = None
