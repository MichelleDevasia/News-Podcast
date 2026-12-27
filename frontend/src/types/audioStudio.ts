import type {StoryItem,EpisodeResult} from './news';
export interface AudioStudioRequest {request_id:string;language:'en';category:string;stories:StoryItem[]}
export interface AudioStudioCapabilities {engine:'audio_studio';ready:boolean;language:'en';accent:'en-IN';voices?:string[];configured_providers?:string[];conversation_ready?:boolean;summary_fallback_available?:boolean;warnings?:string[];reasons?:string[];quality_verified:false;voice_catalog_verified:false;limitation?:string;automatic_duration_formula:string}
export interface AudioStudioSource {source_name:string;url:string;published_at:string}
export interface AudioStudioEpisodeResult extends EpisodeResult {generation_mode?:AudioStudioGenerationMode;story_modes?:AudioStudioStoryMode[];sources?:AudioStudioSource[];source_context_characters?:number[];model_context_characters?:number[];context_truncated?:boolean[];hosts?:Record<'A'|'B',string>;automatic_target_minutes?:number;snapshot_story_ids?:string[]}

export type AudioStudioGenerationMode = 'conversation'|'mixed'|'summary_reading';
export interface AudioStudioStoryMode {story_id:string;mode:'conversation'|'summary_reading';reason?:string|null}
