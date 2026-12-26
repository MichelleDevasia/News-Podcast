"""Complete, ordered speech assembly with measured chunk timing and safe local retries."""
import hashlib
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import threading
import time

from fastapi import HTTPException
from backend.app.core.settings import ROOT, settings
from backend.app.services.speech_config import LANGUAGE_VOICES, LANGUAGE_NAMES, SPEECH_PROFILE_VERSION


def neural_model_path():
    configured = Path(settings.tts_model)
    if configured.is_dir() and (configured / 'config.json').is_file() and any(configured.glob('*.safetensors')):
        return configured.resolve()
    # The approved benchmark records the exact downloaded revision here.
    try:
        report = json.loads((ROOT / 'data/tts-benchmark/report.json').read_text(encoding='utf-8'))
        candidate = Path(report.get('model_path', ''))
        if report.get('model') == settings.tts_model and candidate.is_dir() and (candidate/'config.json').is_file() and any(candidate.glob('*.safetensors')):
            return candidate.resolve()
    except (OSError, ValueError, TypeError):
        pass
    return None


def desktop_voices():
    if os.name != 'nt':
        return []
    try:
        result = subprocess.run(['powershell.exe', '-NoProfile', '-NonInteractive', '-Command',
            "Add-Type -AssemblyName System.Speech; $s=New-Object System.Speech.Synthesis.SpeechSynthesizer; "
            "try { @($s.GetInstalledVoices() | Where-Object { $_.Enabled -and $_.VoiceInfo.Culture.Name -eq 'en-US' } | "
            "ForEach-Object { $_.VoiceInfo.Name }) | ConvertTo-Json -Compress } finally { $s.Dispose() }"],
            capture_output=True, text=True, check=True, timeout=10)
        names = json.loads(result.stdout)
        return names if isinstance(names, list) else [names] if isinstance(names, str) else []
    except (OSError, subprocess.SubprocessError, ValueError):
        return []


def speech_capabilities():
    model = neural_model_path()
    dependencies = False
    if Path(settings.tts_python).is_file():
        try:
            probe = subprocess.run([settings.tts_python, '-c',
                "import importlib.util; print(int(all(importlib.util.find_spec(m) is not None for m in ['torch','parler_tts','soundfile'])))"],
                capture_output=True, text=True, check=True, timeout=8)
            dependencies = probe.stdout.strip() == '1'
        except (OSError, subprocess.SubprocessError):
            pass
    neural = bool(model and dependencies)
    desktop = desktop_voices()
    tools = bool(shutil.which('ffmpeg') and shutil.which('ffprobe'))
    return dict(neural_available=neural and tools, desktop_available=len(desktop)>=2 and tools,
        desktop_voices=desktop[:2], ffmpeg_available=tools,
        languages={code:dict(name=LANGUAGE_NAMES[code], candidate_voices=list(voices),
            available=tools and (neural or code=='en' and len(desktop)>=2),
            accents=((['co.in'] if neural else [])+(['com'] if len(desktop)>=2 else [])) if code=='en' else [],
            quality_verified=False) for code, voices in LANGUAGE_VOICES.items()},
        limitation='Local neural model/dependencies require setup and listening review. Desktop fallback is US English only; other accents are not certified.')


def select_provider(language, accent):
    capability = speech_capabilities()
    if not capability['ffmpeg_available']:
        raise HTTPException(503, 'FFmpeg and FFprobe are required to validate the complete episode.')
    if language=='en' and accent=='com' and capability.get('desktop_available'):
        return 'windows_desktop', capability['desktop_voices']
    if capability['neural_available']:
        if language=='en' and accent!='co.in':
            raise HTTPException(422, 'This local neural voice pair has only Indian English enabled. Select India (English); other accents remain unverified.')
        return 'indic_parler', list(LANGUAGE_VOICES[language])
    raise HTTPException(503, 'Two local voices are not ready for this language/accent. US English desktop voices are available on supported Windows systems. For multilingual neural speech, complete the Indic Parler-TTS setup and benchmark; no English or same-voice substitution was made.')


def split_text(text, limit=260):
    # Keep exactly the same words and punctuation in transcript and synthesized chunks.
    words = re.sub(r'\s+', ' ', text).strip().split(' ')
    chunks, current = [], ''
    for word in words:
        if current and len(current)+len(word)+1>limit:
            chunks.append(current)
            current = ''
        current = (current+' '+word).strip()
    if current:
        chunks.append(current)
    return chunks


def probe_duration(path):
    try:
        result = subprocess.run(['ffprobe','-v','error','-show_entries','format=duration','-of','json',str(path)],
            capture_output=True, text=True, timeout=30, check=True)
        seconds = float(json.loads(result.stdout)['format']['duration'])
        if not .03 < seconds < 14400:
            raise ValueError('Invalid duration')
        return seconds
    except (OSError, subprocess.SubprocessError, ValueError, KeyError) as exc:
        raise HTTPException(503, 'A speech segment is empty, corrupt or has an invalid duration.') from exc


