"""Deterministic network-blocked tests; real FFmpeg only uses generated test tones."""
import asyncio
from contextlib import contextmanager
import copy
from datetime import datetime,timezone
from decimal import Decimal
import io
import json
import math
import os
from pathlib import Path
import random
import shutil
import socket
import struct
import tempfile
import unittest
from unittest.mock import patch,Mock
import urllib.error
import wave
from audio_studio import build_episode as build
from audio_studio.config import Settings,ROOT,CF_MODELS
from audio_studio import llm_providers as providers
from audio_studio import script_gen as scripts
from audio_studio import tts_mix as audio
from audio_studio.memory import StoryMemory
from audio_studio.prepare_ambience import prepare_ambience
from audio_studio.story_loader import load_stories,prepare_stories,normalize_story,story_cache_key,DuplicateCoverageWarning
from audio_studio.utils import normalize_tts,count_words,atomic_json,read_json

STORY=normalize_story(read_json(ROOT/'stories/story1.json'))
def brief_for(story=STORY):
 sentences=__import__('re').split(r'(?<=[.!?])\s+(?=[A-Z])',story['body_text'])
 return {'core_facts':sentences,'fact_evidence':sentences,'derived_comparisons':[{'label':'Worldwide gross added on day two','operation':'subtract','operands':['41.90','20.85'],'unit':'crore rupees','metric':'worldwide gross','evidence':[next(s for s in sentences if '41.90' in s),next(s for s in sentences if '20.85' in s)]}],
 'local_stakes':'','local_stakes_evidence':'','tension_point':'How do the worldwide totals compare?','missing_details':['The report does not provide attendance.'],'needs_context':False,'followup_queries':[]}
DIALOGUE=[
 {'speaker':'host_a','text':"Mohanlal's Athimanoharam, directed by Tharun Moorthy, has reached forty one point nine zero crore rupees worldwide in forty eight hours. NDTV Profit cites box office tracker Sacnilk for the opening day comparison.",'fact_refs':['F1','F2']},
 {'speaker':'host_b','text':'How much did the film add worldwide after its opening day total?','fact_refs':[]},
 {'speaker':'host_a','text':"The opening day's worldwide gross was twenty point eight five crore rupees. Subtracting that from the two day total gives twenty one point zero five crore rupees for day two. These are worldwide gross figures, separate from domestic net collections.",'fact_refs':['D1']},
 {'speaker':'host_b','text':'What do the domestic numbers tell us, and are those the same measurement?','fact_refs':[]},
 {'speaker':'host_a','text':"Friday's India net collection was nine point four five crore rupees, taking the two day domestic net total to eighteen point nine five crore. India gross stands at twenty two point one five crore, while overseas earnings reached nineteen point seven five crore.",'fact_refs':['F3','F4']},
 {'speaker':'host_b','text':"All right, those figures describe collections rather than predicting the next update.",'fact_refs':[]},
]
class FakeLLM:
 model='fixture-model'
 def __init__(self,outputs=None):self.outputs=list(outputs or [brief_for(),{'turns':copy.deepcopy(DIALOGUE)}]);self.calls=[];self.last_provenance={'provider':'mock','model':'fixture-model'}
 def chat_json(self,system,user,temperature=.3):
  self.calls.append((system,user));item=self.outputs.pop(0)
  if isinstance(item,Exception):raise item
  return copy.deepcopy(item)
class FakeClock:
 def __init__(self):self.now=1800000000.;self.waits=[]
 def clock(self):return self.now
 def sleep(self,seconds):self.waits.append(seconds);self.now+=seconds
class FakeTransport:
 def __init__(self,responses):self.responses=list(responses);self.calls=[]
 def request(self,url,payload=None,headers=None,timeout=60):
  self.calls.append((url,copy.deepcopy(payload),dict(headers or {})));result=self.responses.pop(0)
  if isinstance(result,Exception):raise result
  return copy.deepcopy(result),{}
def response(value):return {'choices':[{'message':{'content':json.dumps(value)},'finish_reason':'stop'}],'usage':{'total_tokens':500}}

def tone(path,seconds=.2,channels=1):
 with wave.open(str(path),'wb') as handle:
  handle.setnchannels(channels);handle.setsampwidth(2);handle.setframerate(48000)
  frames=bytearray()
  for index in range(round(seconds*48000)):
   sample=struct.pack('<h',int(8000*math.sin(2*math.pi*330*index/48000)))
   frames.extend(sample*channels)
  handle.writeframes(frames)

