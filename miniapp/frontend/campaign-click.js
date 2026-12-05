/* Opaque link is not an authentication credential; only existing USER proof counts. */
'use strict';
const button=document.getElementById('campaign-continue'),status=document.getElementById('campaign-click-status');
const token=location.pathname.split('/').pop();
const allowed=new Set(['flowgen.jcmir.ru','admin.flowgen.jcmir.ru']);
button.onclick=async()=>{
 if(!/^[A-Za-z0-9_-]{43}$/.test(token)){status.textContent='Ссылка недоступна.';return;}
 button.disabled=true;const path='/api/v1/campaign-clicks/'+token;
 let session;try{session=JSON.parse(sessionStorage.getItem('miniapp.user.session'));}catch{}
 if(typeof session?.token==='string'){
  try{const response=await fetch(path,{method:'POST',headers:{Authorization:'Bearer '+session.token,'Content-Type':'application/json','X-Contract-Version':'r1'},body:JSON.stringify({event_id:crypto.randomUUID()})});
   if(response.ok){const result=(await response.json()).data;const url=new URL(result.url);if(url.protocol==='https:'&&allowed.has(url.hostname)&&!url.username&&!url.password){location.assign(url.href);return;}}
  }catch{}
 }
 // Public GET is recorded as an unverified visit, never a verified human click.
 location.assign(path);
};
