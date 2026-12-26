from .base import NewsProvider

class LegacyNewsData(NewsProvider):
    name, key_name, legacy = "newsdata", "NEWSDATA_API_KEY", True

    def discover(self, r):
        from backend.app.services.news_service import fetch_newsdata
        return fetch_newsdata(self.key, r.category, r.query or " ".join(r.region_keywords),
                              r.country, max_articles=1, language=r.language).get("results", [])