class OfflineCase(unittest.TestCase):
 def setUp(self):
  self.temp=tempfile.TemporaryDirectory(prefix='audio studio tests ');self.root=Path(self.temp.name)
  self.http=patch('urllib.request.urlopen',side_effect=AssertionError('External HTTP forbidden in offline tests'));self.http.start()
  self.net=patch('socket.create_connection',side_effect=AssertionError('External network forbidden'));self.net.start()
  self.env=patch.dict(os.environ,{'PATH':os.environ.get('PATH',''),'SystemRoot':os.environ.get('SystemRoot','C:/Windows')},clear=True);self.env.start()
 def tearDown(self):self.env.stop();self.net.stop();self.http.stop();self.temp.cleanup()
 def settings(self):return Settings(cache_dir=self.root/'cache',audio_cache_dir=self.root/'audio cache')
 def ledger(self):
  self.clock=FakeClock();return providers.QuotaLedger(self.root/'quota.sqlite',self.clock.clock,self.clock.sleep)

class LoaderTests(OfflineCase):
 def test_folder(self):
  atomic_json(self.root/'one.json',STORY);values,_=load_stories(self.root);self.assertEqual(values[0]['headline'],STORY['headline'])
 def test_api_export_variants(self):
  for key in ['stories','articles','clusters','main_articles']:
   with self.subTest(key=key):
    raw={'title':'India source headline','enriched_context':['First source fact.','Second source fact.'],'domains':['publisher.example'],'link':'https://publisher.example/story'}
    atomic_json(self.root/'export.json',{key:[raw]});values,_=load_stories(self.root/'export.json');self.assertEqual(values[0]['body_text'],'First source fact. Second source fact.')
 def test_prefers_stories_without_double_counting(self):
  atomic_json(self.root/'export.json',{'stories':[STORY],'main_articles':[STORY]});self.assertEqual(len(load_stories(self.root/'export.json')[0]),1)
 def test_bom_input_utf8_output(self):
  path=self.root/'bom.json';path.write_text(json.dumps(STORY),encoding='utf-8-sig');self.assertEqual(len(load_stories(path)[0]),1)
  atomic_json(self.root/'written.json',{'title':'example'});self.assertFalse((self.root/'written.json').read_bytes().startswith(b'\xef\xbb\xbf'))
 def test_missing_field(self):
  with self.assertRaises(ValueError):normalize_story({'title':'No source text'})
 def test_truncation(self):self.assertLessEqual(len(normalize_story({'headline':'Headline','body_text':'source words '*1000})['body_text']),6000)
 def test_duplicate_warning_and_opt_in_dedupe(self):
  other=copy.deepcopy(STORY);other['story_id']='other';other['url']='https://other.example/coverage'
  with self.assertWarns(DuplicateCoverageWarning):stories,duplicates=prepare_stories([STORY,other])
  self.assertEqual(len(stories),2);self.assertEqual(len(duplicates),1)
  with self.assertWarns(DuplicateCoverageWarning):stories,_=prepare_stories([STORY,other],dedupe=True)
  self.assertEqual(len(stories),1);self.assertEqual(len(stories[0]['sources']),2)
 def test_boilerplate_and_context_dicts(self):
  value=normalize_story({'headline':'A &amp; B','enriched_context':[{'text':'Fact &amp; details.'},{'content':'More facts.'}]})
  self.assertEqual(value['headline'],'A & B');self.assertEqual(value['body_text'],'Fact & details. More facts.')
 def test_cache_hash_changes(self):
  key=story_cache_key(STORY,'model');self.assertNotEqual(key,story_cache_key(STORY,'other'))
  other={**STORY,'body_text':STORY['body_text']+' update'};self.assertNotEqual(key,story_cache_key(other,'model'))
 def test_invalid_url(self):
  with self.assertRaises(ValueError):normalize_story({**STORY,'url':'file:///secret'})

