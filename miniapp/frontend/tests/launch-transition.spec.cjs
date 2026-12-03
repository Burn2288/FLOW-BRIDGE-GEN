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
  const calls = [], requests = [], status = {textContent:''};
  let now = 100;
  const sdk = {openTelegramLink(link) { calls.push(link); if (options.sdkThrows) throw Error('private error'); }};
  for (const key of ['initData','initDataUnsafe','sendData']) Object.defineProperty(sdk,key,{get(){throw Error('forbidden SDK access');}});
  const window = options.noSdk ? {} : {Telegram:{WebApp:sdk}};
  const location = {origin,pathname:'/_native/transition/user',search:'',...options.location};
  Object.defineProperty(location,'hash',{get(){throw Error('launch fragment must not be read');}});
  const context = vm.createContext({window, document:{getElementById(){return status;}}, location,
    performance:{now:()=>now}, AbortSignal,
    fetch:async (...args)=>{requests.push(args); if(options.networkError) throw Error('private error');
      return {ok:!options.httpError,json:async()=>{now+=options.delay||0;return options.config ?? config;}};},
  });
  vm.runInContext(source,context);
  vm.runInContext(source,context); // repeated script evaluation must not retry
  await new Promise(resolve=>setImmediate(resolve));
  return {calls,requests,status};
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
