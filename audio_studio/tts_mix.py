"""CPU-only, turn-cached speech and local FFmpeg mastering.

edge-tts is an unofficial online service wrapper, not an offline TTS engine. Its
code license does not establish commercial rights to Microsoft's service/voices.
For commercial publishing use license-verified Piper or Kokoro ONNX via TTSEngine;
no local model/runtime/weights are installed or invoked by this module.
"""
from __future__ import annotations
if __package__ in (None,''):
 import sys
 from pathlib import Path
 sys.path.insert(0,str(Path(__file__).resolve().parents[1]));__package__='audio_studio'
from abc import ABC,abstractmethod
import argparse
import asyncio
import importlib.metadata
import json
import math
import os
from pathlib import Path
import re
import shutil
import subprocess
import tempfile
import wave
from .events import notify
from .config import ROOT,Settings
from .utils import atomic_json,count_words,digest,normalize_tts,read_json,publish_bundle

class AudioError(RuntimeError):pass

def require_ffmpeg():
 binary=shutil.which('ffmpeg')
 if not binary:raise AudioError('FFmpeg not found. On Windows run: winget install Gyan.FFmpeg ; reopen PowerShell.')
 return binary

def run_ffmpeg(arguments,timeout=180):
 try:
  result=subprocess.run([require_ffmpeg(),'-hide_banner','-nostdin','-y',*map(str,arguments)],capture_output=True,text=True,encoding='utf-8',errors='replace',timeout=timeout,check=False,creationflags=getattr(subprocess,'CREATE_NO_WINDOW',0))
 except subprocess.TimeoutExpired:raise AudioError('FFmpeg timed out; incomplete output was not published.') from None
 if result.returncode:raise AudioError('FFmpeg conversion failed. Check input audio format and available disk space.')
 return result

def wav_seconds(path):
 try:
  with wave.open(str(path),'rb') as handle:
   frames=handle.getnframes();rate=handle.getframerate()
   if not frames or rate<=0:raise AudioError('Empty decoded audio.')
   return frames/rate
 except (wave.Error,EOFError,OSError):raise AudioError('Audio is empty or not decodable PCM WAV.') from None

def decode_pcm(source,target):
 run_ffmpeg(['-xerror','-err_detect','explode','-i',source,'-vn','-ac','1','-ar','48000','-c:a','pcm_s16le',target])
 return wav_seconds(target)

class TTSEngine(ABC):
 name='base'
 @property
 def cache_identity(self):return self.name
 @abstractmethod
 async def list_voices(self):raise NotImplementedError
 @abstractmethod
 async def synthesize(self,text,voice,rate,pitch,path):raise NotImplementedError

class EdgeEngine(TTSEngine):
 name='edge'
 def __init__(self):
  try:
   import edge_tts
   self.module=edge_tts
  except ImportError:raise AudioError('edge-tts is not installed. Run: python -m pip install -r audio_studio/requirements.txt') from None
 @property
 def cache_identity(self):return 'edge:'+importlib.metadata.version('edge-tts')
 async def list_voices(self):return await self.module.list_voices()
 async def synthesize(self,text,voice,rate,pitch,path):
  await self.module.Communicate(text,voice,rate=rate,pitch=pitch).save(str(path))

class LocalEngineHook(TTSEngine):
 """Explicit integration point for a separately license-verified local engine."""
 def __init__(self,name):self.name=name
 async def list_voices(self):raise AudioError('Local-engine hook is unconfigured; no models are installed automatically.')
 async def synthesize(self,*args):raise AudioError('Implement TTSEngine for license-verified local inference before selecting this engine.')

def engine_for(name):
 if name=='edge':return EdgeEngine()
 if name in ('kokoro','piper'):return LocalEngineHook(name)
 raise AudioError('Unknown TTS engine.')

def turn_cache_key(engine,voice,rate,pitch,text):return digest([engine,voice,rate,pitch,normalize_tts(text)])

