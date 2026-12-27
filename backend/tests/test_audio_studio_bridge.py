"""Audio-only integration tests: zero collector/provider calls, immutable snapshots."""
import base64
from dataclasses import replace
import hashlib
import json
import os
from pathlib import Path
import shutil
import socket
import tempfile
import time
import unittest
from unittest.mock import patch,Mock
from fastapi.testclient import TestClient
from backend.app.main import app
from backend.app.services import audio_studio_jobs as api,episode_jobs
from audio_studio import web_worker
from audio_studio.job_protocol import process_identity,write_status
from audio_studio.utils import read_json,digest,atomic_json
from audio_studio.build_episode import generate_episode_from_stories


def source(index=0):
 return {'cluster_id':'cluster-'+str(index),'title':'Source headline '+str(index),'original_title':'Source headline '+str(index),'summary':'Short source summary.',
  'enriched_context':['The first complete source report.','Another report provides additional factual details.'],
  'source_name':'Publisher A','source_id':'publisher','link':'https://publisher.example/'+str(index),'published_at':'2026-12-27T01:00:00Z',
  'providers':['exa','newscatcher'],'domains':['publisher.example','other.example'],'match_scope':'india_fallback','match_reason':'All India - source coverage',
  'coverage':[{'publisher':'Publisher B','original_url':'https://other.example/'+str(index),'title':'Related coverage','summary':'Other report summary.'}],
  'context_sources':[{'publisher':'Publisher C','provider':'tavily','url':'https://third.example/report'}],'rank':index+1}

