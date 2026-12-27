"""Audio-only adapter: immutable supplied stories -> isolated Audio Studio worker.

No collector imports, no news provider calls, no legacy-audio fallback.
"""
from contextlib import asynccontextmanager
import hashlib
import json
import logging
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
import threading
import time
import uuid
from typing import Any,Literal
from fastapi import APIRouter,HTTPException
from pydantic import BaseModel,ConfigDict,Field,model_validator
from backend.app.core.settings import settings
from audio_studio.build_episode import BatchLock
from audio_studio.job_protocol import alive,public_status,write_status
from audio_studio.story_loader import normalize_story
from audio_studio.utils import read_json,digest

REPO=Path(__file__).resolve().parents[3]
WIRE_FIELDS=('snapshot_category','snapshot_sources','generation_mode','story_modes','mp3','turns','timeline','voice_provider','voices','hosts','duration_seconds','duration_status','automatic_target_minutes','warnings','language','accent','ai_voiced','disclosure_included','snapshot_story_ids','source_context_characters','model_context_characters','context_truncated','sources')

class AudioAccessRedaction(logging.Filter):
 def filter(self,record):
  def safe(value):
   return re.sub(r'(/api/audio-studio/jobs/)[0-9a-f]{32}',r'\1[redacted]',str(value)) if isinstance(value,str) or type(value).__name__=='URL' else value
  if isinstance(record.args,tuple):record.args=tuple(safe(value) for value in record.args)
  record.msg=safe(record.msg);return True
for logger_name in ('uvicorn.access','httpx'):logging.getLogger(logger_name).addFilter(AudioAccessRedaction())

class AudioStudioRequest(BaseModel):
 model_config=ConfigDict(extra='forbid')
 request_id:str|None=Field(None,pattern=r'^[0-9a-f]{32}$')
 language:Literal['en']='en'
 category:str=Field('General',max_length=120)
 stories:list[dict[str,Any]]=Field(min_length=1,max_length=50)
 @model_validator(mode='after')
 def validate_snapshot(self):
  if len(json.dumps(self.stories,ensure_ascii=False).encode('utf-8'))>4_000_000:raise ValueError('Audio source snapshot exceeds four MiB.')
  normalized=[normalize_story(story,index+1) for index,story in enumerate(self.stories)]
  ids=[story['story_id'] for story in normalized]
  if len(set(ids))!=len(ids):raise ValueError('Selected stories need distinct story/cluster IDs; no automatic audio deduplication is performed.')
  return self

