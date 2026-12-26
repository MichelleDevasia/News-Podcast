"""Explicit local speech feasibility check. No hosted inference or paid fallback.

Run --check first; --run downloads the approved model and produces ten samples.
The optional sustained run requires human approval recorded in the smoke report.
"""
import argparse
from datetime import datetime, timezone
from importlib import metadata
import json
import os
from pathlib import Path
import platform
import shutil
import sys
import threading
from time import perf_counter
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen

ROOT = Path(__file__).resolve().parents[1]
MODEL = 'ai4bharat/indic-parler-tts'
SAMPLES = {
    'en': [('Thoma', 'Welcome to our audio test. How will we check the voices?'),
           ('Mary', 'We will listen for clear words and a natural conversation between two different speakers.')],
    'hi': [('Rohit', 'हमारे ऑडियो परीक्षण में आपका स्वागत है। हम आवाज़ों की जाँच कैसे करेंगे?'),
           ('Divya', 'हम स्पष्ट शब्दों और दो अलग वक्ताओं के बीच स्वाभाविक बातचीत को ध्यान से सुनेंगे।')],
    'kn': [('Suresh', 'ನಮ್ಮ ಧ್ವನಿ ಪರೀಕ್ಷೆಗೆ ಸ್ವಾಗತ. ನಾವು ಧ್ವನಿಗಳನ್ನು ಹೇಗೆ ಪರಿಶೀಲಿಸುತ್ತೇವೆ?'),
           ('Anu', 'ನಾವು ಸ್ಪಷ್ಟವಾದ ಪದಗಳನ್ನು ಮತ್ತು ಇಬ್ಬರು ವಿಭಿನ್ನ ವ್ಯಕ್ತಿಗಳ ಸಹಜ ಸಂಭಾಷಣೆಯನ್ನು ಗಮನಿಸಿ ಕೇಳುತ್ತೇವೆ.')],
    'ta': [('Kavitha', 'எங்கள் ஒலிச் சோதனைக்கு வரவேற்கிறோம். குரல்களை எப்படிச் சரிபார்ப்போம்?'),
           ('Jaya', 'தெளிவான சொற்களையும் இரண்டு வெவ்வேறு பேச்சாளர்களின் இயல்பான உரையாடலையும் கவனித்துக் கேட்போம்.')],
    'ml': [('Anjali', 'ഞങ്ങളുടെ ശബ്ദ പരിശോധനയിലേക്ക് സ്വാഗതം. ശബ്ദങ്ങൾ എങ്ങനെ പരിശോധിക്കും?'),
           ('Harish', 'വ്യക്തമായ വാക്കുകളും രണ്ടു വ്യത്യസ്ത അവതാരകരുടെ സ്വാഭാവിക സംഭാഷണവും ശ്രദ്ധിച്ചു കേൾക്കും.')],
}


def write_report(path, report):
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_suffix('.tmp')
    temporary.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding='utf-8')
    temporary.replace(path)


