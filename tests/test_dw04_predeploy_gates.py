"""DUAL-WAVE-04 mandatory pre-deploy gates on disposable PostgreSQL:

1. T0-SCOPE-01: strict runtime and database-trigger separation between
   isolated_synthetic_test and owner_production_cutover across all T0 paths,
   verifying rev-0 CAPTURE_V1 baseline after migration 084, empty
   referral_v2_owner_authorizations, preserved historical V1 data, and fail-closed
   denial of synthetic authorizations in production contexts.
2. REFERRAL-LOCK-ORDER-01: canonical FINANCE_CONTRACT lock acquisition order in
   _finalize_failed_enqueue, cancel_job, cancel_studio_job, and task_launch
   settlement, verified with true concurrent asyncpg tasks across enqueue failure,
   task settlement, cancellation, referral credit boundary, and policy publish.
"""
from __future__ import annotations

import asyncio
from dataclasses import replace
import os
from uuid import uuid4

import asyncpg
import pytest

from elevenbot import r118_referrals as r118
from elevenbot.admin_authority import mutate_admin
from elevenbot.core import Service
from elevenbot.r116_studios import cancel_job as r116_cancel_job
from elevenbot.reconciliation import read_report
from elevenbot.referrals import _ensure_code as ensure_ref_code, attribute_new_user
from elevenbot.task_wallet import lock_task_settlement_fence, reserve_task_tokens, settle_task_tokens
from miniapp.backend import r117_studios

_HAS_DISPOSABLE_PG = (
    os.environ.get('DISPOSABLE_POSTGRES_CONFIRM') == 'YES'
    and 'TEST' in os.environ.get('TEST_DATABASE_URL', '').upper()
)
requires_pg = pytest.mark.skipif(not _HAS_DISPOSABLE_PG, reason='Disposable PostgreSQL not configured')


