"""Single-capacity generation jobs with durable snapshots and truthful worker state."""
from concurrent.futures import ThreadPoolExecutor, Future
from datetime import datetime, timezone
import json
import logging
import os
from pathlib import Path
import re
import shutil
import threading
import time
import uuid

from fastapi import APIRouter, HTTPException
from backend.app.core.settings import settings
from backend.app.services.episode_service import EpisodeRequest, build_episode, capacity

router = APIRouter()
executor = ThreadPoolExecutor(max_workers=1,thread_name_prefix='episode')
lock = threading.RLock()
active = set()
snapshots = {}
timings = {}
futures = {}
INSTANCE = uuid.uuid4().hex
HEARTBEAT_SECONDS = 5
log = logging.getLogger(__name__)


def root():
    path = settings.artifact_directory/'episode-jobs'
    path.mkdir(parents=True,exist_ok=True)
    return path.resolve()


def folder(job_id):
    if not re.fullmatch(r'[0-9a-f]{32}',job_id):
        raise HTTPException(404,'Episode job not found or expired.')
    path = root()/job_id
    if not path.is_dir():
        raise HTTPException(404,'Episode job not found or expired.')
    return path


def write_json(path, value):
    """Unique atomic temporary files; Windows readers and sync tools may hold a file."""
    path = Path(path)
    temporary = path.with_name(path.name+'.'+uuid.uuid4().hex+'.tmp')
    with lock:
        try:
            with temporary.open('w',encoding='utf-8') as stream:
                json.dump(value,stream,ensure_ascii=True)
                stream.flush()
                os.fsync(stream.fileno())
            for attempt,delay in enumerate((.02,.05,.1,.25,0)):
                try:
                    temporary.replace(path)
                    return
                except PermissionError:
                    if attempt==4:
                        raise
                    time.sleep(delay)
        finally:
            try:
                temporary.unlink(missing_ok=True)
            except OSError:
                log.warning('episode_temporary_file_cleanup_failed')


def public_state(state):
    return {key:value for key,value in state.items() if not key.startswith('_')}


def publish(job_id, strict=False, **changes):
    """Memory is authoritative while this worker lives, even if disk persistence fails."""
    with lock:
        old=snapshots.get(job_id,{})
        state={**old,**changes,'job_id':job_id,'_instance':INSTANCE,'_pid':os.getpid()}
        now=time.monotonic()
        clock=timings.get(job_id)
        if clock:
            if changes.get('stage',old.get('stage'))!=old.get('stage') or changes.get('message',old.get('message'))!=old.get('message'):
                clock['stage']=now
            state.update(elapsed_seconds=round(max(0,now-clock['started']),1),
                         stage_elapsed_seconds=round(max(0,now-clock['stage']),1))
        state.update(updated_at=datetime.now(timezone.utc).isoformat(),heartbeat_at=datetime.now(timezone.utc).isoformat())
        snapshots[job_id]=state
        if state.get('state') in {'completed','failed','interrupted'}:
            try:
                write_json(root()/job_id/'terminal-state.json',state)
            except OSError as exc:
                log.warning('episode_terminal_persistence_failed type=%s',type(exc).__name__)
        try:
            write_json(root()/job_id/'status.json',state)
        except OSError as exc:
            log.warning('episode_status_persistence_failed type=%s',type(exc).__name__)
            if strict:
                raise
        return state


def cleanup():
    cutoff = time.time()-settings.retention_hours*3600
    with lock:
        for path in root().iterdir():
            if (path.is_dir() and re.fullmatch(r'[0-9a-f]{32}',path.name)
                    and path.name not in active and path.stat().st_mtime<cutoff
                    and path.resolve().parent==root() and not path.is_symlink()):
                shutil.rmtree(path)
                snapshots.pop(path.name,None)
                timings.pop(path.name,None)


def status(job_id):
    with lock:
        path=folder(job_id)
        if job_id in snapshots:
            state=dict(snapshots[job_id])
        else:
            state=None
            try:
                state=json.loads((path/'status.json').read_text(encoding='utf-8'))
            except (OSError,ValueError):
                pass
            try:
                terminal=json.loads((path/'terminal-state.json').read_text(encoding='utf-8'))
                if (isinstance(terminal,dict) and terminal.get('state') in {'completed','failed','interrupted'}
                        and (not isinstance(state,dict) or int(terminal.get('attempt',0))>=int(state.get('attempt',0)))):
                    state=terminal
            except (OSError,ValueError,TypeError):
                pass
            if not isinstance(state,dict):
                raise HTTPException(503,'Episode job status could not be read; retry shortly.')
            snapshots[job_id]=dict(state)
        # Read and liveness check share the same lock as terminal-state publication.
        # Absence from active is never proof of a server restart.
        if state.get('state')=='running' and job_id not in active:
            own=state.get('_instance')==INSTANCE
            state=publish(job_id,state='failed' if own else 'interrupted',stage='failed' if own else 'interrupted',
                error_status=503,
                message='The generation worker stopped before completion. Retry to resume saved work.' if own else
                        'This saved generation is not attached to an active worker. Retry to resume completed work.')
        clock=timings.get(job_id)
        if clock and state.get('state')=='running':
            state.update(elapsed_seconds=round(max(0,time.monotonic()-clock['started']),1),
                         stage_elapsed_seconds=round(max(0,time.monotonic()-clock['stage']),1))
        return public_state(state)


