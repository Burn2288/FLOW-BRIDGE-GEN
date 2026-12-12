"""API139 correction: real HTTP/PG, synthetic identities, no native proof claim."""
import asyncio
import os
from pathlib import Path
from uuid import uuid4

import asyncpg
import pytest
from aiohttp.test_utils import TestClient, TestServer

from elevenbot.admin_authority import (bootstrap_authority,current_capabilities,mutate_admin,
    AuthorityConflict,AuthorityDenied)
from elevenbot.admission_store import import_pilots,mutate_pilot
from elevenbot.core import Service
from elevenbot.db import migrate
from elevenbot.r1_runtime_acl import apply_runtime_acl
from miniapp.backend.web import create_app
from scripts.disposable_test_db import require_disposable_dsn
from test_r1_http_access import ADMIN,USER,prepare,login,mutation
from test_ft022_referrals import signed_start

NUMERIC='/api/v1/admin/admins/by-telegram-id/{}/revoke'
UUID_ROUTE='/api/v1/admin/admins/{}/revoke'


def reason(rev,text='synthetic revoke'):
    return {'expected_revision':str(rev),'reason':text}


async def command(client,headers,path,payload,operation=None):
    response=await client.post(path,headers=mutation(headers,operation),json=payload)
    value=await response.json()
    assert value['request_id']==response.headers['X-Request-ID']
    return response,value


async def grant(client,headers,external,rev,operation=None):
    response,value=await command(client,headers,'/api/v1/admin/admins',
        reason(rev,'synthetic grant')|{'telegram_id':str(external)},operation)
    assert response.status==201,value
    return value


async def ledger_snapshot(pool):
    tables=('users','identities','wallets','ledger','quotes','jobs','image_works','payments')
    return {t:await pool.fetchval(f"SELECT md5(coalesce(jsonb_agg(to_jsonb(x) ORDER BY to_jsonb(x)::text)::text,'')) FROM {t} x") for t in tables}


async def seed_work(pool,user):
    async with pool.acquire() as conn,conn.transaction():
        quote,job=uuid4(),uuid4()
        await conn.execute('INSERT INTO budgets(day,used) VALUES(current_date,0) ON CONFLICT DO NOTHING')
        await conn.execute("INSERT INTO quotes(id,user_id,mode,text_content,voice,speed,price,cost_bound,tariff) VALUES($1,$2,'demo','synthetic existing work','fixture',1.0,1,1,'fixture')",quote,user)
        await conn.execute("INSERT INTO jobs(id,user_id,quote_id,mode,price,cost_bound,budget_day,status) VALUES($1,$2,$3,'demo',1,1,current_date,'queued')",job,user,quote)
        await conn.execute("INSERT INTO ledger(id,user_id,mode,event_key,kind,da,dr,job_id) VALUES($1,$2,'demo',$3,'reserve',-1,1,$4)",uuid4(),user,str(uuid4()),job)
        await conn.execute("INSERT INTO image_works(id,update_id,user_id,model_id,prompt,image,filename) VALUES($1,103139,$2,'fixture','synthetic existing media',$3,'test.png')",uuid4(),user,b'synthetic-existing-media')


