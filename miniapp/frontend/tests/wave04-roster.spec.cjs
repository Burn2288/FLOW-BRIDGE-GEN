/* SYNTHETIC browser SDK/transport only; no native or production grants. */
const {chromium} = require('playwright');
const fs = require('node:fs');
const path = require('node:path');
const assert = require('node:assert/strict');
const root = path.resolve(__dirname,'..');
(async()=>{
  const browser = await chromium.launch({headless:true,executablePath:process.env.CHROMIUM_PATH||'/usr/bin/chromium',args:['--no-sandbox']});
  let count = 0;
  const check = (v,label)=>{assert.ok(v,label); count++;};
  const context = await browser.newContext();const page = await context.newPage();
  const errors=[];page.on('pageerror',e=>errors.push(e.message));
  let mutations=0, lookupMode='found', release;
  const profile={telegram_id:'102',user_id:'fixture-user',username:'KnownFixture',first_name:'<script>window.hacked=true</script>',last_name:'Synthetic',observed_at:'2026-01-01T00:00:00Z'};
  await context.route('**/*',async route=>{
    const request=route.request(),u=new URL(request.url());
    if(u.hostname==='telegram.org') return route.fulfill({contentType:'text/javascript',body:"window.Telegram={WebApp:{initData:'synthetic',ready(){},BackButton:{onClick(fn){window.syntheticBack=fn},show(){},hide(){}}}}"});
    if(u.pathname.startsWith('/api/')){
      if(u.pathname==='/api/v1/session')return route.fulfill({json:{data:request.method()==='POST'?{token:'synthetic-token',scope:'admin'}:{user_id:'fixture-owner',scope:'admin'}}});
      if(request.method()==='POST'){mutations++;return route.fulfill({json:{data:{revision:'2',user_id:'fixture-user',active:true}}});}
      if(u.pathname==='/api/v1/admin/roster/lookup'){
        if(lookupMode==='delayed') await new Promise(resolve=>{release=resolve;});
        if(lookupMode==='ambiguous') return route.fulfill({status:409,json:{error:{code:'AMBIGUOUS_USERNAME'}}});
        if(lookupMode==='revoked') return route.fulfill({status:403,json:{error:{code:'ADMIN_REQUIRED'}}});
        return route.fulfill({json:{data:{profile}}});
      }
      if(u.pathname==='/api/v1/admin/roster/member')return route.fulfill({json:{data:{profile,added_at:'2026-01-01T00:00:00Z',added_by:{user_id:'fixture-owner',telegram_id:'100',profile:null},history:[{source_namespace:'r1_pilot_audit',source_id:'synthetic-event',occurred_at:'2026-01-02T00:00:00Z',actor_user_id:'fixture-owner',before_active:null,after_active:true,reason:'synthetic reason'}],next_before_revision:null}}});
      if(u.pathname==='/api/v1/admin/admission-policy')return route.fulfill({json:{data:{mode:'private',revision:'1'}}});
      return route.fulfill({json:{data:{items:[{telegram_id:'102',user_id:'fixture-user',revision:'1',active:true}],next_cursor:null}}});
    }
    const file = u.pathname==='/'?'admin.html':u.pathname.replace('/assets/','');
    if(!['admin.html','admin.js','shell.js','style.css'].includes(file))return route.abort();
    return route.fulfill({contentType:file.endsWith('.js')?'text/javascript':file.endsWith('.css')?'text/css':'text/html',body:fs.readFileSync(path.join(root,file))});
  });
  await page.goto('https://admin.flowgen.jcmir.ru/');
  await page.waitForFunction(()=>document.querySelector('#admin-session-status').textContent.includes('Подключено'));
  await page.click('[data-route="access"]');await page.click('[data-route="pilots"]');
  await page.waitForFunction(()=>document.querySelector('#roster-list').textContent.includes('Назначен:'));
  check((await page.textContent('#roster-list')).includes('Кем:'),'appointment actor/date displayed');
  check(await page.evaluate(()=>!window.hacked),'profile rendered as safe text');
  await page.click('#roster-list summary');
  await page.waitForFunction(()=>document.querySelector('#roster-list').textContent.includes('synthetic reason'));
  check((await page.textContent('#roster-list')).includes('предыдущее состояние неизвестно'),'no invented before-state');
  await page.fill('#profile-query','@KnownFixture');await page.click('#profile-find');
  await page.waitForSelector('#profile-result button');
  check(await page.inputValue('#access-id')==='','lookup does not silently select or grant');
  check(mutations===0,'lookup read-only');
  await page.click('#profile-result button');
  check(await page.inputValue('#access-id')==='102','explicit numeric target selected');
  check(await page.getAttribute('#access-id','readonly')!==null,'selected target locked');
  await page.fill('#access-reason','synthetic review reason');await page.click('#access-review');
  check((await page.textContent('#confirm-summary')).includes('102'),'review contains numeric target');
  check((await page.textContent('#confirm-summary')).includes('KnownFixture'),'review contains known profile');
  check(mutations===0,'review is not mutation');
  await page.evaluate(()=>window.syntheticBack());
  check(!await page.locator('#access-confirm').evaluate(e=>e.open),'Back cancels review');
  await page.click('#access-reset');check(await page.inputValue('#access-id')==='','reset clears selected ID');
  lookupMode='delayed';await page.fill('#profile-query','@OldFixture');await page.click('#profile-find');
  await page.waitForTimeout(50);await page.fill('#profile-query','@NewFixture');release();
  await page.waitForTimeout(50);check(await page.locator('#profile-result button').count()===0,'stale lookup discarded');
  lookupMode='ambiguous';await page.click('#profile-find');
  await page.waitForFunction(()=>document.querySelector('#profile-status').textContent.includes('неоднозначен'));
  check(await page.locator('#profile-result button').count()===0,'ambiguous username not selectable');
  for(const width of [320,390,1280]){
    await page.setViewportSize({width,height:900});
    check(await page.evaluate(()=>document.documentElement.scrollWidth<=innerWidth),'no overflow '+width);
  }
  lookupMode='revoked';await page.click('#profile-find');
  await page.waitForFunction(()=>document.querySelector('#admin-session-status').textContent.includes('отозван'));
  check(await page.locator('#roster-list li').count()===0,'revoked clears roster');
  check(await page.locator('#profile-result button').count()===0,'revoked clears profile choices');
  check(mutations===0,'all lookup/profile/history checks have no grants');
  check(errors.length===0,'no script errors: '+errors.join(','));
  console.log('PASS '+count+' synthetic roster browser assertions');
  await browser.close();
})().catch(error=>{console.error(error);process.exit(1);});
