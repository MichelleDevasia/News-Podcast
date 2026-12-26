from datetime import datetime,timezone
"""
Deterministic Unit & Integration Tests for FastAPI Endpoints.
Uses FastAPI TestClient with mocked external calls to verify:
- /api/health
- /api/options
- /api/news (success, validation error, upstream failure, fallback)
- /api/podcast (success, validation error, synthesis failure, MP3 headers)
"""

import io
import unittest
from unittest.mock import patch, MagicMock

from fastapi.testclient import TestClient
from backend.app.main import app


class TestEndpoints(unittest.TestCase):
    """Test suite for FastAPI endpoints."""

    def setUp(self):
        from backend.app.services.providers import _cache, _blocked
        _cache.clear()
        _blocked.clear()

    @classmethod
    def setUpClass(cls):
        cls.client = TestClient(app)

    # --- Health Endpoint Tests ---
    def test_health_endpoint(self):
        response = self.client.get("/api/health")
        self.assertEqual(response.status_code, 200)
        data = response.json()
        self.assertEqual(data["status"], "healthy")
        self.assertEqual(data["service"], "news-podcast-backend")

    # --- Options Endpoint Tests ---
    def test_options_endpoint(self):
        response = self.client.get("/api/options")
        self.assertEqual(response.status_code, 200)
        data = response.json()
        self.assertIn("categories", data)
        self.assertIn("countries", data)
        self.assertIn("languages", data)
        self.assertIn("accents", data)

        # Check that General category exists
        self.assertIn("General", data["categories"])

        # Check country list format
        country_codes = [c["code"] for c in data["countries"]]
        self.assertIn("IN", country_codes)
        self.assertEqual(country_codes,["IN"])

        # Check languages
        lang_codes = [l["code"] for l in data["languages"]]
        self.assertIn("en", lang_codes)
        self.assertIn("ml", lang_codes)
        self.assertIn("ta", lang_codes)
        self.assertIn("hi", lang_codes)
        self.assertIn("kn", lang_codes)

    # --- News Endpoint Tests ---
    @patch("backend.app.news_pipeline.compat.run_pipeline")
    def test_news_endpoint_success(self, pipeline):
        from backend.app.news_pipeline.models import BriefingRequest
        from backend.app.news_pipeline.providers.base import normalize
        from backend.app.news_pipeline.cluster_rank import cluster_rank
        request=BriefingRequest(country="in")
        article=normalize(dict(title="India software milestone",description="Indian researchers developed new software in India.",
            url="https://example.com/quantum",published_at=datetime.now(timezone.utc).isoformat()),"currents")
        article.raw_metadata["verified_countries"]=["in"]
        clusters=cluster_rank([article],request)
        clusters[0].enriched_context=["Indian researchers developed new software in India."]
        pipeline.return_value=(clusters,{"providers":{"currents":"ok"},"candidates":{"currents":1},"excluded":{}})
        response=self.client.post("/api/news",json={"country":"in","category":"Technology & Software","auto_translate":False})
        self.assertEqual(response.status_code,200,response.text)
        data=response.json()
        self.assertEqual(data["source"],"currents")
        self.assertEqual(data["total_main"],1)
        self.assertEqual(data["main_articles"][0]["enriched_context"],clusters[0].enriched_context)
        self.assertIn("sentiment_summary",data)

    def test_news_endpoint_invalid_category(self):
        payload = {
            "country": "in",
            "category": "NonExistentCategory123",
            "max_articles": 5,
            "language": "en"
        }
        response = self.client.post("/api/news", json=payload)
        self.assertEqual(response.status_code, 422)
        self.assertIn("Unsupported category", response.json()["detail"])

    def test_news_endpoint_invalid_country(self):
        payload = {
            "country": "invalid_country_xyz",
            "category": "General",
            "max_articles": 5,
            "language": "en"
        }
        response = self.client.post("/api/news", json=payload)
        self.assertEqual(response.status_code, 422)
        self.assertIn("India-only briefing", str(response.json()["detail"]))

    def test_news_endpoint_invalid_language(self):
        payload = {
            "country": "in",
            "category": "General",
            "max_articles": 5,
            "language": "klingon"
        }
        response = self.client.post("/api/news", json=payload)
        self.assertEqual(response.status_code, 422)
        self.assertIn("Unsupported language code", str(response.json()["detail"]))

    @patch("backend.app.news_pipeline.compat.fetch_for_ui")
    def test_news_endpoint_upstream_failure(self,pipeline):
        pipeline.return_value=([],{"providers":{"currents":"quota_limited"},"article_providers":[],"excluded":{}})
        response=self.client.post("/api/news",json={"auto_translate":False})
        self.assertEqual(response.status_code,503)
        self.assertEqual(response.json()["detail"]["providers"]["currents"],"quota_limited")

    @patch("backend.app.news_pipeline.compat.fetch_for_ui")
    def test_empty_verified_results(self,pipeline):
        pipeline.return_value=([],{"providers":{"currents":"ok"},"article_providers":[],"excluded":{}})
        self.assertEqual(self.client.post("/api/news",json={}).status_code,404)

    # --- Podcast Endpoint Tests ---
    @patch("backend.app.main.generate_dual_host_audio")
    def test_podcast_endpoint_success(self, mock_generate_audio):
        # Mock valid binary MP3 byte stream
        mock_bytes = b"ID3\x03\x00\x00\x00\x00\x00#MOCK_MP3_AUDIO_STREAM_DATA#"
        mock_generate_audio.return_value = io.BytesIO(mock_bytes)

        payload = {
            "category": "Technology & Software",
            "language": "en",
            "accent": "com",
            "main_articles": [
                {
                    "title": "AI models demonstrate new reasoning capabilities",
                    "summary": "Benchmarking results show significant advancements across logic tasks."
                }
            ],
            "mini_articles": [
                {
                    "title": "Tech stocks rally following hardware launch"
                }
            ]
        }

        response = self.client.post("/api/podcast", json=payload)
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.headers["content-type"], "audio/mpeg")
        self.assertIn("podcast_technology", response.headers.get("content-disposition", ""))
        self.assertEqual(response.content, mock_bytes)

    def test_podcast_endpoint_empty_articles_validation(self):
        payload = {
            "category": "General",
            "language": "en",
            "accent": "com",
            "main_articles": [],
            "mini_articles": []
        }
        response = self.client.post("/api/podcast", json=payload)
        self.assertEqual(response.status_code, 400)
        self.assertIn("At least one article", response.json()["detail"])

    def test_podcast_endpoint_invalid_language(self):
        payload = {
            "category": "General",
            "language": "invalid_lang",
            "accent": "com",
            "main_articles": [{"title": "Sample Story"}]
        }
        response = self.client.post("/api/podcast", json=payload)
        self.assertEqual(response.status_code, 422)

    @patch("backend.app.main.generate_dual_host_audio")
    def test_podcast_endpoint_audio_generation_failure(self, mock_generate_audio):
        # Simulate TTS returning None (e.g. service unreachable)
        mock_generate_audio.return_value = None

        payload = {
            "category": "General",
            "language": "en",
            "accent": "com",
            "main_articles": [{"title": "Sample Story", "summary": "Sample Summary"}]
        }

        response = self.client.post("/api/podcast", json=payload)
        self.assertEqual(response.status_code, 503)
        self.assertIn("Failed to synthesize podcast audio", response.json()["detail"])


if __name__ == "__main__":
    unittest.main()
