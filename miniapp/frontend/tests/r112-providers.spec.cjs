/* Synthetic UI/HTTP only. Every request is intercepted; no provider traffic. */
const {chromium}=require('playwright');const fs=require('node:fs'),path=require('node:path'),assert=require('node:assert/strict'),crypto=require('node:crypto');
(async()=>{
 const browser=await chromium.launch({headless:true,executablePath:process.env.CHROMIUM_PATH,args:['--no-sandbox']});
 try{
 const page=await browser.newPage(),errors=[];page.on('pageerror',e=>errors.push(e.message));let denied=false,tests=0,publishes=0;
 const rows=new Map();
 function template(kind){const ops={generate:{method:'POST',path:'/generate',fields:{prompt:{input:'prompt'}},response:kind==='async_json'?{id:['id']}:{id:['id'],output:['result']}},catalog:{method:'GET',path:'/models',response:{items:['items'],item_id:['id'],item_name:['name']}},balance:{method:'GET',path:'/balance',response:{amount:['available'],currency:['currency']}}};if(kind==='multipart')ops.generate.file_field='attachment';if(kind==='async_json')ops.poll={method:'GET',path:'/jobs/{id}',response:{state:['status'],output:['result']},state_map:{done:'succeeded'}};return {base_url:'https://'+kind+'.example.invalid',secret_ref:null,auth:{scheme:'none'},operations:ops,limits:{timeout_seconds:30,max_response_bytes:2097152}};}
 const templates=Object.fromEntries(['sync_json','async_json','multipart'].map(k=>[k,template(k)]));
 await page.route('**/*',async route=>{
  const req=route.request(),u=new URL(req.url()),p=u.pathname;
  if(u.hostname==='telegram.org')return route.fulfill({contentType:'text/javascript',body:"window.Telegram={WebApp:{initData:'synthetic',ready(){},BackButton:{onClick(fn){window.fixtureBack=fn},show(){},hide(){}}}}"});
  if(p.startsWith('/api/')){
   if(p==='/api/v1/session')return route.fulfill({json:{data:{token:'fixture',scope:'admin',user_id:'fixture'}}});
   if(denied)return route.fulfill({status:403,json:{error:{code:'ADMIN_REQUIRED'}}});
   const root='/api/v1/admin/providers';let value;
   if(p===root&&req.method()==='GET')value={items:[...rows.values()],next_cursor:null,templates};
   else if(p===root&&req.method()==='POST'||p.endsWith('/draft')&&req.method()==='PUT'){
    const b=req.postDataJSON();assert(!JSON.stringify(b).includes('secret_value'));const key=b.provider_key??decodeURIComponent(p.split('/')[5]);const old=rows.get(key);assert.equal(b.expected_revision,old?.revision??'0');const revision=String(Number(old?.revision??0)+1);
    const v={id:crypto.randomUUID(),revision,template_kind:b.template_kind,config:b.config,title:b.title,content_hash:'a'.repeat(64),created_at:'2026-12-05T00:00:00Z',state:'draft',reason:b.reason};
    value={provider_key:key,title:b.title,revision,state:old?.state??'draft',draft:v,draft_version:v.id,published:old?.published??null,published_version:old?.published_version??null,enabled:old?.enabled??false};rows.set(key,value);
   }else{
    const key=decodeURIComponent(p.split('/')[5]),dto=rows.get(key);assert(dto,'known provider');
    if(p.endsWith('/preview'))value={valid:true,findings:[],preview:{id:crypto.randomUUID(),fingerprint:'a'.repeat(64),revision:dto.revision},request:{config:dto.draft?.config??dto.published.config,network_used:false},published:dto.published};
    else if(p.endsWith('/test')){tests++;assert.equal(req.postDataJSON().draft_version,dto.draft_version);value={status:'passed',version_id:dto.draft_version,network_used:false,paid_jobs_created:0,synthetic:true};}
    else if(p.endsWith('/publish')){publishes++;assert.equal(req.postDataJSON().expected_revision,dto.revision);dto.published=dto.draft;dto.published_version=dto.draft.id;dto.draft=dto.draft_version=null;dto.enabled=true;dto.state='published';dto.revision=String(Number(dto.revision)+1);value=dto;}
    else if(p.endsWith('/disable')||p.endsWith('/enable')){dto.enabled=p.endsWith('/enable');dto.state=dto.enabled?'published':'disabled';dto.revision=String(Number(dto.revision)+1);value=dto;}
    else if(p.endsWith('/versions'))value={items:[dto.published??dto.draft],audit:[],next_cursor:null};
    else if(p.endsWith('/status'))value={provider:dto,catalog:{state:'unsupported'},balance:{state:'unavailable',amount:null}};
    else if(p.endsWith('/refresh'))value={state:'unavailable',amount:null,error_code:'EGRESS_DENIED'};
    else value=dto;
   }
   return route.fulfill({status:req.method()==='POST'&&p===root?201:200,json:{data:value}});
  }
  const file=p==='/'?'admin.html':p.replace('/assets/','');if(!['admin.html','admin.js','style.css','shell.js','legal-view.js'].includes(file))return route.abort();
  return route.fulfill({contentType:file.endsWith('.js')?'text/javascript':file.endsWith('.css')?'text/css':'text/html',body:fs.readFileSync(path.join(__dirname,'..',file))});
 });
 await page.goto('https://admin.flowgen.jcmir.ru/');await page.waitForFunction(()=>document.querySelector('#admin-session-status').textContent.includes('Подключено'));
 await page.click('[data-route=provider-settings]');await page.click('[data-route=providers]');await page.getByText('Подключений пока нет.',{exact:true}).waitFor();
 for(const [i,kind] of ['sync_json','async_json','multipart'].entries()){
  await page.click('#provider-new');await page.selectOption('#provider-kind',kind);await page.fill('#provider-key','fixture'+i);await page.fill('#provider-title','Synthetic '+kind);await page.fill('#provider-reason','Synthetic creation');
  await page.click('#provider-save');await page.waitForFunction(()=>document.querySelector('#provider-status').textContent.includes('Черновик сохранён'));
  await page.click('#provider-check');await page.waitForFunction(()=>document.querySelector('#provider-status').textContent.includes('Конфигурация проверена'));
  assert.match(await page.textContent('#provider-validation'),/network_used/);assert.equal(publishes,i);await page.click('#provider-test');await page.waitForSelector('#provider-confirm:not([hidden])');assert(await page.locator('#provider-publish').isDisabled());
  await page.check('#provider-approve');await page.click('#provider-publish');await page.waitForFunction(()=>document.querySelector('#provider-status').textContent.includes('Изменение подтверждено'));
  assert.match(await page.textContent('#provider-detail'),/н\/д/);assert.match(await page.textContent('#provider-history'),/История версий/);
 }
 assert.equal(tests,3);assert.equal(publishes,3);
 await page.fill('#provider-reason','Synthetic pause');await page.getByRole('button',{name:'Отключить подключение',exact:true}).click();await page.getByRole('button',{name:'Включить подключение',exact:true}).waitFor();
 await page.fill('#provider-reason','Synthetic resume');await page.getByRole('button',{name:'Включить подключение',exact:true}).click();await page.getByRole('button',{name:'Отключить подключение',exact:true}).waitFor();
 for(const width of [320,390,1280]){await page.setViewportSize({width,height:900});assert(await page.evaluate(()=>document.documentElement.scrollWidth<=innerWidth+1));if(process.env.R112_SCREENSHOTS){fs.mkdirSync(process.env.R112_SCREENSHOTS,{recursive:true});await page.screenshot({path:path.join(process.env.R112_SCREENSHOTS,'r112-'+width+'.png'),fullPage:true});}}
 denied=true;await page.click('#provider-reload');await page.waitForFunction(()=>document.querySelector('#admin-session-status').textContent.includes('отозван'));assert.equal(await page.textContent('#provider-detail'),'');assert.equal(await page.inputValue('#provider-operations'),'');assert.deepEqual(errors,[]);
 console.log('R112 synthetic UI PASS: three template editor/draft/preview/fixture/confirm/publish, history, disable/enable, unknown balance, 320/390/1280, denial cleanup; no native/provider traffic');
 }finally{await browser.close();}
})().catch(e=>{console.error(e);process.exit(1)});
