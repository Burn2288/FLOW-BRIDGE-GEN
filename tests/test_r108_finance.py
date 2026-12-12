"""Guarded disposable-PG facts only. No gateway, real payment or financial writes by reader."""
from datetime import datetime, timedelta, timezone
from uuid import uuid4

import pytest

from elevenbot.r108_finance import read_statistics_finance
from elevenbot.topups import Topups


START = datetime(2026, 12, 4, tzinfo=timezone.utc)
END = START + timedelta(days=1)


async def payment(env, *, user=None, mode='live', amount=100, status='succeeded', returned=0, stars=False):
    pool, cfg, svc, owner = env
    user = user or owner
    id, remote = uuid4(), uuid4()
    async with pool.acquire() as conn, conn.transaction():
        await conn.execute("""INSERT INTO payments(id,user_id,amount,credits,currency,tariff,provider,
            status,charge_id,remote_id,remote_status,creation_state,created_at)
            VALUES($1,$2,$3,1000,$4,'synthetic-fixture',$5,$6,$7,$8,$9,'created',$10)""",
            id, user, amount, 'XTR' if stars else 'RUB', 'telegram' if stars else 'platega',
            status, ('synthetic-stars' + str(id)) if stars else 'platega:' + str(remote),
            None if stars else remote, None if stars else 'CONFIRMED', START + timedelta(hours=1))
        if not stars:
            await conn.execute("""INSERT INTO topup_orders(payment_id,user_id,chat_id,request_key,mode,
                merchant_id,rate_tokens,rate_rubles,state) VALUES($1,$2,100,$3,$4,$5,1,1,$6)""",
                id, user, str(id), mode, uuid4(), 'paid' if status != 'pending' else 'pending')
        if status != 'pending':
            # Fixture timestamp is part of the immutable movement at creation.
            await conn.execute("""INSERT INTO ledger(id,user_id,mode,event_key,kind,da,dr,payment_id,created_at)
                VALUES($1,$2,$3,$4,$5,1000,0,$6,$7)""", uuid4(), user, 'live' if stars else mode,
                'synthetic-credit:'+str(id), 'payment' if stars else 'topup', id, START + timedelta(hours=2))
        if returned:
            row = dict(id=id,user_id=user,credits=1000,amount=amount,mode=mode,returned_tokens=0)
            await Topups(pool,cfg).reverse(conn,row,returned,True)
            await conn.execute("UPDATE payments SET remote_status=$2,status=$3 WHERE id=$1", id,
                'CHARGEBACKED' if returned==amount else 'PARTIALLY_REFUNDED', 'refunded' if returned==amount else status)
            if returned == amount:
                await conn.execute("UPDATE topup_orders SET state='refunded' WHERE payment_id=$1",id)
    return id


async def read(pool, *, start=START, end=END, currency=None):
    async with pool.acquire() as conn, conn.transaction(isolation='repeatable_read', readonly=True):
        await conn.execute("SET LOCAL statement_timeout='5s'")
        return await read_statistics_finance(conn,start,end,currency=currency)


async def financial_rows(pool):
    result = {}
    for table in ('payments','ledger','wallets','wallet_funding_lots','wallet_funding_allocations',
                  'topup_orders','topup_adjustments','wallet_debts','referral_rewards'):
        result[table] = await pool.fetchval(f"SELECT coalesce(jsonb_agg(to_jsonb(t) ORDER BY to_jsonb(t)::text),'[]') FROM {table} t")
    return result