async def test_pending_revoke_before_login_no_phantom_and_original_member_replay(uninitialized_env):
    pool,cfg,a,b,c=await prepare(uninitialized_env)
    await seed_work(pool,b)
    async with TestClient(TestServer(create_app(pool,cfg))) as client:
        h=await login(client,cfg,100)
        grant_key=uuid4();given=await grant(client,h,103,0,grant_key)
        assert given['data']['state']=='pending' and given['data']['user_id'] is None
        before=await ledger_snapshot(pool)
        key=uuid4();body=reason(1)
        response,original=await command(client,h,NUMERIC.format(103),body,key)
        assert response.status==200,original
        assert original['data']==given['data']|{'state':'revoked','active':False,
            'revision':'2','updated_at':original['data']['updated_at']}
        assert not original['replay']
        assert await ledger_snapshot(pool)==before
        assert await pool.fetchval('SELECT count(*) FROM identities WHERE external_id=103')==0
        # No admin admission remains after a pre-registration revoke.
        denied=await client.post('/api/v1/session',headers=ADMIN,json={
            'launch_proof':signed_start(cfg.token,103,str(uuid4())),
            'requested_scope':'admin','origin':ADMIN['Origin'],'terms_version':'1'})
        assert denied.status==403
        assert await pool.fetchval('SELECT count(*) FROM identities WHERE external_id=103')==0
        # A separate pilot grant permits first USER login without restoring ADMIN.
        async with pool.acquire() as conn:
            await mutate_pilot(conn,actor=a,telegram_id=103,enabled=True,expected_revision=0,
                operation_id=uuid4(),reason='synthetic separate pilot admission')
        entered=await client.post('/api/v1/session',headers=USER,json={
            'launch_proof':signed_start(cfg.token,103,str(uuid4())),
            'requested_scope':'user','origin':USER['Origin'],'terms_version':'1'})
        assert entered.status==201,await entered.text()
        target=await pool.fetchval("SELECT user_id FROM identities WHERE platform='telegram' AND external_id=103")
        async with pool.acquire() as conn:
            assert await current_capabilities(conn,target) is None
        # Regrant and unrelated roster updates must not rewrite old receipts.
        await grant(client,h,103,2)
        await grant(client,h,104,3)
        count=await pool.fetchval('SELECT count(*) FROM r1_authority_audit')
        for route in (NUMERIC.format(103),UUID_ROUTE.format(target)):
            replay,value=await command(client,h,route,body,key)
            assert replay.status==200 and value['replay'],value
            assert value['data']==original['data'] and value['data']['user_id'] is None
        replay,value=await command(client,h,'/api/v1/admin/admins',
            reason(0,'synthetic grant')|{'telegram_id':'103'},grant_key)
        assert replay.status==201 and value['replay'] and value['data']==given['data']
        assert await pool.fetchval('SELECT count(*) FROM r1_authority_audit')==count


async def test_api06_139_share_fingerprint_cas_and_current_authority(uninitialized_env):
    pool,cfg,a,b,c=await prepare(uninitialized_env)
    async with TestClient(TestServer(create_app(pool,cfg))) as client:
        h=await login(client,cfg,100);bh=await login(client,cfg,101)
        key=uuid4();body=reason(0)
        first,original=await command(client,h,UUID_ROUTE.format(b),body,key)
        assert first.status==200 and original['data']['user_id']==str(b)
        same,value=await command(client,h,NUMERIC.format(101),body,key)
        assert same.status==200 and value['replay'] and value['data']==original['data']
        for payload,path in ((body|{'expected_revision':'1'},NUMERIC.format(101)),
                             (body|{'reason':'different'},NUMERIC.format(101)),
                             (body,NUMERIC.format(102))):
            response,value=await command(client,h,path,payload,key)
            assert response.status==409 and value['error']['code']=='IDEMPOTENCY_CONFLICT'
        await grant(client,h,101,1)
        # Historical replay through either endpoint retains the revoked snapshot.
        for path in (UUID_ROUTE.format(b),NUMERIC.format(101)):
            response,value=await command(client,h,path,body,key)
            assert response.status==200 and value['data']==original['data']
        response,value=await command(client,h,NUMERIC.format(101),reason(1))
        assert response.status==409 and value['error']['code']=='STALE_REVISION'
        for path in (UUID_ROUTE.format(a),NUMERIC.format(100)):
            response,value=await command(client,h,path,reason(2))
            assert response.status==403 and value['error']['code']=='PROTECTED_OWNER'
        # A revoked caller must not get their historical receipt or cause writes.
        actor_key=uuid4()
        await grant(client,bh,105,2,actor_key)
        response,_=await command(client,h,NUMERIC.format(101),reason(3))
        assert response.status==200
        before=await pool.fetchval('SELECT count(*) FROM r1_authority_audit')
        response,value=await command(client,bh,'/api/v1/admin/admins',
            reason(2,'synthetic grant')|{'telegram_id':'105'},actor_key)
        assert response.status==403 and value['error']['code']=='ADMIN_REQUIRED'
        assert await pool.fetchval('SELECT count(*) FROM r1_authority_audit')==before


