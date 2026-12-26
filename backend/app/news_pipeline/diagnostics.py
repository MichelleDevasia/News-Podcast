"""Safe, bounded diagnostic data. Request headers are never collected."""
import json
import re
from urllib.parse import quote, quote_plus, urlsplit

SENSITIVE = re.compile(r"(?i)(api.?key|token|secret|password|authorization|headers?)")
PARAMETERS = {"categories","countries","q","query","keywords","country","source-country","category","language","lang","languages",
              "search_window","limit","page_size","page_number","start_date","end_date","from_",
              "sort_by","sort","mode","timespan","maxrecords","format","text","number",
              "earliest-publish-date","latest-publish-date","max-news-per-cluster","analyze",
              "hl","gl","ceid","max","type","numResults","userLocation","startPublishedDate",
              "contents","highlights","topic","search_depth","time_range","max_results","include_published_date"}

def sanitize(value, env):
    secrets = [str(v) for k,v in env.items() if SENSITIVE.search(k) and v and len(str(v)) >= 4]
    def clean_text(text):
        for secret in sorted(secrets, key=len, reverse=True):
            for variant in {secret, quote(secret,safe=""), quote_plus(secret), json.dumps(secret)[1:-1]}:
                text = text.replace(variant, "[redacted]")
        text = re.sub(r"(?i)Bearer\s+[A-Za-z0-9._~+/=-]+", "Bearer [redacted]", text)
        text = re.sub(r'(?i)((?:api[-_]?key|x-api-key|x-api-token|access_token|authorization|password)\s*["\x27]?\s*[:=]\s*["\x27]?)[^\s"\x27&,}<>]+',r'\1[redacted]',text)
        return text
    if isinstance(value, dict):
        return {str(k): ("[redacted]" if SENSITIVE.search(str(k)) else sanitize(v,env)) for k,v in value.items()}
    if isinstance(value, (list,tuple)):
        return [sanitize(v,env) for v in value]
    if isinstance(value,str):
        return clean_text(value)
    return value

def safe_parameters(values,env):
    return sanitize({key:value for key,value in values.items() if key in PARAMETERS and not SENSITIVE.search(key)},env)

def endpoint(url):
    parsed=urlsplit(url)
    return (parsed.hostname or "")+parsed.path

def response_preview(response,env):
    try:
        body=response.json()
    except (ValueError,TypeError):
        body=response.text if isinstance(response.text,str) else ""
    safe=sanitize(body,env)
    text=json.dumps(safe,ensure_ascii=True) if not isinstance(safe,str) else safe
    return text[:2000]
