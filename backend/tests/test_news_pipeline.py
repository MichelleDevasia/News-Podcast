import unittest
from datetime import datetime, timedelta, timezone
from unittest.mock import Mock, patch
from backend.app.news_pipeline.models import BriefingRequest
from backend.app.news_pipeline.providers.base import canonical_url, normalize, QUOTAS
from backend.app.news_pipeline.providers.currents import Currents
from backend.app.news_pipeline.providers.exa import Exa
from backend.app.news_pipeline.providers.newscatcher import NewsCatcher
from backend.app.news_pipeline.providers.world_news import WorldNews
from backend.app.news_pipeline.providers.tavily import Tavily
from backend.app.news_pipeline.providers.gdelt import GDELT
from backend.app.news_pipeline.providers.google_rss import GoogleRSS
from backend.app.news_pipeline.providers.legacy_gnews import LegacyGNews
from backend.app.news_pipeline.providers.legacy_newsdata import LegacyNewsData
from backend.app.news_pipeline.cluster_rank import cluster_rank
from backend.app.news_pipeline.orchestrator import run_pipeline, eligible, build_providers
from backend.app.news_pipeline.script_budget import word_budget

def row(**changes):
    result = dict(title="Kerala cinema festival announces film screenings", url="https://paper.example/festival",
        published_at=datetime.now(timezone.utc).isoformat(), description="The cinema festival opens in Kerala, India.")
    result.update(changes)
    return result

