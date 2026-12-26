from .base import NewsProvider, start_date
from backend.app.news_pipeline.relevance import discovery_query, provenance, category_terms

class Currents(NewsProvider):
    name, key_name = "currents", "CURRENTS_API_KEY"

    def discover(self, r):
        # Search accepts RFC3339 dates. Never send both query and keywords.
        from datetime import datetime, timezone
        params = {"language": r.language, "page_number": 1, "page_size": 20,
                  "start_date": start_date(r, 7), "end_date": datetime.now(timezone.utc).isoformat(timespec="seconds").replace("+00:00", "Z"),
                  "query": discovery_query(r)}
        if not params["query"]:
            params.pop("query")
        if len(r.topics())==1 and r.genre() in {"general","business","entertainment","health","science","sports","technology","politics","world"}:
            params["category"] = r.genre()
        if r.country != "worldwide":
            params["country"] = r.country.upper()
        data = self.request("GET", "https://api.currentsapi.services/v1/search",
            params=params, headers={"Authorization": "Bearer " + self.key})
        return [provenance(row,r,r.country!="worldwide",topic_scoped=bool(params.get("category") or category_terms(r) or r.query)) for row in data.get("news",[])]