class ProviderTests(OfflineCase):
 def client(self,transport,order=('groq',)):
  settings=self.settings();settings.provider_order=order;settings.groq_fallback_models=()
  return providers.LLMProviders(settings,transport,self.ledger())
 def test_user_agent_and_accept(self):
  fake=Mock();fake.__enter__=Mock(return_value=fake);fake.__exit__=Mock(return_value=False);fake.read.return_value=b'{}';fake.headers={}
  with patch('urllib.request.urlopen',return_value=fake) as opener:
   providers.HttpTransport().request('https://fixture.example',{'message':'hello'})
  request=opener.call_args.args[0];self.assertEqual(request.get_header('User-agent'),'audio-studio/1.0');self.assertEqual(request.get_header('Accept'),'application/json')
 def test_groq_low_reasoning_and_token_cap(self):
  os.environ['GROQ_API_KEY']='fixture';transport=FakeTransport([response({'ok':True})]);self.client(transport).chat_json('system','user')
  payload=transport.calls[0][1];self.assertEqual(payload['reasoning_effort'],'low');self.assertEqual(payload['max_completion_tokens'],3500)
 def test_429_retry_after(self):
  os.environ['GROQ_API_KEY']='fixture';transport=FakeTransport([providers.HttpFailure(429,headers={'retry-after':'20'}),response({'ok':True})]);client=self.client(transport)
  self.assertTrue(client.chat_json('s','u')['ok']);self.assertTrue(any(wait>=20 for wait in self.clock.waits))
 def test_json_validate_retry_without_response_format(self):
  os.environ['GROQ_API_KEY']='fixture';transport=FakeTransport([providers.HttpFailure(400,'json_validate_failed'),response({'ok':True})]);self.client(transport).chat_json('s','u')
  self.assertIn('response_format',transport.calls[0][1]);self.assertNotIn('response_format',transport.calls[1][1])
 def test_brace_extraction_and_quoted_braces(self):self.assertEqual(providers.extract_json('prefix ```json {"text":"brace } inside"} ```'),{'text':'brace } inside'})
 def test_invalid_json(self):
  with self.assertRaises(providers.ProviderError):providers.extract_json('no JSON')
 def test_failover_groq_cloudflare_openrouter(self):
  os.environ.update(GROQ_API_KEY='fixture',CF_ACCOUNT_ID='fixture_account',CF_API_TOKEN='fixture',OPENROUTER_API_KEY='fixture')
  transport=FakeTransport([providers.HttpFailure(503),providers.HttpFailure(503),providers.HttpFailure(503),providers.HttpFailure(403),{'data':{'is_free_tier':True}},response({'ok':True})])
  client=self.client(transport,('groq','cloudflare','openrouter'));self.assertTrue(client.chat_json('s','u')['ok'])
  urls=[c[0] for c in transport.calls];self.assertIn('/ai/run/',urls[3]);self.assertEqual(transport.calls[-1][1]['models'],['openrouter/free'])
 def test_cf_rejects_non_hosted(self):
  os.environ.update(CF_ACCOUNT_ID='fixture',CF_API_TOKEN='fixture')
  settings=self.settings();settings.provider_order=('cloudflare',);settings.cf_model='@third-party/paid'
  transport=FakeTransport([]);client=providers.LLMProviders(settings,transport,self.ledger())
  with self.assertRaises(providers.ProviderError):client.chat_json('s','u')
  self.assertEqual(transport.calls,[])
 def test_cf_source_field_guard(self):
  os.environ.update(CF_ACCOUNT_ID='fixture',CF_API_TOKEN='fixture');settings=self.settings();settings.provider_order=('cloudflare',)
  with patch.dict(CF_MODELS,{settings.cf_model:{'source':'proxied','free_tier':True}}):
   with self.assertRaises(providers.ProviderError):providers.LLMProviders(settings,FakeTransport([]),self.ledger()).chat_json('s','u')
 def test_cf_daily_neuron_cap(self):
  ledger=self.ledger();ledger.reserve('cf',neurons=9000,neuron_cap=10000)
  with self.assertRaises(providers.QuotaError):ledger.reserve('cf',neurons=1001,neuron_cap=10000)
 def test_openrouter_paid_model_denied(self):
  settings=self.settings();settings.openrouter_models=('paid/model',)
  with self.assertRaises(ValueError):settings.validate()
 def test_openrouter_precheck_once(self):
  os.environ['OPENROUTER_API_KEY']='fixture';transport=FakeTransport([{'data':{}},response({'ok':True}),response({'ok':True})]);client=self.client(transport,('openrouter',))
  client.chat_json('s','u');client.chat_json('s','u');self.assertEqual(sum(url.endswith('/key') for url,_,_ in transport.calls),1)
 def test_openrouter_precheck_denial_persists(self):
  os.environ['OPENROUTER_API_KEY']='fixture';transport=FakeTransport([{'data':{'free_model_daily_requests':{'remaining':0}}}]);client=self.client(transport,('openrouter',))
  for _ in range(2):
   with self.assertRaises(providers.ProviderError):client.chat_json('s','u')
  self.assertEqual(len(transport.calls),1)
 def test_rolling_token_wait(self):
  ledger=self.ledger();ledger.reserve('groq',tokens=5000,tpm=8000);ledger.reserve('groq',tokens=5000,tpm=8000)
  self.assertGreaterEqual(sum(self.clock.waits),60)
 def test_daily_cap_and_restart_persistence(self):
  ledger=self.ledger();ledger.reserve('provider',rpd=1)
  again=providers.QuotaLedger(ledger.path,self.clock.clock,self.clock.sleep)
  with self.assertRaises(providers.QuotaError):again.reserve('provider',rpd=1)
 def test_remaining_headers_gate_next_call(self):
  ledger=self.ledger();ledger.reserve('groq');ledger.observe('groq',{'X-RateLimit-Remaining-Tokens':'0','X-RateLimit-Reset-Tokens':'25s'});ledger.reserve('groq')
  self.assertGreaterEqual(sum(self.clock.waits),25)
 def test_quota_estimator(self):
  result=providers.estimate_quota([STORY]*5,self.settings());self.assertEqual(result['base_llm_calls'],10);self.assertEqual(result['groq_request_percent_base'],10);self.assertEqual(result['automatic_target_minutes'],8.25)
 def test_grounding_off_without_verified_free_config(self):
  client=providers.GeminiGrounder(self.settings(),FakeTransport([]),self.ledger());self.assertEqual(client.lookup(STORY,brief_for())['status'],'skipped')
 def test_http_error_never_exposes_response_body(self):
  error=urllib.error.HTTPError('https://fixture.example',403,'denied',{},io.BytesIO(b'{"message":"sensitive response"}'))
  with patch('urllib.request.urlopen',side_effect=error):
   with self.assertRaises(providers.HttpFailure) as caught:providers.HttpTransport().request('https://fixture.example')
  self.assertNotIn('sensitive',str(caught.exception))

