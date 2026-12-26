"""Conservative event clustering and transparent coverage scoring."""
from datetime import datetime, timezone
from hashlib import sha256
from math import log1p
from collections import Counter
from functools import lru_cache
from backend.app.core.constants import CUSTOM_CATEGORIES, CLUSTER_IGNORED_REGION_TERMS, EVENT_CONCEPTS, EVENT_GENERIC_SUBJECTS, COUNTRY_GEOGRAPHY, REGION_ALIASES
import re
from backend.app.news_pipeline.models import StoryCluster
from backend.app.services.nlp_service import is_similar_to_existing
from backend.app.services.news_service import matches
from backend.app.news_pipeline.relevance import category_evidence, request_regions, region_match

TITLE_WORDS = {"box","office","collection","collections","day","advance","booking","bookings","report",
               "trailer","teaser","review","released","release","film","movie","the","a","an",
               "and","in","on","of","for","to","with","at","from","new"}

TITLE_WORDS.update(CLUSTER_IGNORED_REGION_TERMS)

def tokens(text):
    return set(re.findall(r"\w+",text.casefold()))

def entity_tokens(text):
    return tokens(text)-TITLE_WORDS-{t for t in tokens(text) if t.isdigit()}

def same_event(a,b,ignored_subjects=()):
    if a.external_cluster_id and a.provider==b.provider and a.external_cluster_id==b.external_cluster_id:
        return True
    if a.url==b.url:
        return True
    if not a.published_at or not b.published_at:
        return False
    if abs((a.published_at-b.published_at).total_seconds())>86400:
        return False
    if ("advance" in tokens(a.title)) != ("advance" in tokens(b.title)):
        return False
    numbers_a=set(re.findall(r"\d+(?:\.\d+)?",a.title))
    numbers_b=set(re.findall(r"\d+(?:\.\d+)?",b.title))
    if (not numbers_a or not numbers_b or numbers_a==numbers_b) and related_subject_event(a,b,ignored_subjects):
        return True
    if set(re.findall(r"\d+(?:\.\d+)?",a.title))!=set(re.findall(r"\d+(?:\.\d+)?",b.title)):
        return False
    if tokens(a.title)==tokens(b.title):
        return True
    subjects=[]
    for title in (a.title,b.title):
        match=re.match(r"(.+?)\s+(?:box[ -]office|trailer|teaser|film|movie)\b",title,re.I)
        subjects.append(entity_tokens(match.group(1)) if match else set())
    if all(subjects) and not subjects[0]&subjects[1]:
        return False
    if entity_tokens(a.title) and entity_tokens(b.title) and not entity_tokens(a.title)&entity_tokens(b.title):
        return False
    return is_similar_to_existing(a.title,[b.title],.65)

def context_assessment(context,report):
    if context.url==report.url:
        return True,1.0,"same_url"
    day=lambda text:re.search(r"\bday\s+(\d+)",text,re.I)
    left_day,right_day=day(context.title),day(report.title)
    if left_day and right_day and left_day.group(1)!=right_day.group(1):
        return False,0.0,"conflicting_day"
    years=lambda text:set(re.findall(r"\b20\d{2}\b",text))
    if years(context.title) and years(report.title) and not years(context.title)&years(report.title):
        return False,0.0,"conflicting_year"
    if tokens(context.title)==tokens(report.title) and entity_tokens(context.title):
        return True,1.0,"identical_headline"
    publishers=tokens(context.source_name+" "+report.source_name+" "+context.source_domain+" "+report.source_domain)
    generic=CONTENT_STOP|publishers|{"s","com","www","org","net","in","technology","sports","football",
                                  "team","movie","cinema","entertainment","company","companies",
                                  "industry","business","university"}
    def words(text):
        return {word for word in tokens(text)-generic if len(word)>2 and not word.isdigit()}
    names=lambda text:{word.casefold() for word in re.findall(r"\b[A-Z][\w'-]+",text)
                       if word.casefold() not in generic}
    name_overlap=names(context.title+" "+context.snippet)&names(report.title+" "+report.snippet)
    a,b=words(context.title),words(report.title)
    common=a&b
    title_score=len(common)/max(1,min(len(a),len(b)))
    if len(common)>=3 and title_score>=.45 and (len(name_overlap)>=2 or len(common)>=4):
        return True,round(title_score,3),"headline_overlap"
    # Compare short factual units, so a long page cannot qualify through scattered
    # keywords about unrelated events. Never use publisher words as evidence.
    def units(article):
        body=(article.snippet+" "+article.full_text)[:6000]
        return [article.title]+[part for part in re.split(r"(?<=[.!?])\s+|\n",body) if part.strip()]
    best=title_score
    for left in units(context):
        x=words(left)
        for right in units(report):
            y=words(right)
            shared=x&y
            overlap=len(shared)/max(1,min(len(x),len(y)))
            if len(shared)>=3:
                best=max(best,overlap)
            if overlap>=.4 and ((len(shared)>=3 and len(shared&name_overlap)>=2 and len(shared-name_overlap)>=1)
                                or len(shared)>=5):
                return True,round(overlap,3),"factual_sentence_overlap"
    return False,round(best,3),"insufficient_distinctive_event_overlap"

