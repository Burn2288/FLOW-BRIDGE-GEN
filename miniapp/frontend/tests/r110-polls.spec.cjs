/* Synthetic HTTP/SDK only. Native Telegram delivery is not claimed. */
const {chromium}=require('playwright');const fs=require('node:fs'),path=require('node:path'),assert=require('node:assert/strict');
(async()=>{
 const browser=await chromium.launch({headless:true,executablePath:process.env.CHROMIUM_PATH,args:['--no-sandbox']});
 const page=await browser.newPage(),errors=[];page.on('pageerror',e=>errors.push(e.message));
 const id='00000000-0000-4000-8000-000000000001';let saved,sends=0,mode='ok',selectedPredicate;
 const second='00000000-0000-4000-8000-000000000002',option='00000000-0000-4000-8000-000000000003';
 const result=()=>({id,title:'Синтетический опрос',question:'Выберите',state:'done',as_of:'2026-12-04T20:00:00Z',platform_accepted:null,test_transport_accepted:'2',answered_users:null,response_rate_percent:null,options:[{text:'Первый',count:null,percent:null},{text:'Второй',count:null,percent:null}]});
 await page.route('**/*',async r=>{
  const req=r.request(),url=new URL(req.url());
  if(url.hostname==='telegram.org')return r.fulfill({contentType:'text/javascript',body:"window.Telegram={WebApp:{initData:'synthetic',ready(){},BackButton:{onClick(fn){window.fixtureBack=fn},show(){},hide(){}}}}"});
  if(url.pathname.startsWith('/api/')){
   if(url.pathname==='/api/v1/session')return r.fulfill({json:{data:{token:'fixture',scope:'admin',user_id:'fixture'}}});
   if(mode==='denied')return r.fulfill({status:403,json:{error:{code:'ADMIN_REQUIRED'}}});
   if(url.pathname.endsWith('/sources'))return r.fulfill({json:{data:{poll_source_available:true,polls:[{id,title:'Прошлый первый',question:'Первый вопрос',options:[{id:option,text:'Да'}]},{id:second,title:'Прошлый второй',question:'Второй вопрос',options:[{id:option,text:'Да'}]}],consent_version:'published',notice:'Изолированный транспорт'}}});
   if(url.pathname==='/api/v1/admin/segments'&&req.method()==='POST'){selectedPredicate=req.postDataJSON().predicate;return r.fulfill({json:{data:{id,revision:'1'}}});}
   if(url.pathname.endsWith('/segments/preview'))return r.fulfill({json:{data:{preview_id:id,segment_id:id,revision:'1',fingerprint:'a'.repeat(64),unique_count:'2',predicate:selectedPredicate,exclusions:[],as_of:'synthetic',expires_at:'synthetic'}}});
   if(url.pathname==='/api/v1/admin/segments')return r.fulfill({json:{data:{items:[{id,name:'Допущенные с согласием',revision:'1'}],next_cursor:null}}});
   if(url.pathname==='/api/v1/admin/communication-tests')return r.fulfill({json:{data:{items:[],next_cursor:null}}});
   if(url.pathname==='/api/v1/admin/campaigns'&&req.method()==='POST'){saved=req.postDataJSON();assert.equal(saved.content.anonymous,false);assert.equal(saved.content.multiple_answers,true);assert.equal(saved.segment_id,id);return r.fulfill({status:201,json:{data:{id,revision:'1'}}});}
   if(url.pathname.endsWith('/preview'))return r.fulfill({json:{data:{preview:{preview_id:id,fingerprint:'a'.repeat(64),expires_at:'2026-12-04T20:10:00Z'},audience:{unique_count:'2'},rendered:saved.content}}});
   if(url.pathname.endsWith('/test-send')){sends++;assert.equal(req.postDataJSON().isolated,true);return r.fulfill({json:{data:result()}});}
   if(url.pathname.endsWith('/results'))return r.fulfill({json:{data:{...result(),answered_users:'2',response_rate_percent:'100',options:[{text:'Первый',count:'2',percent:'100'},{text:'Второй',count:'1',percent:'50'}]}}});
   if(url.pathname==='/api/v1/admin/campaigns')return r.fulfill({json:{data:{items:mode==='history'?[{id,title:'Синтетический опрос',state:'done',created_at:'2026-12-04'}]:[],next_cursor:null}}});
   return r.fulfill({status:503,json:{error:{code:'UNAVAILABLE'}}});
  }
  const file=url.pathname==='/'?'admin.html':url.pathname.replace('/assets/','');if(!['admin.html','admin.js','style.css','shell.js','legal-view.js'].includes(file))return r.abort();
  return r.fulfill({contentType:file.endsWith('.js')?'text/javascript':file.endsWith('.css')?'text/css':'text/html',body:fs.readFileSync(path.join(__dirname,'..',file))});
 });
 await page.goto('https://admin.flowgen.jcmir.ru/');await page.waitForFunction(()=>document.querySelector('#admin-session-status').textContent.includes('Подключено'));
 await page.click('[data-route=communications]');await page.click('[data-route=polls]');await page.waitForFunction(()=>document.querySelector('#poll-status').textContent.includes('Данные загружены'));
 assert.match(await page.textContent('#poll-history'),/Опросов пока нет/);await page.click('#poll-new');
 await page.fill('#poll-title','Синтетический опрос');await page.fill('#poll-question','Выберите');await page.fill('#poll-options','Первый\nВторой');await page.check('#poll-multiple');await page.click('#poll-preview-button');
 await page.waitForSelector('#poll-test-confirm');assert.equal(sends,0);assert(await page.getByRole('button',{name:'Выполнить изолированный тест',exact:true}).isDisabled());
 assert.match(await page.textContent('#poll-preview'),/Уникальных получателей: 2/);assert.match(await page.textContent('#poll-preview'),/Неанонимный/);
 await page.check('#poll-test-confirm');await page.getByRole('button',{name:'Выполнить изолированный тест',exact:true}).click();await page.waitForFunction(()=>document.querySelector('#poll-status').textContent.includes('доставка завершена'));
 assert.equal(sends,1);assert.match(await page.textContent('#poll-results'),/Принято Telegram: н\/д/);assert.equal(await page.locator('#poll-results progress').count(),0,'unknown answers are not zero bars');
 mode='history';await page.click('#poll-refresh');await page.getByRole('button',{name:/Синтетический опрос · done/}).click();await page.waitForSelector('#poll-results progress');
 assert.deepEqual(await page.locator('#poll-results progress').evaluateAll(nodes=>nodes.map(n=>n.value)),[100,50]);assert.match(await page.textContent('#poll-results'),/превышать 100/);
 for(const width of [320,390,1280]){await page.setViewportSize({width,height:900});assert(await page.evaluate(()=>document.documentElement.scrollWidth<=innerWidth),'responsive '+width);if(process.env.R110_SCREENSHOTS){fs.mkdirSync(process.env.R110_SCREENSHOTS,{recursive:true});await page.screenshot({path:path.join(process.env.R110_SCREENSHOTS,'synthetic-r110-'+width+'.png'),fullPage:true});}}
 await page.click('[data-route=home]');await page.click('[data-route=communications]');await page.waitForSelector('[data-poll-selected]');
 await page.check('[data-poll-selected="'+id+'"]');await page.check('[data-poll-selected="'+second+'"]');await page.locator('#comm-poll-catalog fieldset').first().locator('[data-poll-option]').check();await page.selectOption('#comm-combine','ANY');await page.click('#comm-preview-button');await page.waitForFunction(()=>document.querySelector('#comm-preview').textContent.includes('уникальных получателей: 2'));
 assert.equal(selectedPredicate.combine,'ANY');assert.deepEqual(selectedPredicate.clauses.map(c=>c.poll_version_id),[id,second]);assert.deepEqual(selectedPredicate.clauses[0].option_ids,[option]);assert.deepEqual(selectedPredicate.clauses[1].option_ids,[]);
 await page.click('[data-route=polls]');await page.waitForFunction(()=>document.querySelector('#poll-status').textContent.includes('Данные загружены'));
 mode='denied';await page.click('#poll-refresh');await page.waitForFunction(()=>document.querySelector('#admin-session-status').textContent.includes('отозван'));assert.equal(await page.textContent('#poll-results'),'');assert.equal(await page.textContent('#poll-preview'),'');assert.equal(await page.inputValue('#poll-question'),'');assert.deepEqual(errors,[]);
 await browser.close();console.log('R110 synthetic UI: create, preview, confirmation, isolated result, history, graph, responsive and denial clear PASS');
})().catch(e=>{console.error(e);process.exit(1)});
