"""Audio worker status protocol, independent of FastAPI and news collection."""
import ctypes
from datetime import datetime,timezone
import os
from pathlib import Path
import threading
import time
from .utils import atomic_json,read_json

PUBLIC_FIELDS=('job_id','state','stage','message','completed','total','attempt','error_status','failed_story_id','persistence_warning')

def write_status(path,value):
 for attempt,delay in enumerate((.02,.05,.1,.25,0)):
  try:atomic_json(path,value);return
  except PermissionError:
   if attempt==4:raise
   time.sleep(delay)

def process_identity(pid):
 """Read process creation identity, never signal/terminate a Windows process."""
 if not isinstance(pid,int) or pid<=0:return None
 if os.name=='nt':
  kernel=ctypes.WinDLL('kernel32',use_last_error=True)
  kernel.OpenProcess.restype=ctypes.c_void_p
  kernel.OpenProcess.argtypes=[ctypes.c_ulong,ctypes.c_int,ctypes.c_ulong]
  handle=kernel.OpenProcess(0x1000,False,pid)
  if not handle:return None
  try:
   class FileTime(ctypes.Structure):_fields_=[('low',ctypes.c_uint32),('high',ctypes.c_uint32)]
   creation,exit_time,kernel_time,user_time=FileTime(),FileTime(),FileTime(),FileTime()
   kernel.GetProcessTimes.argtypes=[ctypes.c_void_p,*([ctypes.c_void_p]*4)]
   if not kernel.GetProcessTimes(handle,ctypes.byref(creation),ctypes.byref(exit_time),ctypes.byref(kernel_time),ctypes.byref(user_time)):return None
   code=ctypes.c_ulong();kernel.GetExitCodeProcess.argtypes=[ctypes.c_void_p,ctypes.c_void_p]
   if not kernel.GetExitCodeProcess(handle,ctypes.byref(code)) or code.value!=259:return None
   return str((creation.high<<32)|creation.low)
  finally:
   kernel.CloseHandle.argtypes=[ctypes.c_void_p];kernel.CloseHandle(handle)
 try:
  value=Path(f'/proc/{pid}/stat').read_text();return value[value.rfind(')')+2:].split()[19]
 except (OSError,IndexError):return None

def alive(state):
 pid=state.get('_worker_pid');identity=state.get('_process_identity')
 return bool(identity and process_identity(pid)==identity)

def public_status(state):
 result={key:state[key] for key in PUBLIC_FIELDS if key in state}
 now=time.time();started=state.get('_started_at',now);stage=state.get('_stage_started_at',started)
 end=state.get('_ended_at',now)
 result.update(elapsed_seconds=round(max(0,end-started),1),stage_elapsed_seconds=round(max(0,end-stage),1),heartbeat_at=datetime.fromtimestamp(state.get('_heartbeat',now),timezone.utc).isoformat())
 return result

class Reporter:
 def __init__(self,directory):
  self.directory=Path(directory);self.lock=threading.RLock();self.stopped=threading.Event()
  self.state=read_json(self.directory/'status.json')
  self.state.update(_worker_pid=os.getpid(),_process_identity=process_identity(os.getpid()))
  self.thread=threading.Thread(target=self.heartbeat,daemon=True,name='audio-studio-heartbeat')
 def save(self):
  self.state['_heartbeat']=time.time()
  try:
   if self.state['state'] in ('completed','failed','interrupted'):write_status(self.directory/'terminal-state.json',self.state)
   write_status(self.directory/'status.json',self.state)
  except OSError:self.state['persistence_warning']=True
 def progress(self,stage,message,completed=None,total=None):
  with self.lock:
   if self.state.get('state')!='running':return
   if time.time()-self.state['_started_at']>7200:raise TimeoutError('Audio generation deadline exceeded.')
   if stage!=self.state.get('stage'):self.state['_stage_started_at']=time.time()
   self.state.update(stage=stage,message=message)
   if completed is not None:self.state['completed']=completed
   if total is not None:self.state['total']=total
   self.save()
 def heartbeat(self):
  while not self.stopped.wait(5):
   with self.lock:self.save()
 def __enter__(self):self.save();self.thread.start();return self
 def finish(self,state,message,**changes):
  with self.lock:
   self.state.update(state=state,stage=state,message=message,_ended_at=time.time(),**changes);self.save()
 def __exit__(self,*args):self.stopped.set();self.thread.join(timeout=2)
