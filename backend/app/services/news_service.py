"""Provider adapters and shared evidence-based story selection."""
from datetime import datetime, timedelta, timezone
from email.utils import parsedate_to_datetime
from html import unescape
import logging
from functools import lru_cache
import re
import urllib.parse
import xml.etree.ElementTree as ET
from typing import Any, Dict, List, Optional
import requests
from backend.app.core.constants import CUSTOM_CATEGORIES, TRUSTED_SOURCE_SUBSTRINGS, SYNDICATION_PATH_SEGMENTS, COUNTRY_GEOGRAPHY, COUNTRY_SCOPED_PROVIDERS, DATE_WINDOW_DAYS, INDIA_AMBIGUOUS_ALIASES
from backend.app.services.geography import strip_attribution
from backend.app.services.nlp_service import is_similar_to_existing

UTC = timezone.utc
LOG = logging.getLogger(__name__)
EDITIONS = {"in": "en"}
PLACES = COUNTRY_GEOGRAPHY

AMBIGUOUS = set("board player match space mission release trend story update app trial safety building relationship market".split())

def clean(value):
    value = unescape(str(value or ""))
    return " ".join(unescape(re.sub(r"<[^>]*>", " ", value)).split())

def valid_url(value):
    try:
        url = urllib.parse.urlsplit((value or "").strip())
        if url.scheme in ("http","https") and url.hostname and not url.username and not re.search(r"\s",url.netloc):
            return url._replace(fragment="").geturl()
    except (ValueError, AttributeError):
        pass
    return ""

def parse_date(value):
    try:
        try:
            result = datetime.fromisoformat(value.replace("Z","+00:00"))
        except ValueError:
            result = parsedate_to_datetime(value)
        return (result if result.tzinfo else result.replace(tzinfo=UTC)).astimezone(UTC)
    except (TypeError, ValueError, AttributeError, OverflowError):
        return None

@lru_cache(maxsize=4096)
def _term_pattern(term):
    return re.compile(r"(?<!\w)"+re.escape(term)+r"(?!\w)",re.I)

def matches(term,text):
    return bool(_term_pattern(term).search(text))

def calculate_article_score(article,user_query,cat_keywords):
    title = article["title"]
    body = article.get("description") or ""
    score = 2 * bool(article.get("country")) + 2 * bool(body)
    score += 3 * (article.get("source_id","").lower() in TRUSTED_SOURCE_SUBSTRINGS)
    if user_query:
        score += 20 if matches(user_query,title) else 7 if matches(user_query,body) else 0
    score += min(20,sum(10 if matches(k,title) else 4 if matches(k,body) else 0 for k in cat_keywords))
    date = parse_date(article.get("pubDate"))
    if date:
        hours = (datetime.now(UTC)-date).total_seconds()/3600
        score += 30/(1+max(0,hours)/12)
    return round(score,2)

def fetch_google_news(query_text,country_code,lang_code="en"):
    country_code = str(country_code).lower()
    if country_code not in EDITIONS:
        raise ValueError("Only the India RSS edition is supported")
    region = country_code
    language = lang_code
    response = requests.get("https://news.google.com/rss/search", params={
        "q":query_text,"hl":language,"gl":region.upper(),"ceid":region.upper()+":"+language
    },timeout=10)
    response.raise_for_status()
    articles = []
    for item in ET.fromstring(response.content).findall(".//item"):
        title = clean(item.findtext("title"))
        publisher = clean(item.findtext("source"))
        if publisher and title.endswith(" - "+publisher):
            title = title[:-len(publisher)-3]
        articles.append(dict(title=title, description=item.findtext("description"),
            source_id=publisher or "Unknown", link=item.findtext("link"),
            pubDate=item.findtext("pubDate"),feed_region=region))
    return articles

