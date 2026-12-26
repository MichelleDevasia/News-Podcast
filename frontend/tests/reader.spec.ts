import {test,expect,type Page} from '@playwright/test';
import {existsSync,readFileSync} from 'node:fs';
import {INDIA_OPTIONS} from './india-options';
import type {NewsResponse,ArticleItem,MatchScope,PipelineMeta} from '../src/types/news';

async function setup(page:Page) {
 await page.route('**/api/health',r=>r.fulfill({json:{status:'healthy'}}));
 await page.route('**/api/options',r=>r.fulfill({json:INDIA_OPTIONS}));
}
function news(count:number,requested=count,failed=false):NewsResponse {
 const scopes:MatchScope[]=['exact','exact','expanded_window','india_fallback','india_top_news_fallback'];
 const titles=['Kerala Aurora chip factory opens','Kochi Nebula software compiler released',
  'Thrissur Vector cloud service expands','Bengaluru Quasar robotics device launched',
  'Jaipur school admission dates announced'];
 const stories:ArticleItem[]=Array.from({length:count},(_,index)=>{
  const scope=scopes[index%scopes.length];
  const title=titles[index%titles.length]+(index>=5?' '+index:'');
  const context=[(title+'. source facts and further details. ').repeat(15)];
  return {title,summary:'Source summary for '+title,link:'https://publisher.example/'+index,
   country:'IN',source_id:'Example Press',pub_date:'2026-12-26T01:00:00Z',score:10-index/10,sentiment:'Neutral',
   cluster_id:'story-'+index,rank:index+1,original_title:title,translated_title:null,
   match_scope:scope,match_reason:scope==='exact'?'Kerala ? Technology ? 48h':scope,
   effective_lookback_days:scope==='expanded_window'?7:2,providers:['exa','newscatcher'],
   domains:['publisher.example'],published_at:'2026-12-26T01:00:00Z',source_name:'Example Press',
   context_characters:context[0].length,enriched_context:context,coverage:[],context_sources:[],translation_status:'not_requested'};
 });
 const counts=(scope:MatchScope)=>stories.filter(s=>s.match_scope===scope).length;
 const meta:PipelineMeta={pipeline:'multi_provider',fill_attempts:[],excluded_count_basis:'validation_attempts',providers:{exa:'ok',newscatcher:'ok',world_news:'ok',gdelt:failed?'failed':'disabled'},
  candidates:{exa:10,newscatcher:25},excluded:{category_mismatch:2},requested_stories:requested,returned_stories:count,
  fill_summary:{requested,returned:count,shortfall:requested-count,exact:counts('exact'),
   expanded_window:counts('expanded_window'),india_fallback:counts('india_fallback'),
   india_top_news_fallback:counts('india_top_news_fallback'),tiers_used:scopes.filter((s,i)=>scopes.indexOf(s)===i&&counts(s)>0)},
  stories:stories.map(s=>({cluster_id:s.cluster_id,rank:s.rank,headline:s.title,url:s.link,
   context_characters:s.context_characters,domains:s.domains,providers:s.providers,score:s.score,
   published_at:s.published_at,source_name:s.source_name,match_scope:s.match_scope,match_reason:s.match_reason,
   effective_lookback_days:s.effective_lookback_days})),
  attributions:['https://worldnewsapi.com'],word_budget:{target_words:1400,intro_words:112,outro_words:112,per_story_words:235},
  cache_policy:{discovery_ttl_seconds:900,enrichment_ttl_seconds:1800,expired_entries_reused:false},
  warnings:count<requested?['Only '+count+' verified stories are currently available.']:[]};
 return {status:count<requested?'partial':'success',source:'mixed',category:'Technology & Software',
  country:'IN',language:'en',total_main:count,total_mini:0,stories,main_articles:stories,mini_articles:[],
  pipeline_meta:meta,diagnostics:{providers:meta.providers,excluded:meta.excluded,translation_failures:0},
  sentiment_summary:{positive:0,negative:0,neutral:count}};
}

