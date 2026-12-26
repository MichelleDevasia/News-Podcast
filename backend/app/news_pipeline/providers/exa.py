from .base import NewsProvider, start_date
from backend.app.news_pipeline.relevance import natural_query, provenance

class Exa(NewsProvider):
    name, key_name = "exa", "EXA_API_KEY"

    def discover(self, r):
        self.diagnostics["search_type"]="lite"
        self.diagnostics["free_credit_confirmation"]=self.env.get("EXA_FREE_CREDITS_CONFIRMED","false").lower()=="true"
        # Explicit consent to a credits-only account is required. Never escalate search type.
        if self.env.get("EXA_FREE_CREDITS_CONFIRMED", "").lower() != "true":
            return self.skip("free_credit_confirmation_required")
        query = natural_query(r) or r.country_name or r.country.upper()
        self.diagnostics["search_type"]="lite"
        self.diagnostics["lite_note"]="Lite searches the cached index; no automatic paid or Auto escalation."
        body = {"query": query, "type": "lite", "category": "news",
                "numResults": 10, "startPublishedDate": start_date(r), "contents": {"highlights": True}}
        if r.country != "worldwide":
            body["userLocation"] = r.country.upper()
        rows=self.request("POST", "https://api.exa.ai/search", json=body,
                            headers={"x-api-key": self.key}).get("results", [])
        return [provenance(row,r,r.country!="worldwide") for row in rows]
