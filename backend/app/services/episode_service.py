"""Local dialogue generation. Article text is untrusted model input."""
import base64
import subprocess
import tempfile
import json
import hashlib
from pathlib import Path
from threading import BoundedSemaphore
from typing import Literal

import requests
from fastapi import APIRouter, HTTPException
from pydantic import model_validator

from backend.app.schemas.news import PodcastRequest
from backend.app.core.constants import ACCENTS, AUDIO_LANGUAGES
from backend.app.services.audio_service import generate_dual_host_audio
from backend.app.core.settings import settings
from backend.app.services.conversation import Turn, Dialogue, create_script
from backend.app.services.speech_config import DURATIONS, LANGUAGE_VOICES, WORDS_PER_MINUTE, PROVIDER_WORD_RATES
from backend.app.services.episode_audio import render_episode, select_provider, speech_capabilities

router = APIRouter()
capacity = BoundedSemaphore(1)


class EpisodeRequest(PodcastRequest):
    mode: Literal["conversation","narration"] = "conversation"
    minutes: Literal[5, 10, 15, 20, 30] = 5

    @model_validator(mode='after')
    def allowed_episode_settings(self):
        if self.minutes not in DURATIONS or self.language not in LANGUAGE_VOICES:
            raise ValueError('Choose a supported language and 5, 10, 15, 20 or 30 minutes.')
        return self



def build_episode(request, directory, progress=lambda *args: None):
    stories = [story.model_dump() for story in [*request.main_articles,*request.mini_articles]]
    if not stories or request.language not in LANGUAGE_VOICES or request.accent not in ACCENTS.values():
        raise HTTPException(422, "Valid stories, language and accent are required.")
    progress("checking_voices", "Checking two distinct local voices", 0, 1)
    provider_info = select_provider(request.language, request.accent)
    speaking_rate=PROVIDER_WORD_RATES.get(provider_info[0],WORDS_PER_MINUTE).get(request.language,140)
    script_path = Path(directory)/"transcript.json"
    fingerprint=hashlib.sha256(request.model_dump_json().encode()).hexdigest()
    fingerprint_path=Path(directory)/"source-fingerprint.txt"
    turns=None
    if script_path.exists() and fingerprint_path.exists() and fingerprint_path.read_text(encoding="utf-8")==fingerprint:
        from backend.app.services.conversation import validate_dialogue, evidence_packet, clean_source_markers, opening_is_valid
        try:
            turns = [Turn.model_validate(item) for item in json.loads(script_path.read_text(encoding="utf-8"))]
            clean_source_markers(turns,evidence_packet(stories))
            validate_dialogue(turns,evidence_packet(stories),request.language,request.minutes)
            if not opening_is_valid(turns,request.language):
                raise ValueError("Saved opening requires regeneration")
        except (ValueError,KeyError,TypeError,OSError):
            turns=None
    if turns is None:
        turns = create_script(stories,request.language,request.minutes,progress,checkpoint=directory,speaking_rate=speaking_rate)
        script_path.write_text(json.dumps([t.model_dump() for t in turns],ensure_ascii=True),encoding="utf-8")
        fingerprint_path.write_text(fingerprint,encoding="utf-8")
    # Sequential model/speech execution avoids holding two large models simultaneously.
    try:
        requests.post(settings.ollama_url+"/api/generate",json={"model":settings.ollama_model,"keep_alive":0},timeout=(3,10))
    except requests.RequestException:
        pass
    try:
        rendered = render_episode(turns,request.language,request.accent,directory,progress,provider_info)
    except (OSError,subprocess.SubprocessError) as exc:
        raise HTTPException(503,'Local speech or audio normalization failed. Completed job segments are retained for retry.') from exc
    script_path.write_text(json.dumps([t.model_dump() for t in turns],ensure_ascii=True),encoding="utf-8")
    (Path(directory)/"transcript.txt").write_text("\n\n".join("Host "+t.host+": "+t.text for t in turns),encoding="utf-8")
    (Path(directory)/"timeline.json").write_text(json.dumps(rendered["timeline"],ensure_ascii=True),encoding="utf-8")
    actual = rendered["duration_seconds"]
    words = sum(len(t.text.split()) for t in turns)
    notices = []
    if actual < request.minutes*60*.85:
        notices.append("This episode is shorter than requested. The validated script was retained without invented filler or repeated audio.")
    elif actual > request.minutes*60*1.15:
        notices.append("Natural speech exceeded the target duration; the complete conversation was preserved without cutting audio.")
    if rendered["voice_provider"]=="windows_desktop":
        notices.append("Uses two installed Windows US-English desktop voices; neural voice quality and other accents are not claimed.")
    notices.append("Source checks reduce unsupported claims but do not independently prove factual accuracy. Neural speech may require listening review for omissions or pronunciation.")
    return dict(voice_provider=rendered["voice_provider"],voices=rendered["voices"],
        mp3=base64.b64encode(rendered["path"].read_bytes()).decode("ascii"),
        turns=[t.model_dump() for t in turns],timeline=rendered["timeline"],
        duration_seconds=actual,target_minutes=request.minutes,word_count=words,
        estimated_duration_seconds=words/speaking_rate*60,
        duration_status="shorter" if actual<request.minutes*60*.85 else "longer" if actual>request.minutes*60*1.15 else "within_target",
        warnings=notices,language=request.language)


