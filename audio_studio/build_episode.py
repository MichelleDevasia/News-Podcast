"""Black-box saved news JSON -> hosted free LLM -> two voices -> local mix.

No collector/backend/frontend imports and no network calls in estimate-only mode.
"""
from __future__ import annotations
if __package__ in (None,''):
 import sys
 from pathlib import Path
 sys.path.insert(0,str(Path(__file__).resolve().parents[1]));__package__='audio_studio'
import argparse
import asyncio
from dataclasses import dataclass,field
import json
import os
from pathlib import Path
import shutil
import sqlite3
from .events import notify
from .config import ROOT,Settings
from .llm_providers import LLMProviders,ProviderError,estimate_quota
from .memory import StoryMemory
from .script_gen import StoryGenerationError,generate_script
from .story_loader import load_stories,prepare_stories
from .tts_mix import AudioError,engine_for,render_episode,verify_voices,check_controls
from .utils import atomic_json,digest,publish_bundle as _publish

@dataclass
class EpisodeOptions:
 settings: Settings = field(default_factory=Settings.from_env)
 out: Path = field(default_factory=lambda:ROOT/'out')
 limit: int|None = None
 dedupe_input: bool = False
 provider_order: tuple[str,...]|None = None
 enable_grounding: bool = False
 memory_db: Path|None = None
 summary_fallback: bool = True
 skip_tts: bool = False
 tts_engine: str = 'edge'
 ambience: Path|None = None
 no_cache: bool = False
 seed: int|None = None
 estimate_only: bool = False
 output_format: str = 'm4a'
 # Injection points are for tests/embedding; production CLI never auto-installs models.
 client: object|None = None
 engine: object|None = None
 progress: object|None = None

class BatchLock:
 """OS-backed SQLite transaction lock; automatically released after a crash."""
 def __init__(self,path):self.path=Path(path);self.connection=None
 def __enter__(self):
  try:
   self.connection=sqlite3.connect(self.path,timeout=0)
   self.connection.execute('CREATE TABLE IF NOT EXISTS mutex(id INTEGER PRIMARY KEY)')
   self.connection.execute('BEGIN EXCLUSIVE')
  except sqlite3.OperationalError:
   if self.connection:self.connection.close()
   raise ValueError('Another batch owns this output directory. Wait for it to finish; use a separate --out for another episode.') from None
  return self
 def __exit__(self,*args):
  if self.connection:self.connection.rollback();self.connection.close()



def generate_episode_from_stories(stories,options=None):
 """Synchronous reusable boundary. Accepts raw exported story dicts, preserves order.

Returns a script/manifest dictionary, never a success status for incomplete audio.
Call in a worker thread from any future async backend adapter. No collector access.
"""
 if options is None:options=EpisodeOptions()
 if isinstance(options,dict):options=EpisodeOptions(**options)
 settings=options.settings
 if options.provider_order:settings.provider_order=tuple(options.provider_order)
 settings.validate()
 notify(options.progress,'validating_context','Checking the supplied story snapshot; no news retrieval is performed.')
 prepared,duplicates=prepare_stories(stories,options.limit,options.dedupe_input)
 estimate=estimate_quota(prepared,settings)
 if options.estimate_only:return {'status':'estimate_only','estimate':estimate,'duplicate_warning_count':len(duplicates),'story_ids':[s['story_id'] for s in prepared]}
 if options.output_format not in ('m4a','mp3'):raise ValueError('format must be m4a or mp3.')
 out=Path(options.out);out.mkdir(parents=True,exist_ok=True)
 with BatchLock(out/'.audio-studio.lock.sqlite'):
  run_id=digest({'stories':prepared,'prompt':2,'settings':{'model':settings.groq_model,'target':settings.target_story_seconds}})[:24]
  work=out/'.runs'/run_id;work.mkdir(parents=True,exist_ok=True)
  try:
   if not options.skip_tts:
    from .tts_mix import require_ffmpeg
    require_ffmpeg()
    engine=options.engine or engine_for(options.tts_engine)
    check_controls(settings)
    notify(options.progress,'checking_voices','Checking both online voices before AI script work. Saved scripts will be reused.')
    voices=asyncio.run(verify_voices(engine,settings))
   else:engine=None;voices=None
   client=options.client or LLMProviders(settings,logger=print)
   memory=StoryMemory(options.memory_db) if options.memory_db else None
   episode=generate_script(prepared,client,settings,work,options.no_cache,options.seed,options.enable_grounding,memory,progress=options.progress,allow_summary_fallback=options.summary_fallback)
   if options.skip_tts:
    manifest={'generation_mode':episode['generation_mode'],'story_modes':episode['story_modes'],'warnings':episode['warnings'],'status':'script_only','episode_id':episode['episode_id'],'audio_available':False,'sources':episode['sources'],'ai_voiced':True,'disclosure_included':True,'automatic_target_minutes':episode['automatic_target_minutes'],'estimated_seconds':episode['estimated_seconds'],'note':'No audio generated. Any older audio file is not part of this script-only run.'}
    atomic_json(work/'episode_manifest.json',manifest)
    names=['episode_script.json','episode_script.txt','episode_manifest.json']
   else:
    filename='episode.'+options.output_format
    ambience=options.ambience
    if ambience is None and (ROOT/'ambience/bengaluru_loop.wav').is_file():ambience=ROOT/'ambience/bengaluru_loop.wav'
    manifest=asyncio.run(render_episode(episode,work/filename,settings,engine,ambience,options.no_cache,progress=options.progress,verified_voices=voices))
    manifest.update(generation_mode=episode['generation_mode'],story_modes=episode['story_modes'],warnings=list(dict.fromkeys(episode['warnings']+manifest.get('warnings',[]))))
    manifest['output']=str(out/filename);atomic_json(work/'episode_manifest.json',manifest)
    names=['episode_script.json','episode_script.txt',filename,'episode_manifest.json']
   notify(options.progress,'validating_episode','Validating and publishing the complete transcript and audio.')
   _publish(work,out,names)
   atomic_json(out/'generation_progress.json',{'status':manifest['status'],'episode_id':episode['episode_id'],'completed_story_ids':[s['story_id'] for s in prepared]})
   return {'status':manifest['status'],'episode':episode,'manifest':manifest,'estimate':estimate,'output_directory':str(out)}
  except Exception as error:
   info={'status':'failed','error_type':type(error).__name__,'cache_preserved':True,'previous_published_outputs_preserved':not isinstance(error,OSError),'working_directory':str(work)}
   if isinstance(error,StoryGenerationError):info.update(failed_story_id=error.story_id,stage=error.stage)
   atomic_json(out/'generation_progress.json',info)
   raise

