"""Stdlib HTTP adapters with hosted/free allowlists and persistent quota reservations.

Keys are accessed only when constructing an authenticated request, never logged or
stored. Use separate no-card FREE accounts; no client can infer billing status
from a Groq or Gemini key. Failed attempts conservatively consume local budgets.
"""
import email.utils
import json
import math
import os
from pathlib import Path
import re
from contextlib import contextmanager
import sqlite3
import threading
import time
import urllib.error
import urllib.parse
import urllib.request
from .config import CF_MODELS,GROQ_URL,OPENROUTER_URL,USER_AGENT,Settings

class ProviderError(RuntimeError):pass
class QuotaError(ProviderError):pass
class HttpFailure(ProviderError):
 def __init__(self,status,code='',headers=None):
  self.status=status;self.code=code;self.headers=headers or {}
  super().__init__(f'Provider HTTP {status}'+(' '+code if code else ''))

def extract_json(content):
 if isinstance(content,dict):return content
 if not isinstance(content,str):raise ProviderError('Model returned no JSON object.')
 decoder=json.JSONDecoder()
 for match in re.finditer(r'{',content):
  try:
   value,_=decoder.raw_decode(content[match.start():])
   if isinstance(value,dict):return value
  except json.JSONDecodeError:pass
 raise ProviderError('Model returned invalid JSON.')

def token_estimate(text):return max(1,math.ceil(len(text.encode('utf-8'))/3))

def retry_seconds(value,now=None):
 if value is None:return 15.0
 try:return max(0,float(value))
 except (TypeError,ValueError):
  try:return max(0,email.utils.parsedate_to_datetime(value).timestamp()-(now or time.time()))
  except (TypeError,ValueError,OverflowError):return 15.0

def reset_seconds(value):
 try:return max(0,float(value))
 except (ValueError,TypeError):
  pieces=re.findall(r'(\d+(?:\.\d+)?)(ms|s|m|h)',str(value))
  return sum(float(n)*{'ms':.001,'s':1,'m':60,'h':3600}[u] for n,u in pieces) or 60

class HttpTransport:
 def request(self,url,payload=None,headers=None,timeout=60):
  common={'User-Agent':USER_AGENT,'Accept':'application/json'}
  common.update(headers or {})
  if payload is not None:common['Content-Type']='application/json'
  request=urllib.request.Request(url,data=json.dumps(payload,ensure_ascii=False).encode('utf-8') if payload is not None else None,headers=common,method='POST' if payload is not None else 'GET')
  try:
   with urllib.request.urlopen(request,timeout=timeout) as response:
    content=response.read(2_000_001)
    if len(content)>2_000_000:raise ProviderError('Provider response exceeds safe size.')
    return json.loads(content.decode('utf-8')),dict(response.headers)
  except urllib.error.HTTPError as error:
   code=''
   try:
    body=json.loads(error.read(10000).decode('utf-8'))
    if body.get('error',{}).get('code')=='json_validate_failed':code='json_validate_failed'
   except (ValueError,TypeError,AttributeError):pass
   # Never propagate response bodies, headers, request representations or URLs.
   error.close()
   raise HttpFailure(error.code,code,dict(error.headers or {})) from None
  except (urllib.error.URLError,TimeoutError,OSError,json.JSONDecodeError,UnicodeError):
   raise ProviderError('Provider network/response failure; no response body logged.') from None

