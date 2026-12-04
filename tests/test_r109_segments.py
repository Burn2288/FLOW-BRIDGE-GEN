"""Synthetic actors and guarded disposable PG; no real Telegram or payment."""
from datetime import timedelta
import json
from types import SimpleNamespace
from uuid import uuid4

import pytest
from aiohttp.test_utils import TestClient,TestServer

from elevenbot.broadcasts import Broadcasts,BroadcastWorker
from elevenbot.r109_segments import evaluate,save_segment,preview,SegmentConflict,SourceUnavailable
from elevenbot.r109_campaigns import materialize,result,stop,record_click
from miniapp.backend.web import create_app
from miniapp.backend.session_security import scoped_hash
from test_r108_finance import payment


async def available(env):
    pool,cfg,svc,owner=env
    b=await svc.identity(101);await svc.accept(b)
    await pool.execute("UPDATE identities SET telegram_private=true WHERE platform='telegram'")
    return b


async def saved(conn,actor,predicate):
    return await save_segment(conn,actor,{'name':'synthetic segment','expected_revision':'0','predicate':predicate},uuid4())


async def snap(pool,cfg,owner,predicate):
    async with pool.acquire() as conn,conn.transaction(isolation='repeatable_read'):
        segment=await saved(conn,owner,predicate)
        from uuid import UUID
        return await preview(conn,cfg,owner,UUID(segment['id']),int(segment['revision']))


ALL={'combine':'ALL','clauses':[{'type':'all_eligible'}]}


async def test_all_any_mandatory_exclusions_boundaries_paid_and_poll_unknown(env):
    pool,cfg,svc,owner=env;b=await available(env)
    others=[]
    for external in (102,103,104,105,106):
        user=await svc.identity(external)
        if external!=102:await svc.accept(user)
        others.append(user)
    await pool.execute("UPDATE identities SET telegram_private=true WHERE external_id<>103")
    await pool.execute('UPDATE users SET blocked=true WHERE id=$1',others[2])
    await pool.execute('UPDATE identities SET broadcast_opt_out=true WHERE external_id=105')
    await pool.execute("UPDATE r1_pilot_state SET mode='private'")
    await pool.execute('INSERT INTO r1_pilot_members(telegram_id) VALUES(103),(104),(105) ON CONFLICT DO NOTHING')
    await payment(env,user=owner)
    now=await pool.fetchval('SELECT now()');boundary=now-timedelta(hours=2)
    await pool.execute('UPDATE users SET created_at=$2 WHERE id=$1',b,boundary)
    paid={'type':'paid_topup'};registered={'type':'registered_between','from':boundary.isoformat(),'to':(now-timedelta(hours=1)).isoformat()}
    async with pool.acquire() as conn,conn.transaction():
        members,excluded,_,_=await evaluate(conn,cfg,ALL)
        assert {u for u,t in members}=={owner,b}
        assert excluded=={'no_consent':1,'no_admission':2,'unreachable':1,'opted_out':1,'not_matching':0}
        assert not (await evaluate(conn,cfg,{'combine':'ALL','clauses':[paid,registered]}))[0]
        assert {u for u,t in (await evaluate(conn,cfg,{'combine':'ANY','clauses':[paid,registered,paid]}))[0]}=={owner,b}
        assert {u for u,t in (await evaluate(conn,cfg,{'combine':'ALL','clauses':[registered]}))[0]}=={b}
        # Exact [from,to): the boundary is included once, never by its predecessor.
        before={'type':'registered_between','from':(boundary-timedelta(hours=1)).isoformat(),'to':boundary.isoformat()}
        assert b not in {u for u,t in (await evaluate(conn,cfg,{'combine':'ALL','clauses':[before]}))[0]}
        with pytest.raises(SourceUnavailable,match='POLL_SOURCE_UNAVAILABLE'):
            await evaluate(conn,cfg,{'combine':'ANY','clauses':[{'type':'poll_answer','poll_id':'not-invented','option_ids':[]}]})
    # Future poll consumer contract only: no poll constructor/ingestion is implemented.
    option1,option2=uuid4(),uuid4()
    await pool.execute('CREATE TABLE campaign_polls(telegram_poll_id text PRIMARY KEY,recipient_user_id uuid,anonymous boolean,option_map jsonb)')
    await pool.execute('CREATE TABLE poll_current_answers(telegram_poll_id text,user_id uuid,option_ids integer[])')
    await pool.execute("INSERT INTO campaign_polls VALUES('synthetic-poll',$1,false,$2::jsonb)",b,json.dumps({'0':str(option1),'1':str(option2)}))
    await pool.execute("INSERT INTO poll_current_answers VALUES('synthetic-poll',$1,ARRAY[0,1])",b)
    async with pool.acquire() as conn,conn.transaction():
        predicate={'combine':'ALL','clauses':[{'type':'poll_answer','poll_id':'synthetic-poll','option_ids':[str(option1),str(option2)],'match':'all'}]}
        assert (await evaluate(conn,cfg,predicate))[0]==[(b,101)]
        await conn.execute("UPDATE poll_current_answers SET option_ids=ARRAY[]::integer[]")
        assert not (await evaluate(conn,cfg,predicate))[0]
        assert (await evaluate(conn,cfg,{'combine':'ALL','clauses':[{'type':'poll_nonresponse','poll_id':'synthetic-poll'}]}))[0]==[(b,101)]


