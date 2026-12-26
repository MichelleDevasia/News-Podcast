from datetime import datetime
import re
from .base import NewsProvider
from backend.app.news_pipeline.models import COUNTRY_NAMES

class GDELT(NewsProvider):
    name, interval = "gdelt", 5
    read_timeout = 9

    def discover(self, r):
        from backend.app.news_pipeline.relevance import discovery_query
        query=discovery_query(r) or COUNTRY_NAMES.get(r.country,r.country.upper())
        data = self.request("GET", "https://api.gdeltproject.org/api/v2/doc/doc", params={
            "query": query, "mode": "ArtList", "timespan": str(r.lookback_days)+"d",
            "maxrecords": 25, "format": "json", "sort": "HybridRel"})
        rows = data.get("articles", [])
        for row in rows:
            try:
                row["date_basis"] = "first_seen"
                row["published_at"] = datetime.strptime(row.get("seendate", ""), "%Y%m%dT%H%M%SZ").isoformat()+"Z"
            except ValueError:
                continue
        return rows
