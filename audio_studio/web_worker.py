"""Isolated JSON-in/audio-out worker. Never imports the collector or backend."""
import argparse
import base64
import importlib.util
import json
from pathlib import Path
import os
import re
import shutil
from .build_episode import BatchLock,EpisodeOptions,generate_episode_from_stories
from .config import Settings,CF_MODELS
from .job_protocol import Reporter
from .script_gen import StoryGenerationError
from .story_loader import normalize_story
from .tts_mix import AudioError
from .llm_providers import ProviderError
from .utils import read_json,atomic_json,digest


def capabilities():
 result={'engine':'audio_studio','ready':False,'language':'en','accent':'en-IN','voices':['en-IN-NeerjaNeural','en-IN-PrabhatNeural'],'quality_verified':False,'voice_catalog_verified':False,'configured_providers':[],
  'automatic_duration_formula':'0.75 + 1.5 * story_count','reasons':[],'warnings':[],'summary_fallback_available':True}
 if not importlib.util.find_spec('edge_tts'):result['reasons'].append('Install audio_studio/requirements.txt in the Audio Studio environment.')
 if not shutil.which('ffmpeg'):result['reasons'].append('FFmpeg is missing. Run winget install Gyan.FFmpeg and reopen the server terminal.')
 try:
  settings=Settings.from_env().validate()
  if not all(re.fullmatch(r'en-IN-[A-Za-z]+Neural',voice) for voice in (settings.voice_a,settings.voice_b)):
   result['reasons'].append('Audio Studio requires two valid en-IN voice settings.')
  else:result['voices']=[settings.voice_a,settings.voice_b]
  configured={'groq':bool(os.environ.get('GROQ_API_KEY')),'cloudflare':bool(os.environ.get('CF_ACCOUNT_ID') and os.environ.get('CF_API_TOKEN')) and CF_MODELS.get(settings.cf_model,{}).get('source')=='hosted','openrouter':bool(os.environ.get('OPENROUTER_API_KEY'))}
  result['configured_providers']=[provider for provider in settings.provider_order if configured.get(provider)]
  if not result['configured_providers']:result['warnings'].append('No free AI provider is configured; supplied summaries can still be read by the two hosts.')
  result['conversation_ready']=bool(result['configured_providers'])
 except (ValueError,TypeError):result['reasons'].append('Audio Studio environment settings are invalid; check the documented variable names.')
 result['ready']=not result['reasons']
 result['limitation']='English with two Indian-English Edge voices only. Online voice availability and pronunciation are checked/reviewed separately. Other languages are not silently substituted.'
 return result

def result_wire(result,snapshot):
 episode=result['episode'];manifest=result['manifest'];stories=[normalize_story(story,index+1) for index,story in enumerate(snapshot['stories'])]
 ids=[story['story_id'] for story in stories]
 if manifest.get('status')!='complete' or [story['story_id'] for story in episode['stories']]!=ids:raise ValueError('Completed story order/count does not match snapshot.')
 if not manifest.get('ai_voiced') or not manifest.get('disclosure_included'):raise ValueError('Missing audio disclosure.')
 if len(manifest['turns'])!=len(episode['turns']):raise ValueError('Incomplete audio turns.')
 covered={identity for turn in episode['turns'] for identity in turn.get('story_ids',[])}
 if not set(ids)<=covered:raise ValueError('Selected story coverage is incomplete.')
 turns=[];timeline=[];indices={identity:index+1 for index,identity in enumerate(ids)}
 for index,(turn,segment) in enumerate(zip(episode['turns'],manifest['turns'])):
  if turn['text']!=segment['text'] or segment['turn_index']!=index:raise ValueError('Transcript does not match synthesized segments.')
  host='A' if turn['speaker']=='host_a' else 'B'
  turns.append({'host':host,'text':turn['text'],'sources':[indices[value] for value in turn.get('story_ids',[]) if value in indices]})
  timeline.append({'host':host,'text':turn['text'],'turn_index':index,'start':segment['start_seconds'],'end':segment['start_seconds']+segment['speech_seconds']})
 output=Path(manifest['output']);audio=output.read_bytes()
 if not audio or output.suffix!='.mp3':raise ValueError('Missing complete MP3.')
 target=.75+1.5*len(ids);actual=manifest['duration_seconds']
 return {'mp3':base64.b64encode(audio).decode('ascii'),'turns':turns,'timeline':timeline,'voice_provider':'edge','voices':[row['ShortName'] for row in manifest['voice_catalog']],
  'hosts':{'A':'Ananya','B':'Karthik'},'duration_seconds':actual,'duration_status':'shorter' if actual<target*60*.85 else 'longer' if actual>target*60*1.15 else 'within_target',
  'automatic_target_minutes':target,'warnings':list(dict.fromkeys(episode['warnings']+manifest.get('warnings',[])+['AI dialogue and pronunciation require listening review before publication.'])),
  'snapshot_category':snapshot.get('category',''),'snapshot_sources':[{'cluster_id':str(row.get('cluster_id') or row.get('story_id') or row.get('id') or ''),'title':row.get('title') or row.get('headline') or '', 'url':row.get('link') or row.get('url') or '', 'enriched_context':row.get('enriched_context',[])} for row in snapshot['stories']],
  'generation_mode':episode.get('generation_mode','conversation'),'story_modes':episode.get('story_modes',[]),
  'language':'en','accent':'en-IN','ai_voiced':True,'disclosure_included':True,'snapshot_story_ids':ids,'source_context_characters':[story.get('original_body_characters',len(story['body_text'])) for story in stories],'model_context_characters':[len(story['body_text']) for story in stories],'context_truncated':[story.get('context_truncated',False) for story in stories],'sources':episode['sources']}