def begin(job_id,previous=None,strict=False):
    with lock:
        now=time.monotonic()
        timings[job_id]={'started':now,'stage':now}
        snapshots[job_id]={'attempt':int((previous or {}).get('attempt',0))+1,
            'started_at':datetime.now(timezone.utc).isoformat()}
        active.add(job_id)
        publish(job_id,strict=strict,state='running',stage='preparing',message='Preparing selected stories',completed=0,total=1)


def work(job_id, request):
    stopped=threading.Event()
    heartbeat=None
    def progress(stage,message,completed=0,total=1):
        publish(job_id,state='running',stage=stage,message=message,completed=completed,total=total)
    def beat():
        while not stopped.wait(HEARTBEAT_SECONDS):
            with lock:
                if snapshots.get(job_id,{}).get('state')!='running':
                    return
                publish(job_id)
    try:
        path=folder(job_id)
        progress('preparing','Preparing selected stories')
        heartbeat=threading.Thread(target=beat,name='episode-heartbeat',daemon=True)
        heartbeat.start()
        if request.mode!='conversation':
            raise HTTPException(422,'Background jobs generate AI conversation; use the existing episode endpoint for narration.')
        result=build_episode(request,path,progress)
        write_json(path/'result.json',result)
        stopped.set()
        if heartbeat:
            heartbeat.join(timeout=2)
        publish(job_id,state='completed',stage='completed',message='Complete MP3 and transcript are ready',completed=1,total=1)
    except Exception as exc:
        stopped.set()
        code=exc.status_code if isinstance(exc,HTTPException) else 503
        message=exc.detail if isinstance(exc,HTTPException) and isinstance(exc.detail,str) else 'Episode generation failed. Completed work is retained; retry this job.'
        log.warning('episode_generation_failed type=%s',type(exc).__name__)
        publish(job_id,state='failed',stage='failed',message=message,error_status=code)
    finally:
        stopped.set()
        if heartbeat:
            heartbeat.join(timeout=2)
        with lock:
            if snapshots.get(job_id,{}).get('state')=='running':
                publish(job_id,state='failed',stage='failed',error_status=503,
                    message='The generation worker stopped before completion. Saved work is retained for retry.')
            active.discard(job_id)
            timings.pop(job_id,None)
        capacity.release()


def future_done(job_id,future):
    try:
        error=future.exception()
    except Exception as exc:
        error=exc
    with lock:
        futures.pop(job_id,None)
        if error:
            log.warning('episode_worker_future_failed type=%s',type(error).__name__)
            if snapshots.get(job_id,{}).get('state')=='running':
                publish(job_id,state='failed',stage='failed',error_status=503,
                    message='Generation stopped unexpectedly. Saved work is retained for retry.')


def schedule(job_id,request):
    future=executor.submit(work,job_id,request)
    if isinstance(future,Future):
        with lock:
            futures[job_id]=future
        future.add_done_callback(lambda completed:future_done(job_id,completed))


@router.post('/api/episode/jobs',status_code=202)
def submit(request:EpisodeRequest):
    if not request.main_articles and not request.mini_articles:
        raise HTTPException(422,'Select news stories before generating an episode.')
    cleanup()
    if not capacity.acquire(blocking=False):
        raise HTTPException(429,'Another episode is being generated. Retry when it finishes.')
    job_id=uuid.uuid4().hex
    try:
        path=root()/job_id
        path.mkdir()
        write_json(path/'request.json',request.model_dump())
        begin(job_id,strict=True)
        schedule(job_id,request)
        return dict(job_id=job_id,state='running')
    except Exception as exc:
        with lock:
            active.discard(job_id)
            timings.pop(job_id,None)
            snapshots.pop(job_id,None)
        capacity.release()
        log.warning('episode_submission_failed type=%s',type(exc).__name__)
        raise HTTPException(503,'Could not persist or start the local generation job. Retry shortly.') from None


@router.get('/api/episode/jobs/{job_id}')
def get_status(job_id:str):
    cleanup()
    return status(job_id)


@router.get('/api/episode/jobs/{job_id}/result')
def result(job_id:str):
    if status(job_id)['state']!='completed':
        raise HTTPException(409,'The episode has not completed successfully.')
    try:
        with lock:
            return json.loads((folder(job_id)/'result.json').read_text(encoding='utf-8'))
    except (OSError,ValueError):
        raise HTTPException(503,'Completed episode is unavailable. Retry generation.') from None


@router.post('/api/episode/jobs/{job_id}/retry',status_code=202)
def retry(job_id:str):
    current=status(job_id)
    if current['state'] not in {'failed','interrupted'}:
        raise HTTPException(409,'Only a failed or interrupted job can be resumed.')
    try:
        with lock:
            request=EpisodeRequest.model_validate_json((folder(job_id)/'request.json').read_text(encoding='utf-8'))
    except (OSError,ValueError):
        raise HTTPException(503,'The saved request could not be read. No saved work was deleted.') from None
    if not capacity.acquire(blocking=False):
        raise HTTPException(429,'Another episode is being generated.')
    try:
        begin(job_id,current,strict=True)
        schedule(job_id,request)
        return dict(job_id=job_id,state='running')
    except Exception as exc:
        with lock:
            active.discard(job_id)
            timings.pop(job_id,None)
        publish(job_id,state='failed',stage='failed',error_status=503,
            message='Could not resume the worker. Saved work remains available; retry shortly.')
        capacity.release()
        log.warning('episode_resume_failed type=%s',type(exc).__name__)
        raise HTTPException(503,'Could not resume the local generation job. Retry shortly.') from None
