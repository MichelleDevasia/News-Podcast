/**
 * Reusable API helper for frontend HTTP requests.
 * Uses the Vite '/api' reverse proxy path to reach the backend seamlessly.
 */

import type { OptionsResponse } from '../types/options';
import type { NewsRequest, NewsResponse, PodcastRequest, PipelineMeta, EpisodeProgress, EpisodeResult, SpeechCapabilities } from '../types/news';

export interface HealthResponse {
  status: string;
  service: string;
  version: string;
}

const API_ORIGIN = (import.meta.env.VITE_API_ORIGIN || '').replace(/\/+$/, '');

export class ApiError extends Error {
  jobId?:string;
  pipelineMeta?: PipelineMeta;
  status: number;

  constructor(message: string, status: number, pipelineMeta?: PipelineMeta) {
    super(message);
    this.name = 'ApiError';
    this.status = status;
    this.pipelineMeta = pipelineMeta;
  }
}

/**
 * Checks backend health status from /api/health.
 */
export async function getHealth(): Promise<HealthResponse> {
  const response = await fetch(API_ORIGIN + '/api/health', {
    signal: AbortSignal.timeout(15000),
    headers: {
      'Accept': 'application/json',
    },
  });

  if (!response.ok) {
    throw new ApiError(`Health check failed (${response.status})`, response.status);
  }

  return response.json();
}

/**
 * Fetches available categories, countries, languages, and accents from the backend.
 */
export async function getOptions(): Promise<OptionsResponse> {
  const response = await fetch(API_ORIGIN + '/api/options', {
    signal: AbortSignal.timeout(15000),
    headers: {
      'Accept': 'application/json',
    },
  });

  if (!response.ok) {
    let detailMessage = response.statusText;
    try {
      const errorJson = await response.json();
      detailMessage = Array.isArray(errorJson.detail) ? errorJson.detail.map((item:{msg?:string})=>item.msg || 'Invalid request').join(' ') : typeof errorJson.detail === 'string' ? errorJson.detail : errorJson.detail?.message || detailMessage;
    } catch {
      // Fallback
    }
    throw new ApiError(`Failed to load options: ${detailMessage}`, response.status);
  }

  return response.json();
}

/**
 * Retrieves and filters real news articles from POST /api/news.
 */
export async function fetchNews(request: NewsRequest, signal?: AbortSignal): Promise<NewsResponse> {
  const response = await fetch(API_ORIGIN + '/api/news', {
    signal: signal ? AbortSignal.any([signal,AbortSignal.timeout(180000)]) : AbortSignal.timeout(180000),
    method: 'POST',
    headers: {
      'Content-Type': 'application/json',
      'Accept': 'application/json',
    },
    body: JSON.stringify(request),
  });

  if (!response.ok) {
    let detailMessage = response.statusText;
    let pipelineMeta: PipelineMeta | undefined;
    try {
      const errorJson = await response.json();
      pipelineMeta = errorJson.detail?.pipeline_meta;
      detailMessage = Array.isArray(errorJson.detail) ? errorJson.detail.map((item:{msg?:string})=>item.msg || 'Invalid request').join(' ') : typeof errorJson.detail === 'string' ? errorJson.detail : errorJson.detail?.message || detailMessage;
    } catch {
      // Fallback
    }
    throw new ApiError(`News retrieval failed: ${detailMessage}`, response.status, pipelineMeta);
  }

  return response.json();
}

/**
 * Sends the selected stories to POST /api/episode.
 * Decodes its JSON/base64 MP3 response into a Blob for the existing player.
 */
async function episodeJson(path:string,init:RequestInit={}):Promise<unknown> {
  const response=await fetch(API_ORIGIN+path,{...init,signal:init.signal?AbortSignal.any([init.signal,AbortSignal.timeout(30000)]):AbortSignal.timeout(30000),headers:{'Content-Type':'application/json',...init.headers}});
  const data=await response.json();
  if(!response.ok) {
    const detail=typeof data.detail==='string'?data.detail:Array.isArray(data.detail)?data.detail.map((v:{msg?:string})=>v.msg||'Invalid request').join(' '):response.statusText;
    throw new ApiError('Audio generation failed: '+detail,response.status);
  }
  return data;
}

