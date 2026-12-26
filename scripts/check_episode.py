"""Explicit real Ollama/local-speech smoke test using saved selected news. No news/API-key logging."""
import argparse
import json
from pathlib import Path
import sys
import time

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))



def request_from_news(data,language='en',minutes=5,accent='com'):
    from backend.app.services.episode_service import EpisodeRequest
    stories = data.get('stories',data.get('main_articles',[]))
    request = EpisodeRequest(language=language,minutes=minutes,accent=accent,
        category=data.get('category','General'),main_articles=[dict(
            title=s['title'],headline=s['title'],summary=s.get('summary','')[:2500],
            enriched_context=s.get('enriched_context',[]),url=s.get('link',''),link=s.get('link',''),
            cluster_id=s.get('cluster_id',''),source_name=s.get('source_name') or s.get('source_id',''),
            published_at=s.get('published_at') or s.get('pub_date',''),providers=s.get('providers',[]),
            domains=s.get('domains',[]),match_scope=s.get('match_scope','exact'),match_reason=s.get('match_reason','')) for s in stories])
    return request


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--news-json',type=Path,required=True)
    parser.add_argument('--language',choices=['en','ml','ta','hi','kn'],default='en')
    parser.add_argument('--minutes',type=int,choices=[5,10,15,20,30],default=5)
    parser.add_argument('--accent',default='com')
    parser.add_argument('--script-only',action='store_true')
    parser.add_argument('--output',type=Path,default=ROOT/'data/episode-smoke')
    parser.add_argument('--live',action='store_true')
    args = parser.parse_args()
    if not args.live:
        parser.error('--live is required to run the actual local models')
    from backend.app.services.episode_service import EpisodeRequest,build_episode
    from backend.app.services.conversation import create_script
    data = json.loads(args.news_json.read_text(encoding='utf-8'))
    request=request_from_news(data,args.language,args.minutes,args.accent)
    stories=request.main_articles
    args.output.mkdir(parents=True,exist_ok=True)
    start = time.perf_counter()
    report = dict(language=args.language,target_minutes=args.minutes,stories=len(stories),script_only=args.script_only)
    try:
        if args.script_only:
            turns = create_script([s.model_dump() for s in request.main_articles],args.language,args.minutes)
            (args.output/'transcript.json').write_text(json.dumps([t.model_dump() for t in turns],ensure_ascii=True),encoding='utf-8')
            report.update(status='script_validated',turns=len(turns),words=sum(len(t.text.split()) for t in turns))
        else:
            result = build_episode(request,args.output,lambda stage,message,done=0,total=1:print(json.dumps(dict(stage=stage,completed=done,total=total)),flush=True))
            report.update({key:result[key] for key in ('voice_provider','voices','duration_seconds','word_count','duration_status','warnings')})
            report['status']='mp3_validated'
    except Exception as exc:
        from fastapi import HTTPException
        report.update(status='failed',error=exc.detail if isinstance(exc,HTTPException) else type(exc).__name__)
    report['elapsed_seconds']=round(time.perf_counter()-start,2)
    (args.output/'report.json').write_text(json.dumps(report,ensure_ascii=True,indent=2),encoding='utf-8')
    print(json.dumps(report,ensure_ascii=True),flush=True)
    return 0 if report['status']!='failed' else 1


if __name__=='__main__':
    raise SystemExit(main())
