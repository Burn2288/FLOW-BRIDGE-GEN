/* Synthetic HTTP/SDK UI; actual authority and consent races are PG tests. */
const {chromium}=require('playwright'),fs=require('node:fs'),path=require('node:path'),assert=require('node:assert/strict');
(async()=>{
 const browser=await chromium.launch({headless:true,executablePath:process.env.CHROMIUM_PATH,args:['--no-sandbox']});
 const context=await browser.newContext(),page=await context.newPage(),errors=[];page.on('pageerror',e=>errors.push(e.message));
 const id='00000000-0000-4000-8000-000000000001';let rev=1,posts=0,publishes=0,mode='ok',draft,preview;
 const current=()=>({id,version_id:id,kind:'terms',revision:String(rev),version_revision:'1',hash:'a'.repeat(64),markdown:'# Synthetic terms\n\nOriginal text',sanitized_html:'<h1>Synthetic terms</h1><p>Original text</p>',state:'published',source_kind:'package_import'});
 const bundle=()=>({version:'a'.repeat(64),terms:current().markdown,privacy:'Synthetic privacy',documents:[{kind:'terms',version_id:id,hash:'a'.repeat(64)},{kind:'privacy',version_id:'00000000-0000-4000-8000-000000000002',hash:'b'.repeat(64)}]});
 await context.route('**/*',async r=>{
  const q=r.request(),u=new URL(q.url());
  if(u.hostname==='telegram.org')return r.fulfill({contentType:'text/javascript',body:"window.Telegram={WebApp:{initData:'synthetic',ready(){},BackButton:{onClick(){},show(){},hide(){}}}}"});
  if(u.pathname.startsWith('/api/')){
   if(u.pathname==='/api/v1/session')return r.fulfill({json:{data:{token:'fixture',scope:'admin'}}});
   if(u.pathname==='/api/v1/legal')return r.fulfill({json:{data:bundle()}});
   if(mode==='denied')return r.fulfill({status:403,json:{error:{code:'ADMIN_REQUIRED'}}});
   if(u.pathname==='/api/v1/consents'){assert.deepEqual(q.postDataJSON().documents,bundle().documents);return r.fulfill({json:{data:{current:true}}});}
   if(u.pathname==='/api/v1/legal/export')return r.fulfill({json:{data:{documents:[current()],consents:[]}}});
   if(u.pathname==='/api/v1/legal/terms')return r.fulfill({json:{data:current()}});
   if(u.pathname.endsWith('/versions'))return r.fulfill({json:{data:{items:[...(draft?[draft]:[]),current()],next_cursor:null}}});
   posts++;
   if(u.pathname.endsWith('/draft')&&q.method()==='DELETE'){assert.equal(q.postDataJSON().expected_revision,String(rev));rev++;draft=undefined;return r.fulfill({json:{data:current()}});}
   if(u.pathname.endsWith('/draft')){
    const body=q.postDataJSON();assert.equal(body.expected_revision,String(rev));
    if(body.markdown.includes('<script>'))return r.fulfill({status:422,json:{error:{code:'UNSAFE_MARKDOWN'}}});
    rev++;draft={...current(),id:'00000000-0000-4000-8000-000000000003',markdown:body.markdown,sanitized_html:'<h1>Edited fixture</h1><p>Safe text</p>',hash:'c'.repeat(64),state:'draft'};
    return r.fulfill({json:{data:draft}});
   }
   if(u.pathname.endsWith('/preview')){const b=q.postDataJSON();assert.equal(b.expected_revision,String(rev));preview={id:'00000000-0000-4000-8000-000000000004',fingerprint:'d'.repeat(64),revision:String(rev)};return r.fulfill({json:{data:{document:draft??current(),preview,diff:{before:'Original text',after:'Safe text'}}}});}
   if(u.pathname.endsWith('/publish')||u.pathname.endsWith('/rollback')){const b=q.postDataJSON();assert.equal(b.fingerprint,preview.fingerprint);assert.equal(b.expected_revision,String(rev));publishes++;draft=undefined;rev++;return r.fulfill({json:{data:current()}});}
   return r.fulfill({status:503,json:{error:{code:'UNAVAILABLE'}}});
  }
  const file=u.pathname==='/'?'admin.html':u.pathname.replace('/assets/','');if(!['admin.html','admin.js','style.css','shell.js','legal-view.js'].includes(file))return r.abort();
  return r.fulfill({contentType:file.endsWith('.js')?'text/javascript':file.endsWith('.css')?'text/css':'text/html',body:fs.readFileSync(path.join(__dirname,'..',file))});
 });
 await page.goto('https://admin.flowgen.jcmir.ru/');await page.waitForFunction(()=>document.querySelector('#admin-session-status').textContent.includes('Подключено'));
 await page.click('[data-route=legal]');await page.waitForFunction(()=>document.querySelector('#legal-status').textContent.includes('загружена'));
 assert.equal(await page.locator('#legal-current h1').textContent(),'Synthetic terms');assert.equal(publishes,0);
 await page.fill('#legal-markdown','# Edited fixture\n\nSafe text');await page.fill('#legal-reason','Synthetic test change');await page.click('#legal-preview');await page.waitForSelector('#legal-review:not([hidden])');
 assert(await page.locator('#legal-publish').isDisabled());assert.equal(publishes,0);assert.match(await page.textContent('#legal-diff'),/Original text/);
 await page.click('#legal-reload');await page.waitForFunction(()=>document.querySelector('#legal-status').textContent.includes('загружена'));assert.match(await page.inputValue('#legal-markdown'),/Edited fixture/,'saved draft survives reload');
 await page.click('#legal-cancel');await page.waitForFunction(()=>document.querySelector('#legal-status').textContent.includes('отменены'));assert(await page.locator('#legal-review').isHidden());assert.equal(publishes,0);
 await page.fill('#legal-markdown','# Edited fixture\n\nSafe text');await page.fill('#legal-reason','Synthetic test change');await page.click('#legal-preview');await page.waitForSelector('#legal-review:not([hidden])');
 await page.check('#legal-approve');await page.click('#legal-publish');await page.waitForFunction(()=>document.querySelector('#legal-status').textContent.includes('загружена'));assert.equal(publishes,1);
 await page.fill('#legal-markdown','unsaved secret');await page.click('#legal-cancel');assert.equal(await page.inputValue('#legal-markdown'),current().markdown);assert.equal(publishes,1);
 await page.fill('#legal-reason','Synthetic rollback');await page.getByRole('button',{name:'Подготовить откат версией 1'}).click();await page.waitForSelector('#legal-review:not([hidden])');await page.check('#legal-approve');await page.click('#legal-publish');await page.waitForFunction(()=>document.querySelector('#legal-status').textContent.includes('загружена'));assert.equal(publishes,2);
 await page.click('#legal-export');await page.waitForSelector('#legal-export-content:not([hidden])');assert.match(await page.textContent('#legal-export-content'),/consents/);
 for(const width of [320,390,1280]){await page.setViewportSize({width,height:900});assert(await page.evaluate(()=>document.documentElement.scrollWidth<=innerWidth),'responsive '+width);if(process.env.R121_SCREENSHOTS){fs.mkdirSync(process.env.R121_SCREENSHOTS,{recursive:true});await page.screenshot({path:path.join(process.env.R121_SCREENSHOTS,'synthetic-r121-'+width+'.png'),fullPage:true});}}
 await page.fill('#legal-markdown','<script>alert(1)</script>');await page.fill('#legal-reason','Unsafe synthetic fixture');await page.click('#legal-preview');await page.waitForFunction(()=>document.querySelector('#legal-status').textContent.includes('не подтверждена'));assert(await page.locator('#legal-review').isHidden());
 mode='denied';await page.click('#legal-reload');await page.waitForFunction(()=>document.querySelector('#admin-session-status').textContent.includes('отозван'));assert.equal(await page.inputValue('#legal-markdown'),'');assert.equal(await page.textContent('#legal-export-content'),'');assert.deepEqual(errors,[]);
 console.log('R121 synthetic ADMIN legal UI PASS: draft, safe preview, CAS, explicit publish/rollback, cancel, export, responsive, revoke clears data; no real publication');
 await browser.close();
})().catch(e=>{console.error(e);process.exit(1);});
