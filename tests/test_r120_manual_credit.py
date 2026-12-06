"""R1-20 Confirmed Manual Credit comprehensive test suite.

Covers R1-20.01..R1-20.05 & AC20:
- Pure input validation & secret redaction (no PG required);
- R1-20.01: TG ID & observed username resolution (current_username + inbox fallback),
  404 unknown, 409 ambiguous username (never picks first match), 422 invalid/group/negative IDs,
  403 non-ADMIN/revoked ADMIN, zero phantom users/identities created;
- R1-20.02: FE06 preview arithmetic (before=30, amount=100000 -> after=100030, reserved unchanged),
  boundary rejections, 5-minute TTL expiry, stale revision/balance, TARGET_CHANGED,
  zero balance mutation during preview;
- R1-20.03-04: atomic confirm (manual_credit_receipts, ledger kind='manual_credit',
  wallet_funding_lots PROMOTIONAL/MANUAL, domain_events finance.manual.credited,
  user_direct notification_outbox NEVER routed to admin_group, users.wallet_revision bump),
  override rejection, zero payments rows, zero CAPTURE_V1/TOPUP_V2 referral rewards on credit
  and on subsequent spend of promotional funds, post-commit notification failure safety &
  duplicate send prevention, read_manual_credit_audit (API129), clean read_report(conn, 100);
- R1-20.05: role revoke between preview & confirm, parallel double confirm race (asyncio.gather),
  DB fault transaction rollback, direct illegal ledger INSERT trigger failure,
  and full TestClient HTTP coverage of API86-API88.
"""
import asyncio
from dataclasses import replace
import json
import os
from uuid import uuid4

from aiohttp import web
from aiohttp.test_utils import TestClient, TestServer
import asyncpg
import pytest

from elevenbot import r118_referrals as r118
from elevenbot import r120_manual_credit as r120
from elevenbot.admin_authority import current_capabilities, mutate_admin
from elevenbot.admission import is_admitted
from elevenbot.core import ConsentRequired, Rejected, Service
from elevenbot.pricing import Pricing
from elevenbot.reconciliation import read_report
from elevenbot.task_wallet import reserve_task_tokens, settle_task_tokens
from miniapp.backend.r120_manual_credit import register_r120_manual_credit
from miniapp.backend.session_security import bearer, scoped_hash
from miniapp.backend.web import create_app
from test_r111_integration import ADMIN, USER, sessions


_HAS_DISPOSABLE_PG = os.environ.get('DISPOSABLE_POSTGRES_CONFIRM') == 'YES'
requires_pg = pytest.mark.skipif(not _HAS_DISPOSABLE_PG, reason='Disposable PostgreSQL not configured')


def _unwrap(body):
    return body['data'] if isinstance(body, dict) and 'data' in body else body


def _make_r120_app(pool, cfg, *, sender=None, view=None):
    """Build aiohttp app mounting register_r120_manual_credit only if not already wired."""
    app = create_app(pool, cfg, view=view)
    if any(r.canonical == '/api/v1/admin/manual-credits/confirm' for r in app.router.resources()):
        return app

    service = Service(pool, cfg)
    r120_sub = web.Application(client_max_size=12 * 1024)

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

    register_r120_manual_credit(r120_sub, pool, cfg, account, sender=sender)

    @web.middleware
    async def r120_dispatch(request, handler):
        if request.path.startswith((
            '/api/v1/admin/manual-credit-targets/',
            '/api/v1/admin/manual-credits/',
        )):
            match = await r120_sub.router.resolve(request)
            if match.http_exception is not None:
                raise match.http_exception
            request._match_info = match
            return await match.handler(request)
        return await handler(request)

    app.middlewares.append(r120_dispatch)
    return app


async def _create_accepted_user(svc, tg_id: int, *, referral_code: str | None = None):
    live_svc = Service(svc.pool, replace(svc.cfg, mode='clodex'))
    uid_val = await live_svc.identity(tg_id, referral_code=referral_code)
    await live_svc.accept(uid_val)
    return uid_val


# ---------------------------------------------------------------------------
# Section 0: Pure Unit Validation & Redaction (no PG required)
# ---------------------------------------------------------------------------

def test_r120_00_pure_input_validation_and_secret_scrubbing():
    assert r120._parse_amount(1) == 1
    assert r120._parse_amount(100000) == 100000
    for bad_amt in (0, -1, 100001, 1.5, True, False, '100', None, 2**63):
        with pytest.raises(r120.ManualCreditError) as exc:
            r120._parse_amount(bad_amt)
        assert exc.value.code == 'INVALID_INPUT' and exc.value.status == 422

    assert r120._parse_telegram_id(1) == 1
    assert r120._parse_telegram_id('123456') == 123456
    assert r120._parse_telegram_id((1 << 52) - 1) == (1 << 52) - 1
    for bad_tg in (0, -1, -1001234567890, '-5', 1.5, True, 'abc', '', 1 << 53):
        with pytest.raises(r120.ManualCreditError) as exc:
            r120._parse_telegram_id(bad_tg)
        assert exc.value.code == 'INVALID_INPUT' and exc.value.status == 422

    assert r120._parse_username('@Alice_01') == 'Alice_01'
    assert r120._parse_username('bob_99') == 'bob_99'
    for bad_uname in ('', '@', 'a', 'bad user', 'x\x00y', 123):
        with pytest.raises(r120.ManualCreditError) as exc:
            r120._parse_username(bad_uname)
        assert exc.value.code == 'INVALID_INPUT' and exc.value.status == 422

    assert r120._parse_reason('  Valid reason 5+  ') == 'Valid reason 5+'
    for bad_reason in ('abcd', '   ab   ', 'x' * 501, 'abcde\x00', 123):
        with pytest.raises(r120.ManualCreditError) as exc:
            r120._parse_reason(bad_reason)
        assert exc.value.code == 'INVALID_INPUT' and exc.value.status == 422

    assert r120._parse_revision(0) == 0
    assert r120._parse_revision('42') == 42
    for bad_rev in (-1, 1.0, True, 'abc', 2**63):
        with pytest.raises(r120.ManualCreditError) as exc:
            r120._parse_revision(bad_rev)
        assert exc.value.code == 'INVALID_INPUT' and exc.value.status == 422

    scrubbed = r120._safe_error_text(RuntimeError(
        'fail Bearer secret-tok bot123456:AAFakeSecret sk-abcdefgh1234 token=leakval',
    ))
    for secret in ('secret-tok', 'AAFakeSecret', 'sk-abcdefgh1234', 'leakval'):
        assert secret not in scrubbed
    assert '[redacted]' in scrubbed