@requires_pg
async def test_t0_scope_01_fail_closed_production_vs_synthetic_boundary(env, monkeypatch):
    pool, cfg, svc, owner = env
    cfg = replace(cfg, mode='clodex', payment_backend='platega')

    # Historical V1 rewards, debts, attribution, and policy head baseline check.
    payer = await svc.identity(101)
    await svc.accept(payer)
    ordinary = await svc.identity(102)
    await svc.accept(ordinary)
    await svc.identity(103)
    regular_admin = await svc.identity(103)
    await svc.accept(regular_admin)

    async with pool.acquire() as conn, conn.transaction():
        await mutate_admin(
            conn,
            actor=owner,
            telegram_id=103,
            enabled=True,
            expected_revision=0,
            operation_id=uuid4(),
            reason='Non-owner admin for T0-SCOPE-01 negative check',
        )
        owner_code = await ensure_ref_code(conn, owner)
        await attribute_new_user(conn, payer, owner_code)
        assert await conn.fetchval('SELECT referrer_id FROM referral_attributions WHERE user_id=$1', payer) == owner

    # Seed proven V1 PAID credit & historical lot BEFORE checking T0 gates.
    pay_id = uuid4()
    await pool.execute(
        """INSERT INTO payments(id, user_id, amount, credits, currency, tariff, status)
           VALUES($1, $2, 100, 500, 'XTR', 'fixture', 'pending')""",
        pay_id, payer,
    )
    assert await Service(pool, cfg).payment(payer, pay_id, 100, 'XTR', f'hist-v1-{uuid4()}')

    # 1 & 2: rev-0 CAPTURE_V1, no automatic TOPUP_V2, authorizations empty, zero extra economic events.
    head = await pool.fetchrow("SELECT * FROM referral_policy_heads WHERE id='default'")
    assert head['revision'] == 0
    assert head['trigger_mode'] == 'CAPTURE_V1'
    assert head['cutoff_activated_at'] is None
    assert head['cutoff_approved_by'] is None
    assert await pool.fetchval('SELECT count(*) FROM referral_v2_owner_authorizations') == 0
    assert await pool.fetchval('SELECT count(*) FROM referral_topup_rewards') == 0

    # Historical PAID lot stays CAPTURE_V1 rev-0.
    lot = await pool.fetchrow(
        "SELECT origin, referral_policy_marker, referral_policy_revision, referral_basis_units FROM wallet_funding_lots WHERE payment_id=$1",
        pay_id,
    )
    assert (lot['origin'], lot['referral_policy_marker'], lot['referral_policy_revision'], lot['referral_basis_units']) == (
        'PAID', 'CAPTURE_V1', 0, 500,
    )

    # 3, 4, 5: Arbitrary approval_reference, ordinary user, non-owner ADMIN all denied.
    async with pool.acquire() as conn, conn.transaction():
        with pytest.raises(r118.ReferralPolicyError) as e_ord:
            await r118.record_owner_v2_authorization(
                conn, ordinary, approval_reference='ORD-DENY-1', reason='Ordinary denied', scope='owner_production_cutover',
            )
        assert e_ord.value.code == 'ADMIN_REQUIRED' and e_ord.value.status == 403

        with pytest.raises(r118.ReferralPolicyError) as e_adm:
            await r118.record_owner_v2_authorization(
                conn, regular_admin, approval_reference='ADM-DENY-1', reason='Non-owner admin denied', scope='owner_production_cutover',
            )
        assert e_adm.value.code == 'OWNER_AUTHORIZATION_REQUIRED' and e_adm.value.status == 403

        prev_arb = await r118.preview_policy(
            conn, owner, trigger_mode='TOPUP_V2', rate_bps=500, expected_revision=0,
            reason='Arbitrary ref denied', approval_reference='ARBITRARY-REF-999',
        )
        with pytest.raises(r118.ReferralPolicyError) as e_arb:
            await r118.publish_policy(
                conn, owner, trigger_mode='TOPUP_V2', rate_bps=500, expected_revision=0,
                reason='Arbitrary ref denied', preview_id=prev_arb['preview_id'],
                fingerprint=prev_arb['fingerprint'], approval_reference='ARBITRARY-REF-999',
                initial_cutover_approved=True, deployment_context='owner_production_cutover',
            )
        assert e_arb.value.code == 'CUTOFF_NOT_APPROVED' and e_arb.value.status == 403

    # 6a: Record an isolated_synthetic_test authorization in synthetic DB, then verify
    # deployment_context='owner_production_cutover' REJECTS it at BOTH service & DB trigger layers!
    async with pool.acquire() as conn, conn.transaction():
        syn_auth = await r118.record_owner_v2_authorization(
            conn, owner, approval_reference='SYNTHETIC-ONLY-AUTH',
            reason='Isolated test scope only', scope='isolated_synthetic_test',
            deployment_context='isolated_synthetic_test',
        )
        assert syn_auth['scope'] == 'isolated_synthetic_test'

    async with pool.acquire() as conn, conn.transaction():
        prev_syn = await r118.preview_policy(
            conn, owner, trigger_mode='TOPUP_V2', rate_bps=500, expected_revision=0,
            reason='Attempt synthetic auth in prod', approval_reference='SYNTHETIC-ONLY-AUTH',
        )
        with pytest.raises(r118.ReferralPolicyError) as e_scope_mismatch:
            await r118.publish_policy(
                conn, owner, trigger_mode='TOPUP_V2', rate_bps=500, expected_revision=0,
                reason='Attempt synthetic auth in prod',
                preview_id=prev_syn['preview_id'], fingerprint=prev_syn['fingerprint'],
                approval_reference='SYNTHETIC-ONLY-AUTH', initial_cutover_approved=True,
                deployment_context='owner_production_cutover',
            )
        assert e_scope_mismatch.value.code == 'CUTOFF_NOT_APPROVED' and e_scope_mismatch.value.status == 403

    # 6b: Direct SQL INSERT into referral_policy_versions trying to consume an isolated_synthetic_test
    # auth under cutover_scope='owner_production_cutover' MUST fail at DB trigger!
    with pytest.raises(asyncpg.PostgresError):
        await pool.execute(
            """INSERT INTO referral_policy_versions(
                   id, revision, trigger_mode, rate_bps, min_eligible_units,
                   approval_reference, reason, actor_user_id,
                   is_initial_v2_cutover, cutover_scope, is_rollback)
               VALUES($1, 1, 'TOPUP_V2', 500, 1, 'SYNTHETIC-ONLY-AUTH', 'Direct SQL scope spoof',
                      $2, true, 'owner_production_cutover', false)""",
            uuid4(), owner,
        )

    # 6c: Even when r118_is_isolated_synthetic_db() is false (simulating Test VDS / non-synthetic DB),
    # service default context fails closed to owner_production_cutover AND rejects creating/using synthetic auth!
    monkeypatch.setattr(r118, '_is_disposable_test_env', lambda: False)
    async with pool.acquire() as conn, conn.transaction():
        with pytest.raises(r118.ReferralPolicyError) as e_prod_record:
            await r118.record_owner_v2_authorization(
                conn, owner, approval_reference='PROD-CREATE-SYNTH-DENIED',
                reason='Cannot create synthetic auth in prod', scope='isolated_synthetic_test',
            )
        assert e_prod_record.value.code == 'OWNER_AUTHORIZATION_REQUIRED'

        prev_default = await r118.preview_policy(
            conn, owner, trigger_mode='TOPUP_V2', rate_bps=500, expected_revision=0,
            reason='Default ctx rejects synthetic auth', approval_reference='SYNTHETIC-ONLY-AUTH',
        )
        with pytest.raises(r118.ReferralPolicyError) as e_prod_pub:
            await r118.publish_policy(
                conn, owner, trigger_mode='TOPUP_V2', rate_bps=500, expected_revision=0,
                reason='Default ctx rejects synthetic auth',
                preview_id=prev_default['preview_id'], fingerprint=prev_default['fingerprint'],
                approval_reference='SYNTHETIC-ONLY-AUTH', initial_cutover_approved=True,
            )
        assert e_prod_pub.value.code == 'CUTOFF_NOT_APPROVED'

        with pytest.raises(r118.ReferralPolicyError) as e_spoof_ctx:
            await r118.publish_policy(
                conn, owner, trigger_mode='TOPUP_V2', rate_bps=500, expected_revision=0,
                reason='Spoofed synthetic ctx in prod',
                preview_id=prev_default['preview_id'], fingerprint=prev_default['fingerprint'],
                approval_reference='SYNTHETIC-ONLY-AUTH', initial_cutover_approved=True,
                deployment_context='isolated_synthetic_test',
            )
        assert e_spoof_ctx.value.code == 'OWNER_AUTHORIZATION_REQUIRED'

    monkeypatch.undo()

    # 7 & 8 & 9: Still rev-0 CAPTURE_V1, V2 inactive, attribution/lot untouched.
    head_after = await pool.fetchrow("SELECT * FROM referral_policy_heads WHERE id='default'")
    assert head_after['revision'] == 0 and head_after['trigger_mode'] == 'CAPTURE_V1' and head_after['cutoff_activated_at'] is None
    assert await pool.fetchval('SELECT referrer_id FROM referral_attributions WHERE user_id=$1', payer) == owner

    # Also verify revoked & consumed & explicit owner_production_cutover positive/consume isolation in disposable DB.
    async with pool.acquire() as conn, conn.transaction():
        await r118.revoke_owner_v2_authorization(conn, owner, approval_reference='SYNTHETIC-ONLY-AUTH')
        await r118.record_owner_v2_authorization(
            conn, owner, approval_reference='SYNTHETIC-OK-CONSUME',
            reason='Valid synthetic cutover in disposable DB', scope='isolated_synthetic_test',
            deployment_context='isolated_synthetic_test',
        )
        prev_ok = await r118.preview_policy(
            conn, owner, trigger_mode='TOPUP_V2', rate_bps=500, expected_revision=0,
            reason='Synthetic T0 in disposable DB only', approval_reference='SYNTHETIC-OK-CONSUME',
        )
        pub = await r118.publish_policy(
            conn, owner, trigger_mode='TOPUP_V2', rate_bps=500, expected_revision=0,
            reason='Synthetic T0 in disposable DB only',
            preview_id=prev_ok['preview_id'], fingerprint=prev_ok['fingerprint'],
            approval_reference='SYNTHETIC-OK-CONSUME', initial_cutover_approved=True,
            deployment_context='isolated_synthetic_test',
        )
        assert pub['v2_activated'] is True and pub['revision'] == '1'

    # Consumed authorization cannot be revoked, duplicated, or reused at service or DB layer.
    assert await pool.fetchval(
        "SELECT consumed_version_id IS NOT NULL FROM referral_v2_owner_authorizations WHERE approval_reference='SYNTHETIC-OK-CONSUME'"
    ) is True
    async with pool.acquire() as conn, conn.transaction():
        with pytest.raises(r118.ReferralPolicyError) as e_rev_consumed:
            await r118.revoke_owner_v2_authorization(conn, owner, approval_reference='SYNTHETIC-OK-CONSUME')
        assert e_rev_consumed.value.code == 'REVISION_CONFLICT'
        with pytest.raises(r118.ReferralPolicyError) as e_dup_ref:
            await r118.record_owner_v2_authorization(
                conn, owner, approval_reference='SYNTHETIC-OK-CONSUME',
                reason='Duplicate ref denied', scope='isolated_synthetic_test',
                deployment_context='isolated_synthetic_test',
            )
        assert e_dup_ref.value.code == 'IDEMPOTENCY_CONFLICT'
    with pytest.raises(asyncpg.PostgresError):
        await pool.execute(
            """INSERT INTO referral_policy_versions(
                   id, revision, trigger_mode, rate_bps, min_eligible_units,
                   approval_reference, reason, actor_user_id,
                   is_initial_v2_cutover, cutover_scope, is_rollback)
               VALUES($1, 2, 'TOPUP_V2', 500, 1, 'SYNTHETIC-OK-CONSUME', 'Reuse consumed auth in SQL',
                      $2, true, 'isolated_synthetic_test', false)""",
            uuid4(), owner,
        )

    async with pool.acquire() as conn:
        rep = await read_report(conn, 100)
    assert rep['wallet_mismatches'] == 0
    assert rep['funding_mismatches'] == 0
    assert rep['referral_obligation_mismatches'] == 0


