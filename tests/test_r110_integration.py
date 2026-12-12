"""Real loopback HTTP/PG and trusted synthetic updates, no Telegram I/O."""
from types import SimpleNamespace
from uuid import UUID,uuid4
import pytest
from aiohttp.test_utils import TestClient,TestServer
from miniapp.backend.web import create_app
from miniapp.backend.session_security import scoped_hash
from elevenbot import r110_polls as polls
from elevenbot.r109_segments import evaluate
from elevenbot.db import migrate
from elevenbot.telegram import TelegramApp
from elevenbot.r1_runtime_acl import apply_runtime_acl
from test_r110_polls import setup,confirmed,mapped


async def test_http_poll_preview_explicit_isolated_send_history_and_scope(env):
    pool,cfg,owner,ordinary,body=await setup(env,True)
    for token,user,scope in [('a'*43,owner,'admin'),('b'*43,ordinary,'admin'),('c'*43,owner,'user')]:
        await pool.execute("INSERT INTO miniapp_sessions(token_hash,init_hash,user_id,expires_at) VALUES($1,$2,$3,now()+interval '10 minutes')",scoped_hash(token,scope),uuid4().bytes,user)
    headers={'Host':'admin.flowgen.jcmir.ru','Origin':'https://admin.flowgen.jcmir.ru','Authorization':'Bearer '+'a'*43,'X-Contract-Version':'r1'}
    async with TestClient(TestServer(create_app(pool,cfg)),headers=headers) as client:
        path='/api/v1/admin/campaigns'
        for token in ('b'*43,'c'*43):assert (await client.get(path,headers={'Authorization':'Bearer '+token})).status in (401,403)
        op=str(uuid4());r=await client.post(path,json=body,headers={'Idempotency-Key':op});assert r.status==201,await r.text()
        draft=(await r.json())['data'];id=draft['id']
        assert (await (await client.post(path,json=body,headers={'Idempotency-Key':op})).json())['data']==draft
        r=await client.post(path+'/'+id+'/preview',json={'expected_revision':'1'});assert r.status==200,await r.text()
        p=(await r.json())['data'];assert p['audience']['unique_count']=='2'
        assert 'Неанонимный' in p['rendered']['question']
        assert await pool.fetchval('SELECT count(*) FROM telegram_broadcasts')==0
        command={'expected_revision':'1','preview_id':p['preview']['preview_id'],'fingerprint':p['preview']['fingerprint'],'reason':'Synthetic isolated test','isolated':False}
        assert (await client.post(path+'/'+id+'/test-send',json=command)).status==403
        command['isolated']=True
        r=await client.post(path+'/'+id+'/test-send',json=command);assert r.status==200,await r.text()
        data=(await r.json())['data'];assert data['test_transport_accepted']=='2' and data['platform_accepted'] is None
        assert data['state']=='done' and data['answered_users']=='0' and data['read_receipts'] is None
        assert await pool.fetchval('SELECT count(*) FROM campaign_polls')==0
        assert await pool.fetchval('SELECT count(*) FROM r110_isolated_polls')==2
        assert (await client.post(path+'/'+id+'/test-send',json=command)).status==200
        assert await pool.fetchval('SELECT count(*) FROM r110_isolated_polls')==2
        history=(await (await client.get(path+'?kind=poll')).json())['data'];assert history['items'][0]['id']==id
        result=(await (await client.get(path+'/'+id+'/results')).json())['data'];assert result['options'][0]['count']=='0'
        assert (await client.get(path+'/'+id+'/answers')).status==200
        native=(await (await client.get(path+'/'+id+'/results?source=telegram')).json())['data']
        assert native['platform_accepted'] is None and native['answered_users'] is None and native['options'][0]['count'] is None
        assert (await client.get(path+'/'+id+'/results?source=other')).status==422
        assert (await client.get(path+'?kind=unsupported')).status==422
        assert (await client.post(path,json=body|{'content':body['content']|{'anonymous':True}},headers={'Idempotency-Key':str(uuid4())})).status==422