@pytest.mark.parametrize('external',['0','01','+1','-1',str(2**52),str(2**63),'1%20','abc'])
async def test_api139_rejects_noncanonical_numeric_identity(uninitialized_env,external):
    pool,cfg,*_=await prepare(uninitialized_env)
    async with TestClient(TestServer(create_app(pool,cfg))) as client:
        h=await login(client,cfg,100)
        before=await pool.fetchval('SELECT count(*) FROM r1_admin_members')
        response,value=await command(client,h,NUMERIC.format(external),reason(0))
        assert response.status==422 and value['error']['code']=='INVALID_INPUT'
        assert await pool.fetchval('SELECT count(*) FROM r1_admin_members')==before


async def test_api139_unknown_target_invalid_payload_scope_and_outage(uninitialized_env):
    pool,cfg,a,b,c=await prepare(uninitialized_env)
    async with TestClient(TestServer(create_app(pool,cfg))) as client:
        h=await login(client,cfg,100);user=await login(client,cfg,102,'user')
        before=await ledger_snapshot(pool)
        for path in (NUMERIC.format(999),UUID_ROUTE.format(c)):
            response,value=await command(client,h,path,reason(0))
            assert response.status==404 and value['error']['code']=='TARGET_NOT_FOUND'
        assert not await pool.fetchval('SELECT EXISTS(SELECT 1 FROM r1_admin_members WHERE telegram_id IN (102,999))')
        for payload in ({},reason(0)|{'extra':1},reason(0)|{'expected_revision':0},reason(0)|{'expected_revision':'9'*5000},
                        reason(0)|{'reason':''},reason(0)|{'reason':'bad\x00text'},reason(0)|{'reason':'bad\ud800text'}):
            response,value=await command(client,h,NUMERIC.format(101),payload)
            assert response.status==422 and value['error']['code']=='INVALID_INPUT'
        for headers in (h|{'X-Request-ID':str(uuid4())},h|{'Idempotency-Key':str(uuid4())}):
            missing=await client.post(NUMERIC.format(101),headers=headers,json=reason(0))
            assert missing.status==422 and (await missing.json())['error']['code']=='INVALID_INPUT'
        response=await client.post(NUMERIC.format(101),headers=mutation(h),data='{invalid')
        assert response.status==422 and (await response.json())['error']['code']=='INVALID_INPUT'
        response,value=await command(client,user,NUMERIC.format(101),reason(0))
        assert response.status==403
        response,value=await command(client,h|{'Origin':USER['Origin']},NUMERIC.format(101),reason(0))
        assert response.status==403
        assert await ledger_snapshot(pool)==before
        # Actual PostgreSQL missing authority object is a 503, never fallback.
        async with pool.acquire() as conn:
            await conn.execute('ALTER TABLE r1_authority_state RENAME TO unavailable_authority')
            try:
                response,value=await command(client,h,NUMERIC.format(101),reason(0))
                assert response.status==503 and value['error']['code']=='AUTHORITY_UNAVAILABLE'
            finally:
                await conn.execute('ALTER TABLE unavailable_authority RENAME TO r1_authority_state')


