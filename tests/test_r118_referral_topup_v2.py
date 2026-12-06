"""R1-18 Referral Top-Up V2 + Mixed Settlement comprehensive test suite.

Covers R1-18.01..R1-18.05:
- Migration 084 rev-0 CAPTURE_V1 baseline (TOPUP_V2 not activated), conservative backfill, and immutability;
- Atomic FC11 V2 reward on confirmed paid top-ups (0 / 100 / 500 / 10000 bps), basis_units before wallet_debts,
  exclusions (test/demo/manual/promo/referral/unverified, self-referral, unattributed), economic idempotency;
- Mixed-source settlement: CAPTURE_V1 vs TOPUP_V2 strict mutual exclusivity, lot-id spend order inside PAID,
  task_release / task_refund restoration without reversing V2 rewards;
- FC12 cumulative refund reversal (ceil/floor using original immutable snapshot rate), REFERRAL-only debit,
  separate referral_debt_balances, repay-first on subsequent V2 reward & restored REFERRAL funds, unmapped XTR;
- Pre-T0 pending invoice credited post-T0, concurrent sync() + publish_policy(), prospective rollback,
  HTTP API89-93 / API129 domain=referral, and Telegram TG60-TG64 helpers.
"""
import asyncio
from contextlib import asynccontextmanager
from dataclasses import replace
from datetime import datetime, timezone
from decimal import Decimal
import json
import os
from uuid import UUID, uuid4

from aiohttp import web
from aiohttp.test_utils import TestClient, TestServer
import asyncpg
import httpx
import pytest

from elevenbot import r118_referrals as r118
from elevenbot.core import Rejected, Service, uid
from elevenbot.platega import PlategaConfig
from elevenbot.pricing import Pricing
from elevenbot.r1_runtime_acl import apply_runtime_acl
from elevenbot.referral_rewards import post_task_rewards, reverse_confirmed_refund
from elevenbot.referrals import (
    own_finances,
    own_referral_info,
    referral_link,
    telegram_referral_history,
    telegram_referral_link,
    telegram_referral_menu,
    telegram_referral_stats,
    telegram_referral_terms,
)
from elevenbot.reconciliation import read_report
from elevenbot.task_wallet import reserve_task_tokens, settle_task_tokens
from elevenbot.topups import CheckoutClient, Topups
from scripts.disposable_test_db import require_disposable_dsn
from test_r111_integration import ADMIN, USER, sessions


_HAS_DISPOSABLE_PG = os.environ.get('DISPOSABLE_POSTGRES_CONFIRM') == 'YES'
requires_pg = pytest.mark.skipif(not _HAS_DISPOSABLE_PG, reason='Disposable PostgreSQL not configured')

MERCHANT = str(UUID(int=11801))
SECRET = 'fixture-secret-never-leak-r118'


def _unwrap(body):
    return body['data'] if isinstance(body, dict) and 'data' in body else body


class _SyntheticPlatega:
    """Offline Platega transport fixture for deterministic top-up and refund tests."""

    def __init__(self, *, merchant=MERCHANT, secret=SECRET):
        self.merchant = merchant
        self.secret = secret
        self.orders = {}
        self.states = {}
        self.refunds = {}

    def handler(self, req):
        assert req.headers['X-MerchantId'] == self.merchant
        assert req.headers['X-Secret'] == self.secret
        if req.url.path == '/transaction/process':
            payload = json.loads(req.content, parse_float=Decimal)
            order = payload['payload']
            remote = str(uuid4())
            self.orders[order] = {'remote': remote, 'payload': payload}
            return httpx.Response(200, json={
                'transactionId': remote,
                'redirect': 'https://pay.platega.io/synthetic-r118',
                'expiresIn': '00:15:00',
                'merchantId': self.merchant,
            })
        remote = req.url.path.rsplit('/', 1)[-1]
        key, row = next((k, r) for k, r in self.orders.items() if r['remote'] == remote)
        data = {
            'id': remote,
            'payload': key,
            'status': self.states.get(key, 'CONFIRMED'),
            'mechantId': self.merchant,
            'paymentDetails': {
                'amount': float(row['payload']['paymentDetails']['amount']),
                'currency': 'RUB',
            },
        }
        if key in self.refunds:
            data['refundedAmount'] = self.refunds[key]
        return httpx.Response(200, json=data)

    def event(self, order, status='CONFIRMED', *, refunded_amount=None):
        row = self.orders[str(order)]
        body = {
            'id': row['remote'],
            'payload': str(order),
            'amount': float(row['payload']['paymentDetails']['amount']),
            'currency': 'RUB',
            'status': status,
        }
        if refunded_amount is not None:
            body['refundedAmount'] = refunded_amount
        return json.dumps(body).encode()


def _live_cfg(cfg, *, bot_username=''):
    return replace(
        cfg,
        token='fixture',
        bot_username=bot_username,
        mode='clodex',
        access_mode='public',
        admin_ids=(100,),
        pilot_user_ids=(101,),
        admin_password='fixture-password',
        payments_enabled=True,
        payment_backend='platega',
        topup_mode='live',
        platega_enabled=True,
        platega_merchant=MERCHANT,
        platega_secret=SECRET,
        platega_return='https://t.me/test_bot?start=pay_{order_id}',
        platega_failed='https://example.org/fail',
    )


def _make_topups(pool, cfg, gw=None):
    gw = gw or _SyntheticPlatega()
    pc = PlategaConfig(
        merchant=gw.merchant,
        secret=gw.secret,
        enabled=True,
        return_url='https://t.me/test_bot?start=pay_{order_id}',
        failed_url='https://example.org/fail',
    )
    client = CheckoutClient(pc, httpx.AsyncClient(transport=httpx.MockTransport(gw.handler)))
    return Topups(pool, cfg, client), gw


async def _do_topup(payments, gw, user, chat, minor, *, key=None):
    order = await payments.quote(user, chat, minor, key or uuid4().hex[:12])
    await payments.create(user, order['id'])
    headers = {'X-MerchantId': gw.merchant, 'X-Secret': gw.secret}
    state = await payments.callback(headers, gw.event(order['id'], 'CONFIRMED'))
    assert state == 'paid'
    return order


async def _activate_v2(pool, owner, *, rate_bps=500, approval_ref='OWNER-V2-CUTOVER-01', reason='Activate TOPUP_V2'):
    async with pool.acquire() as conn, conn.transaction():
        head = await r118.get_policy(conn)
        await r118.record_owner_v2_authorization(
            conn,
            owner,
            approval_reference=approval_ref,
            reason=reason,
            scope='isolated_synthetic_test',
            approved_rate_bps=rate_bps,
        )
        prev = await r118.preview_policy(
            conn, owner,
            trigger_mode='TOPUP_V2',
            rate_bps=rate_bps,
            expected_revision=head['revision'],
            reason=reason,
            approval_reference=approval_ref,
        )
        return await r118.publish_policy(
            conn, owner,
            trigger_mode='TOPUP_V2',
            rate_bps=rate_bps,
            expected_revision=head['revision'],
            reason=reason,
            preview_id=prev['preview_id'],
            fingerprint=prev['fingerprint'],
            approval_reference=approval_ref,
            initial_cutover_approved=True,
            operation_id=uuid4(),
        )


async def _preview_and_publish(conn, actor, *, trigger_mode, rate_bps, reason, min_eligible_units=1):
    cur = await r118.get_policy(conn)
    prev = await r118.preview_policy(
        conn, actor,
        trigger_mode=trigger_mode,
        rate_bps=rate_bps,
        expected_revision=cur['revision'],
        reason=reason,
        min_eligible_units=min_eligible_units,
    )
    return await r118.publish_policy(
        conn, actor,
        trigger_mode=trigger_mode,
        rate_bps=rate_bps,
        expected_revision=cur['revision'],
        reason=reason,
        min_eligible_units=min_eligible_units,
        preview_id=prev['preview_id'],
        fingerprint=prev['fingerprint'],
    )


def _make_r118_app(pool, cfg, *, view=None):
    """Build aiohttp app with R1-18 mounted cleanly even before web.py wiring."""
    from elevenbot.admin_authority import current_capabilities
    from elevenbot.admission import is_admitted
    from elevenbot.core import ConsentRequired
    from miniapp.backend.r118_referrals import register_r118_referrals
    from miniapp.backend.session_security import bearer, scoped_hash
    from miniapp.backend.web import create_app

    app = create_app(pool, cfg, view=view)
    if any(r.canonical == '/api/v1/admin/referral-policy' for r in app.router.resources()):
        return app

    service = Service(pool, cfg)
    r118_sub = web.Application(client_max_size=12 * 1024)

    async def account(request, connection=None):
        token = bearer(request)
        if connection is None:
            async with pool.acquire() as conn:
                return await account(request, conn)
        conn = connection
        user = await conn.fetchval(
            'SELECT user_id FROM miniapp_sessions WHERE token_hash=$1 AND expires_at>now() AND NOT revoked FOR SHARE',
            scoped_hash(token, request['session_scope']),
        )
        if user is None:
            raise web.HTTPUnauthorized()
        external = await conn.fetchval(
            "SELECT external_id FROM identities WHERE platform='telegram' AND user_id=$1",
            user,
        )
        if not await is_admitted(conn, cfg, external):
            raise web.HTTPForbidden()
        if request['session_scope'] == 'admin' and await current_capabilities(conn, user) is None:
            raise web.HTTPForbidden(text='SCOPE_DENIED')
        try:
            await service.authorize(conn, user, terms=True)
        except ConsentRequired:
            raise web.HTTPPreconditionRequired(text='CONSENT_REQUIRED') from None
        except Rejected:
            raise web.HTTPForbidden() from None
        return user

    register_r118_referrals(r118_sub, pool, cfg, account, register_user_routes=True)

    @web.middleware
    async def r118_dispatch(request, handler):
        if request.path.startswith((
            '/api/v1/referral',
            '/api/v1/admin/referral-policy',
            '/api/v1/admin/audit',
        )):
            match = await r118_sub.router.resolve(request)
            if match.http_exception is not None:
                raise match.http_exception
            request._match_info = match
            return await match.handler(request)
        return await handler(request)

    app.middlewares.append(r118_dispatch)
    return app