def run_job(directory):
 directory=Path(directory).resolve();snapshot=read_json(directory/'request.json')
 with Reporter(directory) as reporter:
  try:
   if snapshot.get('language')!='en':raise ValueError('Only English is supported.')
   with BatchLock(directory.parent/'.generation.lock.sqlite'):
    settings=Settings.from_env().validate()
    # Job-specific script checkpoints; shared global provider ledger stays intact.
    settings.story_cache_dir=directory/'script-cache'
    settings.audio_cache_dir=directory.parent/'turn-cache'
    reporter.progress('validating_context','Checking the saved selected stories. No news provider will be contacted.')
    result=generate_episode_from_stories(snapshot['stories'],EpisodeOptions(settings=settings,out=directory/'output',limit=None,dedupe_input=False,enable_grounding=False,output_format='mp3',progress=reporter.progress))
    reporter.progress('validating_episode','Checking complete story coverage, transcript and MP3.')
    wire=result_wire(result,snapshot)
    atomic_json(directory/'result.json',wire)
    atomic_json(directory/'result-ready.json',{'attempt':reporter.state['attempt'],'input_hash':digest(snapshot),'wire_hash':digest(wire)})
    reporter.finish('completed','Complete MP3 and speaker-labelled transcript are ready.',completed=len(snapshot['stories']),total=len(snapshot['stories']))
    return 0
  except Exception as error:
   fields={'error_status':503}
   if isinstance(error,StoryGenerationError):
    reason=error.diagnostic.get('message','Source validation did not complete.')
    message=f'Audio script failed during {error.stage}: {reason} Completed checkpoints remain; retry resumes the same news snapshot.'
    fields['failed_story_id']=error.story_id
   elif isinstance(error,AudioError):
    reasons={'voice_catalog_unavailable':'The online voice catalog is temporarily unavailable. No new script generation was started.','voice_unavailable':'A selected voice is unavailable; no substitute voice was used.','speech_timeout':'The online voice service timed out.','speech_no_audio':'The online voice service returned no audio.','speech_unavailable':'The online voice service could not complete a turn.'}
    reason=reasons.get(getattr(error,'reason_code',''),str(error) if str(error) in ('Transcript must be exact normalized speech with valid speaker labels.','Speakers must alternate.','FFmpeg conversion failed. Check input audio format and available disk space.','Final audio duration does not match complete ordered speech.') else 'Speech or MP3 validation did not complete.')
    message=reason+' The script and completed audio turns are saved. Retry resumes speech without repeating the news search or completed script generation.'
   elif isinstance(error,ProviderError):message='Free AI providers are unavailable or rate limited. Check configuration/quota and retry; saved work is retained.'
   elif isinstance(error,TimeoutError):message='Audio generation exceeded its time limit. Saved checkpoints remain available for retry.'
   else:message='Audio Studio could not complete this episode. The saved news snapshot and completed work are retained for retry.'
   reporter.finish('failed',message,**fields);return 1

def main(argv=None):
 parser=argparse.ArgumentParser(description=__doc__);parser.add_argument('--check',action='store_true');parser.add_argument('--job-dir',type=Path)
 args=parser.parse_args(argv)
 if args.check:print(json.dumps(capabilities()));return 0
 if not args.job_dir:parser.error('--job-dir is required unless --check is used')
 try:return run_job(args.job_dir)
 except Exception:return 1
if __name__=='__main__':raise SystemExit(main())
