"""Synthetic R1 authority/admission, additive upgrade and runtime ACL evidence."""
import asyncio
import uuid
from dataclasses import replace
import pytest
import asyncpg
from elevenbot.admin_authority import (bootstrap_authority, current_capabilities,
    mutate_admin, AuthorityConflict, AuthorityDenied)
from elevenbot.admission_store import import_pilots, mutate_pilot, current_admission
from elevenbot.admission import is_admitted


async def seed(pool):
    users=[]
    for external in (910001,910002,910003,910004,910005):
        user=uuid.uuid4(); users.append(user)
        await pool.execute('INSERT INTO users(id) VALUES($1)',user)
        await pool.execute("INSERT INTO identities(platform,external_id,user_id) VALUES('telegram',$1,$2)",external,user)
    async with pool.acquire() as c:
        await bootstrap_authority(c,910001,[910002],'synthetic approval')
        await import_pilots(c,actor=users[0],telegram_ids=[910003,910004],approval='synthetic import')
    return users


@pytest.mark.asyncio
async def test_bootstrap_revoke_restart_and_separate_pilots(uninitialized_env):
    pool,cfg,svc,_=uninitialized_env
    a,b,c,d,e=await seed(pool)
    async with pool.acquire() as conn:
        assert (await current_capabilities(conn,a))['role']=='ADMIN'
        assert (await current_capabilities(conn,b))['capabilities']==(await current_capabilities(conn,a))['capabilities']
        assert await current_capabilities(conn,c) is None
        assert await current_admission(conn,910003)
        assert not await current_admission(conn,910005)
        op=uuid.uuid4()
        assert await mutate_admin(conn,actor=a,telegram_id=910002,enabled=False,expected_revision=0,operation_id=op,reason='revoke')==1
        assert await mutate_admin(conn,actor=a,telegram_id=910002,enabled=False,expected_revision=0,operation_id=op,reason='revoke')==1
        assert await current_capabilities(conn,b) is None
        assert await bootstrap_authority(conn,910001,[910002],'synthetic approval')==1
        assert await current_capabilities(conn,b) is None
        with pytest.raises(AuthorityConflict):
            await bootstrap_authority(conn,910002,[910001],'changed env')
        with pytest.raises(AuthorityDenied):
            await mutate_admin(conn,actor=b,telegram_id=910005,enabled=True,expected_revision=1,operation_id=uuid.uuid4(),reason='revoked')
        with pytest.raises(AuthorityConflict):
            await mutate_admin(conn,actor=a,telegram_id=910001,enabled=False,expected_revision=1,operation_id=uuid.uuid4(),reason='owner')
        await mutate_pilot(conn,actor=a,telegram_id=910003,enabled=False,expected_revision=0,operation_id=uuid.uuid4(),reason='revoke tester')
        await import_pilots(conn,actor=a,telegram_ids=[910003,910004],approval='synthetic import')
        assert not await is_admitted(conn,replace(cfg,access_mode='private',pilot_user_ids=(910003,)),910003)
        assert await conn.fetchval('SELECT EXISTS(SELECT 1 FROM users WHERE id=$1)',c)
        assert await conn.fetchval('SELECT count(*) FROM r1_pilot_audit')==1


