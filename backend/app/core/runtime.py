import logging
import threading
import re
from collections import Counter
from contextlib import asynccontextmanager
from time import monotonic

from starlette.responses import JSONResponse

class EpisodeAccessRedaction(logging.Filter):
    def filter(self,record):
        def safe(value):
            if isinstance(value,str) or type(value).__name__=='URL':
                return re.sub(r'(/api/episode/jobs/)[0-9a-f]{32}',r'\1[redacted]',str(value))
            return value
        if isinstance(record.args,tuple):
            record.args=tuple(safe(value) for value in record.args)
        record.msg=safe(record.msg)
        return True


for _name in ('uvicorn.access','httpx'):
    logging.getLogger(_name).addFilter(EpisodeAccessRedaction())

log = logging.getLogger("news.runtime")
counts = Counter()
lock = threading.Lock()
started = monotonic()


def record(event, amount=1):
    with lock:
        counts[event] += amount


def metrics():
    with lock:
        return {"since_process_start_seconds": int(monotonic()-started), "counters":dict(counts)}


@asynccontextmanager
async def lifespan(app):
    from backend.app.services.episode_jobs import cleanup
    stopped=threading.Event()
    def housekeeping():
        while not stopped.wait(900):
            try:
                cleanup()
            except OSError:
                log.warning('episode_cleanup_failed')
    try:
        cleanup()
    except OSError:
        log.warning('episode_cleanup_failed')
    worker=threading.Thread(target=housekeeping,daemon=True,name='episode-retention')
    worker.start()
    try:
        yield
    finally:
        stopped.set()
        worker.join(timeout=2)


async def observe(request, call_next):
    try:
        response=await call_next(request)
    except Exception:
        log.exception("unhandled_request_error")
        response=JSONResponse({"detail":"Unexpected service error. Retry later."},status_code=500)
    route=request.scope.get("route")
    path=getattr(route,"path","unmatched")
    record("requests")
    if response.status_code>=400:
        record("api_errors")
        record(path+"_errors")
    elif path in ("/api/episode","/api/podcast"):
        record("generated")
    return response