def preflight(model, revision):
    packages = {}
    for name in ['torch', 'torchaudio', 'transformers', 'parler-tts', 'soundfile', 'psutil']:
        try:
            packages[name] = metadata.version(name)
        except metadata.PackageNotFoundError:
            packages[name] = None
    checks = {'packages': packages, 'ffmpeg': bool(shutil.which('ffmpeg')),
              'ffprobe': bool(shutil.which('ffprobe')), 'access': 'unknown'}
    token = os.getenv('HF_TOKEN')
    headers = {'Authorization': 'Bearer ' + token} if token else {}
    url = f'https://huggingface.co/{model}/resolve/{revision}/config.json'
    try:
        with urlopen(Request(url, headers=headers), timeout=20) as response:
            checks['access'] = 'available' if response.status == 200 else 'unavailable'
    except HTTPError as exc:
        checks['access'] = 'gated' if exc.code in (401, 403) else 'unavailable'
        checks['http_status'] = exc.code
    except (URLError, TimeoutError, OSError):
        checks['access'] = 'network_unavailable'
    return checks


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    action = parser.add_mutually_exclusive_group(required=True)
    action.add_argument('--check', action='store_true')
    action.add_argument('--run', action='store_true')
    parser.add_argument('--revision', default='main')
    parser.add_argument('--device', choices=['cpu', 'cuda'], default='cpu')
    parser.add_argument('--language', choices=['all', *SAMPLES], default='all')
    parser.add_argument('--sustained', action='store_true')
    parser.add_argument('--output', type=Path, default=ROOT / 'data' / 'tts-benchmark')
    args = parser.parse_args()
    report_path = args.output / ('preflight.json' if args.check else 'sustained.json' if args.sustained else 'report.json')
    report = {'timestamp': datetime.now(timezone.utc).isoformat(), 'model': MODEL,
              'requested_revision': args.revision, 'python': sys.version,
              'platform': platform.platform(), 'device': args.device,
              'status': 'checking', 'human_review': 'pending', 'samples': []}
    report['checks'] = preflight(MODEL, args.revision)
    checks = report['checks']
    if checks['access'] != 'available':
        report['status'] = 'blocked_model_access'
        report['action'] = ('Accept access conditions at https://huggingface.co/' + MODEL +
                            ' and set HF_TOKEN locally. Never paste the token into chat.')
    elif not all(checks['packages'].values()) or not checks['ffmpeg'] or not checks['ffprobe']:
        report['status'] = 'blocked_dependencies'
    else:
        report['status'] = 'preflight_passed'
    write_report(report_path, report)
    print(json.dumps({'status': report['status'], 'report': str(report_path)}, ensure_ascii=False), flush=True)
    if args.check or report['status'] != 'preflight_passed':
        return 0 if report['status'] == 'preflight_passed' else 2
    if args.sustained:
        smoke = json.loads((args.output / 'report.json').read_text(encoding='utf-8'))
        if smoke.get('human_review') != 'passed' or smoke.get('status') != 'samples_generated':
            parser.error('Review every smoke sample and mark human_review passed before a sustained run.')

    stop = threading.Event()
    try:
        import psutil
        import numpy as np
        import soundfile as sf
        import torch
        from huggingface_hub import model_info, snapshot_download
        from parler_tts import ParlerTTSForConditionalGeneration
        from transformers import AutoTokenizer
        import subprocess

        if args.device == 'cuda' and not torch.cuda.is_available():
            raise RuntimeError('CUDA is unavailable; use --device cpu.')
        process = psutil.Process()
        report['ram_bytes'] = psutil.virtual_memory().total
        report['peak_rss_bytes'] = process.memory_info().rss
        def sample_memory():
            while not stop.wait(0.2):
                report['peak_rss_bytes'] = max(report['peak_rss_bytes'], process.memory_info().rss)
        monitor = threading.Thread(target=sample_memory, daemon=True)
        monitor.start()
        revision = model_info(MODEL, revision=args.revision).sha
        report['resolved_revision'] = revision
        cache = args.output / 'model-cache'
        model_path = snapshot_download(MODEL, revision=revision, cache_dir=cache,
            allow_patterns=['*.json', '*.safetensors', '*.model', '*.txt'])
        report['model_path'] = model_path
        start = perf_counter()
        model = ParlerTTSForConditionalGeneration.from_pretrained(model_path).to(args.device)
        tokenizer = AutoTokenizer.from_pretrained(model_path)
        description_id = model.config.text_encoder._name_or_path
        description_revision = model_info(description_id).sha
        report['description_tokenizer'] = {'model': description_id, 'revision': description_revision}
        description_tokenizer = AutoTokenizer.from_pretrained(description_id, revision=description_revision, cache_dir=cache)
        model.eval()
        report['load_seconds'] = perf_counter() - start
        torch.manual_seed(42)
        for language in SAMPLES if args.language == 'all' else [args.language]:
            generated_seconds = 0
            index = 0
            while index < 2 or (args.sustained and generated_seconds < 300):
                speaker, text = SAMPLES[language][index % 2]
                caption = (f"{speaker}'s voice is clear and conversational, with a moderate speaking rate. "
                           'The recording has very clear audio with no background noise.')
                description = description_tokenizer(caption, return_tensors='pt').to(args.device)
                prompt = tokenizer(text, return_tensors='pt').to(args.device)
                start = perf_counter()
                with torch.inference_mode():
                    generated = model.generate(input_ids=description.input_ids,
                        attention_mask=description.attention_mask, prompt_input_ids=prompt.input_ids,
                        prompt_attention_mask=prompt.attention_mask, max_new_tokens=1536)
                elapsed = perf_counter() - start
                audio = generated.cpu().numpy().squeeze()
                if audio.ndim != 1 or not audio.size or not np.isfinite(audio).all() or np.max(np.abs(audio)) == 0:
                    raise RuntimeError('Synthesis produced empty or invalid audio.')
                wav = args.output / f'{language}-{index:03d}-{speaker}.wav'
                sf.write(wav, audio, model.config.sampling_rate)
                subprocess.run(['ffmpeg', '-v', 'error', '-xerror', '-i', str(wav), '-f', 'null', '-'],
                    check=True, capture_output=True, timeout=30)
                duration = len(audio) / model.config.sampling_rate
                report['samples'].append({'language': language, 'speaker': speaker, 'text': text,
                    'audio': str(wav), 'duration_seconds': duration, 'synthesis_seconds': elapsed,
                    'real_time_factor': elapsed / duration,
                    'clipped_fraction': float(np.mean(np.abs(audio) >= 1))})
                generated_seconds += duration
                index += 1
                write_report(report_path, report)
                print(f'{language} {speaker}: {duration:.1f}s audio in {elapsed:.1f}s', flush=True)
        report['status'] = 'samples_generated'
    except KeyboardInterrupt:
        report['status'] = 'interrupted'
    except Exception as exc:
        # Do not persist exception text, URLs or authentication headers.
        report['status'] = 'failed'
        report['error_type'] = type(exc).__name__
        print(f'Benchmark failed: {type(exc).__name__}', file=sys.stderr)
    finally:
        stop.set()
        write_report(report_path, report)
    return 0 if report['status'] == 'samples_generated' else 2


if __name__ == '__main__':
    raise SystemExit(main())
