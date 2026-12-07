"""DUAL-WAVE-05 Track 0 pre-deploy gates on disposable PostgreSQL:

1. DW05-LOCK-ORDER-01: canonical lock ordering concurrency test combining
   R1-20 confirm_manual_credit with R1-18/task_wallet settlement fences
   (settle_task_tokens, lock_credit_settlement_boundary,
   lock_referral_policy_for_publish), verifying 0 deadlocks and clean
   read_report(conn, 100).
2. 085 -> 086 Migration Compatibility, Fail-Closed Defaults & Least-Privilege ACL:
   verifying rev-0 CAPTURE_V1 inactive TOPUP_V2, rev-0 suppress-all admin
   notification routes (preserving user_direct authority), empty approved test
   targets, 12 new tables from 085/086, and zero DELETE / least-privilege grants
   for elevenbot_app.
"""
from __future__ import annotations

import asyncio
from dataclasses import replace
import os
from uuid import uuid4

import pytest

from elevenbot import r118_referrals as r118
from elevenbot import r120_manual_credit as r120
from elevenbot import r123_notifications as r123
from elevenbot.core import Service
from elevenbot.pricing import Pricing
from elevenbot.reconciliation import read_report
from elevenbot.referrals import _ensure_code as ensure_ref_code, attribute_new_user
from elevenbot.task_wallet import lock_task_settlement_fence, reserve_task_tokens, settle_task_tokens


_HAS_DISPOSABLE_PG = (
    os.environ.get('DISPOSABLE_POSTGRES_CONFIRM') == 'YES'
    and 'TEST' in os.environ.get('TEST_DATABASE_URL', '').upper()
)
requires_pg = pytest.mark.skipif(not _HAS_DISPOSABLE_PG, reason='Disposable PostgreSQL not configured')

_085_TABLES = (
    'domain_events',
    'notification_route_heads',
    'notification_route_versions',
    'notification_approved_test_targets',
    'notification_outbox',
    'notification_delivery_attempts',
    'notification_delivery_evidence',
    'notification_admin_operations',
    'notification_admin_audit',
)

_086_TABLES = (
    'r120_observed_usernames',
    'manual_credit_previews',
    'manual_credit_receipts',
)


