"""Real guarded PG/loopback HTTP and isolated transport; no Telegram I/O."""
from contextlib import asynccontextmanager
import os
from uuid import UUID,uuid4
import asyncpg
from aiohttp.test_utils import TestClient,TestServer
from aiogram.exceptions import TelegramRetryAfter
from aiogram.methods import SendMessage
from miniapp.backend.web import create_app
from miniapp.backend.session_security import scoped_hash
from elevenbot import r111_broadcasts as core,r111_transport as wire
from elevenbot.r1_runtime_acl import apply_runtime_acl
from scripts.disposable_test_db import require_disposable_dsn
from test_r111_broadcasts import setup,confirmed,deliver


async def sessions(pool,owner,ordinary):
    for token,user,scope in [('a'*43,owner,'admin'),('b'*43,ordinary,'user'),('c'*43,owner,'user')]:
        await pool.execute("INSERT INTO miniapp_sessions(token_hash,init_hash,user_id,expires_at) VALUES($1,$2,$3,now()+interval '10 minutes')",scoped_hash(token,scope),uuid4().bytes,user)


ADMIN={'Host':'admin.flowgen.jcmir.ru','Origin':'https://admin.flowgen.jcmir.ru','Authorization':'Bearer '+'a'*43,'X-Contract-Version':'r1'}
USER={'Host':'flowgen.jcmir.ru','Origin':'https://flowgen.jcmir.ru','Authorization':'Bearer '+'b'*43,'X-Contract-Version':'r1'}
PUBLIC={'Host':'flowgen.jcmir.ru','Origin':'https://flowgen.jcmir.ru'}


@asynccontextmanager
async def runtime_pool(pool):
    schema=await pool.fetchval('SELECT current_schema()');role='r111_dynamic_'+uuid4().hex;runtime=None
    await pool.execute(f'CREATE ROLE {role} NOLOGIN NOINHERIT')
    try:
        await pool.execute(f'GRANT USAGE ON SCHEMA {schema} TO {role}')
        await pool.execute(f'GRANT SELECT,INSERT,UPDATE,DELETE ON ALL TABLES IN SCHEMA {schema} TO {role}')
        await pool.execute(f'GRANT USAGE,SELECT ON ALL SEQUENCES IN SCHEMA {schema} TO {role}')
        async with pool.acquire() as conn:await apply_runtime_acl(conn,role)
        async def restrict(conn):await conn.execute(f'SET ROLE {role}')
        runtime=await asyncpg.create_pool(require_disposable_dsn(os.environ),min_size=1,max_size=5,server_settings={'search_path':schema},setup=restrict)
        yield runtime
        assert not await pool.fetchval("SELECT has_table_privilege($1,$2,'DELETE')",role,schema+'.r111_stage_events')
        assert not await pool.fetchval("SELECT has_column_privilege($1,$2,'created_by','UPDATE')",role,schema+'.r111_broadcasts')
    finally:
        if runtime:await runtime.close()
        await pool.execute(f'DROP OWNED BY {role}')
        await pool.execute(f'DROP ROLE {role}')


async def test_runtime_http_editor_versions_preview_album_and_proof_clicks(env):
    pool,cfg,owner,ordinary,body=await setup(env)
    await sessions(pool,owner,ordinary)
    async with runtime_pool(pool) as runtime,TestClient(TestServer(create_app(runtime,cfg)),headers=ADMIN) as client:
        path='/api/v1/admin/campaigns';op=str(uuid4())
        r=await client.post(path,json=body,headers={'Idempotency-Key':op});assert r.status==201,await r.text()
        draft=(await r.json())['data'];id=draft['id']
        assert (await (await client.post(path,json=body,headers={'Idempotency-Key':op})).json())['data']==draft
        assert (await client.post(path,json=body|{'title':'different'},headers={'Idempotency-Key':op})).status==409
        r=await client.post(path+'/'+id+'/preview',json={'expected_revision':'1'});assert r.status==200,await r.text()
        p=(await r.json())['data'];assert [s['stage'] for s in p['rendered']['stages']]==['album','companion']
        assert p['audience']['unique_count']=='1'
        assert await pool.fetchval('SELECT count(*) FROM telegram_broadcasts')==0
        command={'expected_revision':'1','preview_id':p['preview']['id'],'fingerprint':p['preview']['fingerprint'],'reason':'Synthetic isolated send','isolated':False}
        assert (await client.post(path+'/'+id+'/test-send',json=command)).status==403
        command['isolated']=True
        r=await client.post(path+'/'+id+'/test-send',json=command);assert r.status==200,await r.text()
        data=(await r.json())['data'];assert data['test_transport_accepted']=='1' and data['platform_accepted'] is None
        assert data['stage_counts']=={'sent':'2'} and {s['stage'] for s in data['stages']}=={'album','companion'}
        assert (await client.post(path+'/'+id+'/test-send',json=command)).status==200
        assert await pool.fetchval('SELECT sum(attempts) FROM r111_delivery_stages')==2
        history=(await (await client.get(path+'?kind=broadcast')).json())['data'];assert history['items'][0]['id']==id
        stages=(await (await client.get(path+'/'+id+'/deliveries?limit=1')).json())['data'];assert len(stages['items'])==1 and stages['next_cursor']=='1'
        assert 'token' not in str(stages) and all(isinstance(i,str) for i in stages['items'][0]['message_ids'])
        assert (await client.get(path+'/'+id+'/results?source=telegram')).status==422
        token=await pool.fetchval('SELECT token FROM r111_button_tokens')
        landing=await client.get('/r111/c/'+token,headers=PUBLIC);assert landing.status==200
        assert '/assets/campaign-click.js' in await landing.text()
        assert await pool.fetchval('SELECT count(*) FROM r111_click_events')==0
        assert (await client.get('/api/v1/campaign-clicks/'+token+'?url=https://evil.invalid',headers=PUBLIC,allow_redirects=False)).status==422
        visit=await client.get('/api/v1/campaign-clicks/'+token,headers=PUBLIC,allow_redirects=False)
        assert visit.status==302 and visit.headers['Location']==body['content']['buttons'][0][0]['url']
        data=(await (await client.get(path+'/'+id+'/results')).json())['data'];assert data['clicks']['total']=='0' and data['clicks']['unverified_visits']=='1'
        event=str(uuid4());url='/api/v1/campaign-clicks/'+token
        for _ in range(2):
            click=await client.post(url,json={'event_id':event},headers=USER);assert click.status==200,await click.text()
        assert (await client.post(url,json={'event_id':str(uuid4())},headers=USER)).status==200
        assert (await client.post(url,json={'event_id':str(uuid4())},headers=USER|{'Authorization':'Bearer '+'c'*43})).status==404
        data=(await (await client.get(path+'/'+id+'/results')).json())['data']
        assert data['clicks']['total']=='2' and data['clicks']['unique']=='1' and data['clicks']['ctr']=='100.0'
        assert data['clicks']['buttons'][0]['label']=='Information' and data['read_receipts'] is None and data['blocked_after'] is None
        assert (await client.get(path+'?kind=broadcast',headers=USER)).status==403