@asynccontextmanager
async def _runtime_pool(pool):
    schema = await pool.fetchval('SELECT current_schema()')
    role = 'r118_dynamic_' + uuid4().hex
    runtime = None
    await pool.execute(f'CREATE ROLE {role} NOLOGIN NOINHERIT')
    try:
        await pool.execute(f'GRANT USAGE ON SCHEMA {schema} TO {role}')
        await pool.execute(f'GRANT SELECT,INSERT,UPDATE,DELETE ON ALL TABLES IN SCHEMA {schema} TO {role}')
        await pool.execute(f'GRANT USAGE,SELECT ON ALL SEQUENCES IN SCHEMA {schema} TO {role}')
        async with pool.acquire() as conn:
            await apply_runtime_acl(conn, role)

        async def restrict(conn):
            await conn.execute(f'SET ROLE {role}')

        runtime = await asyncpg.create_pool(
            require_disposable_dsn(os.environ),
            min_size=1,
            max_size=5,
            server_settings={'search_path': schema},
            setup=restrict,
        )
        yield runtime, role, schema
    finally:
        if runtime:
            await runtime.close()
        await pool.execute(f'DROP OWNED BY {role}')
        await pool.execute(f'DROP ROLE {role}')


# ---------------------------------------------------------------------------
# Section 1: Pure Unit Tests (FC11 / FC12 / TG60-TG64, no PG required)
# ---------------------------------------------------------------------------

def test_r118_01_pure_integer_math_fc11_fc12_and_tg60_tg64():
    # FC11 exact floor arithmetic across boundary bps and large 64-bit integers.
    assert r118.compute_v2_reward(1000, 500) == 50
    assert r118.compute_v2_reward(19, 500) == 0
    assert r118.compute_v2_reward(20, 500) == 1
    assert r118.compute_v2_reward(999, 100) == 9
    assert r118.compute_v2_reward(1000, 0) == 0
    assert r118.compute_v2_reward(123, 10000) == 123
    huge = 2**50 + 37
    assert r118.compute_v2_reward(huge, 500) == (huge * 500) // 10_000

    for bad_basis in (0, -1, 1.5, True, '100'):
        with pytest.raises(r118.ReferralPolicyError):
            r118.compute_v2_reward(bad_basis, 500)
    for bad_rate in (-1, 10001, 5.0, False):
        with pytest.raises(r118.ReferralPolicyError):
            r118.compute_v2_reward(100, bad_rate)

    # FC12 cumulative returned units (ceil) & permitted remaining reward (floor).
    assert r118.compute_cumulative_returned_units(1000, 0, 10000) == 0
    assert r118.compute_cumulative_returned_units(1000, 1, 10000) == 1
    assert r118.compute_cumulative_returned_units(1000, 10000, 10000) == 1000

    prev = 0
    deltas = []
    for cum in (3333, 6667, 10000):
        step = r118.compute_v2_reversal_delta(
            basis_units=1000,
            original_rate_bps=500,
            original_reward=50,
            cumulative_returned_minor=cum,
            original_minor=10000,
            previously_reversed=prev,
        )
        deltas.append(step['delta_reversed'])
        prev = step['desired_cumulative_reversed']
    assert sum(deltas) == 50 and prev == 50

    with pytest.raises(r118.ReconciliationRequiredError):
        r118.compute_cumulative_returned_units(1000, 100, 0)
    with pytest.raises(r118.ReconciliationRequiredError):
        r118.compute_cumulative_returned_units(1000, 10001, 10000)

    # Telegram TG60-TG64 formatting & absent bot_username safety.
    assert referral_link('', 'ABCDEFGHIJKLMNOP') is None
    assert referral_link('bad.example/path', 'ABCDEFGHIJKLMNOP') is None
    assert referral_link('FlowBridge_bot', 'ABCDEFGHIJKLMNOP') == 'https://t.me/FlowBridge_bot?start=ref_ABCDEFGHIJKLMNOP'

    menu_txt, menu_rows = telegram_referral_menu()
    assert 'Реферальная система' in menu_txt and len(menu_rows) >= 4

    no_link_txt, _ = telegram_referral_link({'code': 'ABCDEFGHIJKLMNOP'}, bot_username='')
    assert 'Ссылка недоступна' in no_link_txt
    assert 'https://t.me/' not in no_link_txt
    assert '/start ref_ABCDEFGHIJKLMNOP' in no_link_txt

    with_link_txt, _ = telegram_referral_link({'code': 'ABCDEFGHIJKLMNOP'}, bot_username='FlowBridge_bot')
    assert 'https://t.me/FlowBridge_bot?start=ref_ABCDEFGHIJKLMNOP' in with_link_txt

    stats_txt, _ = telegram_referral_stats({
        'invited_count': 3,
        'total_earned_v1': '10',
        'total_earned_v2': '50',
        'available_referral': '45',
        'referral_debt': '15',
    })
    assert 'Приглашено: 3' in stats_txt
    assert 'Начислено: 60' in stats_txt
    assert 'Доступно реферальных бонусов: 45' in stats_txt
    assert 'Долг по корректировкам: 15' in stats_txt

    many_events = [
        {'created_at': f'2026-12-06T01:0{i}:00+00:00', 'kind': 'referral_reward', 'amount': str(i + 1), 'trigger_mode': 'TOPUP_V2'}
        for i in range(6)
    ]
    hist_txt, hist_rows = telegram_referral_history({'history': many_events, 'has_more': True}, page=0, page_size=5)
    assert hist_txt.count('Начисление') == 5
    assert any(cb == 'ref:history:1' for row in hist_rows for _, cb in row)

    unknown_terms, _ = telegram_referral_terms(None)
    assert 'временно недоступны' in unknown_terms and '%' not in unknown_terms
    v2_terms, _ = telegram_referral_terms({'policy_version': 'r118-topup_v2-rev-1', 'trigger_mode': 'TOPUP_V2', 'rate_bps': 500})
    assert '5%' in v2_terms and 'r118-topup_v2-rev-1' in v2_terms


# ---------------------------------------------------------------------------
# Section 2: Migration 084 & Conservative Lineage (R1-18.01)
# ---------------------------------------------------------------------------

@requires_pg
async def test_r118_02_migration_084_seed_lineage_and_immutability(env, confirmed_credit):
    pool, cfg, svc, owner = env
    cfg = _live_cfg(cfg)

    # 1. Seeded policy head must be CAPTURE_V1 rev-0, V2 NOT activated, owner authorizations EMPTY.
    head = await pool.fetchrow("SELECT * FROM referral_policy_heads WHERE id='default'")
    assert head['revision'] == 0
    assert head['trigger_mode'] == 'CAPTURE_V1'
    assert head['rate_bps'] == 500
    assert head['cutoff_activated_at'] is None
    assert head['cutoff_approved_by'] is None
    assert await pool.fetchval('SELECT count(*) FROM referral_v2_owner_authorizations') == 0

    # Immutability on policy versions & head revision monotonicity.
    with pytest.raises(asyncpg.PostgresError):
        await pool.execute("UPDATE referral_policy_versions SET rate_bps=999 WHERE revision=0")
    with pytest.raises(asyncpg.PostgresError):
        await pool.execute("DELETE FROM referral_policy_versions WHERE revision=0")
    with pytest.raises(asyncpg.PostgresError):
        await pool.execute("DELETE FROM referral_policy_heads WHERE id='default'")

    # 2. Lineage stamping across funding sources under rev-0 CAPTURE_V1.
    u101 = await svc.identity(101)
    await svc.accept(u101)
    await svc.movement(pool, u101, 'live', 'promo-084', 'pilot_grant', 100, 0)
    await svc.movement(pool, u101, 'live', 'manual-084', 'payment', 75, 0)
    await confirmed_credit(pool, cfg, u101, 500, charge='charge-084')

    lots = await pool.fetch(
        "SELECT origin, referral_policy_marker, referral_policy_revision, referral_basis_units FROM wallet_funding_lots WHERE user_id=$1 AND mode='live' ORDER BY id",
        u101,
    )
    assert [(r['origin'], r['referral_policy_marker'], r['referral_policy_revision'], r['referral_basis_units']) for r in lots] == [
        ('PROMOTIONAL', 'UNKNOWN_LEGACY', None, None),
        ('UNKNOWN_LEGACY', 'UNKNOWN_LEGACY', None, None),
        ('PAID', 'CAPTURE_V1', 0, 500),
    ]

    # 3. Runtime ACL compatibility on 084 objects.
    async with _runtime_pool(pool) as (runtime, role, schema):
        assert await pool.fetchval("SELECT has_table_privilege($1, $2, 'SELECT')", role, schema + '.referral_policy_heads')
        assert not await pool.fetchval("SELECT has_table_privilege($1, $2, 'DELETE')", role, schema + '.referral_topup_rewards')
        assert await pool.fetchval("SELECT has_table_privilege($1, $2, 'SELECT')", role, schema + '.referral_v2_owner_authorizations')
        assert await pool.fetchval("SELECT has_table_privilege($1, $2, 'INSERT')", role, schema + '.referral_v2_owner_authorizations')
        assert not await pool.fetchval("SELECT has_table_privilege($1, $2, 'DELETE')", role, schema + '.referral_v2_owner_authorizations')
        assert await pool.fetchval("SELECT has_column_privilege($1, $2, 'consumed_version_id', 'UPDATE')", role, schema + '.referral_v2_owner_authorizations')
        assert not await pool.fetchval("SELECT has_column_privilege($1, $2, 'approval_reference', 'UPDATE')", role, schema + '.referral_v2_owner_authorizations')
        async with runtime.acquire() as rconn:
            pol = await r118.get_policy(rconn)
            assert pol['trigger_mode'] == 'CAPTURE_V1' and pol['v2_activated'] is False

    report = await svc.reconciliation_report()
    assert report['wallet_mismatches'] == 0
    assert report['funding_mismatches'] == 0
    assert report['referral_obligation_mismatches'] == 0


# ---------------------------------------------------------------------------
# Section 3: Atomic FC11 V2 Reward, Rates, Debt Basis & Exclusions (R1-18.02)
# ---------------------------------------------------------------------------