@requires_pg
async def test_dw05_lock_order_01_manual_credit_concurrent_with_settlement_fences(funded_env, monkeypatch):
    """Verify confirm_manual_credit deadlocks=0 under true concurrency with
    settle_task_tokens, lock_credit_settlement_boundary, and lock_referral_policy_for_publish.
    """
    pool, cfg, svc, owner = funded_env
    monkeypatch.setenv('RF02_FUNCTIONAL_TEST', 'YES')
    await Pricing(pool, cfg, {}).set_ruble_rate(owner, 100, '100', '10')

    payer = await svc.identity(501)
    await svc.accept(payer)
    promo_user = await svc.identity(502)
    await svc.accept(promo_user)
    async with pool.acquire() as conn, conn.transaction():
        owner_code = await ensure_ref_code(conn, owner)
        await attribute_new_user(conn, payer, owner_code)
        await attribute_new_user(conn, promo_user, owner_code)

    pay_id = uuid4()
    await pool.execute(
        """INSERT INTO payments(id, user_id, amount, credits, currency, tariff, status)
           VALUES($1, $2, 100, 10000, 'XTR', 'fixture', 'pending')""",
        pay_id, payer,
    )
    assert await Service(pool, replace(cfg, mode='clodex')).payment(payer, pay_id, 100, 'XTR', f'dw05-lock-{uuid4()}')

    for round_idx in range(4):
        q_stl = uuid4()
        update_id = -950000 - round_idx * 10
        async with pool.acquire() as conn, conn.transaction():
            await lock_task_settlement_fence(conn, user_id=payer)
            await conn.execute(
                """INSERT INTO task_price_quotes(
                       id, user_id, provider, model_id, operation, request, price,
                       state, expires_at, accepted_at, update_id)
                   VALUES($1, $2, 'clodex', 'fixture/dw05', 'images.generate',
                          '{}'::jsonb, '{"total":"25"}'::jsonb, 'accepted',
                          now()+interval '1 hour', now(), $3)""",
                q_stl, payer, update_id,
            )
            await conn.execute('INSERT INTO task_dispatch(quote_id, state, recovery_notice) VALUES($1, $2, false)', q_stl, 'completed')
            await conn.execute(
                """INSERT INTO image_works(id, update_id, user_id, model_id, prompt, image, filename)
                   VALUES($1, $2, $3, 'fixture/dw05', 'dw05 lock order', $4, 'test.png')""",
                uuid4(), update_id, payer, b'\x89PNG\r\n\x1a\n',
            )
            await reserve_task_tokens(conn, payer, q_stl, 25)

        cur_rev = await pool.fetchval('SELECT count(*)::bigint FROM ledger WHERE user_id=$1', promo_user)
        async with pool.acquire() as conn, conn.transaction():
            prev = await r120.preview_manual_credit(
                conn,
                owner,
                target_user_id=promo_user,
                target_telegram_id=502,
                selector_kind='telegram_id',
                selector_value='502',
                mode='live',
                amount=100,
                unit='darkflow_token',
                reason=f'DW05 lock order check round {round_idx}',
                expected_revision=cur_rev,
            )

        async def do_manual_credit(p=prev, exp_rev=cur_rev):
            async with pool.acquire() as conn, conn.transaction():
                return await r120.confirm_manual_credit(
                    conn,
                    owner,
                    expected_revision=exp_rev,
                    preview_id=p['preview_id'],
                    fingerprint=p['fingerprint'],
                    request_id=uuid4(),
                )

        async def do_credit_boundary():
            async with pool.acquire() as conn, conn.transaction():
                await r118.lock_credit_settlement_boundary(conn, payer, mode='live')
                await asyncio.sleep(0.01)

        async def do_policy_lock(r_idx=round_idx):
            async with pool.acquire() as conn, conn.transaction():
                await r118.lock_referral_policy_for_publish(conn)
                await asyncio.sleep(0.005)
                if r_idx == 0:
                    p_pol = await r118.preview_policy(
                        conn, owner, trigger_mode='CAPTURE_V1', rate_bps=500, expected_revision=0,
                        reason='DW05 lock order CAPTURE_V1 noop publish',
                    )
                    await r118.publish_policy(
                        conn, owner, trigger_mode='CAPTURE_V1', rate_bps=500, expected_revision=0,
                        reason='DW05 lock order CAPTURE_V1 noop publish',
                        preview_id=p_pol['preview_id'], fingerprint=p_pol['fingerprint'],
                    )

        mc_res, *_ = await asyncio.gather(
            do_manual_credit(),
            settle_task_tokens(pool, q_stl),
            do_credit_boundary(),
            do_policy_lock(),
        )
        assert mc_res['funding_origin'] == 'PROMOTIONAL'
        assert mc_res['source_kind'] == 'MANUAL'
        assert mc_res['referral_eligibility'] == 'INELIGIBLE'
        assert await pool.fetchval("SELECT count(*) FROM ledger WHERE task_quote_id=$1 AND kind='task_capture'", q_stl) == 1
        assert await pool.fetchval(
            "SELECT count(*) FROM referral_rewards r JOIN ledger c ON c.id=r.capture_id WHERE c.task_quote_id=$1 AND c.kind='task_capture'",
            q_stl,
        ) == 1

    # Exactly 4 manual credits on promo_user, 0 referral rewards tied to manual_credit, 4 PAID capture rewards.
    assert await pool.fetchval('SELECT count(*) FROM manual_credit_receipts WHERE target_user_id=$1', promo_user) == 4
    assert await pool.fetchval("SELECT available FROM wallets WHERE user_id=$1 AND mode='live'", promo_user) == 400
    assert await pool.fetchval('SELECT count(*) FROM referral_rewards') == 4
    assert await pool.fetchval('SELECT count(*) FROM referral_topup_rewards') == 0

    async with pool.acquire() as conn:
        rep = await read_report(conn, 100)
    assert rep['wallet_mismatches'] == 0
    assert rep['funding_mismatches'] == 0
    assert rep['referral_obligation_mismatches'] == 0
    assert rep['r118_referral_v2_mismatches'] == 0
    assert rep['r120_manual_credit_mismatches'] == 0


