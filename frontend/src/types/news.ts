/**
 * TypeScript types for News retrieval and Podcast generation.
 * Maps 1:1 with the FastAPI backend schemas in backend/app/schemas/news.py.
 */

interface Coverage { publisher:string; original_url:string; title:string; countries:string[] }
export interface ArticleItem {
  enriched_context?: string[];
  context_sources?: {url:string;publisher:string;provider:string}[];
  coverage?:Coverage[];
  title: string;
  summary: string;
  link: string;
  country: string;
  source_id: string;
  pub_date: string;
  score: number;
  sentiment: string;
}

export interface MiniArticleItem {
  enriched_context?: string[];
  coverage?:Coverage[];
  title: string;
  link: string;
  source_id: string;
  pub_date: string;
  score: number;
  sentiment: string;
}

export interface SentimentSummary {
  positive: number;
  neutral: number;
  negative: number;
}

export interface NewsResponse {
  diagnostics: { requested_stories?: number; returned_stories?: number; attributions?: string[]; freshness_notice?: string; providers: Record<string, string>; translation_failures: number; excluded: Record<string, number> };
  status: string;
  source: string;
  category: string;
  country: string;
  language: string;
  total_main: number;
  total_mini: number;
  main_articles: ArticleItem[];
  mini_articles: MiniArticleItem[];
  sentiment_summary: SentimentSummary;
}

export interface NewsRequest {
  target_minutes?: number;
  categories?: string[];
  date_window?: "today" | "24h" | "7d" | "30d";
  country: string;
  category: string;
  query?: string;
  max_articles: number;
  language: string;
  strict_country?: boolean;
  strict_category?: boolean;
  auto_translate?: boolean;
}

export interface ArticlePayload {
  enriched_context?: string[];
  title: string;
  summary?: string;
}

export interface MiniArticlePayload {
  enriched_context?: string[];
  title: string;
}

export interface PodcastRequest {
  minutes?: number;
  mode?: "conversation" | "narration";
  category: string;
  language: string;
  accent: string;
  main_articles: ArticlePayload[];
  mini_articles: MiniArticlePayload[];
}