class QuotaLedger:
 def __init__(self,path,clock=time.time,sleep=time.sleep):
  self.path=Path(path);self.path.parent.mkdir(parents=True,exist_ok=True);self.clock=clock;self.sleep=sleep
  with self.connect() as db:
   db.execute('CREATE TABLE IF NOT EXISTS calls(id INTEGER PRIMARY KEY,bucket TEXT,ts REAL,tokens INTEGER,neurons REAL)')
   db.execute('CREATE INDEX IF NOT EXISTS call_window ON calls(bucket,ts)')
   db.execute('CREATE TABLE IF NOT EXISTS pacing(bucket TEXT PRIMARY KEY,last REAL,blocked REAL DEFAULT 0)')
 @contextmanager
 def connect(self):
  connection=sqlite3.connect(self.path,timeout=10)
  try:
   with connection:yield connection
  finally:connection.close()
 def reserve(self,bucket,*,gap=0,rpm=10000,rpd=10000,tpm=10**9,tpd=10**9,tokens=0,neurons=0,neuron_cap=10**9,max_wait=90):
  for _ in range(5):
   now=self.clock();day=math.floor(now/86400)*86400
   with self.connect() as db:
    db.execute('BEGIN IMMEDIATE')
    rows=db.execute('SELECT ts,tokens,neurons FROM calls WHERE bucket=? AND ts>=?',(bucket,min(day,now-60))).fetchall()
    daily=[r for r in rows if r[0]>=day]
    if len(daily)>=rpd or sum(r[1] for r in daily)+tokens>tpd or sum(r[2] for r in daily)+neurons>neuron_cap:
     raise QuotaError('Local daily safety cap reached; no automatic upgrade.')
    recent=[r for r in rows if r[0]>now-60]
    pacing=db.execute('SELECT last,blocked FROM pacing WHERE bucket=?',(bucket,)).fetchone()
    wait=max(0,(pacing[0]+gap-now) if pacing else 0,(pacing[1]-now) if pacing else 0)
    if len(recent)>=rpm or sum(r[1] for r in recent)+tokens>tpm:
     if not recent:raise QuotaError('Single request exceeds token safety cap; shorten source context.')
     wait=max(wait,min(r[0] for r in recent)+60.05-now)
    if wait<=0:
     cursor=db.execute('INSERT INTO calls(bucket,ts,tokens,neurons) VALUES(?,?,?,?)',(bucket,now,tokens,neurons))
     db.execute('INSERT INTO pacing VALUES(?,?,0) ON CONFLICT(bucket) DO UPDATE SET last=excluded.last',(bucket,now))
     return cursor.lastrowid
   if wait>max_wait:raise QuotaError('Rate-limit reset exceeds bounded wait; trying next provider.')
   self.sleep(wait)
  raise QuotaError('Provider still rate limited after bounded waits.')
 def actual_tokens(self,identifier,tokens):
  if isinstance(tokens,int) and tokens>0:
   with self.connect() as db:db.execute('UPDATE calls SET tokens=? WHERE id=?',(tokens,identifier))
 def block(self,bucket,seconds):
  with self.connect() as db:
   db.execute('INSERT INTO pacing VALUES(?,0,?) ON CONFLICT(bucket) DO UPDATE SET blocked=max(blocked,excluded.blocked)',(bucket,self.clock()+seconds))
 def observe(self,bucket,headers):
  headers={k.lower():v for k,v in headers.items()}
  for kind in ['requests','tokens']:
   value=headers.get('x-ratelimit-remaining-'+kind)
   try:empty=value is not None and float(value)<=0
   except ValueError:empty=False
   if empty:self.block(bucket,reset_seconds(headers.get('x-ratelimit-reset-'+kind)))

