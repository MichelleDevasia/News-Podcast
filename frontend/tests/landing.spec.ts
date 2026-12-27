import {test,expect,type Page} from '@playwright/test';
import {INDIA_OPTIONS} from './india-options';
async function setup(page:Page){
 await page.route('**/api/audio-studio/capabilities',r=>r.fulfill({json:{ready:true,engine:'audio_studio',language:'en',accent:'en-IN',quality_verified:false,voice_catalog_verified:false,automatic_duration_formula:'0.75 + 1.5 * story_count'}}));
 await page.route('**/api/options',r=>r.fulfill({json:INDIA_OPTIONS}));
 await page.route('**/api/health',r=>r.fulfill({json:{status:'healthy'}}));
 await page.route('**/api/episode/capabilities',r=>r.fulfill({json:{languages:{},durations:[5,10,15,20,30]}}));
}
test('Dispatch cover branding, keyboard entry and history preserve studio preferences',async({page})=>{
 await setup(page);let calls=0;const errors:string[]=[];page.on('pageerror',e=>errors.push(e.message));
 await page.route('**/api/news',r=>{calls++;return r.fulfill({status:503,json:{detail:'Not called from cover'}})});
 await page.goto('/');
 await expect(page).toHaveTitle('Dispatch | India, in conversation');
 await expect(page.locator('link[rel="icon"]')).toHaveAttribute('href','/favicon.svg?v=dispatch');
 await expect(page.locator('.dispatch-landing h1')).toHaveText("India's stories.Your dailyDispatch.");
 await expect(page.locator('.dispatch-cover-map')).toBeVisible();
 await expect(page.locator('.page-wrapper')).toBeHidden();
 await expect(page.locator('.dispatch-marquee-group').first().locator(':scope > span')).toHaveCount(7);
 await page.getByRole('button',{name:'Pause channel marquee'}).click();
 await expect(page.locator('.dispatch-marquee-track')).toHaveCSS('animation-play-state','paused');
 await page.getByRole('button',{name:'Resume channel marquee'}).click();
 await page.getByRole('button',{name:'Enter briefing studio'}).focus();await page.keyboard.press('Enter');
 await expect(page).toHaveURL(/#studio$/);
 await expect(page.locator('#state-select')).toBeVisible();
 await page.locator('#state-select').selectOption('KL');await page.locator('#query-input').fill('science policy');
 await page.goBack();await expect(page.locator('.dispatch-landing')).toBeVisible();
 await page.goForward();await expect(page.locator('#state-select')).toHaveValue('KL');
 await expect(page.locator('#query-input')).toHaveValue('science policy');
 await page.getByRole('button',{name:'Dispatch home'}).click();
 await expect(page.locator('.dispatch-landing')).toBeVisible();
 await page.getByRole('button',{name:'Open studio',exact:true}).click();
 await expect(page.locator('#state-select')).toHaveValue('KL');
 expect(calls).toBe(0);expect(errors).toEqual([]);
});
test('deliberate left swipe enters studio, vertical gestures do not',async({page})=>{
 await setup(page);await page.setViewportSize({width:390,height:844});await page.goto('/');
 const target=page.locator('.dispatch-cover-copy h1');
 await target.dispatchEvent('pointerdown',{pointerId:1,isPrimary:true,button:0,clientX:300,clientY:300});
 await target.dispatchEvent('pointerup',{pointerId:1,isPrimary:true,button:0,clientX:285,clientY:120});
 await expect(page.locator('.dispatch-landing')).toBeVisible();
 expect(await page.evaluate(()=>document.documentElement.scrollWidth<=innerWidth)).toBe(true);
 await target.dispatchEvent('pointerdown',{pointerId:2,isPrimary:true,button:0,clientX:300,clientY:300});
 await target.dispatchEvent('pointerup',{pointerId:2,isPrimary:true,button:0,clientX:110,clientY:315});
 await expect(page).toHaveURL(/#studio$/);await expect(page.locator('#state-select')).toBeVisible();
});
test('cover themes persist and reduced motion disables ticker animation',async({page})=>{
 await setup(page);await page.emulateMedia({reducedMotion:'reduce'});await page.goto('/');
 await expect(page.locator('.dispatch-marquee-track')).toHaveCSS('animation-name','none');
 const old=await page.locator('html').getAttribute('data-theme');
 await page.getByRole('button',{name:/Switch to .* theme/}).click();
 const selected=old==='dark'?'light':'dark';await expect(page.locator('html')).toHaveAttribute('data-theme',selected);
 await page.reload();await expect(page.locator('html')).toHaveAttribute('data-theme',selected);
 await page.getByRole('button',{name:'Enter briefing studio'}).click();
 await expect(page.locator('html')).toHaveAttribute('data-theme',selected);
});
