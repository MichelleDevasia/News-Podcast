import unittest
from datetime import datetime,timezone
from unittest.mock import patch
from backend.app.services.news_service import filter_and_rank_articles

class ApiOnlyTests(unittest.TestCase):
    @patch('backend.app.services.news_service.fetch_google_news')
    def test_no_rss_even_with_no_articles(self,rss):
        diag={}
        main,mini,_=filter_and_rank_articles([],diagnostics=diag)
        self.assertEqual(main+mini,[])
        rss.assert_not_called()
        self.assertFalse(diag['rss_enabled'])

    def test_headline_rank_survives_freshness_score(self):
        rows=[dict(title='India parliament approves legislation',description='India parliament approves legislation.',
            link='https://example.com/'+str(i),source_id='Publisher '+str(i),pubDate=datetime.now(timezone.utc).isoformat(),
            provider='gnews',provider_rank=i,headline_selection=True) for i in [5,0]]
        rows[1]['title']='India government announces new policy'
        main,mini,_=filter_and_rank_articles(rows,country_code='in')
        self.assertEqual((main+mini)[0]['coverage'][0]['provider_rank'],0)