@pytest.mark.parametrize('login_first',[False,True])
async def test_first_login_and_revoke_serialize_without_restoring_admin(uninitialized_env,login_first):
    pool,cfg,a,b,c=await prepare(uninitialized_env)
    service=Service(pool,cfg)
    async with pool.acquire() as conn:
        await mutate_pilot(conn,actor=a,telegram_id=103,enabled=True,expected_revision=0,
            operation_id=uuid4(),reason='independent synthetic pilot')
        await mutate_admin(conn,actor=a,telegram_id=103,enabled=True,expected_revision=0,
            operation_id=uuid4(),reason='synthetic pending ADMIN')
    ready=asyncio.Event();release=asyncio.Event();waiting=asyncio.Event()
    async def held_operation():
        async with pool.acquire() as conn,conn.transaction():
            if login_first:
                value=await service.identity(103,connection=conn)
            else:
                value=await mutate_admin(conn,actor=a,telegram_id=103,enabled=False,expected_revision=1,
                    operation_id=uuid4(),reason='synthetic concurrent revoke')
            ready.set();await release.wait()
            return value
    async def second_operation():
        await ready.wait()
        async with pool.acquire() as conn,conn.transaction():
            waiting.set()
            if login_first:
                return await mutate_admin(conn,actor=a,telegram_id=103,enabled=False,expected_revision=1,
                    operation_id=uuid4(),reason='synthetic concurrent revoke')
            return await service.identity(103,connection=conn)
    first=asyncio.create_task(held_operation());second=asyncio.create_task(second_operation())
    try:
        await asyncio.wait_for(waiting.wait(),5)
        await asyncio.sleep(.05)
        assert not second.done()
    finally:
        release.set()
    await asyncio.wait_for(asyncio.gather(first,second),5)
    target=await pool.fetchval("SELECT user_id FROM identities WHERE platform='telegram' AND external_id=103")
    assert target is not None
    async with pool.acquire() as conn:
        assert await current_capabilities(conn,target) is None
        assert not await conn.fetchval('SELECT active FROM r1_admin_members WHERE telegram_id=103')
        # Import/bootstrap restart is validation, never roster resurrection.
        await bootstrap_authority(conn,100,[101],approval='synthetic HTTP roster')
        await import_pilots(conn,actor=a,telegram_ids=[102],approval='synthetic HTTP tester roster')
        assert await current_capabilities(conn,target) is None
        assert await service.identity(103)==target
    assert await pool.fetchval('SELECT count(*) FROM wallets WHERE user_id=$1',target)==2
    assert await pool.fetchval('SELECT count(*) FROM jobs WHERE user_id=$1',target)==0
    assert await pool.fetchval('SELECT count(*) FROM image_works WHERE user_id=$1',target)==0


async def test_runtime_receipt_private_immutable_and_old_mutator_fenced(uninitialized_env):
    pool,cfg,a,b,c=await prepare(uninitialized_env)
    role='api139_runtime_'+uuid4().hex
    async with pool.acquire() as conn:
        schema=await conn.fetchval('SELECT current_schema()')
        await conn.execute(f'CREATE ROLE {role} NOLOGIN NOSUPERUSER NOCREATEDB NOCREATEROLE')
    try:
        async with pool.acquire() as conn:
            await conn.execute(f'GRANT USAGE ON SCHEMA {schema} TO {role}')
            await conn.execute(f'GRANT SELECT,INSERT,UPDATE,DELETE ON ALL TABLES IN SCHEMA {schema} TO {role}')
            await conn.execute(f'GRANT USAGE,SELECT ON ALL SEQUENCES IN SCHEMA {schema} TO {role}')
            await apply_runtime_acl(conn,role)
            config=await conn.fetchval("SELECT proconfig FROM pg_proc WHERE oid='r1_mutate_authority_member(uuid,bigint,boolean,bigint,uuid,text)'::regprocedure")
            assert f'search_path={schema}, pg_temp' in config
            await conn.execute(f'SET ROLE {role}')
            try:
                key=uuid4()
                original=await mutate_admin(conn,actor=b,telegram_id=103,enabled=True,expected_revision=0,
                    operation_id=key,reason='runtime pending grant',return_member=True)
                assert original['user_id'] is None
                pilot=await mutate_pilot(conn,actor=b,telegram_id=104,enabled=True,expected_revision=0,
                    operation_id=uuid4(),reason='runtime pilot grant',return_member=True)
                assert pilot['active'] and pilot['user_id'] is None
                for statement in ('SELECT * FROM r1_authority_member_receipts',
                                  'DELETE FROM r1_authority_member_receipts',
                                  'UPDATE r1_authority_member_receipts SET member=\'{}\'::jsonb',
                                  'TRUNCATE r1_authority_member_receipts',
                                  'SELECT * FROM r1_pilot_member_receipts',
                                  'DELETE FROM r1_pilot_member_receipts',
                                  'TRUNCATE r1_pilot_member_receipts'):
                    with pytest.raises(asyncpg.InsufficientPrivilegeError):
                        await conn.execute(statement)
                with pytest.raises(asyncpg.InsufficientPrivilegeError):
                    await conn.fetchval('SELECT r1_mutate_authority($1,$2,$3,$4,$5,$6)',b,104,True,1,uuid4(),'old helper bypass')
                with pytest.raises(asyncpg.InsufficientPrivilegeError):
                    await conn.fetchval('SELECT r1_mutate_pilot($1,$2,$3,$4,$5,$6)',b,105,True,1,uuid4(),'old pilot helper bypass')
                with pytest.raises(AuthorityConflict,match='OPERATION_CONFLICT'):
                    await mutate_admin(conn,actor=b,telegram_id=103,enabled=True,expected_revision=1,
                        operation_id=key,reason='runtime pending grant')
                # A caller-writable pg_temp relation cannot shadow the real receipt.
                await conn.execute('CREATE TEMP TABLE r1_authority_member_receipts(operation_id uuid,member jsonb)')
                await conn.execute("INSERT INTO pg_temp.r1_authority_member_receipts VALUES($1,'{}')",key)
                await conn.execute(f'SET search_path=pg_temp,{schema}')
                assert await mutate_admin(conn,actor=b,telegram_id=103,enabled=True,expected_revision=0,
                    operation_id=key,reason='runtime pending grant',return_member=True)==original
                await conn.execute(f'SET search_path={schema}')
            finally:
                await conn.execute('RESET ROLE')
            with pytest.raises(asyncpg.RaiseError,match='immutable'):
                await conn.execute(f'DELETE FROM {schema}.r1_authority_member_receipts')
            assert await conn.fetchval(f'SELECT count(*) FROM {schema}.r1_authority_member_receipts')==1
    finally:
        async with pool.acquire() as conn:
            await conn.execute(f'DROP OWNED BY {role}')
            await conn.execute(f'DROP ROLE {role}')


