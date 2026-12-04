"""Disposable loopback-only HTTP/PG browser fixture. No external Telegram calls.

Requires the repository's exact disposable DSN guard. Creates and drops its own
random schema, never connects to VDS or production. Stop with SIGINT for cleanup.
"""
import asyncio,uuid,os,sys,signal
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/'src'));sys.path.insert(0,str(ROOT))
import asyncpg
from aiohttp import web
from dataclasses import replace
from elevenbot.config import Config
from elevenbot.core import Service
from elevenbot.db import migrate
from elevenbot.admin_authority import bootstrap_authority
from elevenbot.admission_store import import_pilots
from miniapp.backend.web import create_app
from scripts.disposable_test_db import require_disposable_dsn
async def main():
 dsn=require_disposable_dsn(os.environ);schema='r1_browser_'+uuid.uuid4().hex
 control=await asyncpg.connect(dsn);await control.execute(f'CREATE SCHEMA {schema}')
 pool=await asyncpg.create_pool(dsn,min_size=1,max_size=10,server_settings={'search_path':schema})
 runner=None
 try:
  await migrate(pool);cfg=Config(token='fixture',access_mode='public');svc=Service(pool,cfg)
  actors={}
  for external in (100,101,102):
   actor=await svc.identity(external);await svc.accept(actor);actors[external]=actor
  async with pool.acquire() as conn:
   await conn.execute("UPDATE identities SET telegram_private=true WHERE platform='telegram'")
   await bootstrap_authority(conn,100,[101],approval='synthetic browser approved roster')
   await import_pilots(conn,actor=actors[100],telegram_ids=[102],approval='synthetic browser approved testers')
   from elevenbot.interaction import MOCK_IMAGE
   for index in range(2):
    await conn.execute("INSERT INTO image_works(id,update_id,user_id,model_id,prompt,image,filename) VALUES($1,$2,$3,'synthetic-image','Owned HTTP browser fixture',$4,'fixture.png')",uuid.uuid4(),-777100-index,actors[100],MOCK_IMAGE)

  runner=web.AppRunner(create_app(pool,replace(cfg,access_mode='private')));await runner.setup()
  await web.TCPSite(runner,'127.0.0.1',39119).start()
  print('READY synthetic HTTP/PG fixture on127.0.0.1:39119',flush=True)
  stop=asyncio.Event()
  loop=asyncio.get_running_loop()
  # Background CI shells may inherit SIGINT ignored; register both explicitly.
  for sig in (signal.SIGINT,signal.SIGTERM):loop.add_signal_handler(sig,stop.set)
  await stop.wait()
 finally:
  if runner:await runner.cleanup()
  await pool.close();await control.execute(f'DROP SCHEMA {schema} CASCADE');await control.close()
if __name__=='__main__':
 try:asyncio.run(main())
 except KeyboardInterrupt:pass