async def test_snapshot_revisions_queue_withdrawal_counters_and_authenticated_callback(env):
    pool,cfg,svc,owner=env;b=await available(env)
    p=await snap(pool,cfg,owner,ALL)
    from uuid import UUID
    assert p['unique_count']=='2' and p['legal_dependency_status']=='IMPLEMENTED_PENDING_AUDIT_R1_21_05'
    assert await pool.fetchval('SELECT count(*) FROM audience_preview_members WHERE preview_id=$1',UUID(p['preview_id']))==2
    async with pool.acquire() as conn,conn.transaction():
        campaign=await materialize(conn,cfg,owner,UUID(p['preview_id']),p['fingerprint'])
        assert await materialize(conn,cfg,owner,UUID(p['preview_id']),p['fingerprint'])==campaign
    id=UUID(campaign['id']);assert campaign['state']=='r109_queued'
    assert await pool.fetchval('SELECT count(*) FROM campaign_recipients WHERE campaign_id=$1',id)==2
    assert await Broadcasts(pool,cfg=cfg).claim() is None
    # Withdrawal after snapshot materialization, before isolated dispatch.
    await pool.execute('UPDATE identities SET accepted_at=NULL WHERE user_id=$1',b)
    class FakeBot:
        def __init__(self):self.calls=[]
        async def send_message(self,chat,text,**kwargs):
            self.calls.append((chat,kwargs));return SimpleNamespace(message_id=7)
    bot=FakeBot();queue=Broadcasts(pool,test_transport=True,cfg=cfg)
    worker=BroadcastWorker(queue,bot,lambda rows:rows)
    while (claim:=await queue.claim()) is not None:await worker.deliver(claim)
    assert len(bot.calls)==1 and bot.calls[0][0]==100
    callback=bot.calls[0][1]['reply_markup'].inline_keyboard[0][0].callback_data
    assert callback=='r109click:'+str(id) and len(callback.encode())<=64
    async with pool.acquire() as conn,conn.transaction():
        data=await result(conn,id)
        assert data['recipient_count']=='2' and data['counts']=={'sent':'1','opted_out':'1'}
        assert data['platform_accepted'] is None and data['read_receipts'] is None
        event=uuid4();await record_click(conn,owner,id,event);await record_click(conn,owner,id,event)
        await record_click(conn,owner,id,uuid4())
        with pytest.raises(LookupError):await record_click(conn,b,id,uuid4())
        data=await result(conn,id)
        assert data['clicks']=={'total':'2','unique':'1','ctr_percent':'100.0'}
    assert await queue.claim() is None
    # Changed membership between preview and confirmation requires a new preview.
    p=await snap(pool,cfg,owner,ALL)
    await pool.execute('UPDATE identities SET telegram_private=false WHERE user_id=$1',owner)
    async with pool.acquire() as conn,conn.transaction():
        with pytest.raises(SegmentConflict,match='AUDIENCE_CHANGED'):
            await materialize(conn,cfg,owner,UUID(p['preview_id']),p['fingerprint'])
    await pool.execute('UPDATE identities SET telegram_private=true WHERE user_id=$1',owner)
    p=await snap(pool,cfg,owner,ALL)
    async with pool.acquire() as conn,conn.transaction():
        second=await materialize(conn,cfg,owner,UUID(p['preview_id']),p['fingerprint'])
    claim=await queue.claim();assert claim is not None
    async with pool.acquire() as conn,conn.transaction():
        stopped=await stop(conn,UUID(second['id']),owner,'synthetic stop before dispatch')
        assert stopped['counts']=={'stopped':'1'}
    await worker.deliver(claim);assert len(bot.calls)==1