def fetch_newsdata(
    api_key: str,
    category: str = "General",
    query: Optional[str] = None,
    country_code: str = "worldwide",
    max_articles: int = 20,
    language: str = "en"
) -> Dict[str, Any]:
    """
    Fetches articles from NewsData.io API with automatic pagination up to max_articles.
    Returns standard dictionary with 'status' and 'results'.
    Raises RuntimeError on API errors or request exceptions.
    """
    if not api_key or not api_key.strip():
        raise ValueError("NewsData.io API key is required.")

    cat_info = CUSTOM_CATEGORIES.get(category, CUSTOM_CATEGORIES["General"])
    api_category = cat_info["api_category"]

    cat_keywords = (cat_info["query_seeds"] if language=="en" else cat_info.get("translated_query_seeds",{}).get(language,[]))[:4]
    cat_query_string = " OR ".join(f'"{kw}"' if " " in kw else kw for kw in cat_keywords)

    query_str = (query or "").strip()
    if cat_info.get("match_all") or not cat_query_string:
        final_q = query_str if query_str else None
    else:
        if query_str:
            final_q = f"({query_str}) AND ({cat_query_string})"
        else:
            final_q = cat_query_string

    params: Dict[str, Any] = {"apikey": api_key, "language": language}
    if api_category:
        params["category"] = api_category
    if cat_info.get("match_all") and not query_str:
        params["category"] = cat_info["newsdata_default_category"]
    if final_q:
        params["q"] = final_q
    if country_code and country_code != "worldwide":
        params["country"] = country_code

    api_url = "https://newsdata.io/api/1/latest"
    all_results: List[Dict[str, Any]] = []
    next_page_token: Optional[str] = None

    while len(all_results) < max_articles:
        current_params_query = params.copy()
        if next_page_token:
            current_params_query["page"] = next_page_token

        response = requests.get(api_url, params=current_params_query, timeout=15)

        if response.status_code in (402,429):
            from backend.app.services.providers import QuotaLimit
            raise QuotaLimit()
        if response.status_code == 200:
            data = response.json()
            status = data.get("status")
            if status == "error":
                error_msg = data.get("results", {}).get("message", "API returned error state.")
                raise RuntimeError(f"NewsData.io Error: {error_msg}")

            page_results = data.get("results", [])
            if not page_results:
                break

            all_results.extend(page_results)
            next_page_token = data.get("nextPage")
            if not next_page_token:
                break
        else:
            try:
                err_json = response.json()
                err_msg = err_json.get("results", {}).get("message", response.text)
            except Exception:
                err_msg = response.text
            raise RuntimeError(f"NewsData.io Request failed ({response.status_code}): {err_msg}")

    return {"status": "success", "results": all_results}


