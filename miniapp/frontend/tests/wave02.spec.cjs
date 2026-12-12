/* Synthetic browser regression only. Every request is intercepted; no live API. */
const {chromium} = require('playwright');
const fs = require('node:fs');
const path = require('node:path');
const assert = require('node:assert/strict');
const base = path.resolve(__dirname, '..');
const sdk = `window.fixtureBack={visible:false,callback:null};window.fixtureEvents={};window.Telegram={WebApp:{initData:'synthetic-wave02',ready(){},onEvent(name,fn){fixtureEvents[name]=fn},safeAreaInset:{top:8,bottom:12,left:0,right:0},contentSafeAreaInset:{top:16,bottom:8,left:0,right:0},BackButton:{show(){fixtureBack.visible=true},hide(){fixtureBack.visible=false},onClick(fn){fixtureBack.callback=fn}}}};`;
(async () => {
  const browser = await chromium.launch({headless:true,executablePath:process.env.CHROMIUM_PATH || '/usr/bin/chromium',args:['--no-sandbox']});
  let checks = 0;
  const check = (value, message) => { assert.ok(value, message); checks++; };
  try {
    for (const admin of [false,true]) {
      const context = await browser.newContext();
      const page = await context.newPage();
      const errors = []; let mutations = 0;
      page.on('pageerror', e => errors.push(e.message));
      await context.route('**/*', async route => {
        const url = new URL(route.request().url());
        if (url.hostname === 'telegram.org') return route.fulfill({contentType:'application/javascript',body:sdk});
        if (url.pathname.startsWith('/api/')) {
          if (route.request().method() !== 'GET' && url.pathname !== '/api/v1/session') mutations++;
          let data;
          if (url.pathname === '/api/v1/session') data = admin ? {data:{scope:'admin',token:'synthetic-admin',user_id:'00000000-0000-4000-8000-000000000123'}} : {token:'synthetic-user'};
          else if (url.pathname === '/api/v1/wallet') data = {available:0,reserved:0};
          else if (url.pathname === '/api/v1/catalogue') data = {models:[],availability:{}};
          else if (url.pathname === '/api/v1/settings') data = {theme:'dark'};
          else if (url.pathname === '/api/v1/works') data = {works:[]};
          else if (url.pathname === '/api/v1/admin/admins') data = {data:{items:[{telegram_id:'123',user_id:'00000000-0000-4000-8000-000000000123',revision:'1',active:true,protected_owner:true}],next_cursor:null}};
          else return route.fulfill({status:404,json:{error:'unsupported fixture endpoint'}});
          return route.fulfill({json:data});
        }
        const filename = url.pathname === '/' ? (admin ? 'admin.html' : 'index.html') : url.pathname.replace(/^\/assets\//,'');
        const local = path.join(base,filename);
        if (!fs.existsSync(local) || !fs.statSync(local).isFile()) return route.fulfill({status:404,body:'fixture missing'});
        return route.fulfill({path:local,contentType:filename.endsWith('.js')?'application/javascript':filename.endsWith('.css')?'text/css':'text/html'});
      });
      await page.goto(admin ? 'https://admin.flowgen.jcmir.ru/' : 'https://flowgen.jcmir.ru/');
      await page.waitForFunction(() => document.querySelector('.notice').textContent.includes('Подключено'));
      for (const width of [320,360,390,430,1280]) {
        await page.setViewportSize({width,height:900});
        await page.evaluate(() => {
          Telegram.WebApp.safeAreaInset = {top:8,bottom:28,left:30,right:34};
          Telegram.WebApp.contentSafeAreaInset = {top:16,bottom:12,left:18,right:20};
          fixtureEvents.safeAreaChanged();
        });
        check(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth), `home overflow ${admin}/${width}`);
        const padding = await page.locator('nav').evaluate(e => {const s=getComputedStyle(e);return [s.paddingLeft,s.paddingRight,s.paddingBottom].map(parseFloat)});
        check(padding[0]>=30 && padding[1]>=34 && padding[2]>=28, `dynamic footer safe areas ${admin}/${width}`);
        if (admin) {
          await page.locator('[data-route=access]').click();
          await page.locator('[data-route=administrators]').click();
          await page.getByText('Список загружен',{exact:false}).waitFor();
          check(await page.evaluate(() => document.activeElement.id === 'roster-title'), 'admin heading focus');
          await page.locator('#access-id').fill('456');
          await page.locator('#access-reason').fill('Synthetic review only');
          await page.locator('#access-review').click();
          check(await page.locator('#access-confirm').isVisible(), 'review opened');
          check(await page.locator('#access-confirm').evaluate(e => e.getBoundingClientRect().width <= innerWidth), 'review fits');
          await page.evaluate(() => fixtureBack.callback());
          check(!await page.locator('#access-confirm').isVisible(), 'native Back cancels review');
          check(await page.locator('#admin-roster').isVisible(), 'review Back keeps roster');
          check(await page.evaluate(() => document.activeElement.id === 'access-review'), 'review focus restored');
          check(mutations === 0, 'Back sends no mutation');
          await page.evaluate(() => fixtureBack.callback());
          check(await page.locator('#admin-access').isVisible(), 'Back returns access');
          await page.evaluate(() => fixtureBack.callback());
        } else {
          await page.locator('.fb-bottom-nav [data-nav-panel=studio]').click();
          await page.getByRole('button',{name:'Каталог моделей'}).click();
          await page.evaluate(() => fixtureBack.callback());
          check(await page.locator('#studio').isVisible(), 'Back restores studio');
          check(await page.locator('#studio h1').evaluate(e => e === document.activeElement), 'user heading focus');
          await page.evaluate(() => fixtureBack.callback());
        }
        check(!await page.evaluate(() => fixtureBack.visible), 'home hides Back');
        check(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth), `returned home overflow ${admin}/${width}`);
      }
      check(errors.length === 0, 'no page errors: '+errors.join(';'));
      await context.close();
    }
    console.log(JSON.stringify({status:'PASS',checks,evidence:'SYNTHETIC_BROWSER_ONLY_NATIVE_NOT_RUN'}));
  } finally { await browser.close(); }
})().catch(e => {console.error(e);process.exitCode=1;});
