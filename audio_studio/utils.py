"""Safe UTF-8 files and deterministic spoken-text helpers; no external dependencies."""
import hashlib
import html
import json
import os
import shutil
from pathlib import Path
import re
import tempfile
import unicodedata

ONES=("zero one two three four five six seven eight nine ten eleven twelve thirteen fourteen fifteen sixteen seventeen eighteen nineteen").split()
TENS="zero ten twenty thirty forty fifty sixty seventy eighty ninety".split()
def number_words(number):
 number=int(number)
 if number<0:return "minus "+number_words(-number)
 if number<20:return ONES[number]
 if number<100:return TENS[number//10]+(" "+ONES[number%10] if number%10 else "")
 if number<1000:return ONES[number//100]+" hundred"+(" "+number_words(number%100) if number%100 else "")
 for value,name in [(10000000,"crore"),(100000,"lakh"),(1000,"thousand")]:
  if number>=value:return number_words(number//value)+" "+name+(" "+number_words(number%value) if number%value else "")
 return str(number)

def clean_text(value):
 if isinstance(value,list):value=" ".join(clean_text(item.get('text',item.get('content',''))) if isinstance(item,dict) else clean_text(item) for item in value)
 if value is None:return ""
 if not isinstance(value,(str,int,float)):return ""
 text=str(value)
 for _ in range(3):
  decoded=html.unescape(text)
  if decoded==text:break
  text=decoded
 text=re.sub(r'<[^>]+>',' ',text)
 text=re.sub(r'(?i)\bFollow\s+(?:The\s+)?[^.!?<>]{1,100}?\s+channel\s+on\s+WhatsApp\b',' ',text)
 text=re.sub(r'(?i)\bDownload\s+the\s+[A-Za-z0-9 -]{1,50}\s+app\s+to\s+stay\s+with\s+us\s+and\s+follow\s+the\s+latest\b',' ',text)
 text=re.sub(r'(?im)^(?:advertisement|subscribe to our newsletter|click here to subscribe|accept cookies)\s*$',' ',text)
 return re.sub(r'\s+',' ',text).strip()

def normalize_tts(text):
 text=clean_text(text)
 replacements={0x2018:"'",0x2019:"'",0x201c:'"',0x201d:'"',0x2010:'-',0x2011:'-',0x2012:'-',0x2013:', ',0x2014:', ',0x00a0:' ',0x2026:'...',0x20b9:' rupees ',0x2212:' minus ',0x20ac:' euros ',0x00a3:' pounds ',0x00d7:' times '}
 text=text.translate(replacements).replace('%',' percent').replace('&',' and ').replace('+',' plus ').replace('$',' dollars ')
 text=re.sub(r'\bRs\.?\s*(?=\d)','rupees ',text,flags=re.I)
 text=re.sub(r'\b\d[\d,]*(?:\.\d+)?\b',lambda match:match[0].replace(',',''),text)
 text=re.sub(r'\bCr\b','crore',text,flags=re.I)
 text=re.sub(r'\b(\d+(?:\.\d+)?)\b',lambda m:number_words(int(m[1].split('.')[0]))+(" point "+" ".join(ONES[int(d)] for d in m[1].split('.')[1]) if '.' in m[1] else ''),text)
 for acronym in ['AI','RBI','GDP','GST','OTT','NDTV','BMTC','UPI','ISRO','IT','CEO','MLA','MP','BJP','NDA']:
  text=re.sub(r'\b'+acronym+r'\b',' '.join(acronym),text)
 text=re.sub(r'(?<=[A-Za-z])-(?=[A-Za-z])',' ',text)
 text=unicodedata.normalize('NFKD',text).encode('ascii','ignore').decode('ascii')
 return re.sub(r'\s+',' ',text).strip()

def count_words(text):return len(re.findall(r"[A-Za-z0-9]+(?:'[A-Za-z0-9]+)?",text))
def digest(value):return hashlib.sha256(json.dumps(value,sort_keys=True,ensure_ascii=False,separators=(',',':')).encode('utf-8')).hexdigest()
def read_json(path):return json.loads(Path(path).read_text(encoding='utf-8-sig'))
def atomic_json(path,value):atomic_text(path,json.dumps(value,indent=2,ensure_ascii=False,allow_nan=False)+'\n')
def atomic_text(path,text):
 path=Path(path);path.parent.mkdir(parents=True,exist_ok=True)
 fd,name=tempfile.mkstemp(prefix=path.name+'.',suffix='.tmp',dir=path.parent)
 try:
  with os.fdopen(fd,'w',encoding='utf-8',newline='\n') as handle:handle.write(text);handle.flush();os.fsync(handle.fileno())
  os.replace(name,path)
 finally:
  Path(name).unlink(missing_ok=True)


def publish_bundle(directory,out,names):
 """Stage copies then replace, manifest last. Roll back if any replacement fails."""
 backups={};staged={};replaced=[]
 try:
  for name in names:
   source=directory/name
   if not source.exists():raise OSError('Required output artifact is missing.')
   target=out/name;temp=out/(name+'.publish.tmp');shutil.copyfile(source,temp);staged[name]=temp
   if target.exists():
    backup=directory/(name+'.previous');shutil.copyfile(target,backup);backups[name]=backup
  for name in names:os.replace(staged[name],out/name);replaced.append(name)
 except OSError:
  for name in reversed(replaced):
   if name in backups:os.replace(backups[name],out/name)
   else:(out/name).unlink(missing_ok=True)
  raise
 finally:
  for temp in staged.values():temp.unlink(missing_ok=True)
