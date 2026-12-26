"""Provider interfaces, safe HTTP transport and canonical normalization."""
import json
from backend.app.news_pipeline.diagnostics import sanitize, safe_parameters, endpoint, response_preview
from abc import ABC, abstractmethod
from datetime import datetime, timedelta, timezone
import logging
from time import monotonic
from urllib.parse import urlsplit, urlunsplit, parse_qsl, urlencode
import requests
from backend.app.news_pipeline.models import CanonicalArticle
from backend.app.news_pipeline.quota import ProviderQuota
from backend.app.services.news_service import clean, parse_date, valid_url

LOG = logging.getLogger("news.providers")
QUOTAS = {}

def canonical_url(url):
    url = valid_url(url)
    if not url:
        return ""
    parts = urlsplit(url)
    query = urlencode([(key, value) for key, value in parse_qsl(parts.query, keep_blank_values=True)
                       if not key.lower().startswith("utm_") and key.lower() not in {"fbclid", "gclid"}])
    return urlunsplit((parts.scheme.lower(), parts.netloc.lower(), parts.path.rstrip("/") or "/", query, ""))

def strip_publisher_suffix(title,publisher="",domain="",allow_unknown=False):
    import re
    title=clean(title)
    separators=list(re.finditer(r"\s+(?:-|\|)\s+",title))
    if not separators:
        return title,None
    last=separators[-1]
    suffix=title[last.end():].strip()
    compact=lambda value:re.sub(r"[^\w]","",value.casefold().removesuffix(" english"))
    labels={compact(publisher)}
    for host in (domain,publisher):
        labels.update(compact(part) for part in str(host).removeprefix("www.").split(".")
                      if part.lower() not in {"www","com","co","org","net","in","uk","news","en",""})
    short_name=1<=len(suffix.split())<=4 and all(
        word[0].isupper() or word.lower() in {"of","the","and"} for word in suffix.split())
    domain_labels={compact(part) for part in domain.removeprefix("www.").split(".")
                   if len(part)>2 and part not in {"com","org","net","news"}}
    suffix_words=suffix.casefold().split()
    domain_suffix=(short_name and any(
        label==compact(suffix) or label==compact(suffix_words[0])+"news"
        or (label==compact(suffix_words[0]) and suffix_words[1:]==["news"])
        for label in domain_labels))
    if compact(suffix) in labels or domain_suffix or (allow_unknown and short_name):
        return title[:last.start()].strip(),suffix
    return title,None

def normalize(row, provider):
    url = canonical_url(row.get("url") or row.get("link"))
    date = parse_date(row.get("published_at") or row.get("publishedAt") or row.get("publishedDate") or row.get("published") or
                      row.get("published_date") or row.get("publish_date") or row.get("pubDate") or row.get("seendate"))
    title = clean(row.get("title"))
    if not url or not date or not title:
        return None
    source = row.get("source") or {}
    domain = urlsplit(url).hostname or ""
    publisher = row.get("source_name") or row.get("source_id") or (
        source.get("name") or source.get("domain") if isinstance(source, dict) else source) or domain
    highlights = row.get("highlights") or []
    snippet = row.get("snippet") or row.get("summary") or row.get("description") or (
        " ".join(highlights) if isinstance(highlights, list) else highlights)
    title,suffix=strip_publisher_suffix(title,publisher,domain,allow_unknown=provider=="google_rss" and publisher==domain)
    if suffix and (provider=="google_rss" or not any(row.get(k) for k in ("source_name","source_id","source"))):
        publisher=suffix
    from backend.app.services.geography import strip_attribution
    snippet=strip_attribution(clean(snippet),clean(publisher))
    if snippet.casefold().startswith(title.casefold()):
        snippet=snippet[len(title):].strip(" -|")
    story = row.get("story") or {}
    cluster = row.get("external_cluster_id") or (story.get("id") if isinstance(story, dict) else None)
    metadata = {key: row[key] for key in ("country", "language", "feed_region", "is_top_news", "score", "date_basis", "queried_regions", "queried_category", "scope_country", "queried_topics", "queried_query", "queried_language", "queried_city_keyword", "topic_scope") if key in row}
    metadata["original_url"] = row.get("url") or row.get("link")
    return CanonicalArticle(title=title, url=url, source_name=clean(publisher), source_domain=domain,
        published_at=date, snippet=clean(snippet), full_text=clean(row.get("full_text") or row.get("text") or (" ".join(highlights) if provider=="exa" and isinstance(highlights,list) else "")),
        provider=provider, providers=[provider], external_cluster_id=str(cluster) if cluster else None, raw_metadata=metadata)

