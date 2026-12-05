/* Synthetic Telegram identities; real local HTTP + disposable PostgreSQL.
 * Never native Telegram evidence. Every network request is intercepted.
 */
const {chromium}=require('playwright');
const http=require('node:http');
const crypto=require('node:crypto');
const fs=require('node:fs');
const path=require('node:path');
const assert=require('node:assert/strict');
const protocol=process.env.R1_HTTP_PROTOCOL ? JSON.parse(fs.readFileSync(process.env.R1_HTTP_PROTOCOL,'utf8')) : {};
const port=Number(protocol.port ?? process.env.R1_HTTP_PORT ?? 39119);
assert.ok(Number.isInteger(port)&&port>0&&port<65536,'local test port');
const botToken=protocol.bot_token ?? 'fixture';
assert.equal(botToken,'fixture','only disposable fixture bot token is permitted');
const origin='https://admin.flowgen.jcmir.ru';
const output=process.env.R1_HTTP_SCREENSHOTS ?? '/tmp/r1-frontend-http-pg-screenshots';
fs.mkdirSync(output,{recursive:true});
const diagnosticTraffic=[];
let checks=0;const check=(v,m)=>{assert.ok(v,m);checks++};
function initData(id){
 const fields={auth_date:String(Math.floor(Date.now()/1000)),query_id:'http-pg-'+crypto.randomUUID(),user:JSON.stringify({id})};
 const data=Object.keys(fields).sort().map(k=>k+'='+fields[k]).join('\n');
 const secret=crypto.createHmac('sha256','WebAppData').update(botToken).digest();
 const hash=crypto.createHmac('sha256',secret).update(data).digest('hex');
 return new URLSearchParams({...fields,hash}).toString();
}
function localRequest(url,request){
 const headers={...request.headers(),host:new URL(url).host};
 delete headers['content-length'];delete headers['accept-encoding'];
 // A canonical browser URL is carried to the exclusively loopback HTTP transport.
 return new Promise((resolve,reject)=>{
  const req=http.request({hostname:'127.0.0.1',port,path:new URL(url).pathname+new URL(url).search,method:request.method(),headers},res=>{
   const chunks=[];res.on('data',chunk=>chunks.push(chunk));res.on('end',()=>{
    const responseHeaders={};for(const [key,value] of Object.entries(res.headers))if(value!==undefined&&!['transfer-encoding','content-length','content-encoding'].includes(key))responseHeaders[key]=Array.isArray(value)?value.join(', '):value;
    resolve({status:res.statusCode,headers:responseHeaders,body:Buffer.concat(chunks)});
   });
  });req.on('error',reject);req.setTimeout(15000,()=>req.destroy(Error('Local backend timeout')));const body=request.postDataBuffer();if(body)req.write(body);req.end();
 });
}
(async()=>{
 const browser=await chromium.launch({headless:true,executablePath:process.env.CHROMIUM_PATH||'/usr/bin/chromium',args:['--no-sandbox']});
 try{
  const context=await browser.newContext({viewport:{width:390,height:844}});
  const page=await context.newPage();const pageErrors=[];const traffic=diagnosticTraffic;
  page.on('pageerror',error=>pageErrors.push(error.message));
  await context.route('**/*',async route=>{
   const url=new URL(route.request().url());
   if(url.hostname==='telegram.org'&&url.pathname==='/js/telegram-web-app.js')return route.fulfill({contentType:'application/javascript',body:`window.Telegram={WebApp:{initData:${JSON.stringify(initData(protocol.admin_telegram_id??100))},ready(){},onEvent(){},BackButton:{show(){},hide(){},onClick(){}}}};`});
   assert.equal(url.origin,origin,'only canonical fixture admin origin');
   const response=await localRequest(url.href,route.request());
   if(url.pathname.startsWith('/api/'))traffic.push({method:route.request().method(),path:url.pathname,status:response.status});
   return route.fulfill(response);
  });
  await page.goto(origin);
  await page.getByText('Подключено · административная сессия',{exact:true}).waitFor();
  check(pageErrors.length===0,'real assets executed');
  await page.click('[data-route=statistics]');await page.waitForSelector('.stats-value');
  const metrics=await page.locator('.stats-metric').allTextContents();
  check(metrics.some(text=>text.startsWith('Общая аудитория3')),'R108 audience matches fixture SQL: three distinct identities');
  check(metrics.some(text=>text.startsWith('Согласие принято3')),'R108 consent matches fixture SQL');
  check(metrics.some(text=>text.includes('Активные · все каналын/д')&&text.includes('Наблюдалось: 1')),'R108 new app launch one observed actor, unknown prior history');
  check(await page.locator('svg.stats-chart').count()===1,'R108 real HTTP/PG chart rendered');
  await page.click('[data-route=home]');
  await page.click('[data-route=communications]');
  await page.getByText('Данные загружены. Реальная доставка не включена.',{exact:true}).waitFor();
  await page.check('#comm-all');await page.fill('#comm-name','R109 isolated HTTP/PG audience');
  await page.click('#comm-preview-button');
  await page.waitForFunction(()=>document.querySelector('#comm-preview').textContent.includes('уникальных получателей: 3'));
  check((await page.textContent('#comm-preview')).includes('Ревизия: 1'),'R109 saved revision preview matches three fixture identities');
  await page.getByRole('button',{name:'Подготовить изолированную тестовую очередь',exact:true}).click();
  await page.waitForFunction(()=>document.querySelector('#comm-detail').textContent.includes('r109_queued'));
  check((await page.textContent('#comm-detail')).includes('получателей: 3'),'R109 frozen unique snapshot3');
  check((await page.textContent('#comm-detail')).includes('Принято Telegram: н/д'),'isolated queue is never reported as real Telegram acceptance');
  await page.getByRole('button',{name:'Остановить будущие этапы',exact:true}).click();
  await page.waitForFunction(()=>document.querySelector('#comm-detail').textContent.includes('Остановлено: 3'));
  check((await page.textContent('#comm-detail')).includes('stopped'),'R109 queue stopped without sending');
  await page.click('[data-route=polls]');await page.waitForFunction(()=>document.querySelector('#poll-status').textContent.includes('Данные загружены'));
  await page.click('#poll-new');await page.fill('#poll-title','R110 isolated HTTP/PG poll');await page.fill('#poll-question','Выберите вариант');await page.fill('#poll-options','Первый\nВторой');await page.check('#poll-multiple');await page.click('#poll-preview-button');
  await page.waitForSelector('#poll-test-confirm');check((await page.textContent('#poll-preview')).includes('Уникальных получателей: 3'),'R110 preview uses existing R109 unique audience');
  check(await page.getByRole('button',{name:'Выполнить изолированный тест',exact:true}).isDisabled(),'R110 requires explicit isolated confirmation');
  await page.check('#poll-test-confirm');await page.getByRole('button',{name:'Выполнить изолированный тест',exact:true}).click();
  await page.waitForFunction(()=>document.querySelector('#poll-status').textContent.includes('доставка завершена'));
  check((await page.textContent('#poll-results')).includes('изолированным транспортом: 3'),'R110 three persisted isolated responses');
  check((await page.textContent('#poll-results')).includes('Принято Telegram: н/д'),'R110 does not claim native acceptance');
  await page.click('#poll-refresh');await page.getByRole('button',{name:/R110 isolated HTTP\/PG poll · done/}).click();
  check((await page.textContent('#poll-results')).includes('Ответивших: 0'),'R110 current recorded answers agree with empty isolated answer set');
  await page.screenshot({path:path.join(output,'synthetic-real-http-pg-r110-poll.png'),fullPage:true});
  await page.click('[data-route=home]');await page.click('[data-route=communications]');await page.click('[data-route=broadcasts]');await page.waitForFunction(()=>document.querySelector('#broadcast-status').textContent.includes('Данные загружены'));
  await page.click('#broadcast-new');await page.fill('#broadcast-title','R111 isolated HTTP/PG message');await page.fill('#broadcast-text','Hello — сообщение с альбомом');await page.locator('#broadcast-text').evaluate(e=>e.setSelectionRange(0,5));await page.click('[data-format=bold]');
  await page.click('#broadcast-media-load');await page.waitForSelector('#broadcast-library button');await page.locator('#broadcast-library button').nth(0).click();await page.locator('#broadcast-library button').nth(1).click();await page.click('#broadcast-add-button');await page.fill('[data-button-field=label]','Открыть');await page.fill('[data-button-field=url]','https://flowgen.jcmir.ru/');
  await page.click('#broadcast-preview-button');await page.waitForSelector('#broadcast-test-confirm');
  check(await page.textContent('#broadcast-preview strong')==='Hello','R111 typed entities render formatted text');check(await page.locator('#broadcast-preview img').count()===2,'R111 owned PG media renders both album items');check((await page.textContent('#broadcast-preview')).includes('Уникальных получателей: 3'),'R111 same R109 audience snapshot');check(await page.getByRole('button',{name:'Выполнить изолированную доставку',exact:true}).isDisabled(),'R111 requires explicit confirmation');
  await page.check('#broadcast-test-confirm');await page.getByRole('button',{name:'Выполнить изолированную доставку',exact:true}).click();await page.waitForFunction(()=>document.querySelector('#broadcast-status').textContent.includes('доставка завершена'));
  check((await page.textContent('#broadcast-results')).includes('изолированным транспортом: 3'),'R111 accepted isolated album/companion for three recipients');check((await page.textContent('#broadcast-results')).includes('Сообщение с кнопками: Принято транспортом · 3'),'R111 stage receipts persisted separately');check((await page.textContent('#broadcast-results')).includes('Принято Telegram: н/д'),'R111 never claims native acceptance');
  await page.click('#broadcast-refresh');await page.getByRole('button',{name:/R111 isolated HTTP\/PG message · Очередь завершена|R111 isolated HTTP\/PG message · Завершена/}).click();
  await page.screenshot({path:path.join(output,'synthetic-real-http-pg-r111-broadcast.png'),fullPage:true});


  await page.click('[data-route=home]');

  await page.getByRole('button',{name:'Администраторы Администраторы и допуск пилота'}).click();
  await page.getByRole('button',{name:'Администраторы',exact:true}).click();
  await page.getByText('Список загружен',{exact:false}).waitFor();
  check(await page.locator('#roster-list code').filter({hasText:/^100$/}).count()===1,'protected owner100 from PostgreSQL');
  check(await page.locator('#roster-list code').filter({hasText:/^101$/}).count()===1,'active admin101 from PostgreSQL');
  await page.locator('#access-id').fill('103');await page.locator('#access-reason').fill('Disposable browser integration pending assignment');
  const beforeAdds=traffic.filter(x=>x.method==='POST'&&x.path==='/api/v1/admin/admins').length;
  await page.locator('#access-review').click();check(traffic.filter(x=>x.method==='POST'&&x.path==='/api/v1/admin/admins').length===beforeAdds,'review does not mutate');
  await page.locator('#confirm-submit').click();await page.getByText('Изменение подтверждено сервером',{exact:false}).waitFor();
  const pending=page.locator('#roster-list li').filter({has:page.locator('code',{hasText:/^103$/})});
  await pending.waitFor();check((await pending.textContent()).includes('Ожидает регистрации'),'103 added pending without materialization');check(await pending.getByRole('button',{name:'Отозвать доступ'}).isEnabled(),'pending assignment is revocable before registration');
  await page.screenshot({path:path.join(output,'synthetic-real-http-pg-admin-pending.png'),fullPage:true});
  const pendingRoute='/api/v1/admin/admins/by-telegram-id/103/revoke';
  const beforePendingRevokes=traffic.filter(x=>x.method==='POST'&&x.path===pendingRoute).length;
  check((await page.locator('#roster-status').textContent()).includes('Изменение подтверждено сервером'),'prior grant receipt visible before pending revoke review');
  await pending.getByRole('button',{name:'Отозвать доступ'}).click();
  check(await page.locator('#access-id').inputValue()==='103','pending review keeps canonical Telegram ID');
  check(await page.locator('#access-id').evaluate(e=>e.readOnly),'pending review does not fabricate or change target');
  await page.locator('#access-reason').fill('Disposable integration revoke pending admin103');await page.locator('#access-review').click();
  check((await page.locator('#confirm-summary').textContent()).includes('Отозвать доступ: 103'),'pending review explicitly describes revoke');
  check(traffic.filter(x=>x.method==='POST'&&x.path===pendingRoute).length===beforePendingRevokes,'pending review sends no mutation');
  check(await page.locator('#roster-status').textContent()==='Новое изменение ожидает подтверждения. Команда ещё не отправлена.','pending revoke review replaces prior grant success before backend confirmation');
  await page.screenshot({path:path.join(output,'synthetic-real-http-pg-pending-revoke-review.png'),fullPage:true});
  const receiptResponse=page.waitForResponse(response=>new URL(response.url()).pathname===pendingRoute&&response.request().method()==='POST');
  await page.locator('#confirm-submit').click();
  const revokedResponse=await receiptResponse;check(revokedResponse.status()===200,'API139 confirms pending revoke');
  const receiptEnvelope=await revokedResponse.json();const receipt=receiptEnvelope.data;
  check(receipt.telegram_id==='103'&&receipt.user_id===null,'API139 receipt preserves Telegram target without phantom UUID');
  check(receipt.state==='revoked'&&receipt.active===false&&typeof receipt.revision==='string','API139 returns canonical revoked Member receipt');
  const revokeRequest=revokedResponse.request();const revokeBody=revokeRequest.postDataJSON();
  check(JSON.stringify(Object.keys(revokeBody).sort())===JSON.stringify(['expected_revision','reason']),'API139 browser sends ReasonRevision only');
  check(!!revokeRequest.headers()['idempotency-key']&&!!revokeRequest.headers()['x-request-id'],'API139 browser supplies operation and request IDs');
  await page.getByText('Изменение подтверждено сервером',{exact:false}).waitFor();
  check((await pending.textContent()).includes('Доступ отозван'),'pending revoke persisted and rendered from server');
  check(await pending.getByRole('button',{name:'Отозвать доступ'}).count()===0,'revoked pending assignment cannot be revoked again from UI');
  await page.screenshot({path:path.join(output,'synthetic-real-http-pg-pending-revoked.png'),fullPage:true});

  const admin101=page.locator('#roster-list li').filter({has:page.locator('code',{hasText:/^101$/})});
  await admin101.getByRole('button',{name:'Отозвать доступ'}).click();
  check(await page.locator('#access-id').inputValue()==='101','revoke target selected');check(await page.locator('#access-id').evaluate(e=>e.readOnly),'target cannot be changed after row selection');
  await page.locator('#access-reason').fill('Disposable integration revoke admin101');await page.locator('#access-review').click();await page.locator('#confirm-submit').click();await page.getByText('Изменение подтверждено сервером',{exact:false}).waitFor();
  check((await admin101.textContent()).includes('Доступ отозван'),'101 revoke persisted and rendered');
  check(traffic.some(x=>x.method==='POST'&&/^\/api\/v1\/admin\/admins\/[0-9a-f-]{36}\/revoke$/.test(x.path)&&x.status===200),'materialized admin still uses compatible API06 UUID route');
  await page.locator('#admin-back').click();await page.getByRole('button',{name:'Участники пилота',exact:true}).click();
  await page.getByText('Список загружен',{exact:false}).waitFor();check(await page.locator('#policy-current').textContent()==='Закрытый пилот','private policy read');
  await page.locator('#policy-mode').selectOption('public');await page.locator('#policy-reason').fill('Disposable integration policy CAS');await page.locator('#policy-review').click();await page.locator('#confirm-submit').click();await page.getByText('Изменение подтверждено сервером',{exact:false}).waitFor();
  check(await page.locator('#policy-current').textContent()==='Публичный доступ','policy CAS persisted and rendered');
  await page.screenshot({path:path.join(output,'synthetic-real-http-pg-policy-success.png'),fullPage:true});
  // Exercise a real server stale-revision error through the UI's reviewed command.
  await page.locator('#access-id').fill('104');await page.locator('#access-reason').fill('Disposable integration stale CAS');await page.locator('#access-review').click();
  const stored=await page.evaluate(()=>JSON.parse(sessionStorage.getItem('miniapp.admin.session')).token);
  const policy=await page.evaluate(async token=>{const r=await fetch('/api/v1/admin/admission-policy',{headers:{Authorization:'Bearer '+token,'X-Contract-Version':'r1'}});return (await r.json()).data},stored);
  const changed=await page.evaluate(async ({token,revision})=>{const r=await fetch('/api/v1/admin/admission-policy',{method:'PUT',headers:{Authorization:'Bearer '+token,'Content-Type':'application/json','X-Contract-Version':'r1','X-Request-ID':crypto.randomUUID(),'Idempotency-Key':crypto.randomUUID()},body:JSON.stringify({mode:'private',expected_revision:revision,reason:'Disposable concurrent policy update'})});return r.status},{token:stored,revision:policy.revision});
  check(changed===200,'concurrent update accepted by real backend');
  await page.locator('#confirm-submit').click();await page.getByText('Данные изменились или запись защищена.',{exact:false}).waitFor();check(await page.locator('#confirm-submit').isDisabled(),'stale CAS blocks repeat');
  await page.screenshot({path:path.join(output,'synthetic-real-http-pg-stale-error.png'),fullPage:true});
  check(pageErrors.length===0,'no page errors');check(traffic.some(x=>x.status===409),'real HTTP409 recorded');
  // R112: actual HTTP and PostgreSQL, still offline synthetic provider test.
  await page.keyboard.press('Escape');await page.locator('[data-route=home]').click();await page.locator('[data-route=provider-settings]').click();await page.locator('[data-route=providers]').click();
  await page.waitForFunction(()=>document.querySelector('#provider-status').textContent.includes('Данные загружены.'));
  for(const [index,kind] of ['sync_json','async_json','multipart'].entries()){
   await page.locator('#provider-new').click();await page.locator('#provider-kind').selectOption(kind);
   await page.locator('#provider-key').fill('browser'+index);await page.locator('#provider-title').fill('Synthetic HTTP '+kind);await page.locator('#provider-reason').fill('Disposable HTTP provider fixture');
   await page.locator('#provider-save').click();await page.waitForFunction(()=>document.querySelector('#provider-status').textContent.includes('Черновик сохранён.'));
   await page.locator('#provider-check').click();await page.waitForFunction(()=>document.querySelector('#provider-status').textContent.includes('Конфигурация проверена.'));
   check((await page.locator('#provider-validation').textContent()).includes('network_used'),'R112 exact saved preview rendered');
   await page.locator('#provider-test').click();await page.locator('#provider-confirm:not([hidden])').waitFor();
   check(await page.locator('#provider-publish').isDisabled(),'R112 explicit publication confirmation');
   check((await page.locator('#provider-fixture').textContent()).includes('paid_jobs_created'),'R112 offline fixture records no paid job');
   await page.locator('#provider-approve').check();await page.locator('#provider-publish').click();await page.waitForFunction(()=>document.querySelector('#provider-status').textContent.includes('Изменение подтверждено сервером.'));
   check((await page.locator('#provider-detail').textContent()).includes('published'),'R112 canonical published registry persisted');
   check((await page.locator('#provider-detail').textContent()).includes('н/д'),'R112 absent real catalogue/balance stays unavailable');
  }
  await page.locator('#provider-reason').fill('Synthetic provider pause');await page.getByRole('button',{name:'Отключить подключение',exact:true}).click();await page.waitForFunction(()=>document.querySelector('#provider-status').textContent.includes('Изменение подтверждено сервером.'));await page.getByRole('button',{name:'Включить подключение',exact:true}).waitFor();
  check((await page.locator('#provider-detail').textContent()).includes('disabled'),'R112 disable persisted');
  await page.locator('#provider-reason').fill('Synthetic provider restore');await page.getByRole('button',{name:'Включить подключение',exact:true}).click();await page.waitForFunction(()=>document.querySelector('#provider-status').textContent.includes('Изменение подтверждено сервером.'));await page.getByRole('button',{name:'Отключить подключение',exact:true}).waitFor();
  check((await page.locator('#provider-detail').textContent()).includes('published'),'R112 enable persisted');
  await page.screenshot({path:path.join(output,'r112-real-http-pg-provider.png'),fullPage:true});
  // R113: identical display_name with distinct binding_id, masked secret metadata, n/a balance/catalog, explicit archive + history preservation.
  await page.locator('#provider-new').click();await page.locator('#provider-kind').selectOption('sync_json');
  await page.locator('#provider-key').fill('browser-dup');await page.locator('#provider-title').fill('Synthetic HTTP sync_json');await page.locator('#provider-reason').fill('R113 duplicate display_name binding');
  await page.locator('#provider-save').click();await page.waitForFunction(()=>document.querySelector('#provider-status').textContent.includes('Черновик сохранён.'));
  await page.locator('#provider-check').click();await page.waitForFunction(()=>document.querySelector('#provider-status').textContent.includes('Конфигурация проверена.'));
  await page.locator('#provider-test').click();await page.locator('#provider-confirm:not([hidden])').waitFor();
  await page.locator('#provider-approve').check();await page.locator('#provider-publish').click();await page.waitForFunction(()=>document.querySelector('#provider-status').textContent.includes('Изменение подтверждено сервером.'));
  const providerButtons=await page.locator('#provider-list button').allTextContents();
  check(providerButtons.some(t=>t.includes('Synthetic HTTP sync_json')&&t.includes('ID browser0')),'R113 original browser0 binding listed with display_name');
  check(providerButtons.some(t=>t.includes('Synthetic HTTP sync_json')&&t.includes('ID browser-dup')),'R113 duplicate display_name binding listed with distinct binding_id');
  const dupDetail=await page.locator('#provider-detail').textContent();
  check(dupDetail.includes('ID browser-dup'),'R113 detail shows distinct binding_id');
  check(dupDetail.includes('секрет: не используется')||dupDetail.includes('(значение скрыто)'),'R113 secret metadata masked');
  check(dupDetail.includes('н/д'),'R113 unrefreshed balance and catalog stay unavailable');
  await page.locator('#provider-reason').fill('R113 explicit archive duplicate binding');
  await page.getByRole('button',{name:'Архивировать подключение',exact:true}).click();
  await page.locator('#provider-archive-confirm:not([hidden])').waitFor();
  check(await page.locator('#provider-archive-submit').isDisabled(),'R113 archive requires explicit checkbox confirmation');
  await page.locator('#provider-archive-approve').check();await page.locator('#provider-archive-submit').click();
  await page.waitForFunction(()=>document.querySelector('#provider-status').textContent.includes('Изменение подтверждено сервером.'));
  const archivedDetail=await page.locator('#provider-detail').textContent();
  check(archivedDetail.includes('archived'),'R113 archived state persisted');
  check(archivedDetail.includes('Подключение в архиве: новые задания запрещены, история и прошлые работы сохранены.'),'R113 archived read-only notice displayed');
  check(await page.locator('#provider-form').isHidden(),'R113 archived provider hides edit form');
  check((await page.locator('#provider-history').textContent()).includes('История версий')&&(await page.locator('#provider-history').textContent()).includes('provider.archive'),'R113 archived provider preserves version and audit history');
  await page.screenshot({path:path.join(output,'r113-real-http-pg-provider-archived.png'),fullPage:true});
  // R1-21 publication only in this guarded disposable fixture, never VDS legal text.
  await page.keyboard.press('Escape');await page.locator('[data-route=home]').click();await page.locator('[data-route=legal]').click();
  await page.getByText('Опубликованная версия загружена.',{exact:false}).waitFor();
  const original=await page.locator('#legal-markdown').inputValue();
  await page.locator('#legal-markdown').fill(original+'\n\nSynthetic HTTP/PG browser legal edition.\n');
  await page.locator('#legal-reason').fill('Disposable synthetic legal publication');await page.locator('#legal-preview').click();
  await page.locator('#legal-review:not([hidden])').waitFor();
  check(await page.locator('#legal-publish').isDisabled(),'R121 publication requires explicit confirmation');
  check((await page.locator('#legal-diff').textContent()).includes('Synthetic HTTP/PG browser legal edition.'),'R121 saved preview shows exact change');
  await page.locator('#legal-approve').check();await page.locator('#legal-publish').click();
  await page.locator('#admin-consent:not([hidden])').waitFor();
  check(await page.locator('#admin-accept-consent').isDisabled(),'R121 changed authority requires both document acknowledgements');
  await page.locator('#admin-terms-read').check();await page.locator('#admin-privacy-read').check();await page.locator('#admin-accept-consent').click();
  await page.getByText('Опубликованная версия загружена.',{exact:false}).waitFor();
  check((await page.locator('#legal-current').textContent()).includes('Synthetic HTTP/PG browser legal edition.'),'R121 publish persisted, exact new consent restores ADMIN');
  await page.locator('#legal-export').click();await page.locator('#legal-export-content:not([hidden])').waitFor();
  check((await page.locator('#legal-export-content').textContent()).includes('legal_consent_events'),'R121 export contains persisted consent history');
  await page.screenshot({path:path.join(output,'synthetic-real-http-pg-r121-publication-consent.png'),fullPage:true});
  fs.writeFileSync(path.join(output,'result.json'),JSON.stringify({status:'PASS',assertions:checks,traffic,evidence:'SYNTHETIC_IDENTITIES_REAL_LOOPBACK_HTTP_DISPOSABLE_PG_NATIVE_NOT_RUN'},null,2));
  console.log(JSON.stringify({status:'PASS',assertions:checks,output,evidence:'SYNTHETIC_IDENTITIES_REAL_LOOPBACK_HTTP_DISPOSABLE_PG_NATIVE_NOT_RUN'}));
  await context.close();
 }finally{await browser.close();}
})().catch(error=>{console.error(error);console.error(JSON.stringify({status:'FAIL',traffic:diagnosticTraffic,evidence:'SYNTHETIC_IDENTITIES_REAL_LOOPBACK_HTTP_DISPOSABLE_PG_NATIVE_NOT_RUN'}));process.exitCode=1});
