"""Source reference recovery and transparent source-reading fallback, network blocked."""
import copy
import json
import random
from unittest.mock import patch,AsyncMock
from audio_studio import script_gen as scripts,build_episode as build
from audio_studio.fact_brief import source_catalog,resolve_brief
from audio_studio.story_loader import normalize_story
from audio_studio.summary_fallback import reading_source,summary_reading
from audio_studio.llm_providers import ProviderError
from audio_studio.utils import normalize_tts
from audio_studio.tests.test_pipeline import OfflineCase,FakeLLM,STORY,brief_for,DIALOGUE,TinyEngine

class EvidenceAndFallbackTests(OfflineCase):
 def test_shared_reference_replaces_parallel_arrays(self):
  story=normalize_story({'title':'Company results','body_text':'Revenue reached 10 crore and profit reached 2 crore.'})
  raw={'facts':[{'claim':'Revenue reached 10 crore.','source_refs':['S1']},{'claim':'Profit reached 2 crore.','source_refs':['S1']}],'derived_comparisons':[]}
  brief=scripts.prepare_brief(raw,story)
  self.assertEqual(len(brief['core_facts']),2)
  self.assertEqual(brief['fact_evidence'][0],brief['fact_evidence'][1])
  self.assertEqual(brief['fact_evidence'][0],[story['body_text']])
 def test_unknown_and_empty_references_fail(self):
  for refs in [[],['S999'],['S1',None]]:
   with self.subTest(refs=refs),self.assertRaises(ValueError):
    resolve_brief({'facts':[{'claim':'Claim','source_refs':refs}]},STORY)
 def test_resolved_evidence_does_not_accept_invented_number(self):
  story=normalize_story({'title':'Results','body_text':'Revenue reached 10 crore.'})
  with self.assertRaises(scripts.ScriptValidationError):scripts.prepare_brief({'facts':[{'claim':'Revenue reached 99 crore.','source_refs':['S1']}]},story)
 def test_catalog_covers_source_without_reordering(self):
  catalog=source_catalog(STORY)
  self.assertEqual(' '.join(row['text'] for row in catalog),STORY['body_text'])
  self.assertEqual(len({row['id'] for row in catalog}),len(catalog))
 def test_fact_repair_once_then_dialogue(self):
  bad=brief_for();bad['fact_evidence']=bad['fact_evidence'][:-1]
  client=FakeLLM([bad,brief_for(),{'turns':DIALOGUE}])
  result=scripts.process_story(client,STORY,1,1,self.settings(),random.Random(1))
  self.assertEqual(result['generation_mode'],'conversation');self.assertEqual(len(client.calls),3)
  self.assertIn('ONLY fact repair',client.calls[1][0])
  self.assertIn('source_excerpts',json.loads(client.calls[0][1]))
 def test_repair_exhausted_uses_supplied_summary(self):
  story=copy.deepcopy(STORY);story['summary']='The film reported worldwide collections. The report attributes the figures to Sacnilk.'
  bad=brief_for();bad['fact_evidence']=[]
  client=FakeLLM([bad,bad])
  episode=scripts.generate_script([story],client,self.settings(),self.root/'out',allow_summary_fallback=True)
  self.assertEqual(len(client.calls),2)
  self.assertEqual(episode['generation_mode'],'summary_reading')
  result=episode['stories'][0]
  self.assertEqual(result['fallback_source_text'],story['summary'])
  self.assertEqual([turn['speaker'] for turn in result['turns']],['host_a','host_b'])
  self.assertTrue(any('Summary reading fallback' in warning for warning in episode['warnings']))
  self.assertTrue(all(turn['story_ids']==[story['story_id']] for turn in result['turns']))
 def test_summary_survives_repeated_normalization(self):
  raw={**STORY,'summary':'A supplied summary.'}
  self.assertEqual(normalize_story(normalize_story(raw))['summary'],raw['summary'])
 def test_no_summary_extracts_complete_source_sentences(self):
  text,kind=reading_source(STORY)
  self.assertIn(text,STORY['body_text']);self.assertEqual(kind,'extractive_source_sentences')
 def test_fallback_cache_avoids_repeating_model_calls(self):
  settings=self.settings();client=FakeLLM([ProviderError('fixture unavailable')])
  one=scripts.generate_script([STORY],client,settings,self.root/'out',allow_summary_fallback=True)
  again=FakeLLM([AssertionError('Must not call model')])
  two=scripts.generate_script([STORY],again,settings,self.root/'out',allow_summary_fallback=True)
  self.assertEqual(again.calls,[])
  self.assertTrue(two['stories'][0]['cache_hit'])
  self.assertEqual(one['story_modes'],two['story_modes'])
 def test_mixed_episode_keeps_successful_story_and_order(self):
  other=copy.deepcopy(STORY);other['story_id']='other-story';other['headline']='Another report'
  client=FakeLLM([brief_for(),{'turns':DIALOGUE},ProviderError('fixture unavailable')])
  episode=scripts.generate_script([STORY,other],client,self.settings(),self.root/'out',allow_summary_fallback=True)
  self.assertEqual(episode['generation_mode'],'mixed')
  self.assertEqual([row['story_id'] for row in episode['stories']],[STORY['story_id'],'other-story'])
  self.assertEqual([row['mode'] for row in episode['story_modes']],['conversation','summary_reading'])
  self.assertFalse(any(a['speaker']==b['speaker'] for a,b in zip(episode['turns'],episode['turns'][1:])))
 def test_fallback_uses_real_mastering_with_mock_speech(self):
  options=build.EpisodeOptions(settings=self.settings(),out=self.root/'output',client=FakeLLM([ProviderError('fixture unavailable')]),engine=TinyEngine(),output_format='mp3')
  result=build.generate_episode_from_stories([STORY],options)
  self.assertEqual(result['status'],'complete');self.assertEqual(result['episode']['generation_mode'],'summary_reading');self.assertEqual(result['manifest']['generation_mode'],'summary_reading')
  self.assertGreater((options.out/'episode.mp3').stat().st_size,0)
  for segment,turn in zip(result['manifest']['turns'],result['episode']['turns']):self.assertEqual(segment['text'],turn['text'])

 def test_summary_fallback_does_not_require_model_credential(self):
  from audio_studio.web_worker import capabilities
  with patch('audio_studio.web_worker.importlib.util.find_spec',return_value=object()),patch('audio_studio.web_worker.shutil.which',return_value='fixture-ffmpeg'):
   result=capabilities()
  self.assertTrue(result['ready']);self.assertFalse(result['conversation_ready'])
  self.assertTrue(result['summary_fallback_available']);self.assertTrue(result['warnings'])
 def test_missing_ffmpeg_remains_a_blocker(self):
  from audio_studio.web_worker import capabilities
  with patch('audio_studio.web_worker.importlib.util.find_spec',return_value=object()),patch('audio_studio.web_worker.shutil.which',return_value=None):
   self.assertFalse(capabilities()['ready'])

 def test_speech_failure_after_fallback_preserves_previous_output(self):
  from audio_studio.tts_mix import AudioError
  out=self.root/'output';out.mkdir();(out/'episode.mp3').write_bytes(b'previous-success')
  engine=TinyEngine();engine.synthesize=AsyncMock(side_effect=AudioError('fixture speech unavailable'))
  options=build.EpisodeOptions(settings=self.settings(),out=out,client=FakeLLM([ProviderError('fixture unavailable')]),engine=engine,output_format='mp3')
  with patch('audio_studio.tts_mix.asyncio.sleep',new=AsyncMock()),self.assertRaises(AudioError):
   build.generate_episode_from_stories([STORY],options)
  self.assertEqual((out/'episode.mp3').read_bytes(),b'previous-success')
  self.assertFalse((out/'episode_manifest.json').exists())

 def test_edge_retry_uses_recovery_delays_and_safe_cause(self):
  import asyncio
  from audio_studio.tts_mix import cached_turn,AudioError
  class NoAudioReceived(Exception):pass
  class Unavailable(TinyEngine):
   name='edge'
   async def synthesize(self,*args):raise NoAudioReceived('fixture never export')
  waits=[]
  async def wait(seconds):waits.append(seconds)
  with self.assertRaises(AudioError) as caught:
   asyncio.run(cached_turn(Unavailable(),{'text':'Source statement.'},'voice','+0%','+0Hz',self.root,sleep=wait))
  self.assertEqual(waits,[15,30]);self.assertEqual(caught.exception.reason_code,'speech_no_audio')
  self.assertNotIn('fixture',str(caught.exception))
