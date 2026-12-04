/* Synthetic SDK/HTTP browser checks only; no real Telegram identity or signature. */
const {chromium}=require('playwright');
const fs=require('node:fs');
const path=require('node:path');
const assert=require('node:assert/strict');
const root=path.resolve(__dirname,'..');
(async()=>{
 const browser=await chromium.launch({headless:true,executablePath:process.env.CHROMIUM_PATH||'/usr/bin/chromium',args:['--no-sandbox']});
 let cases=0;
 try {
 for(const admin of [false,true])for(const mode of (admin?['success','missing','denied']:['success','missing','denied','consent'])){
  const context=await browser.newContext();const page=await context.newPage();
  const errors=[];page.on('pageerror',()=>errors.push('script error'));
  let posts=0;const origin=admin?'https://admin.flowgen.jcmir.ru':'https://flowgen.jcmir.ru';
  const docs={version:'fixture-terms',terms:'Synthetic terms',privacy:'Synthetic privacy',documents:[{kind:'terms',version_id:'00000000-0000-4000-8000-000000000001',hash:'a'.repeat(64)},{kind:'privacy',version_id:'00000000-0000-4000-8000-000000000002',hash:'b'.repeat(64)}]};
  await context.route('**/*',async r=>{
   const u=new URL(r.request().url());
   if(u.hostname==='telegram.org')return r.fulfill({contentType:'application/javascript',body:`window.Telegram={WebApp:{initData:${JSON.stringify(mode==='missing'?'':'synthetic-inline-fixture')},ready(){},onEvent(){},BackButton:{show(){},hide(){},onClick(){}}}};`});
   if(u.pathname==='/api/v1/session'){
    if(r.request().method()==='POST'){
     posts++;const body=r.request().postDataJSON();
     assert.equal(body[admin?'launch_proof':'initData'],'synthetic-inline-fixture','SDK value transported unchanged');
     assert.equal(body.requested_scope,admin?'admin':'user');assert.equal(body.origin,origin);
     assert.equal(r.request().headers()['x-contract-version'],admin?'r1':undefined);
     if(!admin)assert.equal(body.terms_version,mode==='consent'&&posts===2?'fixture-terms':null);
     if(mode==='consent'&&posts===2)assert.deepEqual(body.documents,docs.documents);
     if(mode==='consent'&&posts===1)return r.fulfill({status:428,json:docs});
     if(mode==='denied')return r.fulfill({status:401,json:{error:{code:'SESSION_EXPIRED'}}});
    }
    return r.fulfill({json:admin?{data:{token:'fixture-admin-token',scope:'admin'}}:{token:'fixture-user-token'}});
   }
   if(u.pathname.startsWith('/api/')){
    assert.equal(r.request().headers().authorization,'Bearer fixture-user-token');
    const data=u.pathname.endsWith('/wallet')?{available:0,reserved:0}:u.pathname.endsWith('/settings')?{theme:'dark'}:u.pathname.endsWith('/catalogue')?{models:[],availability:{}}:u.pathname.endsWith('/jobs')?{jobs:[]}:{works:[]};
    return r.fulfill({json:data});
   }
   const file=path.join(root,u.pathname==='/'?(admin?'admin.html':'index.html'):u.pathname.replace('/assets/',''));
   if(fs.existsSync(file)&&fs.statSync(file).isFile())return r.fulfill({path:file});
   return r.fulfill({status:404});
  });
  await page.goto(origin+'/?user_id=ignored#token=ignored');
  if(mode==='consent'){
   await page.waitForFunction(()=>!document.querySelector('#consent').hidden);
   assert.equal(await page.evaluate(()=>sessionStorage.length),0);assert.equal(posts,1);
   assert(await page.locator('#accept-consent').isDisabled());await page.check('#consent-terms-read');
   assert(await page.locator('#accept-consent').isDisabled());await page.check('#consent-privacy-read');
   await page.click('#accept-consent');
  }
  const status=page.locator(admin?'#admin-session-status':'#status');
  await page.waitForFunction(({admin,mode})=>{
   const text=document.querySelector(admin?'#admin-session-status':'#status').textContent;
   return (mode==='success'||mode==='consent')?text.includes('Подключено'):mode==='missing'?text.includes('кнопкой'):text.includes(admin?'отозван':'заново');
  },{admin,mode});
  assert.equal(posts,mode==='missing'?0:mode==='consent'?2:1);
  if(mode==='success'||mode==='consent'){
   await page.reload();await page.waitForFunction(admin=>document.querySelector(admin?'#admin-session-status':'#status').textContent.includes('Подключено'),admin);
   assert.equal(posts,mode==='consent'?2:1,'reload resumes tab session without proof replay');
   const keys=await page.evaluate(()=>Object.keys(sessionStorage));
   assert.deepEqual(keys,[admin?'miniapp.admin.session':'miniapp.user.session']);
  }else assert.equal(await page.evaluate(()=>sessionStorage.length),0);
  assert.equal(errors.length,0);assert.ok(!(await status.textContent()).includes('synthetic-inline-fixture'));
  cases++;await context.close();
 }
 console.log('PASS '+cases+' synthetic USER/ADMIN inline-launch browser cases');
 }finally{await browser.close();}
})().catch(()=>{console.error('FAIL standard inline launch (details suppressed to avoid credential output)');process.exitCode=1;});
