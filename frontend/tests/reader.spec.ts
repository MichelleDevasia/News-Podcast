import {test,expect,type Page} from '@playwright/test';
import {existsSync,readFileSync} from 'node:fs';
import {INDIA_OPTIONS} from './india-options';
import type {NewsResponse,ArticleItem,MatchScope,PipelineMeta} from '../src/types/news';

async function setup(page:Page) {
 await page.route('**/api/audio-studio/capabilities',r=>r.fulfill({json:{ready:true,engine:'audio_studio',language:'en',accent:'en-IN',voices:['en-IN-NeerjaNeural','en-IN-PrabhatNeural'],configured_providers:['groq'],quality_verified:false,voice_catalog_verified:false,automatic_duration_formula:'0.75 + 1.5 * story_count'}}));
 await page.route('**/api/health',r=>r.fulfill({json:{status:'healthy'}}));
 await page.route('**/api/options',r=>r.fulfill({json:INDIA_OPTIONS}));
 await page.route('**/api/episode/capabilities',r=>r.fulfill({json:{neural_available:false,desktop_available:true,desktop_voices:['David','Zira'],ffmpeg_available:true,languages:{en:{name:'English',available:true,accents:['com'],candidate_voices:['David','Zira'],quality_verified:false}},limitation:'Test fixture',durations:[5,10,15,20,30]}}));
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
 await page.goto('/#studio');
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
  await page.goto('/#studio');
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
  await expect(page.getByTestId('briefing-details')).not.toHaveAttribute('open','');
  await page.getByTestId('briefing-details').locator(':scope > summary').click();
  await expect(page.getByRole('status').filter({hasText:'0 / 5 stories'})).toBeVisible();
  await expect(page.locator('.app-error-banner')).toHaveCount(0);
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
  await page.route('**/api/audio-studio/jobs',r=>{
   episodes.push(r.request().postDataJSON());
   return r.fulfill({status:503,json:{detail:'Offline test stops before model/audio.'}});
  });
  await page.goto('/#studio');
  await page.locator('#state-select').selectOption('KL');
  await page.locator('#count-range').fill(String(count));
  await page.getByLabel('Target episode length').selectOption('10');
  await page.getByRole('button',{name:'Find my stories'}).click();
  await expect(page.locator('#news-results article')).toHaveCount(count);
  await expect(page.locator('.secondary-list li')).toHaveCount(count-1);
  await expect(page.getByRole('status').filter({hasText:count+' / '+count+' stories'})).not.toBeVisible();
  await expect(page.locator('#news-results .article-badge').filter({hasText:'Top India fallback'})).toHaveCount(count/5);
  await expect(page.locator('.app-error-banner')).toHaveCount(0);
  await expect(page.locator('.lead-article-headline a')).toHaveAttribute('href',data.stories[0].link);
  const details=page.getByTestId('briefing-details');
  await expect(details.locator('pre')).not.toBeVisible();
  await details.locator(':scope > summary').click();
  await expect(page.getByRole('status').filter({hasText:count+' / '+count+' stories'})).toBeVisible();
  expect(JSON.parse(await details.locator('pre').innerText())).toEqual(data.pipeline_meta);
  await page.locator('.generate-podcast-btn').first().click();
  await expect.poll(()=>episodes.length).toBe(1);
  const request=episodes[0] as {stories:ArticleItem[];language:string;category:string;request_id:string};
  expect(request.stories).toEqual(data.stories);
  expect(request.language).toBe('en');expect(request.category).toBe(data.category);
  expect(request.request_id).toMatch(/^[0-9a-f]{32}$/);
  expect(request).not.toHaveProperty('minutes');expect(request).not.toHaveProperty('target_minutes');expect(request).not.toHaveProperty('accent');
  await expect(page.getByTestId('audio-auto-duration')).toContainText((.75+1.5*count).toFixed(2)+' minutes');
 });
}

