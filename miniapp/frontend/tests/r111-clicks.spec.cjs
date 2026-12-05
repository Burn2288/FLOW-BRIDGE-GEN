/* Synthetic landing transport: existing USER proof or unverified redirect only. */
const {chromium}=require('playwright'),fs=require('node:fs'),path=require('node:path'),assert=require('node:assert/strict');
(async()=>{
 const browser=await chromium.launch({headless:true,executablePath:process.env.CHROMIUM_PATH,args:['--no-sandbox']});
 for(const verified of [true,false]){
  const context=await browser.newContext(),page=await context.newPage();let posts=0,visits=0;const token='c'.repeat(43),errors=[];page.on('pageerror',e=>errors.push(e.message));
  await context.addInitScript(flag=>{if(location.origin!=='https://flowgen.jcmir.ru')return;sessionStorage.setItem('miniapp.admin.session',JSON.stringify({token:'synthetic-admin-proof'}));if(flag)sessionStorage.setItem('miniapp.user.session',JSON.stringify({token:'synthetic-user-proof'}));},verified);
  await page.route('**/*',async r=>{const req=r.request(),url=new URL(req.url());assert.equal(url.origin,'https://flowgen.jcmir.ru');
   if(url.pathname==='/r111/c/'+token)return r.fulfill({contentType:'text/html',body:'<!doctype html><button id="campaign-continue">Перейти</button><p id="campaign-click-status"></p><script src="/assets/campaign-click.js"></script>'});
   if(url.pathname==='/assets/campaign-click.js')return r.fulfill({contentType:'text/javascript',body:fs.readFileSync(path.join(__dirname,'..','campaign-click.js'))});
   if(url.pathname==='/api/v1/campaign-clicks/'+token){if(req.method()==='POST'){posts++;assert.equal(req.headers().authorization,'Bearer synthetic-user-proof');assert.deepEqual(Object.keys(req.postDataJSON()),['event_id']);assert.match(req.postDataJSON().event_id,/^[0-9a-f-]{36}$/);return r.fulfill({json:{data:{url:'https://flowgen.jcmir.ru/destination',attribution:'verified_subject'}}});}visits++;assert.equal(req.method(),'GET');return r.fulfill({status:302,headers:{location:'https://flowgen.jcmir.ru/destination'}});}
   if(url.pathname==='/destination')return r.fulfill({contentType:'text/html',body:'Destination'});
   throw Error('Unexpected request '+url.pathname);
  });
  await page.goto('https://flowgen.jcmir.ru/r111/c/'+token);assert.equal(posts,0);assert.equal(visits,0);await page.click('#campaign-continue');await page.waitForURL('https://flowgen.jcmir.ru/destination');assert.equal(posts,verified?1:0);assert.equal(visits,verified?0:1);assert.deepEqual(errors,[]);await context.close();
 }
 await browser.close();console.log('R111 landing PASS: explicit action, existing USER proof, ADMIN isolation, unverified fallback; synthetic only');
})().catch(e=>{console.error(e);process.exit(1)});
