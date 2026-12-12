python3 - <<'PY'
import json,subprocess
for svc in ('bot','worker','miniapp','db'):
 d=json.loads(subprocess.check_output(['docker','inspect','flowbridge-vds-test-'+svc+'-1']))[0]
 state=d['State']; assert state['Running']
 logs=subprocess.run(['docker','logs','--tail','300',d['Id']],capture_output=True,text=True)
 text=logs.stdout+logs.stderr
 print('CONTAINER',svc,'state='+state['Status'],'health='+state.get('Health',{}).get('Status','NO_DOCKER_HEALTHCHECK'),'restarts='+str(d['RestartCount']), 'tracebacks='+str(text.count('Traceback (most recent call last)')),'process_stopped='+str(text.count('process_stopped')),'telegram_conflicts='+str(text.count('TelegramConflictError')))
 assert d['RestartCount']==0 and 'process_stopped' not in text and 'TelegramConflictError' not in text
PY
docker exec flowbridge-vds-test-bot-1 python -m elevenbot health --component bot
docker exec flowbridge-vds-test-worker-1 python -m elevenbot health --component worker
python3 - <<'PY'
import subprocess
code='''import asyncio,json,os,asyncpg
from elevenbot.admin_authority import current_capabilities
from elevenbot.reconciliation import read_report
async def main():
 c=await asyncpg.connect(os.environ['DATABASE_URL'])
 try:
  async with c.transaction():
   actor=await c.fetchval("SELECT user_id FROM identities WHERE platform='telegram' AND external_id=$1",int(os.environ['Global_admin']))
   caps=await current_capabilities(c,actor)
   assert caps['protected_owner'] and len(caps['capabilities'])==5
   assert await c.fetchval('SELECT count(*) FROM r1_admin_members WHERE active')==1
   assert await c.fetchval('SELECT count(*) FROM r1_pilot_members')==0
  async with c.transaction(isolation='repeatable_read',readonly=True):
   report=await read_report(c,1)
   counts={k:report[k] for k in ('wallet_mismatches','funding_mismatches','referral_obligation_mismatches','referral_payment_reviews')}
   print(json.dumps({'classification':'VDS_RUNTIME','owner_authority_after_recreate':'PASS','active_admins':1,'pilots':0,'financial_diagnostics':counts}))
   assert not any(counts.values())
 finally: await c.close()
asyncio.run(main())
'''
subprocess.run(['docker','exec','-i','flowbridge-vds-test-worker-1','python','-'],input=code.encode(),check=True)
PY
date -u +OBSERVED_AT=%FT%TZ