class LLMProviders:
 def __init__(self,settings=None,transport=None,ledger=None,logger=None):
  self.settings=(settings or Settings.from_env()).validate();self.transport=transport or HttpTransport()
  self.ledger=ledger or QuotaLedger(self.settings.cache_dir/'quota.sqlite')
  self.log=logger or (lambda message:None);self.last_provenance={};self.openrouter_checked=False;self.openrouter_denied=False
  self.lock=threading.Lock();self.attempts=[]
 @property
 def model(self):return self.settings.groq_model
 def cache_identity(self):
  return {'order':self.settings.provider_order,'groq':[self.settings.groq_model,*self.settings.groq_fallback_models],'cloudflare':self.settings.cf_model,'openrouter':self.settings.openrouter_models}
 def _configured(self,provider):
  names={'groq':('GROQ_API_KEY',),'cloudflare':('CF_ACCOUNT_ID','CF_API_TOKEN'),'openrouter':('OPENROUTER_API_KEY',)}[provider]
  return all(bool(os.environ.get(name)) for name in names)
 def chat_json(self,system_prompt,user_prompt,temperature=.35):
  failures=[];safe_failures=[]
  with self.lock:
   for provider in self.settings.provider_order:
    if not self._configured(provider):
     failures.append(provider+': not configured');safe_failures.append({'provider':provider,'reason_code':'not_configured'});continue
    models=[self.settings.groq_model,*self.settings.groq_fallback_models] if provider=='groq' else [self.settings.cf_model] if provider=='cloudflare' else [self.settings.openrouter_models[0]]
    for model in dict.fromkeys(models):
     try:return self._chat(provider,model,system_prompt,user_prompt,temperature)
     except ProviderError as error:
      reason=f'{provider}: {type(error).__name__}'
      if isinstance(error,HttpFailure):reason+=f' HTTP {error.status}'
      code='quota_limit' if isinstance(error,QuotaError) else 'provider_error'
      if isinstance(error,QuotaError) and str(error).startswith('Single request'):code='request_too_large'
      safe_failures.append({'provider':provider,'reason_code':code,'error_type':type(error).__name__,**({'http_status':error.status} if isinstance(error,HttpFailure) else {})})
      failures.append(reason);self.log(reason)
      if isinstance(error,HttpFailure) and error.status==401:break
   error=ProviderError('No provider completed the story. '+'; '.join(failures));error.failures=safe_failures;raise error
 def _chat(self,provider,model,system,user,temperature):
  settings=self.settings;input_tokens=token_estimate(system+user)+80
  bucket=provider+(':'+model if provider=='groq' else '')
  if provider=='cloudflare':
   entry=CF_MODELS.get(model,{})
   if entry.get('source')!='hosted' or entry.get('free_tier') is not True:
    raise ProviderError('Cloudflare model denied: not a reviewed hosted/free-tier model.')
   neurons=math.ceil((input_tokens*entry['input_neurons_per_million']+settings.max_completion_tokens*entry['output_neurons_per_million'])/1_000_000*1.15)
   self.log(f'cloudflare reserved conservative neuron estimate: {neurons}')
   account=os.environ['CF_ACCOUNT_ID']
   if not re.fullmatch(r'[A-Za-z0-9_-]+',account):raise ProviderError('Invalid Cloudflare account identifier.')
   url=f'https://api.cloudflare.com/client/v4/accounts/{account}/ai/run/{model}'
   auth={'Authorization':'Bearer '+os.environ['CF_API_TOKEN'].strip()}
  elif provider=='openrouter':
   self._precheck_openrouter()
   neurons=0;url=OPENROUTER_URL;auth={'Authorization':'Bearer '+os.environ['OPENROUTER_API_KEY'].strip()}
  else:neurons=0;url=GROQ_URL;auth={'Authorization':'Bearer '+os.environ['GROQ_API_KEY'].strip()}
  payload={'messages':[{'role':'system','content':system},{'role':'user','content':user}], 'temperature':temperature,'response_format':{'type':'json_object'}}
  if provider=='groq':
   payload.update(model=model,max_completion_tokens=settings.max_completion_tokens)
   if 'gpt-oss' in model:payload['reasoning_effort']='low'
  else:payload['max_tokens']=settings.max_completion_tokens
  if provider=='openrouter':payload.update(models=list(settings.openrouter_models),provider={'allow_fallbacks':True,'max_price':{'prompt':0,'completion':0}})
  for attempt in range(3):
   identifier=self.ledger.reserve(bucket,gap={'groq':settings.groq_gap,'cloudflare':settings.cf_gap,'openrouter':settings.openrouter_gap}[provider],
    rpm=settings.groq_rpm if provider=='groq' else 20 if provider=='openrouter' else 10000,
    rpd=settings.groq_rpd if provider=='groq' else settings.openrouter_rpd if provider=='openrouter' else 10000,
    tpm=settings.groq_tpm if provider=='groq' else 10**9,tpd=settings.groq_tpd if provider=='groq' else 10**9,
    tokens=input_tokens+settings.max_completion_tokens,neurons=neurons,neuron_cap=settings.cf_neurons if provider=='cloudflare' else 10**9,max_wait=settings.max_backoff)
   self.attempts.append({'provider':provider,'model':model,'attempt':attempt+1})
   try:
    data,headers=self.transport.request(url,payload,auth,settings.timeout)
    self.ledger.observe(bucket,headers)
    if provider=='cloudflare':
     if data.get('success') is False:raise ProviderError('Cloudflare reported an unsuccessful response.')
     result=data.get('result') or {};content=result.get('response');usage=result.get('usage',{})
    else:
     choices=data.get('choices') or []
     if not choices:raise ProviderError('Provider returned no completed choices.')
     if choices[0].get('finish_reason') in ('length','content_filter'):raise ProviderError('Model generation incomplete or filtered.')
     content=choices[0].get('message',{}).get('content');usage=data.get('usage',{})
    actual=usage.get('total_tokens') or (usage.get('prompt_tokens',0)+usage.get('completion_tokens',0))
    self.ledger.actual_tokens(identifier,actual)
    value=extract_json(content)
    self.last_provenance={'provider':provider,'model':data.get('model',model),'usage':{k:usage[k] for k in ('prompt_tokens','completion_tokens','total_tokens') if isinstance(usage.get(k),int)}}
    return value
   except HttpFailure as error:
    if error.status==400 and error.code=='json_validate_failed' and 'response_format' in payload and attempt<2:
     payload.pop('response_format');continue
    if (error.status==429 or error.status in (500,502,503,504)) and attempt<2:
     self.ledger.observe(bucket,error.headers)
     self.ledger.block(bucket,retry_seconds(error.headers.get('Retry-After') or error.headers.get('retry-after'),self.ledger.clock()))
     continue
    raise
   except ProviderError:
    if attempt>=2:raise
  raise ProviderError('Provider retries exhausted.')
 def _precheck_openrouter(self):
  if self.openrouter_denied:raise QuotaError('OpenRouter key/free quota check previously denied this batch.')
  if self.openrouter_checked:return
  self.openrouter_checked=True
  try:
   value,_=self.transport.request('https://openrouter.ai/api/v1/key',headers={'Authorization':'Bearer '+os.environ['OPENROUTER_API_KEY'].strip()},timeout=self.settings.timeout)
  except HttpFailure as error:
   if error.status in (401,403):
    self.openrouter_denied=True;raise ProviderError('OpenRouter key check failed.') from None
   return
  except ProviderError:return
  data=value.get('data',{});counter=data.get('free_model_daily_requests')
  if isinstance(counter,dict):
   remaining=counter.get('remaining')
   if remaining is not None and remaining<=0:
    self.openrouter_denied=True;raise QuotaError('OpenRouter free daily requests exhausted.')
  if data.get('is_free_tier') is False:self.log('OpenRouter key is not free-tier; routing remains restricted to zero-price models.')