async def test_upgrade_preserves_pre067_receipts_and_replay_fails_closed(tmp_path,monkeypatch):
    from elevenbot import db
    from shutil import copyfile
    dsn=require_disposable_dsn(os.environ)
    schema='api139_upgrade_'+uuid4().hex
    root=Path(db.__file__).resolve().parents[2]
    old=tmp_path/'migrations';old.mkdir()
    for path in (root/'migrations').glob('*.sql'):
        if int(path.name[:3])<=66:
            copyfile(path,old/path.name)
    admin=await asyncpg.connect(dsn);pool=None
    role='api139_old_runtime_'+uuid4().hex
    try:
        await admin.execute(f'CREATE ROLE {role} NOLOGIN NOSUPERUSER NOCREATEDB NOCREATEROLE')
        await admin.execute(f'CREATE SCHEMA {schema}')
        # A genuine dynamic runtime has broad table defaults and a direct old
        # mutator grant. The additive migration must replace both safely.
        await admin.execute(f'ALTER DEFAULT PRIVILEGES IN SCHEMA {schema} GRANT SELECT,INSERT,UPDATE,DELETE ON TABLES TO {role}')
        pool=await asyncpg.create_pool(dsn,min_size=1,max_size=4,server_settings={'search_path':schema})
        with monkeypatch.context() as patch:
            patch.setattr(db,'__file__',str(tmp_path/'src/elevenbot/db.py'))
            await migrate(pool)
        service=Service(pool,uninitialized_config())
        # Genuine pre072 schema: seed only the historical version evidence.
        a=await service.identity(100)
        b=await service.identity(101)
        await pool.execute("UPDATE identities SET terms_version='1',accepted_at=now() WHERE user_id=ANY($1::uuid[])",[a,b])
        async with pool.acquire() as conn:
            await bootstrap_authority(conn,100,[101],approval='synthetic upgrade roster')
            await import_pilots(conn,actor=a,telegram_ids=[],approval='synthetic upgrade pilots')
            await conn.execute(f'GRANT USAGE ON SCHEMA {schema} TO {role}')
            await conn.execute(f'GRANT EXECUTE ON FUNCTION r1_mutate_authority(uuid,bigint,boolean,bigint,uuid,text) TO {role}')
            await conn.execute(f'GRANT EXECUTE ON FUNCTION r1_mutate_pilot(uuid,bigint,boolean,bigint,uuid,text) TO {role}')
            key=uuid4();pilot_key=uuid4()
            await conn.fetchval('SELECT r1_mutate_authority($1,$2,$3,$4,$5,$6)',a,103,True,0,key,'historical pending grant')
            await conn.fetchval('SELECT r1_mutate_pilot($1,$2,$3,$4,$5,$6)',a,104,True,0,pilot_key,'historical pilot grant')
            receipts=await conn.fetch('SELECT * FROM r1_mutation_receipts ORDER BY domain,operation_id')
            history=await conn.fetch('SELECT * FROM http_admin_role_events ORDER BY revision')
            hashes=await conn.fetch('SELECT * FROM schema_migrations ORDER BY version')
        await migrate(pool);await migrate(pool)
        async with pool.acquire() as conn:
            assert await conn.fetch('SELECT * FROM r1_mutation_receipts ORDER BY domain,operation_id')==receipts
            assert await conn.fetch('SELECT * FROM http_admin_role_events ORDER BY revision')==history
            current_hashes=await conn.fetch('SELECT * FROM schema_migrations ORDER BY version')
            assert [r for r in current_hashes if int(r['version'][:3])<=66]==hashes
            assert {r['version'] for r in current_hashes}-{r['version'] for r in hashes}=={'067_r1_authority_member_receipts.sql','068_r106_retained_work_metadata.sql','069_meaningful_activity.sql','070_r109_communication_queue.sql','071_r109_segments.sql','072_r121_legal.sql','073_r121_compatibility.sql','074_r110_polls.sql','075_r111_broadcasts.sql','076_r112_providers.sql','077_r113_provider_catalog.sql','078_r114_routing_capabilities.sql','079_r115_pricing_tariffs.sql','080_r119_payment_gateways.sql','081_r119_legacy01_hardening.sql','082_r116_telegram_studios.sql','083_r122_support_system.sql','084_r118_referral_topup_v2.sql','085_r123_domain_events_notifications.sql','086_r120_manual_credit.sql','087_demo_studios_wallet_support.sql'}
            assert not await conn.fetchval('SELECT has_function_privilege($1,$2,\'EXECUTE\')',role,f'{schema}.r1_mutate_authority(uuid,bigint,boolean,bigint,uuid,text)')
            assert await conn.fetchval('SELECT has_function_privilege($1,$2,\'EXECUTE\')',role,f'{schema}.r1_mutate_authority_member(uuid,bigint,boolean,bigint,uuid,text)')
            assert not await conn.fetchval('SELECT has_table_privilege($1,$2,\'SELECT\')',role,f'{schema}.r1_authority_member_receipts')
            assert not await conn.fetchval('SELECT has_function_privilege($1,$2,\'EXECUTE\')',role,f'{schema}.r1_mutate_pilot(uuid,bigint,boolean,bigint,uuid,text)')
            assert await conn.fetchval('SELECT has_function_privilege($1,$2,\'EXECUTE\')',role,f'{schema}.r1_mutate_pilot_member(uuid,bigint,boolean,bigint,uuid,text)')
            assert not await conn.fetchval('SELECT has_table_privilege($1,$2,\'SELECT\')',role,f'{schema}.r1_pilot_member_receipts')
        # Fresh explicit acceptance after upgrade; migration did not fabricate it.
        await service.accept(a,(await service.consent_documents())['documents'])
        cfg=uninitialized_config()
        async with TestClient(TestServer(create_app(pool,cfg))) as client:
            h=await login(client,cfg,100)
            before=await ledger_snapshot(pool)
            response,value=await command(client,h,'/api/v1/admin/admins',
                reason(0,'historical pending grant')|{'telegram_id':'103'},key)
            assert response.status==503 and value['error']['code']=='AUTHORITY_UNAVAILABLE'
            response,value=await command(client,h,'/api/v1/admin/testers',
                reason(0,'historical pilot grant')|{'telegram_id':'104'},pilot_key)
            assert response.status==503 and value['error']['code']=='AUTHORITY_UNAVAILABLE'
            assert await ledger_snapshot(pool)==before
            assert await pool.fetch('SELECT * FROM r1_mutation_receipts ORDER BY domain,operation_id')==receipts
            assert await pool.fetchval('SELECT count(*) FROM r1_authority_member_receipts')==0
            assert await pool.fetchval('SELECT count(*) FROM r1_pilot_member_receipts')==0
    finally:
        if pool:
            await pool.close()
        await admin.execute(f'DROP SCHEMA IF EXISTS {schema} CASCADE')
        await admin.execute(f'DROP OWNED BY {role}')
        await admin.execute(f'DROP ROLE {role}')
        await admin.close()


