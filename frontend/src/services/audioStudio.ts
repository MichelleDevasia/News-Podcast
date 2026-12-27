/** Audio-only client. This module never fetches, filters or ranks news. */
import {ApiError} from './api';
import {orderedStories} from './pipeline';
import type {NewsResponse,EpisodeProgress,EpisodeTurn,EpisodeChunk} from '../types/news';
import type {AudioStudioRequest,AudioStudioCapabilities,AudioStudioEpisodeResult,AudioStudioSource,AudioStudioGenerationMode,AudioStudioStoryMode} from '../types/audioStudio';
const ORIGIN=(import.meta.env.VITE_API_ORIGIN||'').replace(/\/+$/,'');
interface Wire {snapshot_category?:string;snapshot_sources?:{cluster_id:string;title:string;url:string;enriched_context:string[]}[];generation_mode?:AudioStudioGenerationMode;story_modes?:AudioStudioStoryMode[];sources?:AudioStudioSource[];source_context_characters?:number[];model_context_characters?:number[];context_truncated?:boolean[];mp3:string;turns:EpisodeTurn[];timeline:EpisodeChunk[];voice_provider:string;voices:string[];hosts:Record<'A'|'B',string>;duration_seconds:number;duration_status:string;warnings:string[];automatic_target_minutes:number;snapshot_story_ids:string[];ai_voiced:boolean;disclosure_included:boolean;language:string;accent:string}

export function audioStudioRequest(data:NewsResponse,language:string,requestId:string):AudioStudioRequest {
 if(language!=='en')throw new ApiError('Audio Studio currently supports English with Indian-English voices. News reading remains available in your selected language.',422);
 // Freeze the complete ordered source data, including coverage/context links.
 return {request_id:requestId,language:'en',category:data.category,stories:structuredClone(orderedStories(data))};
}
async function json<T>(path:string,init:RequestInit={}):Promise<T> {
 const response=await fetch(ORIGIN+'/api/audio-studio'+path,{...init,headers:{'Content-Type':'application/json',...init.headers},signal:init.signal?AbortSignal.any([init.signal,AbortSignal.timeout(30000)]):AbortSignal.timeout(30000)});
 let value:unknown;
 try{value=await response.json()}catch{throw new ApiError('Audio Studio returned an unreadable response. News results have not changed.',502)}
 if(!response.ok){
  const detail=(value as {detail?:unknown}).detail;
  throw new ApiError(typeof detail==='string'?detail:'Audio Studio could not accept or complete this audio request.',response.status);
 }
 return value as T;
}
export function getAudioStudioCapabilities(signal?:AbortSignal){return json<AudioStudioCapabilities>('/capabilities',{signal})}
function pause(ms:number,signal?:AbortSignal){
 return new Promise<void>((resolve,reject)=>{
  if(signal?.aborted){reject(new DOMException('Aborted','AbortError'));return}
  const abort=()=>{clearTimeout(timer);reject(new DOMException('Aborted','AbortError'))};
  const timer=setTimeout(()=>{signal?.removeEventListener('abort',abort);resolve()},ms);
  signal?.addEventListener('abort',abort,{once:true});
 });
}
export async function generateStudioAudio(data:NewsResponse,language:string,onProgress?:(value:EpisodeProgress)=>void,resumeJobId?:string,signal?:AbortSignal):Promise<AudioStudioEpisodeResult>{
 let jobId=resumeJobId??crypto.randomUUID().replace(/-/g,'');
 let snapshot=audioStudioRequest(data,language,jobId);let invalidResult=false;
 try{
  // The server checks the complete immutable snapshot even when resuming a completed job.
  try {await json('/jobs',{method:'POST',body:JSON.stringify(snapshot),signal});}
  catch(error){
   if(!(error instanceof ApiError)||error.status!==409||!resumeJobId)throw error;
   jobId=crypto.randomUUID().replace(/-/g,'');snapshot=audioStudioRequest(data,language,jobId);
   await json('/jobs',{method:'POST',body:JSON.stringify(snapshot),signal});
  }
  if(resumeJobId&&jobId===resumeJobId){
   const state=await json<EpisodeProgress>('/jobs/'+jobId,{signal});
   if(state.state==='failed'||state.state==='interrupted')await json('/jobs/'+jobId+'/retry',{method:'POST',signal});
  }
  const deadline=Date.now()+4*60*60*1000;let failures=0;
  while(true){
   signal?.throwIfAborted();
   if(Date.now()>deadline)throw new ApiError('Audio is still running. Retry to reconnect to the saved job.',504);
   let state:EpisodeProgress;
   try{state=await json<EpisodeProgress>('/jobs/'+jobId,{signal});failures=0}
   catch(error){
    if(signal?.aborted)throw error;
    if(error instanceof ApiError&&error.status<500)throw error;
    if(++failures>=3)throw new ApiError('Connection to Audio Studio was lost. Retry resumes the saved news snapshot.',503);
    await pause(2000,signal);continue;
   }
   onProgress?.(state);
   if(state.state==='failed'||state.state==='interrupted')throw new ApiError(state.message,state.error_status??503);
   if(state.state==='completed')break;
   await pause(1500,signal);
  }
  const wire=await json<Wire>('/jobs/'+jobId+'/result',{signal});
  const ids=snapshot.stories.map(story=>story.cluster_id);
  const expectedSources=snapshot.stories.map(story=>({cluster_id:story.cluster_id,title:story.title,url:story.link,enriched_context:story.enriched_context??[]}));
  if((wire.snapshot_category!==undefined&&wire.snapshot_category!==snapshot.category)||(wire.snapshot_sources!==undefined&&JSON.stringify(wire.snapshot_sources)!==JSON.stringify(expectedSources))){invalidResult=true;throw new ApiError('Audio belongs to different news content or filters. It was not displayed; generate again for the current stories.',409);}
  if(!wire.mp3||!wire.turns?.length||!wire.timeline?.length||wire.ai_voiced!==true||wire.disclosure_included!==true||wire.language!=='en'||wire.accent!=='en-IN'||JSON.stringify(wire.snapshot_story_ids)!==JSON.stringify(ids)){invalidResult=true;throw new ApiError('Audio Studio returned incomplete audio or a different story snapshot. No result was replaced.',502);}
  const bytes=Uint8Array.from(atob(wire.mp3),character=>character.charCodeAt(0));
  return {generation_mode:wire.generation_mode,story_modes:wire.story_modes,audio:new Blob([bytes],{type:'audio/mpeg'}),turns:wire.turns,timeline:wire.timeline,voice_provider:wire.voice_provider,voices:wire.voices,duration_seconds:wire.duration_seconds,duration_status:wire.duration_status,warnings:wire.warnings??[],hosts:wire.hosts,automatic_target_minutes:wire.automatic_target_minutes,snapshot_story_ids:wire.snapshot_story_ids,sources:wire.sources,source_context_characters:wire.source_context_characters,model_context_characters:wire.model_context_characters,context_truncated:wire.context_truncated};
 }catch(error){if(error instanceof ApiError&&!invalidResult)error.jobId=jobId;throw error}
}
