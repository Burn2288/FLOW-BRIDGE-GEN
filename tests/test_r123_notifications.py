"""R1-23 Canonical Domain Events, Notification Routing, Outbox, and Delivery Lifecycle test suite.

Covers R1-23.01..R1-23.05 and AC23:
- Route policy CRUD, 6 product categories + 4 generation kinds x 3 outcomes, override/disable/default precedence,
  validation rejections, int64 decimal string fidelity, CAS 409, revoked/non-ADMIN 403;
- Canonical domain_events + transactional outbox, payment.credited -> finance.topup.credited normalization,
  proven generation kind enforcement, finance.manual.credited isolation (user_direct only), rollback & route pinning;
- Owner-approved synthetic test targets & API113 test-send (202 pending, zero business side effects);
- Fenced outbox delivery lifecycle (network outside TX, duplicate claim prevention, stale fence 409, RetryAfter
  + 10/60/300/1800 backoff, max 5 attempts / 24h deadline, non-recursive operations.delivery_failed, sent
  idempotency, unknown timeout -> 0 auto-retries, lease recovery, API125 evidence-based reconcile);
- Strict payload minimization (no secrets/tokens/initData/URLs/prompts/bodies) & commit isolation + HTTP API111..114/125.
"""
import asyncio
from dataclasses import replace
from datetime import datetime, timedelta, timezone
import os
from uuid import UUID, uuid4

from aiohttp import web
from aiohttp.test_utils import TestClient, TestServer
import asyncpg
import pytest

from elevenbot import r123_notifications as r123
from elevenbot.admin_authority import mutate_admin
from elevenbot.core import ConsentRequired, Rejected, Service
from miniapp.backend.r123_notifications import register_r123_notifications
from miniapp.backend.session_security import bearer, scoped_hash
from miniapp.backend.web import create_app
from test_r111_integration import ADMIN, USER, sessions


_HAS_DISPOSABLE_PG = os.environ.get('DISPOSABLE_POSTGRES_CONFIRM') == 'YES'
requires_pg = pytest.mark.skipif(not _HAS_DISPOSABLE_PG, reason='Disposable PostgreSQL not configured')

SYNTHETIC_GROUP_1 = '-1002345678901234567'  # exceeds JS safe integer to prove decimal string int64 fidelity
SYNTHETIC_GROUP_2 = '-1009876543210'


def _unwrap(body):
    return body['data'] if isinstance(body, dict) and 'data' in body else body


def _make_r123_app(pool, cfg, *, view=None):
    """Build aiohttp app with R1-23 mounted cleanly even before web.py wiring."""
    from elevenbot.admin_authority import current_capabilities
    from elevenbot.admission import is_admitted

    app = create_app(pool, cfg, view=view)
    if any(r.canonical == '/api/v1/admin/notification-routes' for r in app.router.resources()):
        return app

    service = Service(pool, cfg)
    r123_sub = web.Application(client_max_size=12 * 1024)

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

    register_r123_notifications(r123_sub, pool, cfg, account)

    @web.middleware
    async def r123_dispatch(request, handler):
        if request.path.startswith((
            '/api/v1/admin/notification-routes',
            '/api/v1/admin/notification-deliveries',
        )):
            match = await r123_sub.router.resolve(request)
            if match.http_exception is not None:
                raise match.http_exception
            request._match_info = match
            return await match.handler(request)
        return await handler(request)

    app.middlewares.append(r123_dispatch)
    return app


# ---------------------------------------------------------------------------
# Section 1: Pure Unit Tests (Payload Sanitization & Validation, no PG)
# ---------------------------------------------------------------------------

def test_r123_01_pure_sanitization_and_selector_validation():
    toxic = {
        'amount': '500',
        'credits': 100,
        'unit': 'darkflow_token',
        'currency': 'RUB',
        'kind': 'image',
        'model_id': 'anymodel/flux',
        'status': 'succeeded',
        'bot_token': '123456789:ABCDEFGH_SECRET_TOKEN_XYZ',
        'api_key': 'sk-live-secret',
        'secret': 'topsecret',
        'initData': 'auth_date=123&query_id=456&hash=deadbeef',
        'bearer_token': 'Bearer abcdef',
        'launch_url': 'https://miniapp.example.invalid/launch?token=1',
        'raw_webhook': '{"card":"4111"}',
        'prompt': 'Full secret user prompt text',
        'media_url': 'https://storage.example.invalid/private/img.png',
        'download_url': 'https://storage.example.invalid/dl/1',
        'report_body': 'Private user support description',
        'safe_reason': 'https://evil.example/leak',  # forbidden URL pattern inside allowlisted key
        'code': '123456789:ABCDEFGHIJKLMNOPQRSTUVWXYZ',  # forbidden bot token pattern inside allowlisted key
    }
    safe = r123.sanitize_safe_payload('generation.succeeded', toxic)
    assert safe == {
        'amount': '500',
        'credits': 100,
        'unit': 'darkflow_token',
        'currency': 'RUB',
        'kind': 'image',
        'model_id': 'anymodel/flux',
        'status': 'succeeded',
    }

    rendered = r123.format_notification_text(
        {'id': str(uuid4()), 'delivery_purpose': 'admin_group', 'is_synthetic': False},
        {'event_type': 'generation.succeeded', 'kind': 'image', 'aggregate_id': 'job-1', 'safe_payload': safe},
    )
    for leaked in ('ABCDEFGH_SECRET', 'sk-live', 'topsecret', 'auth_date', 'Bearer', 'Full secret', 'Private user', 'https://'):
        assert leaked not in rendered

    # Selector validation checks (no DB needed)
    assert r123._validate_selector('__default__', None) == ('__default__', None)
    assert r123._validate_selector('generation.succeeded', 'music') == ('generation.succeeded', 'music')
    with pytest.raises(r123.NotificationError) as e1:
        r123._validate_selector('generation.failed', None)
    assert e1.value.code == 'INVALID_EVENT_SELECTOR'
    with pytest.raises(r123.NotificationError) as e2:
        r123._validate_selector('finance.manual.credited', None)
    assert e2.value.code == 'UNKNOWN_EVENT'
    with pytest.raises(r123.NotificationError) as e3:
        r123._validate_selector('finance.topup.credited', 'image')
    assert e3.value.code == 'INVALID_EVENT_SELECTOR'

    # Evidence validation checks
    for weak in ('ok', 'unknown', 'manual', '   ', 'ab:1', 'justlettersonly'):
        with pytest.raises(r123.NotificationError) as ew:
            r123._validate_evidence_ref(weak)
        assert ew.value.code == 'INSUFFICIENT_EVIDENCE'
    assert r123._validate_evidence_ref('tg-msg:99887766') == 'tg-msg:99887766'


# ---------------------------------------------------------------------------
# Section 2: R1-23.01 Route Policy, Precedence, CAS, Int64 & Authority
# ---------------------------------------------------------------------------

