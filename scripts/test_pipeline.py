"""Opt-in discovery/enrichment smoke test. Uses provider credits, never invokes TTS."""
import argparse
import json
import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from backend.app.core.settings import settings  # Loads the project-root .env.
from backend.app.news_pipeline.models import BriefingRequest
from backend.app.news_pipeline.orchestrator import run_pipeline

def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--country", default="IN")
    parser.add_argument("--region", action="append", default=None)
    parser.add_argument("--no-region",action="store_true")
    parser.add_argument("--query",default="")
    parser.add_argument("--language",default="en")
    parser.add_argument("--category", default="entertainment")
    parser.add_argument("--lookback-days", type=int, default=2)
    parser.add_argument("--num-stories", type=int, default=5)
    parser.add_argument("--target-minutes", type=int, default=7)
    parser.add_argument("--debug",action="store_true",help="Print sanitized provider request diagnostics and exclusion samples.")
    parser.add_argument("--live", action="store_true", help="Allow external API and enrichment calls.")
    args = parser.parse_args()
    regions=[] if args.no_region else [v.strip() for v in (args.region or []) if v.strip()]
    request = BriefingRequest(country=args.country, region_keywords=regions,query=args.query,language=args.language,
        category=args.category, lookback_days=args.lookback_days, num_stories=args.num_stories,
        target_minutes=args.target_minutes)
    if not args.live:
        print("No requests made. Review .env flags, then pass --live to use free quotas.")
        print(request.model_dump_json(indent=2))
        return
    clusters, diagnostics = run_pipeline(request)
    import os
    from backend.app.news_pipeline.diagnostics import sanitize
    if not args.debug:
        # Failures remain visible without --debug. Successful request details are optional.
        diagnostics["provider_details"]={name:detail for name,detail in diagnostics["provider_details"].items()
            if diagnostics["providers"].get(name) not in {"ok","cached","disabled"}}
    print(json.dumps(sanitize(diagnostics,os.environ), indent=2, ensure_ascii=True))
    for cluster in clusters:
        print(json.dumps(sanitize({"headline": cluster.headline, "score": cluster.breakthrough_score,
            "domains": sorted(cluster.unique_domains), "providers": cluster.providers or sorted({a.provider for a in cluster.articles}),
            "context_characters": sum(map(len,cluster.enriched_context)),
            "articles": [{"url": a.url, "date": a.published_at.isoformat()} for a in cluster.articles]},os.environ), ensure_ascii=True))
    if len(clusters) < request.num_stories:
        print(f"Only {len(clusters)} verified stories available; requested {request.num_stories}.")
        raise SystemExit(2)

if __name__ == "__main__":
    main()