@pytest.mark.asyncio
async def test_concurrent_cas_and_owner_sql_fence(uninitialized_env):
    pool,*_=uninitialized_env
    a,*_=await seed(pool)
    async def attempt(subject):
        async with pool.acquire() as c:
            return await mutate_admin(c,actor=a,telegram_id=subject,enabled=True,expected_revision=0,operation_id=uuid.uuid4(),reason='race')
    results=await asyncio.gather(attempt(910004),attempt(910005),return_exceptions=True)
    assert sum(isinstance(r,AuthorityConflict) for r in results)==1
    async with pool.acquire() as c:
        with pytest.raises(asyncpg.RaiseError,match='PROTECTED_OWNER'):
            await c.execute('DELETE FROM r1_admin_members WHERE telegram_id=910001')
        with pytest.raises(asyncpg.RaiseError,match='PROTECTED_OWNER'):
            await c.execute('UPDATE r1_authority_state SET global_admin=910002')
        if not await c.fetchval("SELECT EXISTS(SELECT 1 FROM pg_roles WHERE rolname='elevenbot_app')"):
            pytest.fail('runtime fixture role elevenbot_app missing')
        schema=await c.fetchval('SELECT current_schema()')
        await c.execute(f'GRANT USAGE ON SCHEMA {schema} TO elevenbot_app')
        await c.execute('SET ROLE elevenbot_app')
        try:
            with pytest.raises(asyncpg.InsufficientPrivilegeError):
                await c.execute('TRUNCATE r1_admin_members')
            with pytest.raises(asyncpg.InsufficientPrivilegeError):
                await c.execute('DELETE FROM r1_admin_members WHERE telegram_id=910001')
            with pytest.raises(asyncpg.InsufficientPrivilegeError):
                await c.execute('UPDATE r1_authority_state SET global_admin=910002')
            with pytest.raises(asyncpg.InsufficientPrivilegeError):
                await c.execute('INSERT INTO r1_admin_members(telegram_id) VALUES(910099)')
        finally:
            await c.execute('RESET ROLE')


@pytest.mark.asyncio
async def test_pending_numeric_no_phantom_and_revoke_before_first_login(uninitialized_env):
    pool,cfg,svc,_=uninitialized_env
    a,*_=await seed(pool)
    from elevenbot.core import Service, Rejected
    service=Service(pool,replace(cfg,access_mode='private'))
    async with pool.acquire() as c:
        await mutate_admin(c,actor=a,telegram_id=910099,enabled=True,expected_revision=0,operation_id=uuid.uuid4(),reason='pending')
        assert not await c.fetchval("SELECT EXISTS(SELECT 1 FROM identities WHERE external_id=910099)")
        await mutate_admin(c,actor=a,telegram_id=910098,enabled=True,expected_revision=1,operation_id=uuid.uuid4(),reason='pending')
        await mutate_admin(c,actor=a,telegram_id=910098,enabled=False,expected_revision=2,operation_id=uuid.uuid4(),reason='withdraw')
    user=await service.identity(910099)
    async with pool.acquire() as c:
        assert (await current_capabilities(c,user))['role']=='ADMIN'
    with pytest.raises(Rejected):
        await service.identity(910098)
    async with pool.acquire() as c:
        assert not await c.fetchval("SELECT EXISTS(SELECT 1 FROM identities WHERE external_id=910098)")


@pytest.mark.asyncio
async def test_noop_receipts_and_revocation_lock(uninitialized_env):
    pool,*_=uninitialized_env
    a,b,*_=await seed(pool)
    async with pool.acquire() as c:
        assert await mutate_admin(c,actor=a,telegram_id=910002,enabled=True,expected_revision=0,operation_id=uuid.uuid4(),reason='already granted')==0
        assert await c.fetchval('SELECT count(*) FROM r1_authority_audit')==0
        assert await c.fetchval('SELECT count(*) FROM r1_mutation_receipts')==1
        with pytest.raises(asyncpg.RaiseError,match='PROTECTED_OWNER'):
            await c.execute('UPDATE users SET blocked=true WHERE id=$1',a)
        with pytest.raises(asyncpg.RaiseError,match='PROTECTED_OWNER'):
            await c.execute("UPDATE identities SET user_id=$1 WHERE external_id=910001 AND platform='telegram'",b)
    async with pool.acquire() as action:
        async with action.transaction():
            assert await current_capabilities(action,b)
            async def revoke():
                async with pool.acquire() as c:
                    return await mutate_admin(c,actor=a,telegram_id=910002,enabled=False,expected_revision=0,operation_id=uuid.uuid4(),reason='race revoke')
            task=asyncio.create_task(revoke())
            # Yield enough for the competing transaction to reach its row lock.
            await asyncio.sleep(.05)
            assert not task.done()
        assert await task==1
    async with pool.acquire() as c:
        assert await current_capabilities(c,b) is None