async def test_provenance_currency_refunds_distinct_union_and_no_writes(env):
    pool, cfg, svc, owner = env
    await payment(env, amount=100)
    await payment(env, amount=200, returned=50)
    await payment(env, amount=300, returned=300)
    await payment(env, amount=400, status='review')
    await payment(env, amount=500, status='refunding')
    await payment(env, amount=600, mode='demo')
    await payment(env, amount=700, stars=True)
    await payment(env, amount=999, status='pending')
    async with pool.acquire() as conn:
        # All facts belong to the fixed historical cohort, including the grant.
        # Set its immutable timestamp at creation; wall-clock now crosses END.
        await conn.execute("""INSERT INTO ledger(id,user_id,mode,event_key,kind,da,dr,created_at)
            VALUES($1,$2,'live','synthetic-manual-grant','pilot_grant',100,0,$3)""",
            uuid4(),owner,START+timedelta(hours=3))
    before = await financial_rows(pool)
    data = await read(pool)
    groups = {r['classification']:r for r in data['payment_groups']}
    assert groups['real_confirmed']['amount'] == '100'
    assert groups['real_partially_refunded']['refund_amount'] == '50'
    assert groups['real_partially_refunded']['net_amount'] == '150'
    assert groups['real_refunded']['net_amount'] == '0'
    assert groups['real_review']['net_amount'] is None
    assert groups['real_refunding']['refund_amount'] is None
    assert groups['test_confirmed']['amount'] == '600'
    assert groups['unknown_confirmed']['currency'] == 'XTR'
    assert groups['unknown_pending']['paying_users'] == '0'
    assert data['paying_users'] is None and 'unknown' in data['coverage_note']
    rub = await read(pool,currency='RUB')
    assert rub['paying_users'] == '1'  # Same real actor in different state groups, not sum2.
    assert all(r['currency']=='RUB' for r in rub['payment_groups'])
    assert any(r['kind']=='pilot_grant' and r['amount']=='100' for r in rub['funding_groups'])
    assert any(r['kind']=='topup' and r['mode']=='demo' for r in rub['funding_groups'])
    assert await financial_rows(pool) == before
    assert not data['payment_groups_truncated'] and not data['funding_groups_truncated']


async def test_empty_and_half_open_confirmation_cohort(env):
    pool, *_ = env
    no_facts = await read(pool,start=START-timedelta(days=1),end=START)
    assert no_facts['payment_groups'] == no_facts['funding_groups'] == []
    assert no_facts['paying_users'] == '0'
    empty = await read(pool)
    assert empty['payment_groups'] == [] and empty['paying_users'] == '0'
    await payment(env)
    # Invoice was created at1h, actual credit at2h. Count only at credit time.
    early = await read(pool,end=START+timedelta(hours=2))
    assert early['payment_groups'] == []
    later = await read(pool,start=START+timedelta(hours=2))
    assert later['paying_users'] == '1'


async def test_referral_credits_remain_funding_not_real_payments(env,monkeypatch):
    from elevenbot.task_wallet import reserve_task_tokens, settle_task_tokens
    pool, cfg, svc, owner = env
    monkeypatch.setenv('RF02_FUNCTIONAL_TEST','YES')
    code = (await svc.referral_info(owner))['code']
    user = await svc.identity(101,referral_code=code)
    await svc.accept(user)
    await payment(env,user=user)
    quote = uuid4()
    async with pool.acquire() as conn,conn.transaction():
        await conn.execute("""INSERT INTO task_price_quotes(id,user_id,provider,model_id,operation,request,price,state,update_id)
            VALUES($1,$2,'clodex','fixture-model','images.generate','{}','{"total":"1000"}','accepted',100)""",quote,user)
        await conn.execute("INSERT INTO task_dispatch(quote_id,state) VALUES($1,'dispatching')",quote)
        await reserve_task_tokens(conn,user,quote,1000)
    await settle_task_tokens(pool,quote)
    async with pool.acquire() as conn,conn.transaction():
        await conn.execute("""INSERT INTO image_works(id,update_id,user_id,model_id,prompt,image,filename)
            VALUES($1,100,$2,'fixture-model','fixture',$3,'test.png')""",uuid4(),user,b'image')
        await conn.execute("UPDATE task_dispatch SET state='completed' WHERE quote_id=$1",quote)
    await settle_task_tokens(pool,quote)
    before = await financial_rows(pool)
    # Include the actual time of these synthetic settlement/referral records.
    data = await read(pool,start=min(START,datetime.now(timezone.utc))-timedelta(days=1),
                      end=max(END,datetime.now(timezone.utc))+timedelta(days=1),currency='RUB')
    assert any(r['kind']=='referral_reward' and r['amount']=='50' for r in data['funding_groups'])
    assert data['paying_users']=='1'  # Invitee payment only; referrer credit is not a payer.
    assert await financial_rows(pool)==before


async def test_group_overflow_is_unavailable_not_partial_totals():
    # PostgreSQL constraints currently allow <200 groups; this is a budget
    # response unit check, not fabricated PG finance evidence.
    class Overflow:
        async def fetch(self, sql, *args):
            return [{}]*201
    data = await read_statistics_finance(Overflow(),START,END)
    assert data['payment_groups']==data['funding_groups']==[]
    assert data['paying_users'] is None
    assert data['payment_groups_truncated'] and data['funding_groups_truncated']
