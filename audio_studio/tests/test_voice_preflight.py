"""Voice availability is checked before script work and reused during synthesis."""
import asyncio
from unittest.mock import AsyncMock,patch
from audio_studio import build_episode as build,tts_mix as audio
from audio_studio.tests.test_pipeline import OfflineCase,TinyEngine,FakeLLM,STORY

class VoicePreflightTests(OfflineCase):
 def test_transient_catalog_failure_retries(self):
  engine=TinyEngine();catalog=asyncio.run(engine.list_voices())
  engine.list_voices=AsyncMock(side_effect=[OSError('fixture'),catalog])
  with patch('audio_studio.tts_mix.asyncio.sleep',new=AsyncMock()):
   voices=asyncio.run(audio.verify_voices(engine,self.settings()))
  self.assertEqual(engine.list_voices.await_count,2);self.assertEqual(len(voices),2)
 def test_catalog_failure_stops_before_any_llm_call(self):
  client=FakeLLM();engine=TinyEngine();engine.list_voices=AsyncMock(side_effect=OSError('fixture'))
  options=build.EpisodeOptions(settings=self.settings(),out=self.root/'out',client=client,engine=engine)
  with patch('audio_studio.tts_mix.asyncio.sleep',new=AsyncMock()),self.assertRaises(audio.AudioError) as caught:
   build.generate_episode_from_stories([STORY],options)
  self.assertEqual(client.calls,[]);self.assertEqual(caught.exception.reason_code,'voice_catalog_unavailable')
 def test_verified_catalog_is_not_refetched_after_script_generation(self):
  engine=TinyEngine();catalog=asyncio.run(engine.list_voices());engine.list_voices=AsyncMock(side_effect=[catalog,AssertionError('Late catalog lookup')])
  result=build.generate_episode_from_stories([STORY],build.EpisodeOptions(settings=self.settings(),out=self.root/'out',client=FakeLLM(),engine=engine))
  self.assertEqual(result['status'],'complete');self.assertEqual(engine.list_voices.await_count,1)

 def test_empty_catalog_is_retried(self):
  engine=TinyEngine();catalog=asyncio.run(engine.list_voices());engine.list_voices=AsyncMock(side_effect=[[],catalog])
  with patch('audio_studio.tts_mix.asyncio.sleep',new=AsyncMock()):
   result=asyncio.run(audio.verify_voices(engine,self.settings()))
  self.assertEqual(len(result),2);self.assertEqual(engine.list_voices.await_count,2)
