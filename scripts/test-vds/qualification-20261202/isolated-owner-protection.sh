cd /root/apps/releases/d808a29a73016dd926a8f45e0ecf274822fc3bd6
python3 - <<'PY'
import subprocess
code='''import asyncio,json,os,asyncpg
from pathlib import Path
from urllib.parse import urlsplit,urlunsplit,quote
from uuid import uuid4
from elevenbot.admin_authority import bootstrap_authority,current_capabilities,mutate_admin,AuthorityConflict
from elevenbot.admission_store import import_pilots
async def main():
 data=json.loads(Path('/run/owner-input/owner-input.json').read_text(encoding='utf-8-sig'))
 assert data['ready_for_bootstrap'] and data['configured_bot_is_dedicated_test_bot'] and not data['admins'] and not data['pilots']
 owner=urlsplit(os.environ['DATABASE_URL']); assert owner.hostname=='db' and owner.path=='/elevenbot'
 isolated='flowbridge_restore_20261202'
 admin=await asyncpg.connect(urlunsplit(owner._replace(path='/'+isolated)))
 runtime=await asyncpg.connect(urlunsplit(owner._replace(netloc='elevenbot_app:'+quote(os.environ['APP_DB_PASSWORD'],safe='')+'@db:5432',path='/'+isolated)))
 try:
  external=data['global_admin_telegram_id']
  async with admin.transaction():
   await bootstrap_authority(admin,external,[],data['approval'])
   actor=await admin.fetchval("SELECT user_id FROM identities WHERE platform='telegram' AND external_id=$1",external)
   await import_pilots(admin,actor=actor,telegram_ids=[],approval=data['approval'])
  async with runtime.transaction():
   caps=await current_capabilities(runtime,actor); assert caps['protected_owner'] and len(caps['capabilities'])==5
  denied=0
  probes=[('DELETE FROM r1_authority_state',()),('UPDATE r1_admin_members SET active=false WHERE telegram_id=$1',(external,)),('UPDATE users SET blocked=true WHERE id=$1',(actor,)),("DELETE FROM identities WHERE platform='telegram' AND external_id=$1",(external,)),("INSERT INTO http_admin_role_events(subject_id,actor_id,role,reason) VALUES($1,$1,NULL,'isolated protected-owner probe')",(actor,))]
  for sql,args in probes:
   tx=admin.transaction(); await tx.start()
   try:
    await admin.execute(sql,*args)
   except asyncpg.PostgresError as error:
    if 'PROTECTED_OWNER' in str(error): denied+=1
    else: raise
   finally: await tx.rollback()
  tx=runtime.transaction(); await tx.start()
  try:
   await mutate_admin(runtime,actor=actor,telegram_id=external,enabled=False,expected_revision=0,operation_id=uuid4(),reason='isolated protected-owner probe')
  except AuthorityConflict as error:
   assert 'PROTECTED_OWNER' in str(error); denied+=1
  finally: await tx.rollback()
  assert denied==6
  async with runtime.transaction():
   assert (await current_capabilities(runtime,actor))['protected_owner']
   assert await runtime.fetchval('SELECT count(*) FROM r1_authority_audit')==0
  print(json.dumps({'classification':'VDS_RUNTIME','environment':'ISOLATED_RESTORED_DATABASE','approved_owner_only':True,'protected_owner_denials':denied,'all_probes_rolled_back':True,'source_database_targeted':False}))
 finally:
  await runtime.close(); await admin.close()
asyncio.run(main())
'''
subprocess.run(['docker','compose','-p','flowbridge-vds-test','-f','compose.yaml','-f','compose.miniapp.yaml','-f','compose.qualification.yaml','run','--rm','--no-deps','-T','--user','0:0','-v','/root/flowbridge-qualification/owner-input:/run/owner-input:ro','--entrypoint','python','migrate','-'],input=code.encode(),check=True)
PY
