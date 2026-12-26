"""India-only registry, fill ladder and HTTP boundary regressions. Offline only."""
import json
import os
import unittest
from datetime import datetime,timedelta,timezone
from unittest.mock import Mock,patch
from xml.sax.saxutils import escape
from fastapi.testclient import TestClient
from backend.app.main import app
from backend.app.services.news_service import AMBIGUOUS
from backend.app.core.constants import CUSTOM_CATEGORIES,COUNTRY_GEOGRAPHY,INDIA_STATES_AND_UTS
from backend.app.core.india import resolve_state,INDIA_FILM_ALIASES,DATE_WINDOW_DAYS
from backend.app.news_pipeline.models import BriefingRequest
from backend.app.news_pipeline.relevance import discovery_query,provenance,request_regions
from backend.app.news_pipeline.providers.base import normalize,QUOTAS
from backend.app.news_pipeline.providers.newscatcher import NewsCatcher
from backend.app.news_pipeline.providers.currents import Currents
from backend.app.news_pipeline.providers.exa import Exa
from backend.app.news_pipeline.providers.google_rss import GoogleRSS
from backend.app.news_pipeline.providers.world_news import WorldNews
from backend.app.news_pipeline.orchestrator import eligible,run_pipeline,build_providers
from backend.app.news_pipeline.cache import discovery_cache,enrichment_cache
from backend.app.news_pipeline.compat import legacy_request
from backend.app.news_pipeline.cluster_rank import same_event
from backend.app.schemas.news import NewsRequest
NOW=datetime.now(timezone.utc).replace(microsecond=0)
class Clock(datetime):
    @classmethod
    def now(cls,tz=None):
        return NOW.astimezone(tz) if tz else NOW.replace(tzinfo=None)

def response(data,text=""):
    result=Mock(status_code=200,headers={},text=text)
    result.json.return_value=data
    return result
def candidate(request,title,url="https://publisher.example/story",days=0,body=None,provider="exa"):
    row=dict(title=title,url=url,published_at=(NOW-timedelta(days=days,minutes=30)).isoformat(),
             description=body if body is not None else title+". Detailed factual source information.")
    return normalize(provenance(row,request,True),provider)

