"""Regressions from cross-country live discovery. All provider HTTP is mocked."""
import unittest
from datetime import datetime,timedelta,timezone
from unittest.mock import Mock,patch
import requests
from backend.app.core.constants import CUSTOM_CATEGORIES
from backend.app.news_pipeline.models import BriefingRequest,ContextEvidence
from backend.app.news_pipeline.providers.base import QUOTAS,normalize
from backend.app.news_pipeline.providers.world_news import WorldNews
from backend.app.news_pipeline.providers.newscatcher import NewsCatcher
from backend.app.news_pipeline.providers.tavily import Tavily
from backend.app.news_pipeline.providers.gdelt import GDELT
from backend.app.news_pipeline.relevance import provenance,discovery_query
from backend.app.news_pipeline.orchestrator import eligible,run_pipeline
from backend.app.news_pipeline.cluster_rank import cluster_rank,diverse_selection,context_assessment
from backend.app.news_pipeline.cache import enrichment_cache
from backend.tests.test_generic_relevance import article

def report(title,body="",provider="exa",url="https://publisher.example/report",hours=0):
    return normalize({"title":title,"url":url,"description":body,
                      "published_at":(datetime.now(timezone.utc)-timedelta(hours=hours)).isoformat()},provider)

class GlobalRankingTests(unittest.TestCase):
    def setUp(self):
        QUOTAS.clear()
        enrichment_cache.data.clear()

    def test_athletics_cannot_pass_as_technology_on_provenance(self):
        request=BriefingRequest(country="IN",region_keywords=["Karnataka"],category="technology")
        for title in ["Karnataka Tech Transfer Portal","Karnataka Tech football","Virginia Tech basketball coach leaves roster"]:
            excluded={}
            self.assertEqual(eligible([article(request,title)],request,excluded),[])
            self.assertEqual(excluded["category_mismatch"],1)
        for title in ["Karnataka software startup builds AI semiconductor chips","Karnataka Tech develops software for AI chip design"]:
            self.assertEqual(len(eligible([article(request,title)],request,{})),1)
        terms=CUSTOM_CATEGORIES["Technology & Software"]["keywords"]
        self.assertNotIn("tech",terms)
        self.assertNotIn("app",terms)
        self.assertIn("mobile app",terms)

    def test_global_sports_query_has_no_regional_seed_crowding(self):
        request=BriefingRequest(country="IN",category="sports")
        self.assertIn("cricket",discovery_query(request))
        self.assertIn("championship",discovery_query(request))
        for topic in ["Crime & Public Safety","Legal & Judiciary"]:
            request=BriefingRequest(country="IN",category=topic,region_keywords=["Karnataka"])
            self.assertTrue(eligible([article(request,"Karnataka football coach appears in court after being arrested for assault")],request,{}))

    def test_region_evidence_overrides_foreign_country_mentions(self):
        request=BriefingRequest(country="IN",region_keywords=["Mysuru"],category="sports")
        for title in ["France legend touts Michael Olise's situation at Mysuru Rangers",
                      "Robert Lewandowski weighs Mysuru Rangers and Man United",
                      "Robert Lewandowski discusses Bayern and Man United"]:
            result=eligible([article(request,title,body="Football club and player developments.")],request,{})
            self.assertEqual(len(result),1,title)
            if "Mysuru" in title:
                self.assertEqual(result[0].raw_metadata["geo_match"],"explicit")
                self.assertIn("in",result[0].raw_metadata["verified_countries"])
            else:
                self.assertEqual(result[0].raw_metadata["geo_match"],"query_scoped")
        excluded={}
        self.assertEqual(eligible([article(request,"France football team wins")],request,excluded),[])
        self.assertEqual(excluded["conflicting_geography"],1)

    def test_requested_alias_is_country_support(self):
        request=BriefingRequest(country="in",region_keywords=["Keralam"],category="entertainment")
        result=eligible([article(request,"France movie festival welcomes Mollywood stars")],request,{})
        self.assertEqual(len(result),1)
        self.assertIn("in",result[0].raw_metadata["verified_countries"])

    def test_context_bonus_and_redirect_penalty(self):
        request=BriefingRequest(country="IN",category="technology")
        date=datetime.now(timezone.utc).isoformat()
        rich=normalize({"title":"Aurora chip factory expands","url":"https://exa.example/full","published_at":date,
                        "highlights":["Detailed semiconductor reporting. "*60]},"exa")
        bare=normalize({"title":"Other chip factory expands","url":"https://news.google.com/rss/123",
                        "published_at":date,"description":"Headline only. "*5},"google_rss")
        clusters=cluster_rank([bare,rich],request)
        self.assertEqual(len(clusters),2)
        self.assertEqual(clusters[0].articles[0].provider,"exa")
        self.assertGreater(clusters[0].breakthrough_score-clusters[1].breakthrough_score,1.1)

    def test_diversity_applies_to_teams_and_products(self):
        for subject in ["Bayern Mysuru","Aurora Devices"]:
            request=BriefingRequest(country="IN",category="sports")
            titles=[subject+" signs midfielder",subject+" changes contract",subject+" builds training centre",
                    "Other Organization announces science project"]
            clusters=cluster_rank([report(t,url="https://example.com/"+str(i)) for i,t in enumerate(titles)],request)
            # Give the repeat entity slightly stronger raw rank. Diversity should still
            # make room for a distinct on-topic subject.
            for c in clusters:
                c.breakthrough_score=6 if c.headline.startswith(subject) else 5.5
            result=diverse_selection(clusters,2)
            self.assertTrue(any(c.headline.startswith("Other Organization") for c in result))

    def test_paraphrased_topic_sentence_context(self):
        original=report("Karnataka Gridware announces new semiconductor factory in Austin",
                        "Gridware will build a chip factory in Austin and create manufacturing jobs.",
                        provider="google_rss",url="https://news.google.com/rss/gridware")
        context=ContextEvidence(title="Chip investment brings jobs to the capital",
             url="https://independent.example/austin-investment",source_name="Independent",source_domain="independent.example",
             snippet="Gridware is opening a semiconductor factory in Austin, creating manufacturing jobs.",
             provider="tavily")
        match,score,reason=context_assessment(context,original)
        self.assertTrue(match,(score,reason))
        unrelated=context.model_copy(update={"title":"Austin weekend weather forecast",
                        "snippet":"Thunderstorms are expected in Austin during the weekend."})
        self.assertFalse(context_assessment(unrelated,original)[0])

    @patch("backend.app.news_pipeline.providers.base.requests.request")
    def test_tavily_cached_sentence_merge_and_rejected_samples(self,http):
        request=BriefingRequest(country="IN",region_keywords=["Karnataka"],category="technology",num_stories=1,lookback_days=2)
        original=article(request,"Karnataka Gridware announces semiconductor factory in Austin",
                         "Gridware plans a chip factory in Austin, creating manufacturing jobs.",provider="google_rss")
        original.url="https://news.google.com/rss/gridware"
        provider=Mock(name="discovery")
        provider.name="google_rss";provider.env={};provider.key="";provider.key_name=""
        provider.legacy=False;provider.status="ok";provider.diagnostics={};provider.quota=Mock(remaining=None)
        provider.fetch.return_value=[original]
        content="Gridware is opening a semiconductor factory in Austin, creating manufacturing jobs."
        results=[{"title":"Chip investment brings jobs","url":"https://independent.example/austin","content":content}]
        results += [{"title":"Austin weather forecast "+str(i),"url":"https://weather.example/"+str(i),
                     "content":"Rain is predicted in Austin."} for i in range(4)]
        http.return_value=Mock(status_code=200,headers={})
        http.return_value.json.return_value={"results":results}
        for _ in range(2):
            enricher=Tavily({"TAVILY_API_KEY":"fixture"})
            winners,diag=run_pipeline(request,providers=[provider],enrichers=[enricher],env={},use_cache=True)
            self.assertIn(content,winners[0].enriched_context)
            rejected=diag["provider_details"]["tavily"]["rejected_samples"]
            self.assertEqual(len(rejected),3)
            self.assertEqual(set(rejected[0]),{"headline","domain","overlap_score","reason"})
        self.assertEqual(http.call_count,1)
        self.assertEqual(http.call_args.kwargs["json"]["time_range"],"week")

    @patch("backend.app.news_pipeline.providers.base.requests.request")
    def test_world_news_categories(self,http):
        http.return_value=Mock(status_code=200,headers={})
        http.return_value.json.return_value={"news":[]}
        for country,region,category in [("IN","Karnataka","technology"),("IN","Mysuru","sports")]:
            WorldNews({"WORLD_NEWS_API_KEY":"fixture"}).fetch(
                BriefingRequest(country=country,region_keywords=[region],category=category))
            self.assertEqual(http.call_args.kwargs["params"]["categories"],category)

    @patch("backend.app.news_pipeline.providers.base.requests.request")
    def test_provider_timeouts_and_extractor_redirect_skip(self,http):
        request=BriefingRequest(country="IN",region_keywords=["Karnataka"],category="technology")
        http.side_effect=requests.ReadTimeout()
        nc=NewsCatcher({"NEWSCATCHER_API_KEY":"fixture"})
        self.assertEqual(nc.fetch(request),[])
        self.assertEqual(http.call_args.kwargs["timeout"],(3,15))
        self.assertEqual(http.call_args.args[1],"https://api.newscatcherapi.com/news-api/search")
        GDELT({}).fetch(request)
        self.assertEqual(http.call_args.kwargs["timeout"],(3,9))
        cluster=cluster_rank([report("Factory news",provider="google_rss",url="https://news.google.com/rss/1")],request)[0]
        world=WorldNews({"WORLD_NEWS_API_KEY":"fixture"});world.quota.remaining=10
        before=http.call_count
        self.assertEqual(world.enrich(request,cluster),[])
        self.assertEqual(http.call_count,before)
        cluster=cluster_rank([report("Factory news")],request)[0]
        self.assertEqual(world.enrich(request,cluster),[])
        self.assertEqual(world.status,"enrichment_failed")