@requires_pg
async def test_r118_03_v2_reward_rates_basis_before_debt_exclusions_and_idempotency(env):
    pool, cfg, svc, owner = env
    cfg = _live_cfg(cfg)
    await Pricing(pool, cfg, {}).set_ruble_rate(owner, 100, '100', '10')

    inviter = await svc.identity(101)
    await svc.accept(inviter)
    inv_code = (await svc.referral_info(inviter))['code']
    payer = await svc.identity(201, referral_code=inv_code)
    await svc.accept(payer)
    unattributed = await svc.identity(202)
    await svc.accept(unattributed)

    # Initial V2 cutover MUST reject without preview (422) and without durable owner authorization (403).
    async with pool.acquire() as conn, conn.transaction():
        with pytest.raises(r118.ReferralPolicyError) as exc_no_prev:
            await r118.publish_policy(
                conn, owner,
                trigger_mode='TOPUP_V2', rate_bps=500, expected_revision=0,
                reason='Attempt without preview', initial_cutover_approved=True, approval_reference=None,
            )
        assert exc_no_prev.value.code == 'PREVIEW_REQUIRED'
        prev_no_ref = await r118.preview_policy(
            conn, owner, trigger_mode='TOPUP_V2', rate_bps=500,
            expected_revision=0, reason='Attempt without approval',
        )
        with pytest.raises(r118.ReferralPolicyError) as exc_no_ref:
            await r118.publish_policy(
                conn, owner,
                trigger_mode='TOPUP_V2', rate_bps=500, expected_revision=0,
                reason='Attempt without approval',
                preview_id=prev_no_ref['preview_id'], fingerprint=prev_no_ref['fingerprint'],
                initial_cutover_approved=True, approval_reference=None,
            )
        assert exc_no_ref.value.code == 'CUTOFF_NOT_APPROVED'

    await _activate_v2(pool, owner, rate_bps=500)
    await pool.execute('UPDATE topup_settings SET minimum=1000 WHERE id=1')
    payments, gw = _make_topups(pool, cfg)

    # Payer has 300 payment debt (wallet_debts) BEFORE confirmed top-up of 1000 credits.
    await pool.execute("INSERT INTO wallet_debts(user_id, mode, amount) VALUES($1, 'live', 300)", payer)

    order1 = await _do_topup(payments, gw, payer, 201, 10000)
    # Replay webhook + sync repeatedly -> strictly ONE V2 reward!
    headers = {'X-MerchantId': gw.merchant, 'X-Secret': gw.secret}
    await asyncio.gather(
        payments.callback(headers, gw.event(order1['id'], 'CONFIRMED')),
        payments.sync(order1['remote_id'] or gw.orders[str(order1['id'])]['remote']),
        payments.check(payer, order1['id']),
    )

    payer_avail = await pool.fetchval("SELECT available FROM wallets WHERE user_id=$1 AND mode='live'", payer)
    payer_debt = await pool.fetchval("SELECT coalesce((SELECT amount FROM wallet_debts WHERE user_id=$1 AND mode='live'), 0)", payer)
    assert payer_avail == 700 and payer_debt == 0

    rewards = await pool.fetch('SELECT * FROM referral_topup_rewards WHERE payer_user_id=$1', payer)
    assert len(rewards) == 1
    assert rewards[0]['basis_units'] == 1000  # BEFORE wallet_debts repayment!
    assert rewards[0]['rate_bps'] == 500
    assert rewards[0]['amount'] == 50

    # Test 100 bps, 10000 bps, and 0 bps via preview + publish.
    for new_bps, expected_amt in ((100, 10), (10000, 1000), (0, 0)):
        async with pool.acquire() as conn, conn.transaction():
            cur = await r118.get_policy(conn)
            prev = await r118.preview_policy(
                conn, owner, trigger_mode='TOPUP_V2', rate_bps=new_bps,
                expected_revision=cur['revision'], reason=f'Set {new_bps} bps',
            )
            await r118.publish_policy(
                conn, owner, trigger_mode='TOPUP_V2', rate_bps=new_bps,
                expected_revision=cur['revision'], reason=f'Set {new_bps} bps',
                preview_id=prev['preview_id'], fingerprint=prev['fingerprint'],
            )
        ord_i = await _do_topup(payments, gw, payer, 201, 10000)
        if expected_amt > 0:
            row_i = await pool.fetchrow('SELECT * FROM referral_topup_rewards WHERE payment_id=$1', ord_i['id'])
            assert row_i['amount'] == expected_amt and row_i['rate_bps'] == new_bps
        else:
            assert await pool.fetchval('SELECT count(*) FROM referral_topup_rewards WHERE payment_id=$1', ord_i['id']) == 0

    # Exclusions: promo/manual/demo, unattributed, self-referral, pending, excluded source_kind.
    await svc.movement(pool, payer, 'demo', 'promo-excl', 'demo_grant', 500, 0)
    await svc.movement(pool, payer, 'live', 'pilot-excl', 'pilot_grant', 500, 0)
    await svc.movement(pool, payer, 'live', 'manual-excl', 'payment', 500, 0)
    await svc.movement(pool, payer, 'demo', 'demo-mode-excl', 'demo_grant', 500, 0)
    await _do_topup(payments, gw, unattributed, 202, 10000)
    await _do_topup(payments, gw, inviter, 101, 10000)  # self top-up -> zero self-reward

    # Restore 500 bps and verify ineligible source_kind guard directly.
    async with pool.acquire() as conn, conn.transaction():
        await _preview_and_publish(conn, owner, trigger_mode='TOPUP_V2', rate_bps=500, reason='Restore 500 bps')
        for bad_src in ('test', 'demo', 'manual', 'promo', 'promotional', 'referral', 'unverified'):
            res = await r118.grant_topup_v2_reward(
                conn, credit_ledger_id=uuid4(), payment_id=uuid4(),
                payer_user_id=payer, basis_units=1000, source_kind=bad_src,
            )
            assert res['granted'] is False and res['reward_amount'] == 0

    # Pending order yields 0 V2 rewards.
    pending_ord = await payments.quote(payer, 201, 10000, uuid4().hex[:12])
    assert await pool.fetchval('SELECT count(*) FROM referral_topup_rewards WHERE payment_id=$1', pending_ord['id']) == 0
    assert await pool.fetchval('SELECT count(*) FROM referral_topup_rewards WHERE payer_user_id IN ($1, $2)', unattributed, inviter) == 0

    report = await svc.reconciliation_report()
    assert report['wallet_mismatches'] == 0
    assert report['funding_mismatches'] == 0
    assert report['referral_obligation_mismatches'] == 0


# ---------------------------------------------------------------------------
# Section 4: Mixed-Source Settlement & Capture Exclusion (R1-18.03)
# ---------------------------------------------------------------------------

@requires_pg
async def test_r118_04_mixed_source_settlement_capture_exclusion_and_restoration(env, monkeypatch):
    pool, cfg, svc, owner = env
    cfg = _live_cfg(cfg)
    monkeypatch.setenv('RF02_FUNCTIONAL_TEST', 'YES')
    await Pricing(pool, cfg, {}).set_ruble_rate(owner, 100, '100', '10')

    inviter = await svc.identity(101)
    await svc.accept(inviter)
    inv_code = (await svc.referral_info(inviter))['code']
    payer = await svc.identity(201, referral_code=inv_code)
    await svc.accept(payer)
    payer_code = (await svc.referral_info(payer))['code']
    sub_invitee = await svc.identity(203, referral_code=payer_code)
    await svc.accept(sub_invitee)

    await pool.execute('UPDATE topup_settings SET minimum=1000 WHERE id=1')
    payments, gw = _make_topups(pool, cfg)

    # Lot 1: PROMOTIONAL (100)
    await svc.movement(pool, payer, 'live', 'mix-promo-1', 'pilot_grant', 100, 0)
    # Lot 2: PAID CAPTURE_V1 (200 tokens = 2000 kopecks)
    await _do_topup(payments, gw, payer, 201, 2000)

    # Activate TOPUP_V2 (500 bps)
    await _activate_v2(pool, owner, rate_bps=500)

    # Lot 3: sub_invitee tops up 1000 credits -> payer gets 50 REFERRAL lot
    await _do_topup(payments, gw, sub_invitee, 203, 10000)
    # Lot 4: payer tops up 300 credits under TOPUP_V2 -> inviter gets 15 V2 reward immediately
    await _do_topup(payments, gw, payer, 201, 3000)
    assert await pool.fetchval('SELECT coalesce(sum(amount), 0) FROM referral_topup_rewards WHERE referrer_id=$1', inviter) == 15

    # Spend 450: consumes PROMOTIONAL(100) + REFERRAL(50) + PAID_V1(200) + PAID_V2(100)
    q1 = uuid4()
    async with pool.acquire() as conn, conn.transaction():
        await conn.execute("""
            INSERT INTO task_price_quotes(id,user_id,provider,model_id,operation,request,price,state,update_id)
            VALUES($1,$2,'clodex','fixture-model','images.generate','{}','{"total": "450"}','accepted',701)
        """, q1, payer)
        await conn.execute("INSERT INTO task_dispatch(quote_id,state) VALUES($1,'completed')", q1)
        await reserve_task_tokens(conn, payer, q1, 450)
        await conn.execute("""
            INSERT INTO image_works(id,update_id,user_id,model_id,prompt,image,filename)
            VALUES($1,701,$2,'fixture-model','fixture',$3,'result.png')
        """, uuid4(), payer, b'img')
    await settle_task_tokens(pool, q1)

    # V1 capture reward MUST count ONLY PAID CAPTURE_V1 (200 -> 10 tokens), ZERO on TOPUP_V2 (100)!
    v1_row = await pool.fetchrow(
        'SELECT r.eligible_paid, r.amount FROM referral_rewards r JOIN ledger c ON c.id=r.capture_id WHERE c.task_quote_id=$1',
        q1,
    )
    assert (v1_row['eligible_paid'], v1_row['amount']) == (200, 10)

    # Now rollback prospectively to CAPTURE_V1 and add a new CAPTURE_V1 PAID lot (200) AFTER remaining TOPUP_V2 (200).
    async with pool.acquire() as conn, conn.transaction():
        await _preview_and_publish(conn, owner, trigger_mode='CAPTURE_V1', rate_bps=500, reason='Prospective rollback to V1')
    await _do_topup(payments, gw, payer, 201, 2000)  # Lot 5: PAID CAPTURE_V1 (200)

    # Reserve 150 -> MUST consume older TOPUP_V2 lot (Lot 4) by id order (NO artificial V1/V2 priority!),
    # and task_release MUST preserve TOPUP_V2 marker without touching V2 reward (15).
    q2 = uuid4()
    async with pool.acquire() as conn, conn.transaction():
        await conn.execute("""
            INSERT INTO task_price_quotes(id,user_id,provider,model_id,operation,request,price,state,update_id)
            VALUES($1,$2,'clodex','fixture-model','images.generate','{}','{"total": "150"}','accepted',702)
        """, q2, payer)
        await conn.execute("INSERT INTO task_dispatch(quote_id,state) VALUES($1,'rejected')", q2)
        await reserve_task_tokens(conn, payer, q2, 150)

    allocs_q2 = await pool.fetch(
        """SELECT f.referral_policy_marker, a.amount
           FROM wallet_funding_allocations a
           JOIN wallet_funding_lots f ON f.id=a.lot_id
           JOIN ledger l ON l.id=a.debit_ledger_id
           WHERE l.task_quote_id=$1 AND l.kind='task_reserve'""",
        q2,
    )
    assert [(r['referral_policy_marker'], r['amount']) for r in allocs_q2] == [('TOPUP_V2', 150)]

    await settle_task_tokens(pool, q2)  # task_release
    v2_lot_avail = await pool.fetchval(
        "SELECT available FROM wallet_funding_lots WHERE user_id=$1 AND referral_policy_marker='TOPUP_V2'",
        payer,
    )
    assert v2_lot_avail == 200
    assert await pool.fetchval('SELECT coalesce(sum(amount), 0) FROM referral_topup_rewards WHERE referrer_id=$1', inviter) == 15

    # Capture + task_refund on q3 (consumes TOPUP_V2 200 + CAPTURE_V1 50) -> restores exact markers & reverses only V1 capture reward.
    q3 = uuid4()
    async with pool.acquire() as conn, conn.transaction():
        await conn.execute("""
            INSERT INTO task_price_quotes(id,user_id,provider,model_id,operation,request,price,state,update_id)
            VALUES($1,$2,'clodex','fixture-model','images.generate','{}','{"total": "250"}','accepted',703)
        """, q3, payer)
        await conn.execute("INSERT INTO task_dispatch(quote_id,state) VALUES($1,'completed')", q3)
        await reserve_task_tokens(conn, payer, q3, 250)
        await conn.execute("""
            INSERT INTO image_works(id,update_id,user_id,model_id,prompt,image,filename)
            VALUES($1,703,$2,'fixture-model','fixture',$3,'result.png')
        """, uuid4(), payer, b'img3')
    await settle_task_tokens(pool, q3)
    v1_q3 = await pool.fetchrow(
        'SELECT r.eligible_paid, r.amount FROM referral_rewards r JOIN ledger c ON c.id=r.capture_id WHERE c.task_quote_id=$1',
        q3,
    )
    assert (v1_q3['eligible_paid'], v1_q3['amount']) == (50, 2)

    async with pool.acquire() as conn, conn.transaction():
        await conn.execute("""
            INSERT INTO task_financial_receipts(provider, operation_id, provider_job_id, quote_id, outcome, amount, unit, refunded_operation_id)
            VALUES('clodex', 'op-r118-q3-charge', 'job-r118-q3', $1, 'charged', 250, 'darkflow_token', NULL),
                  ('clodex', 'op-r118-q3-refund', 'job-r118-q3', $1, 'full_refund', 250, 'darkflow_token', 'op-r118-q3-charge')
        """, q3)
        await conn.execute("""
            INSERT INTO ledger(id,user_id,mode,event_key,kind,da,dr,task_quote_id)
            SELECT gen_random_uuid(),user_id,'live','task-refund:'||task_quote_id,'task_refund',-dr,0,task_quote_id
            FROM ledger WHERE task_quote_id=$1 AND kind='task_capture'
        """, q3)
        await reverse_confirmed_refund(conn, q3)

    assert await pool.fetchval(
        "SELECT available FROM wallet_funding_lots WHERE user_id=$1 AND referral_policy_marker='TOPUP_V2'",
        payer,
    ) == 200
    assert await pool.fetchval('SELECT coalesce(sum(amount), 0) FROM referral_topup_rewards WHERE referrer_id=$1', inviter) == 15

    report = await svc.reconciliation_report()
    assert report['wallet_mismatches'] == 0
    assert report['funding_mismatches'] == 0
    assert report['referral_obligation_mismatches'] == 0


