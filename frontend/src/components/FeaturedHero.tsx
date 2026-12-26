import type {ArticleItem,MiniArticleItem} from '../types/news';
import type {StateUTItem} from '../types/options';
import {IndiaMap} from './IndiaMap';
import {Icon} from './Icon';
import './FeaturedHero.css';
interface Props {theme:'dark'|'light';articles:ArticleItem[];miniArticles:MiniArticleItem[];selectedCategory:string;onOpenBriefingStudio:()=>void;onArticleClick?:(article:ArticleItem)=>void;states:StateUTItem[];selectedState:string;onSelectState:(code:string)=>void;loading?:boolean}
export function FeaturedHero({articles,miniArticles,selectedCategory,onOpenBriefingStudio,onArticleClick,states,selectedState,onSelectState,loading=false}:Props) {
 const lead=articles[0];const others=articles.length>1?articles.slice(1):miniArticles;
 return <section className="featured-hero-container" aria-label="Featured News and India Explorer"><div className="featured-hero-grid">
  <div className="lead-story-col">
   <div className="editorial-kicker"><span className="kicker-line"/><span className="kicker-text">{lead?'YOUR BRIEFING / '+selectedCategory:'A NEW WAY TO FOLLOW INDIA'}</span></div>
   {lead?<article className="lead-article-card" onClick={()=>onArticleClick?.(lead)}><span className="hero-story-label">THE LEAD STORY</span><h2 className="lead-headline has-story"><a href={lead.link} target="_blank" rel="noreferrer">{lead.title}</a></h2><p className="lead-summary">{lead.summary}</p><div className="lead-meta"><span>{lead.source_id}</span><span>{lead.pub_date?new Date(lead.pub_date).toLocaleDateString('en-IN',{day:'numeric',month:'short',year:'numeric'}):'Date unavailable'}</span></div></article>:<div className="lead-intro-block"><h2 className="lead-headline">A whole country.<br/><em>Your kind<br className="hero-line-break"/> of briefing.</em></h2><p className="lead-summary">Closer to your city. Tuned to your interests.<br/>Discover the stories that matter, then turn them into a two-host conversation.</p></div>}
   <div className="hero-action-block"><button type="button" className="editorial-cta-btn" onClick={onOpenBriefingStudio}>Create your briefing <Icon name="arrow" size={20}/></button><a className="hero-secondary-link" href="#how-it-works">How it works <Icon name="external" size={16}/></a></div>
   <div className="hero-proof"><span><Icon name="pin" size={16}/>Built around your location</span><span><Icon name="headphones" size={16}/>Made for listening</span></div>
   {others.length>0&&<details className="secondary-stories-strip"><summary>Also in this briefing <span>{others.length} more stories</span></summary><ul className="secondary-list">{others.map((article,index)=><li key={article.link+'-'+index}><a href={article.link} target="_blank" rel="noreferrer"><span className="secondary-num">{String(index+2).padStart(2,'0')}</span><span>{article.title}</span><Icon name="external" size={15}/></a></li>)}</ul></details>}
  </div>
  <IndiaMap states={states} selected={selectedState} onSelect={onSelectState} onConfigure={onOpenBriefingStudio} disabled={loading||!states.length} hasResults={!!lead}/>
 </div></section>;
}