class AudioStudioJobs:
 def __init__(self,root=None,python=None,retention_hours=None):
  self.base=Path(root) if root else settings.artifact_directory/'audio-studio-jobs'
  default_python = sys.executable if os.environ.get('VERCEL') else (REPO/'audio_studio/.venv'/('Scripts/python.exe' if os.name=='nt' else 'bin/python'))
  self.python=Path(python or os.environ.get('AUDIO_STUDIO_PYTHON') or default_python)
  self.retention_hours=retention_hours or settings.retention_hours
  self.lock=threading.RLock();self.active=set();self.probe=None
 def root(self):self.base.mkdir(parents=True,exist_ok=True);return self.base.resolve()
 def folder(self,job_id):
  if not re.fullmatch(r'[0-9a-f]{32}',job_id):raise HTTPException(404,'Audio job not found or expired.')
  root=self.root();path=root/job_id
  if not path.is_dir() or path.is_symlink() or path.resolve().parent!=root:raise HTTPException(404,'Audio job not found or expired.')
  return path
 def capabilities(self):
  with self.lock:
   if self.probe and time.monotonic()-self.probe[0]<15:return dict(self.probe[1])
  if not self.python.is_file():
   value={'ready':False,'reasons':['Audio Studio Python environment is missing. Install audio_studio/requirements.txt in audio_studio/.venv.']}
  else:
   try:
    response=subprocess.run([str(self.python),'-m','audio_studio.web_worker','--check'],cwd=REPO,stdout=subprocess.PIPE,stderr=subprocess.DEVNULL,text=True,encoding='utf-8',timeout=15,check=False,creationflags=getattr(subprocess,'CREATE_NO_WINDOW',0))
    if response.returncode or len(response.stdout)>20000:raise ValueError
    raw=json.loads(response.stdout)
    value={key:raw[key] for key in ('ready','reasons','configured_providers','voices','quality_verified','voice_catalog_verified','limitation','warnings','conversation_ready','summary_fallback_available') if key in raw}
    if not isinstance(value.get('ready'),bool):raise ValueError
   except (OSError,ValueError,subprocess.SubprocessError):value={'ready':False,'reasons':['Audio Studio environment could not be checked. Verify its Python dependencies and environment settings.']}
  value.update(engine='audio_studio',language='en',accent='en-IN',automatic_duration_formula='0.75 + 1.5 * story_count',quality_verified=False,voice_catalog_verified=False)
  with self.lock:self.probe=(time.monotonic(),value)
  return dict(value)
 def _read(self,path):
  states=[]
  for name in ('status.json','terminal-state.json'):
   try:
    value=read_json(path/name)
    if isinstance(value,dict) and value.get('job_id')==path.name:states.append(value)
   except (OSError,ValueError,TypeError):pass
  if not states:raise HTTPException(503,'Audio job progress is temporarily unavailable; retry shortly.')
  return max(states,key=lambda value:(value.get('attempt',0),value.get('state') in ('completed','failed','interrupted')))
 def _ready_result(self,path,state):
  try:
   receipt=read_json(path/'result-ready.json')
   if receipt.get('attempt')!=state.get('attempt') or receipt.get('input_hash')!=digest(read_json(path/'request.json')):return None
   target=path/'result.json'
   if target.is_symlink() or target.resolve().parent!=path.resolve():return None
   value=read_json(target)
   if digest(value)!=receipt.get('wire_hash') or not value.get('mp3') or not value.get('turns'):return None
   return {key:value[key] for key in WIRE_FIELDS if key in value}
  except (OSError,ValueError,TypeError):return None
 def _persist_recovery(self,path,state):
  try:write_status(path/'terminal-state.json',state);write_status(path/'status.json',state)
  except OSError:
   state['persistence_warning']=True
   logging.getLogger(__name__).warning('audio_studio_status_persistence_deferred')
 def state(self,job_id):
  path=self.folder(job_id);state=self._read(path)
  if state['state']=='running' and not alive(state) and job_id not in self.active and time.time()-state.get('_heartbeat',0)>45:
   if self._ready_result(path,state):state.update(state='completed',stage='completed',message='Completed audio recovered after the server restarted.',_ended_at=time.time())
   else:state.update(state='interrupted',stage='interrupted',message='Audio worker stopped. Retry to resume this exact news snapshot and its validated checkpoints.',error_status=503,_ended_at=time.time())
   self._persist_recovery(path,state)
  if state['state']=='completed' and self._ready_result(path,state) is None:
   state.update(state='failed',stage='failed',message='Stored audio could not be verified. Retry to resume the saved snapshot; no incomplete result was returned.',error_status=503,_ended_at=time.time())
   self._persist_recovery(path,state)
  return state
 def public(self,job_id):return public_status(self.state(job_id))
 def _running(self):
  for path in self.root().iterdir():
   if path.is_dir() and re.fullmatch(r'[0-9a-f]{32}',path.name):
    try:
     state=self.state(path.name)
     if state['state']=='running':return True
    except HTTPException:
     if time.time()-path.stat().st_mtime<45:return True
  return False
 def _begin(self,path,attempt):
  now=time.time();state={'job_id':path.name,'attempt':attempt,'state':'running','stage':'starting','message':'Starting Audio Studio with the saved story snapshot.','_started_at':now,'_stage_started_at':now,'_heartbeat':now}
  write_status(path/'status.json',state)
 def schedule(self,job_id):
  self.active.add(job_id)
  threading.Thread(target=self._run,args=(job_id,),daemon=True,name='audio-studio-'+job_id[:6]).start()
 def _run(self,job_id):
  try:path=self.folder(job_id)
  except HTTPException:
   with self.lock:self.active.discard(job_id)
   logging.getLogger(__name__).warning('audio_studio_job_directory_unavailable');return
  try:
   subprocess.run([str(self.python),'-m','audio_studio.web_worker','--job-dir',str(path)],cwd=REPO,stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL,timeout=7500,check=False,creationflags=getattr(subprocess,'CREATE_NO_WINDOW',0))
  except (OSError,subprocess.SubprocessError):pass
  finally:
   with self.lock:
    self.active.discard(job_id)
    try:
     state=self._read(path)
     if state['state']=='running':
      if self._ready_result(path,state):state.update(state='completed',stage='completed',message='Complete MP3 and transcript are ready.')
      else:state.update(state='failed',stage='failed',message='Audio Studio could not finish. Check the audio environment; the news snapshot and completed checkpoints are retained.',error_status=503)
      state['_ended_at']=time.time();write_status(path/'terminal-state.json',state);write_status(path/'status.json',state)
    except (HTTPException,OSError):logging.getLogger(__name__).warning('audio_studio_terminal_status_unavailable')
 def submit(self,request):
  snapshot=request.model_dump();job_id=request.request_id or uuid.uuid4().hex;snapshot['request_id']=job_id
  root=self.root()
  try:
   with self.lock,BatchLock(root/'.submit.lock.sqlite'):
    path=root/job_id
    if path.exists():
     existing=self.folder(job_id)
     if digest(read_json(existing/'request.json'))!=digest(snapshot):raise HTTPException(409,'This audio request identifier belongs to a different story snapshot.')
     return {'job_id':job_id,'state':self.state(job_id)['state']}
    ready=self.capabilities()
    if not ready['ready']:raise HTTPException(503,'Audio Studio is not ready. '+' '.join(ready.get('reasons',[])))
    if self._running():raise HTTPException(429,'Another Audio Studio episode is running. Retry after it finishes.')
    path.mkdir();write_status(path/'request.json',snapshot);self._begin(path,1);self.schedule(job_id)
    return {'job_id':job_id,'state':'running','automatic_target_minutes':.75+1.5*len(snapshot['stories'])}
  except ValueError:raise HTTPException(429,'Another audio request is starting. Retry shortly.') from None
  except OSError:raise HTTPException(503,'Could not safely persist the audio snapshot. News results are unchanged.') from None
 def retry(self,job_id):
  root=self.root()
  try:
   with self.lock,BatchLock(root/'.submit.lock.sqlite'):
    path=self.folder(job_id);state=self.state(job_id)
    if state['state'] not in ('failed','interrupted'):raise HTTPException(409,'Only failed or interrupted audio jobs can be retried.')
    if self._running() or alive(state):raise HTTPException(429,'Another audio worker is still running; retry after it stops.')
    ready=self.capabilities()
    if not ready['ready']:raise HTTPException(503,'Audio Studio is not ready. '+' '.join(ready.get('reasons',[])))
    # The saved request is never replaced during retry.
    self._begin(path,int(state.get('attempt',1))+1);self.schedule(job_id)
    return {'job_id':job_id,'state':'running'}
  except ValueError:raise HTTPException(429,'Another audio request is starting. Retry shortly.') from None
  except OSError:raise HTTPException(503,'Could not persist the audio retry. The saved news snapshot is unchanged; retry shortly.') from None
 def result(self,job_id):
  state=self.state(job_id)
  if state['state']!='completed':raise HTTPException(409,'Audio is not complete; no partial episode is returned.')
  result=self._ready_result(self.folder(job_id),state)
  if result is None:raise HTTPException(503,'The complete audio result could not be verified. Retry generation; no stale result was returned.')
  return result
 def cleanup(self):
  root=self.root();cutoff=time.time()-self.retention_hours*3600
  with self.lock:
   running=self._running()
   for path in root.iterdir():
    if not(path.is_dir() and re.fullmatch(r'[0-9a-f]{32}',path.name)) or path.is_symlink() or path.resolve().parent!=root:continue
    try:
     state=self.state(path.name)
     if state['state']!='running' and not alive(state) and path.stat().st_mtime<cutoff:shutil.rmtree(path)
    except (HTTPException,OSError):logging.getLogger(__name__).warning('audio_studio_cleanup_deferred')
   cache=root/'turn-cache'
   if not running and cache.is_dir() and not cache.is_symlink():
    for file in cache.iterdir():
     try:
      if file.is_file() and not file.is_symlink() and file.stat().st_mtime<cutoff:file.unlink()
     except OSError:logging.getLogger(__name__).warning('audio_studio_cache_cleanup_deferred')

store=AudioStudioJobs()
@asynccontextmanager
async def audio_lifespan(app):
 stopped=threading.Event()
 def housekeeping():
  while not stopped.wait(300):
   try:store.cleanup()
   except OSError:logging.getLogger(__name__).warning('audio_studio_cleanup_deferred')
 try:store.cleanup()
 except OSError:logging.getLogger(__name__).warning('audio_studio_cleanup_deferred')
 thread=threading.Thread(target=housekeeping,daemon=True,name='audio-studio-retention');thread.start()
 try:yield
 finally:stopped.set();thread.join(timeout=2)
router=APIRouter(prefix='/api/audio-studio',tags=['Audio Studio'],lifespan=audio_lifespan)
@router.get('/capabilities')
def capabilities():return store.capabilities()
@router.post('/jobs',status_code=202)
def submit(request:AudioStudioRequest):return store.submit(request)
@router.get('/jobs/{job_id}')
def status(job_id:str):return store.public(job_id)
@router.post('/jobs/{job_id}/retry',status_code=202)
def retry(job_id:str):return store.retry(job_id)
@router.get('/jobs/{job_id}/result')
def result(job_id:str):return store.result(job_id)