def check_controls(settings):
 for value,pattern,limit in [(settings.rate_a,r'[+-]\d+%',50),(settings.rate_b,r'[+-]\d+%',50),(settings.pitch_a,r'[+-]\d+Hz',50),(settings.pitch_b,r'[+-]\d+Hz',50)]:
  if not re.fullmatch(pattern,value) or abs(int(re.search(r'[+-]\d+',value)[0]))>limit:raise AudioError('Rates/pitches need signed values within +/-50 percent or Hz.')

async def verify_voices(engine,settings):
 if settings.voice_a==settings.voice_b:raise AudioError('Two distinct voices are required.')
 voices=None
 for attempt in range(3):
  try:
   voices=await asyncio.wait_for(engine.list_voices(),timeout=10)
   if not isinstance(voices,list) or not voices:raise ValueError('Empty or malformed voice catalog.')
   break
  except Exception:
   if attempt==2:
    error=AudioError('The online voice catalog is temporarily unavailable. Saved scripts are intact.')
    error.reason_code='voice_catalog_unavailable';raise error from None
   await asyncio.sleep(2 if attempt==0 else 5)
 catalog={v['ShortName']:v for v in voices if isinstance(v,dict) and v.get('ShortName')}
 for voice in (settings.voice_a,settings.voice_b):
  if voice not in catalog:
   error=AudioError('Selected voice is not available; use --list-voices.');error.reason_code='voice_unavailable';raise error
  if catalog[voice].get('Locale')!='en-IN':raise AudioError('This standalone English pipeline requires two verified en-IN voices.')
 return [catalog[settings.voice_a],catalog[settings.voice_b]]

async def cached_turn(engine,turn,voice,rate,pitch,cache_dir,no_cache=False,sleep=asyncio.sleep):
 cache_dir=Path(cache_dir);cache_dir.mkdir(parents=True,exist_ok=True)
 key=turn_cache_key(engine.cache_identity,voice,rate,pitch,turn['text']);path=cache_dir/(key+'.mp3')
 fd,wav_name=tempfile.mkstemp(prefix=key+'.',suffix='.wav',dir=cache_dir);os.close(fd);wav=Path(wav_name)
 try:
  if path.exists() and path.stat().st_size and not no_cache:
   try:return path,decode_pcm(path,wav),True
   except AudioError:path.unlink(missing_ok=True)
  for attempt in range(3):
   fd,name=tempfile.mkstemp(prefix=key+'.',suffix='.tmp.mp3',dir=cache_dir);os.close(fd);temp=Path(name)
   try:
    await asyncio.wait_for(engine.synthesize(normalize_tts(turn['text']),voice,rate,pitch,temp),timeout=90)
    if not temp.exists() or temp.stat().st_size==0:raise AudioError('TTS returned empty audio.')
    seconds=decode_pcm(temp,wav)
    if not math.isfinite(seconds) or seconds<.08:raise AudioError('TTS returned an unusable audio segment.')
    os.replace(temp,path);return path,seconds,False
   except Exception as error:
    if attempt==2:
     failure=AudioError('TTS turn failed after three attempts; prior valid turns remain cached.')
     failure.reason_code='speech_timeout' if isinstance(error,TimeoutError) else 'speech_no_audio' if type(error).__name__=='NoAudioReceived' else 'speech_unavailable'
     raise failure from None
    # Give the unofficial online service a recovery interval rather than retrying rapidly.
    await sleep(15*(attempt+1) if engine.name=='edge' else 2**attempt)
   finally:temp.unlink(missing_ok=True)
 finally:wav.unlink(missing_ok=True)
 raise AudioError('No completed TTS turn.')

