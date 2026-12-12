import os,uuid
from dataclasses import replace
import pytest_asyncio,pytest
from elevenbot.db import connect,migrate
from elevenbot.config import Config
from elevenbot.core import Service
from scripts.disposable_test_db import require_disposable_dsn


@pytest.fixture(autouse=True)
def admin_already_signed_in(monkeypatch):
    # Existing feature tests exercise an administrator after sign-in.
    from elevenbot.admin_access import AdminAccess
    monkeypatch.setattr(AdminAccess,'active',lambda self,chat,password:True)

@pytest_asyncio.fixture
async def uninitialized_env(tmp_path):
    dsn=require_disposable_dsn(os.environ)
    import asyncpg
    admin=await asyncpg.connect(dsn);schema='test_'+uuid.uuid4().hex
    await admin.execute("DO $$ BEGIN IF to_regrole('elevenbot_app') IS NULL THEN CREATE ROLE elevenbot_app NOLOGIN; END IF; END $$")
    pool=None; created=False
    try:
        await admin.execute(f'CREATE SCHEMA {schema}');created=True
        pool=await asyncpg.create_pool(dsn,min_size=1,max_size=25,server_settings={'search_path':schema})
        await migrate(pool)
        cfg=Config(generation_enabled=True,storage=tmp_path/'audio')
        svc=Service(pool,cfg)
        u=await svc.identity(100);await svc.accept(u)
        yield pool,cfg,svc,u
    finally:
        try:
            if pool: await pool.close()
            if created: await admin.execute(f'DROP SCHEMA {schema} CASCADE')
        finally:
            await admin.close()


@pytest.fixture
def manual_tariff():
    from datetime import datetime, timedelta, timezone

    async def save(app, user, model, operation, params, *, provider='clodex',
                   basis='request', amount='100', external=100):
        expires=(datetime.now(timezone.utc)+timedelta(hours=1)).isoformat()
        await app.pricing.set_tariff(user,external,provider,model,operation,params,
            basis=basis,unit='darkflow_token',amount=amount,expires=expires,evidence='fixture-evidence',temporary=True)
    return save


@pytest.fixture
def confirmed_credit():
    async def credit(pool, cfg, user, credits, charge='fixture-charge'):
        # The pending order supplies credits; the authenticated provider event supplies the receipt.
        order=uuid.uuid4()
        await pool.execute("""
            INSERT INTO payments(id,user_id,amount,credits,currency,tariff,status)
            VALUES($1,$2,100,$3,'XTR','fixture','pending')
            """,order,user,credits)
        service=Service(pool,replace(cfg,mode='clodex'))
        assert await service.payment(user,order,100,'XTR',charge)
        return service,order
    return credit


@pytest_asyncio.fixture
async def funded_env(env,confirmed_credit):
    pool,cfg,_,user=env
    await confirmed_credit(pool,cfg,user,10**12)
    return env


@pytest_asyncio.fixture
async def env(tmp_path):
    # Feature scenarios explicitly approve their synthetic actor100. This is
    # test provisioning, never a runtime import of environment admin_ids.
    from elevenbot.admin_authority import bootstrap_authority
    from elevenbot.admission_store import import_pilots
    async for value in uninitialized_env.__wrapped__(tmp_path):
        pool,_,_,owner=value
        async with pool.acquire() as conn:
            await bootstrap_authority(conn,100,[],approval='synthetic approved feature fixture')
            await import_pilots(conn,actor=owner,telegram_ids=[101],approval='synthetic public feature fixture',mode='public')
        yield value