class AudioStudioBridgeTests(unittest.TestCase):
 def setUp(self):
  self.temp=tempfile.TemporaryDirectory(prefix='audio bridge tests ');self.root=Path(self.temp.name)
  self.store=api.AudioStudioJobs(self.root/'jobs',python=Path('missing-python'),retention_hours=1)
  self.patches=[patch.object(api,'store',self.store),patch.object(episode_jobs,'settings',replace(episode_jobs.settings,artifact_directory=self.root/'legacy')),
   patch.object(self.store,'capabilities',return_value={'ready':True,'language':'en','accent':'en-IN'}),
   patch('requests.sessions.Session.request',side_effect=AssertionError('No news or provider calls permitted')),
   patch('urllib.request.urlopen',side_effect=AssertionError('No external HTTP permitted')),
   patch('socket.create_connection',side_effect=AssertionError('No network permitted')),
   patch('backend.app.news_pipeline.orchestrator.run_pipeline',side_effect=AssertionError('Collector must not be called'))]
  for item in self.patches:item.start()
  self.started=[];self.scheduler=patch.object(self.store,'schedule',side_effect=lambda job_id:self.started.append(job_id));self.scheduler.start()
  self.client=TestClient(app);self.client.__enter__()
 def tearDown(self):
  self.client.__exit__(None,None,None);self.scheduler.stop()
  for item in reversed(self.patches):item.stop()
  self.temp.cleanup()
 def submit(self,stories=None,**extra):
  payload={'language':'en','category':'Technology & Software','stories':stories or [source()],**extra}
  response=self.client.post('/api/audio-studio/jobs',json=payload);self.assertEqual(response.status_code,202,response.text)
  return response.json()['job_id'],payload
 def mark(self,job_id,state):
  path=self.store.folder(job_id);status=self.store._read(path);status.update(state=state,stage=state)
  write_status(path/'status.json',status)
  if state!='running':write_status(path/'terminal-state.json',status)
  return status
 def complete(self,job_id):
  path=self.store.folder(job_id);state=self.mark(job_id,'completed')
  wire={'mp3':base64.b64encode(b'fixture').decode(),'turns':[{'host':'A','text':'Synthetic fixture'}],'timeline':[],'ai_voiced':True,'disclosure_included':True,'language':'en','accent':'en-IN'}
  atomic_json(path/'result.json',wire);atomic_json(path/'result-ready.json',{'attempt':state['attempt'],'input_hash':digest(read_json(path/'request.json')),'wire_hash':digest(wire)})
  return wire
 def test_exact_story_snapshot_order_and_all_context_preserved(self):
  stories=[source(i) for i in range(5)];job_id,payload=self.submit(stories)
  saved=read_json(self.store.folder(job_id)/'request.json')
  self.assertEqual(saved['stories'],stories);self.assertEqual(saved['category'],payload['category']);self.assertEqual(self.started,[job_id])
  self.assertEqual(self.client.get('/api/audio-studio/jobs/'+job_id).json()['state'],'running')
 def test_no_second_dedupe_or_limit(self):
  a=source();b=source(1);b['title']=a['title'];b['link']=a['link']
  job_id,_=self.submit([a,b]);self.assertEqual(len(read_json(self.store.folder(job_id)/'request.json')['stories']),2)
 def test_idempotent_create_and_conflicting_reuse(self):
  request_id='a'*32;job_id,_=self.submit(request_id=request_id);self.submit(request_id=request_id)
  self.assertEqual(len(self.started),1)
  response=self.client.post('/api/audio-studio/jobs',json={'request_id':request_id,'stories':[source(9)]})
  self.assertEqual(response.status_code,409);self.assertEqual(job_id,request_id)
 def test_completed_snapshot_cannot_be_reused_for_changed_category_or_context(self):
  job_id,payload=self.submit(request_id='b'*32);self.complete(job_id)
  for field in ('category','context'):
   import copy
   changed=copy.deepcopy(payload)
   if field=='category':changed['category']='Health & Medicine'
   else:changed['stories'][0]['enriched_context']=['A different source update.']
   self.assertEqual(self.client.post('/api/audio-studio/jobs',json=changed).status_code,409)
  self.assertEqual(len(self.started),1)
 def test_non_english_rejected_without_synthesis(self):
  for language in ('ml','ta','hi','kn'):
   with self.subTest(language=language):self.assertEqual(self.client.post('/api/audio-studio/jobs',json={'language':language,'stories':[source()]}).status_code,422)
  self.assertEqual(self.started,[])
 def test_missing_source_context_rejected(self):
  self.assertEqual(self.client.post('/api/audio-studio/jobs',json={'stories':[{'title':'Headline only'}]}).status_code,422)
 def test_missing_provider_setup_fails_only_audio(self):
  self.store.capabilities.return_value={'ready':False,'reasons':['Free provider not configured.']}
  self.assertEqual(self.client.post('/api/audio-studio/jobs',json={'stories':[source()]}).status_code,503)
  self.assertEqual(self.client.get('/api/health').status_code,200);self.assertEqual(self.client.get('/api/options').status_code,200);self.assertEqual(self.started,[])
 def test_single_capacity(self):
  self.submit();response=self.client.post('/api/audio-studio/jobs',json={'stories':[source(1)]});self.assertEqual(response.status_code,429);self.assertEqual(len(self.started),1)
 def test_retry_uses_identical_saved_snapshot(self):
  job_id,_=self.submit([source(),source(1)]);before=(self.store.folder(job_id)/'request.json').read_bytes();self.mark(job_id,'failed')
  self.assertEqual(self.client.post('/api/audio-studio/jobs/'+job_id+'/retry').status_code,202)
  self.assertEqual((self.store.folder(job_id)/'request.json').read_bytes(),before);self.assertEqual(self.store._read(self.store.folder(job_id))['attempt'],2)
 def test_no_partial_result(self):
  job_id,_=self.submit();self.assertEqual(self.client.get('/api/audio-studio/jobs/'+job_id+'/result').status_code,409)
 def test_completed_result_excludes_internal_paths(self):
  job_id,_=self.submit();wire=self.complete(job_id)
  self.assertEqual(self.client.get('/api/audio-studio/jobs/'+job_id+'/result').json(),wire)
  public=self.client.get('/api/audio-studio/jobs/'+job_id).json();self.assertFalse(any(key.startswith('_') for key in public));self.assertNotIn(str(self.root),json.dumps(public))
 def test_tampered_result_not_reported_success(self):
  job_id,_=self.submit();self.complete(job_id);atomic_json(self.store.folder(job_id)/'result.json',{'mp3':'changed','turns':[]})
  self.assertEqual(self.client.get('/api/audio-studio/jobs/'+job_id).json()['state'],'failed')
  self.assertEqual(self.client.get('/api/audio-studio/jobs/'+job_id+'/result').status_code,409)
  self.assertEqual(self.client.post('/api/audio-studio/jobs/'+job_id+'/retry').status_code,202)
 def test_expiry_deletes_only_owned_completed_jobs(self):
  job_id,_=self.submit();self.mark(job_id,'failed');path=self.store.folder(job_id);old=time.time()-7200;os.utime(path,(old,old))
  user_file=self.store.root()/'keep.txt';user_file.write_text('preserve')
  self.store.cleanup();self.assertFalse(path.exists());self.assertTrue(user_file.exists())
 def test_restart_running_worker_is_not_falsely_interrupted(self):
  job_id,_=self.submit();path=self.store.folder(job_id);state=self.store._read(path);state.update(_worker_pid=os.getpid(),_process_identity=process_identity(os.getpid()),_heartbeat=time.time()-100)
  write_status(path/'status.json',state);self.assertEqual(self.store.public(job_id)['state'],'running')
 def test_stopped_worker_can_resume_after_restart(self):
  job_id,_=self.submit();path=self.store.folder(job_id);state=self.store._read(path);state['_heartbeat']=time.time()-100
  write_status(path/'status.json',state);self.assertEqual(self.store.public(job_id)['state'],'interrupted')
  self.assertEqual(self.client.post('/api/audio-studio/jobs/'+job_id+'/retry').status_code,202)
 def test_worker_start_failure_is_reported_and_snapshot_kept(self):
  job_id,_=self.submit()
  with patch.object(api.subprocess,'run',side_effect=OSError('fixture launch failure')):self.store._run(job_id)
  self.assertEqual(self.store.public(job_id)['state'],'failed');self.assertTrue((self.store.folder(job_id)/'request.json').exists())
 def test_job_paths_are_not_public_file_access(self):
  self.assertEqual(self.client.get('/api/audio-studio/jobs/not-an-id').status_code,404)
 def test_audio_source_validation_does_not_rewrite_news_options(self):
  before=self.client.get('/api/options').json();self.submit();self.assertEqual(self.client.get('/api/options').json(),before)

 @unittest.skipUnless(shutil.which('ffmpeg'),'FFmpeg not installed')
 def test_mocked_script_tts_worker_real_ffmpeg_player_handoff(self):
  from audio_studio.tests.test_pipeline import STORY,FakeLLM,TinyEngine
  job_id,_=self.submit([{**STORY,'cluster_id':STORY['story_id']}]);path=self.store.folder(job_id)
  def build_mocked(stories,options):
   options.client=FakeLLM();options.engine=TinyEngine();options.settings.cache_dir=self.root/'quota'
   return generate_episode_from_stories(stories,options)
  with patch.object(web_worker,'generate_episode_from_stories',side_effect=build_mocked):self.assertEqual(web_worker.run_job(path),0)
  response=self.client.get('/api/audio-studio/jobs/'+job_id+'/result');self.assertEqual(response.status_code,200,response.text)
  wire=response.json();self.assertEqual(wire['snapshot_category'],'Technology & Software');self.assertEqual(wire['snapshot_sources'][0]['cluster_id'],STORY['story_id']);self.assertEqual(wire['generation_mode'],'conversation');self.assertEqual(wire['story_modes'][0]['mode'],'conversation');self.assertEqual(wire['snapshot_story_ids'],[STORY['story_id']]);self.assertTrue(wire['ai_voiced']);self.assertTrue(wire['mp3']);self.assertEqual(wire['hosts']['A'],'Ananya');self.assertEqual(len(wire['turns']),len(wire['timeline']))
  self.assertTrue(any('Tharun Moorthy' in turn['text'] for turn in wire['turns']))

 def test_progress_persistence_failure_remains_safe_and_retryable(self):
  job_id,_=self.submit();path=self.store.folder(job_id);state=self.store._read(path);state['_heartbeat']=time.time()-100
  write_status(path/'status.json',state)
  with patch.object(api,'write_status',side_effect=PermissionError('fixture filesystem lock')):
   response=self.client.get('/api/audio-studio/jobs/'+job_id)
  self.assertEqual(response.status_code,200);self.assertEqual(response.json()['state'],'interrupted');self.assertTrue(response.json()['persistence_warning'])
  self.mark(job_id,'failed')
  with patch.object(api,'write_status',side_effect=PermissionError('fixture filesystem lock')):
   self.assertEqual(self.client.post('/api/audio-studio/jobs/'+job_id+'/retry').status_code,503)