@requires_pg
async def test_referral_lock_order_01_concurrent_deadlock_free_settlement(funded_env, monkeypatch):
    """Verify canonical lock order across concurrent _finalize_failed_enqueue, cancel_job,
    settle_task_tokens, referral credit settlement boundary, and policy publish.
    """
    pool, cfg, svc, owner = funded_env
    monkeypatch.setenv('RF02_FUNCTIONAL_TEST', 'YES')

    user_a = await svc.identity(101)
    await svc.accept(user_a)
    async with pool.acquire() as conn, conn.transaction():
        owner_code = await ensure_ref_code(conn, owner)
        await attribute_new_user(conn, user_a, owner_code)
        assert await conn.fetchval('SELECT referrer_id FROM referral_attributions WHERE user_id=$1', user_a) == owner

    pay_id = uuid4()
    await pool.execute(
        """INSERT INTO payments(id, user_id, amount, credits, currency, tariff, status)
           VALUES($1, $2, 100, 10000, 'XTR', 'fixture', 'pending')""",
        pay_id, user_a,
    )
    assert await Service(pool, replace(cfg, mode='clodex')).payment(user_a, pay_id, 100, 'XTR', f'lock-{uuid4()}')

    async def seed_pending_quote(update_base: int, *, completed: bool = False):
        qid = uuid4()
        async with pool.acquire() as conn, conn.transaction():
            await lock_task_settlement_fence(conn, user_id=user_a)
            await conn.execute(
                """INSERT INTO task_price_quotes(
                       id, user_id, provider, model_id, operation, request, price,
                       state, expires_at, accepted_at, update_id)
                   VALUES($1, $2, 'clodex', 'fixture/lock', 'images.generate',
                          '{}'::jsonb, '{"total":"25"}'::jsonb, 'accepted',
                          now()+interval '1 hour', now(), $3)""",
                qid, user_a, update_base,
            )
            state = 'completed' if completed else 'pending'
            await conn.execute('INSERT INTO task_dispatch(quote_id, state, recovery_notice) VALUES($1, $2, false)', qid, state)
            if completed:
                await conn.execute(
                    """INSERT INTO image_works(id, update_id, user_id, model_id, prompt, image, filename)
                       VALUES($1, $2, $3, 'fixture/lock', 'lock test', $4, 'test.png')""",
                    uuid4(), update_base, user_a, b'\x89PNG\r\n\x1a\n',
                )
            await reserve_task_tokens(conn, user_a, qid, 25)
        return qid

    # Seed multiple pending/racing tasks and run all writers concurrently across 4 rounds!
    for round_idx in range(4):
        base = -880000 - round_idx * 10
        q_enq = await seed_pending_quote(base - 1)
        q_unk = await seed_pending_quote(base - 2)
        q_can = await seed_pending_quote(base - 3)
        q_stl = await seed_pending_quote(base - 4, completed=True)

        async def do_credit_boundary():
            async with pool.acquire() as conn, conn.transaction():
                await r118.lock_credit_settlement_boundary(conn, user_a, mode='live')
                await asyncio.sleep(0.01)

        async def do_policy_read_or_publish(r_idx=round_idx):
            async with pool.acquire() as conn, conn.transaction():
                await r118.lock_referral_policy_for_publish(conn)
                await asyncio.sleep(0.005)
                if r_idx == 0:
                    prev = await r118.preview_policy(
                        conn, owner, trigger_mode='CAPTURE_V1', rate_bps=500, expected_revision=0,
                        reason='Concurrent CAPTURE_V1 noop publish under lock order test',
                    )
                    await r118.publish_policy(
                        conn, owner, trigger_mode='CAPTURE_V1', rate_bps=500, expected_revision=0,
                        reason='Concurrent CAPTURE_V1 noop publish under lock order test',
                        preview_id=prev['preview_id'], fingerprint=prev['fingerprint'],
                    )

        async def do_cancel(qid=q_can):
            async with pool.acquire() as conn, conn.transaction():
                await r116_cancel_job(conn, user_a, qid)

        outcomes = await asyncio.gather(
            r117_studios._finalize_failed_enqueue(pool, user_a, q_enq, unknown_outcome=False),
            r117_studios._finalize_failed_enqueue(pool, user_a, q_unk, unknown_outcome=True),
            do_cancel(),
            settle_task_tokens(pool, q_stl),
            do_credit_boundary(),
            do_policy_read_or_publish(),
        )
        assert outcomes[0] == 'interrupted'
        assert outcomes[1] == 'uncertain'

        # Single settlement invariants per round:
        assert await pool.fetchval("SELECT state FROM task_dispatch WHERE quote_id=$1", q_enq) == 'interrupted'
        assert await pool.fetchval("SELECT count(*) FROM ledger WHERE task_quote_id=$1 AND kind='task_release'", q_enq) == 1
        assert await pool.fetchval("SELECT state FROM task_dispatch WHERE quote_id=$1", q_unk) == 'uncertain'
        assert await pool.fetchval("SELECT count(*) FROM ledger WHERE task_quote_id=$1 AND kind IN ('task_release','task_capture')", q_unk) == 0
        assert await pool.fetchval("SELECT state FROM task_dispatch WHERE quote_id=$1", q_can) == 'interrupted'
        assert await pool.fetchval("SELECT count(*) FROM ledger WHERE task_quote_id=$1 AND kind='task_release'", q_can) == 1
        assert await pool.fetchval("SELECT count(*) FROM ledger WHERE task_quote_id=$1 AND kind='task_capture'", q_stl) == 1
        assert await pool.fetchval(
            "SELECT count(*) FROM referral_rewards r JOIN ledger c ON c.id=r.capture_id WHERE c.task_quote_id=$1 AND c.kind='task_capture'",
            q_stl,
        ) == 1

    # Verify wallet balance and zero reconciliation discrepancies after concurrent settlement.
    async with pool.acquire() as conn:
        rep = await read_report(conn, 100)
    assert rep['wallet_mismatches'] == 0
    assert rep['funding_mismatches'] == 0
    assert rep['referral_obligation_mismatches'] == 0
    assert rep['r118_referral_v2_mismatches'] == 0
