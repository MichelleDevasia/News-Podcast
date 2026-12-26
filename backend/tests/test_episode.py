import io
import unittest
from pathlib import Path
from unittest.mock import patch
from fastapi.testclient import TestClient
from backend.app.main import app
from backend.app.services import episode_service as ep

class EpisodeTests(unittest.TestCase):
    def setUp(self):
        self.client=TestClient(app)
        self.payload={"main_articles":[{"title":"Transport operators add a morning service","summary":"The extra service begins on Monday."}]}

    def test_invalid_duration(self):
        self.assertEqual(self.client.post('/api/episode',json={**self.payload,"minutes":0}).status_code,422)

    @patch.object(ep,"generate_dual_host_audio",return_value=None)
    def test_partial_audio(self,tts):
        self.assertEqual(self.client.post('/api/episode',json={**self.payload,"mode":"narration"}).status_code,503)

    @patch.object(ep,"generate_dual_host_audio",return_value=io.BytesIO(b'broken frames'))
    def test_corrupt_audio(self,tts):
        self.assertEqual(self.client.post('/api/episode',json={**self.payload,"mode":"narration"}).status_code,503)

    @patch.object(ep.requests,"post")
    @patch.object(ep,"select_provider",return_value=('test', ['First','Second']))
    def test_invalid_model(self,voices,post):
        post.return_value.json.return_value={"done":False}
        self.assertEqual(self.client.post('/api/episode',json=self.payload).status_code,502)

    @patch.object(ep,"select_provider",return_value=('test',['First','Second']))
    @patch.object(ep,"render_episode")
    @patch.object(ep.requests,"post")
    @patch.object(ep,"create_script")
    def test_valid_conversation(self,script,post,tts,voices):
        import json
        turns=[dict(host=host,text=text,sources=[0]) for host,text in zip("ABAB",[
            "Welcome to our transport briefing. What is changing for passengers?",
            "Transport operators have announced an extra morning service.",
            "When will passengers be able to use the extra service?",
            "It begins on Monday. That concludes our morning briefing."])]
        script.return_value=[ep.Turn.model_validate(t) for t in turns]
        tts.return_value=dict(path=Path('frontend/tests/fixtures/spoken.mp3'),voice_provider='test',voices=['First','Second'],duration_seconds=3,timeline=[])
        r=self.client.post('/api/episode',json={**self.payload,"accent":"co.in"})
        self.assertEqual(r.status_code,200,r.text[:300]);self.assertEqual(r.json()['turns'],turns)
        self.assertEqual(tts.call_args.args[2],'co.in')
        self.assertEqual([turn.host for turn in tts.call_args.args[0]],list('ABAB'))

class RemovedAccountRoutesTests(unittest.TestCase):
    def test_account_routes_are_not_registered(self):
        paths = set(app.openapi()["paths"])
        self.assertFalse(any(path.startswith(('/api/profile', '/api/library', '/api/admin')) for path in paths))
