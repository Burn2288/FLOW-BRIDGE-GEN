cd /root/apps/releases/d808a29a73016dd926a8f45e0ecf274822fc3bd6
python3 - <<'PY'
import subprocess
code='''import asyncio,json,os,asyncpg
from elevenbot.reconciliation import read_report
async def main():
 c=await asyncpg.connect(os.environ['DATABASE_URL'])
 try:
  async with c.transaction(isolation='repeatable_read',readonly=True):
   await c.execute("SET LOCAL statement_timeout='30s'")
   report=await read_report(c,1)
   counts={k:report[k] for k in ('wallet_mismatches','funding_mismatches','referral_obligation_mismatches','referral_payment_reviews')}
   print(json.dumps({'classification':'VDS_RUNTIME','read_only':True,'financial_diagnostics':counts}))
 finally: await c.close()
asyncio.run(main())
'''
subprocess.run(['docker','compose','-p','flowbridge-vds-test','-f','compose.yaml','-f','compose.miniapp.yaml','-f','compose.qualification.yaml','run','--rm','--no-deps','-T','--entrypoint','python','worker','-'],input=code.encode(),check=True)
PY