# ---------------------------------------------------------------------------
# Section 5: FC12 Refund Reversal, Debt Repayment & Unmapped XTR (R1-18.04)
# ---------------------------------------------------------------------------

@requires_pg
async def test_r118_05_fc12_refund_reversal_debt_repayment_and_unmapped_xtr(env, confirmed_credit):
    pool, cfg, svc, owner = env
    cfg = _live_cfg(cfg)
    await Pricing(pool, cfg, {}).set_ruble_rate(owner, 100, '100', '10')

    inviter = await svc.identity(101)
    await svc.accept(inviter)
    inv_code = (await svc.referral_info(inviter))['code']
    payer = await svc.identity(201, referral_code=inv_code)
    await svc.accept(payer)

    await _activate_v2(pool, owner, rate_bps=500)
    await pool.execute('UPDATE topup_settings SET minimum=1000 WHERE id=1')
    payments, gw = _make_topups(pool, cfg)

    # Inviter holds 500 own PAID tokens (MUST NEVER be debited by referral reversal!).
    await _do_topup(payments, gw, inviter, 101, 5000)

    # Payer tops up 10000 minor (1000 tokens) -> inviter receives 50 REFERRAL tokens.
    order = await _do_topup(payments, gw, payer, 201, 10000)

    # Change policy rate to 1000 bps -> later refund MUST still use original snapshot rate_bps=500!
    async with pool.acquire() as conn, conn.transaction():
        await _preview_and_publish(conn, owner, trigger_mode='TOPUP_V2', rate_bps=1000, reason='Raise rate to 10%')

    # Inviter spends 30 REFERRAL tokens and reserves 10 REFERRAL tokens (leaving 10 REFERRAL + 500 PAID available).
    spend_q = uuid4()
    resv_q = uuid4()
    async with pool.acquire() as conn, conn.transaction():
        await conn.execute("""
            INSERT INTO task_price_quotes(id,user_id,provider,model_id,operation,request,price,state,update_id)
            VALUES($1,$2,'clodex','fixture-model','images.generate','{}','{"total": "30"}','accepted',801)
        """, spend_q, inviter)
        await conn.execute("INSERT INTO task_dispatch(quote_id,state) VALUES($1,'completed')", spend_q)
        await reserve_task_tokens(conn, inviter, spend_q, 30)
    await settle_task_tokens(pool, spend_q)
    async with pool.acquire() as conn, conn.transaction():
        await conn.execute("""
            INSERT INTO task_price_quotes(id,user_id,provider,model_id,operation,request,price,state,update_id)
            VALUES($1,$2,'clodex','fixture-model','images.generate','{}','{"total": "10"}','accepted',802)
        """, resv_q, inviter)
        await conn.execute("INSERT INTO task_dispatch(quote_id,state) VALUES($1,'rejected')", resv_q)
        await reserve_task_tokens(conn, inviter, resv_q, 10)

    # Step 1: Partial refund 3000/10000 -> returned_units=300, permitted=floor(700*500/10000)=35, delta=15.
    # Available REFERRAL=10 -> debited=10, debt_added=5; PAID(500) untouched; wallet_debts=0!
    headers = {'X-MerchantId': gw.merchant, 'X-Secret': gw.secret}
    gw.states[str(order['id'])] = 'PARTIALLY_REFUNDED'
    gw.refunds[str(order['id'])] = 30.00
    await payments.callback(headers, gw.event(order['id'], 'PARTIALLY_REFUNDED', refunded_amount=30.00))

    inv_paid = await pool.fetchval("SELECT available FROM wallet_funding_lots WHERE user_id=$1 AND origin='PAID'", inviter)
    inv_ref = await pool.fetchval("SELECT coalesce(sum(available),0) FROM wallet_funding_lots WHERE user_id=$1 AND origin='REFERRAL'", inviter)
    inv_ref_debt = await pool.fetchval('SELECT coalesce((SELECT outstanding FROM referral_debt_balances WHERE user_id=$1), 0)', inviter)
    inv_pay_debt = await pool.fetchval("SELECT coalesce((SELECT amount FROM wallet_debts WHERE user_id=$1 AND mode='live'), 0)", inviter)
    assert (inv_paid, inv_ref, inv_ref_debt, inv_pay_debt) == (500, 0, 5, 0)

    # Step 2: Releasing inviter's reserved 10 REFERRAL tokens automatically repays 5 referral_debt via 054/084 trigger!
    await settle_task_tokens(pool, resv_q)
    inv_ref = await pool.fetchval("SELECT coalesce(sum(available),0) FROM wallet_funding_lots WHERE user_id=$1 AND origin='REFERRAL'", inviter)
    inv_ref_debt = await pool.fetchval('SELECT coalesce((SELECT outstanding FROM referral_debt_balances WHERE user_id=$1), 0)', inviter)
    assert (inv_ref, inv_ref_debt) == (5, 0)
    assert await pool.fetchval('SELECT count(*) FROM referral_restoration_repayments WHERE user_id=$1', inviter) == 1

    # Step 3: Cumulative partial refund 6000/10000 -> permitted=20, desired_cum=30, delta=15 -> debited=5, debt_added=10.
    gw.refunds[str(order['id'])] = 60.00
    await payments.callback(headers, gw.event(order['id'], 'PARTIALLY_REFUNDED', refunded_amount=60.00))
    assert await pool.fetchval('SELECT outstanding FROM referral_debt_balances WHERE user_id=$1', inviter) == 10

    # Step 4: Full chargeback 10000/10000 -> permitted=0, desired_cum=50, delta=20 -> debited=0, debt_added=20 (total debt=30).
    gw.states[str(order['id'])] = 'CHARGEBACKED'
    gw.refunds[str(order['id'])] = 100.00
    await payments.callback(headers, gw.event(order['id'], 'CHARGEBACKED', refunded_amount=100.00))
    assert await pool.fetchval('SELECT outstanding FROM referral_debt_balances WHERE user_id=$1', inviter) == 30
    assert await pool.fetchval('SELECT sum(delta_reversed) FROM referral_topup_reversals WHERE payment_id=$1', order['id']) == 50

    # Replay & regression guard.
    async with pool.acquire() as conn, conn.transaction():
        replay = await r118.reverse_topup_v2_on_refund(
            conn, payment_id=order['id'], cumulative_returned_minor=10000,
            original_minor=10000, refund_event_key=f"topup-refund:{order['id']}:10000",
        )
        assert replay['replay'] is True
        with pytest.raises(r118.ReconciliationRequiredError):
            await r118.reverse_topup_v2_on_refund(
                conn, payment_id=order['id'], cumulative_returned_minor=6000,
                original_minor=10000, refund_event_key='regress-event',
            )

    # Step 5: Subsequent V2 reward (1000 credits @ 1000 bps = 100) repays 30 referral_debt first!
    order2 = await _do_topup(payments, gw, payer, 201, 10000)
    assert await pool.fetchval('SELECT outstanding FROM referral_debt_balances WHERE user_id=$1', inviter) == 0
    inv_ref_after = await pool.fetchval("SELECT coalesce(sum(available),0) FROM wallet_funding_lots WHERE user_id=$1 AND origin='REFERRAL'", inviter)
    assert inv_ref_after == 70
    assert await pool.fetchval('SELECT sum(amount) FROM referral_topup_debt_repayments') == 30
    assert await pool.fetchval('SELECT sum(available) FROM wallet_funding_lots WHERE user_id=$1 AND origin=\'PAID\'', inviter) == 500

    # Step 6: Unmapped XTR refund fails closed with RECONCILIATION_REQUIRED without inventing an XTR rate.
    _, xtr_pay = await confirmed_credit(pool, cfg, payer, 500, charge='xtr-charge-1')
    async with pool.acquire() as conn, conn.transaction():
        with pytest.raises(r118.ReconciliationRequiredError) as exc_xtr:
            await r118.reverse_topup_v2_on_refund(
                conn, payment_id=order2['id'], cumulative_returned_minor=10,
                original_minor=100, refund_event_key='xtr-unmapped-1',
                currency='XTR', approved_mapping=False,
            )
        assert exc_xtr.value.code == 'REFUND_MAPPING_UNAPPROVED'

        rec_res = await payments.reconcile_generic_payment_refund(
            conn, payment_id=xtr_pay, cumulative_returned_minor=50, original_minor=100, currency='XTR',
        )
        assert rec_res['status'] == 'RECONCILIATION_REQUIRED'
        assert await conn.fetchval('SELECT status FROM payments WHERE id=$1', xtr_pay) == 'review'

    report = await svc.reconciliation_report()
    assert report['wallet_mismatches'] == 0
    assert report['funding_mismatches'] == 0
    assert report['referral_obligation_mismatches'] == 0


