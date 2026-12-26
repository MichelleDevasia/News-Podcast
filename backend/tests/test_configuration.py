import unittest
from dataclasses import replace
from unittest.mock import patch
from fastapi.testclient import TestClient
from backend.app.core.settings import ROOT, load_settings
from backend.app.core import readiness as module
from backend.app.main import app, get_newsdata_api_key


class ConfigurationTests(unittest.TestCase):
    def test_defaults_are_local_and_free(self):
        config = load_settings({})
        self.assertEqual(config.ollama_model, 'gemma3:4b')
        self.assertFalse(config.newsdata_enabled)
        self.assertEqual(config.artifact_directory, ROOT / 'data')
        self.assertEqual(config.retention_hours, 24)

    def test_invalid_configuration_fails_before_startup(self):
        for name, value in [('OLLAMA_URL', 'https://external.example'),
                            ('OLLAMA_URL', 'http://localhost:bad'),
                            ('OLLAMA_TIMEOUT_SECONDS', 'zero'),
                            ('ARTIFACT_RETENTION_HOURS', '-1'),
                            ('NEWSDATA_ENABLED', 'maybe'),
                            ('LOCAL_TTS_DEVICE', 'unknown'),
                            ('FRONTEND_ORIGINS', '*')]:
            with self.subTest(name=name, value=value), self.assertRaises(ValueError):
                load_settings({name: value})

    def test_key_is_redacted_and_opt_in(self):
        config = load_settings({'NEWSDATA_API_KEY': 'secret-fixture'})
        self.assertNotIn('secret-fixture', repr(config))
        with patch('backend.app.main.settings', config):
            self.assertEqual(get_newsdata_api_key(), '')
        with patch('backend.app.main.settings', replace(config, newsdata_enabled=True)):
            self.assertEqual(get_newsdata_api_key(), 'secret-fixture')

    @patch.object(module.requests, 'get', side_effect=module.requests.ConnectionError())
    def test_missing_dependencies_do_not_break_health(self, get):
        with patch.object(module, 'settings', replace(load_settings({}), tts_python='missing-interpreter.exe')):
            client = TestClient(app)
            result = client.get('/api/readiness')
            self.assertEqual(result.status_code, 200)
            self.assertFalse(result.json()['ready'])
            self.assertFalse(result.json()['checks']['dialogue_model'])
            self.assertEqual(client.get('/api/health').status_code, 200)
        self.assertEqual(get.call_count, 1)

    def test_no_account_or_admin_routes(self):
        with TestClient(app) as client:
            for route in ['/api/profile', '/api/library', '/api/admin/users']:
                self.assertEqual(client.get(route).status_code, 404)