test('only provider failure plus a real shortfall produces the warning banner',async({page})=>{
 await setup(page);
 await page.route('**/api/news',r=>r.fulfill({json:news(3,5,true)}));
 await page.goto('/#studio');
 await page.getByRole('button',{name:'Find my stories'}).click();
 await expect(page.locator('#news-results article')).toHaveCount(3);
 await expect(page.locator('.app-error-banner')).toHaveCount(1);
 await expect(page.getByRole('status').filter({hasText:'3 / 5 stories'})).not.toBeVisible();
 await page.getByTestId('briefing-details').locator(':scope > summary').click();
 await expect(page.getByRole('status').filter({hasText:'3 / 5 stories'})).toBeVisible();
});

test('initial category navigation uses India, All India, 48h and five minutes',async({page})=>{
 await setup(page);
 const requests:Record<string,unknown>[]=[];
 await page.route('**/api/news',r=>{requests.push(r.request().postDataJSON());return r.fulfill({json:news(5)})});
 await page.goto('/#studio');
 await page.getByRole('navigation',{name:'Editorial News Sections'}).getByRole('button',{name:'Technology',exact:true}).click();
 await expect.poll(()=>requests.length).toBe(1);
 expect(requests[0]).toMatchObject({country:'IN',state:'',city_keyword:'',date_window:'48h',
  lookback_days:2,target_minutes:5,max_articles:5,strict_country:true,strict_category:true});
});