# ---------------------------------------------------------------------------
# Section 6: Cutoff, Concurrency, Rollback, HTTP & Telegram (R1-18.05)
# ---------------------------------------------------------------------------

@requires_pg
async def test_r118_06_cutoff_pending_invoice_concurrency_and_prospective_rollback(env, monkeypatch):
    pool, cfg, svc, owner = env
    cfg = _live_cfg(cfg)
    monkeypatch.setenv('RF02_FUNCTIONAL_TEST', 'YES')
    await Pricing(pool, cfg, {}).set_ruble_rate(owner, 100, '100', '10')

    inviter = await svc.identity(101)
    await svc.accept(inviter)
    inv_code = (await svc.referral_info(inviter))['code']
    payer = await svc.identity(201, referral_code=inv_code)
    await svc.accept(payer)

    await pool.execute('UPDATE topup_settings SET minimum=1000 WHERE id=1')
    payments, gw = _make_topups(pool, cfg)
    headers = {'X-MerchantId': gw.merchant, 'X-Secret': gw.secret}

    # 1. Pre-T0 pending invoice created while CAPTURE_V1 is active.
    pre_t0_order = await payments.quote(payer, 201, 10000, uuid4().hex[:12])
    await payments.create(payer, pre_t0_order['id'])

    # Activate TOPUP_V2 (T0).
    await _activate_v2(pool, owner, rate_bps=500)

    # Confirm pre-T0 pending invoice post-T0 -> gets TOPUP_V2 lot + V2 reward!
    assert await payments.callback(headers, gw.event(pre_t0_order['id'], 'CONFIRMED')) == 'paid'
    lot_marker = await pool.fetchval('SELECT referral_policy_marker FROM wallet_funding_lots WHERE payment_id=$1', pre_t0_order['id'])
    assert lot_marker == 'TOPUP_V2'
    assert await pool.fetchval('SELECT amount FROM referral_topup_rewards WHERE payment_id=$1', pre_t0_order['id']) == 50

    # 2. Concurrent sync() + publish_policy() rollback serialized without deadlock or split state.
    race_order = await payments.quote(payer, 201, 10000, uuid4().hex[:12])
    await payments.create(payer, race_order['id'])

    async with pool.acquire() as conn, conn.transaction():
        cur_rb = await r118.get_policy(conn)
        rb_prev = await r118.preview_policy(
            conn, owner, trigger_mode='CAPTURE_V1', rate_bps=500,
            expected_revision=cur_rb['revision'], reason='Concurrent rollback to V1',
        )

    async def do_rollback():
        async with pool.acquire() as conn, conn.transaction():
            return await r118.publish_policy(
                conn, owner, trigger_mode='CAPTURE_V1', rate_bps=500,
                expected_revision=cur_rb['revision'], reason='Concurrent rollback to V1',
                preview_id=rb_prev['preview_id'], fingerprint=rb_prev['fingerprint'],
            )

    _, rb_res = await asyncio.gather(
        payments.callback(headers, gw.event(race_order['id'], 'CONFIRMED')),
        do_rollback(),
    )
    assert rb_res['trigger_mode'] == 'CAPTURE_V1'
    assert rb_res['is_rollback'] is True
    assert rb_res['cutoff_activated_at'] is not None  # Initial cutoff timestamp stays immutable!

    race_marker = await pool.fetchval('SELECT referral_policy_marker FROM wallet_funding_lots WHERE payment_id=$1', race_order['id'])
    race_v2_reward = await pool.fetchval('SELECT amount FROM referral_topup_rewards WHERE payment_id=$1', race_order['id'])
    if race_marker == 'TOPUP_V2':
        assert race_v2_reward == 50
    else:
        assert race_marker == 'CAPTURE_V1' and race_v2_reward is None

    # 3. Prospective rollback: existing TOPUP_V2 lot (pre_t0_order) NEVER becomes capture-eligible!
    # Spend all payer tokens on a completed task; only CAPTURE_V1 lots earn V1 capture reward.
    post_rb_order = await _do_topup(payments, gw, payer, 201, 10000)
    assert await pool.fetchval('SELECT referral_policy_marker FROM wallet_funding_lots WHERE payment_id=$1', post_rb_order['id']) == 'CAPTURE_V1'
    assert await pool.fetchval('SELECT amount FROM referral_topup_rewards WHERE payment_id=$1', post_rb_order['id']) is None

    avail_total = await pool.fetchval("SELECT available FROM wallets WHERE user_id=$1 AND mode='live'", payer)
    expected_v1_eligible = await pool.fetchval(
        "SELECT coalesce(sum(available),0) FROM wallet_funding_lots WHERE user_id=$1 AND origin='PAID' AND referral_policy_marker='CAPTURE_V1'",
        payer,
    )
    q_rb = uuid4()
    async with pool.acquire() as conn, conn.transaction():
        await conn.execute("""
            INSERT INTO task_price_quotes(id,user_id,provider,model_id,operation,request,price,state,update_id)
            VALUES($1,$2,'clodex','fixture-model','images.generate','{}',$3,'accepted',901)
        """, q_rb, payer, json.dumps({'total': str(avail_total)}))
        await conn.execute("INSERT INTO task_dispatch(quote_id,state) VALUES($1,'completed')", q_rb)
        await reserve_task_tokens(conn, payer, q_rb, avail_total)
        await conn.execute("""
            INSERT INTO image_works(id,update_id,user_id,model_id,prompt,image,filename)
            VALUES($1,901,$2,'fixture-model','fixture',$3,'result.png')
        """, uuid4(), payer, b'img-rb')
    await settle_task_tokens(pool, q_rb)

    cap_row = await pool.fetchrow(
        'SELECT r.eligible_paid, r.amount FROM referral_rewards r JOIN ledger c ON c.id=r.capture_id WHERE c.task_quote_id=$1',
        q_rb,
    )
    assert cap_row['eligible_paid'] == expected_v1_eligible
    assert cap_row['amount'] == (expected_v1_eligible * 500) // 10_000


