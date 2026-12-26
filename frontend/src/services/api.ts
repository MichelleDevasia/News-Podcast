/**
 * Reusable API helper for frontend HTTP requests.
 * Uses the Vite '/api' reverse proxy path to reach the backend seamlessly.
 */

import type { OptionsResponse } from '../types/options';
import type { NewsRequest, NewsResponse, PodcastRequest, PipelineMeta } from '../types/news';

export interface HealthResponse {
  status: string;
  service: string;
  version: string;
}

const API_ORIGIN = (import.meta.env.VITE_API_ORIGIN || '').replace(/\/+$/, '');

export class ApiError extends Error {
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
export async function generatePodcastAudio(request: PodcastRequest) {
  const response = await fetch(API_ORIGIN + '/api/episode', {
    method: 'POST',
    headers: {
      'Content-Type': 'application/json',
      'Accept': 'application/json',
    },
    body: JSON.stringify(request),
  });

  if (!response.ok) {
    let detailMessage = response.statusText;
    try {
      const errorJson = await response.json();
      detailMessage = Array.isArray(errorJson.detail) ? errorJson.detail.map((item:{msg?:string})=>item.msg || 'Invalid request').join(' ') : typeof errorJson.detail === 'string' ? errorJson.detail : errorJson.detail?.message || detailMessage;
    } catch {
      // Fallback
    }
    throw new ApiError(`Audio generation failed: ${detailMessage}`, response.status);
  }

  const data = await response.json();
  const bytes = Uint8Array.from(atob(data.mp3), c => c.charCodeAt(0));
  return {audio: new Blob([bytes], {type:'audio/mpeg'}), turns: data.turns as {host:string;text:string}[]};
}
