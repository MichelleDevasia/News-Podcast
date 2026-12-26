import unittest
from datetime import datetime,timedelta,timezone
from unittest.mock import patch
from backend.app.services.news_service import EDITIONS,fetch_google_news,select_stories
from backend.app.services.nlp_service import translate_to_target_lang

NOW=datetime(2026,12,24,12,tzinfo=timezone.utc)
def report(**changes):
    return dict(dict(title="India cricket championship final draws record crowds",description="Fans gather in Mumbai.",
        link="https://press.example/story",source_id="Press",pubDate=NOW.isoformat()),**changes)
def select(rows,window="7d",country="in",categories=("Sports & Athletics",)):
    return select_stories(rows,categories,country,"",window,NOW,{})

class IntegrityTests(unittest.TestCase):
    def test_geography(self):
        self.assertEqual(select([report(feed_region="us")])[0]["country"],["in"])
        ambiguous=report(title="Cricket championship ends",description="",country=["in"],feed_region="in")
        self.assertFalse(select([ambiguous]))
        self.assertEqual(select([ambiguous],country="worldwide")[0]["country"],[])

    @patch("backend.app.services.news_service.requests.get")
    def test_editions_and_rss(self,get):
        get.return_value.content=b"<rss><channel><item><title>India cooks - Local Press</title><source>Local Press</source><description>India cooks</description><link>https://example.com/news</link></item></channel></rss>"
        for region in EDITIONS:
            article=fetch_google_news("news",region)[0]
            self.assertEqual(get.call_args.kwargs["params"]["gl"],region.upper())
            self.assertEqual(article["source_id"],"Local Press")
            self.assertFalse(select([dict(article,pubDate=NOW.isoformat())]))
        with self.assertRaises(ValueError): fetch_google_news("news","unsupported")

    def test_categories(self):
        cats=["Sports & Athletics","Food & Culinary Arts"]
        self.assertTrue(select([report(title="India cooking contest")],categories=cats))
        for title in ["India cooking contest","India player update"]:
            self.assertFalse(select([report(title=title)]))

    def test_dates(self):
        for window,age in [("today",12),("24h",24),("7d",168),("30d",720)]:
            cutoff=NOW-timedelta(hours=age)
            self.assertTrue(select([report(pubDate=cutoff.astimezone(timezone(timedelta(hours=5))).isoformat())],window))
            self.assertFalse(select([report(pubDate=(cutoff-timedelta(seconds=1)).isoformat())],window))
        for value in ["bad",None,(NOW+timedelta(seconds=1)).isoformat()]:
            self.assertFalse(select([report(pubDate=value)]))

    def test_normalization(self):
        story=select([report(title="India cricket &amp; football",description="<b>India cricket &amp; football</b>")])[0]
        self.assertEqual(story["description"],"")
        self.assertEqual(story["title"],"India cricket & football")
        self.assertEqual(select([report(description=None)])[0]["description"],"")
        self.assertFalse(select([report(link="javascript:invalid")]))

    def test_coverage(self):
        article=report()
        related=report(title=article["title"]+" today",source_id="Local Press",link="https://local.example/final")
        self.assertEqual(len(select([article,article,related])[0]["coverage"]),2)
        different=report(title="India cricket championship final in 2025",link="https://example.com/2025")
        self.assertEqual(len(select([article,different])),2)

    @patch("backend.app.services.nlp_service.GoogleTranslator")
    def test_translation_validation(self,provider):
        translate=provider.return_value.translate
        translate.return_value="भारत सरकार ने आज संसद में नई योजना की घोषणा की है।"
        self.assertEqual(translate_to_target_lang("India","hi"),translate.return_value)
        for output in ["English text","",None]:
            translate.return_value=output
            with self.assertRaises(ValueError): translate_to_target_lang("India","hi")
        translate.side_effect=RuntimeError()
        with self.assertRaises(ValueError): translate_to_target_lang("India","hi")

    @patch("backend.app.news_pipeline.compat.fetch_for_ui")
    @patch("backend.app.main.translate_to_target_lang")
    def test_partial_translation(self,translator,pipeline):
        from fastapi.testclient import TestClient
        from backend.app.main import app
        date=datetime.now(timezone.utc).isoformat()
        reports=[]
        for index in range(2):
            reports.append(dict(title="India railway announcement "+str(index), description="The railway line opens Monday.",
                link="https://press.example/"+str(index),source_id="Press",pubDate=date,score=2-index,
                coverage=[{"provider":"currents","publisher":"Press"}],country=["in"],
                enriched_context=["The railway line opens Monday."],context_sources=[]))
        pipeline.return_value=(reports,{"providers":{"currents":"ok"},"article_providers":["currents"],"excluded":{}})
        translator.side_effect=["translated title",ValueError("summary failed"),"valid title","valid summary"]
        result=TestClient(app).post("/api/news",json={"language":"hi"})
        self.assertEqual(result.status_code,200)
        self.assertEqual(result.json()["status"],"partial")
        self.assertEqual(result.json()["total_main"],2)
        self.assertEqual(result.json()["stories"][0]["translation_status"],"failed")
        self.assertEqual(result.json()["stories"][0]["title"],reports[0]["title"])
        self.assertEqual(result.json()["diagnostics"]["translation_failures"],1)

class IndianCrimeRegression(unittest.TestCase):
    def test_events_not_publisher_location(self):
        cases=[
            ("Canadian police serve up festive mystery with investigation into Santa's aircraft","Hindustan Times",False),
            ("Jerusalem protests escalate as police deploy water cannons, 13 arrested","The Times of India",False),
            ("Seven arrested in investment fraud, Delhi Police conduct week-long operation in Assam","The Hindu",True),
            ("Mumbai Police investigate fraud case","Foreign Press",True),
            ("Police arrest suspect after robbery","The Times of India",False),
        ]
        for provider in ["newsdata","google_news_rss"]:
            for title,publisher,expected in cases:
                with self.subTest(provider=provider,title=title):
                    article=report(title=title,description=title+"&nbsp;&nbsp;"+publisher,source_id=publisher,
                                   provider=provider,feed_region="in",country=["in"])
                    result=select([article],categories=["Crime & Public Safety"])
                    self.assertEqual(bool(result),expected)
                    if result:self.assertTrue(result[0]["coverage"][0]["event_location_evidence"])

class USLocalCoverage(unittest.TestCase):
    def test_us_state_evidence(self):
        for title in ["Oregon officer charged after shooting","Oklahoma police investigate assault",
                      "Michigan City man faces criminal charges","Universal Orlando death investigation"]:
            result=select([report(title=title,description="Police investigate the reported crime.")],
                          country="us",categories=["Crime & Public Safety"])
            self.assertEqual(len(result),1,title)
        foreign=report(title="Singapore police investigate crime",description="US publisher reports the arrest.",
                       source_id="US Daily",country=["us"])
        self.assertEqual(select([foreign],country="us",categories=["Crime & Public Safety"]),[])
