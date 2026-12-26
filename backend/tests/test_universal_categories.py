"""Offline country/category matrix and regressions for bounded subject evidence."""
import unittest
from datetime import datetime, timezone
from unittest.mock import Mock, patch
from xml.sax.saxutils import escape
from backend.app.core.constants import (
    COUNTRIES, CUSTOM_CATEGORIES, COUNTRY_GEOGRAPHY, GOOGLE_WORLDWIDE_EDITION,
    WORLD_NEWS_CATEGORY_MAP)
from backend.app.news_pipeline.models import BriefingRequest
from backend.app.news_pipeline.providers.base import QUOTAS
from backend.app.news_pipeline.providers.google_rss import GoogleRSS
from backend.app.news_pipeline.providers.newscatcher import NewsCatcher
from backend.app.news_pipeline.providers.currents import Currents
from backend.app.news_pipeline.providers.exa import Exa
from backend.app.news_pipeline.providers.world_news import WorldNews
from backend.app.news_pipeline.providers.tavily import Tavily
from backend.app.news_pipeline.providers import world_news as world_module
from backend.app.news_pipeline.relevance import (
    category_terms, category_matches, discovery_query, natural_query, category_evidence)
from backend.app.news_pipeline.orchestrator import eligible
from backend.app.services.news_service import select_stories, matches, AMBIGUOUS
from backend.tests.test_generic_relevance import article