class ScriptTests(OfflineCase):
 def test_prompt_has_no_forced_local_stakes(self):
  self.assertIn('No forced Bengaluru angle',scripts.STAGE1_SYSTEM);self.assertIn('empty',scripts.STAGE1_SYSTEM);self.assertNotIn('otherwise state national impact',scripts.STAGE1_SYSTEM)
 def test_python_derived_comparison(self):
  brief=scripts.validate_brief(brief_for(),STORY);self.assertEqual(brief['derived_comparisons'][0]['result'],'21.05')
 def test_invalid_evidence_rejected(self):
  value=brief_for();value['fact_evidence'][0]='invented packed houses'
  with self.assertRaises(scripts.ScriptValidationError):scripts.validate_brief(value,STORY)
 def test_invented_local_stakes_rejected(self):
  value=brief_for();value['local_stakes']='Bengaluru crowds are growing.'
  with self.assertRaises(scripts.ScriptValidationError):scripts.validate_brief(value,STORY)
 def test_named_attributions_preserved(self):
  self.assertTrue({'Mohanlal','Tharun Moorthy','Sacnilk'}<=set(scripts.required_attributions(STORY)))
 def test_short_and_standard_budget(self):
  self.assertEqual(scripts.word_budget(STORY,self.settings())['repair'],[135,185]);self.assertEqual(scripts.word_budget({**STORY,'body_text':'long source '*100},self.settings())['repair'],[165,220])
 def test_approved_dialogue_valid(self):
  turns=scripts.normalize_turns(DIALOGUE);errors=scripts.validate_dialogue(turns,scripts.validate_brief(brief_for(),STORY),STORY,scripts.word_budget(STORY,self.settings()));self.assertEqual(errors,[])
 def test_merge_consecutive_speakers(self):
  turns=scripts.normalize_turns([{'speaker':'host_a','text':'First fact.','fact_refs':['F1']},{'speaker':'host_a','text':'Next fact.','fact_refs':['F2']},{'speaker':'host_b','text':'What next?'}]);self.assertEqual(len(turns),2);self.assertEqual(turns[0]['fact_refs'],['F1','F2'])
 def test_unknown_speaker_not_silently_changed(self):
  with self.assertRaises(scripts.ScriptValidationError):scripts.normalize_turns([{'speaker':'narrator','text':'Fact'}])
 def test_banned_phrases_normalized(self):
  self.assertIn('indeed',scripts.find_banned_hits([{'text':'Indeed, a result.'}]));self.assertIn('word of mouth',scripts.find_banned_hits([{'text':'word\u2011of\u2011mouth'}]))
 def test_one_repair_then_valid_cache(self):
  bad=copy.deepcopy(DIALOGUE);bad[0]['text']='Indeed, '+bad[0]['text'];client=FakeLLM([brief_for(),{'turns':bad},{'turns':DIALOGUE}]);settings=self.settings()
  result=scripts.process_story(client,STORY,1,1,settings,random.Random(1));self.assertEqual(len(client.calls),3);self.assertEqual(result['banned_hits'],[])
  second=scripts.process_story(FakeLLM([]),STORY,1,1,settings,random.Random(1));self.assertTrue(second['cache_hit'])
 def test_second_failed_repair_stops(self):
  bad={'turns':[{'speaker':'host_a','text':'Indeed, no source facts.','fact_refs':[]}]};client=FakeLLM([brief_for(),bad,bad])
  with self.assertRaises(scripts.StoryGenerationError):scripts.process_story(client,STORY,1,1,self.settings(),random.Random(1))
  self.assertEqual(len(client.calls),3)
 def test_short_script_out_of_bounds_repair(self):
  bad={'turns':DIALOGUE[:2]};client=FakeLLM([brief_for(),bad,{'turns':DIALOGUE}]);result=scripts.process_story(client,STORY,1,1,self.settings(),random.Random(1));self.assertFalse(result['cache_hit']);self.assertEqual(len(client.calls),3)
 def test_cache_no_cache_and_modified_source(self):
  settings=self.settings();client=FakeLLM();scripts.process_story(client,STORY,1,1,settings,random.Random(2));self.assertEqual(len(client.calls),2)
  again=FakeLLM();scripts.process_story(again,STORY,1,1,settings,random.Random(2),no_cache=True);self.assertEqual(len(again.calls),2)
  changed={**STORY,'story_id':'different'};fresh=FakeLLM();scripts.process_story(fresh,changed,1,1,settings,random.Random(2));self.assertEqual(len(fresh.calls),2)
 def test_failed_dialogue_resumes_brief_checkpoint(self):
  settings=self.settings();first=FakeLLM([brief_for(),providers.ProviderError('unavailable')])
  with self.assertRaises(scripts.StoryGenerationError):scripts.process_story(first,STORY,1,1,settings,random.Random(1))
  second=FakeLLM([{'turns':DIALOGUE}]);scripts.process_story(second,STORY,1,1,settings,random.Random(1));self.assertEqual(len(second.calls),1)
 def test_spoken_ist_date_utc_boundary_no_digits(self):
  value=scripts.spoken_ist_date(datetime(2026,12,25,20,tzinfo=timezone.utc));self.assertIn('December twenty sixth',value);self.assertNotRegex(value,r'\d');self.assertIn('two thousand twenty six',value)
 def test_disclosure_and_neutral_greeting(self):
  intro=scripts.build_intro_turns('Saturday',1);text=' '.join(t['text'] for t in intro);self.assertIn('synthetically generated',text);self.assertIn('daily news briefing',text);self.assertNotIn('morning',text);self.assertNotEqual(intro[0]['speaker'],intro[1]['speaker'])
 def test_ascii_normalization(self):
  text=normalize_tts('AI said \u201cRs 41.90\u201d \u2014 25% \u20b9 and word\u2011of\u2011mouth.');self.assertTrue(text.isascii());self.assertIn('forty one point nine zero',text);self.assertIn('twenty five percent',text);self.assertIn('A I',text)
 def test_seeded_pause_bounds(self):
  turns=scripts.normalize_turns(DIALOGUE);one=scripts.apply_natural_pauses(turns,random.Random(3));two=scripts.apply_natural_pauses(turns,random.Random(3));self.assertEqual(one,two)
  self.assertTrue(850<=one[-1]['pause_after_ms']<=1450)
  for turn in one[:-1]:self.assertTrue(150<=turn['pause_after_ms']<=700)
 def test_full_episode_alternation_and_transcript(self):
  episode=scripts.generate_script([STORY],FakeLLM(),self.settings(),self.root/'out',seed=4)
  self.assertTrue(all(a['speaker']!=b['speaker'] for a,b in zip(episode['turns'],episode['turns'][1:])))
  transcript=(self.root/'out/episode_script.txt').read_text(encoding='utf-8')
  for turn in episode['turns']:self.assertIn(turn['text'],transcript)
  self.assertTrue(episode['ai_voiced'] and episode['disclosure_included'])
 def test_estimate_only_never_constructs_provider(self):
  with patch.object(build,'LLMProviders',side_effect=AssertionError('no provider in estimate mode')):
   result=build.generate_episode_from_stories([STORY],build.EpisodeOptions(settings=self.settings(),estimate_only=True))
  self.assertEqual(result['status'],'estimate_only')
 def test_output_lock(self):
  path=self.root/'lock'
  with build.BatchLock(path):
   with self.assertRaises(ValueError):
    with build.BatchLock(path):pass
  self.assertTrue(path.exists())
  with build.BatchLock(path):pass
 def test_history_only_returns_related_source(self):
  memory=StoryMemory(self.root/'history.sqlite');memory.save(STORY,brief_for())
  related={**STORY,'story_id':'new'};self.assertEqual(len(memory.related(related)),1)
  self.assertEqual(memory.related({'story_id':'other','headline':'Cloud infrastructure update','body_text':'Software compiler startup'}),[])

