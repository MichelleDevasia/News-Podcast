import type {PipelineMeta} from '../types/news';

const PROVIDERS:Record<string,string>={newscatcher:'NewsCatcher',exa:'Exa',google_rss:'Google RSS',
 world_news:'World News',currents:'Currents',tavily:'Tavily',gdelt:'GDELT'};
export function PipelineStatus({meta,onRetry,embedded=false}:{meta:PipelineMeta|null;onRetry?:()=>void;embedded?:boolean}) {
 if(!meta)return null;
 const active=Object.entries(meta.providers).filter(([,s])=>s==='ok'||s==='cached');
 const fill=meta.fill_summary;
 return <div className={embedded?undefined:"pipeline-status"}>
  <p role="status">
   {meta.returned_stories} / {meta.requested_stories} stories
   {fill && <> / {fill.exact} exact, {fill.expanded_window} broader window, {fill.india_fallback} All India, {fill.india_top_news_fallback} top India fallback</>}.
   {' '}Providers active: {active.map(([p,s])=>(PROVIDERS[p]??p)+(s==='cached'?' (cached)':'')).join(', ')||'none'}.
   {meta.attributions.map(url=><span key={url}> Reporting via <a href={url} target="_blank" rel="noreferrer">World News API</a>.</span>)}
   {meta.warnings.map(w=><span key={w}> {w}</span>)}
  </p>
  {fill?.shortfall>0 && onRetry && <button className="error-retry-btn" onClick={onRetry}>Retry</button>}
  {embedded?<section><h3>Pipeline response</h3><pre>{JSON.stringify(meta,null,2)}</pre></section>:<details><summary>Debug details (pipeline response)</summary><pre>{JSON.stringify(meta,null,2)}</pre></details>}
 </div>;
}