def stitch_waves(segments,target):
 """Stream decoded 48kHz mono PCM16 turns with exact requested silence frames."""
 timeline=[];cursor=0
 with wave.open(str(target),'wb') as output:
  output.setnchannels(1);output.setsampwidth(2);output.setframerate(48000)
  for index,(path,pause_ms) in enumerate(segments):
   with wave.open(str(path),'rb') as source:
    if (source.getnchannels(),source.getsampwidth(),source.getframerate())!=(1,2,48000):raise AudioError('All PCM turns must be 48 kHz mono PCM16.')
    frames=source.getnframes()
    if not frames:raise AudioError('A required PCM turn is empty.')
    while True:
     chunk=source.readframes(48000)
     if not chunk:break
     output.writeframesraw(chunk)
   silence_frames=round(float(pause_ms)*48)
   if silence_frames<0 or silence_frames>48000*10:raise AudioError('Invalid turn pause.')
   remaining=silence_frames
   while remaining:
    take=min(remaining,48000);output.writeframesraw(bytes(take*2));remaining-=take
   timeline.append({'turn_index':index,'start_seconds':cursor/48000,'speech_seconds':frames/48000,'pause_seconds':silence_frames/48000,'end_seconds':(cursor+frames+silence_frames)/48000})
   cursor+=frames+silence_frames
 return timeline

def parse_loudnorm(stderr):
 decoder=json.JSONDecoder()
 for match in re.finditer(r'{',stderr):
  try:
   data,_=decoder.raw_decode(stderr[match.start():])
   required=('input_i','input_tp','input_lra','input_thresh','target_offset')
   if all(key in data and math.isfinite(float(data[key])) for key in required):return {key:float(data[key]) for key in required}
  except (ValueError,TypeError):pass
 return None

def mix_filter(ambience,volume):
 voice='[0:a]aformat=sample_rates=48000:channel_layouts=stereo[voice]'
 if not ambience:return voice+';[voice]anull[mixed]'
 return voice+f';[1:a]aformat=sample_rates=48000:channel_layouts=stereo,highpass=f=100,equalizer=f=2200:t=q:w=1.2:g=-3,volume={volume}[amb];[voice]asplit=2[dry][sc];[amb][sc]sidechaincompress=threshold=0.03:ratio=4:attack=30:release=400[ducked];[dry][ducked]amix=inputs=2:duration=first:normalize=0[mixed]'

def master_audio(voice,output,ambience=None,amb_volume=.045,episode_id='',threads=2):
 output=Path(output)
 if output.suffix.lower() not in ('.m4a','.mp3'):raise AudioError('Output must end in .m4a or .mp3.')
 if not .025<=amb_volume<=.06:raise AudioError('amb-volume must be between 0.025 and 0.06.')
 output.parent.mkdir(parents=True,exist_ok=True);warnings=[]
 ambience=Path(ambience) if ambience else None
 if ambience and not ambience.is_file():warnings.append('Ambience file missing; rendered clean voice-only audio.');ambience=None
 inputs=['-i',voice]+(['-stream_loop','-1','-i',ambience] if ambience else [])
 duration=wav_seconds(voice);base=mix_filter(bool(ambience),amb_volume)
 analyze=run_ffmpeg([*inputs,'-filter_complex_threads',str(threads),'-filter_complex',base+';[mixed]loudnorm=I=-16:LRA=11:TP=-1.5:print_format=json[master]','-map','[master]','-t',str(duration),'-f','null','-'])
 measured=parse_loudnorm(analyze.stderr)
 norm='loudnorm=I=-16:LRA=11:TP=-1.5'
 if measured:
  norm+=f':measured_I={measured["input_i"]}:measured_TP={measured["input_tp"]}:measured_LRA={measured["input_lra"]}:measured_thresh={measured["input_thresh"]}:offset={measured["target_offset"]}:linear=true'
 else:warnings.append('Loudness measurement was non-finite/unparseable; used one-pass loudnorm.')
 codec=['-c:a','aac' if output.suffix.lower()=='.m4a' else 'libmp3lame','-b:a','192k']
 fd,name=tempfile.mkstemp(prefix=output.stem+'.',suffix=output.suffix,dir=output.parent);os.close(fd);temp=Path(name)
 try:
  metadata=f'AI_VOICED=true; DISCLOSURE_INCLUDED=true; EPISODE_ID={episode_id}; ENGINE=audio-studio'
  run_ffmpeg([*inputs,'-filter_complex_threads',str(threads),'-filter_complex',base+';[mixed]'+norm+'[master]','-map','[master]','-t',str(duration),'-ar','48000',*codec,'-metadata','title=Dispatch - AI voiced news briefing','-metadata','comment='+metadata,'-threads',str(threads),temp])
  if not temp.stat().st_size:raise AudioError('Final audio is empty.')
  # Decode the ENTIRE final file. A successful encoder alone is not success.
  with tempfile.TemporaryDirectory(prefix='audio-studio-check-',dir=output.parent) as check:
   seconds=decode_pcm(temp,Path(check)/'validated.wav')
  if abs(seconds-duration)>max(.25,len(codec)*.01):raise AudioError('Final audio duration does not match complete ordered speech.')
  os.replace(temp,output)
 finally:temp.unlink(missing_ok=True)
 return {'output':str(output),'duration_seconds':seconds,'voice_only':ambience is None,'two_pass_loudnorm':measured is not None,'warnings':warnings}