class TinyEngine(audio.TTSEngine):
 name='mock';calls=0
 async def list_voices(self):return [{'ShortName':'en-IN-NeerjaNeural','Locale':'en-IN','Gender':'Female'},{'ShortName':'en-IN-PrabhatNeural','Locale':'en-IN','Gender':'Male'}]
 async def synthesize(self,text,voice,rate,pitch,path):self.calls+=1;tone(path,.18)

class AudioTests(OfflineCase):
 def test_turn_cache_reuse(self):
  engine=TinyEngine();turn={'text':'Source facts.'}
  with patch.object(audio,'decode_pcm',return_value=.18):
   first=asyncio.run(audio.cached_turn(engine,turn,'voice','+0%','+0Hz',self.root));second=asyncio.run(audio.cached_turn(engine,turn,'voice','+0%','+0Hz',self.root))
  self.assertFalse(first[2]);self.assertTrue(second[2]);self.assertEqual(engine.calls,1)
 def test_zero_byte_retry(self):
  class Retry(TinyEngine):
   async def synthesize(self,*args):
    self.calls+=1
    if self.calls==1:Path(args[-1]).write_bytes(b'')
    else:tone(args[-1])
  engine=Retry()
  async def no_sleep(_):pass
  with patch.object(audio,'decode_pcm',return_value=.2):asyncio.run(audio.cached_turn(engine,{'text':'Test'},'v','+0%','+0Hz',self.root,sleep=no_sleep))
  self.assertEqual(engine.calls,2)
 def test_exact_wave_stitch_spaces(self):
  first=self.root/'first voice.wav';second=self.root/'second voice.wav';tone(first,.1);tone(second,.2)
  timeline=audio.stitch_waves([(first,250),(second,300)],self.root/'whole episode.wav')
  self.assertAlmostEqual(audio.wav_seconds(self.root/'whole episode.wav'),.85);self.assertEqual(timeline[1]['start_seconds'],.35)
 def test_loudnorm_json_parser(self):
  text='log\n'+json.dumps({'input_i':'-20','input_tp':'-4','input_lra':'2','input_thresh':'-30','target_offset':'.1'})
  self.assertEqual(audio.parse_loudnorm(text)['input_i'],-20);self.assertIsNone(audio.parse_loudnorm('invalid'))
 def test_loudnorm_nonfinite(self):self.assertIsNone(audio.parse_loudnorm('{"input_i":"-inf"}'))
 def test_cache_key_voice_controls(self):
  a=audio.turn_cache_key('e','v','+0%','+0Hz','text');self.assertNotEqual(a,audio.turn_cache_key('e','other','+0%','+0Hz','text'))
 def test_ffmpeg_missing_hint(self):
  with patch.object(shutil,'which',return_value=None):
   with self.assertRaisesRegex(audio.AudioError,'winget install Gyan.FFmpeg'):audio.require_ffmpeg()
 def test_hooks_do_not_install_models(self):
  with self.assertRaises(audio.AudioError):asyncio.run(audio.engine_for('kokoro').list_voices())
 def test_distinct_voices_required(self):
  settings=self.settings();settings.voice_b=settings.voice_a
  with self.assertRaises(audio.AudioError):asyncio.run(audio.verify_voices(TinyEngine(),settings))
 @unittest.skipUnless(shutil.which('ffmpeg'),'FFmpeg absent')
 def test_real_ffmpeg_master_voice_only_and_fallback(self):
  source=self.root/'complete voice.wav';tone(source,2.1);output=self.root/'final episode.mp3'
  real=audio.run_ffmpeg
  def force_unparsed(args,**kwargs):
   result=real(args,**kwargs)
   if 'null' in args:result.stderr='no parseable loudness measurement'
   return result
  with patch.object(audio,'run_ffmpeg',side_effect=force_unparsed):result=audio.master_audio(source,output,self.root/'missing ambience.wav')
  self.assertTrue(output.exists());self.assertTrue(result['voice_only']);self.assertFalse(result['two_pass_loudnorm']);self.assertGreater(len(result['warnings']),0)
 @unittest.skipUnless(shutil.which('ffmpeg'),'FFmpeg absent')
 def test_real_ffmpeg_two_pass_and_ambience(self):
  source=self.root/'voice.wav';amb=self.root/'ambient.wav';tone(source,3.1);tone(amb,1.2,channels=2)
  result=audio.master_audio(source,self.root/'mixed.m4a',amb);self.assertFalse(result['voice_only']);self.assertTrue(result['two_pass_loudnorm']);self.assertAlmostEqual(result['duration_seconds'],3.1,delta=.1)
 @unittest.skipUnless(shutil.which('ffmpeg'),'FFmpeg absent')
 def test_real_ambience_crossfade(self):
  source=self.root/'balcony recording.wav';tone(source,2.0,channels=2);result=prepare_ambience(source,self.root/'bengaluru loop.wav',.25);self.assertAlmostEqual(result['loop_seconds'],1.75,delta=.02);self.assertTrue(source.exists())
 @unittest.skipUnless(shutil.which('ffmpeg'),'FFmpeg absent')
 def test_mocked_llm_and_tts_real_end_to_end_ffmpeg(self):
  options=build.EpisodeOptions(settings=self.settings(),out=self.root/'output folder',client=FakeLLM(),engine=TinyEngine(),seed=1)
  result=build.generate_episode_from_stories([STORY],options);manifest=result['manifest']
  self.assertEqual(result['status'],'complete');self.assertTrue((options.out/'episode.m4a').stat().st_size>0)
  self.assertEqual(len(manifest['turns']),len(result['episode']['turns']));self.assertTrue(manifest['disclosure_included'])
  for a,b in zip(manifest['turns'],result['episode']['turns']):self.assertEqual(a['text'],b['text'])
 def test_failed_script_preserves_prior_outputs(self):
  out=self.root/'out';out.mkdir();(out/'episode_script.txt').write_text('previous transcript',encoding='utf-8')
  options=build.EpisodeOptions(settings=self.settings(),out=out,client=FakeLLM([providers.ProviderError('offline')]),skip_tts=True,summary_fallback=False)
  with self.assertRaises(scripts.StoryGenerationError):build.generate_episode_from_stories([STORY],options)
  self.assertEqual((out/'episode_script.txt').read_text(),'previous transcript');self.assertEqual(read_json(out/'generation_progress.json')['failed_story_id'],STORY['story_id'])


