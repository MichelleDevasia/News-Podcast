from .base import NewsProvider

class LegacyGNews(NewsProvider):
    name, key_name, legacy = "gnews", "GNEWS_API_KEY", True

    def discover(self, r):
        from backend.app.services.providers import fetch_gnews
        return fetch_gnews(self.key, r.country, r.topics(), r.query or " ".join(r.region_keywords), language=r.language)
