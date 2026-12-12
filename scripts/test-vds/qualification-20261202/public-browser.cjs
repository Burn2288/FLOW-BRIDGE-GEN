const fs=require('fs');
const path=require('path');
const tls=require('tls');
const https=require('https');
const crypto=require('crypto');
const {chromium}=require(process.env.QUAL_PLAYWRIGHT_MODULE || 'playwright');
const output=path.resolve(process.env.QUAL_EVIDENCE_DIR || 'docs/implementation/r1-implementation-01/vds/evidence/windows-local');
fs.mkdirSync(output,{recursive:true});
async function certificate(host){return new Promise((resolve,reject)=>{
 const s=tls.connect({host,port:443,servername:host,rejectUnauthorized:true},()=>{const c=s.getPeerCertificate();resolve({host,authorized:s.authorized,subject:c.subject,issuer:c.issuer,valid_from:c.valid_from,valid_to:c.valid_to,fingerprint256:c.fingerprint256});s.end();});s.setTimeout(20000,()=>s.destroy(new Error('timeout')));s.on('error',reject);
});}
async function request(host,url,headers={}){return new Promise((resolve,reject)=>{
 const r=https.get({hostname:host,path:url,headers,timeout:20000},res=>{const chunks=[];res.on('data',x=>chunks.push(x));res.on('end',()=>{const body=Buffer.concat(chunks);resolve({host,path:url,status:res.statusCode,bytes:body.length,sha256:crypto.createHash('sha256').update(body).digest('hex')});});});r.on('error',reject);
});}
(async()=>{
 const result={classification:'VDS_REAL_HTTP',observed_at:new Date().toISOString(),tls:[],http:[],browser:[]};
 for(const host of ['flowgen.jcmir.ru','admin.flowgen.jcmir.ru']){
  result.tls.push(await certificate(host));
  for(const endpoint of ['/','/healthz','/api/v1/session','/api/v1/wallet','/api/v1/profile','/api/v1/admin/capabilities','/assets/admin.js'])result.http.push(await request(host,endpoint));
  result.http.push({...await request(host,'/api/v1/session',{Origin:'https://example.invalid'}),probe:'cross_origin_denied'});
 }
 const browser=await chromium.launch({executablePath:process.env.QUAL_CHROME_PATH,headless:true});
 try{
  for(const host of ['flowgen.jcmir.ru','admin.flowgen.jcmir.ru'])for(const width of [320,360,390,430,1280]){
   const context=await browser.newContext({viewport:{width,height:900},ignoreHTTPSErrors:false});
   const page=await context.newPage();const errors=[];const failures=[];
   page.on('pageerror',e=>errors.push(e.message));page.on('requestfailed',r=>failures.push({url:r.url(),error:r.failure()?.errorText}));
   const response=await page.goto('https://'+host+'/',{waitUntil:'networkidle',timeout:45000});
   const state=await page.evaluate(()=>({title:document.title,status:document.querySelector('[role=status]')?.textContent,viewport:innerWidth,scrollWidth:document.documentElement.scrollWidth,disabledButtons:[...document.querySelectorAll('button:disabled')].length,visibleSections:[...document.querySelectorAll('main section')].filter(e=>!e.hidden).map(e=>e.id)}));
   const file=(host.startsWith('admin.')?'admin':'user')+'-'+width+'.png';
   await page.screenshot({path:path.join(output,file),fullPage:true});
   const navigation=[];
   if(width===390){
    const buttons=host.startsWith('admin.')?['[data-route="access"]','[data-route="administrators"]']:['[data-panel="studio"]','[data-panel="catalogue"]'];
    for(const selector of buttons){const b=page.locator(selector).first();if(await b.isVisible() && await b.isEnabled()){await b.click();navigation.push({selector,visibleSections:await page.locator('main section:visible').evaluateAll(es=>es.map(e=>e.id))});}}
   }
   result.browser.push({host,width,http:response.status(),...state,errors,failures,navigation,screenshot:file});
   await context.close();
  }
 }finally{await browser.close();}
 fs.writeFileSync(path.join(output,'public-checks.json'),JSON.stringify(result,null,2)+'\n');
 console.log(JSON.stringify({tls:result.tls,http:result.http,browser:result.browser.map(({failures,...x})=>({...x,request_failures:failures.length}))},null,2));
})().catch(e=>{console.error(e);process.exit(1)});