class ExtraSafetyTests(OfflineCase):
 def test_incompatible_arithmetic_units_rejected(self):
  value=brief_for();value['derived_comparisons'][0]['metric']='net'
  with self.assertRaises(scripts.ScriptValidationError):scripts.validate_brief(value,STORY)
 def test_repeated_sentence_rejected(self):
  turns=scripts.normalize_turns(DIALOGUE);turns[2]['text']=turns[0]['text']
  self.assertTrue(any('Repeated sentences' in error for error in scripts.validate_dialogue(turns,scripts.validate_brief(brief_for(),STORY),STORY,scripts.word_budget(STORY,self.settings()))))
 def test_indian_grouped_numbers(self):self.assertIn('one lakh twenty five thousand',normalize_tts('Rs 1,25,000'))
 def test_dry_run_does_not_create_output(self):
  out=self.root/'not created';result=build.generate_episode_from_stories([STORY],build.EpisodeOptions(settings=self.settings(),out=out,estimate_only=True))
  self.assertEqual(result['status'],'estimate_only');self.assertFalse(out.exists())
 def test_publication_rolls_back_prior_transcript(self):
  source=self.root/'work';target=self.root/'published';source.mkdir();target.mkdir()
  for name in ['episode_script.txt','episode_manifest.json']:(source/name).write_text('new');(target/name).write_text('old')
  original=os.replace;calls=0
  def fail_second(a,b):
   nonlocal calls
   calls+=1
   if calls==2:raise OSError('simulated publication failure')
   return original(a,b)
  with patch.object(build.os,'replace',side_effect=fail_second):
   with self.assertRaises(OSError):build._publish(source,target,['episode_script.txt','episode_manifest.json'])
  self.assertEqual((target/'episode_script.txt').read_text(),'old');self.assertEqual((target/'episode_manifest.json').read_text(),'old')
 def test_long_stage_two_prompt_omits_duplicate_article(self):
  client=FakeLLM();scripts.process_story(client,STORY,1,1,self.settings(),random.Random(1))
  payload=json.loads(client.calls[1][1]);self.assertNotIn('body_text',payload['source_article']);self.assertNotIn('fact_evidence',payload['fact_brief'])
 def test_grounding_daily_cap(self):
  os.environ['GEMINI_API_KEY']='fixture';settings=self.settings();settings.gemini_model='fixture-flash';settings.gemini_daily_cap=1;settings.gemini_free_grounding_confirmed=True
  transport=FakeTransport([{'candidates':[{'content':{'parts':[{'text':'Background only.'}]},'groundingMetadata':{'groundingChunks':[{'web':{'uri':'https://source.example/report','title':'Report'}}]}}]}])
  grounder=providers.GeminiGrounder(settings,transport,self.ledger());self.assertEqual(grounder.lookup(STORY,brief_for())['status'],'review_required')
  with self.assertRaises(providers.QuotaError):grounder.lookup(STORY,brief_for())
 def test_disclosure_is_required_before_audio(self):
  episode={'turns':[{'speaker':'host_a','text':'Welcome'}],'ai_voiced':True,'disclosure_included':True}
  with patch.object(audio,'require_ffmpeg',return_value='ffmpeg'):
   with self.assertRaises(audio.AudioError):asyncio.run(audio.render_episode(episode,self.root/'bad.m4a',self.settings(),TinyEngine()))


