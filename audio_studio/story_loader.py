"""Black-box JSON input. Never imports, calls or mutates the news collector."""
from pathlib import Path
import re
import copy
import warnings
from urllib.parse import urlsplit,urlunsplit,parse_qsl,urlencode
from .config import PROMPT_VERSION
from .utils import clean_text,digest,read_json

class DuplicateCoverageWarning(UserWarning):pass

def canonical_url(url):
 try:
  parts=urlsplit(url)
  if parts.scheme not in ('http','https') or not parts.netloc:return ''
  query=[(k,v) for k,v in parse_qsl(parts.query) if not k.lower().startswith(('utm_','fbclid','gclid'))]
  return urlunsplit((parts.scheme.lower(),parts.netloc.lower(),parts.path.rstrip('/'),urlencode(query),''))
 except ValueError:return ''

def normalize_story(raw,index=1):
 if not isinstance(raw,dict):raise ValueError(f'Story #{index} must be an object.')
 headline=clean_text(raw.get('headline') or raw.get('title') or raw.get('representative_title'))
 body=next((clean_text(raw[k]) for k in ['body_text','enriched_context','full_text','context','content','summary','snippet'] if clean_text(raw.get(k))), '')
 if not headline or not body:raise ValueError(f'Story #{index} needs a headline/title and nonempty source body/context.')
 original_body_characters=len(body)
 context_origin=next((key for key in ['body_text','enriched_context','full_text','context','content','summary','snippet'] if clean_text(raw.get(key))), 'unknown')
 if len(body)>6000:
  body=body[:6000];cut=body.rfind(' ')
  if cut>5800:body=body[:cut]
 sid=clean_text(raw.get('story_id') or raw.get('cluster_id') or raw.get('id')) or digest({'headline':headline,'body':body})[:20]
 domains=raw.get('domains') or []
 source=clean_text(raw.get('source_name') or raw.get('source_id') or raw.get('source')) or (clean_text(domains[0]) if domains else 'Unknown source')
 url=clean_text(raw.get('url') or raw.get('link') or raw.get('original_url'))
 if url and not canonical_url(url):raise ValueError(f'Story #{index} has an invalid source URL.')
 reports=[]
 for field in ('sources','coverage','articles','context_sources'):
  if isinstance(raw.get(field),list):reports.extend(raw[field])
 sources=[{'source_name':source,'url':url,'published_at':clean_text(raw.get('published_at') or raw.get('pub_date') or raw.get('date'))}]
 for report in reports:
  if isinstance(report,dict):
   link=clean_text(report.get('original_url') or report.get('url') or report.get('link'))
   if canonical_url(link) and link not in [s['url'] for s in sources]:sources.append({'source_name':clean_text(report.get('publisher') or report.get('source_name')),'url':link,'published_at':clean_text(report.get('published_at') or report.get('published') or report.get('publication_date'))})
 return {'summary':clean_text(raw.get('summary') or raw.get('snippet')), 'story_id':sid,'headline':headline,'body_text':body,'source_name':source,'published_at':sources[0]['published_at'],'url':url,'sources':sources,
  'context_origin':raw.get('context_origin',context_origin),'original_body_characters':max(original_body_characters,raw.get('original_body_characters',0) if isinstance(raw.get('original_body_characters',0),int) else 0),
  'context_truncated':bool(raw.get('context_truncated') or original_body_characters>6000),
  'metadata':copy.deepcopy(raw.get('metadata') or {key:raw[key] for key in ('providers','domains','match_scope','match_reason','rank','context_sources','coverage') if key in raw})}

def tokens(text):
 stop={'the','and','for','with','from','that','this','after','into','news','says','over','more','than','will','has','its','day','report','update'}
 return {w for w in re.findall(r'[a-z]{3,}',text.lower()) if w not in stop}

def related_coverage(a,b):
 if canonical_url(a['url']) and canonical_url(a['url'])==canonical_url(b['url']):return True
 x,y=tokens(a['headline']),tokens(b['headline']);shared=x&y
 return bool(x and y and (len(shared)/len(x|y)>=.5 or (len(shared)>=4 and len(shared)/min(len(x),len(y))>=.65)))

def prepare_stories(raw_stories,limit=None,dedupe=False):
 if limit is not None and limit<1:raise ValueError('limit must be positive.')
 result=[];duplicates=[]
 for index,raw in enumerate(raw_stories,1):
  story=normalize_story(raw,index)
  match=next((existing for existing in result if related_coverage(existing,story)),None)
  if match:
   duplicates.append((match['story_id'],story['story_id']))
   warnings.warn(f'Possible duplicate event: input stories {match["story_id"]!r} and {story["story_id"]!r}. Review coverage or use --dedupe-input.',DuplicateCoverageWarning,stacklevel=2)
   if dedupe:
    for source in story['sources']:
     if source not in match['sources']:match['sources'].append(source)
    continue
  result.append(story)
 if limit is not None:result=result[:limit]
 if not result:raise ValueError('Input contains no usable stories.')
 return result,duplicates

def load_stories(path,limit=None,dedupe=False):
 path=Path(path)
 if path.is_dir():
  files=sorted(path.glob('*.json'))
  if not files:raise ValueError('Input directory contains no story JSON files.')
  raw=[]
  for item in files:
   value=read_json(item)
   raw.extend(extract_array(value))
 else:raw=extract_array(read_json(path))
 return prepare_stories(raw,limit,dedupe)

def extract_array(data):
 if isinstance(data,list):return data
 if isinstance(data,dict):
  # Prefer full ordered stories; do not combine aliases of the same API response.
  for key in ['stories','clusters','articles','main_articles']:
   if isinstance(data.get(key),list):return data[key]
  return [data]
 raise ValueError('Input JSON must be a story object, array or saved /api/news response.')

def story_cache_key(story,model):
 return digest({k:story[k] for k in ['story_id','headline','body_text']}|{'prompt_version':PROMPT_VERSION,'model':model})