interface EpisodeWire {mp3:string;turns:EpisodeResult['turns'];timeline?:EpisodeResult['timeline'];voice_provider?:string;voices?:string[];duration_seconds?:number;warnings?:string[];duration_status?:string}
export async function getSpeechCapabilities():Promise<SpeechCapabilities> {
  return await episodeJson('/api/episode/capabilities') as SpeechCapabilities;
}
export async function generatePodcastAudio(request:PodcastRequest,onProgress?:(status:EpisodeProgress)=>void,resumeJobId?:string,signal?:AbortSignal):Promise<EpisodeResult> {
  let wire:EpisodeWire;
  if(request.mode==='narration') {
    // Retain the explicit legacy narration option, separate from two-host conversation.
    const response=await fetch(API_ORIGIN+'/api/episode',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify(request),signal:AbortSignal.timeout(7200000)});
    const data=await response.json();
    if(!response.ok)throw new ApiError(typeof data.detail==='string'?data.detail:'Narration failed',response.status);
    wire=data as EpisodeWire;
  } else {
    let jobId=resumeJobId;
    try {
      let started:{job_id:string};
      if(jobId) {
        const existing=await episodeJson('/api/episode/jobs/'+encodeURIComponent(jobId),{signal}) as EpisodeProgress;
        started=existing.state==='failed'||existing.state==='interrupted'
          ?await episodeJson('/api/episode/jobs/'+encodeURIComponent(jobId)+'/retry',{method:'POST'}) as {job_id:string}
          :{job_id:jobId};
      } else {
        started=await episodeJson('/api/episode/jobs',{method:'POST',body:JSON.stringify(request)}) as {job_id:string};
      }
      jobId=started.job_id;
      const deadline=Date.now()+4*60*60*1000;
      let consecutiveFailures=0;
      while(true) {
        signal?.throwIfAborted();
        if(Date.now()>deadline)throw new ApiError('Generation is still running. Keep the job reference and check again later.',504);
        let status:EpisodeProgress;
        try {
          status=await episodeJson('/api/episode/jobs/'+encodeURIComponent(jobId),{signal}) as EpisodeProgress;
          consecutiveFailures=0;
        } catch(error) {
          if(error instanceof ApiError && error.status<500)throw error;
          if(++consecutiveFailures>=3)throw new ApiError('Connection to generation was lost. Completed work remains on the server; retry to reconnect.',503);
          await new Promise(resolve=>setTimeout(resolve,2000));continue;
        }
        onProgress?.(status);
        if(status.state==='failed'||status.state==='interrupted')throw new ApiError(status.message,status.error_status??503);
        if(status.state==='completed')break;
        await new Promise(resolve=>setTimeout(resolve,1500));
      }
      wire=await episodeJson('/api/episode/jobs/'+encodeURIComponent(jobId)+'/result') as EpisodeWire;
    } catch(error) {
      if(error instanceof ApiError)error.jobId=jobId;
      throw error;
    }
  }
  if(!wire.mp3||!Array.isArray(wire.turns)||!wire.turns.length)throw new ApiError('The episode response is incomplete.',502);
  const bytes=Uint8Array.from(atob(wire.mp3),c=>c.charCodeAt(0));
  return {audio:new Blob([bytes],{type:'audio/mpeg'}),turns:wire.turns,timeline:wire.timeline??[],
    voice_provider:wire.voice_provider??'legacy_narration',voices:wire.voices??[],
    duration_seconds:wire.duration_seconds??0,warnings:wire.warnings??[],duration_status:wire.duration_status??'unmeasured'};
}
