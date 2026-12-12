python3 - <<'PY'
import subprocess
code='''import asyncio,json,aiohttp
from elevenbot.config import Config
async def main():
 cfg=Config.env()
 assert cfg.access_mode=='private' and not cfg.generation_enabled and not cfg.payments_enabled
 async with aiohttp.ClientSession(timeout=aiohttp.ClientTimeout(total=20),trust_env=False) as s:
  async with s.post('https://api.telegram.org/bot'+cfg.token+'/getMe',json={}) as r:
   body=await r.json();assert r.status==200 and body['ok'] is True
   me=body['result'];assert str(me['id'])==cfg.token.partition(':')[0]
   print(json.dumps({'classification':'VDS_RUNTIME','configured_bot_binding':True,'main_miniapp_configured':bool(me.get('has_main_web_app'))}))
try:asyncio.run(main())
except Exception as error:
 print(json.dumps({'status':'BLOCKED','error_type':type(error).__name__,'private_detail_suppressed':True}));raise SystemExit(1)
'''
subprocess.run(['docker','exec','-i','flowbridge-vds-test-worker-1','python','-'],input=code.encode(),check=True)
PY
