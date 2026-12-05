from datetime import datetime, timedelta, timezone
from uuid import uuid4

import pytest
from aiohttp.test_utils import TestClient, TestServer
from aiogram.types import Update

from elevenbot.r108_activity import record_event, bot_event_type
from elevenbot.r108_statistics import read_statistics, window, metric
from miniapp.backend.web import create_app
from miniapp.backend.session_security import scoped_hash


def test_periods_half_open_validation_and_zero_baseline():
    now=datetime(2026,12,4,12,tzinfo=timezone.utc)
    for period,days in [('24h',1),('7d',7),('30d',30)]:
        _,start,end,zone=window({'period':period},now,now-timedelta(days=365))
        assert end-start==timedelta(days=days) and end==now and str(zone)=='UTC'
    for query in ({'period':'bad'},{'from':now.isoformat()},{'unknown':'x'},{'from':'2026-01-01','to':'2026-01-02'}):
        with pytest.raises(ValueError):window(query,now,now)
    assert metric('x',1,0)['delta_percent'] is None
    assert metric('x',3,2)['delta_percent']=='50.00'


def test_only_human_bot_input_not_status_or_technical_updates():
    def update(text):
        return Update.model_validate({'update_id':123,'message':{'message_id':1,'date':1,
          'chat':{'id':100,'type':'private'},'from':{'id':100,'is_bot':False,'first_name':'fixture'},'text':text}})
    assert bot_event_type(update('/menu'))=='bot.input'
    assert bot_event_type(update('/status')) is None
    assert bot_event_type(Update(update_id=1)) is None


async def read(pool,query):
    async with pool.acquire() as conn, conn.transaction(isolation='repeatable_read',readonly=True):
        await conn.execute("SET LOCAL statement_timeout='5s'")
        return await read_statistics(conn,query)


async def test_real_pg_dedup_channel_union_boundaries_coverage_and_no_writes(env):
    pool,cfg,svc,u=env
    other=await svc.identity(101)
    now=await pool.fetchval('SELECT now()')
    start=now-timedelta(hours=2); end=now-timedelta(hours=1)
    await pool.execute('UPDATE r108_activity_coverage SET started_at=$1',now-timedelta(days=10))
    async with pool.acquire() as conn,conn.transaction():
        assert await record_event(conn,u,'bot','bot.input','bot:1')
        assert not await record_event(conn,u,'bot','bot.input','bot:1')
        assert await record_event(conn,u,'app','app.launch','app:1')
        assert await record_event(conn,other,'bot','bot.callback','bot:2')
        # Controlled fixture instants only; production never accepts a timestamp from a client.
        await conn.execute('UPDATE meaningful_events SET occurred_at=$1',start)
        await conn.execute("INSERT INTO meaningful_events VALUES('boundary',$1,'app','app.launch',$2)",other,end)
    query={'from':start.isoformat(),'to':end.isoformat(),'period':'24h'}
    before=await pool.fetchval('SELECT count(*) FROM ledger')
    report=await read(pool,query);m={r['metric']:r for r in report['values']}
    assert {k:m[k]['value'] for k in ('active_users','active_bot','active_app','event_count')}=={'active_users':'2','active_bot':'2','active_app':'1','event_count':'3'}
    assert m['consent_current']['value']=='1' and m['audience_total']['value']=='2'
    assert sum(int(p['values']['active_app'] or 0) for p in report['series'])==1
    assert await pool.fetchval('SELECT sum(event_count) FROM user_activity_first_seen')==3
    assert await pool.fetchval('SELECT count(*) FROM ledger')==before
    await pool.execute('UPDATE r108_activity_coverage SET started_at=$1',start+timedelta(minutes=30))
    unknown=await read(pool,query);m={r['metric']:r for r in unknown['values']}
    assert m['active_users']['value'] is None and m['active_users']['observed']=='0'
    assert m['active_users']['previous'] is None
    assert any(p['values']['active_bot'] is None for p in unknown['series'])


async def test_empty_is_zero_only_when_history_known_and_all_time_projection(env):
    pool,_,_,_=env
    await pool.execute("UPDATE r108_activity_coverage SET started_at=now()-interval '90 days'")
    report=await read(pool,{'period':'7d'})
    values={r['metric']:r for r in report['values']}
    assert values['active_users']['value']=='0' and values['active_users']['previous']=='0'
    assert values['active_users']['delta_percent'] is None
    assert not report['financial']['payment_groups']
    assert {r['metric']:r for r in (await read(pool,{'period':'all'}))['values']}['active_users']['value']=='0'


async def test_statistics_current_admin_only_and_read_only_snapshot(env):
    pool,cfg,svc,owner=env
    ordinary=await svc.identity(101);await svc.accept(ordinary)
    tokens={'owner':'a'*43,'ordinary':'b'*43,'user':'c'*43}
    for key,user,scope in [('owner',owner,'admin'),('ordinary',ordinary,'admin'),('user',owner,'user')]:
        await pool.execute('INSERT INTO miniapp_sessions(token_hash,init_hash,user_id,expires_at) VALUES($1,$2,$3,now()+interval \'10 minutes\')',scoped_hash(tokens[key],scope),uuid4().bytes,user)
    headers={'Host':'admin.flowgen.jcmir.ru','Origin':'https://admin.flowgen.jcmir.ru'}
    async with TestClient(TestServer(create_app(pool,cfg)),headers=headers) as client:
        path='/api/v1/admin/statistics?period=24h'
        assert (await client.get(path)).status==401
        for key in ('ordinary','user'):
            assert (await client.get(path,headers={'Authorization':'Bearer '+tokens[key]})).status in (401,403)
        before=await pool.fetchval('SELECT count(*) FROM meaningful_events')
        response=await client.get(path,headers={'Authorization':'Bearer '+tokens['owner']})
        assert response.status==200,await response.text()
        body=await response.json();assert body['data']['timezone']=='UTC'
        metrics={row['metric']:row for row in body['data']['values']}
        assert metrics['audience_total']['value']==str(await pool.fetchval('SELECT count(DISTINCT user_id) FROM identities'))
        assert metrics['consent_current']['value']==str(await pool.fetchval("SELECT count(DISTINCT user_id) FROM identities WHERE terms_version='1' AND accepted_at IS NOT NULL"))
        assert await pool.fetchval('SELECT count(*) FROM meaningful_events')==before
        assert (await client.get(path+'&ignored=1',headers={'Authorization':'Bearer '+tokens['owner']})).status==422
        assert (await client.get(path,headers={'Host':'flowgen.jcmir.ru','Origin':'https://flowgen.jcmir.ru','Authorization':'Bearer '+tokens['user']})).status==403