async def test_http_draft_stale_preview_and_scoped_body_budget(env):
    pool,cfg,owner,ordinary,body=await setup(env,album=False)
    await sessions(pool,owner,ordinary)
    async with TestClient(TestServer(create_app(pool,cfg)),headers=ADMIN) as client:
        path='/api/v1/admin/campaigns';long=body|{'content':body['content']|{'text':'Я'*4000,'parse_entities':[]}}
        r=await client.post(path,json=long,headers={'Idempotency-Key':str(uuid4())});assert r.status==201,await r.text()
        draft=(await r.json())['data'];id=draft['id']
        p=(await (await client.post(path+'/'+id+'/preview',json={'expected_revision':'1'})).json())['data']
        edited=long|{'title':'new immutable version','expected_revision':'1'}
        r=await client.put(path+'/'+id+'/draft',json=edited,headers={'Idempotency-Key':str(uuid4())});assert r.status==200,await r.text()
        assert (await r.json())['data']['revision']=='2'
        command={'expected_revision':'1','preview_id':p['preview']['id'],'fingerprint':p['preview']['fingerprint'],'reason':'Old version','isolated':True}
        assert (await client.post(path+'/'+id+'/test-send',json=command)).status==409
        assert await pool.fetchval('SELECT count(*) FROM telegram_broadcasts')==0
        bad=body|{'content':body['content']|{'buttons':[[body['content']['buttons'][0][0]|{'url':'https://evil.invalid/'}]]}}
        assert (await client.post(path,json=bad,headers={'Idempotency-Key':str(uuid4())})).status==422
        assert (await client.post(path,json=body|{'content':body['content']|{'text':'<script>unsafe</script>'}},headers={'Idempotency-Key':str(uuid4())})).status==422
        assert (await client.post('/api/v1/session',json={'initData':'x'*13000})).status==413
        assert (await client.get('/api/v1/admin/campaigns?kind=poll')).status==200


async def test_http_due_only_retry_preserves_album_and_stop_is_final(env):
    pool,cfg,owner,ordinary,campaign=await confirmed(env)
    await sessions(pool,owner,ordinary)
    class RetryCompanion(wire.IsolatedBroadcastTransport):
        async def send_message(self,chat_id,**payload):raise TelegramRetryAfter(method=SendMessage(chat_id=chat_id,text=payload['text']),message='Synthetic known rejection',retry_after=1)
    await deliver(pool,cfg,campaign,RetryCompanion())
    queue=UUID(campaign['queue_campaign_id'])
    await pool.execute("UPDATE telegram_broadcast_deliveries SET retry_at=now()-interval '1 second' WHERE broadcast_id=$1",queue)
    async with TestClient(TestServer(create_app(pool,cfg)),headers=ADMIN) as client:
        r=await client.post('/api/v1/admin/campaigns/'+campaign['id']+'/retry',json={'expected_revision':'1','reason':'Synthetic due retry'});assert r.status==200,await r.text()
        data=(await r.json())['data'];assert data['delivered']=='1' and data['partial_recipients']=='0'
        stages=await pool.fetch('SELECT stage,attempts FROM r111_delivery_stages WHERE campaign_id=$1',queue)
        assert {s['stage']:s['attempts'] for s in stages}=={'album':1,'companion':2}
        _,_,_,_,pending=await confirmed(env,album=False,buttons=False)
        path='/api/v1/admin/campaigns/'+pending['id']
        assert (await client.post(path+'/stop',json={'expected_revision':'2','reason':'Stale stop'})).status==409
        r=await client.post(path+'/stop',json={'expected_revision':'1','reason':'Synthetic explicit stop'});assert r.status==200,await r.text()
        assert (await r.json())['data']['queue_state']=='stopped'
        assert (await client.post(path+'/retry',json={'expected_revision':'1','reason':'Must not restart stopped'})).status==409
        assert await pool.fetchval("SELECT coalesce(sum(attempts),0) FROM r111_delivery_stages WHERE campaign_id=$1",UUID(pending['queue_campaign_id']))==0
