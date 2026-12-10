/* Synthetic HTTP/SDK browser functionality only; no native, PG or paid execution. */
const {chromium} = require('playwright');
const fs = require('node:fs');
const path = require('node:path');
const assert = require('node:assert/strict');
const root = path.resolve(__dirname, '..');
const shotDir = process.env.R106_SCREENSHOTS || require('node:os').tmpdir();
fs.mkdirSync(shotDir,{recursive:true});
const prompt = 'PRIVATE full prompt <img src=x onerror=alert(1)>\n' + 'Long original text 👩‍💻 '.repeat(250);
const prices = [
 {amount:'9007199254740993.0001',unit:'credits',funding:'paid',source:'quote'},
 {amount:'0',unit:'credits',funding:'free',source:'quote'},
 {amount:null,unit:null,funding:'grant',source:'ledger'},
 {amount:'2.5000',unit:'credits',funding:'mixed',source:'ledger'},
 {amount:null,unit:null,funding:'unknown',source:'legacy_unknown'},
 {amount:'1',unit:'credits',funding:'paid',source:'quote'}
];
const items = prices.map((price,index)=>({id:'image-job:'+(index+1),kind:'image',prompt,
 excerpt:'Backend excerpt '+(index+1),created_at:'2026-12-04T00:00:00Z',status:'succeeded',
 model:{binding_id:'fixture:family:model:images.generate',provider:'fixture',model_id:'family:model',operation:'images.generate',title:'Original model'},
 inputs:{prompt,seed:17,n:1,deprecated:'preserved'},price,
 media:{state:'available',download_path:'/not-used-by-browser'}}));