@requires_pg
async def test_r118_07_http_api89_93_api129_and_telegram_tg60_tg64(env, monkeypatch):
    pool, cfg, svc, owner = env
    cfg = _live_cfg(cfg, bot_username='')
    monkeypatch.setenv('RF02_FUNCTIONAL_TEST', 'YES')
    await Pricing(pool, cfg, {}).set_ruble_rate(owner, 100, '100', '10')

    ordinary = await svc.identity(101)
    await svc.accept(ordinary)
    ord_code = (await svc.referral_info(ordinary))['code']
    invitee = await svc.identity(201, referral_code=ord_code)
    await svc.accept(invitee)
    await sessions(pool, owner, ordinary)

    app = _make_r118_app(pool, cfg)
    async with TestClient(TestServer(app)) as client:
        # Non-admin USER forbidden on admin referral policy & audit endpoints.
        assert (await client.get('/api/v1/admin/referral-policy', headers=USER)).status == 403
        assert (await client.post('/api/v1/admin/referral-policy/preview', json={'trigger_mode': 'TOPUP_V2', 'rate_bps': 500}, headers=USER)).status == 403
        assert (await client.get('/api/v1/admin/audit?domain=referral', headers=USER)).status == 403

        # API91: initial CAPTURE_V1 rev-0.
        r_pol = await client.get('/api/v1/admin/referral-policy', headers=ADMIN)
        assert r_pol.status == 200
        pol = _unwrap(await r_pol.json())
        assert pol['trigger_mode'] == 'CAPTURE_V1' and pol['revision'] == '0' and pol['v2_activated'] is False

        # API92: explicitly synthetic preview.
        r_prev = await client.post('/api/v1/admin/referral-policy/preview', json={
            'trigger_mode': 'TOPUP_V2',
            'rate_bps': 500,
            'expected_revision': '0',
            'reason': 'Preview V2 activation',
            'approval_reference': 'OWNER-HTTP-01',
        }, headers=ADMIN)
        assert r_prev.status == 200
        prev = _unwrap(await r_prev.json())
        assert prev['is_synthetic'] is True
        assert prev['requires_initial_cutover_approval'] is True

        # API93: missing preview -> 422 PREVIEW_REQUIRED; missing cutover approval -> 403;
        # unrecorded approval_reference -> 403; stale revision -> 409; valid owner-authorized -> 200 + idempotent replay.
        r_no_prev = await client.post('/api/v1/admin/referral-policy/publish', json={
            'trigger_mode': 'TOPUP_V2', 'rate_bps': 500, 'expected_revision': '0',
            'reason': 'Missing preview', 'initial_cutover_approved': True, 'approval_reference': 'OWNER-HTTP-01',
        }, headers=ADMIN)
        assert r_no_prev.status == 422 and (await r_no_prev.json())['error']['code'] == 'PREVIEW_REQUIRED'

        r_no_app = await client.post('/api/v1/admin/referral-policy/publish', json={
            'trigger_mode': 'TOPUP_V2', 'rate_bps': 500, 'expected_revision': '0',
            'reason': 'Missing cutover approval', 'preview_id': prev['preview_id'],
            'fingerprint': prev['fingerprint'], 'approval_reference': 'OWNER-HTTP-01',
            'initial_cutover_approved': False,
        }, headers=ADMIN)
        assert r_no_app.status == 403 and (await r_no_app.json())['error']['code'] == 'CUTOFF_NOT_APPROVED'

        r_unrec = await client.post('/api/v1/admin/referral-policy/publish', json={
            'trigger_mode': 'TOPUP_V2', 'rate_bps': 500, 'expected_revision': '0',
            'reason': 'Unrecorded owner auth', 'preview_id': prev['preview_id'],
            'fingerprint': prev['fingerprint'], 'approval_reference': 'OWNER-HTTP-01',
            'initial_cutover_approved': True,
        }, headers=ADMIN)
        assert r_unrec.status == 403 and (await r_unrec.json())['error']['code'] == 'CUTOFF_NOT_APPROVED'

        r_stale = await client.post('/api/v1/admin/referral-policy/publish', json={
            'trigger_mode': 'TOPUP_V2', 'rate_bps': 500, 'expected_revision': '99',
            'reason': 'Stale rev', 'preview_id': prev['preview_id'], 'fingerprint': prev['fingerprint'],
            'initial_cutover_approved': True, 'approval_reference': 'OWNER-HTTP-01',
        }, headers=ADMIN)
        assert r_stale.status == 409

        async with pool.acquire() as conn, conn.transaction():
            await r118.record_owner_v2_authorization(
                conn, owner, approval_reference='OWNER-HTTP-01',
                reason='Isolated HTTP test owner authorization',
                scope='isolated_synthetic_test', approved_rate_bps=500,
            )

        op_key = str(uuid4())
        pub_body = {
            'trigger_mode': 'TOPUP_V2',
            'rate_bps': 500,
            'expected_revision': '0',
            'reason': 'Approved V2 cutover',
            'preview_id': prev['preview_id'],
            'fingerprint': prev['fingerprint'],
            'approval_reference': 'OWNER-HTTP-01',
            'initial_cutover_approved': True,
        }
        r_pub = await client.post('/api/v1/admin/referral-policy/publish', json=pub_body, headers=ADMIN | {'Idempotency-Key': op_key})
        assert r_pub.status == 200
        pub = _unwrap(await r_pub.json())
        assert pub['revision'] == '1' and pub['trigger_mode'] == 'TOPUP_V2' and pub['v2_activated'] is True

        # Idempotent replay vs conflict.
        r_replay = await client.post('/api/v1/admin/referral-policy/publish', json=pub_body, headers=ADMIN | {'Idempotency-Key': op_key})
        assert r_replay.status == 200 and _unwrap(await r_replay.json()) == pub
        r_conflict = await client.post('/api/v1/admin/referral-policy/publish', json={**pub_body, 'reason': 'Mutated'}, headers=ADMIN | {'Idempotency-Key': op_key})
        assert r_conflict.status == 409

        # Generate a V2 top-up reward so API89/90 and API129 have live V2 history.
        payments, gw = _make_topups(pool, cfg)
        await _do_topup(payments, gw, invitee, 201, 10000)

        # Prospective rollback via API93 MUST also require preview_id + fingerprint!
        r_rb_no_prev = await client.post('/api/v1/admin/referral-policy/publish', json={
            'trigger_mode': 'CAPTURE_V1', 'rate_bps': 500, 'expected_revision': '1',
            'reason': 'Rollback without preview', 'is_rollback': True,
        }, headers=ADMIN | {'Idempotency-Key': str(uuid4())})
        assert r_rb_no_prev.status == 422 and (await r_rb_no_prev.json())['error']['code'] == 'PREVIEW_REQUIRED'

        r_rb_prev = await client.post('/api/v1/admin/referral-policy/preview', json={
            'trigger_mode': 'CAPTURE_V1', 'rate_bps': 500, 'expected_revision': '1',
            'reason': 'Rollback via API93', 'is_rollback': True,
        }, headers=ADMIN)
        assert r_rb_prev.status == 200
        rb_prev = _unwrap(await r_rb_prev.json())

        r_rb = await client.post('/api/v1/admin/referral-policy/publish', json={
            'trigger_mode': 'CAPTURE_V1', 'rate_bps': 500, 'expected_revision': '1',
            'reason': 'Rollback via API93', 'is_rollback': True,
            'preview_id': rb_prev['preview_id'], 'fingerprint': rb_prev['fingerprint'],
        }, headers=ADMIN | {'Idempotency-Key': str(uuid4())})
        assert r_rb.status == 200 and _unwrap(await r_rb.json())['is_rollback'] is True

        # API129: invalid domain -> 422; domain=referral -> SafeAuditValue + pagination; other allowlisted domains -> 200.
        assert (await client.get('/api/v1/admin/audit?domain=sql_raw', headers=ADMIN)).status == 422
        r_aud1 = await client.get('/api/v1/admin/audit?domain=referral&limit=2', headers=ADMIN)
        assert r_aud1.status == 200
        aud1 = _unwrap(await r_aud1.json())
        assert aud1['domain'] == 'referral' and len(aud1['items']) == 2 and aud1['next_cursor'] is not None
        assert all(item['after']['domain'] == 'referral' for item in aud1['items'] if item['after'])
        r_aud2 = await client.get(f"/api/v1/admin/audit?domain=referral&limit=2&cursor={aud1['next_cursor']}", headers=ADMIN)
        assert r_aud2.status == 200 and len(_unwrap(await r_aud2.json())['items']) >= 1
        for dom in ('admins', 'admission', 'gateways', 'presets', 'manual_credit'):
            assert (await client.get(f'/api/v1/admin/audit?domain={dom}', headers=ADMIN)).status == 200

        # API89: legacy non-R1 preserves exact 2 keys; R1 returns policy metadata and no fake link when bot_username is empty.
        r_legacy = await client.get('/api/v1/referral', headers={k: v for k, v in USER.items() if k != 'X-Contract-Version'})
        assert r_legacy.status == 200 and await r_legacy.json() == {'code': ord_code, 'has_referrer': False}

        r_api89 = await client.get('/api/v1/referral', headers=USER)
        assert r_api89.status == 200
        info89 = _unwrap(await r_api89.json())
        assert info89['trigger_mode'] == 'CAPTURE_V1'
        assert info89['policy_revision'] == 2
        assert info89['total_earned_v2'] == '50'
        assert info89['available_referral'] == '50'
        assert info89['referral_debt'] == '0'
        assert 'link' not in info89 and info89['invite_url'] is None

        # API90: unified history + cursor pagination.
        r_api90 = await client.get('/api/v1/referral/finances?limit=5', headers=USER)
        assert r_api90.status == 200
        fin90 = _unwrap(await r_api90.json())
        assert fin90['total_earned_v2'] == '50' and fin90['referral_debt'] == '0'
        assert len(fin90['items']) == 1 and fin90['items'][0]['trigger_mode'] == 'TOPUP_V2'

    # TG60-TG64 live DB read-model integration (absent vs configured bot_username).
    info_no_bot = await own_referral_info(svc, ordinary)
    fin_no_bot = await own_finances(svc, ordinary, limit=5)
    link_txt, _ = telegram_referral_link(info_no_bot, cfg.bot_username)
    assert 'Ссылка недоступна' in link_txt and 'https://t.me/' not in link_txt
    stats_txt, _ = telegram_referral_stats(info_no_bot)
    assert 'Начислено: 50' in stats_txt and 'Долг по корректировкам: 0' in stats_txt
    hist_txt, _ = telegram_referral_history(fin_no_bot)
    assert 'TOPUP_V2' in hist_txt and '+50' in hist_txt

    svc_with_bot = Service(pool, replace(cfg, bot_username='FlowBridge_bot'))
    info_bot = await own_referral_info(svc_with_bot, ordinary)
    assert info_bot['link'] == f'https://t.me/FlowBridge_bot?start=ref_{ord_code}'


# ---------------------------------------------------------------------------
# Section 7: DUAL-WAVE-03-CORRECTION-R1 (DW03-B01 .. DW03-B04)
# ---------------------------------------------------------------------------

@requires_pg
async def test_r118_08_dw03_b01_zero_delta_cumulative_reversal_boundary_and_regression(env):
    pool, cfg, svc, owner = env
    cfg = _live_cfg(cfg)
    await Pricing(pool, cfg, {}).set_ruble_rate(owner, 100, '100', '10')

    inviter = await svc.identity(101)
    await svc.accept(inviter)
    inv_code = (await svc.referral_info(inviter))['code']
    payer = await svc.identity(201, referral_code=inv_code)
    await svc.accept(payer)

    await _activate_v2(pool, owner, rate_bps=500, approval_ref='DW03-B01-AUTH')
    await pool.execute('UPDATE topup_settings SET minimum=1000 WHERE id=1')
    payments, gw = _make_topups(pool, cfg)

    # 10100 kopecks = 1010 credits @ 500 bps -> floor(1010*500/10000) = 50 reward.
    order = await _do_topup(payments, gw, payer, 201, 10100)
    assert await pool.fetchval('SELECT amount FROM referral_topup_rewards WHERE payment_id=$1', order['id']) == 50
    ledger_before = await pool.fetchval("SELECT count(*) FROM ledger WHERE user_id=$1 AND kind='referral_reversal'", inviter)
    assert ledger_before == 0

    # Step 1: First small refund 50/10100 -> returned_units=5, permitted=floor(1005*500/10000)=50 -> delta=0!
    # MUST persist immutable boundary row with delta_reversed=0, debited=0, debt_added=0, ledger_id=NULL and ZERO ledger rows.
    async with pool.acquire() as conn, conn.transaction():
        r0 = await r118.reverse_topup_v2_on_refund(
            conn, payment_id=order['id'], cumulative_returned_minor=50,
            original_minor=10100, refund_event_key='b01-zero-1',
        )
        assert r0['reversed'] is False
        assert r0['zero_delta'] is True
        assert r0['boundary_recorded'] is True
        assert r0['replay'] is False
        assert r0['delta_reversed'] == 0 and r0['debited'] == 0 and r0['debt_added'] == 0
        assert r0['ledger_id'] is None and r0['cumulative_reversed'] == 0

        # Exact replay of zero-delta boundary succeeds cleanly.
        r0_rep = await r118.reverse_topup_v2_on_refund(
            conn, payment_id=order['id'], cumulative_returned_minor=50,
            original_minor=10100, refund_event_key='b01-zero-1',
        )
        assert r0_rep['replay'] is True and r0_rep['zero_delta'] is True and r0_rep['reversed'] is False

        # Subsequent lower cumulative refund (< 50) MUST fail closed with REFUND_REGRESSION!
        with pytest.raises(r118.ReconciliationRequiredError) as exc_reg1:
            await r118.reverse_topup_v2_on_refund(
                conn, payment_id=order['id'], cumulative_returned_minor=30,
                original_minor=10100, refund_event_key='b01-regress-1',
            )
        assert exc_reg1.value.code == 'REFUND_REGRESSION'

        # Step 2: Second zero-delta increment 100/10100 (returned_units=10, permitted=50, delta=0).
        r1 = await r118.reverse_topup_v2_on_refund(
            conn, payment_id=order['id'], cumulative_returned_minor=100,
            original_minor=10100, refund_event_key='b01-zero-2',
        )
        assert r1['zero_delta'] is True and r1['boundary_recorded'] is True and r1['delta_reversed'] == 0

        # Step 3: Non-zero increment 200/10100 (returned_units=20, permitted=49, delta=1, debited=1).
        r2 = await r118.reverse_topup_v2_on_refund(
            conn, payment_id=order['id'], cumulative_returned_minor=200,
            original_minor=10100, refund_event_key='b01-nonzero-3',
        )
        assert r2['reversed'] is True and r2['zero_delta'] is False and r2['delta_reversed'] == 1 and r2['debited'] == 1
        assert r2['ledger_id'] is not None

        # Step 4: Subsequent zero-delta increment after non-zero (250/10100 -> returned_units=25, permitted=49, delta=0).
        r3 = await r118.reverse_topup_v2_on_refund(
            conn, payment_id=order['id'], cumulative_returned_minor=250,
            original_minor=10100, refund_event_key='b01-zero-4',
        )
        assert r3['reversed'] is False and r3['zero_delta'] is True and r3['boundary_recorded'] is True
        assert r3['cumulative_reversed'] == 1 and r3['delta_reversed'] == 0 and r3['ledger_id'] is None

        # Regression below recorded boundary 250 (e.g. 220) fails closed.
        with pytest.raises(r118.ReconciliationRequiredError) as exc_reg2:
            await r118.reverse_topup_v2_on_refund(
                conn, payment_id=order['id'], cumulative_returned_minor=220,
                original_minor=10100, refund_event_key='b01-regress-2',
            )
        assert exc_reg2.value.code == 'REFUND_REGRESSION'

    assert await pool.fetchval('SELECT count(*) FROM referral_topup_reversals WHERE payment_id=$1', order['id']) == 4
    assert await pool.fetchval("SELECT count(*) FROM ledger WHERE user_id=$1 AND kind='referral_reversal'", inviter) == 1

    # User financial history MUST omit zero-delta boundary records (only 1 non-zero reversal + 1 reward = 2 rows).
    fin = await own_finances(svc, inviter, limit=20)
    rev_items = [item for item in fin['items'] if item['kind'] == 'referral_reversal']
    assert len(rev_items) == 1 and rev_items[0]['amount'] == '-1'

    report = await svc.reconciliation_report()
    assert report['wallet_mismatches'] == 0
    assert report['funding_mismatches'] == 0
    assert report['referral_obligation_mismatches'] == 0
    assert report['r118_referral_v2_mismatches'] == 0


