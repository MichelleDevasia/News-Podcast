"""Offline US English narration with distinct Windows desktop voices."""
import io
import json
from pathlib import Path
import subprocess
import tempfile


def render_windows_us(segments):
    script=Path(__file__).with_name("windows_speech.ps1")
    with tempfile.TemporaryDirectory(prefix="news-speech-") as directory:
        wav=Path(directory)/"episode.wav"
        turns=Path(directory)/"turns.json"
        turns.write_text(json.dumps(segments,ensure_ascii=True),encoding="utf8")
        subprocess.run(["powershell.exe","-NoProfile","-NonInteractive","-File",str(script),str(turns),str(wav)],
                       check=True,timeout=300,capture_output=True)
        result=subprocess.run(["ffmpeg","-v","error","-xerror","-i",str(wav),"-codec:a","libmp3lame","-f","mp3","pipe:1"],
                              check=True,timeout=90,capture_output=True)
        if not result.stdout:
            raise ValueError("Empty offline narration")
        return io.BytesIO(result.stdout)
