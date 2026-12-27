"""Start the web backend with an optional local, ignored audio-only credential file.

No dependency on dotenv, no interpolation/evaluation, and no credential logging.
Existing process environment takes precedence. This does not load news settings.
"""
import getpass
import os
from pathlib import Path
import subprocess
import sys

LOCAL_ENV = Path(__file__).resolve().parent / '.env'

def load_local_key(path=LOCAL_ENV, environ=None):
    environ = os.environ if environ is None else environ
    if environ.get('GROQ_API_KEY', '').strip():
        return True
    try:
        lines = Path(path).read_text(encoding='utf-8-sig').splitlines()
    except FileNotFoundError:
        return False
    except (OSError, UnicodeError):
        raise RuntimeError('Cannot read the local Audio Studio credential file.') from None
    for line in lines:
        line = line.strip()
        if not line or line.startswith('#'):
            continue
        name, separator, value = line.partition('=')
        if separator and name.strip() == 'GROQ_API_KEY':
            value = value.strip()
            if len(value) >= 2 and value[0] == value[-1] and value[0] in ('"', "'"):
                value = value[1:-1].strip()
            if value:
                environ['GROQ_API_KEY'] = value
                return True
    return False

def main():
    try:
        configured = load_local_key()
    except RuntimeError as error:
        print(str(error), file=sys.stderr)
        return 1
    if not configured:
        key = getpass.getpass('Groq API key (hidden; or save it in audio_studio/.env): ').strip()
        if not key:
            print('No Groq credential configured. Backend was not started.', file=sys.stderr)
            return 1
        os.environ['GROQ_API_KEY'] = key
    print('Starting Dispatch backend at http://127.0.0.1:8001. Keep this terminal open.')
    return subprocess.run([sys.executable, '-m', 'uvicorn', 'backend.app.main:app',
                           '--host', '127.0.0.1', '--port', '8001'],
                          cwd=str(Path(__file__).resolve().parents[1])).returncode

if __name__ == '__main__':
    raise SystemExit(main())