class PipelineTests(unittest.TestCase):
    def setUp(self):
        QUOTAS.clear()
        self.request = BriefingRequest(country="IN", region_keywords=["Kerala"], category="entertainment",
                                       lookback_days=2, num_stories=1)
    def response(self, data=None, status=200):
        response = Mock(status_code=status, headers={})
        response.json.return_value = data or {}
        return response

    def test_url_and_dates(self):
        self.assertEqual(canonical_url("https://example.com/a/?utm_source=x&fbclid=y&q=2#top"), "https://example.com/a?q=2")
        self.assertIsNone(normalize(row(published_at="bad"), "exa"))
        self.assertIsNone(normalize(row(url="javascript:bad"), "exa"))

    def test_budget(self):
        self.assertEqual(word_budget(7,5)["target_words"], 980)
        self.assertEqual(self.request.category, "Entertainment & Cinema")

    @patch("backend.app.news_pipeline.providers.base.requests.request")
    def test_currents_rfc3339(self, http):
        http.return_value = self.response({"news": [row()]})
        provider = Currents({"CURRENTS_API_KEY": "fixture"})
        self.assertEqual(len(provider.fetch(self.request)), 1)
        params = http.call_args.kwargs["params"]
        self.assertRegex(params["start_date"], r"T\d{2}:\d{2}:\d{2}Z$")
        self.assertIn("query", params)
        self.assertNotIn("keywords", params)
        self.assertIn(" OR ",params["query"])
        self.assertEqual(params["category"],"entertainment")
        self.assertEqual(params["country"], "IN")

    @patch("backend.app.news_pipeline.providers.base.requests.request")
    def test_skips_and_quotas(self, http):
        for cls in [Currents, Exa, NewsCatcher, WorldNews, LegacyGNews, LegacyNewsData]:
            self.assertEqual(cls({}).fetch(self.request), [])
        http.assert_not_called()
        for cls,status in [(WorldNews,402),(GDELT,429),(NewsCatcher,429)]:
            provider = cls({cls.key_name:"fixture","NEWSCATCHER_BASE_URL":"https://v3-api.newscatcherapi.com/api"})
            http.return_value = self.response(status=status)
            self.assertEqual(provider.fetch(self.request),[])
            self.assertEqual(provider.status,"quota_limited")
            calls=http.call_count
            provider.fetch(self.request)
            self.assertEqual(http.call_count,calls)

    @patch("backend.app.news_pipeline.providers.base.requests.request")
    def test_exa_credit_guard_and_lite(self, http):
        provider=Exa({"EXA_API_KEY":"fixture"})
        self.assertEqual(provider.fetch(self.request),[])
        http.assert_not_called()
        http.return_value=self.response({"results":[row(highlights=["Kerala cinema festival details"])]})
        provider.env["EXA_FREE_CREDITS_CONFIRMED"]="true"
        self.assertEqual(len(provider.fetch(self.request)),1)
        self.assertEqual(http.call_args.kwargs["json"]["type"],"lite")

    @patch("backend.app.news_pipeline.providers.base.requests.request")
    def test_world_news_nested_clusters_and_headers(self, http):
        http.return_value=self.response({"top_news":[{"id":"event1","news":[row()]}]})
        http.return_value.headers={"X-API-Quota-Left":"1"}
        provider=WorldNews({"WORLD_NEWS_API_KEY":"fixture"})
        articles=provider.fetch(self.request.model_copy(update={"region_keywords":[],"state":"","category":"General","categories":[]}))
        self.assertEqual(articles[0].external_cluster_id,"event1")
        self.assertEqual(provider.quota.remaining,1)
        cluster=cluster_rank(articles,self.request)[0]
        self.assertEqual(provider.enrich(self.request,cluster),[])
        self.assertEqual(http.call_count,1)

    def test_cluster_and_rank(self):
        a=normalize(row(external_cluster_id="event"),"world_news")
        b=normalize(row(url="https://other.example/festival",external_cluster_id="event",
                        title="Kerala cinema festival opens"),"world_news")
        duplicate=normalize(row(url=a.url+"?utm_source=x"),"exa")
        old=normalize(row(title="Kerala cinema retrospective",url="https://old.example/old",
                          published_at=(datetime.now(timezone.utc)-timedelta(days=1)).isoformat()),"currents")
        groups=cluster_rank([a,b,duplicate,old],self.request)
        self.assertEqual(len(groups),2)
        self.assertEqual(len(groups[0].unique_domains),2)
        self.assertEqual(groups[0].provider_count,2)
        self.assertGreater(groups[0].breakthrough_score,groups[1].breakthrough_score)

    def test_different_events_and_provider_ids(self):
        a=normalize(row(external_cluster_id="1",title="Kerala cinema festival in 2026"),"exa")
        b=normalize(row(external_cluster_id="1",title="Kerala cinema festival in 2025",url="https://other.example/old"),"currents")
        self.assertEqual(len(cluster_rank([a,b],self.request)),2)

    def test_dates_region_and_geography(self):
        excluded={}
        for date in ["bad", None]:
            self.assertIsNone(normalize(row(published_at=date),"currents"))
        for days in [-1,3]:
            article=normalize(row(published_at=(datetime.now(timezone.utc)-timedelta(days=days)).isoformat()),"currents")
            self.assertEqual(eligible([article],self.request,excluded),[])
        foreign=normalize(row(title="Canadian cinema festival",description="Canadian movie awards"),"currents")
        self.assertEqual(eligible([foreign],self.request,excluded),[])

    @patch("backend.app.news_pipeline.providers.base.requests.request")
    def test_winner_only_enrichment_and_no_tavily_discovery(self,http):
        http.return_value=self.response({"news":[row(),row(title="Kerala actor wins cinema award",url="https://other.example/award")]})
        discovery=Currents({"CURRENTS_API_KEY":"fixture"})
        enrichment=Mock(name="enricher")
        enrichment.name="tavily";enrichment.diagnostics={};enrichment.status="ok";enrichment.enrich.return_value=[]
        winners,diag=run_pipeline(self.request,providers=[discovery],enrichers=[enrichment],env={},use_cache=False)
        self.assertEqual(len(winners),1)
        self.assertEqual(enrichment.enrich.call_count,1)
        self.assertEqual(enrichment.enrich.call_args.args[1].cluster_id,winners[0].cluster_id)

    @patch("backend.app.news_pipeline.providers.base.requests.request")
    def test_failure_isolation_and_defaults(self,http):
        providers=build_providers({})
        self.assertFalse(any(p.legacy for p in providers))
        http.side_effect=lambda method,url,**kw: self.response({"news":[row()]}) if "currents" in url else self.response(status=429)
        winners,diag=run_pipeline(self.request,providers=[Currents({"CURRENTS_API_KEY":"fixture"}),GDELT({})],
                                 enrichers=[],env={},use_cache=False)
        self.assertEqual(len(winners),1)
        self.assertEqual(diag["providers"]["gdelt"],"quota_limited")

    @patch("backend.app.news_pipeline.providers.base.requests.request")
    def test_newscatcher_current_auth(self,http):
        http.return_value=self.response({"results":[row(story={"id":"event"})]})
        provider=NewsCatcher({"NEWSCATCHER_API_KEY":"fixture"})
        self.assertEqual(provider.fetch(self.request)[0].external_cluster_id,"event")
        self.assertEqual(http.call_args.args[1],"https://api.newscatcherapi.com/news-api/search")
        self.assertIn("x-api-key",http.call_args.kwargs["headers"])
        self.assertEqual(http.call_args.kwargs["params"]["search_window"],"2d")

    @patch("backend.app.news_pipeline.providers.base.requests.request")
    def test_discovery_cache(self,http):
        from backend.app.news_pipeline.cache import discovery_cache
        discovery_cache.data.clear()
        http.return_value=self.response({"news":[row()]})
        for _ in range(2):
            run_pipeline(self.request,providers=[Currents({"CURRENTS_API_KEY":"cache-fixture"})],
                         enrichers=[],env={},use_cache=True)
        self.assertEqual(http.call_count,1)

    @patch("backend.app.news_pipeline.providers.base.requests.request")
    def test_world_extraction_uses_verified_url(self,http):
        article=normalize(row(),"currents")
        cluster=cluster_rank([article],self.request)[0]
        provider=WorldNews({"WORLD_NEWS_API_KEY":"fixture"})
        provider.quota.remaining=10
        http.return_value=self.response({"text":"Verified facts about the festival in Kerala."})
        result=provider.enrich(self.request,cluster)
        self.assertEqual(result[0].url,article.url)
        self.assertEqual(result[0].published_at,article.published_at)
        self.assertEqual(http.call_args.kwargs["params"]["analyze"],"false")
        self.assertEqual(http.call_count,1)

    @patch("backend.app.news_pipeline.providers.base.requests.request")
    def test_tavily_request_is_basic_news(self,http):
        http.return_value=self.response({"results":[row(published_date=datetime.now(timezone.utc).isoformat(),content="Film festival details")]})
        cluster=cluster_rank([normalize(row(),"currents")],self.request)[0]
        provider=Tavily({"TAVILY_API_KEY":"fixture"})
        self.assertEqual(len(provider.enrich(self.request,cluster)),1)
        body=http.call_args.kwargs["json"]
        self.assertEqual(body["search_depth"],"basic")
        self.assertEqual(body["topic"],"general")
        self.assertFalse(body["auto_parameters"])
        self.assertEqual(provider.discover(self.request),[])

    @patch("backend.app.news_pipeline.providers.google_rss.fetch_google_news", create=True)
    def test_legacy_defaults_and_soft_region(self,unused):
        self.assertFalse(any(p.legacy for p in build_providers({})))
        self.assertTrue(any(p.name=="google_rss" for p in build_providers({})))
        self.assertFalse(any(p.name=="gnews" for p in build_providers({"ENABLE_LEGACY_GNEWS":"true"})))
        article=normalize(row(title="India film awards",description="Indian cinema awards announced.",scope_country="in",queried_topics=self.request.topics(),queried_regions=["Kerala"],queried_query="",queried_language="en"),"exa")
        self.assertEqual(len(eligible([article],self.request,{})),1)
        article.provider="currents"
        self.assertEqual(len(eligible([article],self.request,{})),1)
        article.raw_metadata.pop("scope_country")
        self.assertEqual(eligible([article],self.request,{}),[])

    @patch("backend.app.news_pipeline.providers.base.requests.request")
    def test_legacy_fallback_threshold(self,http):
        from backend.app.news_pipeline.providers.legacy_gnews import LegacyGNews
        from unittest.mock import patch
        primary=Currents({"CURRENTS_API_KEY":"fixture"})
        legacy=LegacyGNews({"GNEWS_API_KEY":"fixture"})
        http.return_value=self.response({"news":[]})
        with patch.object(legacy,"fetch",return_value=[normalize(row(),"gnews")]) as fallback:
            winners,_=run_pipeline(self.request,providers=[primary,legacy],enrichers=[],env={},use_cache=False)
            fallback.assert_not_called()
            self.assertEqual(len(winners),0)
        http.return_value=self.response({"news":[row(),row(title="Kerala film awards announced",url="https://another.example/awards")]})
        with patch.object(legacy,"fetch") as fallback:
            run_pipeline(self.request,providers=[primary,legacy],enrichers=[],env={},use_cache=False)
            fallback.assert_not_called()

    def test_prompt_receives_enriched_context(self):
        from fastapi import HTTPException
        from backend.app.services.episode_service import create_script
        import requests
        with patch("backend.app.services.episode_service.requests.post",side_effect=requests.ConnectionError()) as model:
            with self.assertRaises(HTTPException):
                create_script([{"title":"Kerala film festival","enriched_context":["The festival opens on Monday."]}],"en",10)
            messages=model.call_args.kwargs["json"]["messages"]
            self.assertIn("Monday",messages[1]["content"])
            self.assertIn("126",messages[0]["content"])

    def test_region_and_entertainment_vocabulary(self):
        from backend.app.news_pipeline.orchestrator import eligible
        for title in ["Kochi director unveils film trailer","Thrissur actor announces OTT movie",
                      "Mollywood actress wins film award","Trivandrum theatre premieres a new film"]:
            article=normalize(row(title=title,description="The movie trailer was released today."),"google_rss")
            self.assertEqual(len(eligible([article],self.request,{})),1,title)
        wrong=normalize(row(title="Kerala government releases budget",description="Tax policy announced."),"google_rss")
        self.assertEqual(eligible([wrong],self.request,{}),[])
        foreign=normalize(row(title="Hollywood actor releases trailer",description="Los Angeles movie news."),"world_news")
        self.assertEqual(eligible([foreign],self.request,{}),[])

    def test_exclusion_samples_are_bounded(self):
        from backend.app.news_pipeline.orchestrator import eligible
        samples={};excluded={}
        rows=[normalize(row(title="Foreign politics report "+str(i),description="Canadian election",
                            url="https://example.com/"+str(i)),"google_rss") for i in range(9)]
        self.assertEqual(eligible(rows,self.request,excluded,samples),[])
        self.assertEqual(excluded["region_mismatch"],9)
        self.assertEqual(len(samples["region_mismatch"]),5)
        self.assertEqual(samples["region_mismatch"][0]["provider"],"google_rss")

    def test_empty_budget_uses_requested_count(self):
        from backend.app.news_pipeline.script_budget import word_budget
        self.assertEqual(word_budget(7,0,5)["per_story_words"],164)
        self.assertEqual(word_budget(7,2,5)["per_story_words"],412)

    @patch("backend.app.news_pipeline.providers.base.requests.request")
    def test_sanitized_http_failure(self,http):
        import json
        secret="fixture-secret-1234"
        response=self.response({"error":"bad request","headers":{"Authorization":"Bearer "+secret},
                                "echo":"api_key="+secret+" request denied"},status=400)
        response.raise_for_status.side_effect=__import__("requests").HTTPError(response=response)
        http.return_value=response
        provider=Currents({"CURRENTS_API_KEY":secret})
        with self.assertLogs("news.providers",level="WARNING") as logs:
            self.assertEqual(provider.fetch(self.request),[])
        trace=provider.diagnostics["requests"][0]
        self.assertEqual(trace["http_status"],400)
        self.assertEqual(trace["endpoint"],"api.currentsapi.services/v1/search")
        dumped=json.dumps(provider.diagnostics)+" ".join(logs.output)
        self.assertNotIn(secret,dumped)
        self.assertNotIn("Authorization",dumped)
        self.assertIn("bad request",dumped)
        self.assertIn("currents",dumped)

    @patch("backend.app.news_pipeline.providers.base.requests.request")
    def test_failed_json_body_and_zero_candidates(self,http):
        import requests
        response=self.response()
        response.json.side_effect=ValueError()
        response.text="<html>provider temporarily unavailable</html>"
        http.return_value=response
        provider=GDELT({})
        self.assertEqual(provider.fetch(self.request),[])
        trace=provider.diagnostics["requests"][0]
        self.assertIn("temporarily unavailable",trace["response_body"])
        self.assertEqual(trace["reason"],"invalid_json")

    @patch("backend.app.news_pipeline.providers.base.requests.request")
    def test_world_regional_search(self,http):
        http.return_value=self.response({"news":[row()]})
        provider=WorldNews({"WORLD_NEWS_API_KEY":"fixture"})
        self.assertEqual(len(provider.fetch(self.request)),1)
        self.assertEqual(http.call_args.args[1],"https://api.worldnewsapi.com/search-news")
        params=http.call_args.kwargs["params"]
        self.assertIn("kerala",params["text"])
        self.assertLessEqual(len(params["text"]),100)
        self.assertIn("earliest-publish-date",params)

    def test_sanitizer_handles_encoded_and_nested_keys(self):
        import json
        from urllib.parse import quote
        from backend.app.news_pipeline.diagnostics import sanitize
        secret="example/key+with=padding"
        data={"text":quote(secret,safe=""),"nested":{"api-key":"unexpected-secret","headers":{"anything":"hidden"}}}
        text=json.dumps(sanitize(data,{"EXA_API_KEY":secret}))
        for value in [secret,quote(secret,safe=""),"unexpected-secret","hidden"]:
            self.assertNotIn(value,text)

