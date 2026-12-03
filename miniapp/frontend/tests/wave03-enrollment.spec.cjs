/* Synthetic presentation fixtures only: no SDK, auth, device keys or backend. */
const {chromium} = require('playwright');
const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');
const base = path.resolve(__dirname,'..');
const states = ['first-device','loading','waiting','verified-return','expired','cancelled','denied','unsupported','lost-device','recovery','error'];
(async()=>{
  const browser=await chromium.launch({headless:true,executablePath:process.env.CHROMIUM_PATH || '/usr/bin/chromium',args:['--no-sandbox']});
  let assertions=0;
  const check=(value,message)=>{assert.ok(value,message);assertions++;};
  for(const filename of ['index.html','admin.html','app.js','admin.js','shell.js'])check(!fs.readFileSync(path.join(base,filename),'utf8').includes('enrollment-view'),'production does not load enrollment candidate: '+filename);
  try {
    for(const scope of ['user','admin']) {
      const context=await browser.newContext();const page=await context.newPage();
      const errors=[],requests=[];
      page.on('pageerror',error=>errors.push(error.message));
      await context.route('**/*',async route=>{
        const u=new URL(route.request().url());requests.push(u.pathname);
        if(u.pathname==='/')return route.fulfill({contentType:'text/html',body:`<!doctype html><html lang="ru"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><link rel="stylesheet" href="/assets/style.css"><main><button id="opener">Открыть макет</button><div id="fixture"></div></main><script type="module" src="/fixture.js"></script></html>`,headers:{'Content-Security-Policy':"default-src 'none'; script-src 'self'; style-src 'self'"}});
        if(u.pathname==='/fixture.js')return route.fulfill({contentType:'application/javascript',body:`
          for(const name of ['fetch','XMLHttpRequest','WebSocket','EventSource','Telegram','localStorage','sessionStorage','indexedDB'])Object.defineProperty(window,name,{get(){throw Error('Forbidden presentation dependency: '+name)}});
          const {createEnrollmentView,enrollmentStates}=await import('/enrollment-view.js');
          window.fixtureStates=enrollmentStates;window.intents=[];window.createView=createEnrollmentView;
          document.querySelector('#opener').focus();
          window.view=createEnrollmentView({container:document.querySelector('#fixture'),scope:'${scope}',onIntent:intent=>intents.push(intent)});
          view.render('first-device');window.fixtureReady=true;
        `});
        const filename=u.pathname==='/assets/style.css'?'style.css':u.pathname==='/enrollment-view.js'?'enrollment-view.js':null;
        if(!filename)throw Error('Unexpected fixture network request: '+u.pathname);
        return route.fulfill({path:path.join(base,filename),contentType:filename.endsWith('.css')?'text/css':'application/javascript'});
      });
      await page.goto(scope==='admin'?'https://admin.flowgen.jcmir.ru/':'https://flowgen.jcmir.ru/');
      await page.waitForFunction(()=>window.fixtureReady);
      check(await page.evaluate(expected=>JSON.stringify(fixtureStates)===JSON.stringify(expected),states),'state inventory');
      const panel=page.locator('#fixture > section');
      for(const width of [320,360,390,430,1280]) {
        await page.setViewportSize({width,height:800});
        for(const state of states) {
          // Explicit different state ensures transition focus even after prior review.
          await page.evaluate(state=>{view.render('unsupported');view.render(state);},state);
          check(await page.evaluate(()=>document.documentElement.scrollWidth<=innerWidth),`overflow ${scope}/${state}/${width}`);
          check(await panel.getByRole('heading').evaluate(e=>e===document.activeElement),'focus on state heading');
          check(await panel.getByRole('status').getAttribute('aria-live')==='polite','live status');
          check(await panel.locator('[aria-busy]').getAttribute('aria-busy')===String(['loading','waiting'].includes(state)),'honest loading');
          check((await panel.textContent()).includes(scope==='admin'?'не назначает ADMIN':'проверку доступа'),'scope distinction');
          check(await panel.getByRole('button',{name:'Назад',exact:true}).isEnabled(),'Back available');
          check(!/Вход выполнен|Вы авторизованы|Доступ предоставлен/.test(await panel.textContent()),'no authentication success claim');
        }
      }
      // Actual keyboard activation and duplicate intents are bounded until a new state.
      await page.evaluate(()=>{view.render('first-device');intents.length=0;});
      await panel.getByRole('button',{name:'Продолжить подтверждение',exact:true}).focus();
      await page.keyboard.press('Enter');
      await page.evaluate(()=>{document.querySelector('#fixture .primary').click();view.render('first-device');document.querySelector('#fixture .primary').click();});
      check(await page.evaluate(scope=>intents.length===1&&intents[0].intent==='confirm'&&intents[0].scope===scope,scope),'one correctly scoped confirmation intent');
      check(await page.evaluate(()=>intents.length)===1,'same-state rerender cannot resend intent');
      check(await panel.locator('.primary').isDisabled(),'confirmation latched after intent');
      check(await panel.getByRole('button',{name:'Назад',exact:true}).isEnabled(),'Back remains available after confirmation intent');
      check(await panel.getByRole('heading').evaluate(e=>e===document.activeElement),'focus retained after action');
      await page.keyboard.press('Escape');await page.evaluate(()=>view.back());
      check(await page.evaluate(()=>intents.length===2&&intents.at(-1).intent==='cancel'),'cancel remains available after confirmation, exit deduplicated');
      check(await panel.getByRole('button').evaluateAll(nodes=>nodes.every(n=>n.disabled)),'exit latches all actions');
      // New state explicitly supplied by host; Escape asks cancellation, no local result.
      await page.evaluate(()=>view.render('waiting'));await page.keyboard.press('Escape');
      check(await page.evaluate(()=>intents.at(-1).intent)==='cancel','Escape requests cancel');
      check((await panel.getByRole('status').textContent()).includes('Серверный результат не подтверждён'),'cancel result not fabricated');
      await page.evaluate(()=>{view.render('expired');view.back();});
      check(await page.evaluate(()=>intents.at(-1).intent)==='back','Back adapter emits return');
      // A detached button from a retired screen cannot emit an intent.
      await page.evaluate(()=>{view.render('recovery');window.retired=document.querySelector('#fixture .primary');view.render('denied');intents.length=0;retired.click();});
      check(await page.evaluate(()=>intents.length)===0,'retired UI action ignored');
      await page.evaluate(()=>view.render('<img src=x onerror=alert(1)>'));
      check((await panel.getByRole('heading').textContent()).includes('недоступно'),'unknown input fails to unsupported');
      check(await panel.locator('.primary').count()===0,'unsupported has no confirmation');
      check(await panel.locator('img').count()===0,'untrusted state not interpolated');
      // Large text and established design tokens, both themes.
      await page.setViewportSize({width:320,height:800});
      await page.evaluate(()=>{document.documentElement.style.fontSize='200%';view.render('lost-device');});
      check(await page.evaluate(()=>document.documentElement.scrollWidth<=innerWidth),'large text reflow');
      for(const theme of ['dark','light']) {
        await page.evaluate(theme=>document.documentElement.dataset.theme=theme,theme);
        const colors=await panel.evaluate(e=>({surface:getComputedStyle(e).backgroundColor,body:getComputedStyle(document.body).color}));
        check(colors.surface===(theme==='dark'?'rgb(17, 29, 61)':'rgb(255, 255, 255)'),'shared surface token '+theme);
        check(colors.body===(theme==='dark'?'rgb(247, 249, 255)':'rgb(18, 32, 66)'),'shared text token '+theme);
      }
      await page.evaluate(()=>{view.destroy();view.destroy();view.render('first-device');view.back();});
      check(await panel.count()===0,'destroy removes view permanently');
      check(await page.locator('#opener').evaluate(e=>e===document.activeElement),'destroy restores opener focus');
      check(await page.evaluate(()=>{try{createView({container:document.querySelector('#fixture'),scope:'owner'});return false;}catch{return true;}}),'invalid scope rejected');
      await page.evaluate(()=>{window.view=createView({container:document.querySelector('#fixture'),scope:'user',onIntent(){throw Error('private detail')}});view.render('recovery');view.back();view.back();});
      check((await page.locator('#fixture [role=status]').textContent()).includes('неизвестен'),'callback failure honest unknown');
      check(!(await page.locator('#fixture').textContent()).includes('private detail'),'callback error not exposed');
      check(requests.every(p=>['/','/fixture.js','/assets/style.css','/enrollment-view.js'].includes(p)),'asset requests only');
      check(errors.length===0,'no browser errors: '+errors.join(';'));
      await context.close();
    }
    console.log(JSON.stringify({status:'PASS',assertions,classification:'SYNTHETIC_PRESENTATION_ONLY_NO_AUTH_NO_NATIVE'}));
  } finally {await browser.close();}
})().catch(error=>{console.error(error);process.exitCode=1;});