# ---------------------------------------------------------------------------
# Section 1: R1-20.01 Account Resolution, Grants & Authorization
# ---------------------------------------------------------------------------

@requires_pg
async def test_r120_01_resolve_target_auth_and_ambiguity(env):
    pool, _cfg, svc, owner = env

    # Verify least-privilege 086 grants for elevenbot_app.
    assert await pool.fetchval("SELECT has_table_privilege('elevenbot_app', 'manual_credit_previews', 'SELECT')")
    assert await pool.fetchval("SELECT has_table_privilege('elevenbot_app', 'manual_credit_previews', 'INSERT')")
    assert not await pool.fetchval("SELECT has_table_privilege('elevenbot_app', 'manual_credit_previews', 'DELETE')")
    assert not await pool.fetchval("SELECT has_column_privilege('elevenbot_app', 'manual_credit_previews', 'amount', 'UPDATE')")
    assert await pool.fetchval("SELECT has_column_privilege('elevenbot_app', 'manual_credit_previews', 'consumed_operation_id', 'UPDATE')")
    assert await pool.fetchval("SELECT has_table_privilege('elevenbot_app', 'manual_credit_receipts', 'SELECT')")
    assert await pool.fetchval("SELECT has_table_privilege('elevenbot_app', 'manual_credit_receipts', 'INSERT')")
    assert not await pool.fetchval("SELECT has_table_privilege('elevenbot_app', 'manual_credit_receipts', 'UPDATE')")
    assert not await pool.fetchval("SELECT has_table_privilege('elevenbot_app', 'manual_credit_receipts', 'DELETE')")

    ordinary = await _create_accepted_user(svc, 101)
    target_a = await _create_accepted_user(svc, 201)
    target_b = await _create_accepted_user(svc, 202)
    target_c = await _create_accepted_user(svc, 203)
    temp_admin = await _create_accepted_user(svc, 301)

    async with pool.acquire() as conn, conn.transaction():
        await conn.execute(
            "INSERT INTO r120_observed_usernames(user_id, current_username, username_observed_at) VALUES($1, 'UniqueAlice', now()) "
            "ON CONFLICT (user_id) DO UPDATE SET current_username=EXCLUDED.current_username, username_observed_at=now()",
            target_a,
        )
        await conn.execute(
            'INSERT INTO inbox(update_id, payload) VALUES($1, $2::jsonb)',
            90001,
            json.dumps({'message': {'from': {'id': 202, 'username': 'inbox_only_bob'}}}),
        )
        await mutate_admin(
            conn, actor=owner, telegram_id=301, enabled=True,
            expected_revision=0, operation_id=uuid4(), reason='Temp admin for R1-20.01',
        )

    users_before = await pool.fetchval('SELECT count(*) FROM users')
    idents_before = await pool.fetchval('SELECT count(*) FROM identities')

    async with pool.acquire() as conn:
        # Resolve by numeric and string telegram_id.
        res_id = await r120.resolve_manual_credit_target(conn, owner, kind='telegram_id', value=201)
        assert res_id['target_user_id'] == str(target_a)
        assert res_id['target_telegram_id'] == '201'
        assert res_id['username'] == 'UniqueAlice'
        assert res_id['wallet_revision'] == '0'
        assert res_id['mode_balances'] == {
            'live': {'available': '0', 'reserved': '0'},
            'demo': {'available': '0', 'reserved': '0'},
        }
        res_str = await r120.resolve_manual_credit_target(conn, owner, kind='telegram_id', value='201')
        assert res_str['target_user_id'] == str(target_a)

        # Resolve by observed current_username (case-insensitive & leading @).
        res_uname = await r120.resolve_manual_credit_target(conn, owner, kind='username', value='@uniquealice')
        assert res_uname['target_user_id'] == str(target_a)
        assert res_uname['selector_kind'] == 'username'
        assert res_uname['selector_value'] == 'uniquealice'

        # Resolve by inbox observed username fallback.
        res_inbox = await r120.resolve_manual_credit_target(conn, temp_admin, kind='username', value='@Inbox_Only_Bob')
        assert res_inbox['target_user_id'] == str(target_b)
        assert res_inbox['target_telegram_id'] == '202'

        # Unknown targets -> 404 TARGET_NOT_FOUND, zero phantom rows.
        for kind, val in (('telegram_id', 999999), ('username', 'nobody_exists_here')):
            with pytest.raises(r120.ManualCreditError) as exc_nf:
                await r120.resolve_manual_credit_target(conn, owner, kind=kind, value=val)
            assert exc_nf.value.code == 'TARGET_NOT_FOUND' and exc_nf.value.status == 404

        # Invalid/negative/group/bool/float IDs -> 422 INVALID_INPUT.
        for bad_val in (0, -1, -1001234567890, 201.0, True, 'abc'):
            with pytest.raises(r120.ManualCreditError) as exc_bad:
                await r120.resolve_manual_credit_target(conn, owner, kind='telegram_id', value=bad_val)
            assert exc_bad.value.code == 'INVALID_INPUT' and exc_bad.value.status == 422

        # Non-ADMIN -> 403 FORBIDDEN.
        with pytest.raises(r120.ManualCreditError) as exc_non_admin:
            await r120.resolve_manual_credit_target(conn, ordinary, kind='telegram_id', value=201)
        assert exc_non_admin.value.code == 'FORBIDDEN' and exc_non_admin.value.status == 403

    assert await pool.fetchval('SELECT count(*) FROM users') == users_before
    assert await pool.fetchval('SELECT count(*) FROM identities') == idents_before

    # Ambiguous username (>1 matching accounts) -> 409 TARGET_AMBIGUOUS, must NOT pick first match.
    async with pool.acquire() as conn, conn.transaction():
        await conn.execute(
            "INSERT INTO r120_observed_usernames(user_id, current_username, username_observed_at) VALUES($1, 'SharedHandle', now()) "
            "ON CONFLICT (user_id) DO UPDATE SET current_username=EXCLUDED.current_username, username_observed_at=now()",
            target_a,
        )
        await conn.execute(
            "INSERT INTO r120_observed_usernames(user_id, current_username, username_observed_at) VALUES($1, 'sharedhandle', now()) "
            "ON CONFLICT (user_id) DO UPDATE SET current_username=EXCLUDED.current_username, username_observed_at=now()",
            target_c,
        )
        # Revoke temp_admin authority too.
        await mutate_admin(
            conn, actor=owner, telegram_id=301, enabled=False,
            expected_revision=1, operation_id=uuid4(), reason='Revoke temp admin for R1-20.01',
        )

    async with pool.acquire() as conn:
        with pytest.raises(r120.ManualCreditError) as exc_amb:
            await r120.resolve_manual_credit_target(conn, owner, kind='username', value='SharedHandle')
        assert exc_amb.value.code == 'TARGET_AMBIGUOUS' and exc_amb.value.status == 409
        assert exc_amb.value.details['match_count'] == 2

        with pytest.raises(r120.ManualCreditError) as exc_revoked:
            await r120.resolve_manual_credit_target(conn, temp_admin, kind='telegram_id', value=201)
        assert exc_revoked.value.code == 'FORBIDDEN' and exc_revoked.value.status == 403