@requires_pg
async def test_r123_02_route_policy_precedence_validation_cas_and_authority(env):
    pool, cfg, svc, owner = env
    ordinary = await svc.identity(101)
    await svc.accept(ordinary)
    second_admin = await svc.identity(102)
    await svc.accept(second_admin)
    async with pool.acquire() as conn, conn.transaction():
        await mutate_admin(conn, actor=owner, telegram_id=102, enabled=True, expected_revision=0, operation_id=uuid4(), reason='grant second admin')

    # Baseline rev-0 has no routes and resolves to suppressed/no_route.
    async with pool.acquire() as conn:
        baseline = await r123.get_notification_routes(conn, owner)
        assert baseline['revision'] == '0'
        assert baseline['routes'] == []
        assert baseline['configured_status'] == 'unconfigured'
        res_empty = await r123.resolve_route(conn, 'finance.topup.credited')
        assert res_empty['resolved'] is False and res_empty['suppressed_reason'] == 'no_route'

        # Non-ADMIN denied
        with pytest.raises(r123.NotificationError) as e_non_admin:
            await r123.put_notification_routes(
                conn, ordinary, expected_revision=0, routes=[], reason='unauthorized attempt',
            )
        assert e_non_admin.value.status == 403

    # Publish routes covering all 6 product categories + 4 generation kinds x 3 outcomes + default + explicit disabled override.
    batch = [
        {'event_family': '__default__', 'kind': None, 'enabled': True, 'group_id': SYNTHETIC_GROUP_1, 'thread_id': 11},
        {'event_family': 'finance.topup.credited', 'kind': None, 'enabled': True, 'group_id': SYNTHETIC_GROUP_2, 'thread_id': 22},
        {'event_family': 'payment.failed', 'kind': None, 'enabled': True, 'group_id': SYNTHETIC_GROUP_2, 'thread_id': 23},
        {'event_family': 'payment.reconciliation_required', 'kind': None, 'enabled': True, 'group_id': SYNTHETIC_GROUP_2, 'thread_id': 24},
        {'event_family': 'support.ticket_created', 'kind': None, 'enabled': True, 'group_id': SYNTHETIC_GROUP_2, 'thread_id': 25},
        {'event_family': 'support.reply_recorded', 'kind': None, 'enabled': False, 'group_id': None, 'thread_id': None},
        {'event_family': 'operations.delivery_failed', 'kind': None, 'enabled': True, 'group_id': SYNTHETIC_GROUP_1, 'thread_id': None},
    ]
    for outcome in ('generation.succeeded', 'generation.failed', 'generation.uncertain'):
        for kind in ('image', 'video', 'audio', 'music'):
            # Disable audio.failed explicitly to verify zero fallback to __default__!
            if outcome == 'generation.failed' and kind == 'audio':
                batch.append({'event_family': outcome, 'kind': kind, 'enabled': False, 'group_id': None, 'thread_id': None})
            elif outcome == 'generation.succeeded' and kind == 'image':
                batch.append({'event_family': outcome, 'kind': kind, 'enabled': True, 'group_id': SYNTHETIC_GROUP_2, 'thread_id': 31})
            # Leave other combinations omitted so they fall back to __default__.

    async with pool.acquire() as conn, conn.transaction():
        pub1 = await r123.put_notification_routes(
            conn, owner, expected_revision=0, routes=batch, reason='Initial synthetic routes', operation_id=uuid4(),
        )
        assert pub1['revision'] == '1'
        assert pub1['configured_status'] == 'configured_unverified'
        default_dto = next(r for r in pub1['routes'] if r['is_default'])
        assert default_dto['group_id'] == SYNTHETIC_GROUP_1 and isinstance(default_dto['group_id'], str)
        assert default_dto['thread_id'] == 11

        # Precedence checks:
        r_override = await r123.resolve_route(conn, 'generation.succeeded', 'image')
        assert r_override['resolved'] is True and r_override['group_id'] == int(SYNTHETIC_GROUP_2) and r_override['thread_id'] == 31
        r_disabled = await r123.resolve_route(conn, 'generation.failed', 'audio')
        assert r_disabled['resolved'] is False and r_disabled['suppressed_reason'] == 'override_disabled'
        r_fallback = await r123.resolve_route(conn, 'generation.uncertain', 'music')
        assert r_fallback['resolved'] is True and r_fallback['is_default'] is True and r_fallback['group_id'] == int(SYNTHETIC_GROUP_1)

    # Validation rejections (positive group_id, 0/negative thread_id, topic without group, unknown family,
    # finance.manual.credited, missing generation kind, non-null kind on non-generation, duplicate selector).
    invalid_batches = [
        ([{'event_family': '__default__', 'kind': None, 'enabled': True, 'group_id': 12345, 'thread_id': None}], 'INVALID_GROUP_OR_TOPIC'),
        ([{'event_family': '__default__', 'kind': None, 'enabled': True, 'group_id': SYNTHETIC_GROUP_1, 'thread_id': 0}], 'INVALID_GROUP_OR_TOPIC'),
        ([{'event_family': '__default__', 'kind': None, 'enabled': True, 'group_id': SYNTHETIC_GROUP_1, 'thread_id': -5}], 'INVALID_GROUP_OR_TOPIC'),
        ([{'event_family': '__default__', 'kind': None, 'enabled': False, 'group_id': None, 'thread_id': 5}], 'INVALID_GROUP_OR_TOPIC'),
        ([{'event_family': 'finance.manual.credited', 'kind': None, 'enabled': True, 'group_id': SYNTHETIC_GROUP_1, 'thread_id': None}], 'UNKNOWN_EVENT'),
        ([{'event_family': 'unknown.event', 'kind': None, 'enabled': True, 'group_id': SYNTHETIC_GROUP_1, 'thread_id': None}], 'UNKNOWN_EVENT'),
        ([{'event_family': 'generation.succeeded', 'kind': None, 'enabled': True, 'group_id': SYNTHETIC_GROUP_1, 'thread_id': None}], 'INVALID_EVENT_SELECTOR'),
        ([{'event_family': 'finance.topup.credited', 'kind': 'image', 'enabled': True, 'group_id': SYNTHETIC_GROUP_1, 'thread_id': None}], 'INVALID_EVENT_SELECTOR'),
        ([
            {'event_family': 'payment.failed', 'kind': None, 'enabled': True, 'group_id': SYNTHETIC_GROUP_1, 'thread_id': None},
            {'event_family': 'payment.failed', 'kind': None, 'enabled': False, 'group_id': None, 'thread_id': None},
        ], 'INVALID_EVENT_SELECTOR'),
    ]
    async with pool.acquire() as conn:
        for bad_routes, expected_code in invalid_batches:
            with pytest.raises(r123.NotificationError) as exc_bad:
                await r123.put_notification_routes(
                    conn, owner, expected_revision=1, routes=bad_routes, reason='Invalid batch test',
                )
            assert exc_bad.value.code == expected_code

    # Concurrent CAS: two admins racing at expected_revision=1 -> strictly 1 succeeds, 1 gets REVISION_CONFLICT (409).
    async def race_put(actor_uid, gid):
        async with pool.acquire() as c, c.transaction():
            return await r123.put_notification_routes(
                c, actor_uid, expected_revision=1,
                routes=[{'event_family': '__default__', 'kind': None, 'enabled': True, 'group_id': gid, 'thread_id': None}],
                reason=f'Race update {gid}',
            )

    res_a, res_b = await asyncio.gather(
        race_put(owner, SYNTHETIC_GROUP_1),
        race_put(second_admin, SYNTHETIC_GROUP_2),
        return_exceptions=True,
    )
    ok_res = [r for r in (res_a, res_b) if isinstance(r, dict)]
    err_res = [r for r in (res_a, res_b) if isinstance(r, Exception)]
    assert len(ok_res) == 1 and ok_res[0]['revision'] == '2'
    assert len(err_res) == 1 and isinstance(err_res[0], r123.NotificationError) and err_res[0].code == 'REVISION_CONFLICT'

    # Revoked ADMIN denied (403)
    async with pool.acquire() as conn, conn.transaction():
        await mutate_admin(conn, actor=owner, telegram_id=102, enabled=False, expected_revision=1, operation_id=uuid4(), reason='revoke second admin')
    async with pool.acquire() as conn:
        with pytest.raises(r123.NotificationError) as exc_revoked:
            await r123.put_notification_routes(
                conn, second_admin, expected_revision=2, routes=[], reason='After revoke',
            )
        assert exc_revoked.value.status == 403

    # DB immutability guards
    with pytest.raises(asyncpg.PostgresError):
        await pool.execute("DELETE FROM notification_route_versions")
    with pytest.raises(asyncpg.PostgresError):
        await pool.execute("UPDATE notification_route_versions SET group_id=-999 WHERE state='published'")


# ---------------------------------------------------------------------------
# Section 3: R1-23.02 Canonical Event Producers & Transactional Outbox
# ---------------------------------------------------------------------------

