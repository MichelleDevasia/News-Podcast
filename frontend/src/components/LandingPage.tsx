import {useId,useRef,useState} from 'react';
import {INDIA_REGIONS} from '../data/indiaRegions';
import {BrandMark} from './BrandMark';
import {Icon} from './Icon';
import './LandingPage.css';

const CHANNELS=['DD News','NDTV','Aaj Tak','India Today','CNN-News18','ABP News','Asianet News'];
interface Props {hidden:boolean;theme:'dark'|'light';onToggleTheme:()=>void;onEnter:()=>void}
function CoverMap(){
 const id=useId().replace(/:/g,'');
 const hub=INDIA_REGIONS.find(region=>region.code==='DL')!.point;
 const nodes=INDIA_REGIONS.filter((_,index)=>index%3===0);
 return <figure className="dispatch-cover-map" aria-label="India, connected through stories">
  <div className="cover-map-coordinate">INDIA / 20.59 N / 78.96 E</div>
  <svg viewBox="0 0 620 560" role="img" aria-label="Map of India's states and union territories with illustrative broadcast connections">
   <defs><radialGradient id={id+'glow'}><stop stopColor="var(--accent-gold)" stopOpacity=".13"/><stop offset="1" stopColor="var(--accent-gold)" stopOpacity="0"/></radialGradient><pattern id={id+'dots'} width="26" height="26" patternUnits="userSpaceOnUse"><circle cx="1" cy="1" r=".65" fill="var(--text-muted)" opacity=".2"/></pattern></defs>
   <circle className="cover-map-orbit" cx="310" cy="280" r="246"/><circle className="cover-map-orbit orbit-inner" cx="310" cy="280" r="193"/>
   <circle cx="310" cy="280" r="260" fill={'url(#'+id+'glow)'}/><rect width="620" height="560" fill={'url(#'+id+'dots)'}/>
   <g className="cover-map-land">{INDIA_REGIONS.map(region=><path key={region.code} d={region.path} fillRule="evenodd"/>)}</g>
   <g className="cover-map-routes">{nodes.map((region,index)=>{
    const [x,y]=region.point;const d=`M${hub[0]},${hub[1]}Q${(x+hub[0])/2+25},${(y+hub[1])/2-38} ${x},${y}`;
    return <g key={region.code}><path d={d}/><circle className="cover-map-spark" r="2"><animateMotion path={d} dur={4+index*.4+'s'} repeatCount="indefinite"/></circle><circle className="cover-map-node" cx={x} cy={y} r="2.7"/></g>;
   })}<circle className="cover-map-hub" cx={hub[0]} cy={hub[1]} r="5"/></g>
  </svg>
  <div className="cover-map-label"><span className="cover-map-live-dot"/>ONE COUNTRY. MANY PERSPECTIVES.</div>
  <figcaption>Illustrative network / Reference map <a href="https://indiamaphub.pages.dev/data/" target="_blank" rel="noreferrer" title="India Map Hub / DataMeet / Natural Earth. CC BY 4.0. Simplified geometry.">Map credits &#8599;</a></figcaption>
 </figure>;
}
export function LandingPage({hidden,theme,onToggleTheme,onEnter}:Props){
 const [paused,setPaused]=useState(false);
 const gesture=useRef<{x:number;y:number;time:number;id:number}|null>(null);
 return <div className="dispatch-landing" hidden={hidden} onPointerDown={event=>{
  if(!event.isPrimary||event.button!==0||(event.target as Element).closest('button,a,input,select,summary'))return;
  gesture.current={x:event.clientX,y:event.clientY,time:Date.now(),id:event.pointerId};
 }} onPointerCancel={()=>{gesture.current=null}} onPointerUp={event=>{
  const start=gesture.current;gesture.current=null;
  if(start&&event.pointerId===start.id&&event.clientX-start.x< -90&&Math.abs(event.clientY-start.y)<55&&Date.now()-start.time<900)onEnter();
 }}>
  <header className="dispatch-cover-header"><a className="dispatch-cover-brand" href="#" aria-label="Dispatch introduction"><span className="dispatch-brand-mark"><BrandMark size={34}/></span><span>Dispatch<span className="dispatch-brand-dot">.</span></span></a><span className="dispatch-cover-edition">PERSONAL NEWS BRIEFINGS / INDIA EDITION</span><div className="dispatch-cover-utils"><button type="button" className="dispatch-theme-toggle" onClick={onToggleTheme} aria-label={`Switch to ${theme==='dark'?'light':'dark'} theme`}><Icon name={theme==='dark'?'sun':'moon'} size={19}/></button><button type="button" className="dispatch-cover-enter" onClick={onEnter}>Open studio <Icon name="arrow" size={17}/></button></div></header>
  <main className="dispatch-cover-main" aria-label="Dispatch introduction"><section className="dispatch-cover-copy"><p className="dispatch-cover-eyebrow"><span/>A NEW WAY TO FOLLOW INDIA</p><h1>India's stories.<br/>Your daily<br/><em>Dispatch.</em></h1><p className="dispatch-cover-description">From the places you call home to the stories that move you. Explore source-linked Indian news and turn your selection into a personal, two-host AI conversation.</p><button type="button" className="dispatch-cover-cta" onClick={onEnter}>Enter briefing studio <Icon name="arrow" size={21}/></button><div className="dispatch-cover-features"><span><Icon name="pin" size={15}/>Your place</span><span><Icon name="sliders" size={15}/>Your interests</span><span><Icon name="headphones" size={15}/>Your briefing</span></div><p className="dispatch-swipe-hint"><span aria-hidden="true">&#8592;</span> Swipe left to explore the studio</p></section><CoverMap/></main>
  <section className={'dispatch-channel-strip'+(paused?' is-paused':'')} aria-label="Across India's news landscape"><div className="dispatch-channel-heading"><span>ACROSS INDIA'S NEWS LANDSCAPE</span><button type="button" onClick={()=>setPaused(value=>!value)} aria-label={paused?'Resume channel marquee':'Pause channel marquee'} aria-pressed={paused}><Icon name={paused?'play':'pause'} size={13}/></button></div><div className="dispatch-marquee" tabIndex={0} aria-label="Indian news channel names; focus to pause"><div className="dispatch-marquee-track">{[0,1].map(copy=><div className="dispatch-marquee-group" key={copy} aria-hidden={copy===1?true:undefined}>{CHANNELS.map(name=><span key={name}>{name}<span className="channel-separator" aria-hidden="true">&#10022;</span></span>)}</div>)}</div></div><p className="dispatch-channel-disclaimer">A media landscape showcase. No affiliation or guaranteed source availability.</p></section>
  <footer className="dispatch-cover-footer"><span>Less noise. A little closer to what matters.</span><span>NEWS, IN CONVERSATION <span className="dispatch-page-index">01 / 02</span></span></footer>
 </div>;
}