# ---------------------------------------------------------------------------
# Section 2: R1-20.02 Preview Validation, FE06, TTL Expiry & Staleness
# ---------------------------------------------------------------------------

@requires_pg
async def test_r120_02_preview_validation_fe06_ttl_and_staleness(env, confirmed_credit):
    pool, cfg, svc, owner = env
    target = await _create_accepted_user(svc, 201)
    other = await _create_accepted_user(svc, 202)
    await confirmed_credit(pool, cfg, target, 37)

    q_res = uuid4()
    async with pool.acquire() as conn, conn.transaction():
        await conn.execute(
            "INSERT INTO r120_observed_usernames(user_id, current_username, username_observed_at) VALUES($1, 'OldName', now()) "
            "ON CONFLICT (user_id) DO UPDATE SET current_username=EXCLUDED.current_username, username_observed_at=now()",
            target,
        )
        await conn.execute(
            """INSERT INTO task_price_quotes(id, user_id, provider, model_id, operation, request, price, state, update_id)
               VALUES($1, $2, 'clodex', 'fixture-model', 'images.generate', '{}', $3, 'accepted', 101)""",
            q_res, target, json.dumps({'total': '7'}),
        )
        await conn.execute("INSERT INTO task_dispatch(quote_id, state) VALUES($1, 'pending')", q_res)
        await reserve_task_tokens(conn, target, q_res, 7)

    # Confirm baseline: available=30, reserved=7, wallet_revision=2.
    cur_rev = await pool.fetchval('SELECT count(*)::bigint FROM ledger WHERE user_id=$1', target)
    assert cur_rev == 2

    async with pool.acquire() as conn, conn.transaction():
        # FE06 boundary: before=30, amount=100000 -> projected_after=100030, reserved=7 unchanged.
        fe06 = await r120.preview_manual_credit(
            conn, owner,
            target_user_id=target,
            target_telegram_id=201,
            selector_kind='username',
            selector_value='OldName',
            mode='live',
            amount=100000,
            unit='darkflow_token',
            reason='FE06 boundary check',
            expected_revision=cur_rev,
        )
        assert fe06['before_available'] == 30 and fe06['before_reserved'] == 7
        assert fe06['projected_after_available'] == 100030
        assert fe06['projected_after_reserved'] == 7
        assert fe06['funding_origin'] == 'PROMOTIONAL'
        assert fe06['source_kind'] == 'MANUAL'
        assert fe06['referral_eligibility'] == 'INELIGIBLE'

        ttl_sec = await conn.fetchval(
            'SELECT extract(epoch FROM expires_at - created_at) FROM manual_credit_previews WHERE id=$1',
            r120._parse_uuid(fe06['preview_id']),
        )
        assert ttl_sec == pytest.approx(300.0, abs=1.0)

        # Boundary / schema rejections.
        for bad_amt in (0, -1, 100001, 1.5, True, '100', 2**63):
            with pytest.raises(r120.ManualCreditError) as exc_amt:
                await r120.preview_manual_credit(
                    conn, owner, target_user_id=target, target_telegram_id=201,
                    selector_kind='telegram_id', selector_value='201',
                    mode='live', amount=bad_amt, unit='darkflow_token',
                    reason='Bad amount check', expected_revision=cur_rev,
                )
            assert exc_amt.value.code == 'INVALID_INPUT' and exc_amt.value.status == 422

        with pytest.raises(r120.ManualCreditError) as exc_unit:
            await r120.preview_manual_credit(
                conn, owner, target_user_id=target, target_telegram_id=201,
                selector_kind='telegram_id', selector_value='201',
                mode='live', amount=10, unit='credits',
                reason='Wrong unit check', expected_revision=cur_rev,
            )
        assert exc_unit.value.code == 'INVALID_INPUT'

        with pytest.raises(r120.ManualCreditError) as exc_mode:
            await r120.preview_manual_credit(
                conn, owner, target_user_id=target, target_telegram_id=201,
                selector_kind='telegram_id', selector_value='201',
                mode='test', amount=10, unit='darkflow_token',
                reason='Wrong mode check', expected_revision=cur_rev,
            )
        assert exc_mode.value.code == 'INVALID_INPUT'

        for bad_reason in ('four', 'x' * 501):
            with pytest.raises(r120.ManualCreditError) as exc_r:
                await r120.preview_manual_credit(
                    conn, owner, target_user_id=target, target_telegram_id=201,
                    selector_kind='telegram_id', selector_value='201',
                    mode='live', amount=10, unit='darkflow_token',
                    reason=bad_reason, expected_revision=cur_rev,
                )
            assert exc_r.value.code == 'INVALID_INPUT'

        # Stale expected_revision -> 409 PREVIEW_STALE.
        with pytest.raises(r120.ManualCreditError) as exc_rev:
            await r120.preview_manual_credit(
                conn, owner, target_user_id=target, target_telegram_id=201,
                selector_kind='telegram_id', selector_value='201',
                mode='live', amount=10, unit='darkflow_token',
                reason='Stale rev check', expected_revision=0,
            )
        assert exc_rev.value.code == 'PREVIEW_STALE' and exc_rev.value.status == 409
        assert exc_rev.value.current_revision == str(cur_rev)

        # Mismatched UUID & Telegram ID -> 409 TARGET_CHANGED.
        with pytest.raises(r120.ManualCreditError) as exc_mismatch:
            await r120.preview_manual_credit(
                conn, owner, target_user_id=target, target_telegram_id=202,
                selector_kind='telegram_id', selector_value='202',
                mode='live', amount=10, unit='darkflow_token',
                reason='Mismatch ID check', expected_revision=cur_rev,
            )
        assert exc_mismatch.value.code == 'TARGET_CHANGED' and exc_mismatch.value.status == 409

        # Changed username selector -> 409 TARGET_CHANGED.
        with pytest.raises(r120.ManualCreditError) as exc_uchanged:
            await r120.preview_manual_credit(
                conn, owner, target_user_id=target, target_telegram_id=201,
                selector_kind='username', selector_value='DifferentName',
                mode='live', amount=10, unit='darkflow_token',
                reason='Changed handle check', expected_revision=cur_rev,
            )
        assert exc_uchanged.value.code == 'TARGET_CHANGED' and exc_uchanged.value.status == 409

    # Preview NEVER mutated balance, wallet_revision, ledger, or receipts.
    wallet_row = await pool.fetchrow("SELECT available, reserved FROM wallets WHERE user_id=$1 AND mode='live'", target)
    assert (wallet_row['available'], wallet_row['reserved']) == (30, 7)
    assert await pool.fetchval('SELECT count(*)::bigint FROM ledger WHERE user_id=$1', target) == cur_rev
    assert await pool.fetchval('SELECT count(*) FROM manual_credit_receipts') == 0

    # Expired preview (expires_at <= now()) -> 409 PREVIEW_EXPIRED on confirm.
    exp_prev_id = uuid4()
    exp_fp = r120._preview_fingerprint({
        'actor_id': str(owner),
        'target_user_id': str(other),
        'target_telegram_id': '202',
        'selector_kind': 'telegram_id',
        'selector_value': '202',
        'observed_username': None,
        'mode': 'live',
        'amount': 50,
        'unit': 'darkflow_token',
        'reason': 'Expired preview TTL test',
        'expected_revision': 0,
        'before_available': 0,
        'before_reserved': 0,
        'projected_after_available': 50,
        'projected_after_reserved': 0,
        'funding_origin': 'PROMOTIONAL',
        'source_kind': 'MANUAL',
        'referral_eligibility': 'INELIGIBLE',
    })
    async with pool.acquire() as conn, conn.transaction():
        await conn.execute(
            """INSERT INTO manual_credit_previews(
                   id, actor_id, target_user_id, target_telegram_id, selector_kind, selector_value,
                   observed_username, mode, amount, unit, reason, expected_revision,
                   before_available, before_reserved, projected_after_available, projected_after_reserved,
                   fingerprint, created_at, expires_at)
               VALUES($1,$2,$3,202,'telegram_id','202',NULL,'live',50,'darkflow_token',
                      'Expired preview TTL test',0,0,0,50,0,$4,
                      now() - interval '6 minutes', now() - interval '1 minute')""",
            exp_prev_id, owner, other, exp_fp,
        )
        with pytest.raises(r120.ManualCreditError) as exc_exp:
            await r120.confirm_manual_credit(
                conn, owner,
                expected_revision=0, preview_id=exp_prev_id, fingerprint=exp_fp, request_id=uuid4(),
            )
        assert exc_exp.value.code == 'PREVIEW_EXPIRED' and exc_exp.value.status == 409

    # Username change between preview & confirm -> 409 TARGET_CHANGED.
    async with pool.acquire() as conn, conn.transaction():
        await conn.execute(
            "INSERT INTO r120_observed_usernames(user_id, current_username, username_observed_at) VALUES($1, 'RenamedUser', now()) "
            "ON CONFLICT (user_id) DO UPDATE SET current_username=EXCLUDED.current_username, username_observed_at=now()",
            target,
        )
        with pytest.raises(r120.ManualCreditError) as exc_tc:
            await r120.confirm_manual_credit(
                conn, owner,
                expected_revision=cur_rev,
                preview_id=fe06['preview_id'],
                fingerprint=fe06['fingerprint'],
                request_id=uuid4(),
            )
        assert exc_tc.value.code == 'TARGET_CHANGED' and exc_tc.value.status == 409

    # Balance/revision change between preview & confirm -> 409 PREVIEW_STALE.
    async with pool.acquire() as conn, conn.transaction():
        p_stale = await r120.preview_manual_credit(
            conn, owner, target_user_id=target, target_telegram_id=201,
            selector_kind='telegram_id', selector_value='201',
            mode='live', amount=25, unit='darkflow_token',
            reason='Will become stale preview', expected_revision=cur_rev,
        )
    await confirmed_credit(pool, cfg, target, 10, charge=f'fixture-charge-{uuid4()}')
    async with pool.acquire() as conn, conn.transaction():
        with pytest.raises(r120.ManualCreditError) as exc_stale:
            await r120.confirm_manual_credit(
                conn, owner,
                expected_revision=cur_rev,
                preview_id=p_stale['preview_id'],
                fingerprint=p_stale['fingerprint'],
                request_id=uuid4(),
            )
        assert exc_stale.value.code == 'PREVIEW_STALE' and exc_stale.value.status == 409


