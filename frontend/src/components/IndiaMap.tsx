import {useId,useMemo,useState} from 'react';
import type {StateUTItem} from '../types/options';
import {INDIA_REGIONS} from '../data/indiaRegions';
import {Icon} from './Icon';
import './IndiaMap.css';

interface Props {states:StateUTItem[];selected:string;onSelect:(code:string)=>void;onConfigure:()=>void;disabled?:boolean;hasResults?:boolean}
export function IndiaMap({states,selected,onSelect,onConfigure,disabled=false,hasResults=false}:Props) {
 const [hovered,setHovered]=useState<string|null>(null);
 const [zoom,setZoom]=useState(1);
 const id=useId().replace(/:/g,'');
 const lookup=useMemo(()=>new Map(states.map(state=>[state.code,state])),[states]);
 const current=lookup.get(selected);
 const preview=lookup.get(hovered??selected);
 const region=INDIA_REGIONS.find(shape=>shape.code===selected);
 const nationalCapital=lookup.get('')?.capital;
 const hub=region??INDIA_REGIONS.find(shape=>lookup.get(shape.code)?.capital===nationalCapital);
 const origin=hub?.point??[290,270];
 const focus=zoom===1?[310,280]:region?.point??[310,280];
 const small=INDIA_REGIONS.filter(shape=>shape.small&&lookup.has(shape.code));
 const choose=(code:string)=>{if(!disabled&&lookup.has(code)){onSelect(code);setHovered(null)}};
 const lines=INDIA_REGIONS.filter((shape,index)=>index%3===0&&shape.code!==hub?.code).map(shape=>{
  const [x,y]=shape.point;return `M${origin[0]},${origin[1]}Q${(origin[0]+x)/2+28},${(origin[1]+y)/2-32} ${x},${y}`;
 });
 return <section id="india-map" className="india-map-card" aria-label="Interactive India map">
  <div className="map-heading"><div><span className="map-eyebrow">THE COUNTRY, CONNECTED</span><h3>Where will you tune in?</h3></div><span className="map-country-tag">IN</span></div>
  <div className="map-canvas">
   <div className="map-hover-label" aria-hidden="true"><span className="map-hover-dot"/>{preview?.label??'Explore a state or union territory'}</div>
   <svg className="india-map-svg" viewBox="0 0 620 560" role="group" aria-label="Choose a state or union territory on the India map">
    <defs><pattern id={id+'grid'} width="38" height="38" patternUnits="userSpaceOnUse"><path d="M38 0H0V38" fill="none" stroke="currentColor" strokeWidth=".5"/></pattern><radialGradient id={id+'halo'}><stop stopColor="var(--map-halo)" stopOpacity=".45"/><stop offset="1" stopColor="var(--map-halo)" stopOpacity="0"/></radialGradient></defs>
    <rect width="620" height="560" fill={'url(#'+id+'grid)'} className="map-grid"/>
    <ellipse cx="295" cy="285" rx="260" ry="235" fill={'url(#'+id+'halo)'}/>
    <g transform={`translate(310 280) scale(${zoom}) translate(${-focus[0]} ${-focus[1]})`}>
     <g className="map-regions">{INDIA_REGIONS.map(shape=>{
      const state=lookup.get(shape.code);const active=selected===shape.code;
      return <g key={shape.code} data-map-code={shape.code} role="button" tabIndex={disabled||!state?-1:0}
       aria-label={'Select '+(state?.label??shape.code)} aria-pressed={active} aria-disabled={disabled||!state}
       className={`map-region${active?' is-selected':''}${hovered===shape.code?' is-hovered':''}`}
       onClick={()=>choose(shape.code)} onPointerEnter={()=>setHovered(shape.code)} onPointerLeave={()=>setHovered(null)}
       onFocus={()=>setHovered(shape.code)} onBlur={()=>setHovered(null)}
       onKeyDown={event=>{if(event.key==='Enter'||event.key===' '){event.preventDefault();choose(shape.code)}}}>
       <title>{state?.label??shape.code}{state?' - '+state.capital:''}</title><path d={shape.path} fillRule="evenodd" vectorEffect="non-scaling-stroke"/>
       {shape.small&&<circle className="map-small-hit" cx={shape.point[0]} cy={shape.point[1]} r="9"/>}
      </g>;
     })}</g>
     <g className="map-network" pointerEvents="none">{lines.map((path,index)=><g key={path}><path className="network-route" d={path}/><circle className="network-particle" r="2"><animateMotion dur={4+index/2+'s'} repeatCount="indefinite" path={path}/></circle></g>)}</g>
     <g pointerEvents="none">{INDIA_REGIONS.filter((shape,index)=>index%3===0||shape.code===selected||shape.small).map(shape=><circle key={shape.code} className={'map-node'+(shape.code===selected?' selected-node':'')} cx={shape.point[0]} cy={shape.point[1]} r={shape.code===selected?5:2.5}/>)}</g>
     {region&&<text className="map-selected-label" pointerEvents="none" x={region.point[0]} y={region.point[1]-13} textAnchor="middle">{current?.label}</text>}
    </g>
   </svg>
   <div className="map-controls"><button type="button" aria-label="Zoom in map" disabled={zoom>=1.8} onClick={()=>setZoom(value=>Math.min(1.8,value+.2))}><Icon name="plus" size={17}/></button><button type="button" aria-label="Zoom out map" disabled={zoom<=1} onClick={()=>setZoom(value=>Math.max(1,value-.2))}><Icon name="minus" size={17}/></button><button type="button" aria-label="Reset map view" onClick={()=>setZoom(1)}><Icon name="reset" size={16}/></button></div>
   <span className="map-orientation">N <span aria-hidden="true">&#8593;</span></span>
  </div>
  <div className="map-shortcuts"><span>Small territories</span>{small.map(shape=><button type="button" key={shape.code} title={lookup.get(shape.code)?.label} aria-label={'Choose '+lookup.get(shape.code)?.label} disabled={disabled} aria-pressed={selected===shape.code} onClick={()=>choose(shape.code)}>{shape.code}</button>)}<button type="button" className="map-all-india" onClick={()=>{choose('');setZoom(1)}} disabled={disabled} aria-pressed={selected===''}>All India</button></div>
  <div className="map-selection"><span className="map-selection-icon"><Icon name="pin" size={22}/></span><div className="map-selection-text"><small>{hasResults?'YOUR NEXT BRIEFING':'YOUR LOCATION'}</small><strong>{current?.label??'All India'}</strong><span>{current?.code?current.capital:'Stories across 28 states and 8 union territories'}</span></div><button type="button" aria-label="Configure selected region" onClick={onConfigure}><Icon name="external" size={23}/></button></div>
  <div className="map-footnote"><span>Illustrative connections, not live news traffic.</span><a href="https://indiamaphub.pages.dev/data/" target="_blank" rel="noreferrer" title="India Map Hub, based on DataMeet India community and Natural Earth. CC BY 4.0. Simplified for display.">Map credits</a></div>
 </section>;
}