test('options expose India, all states/UTs, all categories and the 48h default',async({page})=>{
 await setup(page);
 await page.goto('/');
 await expect(page.locator('#country-select')).toHaveText('India');
 await expect(page.locator('select#country-select')).toHaveCount(0);
 await expect(page.locator('#state-select option')).toHaveCount(37);
 expect(await page.locator('#state-select option').allTextContents()).toEqual(INDIA_OPTIONS.states_uts.map(e=>e.label));
 await expect(page.locator('#state-select')).toHaveValue('');
 await expect(page.getByLabel('Publication window')).toHaveValue('48h');
 await expect(page.locator('#category-select option')).toHaveCount(24);
 await expect(page.getByLabel('Publication window').locator('option')).toHaveCount(7);
});

for(const [language,state] of [['en',''],['ml','KL'],['ta','TN'],['hi','DL'],['kn','KA']]) {
 test('India state, city, date, categories and '+language+' reach the request',async({page})=>{
  await setup(page);
  const requests:Record<string,unknown>[]=[];
  const meta=news(0,5).pipeline_meta;
  await page.route('**/api/news',r=>{
   requests.push(r.request().postDataJSON());
   return r.fulfill({status:404,json:{detail:{message:'No verified articles available',pipeline_meta:meta}}});
  });
  await page.goto('/');
  await page.locator('#state-select').selectOption(state);
  await page.locator('#city-input').fill(' regional focus ');
  await page.locator('#query-input').fill(' source facts ');
  await page.locator('#category-select').selectOption(['Technology & Software','Science & Space Exploration']);
  await page.locator('#lang-select').selectOption(language);
  await page.getByLabel('Target episode length').selectOption('10');
  await page.getByRole('button',{name:'Find my stories'}).click();
  await expect.poll(()=>requests.length).toBe(1);
  expect(requests[0]).toMatchObject({country:'IN',state,city_keyword:'regional focus',query:'source facts',
   categories:['Technology & Software','Science & Space Exploration'],language,
   date_window:'48h',lookback_days:2,max_articles:5,target_minutes:10,region_keywords:[],
   strict_country:true,strict_category:true});
  await expect(page.getByRole('status').filter({hasText:'0 / 5 stories'})).toBeVisible();
  await expect(page.locator('.app-error-banner')).toHaveCount(0);
  await page.getByText('Debug details (pipeline response)',{exact:true}).click();
  await expect(page.locator('details pre')).toContainText('"shortfall": 5');
  await page.getByRole('button',{name:'Retry',exact:true}).click();
  await expect.poll(()=>requests.length).toBe(2);
 });
}

for(const count of [5,10]) {
 test('renders all '+count+' tier-tagged stories and preserves exact episode input',async({page})=>{
  await setup(page);
  const data=news(count);
  await page.route('**/api/news',r=>r.fulfill({json:data}));
  const episodes:Record<string,unknown>[]=[];
  await page.route('**/api/episode',r=>{
   episodes.push(r.request().postDataJSON());
   return r.fulfill({status:503,json:{detail:'Offline test stops before model/audio.'}});
  });
  await page.goto('/');
  await page.locator('#state-select').selectOption('KL');
  await page.locator('#count-range').fill(String(count));
  await page.getByLabel('Target episode length').selectOption('10');
  await page.getByRole('button',{name:'Find my stories'}).click();
  await expect(page.locator('#news-results article')).toHaveCount(count);
  await expect(page.locator('.secondary-list li')).toHaveCount(count-1);
  await expect(page.getByRole('status').filter({hasText:count+' / '+count+' stories'})).toBeVisible();
  await expect(page.locator('#news-results .article-badge').filter({hasText:'Top India fallback'})).toHaveCount(count/5);
  await expect(page.locator('.app-error-banner')).toHaveCount(0);
  await expect(page.locator('.lead-article-headline a')).toHaveAttribute('href',data.stories[0].link);
  const details=page.locator('details').filter({has:page.getByText('Debug details (pipeline response)',{exact:true})});
  await expect(details.locator('pre')).not.toBeVisible();
  await details.locator('summary').click();
  expect(JSON.parse(await details.locator('pre').innerText())).toEqual(data.pipeline_meta);
  await page.locator('.generate-podcast-btn').first().click();
  await expect.poll(()=>episodes.length).toBe(1);
  const request=episodes[0] as {main_articles:{headline:string;url:string;providers:string[];enriched_context:string[];match_scope:string}[];target_minutes:number;minutes:number};
  expect(request.main_articles.map(s=>s.headline)).toEqual(data.stories.map(s=>s.title));
  expect(request.main_articles.map(s=>s.url)).toEqual(data.stories.map(s=>s.link));
  expect(request.main_articles.map(s=>s.enriched_context)).toEqual(data.stories.map(s=>s.enriched_context));
  expect(request.main_articles.map(s=>s.match_scope)).toEqual(data.stories.map(s=>s.match_scope));
  expect(request.main_articles.map(s=>s.providers)).toEqual(data.stories.map(s=>s.providers));
  expect(request.target_minutes).toBe(10);expect(request.minutes).toBe(10);
 });
}

