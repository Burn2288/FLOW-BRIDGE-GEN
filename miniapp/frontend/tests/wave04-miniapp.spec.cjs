/* Current shell reachability and honest availability. Synthetic browser only. */
const {chromium}=require('playwright');
const fs=require('node:fs');const path=require('node:path');const assert=require('node:assert/strict');
const base=process.env.S4_FRONTEND_ROOT||path.resolve(__dirname,'..');
const operations=['images.generate','video','audio.speech','audio.generate'];
const sdk=`window.fixtureBack={visible:false,callback:null};window.Telegram={WebApp:{initData:'synthetic-wave04',ready(){},onEvent(){},safeAreaInset:{top:8,bottom:12},contentSafeAreaInset:{top:16,bottom:8},BackButton:{show(){fixtureBack.visible=true},hide(){fixtureBack.visible=false},onClick(fn){fixtureBack.callback=fn}}}};`;
(async()=>{
 const browser=await chromium.launch({headless:true,executablePath:process.env.CHROMIUM_PATH||'/usr/bin/chromium',args:['--no-sandbox']});let assertions=0;
 const check=(value,message)=>{assert.ok(value,message);assertions++;};
 async function fixture(mode='ready'){
  const context=await browser.newContext();const page=await context.newPage();const errors=[],mutations=[];let release;
  const gate=mode==='loading'?new Promise(r=>release=r):Promise.resolve();
  page.on('pageerror',e=>errors.push(e.message));
  await context.route('**/*',async route=>{
   const u=new URL(route.request().url()),method=route.request().method();
   if(u.hostname==='telegram.org')return route.fulfill({contentType:'application/javascript',body:mode==='no-sdk'?'':sdk});
   if(u.pathname.startsWith('/api/')){
    if(method!=='GET'&&u.pathname!=='/api/v1/session')mutations.push(u.pathname);
    if(u.pathname==='/api/v1/session')return route.fulfill({json:{token:'synthetic-user'}});
    if(u.pathname==='/api/v1/catalogue'){
     await gate;
     if(mode==='server-error')return route.fulfill({status:503,json:{error:'fixture outage'}});
     if(mode==='expired')return route.fulfill({status:401,json:{error:'fixture expiry'}});
     return route.fulfill({json:{models:mode==='ready'||mode==='loading'?operations.map((operation,i)=>({id:'fixture-'+i,title:'Fixture '+operation,aggregator:'Fixture',operation})):[],availability:mode==='unavailable'?{Fixture:false}:{}}});
    }
    const data={'/api/v1/wallet':{available:0,reserved:0},'/api/v1/settings':{theme:'dark'},'/api/v1/works':{works:[]},'/api/v1/jobs':{jobs:[]}}[u.pathname];
    if(data)return route.fulfill({json:data});
    // Existing peripheral screens show honest failure; no future service is implemented here.
    return route.fulfill({status:503,json:{error:'outside this fixture scope'}});
   }
   const filename=u.pathname==='/'?'index.html':u.pathname.replace(/^\/assets\//,'');
   const local=path.join(base,filename);
   if(fs.existsSync(local)&&fs.statSync(local).isFile())return route.fulfill({path:local,contentType:filename.endsWith('.js')?'application/javascript':filename.endsWith('.css')?'text/css':'text/html'});
   return route.fulfill({status:404,body:'fixture missing'});
  });
  await page.goto('https://flowgen.jcmir.ru/');
  return {context,page,errors,mutations,release};
 }
 try{
  for(const mode of ['ready','empty','unavailable']){
   const f=await fixture(mode),p=f.page;
   await p.getByText('Подключено',{exact:true}).waitFor();
   for(const width of [320,360,390,430,1280]){
    await p.setViewportSize({width,height:800});
    check(await p.locator('#home .section-card').count()===2,'two approved Home shortcuts');
    for(const panel of ['account','referral','support','information','studio']){
     await p.locator(panel==='referral' ? '#home [data-panel=referral]' : panel==='account' ? '.fb-header [data-nav-panel=account]' : '.fb-bottom-nav [data-nav-panel='+panel+']').click();
     check(await p.locator('#'+panel).isVisible(),'reachable '+panel);
     check(await p.locator('#'+panel+' h1').evaluate(e=>e===document.activeElement),'heading focus '+panel);
     check(await p.evaluate(()=>document.documentElement.scrollWidth<=innerWidth),'no overflow '+panel+'/'+width);
     await p.evaluate(()=>fixtureBack.callback());
     check(await p.locator('#home').isVisible(),'parent Back '+panel);
    }
    await p.locator('.fb-bottom-nav [data-nav-panel=studio]').click();await p.locator('#studio [data-panel=catalogue]').click();
    for(const operation of operations){
     await p.locator('#studio-select').selectOption(operation);
     if(mode==='ready'){
      check(await p.locator('#models > li:visible').count()===1,'exact category visible '+operation);
      check((await p.locator('#models > li:visible').textContent()).includes(operation),'correct category '+operation);
      check(!await p.locator('#catalogue-empty').isVisible(),'ready is not empty');
     }else if(mode==='empty')check(await p.locator('#catalogue-empty').isVisible(),'true empty '+operation);
     else{
      check(await p.getByText('Fixture · каталог временно недоступен',{exact:true}).isVisible(),'unavailable remains visible '+operation);
      check(!await p.locator('#catalogue-empty').isVisible(),'unavailable must not become empty '+operation);
     }
    }
    await p.evaluate(()=>fixtureBack.callback());check(await p.locator('#studio').isVisible(),'catalogue parent');
    await p.locator('#studio [data-panel=work-library]').click();await p.locator('#work-library').waitFor();
    check(await p.locator('#work-library').isVisible(),'nested library reachable');
    await p.evaluate(()=>fixtureBack.callback());check(await p.locator('#studio').isVisible(),'library parent');
    await p.evaluate(()=>fixtureBack.callback());check(!await p.evaluate(()=>fixtureBack.visible),'Back hidden at home');
   }
   check(f.mutations.length===0,'navigation/filtering sends no mutation');check(f.errors.length===0,'no page errors');await f.context.close();
  }
  for(const mode of ['loading','server-error','expired','no-sdk']){
   const f=await fixture(mode),p=f.page;
   if(mode==='loading'){
    check(await p.locator('#studio-select').isDisabled(),'loading prevents catalogue selection');
    check(await p.locator('#status').textContent()!=='Подключено','no premature connected state');
    f.release();await p.getByText('Подключено',{exact:true}).waitFor();check(await p.locator('#studio-select').isEnabled(),'ready selection enabled');
   }else if(mode==='server-error'){
    await p.locator('#retry-startup').waitFor();check(await p.locator('#status').getAttribute('data-error')==='true','outage is error');
    await p.locator('#retry-startup').click();await p.getByText('Не удалось получить данные.',{exact:true}).waitFor();
    check(await p.locator('#studio-select').isDisabled(),'outage does not show catalogue ready');
   }else if(mode==='expired'){
    await p.getByText('Откройте приложение заново из Telegram.',{exact:true}).waitFor();
    check(await p.evaluate(()=>sessionStorage.getItem('miniapp.user.session'))===null,'expired session removed');
   }else{
    await p.locator('#status').filter({hasText:'Telegram'}).waitFor();
    check(!(await p.locator('#status').textContent()).includes('Подключено'),'missing SDK no fake connected status');
    check(await p.locator('#studio-select').isDisabled(),'missing SDK no fake readiness');
   }
   check(f.mutations.length===0,'failure/loading no mutation');check(f.errors.length===0,'failure/loading no page error');await f.context.close();
  }
  console.log(JSON.stringify({status:'PASS',assertions,classification:'SYNTHETIC_BROWSER_CURRENT_SHELL_NOT_NATIVE_NOT_BACKEND_PROOF'}));
 }finally{await browser.close();}
})().catch(error=>{console.error(error);process.exitCode=1;});