async def test_actual_logical_poll_all_any_options_change_retract_and_restart(env):
    pool,cfg,owner,ordinary,first=await confirmed(env,True)
    one=await mapped(pool,cfg,first,isolated=False)
    _,_,_,_,second=await confirmed(env,True)
    two=await mapped(pool,cfg,second,isolated=False)
    async with pool.acquire() as conn:
        await polls.ingest_answer(conn,100,one[101],101,[0,1],verified_update=True)
        await polls.ingest_answer(conn,101,one[100],100,[1],verified_update=True)
        await polls.ingest_answer(conn,102,two[101],101,[0],verified_update=True)
        a={'type':'poll_answer','poll_version_id':first['poll_version_id'],'option_ids':[first['content']['options'][0]['id']], 'match':'all'}
        b={'type':'poll_answer','poll_version_id':second['poll_version_id'],'option_ids':[second['content']['options'][0]['id']]}
        async def users(combine,clauses):return {u for u,_ in (await evaluate(conn,cfg,{'combine':combine,'clauses':clauses}))[0]}
        assert await users('ALL',[a,b])=={ordinary}
        assert await users('ANY',[a,b])=={ordinary}
        both={**a,'option_ids':[o['id'] for o in first['content']['options']]}
        assert await users('ALL',[both])=={ordinary}
        await polls.ingest_answer(conn,103,one[101],101,[1],verified_update=True)
        assert await users('ALL',[a,b])==set() and await users('ANY',[a,b])=={ordinary}
        await polls.ingest_answer(conn,104,two[101],101,[],verified_update=True)
        assert await users('ANY',[a,b])==set()
        await polls.ingest_answer(conn,100,one[101],101,[0,1],verified_update=True)
        assert await users('ALL',[a])==set()
        data=await polls.results(conn,owner,first['id'],isolated=False)
        assert data['responses']=='2' and [o['votes'] for o in data['options']]==['0','2']
    await migrate(pool)
    async with pool.acquire() as conn:
        assert not (await evaluate(conn,cfg,{'combine':'ALL','clauses':[a]}))[0]
        assert await conn.fetchval('SELECT count(*) FROM poll_answer_events')==5


async def test_poll_answer_trusted_dispatcher_and_no_identity_creation(env):
    pool,cfg,owner,ordinary,campaign=await confirmed(env)
    mapping=await mapped(pool,cfg,campaign,isolated=False)
    app=SimpleNamespace(pool=pool)
    answer=SimpleNamespace(user=SimpleNamespace(id=101,is_bot=False),poll_id=mapping[101],option_ids=[0])
    update=SimpleNamespace(update_id=44,poll_answer=answer)
    await TelegramApp.handle(app,update,from_inbox=True)
    await TelegramApp.handle(app,update,from_inbox=True)
    assert await pool.fetchval('SELECT count(*) FROM poll_answer_events')==1
    count=await pool.fetchval('SELECT count(*) FROM identities')
    answer.user.id=999
    await TelegramApp.handle(app,SimpleNamespace(update_id=45,poll_answer=answer),from_inbox=True)
    assert await pool.fetchval('SELECT count(*) FROM identities')==count
    assert await pool.fetchval("SELECT reason FROM r110_poll_update_receipts WHERE update_id=45")=='RESPONDENT_UNKNOWN'


async def test_generated_runtime_role_poll_acl(env):
    pool,cfg,owner,ordinary,body=await setup(env)
    schema=await pool.fetchval('SELECT current_schema()');role='r110_dynamic_'+uuid4().hex
    await pool.execute(f'CREATE ROLE {role} NOLOGIN NOINHERIT')
    try:
        await pool.execute(f'GRANT USAGE ON SCHEMA {schema} TO {role}')
        await pool.execute(f'GRANT ALL ON ALL TABLES IN SCHEMA {schema} TO {role}')
        async with pool.acquire() as conn:await apply_runtime_acl(conn,role)
        for table in ('r110_poll_versions','campaign_polls','poll_answer_events','r110_poll_update_receipts'):
            assert await pool.fetchval("SELECT has_table_privilege($1,$2,'SELECT,INSERT')",role,schema+'.'+table)
            assert not await pool.fetchval("SELECT has_table_privilege($1,$2,'DELETE')",role,schema+'.'+table)
        assert await pool.fetchval("SELECT has_column_privilege($1,$2,'queue_campaign_id','UPDATE')",role,schema+'.r110_polls')
        assert not await pool.fetchval("SELECT has_column_privilege($1,$2,'created_by','UPDATE')",role,schema+'.r110_polls')
    finally:
        await pool.execute(f'DROP OWNED BY {role}')
        await pool.execute(f'DROP ROLE {role}')
