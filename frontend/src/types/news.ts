import type {DateWindowCode,IndianLanguage} from "./options";
export type MatchScope = "exact"|"expanded_window"|"india_fallback"|"india_top_news_fallback";
export interface WordBudget {target_words:number;intro_words:number;outro_words:number;per_story_words:number}
export interface FillSummary {requested:number;returned:number;shortfall:number;exact:number;expanded_window:number;india_fallback:number;india_top_news_fallback:number;tiers_used:MatchScope[]}
/** Shared public contracts. Pipeline metadata contains no transport diagnostics. */
export interface Coverage {
  match_scope?:MatchScope;match_reason?:string;
  publisher: string;
  original_url: string;
  title: string;
  countries: string[];
  url?: string;
  summary?: string;
  published?: string;
  provider?: string;
  providers?: string[];
  geo_match?: string;
  geography_confidence?: string;
}
export interface ContextSource {
  url:string; publisher:string; provider:string; publication_date_status?:string;
}
export interface StoryMetadata {
  match_scope:MatchScope;match_reason:string;effective_lookback_days:number;
  cluster_id:string;
  rank:number;
  original_title:string;
  translated_title:string|null;
  providers:string[];
  domains:string[];
  published_at:string;
  source_name:string;
  context_characters:number;
  enriched_context:string[];
  context_sources:ContextSource[];
  coverage:Coverage[];
  translation_status:string;
}
export interface ArticleItem extends StoryMetadata {
  title:string; summary:string; link:string; country:string; source_id:string;
  pub_date:string; score:number; sentiment:string;
}
export interface MiniArticleItem extends StoryMetadata {
  title:string; link:string; source_id:string; pub_date:string; score:number; sentiment:string;
}
export type StoryItem = ArticleItem | MiniArticleItem;
export interface PipelineStoryMeta {
  match_scope:MatchScope;match_reason:string;effective_lookback_days:number;
  cluster_id:string; rank:number; headline:string; url:string; context_characters:number;
  domains:string[]; providers:string[]; score:number; published_at:string; source_name:string;
}
export interface FillAttempt {scope:MatchScope;state:string;category:string;lookback_days:number;retrieved_pool:number;eligible:number;added:number;network_discovery:boolean;discovery_attempted:boolean;excluded:Record<string,number>}
export interface PipelineMeta {
  fill_attempts:FillAttempt[];excluded_count_basis:"validation_attempts";
  fill_summary:FillSummary;
  pipeline:'multi_provider';
  providers:Record<string,string>;
  candidates:Record<string,number>;
  excluded:Record<string,number>;
  requested_stories:number;
  returned_stories:number;
  stories:PipelineStoryMeta[];
  attributions:string[];
  word_budget:WordBudget;
  cache_policy:{discovery_ttl_seconds:number;enrichment_ttl_seconds:number;expired_entries_reused:boolean};
  warnings:string[];
}
export interface SentimentSummary {positive:number;neutral:number;negative:number}
export interface NewsResponse {
  diagnostics:{
    requested_stories?:number;returned_stories?:number;attributions?:string[];freshness_notice?:string;
    providers:Record<string,string>;translation_failures:number;excluded:Record<string,number>;
    candidates?:Record<string,number>;word_budget?:WordBudget;
    fill_summary?:FillSummary;fill_attempts?:FillAttempt[];
    selected_by_provider?:Record<string,number>;quotas_remaining?:Record<string,number|null>;
  };
  pipeline_meta:PipelineMeta;
  stories:StoryItem[];
  status:string;source:string;category:string;country:"IN";language:IndianLanguage;
  total_main:number;total_mini:number;main_articles:ArticleItem[];mini_articles:MiniArticleItem[];
  sentiment_summary:SentimentSummary;
}
export interface NewsRequest {
  country:"IN";state?:string;city_keyword?:string;category:string;categories?:string[];region_keywords?:string[];
  date_window?:DateWindowCode;lookback_days?:number;query?:string;
  max_articles:number;target_minutes?:number;language:IndianLanguage;
  strict_country?:true;strict_category?:true;auto_translate?:boolean;
}
export interface StoryIdentity {
  match_scope?:MatchScope;match_reason?:string;url?:string;headline?:string;
  cluster_id?:string;link?:string;source_name?:string;published_at?:string;
  providers?:string[];domains?:string[];
}
export interface ArticlePayload extends StoryIdentity {enriched_context?:string[];title:string;summary?:string}
export interface MiniArticlePayload extends StoryIdentity {enriched_context?:string[];title:string}
export interface PodcastRequest {
  target_minutes?:number;minutes?:number;mode?:'conversation'|'narration';
  category:string;language:string;accent:string;
  main_articles:ArticlePayload[];mini_articles:MiniArticlePayload[];
}
export interface EpisodeTurn {host:'A'|'B';text:string;sources?:number[]}
export interface EpisodeChunk {host:'A'|'B';text:string;turn_index:number;start:number;end:number}
export interface EpisodeProgress {elapsed_seconds?:number;stage_elapsed_seconds?:number;heartbeat_at?:string;attempt?:number;job_id:string;state:'running'|'completed'|'failed'|'interrupted';stage:string;message:string;completed?:number;total?:number;error_status?:number}
export interface EpisodeResult {audio:Blob;turns:EpisodeTurn[];timeline:EpisodeChunk[];voice_provider:string;voices:string[];duration_seconds:number;warnings:string[];duration_status:string}
export interface SpeechCapabilities {neural_available:boolean;desktop_available:boolean;desktop_voices:string[];ffmpeg_available:boolean;languages:Record<string,{name:string;candidate_voices:string[];available:boolean;accents:string[];quality_verified:boolean}>;limitation:string;durations:number[]}