def run_worker(command, expected, progress):
    # stdout contains only completed opaque chunk IDs; never source text or raw stderr.
    process = subprocess.Popen(command, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, text=True)
    deadline = time.monotonic()+7200
    stopped = threading.Event()
    def watchdog():
        while not stopped.wait(1):
            if time.monotonic()>deadline:
                process.kill()
                break
    monitor = threading.Thread(target=watchdog, daemon=True)
    monitor.start()
    complete = set()
    try:
        for line in process.stdout:
            try:
                item = json.loads(line)
                if item.get('chunk') in expected:
                    complete.add(item['chunk'])
                    progress('generating_audio', f'Speech chunks {len(complete)} / {len(expected)}',len(complete),len(expected))
            except (ValueError, TypeError, AttributeError):
                continue
        if process.wait(timeout=15) != 0 or complete != expected:
            raise HTTPException(503, 'Local speech did not complete every segment. Completed work is retained; retry this job.')
    finally:
        stopped.set()
        if process.poll() is None:
            process.kill()
            process.wait()
        if process.stdout:
            process.stdout.close()


def render_episode(turns, language, accent, directory, progress, provider_info=None):
    provider, voices = provider_info or select_provider(language, accent)
    directory = Path(directory)
    chunks_directory = directory/'chunks'
    chunks_directory.mkdir(parents=True, exist_ok=True)
    chunks = []
    for index, turn in enumerate(turns):
        turn.text = re.sub(r'\s+', ' ', turn.text).strip()
        for text in split_text(turn.text,260 if language=='en' else 180):
            host = int(turn.host=='B')
            identity = json.dumps([provider,voices[host],language,accent,settings.tts_revision,SPEECH_PROFILE_VERSION,text],ensure_ascii=True)
            key = hashlib.sha256(identity.encode()).hexdigest()
            chunks.append(dict(id=key, text=text, host=host, voice=voices[host], turn=index))
    manifest = directory/'speech-manifest.json'
    manifest.write_text(json.dumps(chunks, ensure_ascii=True), encoding='utf-8')
    for chunk in chunks:
        path = chunks_directory/(chunk['id']+'.wav')
        if path.exists():
            try:
                probe_duration(path)
            except HTTPException:
                path.unlink()
    if provider=='windows_desktop':
        command = ['powershell.exe','-NoProfile','-NonInteractive','-File',
            str(Path(__file__).with_name('speech_segments.ps1')),str(manifest),str(chunks_directory)]
    else:
        command = [settings.tts_python,str(ROOT/'scripts/local_tts_worker.py'),
            '--manifest',str(manifest),'--output',str(chunks_directory),
            '--model',str(neural_model_path()),'--device',settings.tts_device]
    try:
        run_worker(command,{c['id'] for c in chunks},progress)
    except HTTPException:
        # One bounded retry reuses only previously validated WAVs.
        run_worker(command,{c['id'] for c in chunks},progress)
    progress('validating_episode','Validating every speech chunk and assembling MP3',0,1)
    timeline, duration, files = [], 0.0, []
    for position, chunk in enumerate(chunks):
        source = chunks_directory/(chunk['id']+'.wav')
        seconds = probe_duration(source)
        pause = .30 if position+1<len(chunks) and chunks[position+1]['turn']!=chunk['turn'] else .10 if position+1<len(chunks) else 0
        normalized = chunks_directory/(str(position)+'-'+chunk['id']+'.pcm.wav')
        subprocess.run(['ffmpeg','-y','-v','error','-xerror','-i',str(source),'-af',f'apad=pad_dur={pause}','-ar','24000','-ac','1','-c:a','pcm_s16le',str(normalized)],
            check=True, timeout=60, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        files.append(normalized)
        timeline.append(dict(host='B' if chunk['host'] else 'A',text=chunk['text'],turn_index=chunk['turn'],
                             start=round(duration,3),end=round(duration+seconds,3)))
        duration += seconds+pause
    concat = directory/'concat.txt'
    # Paths are generated internally; relative hashes avoid shell/concat path injection.
    concat.write_text('\n'.join("file 'chunks/"+path.name+"'" for path in files),encoding='utf-8')
    temporary, final = directory/'episode.partial.mp3', directory/'episode.mp3'
    try:
        subprocess.run(['ffmpeg','-y','-v','error','-xerror','-f','concat','-safe','1','-i',str(concat),
            '-af','loudnorm=I=-18:TP=-2:LRA=11','-c:a','libmp3lame','-b:a','128k',str(temporary)],
            check=True, timeout=180, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        measured = probe_duration(temporary)
        subprocess.run(['ffmpeg','-v','error','-xerror','-i',str(temporary),'-f','null','-'],
            check=True, timeout=120, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        if abs(measured-duration)>max(1.5,duration*.01):
            raise HTTPException(503,'The final MP3 duration does not match its complete segment sequence.')
        temporary.replace(final)
    except (OSError, subprocess.SubprocessError) as exc:
        raise HTTPException(503,'MP3 assembly or validation failed; completed speech is retained for retry.') from exc
    finally:
        if temporary.exists():
            temporary.unlink()
    return dict(path=final,voice_provider=provider,voices=voices,duration_seconds=measured,timeline=timeline)