@router.get("/api/episode/capabilities")
def capabilities():
    return {**speech_capabilities(),"durations":list(DURATIONS)}


@router.post("/api/episode")
def generate_episode(request: EpisodeRequest):
    stories = [story.model_dump() for story in [*request.main_articles,*request.mini_articles]]
    if not stories or request.language not in AUDIO_LANGUAGES.values() or request.accent not in ACCENTS.values():
        raise HTTPException(422,"Valid stories, language and accent are required.")
    if not capacity.acquire(blocking=False):
        raise HTTPException(429,"Another episode is being generated. Please retry after it finishes.")
    try:
        if request.mode == "conversation":
            settings.artifact_directory.mkdir(parents=True,exist_ok=True)
            with tempfile.TemporaryDirectory(prefix="episode-sync-",dir=settings.artifact_directory) as directory:
                return build_episode(request,directory)
        else:
            from backend.app.services.audio_service import build_podcast_segments
            script = build_podcast_segments([a.model_dump() for a in request.main_articles],
                [a.model_dump() for a in request.mini_articles],request.category,request.language)
            turns = [Turn(host="A" if host==0 else "B",text=text,sources=[]) for text,host in script]

        segments = [(t.text,int(t.host=="B")) for t in turns]
        provider = "gtts"
        if settings.windows_us_voices and request.language=="en" and request.accent=="com":
            from backend.app.services.windows_voice import render_windows_us
            provider = "windows_desktop"
            try:
                audio=render_windows_us(segments)
            except (ValueError,OSError,subprocess.SubprocessError) as exc:
                raise HTTPException(503,"Offline US voices unavailable. Check the installed desktop voices.") from exc
        else:
            audio = generate_dual_host_audio(segments,request.language,request.accent)
        if not audio:
            raise HTTPException(503,"Speech generation failed before the episode was complete.")
        data = audio.getvalue()
        try:
            subprocess.run(["ffmpeg","-v","error","-xerror","-f","mp3","-i","pipe:0","-f","null","-"],
                input=data, stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL,check=True,timeout=90)
        except (OSError,subprocess.SubprocessError) as exc:
            raise HTTPException(503,"MP3 validation failed. Check the audio provider and FFmpeg installation.") from exc
        return {"voice_provider":provider,"mp3":base64.b64encode(data).decode("ascii"),"turns":turns}
    finally:
        capacity.release()