@pytest.mark.asyncio
async def test_db_policy_wins_env_and_policy_cas(uninitialized_env):
    pool,cfg,*_=uninitialized_env
    a,b,*_=await seed(pool)
    from elevenbot.admission_store import read_policy,set_policy
    async with pool.acquire() as c:
        # Seed imports private, even though legacy/public configuration says public.
        assert not await is_admitted(c,replace(cfg,access_mode='public'),910005)
        assert await set_policy(c,actor=b,mode='public',expected_revision=0,operation_id=uuid.uuid4(),reason='open synthetic')==1
        assert await is_admitted(c,replace(cfg,access_mode='private'),910005)
        with pytest.raises(AuthorityConflict):
            await set_policy(c,actor=a,mode='private',expected_revision=0,operation_id=uuid.uuid4(),reason='stale')
        await set_policy(c,actor=a,mode='private',expected_revision=1,operation_id=uuid.uuid4(),reason='close synthetic')
        assert not await is_admitted(c,cfg,910005)
        assert await read_policy(c)=={'mode':'private','revision':2}
        assert await c.fetchval('SELECT count(*) FROM r1_pilot_policy_audit')==2


@pytest.mark.asyncio
async def test_runtime_functions_and_owner_role_sql_guard(uninitialized_env):
    pool,*_=uninitialized_env
    a,b,*_=await seed(pool)
    async with pool.acquire() as c:
        with pytest.raises(asyncpg.RaiseError,match='PROTECTED_OWNER'):
            await c.execute("INSERT INTO http_admin_role_events(subject_id,actor_id,role,reason) VALUES($1,$2,NULL,'cannot revoke owner')",a,b)
        schema=await c.fetchval('SELECT current_schema()')
        await c.execute(f'GRANT USAGE ON SCHEMA {schema} TO elevenbot_app')
        await c.execute('GRANT SELECT ON users,identities,http_admin_role_events TO elevenbot_app')
        await c.execute('SET ROLE elevenbot_app')
        try:
            assert (await current_capabilities(c,b))['role']=='ADMIN'
            assert await mutate_admin(c,actor=b,telegram_id=910005,enabled=True,expected_revision=0,operation_id=uuid.uuid4(),reason='runtime grant')==1
            with pytest.raises(AuthorityConflict):
                await mutate_admin(c,actor=b,telegram_id=910001,enabled=False,expected_revision=1,operation_id=uuid.uuid4(),reason='runtime owner attack')
            with pytest.raises(AuthorityDenied):
                await mutate_admin(c,actor=uuid.uuid4(),telegram_id=910003,enabled=True,expected_revision=1,operation_id=uuid.uuid4(),reason='forged actor')
        finally:
            await c.execute('RESET ROLE')