def context_matches(context,report):
    return context_assessment(context,report)[0]

def representative(group):
    return max(group,key=lambda a:(a.source_domain not in {"news.google.com","google.com"},
                                  len(a.full_text or a.snippet),a.published_at))


def article_providers(article):
    return set(article.providers or [article.provider])

def unique_reports(group):
    """One report per canonical URL, retaining all discovery-provider attribution."""
    from backend.app.news_pipeline.providers.base import canonical_url
    by_url={}
    for report in group:
        by_url.setdefault(canonical_url(report.url) or report.url,[]).append(report)
    output=[]
    for url,reports in by_url.items():
        best=representative(reports).model_copy(deep=True)
        best.url=url
        best.providers=sorted({p for report in reports for p in article_providers(report)})
        best.raw_metadata["providers"]=best.providers
        identities=[]
        for report in reports:
            entries=report.raw_metadata.get("provider_reports") or [{
                "provider":report.provider,"title":report.title,
                "published_at":report.published_at.isoformat(),
                "original_url":report.raw_metadata.get("original_url",report.url)}]
            for entry in entries:
                if entry not in identities:
                    identities.append(entry)
        best.raw_metadata["provider_reports"]=identities
        output.append(best)
    return output

@lru_cache(maxsize=1024)
def _concepts_in(text):
    return frozenset(concept for concept,terms in EVENT_CONCEPTS.items()
                     if any(matches(term,text) for term in terms))

def event_concepts(article):
    return _concepts_in(category_evidence(article.title,article.snippet,article.full_text))

GEOGRAPHY_WORDS={word for names in COUNTRY_GEOGRAPHY.values() for word in tokens(names)}
GEOGRAPHY_WORDS.update(word for group in REGION_ALIASES.values() for name in group for word in tokens(name))


def related_subject_event(a,b,ignored_subjects=()):
    """Conservative paraphrase signal, separate from broad same-entity diversity."""
    if abs((a.published_at-b.published_at).total_seconds())>86400:
        return False
    common=event_concepts(a)&event_concepts(b)
    if len(common)<2:
        return False
    geo=set(GEOGRAPHY_WORDS)
    geo.update(word for name in ignored_subjects for word in tokens(name))
    topical={term.casefold() for config in CUSTOM_CATEGORIES.values()
             for term in config["match_keywords"] if " " not in term
             and not (term.isupper() and 2<=len(term)<=5)}
    generic=CONTENT_STOP|geo|EVENT_GENERIC_SUBJECTS|topical|tokens(a.source_name+" "+b.source_name)
    def subjects(report):
        text=category_evidence(report.title,report.snippet,report.full_text)
        return {word.casefold() for word in re.findall(r"\b[A-Z][\w'-]*\b",text)
                if len(word)>1 and word.casefold() not in generic}
    shared=subjects(a)&subjects(b)
    # The subject itself cannot also count as one of the two event concepts.
    for subject in shared:
        subject_concepts={key for key,terms in EVENT_CONCEPTS.items()
                          if any(matches(term,subject) for term in terms)}
        if len(common-subject_concepts)>=2:
            return True
    return False


def _film_order(clusters):
    first,followups=[],[]
    subjects=[]
    # Apply diversity only when a specific box-office subject can be identified.
    for cluster in clusters:
        text=cluster.headline
        match=re.match(r"(.+?)\s+(?:box[ -]office|day\s+\d+)",text,re.I)
        subject=tokens(match.group(1)) if match else set()
        related=next((i for i,s in enumerate(subjects) if subject and s and subject==s),None)
        if related is None:
            subjects.append(subject)
            first.append(cluster)
        else:
            previous=first[related]
            previous_booking="advance" in previous.headline.casefold()
            current_booking="advance" in text.casefold()
            if (previous_booking and not current_booking) or (previous_booking==current_booking and cluster.latest_published_at>previous.latest_published_at):
                followups.append(previous)
                first[related]=cluster
            else:
                followups.append(cluster)
    return first+followups

