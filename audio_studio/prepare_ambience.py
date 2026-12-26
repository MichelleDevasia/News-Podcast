"""Crossfade a user-owned location recording into a seamless reference loop."""
if __package__ in (None,''):
 import sys
 from pathlib import Path
 sys.path.insert(0,str(Path(__file__).resolve().parents[1]));__package__='audio_studio'
import argparse
import os
from pathlib import Path
import tempfile
from .config import ROOT
from .tts_mix import AudioError,run_ffmpeg,wav_seconds

def prepare_ambience(source,output,crossfade=4.5):
 source=Path(source);output=Path(output)
 if not source.is_file():raise AudioError('Recording does not exist; supply a recording you own.')
 if not .1<=crossfade<=5:raise AudioError('Crossfade must be between 0.1 and 5 seconds.')
 if output.suffix.lower()!='.wav':raise AudioError('Ambience loop output must be WAV.')
 if source.resolve()==output.resolve():raise AudioError('Use a separate output file; original recording is never overwritten.')
 output.parent.mkdir(parents=True,exist_ok=True)
 with tempfile.TemporaryDirectory(prefix='ambience-prepare-',dir=output.parent) as temp:
  decoded=Path(temp)/'source recording.wav'
  run_ffmpeg(['-i',source,'-vn','-ar','48000','-ac','2','-c:a','pcm_s16le',decoded],timeout=300)
  duration=wav_seconds(decoded)
  if duration<=2*crossfade:raise AudioError('Recording is too short for the selected crossfade; use a 3-5 minute clip.')
  end=duration-crossfade
  filters=f'[0:a]asplit=3[body][tail][head];[body]atrim=start={crossfade}:end={end},asetpts=PTS-STARTPTS[mid];[tail]atrim=start={end},asetpts=PTS-STARTPTS[last];[head]atrim=end={crossfade},asetpts=PTS-STARTPTS[first];[last][first]acrossfade=d={crossfade}:c1=tri:c2=tri[seam];[mid][seam]concat=n=2:v=0:a=1[loop]'
  prepared=Path(temp)/'bengaluru loop.wav'
  run_ffmpeg(['-i',decoded,'-filter_complex',filters,'-map','[loop]','-ar','48000','-ac','2','-c:a','pcm_s16le',prepared],timeout=300)
  measured=wav_seconds(prepared)
  if abs(measured-(duration-crossfade))>.1:raise AudioError('Unexpected loop duration; original recording preserved.')
  os.replace(prepared,output)
 return {'output':str(output),'source_seconds':duration,'loop_seconds':measured,'crossfade_seconds':crossfade,'note':'Review by ear; avoid private conversations, copyrighted music and loud horns.'}

def main(argv=None):
 parser=argparse.ArgumentParser(description=__doc__);parser.add_argument('--input',type=Path,required=True);parser.add_argument('--out',type=Path,default=ROOT/'ambience/bengaluru_loop.wav');parser.add_argument('--crossfade',type=float,default=4.5)
 args=parser.parse_args(argv)
 try:
  import json
  print(json.dumps(prepare_ambience(args.input,args.out,args.crossfade),indent=2));return 0
 except (AudioError,OSError,ValueError) as error:print(str(error));return 1
if __name__=='__main__':raise SystemExit(main())