@pytest.mark.asyncio
async def test_legacy_roles_not_promoted_and_revoke_keeps_user_history(uninitialized_env):
    pool,cfg,svc,legacy=uninitialized_env
    await pool.execute("INSERT INTO http_admin_role_events(subject_id,actor_id,role,reason) VALUES($1,$1,'OWNER_ADMIN','legacy fixture')",legacy)
    async with pool.acquire() as c:
        assert await current_capabilities(c,legacy) is None
    a,b,tester,*_=await seed(pool)
    async with pool.acquire() as c:
        assert await current_capabilities(c,legacy) is None
        await c.executemany('INSERT INTO wallets(user_id,mode) VALUES($1,$2)',[(tester,'demo'),(tester,'live')])
        await svc.movement(c,tester,'live','synthetic-pilot-credit','pilot_grant',100,0)
        quote,job=uuid.uuid4(),uuid.uuid4()
        await c.execute("INSERT INTO budgets(day,used) VALUES(current_date,0) ON CONFLICT DO NOTHING")
        await c.execute("INSERT INTO quotes(id,user_id,mode,text_content,voice,speed,price,cost_bound,tariff) VALUES($1,$2,'demo','synthetic work','fixture',1.0,1,1,'fixture')",quote,tester)
        await svc.movement(c,tester,'demo','synthetic-demo-credit','demo_grant',100,0)
        async with c.transaction():
            await c.execute("INSERT INTO jobs(id,user_id,quote_id,mode,price,cost_bound,budget_day,status) VALUES($1,$2,$3,'demo',1,1,current_date,'queued')",job,tester,quote)
            await svc.movement(c,tester,'demo','synthetic-job-reserve','reserve',-1,1,job=job)
        await c.execute("INSERT INTO image_works(id,update_id,user_id,model_id,prompt,image,filename) VALUES($1,910003,$2,'fixture','synthetic media',$3,'test.png')",uuid.uuid4(),tester,b'synthetic-image-fixture')
        tables=['users','identities','wallets','ledger','quotes','jobs','image_works']
        async def snapshot():
            return {t:await c.fetchval(f"SELECT md5(coalesce(jsonb_agg(to_jsonb(x) ORDER BY to_jsonb(x)::text)::text,'')) FROM {t} x") for t in tables}
        before=await snapshot()
        await mutate_pilot(c,actor=a,telegram_id=910003,enabled=False,expected_revision=0,operation_id=uuid.uuid4(),reason='remove tester only')
        assert await snapshot()==before
        assert not await is_admitted(c,cfg,910003)


@pytest.mark.asyncio
async def test_upgrade_from_064_preserves_history_and_never_auto_promotes():
    import os
    import hashlib
    from pathlib import Path
    from elevenbot.db import migrate
    from scripts.disposable_test_db import require_disposable_dsn
    dsn=require_disposable_dsn(os.environ)
    admin=await asyncpg.connect(dsn)
    schema='r1_upgrade_'+uuid.uuid4().hex
    pool=None
    try:
        await admin.execute(f'CREATE SCHEMA {schema}')
        pool=await asyncpg.create_pool(dsn,min_size=1,max_size=3,server_settings={'search_path':schema})
        async with pool.acquire() as c,c.transaction():
            await c.execute('CREATE TABLE schema_migrations(version text PRIMARY KEY,sha256 text NOT NULL)')
            for path in sorted((Path(__file__).resolve().parents[1]/'migrations').glob('*.sql')):
                if path.name.startswith(('065_','066_')):
                    continue
                sql=path.read_text(encoding='utf-8')
                await c.execute(sql)
                await c.execute('INSERT INTO schema_migrations VALUES($1,$2)',path.name,hashlib.sha256(sql.encode()).hexdigest())
            owner,limited=uuid.uuid4(),uuid.uuid4()
            for user,external,role in [(owner,920001,'OWNER_ADMIN'),(limited,920002,'READ_ONLY_ADMIN')]:
                await c.execute('INSERT INTO users(id) VALUES($1)',user)
                await c.execute("INSERT INTO identities(platform,external_id,user_id) VALUES('telegram',$1,$2)",external,user)
                await c.execute("INSERT INTO http_admin_role_events(subject_id,actor_id,role,reason) VALUES($1,$1,$2,'historical fixture')",user,role)
            historical=await c.fetchval('SELECT md5(jsonb_agg(to_jsonb(e) ORDER BY revision)::text) FROM http_admin_role_events e')
        await migrate(pool)
        await migrate(pool)  # Upgrade restart verifies all original checksums.
        async with pool.acquire() as c:
            assert await current_capabilities(c,owner) is None
            assert await current_capabilities(c,limited) is None
            assert await c.fetchval('SELECT md5(jsonb_agg(to_jsonb(e) ORDER BY revision)::text) FROM http_admin_role_events e')==historical
            await bootstrap_authority(c,920001,[], 'synthetic explicit roster')
            assert (await current_capabilities(c,owner))['role']=='ADMIN'
            assert await current_capabilities(c,limited) is None
    finally:
        if pool:
            await pool.close()
        await admin.execute(f'DROP SCHEMA IF EXISTS {schema} CASCADE')
        await admin.close()