# ---------------------------------------------------------------------------
# Section 3: R1-20.03-04 Atomic Confirm, Provenance, Zero Referral, Notify, Audit
# ---------------------------------------------------------------------------

@requires_pg
async def test_r120_03_04_atomic_confirm_provenance_no_referral_notifications_audit(env, monkeypatch):
    pool, cfg, svc, owner = env
    monkeypatch.setenv('RF02_FUNCTIONAL_TEST', 'YES')
    await Pricing(pool, cfg, {}).set_ruble_rate(owner, 100, '100', '10')

    inviter = await _create_accepted_user(svc, 101)
    inviter_code = (await svc.referral_info(inviter))['code']
    invitee = await _create_accepted_user(svc, 201, referral_code=inviter_code)

    # Configure enabled admin_group routes in R1-23 tables to prove finance.manual.credited
    # NEVER routes into admin_group (always user_direct).
    async with pool.acquire() as conn, conn.transaction():
        await conn.execute(
            "UPDATE notification_route_heads SET revision=1, reason='Setup admin group route' WHERE id='default'"
        )
        await conn.execute(
            """INSERT INTO notification_route_versions(
                   id, revision, event_family, kind, is_default, enabled, group_id, state, reason, created_by, published_at)
               VALUES($1, 1, '__default__', NULL, true, true, -1001234567890, 'published',
                      'Admin group test route', $2, now())""",
            uuid4(), owner,
        )

    # Step A: CAPTURE_V1 baseline — credit invitee 500 live tokens and spend them completely.
    async with pool.acquire() as conn, conn.transaction():
        prev_v1 = await r120.preview_manual_credit(
            conn, owner, target_user_id=invitee, target_telegram_id=201,
            selector_kind='telegram_id', selector_value='201',
            mode='live', amount=500, unit='darkflow_token',
            reason='Manual promo under CAPTURE_V1', expected_revision=0,
        )
        rec_v1 = await r120.confirm_manual_credit(
            conn, owner,
            expected_revision=0, preview_id=prev_v1['preview_id'],
            fingerprint=prev_v1['fingerprint'], request_id=uuid4(),
        )

    assert rec_v1['amount'] == 500
    assert rec_v1['funding_origin'] == 'PROMOTIONAL'
    assert rec_v1['source_kind'] == 'MANUAL'
    assert rec_v1['referral_eligibility'] == 'INELIGIBLE'
    assert rec_v1['before_available'] == 0 and rec_v1['after_available'] == 500
    assert rec_v1['wallet_revision'] == '1'
    assert rec_v1['replayed'] is False

    op1_id = r120._parse_uuid(rec_v1['operation_id'])
    ev1_id = r120._parse_uuid(rec_v1['domain_event_id'])
    outbox1_id = r120._parse_uuid(rec_v1['outbox_id'])

    # Verify DB invariants & immutability triggers.
    assert await pool.fetchval("SELECT available FROM wallets WHERE user_id=$1 AND mode='live'", invitee) == 500
    assert await pool.fetchval('SELECT count(*)::bigint FROM ledger WHERE user_id=$1', invitee) == 1
    assert await pool.fetchval('SELECT count(*) FROM payments WHERE user_id=$1', invitee) == 0

    ledger1 = await pool.fetchrow('SELECT kind, da, dr, event_key, payment_id, job_id, task_quote_id FROM ledger WHERE id=$1', r120._parse_uuid(rec_v1['ledger_id']))
    assert ledger1['kind'] == 'manual_credit' and ledger1['da'] == 500 and ledger1['dr'] == 0
    assert ledger1['event_key'] == f'manual-credit:{op1_id}'
    assert ledger1['payment_id'] is None and ledger1['job_id'] is None and ledger1['task_quote_id'] is None

    lot1 = await pool.fetchrow('SELECT origin, available, payment_id, referral_policy_marker, referral_basis_units FROM wallet_funding_lots WHERE credit_ledger_id=$1', r120._parse_uuid(rec_v1['ledger_id']))
    assert lot1['origin'] == 'PROMOTIONAL' and lot1['available'] == 500
    assert lot1['payment_id'] is None and lot1['referral_policy_marker'] == 'UNKNOWN_LEGACY'
    assert lot1['referral_basis_units'] is None

    de1 = await pool.fetchrow('SELECT event_type, kind, aggregate_type, aggregate_id FROM domain_events WHERE id=$1', ev1_id)
    assert de1['event_type'] == 'finance.manual.credited' and de1['kind'] is None
    assert de1['aggregate_type'] == 'manual_credit' and de1['aggregate_id'] == str(op1_id)

    ob1 = await pool.fetchrow('SELECT delivery_purpose, target_chat_id, route_version_id, state FROM notification_outbox WHERE id=$1', outbox1_id)
    assert ob1['delivery_purpose'] == 'user_direct' and ob1['target_chat_id'] == 201
    assert ob1['route_version_id'] is None and ob1['state'] == 'pending'
    assert await pool.fetchval("SELECT count(*) FROM notification_outbox WHERE event_id=$1 AND delivery_purpose='admin_group'", ev1_id) == 0

    # Immutability triggers on receipts & previews.
    with pytest.raises(asyncpg.PostgresError):
        await pool.execute("UPDATE manual_credit_receipts SET reason='tampered' WHERE operation_id=$1", op1_id)
    with pytest.raises(asyncpg.PostgresError):
        await pool.execute('DELETE FROM manual_credit_previews WHERE id=$1', r120._parse_uuid(prev_v1['preview_id']))
    with pytest.raises(asyncpg.PostgresError):
        await pool.execute('UPDATE manual_credit_previews SET amount=1 WHERE id=$1', r120._parse_uuid(prev_v1['preview_id']))

    # Spend all 500 promotional tokens on a settled task -> ZERO CAPTURE_V1 referral reward!
    q_cap = uuid4()
    async with pool.acquire() as conn, conn.transaction():
        await conn.execute(
            """INSERT INTO task_price_quotes(id, user_id, provider, model_id, operation, request, price, state, update_id)
               VALUES($1, $2, 'clodex', 'fixture-model', 'images.generate', '{}', $3, 'accepted', 910)""",
            q_cap, invitee, json.dumps({'total': '500'}),
        )
        await conn.execute("INSERT INTO task_dispatch(quote_id, state) VALUES($1, 'completed')", q_cap)
        await reserve_task_tokens(conn, invitee, q_cap, 500)
        await conn.execute(
            """INSERT INTO image_works(id, update_id, user_id, model_id, prompt, image, filename)
               VALUES($1, 910, $2, 'fixture-model', 'fixture', $3, 'test.png')""",
            uuid4(), invitee, b'promo-spend',
        )
    await settle_task_tokens(pool, q_cap)
    assert await pool.fetchval('SELECT count(*) FROM referral_rewards') == 0
    assert await pool.fetchval('SELECT count(*) FROM referral_topup_rewards') == 0
    assert await pool.fetchval("SELECT available FROM wallets WHERE user_id=$1 AND mode='live'", invitee) == 0

    # Step B: Activate TOPUP_V2 and confirm live + demo manual credits -> STILL ZERO referral rewards!
    async with pool.acquire() as conn, conn.transaction():
        await r118.record_owner_v2_authorization(
            conn, owner, approval_reference='R120-V2-CHECK',
            reason='Verify manual credit ignores V2', scope='isolated_synthetic_test', approved_rate_bps=500,
        )
        pol_prev = await r118.preview_policy(
            conn, owner, trigger_mode='TOPUP_V2', rate_bps=500,
            expected_revision=0, reason='Activate V2', approval_reference='R120-V2-CHECK',
        )
        await r118.publish_policy(
            conn, owner, trigger_mode='TOPUP_V2', rate_bps=500,
            expected_revision=0, reason='Activate V2',
            preview_id=pol_prev['preview_id'], fingerprint=pol_prev['fingerprint'],
            approval_reference='R120-V2-CHECK', initial_cutover_approved=True,
        )

    rev_after_spend = await pool.fetchval('SELECT count(*)::bigint FROM ledger WHERE user_id=$1', invitee)
    async with pool.acquire() as conn, conn.transaction():
        prev_v2 = await r120.preview_manual_credit(
            conn, owner, target_user_id=invitee, target_telegram_id=201,
            selector_kind='telegram_id', selector_value='201',
            mode='live', amount=400, unit='darkflow_token',
            reason='Manual promo under TOPUP_V2', expected_revision=rev_after_spend,
        )
        rec_v2 = await r120.confirm_manual_credit(
            conn, owner,
            expected_revision=rev_after_spend, preview_id=prev_v2['preview_id'],
            fingerprint=prev_v2['fingerprint'], request_id=uuid4(),
        )
        prev_demo = await r120.preview_manual_credit(
            conn, owner, target_user_id=invitee, target_telegram_id=201,
            selector_kind='telegram_id', selector_value='201',
            mode='demo', amount=250, unit='darkflow_token',
            reason='Demo promo balance grant', expected_revision=int(rec_v2['wallet_revision']),
        )
        rec_demo = await r120.confirm_manual_credit(
            conn, owner,
            expected_revision=int(rec_v2['wallet_revision']), preview_id=prev_demo['preview_id'],
            fingerprint=prev_demo['fingerprint'], request_id=uuid4(),
        )

    assert await pool.fetchval('SELECT count(*) FROM referral_topup_rewards') == 0
    assert await pool.fetchval('SELECT count(*) FROM referral_rewards') == 0
    assert await pool.fetchval('SELECT count(*) FROM payments WHERE user_id=$1', invitee) == 0
    assert await pool.fetchval("SELECT available FROM wallets WHERE user_id=$1 AND mode='live'", invitee) == 400
    assert await pool.fetchval("SELECT available FROM wallets WHERE user_id=$1 AND mode='demo'", invitee) == 250

    # Step C: Post-commit notification failure preserves credit & avoids false 'sent'; retry & dedup.
    async def failing_sender(_chat_id, _text):
        raise RuntimeError('Telegram timeout with Bearer top-secret-jwt-value')

    fail_res = await r120.deliver_manual_credit_user_notification(pool, failing_sender, rec_v2['outbox_id'])
    assert fail_res['state'] == 'retry_wait'
    assert 'top-secret-jwt-value' not in fail_res['last_error']
    assert '[redacted]' in fail_res['last_error']
    assert await pool.fetchval("SELECT available FROM wallets WHERE user_id=$1 AND mode='live'", invitee) == 400

    sent_calls = []

    async def ok_sender(chat_id, text):
        sent_calls.append((chat_id, text))
        return {'message_id': 777}

    ok_res = await r120.deliver_manual_credit_user_notification(pool, ok_sender, rec_v2['outbox_id'])
    assert ok_res['state'] == 'sent' and ok_res['message_ids'] == [777]
    assert len(sent_calls) == 1 and sent_calls[0][0] == 201 and '+400' in sent_calls[0][1]

    # Duplicate call on already sent outbox must NOT resend.
    dup_res = await r120.deliver_manual_credit_user_notification(pool, ok_sender, rec_v2['outbox_id'])
    assert dup_res['state'] == 'sent' and dup_res['duplicate_prevented'] is True
    assert len(sent_calls) == 1

    # Step D: API129 domain=manual_credit audit adapter (pagination, filtering, tagged SafeAuditValue).
    async with pool.acquire() as conn:
        page1 = await r120.read_manual_credit_audit(conn, limit=2)
        assert len(page1['items']) == 2 and page1['has_more'] is True and page1['next_cursor'] == '2'
        page2 = await r120.read_manual_credit_audit(conn, cursor=page1['next_cursor'], limit=2)
        assert len(page2['items']) == 1 and page2['has_more'] is False and page2['next_cursor'] is None

        filtered = await r120.read_manual_credit_audit(conn, receipt_id=rec_v2['operation_id'], target_id='201')
        assert len(filtered['items']) == 1
        entry = filtered['items'][0]
        assert entry['operation'] == 'finance.manual.credited'
        assert entry['before']['domain'] == 'manual_credit'
        assert entry['after']['domain'] == 'manual_credit'
        assert entry['after']['value']['funding_origin'] == 'PROMOTIONAL'
        assert entry['after']['value']['source_kind'] == 'MANUAL'
        assert entry['after']['value']['referral_eligibility'] == 'INELIGIBLE'
        assert entry['after']['value']['notification_state'] == 'sent'

        # Step E: Reconciliation clean.
        report = await read_report(conn, 100)
        assert report['wallet_mismatches'] == 0
        assert report['funding_mismatches'] == 0
        assert report['referral_obligation_mismatches'] == 0
        assert report['r118_referral_v2_mismatches'] == 0
        assert report['referral_payment_reviews'] == 0


