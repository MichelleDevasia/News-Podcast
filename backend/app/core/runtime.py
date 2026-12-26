import logging
import threading
from collections import Counter
from contextlib import asynccontextmanager
from time import monotonic

from starlette.responses import JSONResponse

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
    yield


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