@requires_pg
async def test_r118_09_dw03_b02_owner_authorized_durable_t0_and_db_guards(env):
    from elevenbot.admin_authority import mutate_admin
    pool, cfg, svc, owner = env
    cfg = _live_cfg(cfg)

    # Create a regular active ADMIN (protected_owner=False).
    regular_admin = await svc.identity(101)
    await svc.accept(regular_admin)
    async with pool.acquire() as conn, conn.transaction():
        await mutate_admin(
            conn, actor=owner, telegram_id=101, enabled=True,
            expected_revision=0, operation_id=uuid4(), reason='Grant regular admin for DW03-B02',
        )

    # 1. Fresh DB starts with EMPTY referral_v2_owner_authorizations and rev-0 CAPTURE_V1.
    assert await pool.fetchval('SELECT count(*) FROM referral_v2_owner_authorizations') == 0

    # 2. Regular ADMIN cannot record owner authorization (403 OWNER_AUTHORIZATION_REQUIRED).
    async with pool.acquire() as conn, conn.transaction():
        with pytest.raises(r118.ReferralPolicyError) as exc_reg_auth:
            await r118.record_owner_v2_authorization(
                conn, regular_admin, approval_reference='REG-ADMIN-ATTEMPT',
                reason='Non-owner cannot authorize T0', scope='isolated_synthetic_test',
            )
        assert exc_reg_auth.value.code == 'OWNER_AUTHORIZATION_REQUIRED' and exc_reg_auth.value.status == 403

    # 3. Direct SQL bypass attempts into referral_policy_versions without owner auth MUST fail at DB trigger!
    with pytest.raises(asyncpg.PostgresError):
        await pool.execute("""
            INSERT INTO referral_policy_versions(
                id, revision, trigger_mode, rate_bps, min_eligible_units,
                approval_reference, reason, actor_user_id, is_initial_v2_cutover, is_rollback)
            VALUES($1, 1, 'TOPUP_V2', 500, 1, 'FAKE-DIRECT-SQL', 'Bypass T0', $2, true, false)
        """, uuid4(), owner)
    with pytest.raises(asyncpg.PostgresError):
        await pool.execute("""
            INSERT INTO referral_policy_versions(
                id, revision, trigger_mode, rate_bps, min_eligible_units,
                approval_reference, reason, actor_user_id, is_initial_v2_cutover, is_rollback)
            VALUES($1, 1, 'TOPUP_V2', 500, 1, NULL, 'Bypass T0 flag=false', $2, false, false)
        """, uuid4(), owner)

    # 4. Owner records an authorization scoped to rate_bps=500.
    async with pool.acquire() as conn, conn.transaction():
        auth1 = await r118.record_owner_v2_authorization(
            conn, owner, approval_reference='OWNER-T0-REVOKABLE',
            reason='Owner auth to test revocation and non-owner denial',
            scope='isolated_synthetic_test', approved_rate_bps=500,
        )
        assert auth1['approval_reference'] == 'OWNER-T0-REVOKABLE'

    # Regular ADMIN still CANNOT publish initial T0 even with a valid owner approval_reference!
    async with pool.acquire() as conn, conn.transaction():
        reg_prev = await r118.preview_policy(
            conn, regular_admin, trigger_mode='TOPUP_V2', rate_bps=500,
            expected_revision=0, reason='Regular admin T0 publish attempt',
            approval_reference='OWNER-T0-REVOKABLE',
        )
        with pytest.raises(r118.ReferralPolicyError) as exc_reg_pub:
            await r118.publish_policy(
                conn, regular_admin, trigger_mode='TOPUP_V2', rate_bps=500,
                expected_revision=0, reason='Regular admin T0 publish attempt',
                preview_id=reg_prev['preview_id'], fingerprint=reg_prev['fingerprint'],
                approval_reference='OWNER-T0-REVOKABLE', initial_cutover_approved=True,
            )
        assert exc_reg_pub.value.code == 'OWNER_AUTHORIZATION_REQUIRED'

    # Rate mismatch against approved_rate_bps=500 rejected with CUTOFF_NOT_APPROVED.
    async with pool.acquire() as conn, conn.transaction():
        rate_prev = await r118.preview_policy(
            conn, owner, trigger_mode='TOPUP_V2', rate_bps=600,
            expected_revision=0, reason='Wrong rate for approved auth',
            approval_reference='OWNER-T0-REVOKABLE',
        )
        with pytest.raises(r118.ReferralPolicyError) as exc_rate:
            await r118.publish_policy(
                conn, owner, trigger_mode='TOPUP_V2', rate_bps=600,
                expected_revision=0, reason='Wrong rate for approved auth',
                preview_id=rate_prev['preview_id'], fingerprint=rate_prev['fingerprint'],
                approval_reference='OWNER-T0-REVOKABLE', initial_cutover_approved=True,
            )
        assert exc_rate.value.code == 'CUTOFF_NOT_APPROVED'

    # Revoking authorization prevents publish; DELETE and content UPDATE blocked by DB trigger.
    async with pool.acquire() as conn, conn.transaction():
        revoked = await r118.revoke_owner_v2_authorization(conn, owner, approval_reference='OWNER-T0-REVOKABLE')
        assert revoked['revoked_at'] is not None
        prev_rev = await r118.preview_policy(
            conn, owner, trigger_mode='TOPUP_V2', rate_bps=500,
            expected_revision=0, reason='Publish with revoked auth',
            approval_reference='OWNER-T0-REVOKABLE',
        )
        with pytest.raises(r118.ReferralPolicyError) as exc_rev:
            await r118.publish_policy(
                conn, owner, trigger_mode='TOPUP_V2', rate_bps=500,
                expected_revision=0, reason='Publish with revoked auth',
                preview_id=prev_rev['preview_id'], fingerprint=prev_rev['fingerprint'],
                approval_reference='OWNER-T0-REVOKABLE', initial_cutover_approved=True,
            )
        assert exc_rev.value.code == 'CUTOFF_NOT_APPROVED'

    with pytest.raises(asyncpg.PostgresError):
        await pool.execute("DELETE FROM referral_v2_owner_authorizations WHERE approval_reference='OWNER-T0-REVOKABLE'")
    with pytest.raises(asyncpg.PostgresError):
        await pool.execute("UPDATE referral_v2_owner_authorizations SET approved_rate_bps=999 WHERE approval_reference='OWNER-T0-REVOKABLE'")

    # Expired authorization rejected cleanly.
    async with pool.acquire() as conn, conn.transaction():
        await r118.record_owner_v2_authorization(
            conn, owner, approval_reference='OWNER-T0-EXPIRED',
            reason='Short TTL auth', scope='isolated_synthetic_test', ttl_seconds=1,
        )
    await asyncio.sleep(1.1)
    async with pool.acquire() as conn, conn.transaction():
        prev_exp = await r118.preview_policy(
            conn, owner, trigger_mode='TOPUP_V2', rate_bps=500,
            expected_revision=0, reason='Publish with expired auth',
            approval_reference='OWNER-T0-EXPIRED',
        )
        with pytest.raises(r118.ReferralPolicyError) as exc_exp:
            await r118.publish_policy(
                conn, owner, trigger_mode='TOPUP_V2', rate_bps=500,
                expected_revision=0, reason='Publish with expired auth',
                preview_id=prev_exp['preview_id'], fingerprint=prev_exp['fingerprint'],
                approval_reference='OWNER-T0-EXPIRED', initial_cutover_approved=True,
            )
        assert exc_exp.value.code == 'CUTOFF_NOT_APPROVED'

    # Valid fresh owner authorization succeeds and atomically records consumed_version_id.
    pub = await _activate_v2(pool, owner, rate_bps=500, approval_ref='OWNER-T0-VALID-FINAL', reason='Authorized T0')
    assert pub['v2_activated'] is True and pub['revision'] == '1'
    consumed_ver = await pool.fetchval(
        "SELECT consumed_version_id FROM referral_v2_owner_authorizations WHERE approval_reference='OWNER-T0-VALID-FINAL'"
    )
    assert str(consumed_ver) == pub['version_id']


