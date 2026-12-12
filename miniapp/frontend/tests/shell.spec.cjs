/* Browser-only synthetic fixtures. No Telegram/native/live API evidence. */
const {chromium} = require('playwright');
const fs = require('fs');
const path = require('path');
const assert = require('node:assert/strict');
const base = path.resolve(__dirname,'..');
const artifacts = process.env.R1_SCREENSHOTS || '/tmp/r1-frontend-screenshots';
fs.mkdirSync(artifacts,{recursive:true});
const sdk = `window.fixtureBack={visible:false,callback:null};window.Telegram={WebApp:{initData:'synthetic-browser-fixture',ready(){},onEvent(){},safeAreaInset:{top:8,bottom:12},contentSafeAreaInset:{top:16,bottom:8},BackButton:{show(){fixtureBack.visible=true},hide(){fixtureBack.visible=false},onClick(f){fixtureBack.callback=f}}}};`;
(async()=>{
 const browser=await chromium.launch({headless:true,executablePath:process.env.CHROMIUM_PATH || '/usr/bin/chromium',args:['--no-sandbox']});
 const failures=[]; let assertions=0;
 const check=(value,message)=>{assert.ok(value,message);assertions++};
 async function setup(admin=false,behavior={}) {
  const context=await browser.newContext({viewport:{width:390,height:844}});const page=await context.newPage();
  const errors=[];page.on('pageerror',e=>errors.push(e.message));
  let mutationCount=0;let rev='1';let added=false;let pendingRevoked=false;let activeRevoked=false;
  const requests=[];let releaseMutation;
  const mutationGate=behavior.delayed ? new Promise(resolve=>{releaseMutation=resolve}) : Promise.resolve();
  await context.route('**/*',async r=>{
   const u=new URL(r.request().url());
   if(u.hostname==='telegram.org')return r.fulfill({contentType:'application/javascript',body:sdk});
   if(u.pathname.startsWith('/api/')){
    let data;
    if(u.pathname==='/api/v1/session')data=admin?{data:r.request().method()==='POST'?{scope:'admin',token:'synthetic-admin'}:{scope:'admin',telegram_id:'123',user_id:'00000000-0000-4000-8000-000000000123'}}:{token:'synthetic-user',expires_in:3600};
    else if(u.pathname==='/api/v1/wallet')data={available:0,reserved:0};
    else if(u.pathname==='/api/v1/catalogue')data={models:[],availability:{}};
    else if(u.pathname==='/api/v1/settings')data={theme:'dark'};
    else if(u.pathname==='/api/v1/jobs')data={jobs:[]};
    else if(u.pathname==='/api/v1/works' && u.searchParams.has('kind')){
     const offset=Number(u.searchParams.get('cursor')||0),total=behavior.works||0;
     data={items:Array.from({length:Math.max(0,Math.min(5,total-offset))},(_,i)=>({id:String(offset+i+1),kind:'image',excerpt:'Synthetic work '+(offset+i+1),prompt:'Synthetic work '+(offset+i+1),created_at:'2026-01-01T00:00:00Z',model:{model_id:'fixture',title:'Synthetic model'},status:'succeeded',inputs:{},price:{amount:null,unit:null,funding:'unknown',source:'legacy_unknown'},media:{state:'missing',download_path:null}})),next_cursor:offset+5<total?String(offset+5):null,as_of:'2026-01-01T00:00:00Z'};
    }
    else if(u.pathname==='/api/v1/works'){ const offset=Number(u.searchParams.get('page')||0)*10; data={works:Array.from({length:Math.max(0,Math.min(10,(behavior.works||0)-offset))},(_,i)=>({id:String(offset+i+1),kind:'image',model:'Synthetic model',status:'succeeded',price:null,prompt:'Synthetic work '+(offset+i+1)}))}; }
    else if(u.pathname.startsWith('/api/v1/admin/')){
     if(behavior.revoked)return r.fulfill({status:401,json:{error:{code:'SESSION_EXPIRED'}}});
    if(u.pathname==='/api/v1/admin/admission-policy' && r.request().method()==='GET')return r.fulfill({json:{data:{mode:'private',revision:rev}}});
    if(behavior.error)return r.fulfill({status:503,json:{error:'synthetic outage'}});
     if(r.request().method()==='POST'){
      mutationCount++;const body=r.request().postDataJSON();
      requests.push({path:u.pathname,body,key:r.request().headers()['idempotency-key'],requestId:r.request().headers()['x-request-id']});
      await mutationGate;
check(body.telegram_id==='456' || u.pathname.endsWith('/revoke'),'ID preserved as string');check(body.expected_revision===rev,'review binds revision');check(!!r.request().headers()['idempotency-key'],'operation ID');check(body.reason==='Synthetic fixture test','reason snapshot');
      if(behavior.conflict)return r.fulfill({status:409,json:{error:'revision conflict'}});
      if(behavior.unknown)return r.abort();
      if(u.pathname==='/api/v1/admin/admins/by-telegram-id/789/revoke'){
       pendingRevoked=true;data={telegram_id:'789',user_id:null,state:'revoked',active:false,protected_owner:false,revision:String(Number(rev)+1),updated_at:'2026-12-02T00:00:00Z'};
      }else if(u.pathname==='/api/v1/admin/admins/00000000-0000-4000-8000-000000000456/revoke'){
       activeRevoked=true;data={telegram_id:'456',user_id:'00000000-0000-4000-8000-000000000456',state:'revoked',active:false,protected_owner:false,revision:String(Number(rev)+1)};
      }else {added=true;data={revision:String(Number(rev)+1)};}rev=data.revision;
     }else data={next_cursor:null,as_of:'2026-12-02T00:00:00Z',items:behavior.empty && u.searchParams.get('limit')!=='1'?[]:[{telegram_id:'123',user_id:'00000000-0000-4000-8000-000000000123',state:'active',active:true,revision:rev,protected_owner:true}, ...(behavior.pending?[{telegram_id:'789',user_id:null,state:pendingRevoked?'revoked':'pending',active:!pendingRevoked,revision:rev,protected_owner:false}]:[]),...(added?[{telegram_id:'456',user_id:'00000000-0000-4000-8000-000000000456',state:activeRevoked?'revoked':'active',active:!activeRevoked,revision:rev,protected_owner:false}]:[])]};
    }else return r.fulfill({status:404,json:{error:'unimplemented synthetic endpoint'}});
    return r.fulfill({json:data});
   }
   const filename=u.pathname==='/'?(admin?'admin.html':'index.html'):u.pathname.replace('/assets/','');
   const local=path.join(base,filename);
   if(fs.existsSync(local)&&fs.statSync(local).isFile())return r.fulfill({path:local,contentType:filename.endsWith('.js')?'application/javascript':filename.endsWith('.css')?'text/css':'text/html'});
   return r.fulfill({status:404,body:'fixture missing'});
  });
  await page.goto(admin?'https://admin.flowgen.jcmir.ru':'https://flowgen.jcmir.ru');
  await page.waitForFunction(()=>document.querySelector('.notice').textContent.includes('Подключено'));
  return {page,context,errors,requests,releaseMutation,mutations:()=>mutationCount};
 }
 async function screenshot(page,name){await page.screenshot({path:path.join(artifacts,name+'.png'),fullPage:true});}
 for(const admin of [false,true]){
  const f=await setup(admin);const p=f.page;
  for(const width of [320,360,390,430,1280]){
   await p.setViewportSize({width,height:900});
   check(await p.evaluate(()=>document.documentElement.scrollWidth<=innerWidth),'no overflow '+width);
   check(await p.locator('main > section:visible h1').count()===1,'one visible heading');
   await screenshot(p,`${admin?'admin':'user'}-${width}-synthetic-home`);
  }
  check(f.errors.length===0,'no script errors: '+f.errors.join(','));
  check(await p.evaluate(()=>getComputedStyle(document.documentElement).getPropertyValue('--telegram-safe-top').trim())==='16px','max safe inset adapter');
  if(!admin){
   await p.locator('.fb-bottom-nav [data-nav-panel=studio]').click();check(await p.evaluate(()=>fixtureBack.visible),'native back adapter shows');
   await p.getByRole('button',{name:'Каталог моделей'}).click();check(await p.locator('#catalogue-empty').isVisible(),'empty catalogue');
   await p.evaluate(()=>fixtureBack.callback());check(await p.locator('#studio').isVisible(),'native back returns parent');
   await p.getByRole('button',{name:'Мои работы',exact:true}).click();check(await p.locator('#work-library [data-library-kind]').count()===4,'four library categories');
   await screenshot(p,'user-synthetic-empty-library');
   check(await p.getByRole('button',{name:'Администрирование',exact:true}).count()===0,'no admin control on user surface');
   await p.getByRole('button',{name:'Главная'}).click();check(!await p.evaluate(()=>fixtureBack.visible),'back hidden on home');
  }else{
   check(await p.getByRole('button',{name:'Рассылки и опросы Конструктор и аудитория'}).isEnabled(),'communication entry implemented');
   await p.getByRole('button',{name:'Администраторы Администраторы и допуск пилота'}).click();
   await p.getByRole('button',{name:'Администраторы',exact:true}).click();await p.getByText('Список загружен',{exact:false}).waitFor();
   await p.locator('#access-id').fill('456');await p.locator('#access-reason').fill('Synthetic fixture test');
   await p.getByRole('button',{name:'Проверить предоставление'}).click();check(await p.locator('#access-confirm').isVisible(),'review opens');check(f.mutations()===0,'review no mutation');
   check(await p.evaluate(()=>document.activeElement.id)==='confirm-cancel','focus safe cancel');
   await p.keyboard.press('Escape');check(!await p.locator('#access-confirm').isVisible(),'escape closes');check(await p.evaluate(()=>document.activeElement.id)==='access-review','restores focus');
   for(const width of [320,360,390,430]){
    await p.setViewportSize({width,height:900});
    check(await p.evaluate(()=>document.documentElement.scrollWidth<=innerWidth),'roster reflow '+width);
    await p.getByRole('button',{name:'Проверить предоставление'}).click();
    check(await p.locator('#access-confirm').evaluate(e=>e.getBoundingClientRect().width<=innerWidth),'dialog reflow '+width);
    await screenshot(p,'admin-'+width+'-synthetic-review');await p.keyboard.press('Escape');
   }
   await p.setViewportSize({width:320,height:900});await p.addStyleTag({content:'html{font-size:200%}'});
   check(await p.evaluate(()=>document.documentElement.scrollWidth<=innerWidth),'200 percent text reflow');await screenshot(p,'admin-320-synthetic-large-text');await p.locator('style').last().evaluate(e=>e.remove());
   await p.getByRole('button',{name:'Проверить предоставление'}).click();await screenshot(p,'admin-synthetic-review');
   await p.getByRole('button',{name:'Подтвердить',exact:true}).click();await p.getByText('Изменение подтверждено сервером',{exact:false}).waitFor();check(f.mutations()===1,'single durable mutation');
   await screenshot(p,'admin-synthetic-success');
   const active=p.locator('#roster-list li').filter({has:p.locator('code',{hasText:/^456$/})});
   check((await p.locator('#roster-status').textContent()).includes('Изменение подтверждено сервером'),'previous grant receipt visible before a new review');
   await active.getByRole('button',{name:'Отозвать доступ',exact:true}).click();await p.locator('#access-reason').fill('Synthetic fixture test');await p.locator('#access-review').click();
   check(await p.locator('#roster-status').textContent()==='Новое изменение ожидает подтверждения. Команда ещё не отправлена.','new revoke review replaces previous success with unconfirmed state');
   check(f.mutations()===1,'new revoke review does not send a command');
   await p.locator('#confirm-submit').click();
   await p.getByText('Изменение подтверждено сервером',{exact:false}).waitFor();
   check(f.requests.at(-1).path==='/api/v1/admin/admins/00000000-0000-4000-8000-000000000456/revoke','materialized admin preserves API06 UUID transport');
   check((await active.textContent()).includes('Доступ отозван'),'active revoke rendered from confirmed server state');
  }
  await f.context.close();
 }
 for(const mode of ['error','empty','conflict','unknown']){
  const f=await setup(true,{[mode]:true});const p=f.page;
  await p.getByRole('button',{name:'Администраторы Администраторы и допуск пилота'}).click();await p.getByRole('button',{name:'Администраторы',exact:true}).click();
  if(mode==='error'){await p.getByText('Операция не подтверждена сервером.',{exact:true}).waitFor();check(await p.locator('#access-review').isDisabled(),'failure blocks mutation');}
  else if(mode==='empty'){await p.getByText('Записей по запросу нет.').waitFor();}
  else{
   await p.getByText('Список загружен',{exact:false}).waitFor();await p.locator('#access-id').fill('456');await p.locator('#access-reason').fill('Synthetic fixture test');await p.locator('#access-review').click();await p.locator('#confirm-submit').click();
   await p.getByText('Закройте окно и обновите список перед новым изменением.',{exact:false}).waitFor();check(f.mutations()===1,'failed mutation no automatic repeat');check(await p.locator('#confirm-submit').isDisabled(),'unknown/stale confirm disabled');
  }
  await screenshot(p,'admin-synthetic-'+mode);await f.context.close();
 }

 for(const count of [0,1,5,6,10,11]){
  const f=await setup(false,{works:count});const p=f.page;
  await p.locator('.fb-bottom-nav [data-nav-panel=studio]').click();await p.getByRole('button',{name:'Мои работы',exact:true}).click();
  await p.locator('[data-library-kind=image]').click();
  let seen=0;
  for(let displayPage=0;displayPage<3;displayPage++){
   const firstId=displayPage*5+1;
   if(firstId<=count)await p.locator('[data-work-id="'+firstId+'"]').waitFor();
   else await p.locator('#work-list-status').getByText('Работ пока нет.',{exact:true}).waitFor();
   const items=await p.locator('#work-list-items button[data-work-id]').count();check(items<=5,'library max5 count '+count);seen+=items;
   if(await p.locator('#work-list-next').isHidden())break;
   await p.locator('#work-list-next').click();
  }
  check(seen===count,'all works reachable '+count);await f.context.close();
 }
 for(const outcome of ['success','conflict','unknown']){
  const f=await setup(true,{pending:true,delayed:outcome==='success',[outcome]:outcome!=='success'});const p=f.page;
  await p.getByRole('button',{name:'Администраторы Администраторы и допуск пилота'}).click();await p.getByRole('button',{name:'Администраторы',exact:true}).click();await p.getByText('Список загружен',{exact:false}).waitFor();
  const pending=p.locator('#roster-list li').filter({has:p.locator('code',{hasText:/^789$/})});
  check((await pending.textContent()).includes('Ожидает регистрации'),'pending state distinct before registration');
  check(await pending.getByRole('button',{name:'Отозвать доступ',exact:true}).isEnabled(),'pending assignment can be revoked before registration');
  check(await p.getByRole('button',{name:'Отозвать доступ',exact:true}).first().isDisabled(),'owner protected in UI');
  await pending.getByRole('button',{name:'Отозвать доступ',exact:true}).click();
  check(await p.locator('#access-id').inputValue()==='789','pending numeric target shown');check(await p.locator('#access-id').evaluate(e=>e.readOnly),'pending target locked during review');
  await p.locator('#access-reason').fill('Synthetic fixture test');await p.locator('#access-review').click();
  check((await p.locator('#confirm-summary').textContent()).includes('Отозвать доступ: 789'),'pending review describes revoke');
  check(f.mutations()===0,'pending review does not mutate');
  check(await p.locator('#roster-status').textContent()==='Новое изменение ожидает подтверждения. Команда ещё не отправлена.','pending review explicitly remains unconfirmed before backend command');
  if(outcome==='success')await screenshot(p,'admin-synthetic-pending-revoke-review');
  await p.locator('#confirm-submit').click();
  if(outcome==='success'){
   await p.getByText('Сохранение…',{exact:true}).waitFor();
   check(!(await p.locator('#roster-status').textContent()).includes('подтверждено'),'pending revoke never succeeds before backend response');
   check(await p.locator('#confirm-submit').isDisabled(),'pending command cannot double confirm');
   f.releaseMutation();await p.getByText('Изменение подтверждено сервером',{exact:false}).waitFor();
   check((await pending.textContent()).includes('Доступ отозван'),'revoked pending assignment shown from server read');
   check(await pending.getByRole('button',{name:'Отозвать доступ',exact:true}).count()===0,'revoked assignment has no revoke action');
   await screenshot(p,'admin-synthetic-pending-revoked');
  }else{
   await p.getByText('Закройте окно и обновите список перед новым изменением.',{exact:false}).waitFor();
   check(await p.locator('#confirm-submit').isDisabled(),'pending stale or unknown confirmation disabled');
   check(!(await p.locator('#roster-status').textContent()).includes('Изменение подтверждено сервером'),'pending error never fake success');
   check((await pending.textContent()).includes('Ожидает регистрации'),'unconfirmed pending assignment not optimistically revoked');
   if(outcome==='unknown'){
    await p.locator('#confirm-cancel').click();await p.locator('#roster-reload').click();await p.getByText('Список загружен',{exact:false}).waitFor();
    check(f.mutations()===1,'unknown pending outcome reconciled by read without replay');
    await pending.getByRole('button',{name:'Отозвать доступ',exact:true}).click();await p.locator('#access-review').click();await p.locator('#confirm-submit').click();
    await p.getByText('Закройте окно и обновите список перед новым изменением.',{exact:false}).waitFor();
    check(f.requests.length===2&&f.requests[0].key===f.requests[1].key,'explicit same-payload retry keeps pending operation key');
   }
  }
  const request=f.requests[0];
  check(request.path==='/api/v1/admin/admins/by-telegram-id/789/revoke','pending uses approved API139 numeric route');
  check(JSON.stringify(Object.keys(request.body).sort())===JSON.stringify(['expected_revision','reason']),'pending revoke only ReasonRevision body');
  check(!!request.key&&!!request.requestId,'pending revoke includes operation and request IDs');
  await f.context.close();
 }

 {
  const f=await setup(true);const p=f.page;
  await p.getByRole('button',{name:'Администраторы Администраторы и допуск пилота'}).click();await p.getByRole('button',{name:'Участники пилота',exact:true}).click();await p.getByText('Закрытый пилот',{exact:true}).first().waitFor();
  await p.locator('#policy-mode').selectOption('public');await p.locator('#policy-reason').fill('Synthetic fixture test');await p.locator('#policy-review').click();
  check((await p.locator('#confirm-summary').textContent()).includes('Публичный доступ'),'policy review explicit impact');check(f.mutations()===0,'policy review no mutation');await p.keyboard.press('Escape');await screenshot(p,'admin-synthetic-pilot-policy');await f.context.close();
 }
 {
  const f=await setup(true,{revoked:true});const p=f.page;
  await p.getByRole('button',{name:'Администраторы Администраторы и допуск пилота'}).click();await p.getByRole('button',{name:'Администраторы',exact:true}).click();await p.getByText('Доступ недоступен или отозван.',{exact:false}).first().waitFor();
  check(await p.locator('#access-review').isDisabled(),'revoked session disables mutation');check(await p.evaluate(()=>sessionStorage.getItem('miniapp.admin.session'))===null,'revoked token removed');await screenshot(p,'admin-synthetic-revoked');await f.context.close();
 }
 await browser.close();console.log(JSON.stringify({status:'PASS',assertions,artifacts,evidence:'SYNTHETIC_BROWSER_ONLY_NATIVE_NOT_RUN'}));
})().catch(e=>{console.error(e);process.exit(1)});
