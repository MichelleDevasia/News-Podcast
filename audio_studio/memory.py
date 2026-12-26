"""Opt-in compact source-backed history. Never records keys or full articles."""
from datetime import datetime,timezone,timedelta
from pathlib import Path
from contextlib import contextmanager
import sqlite3
from .story_loader import tokens

class StoryMemory:
 def __init__(self,path):
  self.path=Path(path);self.path.parent.mkdir(parents=True,exist_ok=True)
  with self.connect() as db:
   db.execute('CREATE TABLE IF NOT EXISTS history(story_id TEXT PRIMARY KEY,date TEXT,headline TEXT,summary TEXT,keywords TEXT,url TEXT)')
 @contextmanager
 def connect(self):
  connection=sqlite3.connect(self.path,timeout=10)
  try:
   with connection:yield connection
  finally:connection.close()
 def related(self,story):
  current=tokens(story['headline']+' '+story['body_text'][:300]);cutoff=(datetime.now(timezone.utc)-timedelta(days=14)).isoformat()
  with self.connect() as db:rows=db.execute('SELECT story_id,date,headline,summary,keywords,url FROM history WHERE date>=? AND story_id!=? ORDER BY date DESC LIMIT 200',(cutoff,story['story_id'])).fetchall()
  matches=[]
  for sid,date,headline,summary,keywords,url in rows:
   prior=set(keywords.split());shared=current&prior;score=len(shared)/max(1,min(len(current),len(prior)))
   if len(shared)>=3 and score>=.35:matches.append((score,{'story_id':sid,'date':date,'headline':headline,'summary':summary,'url':url}))
  return [row for _,row in sorted(matches,key=lambda item:item[0],reverse=True)[:2]]
 def save(self,story,brief):
  summary=' '.join(brief['core_facts'])[:800]
  with self.connect() as db:db.execute('INSERT OR REPLACE INTO history VALUES(?,?,?,?,?,?)',(story['story_id'],datetime.now(timezone.utc).isoformat(),story['headline'],summary,' '.join(sorted(tokens(story['headline']+' '+summary))),story['url']))