class FinalChecks(OfflineCase):
 def test_final_spoken_count_includes_handoff(self):
  result=scripts.process_story(FakeLLM(),STORY,1,1,self.settings(),random.Random(1))
  self.assertTrue(135<=result['word_count']<=185)
  self.assertEqual(result['word_count'],scripts.story_word_count(result['turns']))
 def test_minute_window_counts_previous_utc_day(self):
  ledger=self.ledger();self.clock.now=math.floor(self.clock.now/86400)*86400+86399
  ledger.reserve('provider',tokens=5000,tpm=8000);self.clock.now+=2
  ledger.reserve('provider',tokens=5000,tpm=8000);self.assertGreaterEqual(sum(self.clock.waits),58)
 def test_settings_empty_optional_template_values(self):
  os.environ.update(GEMINI_DAILY_CAP='',OPENROUTER_FREE_MODELS='')
  self.assertEqual(Settings.from_env().validate().gemini_daily_cap,0)
 def test_paid_safety_caps_cannot_be_raised(self):
  settings=self.settings();settings.groq_rpd=1000
  with self.assertRaises(ValueError):settings.validate()


class AudioRecoveryChecks(OfflineCase):
 def test_nonempty_but_corrupt_cache_is_regenerated(self):
  engine=TinyEngine();text='A source fact.';key=audio.turn_cache_key(engine.cache_identity,'voice','+0%','+0Hz',text);path=self.root/(key+'.mp3');path.write_bytes(b'broken')
  with patch.object(audio,'decode_pcm',side_effect=[audio.AudioError('corrupt'),.2]):
   result=asyncio.run(audio.cached_turn(engine,{'text':text},'voice','+0%','+0Hz',self.root))
  self.assertFalse(result[2]);self.assertEqual(engine.calls,1)
 def test_three_empty_turn_attempts_fail(self):
  class Empty(TinyEngine):
   async def synthesize(self,*args):self.calls+=1;Path(args[-1]).write_bytes(b'')
  async def no_sleep(_):pass
  engine=Empty()
  with self.assertRaises(audio.AudioError):asyncio.run(audio.cached_turn(engine,{'text':'Fact'},'voice','+0%','+0Hz',self.root,sleep=no_sleep))
  self.assertEqual(engine.calls,3);self.assertEqual(list(self.root.glob('*.mp3')),[])