CONTENT_STOP = TITLE_WORDS | {
    "says","said","news","update","updates","latest","today","yesterday","after","before",
    "over","under","into","about","that","this","their","they","its","his","her","was","were",
    "has","have","had","will","would","could","with","without","more","than","why","how",
    "world","breaking","exclusive","reportedly","reveals","announces","announced",
    "legend","situation","story","stories","wins","win","touts","new","is","are","as","by",
}

def named_phrases(text):
    from backend.app.core.constants import CUSTOM_CATEGORIES
    generic=CONTENT_STOP|{term.casefold() for config in CUSTOM_CATEGORIES.values()
                          for term in config["query_seeds"] if " " not in term}
    words=re.findall(r"[^\W\d_][\w?'-]*",text,flags=re.UNICODE)
    return {tuple(word.casefold() for word in words[i:i+2])
            for i in range(len(words)-1)
            if all(any(c.isupper() for c in word) and word.casefold() not in generic
                   for word in words[i:i+2])}

def diverse_selection(clusters,count):
    if not clusters:
        return []
    ordered=_film_order(clusters)
    contents={c.cluster_id:tokens(c.headline)-CONTENT_STOP for c in ordered}
    frequency=Counter(token for words in contents.values() for token in words)
    rare={word for word,n in frequency.items() if n<=max(2,len(ordered)//3)}
    selected=[]
    remaining=list(ordered)
    while remaining and len(selected)<count:
        def adjusted(candidate):
            repeats=sum(bool(named_phrases(candidate.headline)&named_phrases(previous.headline))
                        or len(contents[candidate.cluster_id]&contents[previous.cluster_id]&rare)>2
                        for previous in selected)
            # Same-film advance-booking followups retain the established deferral.
            film_match=re.match(r"(.+?)\s+(?:box[ -]office|day\s+\d+)",candidate.headline,re.I)
            film_repeats=any(film_match and p.headline.casefold().startswith(film_match.group(1).casefold())
                             for p in selected)
            penalty=2.0*repeats+1.0*film_repeats
            return candidate.breakthrough_score-penalty
        # Stable ordering favors actual/newer collection reports when scores tie.
        distinct=[c for c in remaining if not any(
            related_subject_event(a,b) for previous in selected
            for a in c.articles for b in previous.articles)]
        best=max(distinct or remaining,key=adjusted)
        remaining.remove(best)
        selected.append(best)
    return selected

def context_completeness(group):
    direct=[a for a in group if a.source_domain not in {"news.google.com","google.com"}]
    richest=max((len(a.full_text or a.snippet) for a in direct),default=0)
    if richest>=1000:
        return .8
    if richest>=400:
        return .5
    if not direct and max((len(a.full_text or a.snippet) for a in group),default=0)<200:
        return -.4
    return 0

def cluster_rank(articles, request):
    groups = []
    for article in sorted(articles, key=lambda a: a.published_at, reverse=True):
        matching = [group for group in groups if any(same_event(article, existing, request.region_keywords) for existing in group)]
        if not matching:
            groups.append([article])
            continue
        combined = [article]
        for group in matching:
            combined.extend(group)
            groups.remove(group)
        groups.append(unique_reports(combined))
    now = datetime.now(timezone.utc)
    output = []
    for group in groups:
        group=unique_reports(group)
        lead=representative(group)
        group=[lead]+[a for a in group if a is not lead]
        direct_domains={a.source_domain for a in group if a.source_domain not in {"news.google.com","google.com"}}
        domains=direct_domains or {a.source_domain for a in group}
        latest = max(a.published_at for a in group)
        provider_names=sorted({p for a in group for p in article_providers(a)})
        providers = len(provider_names)
        text = " ".join(a.title+" "+a.snippet for a in group).casefold()
        regions=request_regions(request)
        keyword_boost=float(bool(regions) and region_match(regions,text,request))
        recency = max(0, 1-(now-latest).total_seconds()/(request.lookback_days*86400))
        score = 2.5*log1p(len(domains))+1.5*providers+2*recency+1.5*keyword_boost+int(
            any(a.raw_metadata.get("is_top_news") for a in group))
        score+=context_completeness(group)
        score+=.3*int(any(a.raw_metadata.get("geo_match")=="explicit" for a in group))
        output.append(StoryCluster(cluster_id=sha256("|".join(sorted({a.url for a in group})).encode()).hexdigest()[:24],
            headline=group[0].title, articles=group, unique_domains=domains, provider_count=providers, providers=provider_names,
            latest_published_at=latest, breakthrough_score=round(score, 4)))
    return sorted(output, key=lambda c: (c.breakthrough_score, c.latest_published_at), reverse=True)