@requires_pg
async def test_r123_03_canonical_events_normalization_rollback_and_pinned_route(env):
    pool, cfg, svc, owner = env
    user = await svc.identity(201)
    await svc.accept(user)

    # Configure rev-1 default -> SYNTHETIC_GROUP_1:10 and image.succeeded -> SYNTHETIC_GROUP_2:20
    async with pool.acquire() as conn, conn.transaction():
        await r123.put_notification_routes(
            conn, owner, expected_revision=0,
            routes=[
                {'event_family': '__default__', 'kind': None, 'enabled': True, 'group_id': SYNTHETIC_GROUP_1, 'thread_id': 10},
                {'event_family': 'generation.succeeded', 'kind': 'image', 'enabled': True, 'group_id': SYNTHETIC_GROUP_2, 'thread_id': 20},
            ],
            reason='Pin test routes',
        )

    # 1. Legacy payment.credited normalizes -> finance.topup.credited preserving source_key & deduplicating.
    pay_id = uuid4()
    async with pool.acquire() as conn, conn.transaction():
        ev1 = await r123.record_domain_event_and_enqueue(
            conn,
            event_type='payment.credited',
            aggregate_type='payment',
            aggregate_id=str(pay_id),
            source_key=f'topup:{pay_id}',
            user_id=user,
            raw_payload={'payment_id': str(pay_id), 'credits': 1000, 'bot_token': 'SECRET'},
        )
        ev1_dup = await r123.record_domain_event_and_enqueue(
            conn,
            event_type='finance.topup.credited',
            aggregate_type='payment',
            aggregate_id=str(pay_id),
            source_key=f'topup:{pay_id}',
            user_id=user,
            raw_payload={'payment_id': str(pay_id), 'credits': 1000},
        )
    assert ev1['event_type'] == 'finance.topup.credited' and ev1['duplicate'] is False
    assert ev1_dup['duplicate'] is True and ev1_dup['outbox_id'] == ev1['outbox_id']
    assert await pool.fetchval('SELECT count(*) FROM domain_events WHERE source_key=$1', f'topup:{pay_id}') == 1
    assert await pool.fetchval('SELECT count(*) FROM notification_outbox WHERE event_id=$1', UUID(ev1['event_id'])) == 1

    # 2. All 4 generation kinds + missing kind failure + support + payment failure/review.
    async with pool.acquire() as conn, conn.transaction():
        with pytest.raises(r123.NotificationError) as e_missing_kind:
            await r123.record_domain_event_and_enqueue(
                conn,
                event_type='generation.succeeded',
                kind=None,
                aggregate_type='task_quote',
                aggregate_id=str(uuid4()),
                source_key=f'missing-kind:{uuid4()}',
                user_id=user,
            )
        assert e_missing_kind.value.code == 'INVALID_EVENT_SELECTOR'

        for kind in ('image', 'video', 'audio', 'music'):
            g = await r123.record_domain_event_and_enqueue(
                conn,
                event_type='generation.succeeded',
                kind=kind,
                aggregate_type='task_quote',
                aggregate_id=f'job-{kind}',
                source_key=f'gen:{kind}:1',
                user_id=user,
                raw_payload={'kind': kind, 'model_id': f'm-{kind}'},
            )
            assert g['kind'] == kind and g['state'] == 'pending'

        for etype in ('payment.failed', 'payment.reconciliation_required', 'support.ticket_created', 'support.reply_recorded'):
            ev = await r123.record_domain_event_and_enqueue(
                conn,
                event_type=etype,
                aggregate_type='entity',
                aggregate_id=f'id-{etype}',
                source_key=f'key:{etype}',
                user_id=user,
            )
            assert ev['event_type'] == etype and ev['state'] == 'pending'

        # finance.manual.credited strictly user_direct only (never admin_group!).
        with pytest.raises(r123.NotificationError):
            await r123.record_domain_event_and_enqueue(
                conn,
                event_type='finance.manual.credited',
                aggregate_type='manual_credit',
                aggregate_id=str(uuid4()),
                source_key=f'manual-bad:{uuid4()}',
                user_id=user,
                delivery_purpose='admin_group',
            )
        manual_ev = await r123.record_domain_event_and_enqueue(
            conn,
            event_type='finance.manual.credited',
            aggregate_type='manual_credit',
            aggregate_id=str(uuid4()),
            source_key=f'manual-ok:{uuid4()}',
            user_id=user,
            raw_payload={'amount': '50', 'unit': 'darkflow_token'},
        )
        assert manual_ev['target_chat_id'] == '201'  # user's positive Telegram chat ID, NOT negative admin group!

    # 3. Rollback before commit leaves 0 domain_events & 0 notification_outbox rows.
    rb_key = f'rollback:{uuid4()}'
    try:
        async with pool.acquire() as conn, conn.transaction():
            await r123.record_domain_event_and_enqueue(
                conn,
                event_type='payment.failed',
                aggregate_type='payment',
                aggregate_id=str(uuid4()),
                source_key=rb_key,
                user_id=user,
            )
            raise RuntimeError('simulated tx rollback')
    except RuntimeError:
        pass
    assert await pool.fetchval('SELECT count(*) FROM domain_events WHERE source_key=$1', rb_key) == 0

    # 4. Updating routes later does NOT mutate already queued outbox target_chat_id / route_version_id!
    queued_img = await pool.fetchrow(
        "SELECT o.id, o.route_version_id, o.route_revision, o.target_chat_id, o.target_thread_id FROM notification_outbox o JOIN domain_events e ON e.id=o.event_id WHERE e.source_key='gen:image:1'"
    )
    async with pool.acquire() as conn, conn.transaction():
        await r123.put_notification_routes(
            conn, owner, expected_revision=1,
            routes=[{'event_family': '__default__', 'kind': None, 'enabled': True, 'group_id': SYNTHETIC_GROUP_1, 'thread_id': 99}],
            reason='Update routes after enqueue',
        )
    after_img = await pool.fetchrow(
        'SELECT route_version_id, route_revision, target_chat_id, target_thread_id FROM notification_outbox WHERE id=$1',
        queued_img['id'],
    )
    assert dict(after_img) == {
        'route_version_id': queued_img['route_version_id'],
        'route_revision': queued_img['route_revision'],
        'target_chat_id': queued_img['target_chat_id'],
        'target_thread_id': queued_img['target_thread_id'],
    }


# ---------------------------------------------------------------------------
# Section 4: R1-23.03 Approved Test Targets & Synthetic API113 Test-Send
# ---------------------------------------------------------------------------

@requires_pg
async def test_r123_04_approved_test_targets_and_synthetic_api113(env):
    pool, cfg, svc, owner = env
    ordinary_admin = await svc.identity(102)
    await svc.accept(ordinary_admin)
    async with pool.acquire() as conn, conn.transaction():
        await mutate_admin(conn, actor=owner, telegram_id=102, enabled=True, expected_revision=0, operation_id=uuid4(), reason='ordinary admin')

    # Initially empty approved test targets.
    assert await pool.fetchval('SELECT count(*) FROM notification_approved_test_targets') == 0

    # Configure route -> SYNTHETIC_GROUP_1, thread_id=5
    async with pool.acquire() as conn, conn.transaction():
        await r123.put_notification_routes(
            conn, owner, expected_revision=0,
            routes=[{'event_family': '__default__', 'kind': None, 'enabled': True, 'group_id': SYNTHETIC_GROUP_1, 'thread_id': 5}],
            reason='Route for synthetic test',
        )

    # Unapproved target rejected (403 TARGET_NOT_APPROVED); non-owner cannot register target.
    async with pool.acquire() as conn:
        with pytest.raises(r123.NotificationError) as e_unapp:
            await r123.request_route_test_send(
                conn, owner, event_family='__default__', target_revision=1, operation_id=uuid4(),
            )
        assert e_unapp.value.code == 'TARGET_NOT_APPROVED' and e_unapp.value.status == 403

        with pytest.raises(r123.NotificationError) as e_non_owner:
            await r123.register_approved_test_target(
                conn, ordinary_admin, group_id=SYNTHETIC_GROUP_1, thread_id=5,
                label='Not owner', approval_reference='REF-NON-OWNER',
            )
        assert e_non_owner.value.status == 403

    # Owner registers wrong thread (thread_id=6) -> still rejected for route with thread_id=5!
    async with pool.acquire() as conn, conn.transaction():
        await r123.register_approved_test_target(
            conn, owner, group_id=SYNTHETIC_GROUP_1, thread_id=6,
            label='Wrong thread', approval_reference='REF-THREAD-6',
        )
    async with pool.acquire() as conn:
        with pytest.raises(r123.NotificationError) as e_wrong_t:
            await r123.request_route_test_send(conn, owner, event_family='__default__', target_revision=1)
        assert e_wrong_t.value.code == 'TARGET_NOT_APPROVED'

        # Stale target_revision rejected (409)
        with pytest.raises(r123.NotificationError) as e_stale:
            await r123.request_route_test_send(conn, owner, event_family='__default__', target_revision=0)
        assert e_stale.value.code == 'REVISION_CONFLICT'

    # Register exact (SYNTHETIC_GROUP_1, thread_id=5) -> succeeds (pending, is_synthetic=True, 0 business rows!)
    async with pool.acquire() as conn, conn.transaction():
        await r123.register_approved_test_target(
            conn, owner, group_id=SYNTHETIC_GROUP_1, thread_id=5,
            label='Approved synthetic topic', approval_reference='REF-THREAD-5',
        )
        res = await r123.request_route_test_send(
            conn, ordinary_admin, event_family='__default__', target_revision=1, operation_id=uuid4(),
        )
    assert res['state'] == 'pending' and res['is_synthetic'] is True
    assert res['target_chat_id'] == SYNTHETIC_GROUP_1 and res['target_thread_id'] == 5
    assert await pool.fetchval('SELECT count(*) FROM payments') == 0
    assert await pool.fetchval('SELECT count(*) FROM task_price_quotes') == 0
    assert await pool.fetchval('SELECT count(*) FROM support_tickets') == 0

    # Deactivating target blocks subsequent test-sends; revoked admin blocked.
    async with pool.acquire() as conn, conn.transaction():
        await r123.deactivate_approved_test_target(conn, owner, approval_reference='REF-THREAD-5')
        await mutate_admin(conn, actor=owner, telegram_id=102, enabled=False, expected_revision=1, operation_id=uuid4(), reason='revoke')
    async with pool.acquire() as conn:
        with pytest.raises(r123.NotificationError) as e_deact:
            await r123.request_route_test_send(conn, owner, event_family='__default__', target_revision=1)
        assert e_deact.value.code == 'TARGET_NOT_APPROVED'
        with pytest.raises(r123.NotificationError) as e_rev:
            await r123.request_route_test_send(conn, ordinary_admin, event_family='__default__', target_revision=1)
        assert e_rev.value.status == 403


# ---------------------------------------------------------------------------
# Section 5: R1-23.04 Delivery Lifecycle, Fencing, Backoff, Unknown & API125
# ---------------------------------------------------------------------------

