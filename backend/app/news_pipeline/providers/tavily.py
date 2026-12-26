from .base import NewsProvider, Enricher, normalize, canonical_url, strip_publisher_suffix
from backend.app.news_pipeline.models import ContextEvidence
from backend.app.services.news_service import clean
from urllib.parse import urlsplit

class Tavily(NewsProvider, Enricher):
    name, key_name = "tavily", "TAVILY_API_KEY"

    def discover(self, r):
        return []  # Never part of discovery.

    def enrich(self, r, cluster):
        if not self.key:
            return self.skip("missing_key")
        try:
            from backend.app.news_pipeline.models import COUNTRY_NAMES
            query=cluster.headline.strip(" \"'\u201c\u201d\u2018\u2019|:;,.!?")
            for article in cluster.articles:
                query,_=strip_publisher_suffix(query,article.source_name,article.source_domain)
            query=query.strip(" \"'\u201c\u201d\u2018\u2019|:;,.!?")
            # General search must explicitly request publication dates for the Stage 3 background gate.
            body={"query":query,"search_depth":"basic","topic":"general",
                  "time_range":"week" if r.lookback_days<=7 else "month",
                  "include_published_date":True,"max_results":3,"include_answer":False,
                  "include_raw_content":False,"auto_parameters":False}
            country=COUNTRY_NAMES.get(r.country)
            if country and r.country!="worldwide":
                body["country"]=country.lower()
            data=self.request("POST","https://api.tavily.com/search",json=body,
                              headers={"Authorization":"Bearer "+self.key})
            evidence=[]
            self.diagnostics["raw_context_results"]=len(data.get("results",[]))
            for row in data.get("results",[]):
                if row.get("published_date"):
                    article=normalize(dict(row,snippet=row.get("content"),published_at=row["published_date"]),self.name)
                else:
                    url=canonical_url(row.get("url"))
                    title=clean(row.get("title"))
                    content=clean(row.get("content"))
                    if not url or not title or not content:
                        continue
                    article=ContextEvidence(title=title,url=url,source_name=urlsplit(url).hostname or "",
                        source_domain=urlsplit(url).hostname or "",snippet=content,provider=self.name,
                        raw_metadata={"publication_date_status":"unverified"})
                if article:
                    evidence.append(article)
            self.diagnostics["normalized_context_results"]=len(evidence)
            if self.status=="pending":
                self.status="ok"
            return evidence
        except Exception:
            return self.skip("enrichment_failed")