@requires_pg
async def test_r118_10_dw03_b03_mandatory_preview_and_publish_binding(env):
    from elevenbot.admin_authority import mutate_admin
    pool, cfg, svc, owner = env
    cfg = _live_cfg(cfg)

    other_admin = await svc.identity(101)
    await svc.accept(other_admin)
    async with pool.acquire() as conn, conn.transaction():
        await mutate_admin(
            conn, actor=owner, telegram_id=101, enabled=True,
            expected_revision=0, operation_id=uuid4(), reason='Second admin for preview binding test',
        )
        await r118.record_owner_v2_authorization(
            conn, owner, approval_reference='B03-AUTH-01',
            reason='Auth for preview binding', scope='isolated_synthetic_test',
        )

    async with pool.acquire() as conn, conn.transaction():
        # Missing preview_id or missing fingerprint -> 422 PREVIEW_REQUIRED.
        with pytest.raises(r118.ReferralPolicyError) as exc_m1:
            await r118.publish_policy(
                conn, owner, trigger_mode='TOPUP_V2', rate_bps=500,
                expected_revision=0, reason='No preview id',
                preview_id=None, fingerprint='abc',
                approval_reference='B03-AUTH-01', initial_cutover_approved=True,
            )
        assert exc_m1.value.code == 'PREVIEW_REQUIRED' and exc_m1.value.status == 422

        with pytest.raises(r118.ReferralPolicyError) as exc_m2:
            await r118.publish_policy(
                conn, owner, trigger_mode='TOPUP_V2', rate_bps=500,
                expected_revision=0, reason='No fingerprint',
                preview_id=uuid4(), fingerprint='',
                approval_reference='B03-AUTH-01', initial_cutover_approved=True,
            )
        assert exc_m2.value.code == 'PREVIEW_REQUIRED' and exc_m2.value.status == 422

        # Invalid basis or tampered exclude_sources rejected with 422 INVALID_INPUT.
        with pytest.raises(r118.ReferralPolicyError) as exc_basis:
            await r118.preview_policy(
                conn, owner, trigger_mode='TOPUP_V2', rate_bps=500,
                expected_revision=0, reason='Wrong basis',
                basis_kind='confirmed_paid_capture',
            )
        assert exc_basis.value.code == 'INVALID_INPUT'

        with pytest.raises(r118.ReferralPolicyError) as exc_excl:
            await r118.preview_policy(
                conn, owner, trigger_mode='TOPUP_V2', rate_bps=500,
                expected_revision=0, reason='Dropped exclusions',
                exclude_sources=['test'],
            )
        assert exc_excl.value.code == 'INVALID_INPUT'

        # Create valid preview by owner for TOPUP_V2 @ 500 bps with approval_reference='B03-AUTH-01'.
        prev = await r118.preview_policy(
            conn, owner, trigger_mode='TOPUP_V2', rate_bps=500,
            expected_revision=0, reason='Valid preview',
            approval_reference='B03-AUTH-01',
            basis_kind='confirmed_purchased_units',
            exclude_sources=list(r118.EXCLUDED_SOURCES_DISPLAY),
        )
        assert prev['basis'] == 'confirmed_purchased_units'

        # Tampered rate_bps, min_eligible_units, approval_reference, or actor -> 409 PREVIEW_STALE!
        for bad_kwargs in (
            {'rate_bps': 600, 'approval_reference': 'B03-AUTH-01'},
            {'rate_bps': 500, 'min_eligible_units': 10, 'approval_reference': 'B03-AUTH-01'},
            {'rate_bps': 500, 'approval_reference': 'B03-AUTH-OTHER'},
        ):
            with pytest.raises(r118.ReferralPolicyError) as exc_tamp:
                await r118.publish_policy(
                    conn, owner, trigger_mode='TOPUP_V2', expected_revision=0,
                    reason='Tampered publish',
                    preview_id=prev['preview_id'], fingerprint=prev['fingerprint'],
                    initial_cutover_approved=True, **bad_kwargs,
                )
            assert exc_tamp.value.code == 'PREVIEW_STALE'

        with pytest.raises(r118.ReferralPolicyError) as exc_actor:
            await r118.publish_policy(
                conn, other_admin, trigger_mode='TOPUP_V2', rate_bps=500,
                expected_revision=0, reason='Different actor using owner preview',
                preview_id=prev['preview_id'], fingerprint=prev['fingerprint'],
                approval_reference='B03-AUTH-01', initial_cutover_approved=True,
            )
        assert exc_actor.value.code == 'PREVIEW_STALE'

        # Matching preview succeeds.
        pub1 = await r118.publish_policy(
            conn, owner, trigger_mode='TOPUP_V2', rate_bps=500,
            expected_revision=0, reason='Valid publish',
            preview_id=prev['preview_id'], fingerprint=prev['fingerprint'],
            approval_reference='B03-AUTH-01', initial_cutover_approved=True,
        )
        assert pub1['revision'] == '1'

        # Rollback without preview -> 422 PREVIEW_REQUIRED; rollback with valid preview -> succeeds.
        with pytest.raises(r118.ReferralPolicyError) as exc_rb_req:
            await r118.publish_policy(
                conn, owner, trigger_mode='CAPTURE_V1', rate_bps=500,
                expected_revision=1, reason='Rollback missing preview',
            )
        assert exc_rb_req.value.code == 'PREVIEW_REQUIRED'

        rb = await _preview_and_publish(conn, owner, trigger_mode='CAPTURE_V1', rate_bps=500, reason='Bound rollback')
        assert rb['is_rollback'] is True and rb['revision'] == '2'


@requires_pg
async def test_r118_11_dw03_b04_economic_replay_identity_conflicts(env):
    pool, cfg, svc, owner = env
    cfg = _live_cfg(cfg)
    await Pricing(pool, cfg, {}).set_ruble_rate(owner, 100, '100', '10')

    inviter = await svc.identity(101)
    await svc.accept(inviter)
    inv_code = (await svc.referral_info(inviter))['code']
    payer = await svc.identity(201, referral_code=inv_code)
    await svc.accept(payer)
    other_user = await svc.identity(202)
    await svc.accept(other_user)

    await _activate_v2(pool, owner, rate_bps=500, approval_ref='DW03-B04-AUTH')
    await pool.execute('UPDATE topup_settings SET minimum=1000 WHERE id=1')
    payments, gw = _make_topups(pool, cfg)

    ord1 = await _do_topup(payments, gw, payer, 201, 10000)
    ord2 = await _do_topup(payments, gw, payer, 201, 10000)
    rw1 = await pool.fetchrow('SELECT * FROM referral_topup_rewards WHERE payment_id=$1', ord1['id'])
    rw2 = await pool.fetchrow('SELECT * FROM referral_topup_rewards WHERE payment_id=$1', ord2['id'])
    assert rw1['source_kind'] == 'paid_topup' and rw1['wallet_mode'] == 'live'

    # Change active policy rate -> exact replay MUST still return original 500 bps snapshot!
    async with pool.acquire() as conn, conn.transaction():
        await _preview_and_publish(conn, owner, trigger_mode='TOPUP_V2', rate_bps=1000, reason='Change rate before replay')

    async with pool.acquire() as conn, conn.transaction():
        exact = await r118.grant_topup_v2_reward(
            conn,
            credit_ledger_id=rw1['credit_ledger_id'],
            payment_id=rw1['payment_id'],
            payer_user_id=rw1['payer_user_id'],
            basis_units=int(rw1['basis_units']),
            source_kind='paid_topup',
            wallet_mode='live',
        )
        assert exact['replay'] is True and exact['rate_bps'] == 500 and exact['reward_amount'] == 50

        # ANY mismatch in payment_id, credit_ledger_id, payer_user_id, source_kind (even ineligible!),
        # basis_units, or wallet_mode MUST fail closed with 409 REPLAY_IDENTITY_CONFLICT!
        bad_grant_cases = [
            {'payment_id': uuid4()},
            {'credit_ledger_id': uuid4()},
            {'payment_id': rw1['payment_id'], 'credit_ledger_id': rw2['credit_ledger_id']},
            {'payer_user_id': other_user},
            {'basis_units': int(rw1['basis_units']) + 1},
            {'source_kind': 'stars_topup'},
            {'source_kind': 'manual'},
            {'wallet_mode': 'demo'},
        ]
        base_grant = {
            'credit_ledger_id': rw1['credit_ledger_id'],
            'payment_id': rw1['payment_id'],
            'payer_user_id': rw1['payer_user_id'],
            'basis_units': int(rw1['basis_units']),
            'source_kind': 'paid_topup',
            'wallet_mode': 'live',
        }
        for override in bad_grant_cases:
            with pytest.raises(r118.ReconciliationRequiredError) as exc_g:
                await r118.grant_topup_v2_reward(conn, **(base_grant | override))
            assert exc_g.value.code == 'REPLAY_IDENTITY_CONFLICT' and exc_g.value.status == 409

    assert await pool.fetchval('SELECT count(*) FROM referral_topup_rewards') == 2

    # Refund reversal replay identity checks.
    async with pool.acquire() as conn, conn.transaction():
        rev1 = await r118.reverse_topup_v2_on_refund(
            conn, payment_id=ord1['id'], cumulative_returned_minor=3000,
            original_minor=10000, refund_event_key='b04-rev-1',
            currency='RUB', approved_mapping=False,
        )
        assert rev1['reversed'] is True and rev1['delta_reversed'] == 15

        rev1_rep = await r118.reverse_topup_v2_on_refund(
            conn, payment_id=ord1['id'], cumulative_returned_minor=3000,
            original_minor=10000, refund_event_key='b04-rev-1',
            currency='RUB', approved_mapping=False,
        )
        assert rev1_rep['replay'] is True and rev1_rep['delta_reversed'] == 15

        base_rev = {
            'payment_id': ord1['id'],
            'cumulative_returned_minor': 3000,
            'original_minor': 10000,
            'refund_event_key': 'b04-rev-1',
            'currency': 'RUB',
            'approved_mapping': False,
        }
        for override in (
            {'payment_id': ord2['id']},
            {'cumulative_returned_minor': 4000},
            {'original_minor': 20000},
            {'currency': 'XTR'},
            {'approved_mapping': True},
        ):
            with pytest.raises(r118.ReconciliationRequiredError) as exc_r:
                await r118.reverse_topup_v2_on_refund(conn, **(base_rev | override))
            assert exc_r.value.code == 'REPLAY_IDENTITY_CONFLICT' and exc_r.value.status == 409

    report = await svc.reconciliation_report()
    assert report['wallet_mismatches'] == 0
    assert report['funding_mismatches'] == 0
    assert report['referral_obligation_mismatches'] == 0
    assert report['r118_referral_v2_mismatches'] == 0
