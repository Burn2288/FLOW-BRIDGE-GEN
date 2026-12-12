/* Synthetic SDK/HTTP visual fixture, never native or financial proof. */
const {chromium}=require('playwright');
const fs=require('node:fs'),path=require('node:path'),assert=require('node:assert/strict');
(async()=>{
 const browser=await chromium.launch({headless:true,executablePath:process.env.CHROMIUM_PATH,args:['--no-sandbox']});
 const context=await browser.newContext(),page=await context.newPage();let mode='data',reads=0,mutations=0;const errors=[];
 page.on('pageerror',e=>errors.push(e.message));
 const sample={as_of:'2026-12-04T15:00:00Z',from:'2026-11-27T15:00:00Z',to:'2026-12-04T15:00:00Z',timezone:'UTC',coverage_start:'2026-12-04T14:00:00Z',series_from:'2026-11-27T15:00:00Z',series_to:'2026-12-04T15:00:00Z',
  values:[{metric:'audience_total',value:'2',observed:null,previous:null,delta_percent:null},{metric:'active_users',value:null,observed:'1',previous:null,delta_percent:null},{metric:'paying_users',value:null,observed:null,previous:null,delta_percent:null}],
  series:[{at:'2026-12-03T00:00:00Z',partial:false,values:{active_bot:null,active_app:null,active_users:null},observed:{active_bot:'0',active_app:'0',active_users:'0'}},{at:'2026-12-04T00:00:00Z',partial:true,values:{active_bot:null,active_app:null,active_users:null},observed:{active_bot:'1',active_app:'1',active_users:'1'}}],
  financial:{payment_groups:[],funding_groups:[],coverage_note:'Unknown legacy provenance; no invented paid totals.',payment_groups_truncated:false,funding_groups_truncated:false},definitions:{activity:'Human interaction; no polling.'}};
 await context.route('**/*',async r=>{
  const req=r.request(),url=new URL(req.url());
  if(url.hostname==='telegram.org')return r.fulfill({contentType:'text/javascript',body:"window.Telegram={WebApp:{initData:'synthetic',ready(){},BackButton:{onClick(fn){window.testBack=fn},show(){},hide(){}}}}"});
  if(url.pathname.startsWith('/api/')){
   if(url.pathname==='/api/v1/session')return r.fulfill({status:req.method()==='DELETE'?204:200,...(req.method()==='DELETE'?{}:{json:{data:{token:'fixture',scope:'admin',user_id:'fixture'}}})});
   if(url.pathname==='/api/v1/admin/statistics'){
    reads++;assert.equal(req.method(),'GET');if(req.method()!=='GET')mutations++;
    if(mode==='error')return r.fulfill({status:503,json:{error:{code:'UNAVAILABLE'}}});
    if(mode==='denied')return r.fulfill({status:403,json:{error:{code:'ADMIN_REQUIRED'}}});
    return r.fulfill({json:{data:sample}});
   }
   return r.fulfill({json:{data:{capabilities:['operations.read']}}});
  }
  const file=url.pathname==='/'?'admin.html':url.pathname.replace('/assets/','');
  if(!['admin.html','admin.js','style.css','shell.js'].includes(file))return r.abort();
  return r.fulfill({contentType:file.endsWith('.js')?'text/javascript':file.endsWith('.css')?'text/css':'text/html',headers:{'Content-Security-Policy':"default-src 'none'; script-src 'self' https://telegram.org; style-src 'self'; connect-src 'self'"},body:fs.readFileSync(path.join(__dirname,'..',file))});
 });
 await page.goto('https://admin.flowgen.jcmir.ru/');await page.waitForFunction(()=>document.querySelector('#admin-session-status').textContent.includes('Подключено'));
 await page.click('[data-route=statistics]');await page.waitForSelector('.stats-value');
 assert.deepEqual(await page.locator('.stats-value').allTextContents(),['2','н/д','н/д']);assert.match(await page.textContent('#stats-results'),/Наблюдалось: 1/);
 assert.equal(await page.locator('svg.stats-chart').count(),1);assert.equal(await page.locator('svg circle').count(),3);
 for(const width of [360,820,1280]){await page.setViewportSize({width,height:900});assert(await page.evaluate(()=>document.documentElement.scrollWidth<=innerWidth),'no page overflow '+width);}
 const before=reads;await page.waitForTimeout(500);assert.equal(reads,before,'no polling');
 mode='error';await page.click('#stats-reload');await page.waitForFunction(()=>document.querySelector('#stats-status').textContent.includes('недоступна'));assert.equal(await page.locator('.stats-value').count(),0,'no stale fake totals');
 mode='data';await page.click('#stats-reload');await page.waitForSelector('.stats-value');
 await page.selectOption('#stats-period','30d');await page.waitForFunction(()=>document.querySelectorAll('.stats-value').length===3);
 mode='denied';await page.click('#stats-reload');await page.waitForFunction(()=>document.querySelector('#admin-session-status').textContent.includes('отозван'));assert.equal(await page.locator('.stats-value').count(),0);
 assert.deepEqual(errors,[]);assert.equal(mutations,0);await browser.close();console.log('R108 dashboard: real rendering contract, coverage, channels, responsive, no polling, error and revoke PASS');
})().catch(e=>{console.error(e);process.exit(1)});
