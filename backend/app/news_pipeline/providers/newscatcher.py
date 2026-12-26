from .base import NewsProvider, start_date
from backend.app.news_pipeline.relevance import discovery_query, provenance

class NewsCatcher(NewsProvider):
    name, key_name, interval = "newscatcher", "NEWSCATCHER_API_KEY", 1
    read_timeout = 15

    def discover(self, r):
        # New and v3 News API keys use distinct endpoints and headers.
        query=discovery_query(r) or r.country_name or r.country.upper()
        base = self.env.get("NEWSCATCHER_BASE_URL") or "https://api.newscatcherapi.com/news-api"
        self.diagnostics["configured_endpoint"]=base if base in {"https://api.newscatcherapi.com/news-api","https://v3-api.newscatcherapi.com/api"} else "unsupported"
        if base == "https://api.newscatcherapi.com/news-api":
            self.diagnostics["api_family"]="current_news_api"
            params={"q":query,"languages":r.language,"search_window":str(r.lookback_days)+"d",
                    "limit":25,"sort_by":"relevancy"}
            if r.country!="worldwide":
                params["countries"]=r.country.upper()
            data=self.request("GET",base+"/search",headers={"x-api-key":self.key},params=params)
            return [provenance(row,r,r.country!="worldwide") for row in data.get("results",[])]
        if base == "https://v3-api.newscatcherapi.com/api":
            self.diagnostics["api_family"]="v3_news_api"
            data = self.request("GET", base+"/search", headers={"x-api-token": self.key},
                params={"q": query, "lang": r.language, "from_": start_date(r), "page_size": 25, **({"countries":r.country.upper()} if r.country!="worldwide" else {})})
            return [provenance(row,r,r.country!="worldwide") for row in data.get("articles", [])]
        return self.skip("unsupported_account_endpoint")
