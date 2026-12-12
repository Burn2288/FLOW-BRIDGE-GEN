/* Synthetic UI only. Optional root allows testing actual incoming source archives. */
const {chromium}=require('playwright');const fs=require('node:fs');const path=require('node:path');const assert=require('node:assert/strict');
const root=process.env.S4_FRONTEND_ROOT||path.resolve(__dirname,'..');
(async()=>{
 const browser=await chromium.launch({headless:true,executablePath:process.env.CHROMIUM_PATH||'/usr/bin/chromium',args:['--no-sandbox']});let assertions=0;
 const check=(v,m)=>{assert.ok(v,m);assertions++;};
 try{
  for(const admin of [false,true])for(const mode of ['ready','no-sdk','empty-proof','rejected-proof']){
   const context=await browser.newContext();const page=await context.newPage();const errors=[],requests=[];
   page.on('pageerror',e=>errors.push(e.message));
   const fixtureSdk=`window.fixtureBack={visible:false,callback:null};const app={initData:${JSON.stringify(mode==='empty-proof'?'':'synthetic-inline-fixture')},ready(){},onEvent(){},safeAreaInset:{top:8,bottom:24},contentSafeAreaInset:{top:16,bottom:12},BackButton:{show(){fixtureBack.visible=true},hide(){fixtureBack.visible=false},onClick(fn){fixtureBack.callback=fn}}};for(const key of ['initDataUnsafe','sendData','openTelegramLink'])Object.defineProperty(app,key,{get(){throw Error('unsupported proof/transition access')}});window.Telegram={WebApp:app};`;
   await context.route('**/*',async r=>{
    const u=new URL(r.request().url()),method=r.request().method();
    if(u.hostname==='telegram.org')return r.fulfill({contentType:'application/javascript',body:mode==='no-sdk'?'':fixtureSdk});
    if(u.pathname.startsWith('/api/')){
     requests.push({method,path:u.pathname});
     if(u.pathname==='/api/v1/session'){
      if(mode==='rejected-proof')return r.fulfill({status:401,json:{error:{code:'INVALID_LAUNCH'}}});
      return r.fulfill({json:admin?{data:{scope:'admin',token:'synthetic-admin'}}:{token:'synthetic-user'}});
     }
     const data={'/api/v1/wallet':{available:0,reserved:0},'/api/v1/catalogue':{models:[],availability:{}},'/api/v1/settings':{theme:'dark'},'/api/v1/works':{works:[]},'/api/v1/jobs':{jobs:[]}}[u.pathname];
     if(data)return r.fulfill({json:data});
     return r.fulfill({status:503,json:{error:'fixture unavailability'}});
    }
    const file=u.pathname==='/'?(admin?'admin.html':'index.html'):u.pathname.replace(/^\/assets\//,'');
    const local=path.join(root,file);
    if(fs.existsSync(local)&&fs.statSync(local).isFile())return r.fulfill({path:local,contentType:file.endsWith('.js')?'application/javascript':file.endsWith('.css')?'text/css':'text/html'});
    return r.fulfill({status:404,body:'fixture missing'});
   });
   await page.goto(admin?'https://admin.flowgen.jcmir.ru/':'https://flowgen.jcmir.ru/');
   const home=admin?'#admin-home':'#home';
   const status=page.locator(admin?'#admin-session-status':'#status');
   if(mode==='ready')await status.filter({hasText:'Подключено'}).waitFor();
   else await page.waitForFunction(admin=>{
    const e=document.querySelector(admin?'#admin-session-status':'#status');
    return e.textContent.trim() && !/Подключение/.test(e.textContent);
   },admin);
   for(const width of [320,360,390,430,1280]){
    await page.setViewportSize({width,height:820});
    check(await page.evaluate(()=>document.documentElement.scrollWidth<=innerWidth),'no overflow '+admin+'/'+mode+'/'+width);
    check(await page.locator(home+' .section-card').count()===(admin?5:2),'approved surface entry count');
    if(admin){
     check((await page.locator(home).textContent()).includes('Управление и аналитика'),'approved subtitle');
     check(await page.locator(home+' [data-route=provider-settings]').isEnabled(),'R112 settings entry enabled');
     check(await page.locator(home+' [data-route=finance]').isEnabled(),'R119 finance entry enabled');
     check(await page.locator(home+' .section-card[disabled]').count()===0,'all five admin home section cards enabled after R119');
     check(await page.locator(home+' [data-route=statistics]').count()===1,'implemented statistics entry retained');
     check(await page.locator(home+' .stats-value').count()===0,'home does not invent or preload statistics');
    }
    if(mode!=='ready'){
     check(!(await status.textContent()).includes('Подключено'),'no fake connected on unsupported/rejected proof');
     if(admin)check(await page.locator('#access-review').isDisabled(),'no administrative mutation while unauthenticated');
     else check(await page.locator('#studio-select').isDisabled(),'no fake ready catalogue');
    }
   }
   if(mode==='no-sdk'||mode==='empty-proof')check(requests.length===0,'no API calls without supported proof');
   if(mode==='rejected-proof'){
    check(requests.length===1&&requests[0].path==='/api/v1/session','invalid proof not retried, no data calls');
    check(await page.evaluate(key=>sessionStorage.getItem(key),admin?'miniapp.admin.session':'miniapp.user.session')===null,'rejected session absent');
   }
   if(mode==='ready'){
    if(admin){
     await page.locator('[data-route=access]').click();check(await page.locator('#admin-access').isVisible(),'admin access reachable');
     check(await page.locator('#admin-access h1').evaluate(e=>e===document.activeElement),'admin heading focus');
     await page.evaluate(()=>fixtureBack.callback());check(await page.locator(home).isVisible(),'admin Back home');
    }else{
     await page.locator('.fb-bottom-nav [data-nav-panel=studio]').click();await page.locator('#studio [data-panel=work-library]').click();
     check(await page.locator('#work-library').isVisible(),'nested user library');await page.evaluate(()=>fixtureBack.callback());
     check(await page.locator('#studio').isVisible(),'library Back parent');await page.evaluate(()=>fixtureBack.callback());
    }
    check(!await page.evaluate(()=>fixtureBack.visible),'home hides SDK Back adapter');
   }
   check(requests.every(r=>r.path==='/api/v1/session'||r.method==='GET'),'no non-session mutation');
   check(errors.length===0,'no JS errors: '+errors.join(';'));await context.close();
  }
  console.log(JSON.stringify({status:'PASS',assertions,classification:'SYNTHETIC_INLINE_PANEL_UX_NOT_NATIVE_OR_AUTH_PROOF'}));
 }finally{await browser.close();}
})().catch(e=>{console.error(e);process.exitCode=1;});