class EntertainmentRegression(unittest.TestCase):
    def setUp(self):
        QUOTAS.clear()
        self.request=BriefingRequest(country="in",region_keywords=["Kerala"],category="entertainment",
                                     lookback_days=2,num_stories=2)

    @patch("backend.app.news_pipeline.providers.base.requests.request")
    def test_exa_mathrubhumi_publishedDate_highlights(self,http):
        # User-supplied Exa field shape and fractional-Z timestamp. Synthetic URLs/titles.
        results=[{"url":"https://www.mathrubhumi.com/movies/sample-"+str(i),
                  "title":"Malayalam cinema film update "+str(i),
                  "publishedDate":"2026-12-25T05:10:59.000Z",
                  "highlights":["First verified film detail.","Another film detail."]} for i in range(10)]
        http.return_value=Mock(status_code=200,headers={})
        http.return_value.json.return_value={"results":results}
        provider=Exa({"EXA_API_KEY":"fixture","EXA_FREE_CREDITS_CONFIRMED":"true"})
        normalized=provider.fetch(self.request)
        self.assertEqual(len(normalized),len(results))
        self.assertEqual(provider.diagnostics["normalized_candidates"],10)
        self.assertEqual(normalized[0].published_at.tzinfo,timezone.utc)
        self.assertIn("Another film detail.",normalized[0].snippet)
        self.assertIn("Another film detail.",normalized[0].full_text)

    def test_rss_suffixes_and_pinkvilla_merge(self):
        title="Athimanoharam Box Office Collection Day 2"
        direct=normalize(row(title=title,url="https://www.pinkvilla.com/entertainment/film",
                             source_name="Pinkvilla",text="Detailed verified reporting. "*30),"newscatcher")
        for separator in [" - "," | "]:
            rss=normalize(row(title=title+separator+"Pinkvilla",url="https://news.google.com/rss/articles/123",
                              source_id="Pinkvilla",description=title),"google_rss")
            self.assertEqual(rss.title,title)
            self.assertEqual(rss.source_name,"Pinkvilla")
            clusters=cluster_rank([rss,direct],self.request)
            self.assertEqual(len(clusters),1)
            self.assertEqual(clusters[0].provider_count,2)
            self.assertEqual(len(clusters[0].articles),2)
            self.assertEqual(clusters[0].articles[0].url,direct.url)
            self.assertEqual(clusters[0].headline,title)
            self.assertEqual(clusters[0].unique_domains,{"www.pinkvilla.com"})

    def test_sunblock_legal_noise(self):
        title="Car Involved In Mangalapuram Rape Case Had Sunblock Film Above Limits Set By Motor Vehicle Rules: Kerala High Court - Live Law"
        article=normalize(row(title=title,url="https://www.livelaw.in/court-case",
                              description="The Kerala High Court considered motor vehicle rules."),"google_rss")
        self.assertEqual(eligible([article],self.request,{}),[])
        from backend.app.news_pipeline.relevance import entertainment_match
        for material in ["sunblock","tint","window","plastic","thin","protective","solar"]:
            self.assertFalse(entertainment_match("Kerala "+material+" film regulations"))
        self.assertTrue(entertainment_match("Malayalam actor faces assault case"))

    def test_targeted_regional_query_is_explicit_inference(self):
        article=normalize(row(title="Athimanoharam Box Office Collection Day 2",description="The movie opens strongly.",
                              queried_regions=["Kerala"],queried_category="Entertainment & Cinema",scope_country="in",queried_topics=self.request.topics(),queried_query="",queried_language="en"),"google_rss")
        selected=eligible([article],self.request,{})
        self.assertEqual(len(selected),1)
        self.assertEqual(selected[0].raw_metadata["geo_match"],"query_scoped")
        self.assertEqual(selected[0].raw_metadata["verified_countries"],[])
        unrelated=normalize(row(title="Los Angeles movie box office",queried_regions=["Kerala"],
                                queried_category="Entertainment & Cinema",description="Hollywood movie update."),"google_rss")
        self.assertEqual(eligible([unrelated],self.request,{}),[])

    def test_keralam_and_kozhikode(self):
        for region in ["Keralam","Kozhikode"]:
            article=normalize(row(title=region+" cinema festival",description="New movie screenings."),"currents")
            self.assertEqual(len(eligible([article],self.request,{})),1)

    def test_diversity_prioritizes_actual_newer_collection(self):
        from backend.app.news_pipeline.cluster_rank import diverse_selection
        articles=[normalize(row(title=title,url="https://example.com/"+str(i),
                    published_at=(datetime.now(timezone.utc)-timedelta(hours=age)).isoformat()),"newscatcher")
                  for i,(title,age) in enumerate([
                    ("Athimanoharam Box Office Collection Day 1 advance booking",10),
                    ("Athimanoharam Box Office Collection Day 1",1),
                    ("Anotherfilm Box Office Collection Day 2",2)])]
        clusters=cluster_rank(articles,self.request)
        self.assertEqual(len(clusters),3)
        result=diverse_selection(clusters,2)
        self.assertEqual(len(result),2)
        self.assertTrue(any("Anotherfilm" in c.headline for c in result))
        self.assertFalse(any("advance" in c.headline for c in result))

    @patch("backend.app.news_pipeline.providers.base.requests.request")
    def test_tavily_undated_content_and_cached_merge(self,http):
        from backend.app.news_pipeline.cache import enrichment_cache
        enrichment_cache.data.clear()
        title="Athimanoharam Box Office Collection Day 2"
        direct=normalize(row(title=title,url="https://pinkvilla.com/film",description="Kerala movie report."),"newscatcher")
        rss=normalize(row(title=title+" - Pinkvilla",url="https://news.google.com/rss/articles/film",
                          source_id="Pinkvilla",description="Kerala movie report."),"google_rss")
        provider=Mock()
        provider.name="google_rss";provider.env={};provider.key="";provider.key_name="";provider.legacy=False
        provider.status="ok";provider.diagnostics={};provider.quota=Mock(remaining=None)
        provider.fetch.return_value=[rss]
        content="Verified detailed reporting about the movie. "*20
        http.return_value=Mock(status_code=200,headers={})
        http.return_value.json.return_value={"results":[{"title":title,"url":direct.url,"content":content}]}
        for _ in range(2):
            tavily=Tavily({"TAVILY_API_KEY":"fixture"})
            winners,diag=run_pipeline(self.request,providers=[provider],enrichers=[tavily],
                                      env={},use_cache=True)
            self.assertEqual(len(winners),1)
            self.assertIn(content.strip(),winners[0].enriched_context)
            self.assertEqual(winners[0].context_sources[0]["publication_date_status"],"unverified")
        self.assertEqual(http.call_count,1)
        self.assertEqual(http.call_args.kwargs["json"]["query"],title)

    @patch("backend.app.news_pipeline.providers.base.requests.request")
    def test_gdelt_timeout_nonfatal(self,http):
        import requests
        http.side_effect=requests.ReadTimeout()
        provider=GDELT({})
        self.assertEqual(provider.fetch(self.request),[])
        self.assertEqual(provider.status,"failed")
        self.assertEqual(http.call_args.kwargs["timeout"],(3,9))
        query=http.call_args.kwargs["params"]["query"]
        self.assertIn(" OR ",query)
        self.assertNotIn('"entertainment"',query)

    @patch("backend.app.news_pipeline.providers.base.requests.request")
    def test_newscatcher_query_only_preserves_endpoint_and_auth(self,http):
        http.return_value=Mock(status_code=200,headers={})
        http.return_value.json.return_value={"results":[]}
        provider=NewsCatcher({"NEWSCATCHER_API_KEY":"fixture"})
        provider.fetch(self.request)
        self.assertEqual(http.call_args.args[1],"https://api.newscatcherapi.com/news-api/search")
        self.assertEqual(http.call_args.kwargs["headers"],{"x-api-key":"fixture"})
        self.assertIn(" OR ",http.call_args.kwargs["params"]["q"])
        self.assertIn('"box office"',http.call_args.kwargs["params"]["q"])

    def test_distinct_films_and_context_days_do_not_merge(self):
        from backend.app.news_pipeline.cluster_rank import context_matches
        a=normalize(row(title="Vijay film trailer released in Kerala",url="https://example.com/a"),"newscatcher")
        b=normalize(row(title="Ajith film trailer released in Kerala",url="https://example.com/b"),"google_rss")
        self.assertEqual(len(cluster_rank([a,b],self.request)),2)
        a.title="Athimanoharam box office collection day 2"
        b.title="Athimanoharam box office collection day 1"
        self.assertFalse(context_matches(a,b))

    def test_rss_last_suffix_preserves_title_internal_separator(self):
        article=normalize(row(title="Athimanoharam trailer | Malayalam cinema - Pinkvilla",
                              source_name="pinkvilla.com",url="https://news.google.com/rss/film"),"google_rss")
        self.assertEqual(article.title,"Athimanoharam trailer | Malayalam cinema")
        self.assertEqual(article.source_name,"Pinkvilla")
