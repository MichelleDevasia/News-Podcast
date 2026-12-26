import type {ArticleItem,NewsResponse,NewsRequest,PodcastRequest,StoryItem,PipelineMeta} from '../types/news';

export function orderedStories(data:NewsResponse):StoryItem[] {
  // Older local fixtures/responses may predate the ordered public contract.
  return data.stories ?? [...data.main_articles,...data.mini_articles];
}
export function storyCards(data:NewsResponse):ArticleItem[] {
  return orderedStories(data).map(story=>({
    ...story,
    summary:'summary' in story ? story.summary : (story.enriched_context?.[0] ?? ''),
    country:'country' in story ? story.country : data.country,
  }));
}
export function episodeRequest(data:NewsResponse,request:NewsRequest,
  accent:string,minutes:number,mode:NonNullable<PodcastRequest['mode']>):PodcastRequest {
  return {
    mode,minutes,target_minutes:minutes,category:data.category,language:request.language,accent,
    // The episode endpoint concatenates main before mini. One ordered payload
    // keeps exact source indices without changing its model or audio implementation.
    main_articles:orderedStories(data).map(story=>({
      title:story.title,summary:'summary' in story ? story.summary : '',
      enriched_context:story.enriched_context,
      match_scope:story.match_scope,match_reason:story.match_reason,url:story.link,headline:story.title,
      cluster_id:story.cluster_id,link:story.link,source_name:story.source_name ?? story.source_id,
      published_at:story.published_at ?? story.pub_date,providers:story.providers,domains:story.domains,
    })),
    mini_articles:[],
  };
}

export function hasProviderFailures(meta:PipelineMeta):boolean {
 return Object.values(meta.providers).some(status=>!['ok','cached','disabled','skipped','skipped_rich_context'].includes(status));
}