async def render_episode(episode,output,settings=None,engine=None,ambience=None,no_cache=False,progress=None,verified_voices=None):
 settings=(settings or Settings.from_env()).validate();check_controls(settings);require_ffmpeg()
 turns=episode.get('turns') or []
 if not turns or not episode.get('ai_voiced') or not episode.get('disclosure_included'):raise AudioError('Episode needs complete turns and explicit AI disclosure metadata.')
 first=turns[0].get('text','').lower()
 if 'synthetically generated' not in first:raise AudioError('The spoken disclosure must be prefixed to the episode.')
 if any(t.get('speaker') not in ('host_a','host_b') or not t.get('text') or normalize_tts(t['text'])!=t['text'] for t in turns):raise AudioError('Transcript must be exact normalized speech with valid speaker labels.')
 if any(a['speaker']==b['speaker'] for a,b in zip(turns,turns[1:])):raise AudioError('Speakers must alternate.')
 notify(progress,'checking_voices','Verifying two distinct Indian-English voices.')
 engine=engine or EdgeEngine();voices=verified_voices if verified_voices is not None else await verify_voices(engine,settings)
 if settings.voice_a==settings.voice_b or [row.get('ShortName') for row in voices]!=[settings.voice_a,settings.voice_b] or any(row.get('Locale')!='en-IN' for row in voices):raise AudioError('Verified voice catalog does not match selected voices.')
 output=Path(output);output.parent.mkdir(parents=True,exist_ok=True);rows=[]
 manifest_path=output.parent/'episode_manifest.json'
 try:
  with tempfile.TemporaryDirectory(prefix='audio-studio-pcm-',dir=output.parent) as directory:
   directory=Path(directory);segments=[]
   for index,turn in enumerate(turns):
    notify(progress,'generating_audio',f'Generating or resuming speech turn {index+1} of {len(turns)}.',index,len(turns))
    a=turn['speaker']=='host_a';voice=settings.voice_a if a else settings.voice_b
    path,seconds,hit=await cached_turn(engine,turn,voice,settings.rate_a if a else settings.rate_b,settings.pitch_a if a else settings.pitch_b,settings.audio_cache_dir,no_cache)
    pcm=directory/f'turn-{index:04d}.wav';decode_pcm(path,pcm)
    pause=turn.get('pause_after_ms',0);segments.append((pcm,pause));words=count_words(turn['text'])
    rows.append({'turn_index':index,'speaker':turn['speaker'],'host_name':episode.get('hosts',{}).get(turn['speaker'],turn['speaker']),'voice':voice,'text':turn['text'],'word_count':words,'speech_seconds':round(seconds,5),'pause_seconds':pause/1000,'actual_wpm':round(words/seconds*60,2),'cache_hit':hit,'story_ids':turn.get('story_ids',[]),'segment_tag':turn.get('segment_tag','')})
   voice_path=directory/'complete voice.wav';timeline=stitch_waves(segments,voice_path)
   for row,timing in zip(rows,timeline):row.update(timing)
   notify(progress,'mastering_audio','Combining ordered voices and validating the final MP3.')
   result=master_audio(voice_path,directory/output.name,ambience,settings.amb_volume,episode['episode_id'],settings.ffmpeg_threads)
   result['output']=str(output)
   speech=sum(row['speech_seconds'] for row in rows);pauses=sum(row['pause_seconds'] for row in rows)
   manifest={**result,'status':'complete','episode_id':episode['episode_id'],'ai_voiced':True,'disclosure_included':True,'engine':engine.cache_identity,'voice_catalog':[{k:voice.get(k) for k in ('ShortName','Locale','Gender')} for voice in voices],
    'sources':episode.get('sources',[]),'turns':rows,'speech_seconds':speech,'pause_seconds':pauses,'actual_wpm':round(sum(row['word_count'] for row in rows)/speech*60,2),
    'automatic_target_minutes':episode.get('automatic_target_minutes'),'estimated_script_seconds':episode.get('estimated_seconds'),'pronunciation_quality_verified':False,'provenance_note':'Container metadata is not tamper-proof; preserve manifest/script sidecars and platform AI declarations.'}
   atomic_json(directory/'episode_manifest.json',manifest)
   publish_bundle(directory,output.parent,[output.name,'episode_manifest.json'])
   return manifest
 except Exception:
  atomic_json(output.parent/'audio_failure.json',{'status':'failed','episode_id':episode.get('episode_id'),'completed_turns':len(rows),'failed_turn_index':len(rows) if len(rows)<len(turns) else None,'stage':'tts' if len(rows)<len(turns) else 'mastering_or_publication','cache_preserved':True,'prior_successful_output_preserved':output.exists()})
  raise