class WebBoundaryLibraryChecks(OfflineCase):
 def test_all_grouped_and_enrichment_source_links_survive(self):
  story=normalize_story({**STORY,'coverage':[{'publisher':'Second publisher','original_url':'https://second.example/story','published':'2026-12-26'}],'context_sources':[{'publisher':'Third publisher','url':'https://third.example/story'}]})
  self.assertEqual({source['url'] for source in story['sources']},{STORY['url'],'https://second.example/story','https://third.example/story'})
 def test_full_context_length_and_truncation_are_honest(self):
  raw={**STORY,'body_text':'source words '*700,'providers':['exa'],'match_scope':'expanded_window'}
  story=normalize_story(raw)
  self.assertTrue(story['context_truncated']);self.assertGreater(story['original_body_characters'],6000);self.assertLessEqual(len(story['body_text']),6000)
  self.assertEqual(story['metadata']['providers'],['exa']);self.assertEqual(raw['body_text'],'source words '*700)
 def test_progress_reports_real_script_stages(self):
  events=[];scripts.generate_script([STORY],FakeLLM(),self.settings(),self.root/'out',progress=lambda *values:events.append(values))
  names=[event[0] for event in events]
  self.assertIn('extracting_facts',names);self.assertIn('writing_dialogue',names);self.assertEqual(names[-1],'script_ready')
 def test_new_jobs_generate_new_scripts_but_retry_reuses_checkpoint(self):
  settings=self.settings();settings.story_cache_dir=self.root/'job1';one=FakeLLM();scripts.process_story(one,STORY,1,1,settings,random.Random(1))
  retry=FakeLLM();scripts.process_story(retry,STORY,1,1,settings,random.Random(1));self.assertEqual(len(retry.calls),0)
  settings.story_cache_dir=self.root/'job2';two=FakeLLM();scripts.process_story(two,STORY,1,1,settings,random.Random(1));self.assertEqual(len(two.calls),2)

if __name__=='__main__':unittest.main(verbosity=2)
