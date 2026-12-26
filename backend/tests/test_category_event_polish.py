"""Offline regressions for separate query/match terms and paraphrased events."""
import unittest
from datetime import datetime, timedelta, timezone
from unittest.mock import Mock
from backend.app.core.constants import CUSTOM_CATEGORIES, COUNTRIES
from backend.app.news_pipeline.models import BriefingRequest
from backend.app.news_pipeline.relevance import category_terms, category_matches, discovery_query, is_entertainment
from backend.app.news_pipeline.providers.base import normalize
from backend.app.news_pipeline.cluster_rank import cluster_rank, same_event, diverse_selection
from backend.app.news_pipeline.orchestrator import eligible, run_pipeline
from backend.tests.test_generic_relevance import article

def report(title, index=0, provider="newscatcher", body="", url=None, hours=0):
    return normalize({"title":title,"url":url or f"https://publisher.example/{index}",
                      "published_at":(datetime.now(timezone.utc)-timedelta(hours=hours)).isoformat(),
                      "description":body},provider)

class CategoryPolishTests(unittest.TestCase):
    def test_all_24_categories_split_compact_queries_from_matching(self):
        for name,config in CUSTOM_CATEGORIES.items():
            with self.subTest(category=name):
                r=BriefingRequest(category=name)
                self.assertLessEqual(len(config["query_seeds"]),8)
                self.assertTrue(set(config["query_seeds"])<=set(config["match_keywords"]))
                self.assertTrue(set(config["keywords"])<=set(config["match_keywords"]))
                self.assertEqual(category_terms(r),config["query_seeds"])
                for lang in ("ml","ta","hi","kn"):
                    translated=r.model_copy(update={"language":lang})
                    self.assertEqual(category_terms(translated),config["translated_query_seeds"].get(lang,[]))
                    self.assertTrue(set(config["translated_query_seeds"].get(lang,[]))<=
                                    set(config["translated_match_keywords"].get(lang,[])))

    def test_synonyms_and_homonyms_for_all_country_presets(self):
        examples={
            "Technology & Software": [
                ("Cybercab production begins",True),
                ("A major data breach exposes customer records",True),
                ("Chipmaker opens a new fab",True),
                ("Autonomous robotics devices link cloud servers",True),
                ("A birthday party with homemade cake",False),
                ("Karnataka Tech football transfer portal opens",False)],
            "Politics & Governance": [
                ("Opposition party seeks referendum",True),
                ("Senator joins cabinet coalition",True),
                ("A birthday party delights the children",False),
                ("Dinner party and watch party schedules announced",False),
                ("Opposition party holds a birthday party",True)],
            "Science & Space Exploration": [
                ("Astronomers lead dark galaxy quest",True),
                ("Telescope detects a distant planet",True),
                ("A genome discovery explains a new species",True),
                ("Science Fiction Film Festival",False),
                ("Sci-fi film festival unveils trailers",False),
                ("Science fiction festival hosts quantum physics experiment",True)],
        }
        for country in COUNTRIES.values():
            for category,cases in examples.items():
                r=BriefingRequest(country=country,category=category)
                for title,expected in cases:
                    with self.subTest(country=country,category=category,title=title):
                        reasons={}
                        self.assertEqual(bool(eligible([article(r,title,provider="exa")],r,reasons)),expected)
                        if not expected:
                            self.assertEqual(reasons,{"category_mismatch":1})
        technology=BriefingRequest(category="technology")
        self.assertNotIn("chipmaker",discovery_query(technology))
        self.assertIn("chipmaker",CUSTOM_CATEGORIES[technology.category]["match_keywords"])

    def test_guards_never_leak_to_other_categories(self):
        self.assertFalse(is_entertainment(BriefingRequest(category="science")))
        self.assertFalse(is_entertainment(BriefingRequest(category="politics")))
        for name in ("Crime & Public Safety","Legal & Judiciary","Politics & Governance",
                     "Weather & Natural Disasters","General"):
            r=BriefingRequest(category=name)
            text="Government court investigates murder after storm at Science Fiction Film Festival birthday party"
            self.assertTrue(category_matches(r,text,text,"livelaw.in"),name)
        science=BriefingRequest(category="science")
        self.assertFalse(category_matches(science,"Nothing relevant. "*500+" quantum","Routine notice","",True))

    def test_science_guard_masks_only_the_phrase(self):
        r=BriefingRequest(category="science")
        for headline in ("Astronomers study quantum physics at a science fiction festival",
                         "Researchers discover galaxy unlike a sci-fi film"):
            self.assertTrue(category_matches(r,headline,headline,""))
        # Entertainment must retain cinema coverage that science rejects.
        r=BriefingRequest(category="entertainment")
        self.assertTrue(category_matches(r,"Science Fiction Film Festival","Science Fiction Film Festival",""))

    def test_exa_known_publisher_suffix_and_nonpublisher_safety(self):
        for domain,suffix in [("abc.net.au","ABC News"),("abcnews.go.com","ABC News"),
                              ("publisher.example","Publisher")]:
            row={"title":"Fungi help build habitats in outer space - "+suffix,
                 "url":"https://"+domain+"/story","publishedDate":"2026-12-25T05:10:59.000Z"}
            if suffix=="Publisher":
                row["source_name"]="Publisher"
            a=normalize(row,"exa")
            self.assertEqual(a.title,"Fungi help build habitats in outer space")
            self.assertTrue(a.source_name)
        a=report("Chipmaker launches processor - Next Generation",url="https://maker.example/story",provider="exa")
        self.assertEqual(a.title,"Chipmaker launches processor - Next Generation")