class NewsProvider(ABC):
    name = ""
    key_name = ""
    interval = 0
    read_timeout = 8
    legacy = False

    def __init__(self, env):
        self.env = env
        self.key = env.get(self.key_name, "").strip() if self.key_name else ""
        self.status = "pending"
        self.diagnostics = {"provider":self.name,"requests":[]}
        self.response_preview = None
        self.quota = QUOTAS.setdefault(self.name, ProviderQuota(self.interval))

    def skip(self, reason):
        self.status = reason
        self.diagnostics["reason"] = reason
        LOG.warning("provider_skipped %s",json.dumps(sanitize({"provider":self.name,"reason":reason},self.env)))
        return []

    def request(self, method, url, cost=1, response_format="json", **kwargs):
        with self.quota.network_lock:
            if not self.quota.ready(cost):
                self.skip("quota_limited")
                return {}
            trace={"endpoint":endpoint(url),"method":method,
                   "query_params":safe_parameters(kwargs.get("params",{}),self.env),
                   "body_params":safe_parameters(kwargs.get("json",{}),self.env),"http_status":None}
            self.diagnostics["requests"].append(trace)
            try:
                response = requests.request(method, url, timeout=(3, self.read_timeout), **kwargs)
            except requests.RequestException as exc:
                trace["reason"]=type(exc).__name__
                raise
            trace["http_status"]=response.status_code
            self.response_preview=response_preview(response,self.env)
            self.quota.observe(response)
            if self.handle_response(response):
                trace["reason"]=self.diagnostics.get("reason","provider_cooldown")
                trace["response_body"]=self.response_preview
                return {}
            if response.status_code >= 400:
                trace["response_body"]=self.response_preview
            if response.status_code in (401, 402, 403, 429):
                if self.name=="newscatcher" and response.status_code in (401,403):
                    self.diagnostics["hint"]="Confirm this key supports the selected current News API or v3 endpoint in your account. No alternate endpoint was tried."
                self.skip("quota_limited" if response.status_code in (402, 429) else "unauthorized")
                return {}
            response.raise_for_status()
            try:
                return response.text if response_format=="text" else response.json()
            except ValueError:
                trace["response_body"]=self.response_preview
                trace["reason"]="invalid_json"
                raise

    def handle_response(self,response):
        return False

    def fetch(self, request):
        if self.key_name and not self.key:
            return self.skip("missing_key")
        if self.quota.blocked_until > monotonic():
            return self.skip("quota_limited")
        try:
            rows = self.discover(request)
            self.diagnostics["raw_candidates"] = len(rows)
            result = []
            for row in rows:
                try:
                    article = normalize(row, self.name)
                    if article:
                        result.append(article)
                except (ValueError, TypeError, AttributeError):
                    LOG.warning("provider_article_rejected", extra={"provider": self.name, "reason": "invalid_schema"})

            self.diagnostics["normalized_candidates"] = len(result)
            if not result:
                self.diagnostics["empty_reason"]="no_provider_results" if not rows else "all_results_invalid_or_undated"
                self.diagnostics["response_body"]=self.response_preview
            if self.status == "pending":
                self.status = "ok"
            return result
        except requests.HTTPError as exc:
            self.diagnostics["exception_type"]=type(exc).__name__
            if exc.response is not None:
                self.quota.observe(exc.response)
                if exc.response.status_code in (402,429):
                    return self.skip("quota_limited")
            return self.skip("failed")
        except Exception as exc:
            self.diagnostics["response_body"]=self.response_preview
            self.diagnostics["exception_type"]=type(exc).__name__
            from backend.app.services.providers import QuotaLimit
            if isinstance(exc, QuotaLimit):
                self.quota.blocked_until = monotonic()+3600
                return self.skip("quota_limited")
            return self.skip("failed")

    @abstractmethod
    def discover(self, request):
        raise NotImplementedError

class Enricher(ABC):
    @abstractmethod
    def enrich(self, request, cluster):
        raise NotImplementedError

def start_date(request, max_days=30):
    return (datetime.now(timezone.utc) - timedelta(days=min(request.lookback_days, max_days))).isoformat(timespec="seconds").replace("+00:00", "Z")