def uninitialized_config():
    from elevenbot.config import Config
    return Config(token='fixture')


async def test_pilot_membership_replay_is_original_snapshot_not_current_roster(uninitialized_env):
    pool,cfg,*_=await prepare(uninitialized_env)
    async with TestClient(TestServer(create_app(pool,cfg))) as client:
        h=await login(client,cfg,100)
        key=uuid4();payload=reason(0,'synthetic pilot grant')|{'telegram_id':'104'}
        response,original=await command(client,h,'/api/v1/admin/testers',payload,key)
        assert response.status==201 and original['data']['active'] is True
        response,revoked=await command(client,h,'/api/v1/admin/testers/104/revoke',reason(1))
        assert response.status==200 and revoked['data']['active'] is False
        response,replayed=await command(client,h,'/api/v1/admin/testers',payload,key)
        assert response.status==201 and replayed['replay']
        assert replayed['data']==original['data']
        response,value=await command(client,h,'/api/v1/admin/testers',payload|{'expected_revision':'1'},key)
        assert response.status==409 and value['error']['code']=='IDEMPOTENCY_CONFLICT'
        assert set(original['data'])=={'telegram_id','user_id','active','revision','updated_at'}


async def test_concurrent_api06_api139_same_operation_has_one_original_receipt(uninitialized_env):
    pool,cfg,a,b,c=await prepare(uninitialized_env)
    async with TestClient(TestServer(create_app(pool,cfg))) as one,TestClient(TestServer(create_app(pool,cfg))) as two:
        h=await login(one,cfg,100);key=uuid4();body=reason(0)
        results=await asyncio.wait_for(asyncio.gather(
            command(one,h,UUID_ROUTE.format(b),body,key),
            command(two,h,NUMERIC.format(101),body,key)),5)
        assert [r.status for r,_ in results]==[200,200]
        values=[v for _,v in results]
        assert sorted(v['replay'] for v in values)==[False,True]
        assert values[0]['data']==values[1]['data']
        assert await pool.fetchval('SELECT count(*) FROM r1_authority_audit')==1
        assert await pool.fetchval('SELECT count(*) FROM r1_authority_member_receipts')==1
        assert await pool.fetchval('SELECT count(*) FROM http_admin_role_events')==3