@requires_pg
async def test_dw05_085_086_migration_compatibility_fail_closed_and_acl(env):
    """Verify 085 -> 086 migration schema compatibility, rev-0 fail-closed
    defaults (DW05-PRE04), inactive TOPUP_V2, preserved user_direct notice
    path, and least-privilege elevenbot_app ACL across all 12 new tables.
    """
    pool, _cfg, svc, owner = env

    # 1. Exact migration sequence 084 -> 085 -> 086 present in schema_migrations
    versions = {
        r['version']
        for r in await pool.fetch('SELECT version FROM schema_migrations')
    }
    assert '084_r118_referral_topup_v2.sql' in versions
    assert '085_r123_domain_events_notifications.sql' in versions
    assert '086_r120_manual_credit.sql' in versions

    # 2. All 12 new tables exist and start fail-closed / empty
    for tbl in (*_085_TABLES, *_086_TABLES):
        assert await pool.fetchval('SELECT to_regclass($1) IS NOT NULL', tbl), f'Missing table: {tbl}'

    head_notif = await pool.fetchrow("SELECT revision FROM notification_route_heads WHERE id='default'")
    assert int(head_notif['revision']) == 0
    assert await pool.fetchval('SELECT count(*) FROM notification_route_versions') == 0
    assert await pool.fetchval('SELECT count(*) FROM notification_approved_test_targets') == 0
    assert await pool.fetchval('SELECT count(*) FROM domain_events') == 0
    assert await pool.fetchval('SELECT count(*) FROM notification_outbox') == 0
    assert await pool.fetchval('SELECT count(*) FROM manual_credit_previews') == 0
    assert await pool.fetchval('SELECT count(*) FROM manual_credit_receipts') == 0

    head_ref = await pool.fetchrow("SELECT * FROM referral_policy_heads WHERE id='default'")
    assert int(head_ref['revision']) == 0
    assert head_ref['trigger_mode'] == 'CAPTURE_V1'
    assert head_ref['cutoff_activated_at'] is None
    assert head_ref['cutoff_approved_by'] is None
    assert await pool.fetchval('SELECT count(*) FROM referral_v2_owner_authorizations') == 0

    # 3. DW05-PRE04: rev-0 suppresses admin_group notifications while preserving user_direct authority
    user = await svc.identity(601)
    await svc.accept(user)
    async with pool.acquire() as conn, conn.transaction():
        resolved = await r123.resolve_route(conn, 'finance.topup.credited')
        assert resolved['resolved'] is False and resolved['suppressed_reason'] == 'no_route'

        user_rev = int(await conn.fetchval('SELECT count(*)::bigint FROM ledger WHERE user_id=$1', user))
        prev = await r120.preview_manual_credit(
            conn, owner, target_user_id=user, target_telegram_id=601,
            selector_kind='telegram_id', selector_value='601',
            mode='live', amount=50, unit='darkflow_token',
            reason='DW05-PRE04 suppress-all vs user_direct check', expected_revision=user_rev,
        )
        rec = await r120.confirm_manual_credit(
            conn, owner, expected_revision=user_rev,
            preview_id=prev['preview_id'], fingerprint=prev['fingerprint'], request_id=uuid4(),
        )
        ob = await conn.fetchrow('SELECT delivery_purpose, target_chat_id, state FROM notification_outbox WHERE id=$1', r120._parse_uuid(rec['outbox_id']))
        assert ob['delivery_purpose'] == 'user_direct'
        assert int(ob['target_chat_id']) == 601
        assert ob['state'] == 'pending'

    # 4. Least-privilege grants for elevenbot_app on all 12 tables from 085 & 086
    for tbl in (*_085_TABLES, *_086_TABLES):
        assert await pool.fetchval("SELECT has_table_privilege('elevenbot_app', $1, 'SELECT')", tbl), tbl
        assert not await pool.fetchval("SELECT has_table_privilege('elevenbot_app', $1, 'DELETE')", tbl), tbl
        assert not await pool.fetchval("SELECT has_table_privilege('elevenbot_app', $1, 'TRUNCATE')", tbl), tbl

    immutable_085_086 = (
        'domain_events',
        'notification_delivery_evidence',
        'notification_admin_operations',
        'notification_admin_audit',
        'manual_credit_receipts',
    )
    for tbl in immutable_085_086:
        assert await pool.fetchval("SELECT has_table_privilege('elevenbot_app', $1, 'INSERT')", tbl), tbl
        assert not await pool.fetchval("SELECT has_table_privilege('elevenbot_app', $1, 'UPDATE')", tbl), tbl

    assert await pool.fetchval("SELECT has_column_privilege('elevenbot_app', 'manual_credit_previews', 'consumed_operation_id', 'UPDATE')")
    assert not await pool.fetchval("SELECT has_column_privilege('elevenbot_app', 'manual_credit_previews', 'amount', 'UPDATE')")
    assert await pool.fetchval("SELECT has_column_privilege('elevenbot_app', 'notification_outbox', 'state', 'UPDATE')")
    assert not await pool.fetchval("SELECT has_column_privilege('elevenbot_app', 'notification_outbox', 'target_chat_id', 'UPDATE')")
    assert not await pool.fetchval("SELECT has_column_privilege('elevenbot_app', 'notification_route_versions', 'group_id', 'UPDATE')")
