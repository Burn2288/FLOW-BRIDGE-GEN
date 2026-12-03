/* Node VM synthetic SDK/HTTP fixtures only. Not browser or native acceptance. */
'use strict';
const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');
const vm = require('node:vm');
const {test} = require('node:test');
const source = fs.readFileSync(path.join(__dirname, '..', 'launch-transition.js'), 'utf8');
const origin = 'https://flowgen.jcmir.ru';
const config = {scope:'user', origin, destination:'https://t.me/FixtureBot/userFixture', valid_for_ms:60000};
async function fixture(options = {}) {
  const calls = [], requests = [], closes = [], timers = [], status = {textContent:''};
  let now = 100;
  const sdk = {openTelegramLink(link) { calls.push(link); if (options.sdkThrows) throw Error('private error'); }};
  if (options.closeSupported) sdk.close = function () { closes.push(this === sdk); if (options.closeThrows) throw Error('private close error'); };
  if (options.noOpen) delete sdk.openTelegramLink;
  for (const key of ['initData','initDataUnsafe','sendData']) Object.defineProperty(sdk,key,{get(){throw Error('forbidden SDK access');}});
  const window = options.noSdk ? {} : {Telegram:{WebApp:sdk}};
  const location = {origin,pathname:'/_native/transition/user',search:'',...options.location};
  Object.defineProperty(location,'hash',{get(){throw Error('launch fragment must not be read');}});
  const context = vm.createContext({window, document:{getElementById(){return status;}}, location,
    performance:{now:()=>now}, AbortSignal,
    setTimeout(fn,delay){timers.push({fn,delay});},
    fetch:async (...args)=>{requests.push(args); if(options.networkError) throw Error('private error');
      return {ok:!options.httpError,json:async()=>{now+=options.delay||0;return options.config ?? config;}};},
  });
  vm.runInContext(source,context);
  vm.runInContext(source,context); // repeated script evaluation must not retry
  await new Promise(resolve=>setImmediate(resolve));
  return {calls,requests,status,closes,timers,runTimers(elapsed=250){now+=elapsed;for(const timer of timers.splice(0))timer.fn();}};
}
test('one automatic attempt, credential-free same-origin config, no retry or proof access',async()=>{
  const f=await fixture();
  assert.deepEqual(f.calls,[config.destination]); assert.equal(f.requests.length,1);
  assert.equal(f.requests[0][0],'/_native/transition/user/config');
  const opts=f.requests[0][1]; assert.equal(opts.credentials,'omit');
  assert.equal(opts.redirect,'error'); assert.equal(opts.cache,'no-store'); assert.equal(opts.body,undefined);
  assert.match(f.status.textContent,/не подтверждены/);
});
test('admin gets only admin-matched configuration',async()=>{
  const adminOrigin='https://admin.flowgen.jcmir.ru';
  const f=await fixture({location:{origin:adminOrigin,pathname:'/_native/transition/admin'},
    config:{...config,scope:'admin',origin:adminOrigin,destination:'https://t.me/FixtureBot/adminFixture'}});
  assert.deepEqual(f.calls,['https://t.me/FixtureBot/adminFixture']);
});
for (const location of [{search:'?initData=private'}, {origin:'https://evil.invalid'},
  {pathname:'/_native/transition/other'}, {pathname:'/_native/transition/admin'}]) {
  test('invalid location stops before config: '+JSON.stringify(location),async()=>{
    const f=await fixture({location}); assert.equal(f.calls.length,0); assert.equal(f.requests.length,0);
  });
}
test('missing SDK stops without fallback',async()=>{
  const f=await fixture({noSdk:true});assert.equal(f.calls.length,0);assert.equal(f.requests.length,0);
  assert.match(f.status.textContent,/SDK недоступен/);
});
for (const bad of [{scope:'admin'}, {origin:'https://admin.flowgen.jcmir.ru'}, {valid_for_ms:0},
  {valid_for_ms:86400001}, {valid_for_ms:'60000'}, {unexpected:'proof'},
  ...['http://t.me/FixtureBot/app','https://evil.invalid/FixtureBot/app',
    'https://credential@t.me/FixtureBot/app','https://t.me/FixtureBot/app?token=private',
    'https://t.me/FixtureBot/app#private','https://t.me/FixtureBot/app/',
    'https://t.me/FixtureBot/app\n'].map(destination=>({destination}))]) {
  test('invalid server config fails closed: '+JSON.stringify(bad),async()=>{
    const f=await fixture({config:{...config,...bad}});assert.equal(f.calls.length,0);
    assert.match(f.status.textContent,/остановлен/);assert.doesNotMatch(f.status.textContent,/private/);
  });
}
for (const options of [{httpError:true},{networkError:true},{delay:60000}]) {
  test('failed or stale fetch never calls SDK: '+JSON.stringify(options),async()=>{
    const f=await fixture(options); assert.equal(f.calls.length,0);assert.equal(f.requests.length,1);
  });
}
test('SDK throw gives honest failure without another attempt',async()=>{
  const f=await fixture({sdkThrows:true});assert.equal(f.calls.length,1);assert.match(f.status.textContent,/остановлен/);
  assert.doesNotMatch(f.status.textContent,/private error/);
});

