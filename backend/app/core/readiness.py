"""Read-only dependency checks; never loads models or generates speech."""
import json
from pathlib import Path
import shutil
import subprocess
import requests
from fastapi import APIRouter
from backend.app.core.settings import settings

router = APIRouter()

@router.get('/api/readiness')
def readiness():
    checks = {'ffmpeg': bool(shutil.which('ffmpeg')),
              'ffprobe': bool(shutil.which('ffprobe')),
              'local_tts': False, 'local_tts_model': False}
    # Inspect the isolated interpreter, not the backend interpreter. Never import torch here.
    probe = ("import importlib.util,json; print(json.dumps({m:"
             "importlib.util.find_spec(m) is not None for m in ['torch','parler_tts','soundfile']}))")
    if Path(settings.tts_python).is_file():
        try:
            result = subprocess.run([settings.tts_python, '-c', probe],
                capture_output=True, text=True, timeout=5, check=True)
            checks['local_tts'] = all(json.loads(result.stdout).values())
        except (OSError, subprocess.SubprocessError, ValueError, TypeError):
            pass
    model = Path(settings.tts_model)
    checks['local_tts_model'] = model.is_dir() and (model / 'config.json').is_file() and any(model.glob('*.safetensors'))
    try:
        response = requests.get(settings.ollama_url + '/api/tags', timeout=3)
        response.raise_for_status()
        checks['dialogue_model'] = settings.ollama_model in {
            model.get('name') for model in response.json().get('models', []) if isinstance(model, dict)}
    except (requests.RequestException, ValueError, TypeError, AttributeError):
        checks['dialogue_model'] = False
    from backend.app.services.episode_audio import speech_capabilities,neural_model_path
    speech = speech_capabilities()
    checks["local_tts_model"]=neural_model_path() is not None
    return {'ready': bool(checks['dialogue_model'] and speech['ffmpeg_available'] and (speech['neural_available'] or speech['desktop_available'])),
            'checks': checks, 'speech': speech, 'local_tts_integrated': True,
            'message': 'Conversation uses installed local voices. Read per-language/accent availability; readiness is not voice-quality certification.'}
