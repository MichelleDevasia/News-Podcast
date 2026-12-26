"""Cross-country and category tests use only mocked provider responses."""
import json
import subprocess
import sys
import unittest
from datetime import datetime,timezone
from unittest.mock import Mock,patch
from backend.app.core.constants import CUSTOM_CATEGORIES
from backend.app.news_pipeline.models import BriefingRequest
from backend.app.news_pipeline.relevance import (
    region_terms,category_terms,discovery_query,category_matches,provenance,request_regions)
from backend.app.news_pipeline.providers.base import normalize,QUOTAS
from backend.app.news_pipeline.providers.google_rss import GoogleRSS
from backend.app.news_pipeline.providers.newscatcher import NewsCatcher
from backend.app.news_pipeline.providers.exa import Exa
from backend.app.news_pipeline.providers.currents import Currents
from backend.app.news_pipeline.providers.world_news import WorldNews
from backend.app.news_pipeline.orchestrator import eligible
from backend.app.services.news_service import select_stories

def article(request,title,body="",provider="currents",scoped=True):
    row={"title":title,"description":body,"url":"https://example.com/report",
         "published_at":datetime.now(timezone.utc).isoformat()}
    return normalize(provenance(row,request,scoped),provider)

class GenericRelevanceTests(unittest.TestCase):
    def setUp(self):
        QUOTAS.clear()

    def test_all_aliases_resolve_canonical_group(self):
        self.assertEqual(region_terms("Keralam"),region_terms("Kerala"))
        self.assertEqual(region_terms("KOZHIKODE"),region_terms("Kerala"))
        self.assertEqual(region_terms("Texas"),("Texas",))

    def test_all_24_categories_build_their_own_terms(self):
        self.assertEqual(len(CUSTOM_CATEGORIES),24)
        for name,config in CUSTOM_CATEGORIES.items():
            request=BriefingRequest(category=name,country="IN")
            if name=="General":
                self.assertEqual(category_terms(request),[])
            else:
                self.assertTrue(set(config["query_seeds"])==set(category_terms(request)))
                self.assertTrue(discovery_query(request))
                self.assertTrue(category_matches(request," ".join(config["keywords"]),"","",False),name)

    def test_keralam_entertainment(self):
        request=BriefingRequest(country="in",region_keywords=["Keralam"],category="entertainment")
        self.assertEqual(len(eligible([article(request,"Mollywood starrer BO rises")],request,{})),1)
        self.assertIn("mollywood",discovery_query(request))
        noisy=article(request,"Kerala High Court rules on window film","Motor vehicle regulations.")
        self.assertEqual(eligible([noisy],request,{}),[])

    def test_texas_technology_targeted(self):
        request=BriefingRequest(country="IN",region_keywords=["Bengaluru"],category="technology")
        query=discovery_query(request).lower()
        self.assertIn("software",query)
        for term in ("cinema","movie","music","entertainment"):
            self.assertNotIn(term,query)
        # A title may omit the query's region; provenance is explicit and category generic.
        result=eligible([article(request,"New cybersecurity tool unveiled")],request,{})
        self.assertEqual(len(result),1)
        self.assertEqual(result[0].raw_metadata["geo_match"],"query_scoped")

    def test_munich_sports_scoped_and_conflicting_country(self):
        request=BriefingRequest(country="IN",region_keywords=["Mysuru"],category="sports")
        result=eligible([article(request,"Mysuru football club wins championship")],request,{})
        self.assertEqual(len(result),1)
        self.assertEqual(result[0].raw_metadata["geo_match"],"explicit")
        excluded={}
        self.assertEqual(eligible([article(request,"Texas football team wins championship")],request,excluded),[])
        self.assertEqual(excluded["conflicting_geography"],1)

    def test_countrywide_japan_no_entertainment_exclusion(self):
        request=BriefingRequest(country="IN",category="politics",region_keywords=[])
        result=eligible([article(request,"Supreme Court reviews government policy")],request,{})
        self.assertEqual(len(result),1)

    def test_crime_and_legal_scoped(self):
        for country,region in [("IN","Bengaluru"),("IN","Mysuru"),("IN","Kochi")]:
            for category in ["Crime & Public Safety","Legal & Judiciary"]:
                request=BriefingRequest(country=country,region_keywords=[region],category=category)
                result=eligible([article(request,region+" court considers murder and assault case")],request,{})
                self.assertEqual(len(result),1,(country,category))
        request=BriefingRequest(country="in",category="politics")
        # An India crime helper must not manufacture India attribution for generic politics.
        row={"title":"Canadian minister addresses parliament","description":"Government policy",
             "link":"https://example.com/world","pubDate":datetime.now(timezone.utc).isoformat(),
             "provider":"currents","scope_country":"in"}
        # Explicit Canada evidence takes precedence over country provenance.
        row["description"]="The minister spoke in Canada."
        excluded={}
        self.assertEqual(select_stories([row],["Politics & Governance"],"in","","7d",
                                       datetime.now(timezone.utc),excluded),[])
        self.assertEqual(excluded["conflicting_geography"],1)

    def test_english_run_counts_malayalam_script_as_language_mismatch(self):
        request=BriefingRequest(country="in",region_keywords=["Kerala"],category="entertainment")
        text="\u0d2e\u0d32\u0d2f\u0d3e\u0d33\u0d02 "*20
        excluded={}
        self.assertEqual(eligible([article(request,text,text)],request,excluded),[])
        self.assertEqual(excluded,{"language_mismatch":1})

    def test_nonenglish_queries_do_not_inject_english_seeds(self):
        request=BriefingRequest(country="IN",region_keywords=["Kochi"],category="sports",language="ml")
        self.assertTrue(category_terms(request))
        self.assertNotIn("football",discovery_query(request))
        request=request.model_copy(update={"query":"football"})
        self.assertIn("football",discovery_query(request))

    def test_query_alias_is_scope_without_region_control(self):
        request=BriefingRequest(country="in",category="entertainment",query="Keralam")
        self.assertEqual(request_regions(request),[])
        result=eligible([article(request,"Keralam BO for new starrer")],request,{})
        self.assertEqual(len(result),1)

    def test_unscoped_missing_geo_remains_rejected(self):
        request=BriefingRequest(country="IN",category="sports")
        excluded={}
        self.assertEqual(eligible([article(request,"UnlistedCity football match",scoped=False)],request,excluded),[])
        self.assertEqual(excluded["unverified_geography"],1)

    @patch("backend.app.news_pipeline.providers.base.requests.request")
    def test_provider_country_parameters(self,http):
        request=BriefingRequest(country="IN",region_keywords=["Karnataka"],category="technology")
        response=Mock(status_code=200,headers={},text="<rss><channel/></rss>")
        response.json.return_value={"results":[],"news":[]}
        http.return_value=response
        GoogleRSS({}).fetch(request)
        self.assertEqual(http.call_args.kwargs["params"]["gl"],"IN")
        Exa({"EXA_API_KEY":"fixture","EXA_FREE_CREDITS_CONFIRMED":"true"}).fetch(request)
        self.assertEqual(http.call_args.kwargs["json"]["userLocation"],"IN")
        self.assertIn("software",http.call_args.kwargs["json"]["query"])
        WorldNews({"WORLD_NEWS_API_KEY":"fixture"}).fetch(request)
        self.assertEqual(http.call_args.kwargs["params"]["source-country"],"in")
        NewsCatcher({"NEWSCATCHER_API_KEY":"fixture"}).fetch(request)
        self.assertEqual(http.call_args.args[1],"https://api.newscatcherapi.com/news-api/search")
        self.assertEqual(http.call_args.kwargs["headers"],{"x-api-key":"fixture"})
        self.assertEqual(http.call_args.kwargs["params"]["countries"],"IN")
        Currents({"CURRENTS_API_KEY":"fixture"}).fetch(request)
        self.assertEqual(http.call_args.kwargs["params"]["country"],"IN")

    @patch("backend.app.news_pipeline.providers.base.requests.request")
    def test_world_news_respects_query_without_region(self,http):
        http.return_value=Mock(status_code=200,headers={})
        http.return_value.json.return_value={"news":[]}
        request=BriefingRequest(country="in",category="entertainment",query="Kerala trailer")
        WorldNews({"WORLD_NEWS_API_KEY":"fixture"}).fetch(request)
        self.assertEqual(http.call_args.args[1],"https://api.worldnewsapi.com/search-news")
        self.assertIn("Kerala trailer",http.call_args.kwargs["params"]["text"])

    def test_cli_no_region_language_and_query(self):
        result=subprocess.run([sys.executable,"scripts/test_pipeline.py","--country","IN",
              "--no-region","--language","ml","--query","Kochi","--category","sports"],
              capture_output=True,text=True,check=True)
        data=json.loads(result.stdout[result.stdout.index("{"):])
        self.assertEqual(data["region_keywords"],[])
        self.assertEqual(data["language"],"ml")
        self.assertEqual(data["query"],"Kochi")
        for args in [["--country","IN"],["--country","IN","--region",""]]:
            result=subprocess.run([sys.executable,"scripts/test_pipeline.py",*args],
                                  capture_output=True,text=True,check=True)
            data=json.loads(result.stdout[result.stdout.index("{"):])
            self.assertEqual(data["region_keywords"],[])

    def test_scope_can_support_region_alias_from_free_query(self):
        request=BriefingRequest(country="in",category="entertainment",query="Keralam")
        result=eligible([article(request,"New starrer BO collections rise")],request,{})
        self.assertEqual(len(result),1)
        self.assertEqual(result[0].raw_metadata["keyword_match"],"query_scoped")
        self.assertEqual(result[0].raw_metadata["geo_match"],"query_scoped")

    def test_direct_pipe_suffix_preserves_explicit_source(self):
        value=article(BriefingRequest(country="in",category="entertainment"),"Malayalam cinema update")
        for publisher in ["Mathrubhumi English","Sacnilk"]:
            data={"title":"Cinema report | "+publisher,"source_name":publisher,
                  "url":"https://example.com/report","publishedDate":"2026-12-25T05:10:59.000Z"}
            parsed=normalize(data,"exa")
            self.assertEqual(parsed.title,"Cinema report")
            self.assertEqual(parsed.source_name,publisher)

    def test_national_feed_does_not_claim_category_scope(self):
        request=BriefingRequest(country="IN",category="sports")
        data={"title":"Government policy announced","description":"Parliament discusses legislation",
              "url":"https://example.com/politics","published_at":datetime.now(timezone.utc).isoformat()}
        candidate=normalize(provenance(data,request,True,topic_scoped=False),"world_news")
        self.assertEqual(eligible([candidate],request,{}),[])

    def test_nonenglish_provenance_cannot_replace_category_evidence(self):
        request=BriefingRequest(country="IN",region_keywords=["Kochi"],category="sports",language="ml")
        candidate=article(request,"Munich gewinnt das Finale","Die Mannschaft gewinnt das Spiel.")
        # An unseeded, unstructured semantic query cannot invent topic evidence.
        self.assertEqual(eligible([candidate],request,{}),[])
        candidate.raw_metadata["topic_scope"]=True
        self.assertEqual(eligible([candidate],request,{}),[])

    def test_ui_duration_conversion(self):
        from backend.app.schemas.news import NewsRequest
        from backend.app.news_pipeline.compat import legacy_request
        from backend.app.news_pipeline.script_budget import word_budget
        request=legacy_request(NewsRequest(target_minutes=10,max_articles=5))
        self.assertEqual(request.target_minutes,10)
        self.assertEqual(word_budget(request.target_minutes,request.num_stories)["target_words"],1400)