test('only provider failure plus a real shortfall produces the warning banner',async({page})=>{
 await setup(page);
 await page.route('**/api/news',r=>r.fulfill({json:news(3,5,true)}));
 await page.goto('/');
 await page.getByRole('button',{name:'Find my stories'}).click();
 await expect(page.locator('#news-results article')).toHaveCount(3);
 await expect(page.locator('.app-error-banner')).toHaveCount(1);
 await expect(page.getByRole('status').filter({hasText:'3 / 5 stories'})).toBeVisible();
});

test('initial category navigation uses India, All India, 48h and five minutes',async({page})=>{
 await setup(page);
 const requests:Record<string,unknown>[]=[];
 await page.route('**/api/news',r=>{requests.push(r.request().postDataJSON());return r.fulfill({json:news(5)})});
 await page.goto('/');
 await page.getByRole('navigation',{name:'Editorial News Sections'}).getByRole('button',{name:'Technology',exact:true}).click();
 await expect.poll(()=>requests.length).toBe(1);
 expect(requests[0]).toMatchObject({country:'IN',state:'',city_keyword:'',date_window:'48h',
  lookback_days:2,target_minutes:5,max_articles:5,strict_country:true,strict_category:true});
});

test('existing Chrome player decodes, seeks, changes speed/volume and downloads MP3',async({page})=>{
 test.skip(!existsSync('tests/fixtures/spoken.mp3'),'Optional local speech fixture is absent.');
 await setup(page);
 await page.route('**/api/news',r=>r.fulfill({json:news(1)}));
 await page.route('**/api/episode',r=>r.fulfill({json:{mp3:readFileSync('tests/fixtures/spoken.mp3').toString('base64'),
  turns:[{host:'A',text:'This is the local playback test.'}]}}));
 await page.goto('/');
 await page.locator('#count-range').fill('1');
 await page.getByRole('button',{name:'Find my stories'}).click();
 await page.locator('.generate-podcast-btn').first().click();
 const player=page.locator('#podcast-player audio');
 await expect.poll(()=>player.evaluate((a:HTMLAudioElement)=>a.duration)).toBeGreaterThan(1);
 await page.getByRole('button',{name:'Play podcast'}).click();
 await expect.poll(()=>player.evaluate((a:HTMLAudioElement)=>a.currentTime)).toBeGreaterThan(0);
 await page.getByRole('button',{name:'Pause podcast'}).click();
 await page.getByLabel('Speed').selectOption('1.5');
 await page.getByLabel('Volume slider').fill('0.5');
 await page.getByLabel('Audio progress slider').fill('1');
 expect(await player.evaluate((a:HTMLAudioElement)=>a.playbackRate)).toBe(1.5);
 expect(await player.evaluate((a:HTMLAudioElement)=>a.volume)).toBe(0.5);
 const download=page.waitForEvent('download');
 await page.locator('[download]').click();
 expect((await download).suggestedFilename()).toMatch(/\.mp3$/);
});