class UniversalCategoryTests(unittest.TestCase):
    def setUp(self):
        QUOTAS.clear()

    def test_country_category_region_matrix(self):
        """India/category cases, each exercising five mocked HTTP provider requests."""
        self.assertEqual(len(COUNTRIES), 1)
        self.assertEqual(len(CUSTOM_CATEGORIES), 24)
        for country in COUNTRIES.values():
            for region in ([], ["UnlistedCity"]):
                for name, config in CUSTOM_CATEGORIES.items():
                    with self.subTest(country=country, region=region, category=name):
                        r=BriefingRequest(country=country,region_keywords=region,category=name)
                        seed=next(term for term in config["keywords"] if term.lower() not in AMBIGUOUS)
                        title="UnlistedCity "+seed+" development"
                        genuine=article(r,title,provider="exa")
                        excluded={}
                        accepted=eligible([genuine],r,excluded)
                        self.assertEqual(len(accepted),1,excluded)
                        self.assertNotIn("unverified_geography",excluded)
                        off=article(r,"UnlistedCity routine notice",
                            "Ordinary details. "*350+seed,provider="newscatcher")
                        reasons={}
                        result=eligible([off],r,reasons)
                        if config.get("match_all"):
                            self.assertEqual(len(result),1)
                        else:
                            self.assertEqual(result,[])
                            self.assertEqual(reasons,{"category_mismatch":1})
                        # No subject country evidence, but a genuinely scoped call.
                        scoped=article(r,seed+" development",body="UnlistedCity" if country=="worldwide" and region else "",provider="exa")
                        self.assertEqual(len(eligible([scoped],r,{})),1)
                        foreign="Japan" if country!="jp" else "Canada"
                        reasons={}; samples={}
                        result=eligible([article(r,foreign+" "+seed+" development",provider="exa")],r,reasons,samples)
                        if country!="worldwide":
                            self.assertEqual(result,[])
                            self.assertEqual(reasons,{"conflicting_geography":1})
                            detail=samples["conflicting_geography"][0]
                            self.assertIn(foreign,detail["conflicting_place"])
                            self.assertFalse(detail["matched_requested_region"])
                        # Generated terms are exactly this category's configured seeds.
                        self.assertEqual(category_terms(r),[] if config.get("match_all") else list(dict.fromkeys(config["query_seeds"])))
                        self.check_provider_parameters(r,title)

    def check_provider_parameters(self,r,title):
        QUOTAS.clear()
        stamp=datetime.now(timezone.utc).isoformat()
        row={"title":title,"url":"https://publisher.example/article",
             "publishedDate":stamp,"published_at":stamp,"highlights":["Reliable details."]}
        response=Mock(status_code=200,headers={},text="<rss><channel><item><title>"+
                      escape(title)+"</title><link>https://publisher.example/article</link><pubDate>"+
                      stamp+"</pubDate><source>Publisher</source></item></channel></rss>")
        response.json.return_value={"results":[row],"news":[row],"top_news":[{"news":[row]}]}
        env={"NEWSCATCHER_API_KEY":"fixture","EXA_API_KEY":"fixture",
             "EXA_FREE_CREDITS_CONFIRMED":"true","CURRENTS_API_KEY":"fixture","WORLD_NEWS_API_KEY":"fixture"}
        providers=[GoogleRSS({}),NewsCatcher(env),Currents(env),Exa(env),WorldNews(env)]
        with patch("backend.app.news_pipeline.providers.base.requests.request",return_value=response) as http, \
             patch("backend.app.news_pipeline.quota.ProviderQuota.ready",return_value=True), \
             patch("backend.app.news_pipeline.providers.world_news.sleep"):
            for provider in providers:
                world_module._WORLD_NEXT_REQUEST=0
                rows=provider.fetch(r)
                self.assertEqual(len(rows),1,(provider.name,provider.diagnostics))
                kwargs=http.call_args.kwargs
                params=kwargs.get("params",kwargs.get("json",{}))
                name=provider.name
                expected=r.country.upper()
                if name=="google_rss":
                    expected=GOOGLE_WORLDWIDE_EDITION.upper() if r.country=="worldwide" else expected
                    self.assertEqual(params["gl"],expected)
                    self.assertEqual(params["ceid"],expected+":"+r.language)
                    self.assertEqual(params["hl"],r.language)
                    self.assertEqual(params["q"],(discovery_query(r)+" "+f"when:{r.lookback_days}d").strip())
                else:
                    field={"newscatcher":"countries","currents":"country","exa":"userLocation","world_news":"source-country"}[name]
                    if r.country=="worldwide":
                        self.assertNotIn(field,params)
                    else:
                        self.assertEqual(params[field],r.country.lower() if name=="world_news" else expected)
                    if name=="newscatcher":
                        self.assertEqual(http.call_args.args[1],"https://api.newscatcherapi.com/news-api/search")
                        self.assertEqual(kwargs["headers"],{"x-api-key":"fixture"})
                        self.assertEqual(params["languages"],r.language)
                        self.assertEqual(params["q"],discovery_query(r) or r.country.upper())
                    elif name=="currents":
                        self.assertEqual(params.get("query",""),discovery_query(r))
                        self.assertEqual(params["language"],r.language)
                    elif name=="exa":
                        self.assertEqual(params["query"],natural_query(r) or r.country.upper())
                    else:
                        self.assertEqual(params["language"],r.language)
                        if r.region_keywords:
                            mapped=WORLD_NEWS_CATEGORY_MAP[r.category]
                            self.assertEqual(params.get("categories"),mapped)
                            self.assertEqual(params["text"],"(UnlistedCity)")
        world_module._WORLD_NEXT_REQUEST=0

    def test_all_categories_native_language_seeds_and_leading_evidence(self):
        for category,config in CUSTOM_CATEGORIES.items():
            for language in ("ml","ta","hi","kn"):
                with self.subTest(category=category,language=language):
                    r=BriefingRequest(country="in",category=category,language=language)
                    if config.get("match_all"):
                        self.assertEqual(category_terms(r),[])
                        self.check_provider_parameters(r,"Neutral headline")
                        title=(CUSTOM_CATEGORIES["Science & Space Exploration"]["translated_keywords"][language][0]+" ")*12
                        self.assertEqual(len(eligible([article(r,title,provider="exa")],r,{})),1)
                        continue
                    seeds=config["translated_keywords"][language]
                    self.assertEqual(category_terms(r),seeds)
                    for english in config["keywords"]:
                        self.assertNotIn('"'+english+'"',discovery_query(r))
                    title=(seeds[0]+" ")*12
                    self.assertTrue(category_matches(r,title,title,""))
                    self.assertEqual(len(eligible([article(r,title,provider="exa")],r,{})),1)
                    other="nonmatching "*600+seeds[0]
                    self.assertFalse(category_matches(r,other,"Ordinary notice","",True))
                    self.check_provider_parameters(r,title)

    def test_science_weather_long_body_and_all_entry_points(self):
        body="Holiday forecasts and beach conditions. "*180+"research"
        request=BriefingRequest(country="IN",region_keywords=["Chennai"],category="science")
        a=article(request,"Chennai Christmas storm brings flooding",body,provider="newscatcher")
        for category,expected in (("science",False),("Weather & Natural Disasters",True),("General",True)):
            r=request.model_copy(update={"category":BriefingRequest(category=category).category})
            a=article(r,"Chennai Christmas storm brings flooding",body,provider="newscatcher")
            self.assertEqual(bool(eligible([a],r,{})),expected)
            row={"title":a.title,"description":body,"link":a.url,
                 "pubDate":a.published_at.isoformat(),"provider":"newscatcher",
                 "scope_country":"IN","requested_regions":["Chennai"],"category_scoped":True}
            self.assertEqual(bool(select_stories([row],r.topics(),"IN","","7d",datetime.now(timezone.utc),{})),expected)
        for title in [
            "How farming waste and fungi could help build habitats in outer space",
            "Watch 9News Latest Stories - Season 2026 - Space X enters the space history books",
            "Why SpaceX's historic Starship double catch changes space travel"]:
            self.assertEqual(len(eligible([article(request,title,provider="google_rss")],request,{})),1,title)
        self.assertFalse(category_matches(request,"spaceman spacecrafts","Spaceman spacecrafts",""))
        self.assertIn("isro",discovery_query(request).lower())

    def test_arc_grants_scoped_and_conflict_diagnostics(self):
        r=BriefingRequest(country="IN",region_keywords=["Chennai"],category="science")
        title="Early career scientists awarded more than $6 million in ARC grants"
        a=article(r,title,provider="exa")
        result=eligible([a],r,{})
        self.assertEqual(len(result),1)
        self.assertEqual(result[0].raw_metadata["geo_match"],"query_scoped")
        reasons={}; samples={}
        bad=article(r,"China scientists awarded research grants",provider="exa")
        self.assertEqual(eligible([bad],r,reasons,samples),[])
        self.assertEqual(samples["conflicting_geography"][0]["conflicting_place"],["China"])
        good=article(r,"Chennai scientists collaborate with China on research",provider="exa")
        self.assertEqual(len(eligible([good],r,{})),1)
        for word in ["Arcadia","grants","Frenchman","Indianapolis","Romero"]:
            for place in ["AR","CA","France","India","Rome"]:
                self.assertFalse(matches(place,word),(place,word))

    def test_config_guards_are_local_and_global_seeds_are_unbiased(self):
        blocked={"isro","nasa","nifty","sensex","mollywood","malayalam cinema","nvidia"}
        for name,config in CUSTOM_CATEGORIES.items():
            self.assertFalse(blocked & {t.lower() for t in config["keywords"]})
            guarded=name in {"Entertainment & Cinema","Pop Culture & Celebrity"}
            self.assertEqual(bool(config.get("entertainment_guard")),guarded)
            self.assertEqual(bool(config.get("excluded_headline_terms")),guarded)
        for category in ("Crime & Public Safety","Legal & Judiciary","Politics & Governance","Weather & Natural Disasters","General"):
            r=BriefingRequest(country="in",category=category)
            title="India court investigates murder during government storm preparations over window film"
            self.assertTrue(category_matches(r,title,title,"livelaw.in"),category)

    def test_tavily_date_flag_is_visible_in_safe_request_diagnostics(self):
        from backend.app.news_pipeline.cluster_rank import cluster_rank
        r=BriefingRequest(country="IN",category="science",lookback_days=2)
        cluster=cluster_rank([article(r,"Australia scientists study fungi in space")],r)[0]
        response=Mock(status_code=200,headers={},text="")
        response.json.return_value={"results":[]}
        tv=Tavily({"TAVILY_API_KEY":"fixture"})
        with patch("backend.app.news_pipeline.providers.base.requests.request",return_value=response) as http:
            tv.enrich(r,cluster)
        self.assertTrue(http.call_args.kwargs["json"]["include_published_date"])
        self.assertTrue(tv.diagnostics["requests"][0]["body_params"]["include_published_date"])
        self.assertEqual(tv.diagnostics["requests"][0]["body_params"]["time_range"],"week")

    def test_legacy_language_params_do_not_inject_english_or_empty_queries(self):
        from backend.app.services.news_service import fetch_newsdata
        from backend.app.services.providers import fetch_gnews
        response=Mock(status_code=200,headers={},text="")
        response.json.return_value={"status":"success","results":[],"articles":[]}
        for language in ("ml","ta","hi","kn","de"):
            with self.subTest(language=language), patch("requests.get",return_value=response) as http:
                fetch_newsdata("fixture","Crime & Public Safety",country_code="de",language=language)
                params=http.call_args.kwargs["params"]
                self.assertEqual(params["language"],language)
                self.assertNotIn("crime",params.get("q",""))
                self.assertNotEqual(params.get("q"),"")
                fetch_gnews("fixture","de",["Crime & Public Safety"],"",language=language)
                params=http.call_args.kwargs["params"]
                self.assertEqual(params["lang"],language)
                self.assertNotIn("crime",params.get("q",""))
                self.assertNotEqual(params.get("q"),"")