@requires_pg
async def test_r123_05_delivery_lifecycle_fencing_backoff_unknown_and_reconcile(env):
    pool, cfg, svc, owner = env
    base_now = datetime.now(timezone.utc).replace(microsecond=0) + timedelta(seconds=5)

    async with pool.acquire() as conn, conn.transaction():
        await r123.put_notification_routes(
            conn, owner, expected_revision=0,
            routes=[{'event_family': '__default__', 'kind': None, 'enabled': True, 'group_id': SYNTHETIC_GROUP_1, 'thread_id': 7}],
            reason='Delivery lifecycle route',
        )

    # Enqueue 4 distinct events:
    # ev_ok: sent + restart check + stale fence check + network outside TX check
    # ev_retry: RetryAfter + 10/60/300/1800 backoff + exhaustion -> failed + non-recursive diagnostic
    # ev_timeout: network TimeoutError -> unknown (0 auto-retries) + API125 reconcile sent & not_sent
    # ev_lease: expired sending lease -> unknown
    async with pool.acquire() as conn, conn.transaction():
        ev_ok = await r123.record_domain_event_and_enqueue(
            conn, event_type='finance.topup.credited', aggregate_type='pay', aggregate_id='ok-1',
            source_key='life:ok-1', raw_payload={'credits': 100},
        )
    # 1. Duplicate worker claim prevention & stale fence rejection & network outside TX
    async def claim_once():
        async with pool.acquire() as c, c.transaction():
            return await r123.claim_next_delivery(c, now=base_now)

    claimed_1, claimed_2 = await asyncio.gather(claim_once(), claim_once())
    winners = [c for c in (claimed_1, claimed_2) if c is not None]
    assert len(winners) == 1 and winners[0]['id'] == UUID(ev_ok['outbox_id'])

    # Stale fence rejected (409); valid fence completes -> sent; restart never resends!
    with pytest.raises(r123.NotificationError) as e_fence:
        await r123.complete_delivery_attempt(pool, winners[0]['id'], uuid4(), outcome='sent', message_ids=[111])
    assert e_fence.value.code == 'REVISION_CONFLICT'

    sent_res = await r123.complete_delivery_attempt(pool, winners[0]['id'], winners[0]['fence'], outcome='sent', message_ids=[111], now=base_now)
    assert sent_res['state'] == 'sent'
    assert await r123.process_one_delivery(pool, lambda _: pytest.fail('sent item must never resend'), now=base_now) is None
    with pytest.raises(asyncpg.PostgresError):
        await pool.execute("UPDATE notification_outbox SET state='pending' WHERE id=$1", UUID(ev_ok['outbox_id']))

    # 2. Network send runs strictly OUTSIDE DB transaction; RetryAfter + backoff + max 5 attempts -> failed + non-recursive diagnostic
    async with pool.acquire() as conn, conn.transaction():
        ev_retry = await r123.record_domain_event_and_enqueue(
            conn, event_type='payment.failed', aggregate_type='pay', aggregate_id='retry-1',
            source_key='life:retry-1', raw_payload={'error_code': 'GATEWAY_502'},
        )
        await conn.execute('UPDATE notification_outbox SET next_at=$2 WHERE id=$1',
                           UUID(ev_retry['outbox_id']), base_now)

    class _RetryAfterErr(Exception):
        def __init__(self, secs):
            self.retry_after = secs
            self.error_code = 'FLOOD_WAIT'

    async def sender_outside_tx(item):
        # Verify no connection lock/tx blocks concurrent read on the same outbox row from another connection!
        async with pool.acquire() as probe_conn:
            row = await probe_conn.fetchrow('SELECT state FROM notification_outbox WHERE id=$1 FOR UPDATE NOWAIT', item['id'])
            assert row['state'] == 'sending'
        if item['attempt_no'] == 1:
            raise _RetryAfterErr(45)  # overrides 10s base backoff -> +45s
        raise _RetryAfterErr(0)

    # Attempt 1: RetryAfter(45) overrides 10s
    r1 = await r123.process_one_delivery(pool, sender_outside_tx, now=base_now, max_jitter=0)
    assert r1['state'] == 'retry_wait'
    assert datetime.fromisoformat(r1['next_at']) == base_now + timedelta(seconds=45)

    # Attempts 2, 3, 4: exact 60s, 300s, 1800s backoffs; Attempt 5 -> terminal failed + diagnostic event!
    cur_t = base_now + timedelta(seconds=45)
    for expected_delay in (60, 300, 1800):
        res = await r123.process_one_delivery(pool, sender_outside_tx, now=cur_t, max_jitter=0)
        assert res['state'] == 'retry_wait'
        assert datetime.fromisoformat(res['next_at']) == cur_t + timedelta(seconds=expected_delay)
        cur_t += timedelta(seconds=expected_delay)

    r5 = await r123.process_one_delivery(pool, sender_outside_tx, now=cur_t, max_jitter=0)
    assert r5['state'] == 'failed' and r5['attempts'] == 5
    assert r5['diagnostic_delivery'] is not None
    assert r5['diagnostic_delivery']['event_type'] == 'operations.delivery_failed'

    # Fail the diagnostic delivery itself permanently -> MUST NOT emit a recursive diagnostic event!
    diag_id = UUID(r5['diagnostic_delivery']['outbox_id'])
    async def sender_permanent_reject(_):
        return {'outcome': 'rejected', 'error_code': 'CHAT_NOT_FOUND'}

    r_diag = await r123.process_one_delivery(pool, sender_permanent_reject, now=cur_t + timedelta(seconds=1), max_jitter=0)
    assert r_diag['id'] == str(diag_id) and r_diag['state'] == 'failed'
    assert r_diag['diagnostic_delivery'] is None
    assert await pool.fetchval("SELECT count(*) FROM domain_events WHERE event_type='operations.delivery_failed'") == 1

    # 3. Network TimeoutError -> unknown (0 auto-retries) + API125 reconcile ('sent' & 'not_sent')
    async with pool.acquire() as conn, conn.transaction():
        ev_unk = await r123.record_domain_event_and_enqueue(
            conn, event_type='support.ticket_created', aggregate_type='ticket', aggregate_id='unk-1',
            source_key='life:unk-1',
        )
        await conn.execute('UPDATE notification_outbox SET next_at=$2 WHERE id=$1', UUID(ev_unk['outbox_id']), base_now)

    async def sender_timeout(_):
        raise TimeoutError('lost telegram response')

    unk_res = await r123.process_one_delivery(pool, sender_timeout, now=base_now)
    assert unk_res['state'] == 'unknown' and unk_res['attempts'] == 1
    assert await r123.process_one_delivery(pool, lambda _: pytest.fail('unknown must never auto-retry'), now=base_now + timedelta(hours=1)) is None

    # API125 without durable authoritative evidence -> 422 INSUFFICIENT_EVIDENCE (unknown preserved)
    async with pool.acquire() as conn, conn.transaction():
        with pytest.raises(r123.NotificationError) as err_no_ev:
            await r123.reconcile_notification_delivery(
                conn, owner, ev_unk['outbox_id'],
                expected_revision=int(unk_res['revision']),
                confirmed_outcome='not_sent',
                evidence_ref='tg-audit:checked-group-absent-101',
                reason='No durable evidence recorded yet',
                operation_id=uuid4(),
                now=base_now + timedelta(minutes=1),
            )
        assert err_no_ev.value.code == 'INSUFFICIENT_EVIDENCE' and err_no_ev.value.status == 422

    # Record durable not_sent evidence & API125 reconcile not_sent -> retry_wait -> resend -> timeout -> unknown -> reconcile sent -> sent
    async with pool.acquire() as conn, conn.transaction():
        await r123.record_delivery_evidence(
            conn,
            outbox_id=ev_unk['outbox_id'],
            evidence_ref='tg-audit:checked-group-absent-101',
            verified_outcome='not_sent',
            source_kind='admin_chat_audit',
            recorded_by_user_id=owner,
            now=base_now + timedelta(minutes=1, seconds=30),
        )
        rec_not_sent = await r123.reconcile_notification_delivery(
            conn, owner, ev_unk['outbox_id'],
            expected_revision=int(unk_res['revision']),
            confirmed_outcome='not_sent',
            evidence_ref='tg-audit:checked-group-absent-101',
            reason='Verified message was not delivered',
            operation_id=uuid4(),
            now=base_now + timedelta(minutes=2),
        )
    assert rec_not_sent['state'] == 'retry_wait'

    # Re-deliver -> timeout again -> unknown -> record sent evidence -> reconcile confirmed_outcome='sent' -> sent
    unk2 = await r123.process_one_delivery(pool, sender_timeout, now=base_now + timedelta(minutes=3))
    assert unk2['state'] == 'unknown' and unk2['attempts'] == 2
    async with pool.acquire() as conn, conn.transaction():
        await r123.record_delivery_evidence(
            conn,
            outbox_id=ev_unk['outbox_id'],
            evidence_ref='tg-msg:55443322',
            verified_outcome='sent',
            source_kind='telegram_receipt',
            message_ids=[55443322],
            recorded_by_user_id=owner,
            now=base_now + timedelta(minutes=3, seconds=30),
        )
        rec_sent = await r123.reconcile_notification_delivery(
            conn, owner, ev_unk['outbox_id'],
            expected_revision=int(unk2['revision']),
            confirmed_outcome='sent',
            evidence_ref='tg-msg:55443322',
            reason='Confirmed present in Telegram group',
            operation_id=uuid4(),
            now=base_now + timedelta(minutes=4),
        )
    assert rec_sent['state'] == 'sent' and rec_sent['message_ids'] == ['55443322']
    assert await r123.process_one_delivery(pool, lambda _: pytest.fail('reconciled sent must never resend'), now=base_now + timedelta(minutes=5)) is None

    # 4. Expired 'sending' lease -> 'unknown' (never blind resend!)
    lease_now = datetime.now(timezone.utc).replace(microsecond=0) + timedelta(seconds=5)
    async with pool.acquire() as conn, conn.transaction():
        ev_lease = await r123.record_domain_event_and_enqueue(
            conn, event_type='generation.uncertain', kind='video', aggregate_type='quote', aggregate_id='lease-1',
            source_key='life:lease-1',
        )
        claimed_l = await r123.claim_next_delivery(conn, now=lease_now, lease_seconds=30)
        assert claimed_l['id'] == UUID(ev_lease['outbox_id'])
    recovered = await r123.recover_expired_leases(pool, now=lease_now + timedelta(seconds=31))
    assert recovered == [{'id': ev_lease['outbox_id'], 'state': 'unknown', 'revision': '2'}]