// These checks assert only bounded source-window cleanup, never target success.
test('successful dispatch schedules one bounded source close with the SDK receiver', async()=>{
  const f=await fixture({closeSupported:true});
  assert.equal(f.calls.length,1); assert.equal(f.closes.length,0);
  assert.equal(f.timers.length,1); assert.equal(f.timers[0].delay,250);
  f.runTimers(); f.runTimers();
  assert.deepEqual(f.closes,[true]); assert.equal(f.calls.length,1);
  assert.match(f.status.textContent,/не подтверждены/);
});
test('unsupported close still dispatches once without timer or fallback', async()=>{
  const f=await fixture(); assert.equal(f.calls.length,1); assert.equal(f.timers.length,0);
});
test('throwing close is contained without retry or authentication claim', async()=>{
  const f=await fixture({closeSupported:true,closeThrows:true});f.runTimers();f.runTimers();
  assert.equal(f.closes.length,1);assert.equal(f.calls.length,1);assert.equal(f.timers.length,0);
  assert.match(f.status.textContent,/Вход не подтверждён/);assert.doesNotMatch(f.status.textContent,/private/);
});
for (const options of [{sdkThrows:true},{noSdk:true},{noOpen:true},{networkError:true},
  {httpError:true},{delay:60000},{config:{...config,scope:'admin'}},
  {location:{search:'?invalid'}}]) {
  test('failure never schedules source close: '+JSON.stringify(options),async()=>{
    const f=await fixture({closeSupported:true,...options});
    assert.equal(f.timers.length,0);f.runTimers();assert.equal(f.closes.length,0);
  });
}
test('expiry before cleanup prevents source close without retry',async()=>{
  const f=await fixture({closeSupported:true,config:{...config,valid_for_ms:100}});
  assert.equal(f.calls.length,1);f.runTimers();assert.equal(f.closes.length,0);assert.equal(f.timers.length,0);
});

let chromium;
try { ({chromium}=require('playwright')); } catch { /* VM tests remain dependency-free. */ }
test('synthetic browser loads approved CSS under restrictive CSP at mobile and desktop widths',
  {skip:!chromium && 'Playwright unavailable; VM tests do not establish browser styling'},async()=>{
    const browser=await chromium.launch({headless:true,executablePath:process.env.CHROMIUM_PATH || '/usr/bin/chromium',args:['--no-sandbox']});
    try {
      const page=await browser.newPage();const errors=[];let styles=0;
      page.on('console',m=>{if(m.type()==='error')errors.push(m.text());});
      const root=path.resolve(__dirname,'..');
      const backend=fs.readFileSync(path.resolve(root,'../backend/launch_transition.py'),'utf8');
      const policyBlock=backend.match(/'Content-Security-Policy': \(([\s\S]*?)\),/)[1];
      const policy=[...policyBlock.matchAll(/"([^"]*)"/g)].map(m=>m[1]).join('');
      assert.ok(policy.includes("style-src 'self';"));
      assert.ok(!policy.includes('unsafe-inline') && !policy.includes('unsafe-eval'));
      await page.route('**/*',async r=>{
        const u=new URL(r.request().url());
        if(u.hostname==='telegram.org')return r.fulfill({contentType:'application/javascript',body:''});
        if(u.pathname==='/assets/style.css'){styles++;return r.fulfill({path:path.join(root,'style.css'),contentType:'text/css'});}
        if(u.pathname==='/_native/transition.js')return r.fulfill({path:path.join(root,'launch-transition.js'),contentType:'application/javascript'});
        if(u.pathname==='/_native/transition/user')return r.fulfill({path:path.join(root,'launch-transition.html'),contentType:'text/html',headers:{'Content-Security-Policy':policy}});
        throw Error('unexpected browser fixture request: '+u.pathname);
      });
      await page.goto(origin+'/_native/transition/user');
      await page.getByRole('status').filter({hasText:'SDK недоступен'}).waitFor();
      assert.equal(styles,1);
      assert.equal(await page.locator('body').evaluate(e=>getComputedStyle(e).color),'rgb(247, 249, 255)');
      assert.equal(await page.locator('body').evaluate(e=>getComputedStyle(e).backgroundColor),'rgb(7, 15, 43)');
      for(const width of [320,360,390,430,1280]){
        await page.setViewportSize({width,height:800});
        assert.ok(await page.evaluate(()=>document.documentElement.scrollWidth<=innerWidth),'no overflow '+width);
      }
      assert.deepEqual(errors,[]);
    } finally {await browser.close();}
  });