async def _cli(args):
 settings=Settings.from_env()
 for name in ['voice_a','voice_b','rate_a','rate_b','pitch_a','pitch_b','amb_volume']:
  if getattr(args,name,None) is not None:setattr(settings,name,getattr(args,name))
 engine=engine_for(args.tts_engine)
 if args.list_voices:
  for voice in await engine.list_voices():
   if voice.get('Locale')=='en-IN':print(json.dumps({k:voice.get(k) for k in ('ShortName','Locale','Gender')}))
  return 0
 if args.audition:
  from .script_gen import build_intro_turns,spoken_ist_date
  turns=build_intro_turns(spoken_ist_date(),1)
  episode={'episode_id':'voice-audition','ai_voiced':True,'disclosure_included':True,'turns':turns,'sources':[],'hosts':{'host_a':'Ananya','host_b':'Karthik'}}
 else:episode=read_json(args.script)
 manifest=await render_episode(episode,args.out,settings,engine,args.ambience,args.no_cache)
 print(json.dumps({key:manifest[key] for key in ['status','duration_seconds','actual_wpm','voice_only','output']},indent=2))
 for row in manifest['turns']:print(f'Turn {row["turn_index"]+1} {row["speaker"]}: {row["word_count"]} words / {row["speech_seconds"]:.2f}s speech + {row["pause_seconds"]:.2f}s pause / {row["actual_wpm"]:.1f} WPM')
 return 0

def main(argv=None):
 parser=argparse.ArgumentParser(description=__doc__)
 parser.add_argument('--script',type=Path,default=ROOT/'out/episode_script.json');parser.add_argument('--out',type=Path,default=ROOT/'out/episode.m4a')
 parser.add_argument('--tts-engine',choices=['edge','kokoro','piper'],default='edge');parser.add_argument('--list-voices',action='store_true');parser.add_argument('--audition',action='store_true')
 for name in ['voice-a','voice-b','rate-a','rate-b','pitch-a','pitch-b']:parser.add_argument('--'+name)
 parser.add_argument('--ambience',type=Path);parser.add_argument('--amb-volume',type=float,default=.045);parser.add_argument('--no-cache',action='store_true')
 args=parser.parse_args(argv)
 try:return asyncio.run(_cli(args))
 except AudioError as error:print(str(error));return 1
 except Exception:print('Audio generation failed; check the input and service. Valid cached turns remain.');return 1
if __name__=='__main__':raise SystemExit(main())
