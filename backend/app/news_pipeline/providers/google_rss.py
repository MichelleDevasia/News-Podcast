import xml.etree.ElementTree as ET
from .base import NewsProvider
from backend.app.news_pipeline.relevance import discovery_query, provenance

class GoogleRSS(NewsProvider):
    name = "google_rss"

    def handle_response(self,response):
        from time import monotonic
        body=response.text.lower() if isinstance(response.text,str) else ""
        captcha="automated queries" in body or "unusual traffic" in body
        if response.status_code==429 or captcha:
            try:
                delay=max(900,float(response.headers.get("Retry-After",900)))
            except (ValueError,TypeError):
                delay=900
            self.quota.blocked_until=monotonic()+delay
            self.diagnostics["cooldown_seconds"]=round(self.quota.blocked_until-monotonic())
            self.skip("captcha_cooldown" if captcha else "quota_limited")
            return True
        return False

    def discover(self,r):
        from backend.app.core.constants import GOOGLE_WORLDWIDE_EDITION
        country = GOOGLE_WORLDWIDE_EDITION if r.country=="worldwide" else r.country
        query = (discovery_query(r)+" "+f"when:{r.lookback_days}d").strip()
        text=self.request("GET","https://news.google.com/rss/search",response_format="text",
            params={"q":query,"hl":r.language,"gl":country.upper(),"ceid":country.upper()+":"+r.language})
        if not text:
            return []
        rows=[]
        for item in ET.fromstring(text).findall(".//item"):
            rows.append(provenance({"title":item.findtext("title"),"link":item.findtext("link"),
                         "source_id":item.findtext("source"),"description":item.findtext("description"),
                         "pubDate":item.findtext("pubDate"),"feed_region":country},r,r.country!="worldwide"))
        return rows
