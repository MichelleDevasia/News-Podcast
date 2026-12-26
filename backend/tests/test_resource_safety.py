"""Offline regression coverage for enrichment spending and subject attribution."""
import threading
import time
import unittest
from concurrent.futures import ThreadPoolExecutor
from unittest.mock import Mock,patch
from backend.app.news_pipeline.models import BriefingRequest
from backend.app.news_pipeline.providers.base import QUOTAS,normalize
from backend.app.news_pipeline.providers.world_news import WorldNews
from backend.app.news_pipeline.providers.tavily import Tavily
from backend.app.news_pipeline.providers.google_rss import GoogleRSS
from backend.app.news_pipeline.providers import world_news as world_module
from backend.app.news_pipeline.orchestrator import run_pipeline,eligible
from backend.app.news_pipeline.cluster_rank import cluster_rank
from backend.tests.test_generic_relevance import article

class ResourceSafetyTests(unittest.TestCase):
    def setUp(self):
        QUOTAS.clear()
        world_module._WORLD_NEXT_REQUEST=0
        self.request=BriefingRequest(country="IN",category="politics",num_stories=5,lookback_days=2)

    def discovery(self,rows):
        provider=Mock()
        provider.name="newscatcher";provider.env={};provider.key_name="";provider.key=""
        provider.legacy=False;provider.status="ok";provider.diagnostics={}
        provider.quota=Mock(remaining=None);provider.fetch.return_value=rows
        return provider

    def response(self,data,status=200,text=""):
        response=Mock(status_code=status,headers={},text=text)
        response.json.return_value=data
        return response

    def test_rich_discovery_skips_all_enrichment_at_600(self):
        rows=[article(self.request,"India enacts new law",body="A"*600,provider="newscatcher")]
        tavily=Tavily({"TAVILY_API_KEY":"fixture"})
        world=WorldNews({"WORLD_NEWS_API_KEY":"fixture"});world.quota.remaining=49
        with patch.object(tavily,"enrich") as tv,patch.object(world,"enrich") as wn:
            winners,diag=run_pipeline(self.request,providers=[self.discovery(rows)],enrichers=[tavily,world],
                                      env={},use_cache=False)
        self.assertEqual(len(winners),1)
        tv.assert_not_called();wn.assert_not_called()
        self.assertEqual(diag["extract_attempts"],0)

    def test_extract_cap_and_minimum_balance(self):
        titles=["India enacts law on parliamentary seats","Indian minister unveils election policy",
                "Delhi parliament debates trade tariffs","Indian government approves budget",
                "India assembly reviews constitutional reform"]
        rows=[article(self.request,title,provider="newscatcher") for title in titles]
        for i,row in enumerate(rows):
            row.url="https://japan.example/"+str(i)
        world=WorldNews({"WORLD_NEWS_API_KEY":"fixture"});world.quota.remaining=49
        with patch.object(world,"enrich",return_value=[]) as extraction:
            winners,diag=run_pipeline(self.request,providers=[self.discovery(rows)],enrichers=[world],
                                      env={},use_cache=False)
        self.assertEqual(len(winners),5)
        self.assertEqual(extraction.call_count,2)
        self.assertEqual(diag["extract_attempts"],2)
        world.quota.remaining=3
        with patch.object(world,"enrich") as extraction:
            run_pipeline(self.request,providers=[self.discovery(rows)],enrichers=[world],env={},use_cache=False)
            extraction.assert_not_called()

    @patch("backend.app.news_pipeline.providers.base.requests.request")
    def test_world_processwide_concurrency_and_spacing(self,http):
        active=0;peak=0;starts=[]
        clock=[0.]
        lock=threading.Lock()
        def transport(*args,**kwargs):
            nonlocal active,peak
            with lock:
                active+=1;peak=max(peak,active);starts.append(clock[0])
            time.sleep(.01)
            with lock:active-=1
            return self.response({"news":[]})
        http.side_effect=transport
        providers=[WorldNews({"WORLD_NEWS_API_KEY":"fixture"}) for _ in range(2)]
        for provider in providers:provider.quota.interval=0
        with patch.object(world_module,"monotonic",side_effect=lambda:clock[0]),patch.object(
                world_module,"sleep",side_effect=lambda delay:clock.__setitem__(0,clock[0]+delay)):
            with ThreadPoolExecutor(max_workers=3) as executor:
                list(executor.map(lambda i:providers[i%2].request("GET","https://api.worldnewsapi.com/search-news"),range(3)))
        self.assertEqual(peak,1)
        self.assertEqual(len(starts),3)
        self.assertTrue(all(b-a>=1.099 for a,b in zip(starts,starts[1:])))

    @patch("backend.app.news_pipeline.providers.base.requests.request")
    def test_empty_world_top_news_falls_back_once(self,http):
        http.side_effect=[self.response({"top_news":[]}),self.response({"news":[]})]
        provider=WorldNews({"WORLD_NEWS_API_KEY":"fixture"})
        self.assertEqual(provider.fetch(self.request.model_copy(update={"category":"General","categories":[]})),[])
        self.assertEqual(http.call_count,2)
        self.assertEqual(http.call_args.args[1],"https://api.worldnewsapi.com/search-news")
        params=http.call_args.kwargs["params"]
        self.assertEqual(params["source-country"],"in")
        self.assertEqual(params["language"],"en")
        self.assertNotIn("categories",params)
        self.assertIn("earliest-publish-date",params)

    def test_subject_country_and_syndication(self):
        for title,body in [
            ("35 years of trust: Kazakhstan and China eye expanding cooperation",""),
            ("Real-life Inspector Rex: Astana police dog named 'Pet of the Year'",""),
            ("Ciro Grillo court case continues","The trial in Italy continues.")]:
            candidate=article(self.request,title,body,provider="newscatcher")
            candidate.url="https://jen.jiji.com/partners/kazinform/story"
            self.assertEqual(eligible([candidate],self.request,{}),[],title)
        for title in ["India enacts law for largest postwar cut in lower house seats",
                      "Indian government announces election policy"]:
            candidate=article(self.request,title,provider="newscatcher")
            self.assertEqual(len(eligible([candidate],self.request,{})),1)
        # A foreign-wire path is not sufficient evidence even when no country can be inferred.
        candidate=article(self.request,"Parliament considers new law",provider="newscatcher")
        candidate.url="https://jen.jiji.com/partners/adnkronos/story"
        excluded={}
        self.assertEqual(eligible([candidate],self.request,excluded),[])
        self.assertEqual(excluded["syndicated_unverified_subject"],1)
        # A local pet story must not qualify as politics through API provenance.
        self.assertEqual(eligible([article(self.request,"Tokyo police dog named Pet of the Year",
                                          provider="world_news")],self.request,{}),[])

    @patch("backend.app.news_pipeline.providers.base.requests.request")
    def test_google_429_and_captcha_cooldowns(self,http):
        for status,text in [(429,"Too many requests"),(200,"<html>Sorry, automated queries detected</html>")]:
            QUOTAS.clear()
            http.reset_mock()
            http.return_value=self.response({},status,text)
            first=GoogleRSS({})
            self.assertEqual(first.fetch(self.request),[])
            self.assertGreater(first.quota.blocked_until,time.monotonic())
            self.assertEqual(GoogleRSS({}).fetch(self.request),[])
            self.assertEqual(http.call_count,1)

    @patch("backend.app.news_pipeline.providers.base.requests.request")
    def test_tavily_general_week_clean_query(self,http):
        candidate=article(self.request,"India enacts law - Jiji Press",provider="newscatcher")
        candidate.source_name="Jiji Press"
        candidate.source_domain="jiji.com"
        cluster=cluster_rank([candidate],self.request)[0]
        http.return_value=self.response({"results":[]})
        Tavily({"TAVILY_API_KEY":"fixture"}).enrich(self.request,cluster)
        body=http.call_args.kwargs["json"]
        self.assertEqual(body["query"],"India enacts law")
        self.assertEqual(body["time_range"],"week")
        self.assertEqual(body["topic"],"general")
        self.assertEqual(body["country"],"india")

    def test_unknown_publisher_domain_stem_suffix(self):
        from datetime import datetime,timezone
        title="Bayern Munich's Kenya trip announced - Nigeria Football"
        candidate=normalize({"title":title,"source_name":"nigeriafootball.com",
            "url":"https://nigeriafootball.com/report","published_at":datetime.now(timezone.utc).isoformat()},"newscatcher")
        self.assertEqual(candidate.title,"Bayern Munich's Kenya trip announced")
        self.assertEqual(candidate.source_name,"nigeriafootball.com")

    @patch("backend.app.news_pipeline.providers.base.requests.request")
    def test_tavily_background_window_only_enriches_selected_stories(self,http):
        from datetime import datetime,timedelta,timezone
        for lookback,age in [(2,4),(10,9)]:
            with self.subTest(lookback=lookback):
                request=BriefingRequest(country="IN",region_keywords=["Mumbai"],category="business",
                                         num_stories=1,lookback_days=lookback)
                title="Mumbai Meridian announces acquisition"
                fresh=article(request,title,"Meridian announces a Mumbai acquisition.",provider="newscatcher")
                now=datetime.now(timezone.utc)
                window=max(lookback,7)
                context_rows=[
                    {"title":title,"url":"https://publisher.example/background","content":"Earlier acquisition background.",
                     "published_date":(now-timedelta(days=age)).isoformat()},
                    {"title":title,"url":"https://publisher.example/expired","content":"Expired acquisition background.",
                     "published_date":(now-timedelta(days=window+1)).isoformat()},
                    {"title":"Local weather forecast","url":"https://weather.example/rain",
                     "content":"Rain is forecast tomorrow.","published_date":now.isoformat()},
                    {"title":title,"url":"https://publisher.example/undated","content":"Undated supporting acquisition detail."},
                    {"title":title,"url":"https://publisher.example/future","content":"Future-dated acquisition background.",
                     "published_date":(now+timedelta(days=1)).isoformat()},
                ]
                http.return_value=self.response({"results":context_rows})
                enricher=Tavily({"TAVILY_API_KEY":"fixture"})
                winners,diag=run_pipeline(request,providers=[self.discovery([fresh])],
                                          enrichers=[enricher],env={},use_cache=False)
                self.assertEqual(len(winners),1)
                self.assertIn("Earlier acquisition background.",winners[0].enriched_context)
                self.assertIn("Undated supporting acquisition detail.",winners[0].enriched_context)
                self.assertNotIn("Expired acquisition background.",winners[0].enriched_context)
                self.assertNotIn("Future-dated acquisition background.",winners[0].enriched_context)
                self.assertEqual(enricher.diagnostics["context_merge"],
                                 {"received":5,"accepted":2,"unrelated":1,"outside_window":2})
                self.assertEqual(http.call_args.kwargs["json"]["topic"],"general")
                self.assertIs(http.call_args.kwargs["json"]["include_published_date"],True)
                if lookback==2:
                    self.assertEqual(http.call_args.kwargs["json"]["time_range"],"week")
                    dated=article(request,title,provider="newscatcher")
                    dated.published_at=now-timedelta(days=4)
                    excluded={}
                    self.assertEqual(eligible([dated],request,excluded),[])
                    self.assertEqual(excluded["outside_window"],1)
