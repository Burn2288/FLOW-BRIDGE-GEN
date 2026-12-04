/* Synthetic HTTP/SDK only. Real PG/read-model parity has a separate fixture. */
const {chromium}=require('playwright');const fs=require('node:fs'),path=require('node:path'),assert=require('node:assert/strict');
(async()=>{
 const browser=await chromium.launch({headless:true,executablePath:process.env.CHROMIUM_PATH,args:['--no-sandbox']});
 const context=await browser.newContext(),page=await context.newPage();const errors=[];page.on('pageerror',e=>errors.push(e.message));
 let saved,preview,mode='ok',queueCalls=0,stopped=false,reads=0;
 const id='00000000-0000-4000-8000-000000000001';
 function campaign(){return{id,state:stopped?'stopped':'r109_queued',segment_revision:'1',recipient_count:'2',counts:stopped?{stopped:'2'}:{pending:'2'},clicks:{total:null,unique:null,ctr_percent:null},definitions:'Изолированный тестовый транспорт. Прочтение недоступно.',as_of:'2026-12-04T17:00:00Z'};}
 await context.route('**/*',async r=>{
  const req=r.request(),url=new URL(req.url());
  if(url.hostname==='telegram.org')return r.fulfill({contentType:'text/javascript',body:"window.Telegram={WebApp:{initData:'synthetic',ready(){},BackButton:{onClick(fn){window.fixtureBack=fn},show(){},hide(){}}}}"});
  if(url.pathname.startsWith('/api/')){
   reads++;
   if(url.pathname==='/api/v1/session')return r.fulfill({json:{data:{token:'fixture',scope:'admin',user_id:'fixture'}}});
   if(mode==='denied')return r.fulfill({status:403,json:{error:{code:'ADMIN_REQUIRED'}}});
   if(url.pathname.endsWith('/sources'))return r.fulfill({json:{data:{poll_source_available:false,activity_coverage_start:'2026-12-04T12:00:00Z',consent_version:'1',notice:'Реальная отправка отключена.'}}});
   if(url.pathname==='/api/v1/admin/segments'&&req.method()==='POST'){
    saved=req.postDataJSON();assert(req.headers()['idempotency-key']);return r.fulfill({status:201,json:{data:{id,revision:'1'}}});
   }
   if(url.pathname.endsWith('/segments/preview')){
    if(mode==='unavailable')return r.fulfill({status:503,json:{error:{code:'POLL_SOURCE_UNAVAILABLE'}}});
    preview={preview_id:id,segment_id:id,revision:'1',fingerprint:'a'.repeat(64),unique_count:mode==='empty'?'0':'2',predicate:saved.predicate,exclusions:[{reason:'no_consent',count:'1'}],as_of:'2026-12-04T17:00:00Z',expires_at:'2026-12-04T17:10:00Z'};
    return r.fulfill({json:{data:preview}});
   }
   if(url.pathname==='/api/v1/admin/segments')return r.fulfill({json:{data:{items:[],next_cursor:null}}});
   if(url.pathname==='/api/v1/admin/communication-tests'&&req.method()==='POST'){queueCalls++;assert.equal(req.postDataJSON().fingerprint,preview.fingerprint);return r.fulfill({json:{data:campaign()}});}
   if(url.pathname.endsWith('/stop')){stopped=true;return r.fulfill({json:{data:campaign()}});}
   if(url.pathname==='/api/v1/admin/communication-tests')return r.fulfill({json:{data:{items:[],next_cursor:null}}});
   return r.fulfill({status:503,json:{error:{code:'UNAVAILABLE'}}});
  }
  const file=url.pathname==='/'?'admin.html':url.pathname.replace('/assets/','');if(!['admin.html','admin.js','style.css','shell.js'].includes(file))return r.abort();
  return r.fulfill({contentType:file.endsWith('.js')?'text/javascript':file.endsWith('.css')?'text/css':'text/html',body:fs.readFileSync(path.join(__dirname,'..',file))});
 });
 await page.goto('https://admin.flowgen.jcmir.ru/');await page.waitForFunction(()=>document.querySelector('#admin-session-status').textContent.includes('Подключено'));
 await page.click('[data-route=communications]');await page.waitForFunction(()=>document.querySelector('#comm-status').textContent.includes('Данные загружены'));
 assert(await page.locator('#comm-poll-id').isDisabled());assert.equal(queueCalls,0);
 await page.click('#comm-preview-button');assert.match(await page.textContent('#comm-status'),/Выберите фильтр/);assert.equal(saved,undefined);
 await page.check('#comm-paid');await page.check('#comm-new');await page.selectOption('#comm-combine','ANY');await page.fill('#comm-name','<script>synthetic</script>');
 await page.click('#comm-preview-button');await page.waitForFunction(()=>document.querySelector('#comm-preview').textContent.includes('уникальных получателей: 2'));
 assert.equal(saved.predicate.combine,'ANY');assert.deepEqual(saved.predicate.clauses.map(c=>c.type),['paid_topup','registered_between']);assert.equal(queueCalls,0);
 assert((await page.textContent('#comm-preview')).includes('Нет согласия: 1'));
 await page.getByRole('button',{name:'Подготовить изолированную тестовую очередь',exact:true}).click();await page.waitForFunction(()=>document.querySelector('#comm-detail').textContent.includes('r109_queued'));
 assert.equal(queueCalls,1);assert.match(await page.textContent('#comm-detail'),/Принято Telegram: н\/д · прочтение: н\/д/);
 await page.getByRole('button',{name:'Остановить будущие этапы',exact:true}).click();await page.waitForFunction(()=>document.querySelector('#comm-detail').textContent.includes('Остановлено: 2'));
 for(const width of [320,390,1280]){await page.setViewportSize({width,height:900});assert(await page.evaluate(()=>document.documentElement.scrollWidth<=innerWidth),'responsive '+width);if(process.env.R109_SCREENSHOTS){fs.mkdirSync(process.env.R109_SCREENSHOTS,{recursive:true});await page.screenshot({path:path.join(process.env.R109_SCREENSHOTS,'synthetic-r109-'+width+'.png'),fullPage:true});}}
 const before=reads;await page.waitForTimeout(500);assert.equal(reads,before,'no polling or transport activation');
 mode='empty';await page.check('#comm-all');await page.click('#comm-preview-button');await page.waitForFunction(()=>document.querySelector('#comm-preview').textContent.includes('Пустая аудитория'));
 mode='unavailable';await page.click('#comm-preview-button');await page.waitForFunction(()=>document.querySelector('#comm-status').textContent.includes('Источник данных недоступен'));assert.equal(await page.locator('#comm-preview button').count(),0,'no stale preview after source failure');
 mode='denied';await page.click('#comm-refresh');await page.waitForFunction(()=>document.querySelector('#admin-session-status').textContent.includes('отозван'));assert.equal(await page.textContent('#comm-detail'),'');assert.equal(await page.textContent('#comm-preview'),'');assert.equal(await page.inputValue('#comm-poll-id'),'');
 assert.deepEqual(errors,[]);await browser.close();console.log('R109 synthetic UI: ALL/ANY, explicit selection, preview/revision, isolated queue, stop, empty/unavailable, responsive, denial clear PASS');
})().catch(e=>{console.error(e);process.exit(1)});
