import unittest
from unittest.mock import patch
from backend.app.services.providers import cached,fetch_gnews,QuotaLimit

class ProviderTests(unittest.TestCase):
    @patch("backend.app.services.providers.requests.get")
    def test_gnews_cache(self,get):
        get.return_value.json.return_value={"articles":[{"title":"India election","url":"https://example.org/report","source":{"name":"Example"}}]}
        load=lambda:fetch_gnews("fixture","in",["General"],"")
        for _ in range(2):
            self.assertEqual(cached("test-gnews",("india",),load)[0]["source_id"],"Example")
        get.assert_called_once()
        self.assertEqual(get.call_args.kwargs["params"]["country"],"in")
    def test_cooldown(self):
        def limited():raise QuotaLimit()
        with self.assertRaises(QuotaLimit):cached("test-limit",1,limited)
        with self.assertRaises(QuotaLimit):cached("test-limit",2,lambda:self.fail("Repeated quota-limited request"))