# ---------------------------------------------------------------------------
# Section 6: R1-23.05 Commit Isolation & HTTP API111..114, API125
# ---------------------------------------------------------------------------

@requires_pg
async def test_r123_06_commit_isolation_and_http_api111_to_114_and_125(env):
    pool, cfg, svc, owner = env
    cfg = replace(cfg, token='fixture', access_mode='public')
    ordinary = await svc.identity(101)
    await svc.accept(ordinary)
    await sessions(pool, owner, ordinary)

    # 1. Commit isolation: business ledger credit + domain event commit cleanly, even if outbox delivery fails permanently!
    biz_key = f'biz-credit:{uuid4()}'
    async with pool.acquire() as conn, conn.transaction():
        await r123.put_notification_routes(
            conn, owner, expected_revision=0,
            routes=[{'event_family': '__default__', 'kind': None, 'enabled': True, 'group_id': SYNTHETIC_GROUP_1, 'thread_id': None}],
            reason='HTTP & isolation route',
        )
        await svc.movement(conn, ordinary, 'live', biz_key, 'pilot_grant', 250, 0)
        ev = await r123.record_domain_event_and_enqueue(
            conn, event_type='finance.topup.credited', aggregate_type='ledger', aggregate_id=biz_key,
            source_key=f'ev:{biz_key}', user_id=ordinary,
            raw_payload={'credits': 250, 'secret': 'MUST_NOT_LEAK', 'initData': 'query_id=leak'},
        )
    # External delivery fails permanently -> wallet credit remains 250!
    async def _reject_sender(_row):
        return {'outcome': 'rejected', 'error_code': 'BOT_KICKED'}

    out = await r123.process_one_delivery(pool, _reject_sender)
    assert out['state'] == 'failed'
    assert await pool.fetchval("SELECT available FROM wallets WHERE user_id=$1 AND mode='live'", ordinary) == 250

    # Approve synthetic target for API113 HTTP test
    async with pool.acquire() as conn, conn.transaction():
        await r123.register_approved_test_target(
            conn, owner, group_id=SYNTHETIC_GROUP_1, thread_id=None,
            label='HTTP test group', approval_reference='HTTP-TEST-TARGET-1',
        )

    app = _make_r123_app(pool, cfg)
    async with TestClient(TestServer(app)) as client:
        # Unauthenticated -> 401; non-ADMIN USER -> 403
        assert (await client.get(
            '/api/v1/admin/notification-routes',
            headers={'Host': 'admin.flowgen.jcmir.ru', 'Origin': 'https://admin.flowgen.jcmir.ru'},
        )).status == 401
        assert (await client.get('/api/v1/admin/notification-routes', headers=USER)).status == 403
        assert (await client.get('/api/v1/admin/notification-deliveries', headers=USER)).status == 403

        # API111 GET routes
        r_get = await client.get('/api/v1/admin/notification-routes', headers=ADMIN)
        assert r_get.status == 200 and r_get.headers.get('X-Request-ID')
        d_get = _unwrap(await r_get.json())
        assert d_get['revision'] == '1' and d_get['routes'][0]['group_id'] == SYNTHETIC_GROUP_1

        # API112 PUT routes (CAS 409 + 200 + Idempotency replay/conflict)
        put_body = {
            'expected_revision': '1',
            'reason': 'HTTP route update',
            'routes': [
                {'event_family': '__default__', 'kind': None, 'enabled': True, 'group_id': SYNTHETIC_GROUP_1, 'thread_id': None},
                {'event_family': 'generation.succeeded', 'kind': 'music', 'enabled': True, 'group_id': SYNTHETIC_GROUP_2, 'thread_id': 42},
            ],
        }
        assert (await client.put('/api/v1/admin/notification-routes', json={**put_body, 'expected_revision': '0'}, headers=ADMIN)).status == 409
        op_put = str(uuid4())
        r_put = await client.put('/api/v1/admin/notification-routes', json=put_body, headers=ADMIN | {'Idempotency-Key': op_put})
        assert r_put.status == 200
        d_put = _unwrap(await r_put.json())
        assert d_put['revision'] == '2'
        assert (await client.put('/api/v1/admin/notification-routes', json=put_body, headers=ADMIN | {'Idempotency-Key': op_put})).status == 200
        assert (await client.put('/api/v1/admin/notification-routes', json={**put_body, 'reason': 'Diff'}, headers=ADMIN | {'Idempotency-Key': op_put})).status == 409

        # API113 POST test-send (202 pending)
        r_test = await client.post('/api/v1/admin/notification-routes/test', json={
            'event_family': '__default__', 'target_revision': '2',
        }, headers=ADMIN | {'Idempotency-Key': str(uuid4())})
        assert r_test.status == 202
        d_test = _unwrap(await r_test.json())
        assert d_test['state'] == 'pending' and d_test['is_synthetic'] is True

        # API114 GET deliveries (bounded pagination + zero secret leakage)
        r_deliv = await client.get('/api/v1/admin/notification-deliveries?limit=2', headers=ADMIN)
        assert r_deliv.status == 200
        raw_deliv_txt = await r_deliv.text()
        assert 'MUST_NOT_LEAK' not in raw_deliv_txt and 'query_id=leak' not in raw_deliv_txt
        d_deliv = _unwrap(await r_deliv.json())
        assert len(d_deliv['items']) == 2 and d_deliv['next_cursor'] is not None

        # Create an unknown delivery via timeout & reconcile via API125 HTTP
        async def _timeout_http(_row):
            raise TimeoutError('http-unk')

        unk_http = await r123.process_one_delivery(pool, _timeout_http)
        assert unk_http['state'] == 'unknown'

        # Non-unknown reconcile -> 409; weak/nonexistent evidence -> 422; valid durable evidence -> 200
        assert (await client.post(
            f"/api/v1/admin/notification-deliveries/{ev['outbox_id']}/reconcile",
            json={'expected_revision': out['revision'], 'confirmed_outcome': 'sent', 'evidence_ref': 'tg-msg:123456', 'reason': 'Not unknown'},
            headers=ADMIN,
        )).status == 409
        assert (await client.post(
            f"/api/v1/admin/notification-deliveries/{unk_http['id']}/reconcile",
            json={'expected_revision': unk_http['revision'], 'confirmed_outcome': 'sent', 'evidence_ref': 'ok', 'reason': 'Weak'},
            headers=ADMIN,
        )).status == 422
        assert (await client.post(
            f"/api/v1/admin/notification-deliveries/{unk_http['id']}/reconcile",
            json={'expected_revision': unk_http['revision'], 'confirmed_outcome': 'sent', 'evidence_ref': 'tg-msg:unrecorded-998877', 'reason': 'Missing record'},
            headers=ADMIN,
        )).status == 422
        async with pool.acquire() as conn, conn.transaction():
            await r123.record_delivery_evidence(
                conn,
                outbox_id=unk_http['id'],
                evidence_ref='tg-msg:998877',
                verified_outcome='sent',
                source_kind='telegram_receipt',
                message_ids=[998877],
                recorded_by_user_id=owner,
            )
        r_rec = await client.post(
            f"/api/v1/admin/notification-deliveries/{unk_http['id']}/reconcile",
            json={'expected_revision': unk_http['revision'], 'confirmed_outcome': 'sent', 'evidence_ref': 'tg-msg:998877', 'reason': 'Verified in chat'},
            headers=ADMIN | {'Idempotency-Key': str(uuid4())},
        )
        assert r_rec.status == 200
        d_rec = _unwrap(await r_rec.json())
        assert d_rec['state'] == 'sent' and d_rec['message_ids'] == ['998877']


# ---------------------------------------------------------------------------
# Section 7: DW04-B01 Authoritative API125 Evidence Authority (10 Scenarios)
# ---------------------------------------------------------------------------

