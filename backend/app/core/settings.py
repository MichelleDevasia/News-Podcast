"""Validated backend configuration, loaded once from the project root."""
import os
from dataclasses import dataclass, field
from pathlib import Path
from typing import Mapping
from urllib.parse import urlsplit
from dotenv import load_dotenv

ROOT = Path(__file__).resolve().parents[3]
load_dotenv(ROOT / '.env')

@dataclass(frozen=True)
class Settings:
    ollama_url: str
    ollama_model: str
    ollama_timeout_seconds: int
    tts_model: str
    tts_revision: str
    tts_device: str
    tts_python: str
    newsdata_enabled: bool
    newsdata_api_key: str = field(repr=False)
    frontend_origins: tuple[str, ...]
    artifact_directory: Path
    retention_hours: int
    windows_us_voices: bool

def load_settings(env: Mapping[str, str]) -> Settings:
    def value(name, default):
        return env.get(name, '').strip() or default
    def positive(name, default):
        try:
            result = int(value(name, str(default)))
        except ValueError:
            raise ValueError(f'{name} must be a positive integer') from None
        if result <= 0:
            raise ValueError(f'{name} must be a positive integer')
        return result
    def flag(name):
        result = value(name, 'false').lower()
        if result not in {'true', 'false', '1', '0'}:
            raise ValueError(f'{name} must be true or false')
        return result in {'true', '1'}
    url = value('OLLAMA_URL', 'http://127.0.0.1:11434').rstrip('/')
    parsed = urlsplit(url)
    if (parsed.scheme not in {'http', 'https'} or
        parsed.hostname not in {'127.0.0.1', 'localhost', '::1'} or
        parsed.username or parsed.password or parsed.query or parsed.fragment or parsed.path):
        raise ValueError('OLLAMA_URL must be a local HTTP(S) origin without credentials')
    try:
        parsed.port
    except ValueError:
        raise ValueError('OLLAMA_URL has an invalid port') from None
    device = value('LOCAL_TTS_DEVICE', 'cpu')
    if device not in {'cpu', 'cuda'}:
        raise ValueError('LOCAL_TTS_DEVICE must be cpu or cuda')
    origins = tuple(o.strip() for o in value('FRONTEND_ORIGINS',
        'http://localhost:5173,http://127.0.0.1:5173').split(',') if o.strip())
    for origin in origins:
        item = urlsplit(origin)
        if item.scheme not in {'http', 'https'} or not item.netloc or item.path or item.query or item.fragment or item.username:
            raise ValueError('FRONTEND_ORIGINS must contain HTTP(S) origins')
    default_dir = '/tmp/news-podcast-data' if value('VERCEL', '') else 'data'
    directory = Path(value('ARTIFACT_DIRECTORY', default_dir))
    if not directory.is_absolute():
        directory = ROOT / directory
    return Settings(
        ollama_url=url, ollama_model=value('OLLAMA_MODEL', 'gemma3:4b'),
        ollama_timeout_seconds=positive('OLLAMA_TIMEOUT_SECONDS', 1200),
        tts_model=value('LOCAL_TTS_MODEL', 'ai4bharat/indic-parler-tts'),
        tts_revision=value('LOCAL_TTS_REVISION', 'main'), tts_device=device,
        tts_python=value('LOCAL_TTS_PYTHON', str(ROOT / '.venv-tts' / 'Scripts' / 'python.exe')),
        newsdata_enabled=flag('NEWSDATA_ENABLED'), newsdata_api_key=value('NEWSDATA_API_KEY', ''),
        frontend_origins=origins, artifact_directory=directory.resolve(),
        retention_hours=positive('ARTIFACT_RETENTION_HOURS', 24), windows_us_voices=flag('WINDOWS_US_VOICES'))

settings = load_settings(os.environ)
