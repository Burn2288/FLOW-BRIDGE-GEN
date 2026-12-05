/* Synthetic SDK/HTTP only; no real messages, clicks or native observations. */
const {chromium}=require('playwright');const fs=require('node:fs'),path=require('node:path'),assert=require('node:assert/strict');
(async()=>{
 const browser=await chromium.launch({headless:true,executablePath:process.env.CHROMIUM_PATH,args:['--no-sandbox']});
 const page=await browser.newPage(),errors=[];page.on('pageerror',e=>errors.push(e.message));
 const id='00000000-0000-4000-8000-000000000001',media='00000000-0000-4000-8000-000000000002',other='00000000-0000-4000-8000-000000000003';let saved,revision=0,sends=0,mode='ok';
 const dto=()=>({id,revision:String(revision),title:saved.title,kind:'broadcast',state:sends?'done':'draft',segment_id:id,segment_revision:'1',content:saved.content});
 const result=()=>({id,revision:String(revision),title:'Тестовая рассылка',state:'done',recipient_count:'2',platform_accepted:null,test_transport_accepted:'2',counts:{sent:'2'},stages:[{stage:'album',status:'sent'},{stage:'companion',status:'sent'}],clicks:{total:'3',unique:'1',ctr:'50',buttons:[{label:'Открыть',total:'3',unique:'1',ctr:'50'}]}});
 await page.route('**/*',async r=>{
  const req=r.request(),url=new URL(req.url());
  if(url.hostname==='telegram.org')return r.fulfill({contentType:'text/javascript',body:"window.Telegram={WebApp:{initData:'synthetic',ready(){},BackButton:{onClick(fn){window.fixtureBack=fn},show(){},hide(){}}}}"});
  if(url.pathname.startsWith('/api/')){
   if(url.pathname==='/api/v1/session')return r.fulfill({json:{data:{token:'fixture',scope:'admin',user_id:'fixture'}}});
   if(mode==='denied')return r.fulfill({status:403,json:{error:{code:'ADMIN_REQUIRED'}}});
   if(url.pathname.endsWith('/sources'))return r.fulfill({json:{data:{poll_source_available:true,polls:[],consent_version:'published',notice:'Изолированный транспорт'}}});
   if(url.pathname==='/api/v1/admin/segments')return r.fulfill({json:{data:{items:[{id,name:'Допущенные с согласием',revision:'1'}],next_cursor:null}}});
   if(url.pathname==='/api/v1/admin/communication-tests')return r.fulfill({json:{data:{items:[],next_cursor:null}}});
   if(url.pathname==='/api/v1/works')return r.fulfill({json:{items:[{id:media,kind:'image',excerpt:'Первый файл',media:{state:'available'}},{id:other,kind:'image',excerpt:'Второй файл',media:{state:'available'}}],next_cursor:null}});
   if(url.pathname.startsWith('/api/v1/works/image/'))return r.fulfill({contentType:'image/png',body:fs.readFileSync(path.join(__dirname,'..','assets','darkflow-banner.png'))});
   if((url.pathname==='/api/v1/admin/campaigns'&&req.method()==='POST')||req.method()==='PUT'){
    const body=req.postDataJSON();assert.equal(body.kind,'broadcast');assert.equal(body.expected_revision,String(revision));assert.equal(body.content.parse_entities[0].type,'bold');assert.deepEqual(body.content.media,[{type:'photo',work_id:media},{type:'photo',work_id:other}]);assert.equal(body.content.buttons[0][0].url,'https://flowgen.jcmir.ru/');saved=body;revision++;return r.fulfill({status:req.method()==='POST'?201:200,json:{data:dto()}});
   }
   if(url.pathname.endsWith('/preview'))return r.fulfill({json:{data:{preview:{id,preview_id:id,fingerprint:'a'.repeat(64),expires_at:'synthetic'},audience:{unique_count:'2',exclusions:[]},rendered:saved.content}}});
   if(url.pathname.endsWith('/test-send')){sends++;assert.equal(req.postDataJSON().isolated,true);assert.equal(req.postDataJSON().expected_revision,String(revision));return r.fulfill({json:{data:result()}});}
   if(url.pathname.endsWith('/results'))return r.fulfill({json:{data:result()}});
   if(url.pathname==='/api/v1/admin/campaigns'&&req.method()==='GET')return r.fulfill({json:{data:{items:mode==='history'?[{id,title:'Тестовая рассылка',state:'done',created_at:'2026-12-04'}]:[],next_cursor:null}}});
   return r.fulfill({status:503,json:{error:{code:'UNAVAILABLE'}}});
  }
  const file=url.pathname==='/'?'admin.html':url.pathname.replace('/assets/','');if(!['admin.html','admin.js','style.css','shell.js','legal-view.js'].includes(file))return r.abort();
  return r.fulfill({contentType:file.endsWith('.js')?'text/javascript':file.endsWith('.css')?'text/css':'text/html',body:fs.readFileSync(path.join(__dirname,'..',file))});
 });
 await page.goto('https://admin.flowgen.jcmir.ru/');await page.waitForFunction(()=>document.querySelector('#admin-session-status').textContent.includes('Подключено'));
 await page.click('[data-route=communications]');await page.click('[data-route=broadcasts]');await page.waitForFunction(()=>document.querySelector('#broadcast-status').textContent.includes('Данные загружены'));
 assert.match(await page.textContent('#broadcast-history'),/Рассылок пока нет/);await page.click('#broadcast-new');await page.fill('#broadcast-title','Тестовая рассылка');await page.fill('#broadcast-text','Hello всем');await page.locator('#broadcast-text').evaluate(e=>e.setSelectionRange(0,5));await page.click('[data-format=bold]');
 await page.click('#broadcast-media-load');await page.waitForSelector('#broadcast-library button');await page.locator('#broadcast-library button').nth(0).click();await page.locator('#broadcast-library button').nth(1).click();await page.click('#broadcast-add-button');await page.fill('[data-button-field=label]','Открыть');await page.fill('[data-button-field=url]','https://flowgen.jcmir.ru/');
 await page.click('#broadcast-save');await page.waitForFunction(()=>document.querySelector('#broadcast-status').textContent.includes('Черновик сохранён'));assert.equal(sends,0);assert.equal(revision,1);
 await page.click('#broadcast-preview-button');await page.waitForSelector('#broadcast-test-confirm');assert.equal(revision,2);assert.equal(await page.textContent('#broadcast-preview strong'),'Hello');assert.equal(await page.locator('#broadcast-preview img').count(),2);assert.match(await page.textContent('#broadcast-preview'),/Этап2 — отдельное сообщение/);assert.match(await page.textContent('#broadcast-preview'),/Уникальных получателей: 2/);assert(await page.getByRole('button',{name:'Выполнить изолированную доставку',exact:true}).isDisabled());assert.equal(sends,0);
 if(process.env.R111_SCREENSHOTS){fs.mkdirSync(process.env.R111_SCREENSHOTS,{recursive:true});await page.locator('#broadcast-preview').screenshot({path:path.join(process.env.R111_SCREENSHOTS,'synthetic-r111-preview.png')});}
 await page.check('#broadcast-test-confirm');await page.getByRole('button',{name:'Выполнить изолированную доставку',exact:true}).click();await page.waitForFunction(()=>document.querySelector('#broadcast-status').textContent.includes('доставка завершена'));assert.equal(sends,1);assert.match(await page.textContent('#broadcast-results'),/Принято Telegram: н\/д/);assert.match(await page.textContent('#broadcast-results'),/уникальных получателей: 1 · CTR: 50%/);
 mode='history';await page.click('#broadcast-refresh');await page.getByRole('button',{name:/Тестовая рассылка · Завершена/}).click();await page.waitForFunction(()=>document.querySelector('#broadcast-results').textContent.includes('Альбом: Принято транспортом'));
 for(const width of [320,390,1280]){await page.setViewportSize({width,height:900});assert(await page.evaluate(()=>document.documentElement.scrollWidth<=innerWidth),'responsive '+width);if(process.env.R111_SCREENSHOTS){fs.mkdirSync(process.env.R111_SCREENSHOTS,{recursive:true});await page.screenshot({path:path.join(process.env.R111_SCREENSHOTS,'synthetic-r111-'+width+'.png'),fullPage:true});}}
 mode='denied';await page.click('#broadcast-refresh');await page.waitForFunction(()=>document.querySelector('#admin-session-status').textContent.includes('отозван'));assert.equal(await page.textContent('#broadcast-results'),'');assert.equal(await page.textContent('#broadcast-preview'),'');assert.equal(await page.inputValue('#broadcast-text'),'');assert.deepEqual(errors,[]);
 await browser.close();console.log('R111 synthetic UI PASS: message/entities, owned album, buttons, draft versions, explicit preview/test, history/CTR, responsive, denial cleanup; no native delivery');
})().catch(e=>{console.error(e);process.exit(1)});