@requires_pg
async def test_r123_dw04_b01_api125_authoritative_evidence_authority(env):
    pool, cfg, svc, owner = env
    temp_admin = await svc.identity(199)
    await svc.accept(temp_admin)
    async with pool.acquire() as conn, conn.transaction():
        await mutate_admin(
            conn, actor=owner, telegram_id=199, enabled=True,
            expected_revision=0, operation_id=uuid4(), reason='Temp admin for DW04-B01',
        )
        await r123.put_notification_routes(
            conn, owner, expected_revision=0,
            routes=[{'event_family': '__default__', 'kind': None, 'enabled': True, 'group_id': SYNTHETIC_GROUP_1, 'thread_id': 7}],
            reason='DW04-B01 route',
        )

    await sessions(pool, owner, temp_admin)
    temp_tok = 't' * 43
    await pool.execute(
        "INSERT INTO miniapp_sessions(token_hash, init_hash, user_id, expires_at) VALUES($1, $2, $3, now()+interval '10 minutes')",
        scoped_hash(temp_tok, 'admin'), uuid4().bytes, temp_admin,
    )
    temp_headers = {
        'Host': 'admin.flowgen.jcmir.ru',
        'Origin': 'https://admin.flowgen.jcmir.ru',
        'Authorization': 'Bearer ' + temp_tok,
        'X-Contract-Version': 'r1',
    }

    base_now = datetime.now(timezone.utc).replace(microsecond=0) - timedelta(minutes=5)
    async with pool.acquire() as conn, conn.transaction():
        ev_a = await r123.record_domain_event_and_enqueue(
            conn, event_type='support.ticket_created', aggregate_type='ticket', aggregate_id='b01-a',
            source_key='b01:a',
        )
        ev_b = await r123.record_domain_event_and_enqueue(
            conn, event_type='support.ticket_created', aggregate_type='ticket', aggregate_id='b01-b',
            source_key='b01:b',
        )
        ev_exh = await r123.record_domain_event_and_enqueue(
            conn, event_type='support.ticket_created', aggregate_type='ticket', aggregate_id='b01-exh',
            source_key='b01:exh',
        )
        await conn.execute(
            'UPDATE notification_outbox SET next_at=$2 WHERE id IN ($1, $3, $4)',
            UUID(ev_a['outbox_id']), base_now, UUID(ev_b['outbox_id']), UUID(ev_exh['outbox_id']),
        )

    async def timeout_sender(_row):
        raise TimeoutError('lost telegram response')

    unk_a = await r123.process_one_delivery(pool, timeout_sender, now=base_now)
    unk_b = await r123.process_one_delivery(pool, timeout_sender, now=base_now)
    assert unk_a['id'] == ev_a['outbox_id'] and unk_b['id'] == ev_b['outbox_id']

    # Drive ev_exh to attempt 5 (=max_attempts) then timeout -> unknown with zero budget remaining
    async with pool.acquire() as conn, conn.transaction():
        await conn.execute('UPDATE notification_outbox SET attempts=4 WHERE id=$1', UUID(ev_exh['outbox_id']))
    unk_exh = await r123.process_one_delivery(pool, timeout_sender, now=base_now)
    assert unk_exh['id'] == ev_exh['outbox_id'] and unk_exh['state'] == 'unknown' and unk_exh['attempts'] == 5

    # Authoritative evidence records bound specifically to B and EXH
    async with pool.acquire() as conn, conn.transaction():
        await r123.record_delivery_evidence(
            conn,
            outbox_id=ev_b['outbox_id'],
            evidence_ref='tg-msg:foreign-777001',
            verified_outcome='sent',
            source_kind='telegram_receipt',
            message_ids=[777001],
            recorded_by_user_id=owner,
            now=base_now + timedelta(seconds=10),
        )
        await r123.record_delivery_evidence(
            conn,
            outbox_id=ev_exh['outbox_id'],
            evidence_ref='tg-audit:exh-absent-777002',
            verified_outcome='not_sent',
            source_kind='admin_chat_audit',
            recorded_by_user_id=owner,
            now=base_now + timedelta(seconds=10),
        )

    app = _make_r123_app(pool, cfg)
    async with TestClient(TestServer(app)) as client:
        # 1. Missing/empty/weak evidence rejected (422)
        for bad_ref in ('', 'ok'):
            r_bad = await client.post(
                f"/api/v1/admin/notification-deliveries/{unk_a['id']}/reconcile",
                json={'expected_revision': unk_a['revision'], 'confirmed_outcome': 'sent', 'evidence_ref': bad_ref, 'reason': 'Bad ref check'},
                headers=ADMIN,
            )
            assert r_bad.status == 422

        # 2. Structured ref pointing to nonexistent record rejected (422 INSUFFICIENT_EVIDENCE)
        r_missing = await client.post(
            f"/api/v1/admin/notification-deliveries/{unk_a['id']}/reconcile",
            json={'expected_revision': unk_a['revision'], 'confirmed_outcome': 'sent', 'evidence_ref': 'tg-msg:99999999', 'reason': 'No DB row'},
            headers=ADMIN,
        )
        assert r_missing.status == 422 and (await r_missing.json())['error']['code'] == 'INSUFFICIENT_EVIDENCE'

        # 3. Evidence belonging to delivery B rejected when reconciling delivery A (422)
        r_foreign = await client.post(
            f"/api/v1/admin/notification-deliveries/{unk_a['id']}/reconcile",
            json={'expected_revision': unk_a['revision'], 'confirmed_outcome': 'sent', 'evidence_ref': 'tg-msg:foreign-777001', 'reason': 'Cross delivery check'},
            headers=ADMIN,
        )
        assert r_foreign.status == 422 and (await r_foreign.json())['error']['code'] == 'INSUFFICIENT_EVIDENCE'

        # Unconfirmed unknown A remains unknown and must never auto-resend
        assert await r123.process_one_delivery(pool, lambda _: pytest.fail('unconfirmed unknown must not resend'), now=base_now + timedelta(hours=1)) is None

        # 4. Incompatible outcome (not_sent evidence used for sent, and sent evidence used for not_sent) rejected (422)
        async with pool.acquire() as conn, conn.transaction():
            ev_a_not_sent = await r123.record_delivery_evidence(
                conn,
                outbox_id=ev_a['outbox_id'],
                evidence_ref='tg-audit:a-absent-101',
                verified_outcome='not_sent',
                source_kind='admin_chat_audit',
                recorded_by_user_id=owner,
                now=base_now + timedelta(seconds=20),
            )
            assert ev_a_not_sent['attempt_no'] == 1
        r_mismatch_1 = await client.post(
            f"/api/v1/admin/notification-deliveries/{unk_a['id']}/reconcile",
            json={'expected_revision': unk_a['revision'], 'confirmed_outcome': 'sent', 'evidence_ref': 'tg-audit:a-absent-101', 'reason': 'Mismatch outcome'},
            headers=ADMIN,
        )
        assert r_mismatch_1.status == 422 and (await r_mismatch_1.json())['error']['code'] == 'INSUFFICIENT_EVIDENCE'

        r_mismatch_2 = await client.post(
            f"/api/v1/admin/notification-deliveries/{unk_b['id']}/reconcile",
            json={'expected_revision': unk_b['revision'], 'confirmed_outcome': 'not_sent', 'evidence_ref': 'tg-msg:foreign-777001', 'reason': 'Mismatch sent->not_sent'},
            headers=ADMIN,
        )
        assert r_mismatch_2.status == 422 and (await r_mismatch_2.json())['error']['code'] == 'INSUFFICIENT_EVIDENCE'

        # 5. Stale expected_revision -> 409 REVISION_CONFLICT
        r_stale_rev = await client.post(
            f"/api/v1/admin/notification-deliveries/{unk_a['id']}/reconcile",
            json={'expected_revision': '0', 'confirmed_outcome': 'not_sent', 'evidence_ref': 'tg-audit:a-absent-101', 'reason': 'Stale rev'},
            headers=ADMIN,
        )
        assert r_stale_rev.status == 409

        # 6. Valid not_sent evidence within remaining budget -> retry_wait
        op_not_sent = str(uuid4())
        r_ns_ok = await client.post(
            f"/api/v1/admin/notification-deliveries/{unk_a['id']}/reconcile",
            json={'expected_revision': unk_a['revision'], 'confirmed_outcome': 'not_sent', 'evidence_ref': 'tg-audit:a-absent-101', 'reason': 'Verified not sent on attempt 1'},
            headers=ADMIN | {'Idempotency-Key': op_not_sent},
        )
        assert r_ns_ok.status == 200
        d_ns_ok = _unwrap(await r_ns_ok.json())
        assert d_ns_ok['state'] == 'retry_wait' and d_ns_ok['revision'] == str(int(unk_a['revision']) + 1)

        # Valid not_sent evidence with exhausted attempts (5/5) -> terminal failed + non-recursive operations.delivery_failed (never retry_wait!)
        r_exh_ok = await client.post(
            f"/api/v1/admin/notification-deliveries/{unk_exh['id']}/reconcile",
            json={'expected_revision': unk_exh['revision'], 'confirmed_outcome': 'not_sent', 'evidence_ref': 'tg-audit:exh-absent-777002', 'reason': 'Budget exhausted'},
            headers=ADMIN | {'Idempotency-Key': str(uuid4())},
        )
        assert r_exh_ok.status == 200 and _unwrap(await r_exh_ok.json())['state'] == 'failed'

        # Re-deliver A attempt 2 -> timeout again -> unknown; old attempt-1 evidence must be rejected on attempt 2!
        # r_ns_ok set next_at to server now() which is between base_now and now()+2m, and earlier than r_exh_ok's diagnostic event.
        retry_now = datetime.now(timezone.utc).replace(microsecond=0) + timedelta(minutes=2)
        unk_a2 = await r123.process_one_delivery(pool, timeout_sender, now=retry_now)
        assert unk_a2 is not None and unk_a2['id'] == ev_a['outbox_id']
        assert unk_a2['attempts'] == 2 and unk_a2['state'] == 'unknown'

        async def ok_diag_sender(_row):
            return {'outcome': 'sent', 'message_ids': [991100]}

        diag_res = await r123.process_one_delivery(pool, ok_diag_sender, now=retry_now)
        assert diag_res is not None and diag_res['state'] == 'sent'
        assert diag_res['id'] not in (ev_a['outbox_id'], ev_b['outbox_id'], ev_exh['outbox_id'])
        assert await pool.fetchval("SELECT count(*) FROM domain_events WHERE event_type='operations.delivery_failed'") == 1
        r_stale_att = await client.post(
            f"/api/v1/admin/notification-deliveries/{unk_a2['id']}/reconcile",
            json={'expected_revision': unk_a2['revision'], 'confirmed_outcome': 'not_sent', 'evidence_ref': 'tg-audit:a-absent-101', 'reason': 'Stale attempt 1 ref'},
            headers=ADMIN,
        )
        assert r_stale_att.status == 422 and (await r_stale_att.json())['error']['code'] == 'INSUFFICIENT_EVIDENCE'

        # 7. Revoke ADMIN role of temp_admin -> 403 ADMIN_REQUIRED
        async with pool.acquire() as conn, conn.transaction():
            await mutate_admin(
                conn, actor=owner, telegram_id=199, enabled=False,
                expected_revision=1, operation_id=uuid4(), reason='Revoke temp admin for DW04-B01',
            )
        async with pool.acquire() as conn, conn.transaction():
            ev_a2_sent = await r123.record_delivery_evidence(
                conn,
                outbox_id=ev_a['outbox_id'],
                evidence_ref='tg-msg:a-attempt2-880011',
                verified_outcome='sent',
                source_kind='telegram_receipt',
                message_ids=[880011],
                recorded_by_user_id=owner,
                details={'secret_token': 'drop-me', 'audit_channel': 'ops'},
                now=base_now + timedelta(minutes=2),
            )
            assert ev_a2_sent['attempt_no'] == 2
            ev_det = r123._decode(
                await conn.fetchval('SELECT details FROM notification_delivery_evidence WHERE id=$1', UUID(ev_a2_sent['id']))
            )
            assert ev_det == {'audit_channel': 'ops'}

        r_revoked = await client.post(
            f"/api/v1/admin/notification-deliveries/{unk_a2['id']}/reconcile",
            json={'expected_revision': unk_a2['revision'], 'confirmed_outcome': 'sent', 'evidence_ref': 'tg-msg:a-attempt2-880011', 'reason': 'Revoked admin attempt'},
            headers=temp_headers,
        )
        assert r_revoked.status in (401, 403)

        # 8. Valid sent evidence by active ADMIN + idempotent replay + restart persistence + append-only audit + zero resends
        op_sent = str(uuid4())
        r_sent_ok = await client.post(
            f"/api/v1/admin/notification-deliveries/{unk_a2['id']}/reconcile",
            json={'expected_revision': unk_a2['revision'], 'confirmed_outcome': 'sent', 'evidence_ref': 'tg-msg:a-attempt2-880011', 'reason': 'Confirmed sent on attempt 2'},
            headers=ADMIN | {'Idempotency-Key': op_sent},
        )
        assert r_sent_ok.status == 200
        d_sent_1 = _unwrap(await r_sent_ok.json())
        assert d_sent_1['state'] == 'sent' and d_sent_1['message_ids'] == ['880011']
        assert d_sent_1['evidence_id'] == ev_a2_sent['id'] and d_sent_1['attempt_no'] == 2

        r_replay = await client.post(
            f"/api/v1/admin/notification-deliveries/{unk_a2['id']}/reconcile",
            json={'expected_revision': unk_a2['revision'], 'confirmed_outcome': 'sent', 'evidence_ref': 'tg-msg:a-attempt2-880011', 'reason': 'Confirmed sent on attempt 2'},
            headers=ADMIN | {'Idempotency-Key': op_sent},
        )
        assert r_replay.status == 200 and _unwrap(await r_replay.json()) == d_sent_1

    # Simulated restart: fresh DB state read confirms sent, message_ids, audit trail, immutability, zero resends
    async with pool.acquire() as conn:
        row_after = await conn.fetchrow('SELECT state, message_ids, revision FROM notification_outbox WHERE id=$1', UUID(ev_a['outbox_id']))
        assert row_after['state'] == 'sent' and list(row_after['message_ids']) == [880011]
        audit_rows = await conn.fetch(
            "SELECT after_state FROM notification_admin_audit WHERE outbox_id=$1 AND operation='notification.delivery_reconciled' ORDER BY occurred_at DESC",
            UUID(ev_a['outbox_id']),
        )
        assert len(audit_rows) == 2
        with pytest.raises(asyncpg.exceptions.RaiseError, match='immutable ledger'):
            await conn.execute('DELETE FROM notification_delivery_evidence WHERE outbox_id=$1', UUID(ev_a['outbox_id']))
    assert await r123.process_one_delivery(pool, lambda _: pytest.fail('sent delivery must never resend after restart'), now=retry_now + timedelta(hours=2)) is None


