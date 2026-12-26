"""Data-driven query terms, aliases, scoped evidence and category guards."""
import re
from backend.app.core.constants import CUSTOM_CATEGORIES, REGION_ALIASES, CATEGORY_EVIDENCE_CHARS
from backend.app.services.news_service import matches, AMBIGUOUS
from backend.app.core.india import optional_state, scope_regions, state_aliases, focus_query

def region_terms(keyword,request=None):
    state=optional_state(keyword)
    if state and state["code"]:
        return state_aliases(state,request.topics() if request else (),
            request.language if request else "en",CUSTOM_CATEGORIES)
    return (keyword,)

def query_regions(query):
    return [canonical for canonical,aliases in REGION_ALIASES.items()
            if any(matches(alias,query) for alias in aliases)]

def request_regions(request):
    return scope_regions(request)

def region_match(keywords,text,request=None):
    return all(any(matches(alias,text) for alias in region_terms(keyword,request)) for keyword in keywords)

def region_query(keywords,limit=6,request=None):
    return " AND ".join("("+" OR ".join('"'+alias.replace('"','')+'"' for alias in region_terms(keyword,request)[:limit])+")" for keyword in keywords)

def category_terms(request):
    groups=[]
    for topic in request.topics():
        config=CUSTOM_CATEGORIES[topic]
        if config.get("match_all"):
            continue
        groups.append(config["query_seeds"] if request.language=="en" else
                      config.get("translated_query_seeds",{}).get(request.language,[]))
    # A compact multi-category query must not spend all eight slots on its first genre.
    result=[]
    for index in range(max(map(len,groups),default=0)):
        result.extend(group[index] for group in groups if index<len(group))
    return list(dict.fromkeys(result))


def category_query(request,limit=8):
    terms=category_terms(request)[:limit]
    return "("+" OR ".join('"'+term.replace('"','')+'"' for term in terms)+")" if terms else ""

def discovery_query(request):
    parts=[region_query(request_regions(request),request=request),category_query(request)]
    alias_only=any(request.query.casefold() in {alias.casefold() for alias in group}
                   for group in REGION_ALIASES.values())
    query=focus_query(request)
    if query:
        parts.append("("+query.replace('"','')+")")
    return " AND ".join(part for part in parts if part)

def natural_query(request):
    terms=category_terms(request)[:6]
    return " ".join([*request_regions(request),*terms,focus_query(request)]).strip()

def provenance(row,request,country_scoped,topic_scoped=None):
    if topic_scoped is None:
        topic_scoped=bool(category_terms(request) or request.query or any(CUSTOM_CATEGORIES[t].get("match_all") for t in request.topics()))
    return dict(row,topic_scope=topic_scoped,scope_country=request.country if country_scoped else "",
                queried_regions=request_regions(request),queried_topics=request.topics(),
                queried_category=request.category,queried_query=request.query,
                queried_language=request.language,queried_city_keyword=getattr(request,"city_keyword",""))

def scoped_country(metadata,country):
    return country.upper()=="IN" and str(metadata.get("scope_country","")).upper()=="IN"

def targeted_request(article,request):
    data=article.raw_metadata
    topics=data.get("queried_topics") or [data.get("queried_category")]
    return (data.get("topic_scope",True) and scoped_country(data,request.country) and set(topics)==set(request.topics())
            and data.get("queried_regions")==request_regions(request)
            and data.get("queried_query","")==request.query
            and data.get("queried_language",request.language)==request.language
            and data.get("queried_city_keyword","")==getattr(request,"city_keyword",""))

def category_evidence(headline, snippet="", full_text=""):
    """Category proof is restricted to the headline and leading source context."""
    from backend.app.services.news_service import clean
    lead=clean(snippet) or clean(full_text)
    title=clean(headline)
    if lead.casefold().startswith(title.casefold()):
        lead=lead[len(title):].lstrip(" -|")
    return title+" "+lead[:CATEGORY_EVIDENCE_CHARS]


def category_matches(request,text,headline,domain,targeted=False):
    # Bound even direct/legacy callers. Provenance can support geography, never
    # substitute for category evidence in the visible source context.
    text=category_evidence(headline,text)
    for topic in request.topics():
        config=CUSTOM_CATEGORIES[topic]
        if config.get("match_all"):
            return True
        body=text
        for phrase in config.get("noise_phrases",[]):
            body=re.sub(r"(?<!\w)"+re.escape(phrase)+r"s?(?!\w)","",body,flags=re.I)
        legal=(any(matches(term,headline) for term in config.get("excluded_headline_terms",[]))
               or any(domain==d or domain.endswith("."+d) for d in config.get("excluded_domains",[])))
        if legal and not any(matches(term,headline) for term in config.get("required_entity_terms",[])):
            continue
        seeds=list(config["match_keywords"] if request.language=="en" else config.get("translated_match_keywords",{}).get(request.language,[]))
        if targeted and request.language=="en":
            seeds+=config.get("targeted_keywords",[])
        ambiguous=(AMBIGUOUS | set(config.get("ambiguous_keywords",[])))-set(config.get("allowed_ambiguous_keywords",[]))
        if any(matches(term,body) for term in seeds if term.casefold() not in ambiguous):
            return True
    return False


def language_mismatch(text,language):
    letters=[c for c in text if c.isalpha()]
    if len(letters)<8:
        return False
    ranges={"ml":(0xD00,0xD7F),"ta":(0xB80,0xBFF),"kn":(0xC80,0xCFF),"hi":(0x900,0x97F),
            "en":(0,0x24F),"de":(0,0x24F),"fr":(0,0x24F),"es":(0,0x24F)}
    if language not in ranges:
        return False
    low,high=ranges[language]
    return sum(low<=ord(c)<=high for c in letters)/len(letters)<.4

# Compatibility wrappers for existing callers/tests. Production providers use generic helpers.
def is_entertainment(request):
    return any(CUSTOM_CATEGORIES[t].get("entertainment_guard") for t in request.topics())

def entertainment_match(text,headline=None,domain=""):
    from backend.app.news_pipeline.models import BriefingRequest
    return category_matches(BriefingRequest(category="entertainment"),text,headline or text,domain)


def state_conflict(request,text):
    selected=optional_state(request.state) if request.state else None
    if not selected or not selected["code"]:
        return False
    from backend.app.core.india import INDIA_STATES_AND_UTS
    found={state["code"] for state in INDIA_STATES_AND_UTS if state["code"]
           and any(matches(alias,text) for alias in state_aliases(state))}
    return bool(found) and selected["code"] not in found