class IndiaContractTests(unittest.TestCase):
    def setUp(self):
        QUOTAS.clear();discovery_cache.data.clear();enrichment_cache.data.clear()
        self.client=TestClient(app)

    def test_registry_counts_aliases_and_synced_places(self):
        self.assertEqual(len(INDIA_STATES_AND_UTS),37)
        self.assertEqual(sum(e["type"]=="state" for e in INDIA_STATES_AND_UTS),28)
        self.assertEqual(sum(e["type"]=="ut" for e in INDIA_STATES_AND_UTS),8)
        self.assertEqual(INDIA_STATES_AND_UTS[0]["code"],"")
        for entry in INDIA_STATES_AND_UTS[1:]:
            self.assertEqual(resolve_state(entry["code"]),entry)
            self.assertEqual(resolve_state(entry["label"]),entry)
            self.assertTrue(entry["capital"])
            for alias in entry["aliases"]:
                self.assertIn(alias,COUNTRY_GEOGRAPHY["in"])
                owners=[s["code"] for s in INDIA_STATES_AND_UTS if alias in s["aliases"]]
                self.assertIn(resolve_state(alias)["code"],owners)
                if len(owners)==1:
                    self.assertEqual(resolve_state(alias)["code"],entry["code"])

    def test_36_by_24_state_genre_provider_matrix(self):
        env={"NEWSCATCHER_API_KEY":"fixture","EXA_API_KEY":"fixture",
             "EXA_FREE_CREDITS_CONFIRMED":"true","CURRENTS_API_KEY":"fixture","WORLD_NEWS_API_KEY":"fixture"}
        film={term for terms in INDIA_FILM_ALIASES.values() for term in terms}
        for state in INDIA_STATES_AND_UTS[1:]:
            for category,config in CUSTOM_CATEGORIES.items():
                with self.subTest(state=state["code"],category=category):
                    r=BriefingRequest(state=state["code"],category=category,num_stories=1)
                    seed=next((term for term in config["query_seeds"] if term.casefold() not in AMBIGUOUS),"news")
                    title=state["label"]+" "+seed+" development"
                    row=candidate(r,title)
                    self.assertEqual(len(eligible([row],r,{})),1)
                    bad=candidate(r,"Canadian "+seed+" development in Toronto")
                    self.assertEqual(eligible([bad],r,{}),[])
                    query=discovery_query(r).lower()
                    if not config.get("entertainment_guard"):
                        self.assertFalse(any(term in query for term in film),query)
                    stamp=NOW.isoformat()
                    item=dict(title=title,url="https://publisher.example/story",published_at=stamp,publishedDate=stamp)
                    rss="<rss><channel><item><title>"+escape(title)+"</title><link>https://publisher.example/story</link><pubDate>"+stamp+"</pubDate></item></channel></rss>"
                    reply=response({"results":[item],"news":[item],"top_news":[{"news":[item]}]},rss)
                    QUOTAS.clear()
                    with patch("backend.app.news_pipeline.providers.base.requests.request",return_value=reply) as http, \
                         patch("backend.app.news_pipeline.quota.ProviderQuota.ready",return_value=True), \
                         patch("backend.app.news_pipeline.providers.world_news.sleep"):
                        for provider in [NewsCatcher(env),Currents(env),Exa(env),GoogleRSS({}),WorldNews(env)]:
                            provider.fetch(r)
                            fields=http.call_args.kwargs.get("params",http.call_args.kwargs.get("json",{}))
                            key={"newscatcher":"countries","currents":"country","exa":"userLocation","google_rss":"gl","world_news":"source-country"}[provider.name]
                            self.assertEqual(fields[key],"in" if provider.name=="world_news" else "IN")
                            if provider.name=="google_rss":
                                self.assertEqual(fields["ceid"],"IN:en")
                            if provider.name=="newscatcher":
                                self.assertEqual(http.call_args.args[1],"https://api.newscatcherapi.com/news-api/search")
                                self.assertEqual(http.call_args.kwargs["headers"],{"x-api-key":"fixture"})

    def test_all_five_languages_and_no_industry_leak(self):
        for state in INDIA_STATES_AND_UTS[1:]:
            for language in ("en","ml","ta","hi","kn"):
                for category,config in CUSTOM_CATEGORIES.items():
                    request=BriefingRequest(state=state["code"],category=category,language=language)
                    query=discovery_query(request).casefold()
                    if not config.get("entertainment_guard") or language!="en":
                        self.assertFalse(any(t in query for values in INDIA_FILM_ALIASES.values() for t in values))
                    if language!="en":
                        for term in config["query_seeds"]:
                            self.assertNotIn('"'+term+'"',query)

    def test_indian_publisher_is_not_indian_subject(self):
        r=BriefingRequest(category="Crime & Public Safety")
        for title in ["Jerusalem police arrest suspect","Canadian police investigate Santa aircraft",
                      "Pakistan Punjab police arrest suspect"]:
            a=normalize(provenance(dict(title=title+" - Times of India",
                source_name="Times of India",description=title+" - Times of India",
                url="https://news.google.com/rss/story",published_at=NOW.isoformat()),r,True),"google_rss")
            excluded={}
            self.assertEqual(eligible([a],r,excluded),[])
            self.assertEqual(excluded,{"conflicting_geography":1})

    def test_scope_options_defaults_and_stale_foreign_input(self):
        data=self.client.get("/api/options").json()
        self.assertEqual(data["countries"],[{"code":"IN","name":"India"}])
        self.assertEqual(data["states_uts"],INDIA_STATES_AND_UTS)
        self.assertEqual({v["code"] for v in data["date_windows"]},set(DATE_WINDOW_DAYS))
        self.assertEqual(legacy_request(NewsRequest()),BriefingRequest())
        for code in ("US","JP","worldwide"):
            result=self.client.post("/api/news",json={"country":code})
            self.assertEqual(result.status_code,422)
        with patch("backend.app.news_pipeline.compat.run_pipeline",return_value=(
            [],{"providers":{"exa":"ok"},"candidates":{},"excluded":{}})) as pipeline:
            result=self.client.post("/api/news",json={"state":"Keralam"})
        self.assertEqual(result.status_code,404)
        self.assertEqual(pipeline.call_args.args[0].state,"KL")
        self.assertEqual(pipeline.call_args.args[0].country,"IN")
        self.assertEqual(pipeline.call_args.args[0].lookback_days,2)
        self.assertFalse(any(p.legacy for p in build_providers({"ENABLE_LEGACY_GNEWS":"true","ENABLE_LEGACY_NEWSDATA":"true"})))
        self.assertFalse(any(p.name=="gdelt" for p in build_providers({})))

    def fill_http(self,method,url,**kwargs):
        self.assertEqual(url,"https://api.newscatcherapi.com/news-api/search")
        params=kwargs["params"]
        regional="sikkim" in params["q"].casefold()
        titles=[
            ("Gangtok Aurora software compiler released",.1,"exact-a"),
            ("Sikkim Nebula chipmaker opens semiconductor fab",.2,"exact-b"),
            ("Namchi Vector cloud server archive expands",3,"expanded")]
        if not regional:
            titles += [("Bengaluru Quasar robotics device enters production",.3,"india"),
                       ("Jaipur school admissions open",.4,"general")]
        rows=[dict(title=t,url="https://publisher.example/"+key,
                   published_at=(NOW-timedelta(days=days)).isoformat(),
                   description=(t+". Published source facts and substantial detail. ")*12)
              for t,days,key in titles]
        rows.append(dict(title="Toronto police arrest suspect",url="https://foreign.example/story",
                         published_at=NOW.isoformat(),description="Canada police investigation."))
        return response({"results":rows})

    def test_minimum_five_uses_all_tiers_without_duplicates(self):
        r=BriefingRequest(state="SK",category="technology",lookback_days=1,num_stories=5)
        provider=NewsCatcher({"NEWSCATCHER_API_KEY":"fixture"})
        with patch("backend.app.news_pipeline.providers.base.requests.request",side_effect=self.fill_http) as http, \
             patch("backend.app.news_pipeline.quota.ProviderQuota.ready",return_value=True):
            winners,diag=run_pipeline(r,providers=[provider],enrichers=[],env={},use_cache=False)
        self.assertEqual(len(winners),5)
        self.assertEqual([w.match_scope for w in winners],
            ["exact","exact","expanded_window","india_fallback","india_top_news_fallback"])
        self.assertIn("Aurora",winners[0].headline)
        self.assertIn("Nebula",winners[1].headline)
        self.assertEqual(diag["fill_summary"],dict(requested=5,returned=5,shortfall=0,exact=2,
            expanded_window=1,india_fallback=1,india_top_news_fallback=1,
            tiers_used=["exact","expanded_window","india_fallback","india_top_news_fallback"]))
        self.assertFalse(diag["fill_attempts"][-1]["network_discovery"])
        self.assertLessEqual(http.call_count,7)
        urls=[a.url for w in winners for a in w.articles]
        self.assertEqual(len(urls),len(set(urls)))
        for i,left in enumerate(winners):
            for right in winners[i+1:]:
                self.assertFalse(any(same_event(a,b) for a in left.articles for b in right.articles))
        for cluster in winners:
            self.assertTrue(cluster.match_reason)
            self.assertTrue(all(a.match_scope==cluster.match_scope for a in cluster.articles))

    def test_fill_shortfall_is_honest_when_supply_does_not_exist(self):
        r=BriefingRequest(state="SK",category="technology",num_stories=5)
        provider=NewsCatcher({"NEWSCATCHER_API_KEY":"fixture"})
        row=dict(title="Sikkim software compiler released",url="https://publisher.example/one",
                 published_at=NOW.isoformat(),description="Sikkim software facts.")
        with patch("backend.app.news_pipeline.providers.base.requests.request",return_value=response({"results":[row]})), \
             patch("backend.app.news_pipeline.quota.ProviderQuota.ready",return_value=True):
            winners,diag=run_pipeline(r,providers=[provider],enrichers=[],env={},use_cache=False)
        self.assertEqual(len(winners),1)
        self.assertEqual(diag["fill_summary"]["shortfall"],4)

    def test_failure_does_not_block_healthy_fill_provider(self):
        import requests
        bad=Currents({"CURRENTS_API_KEY":"fixture"})
        healthy=NewsCatcher({"NEWSCATCHER_API_KEY":"fixture"})
        def http(method,url,**kwargs):
            if "currentsapi" in url:
                raise requests.ReadTimeout()
            return self.fill_http(method,url,**kwargs)
        with patch("backend.app.news_pipeline.providers.base.requests.request",side_effect=http) as transport, \
             patch("backend.app.news_pipeline.quota.ProviderQuota.ready",return_value=True):
            winners,diag=run_pipeline(BriefingRequest(state="SK",category="technology",lookback_days=1),
                providers=[bad,healthy],enrichers=[],env={},use_cache=False)
        self.assertEqual(len(winners),5)
        self.assertEqual(diag["providers"]["currents"],"failed")
        self.assertEqual(sum("currentsapi" in c.args[1] for c in transport.call_args_list),1)

    def test_api_direct_pipeline_parity_for_five_stories_in_four_indian_scopes(self):
        cases=[
            ("","politics",["India parliament approves school funding law","India opposition challenges transport budget",
                "India voters prepare municipal election","India minister opens diplomatic summit",
                "India cabinet reshuffles public health portfolio"]),
            ("KL","entertainment",["Kerala Aurora movie trailer premieres","Kochi singer announces concert tour",
                "Thrissur documentary wins film award","Kerala Nebula actor joins comedy series",
                "Kozhikode director reveals new screenplay"]),
            ("KA","technology",["Bengaluru Aurora chipmaker opens semiconductor fab","Mysuru Nebula startup launches cloud archive",
                "Mangaluru Vector software compiler unveiled","Hubballi Quasar data breach prompts cybersecurity review",
                "Karnataka Polaris robotics device begins production"]),
            ("TN","sports",["Chennai Aurora football team wins championship","Coimbatore Nebula tennis tournament opens",
                "Madurai Vector athlete takes swimming medal","Tamil Nadu Quasar basketball coach names roster",
                "Trichy Polaris hockey league announces fixtures"])]
        env={"ENABLE_CURRENTS":"false","ENABLE_GDELT":"false","ENABLE_WORLD_NEWS":"false",
             "ENABLE_TAVILY":"false","NEWSCATCHER_API_KEY":"fixture","EXA_API_KEY":"fixture",
             "EXA_FREE_CREDITS_CONFIRMED":"true","ENABLE_NEWSCATCHER":"true","ENABLE_EXA":"true",
             "ENABLE_GOOGLE_RSS":"true","ENABLE_LEGACY_NEWSDATA":"true","ENABLE_LEGACY_GNEWS":"true"}
        for state,category,titles in cases:
            with self.subTest(state=state,category=category):
                self.setUp()
                rows=[dict(title=title,url="https://publisher.example/"+str(i),
                    published_at=(NOW-timedelta(minutes=60+i)).isoformat(),
                    description=(title+". the source confirms factual details for this report. ")*14,
                    source_name="Publisher") for i,title in enumerate(titles)]
                rss="<rss><channel><item><title>"+escape(titles[0]+" - Publisher")+"</title><link>https://news.google.com/rss/first</link><pubDate>"+rows[0]["published_at"]+"</pubDate><source>Publisher</source></item></channel></rss>"
                def http(method,url,**kwargs):
                    if "newscatcherapi" in url:
                        return response({"results":rows})
                    if "exa.ai" in url:
                        return response({"results":[dict(rows[0],highlights=[rows[0]["description"]+" additional source context."]) ]})
                    if "news.google.com" in url:
                        return response({},rss)
                    self.fail("Unexpected provider request")
                request=BriefingRequest(state=state,category=category,num_stories=5,target_minutes=10)
                with patch.dict(os.environ,env,clear=True), \
                     patch("backend.app.news_pipeline.providers.base.requests.request",side_effect=http), \
                     patch("backend.app.news_pipeline.quota.ProviderQuota.ready",return_value=True), \
                     patch("backend.app.news_pipeline.orchestrator.datetime",Clock), \
                     patch("backend.app.news_pipeline.cluster_rank.datetime",Clock):
                    direct,_=run_pipeline(request,env=env,use_cache=False)
                    result=self.client.post("/api/news",json=dict(country="IN",state=state,
                        category=category,date_window="48h",max_articles=5,target_minutes=10,auto_translate=False))
                self.assertEqual(result.status_code,200,result.text)
                data=result.json();stories=data["stories"];meta=data["pipeline_meta"]
                self.assertGreaterEqual(len(direct),5)
                self.assertEqual(len(stories),len(direct))
                self.assertEqual([s["title"] for s in stories],[c.headline for c in direct])
                self.assertEqual([s["link"] for s in stories],[c.articles[0].url for c in direct])
                self.assertEqual([s["providers"] for s in stories],[c.providers for c in direct])
                self.assertEqual([s["enriched_context"] for s in stories],[c.enriched_context for c in direct])
                self.assertEqual([s["context_characters"] for s in stories],[sum(map(len,c.enriched_context)) for c in direct])
                self.assertEqual([s["match_scope"] for s in stories],[c.match_scope for c in direct])
                self.assertEqual(meta["fill_summary"]["exact"],5)
                self.assertEqual(meta["fill_summary"]["shortfall"],0)
                self.assertEqual(meta["stories"][0]["url"],"https://publisher.example/0")
                self.assertEqual(meta["stories"][0]["providers"],["exa","google_rss","newscatcher"])
                from fastapi import HTTPException
                payload=dict(category=data["category"],language="en",accent="com",target_minutes=10,
                    main_articles=[dict(title=s["title"],headline=s["title"],url=s["link"],link=s["link"],
                        enriched_context=s["enriched_context"],providers=s["providers"],
                        match_scope=s["match_scope"],match_reason=s["match_reason"]) for s in stories],
                    mini_articles=[])
                with patch("backend.app.services.episode_service.create_script",
                    side_effect=HTTPException(418,"Stop before model/audio execution")) as model:
                    self.assertEqual(self.client.post("/api/episode",json=payload).status_code,418)
                received=model.call_args.args[0]
                self.assertEqual([s["enriched_context"] for s in received],[s["enriched_context"] for s in stories])
                self.assertEqual([s["match_scope"] for s in received],[s["match_scope"] for s in stories])
                self.assertEqual([s["url"] for s in received],[s["link"] for s in stories])
                self.assertEqual(model.call_args.args[2],10)

    def test_native_country_conflicts_do_not_become_indian_via_publisher(self):
        from backend.app.core.constants import COUNTRY_NATIVE_ALIASES
        words={
            "hi":("कनाडा","भारत"),
            "ml":("കാനഡ","ഇന്ത്യ"),
            "ta":("கனடா","இந்தியா"),
            "kn":("ಕೆನಡಾ","ಭಾರತ"),
        }
        for language,(foreign,india) in words.items():
            with self.subTest(language=language):
                r=BriefingRequest(language=language)
                title=(foreign+" ")*10
                excluded={}
                a=candidate(r,title,body=title)
                self.assertEqual(eligible([a],r,excluded),[])
                self.assertEqual(excluded,{"conflicting_geography":1})
                local=candidate(r,title+" "+india,body=title+" "+india)
                self.assertEqual(len(eligible([local],r,{})),1)

    def test_multi_genre_queries_and_browser_options_snapshot(self):
        r=BriefingRequest(state="KA",categories=["technology","science"])
        query=discovery_query(r)
        self.assertIn('"software"',query)
        self.assertIn('"science"',query)
        self.assertNotIn("mollywood",query)
        from pathlib import Path
        source=Path("frontend/tests/india-options.ts").read_text(encoding="utf-8")
        snapshot=json.loads(source.removeprefix("export const INDIA_OPTIONS = ").strip().removesuffix(";"))
        self.assertEqual(snapshot,self.client.get("/api/options").json())

    def test_india_specific_category_terms_and_scoped_foreign_agencies(self):
        for category,title in [("science","ISRO prepares Gaganyaan spacecraft"),("Finance & Markets","Sensex and Nifty rise"),("sports","India cricket team wins championship")]:
            r=BriefingRequest(category=category)
            self.assertEqual(len(eligible([candidate(r,title)],r,{})),1)
        r=BriefingRequest(category="science")
        excluded={}
        self.assertEqual(eligible([candidate(r,"NASA discovers new galaxy")],r,excluded),[])
        self.assertEqual(excluded,{"conflicting_geography":1})
        self.assertEqual(len(eligible([candidate(r,"NASA and ISRO reveal NISAR research")],r,{})),1)
        general=BriefingRequest()
        self.assertEqual(eligible([candidate(general,"NASA discovers new galaxy")],general,{}),[])
        self.assertEqual(len(eligible([candidate(general,"NASA and ISRO reveal research")],general,{})),1)

    def test_film_industry_words_do_not_create_material_or_state_mismatches(self):
        r=BriefingRequest(state="KA",category="entertainment")
        self.assertEqual(eligible([candidate(r,"Mysuru sandalwood smuggling case opens")],r,{}),[])
        self.assertEqual(len(eligible([candidate(r,"Sandalwood actor wins movie award")],r,{})),1)
        request=BriefingRequest(state="KL",category="entertainment")
        # Another industry is not proof of another state. Regional query provenance
        # may legitimately return a film released in the requested state.
        self.assertEqual(len(eligible([candidate(request,"Tollywood actor premieres new movie")],request,{})),1)