def parser_for():
 parser=argparse.ArgumentParser(description=__doc__)
 sources=parser.add_mutually_exclusive_group();sources.add_argument('--input-dir',type=Path);sources.add_argument('--from-api-json',type=Path)
 parser.add_argument('--limit',type=int);parser.add_argument('--dedupe-input',action='store_true')
 parser.add_argument('--provider-order',default='groq,cloudflare,openrouter');parser.add_argument('--enable-grounding',action='store_true')
 parser.add_argument('--memory-db',nargs='?',const=ROOT/'.cache/history.sqlite',type=Path)
 parser.add_argument('--skip-tts',action='store_true');parser.add_argument('--tts-engine',choices=['edge','kokoro','piper'],default='edge')
 for name in ['voice-a','voice-b','rate-a','rate-b','pitch-a','pitch-b']:parser.add_argument('--'+name)
 parser.add_argument('--ambience',type=Path);parser.add_argument('--amb-volume',type=float,default=.045)
 parser.add_argument('--out','--out-dir',type=Path,default=ROOT/'out');parser.add_argument('--format',choices=['m4a','mp3'],default='m4a')
 parser.add_argument('--no-cache',action='store_true');parser.add_argument('--seed',type=int)
 parser.add_argument('--estimate-only','--dry-run',action='store_true',dest='estimate_only')
 parser.add_argument('--target-story-seconds',type=float,default=90);parser.add_argument('--model',help='Reviewed free-tier Groq model ID')
 return parser

def main(argv=None,script_only=False):
 args=parser_for().parse_args(argv)
 try:
  settings=Settings.from_env();settings.amb_volume=args.amb_volume;settings.target_story_seconds=args.target_story_seconds
  if args.model:settings.groq_model=args.model
  for field in ['voice_a','voice_b','rate_a','rate_b','pitch_a','pitch_b']:
   if getattr(args,field) is not None:setattr(settings,field,getattr(args,field))
  raw,_=load_stories(args.from_api_json or args.input_dir or ROOT/'stories')
  options=EpisodeOptions(settings=settings,out=args.out,limit=args.limit,dedupe_input=args.dedupe_input,provider_order=tuple(x.strip() for x in args.provider_order.split(',') if x.strip()),
   enable_grounding=args.enable_grounding,memory_db=args.memory_db,skip_tts=args.skip_tts or script_only,tts_engine=args.tts_engine,ambience=args.ambience,no_cache=args.no_cache,seed=args.seed,estimate_only=args.estimate_only,output_format=args.format)
  estimate=generate_episode_from_stories(raw,EpisodeOptions(**{**options.__dict__,'estimate_only':True}))
  print(json.dumps(estimate,indent=2))
  if args.estimate_only:return 0
  result=generate_episode_from_stories(raw,options)
  print(json.dumps({'status':result['status'],'output_directory':result['output_directory'],'estimated_seconds':result['episode']['estimated_seconds'],'automatic_target_minutes':result['episode']['automatic_target_minutes']},indent=2))
  manifest=result['manifest']
  if 'turns' in manifest:
   for turn in manifest['turns']:print(f'{turn["speaker"]}: {turn["word_count"]} words, {turn["speech_seconds"]:.2f}s speech, {turn["pause_seconds"]:.2f}s pause, {turn["actual_wpm"]:.1f} WPM')
   print(f'Total actual runtime: {manifest["duration_seconds"]:.2f}s; speech-only WPM: {manifest["actual_wpm"]:.1f}')
  return 0
 except (StoryGenerationError,AudioError,ProviderError) as error:
  print(str(error));return 1
 except (ValueError,OSError,KeyError,TypeError):
  print('Batch failed: invalid input/configuration or filesystem state. Check paths, field names, disk space and documented environment variable names. No credentials or provider response bodies were logged.');return 1
if __name__=='__main__':raise SystemExit(main())
