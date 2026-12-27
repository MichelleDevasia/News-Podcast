"""Conservative citation matching and role-anchored attribution hints.

No NER model or geography assumptions. These checks do not prove semantic truth.
"""
import re
import unicodedata
from .config import ATTRIBUTION_ROLES,ATTRIBUTION_VERBS,ATTRIBUTION_NOISE,ATTRIBUTION_TIME_WORDS
from .utils import clean_text

def lexical_tokens(text):
 text=unicodedata.normalize('NFKC',clean_text(text)).translate({0x2018:"'",0x2019:"'",0x2010:'-',0x2011:'-',0x2013:'-',0x2014:'-'})
 tokens=re.findall(r"\d[\d,]*(?:\.\d+)?|[^\W\d_]+(?:'[^\W\d_]+)?",text.casefold())
 return tuple(token.replace(',','') if token[:1].isdigit() else token for token in tokens)

def source_contains(quote,source):
 needle=lexical_tokens(quote);haystack=lexical_tokens(source)
 return bool(needle) and any(haystack[index:index+len(needle)]==needle for index in range(len(haystack)-len(needle)+1))

def _name_parts(name):
 words=re.findall(r'[A-Za-z]+',name)
 return tuple(word.casefold() for word in words if len(word)>1 and not (word.isupper() and len(word)<=3 and len(words)>1))

def attribution_present(name,text):
 text=re.sub(r"(?i)(?<=\w)['\u2019]s\b",'',text)
 needle=_name_parts(name);words=tuple(word for word in lexical_tokens(text) if len(word)>1)
 return bool(needle) and any(words[index:index+len(needle)]==needle for index in range(len(words)-len(needle)+1))

def required_attributions(story):
 text=story['body_text'];roles='|'.join(map(re.escape,ATTRIBUTION_ROLES));verbs='|'.join(map(re.escape,ATTRIBUTION_VERBS))
 name=r"(?:(?:[A-Z]{1,3}\.?\s+){0,3})(?:[A-Z][a-z]+(?:\s+[A-Z][a-z]+){0,3}|[A-Z]{2,8})(?:\s+[A-Z]\.?)?"
 patterns=[
  rf"\b({name})['\u2019]s\s+(?:[a-z]+\s+){{0,6}}(?i:film|movie|book|novel|album|study|research|report)\b",
  rf"\b({name})\s+(?i:{verbs})\b",
  rf"\b({name})\s*,\s*(?i:(?:state|national|party|association|senior|principal|union)\s+)*(?i:{roles})\b",
  rf"\b(?i:{roles})\s+({name})\b",
  rf"\b(?i:according to)\s+({name})\b",
  rf"\b(?i:directed by|written by|composed by|produced by)\s+({name})\b",
 ]
 candidates=[]
 for pattern in patterns:
  for match in re.finditer(pattern,text):
   words=[word for word in match[1].split() if word.rstrip('.').casefold() not in ATTRIBUTION_NOISE]
   while len(words)>=3 and words[-1].casefold() in ATTRIBUTION_TIME_WORDS:words.pop()
   value=' '.join(words).strip();key=_name_parts(value)
   if key and not all(word in ATTRIBUTION_NOISE for word in key):candidates.append((value,key))
 # Prefer complete names over overlapping short references; initials may reorder.
 unique={}
 for value,key in sorted(candidates,key=lambda item:-len(item[1])):
  if not any(len(key)<=len(other) and any(other[i:i+len(key)]==key for i in range(len(other)-len(key)+1)) for other in unique):unique[key]=value
 return sorted(unique.values())
