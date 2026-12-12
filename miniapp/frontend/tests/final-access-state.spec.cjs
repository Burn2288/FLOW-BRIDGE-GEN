/* Real frontend requests with synthetic HTTP/SDK fixtures; no native/auth-server claim. */
const {chromium} = require('playwright');
const fs = require('node:fs');
const path = require('node:path');
const assert = require('node:assert/strict');
const root = path.resolve(__dirname, '..');
(async () => {
 const browser = await chromium.launch({headless:true,executablePath:process.env.CHROMIUM_PATH || '/usr/bin/chromium',args:['--no-sandbox']});
 let cases = 0;
 async function fixture(admin = false) {
  const context = await browser.newContext(); const page = await context.newPage();
  const errors = []; page.on('pageerror', e => errors.push(e.message));
  const state = {failure:null,requests:0,sessionGets:0,sessionPosts:0,logouts:0,proof:'synthetic-access-fixture',consumed:new Set()};
  const origin = admin ? 'https://admin.flowgen.jcmir.ru' : 'https://flowgen.jcmir.ru';
  await context.route('**/*', async route => {
   const req = route.request(), u = new URL(req.url());
   if (u.hostname === 'telegram.org') return route.fulfill({contentType:'application/javascript',body:`window.Telegram={WebApp:{initData:${JSON.stringify(state.proof)},ready(){},onEvent(){},BackButton:{show(){},hide(){},onClick(){}}}};`});
   if (u.pathname.startsWith('/api/')) {
    state.requests++;
    if (u.pathname === '/api/v1/session' && req.method() === 'DELETE') state.logouts++;
    if (state.hold && u.pathname === state.hold.path) { state.hold.started(); await state.hold.gate; }
    if (state.failure && u.pathname === state.failure.path) {
     if (state.failure.network) return route.abort('failed');
     if (Object.hasOwn(state.failure,'json')) return route.fulfill({status:state.failure.status,json:state.failure.json});
     if (state.failure.text) return route.fulfill({status:state.failure.status,contentType:'text/plain',body:state.failure.text});
     return route.fulfill({status:state.failure.status,json:{error:{code:state.failure.code ?? 'FIXTURE_FAILURE'}}});
    }
    let data;
    if (u.pathname === '/api/v1/session') {
     if (req.method() === 'DELETE') return route.fulfill({status:204});
     if (req.method() === 'POST') {
      state.sessionPosts++;
      const proof = req.postDataJSON()[admin ? 'launch_proof' : 'initData'];
      assert.equal(state.consumed.has(proof),false,'consumed proof must never be resubmitted');
      state.consumed.add(proof);
     }
     if (req.method() === 'GET') state.sessionGets++;
     data = admin ? {data:req.method() === 'POST' ? {token:'synthetic-admin',scope:'admin'} : {scope:'admin',user_id:'fixture-actor'}} : {token:'synthetic-user'};
    } else if (u.pathname === '/api/v1/profile') data = {telegram_id:'101',documents:{version:'fixture',terms:'private terms',privacy:'private privacy'}};
    else if (u.pathname === '/api/v1/referral') data = {code:'PRIVATE-REFERRAL',link:'https://t.me/fixture?start=private',has_referrer:true};
    else if (u.pathname === '/api/v1/wallet') data = {available:417,reserved:12};
    else if (u.pathname === '/api/v1/catalogue') data = {models:[],availability:{}};
    else if (u.pathname === '/api/v1/settings') data = {theme:'dark'};
    else if (u.pathname === '/api/v1/works') data = {works:[{id:'fixture-work',kind:'image',model:'fixture',status:'succeeded',price:3,prompt:'PRIVATE-PROMPT',available:false}]};
    else if (u.pathname === '/api/v1/jobs') data = {jobs:[]};
    else if (u.pathname === '/api/v1/support') data = {tickets:[]};
    else if (u.pathname === '/api/v1/admin/admins') data = {data:{items:[{telegram_id:'102',user_id:'fixture-target',revision:'1',active:true}],next_cursor:null}};
    else if (u.pathname === '/api/v1/admin/roster/member') data = {data:{profile:{first_name:'PRIVATE-NAME'},history:[]}};
    else if (u.pathname === '/api/v1/admin/roster/lookup') data = {data:{profile:{telegram_id:'102',username:'PrivateProfile'}}};
    else return route.fulfill({status:404,json:{error:{code:'NOT_FOUND'}}});
    return route.fulfill({json:data});
   }
   const file = path.join(root,u.pathname === '/' ? (admin ? 'admin.html' : 'index.html') : u.pathname.replace(/^\/assets\//,''));
   return fs.existsSync(file) && fs.statSync(file).isFile() ? route.fulfill({path:file}) : route.fulfill({status:404});
  });
  await page.goto(origin + '/');
  await page.locator(admin ? '#admin-session-status' : '#status').filter({hasText:'Подключено'}).waitFor();
  await page.evaluate(admin => sessionStorage.setItem(admin ? 'miniapp.user.session' : 'miniapp.admin.session','other-scope-untouched'),admin);
  return {page,context,state,errors};
 }
 const invoke = (p, admin, endpoint) => p.evaluate(async ({admin,endpoint}) => {
  try { const response = admin ? await adminRequest(endpoint) : await request(endpoint); if (!admin) await response.json(); return 'ok'; }
  catch { return 'failed'; }
 },{admin,endpoint});
 async function userCache(f) {
  await f.page.evaluate(async () => { await showReferral(); await showProfile(); });
  assert.match(await f.page.textContent('#profile-status'), /101/);
  assert.equal(await f.page.textContent('#referral-code'),'PRIVATE-REFERRAL');
  assert.match(await f.page.textContent('#works'), /PRIVATE-PROMPT/);
 }
 try {
  for (const denial of [{status:401,code:'AUTH_REQUIRED'},{status:401,text:'Unauthorized'},{status:403,code:'ADMISSION_DENIED'},{status:403,code:'ADMIN_REQUIRED'}]) {
   const f = await fixture(); await userCache(f);
   f.state.failure = {path:'/api/v1/profile',...denial};
   await f.page.evaluate(() => showProfile()); // local catch must still invalidate global access
   assert.ok(!(await f.page.textContent('#status')).includes('Подключено'));
   assert.equal(await f.page.getAttribute('#status','data-error'),'true');
   assert.equal(await f.page.evaluate(() => sessionStorage.getItem('miniapp.user.session')),null);
   assert.equal(await f.page.evaluate(() => sessionStorage.getItem('miniapp.admin.session')),'other-scope-untouched');
   for (const id of ['profile-documents','referral-code','referral-link','works','jobs','models','admin-report']) assert.equal(await f.page.textContent('#'+id),'',id+' cleared');
   assert.equal(await f.page.textContent('#available'),'—'); assert.equal(await f.page.isDisabled('#reload-profile'),true);
   const count = f.state.requests; assert.equal(await invoke(f.page,false,'/api/v1/wallet'),'failed'); assert.equal(f.state.requests,count,'denied UI cannot reuse bearer');
   assert.deepEqual(f.errors,[]); cases++; await f.context.close();
  }
  for (const failure of [{status:503},{network:true},{status:422},{status:403,code:'REPORT_BANNED'},{status:403,code:'PROTECTED_OWNER'},{status:403,text:'REPORT_BANNED'}]) {
   const f = await fixture(); await userCache(f); const saved = await f.page.evaluate(() => sessionStorage.getItem('miniapp.user.session'));
   f.state.failure = {path:'/api/v1/profile',...failure}; await f.page.evaluate(() => showProfile());
   assert.equal(await f.page.textContent('#status'),'Подключено');
   assert.equal(await f.page.evaluate(() => sessionStorage.getItem('miniapp.user.session')),saved);
   assert.equal(await f.page.textContent('#referral-code'),'PRIVATE-REFERRAL'); assert.equal(await f.page.isDisabled('#reload-profile'),false);
   f.state.failure = null; assert.equal(await invoke(f.page,false,'/api/v1/wallet'),'ok');
   assert.deepEqual(f.errors,[]); cases++; await f.context.close();
  }
  {
   const f = await fixture(); await userCache(f);
   await f.page.evaluate(async () => { window.oldProfile = await request('/api/v1/profile'); });
   f.state.failure = {path:'/api/v1/wallet',status:403}; await invoke(f.page,false,'/api/v1/wallet');
   const result = await f.page.evaluate(async () => { try { const data = await oldProfile.json(); document.querySelector('#profile-status').textContent = data.telegram_id; return 'painted'; } catch { return 'discarded'; } });
   assert.equal(result,'discarded'); assert.ok(!(await f.page.textContent('#profile-status')).includes('101'));
   assert.equal(await f.page.textContent('#profile-documents'),''); assert.deepEqual(f.errors,[]); cases++; await f.context.close();
  }
  for (const code of ['ADMIN_REQUIRED', 'ADMISSION_DENIED']) {
   const f = await fixture(); await userCache(f);
   f.state.failure = {path:'/api/v1/admin/capabilities',status:403,code};
   assert.equal(await invoke(f.page,false,'/api/v1/admin/capabilities'),'failed');
   if (code === 'ADMIN_REQUIRED') {
    assert.equal(await f.page.textContent('#status'),'Подключено','ADMIN-only denial preserves independent USER access');
    assert.notEqual(await f.page.evaluate(() => sessionStorage.getItem('miniapp.user.session')),null);
   } else {
    assert.ok(!(await f.page.textContent('#status')).includes('Подключено'));
    assert.equal(await f.page.evaluate(() => sessionStorage.getItem('miniapp.user.session')),null,'explicit admission denial applies to the account');
   }
   assert.equal(await f.page.textContent('#admin-report'),''); cases++; await f.context.close();
  }
  for (const denial of [{status:401,code:'AUTH_REQUIRED'},{status:401,text:'Unauthorized'},{status:403,code:'ADMIN_REQUIRED'}]) {
   const f = await fixture(true);
   await f.page.click('[data-route=access]'); await f.page.click('[data-route=administrators]');
   await f.page.locator('#roster-list li').waitFor();
   await f.page.fill('#profile-query','@PrivateProfile'); await f.page.click('#profile-find'); await f.page.locator('#profile-result button').waitFor();
   await f.page.click('#profile-result button'); await f.page.fill('#access-reason','PRIVATE-REASON'); await f.page.click('#access-review');
   assert.match(await f.page.textContent('#confirm-summary'),/PrivateProfile/);
   f.state.failure = {path:'/api/v1/session',...denial}; await invoke(f.page,true,'/api/v1/session');
   assert.match(await f.page.textContent('#admin-session-status'),/отозван/);
   for (const id of ['profile-status','profile-result','roster-list','confirm-summary']) assert.equal(await f.page.textContent('#'+id),'');
   for (const id of ['access-id','access-reason','profile-query']) assert.equal(await f.page.inputValue('#'+id),'');
   assert.equal(await f.page.locator('#access-confirm').evaluate(e => e.open),false);
   assert.equal(await f.page.isDisabled('#access-review'),true); assert.equal(await f.page.isDisabled('#confirm-submit'),true);
   assert.equal(await f.page.evaluate(() => sessionStorage.getItem('miniapp.admin.session')),null);
   assert.equal(await f.page.evaluate(() => sessionStorage.getItem('miniapp.user.session')),'other-scope-untouched');
   const count = f.state.requests; await invoke(f.page,true,'/api/v1/admin/admins'); assert.equal(f.state.requests,count);
   assert.deepEqual(f.errors,[]); cases++; await f.context.close();
  }
  for (const failure of [{status:503},{network:true},{status:422},{status:403,code:'REPORT_BANNED'},{status:403,code:'PROTECTED_OWNER'},{status:403,text:'REPORT_BANNED'}]) {
   const f = await fixture(true); const saved = await f.page.evaluate(() => sessionStorage.getItem('miniapp.admin.session'));
   f.state.failure = {path:'/api/v1/admin/admins',...failure}; await invoke(f.page,true,'/api/v1/admin/admins');
   assert.equal(await f.page.evaluate(() => sessionStorage.getItem('miniapp.admin.session')),saved);
   assert.ok((await f.page.textContent('#admin-session-status')).includes('Подключено'));
   f.state.failure = {path:'/api/v1/session',status:503};
   await f.page.reload(); await f.page.locator('#admin-session-retry').waitFor();
   assert.equal(await f.page.evaluate(() => sessionStorage.getItem('miniapp.admin.session')),saved,'resume 503 is not revoke');
   assert.ok(!(await f.page.textContent('#admin-session-status')).includes('отозван'));
   assert.deepEqual(f.errors,[]); cases++; await f.context.close();
  }

  {
   const f = await fixture(true);
   await f.page.click('[data-route=access]'); await f.page.click('[data-route=administrators]');
   await f.page.locator('#roster-list li').waitFor();
   let release, started; const begun = new Promise(resolve => { started = resolve; });
   f.state.hold = {path:'/api/v1/admin/roster/lookup',started,gate:new Promise(resolve => { release = resolve; })};
   await f.page.fill('#profile-query','@PrivateProfile');
   await f.page.evaluate(() => { window.lateLookup = document.querySelector('#profile-lookup').onsubmit({preventDefault(){}}); }); await begun;
   f.state.failure = {path:'/api/v1/session',status:401}; await invoke(f.page,true,'/api/v1/session');
   const returned = f.page.waitForResponse(r => r.url().includes('/roster/lookup'));
   release(); await returned; await f.page.evaluate(() => lateLookup);
   await f.page.waitForFunction(() => document.querySelector('#profile-status').textContent === '');
   assert.equal(await f.page.textContent('#profile-result'),'');
   assert.equal(await f.page.textContent('#roster-list'),'');
   assert.equal(await f.page.isDisabled('#profile-find'),true);
   assert.equal(await f.page.evaluate(() => sessionStorage.getItem('miniapp.admin.session')),null);
   assert.deepEqual(f.errors,[]); cases++; await f.context.close();
  }
  for (const admin of [false,true]) {
   const f = await fixture(admin); const key = admin ? 'miniapp.admin.session' : 'miniapp.user.session';
   const saved = await f.page.evaluate(key => sessionStorage.getItem(key),key);
   if (admin) {
    await f.page.click('[data-route=access]'); await f.page.click('[data-route=administrators]');
    await f.page.locator('#roster-list li').waitFor();
    await f.page.fill('#access-id','invalid'); await f.page.fill('#access-reason','fixture reason');
    const before = f.state.requests; await f.page.click('#access-review');
    assert.equal(await f.page.locator('#access-confirm').evaluate(e => e.open),false);
    assert.equal(f.state.requests,before);
   } else {
    await f.page.click('.fb-bottom-nav [data-nav-panel=support]');
    await f.page.waitForFunction(() => document.querySelector('#support-status').textContent.includes('Обращений пока нет'));
    const before = f.state.requests; await f.page.click('#owner-support-create');
    assert.match(await f.page.textContent('#support-status'),/Введите текст/);
    assert.equal(f.state.requests,before);
   }
   assert.equal(await f.page.evaluate(key => sessionStorage.getItem(key),key),saved);
   assert.ok((await f.page.textContent(admin ? '#admin-session-status' : '#status')).includes('Подключено'));
   assert.deepEqual(f.errors,[]); cases++; await f.context.close();
  }

  for (const admin of [false,true]) {
   const f = await fixture(admin), p = f.page;
   const key = admin ? 'miniapp.admin.session' : 'miniapp.user.session';
   const other = admin ? 'miniapp.user.session' : 'miniapp.admin.session';
   const logout = admin ? '#admin-logout' : '#user-logout';
   const status = admin ? '#admin-session-status' : '#status';
   if (admin) {
    await p.click('[data-route=access]'); await p.click('[data-route=administrators]');
    await p.locator('#roster-list li').waitFor(); await p.fill('#access-id','102'); await p.fill('#access-reason','PRIVATE-REASON');
   } else await userCache(f);
   let release, started; const begun = new Promise(resolve => { started = resolve; });
   f.state.hold = {path:'/api/v1/session',started,gate:new Promise(resolve => { release = resolve; })};
   if (!admin) await p.locator('.fb-account-pill').click();
   await p.click(logout); await begun;
   assert.equal(await p.isDisabled(logout),true);
   // A programmatic duplicate represents an already queued second click.
   await p.evaluate(admin => (admin ? document.querySelector('#admin-logout') : document.querySelector('#user-logout')).onclick(),admin);
   assert.equal(f.state.logouts,1,'one DELETE while pending');
   assert.notEqual(await p.evaluate(key => sessionStorage.getItem(key),key),null,'no early confirmed cleanup');
   release(); f.state.hold = null;
   await p.locator(status).filter({hasText:'Вы вышли.'}).waitFor();
   assert.equal(await p.getAttribute(status,'data-error'),'false');
   assert.equal(await p.isHidden(logout),true);
   assert.equal(await p.evaluate(key => sessionStorage.getItem(key),key),null);
   assert.equal(await p.evaluate(other => sessionStorage.getItem(other),other),'other-scope-untouched');
   if (admin) {
    for (const id of ['profile-status','profile-result','roster-list','confirm-summary']) assert.equal(await p.textContent('#'+id),'');
    assert.equal(await p.inputValue('#access-id'),''); assert.equal(await p.inputValue('#access-reason'),'');
    assert.equal(await p.isDisabled('#access-review'),true);
   } else {
    for (const id of ['profile-documents','referral-code','works','jobs','models','admin-report']) assert.equal(await p.textContent('#'+id),'');
    assert.equal(await p.textContent('#available'),'—'); assert.equal(await p.isDisabled('#reload-profile'),true);
   }
   const posts = f.state.sessionPosts, requests = f.state.requests;
   await p.evaluate(async admin => { if (admin) await startAdmin(); else await start(); },admin);
   assert.equal(f.state.requests,requests,'same window cannot authenticate again');
   await p.reload(); await p.locator(status).filter({hasText:'Вы вышли.'}).waitFor();
   assert.equal(f.state.sessionPosts,posts,'same launch reload cannot reuse consumed proof');
   assert.equal(f.state.requests,requests,'same launch reload makes no API calls');
   // Only a new SDK-provided launch value in a new document permits normal login.
   f.state.proof = 'synthetic-fresh-launch';
   await p.reload(); await p.locator(status).filter({hasText:'Подключено'}).waitFor();
   assert.equal(f.state.sessionPosts,posts+1);
   if (!admin) await p.locator('.fb-account-pill').click();
   assert.equal(await p.isVisible(logout),true);
   assert.equal(await p.evaluate(other => sessionStorage.getItem(other),other),'other-scope-untouched');
   await p.setViewportSize({width:320,height:800});
   assert.equal(await p.evaluate(() => document.documentElement.scrollWidth <= innerWidth),true);
   assert.deepEqual(f.errors,[]); cases++; await f.context.close();
  }
  for (const admin of [false,true]) for (const failure of [{status:503},{network:true},{status:200,json:null},{status:200,json:{data:{status:204}}}]) {
   const f = await fixture(admin), p = f.page;
   const key = admin ? 'miniapp.admin.session' : 'miniapp.user.session';
   const logout = admin ? '#admin-logout' : '#user-logout';
   const status = admin ? '#admin-session-status' : '#status';
   const saved = await p.evaluate(key => sessionStorage.getItem(key),key);
   f.state.failure = {path:'/api/v1/session',...failure};
   if (!admin) await p.locator('.fb-account-pill').click();
   await p.click(logout); await p.locator(status).filter({hasText:'Выход не подтверждён сервером.'}).waitFor();
   assert.equal(await p.evaluate(key => sessionStorage.getItem(key),key),saved);
   assert.equal(await p.evaluate(admin => sessionStorage.getItem(admin ? 'miniapp.admin.logout' : 'miniapp.user.logout'),admin),null);
   assert.equal(await p.isEnabled(logout),true);
   assert.ok(!(await p.textContent(status)).includes('Вы вышли.'));
   assert.equal(f.state.logouts,1,'failure is not retried automatically');
   f.state.failure = null;
   if (!admin) await p.locator('.fb-account-pill').click();
   await p.click(logout); await p.locator(status).filter({hasText:'Вы вышли.'}).waitFor();
   assert.equal(f.state.logouts,2,'explicit retry uses idempotent DELETE');
   assert.equal(await p.evaluate(key => sessionStorage.getItem(key),key),null);
   assert.deepEqual(f.errors,[]); cases++; await f.context.close();
  }
  for (const admin of [false,true]) {
   const f = await fixture(admin), p = f.page;
   let release, started; const begun = new Promise(resolve => { started = resolve; });
   const endpoint = admin ? '/api/v1/admin/roster/lookup' : '/api/v1/profile';
   f.state.hold = {path:endpoint,started,gate:new Promise(resolve => { release = resolve; })};
   if (admin) {
    await p.click('[data-route=access]'); await p.click('[data-route=administrators]'); await p.locator('#roster-list li').waitFor();
    await p.fill('#profile-query','@PrivateProfile');
    await p.evaluate(() => { window.lateLogoutRead = document.querySelector('#profile-lookup').onsubmit({preventDefault(){}}); });
   } else await p.evaluate(() => { window.lateLogoutRead = showProfile(); });
   await begun;
   if (!admin) await p.locator('.fb-account-pill').click();
   await p.click(admin ? '#admin-logout' : '#user-logout');
   await p.locator(admin ? '#admin-session-status' : '#status').filter({hasText:'Вы вышли.'}).waitFor();
   release(); await p.evaluate(() => lateLogoutRead);
   assert.equal(await p.textContent(admin ? '#profile-result' : '#profile-documents'),'');
   assert.ok(!(await p.textContent('#profile-status')).includes(admin ? 'PrivateProfile' : '101'));
   assert.ok((await p.textContent(admin ? '#admin-session-status' : '#status')).includes('Вы вышли.'));
   assert.equal(await p.getAttribute(admin ? '#admin-session-status' : '#status','data-error'),'false','late read cannot turn confirmed logout into an error');
   assert.equal(f.state.sessionPosts,1,'late read never relogs in');
   assert.deepEqual(f.errors,[]); cases++; await f.context.close();
  }

  for (const admin of [false,true]) {
   const f = await fixture(admin), p = f.page;
   const logout = admin ? '#admin-logout' : '#user-logout';
   const status = admin ? '#admin-session-status' : '#status';
   let release, started; const begun = new Promise(resolve => { started = resolve; });
   f.state.hold = {path:'/api/v1/session',started,gate:new Promise(resolve => { release = resolve; })};
   if (!admin) await p.locator('.fb-account-pill').click();
   await p.click(logout); await begun;
   const endpoint = admin ? '/api/v1/admin/admins' : '/api/v1/profile';
   f.state.failure = {path:endpoint,status:401}; await invoke(p,admin,endpoint);
   assert.ok(!(await p.textContent(status)).includes('Вы вышли.'));
   f.state.failure = null; release(); f.state.hold = null;
   await p.locator(status).filter({hasText:'Вы вышли.'}).waitFor();
   assert.equal(await p.getAttribute(status,'data-error'),'false');
   const posts = f.state.sessionPosts;
   await p.reload(); await p.locator(status).filter({hasText:'Вы вышли.'}).waitFor();
   assert.equal(f.state.sessionPosts,posts,'late 204 still prevents consumed proof replay');
   assert.equal(f.state.logouts,1);
   assert.deepEqual(f.errors,[]); cases++; await f.context.close();
  }
  console.log('PASS '+cases+' focused USER/ADMIN access-state browser cases (synthetic HTTP/SDK, not native)');
 } finally { await browser.close(); }
})().catch(error => { console.error(error); process.exitCode = 1; });