class GeminiGrounder:
 def __init__(self,settings,transport,ledger):self.settings=settings;self.transport=transport;self.ledger=ledger
 def lookup(self,story,brief):
  s=self.settings
  if not(s.gemini_model and s.gemini_daily_cap>0 and s.gemini_free_grounding_confirmed and os.environ.get('GEMINI_API_KEY')):
   return {'status':'skipped','reason':'Free grounding model/account not verified/configured; source-only dialogue retained.','facts':[],'sources':[]}
  if not re.fullmatch(r'[A-Za-z0-9_.-]+',s.gemini_model):raise ProviderError('Invalid Gemini model identifier.')
  self.ledger.reserve('gemini-grounding',gap=4,rpd=s.gemini_daily_cap)
  text=json.dumps({'headline':story['headline'],'queries':brief.get('followup_queries',[])[:2]})
  payload={'contents':[{'parts':[{'text':'Find only missing background for this news story. Return factual background with citations. Do not infer local crowds, reactions or sales. '+text}]}], 'tools':[{'google_search':{}}], 'generationConfig':{'maxOutputTokens':700}}
  try:
   data,_=self.transport.request('https://generativelanguage.googleapis.com/v1beta/models/'+s.gemini_model+':generateContent',payload,{'x-goog-api-key':os.environ['GEMINI_API_KEY'].strip()},s.timeout)
   candidates=data.get('candidates') or [];candidate=candidates[0] if candidates else {}
   chunks=candidate.get('groundingMetadata',{}).get('groundingChunks',[])
   sources=[{'title':chunk['web'].get('title',''),'url':chunk['web'].get('uri','')} for chunk in chunks if chunk.get('web',{}).get('uri','').startswith('https://')]
   if not sources:return {'status':'failed','reason':'Grounding returned no cited sources.','facts':[],'sources':[]}
   # Research is retained for human review; unverified search prose is not promoted
   # into the source-only fact brief or spoken dialogue automatically.
   return {'status':'review_required','facts':[],'sources':sources,'research_text':' '.join(part.get('text','') for part in candidate.get('content',{}).get('parts',[])),'reason':'Cited background saved separately; human verification required before speaking it.'}
  except ProviderError:return {'status':'failed','reason':'Grounding provider unavailable; source-only dialogue retained.','facts':[],'sources':[]}

def estimate_quota(stories,settings):
 n=len(stories);base_calls=2*n;repair_calls=n
 input_tokens=sum(token_estimate(s['body_text']+s['headline'])+1200 for s in stories)
 output_tokens=n*1900
 return {'stories':n,'automatic_target_minutes':round(.75+1.5*n,2),'base_llm_calls':base_calls,'one_repair_each_max_calls':base_calls+repair_calls,
  'estimated_tokens':input_tokens+output_tokens,'reserved_max_completion_tokens_per_call':settings.max_completion_tokens,
  'groq_request_percent_base':round(base_calls/settings.groq_rpd*100,1),'groq_token_percent_estimate':round((input_tokens+output_tokens)/settings.groq_tpd*100,1),
  'groq_pacing_floor_seconds':round(max(0,base_calls-1)*settings.groq_gap,1),
  'healthy_service_wall_clock_estimate_seconds':[max(60,45*n+15),max(240,110*n+50)],
  'resource_estimates_not_measured':{'python_ram_mib':[40,120],'ffmpeg_ram_mib':[50,250],'ffmpeg_threads':settings.ffmpeg_threads,'gpu_required':False},
  'groq_episodes_per_day_request_bound':settings.groq_rpd//max(1,base_calls),
  'openrouter_episodes_per_day_request_bound':settings.openrouter_rpd//max(1,base_calls),
  'notes':['No API called. Two calls per story; Python framing uses zero LLM calls. Repairs, retries, grounding and model failures consume additional quota.',
   '11.5 seconds alone does not guarantee 8K TPM; the rolling token ledger may add waits.',
   'Account usage by other apps is not visible in the local ledger. Use a no-card free account and respect provider headers.']}