async def test_http_admin_scope_idempotency_cas_and_preview_primary_sql(env):
    pool,cfg,svc,owner=env;ordinary=await available(env)
    from uuid import UUID
    for token,user,scope in [('a'*43,owner,'admin'),('b'*43,ordinary,'admin'),('c'*43,owner,'user')]:
        await pool.execute("INSERT INTO miniapp_sessions(token_hash,init_hash,user_id,expires_at) VALUES($1,$2,$3,now()+interval '10 minutes')",scoped_hash(token,scope),uuid4().bytes,user)
    # Match the real runtime role: broad historical table defaults, restricted
    # new immutable tables. Owner-only fixture connections would miss grant bugs.
    import asyncpg,os
    from scripts.disposable_test_db import require_disposable_dsn
    schema=await pool.fetchval('SELECT current_schema()');role='r109_runtime_'+uuid4().hex
    await pool.execute(f'CREATE ROLE {role} NOLOGIN')
    await pool.execute(f'GRANT elevenbot_app TO {role}')
    await pool.execute(f'GRANT USAGE ON SCHEMA {schema} TO {role}')
    await pool.execute(f'GRANT USAGE,SELECT ON ALL SEQUENCES IN SCHEMA {schema} TO {role}')
    new_tables={'audience_segments','audience_segment_versions','audience_previews','audience_preview_members','r109_communication_campaigns','campaign_recipients','campaign_click_tokens','campaign_click_events'}
    for row in await pool.fetch('SELECT tablename FROM pg_tables WHERE schemaname=$1',schema):
        if row['tablename'] not in new_tables:
            await pool.execute(f'GRANT SELECT,INSERT,UPDATE,DELETE ON {schema}."{row["tablename"]}" TO {role}')
    async def restricted_setup(conn):await conn.execute(f'SET ROLE {role}')
    runtime=await asyncpg.create_pool(require_disposable_dsn(os.environ),min_size=1,max_size=4,server_settings={'search_path':schema},setup=restricted_setup)
    headers={'Host':'admin.flowgen.jcmir.ru','Origin':'https://admin.flowgen.jcmir.ru','Authorization':'Bearer '+'a'*43,'X-Contract-Version':'r1'}
    try:
        async with TestClient(TestServer(create_app(runtime,cfg)),headers=headers) as client:
            path='/api/v1/admin/segments'
            for token in ('b'*43,'c'*43):assert (await client.get(path,headers={'Authorization':'Bearer '+token})).status in (401,403)
            payload={'name':'<script>synthetic</script>','expected_revision':'0','predicate':ALL};op=str(uuid4())
            response=await client.post(path,json=payload,headers={'Idempotency-Key':op});assert response.status==201,await response.text()
            segment=(await response.json())['data']
            assert (await (await client.post(path,json=payload,headers={'Idempotency-Key':op})).json())['data']==segment
            assert (await client.post(path,json={**payload,'name':'different'},headers={'Idempotency-Key':op})).status==409
            response=await client.post(path+'/preview',json={'id':segment['id'],'expected_revision':segment['revision']});assert response.status==200,await response.text()
            p=(await response.json())['data'];assert p['unique_count']=='2'
            assert int(p['unique_count'])==await pool.fetchval('SELECT count(*) FROM audience_preview_members WHERE preview_id=$1',UUID(p['preview_id']))
            bad={**payload,'predicate':{'combine':'ANY','clauses':[]}}
            assert (await client.post(path,json=bad,headers={'Idempotency-Key':str(uuid4())})).status==422
            assert (await client.get('/api/v1/admin/communication-tests',headers={'Host':'flowgen.jcmir.ru','Origin':'https://flowgen.jcmir.ru','Authorization':'Bearer '+'c'*43})).status==403
            frozen={'preview_id':p['preview_id'],'fingerprint':p['fingerprint']}
            response=await client.post('/api/v1/admin/communication-tests',json=frozen);assert response.status==200,await response.text()
            first=(await response.json())['data']
            replay=(await (await client.post('/api/v1/admin/communication-tests',json=frozen)).json())['data']
            assert first['id']==replay['id'] and first['fingerprint']==replay['fingerprint'] and first['recipient_count']=='2'
            assert await pool.fetchval('SELECT count(*) FROM telegram_broadcast_deliveries WHERE broadcast_id=$1',UUID(first['id']))==2
    finally:
        await runtime.close()
        await pool.execute(f'DROP OWNED BY {role}')
        await pool.execute(f'DROP ROLE {role}')
