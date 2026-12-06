"""Upgrade a populated pre-refund database using the normal migrator."""
import os
import re
from pathlib import Path
from shutil import copyfile
from uuid import uuid4

import asyncpg

from elevenbot import db
from scripts.disposable_test_db import require_disposable_dsn


async def historical_identity(conn,external,*,reserve=False):
    """Seed only schema available at the historical boundary, no current service."""
    user=uuid4()
    await conn.execute('INSERT INTO users(id) VALUES($1)',user)
    await conn.execute("INSERT INTO identities(platform,external_id,user_id) VALUES('telegram',$1,$2)",external,user)
    await conn.executemany('INSERT INTO wallets(user_id,mode) VALUES($1,$2)',[(user,'demo'),(user,'live')])
    await conn.execute("INSERT INTO ledger(id,user_id,mode,event_key,kind,da,dr) VALUES($1,$2,'demo',$3,'demo_grant',10000,0)",uuid4(),user,f'upgrade-demo:{user}')
    if reserve:
        quote,job=uuid4(),uuid4()
        await conn.execute('INSERT INTO budgets(day,used) VALUES(current_date,0) ON CONFLICT DO NOTHING')
        await conn.execute("INSERT INTO quotes(id,user_id,mode,text_content,voice,speed,price,cost_bound,tariff) VALUES($1,$2,'demo','historical work','fixture',1.0,12,1,'fixture')",quote,user)
        await conn.execute("INSERT INTO jobs(id,user_id,quote_id,mode,price,cost_bound,budget_day,status) VALUES($1,$2,$3,'demo',12,1,current_date,'queued')",job,user,quote)
        await conn.execute("INSERT INTO ledger(id,user_id,mode,event_key,kind,da,dr,job_id) VALUES($1,$2,'demo',$3,'reserve',-12,12,$4)",uuid4(),user,f'upgrade-reserve:{job}',job)
    return user


async def historical_topup(conn,user):
    order=uuid4()
    await conn.execute("INSERT INTO payments(id,user_id,amount,credits,currency,tariff,status,provider) VALUES($1,$2,10000,1000,'RUB','topup-v1','succeeded','platega')",order,user)
    await conn.execute("INSERT INTO topup_orders(payment_id,user_id,chat_id,request_key,mode,merchant_id,rate_tokens,rate_rubles,state) VALUES($1,$2,100,'historical-topup','demo',$3,100,10,'paid')",order,user,uuid4())
    await conn.execute("INSERT INTO ledger(id,user_id,mode,event_key,kind,da,dr,payment_id) VALUES($1,$2,'demo',$3,'topup',1000,0,$4)",uuid4(),user,f'upgrade-topup:{order}',order)


async def test_existing_topup_survives_042(tmp_path, monkeypatch):
    dsn = require_disposable_dsn(os.environ)
    schema = 'upgrade_' + uuid4().hex
    root = Path(db.__file__).resolve().parents[2]
    historical = tmp_path / 'migrations'
    historical.mkdir()
    for sql in (root / 'migrations').glob('*.sql'):
        if int(sql.name[:3]) <= 41:
            copyfile(sql, historical / sql.name)
    admin = await asyncpg.connect(dsn)
    try:
        await admin.execute(f'CREATE SCHEMA {schema}')
        async with asyncpg.create_pool(dsn, server_settings={'search_path': schema}) as pool:
            with monkeypatch.context() as patch:
                patch.setattr(db, '__file__', str(tmp_path / 'src/elevenbot/db.py'))
                await db.migrate(pool)
            async with pool.acquire() as conn,conn.transaction():
                user=await historical_identity(conn,100)
                await historical_topup(conn,user)

            async def kinds():
                definition = await pool.fetchval("""
                    SELECT pg_get_constraintdef(oid) FROM pg_constraint
                    WHERE conrelid='ledger'::regclass AND conname='ledger_kind_check'
                """)
                return set(re.findall("'([^']+)'", definition))

            async def snapshot():
                return (await pool.fetch("SELECT * FROM ledger WHERE user_id=$1 ORDER BY id", user),
                        await pool.fetch("SELECT * FROM wallets WHERE user_id=$1 ORDER BY mode", user))

            prior = await kinds()
            before = await snapshot()
            assert [r['da'] for r in before[0] if r['kind']=='topup'] == [1000]
            for _ in range(2):
                await db.migrate(pool)
                assert await kinds() == prior | {'task_refund', 'referral_reward', 'referral_reversal', 'referral_debt_repay', 'manual_credit'}
                assert await snapshot() == before
    finally:
        await admin.execute(f'DROP SCHEMA IF EXISTS {schema} CASCADE')
        await admin.close()


async def test_funding_upgrade_from_047_preserves_wallets(tmp_path, monkeypatch):
    dsn = require_disposable_dsn(os.environ)
    schema = 'funding_upgrade_' + uuid4().hex
    root = Path(db.__file__).resolve().parents[2]
    historical = tmp_path / 'migrations'
    historical.mkdir()
    for sql in (root / 'migrations').glob('*.sql'):
        if int(sql.name[:3]) <= 47:
            copyfile(sql, historical / sql.name)
    admin = await asyncpg.connect(dsn)
    try:
        await admin.execute(f'CREATE SCHEMA {schema}')
        async with asyncpg.create_pool(dsn, server_settings={'search_path': schema}) as pool:
            with monkeypatch.context() as patch:
                patch.setattr(db, '__file__', str(tmp_path / 'src/elevenbot/db.py'))
                await db.migrate(pool)
            async with pool.acquire() as conn,conn.transaction():
                user=await historical_identity(conn,100,reserve=True)
                await historical_identity(conn,101,reserve=True)
                await historical_topup(conn,user)
            before_wallets = await pool.fetch('SELECT * FROM wallets ORDER BY user_id,mode')
            before_ledger = await pool.fetch('SELECT * FROM ledger ORDER BY id')
            assert any(row['reserved'] > 0 for row in before_wallets)
            for _ in range(2):
                await db.migrate(pool)
                assert await pool.fetch('SELECT * FROM wallets ORDER BY user_id,mode') == before_wallets
                assert await pool.fetch('SELECT * FROM ledger ORDER BY id') == before_ledger
                lots = await pool.fetch('SELECT user_id,mode,origin,available FROM wallet_funding_lots')
                assert {tuple(row) for row in lots} == {
                    (row['user_id'], row['mode'], 'UNKNOWN_LEGACY', row['available'])
                    for row in before_wallets if row['available'] > 0
                }

    finally:
        await admin.execute(f'DROP SCHEMA IF EXISTS {schema} CASCADE')
        await admin.close()