class EventPolishTests(unittest.TestCase):
    def bill_reports(self):
        titles=[
            "Karnataka bill bans AI marriages and denies chatbot personhood",
            "AI personhood and marriage rights targeted by Karnataka legislation",
            "Lawmakers in Karnataka propose ban on marriage to AI and legal personhood"]
        return [report(title,i,provider=["newscatcher","exa","google_rss"][i]) for i,title in enumerate(titles)]

    def test_paraphrased_bill_and_distinct_technology_events(self):
        reports=self.bill_reports()
        for other in reports[1:]:
            self.assertTrue(same_event(reports[0],other))
        distinct=[
            report("Karnataka chipmaker builds new semiconductor fab",10),
            report("Karnataka startup opens cloud server facility",11),
            report("Karnataka cybersecurity company identifies data breach",12),
            report("Karnataka autonomous robotics device enters production",13)]
        request=BriefingRequest(country="IN",region_keywords=["Karnataka"],category="technology")
        clusters=cluster_rank(reports+distinct,request)
        self.assertEqual(len(clusters),5)
        bill=next(c for c in clusters if len(c.articles)==3)
        self.assertEqual(bill.provider_count,3)
        self.assertEqual(diverse_selection(clusters,5).count(bill),1)
        self.assertEqual(len(diverse_selection(clusters,5)),5)
        # End-to-end offline ingestion keeps the five distinct events.
        scoped=[article(request,a.title,provider=a.provider) for a in reports+distinct]
        for index,a in enumerate(scoped):
            a.url=f"https://publisher.example/{index}"
        provider=Mock(name="provider")
        provider.name="newscatcher";provider.env={};provider.key_name="";provider.key=""
        provider.legacy=False;provider.status="ok";provider.diagnostics={}
        provider.quota=Mock(remaining=None);provider.fetch.return_value=scoped
        winners,diagnostics=run_pipeline(request,providers=[provider],enrichers=[],env={},use_cache=False)
        self.assertEqual(len(winners),5,diagnostics)
        self.assertEqual(sum(any("marriage" in a.title for a in c.articles) for c in winners),1)

    def test_unmerged_followups_deferred_before_distinct_stories(self):
        r=BriefingRequest(category="technology",country="IN")
        follows=[cluster_rank([a],r)[0] for a in self.bill_reports()]
        for c in follows:
            c.breakthrough_score=30
        distinct=[cluster_rank([report("Chipmaker opens fab",10)],r)[0],
                  cluster_rank([report("Cloud server security expands",11)],r)[0]]
        for c in distinct:
            c.breakthrough_score=5
        selected=diverse_selection(follows+distinct,3)
        self.assertEqual(sum(c in follows for c in selected),1)
        self.assertTrue(all(c in selected for c in distinct))
        self.assertEqual(len(diverse_selection(follows,3)),3)

    def test_soldier_reporting_failure_event_and_unrelated_military_story(self):
        first=report("GSDF failed to report soldier death to authorities",0)
        second=report("GSDF soldier deaths concealed in reporting failures",1,provider="exa")
        unrelated=report("GSDF announces soldier recruitment and budget",2)
        self.assertTrue(same_event(first,second))
        self.assertFalse(same_event(first,unrelated))
        self.assertEqual(len(cluster_rank([first,second,unrelated],BriefingRequest(country="IN",category="politics"))),2)

    def test_shared_subject_without_shared_event_not_merged(self):
        for left,right in [
            ("Orion discovers galaxy with telescope","Orion announces a software data breach"),
            ("Researchers discover dark galaxy in new study","Researchers discover rare species in new study"),
            ("AI factory launches semiconductor production","AI marriage personhood bill proposed"),
            ("Nova revenue rises after quarterly results","Nova acquires rival in takeover")]:
            self.assertFalse(same_event(report(left,0),report(right,1)),(left,right))
        first=report("AI marriage personhood bill proposed",0,hours=0)
        other=report("AI marriage personhood legislation introduced",1,hours=48)
        self.assertFalse(same_event(first,other))

    def test_canonical_url_dedup_preserves_richest_text_and_providers(self):
        url="https://publisher.example/story"
        a=report("Chipmaker opens fab",0,provider="newscatcher",body="Short.",url=url+"?utm_source=feed")
        b=report("Chipmaker opens fab",1,provider="exa",body="Rich factual detail. "*80,url=url+"#section")
        clusters=cluster_rank([a,b],BriefingRequest(category="technology"))
        self.assertEqual(len(clusters),1)
        cluster=clusters[0]
        self.assertEqual(len(cluster.articles),1)
        self.assertEqual(cluster.articles[0].url,url)
        self.assertEqual(cluster.provider_count,2)
        self.assertEqual(cluster.providers,["exa","newscatcher"])
        self.assertEqual(cluster.articles[0].providers,["exa","newscatcher"])
        self.assertGreater(len(cluster.articles[0].snippet),1000)
        self.assertEqual(len(cluster.articles[0].raw_metadata["provider_reports"]),2)
        # Input records are not mutated by clustering.
        self.assertEqual(a.providers,["newscatcher"])
