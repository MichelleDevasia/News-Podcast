"""Local-only mastering benchmark. Diagnostic tones are not a podcast/TTS test."""
from pathlib import Path
import json
import math
import struct
import tempfile
import time
import wave
from audio_studio.tts_mix import master_audio

def main():
 results=[]
 with tempfile.TemporaryDirectory(prefix='audio studio benchmark ') as directory:
  directory=Path(directory)
  # One short repeating diagnostic tone, streamed to disk in one-second chunks.
  chunk=b''.join(struct.pack('<h',int(5000*math.sin(2*math.pi*330*i/48000))) for i in range(48000))
  for stories,seconds in [(1,135),(5,495)]:
   voice=directory/f'{stories} story diagnostic.wav'
   with wave.open(str(voice),'wb') as handle:
    handle.setnchannels(1);handle.setsampwidth(2);handle.setframerate(48000)
    for _ in range(seconds):handle.writeframesraw(chunk)
   start=time.perf_counter();result=master_audio(voice,directory/f'{stories} story diagnostic.m4a')
   results.append({'stories':stories,'test_audio_seconds':seconds,'mastering_wall_seconds':round(time.perf_counter()-start,3),'decoded_final_seconds':round(result['duration_seconds'],3),'two_pass':result['two_pass_loudnorm']})
 print(json.dumps({'benchmark':'Real local FFmpeg, generated diagnostic tone, no LLM or TTS/network','results':results},indent=2))
if __name__=='__main__':main()