async def test_api139_uninitialized_authority_is_503(uninitialized_env):
    pool,cfg,*_=uninitialized_env
    async with TestClient(TestServer(create_app(pool,cfg))) as client:
        response,value=await command(client,ADMIN,NUMERIC.format(100),reason(0))
        assert response.status==503 and value['error']['code']=='AUTHORITY_UNAVAILABLE'
        assert not await pool.fetchval('SELECT EXISTS(SELECT 1 FROM r1_admin_members)')


async def test_revoked_domain_actor_cannot_replay_saved_member(uninitialized_env):
    pool,cfg,a,b,c=await prepare(uninitialized_env)
    async with pool.acquire() as conn:
        key=uuid4()
        await mutate_admin(conn,actor=b,telegram_id=103,enabled=True,expected_revision=0,
            operation_id=key,reason='ordinary ADMIN grant')
        await mutate_admin(conn,actor=a,telegram_id=101,enabled=False,expected_revision=1,
            operation_id=uuid4(),reason='revoke actor')
        before=await conn.fetch('SELECT * FROM r1_authority_member_receipts ORDER BY recorded_at')
        with pytest.raises(AuthorityDenied,match='ADMIN_REQUIRED'):
            await mutate_admin(conn,actor=b,telegram_id=103,enabled=True,expected_revision=0,
                operation_id=key,reason='ordinary ADMIN grant',return_member=True)
        assert await conn.fetch('SELECT * FROM r1_authority_member_receipts ORDER BY recorded_at')==before
