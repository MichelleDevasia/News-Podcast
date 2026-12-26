from .base import NewsProvider, Enricher, start_date
from threading import Lock
from time import monotonic, sleep

_WORLD_GATE=Lock()
_WORLD_NEXT_REQUEST=0.0

class WorldNews(NewsProvider, Enricher):
    name, key_name, interval = "world_news", "WORLD_NEWS_API_KEY", 1.1

    def request(self,*args,**kwargs):
        # All transport is synchronous (including FastAPI worker threads). This gate
        # spans every WorldNews instance in this process and every endpoint.
        global _WORLD_NEXT_REQUEST
        with _WORLD_GATE:
            delay=_WORLD_NEXT_REQUEST-monotonic()
            if delay>0:
                sleep(delay)
            try:
                if len(args)>1 and str(args[1]).endswith("/extract-news"):
                    kwargs["cost"]=4  # Minimum remaining balance, not the API charge.
                return super().request(*args,**kwargs)
            finally:
                _WORLD_NEXT_REQUEST=monotonic()+1.1

    def search(self,r):
        from backend.app.news_pipeline.relevance import request_regions,region_terms,provenance
        from backend.app.core.constants import WORLD_NEWS_CATEGORY_MAP, CUSTOM_CATEGORIES
        regions=request_regions(r)
        terms=list(dict.fromkeys(term for region in regions for term in region_terms(region,r)))
        from backend.app.core.india import focus_query
        query=focus_query(r)
        if terms:
            regional="("+terms[0]+")"
            available=max(0,100-len(regional)-3)
            focus=focus_query(r)[:available].strip()
            query=regional+(" ("+focus+")" if focus else "")
        params={"language":r.language,"number":20,
                "earliest-publish-date":start_date(r).replace("T"," ").replace("Z","")}
        if query:
            params["text"]=query[:100]
        if r.country!="worldwide":
            params["source-country"]=r.country.lower()
        mapped=sorted({WORLD_NEWS_CATEGORY_MAP[t] for t in r.topics() if WORLD_NEWS_CATEGORY_MAP[t]})
        if mapped and not any(CUSTOM_CATEGORIES[t].get("match_all") for t in r.topics()):
            params["categories"]=",".join(mapped)
        data=self.request("GET","https://api.worldnewsapi.com/search-news",cost=1.2,
                          params=params,headers={"x-api-key":self.key})
        return [provenance(row,r,r.country!="worldwide",
                topic_scoped=bool(r.query or params.get("categories"))) for row in data.get("news",[])]

    def discover(self,r):
        from backend.app.core.constants import CUSTOM_CATEGORIES
        if r.state or r.region_keywords or r.query or r.city_keyword or not any(CUSTOM_CATEGORIES[t].get("match_all") for t in r.topics()):
            return self.search(r)
        params={"language":r.language,"max-news-per-cluster":2}
        if r.country!="worldwide":
            params["source-country"]=r.country.lower()
        data=self.request("GET","https://api.worldnewsapi.com/top-news",
                          params=params,headers={"x-api-key":self.key})
        rows=[]
        for cluster in data.get("top_news",[]):
            for article in cluster.get("news",[]):
                rows.append(dict(article,external_cluster_id=cluster.get("id"),is_top_news=True,
                                 source_name=article.get("source") or article.get("source_name")))
        if not rows and self.status=="pending":
            self.diagnostics["empty_top_news_fallback"]=True
            return self.search(r)
        from backend.app.news_pipeline.relevance import provenance
        return [provenance(row,r,r.country!="worldwide",topic_scoped=False) for row in rows]

    def enrich(self, r, cluster):
        if not self.key or self.quota.remaining is None or self.quota.remaining < 4:
            return []
        articles = [a for a in cluster.articles if a.source_domain not in {"news.google.com", "google.com"}]
        if not articles:
            return []
        from .base import normalize
        original = articles[0]
        try:
            data = self.request("GET", "https://api.worldnewsapi.com/extract-news", cost=2,
                params={"url": original.url, "analyze": "false"}, headers={"x-api-key": self.key})
            if not data.get("text"):
                return []
            # Extraction inherits only the already-verified report's date and identity.
            article = normalize(dict(data, title=original.title, url=original.url,
                published_at=original.published_at.isoformat(), source_name=original.source_name), self.name)
            return [article] if article else []
        except Exception as exc:
            self.diagnostics["extract_exception_type"]=type(exc).__name__
            self.skip("enrichment_failed")
            return []
