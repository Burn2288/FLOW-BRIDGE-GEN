/* Real public pages only. No credentials, injected SDK, fixture data or mutations. */
const {chromium}=require('playwright');
const fs=require('node:fs');
const path=require('node:path');
const out=__dirname;
(async()=>{
 const proxyURL=process.env.HTTPS_PROXY;
 if(!proxyURL)throw Error('This qualification requires the existing environment HTTPS proxy; no invented proxy or TLS bypass.');
 const parsed=new URL(proxyURL);
 if(parsed.username||parsed.password)throw Error('Credentialed proxy requires a separately reviewed redacted configuration.');
 const browser=await chromium.launch({headless:true,executablePath:'/usr/bin/chromium',proxy:{server:parsed.origin},args:['--no-sandbox']});
 const results=[];
 try{
  for(const host of ['flowgen.jcmir.ru','admin.flowgen.jcmir.ru']){
   const context=await browser.newContext({viewport:{width:390,height:844},ignoreHTTPSErrors:false});
   const blocked=[];const responses=[];const failed=[];const errors=[];
   // A safety guard blocks mutations; it never supplies mock page/API responses.
   await context.route('**/*',async route=>{
    if(!['GET','HEAD'].includes(route.request().method())){blocked.push({method:route.request().method(),url:route.request().url()});await route.abort('blockedbyclient');return;}
    await route.continue();
   });
   const page=await context.newPage();
   page.on('response',response=>responses.push({url:response.url(),status:response.status()}));
   page.on('requestfailed',request=>failed.push({url:request.url(),error:request.failure()?.errorText}));
   page.on('pageerror',error=>errors.push(error.message));
   const result={host,observed_at:new Date().toISOString(),transport:'CONFIGURED_HTTPS_PROXY_REAL_NETWORK_NO_MOCK',tls:'STRICT_BROWSER_DEFAULT_TRUST_NO_IGNORE',auth:'NONE',blocked_mutations:blocked,responses,failed_requests:failed,page_errors:errors,widths:[]};
   try{
    const response=await page.goto('https://'+host+'/',{waitUntil:'networkidle',timeout:25000});
    result.status=response?.status();result.title=await page.title();
    result.public_text=(await page.locator('body').innerText()).slice(0,5000);
    result.is_application_document=await page.locator('script[src="/assets/app.js"],script[src="/assets/admin.js"]').count()>0;
    for(const width of [320,360,390,430,1280]){
     await page.setViewportSize({width,height:900});
     const suffix=result.is_application_document?'unauthenticated-app':'http-error-diagnostic-not-ui-pass';
     const filename=`public-${host}-${width}-${suffix}.png`;
     await page.screenshot({path:path.join(out,filename),fullPage:true});
     result.widths.push({width,document_scroll_width:await page.evaluate(()=>document.documentElement.scrollWidth),horizontal_overflow:await page.evaluate(()=>document.documentElement.scrollWidth>innerWidth),screenshot:filename,classification:result.is_application_document?'VDS_REAL_HTTP_UNAUTHENTICATED_BROWSER_ONLY':'HTTP_ERROR_DIAGNOSTIC_NOT_APPLICATION_ACCEPTANCE'});
    }
   }catch(error){result.error=error.message;result.classification='BLOCKED_BROWSER_NAVIGATION_OR_TLS';}
   results.push(result);await context.close();
  }
 }finally{await browser.close();}
 const report={observed_at:new Date().toISOString(),evidence:'REAL_PUBLIC_NETWORK_ORDINARY_BROWSER_NO_AUTH_NO_MUTATIONS_NOT_NATIVE',deployed_identity:'NOT_ESTABLISHED',results};
 fs.writeFileSync(path.join(out,'public-browser-results.json'),JSON.stringify(report,null,2)+'\n');
 console.log(JSON.stringify(report,null,2));
})().catch(error=>{console.error(error.message);process.exitCode=1;});