const draft = {binding_id:'fixture:family:model:images.generate',category:'image',inputs:items[0].inputs,upload_ids:[],mode:'live'};
(async()=>{
 const browser = await chromium.launch({headless:true,executablePath:process.env.CHROMIUM_PATH||'/usr/bin/chromium',args:['--no-sandbox']});
 let checks=0;
 const check=(v,m)=>{assert.ok(v,m);checks++};
 async function setup() {
  const context=await browser.newContext({viewport:{width:320,height:900},acceptDownloads:true});
  const page=await context.newPage(); const errors=[];page.on('pageerror',e=>errors.push(e.message));
  const state={requests:[],failMedia:false,holdList:false,failQuote:false};
  let release;
  state.gate=new Promise(resolve=>{release=resolve});state.release=release;
  await page.addInitScript(()=>{
   window.fixtureBack=null;window.fixtureURLs={created:[],revoked:[]};
   const create=URL.createObjectURL.bind(URL),revoke=URL.revokeObjectURL.bind(URL);
   URL.createObjectURL=value=>{const url=create(value);fixtureURLs.created.push(url);return url};
   URL.revokeObjectURL=url=>{fixtureURLs.revoked.push(url);revoke(url)};
  });
  await context.route('**/*',async route=>{
   const req=route.request(),u=new URL(req.url());
   if(u.hostname==='telegram.org')return route.fulfill({contentType:'application/javascript',body:`window.Telegram={WebApp:{initData:'synthetic-inline',ready(){},onEvent(){},BackButton:{show(){},hide(){},onClick(f){window.fixtureBack=f}}}};`});
   if(u.pathname.startsWith('/api/')){
    state.requests.push({path:u.pathname,query:u.search,method:req.method(),body:req.postData()});
    if(u.pathname==='/api/v1/session')return req.method()==='DELETE'?route.fulfill({status:204}):route.fulfill({json:{token:'synthetic-user'}});
    if(u.pathname==='/api/v1/wallet')return route.fulfill({json:{available:'0',reserved:'0'}});
    if(u.pathname==='/api/v1/settings')return route.fulfill({json:{theme:'dark'}});
    if(u.pathname==='/api/v1/catalogue')return route.fulfill({json:{models:[],availability:{}}});
    if(u.pathname==='/api/v1/jobs')return route.fulfill({json:{jobs:[]}});
    if(u.pathname==='/api/v1/works'){
     if(!u.searchParams.has('kind'))return route.fulfill({json:{works:[]}});
     if(state.holdList){state.listStarted=true;await state.gate;}
     const kind=u.searchParams.get('kind');
     const selected=kind==='image'?items:kind==='audio'?[{...items[0],id:'speech:1',kind:'audio'}]:[];
     return route.fulfill({json:{items:u.searchParams.has('cursor')?selected.slice(5):selected.slice(0,5),next_cursor:kind==='image'&&!u.searchParams.has('cursor')?'snapshot-page-2':null,as_of:'snapshot'}});
    }
    if(u.pathname.endsWith('/metadata')){
     const id=decodeURIComponent(u.pathname.split('/').at(-2));
     return route.fulfill({json:items.find(w=>w.id===id)||{...items[0],id,kind:'audio'}});
    }
    if(u.pathname.endsWith('/repeat/quote'))return state.denyQuote?
      route.fulfill({status:401,json:{error:{code:'AUTH_REQUIRED'}}}):state.failQuote?
      route.fulfill({status:422,json:{error:{code:'MODEL_DISABLED'}}}):route.fulfill({status:201,json:{quote_id:'fresh-quote',price:{total:'17.0000',unit:'credits'}}});
    if(u.pathname.endsWith('/repeat'))return route.fulfill({json:{draft,warnings:['Deprecated parameter preserved; current model must validate it.']}});
    if(u.pathname.startsWith('/api/v1/works/'))return state.failMedia?
      route.fulfill({status:410,json:{error:{code:'MEDIA_EXPIRED'}}}):route.fulfill({contentType:'image/png',body:Buffer.from('iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAYAAAAfFcSJAAAADUlEQVQIHWP4z8DwHwAFgAI/ScLbtAAAAABJRU5ErkJggg==','base64')});
    return route.fulfill({status:404,json:{error:{code:'NOT_FOUND'}}});
   }
   const file=path.join(root,u.pathname==='/'?'index.html':u.pathname.replace('/assets/',''));
   return fs.existsSync(file)?route.fulfill({path:file,headers:{'Content-Security-Policy':"style-src 'self'"},contentType:file.endsWith('.js')?'application/javascript':file.endsWith('.css')?'text/css':'text/html'}):route.fulfill({status:404});
  });
  await page.goto('https://flowgen.jcmir.ru/');
  await page.waitForFunction(()=>document.querySelector('#status').textContent==='Подключено');
  await page.getByRole('button',{name:'Открыть студию',exact:false}).first().click();
  await page.getByRole('button',{name:'Мои работы',exact:false}).click();
  return {page,context,state,errors};
 }
 try {
  const f=await setup(),p=f.page;
  for(const [kind,title] of [['image','Фото'],['video','Видео'],['audio','Озвучка текста'],['music','Музыка']]){
   await p.locator(`[data-library-kind="${kind}"]`).click();
   await p.waitForFunction(()=>!document.querySelector('#work-list-status').textContent.includes('Загружаем'));
   check((await p.locator('#work-list-title').textContent()).includes(title),'category '+kind);
   await p.evaluate(()=>fixtureBack());
  }
  await p.locator('[data-library-kind="image"]').click();
  await p.locator('#work-list-items button').first().waitFor();
  check(await p.locator('#work-list-items button').count()===5,'five works');
  const labels=await p.locator('#work-list-items').textContent();
  for(const label of ['9007199254740993.0001 credits','Бесплатно','Грант','Смешанная оплата','Цена неизвестна'])check(labels.includes(label),'historical label '+label);
  check(!await p.locator('#work-list-prev').isVisible(),'no previous on first');
  await p.locator('#work-list-next').click();
  await p.getByText('Страница 2',{exact:true}).waitFor();
  check(await p.locator('#work-list-items button').count()===1,'sixth work on second page');
  check(!await p.locator('#work-list-next').isVisible(),'no next on last');
  const listReads=f.state.requests.filter(r=>r.path==='/api/v1/works'&&r.query.includes('kind=')).length;
  await p.locator('#work-list-items button').click();
  await p.locator('#work-detail-body').waitFor();
  check(await p.locator('#work-detail-prompt').textContent()===prompt,'full prompt text');
  check(await p.locator('#work-detail-prompt img').count()===0,'prompt is text, no markup');
  check((await p.locator('#work-detail-inputs').textContent()).includes('deprecated'),'full params');
  check(await p.evaluate(()=>document.documentElement.scrollWidth<=innerWidth),'card has no overflow under existing CSP');
  check(await p.locator('#work-detail-prompt').evaluate(el=>getComputedStyle(el).whiteSpace)==='pre-wrap','full prompt preserves newlines under CSP');
  await p.locator('#work-view').click();await p.locator('#work-media-preview img').waitFor();
  const download=p.waitForEvent('download');await p.locator('#work-download').click();await download;
  check(f.state.requests.some(r=>r.path.includes('image-job%3A6')),'opaque namespace encoded intact');
  await p.evaluate(()=>fixtureBack());
  check(await p.locator('#work-list').isVisible(),'native Back returns list');
  check((await p.locator('#work-list-status').textContent())==='Страница 2','same page restored');
  check(f.state.requests.filter(r=>r.path==='/api/v1/works'&&r.query.includes('kind=')).length===listReads,'Back uses same snapshot');
  await p.locator('#work-list-items button').click();await p.locator('#work-detail-body').waitFor();
  f.state.failMedia=true;await p.locator('#work-view').click();
  await p.getByText('Файл больше недоступен. История работы сохранена.',{exact:true}).waitFor();
  check(await p.locator('#work-detail-body').isVisible(),'410 preserves card/history');
  await p.locator('#work-repeat').click();await p.locator('#work-draft-form').waitFor();
  check(f.state.requests.filter(r=>r.path.endsWith('/repeat/quote')).length===0,'repeat does not quote automatically');
  check(await p.locator('#work-draft-prompt').inputValue()===prompt,'repeat full original prompt');
  check((await p.locator('#work-draft-warnings').textContent()).includes('Deprecated'),'warnings visible');
  await p.locator('#work-draft-params').fill('{');await p.locator('#work-recalculate').click();
  await p.getByText('Параметры должны быть JSON-объектом. Промпт изменяется в отдельном поле.',{exact:true}).waitFor();
  check(!f.state.requests.some(r=>r.path.endsWith('/repeat/quote')),'invalid JSON sends no calculation');
  await p.locator('#work-draft-params').fill(JSON.stringify({seed:17,n:1,deprecated:'preserved'}));
  await p.locator('#work-recalculate').click();await p.locator('#work-new-quote').waitFor();
  const calculated=JSON.parse(f.state.requests.find(r=>r.path.endsWith('/repeat/quote')).body);
  assert.deepEqual(calculated,draft);checks++;
  check((await p.locator('#work-new-price').textContent()).includes('17.0000'),'new price displayed as string');
  await p.locator('#work-draft-prompt').fill('Edited prompt');
  check(!await p.locator('#work-new-quote').isVisible(),'editing clears prior quote');
  f.state.failQuote=true;await p.locator('#work-recalculate').click();
  await p.waitForFunction(()=>document.querySelector('#work-draft-status').textContent.includes('Черновик сохранён'));
  check(await p.locator('#work-draft-prompt').inputValue()==='Edited prompt','disabled/invalid source retains draft');
  for(const width of [320,1280]){
   await p.setViewportSize({width,height:900});
   check(await p.evaluate(()=>document.documentElement.scrollWidth<=innerWidth),'layout no overflow '+width);
   await p.screenshot({path:path.join(shotDir,'r106-library-'+width+'.png'),fullPage:true});
  }
  check(!f.state.requests.some(r=>r.path==='/api/v1/jobs'&&r.method==='POST'),'no job creation');
  check(f.errors.length===0,'no browser errors '+f.errors.join(';'));
  await p.locator('.fb-account-pill').click();
  await p.locator('#user-logout').click();
  await p.waitForFunction(()=>document.querySelector('#status').textContent.includes('Вы вышли'));
  check(await p.locator('#work-draft-prompt').inputValue()==='','logout clears draft prompt');
  check(await p.locator('#work-draft-params').inputValue()==='','logout clears params');
  check(await p.locator('#work-detail-prompt').textContent()==='','logout clears card');
  check(await p.evaluate(()=>fixtureURLs.created.every(url=>fixtureURLs.revoked.includes(url))),'logout revokes object URLs');
  await f.context.close();

  const late=await setup();late.state.holdList=true;
  await late.page.locator('[data-library-kind="image"]').click();
  while(!late.state.listStarted)await new Promise(r=>setTimeout(r,10));
  await late.page.locator('.fb-account-pill').click();
  await late.page.locator('#user-logout').click();
  await late.page.waitForFunction(()=>document.querySelector('#status').textContent.includes('Вы вышли'));
  const completed=late.page.waitForResponse(r=>r.url().includes('kind=image'));
  late.state.release();await completed;
  await late.page.evaluate(()=>new Promise(resolve=>requestAnimationFrame(()=>requestAnimationFrame(resolve))));
  check(await late.page.locator('#work-list-items').textContent()==='','late list cannot restore private data');
  check(!await late.page.locator('#work-list-retry').isVisible(),'late result cannot restore controls');
  check(late.errors.length===0,'no late script errors');
  await late.context.close();

  const denial=await setup();
  await denial.page.locator('[data-library-kind="image"]').click();
  await denial.page.locator('#work-list-items button').first().click();
  await denial.page.locator('#work-detail-body').waitFor();
  await denial.page.locator('#work-repeat').click();await denial.page.locator('#work-draft-form').waitFor();
  denial.state.denyQuote=true;
  await denial.page.locator('#work-recalculate').click();
  await denial.page.waitForFunction(()=>document.querySelector('#status').textContent.includes('Откройте приложение заново'));
  check(await denial.page.locator('#work-draft-prompt').inputValue()==='','confirmed denial clears draft');
  check(await denial.page.locator('#work-detail-prompt').textContent()==='','confirmed denial clears full prompt');
  check(await denial.page.locator('#work-list-items').textContent()==='','confirmed denial clears list');
  check(!await denial.page.locator('#work-draft-form').isVisible(),'confirmed denial hides private form');
  check(denial.errors.length===0,'no confirmed denial errors');
  await denial.context.close();
  console.log(JSON.stringify({classification:'SYNTHETIC_HTTP_SDK_BROWSER',checks,status:'PASS'}));
 } finally {await browser.close();}
})().catch(error=>{console.error(error);process.exit(1)});