test('existing Chrome player decodes, seeks, changes speed/volume and downloads MP3',async({page})=>{
 test.skip(!existsSync('tests/fixtures/spoken.mp3'),'Optional local speech fixture is absent.');
 await setup(page);
 await page.route('**/api/news',r=>r.fulfill({json:news(1)}));
 await page.route('**/api/audio-studio/jobs',r=>r.fulfill({status:202,json:{job_id:r.request().postDataJSON().request_id}}));
 await page.route('**/api/audio-studio/jobs/*',r=>r.fulfill({json:{job_id:r.request().url().split('/').pop(),state:'completed',stage:'completed',message:'Ready'}}));
 await page.route('**/api/audio-studio/jobs/*/result',r=>r.fulfill({json:{mp3:readFileSync('tests/fixtures/spoken.mp3').toString('base64'),
  turns:[{host:'A',text:'This is the local playback test.'}],timeline:[{host:'A',text:'This is the local playback test.',turn_index:0,start:0,end:10}],
  generation_mode:'summary_reading',story_modes:[{story_id:'story-0',mode:'summary_reading',reason:'fact_validation'}],warnings:['Story 1: Summary reading fallback.'],
  ai_voiced:true,disclosure_included:true,language:'en',accent:'en-IN',snapshot_story_ids:['story-0'],hosts:{A:'Ananya',B:'Karthik'},voices:['en-IN-NeerjaNeural','en-IN-PrabhatNeural'],voice_provider:'edge',duration_seconds:10,duration_status:'shorter',automatic_target_minutes:2.25}}));
 await page.goto('/#studio');
 await page.locator('#count-range').fill('1');
 await page.getByRole('button',{name:'Find my stories'}).click();
 await page.locator('.generate-podcast-btn').first().click();
 await expect(page.getByText('Story 1: Summary reading fallback.',{exact:true})).not.toBeVisible();
 await page.getByTestId('briefing-details').locator(':scope > summary').click();
 await expect(page.getByText('Story 1: Summary reading fallback.',{exact:true})).toBeVisible();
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

test('job progress, measured transcript timing and failed regeneration preserve the last episode',async({page})=>{
 test.skip(!existsSync('tests/fixtures/spoken.mp3'),'Local speech fixture absent');
 await setup(page);
 await page.route('**/api/news',r=>r.fulfill({json:news(1)}));
 let generation=0,reads=0,resumed=false;const jobs=new Map<string,number>();
 await page.route('**/api/audio-studio/jobs',r=>{
  const id=r.request().postDataJSON().request_id;if(!jobs.has(id)){generation++;reads=0;jobs.set(id,generation);}
  return r.fulfill({status:202,json:{job_id:id}});
 });
 await page.route('**/api/audio-studio/jobs/*/retry',r=>{
  resumed=true;return r.fulfill({status:202,json:{job_id:r.request().url().split('/').at(-2)}});
 });
 await page.route('**/api/audio-studio/jobs/*',r=>{
  reads++;const id=r.request().url().split('/').pop()!;const attempt=jobs.get(id)??1;
  return r.fulfill({json:{job_id:id,state:attempt===2&&!resumed?'failed':reads===1?'running':'completed',
   elapsed_seconds:602,stage_elapsed_seconds:43,heartbeat_at:'2026-12-26T13:00:00Z',stage:'generating_audio',message:attempt===2&&!resumed?'Speech stopped; completed chunks retained':'Speech chunks 1 / 4'}});
 });
 await page.route('**/api/audio-studio/jobs/*/result',r=>r.fulfill({json:{
  mp3:readFileSync('tests/fixtures/spoken.mp3').toString('base64'),voice_provider:'edge',voices:['en-IN-NeerjaNeural','en-IN-PrabhatNeural'],duration_seconds:10,
  warnings:['This episode is shorter than its automatic estimate.'],duration_status:'shorter',ai_voiced:true,disclosure_included:true,language:'en',accent:'en-IN',snapshot_story_ids:['story-0'],hosts:{A:'Ananya',B:'Karthik'},automatic_target_minutes:2.25,sources:[{source_name:'Fixture Press',url:'https://fixture.example/source',published_at:'2026-12-26'}],
  turns:[{host:'A',text:resumed?'Regenerated discussion.':'The first host introduces the story.'},{host:'B',text:'The second host explains the report.'}],
  timeline:[{host:'A',text:'Introduction',turn_index:0,start:0,end:.5},{host:'B',text:'Explanation',turn_index:1,start:.5,end:10}]
 }}));
 await page.goto('/#studio');
 await page.getByRole('button',{name:'Find my stories'}).click();
 await page.locator('.generate-podcast-btn').first().click();
 await expect(page.getByTestId('briefing-details')).not.toHaveAttribute('open','');
 await page.getByTestId('briefing-details').locator(':scope > summary').click();
 await expect(page.getByRole('status').filter({hasText:'Speech chunks 1 / 4'})).toBeVisible();
 await expect(page.getByRole('status').filter({hasText:'Elapsed 10:02'})).toBeVisible();
 await expect(page.getByRole('status').filter({hasText:'This step 0:43'})).toBeVisible();
 const player=page.locator('#podcast-player audio');
 await expect(player).toHaveCount(1);
 await page.getByText('Episode transcript',{exact:true}).click();
 await page.getByLabel('Audio progress slider').fill('1');
 await expect(page.locator('details p[aria-current="true"]')).toContainText('Host B');
 await expect(page.locator('.episode-transcript a').filter({hasText:'Fixture Press'})).toHaveAttribute('href','https://fixture.example/source');
 const previousSource=await player.getAttribute('src');
 await page.getByRole('button',{name:'Dispatch home'}).click();
 await expect(page.locator('.dispatch-landing')).toBeVisible();
 await page.getByRole('button',{name:'Enter briefing studio'}).click();
 expect(await player.getAttribute('src')).toBe(previousSource);
 await expect(page.getByText('Episode transcript',{exact:true})).toBeVisible();
 await page.locator('.generate-podcast-btn').first().click();
 await expect(page.getByRole('alert')).toContainText('Audio could not be completed');
 await expect(page.getByTestId('briefing-details')).toContainText('Speech stopped');
 expect(await player.getAttribute('src')).toBe(previousSource);
 await page.getByRole('button',{name:'Retry Generation'}).click();
 await expect(page.getByText('Regenerated discussion.',{exact:false})).toBeVisible();
 await expect(page.getByRole('button',{name:'Listen to alternate version 1'})).toBeVisible();
});


test('interactive map and state selector stay in sync without fetching news',async({page})=>{
 await setup(page);let requests=0;
 await page.route('**/api/news',r=>{requests++;return r.fulfill({json:news(5)})});
 await page.goto('/#studio');
 await expect(page.locator('[data-map-code]')).toHaveCount(36);
 for(const state of INDIA_OPTIONS.states_uts.filter(s=>s.code)){
  await expect(page.locator('[data-map-code="'+state.code+'"]')).toHaveAttribute('aria-label','Select '+state.label);
 }
 await page.locator('#city-input').fill('old city');
 await page.locator('[data-map-code="KL"]').click();
 await expect(page.locator('#state-select')).toHaveValue('KL');
 await expect(page.locator('#city-input')).toHaveValue('');
 await expect(page.locator('[data-map-code="KL"]')).toHaveAttribute('aria-pressed','true');
 await page.locator('#state-select').selectOption('KA');
 await expect(page.locator('[data-map-code="KA"]')).toHaveAttribute('aria-pressed','true');
 await page.locator('[data-map-code="TG"]').focus();await page.keyboard.press('Enter');
 await expect(page.locator('#state-select')).toHaveValue('TG');
 await page.locator('[data-map-code="DH"]').focus();await page.keyboard.press('Space');
 await expect(page.locator('#state-select')).toHaveValue('DH');
 expect(requests).toBe(0);
 await page.getByRole('button',{name:'Zoom in map'}).click();
 await expect(page.getByRole('button',{name:'Zoom out map'})).toBeEnabled();
 await page.getByRole('button',{name:'Reset map view'}).click();
 await expect(page.getByRole('button',{name:'Zoom out map'})).toBeDisabled();
 await page.getByRole('button',{name:'All India',exact:true}).click();
 await expect(page.locator('#state-select')).toHaveValue('');
 await page.locator('[data-map-code="TN"]').click();
 await page.getByRole('button',{name:'Find my stories'}).click();
 await expect.poll(()=>requests).toBe(1);
 await page.getByRole('button',{name:'New briefing',exact:true}).click();
 await expect(page.locator('#state-select')).toHaveValue('TN');
});

test('both themes persist and map remains usable on a narrow screen',async({page})=>{
 await setup(page);const errors:string[]=[];page.on('pageerror',e=>errors.push(e.message));
 await page.goto('/#studio');
 const initial=await page.locator('html').getAttribute('data-theme');
 await page.getByRole('button',{name:/Switch to .* theme/}).click();
 const changed=initial==='dark'?'light':'dark';
 await expect(page.locator('html')).toHaveAttribute('data-theme',changed);
 await page.reload();await expect(page.locator('html')).toHaveAttribute('data-theme',changed);
 await page.setViewportSize({width:390,height:844});
 await expect(page.locator('#india-map')).toBeVisible();
 expect(await page.evaluate(()=>document.documentElement.scrollWidth<=innerWidth)).toBe(true);
 await page.getByRole('button',{name:'Choose Lakshadweep',exact:true}).click();
 await expect(page.locator('#state-select')).toHaveValue('LD');
 expect(errors).toEqual([]);
});


test('audio cannot refetch news and preserves coverage, rich context and form budgets',async({page})=>{
 await setup(page);const data=news(5);data.stories[0].coverage=[{publisher:'Second publisher',original_url:'https://second.example/report',title:'Related report',countries:['in']}];
 data.stories[0].context_sources=[{publisher:'Third publisher',url:'https://third.example/report',provider:'tavily'}];
 let newsCalls=0;let audioPayload:unknown;let oldAudioCalls=0;
 await page.route('**/api/news',r=>{newsCalls++;expect(r.request().postDataJSON().target_minutes).toBe(10);return r.fulfill({json:data})});
 await page.route('**/api/episode/**',r=>{oldAudioCalls++;return r.abort()});
 await page.route('**/api/audio-studio/jobs',r=>{audioPayload=r.request().postDataJSON();return r.fulfill({status:503,json:{detail:'Fixture provider failure'}})});
 await page.goto('/#studio');await page.getByLabel('Target episode length').selectOption('10');await page.getByRole('button',{name:'Find my stories'}).click();
 await page.locator('.generate-podcast-btn').first().click();await expect(page.getByRole('alert')).toContainText('Audio could not be completed');
 await page.getByTestId('briefing-details').locator(':scope > summary').click();
 await expect(page.getByTestId('briefing-details')).toContainText('Fixture provider failure');
 expect((audioPayload as {stories:ArticleItem[]}).stories).toEqual(data.stories);expect(newsCalls).toBe(1);expect(oldAudioCalls).toBe(0);
 await expect(page.locator('#news-results article')).toHaveCount(5);
});

test('non-English news remains readable while Audio Studio refuses silent English substitution',async({page})=>{
 await setup(page);let audioCalls=0;await page.route('**/api/news',r=>r.fulfill({json:news(5)}));
 await page.route('**/api/audio-studio/jobs',r=>{audioCalls++;return r.abort()});
 await page.goto('/#studio');await page.locator('#lang-select').selectOption('ml');await page.getByRole('button',{name:'Find my stories'}).click();
 await expect(page.locator('#news-results article')).toHaveCount(5);await expect(page.locator('.generate-podcast-btn').first()).toBeDisabled();
 await page.getByTestId('briefing-details').locator(':scope > summary').click();
 await expect(page.getByRole('note').filter({hasText:'no English substitution'})).toBeVisible();expect(audioCalls).toBe(0);
});

test('missing Audio Studio setup does not disable news exploration',async({page})=>{
 await setup(page);await page.route('**/api/audio-studio/capabilities',r=>r.fulfill({json:{ready:false,reasons:['Configure a free provider.'],engine:'audio_studio',language:'en',accent:'en-IN'}}));
 let newsCalls=0;await page.route('**/api/news',r=>{newsCalls++;return r.fulfill({json:news(5)})});
 await page.goto('/#studio');await page.getByRole('button',{name:'Find my stories'}).click();
 await expect(page.locator('#news-results article')).toHaveCount(5);await expect(page.locator('.generate-podcast-btn').first()).toBeDisabled();
 expect(newsCalls).toBe(1);await page.getByTestId('briefing-details').locator(':scope > summary').click();await expect(page.getByRole('note').filter({hasText:'Configure a free provider.'})).toBeVisible();
});


test('mismatched completed audio is rejected without changing displayed news',async({page})=>{
 await setup(page);let newsCalls=0;
 await page.route('**/api/news',r=>{newsCalls++;return r.fulfill({json:news(1)})});
 await page.route('**/api/audio-studio/jobs',r=>r.fulfill({status:202,json:{job_id:r.request().postDataJSON().request_id}}));
 await page.route('**/api/audio-studio/jobs/*',r=>r.fulfill({json:{state:'completed',stage:'completed',message:'Ready'}}));
 await page.route('**/api/audio-studio/jobs/*/result',r=>r.fulfill({json:{mp3:'ZmFrZQ==',turns:[{host:'A',text:'Different story'}],timeline:[{turn_index:0,start:0,end:1}],snapshot_story_ids:['wrong-story'],ai_voiced:true,disclosure_included:true,language:'en',accent:'en-IN'}}));
 await page.goto('/#studio');await page.getByRole('button',{name:'Find my stories'}).click();await page.locator('.generate-podcast-btn').first().click();
 await expect(page.getByRole('alert')).toContainText('Audio could not be completed');
 await page.getByTestId('briefing-details').locator(':scope > summary').click();
 await expect(page.getByTestId('briefing-details')).toContainText('different story snapshot');await expect(page.locator('#podcast-player audio')).toHaveCount(0);
 await expect(page.locator('#news-results article')).toHaveCount(1);expect(newsCalls).toBe(1);
});


test('edited state/category blocks old audio until the new search is submitted',async({page})=>{
 await setup(page);let searches=0;const audio:Record<string,unknown>[]=[];
 await page.route('**/api/news',r=>{searches++;const body=r.request().postDataJSON();const data=news(5);data.category=body.category;return r.fulfill({json:data});});
 await page.route('**/api/audio-studio/jobs',r=>{audio.push(r.request().postDataJSON());return r.fulfill({status:503,json:{detail:'Fixture stops after verifying current input.'}});});
 await page.goto('/#studio');await page.getByRole('button',{name:'Find my stories'}).click();
 await expect(page.locator('.generate-podcast-btn').first()).toBeEnabled();
 await page.getByRole('button',{name:'New briefing',exact:true}).click();
 await page.locator('#state-select').selectOption('KL');await page.locator('#category-select').selectOption(['Health & Medicine']);
 await expect(page.locator('.generate-podcast-btn').first()).toBeDisabled();
 expect(searches).toBe(1);expect(audio).toHaveLength(0);
 await page.getByRole('button',{name:'Find my stories'}).click();
 await expect(page.locator('.generate-podcast-btn').first()).toBeEnabled();
 await page.locator('.generate-podcast-btn').first().click();await expect.poll(()=>audio.length).toBe(1);
 expect(audio[0]?.category).toBe('Health & Medicine');expect(searches).toBe(2);
});

test('resuming an old snapshot validates it and creates a fresh job on conflict',async({page})=>{
 await setup(page);const posted:Record<string,unknown>[]=[];
 await page.route('**/api/audio-studio/jobs',r=>{posted.push(r.request().postDataJSON());return r.fulfill({status:posted.length===1?409:503,json:{detail:'Fixture snapshot mismatch or stop.'}});});
 await page.goto('/#studio');const data=news(5);data.category='Health & Medicine';
 await page.evaluate(async(data)=>{
  // @ts-expect-error Runtime Vite module import is used only by this browser regression.
  const client=await import('/src/services/audioStudio.ts');
  try{await client.generateStudioAudio(data,'en',undefined,'a'.repeat(32));}catch{/* Fixture ends after create. */}
 },data);
 expect(posted).toHaveLength(2);expect(posted[0]?.request_id).toBe('a'.repeat(32));expect(posted[1]?.request_id).not.toBe('a'.repeat(32));
 expect(posted[1]?.category).toBe('Health & Medicine');expect(posted[1]?.stories).toEqual(data.stories);
});


test('briefing details start closed, open by keyboard and never start audio',async({page})=>{
 await setup(page);let audioCalls=0;
 await page.route('**/api/news',r=>r.fulfill({json:news(5)}));
 await page.route('**/api/audio-studio/jobs',r=>{audioCalls++;return r.abort();});
 await page.goto('/#studio');await page.getByRole('button',{name:'Find my stories'}).click();
 const details=page.getByTestId('briefing-details');const summary=details.locator(':scope > summary');
 await expect(details).not.toHaveAttribute('open','');
 await expect(details.locator('pre')).not.toBeVisible();
 await expect(page.getByRole('button',{name:'Check Audio Studio'})).not.toBeVisible();
 await expect(page.getByTestId('audio-auto-duration')).not.toBeVisible();
 await expect(page.locator('.generate-podcast-btn').first()).toBeVisible();
 await summary.focus();await summary.press('Enter');
 await expect(details.locator('pre')).toBeVisible();
 await expect(page.getByRole('button',{name:'Check Audio Studio'})).toBeVisible();
 await expect(page.getByTestId('audio-auto-duration')).toBeVisible();
 await summary.press('Space');await expect(details.locator('pre')).not.toBeVisible();
 expect(audioCalls).toBe(0);
});
