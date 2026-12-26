"""Small process-local cache and quota cooldown for the two keyed providers."""
from collections import OrderedDict
from threading import Lock
from time import monotonic
import requests

_cache = OrderedDict()
_blocked = {}
_lock = Lock()

class QuotaLimit(RuntimeError):
    pass

def cached(provider, identity, fetch):
    key = (provider,identity)
    with _lock:
        now = monotonic()
        if key in _cache and _cache[key][0] > now:
            return _cache[key][1]
        if _blocked.get(provider,0) > now:
            raise QuotaLimit()
        try:
            result = fetch()
        except QuotaLimit:
            _blocked[provider] = now + 3600
            raise
        _cache[key] = (now+900,result)
        _cache.move_to_end(key)
        if len(_cache)>128:
            _cache.popitem(last=False)
        return result

def fetch_gnews(key,country,categories,query,language="en"):
    from backend.app.core.constants import CUSTOM_CATEGORIES, GNEWS_CATEGORY_MAP
    category_map=GNEWS_CATEGORY_MAP
    params={"max":10,"lang":language}
    endpoint="top-headlines"
    if query:
        endpoint="search"
        params["q"]=query
    elif len(categories)==1 and not CUSTOM_CATEGORIES[categories[0]].get("match_all") and categories[0] not in category_map:
        config=CUSTOM_CATEGORIES[categories[0]]
        terms=(config["query_seeds"] if language=="en" else config.get("translated_query_seeds",{}).get(language,[]))[:3]
        if terms:
            endpoint="search"
            params["q"]=" OR ".join('"'+term+'"' for term in terms)
        else:
            params["category"]="general"
    else:
        params["category"]=category_map.get(categories[0],"general") if len(categories)==1 else "general"
    if country!="worldwide":
        params["country"]=country
        if len(categories)==1 and CUSTOM_CATEGORIES[categories[0]].get("match_all") and not query:
            params["category"]="nation"
    r=requests.get("https://gnews.io/api/v4/"+endpoint,params=params,headers={"X-Api-Key":key},timeout=12)
    if r.status_code==429:raise QuotaLimit()
    r.raise_for_status()
    return [dict(title=a.get("title"),description=a.get("description"),link=a.get("url"),
                 pubDate=a.get("publishedAt"),source_id=(a.get("source") or {}).get("name"),provider="gnews",provider_rank=index,headline_selection=endpoint=="top-headlines")
            for index,a in enumerate(r.json()["articles"])]