def select_stories(rows,categories,country,query,window,now,excluded,strict_country=True,exclusion_details=None):
    country=country.lower()
    start = now.replace(hour=0,minute=0,second=0,microsecond=0) if window=="today" else now-timedelta(days=DATE_WINDOW_DAYS[window])
    accepted = []
    for row in rows:
        if not isinstance(row,dict):
            continue
        title,body,publisher = (clean(row.get(k)) for k in ("title","description","source_id"))
        publisher = clean(row.get("source_name")) or publisher
        url = valid_url(row.get("link"))
        if not title or not url:
            excluded["invalid_title_or_url"]=excluded.get("invalid_title_or_url",0)+1
            continue
        date = parse_date(row.get("pubDate"))
        if date is None or not start <= date <= now:
            reason = "unverified_date" if date is None else "outside_window"
            excluded[reason] = excluded.get(reason,0)+1
            continue
        title = strip_attribution(title,publisher)
        body = strip_attribution(body,publisher)
        if body.casefold().startswith(title.casefold()):
            body = body[len(title):].strip(" -|")
        if body.casefold()==publisher.casefold():
            body = ""
        text = title+" "+body
        # Reject foreign subject evidence near the headline, not incidental
        # historical/location references deep in an otherwise relevant report.
        from backend.app.news_pipeline.relevance import category_evidence
        subject_text=category_evidence(title,row.get("snippet") or body)
        country_hits={code:[name for name in names.split("|") if name and matches(name,subject_text)]
                      for code,names in PLACES.items()}
        if row.get("industry_india_evidence"):
            country_hits["in"]+=row["industry_india_evidence"]
        for code,hits in row.get("foreign_entity_evidence",{}).items():
            country_hits.setdefault(code,[]).extend(hits)
        countries=[code for code,hits in country_hits.items() if hits]
        if any(code!="in" for code in countries) and country_hits.get("in"):
            if all(place.casefold() in INDIA_AMBIGUOUS_ALIASES for place in country_hits["in"]):
                countries.remove("in")
        from backend.app.news_pipeline.relevance import region_match
        requested_regions=row.get("requested_regions") or []
        explicit_region=bool(requested_regions) and region_match(requested_regions,text)
        evidence = " | ".join(country_hits.get(country,[]))
        eligible_categories = list(categories)
        geo_match = "explicit" if country in countries else "unknown"
        if strict_country and country!="worldwide" and country not in countries:
            if countries:
                excluded["conflicting_geography"]=excluded.get("conflicting_geography",0)+1
                if exclusion_details is not None:
                    exclusion_details["conflicting_geography"]={
                        "conflicting_place":sorted({place for code in countries for place in country_hits.get(code,[])}),
                        "conflicting_countries":countries,
                        "matched_requested_region":explicit_region}
                continue
            scoped = str(row.get("scope_country","")).lower()==country and row.get("provider") in COUNTRY_SCOPED_PROVIDERS
            if scoped:
                geo_match="query_scoped"
            else:
                excluded["unverified_geography"]=excluded.get("unverified_geography",0)+1
                continue
        path_segments=set(urllib.parse.urlsplit(url).path.casefold().split("/"))
        syndicated=bool(path_segments & SYNDICATION_PATH_SEGMENTS)
        if strict_country and country!="worldwide" and not requested_regions and syndicated and country not in countries:
            excluded["syndicated_unverified_subject"]=excluded.get("syndicated_unverified_subject",0)+1
            continue
        keywords = {k for cat in eligible_categories if not CUSTOM_CATEGORIES[cat].get("match_all") for k in CUSTOM_CATEGORIES[cat]["match_keywords"] if k.lower() not in AMBIGUOUS}
        hits = [k for k in keywords if matches(k,text)]
        from types import SimpleNamespace
        from backend.app.news_pipeline.relevance import category_matches
        category_request=SimpleNamespace(topics=lambda:eligible_categories,language=row.get("language","en"))
        if not category_matches(category_request,category_evidence(title,row.get("snippet") or body),title,urllib.parse.urlsplit(url).hostname or "",targeted=row.get("category_scoped",False)):
            excluded["category_mismatch"]=excluded.get("category_mismatch",0)+1
            continue
        if query and not matches(query,text):
            continue
        report = dict(title=title,summary=body,publisher=publisher or "Unknown",url=url,
            provider=row.get("provider","newsdata"),provider_rank=row.get("provider_rank"),headline_selection=row.get("headline_selection",False),original_url=row["link"],published=date.isoformat(),feed_region=row.get("feed_region"),
            geo_match=geo_match,event_location_evidence=evidence,provider_countries=row.get("country"),countries=countries)
        art = dict(title=title,description=body,source_id=report["publisher"],link=url,
            country=countries,pubDate=date.isoformat(),coverage=[report],geo_match=geo_match)
        art["score"] = calculate_article_score(art,query,hits)
        art["headline_priority"] = max(0,10-row.get("provider_rank",10)) if row.get("headline_selection") else 0
        accepted.append(art)
    groups = []
    for art in sorted(accepted,key=lambda a:(a["score"],len(a["description"])),reverse=True):
        for lead in groups:
            same_event = (art["country"]==lead["country"] and art["pubDate"][:10]==lead["pubDate"][:10]
                and re.findall(r"\d+",art["title"])==re.findall(r"\d+",lead["title"])
                and is_similar_to_existing(art["title"],[lead["title"]],0.85)
                and {w for w in art["title"].split() if w.istitle()} == {w for w in lead["title"].split() if w.istitle()})
            if art["link"]==lead["link"] or same_event:
                if art["coverage"][0] not in lead["coverage"]:
                    lead["coverage"].extend(art["coverage"])
                break
        else:
            groups.append(art)
    groups.sort(key=lambda a:(a.get("headline_priority",0),len({r["publisher"] for r in a["coverage"]}),a["score"]),reverse=True)
    return groups

def filter_and_rank_articles(raw_articles,category="General",country_code="worldwide",query="",max_articles=20,
        strict_country=True,strict_category=True,audio_lang_code="en",categories=None,date_window="7d",diagnostics=None):
    diagnostics = diagnostics if diagnostics is not None else {}
    excluded = diagnostics.setdefault("excluded",{})
    providers = diagnostics.setdefault("providers",{})
    categories = categories or [category]
    now = datetime.now(UTC)
    def select(rows):
        return select_stories(rows,categories,country_code,query.strip(),date_window,now,excluded)
    rows = list(raw_articles)
    diagnostics["rss_enabled"] = False
    stories = select(rows)[:max_articles]
    sources = {r["provider"] for a in stories for r in a["coverage"]}
    diagnostics["article_providers"] = sorted(sources)
    fallback = False
    return [a for a in stories if a["description"]],[a for a in stories if not a["description"]],fallback
