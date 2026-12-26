"""HTTP-mocked parity tests. No live news, model or speech services are called."""
import io
import json
import os
import unittest
from datetime import datetime,timedelta,timezone
from unittest.mock import Mock,patch
from xml.sax.saxutils import escape
from fastapi import HTTPException
from fastapi.testclient import TestClient
from backend.app.main import app
from backend.app.core.constants import COUNTRIES,CUSTOM_CATEGORIES,AUDIO_LANGUAGES,ACCENTS
from backend.app.news_pipeline.models import BriefingRequest
from backend.app.news_pipeline.orchestrator import run_pipeline
from backend.app.news_pipeline.cache import discovery_cache,enrichment_cache
from backend.app.news_pipeline.compat import legacy_request
from backend.app.news_pipeline.providers.base import QUOTAS,normalize
from backend.app.news_pipeline.cluster_rank import cluster_rank
from backend.app.schemas.news import NewsRequest

NOW=datetime.now(timezone.utc).replace(microsecond=0)
STAMP=(NOW-timedelta(hours=1)).isoformat()
class FrozenTime(datetime):
    @classmethod
    def now(cls,tz=None):
        return NOW.astimezone(tz) if tz else NOW.replace(tzinfo=None)

class FrontendPipelineParityTests(unittest.TestCase):
    def setUp(self):
        self.client=TestClient(app)
        QUOTAS.clear();discovery_cache.data.clear();enrichment_cache.data.clear()
        self.env={key:"false" for key in (
            "ENABLE_CURRENTS","ENABLE_WORLD_NEWS","ENABLE_GDELT",
            "ENABLE_LEGACY_NEWSDATA","ENABLE_LEGACY_GNEWS")}
        self.env.update(ENABLE_NEWSCATCHER="true",ENABLE_EXA="true",
            ENABLE_GOOGLE_RSS="true",ENABLE_TAVILY="true",EXA_FREE_CREDITS_CONFIRMED="true",
            NEWSCATCHER_API_KEY="fixture",EXA_API_KEY="fixture",TAVILY_API_KEY="fixture")

    def response(self,body,text=""):
        r=Mock(status_code=200,headers={},text=text)
        r.json.return_value=body
        return r

    def provider_http(self,titles):
        first,second,thin=titles
        body=(first+". Source reporting supplies supporting facts and verified publication details. ")*14
        second_body=(second+". The report provides detailed source information and facts. ")*12
        def row(title,url,description):
            return dict(title=title,url=url,published_at=STAMP,publishedDate=STAMP,
                        description=description,source_name="Example Press")
        nc=[row(first,"https://publisher.example/first",first+". initial report.")]
        exa=[dict(row(first,"https://publisher.example/first",""),highlights=[body]),
             dict(row(second,"https://local.example/second",""),highlights=[second_body])]
        rss="<rss><channel>"+''.join(
            "<item><title>"+escape(title+" - Example Press")+"</title><link>"+
            escape(url)+"</link><pubDate>"+STAMP+"</pubDate><source>Example Press</source><description>"+
            escape(title+". initial report.")+"</description></item>"
            for title,url in [(first,"https://news.google.com/rss/articles/first"),
                              (thin,"https://news.google.com/rss/articles/thin")])+"</channel></rss>"
        def http(method,url,**kwargs):
            if url=="https://api.newscatcherapi.com/news-api/search":
                return self.response({"results":nc})
            if url=="https://api.exa.ai/search":
                return self.response({"results":exa})
            if url=="https://news.google.com/rss/search":
                return self.response({},rss)
            if url=="https://api.tavily.com/search":
                self.assertEqual(kwargs["json"]["query"],thin)
                return self.response({"results":[dict(title=thin,url="https://independent.example/thin",
                    published_date=STAMP,content=(thin+". Additional factual reporting for this same story. ")*12)]})
            self.fail("Unexpected provider endpoint")
        return http

    def test_real_pipeline_http_parity_for_three_requested_briefings(self):
        cases=[
            ("in",["Kerala"],"entertainment",[
                "Kerala Aurora cinema movie premiere announced",
                "Kochi musicians release new music album",
                "Kerala cinema festival celebrates film history"]),
            ("IN",["Karnataka"],"technology",[
                "Karnataka Aurora software chipmaker expands factory",
                "Karnataka cloud startup launches server hardware",
                "Karnataka cybersecurity data breach exposes hospital records"]),
            ("IN",[],"politics",[
                "India cabinet approves major referendum legislation",
                "India opposition party proposes parliamentary budget reform",
                "India lawmakers debate government election procedures"])]
        for country,regions,category,titles in cases:
            with self.subTest(country=country):
                self.setUp()
                canonical=BriefingRequest(country=country,region_keywords=regions,
                    category=category,lookback_days=2,num_stories=3,target_minutes=10,language="en")
                with patch.dict(os.environ,self.env,clear=True), \
                     patch("backend.app.news_pipeline.providers.base.requests.request",side_effect=self.provider_http(titles)), \
                     patch("backend.app.news_pipeline.quota.ProviderQuota.ready",return_value=True), \
                     patch("backend.app.news_pipeline.orchestrator.datetime",FrozenTime), \
                     patch("backend.app.news_pipeline.cluster_rank.datetime",FrozenTime):
                    direct,_=run_pipeline(canonical,env=self.env,use_cache=False)
                    response=self.client.post("/api/news",json=dict(country=country,
                        region_keywords=regions,category=category,categories=[canonical.category],
                        lookback_days=2,date_window="7d",max_articles=3,target_minutes=10,
                        language="en",strict_country=True,strict_category=True,auto_translate=False))
                self.assertEqual(response.status_code,200,response.text)
                data=response.json();stories=data["stories"];meta=data["pipeline_meta"]
                self.assertEqual(len(direct),3)
                self.assertEqual([s["title"] for s in stories],[c.headline for c in direct])
                self.assertEqual([s["link"] for s in stories],[c.articles[0].url for c in direct])
                self.assertEqual([s["providers"] for s in stories],[c.providers for c in direct])
                self.assertEqual([s["enriched_context"] for s in stories],[c.enriched_context for c in direct])
                self.assertEqual([s["context_characters"] for s in stories],
                                 [sum(map(len,c.enriched_context)) for c in direct])
                self.assertEqual([s["domains"] for s in stories],[sorted(c.unique_domains) for c in direct])
                self.assertEqual([s["score"] for s in stories],[c.breakthrough_score for c in direct])
                self.assertEqual(meta["returned_stories"],3)
                self.assertEqual(meta["stories"][0]["url"],"https://publisher.example/first")
                self.assertTrue(all(s["context_characters"]>600 for s in stories))
                self.assertEqual(meta["word_budget"]["target_words"],1400)
                self.assertEqual(meta["stories"][0]["providers"],["exa","google_rss","newscatcher"])
                self.assertNotIn("provider_details",data["diagnostics"])
                self.assertNotIn("body_params",json.dumps(meta))
                self.assertNotIn("headers",json.dumps(meta))
                self.check_episode_boundary(data)

    def check_episode_boundary(self,data):
        payload=dict(category=data["category"],language="en",accent="com",minutes=10,
            main_articles=[dict(title=s["title"],summary=s.get("summary",""),
                enriched_context=s["enriched_context"],cluster_id=s["cluster_id"],
                link=s["link"],source_name=s["source_name"],published_at=s["published_at"],
                providers=s["providers"],domains=s["domains"]) for s in data["stories"]],
            mini_articles=[])
        # Exit before model/voice code. Inspect the existing route's parsed input.
        with patch("backend.app.services.episode_service.create_script",
                   side_effect=HTTPException(418,"Stop before model/audio execution")) as script, \
             patch("backend.app.services.episode_service.generate_dual_host_audio") as audio:
            response=self.client.post("/api/episode",json=payload)
        self.assertEqual(response.status_code,418)
        audio.assert_not_called()
        received=script.call_args.args[0]
        self.assertEqual([s["title"] for s in received],[s["title"] for s in data["stories"]])
        self.assertEqual([s["enriched_context"] for s in received],[s["enriched_context"] for s in data["stories"]])
        self.assertEqual([s["providers"] for s in received],[s["providers"] for s in data["stories"]])

    def test_diversity_order_and_mini_order_survive_http_adapter(self):
        req=BriefingRequest(country="IN")
        clusters=[]
        for title,body,url,score in [
            ("Karnataka software headline only","","https://direct.example/mini",5),
            ("Karnataka software rich report","A detailed software report. "*30,"https://direct.example/main",10)]:
            a=normalize(dict(title=title,url=url,published_at=STAMP,description=body),"exa")
            c=cluster_rank([a],req)[0];c.breakthrough_score=score;c.enriched_context=[body] if body else []
            clusters.append(c)
        with patch("backend.app.news_pipeline.compat.run_pipeline",return_value=(
                clusters,{"providers":{"exa":"ok"},"candidates":{"exa":2},"excluded":{}})):
            response=self.client.post("/api/news",json={"country":"IN","auto_translate":False,"max_articles":2})
        self.assertEqual(response.status_code,200,response.text)
        data=response.json()
        self.assertEqual([s["title"] for s in data["stories"]],[c.headline for c in clusters])
        self.assertEqual(data["stories"][0]["rank"],1)
        self.assertEqual(data["total_main"],1);self.assertEqual(data["total_mini"],1)

    def test_empty_and_failed_runs_expose_safe_meta_without_old_results(self):
        for provider_status,expected in [("ok",404),("quota_limited",503)]:
            with self.subTest(status=provider_status),patch("backend.app.news_pipeline.compat.run_pipeline",
                return_value=([],{"providers":{"exa":provider_status},"candidates":{"exa":0},
                    "excluded":{},"provider_details":{"exa":{"headers":{"Authorization":"fixture"}}}})):
                response=self.client.post("/api/news",json={"max_articles":5,"auto_translate":False})
                self.assertEqual(response.status_code,expected)
                detail=response.json()["detail"]
                self.assertEqual(detail["pipeline_meta"]["returned_stories"],0)
                self.assertTrue(detail["pipeline_meta"]["warnings"])
                self.assertNotIn("provider_details",detail)
                self.assertNotIn("headers",json.dumps(detail))

    def test_all_country_category_requests_reach_same_contract(self):
        for country in COUNTRIES.values():
            for category in CUSTOM_CATEGORIES:
                for regions in ([],["UnlistedCity"]):
                    with self.subTest(country=country,category=category,regions=regions):
                        api=NewsRequest(country=country,category=category,categories=[category],
                            region_keywords=regions,lookback_days=2,max_articles=5,target_minutes=10)
                        direct=BriefingRequest(country=country,category=category,
                            region_keywords=regions,lookback_days=2,num_stories=5,target_minutes=10)
                        self.assertEqual(legacy_request(api),direct)
        for window,days in [("today",1),("24h",1),("7d",7),("30d",30)]:
            r=legacy_request(NewsRequest(date_window=window))
            self.assertEqual(r.lookback_days,days)
            self.assertEqual(r.today,window=="today")

    def test_native_languages_regions_and_strict_flags_reach_pipeline(self):
        for language in AUDIO_LANGUAGES.values():
            with self.subTest(language=language),patch("backend.app.news_pipeline.compat.run_pipeline",
                return_value=([],{"providers":{"exa":"ok"},"candidates":{},"excluded":{}})) as pipeline:
                response=self.client.post("/api/news",json=dict(country="IN",region_keywords=[" Kerala "],
                    category="entertainment",categories=["Entertainment & Cinema"],
                    query=" festival ",lookback_days=2,target_minutes=15,max_articles=5,
                    language=language,strict_country=True,strict_category=True,auto_translate=False))
                self.assertEqual(response.status_code,404)
                r=pipeline.call_args.args[0]
                self.assertEqual(r.region_keywords,["Kerala"]);self.assertEqual(r.language,language)
                self.assertEqual(r.query,"festival");self.assertEqual(r.target_minutes,15)
                self.assertTrue(r.strict_country and r.strict_category)
        for flag in ("strict_country","strict_category"):
            self.assertEqual(self.client.post("/api/news",json={flag:False}).status_code,422)

    def test_options_and_cors_match_public_configuration(self):
        data=self.client.get("/api/options").json()
        self.assertEqual(data["categories"],list(CUSTOM_CATEGORIES))
        self.assertEqual(data["countries"],[dict(name=k,code=v) for k,v in COUNTRIES.items()])
        self.assertEqual(data["languages"],[dict(label=k,code=v) for k,v in AUDIO_LANGUAGES.items()])
        self.assertEqual(data["accents"],[dict(label=k,tld=v) for k,v in ACCENTS.items()])
        from backend.app.core.settings import settings
        origin=settings.frontend_origins[0]
        response=self.client.options("/api/news",headers={"Origin":origin,
            "Access-Control-Request-Method":"POST","Access-Control-Request-Headers":"content-type"})
        self.assertEqual(response.headers["access-control-allow-origin"],origin)

    def test_more_than_twenty_contexts_are_not_silently_dropped(self):
        from backend.app.schemas.news import ArticlePayload
        contexts=["Factual report "+str(i) for i in range(25)]
        self.assertEqual(ArticlePayload(title="Report",enriched_context=contexts).enriched_context,contexts)

    def test_cli_multi_category_and_today_controls_match_ui_contract(self):
        import subprocess,sys
        result=subprocess.run([sys.executable,"scripts/test_pipeline.py","--country","IN",
            "--region","Karnataka","--categories","technology","science","--date-window","today",
            "--target-minutes","10","--num-stories","5"],capture_output=True,text=True,check=True)
        data=json.loads(result.stdout[result.stdout.index("{"):])
        api=legacy_request(NewsRequest(country="IN",region_keywords=["Karnataka"],
            category="Technology & Software",categories=["Technology & Software","Science & Space Exploration"],
            date_window="today",target_minutes=10,max_articles=5))
        self.assertEqual(BriefingRequest.model_validate(data),api)

    def test_explicit_legacy_and_fresh_cache_use_are_visible(self):
        article=normalize(dict(title="India software report",url="https://publisher.example/report",
            description="India software report with factual details.",published_at=STAMP),"exa")
        clusters=cluster_rank([article],BriefingRequest())
        clusters[0].enriched_context=[article.snippet]
        with patch("backend.app.news_pipeline.compat.run_pipeline",return_value=(clusters,
            {"providers":{"exa":"cached"},"candidates":{"exa":1},"excluded":{}})):
            data=self.client.post("/api/news",json={"max_articles":1,"auto_translate":False}).json()
        warnings=" ".join(data["pipeline_meta"]["warnings"])
        self.assertNotIn("legacy providers contributed",warnings)
        self.assertIn("Unexpired cached results",warnings)
        self.assertFalse(data["pipeline_meta"]["cache_policy"]["expired_entries_reused"])

    def test_category_list_controls_primary_provider_genre(self):
        with patch("backend.app.news_pipeline.compat.run_pipeline",return_value=(
            [],{"providers":{"exa":"ok"},"candidates":{},"excluded":{}})) as pipeline:
            response=self.client.post("/api/news",json={"categories":["technology"],"auto_translate":False})
        self.assertEqual(response.status_code,404)
        self.assertEqual(pipeline.call_args.args[0].category,"Technology & Software")
        self.assertEqual(pipeline.call_args.args[0].genre(),"technology")
        response=self.client.post("/api/news",json={"categories":["General","technology"]})
        self.assertEqual(response.status_code,422)