# ---------------------------------------------------------------------------
# Section 4: R1-20.05 Revoke, Concurrency Race, Rollback, DB Trigger & HTTP
# ---------------------------------------------------------------------------

@requires_pg
async def test_r120_05_revoke_concurrency_fault_trigger_and_http(env):
    pool, cfg, svc, owner = env
    ordinary = await _create_accepted_user(svc, 101)
    target = await _create_accepted_user(svc, 201)
    temp_admin = await _create_accepted_user(svc, 301)

    async with pool.acquire() as conn, conn.transaction():
        await conn.execute(
            "INSERT INTO r120_observed_usernames(user_id, current_username, username_observed_at) VALUES($1, 'http_target', now()) "
            "ON CONFLICT (user_id) DO UPDATE SET current_username=EXCLUDED.current_username, username_observed_at=now()",
            target,
        )
        await mutate_admin(
            conn, actor=owner, telegram_id=301, enabled=True,
            expected_revision=0, operation_id=uuid4(), reason='Grant temp admin for revoke test',
        )

    # 1. Role revoked between preview & confirm -> 403 FORBIDDEN, zero writes.
    async with pool.acquire() as conn, conn.transaction():
        p_rev = await r120.preview_manual_credit(
            conn, temp_admin, target_user_id=target, target_telegram_id=201,
            selector_kind='telegram_id', selector_value='201',
            mode='live', amount=60, unit='darkflow_token',
            reason='Before admin revoke', expected_revision=0,
        )
    async with pool.acquire() as conn, conn.transaction():
        await mutate_admin(
            conn, actor=owner, telegram_id=301, enabled=False,
            expected_revision=1, operation_id=uuid4(), reason='Revoke before confirm',
        )
    async with pool.acquire() as conn, conn.transaction():
        with pytest.raises(r120.ManualCreditError) as exc_revoked:
            await r120.confirm_manual_credit(
                conn, temp_admin,
                expected_revision=0, preview_id=p_rev['preview_id'],
                fingerprint=p_rev['fingerprint'], request_id=uuid4(),
            )
        assert exc_revoked.value.code == 'FORBIDDEN' and exc_revoked.value.status == 403
    assert await pool.fetchval('SELECT count(*) FROM manual_credit_receipts') == 0

    # 2. Parallel double confirm race on same preview -> exact 1 credit.
    async with pool.acquire() as conn, conn.transaction():
        p_race = await r120.preview_manual_credit(
            conn, owner, target_user_id=target, target_telegram_id=201,
            selector_kind='telegram_id', selector_value='201',
            mode='live', amount=100, unit='darkflow_token',
            reason='Concurrency race test', expected_revision=0,
        )

    async def _try_confirm():
        async with pool.acquire() as conn, conn.transaction():
            return await r120.confirm_manual_credit(
                conn, owner,
                expected_revision=0, preview_id=p_race['preview_id'],
                fingerprint=p_race['fingerprint'], request_id=uuid4(),
            )

    r_pair = await asyncio.gather(_try_confirm(), _try_confirm(), return_exceptions=True)
    ok_results = [r for r in r_pair if isinstance(r, dict)]
    err_results = [r for r in r_pair if isinstance(r, r120.ManualCreditError)]
    assert len(ok_results) == 1 and len(err_results) == 1
    assert err_results[0].status == 409
    assert await pool.fetchval("SELECT available FROM wallets WHERE user_id=$1 AND mode='live'", target) == 100
    assert await pool.fetchval('SELECT count(*) FROM manual_credit_receipts') == 1

    # 3. DB fault injection rollback leaves 0 partial rows & unconsumed preview.
    async with pool.acquire() as conn, conn.transaction():
        p_fault = await r120.preview_manual_credit(
            conn, owner, target_user_id=target, target_telegram_id=201,
            selector_kind='telegram_id', selector_value='201',
            mode='live', amount=55, unit='darkflow_token',
            reason='Rollback fault injection', expected_revision=1,
        )
    async with pool.acquire() as conn:
        tx = conn.transaction()
        await tx.start()
        try:
            await r120.confirm_manual_credit(
                conn, owner,
                expected_revision=1, preview_id=p_fault['preview_id'],
                fingerprint=p_fault['fingerprint'], request_id=uuid4(),
            )
            await conn.execute('SELECT 1 / 0')
        except asyncpg.DivisionByZeroError:
            await tx.rollback()
    assert await pool.fetchval("SELECT available FROM wallets WHERE user_id=$1 AND mode='live'", target) == 100
    assert await pool.fetchval('SELECT count(*) FROM manual_credit_receipts') == 1
    assert await pool.fetchval('SELECT consumed_operation_id FROM manual_credit_previews WHERE id=$1', r120._parse_uuid(p_fault['preview_id'])) is None

    # 4. Direct illegal SQL INSERT into ledger(kind='manual_credit') without receipt fails DB constraint trigger.
    with pytest.raises(asyncpg.PostgresError):
        await pool.execute(
            "INSERT INTO ledger(id, user_id, mode, event_key, kind, da, dr) "
            "VALUES($1, $2, 'live', $3, 'manual_credit', 50, 0)",
            uuid4(), target, f'manual-credit:{uuid4()}',
        )
    assert await pool.fetchval("SELECT available FROM wallets WHERE user_id=$1 AND mode='live'", target) == 100

    # 5. Full TestClient HTTP tests for API86-API88.
    await sessions(pool, owner, ordinary)
    sent_http = []

    async def fake_sender(chat_id, text):
        sent_http.append((chat_id, text))
        return {'message_id': 888}

    app = _make_r120_app(pool, cfg, sender=fake_sender)
    async with TestClient(TestServer(app)) as client:
        # Non-ADMIN forbidden (403).
        assert (await client.post('/api/v1/admin/manual-credit-targets/resolve', json={'kind': 'telegram_id', 'value': '201'}, headers=USER)).status == 403
        assert (await client.post('/api/v1/admin/manual-credits/preview', json={}, headers=USER)).status == 403
        assert (await client.post('/api/v1/admin/manual-credits/confirm', json={}, headers={**USER, 'Idempotency-Key': str(uuid4())})).status == 403

        # API86 resolve -> 200 and 404.
        r_res = await client.post('/api/v1/admin/manual-credit-targets/resolve', json={'kind': 'username', 'value': '@http_target'}, headers=ADMIN)
        assert r_res.status == 200 and 'X-Request-ID' in r_res.headers
        resolved = _unwrap(await r_res.json())
        assert resolved['target_user_id'] == str(target) and resolved['wallet_revision'] == '1'

        r_miss = await client.post('/api/v1/admin/manual-credit-targets/resolve', json={'kind': 'telegram_id', 'value': '999999'}, headers=ADMIN)
        assert r_miss.status == 404 and (await r_miss.json())['error']['code'] == 'TARGET_NOT_FOUND'

        # API87 preview validation failure & success.
        r_bad_p = await client.post('/api/v1/admin/manual-credits/preview', json={
            'target_user_id': str(target),
            'target_telegram_id': '201',
            'selector_kind': 'telegram_id',
            'selector_value': '201',
            'mode': 'live',
            'amount': 0,
            'unit': 'darkflow_token',
            'reason': 'Invalid zero amount',
            'expected_revision': resolved['wallet_revision'],
        }, headers=ADMIN)
        assert r_bad_p.status == 422

        r_prev = await client.post('/api/v1/admin/manual-credits/preview', json={
            'target_user_id': str(target),
            'target_telegram_id': '201',
            'selector_kind': 'username',
            'selector_value': 'http_target',
            'mode': 'live',
            'amount': 75,
            'unit': 'darkflow_token',
            'reason': 'HTTP API87 valid preview',
            'expected_revision': resolved['wallet_revision'],
        }, headers=ADMIN)
        assert r_prev.status == 200
        prev = _unwrap(await r_prev.json())
        assert prev['before_available'] == 100 and prev['projected_after_available'] == 175

        # API88 missing Idempotency-Key -> 422.
        r_no_idemp = await client.post('/api/v1/admin/manual-credits/confirm', json={
            'expected_revision': prev['expected_revision'],
            'preview_id': prev['preview_id'],
            'fingerprint': prev['fingerprint'],
        }, headers=ADMIN)
        assert r_no_idemp.status == 422

        # API88 economic override fields rejected -> 422.
        for override in ({'amount': 99999}, {'target_user_id': str(ordinary)}, {'mode': 'demo'}, {'reason': 'tamper'}):
            r_ovr = await client.post('/api/v1/admin/manual-credits/confirm', json={
                'expected_revision': prev['expected_revision'],
                'preview_id': prev['preview_id'],
                'fingerprint': prev['fingerprint'],
                **override,
            }, headers={**ADMIN, 'Idempotency-Key': str(uuid4())})
            assert r_ovr.status == 422 and (await r_ovr.json())['error']['code'] == 'INVALID_INPUT'

        # API88 valid confirm -> 200, plus identical Idempotency-Key replay -> 200 replayed=True.
        idemp_key = str(uuid4())
        confirm_body = {
            'expected_revision': prev['expected_revision'],
            'preview_id': prev['preview_id'],
            'fingerprint': prev['fingerprint'],
        }
        r_conf1 = await client.post('/api/v1/admin/manual-credits/confirm', json=confirm_body, headers={**ADMIN, 'Idempotency-Key': idemp_key})
        assert r_conf1.status == 200
        c1 = _unwrap(await r_conf1.json())
        assert c1['amount'] == 75 and c1['after_available'] == 175
        assert c1['funding_origin'] == 'PROMOTIONAL' and c1['replayed'] is False
        assert c1['notification']['delivery_purpose'] == 'user_direct'

        r_conf2 = await client.post('/api/v1/admin/manual-credits/confirm', json=confirm_body, headers={**ADMIN, 'Idempotency-Key': idemp_key})
        assert r_conf2.status == 200
        c2 = _unwrap(await r_conf2.json())
        assert c2['operation_id'] == c1['operation_id'] and c2['replayed'] is True
        assert await pool.fetchval("SELECT available FROM wallets WHERE user_id=$1 AND mode='live'", target) == 175

        # Same Idempotency-Key with mismatched preview -> 409 IDEMPOTENCY_CONFLICT.
        r_conf3 = await client.post('/api/v1/admin/manual-credits/confirm', json={
            'expected_revision': '1',
            'preview_id': str(uuid4()),
            'fingerprint': prev['fingerprint'],
        }, headers={**ADMIN, 'Idempotency-Key': idemp_key})
        assert r_conf3.status == 409 and (await r_conf3.json())['error']['code'] == 'IDEMPOTENCY_CONFLICT'