# ---------------------------------------------------------------------------
# Section 8: DW04-B02 Atomic Business Transition + Transactional Outbox
# ---------------------------------------------------------------------------

@requires_pg
async def test_r123_dw04_b02_atomic_worker_settlement_and_transactional_outbox(env, monkeypatch, tmp_path):
    from elevenbot.providers import DefinitiveFailure, MockProvider, UnknownOutcome
    from elevenbot.reconciliation import read_report
    from elevenbot.worker import Worker

    pool, cfg, svc, owner = env
    async with pool.acquire() as conn, conn.transaction():
        await r123.put_notification_routes(
            conn, owner, expected_revision=0,
            routes=[
                {'event_family': 'generation.succeeded', 'kind': 'audio', 'enabled': True, 'group_id': SYNTHETIC_GROUP_1, 'thread_id': 1},
                {'event_family': 'generation.failed', 'kind': 'audio', 'enabled': True, 'group_id': SYNTHETIC_GROUP_1, 'thread_id': 2},
                {'event_family': 'generation.uncertain', 'kind': 'audio', 'enabled': True, 'group_id': SYNTHETIC_GROUP_1, 'thread_id': 3},
            ],
            reason='DW04-B02 atomic worker routes',
        )

    # 1. Fault injection at the old settlement->event boundary rolls back ENTIRE capture transaction atomically
    q_fault, _ = await svc.quote(owner, 'Test', 'demo')
    j_fault = await svc.confirm(owner, q_fault)
    real_try_record = r123.try_record_domain_event

    async def boom_try_record(conn, **kwargs):
        raise RuntimeError('Simulated crash between settlement and event recording')

    monkeypatch.setattr(r123, 'try_record_domain_event', boom_try_record)
    w_fault = Worker(pool, cfg, MockProvider())
    with pytest.raises(RuntimeError, match='Simulated crash'):
        await w_fault.run_one()

    async with pool.acquire() as conn:
        job_row = await conn.fetchrow('SELECT status, settlement FROM jobs WHERE id=$1', j_fault)
        assert job_row['status'] == 'dispatching' and job_row['settlement'] is None
        assert await conn.fetchval("SELECT count(*) FROM ledger WHERE job_id=$1 AND kind='capture'", j_fault) == 0
        assert await conn.fetchval("SELECT count(*) FROM domain_events WHERE aggregate_id=$1", str(j_fault)) == 0
        assert await conn.fetchval("SELECT count(*) FROM files WHERE job_id=$1", j_fault) == 0

    # 2. Restore real event recording -> Worker.recover() transitions dispatching->uncertain atomically with ONE generation.uncertain;
    #    then Worker.reconcile_saved() (after restart, artifact already on disk) transitions uncertain->succeeded atomically with ONE generation.succeeded;
    #    repeated reconcile_saved()/settle() emits ZERO duplicates.
    monkeypatch.setattr(r123, 'try_record_domain_event', real_try_record)
    async with pool.acquire() as conn:
        await conn.execute("UPDATE jobs SET lease_until=now()-interval '1 second' WHERE id=$1", j_fault)
    await w_fault.recover()
    async with pool.acquire() as conn:
        assert await conn.fetchval('SELECT status FROM jobs WHERE id=$1', j_fault) == 'uncertain'
        assert await conn.fetchval("SELECT count(*) FROM domain_events WHERE aggregate_id=$1 AND event_type='generation.uncertain'", str(j_fault)) == 1
        assert await conn.fetchval("SELECT count(*) FROM notification_outbox WHERE event_id IN (SELECT id FROM domain_events WHERE aggregate_id=$1)", str(j_fault)) == 1

    restarted_worker = Worker(pool, cfg, MockProvider())
    await restarted_worker.reconcile_saved()
    await restarted_worker.reconcile_saved()  # idempotent repeat -> zero duplicates
    assert await svc.settle(j_fault, 'capture') is True
    async with pool.acquire() as conn:
        assert await conn.fetchval('SELECT status FROM jobs WHERE id=$1', j_fault) == 'succeeded'
        assert await conn.fetchval("SELECT count(*) FROM ledger WHERE job_id=$1 AND kind='capture'", j_fault) == 1
        assert await conn.fetchval("SELECT count(*) FROM domain_events WHERE aggregate_id=$1 AND event_type='generation.succeeded'", str(j_fault)) == 1
        assert await conn.fetchval("SELECT count(*) FROM domain_events WHERE aggregate_id=$1", str(j_fault)) == 2

    # 3. Normal success + known delivery failure does NOT roll back committed job/settlement
    q_ok, _ = await svc.quote(owner, 'OkJob', 'demo')
    j_ok = await svc.confirm(owner, q_ok)
    w_ok = Worker(pool, cfg, MockProvider())
    assert await w_ok.run_one() is True
    async with pool.acquire() as conn:
        assert await conn.fetchval('SELECT status FROM jobs WHERE id=$1', j_ok) == 'succeeded'
        ob_ok = await conn.fetchval(
            "SELECT o.id FROM notification_outbox o JOIN domain_events e ON e.id=o.event_id WHERE e.aggregate_id=$1 AND e.event_type='generation.succeeded'",
            str(j_ok),
        )
        assert ob_ok is not None

    async def fail_tg_delivery(_row):
        return {'outcome': 'rejected', 'error_code': 'BOT_KICKED'}

    while True:
        res_fail = await r123.process_one_delivery(pool, fail_tg_delivery)
        if res_fail is None:
            break
    async with pool.acquire() as conn:
        assert await conn.fetchval('SELECT state FROM notification_outbox WHERE id=$1', ob_ok) == 'failed'
        row_ok = await conn.fetchrow('SELECT status, settlement FROM jobs WHERE id=$1', j_ok)
        assert row_ok['status'] == 'succeeded' and row_ok['settlement'] == 'capture'

    # 4. DefinitiveFailure fault-injection rollback -> release + generation.failed atomic commit
    class _RefusedProvider:
        async def synthesize(self, *args):
            raise DefinitiveFailure('provider refused')

    q_fail, _ = await svc.quote(owner, 'FailJob', 'demo')
    j_fail = await svc.confirm(owner, q_fail)
    monkeypatch.setattr(r123, 'try_record_domain_event', boom_try_record)
    with pytest.raises(RuntimeError, match='Simulated crash'):
        await Worker(pool, cfg, _RefusedProvider()).run_one()
    async with pool.acquire() as conn:
        assert await conn.fetchval('SELECT settlement FROM jobs WHERE id=$1', j_fail) is None
        assert await conn.fetchval("SELECT count(*) FROM ledger WHERE job_id=$1 AND kind='release'", j_fail) == 0
        assert await conn.fetchval("SELECT count(*) FROM domain_events WHERE aggregate_id=$1", str(j_fail)) == 0

    monkeypatch.setattr(r123, 'try_record_domain_event', real_try_record)
    assert await svc.settle(j_fail, 'release', event_payload={'error_type': 'DefinitiveFailure'}) is True
    async with pool.acquire() as conn:
        assert await conn.fetchval('SELECT status FROM jobs WHERE id=$1', j_fail) == 'failed'
        assert await conn.fetchval("SELECT count(*) FROM ledger WHERE job_id=$1 AND kind='release'", j_fail) == 1
        assert await conn.fetchval("SELECT count(*) FROM domain_events WHERE aggregate_id=$1 AND event_type='generation.failed'", str(j_fail)) == 1

    # 5. UnknownOutcome fault-injection rollback -> Worker.uncertain atomic commit (without touching settings.halted on crash before commit)
    class _UnknownProvider:
        async def synthesize(self, *args):
            raise UnknownOutcome('timeout')

    q_unk, _ = await svc.quote(owner, 'UnkJob', 'demo')
    j_unk = await svc.confirm(owner, q_unk)
    monkeypatch.setattr(r123, 'try_record_domain_event', boom_try_record)
    with pytest.raises(RuntimeError, match='Simulated crash'):
        await Worker(pool, cfg, _UnknownProvider()).run_one()
    async with pool.acquire() as conn:
        assert await conn.fetchval('SELECT status FROM jobs WHERE id=$1', j_unk) == 'dispatching'
        assert await conn.fetchval("SELECT count(*) FROM domain_events WHERE aggregate_id=$1", str(j_unk)) == 0

    monkeypatch.setattr(r123, 'try_record_domain_event', real_try_record)
    async with pool.acquire() as conn:
        fence_unk = await conn.fetchval('SELECT fence FROM jobs WHERE id=$1', j_unk)
    w_unk = Worker(pool, cfg, _UnknownProvider())
    assert await w_unk.uncertain(j_unk, fence_unk, 'RESULT_UNKNOWN', error_type='UnknownOutcome') is True
    assert await w_unk.uncertain(j_unk, fence_unk, 'RESULT_UNKNOWN', error_type='UnknownOutcome') is False  # no duplicate
    async with pool.acquire() as conn:
        assert await conn.fetchval('SELECT status FROM jobs WHERE id=$1', j_unk) == 'uncertain'
        assert await conn.fetchval("SELECT count(*) FROM domain_events WHERE aggregate_id=$1 AND event_type='generation.uncertain'", str(j_unk)) == 1

    # 5b. TaskLaunch recover_interrupted atomically settles task_dispatch + ledger + unified source_key event
    from elevenbot.task_launch import recover_interrupted
    from elevenbot.task_wallet import lock_task_settlement_fence, reserve_task_tokens
    live_user = await svc.identity(102)
    await svc.accept(live_user)
    pay_id = uuid4()
    async with pool.acquire() as conn, conn.transaction():
        await conn.execute(
            "INSERT INTO payments(id, user_id, amount, credits, currency, tariff, status) VALUES($1,$2,100,50,'XTR','fixture','pending')",
            pay_id, live_user,
        )
    assert await Service(pool, replace(cfg, mode='clodex')).payment(live_user, pay_id, 100, 'XTR', f'dw04b02-{uuid4()}')
    tl_quote = uuid4()
    async with pool.acquire() as conn, conn.transaction():
        await lock_task_settlement_fence(conn, user_id=live_user)
        await conn.execute(
            """INSERT INTO task_price_quotes(
                   id, user_id, provider, model_id, operation, request, price,
                   state, expires_at, accepted_at, update_id)
               VALUES($1, $2, 'clodex', 'fixture/rec', 'images.generate',
                      '{}'::jsonb, '{"total":"25"}'::jsonb, 'accepted',
                      now()+interval '1 hour', now(), -99111)""",
            tl_quote, live_user,
        )
        await conn.execute('INSERT INTO task_dispatch(quote_id, state, recovery_notice) VALUES($1, $2, false)', tl_quote, 'pending')
        await reserve_task_tokens(conn, live_user, tl_quote, 25)

    monkeypatch.setattr(r123, 'try_record_domain_event', boom_try_record)
    with pytest.raises(RuntimeError, match='Simulated crash'):
        await recover_interrupted(pool)
    async with pool.acquire() as conn:
        assert await conn.fetchval('SELECT state FROM task_dispatch WHERE quote_id=$1', tl_quote) == 'pending'
        assert await conn.fetchval("SELECT count(*) FROM ledger WHERE task_quote_id=$1 AND kind='task_release'", tl_quote) == 0

    monkeypatch.setattr(r123, 'try_record_domain_event', real_try_record)
    await recover_interrupted(pool)
    await recover_interrupted(pool)
    async with pool.acquire() as conn:
        assert await conn.fetchval('SELECT state FROM task_dispatch WHERE quote_id=$1', tl_quote) == 'interrupted'
        assert await conn.fetchval("SELECT count(*) FROM ledger WHERE task_quote_id=$1 AND kind='task_release'", tl_quote) == 1
        assert await conn.fetchval("SELECT count(*) FROM domain_events WHERE source_key=$1", f'generation:{tl_quote}:failed') == 1

        # 6. Financial reconciliation has ZERO mismatches across all atomic transitions
        rep = await read_report(conn, 100)
        assert rep['wallet_mismatches'] == 0
        assert rep['funding_mismatches'] == 0
        assert rep['r120_manual_credit_mismatches'] == 0
        assert rep['r118_referral_v2_mismatches'] == 0
