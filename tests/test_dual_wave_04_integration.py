"""Cross-package DUAL-WAVE-04 16-step integration test:
R1-20 Confirmed Manual Credit (PROMOTIONAL/MANUAL, API86-88, API129) +
R1-23 Canonical Domain Events, Operational Notification Routing, Outbox & Delivery Lifecycle
across all 6 event categories (confirmed top-up, image, video, speech, music, support report)
with real ADMIN vs ordinary USER sessions and strict payload minimization.
"""
from __future__ import annotations

from contextlib import asynccontextmanager
from dataclasses import replace
from decimal import Decimal
import json
import os
from uuid import UUID, uuid4

from aiohttp.test_utils import TestClient, TestServer
import httpx
import pytest

from elevenbot import r123_notifications as r123
from elevenbot.core import Service
from elevenbot.platega import PlategaConfig
from elevenbot.pricing import Pricing, ProviderCost, Request
from elevenbot.providers import MockProvider, UnknownOutcome, catalog
from elevenbot.reconciliation import read_report
from elevenbot.referrals import _ensure_code as ensure_ref_code, attribute_new_user
from elevenbot.submission import ProviderRefused
from elevenbot.task_launch import Outcome, TaskLaunch
from elevenbot.topups import CheckoutClient, Topups
from elevenbot.worker import Worker
from miniapp.backend.web import create_app
from miniapp.tests.test_miniapp import signed
from test_r116_telegram_studios import _publish_studio_route, _seed_model
from test_dual_wave_03_integration import _PlategaTransportFixture

ADMIN_TG = 100
USER_TG = 101
REF_TG = 102

_HAS_DISPOSABLE_PG = (
    os.environ.get('DISPOSABLE_POSTGRES_CONFIRM') == 'YES'
    and 'TEST' in os.environ.get('TEST_DATABASE_URL', '').upper()
)
requires_pg = pytest.mark.skipif(not _HAS_DISPOSABLE_PG, reason='Disposable PostgreSQL required')

SYNTHETIC_GROUP_TOPUP = '-1002345678901234567'
SYNTHETIC_GROUP_GEN = '-1002345678901234568'
SYNTHETIC_GROUP_REPORT = '-1002345678901234569'


def _unwrap(body):
    return body['data'] if isinstance(body, dict) and 'data' in body else body


class _FixedPriceAdapter:
    async def cost(self, request: Request) -> ProviderCost:
        return ProviderCost(Decimal('25'), 'darkflow_token', False, 'fixture', 'fixture')


class _FourCategoryAdapter:
    """Minimal TaskLaunch adapter covering sync/fail/uncertain across image, video, audio, music."""

    def __init__(self, *, refuse_ops=(), uncertain_ops=()):
        self.refuse_ops = set(refuse_ops)
        self.uncertain_ops = set(uncertain_ops)
        self.calls = []

    def background(self, operation):
        return ''

    async def prepare(self, conn, user, external, quote, update_id):
        return {'model': quote.request.model, 'operation': quote.request.operation}

    async def run(self, user, quote, update_id, prepared, on_accepted):
        self.calls.append((quote.request.operation, quote.request.model))
        if quote.request.operation in self.refuse_ops:
            raise ProviderRefused('Synthetic provider refusal without retry')
        if quote.request.operation in self.uncertain_ops:
            raise UnknownOutcome('Synthetic transport ambiguity without retry')
        return Outcome(kind='result', value={'ok': True, 'quote_id': str(quote.id)})


class _DummySender:
    def __init__(self):
        self.messages = []

    async def send_message(self, chat_id, text, **kwargs):
        msg_id = 5000 + len(self.messages) + 1
        self.messages.append({'chat_id': int(chat_id), 'text': text, 'kwargs': dict(kwargs), 'message_id': msg_id})
        return msg_id


@asynccontextmanager
async def _noop_progress(_req):
    yield


async def _login_scope(client: TestClient, cfg, tg_id: int, scope: str):
    host = 'admin.flowgen.jcmir.ru' if scope == 'admin' else 'flowgen.jcmir.ru'
    headers = {'Host': host, 'Origin': f'https://{host}'}
    r = await client.post('/api/v1/session', json={'initData': signed(cfg.token, tg_id)}, headers=headers)
    assert r.status == 200
    tok = _unwrap(await r.json())['token']
    return {**headers, 'Authorization': f'Bearer {tok}', 'X-Contract-Version': 'r1'}


@requires_pg
async def test_dual_wave_04_16_step_r120_r123_and_all_6_notification_categories(env, monkeypatch, tmp_path):
    """Execute full 16-step cross-package real-auth DW04 flow with all 6 notification categories."""
    monkeypatch.setenv('RF02_FUNCTIONAL_TEST', 'YES')
    pool, cfg, svc, owner = env
    merchant_id = str(UUID(int=40004))
    cfg = replace(
        cfg,
        token='fixture',
        bot_username='dw04_test_bot',
        mode='clodex',
        payment_backend='platega',
        topup_mode='live',
        platega_enabled=True,
        platega_merchant=merchant_id,
        platega_secret='dw04-top-secret-key-999',
        platega_return='https://t.me/dw04_test_bot?start=pay_{order_id}',
        platega_failed='https://example.invalid/failed',
        generation_enabled=True,
        payments_enabled=True,
        public_image_models=('clodex:dw04/img',),
        interaction_limit=100,
        budget=100000,
        storage=tmp_path,
        voices_file=(cfg.voices_file or 'voices.example.json'),
    )
    svc = Service(pool, cfg)

    user_uid = await svc.identity(USER_TG)
    await svc.accept(user_uid)
    referrer_uid = await svc.identity(REF_TG)
    await svc.accept(referrer_uid)
    async with pool.acquire() as conn, conn.transaction():
        ref_code = await ensure_ref_code(conn, referrer_uid)
        await attribute_new_user(conn, user_uid, ref_code)
    await pool.execute('UPDATE settings SET halted=false WHERE id=1')
    await Pricing(pool, cfg, {}).set_ruble_rate(owner, ADMIN_TG, '100', '10')
    await pool.execute('UPDATE topup_settings SET minimum=1000 WHERE id=1')

    sender = _DummySender()

    class _View:
        bot = sender

    app = create_app(pool, cfg, view=_View())
    assert any(r.canonical == '/api/v1/admin/manual-credits/confirm' for r in app.router.resources())
    assert any(r.canonical == '/api/v1/admin/notification-routes' for r in app.router.resources())

    async with TestClient(TestServer(app)) as client:
        # Step 1: Real ADMIN and non-ADMIN USER sessions; non-ADMIN denied admin routes (403)
        admin_h = await _login_scope(client, cfg, ADMIN_TG, 'admin')
        user_h = await _login_scope(client, cfg, USER_TG, 'user')

        r_deny_routes = await client.get(
            '/api/v1/admin/notification-routes',
            headers=user_h,
        )
        assert r_deny_routes.status == 403

        # Step 2: Baseline rev-0 notification policy is unconfigured, suppress-all
        r_base = await client.get('/api/v1/admin/notification-routes', headers=admin_h)
        assert r_base.status == 200
        base_data = _unwrap(await r_base.json())
        assert base_data['revision'] == '0' and base_data['configured_status'] == 'unconfigured'

        # Step 3: Owner registers approved test target (exact negative int64 & optional thread)
        async with pool.acquire() as conn, conn.transaction():
            target_reg = await r123.register_approved_test_target(
                conn,
                owner,
                group_id=SYNTHETIC_GROUP_TOPUP,
                thread_id=7,
                approval_reference='DW04-SYNTH-TARGET-1',
                label='DW04 Approved Test Group',
            )
            assert target_reg['group_id'] == SYNTHETIC_GROUP_TOPUP

        # Step 4: Publish 6-category route batch under CAS + Idempotency-Key; stale rev -> 409
        route_payload = {
            'expected_revision': '0',
            'reason': 'Configure DW04 6-category operational routing',
            'routes': [
                {'event_family': '__default__', 'kind': None, 'enabled': True, 'group_id': SYNTHETIC_GROUP_TOPUP, 'thread_id': None},
                {'event_family': 'finance.topup.credited', 'kind': None, 'enabled': True, 'group_id': SYNTHETIC_GROUP_TOPUP, 'thread_id': 7},
                {'event_family': 'generation.succeeded', 'kind': 'image', 'enabled': True, 'group_id': SYNTHETIC_GROUP_GEN, 'thread_id': 11},
                {'event_family': 'generation.failed', 'kind': 'video', 'enabled': True, 'group_id': SYNTHETIC_GROUP_GEN, 'thread_id': 12},
                {'event_family': 'generation.succeeded', 'kind': 'audio', 'enabled': True, 'group_id': SYNTHETIC_GROUP_GEN, 'thread_id': 13},
                {'event_family': 'generation.uncertain', 'kind': 'music', 'enabled': True, 'group_id': SYNTHETIC_GROUP_GEN, 'thread_id': 14},
                {'event_family': 'support.ticket_created', 'kind': None, 'enabled': True, 'group_id': SYNTHETIC_GROUP_REPORT, 'thread_id': 21},
            ],
        }
        r_put = await client.put(
            '/api/v1/admin/notification-routes',
            json=route_payload,
            headers={**admin_h, 'Idempotency-Key': str(uuid4())},
        )
        assert r_put.status == 200
        put_data = _unwrap(await r_put.json())
        assert put_data['revision'] == '1'

        r_stale = await client.put(
            '/api/v1/admin/notification-routes',
            json=route_payload,
            headers={**admin_h, 'Idempotency-Key': str(uuid4())},
        )
        assert r_stale.status == 409

        # Step 5: Isolated synthetic route test (API113 -> 202 pending) with zero ledger/payment writes
        r_test = await client.post(
            '/api/v1/admin/notification-routes/test',
            json={'event_family': 'finance.topup.credited', 'target_revision': '1'},
            headers={**admin_h, 'Idempotency-Key': str(uuid4())},
        )
        assert r_test.status == 202

        # Step 6: Ordinary USER denied manual credit resolve (403); ADMIN resolves USER (API86)
        r_u_deny = await client.post(
            '/api/v1/admin/manual-credit-targets/resolve',
            json={'kind': 'telegram_id', 'value': str(USER_TG)},
            headers=user_h,
        )
        assert r_u_deny.status == 403

        r_res = await client.post(
            '/api/v1/admin/manual-credit-targets/resolve',
            json={'kind': 'telegram_id', 'value': str(USER_TG)},
            headers=admin_h,
        )
        assert r_res.status == 200
        res_data = _unwrap(await r_res.json())
        assert res_data['target_user_id'] == str(user_uid) and res_data['wallet_revision'] == '0'

        # Step 7: Server preview (API87) leaves wallet & ledger untouched
        r_prev = await client.post(
            '/api/v1/admin/manual-credits/preview',
            json={
                'target_user_id': str(user_uid),
                'target_telegram_id': str(USER_TG),
                'selector_kind': 'telegram_id',
                'selector_value': str(USER_TG),
                'mode': 'live',
                'amount': 250,
                'unit': 'darkflow_token',
                'reason': 'DW04 confirmed promo compensation',
                'expected_revision': '0',
            },
            headers={**admin_h, 'Idempotency-Key': str(uuid4())},
        )
        assert r_prev.status == 200
        prev_data = _unwrap(await r_prev.json())
        assert prev_data['after']['available'] == '250'
        assert prev_data['funding_origin'] == 'PROMOTIONAL'
        assert await pool.fetchval("SELECT count(*) FROM ledger WHERE user_id=$1 AND mode='live'", user_uid) == 0

        # Step 8: Confirm manual credit (API88) -> PROMOTIONAL ledger + user_direct notice ONLY + 0 referral rewards
        r_conf = await client.post(
            '/api/v1/admin/manual-credits/confirm',
            json={
                'expected_revision': '0',
                'preview_id': prev_data['preview_id'],
                'fingerprint': prev_data['fingerprint'],
            },
            headers={**admin_h, 'Idempotency-Key': str(uuid4())},
        )
        assert r_conf.status == 200
        conf_data = _unwrap(await r_conf.json())
        assert conf_data['funding_origin'] == 'PROMOTIONAL'
        assert conf_data['source_kind'] == 'MANUAL'
        assert conf_data['referral_eligibility'] == 'INELIGIBLE'
        assert await pool.fetchval('SELECT count(*) FROM payments') == 0
        assert await pool.fetchval('SELECT count(*) FROM referral_topup_rewards') == 0
        mc_outbox = await pool.fetchrow(
            "SELECT o.delivery_purpose, o.target_chat_id, e.event_type FROM notification_outbox o JOIN domain_events e ON e.id=o.event_id WHERE o.id=$1",
            conf_data['outbox_id'],
        )
        assert mc_outbox['event_type'] == 'finance.manual.credited'
        assert mc_outbox['delivery_purpose'] == 'user_direct'
        assert str(mc_outbox['target_chat_id']) == str(USER_TG)

        # Step 9: API129 domain=manual_credit returns tagged SafeAuditValue entry
        r_audit = await client.get('/api/v1/admin/audit?domain=manual_credit&limit=10', headers=admin_h)
        assert r_audit.status == 200
        audit_data = _unwrap(await r_audit.json())
        assert audit_data['domain'] == 'manual_credit' and len(audit_data['items']) == 1
        assert audit_data['items'][0]['after']['domain'] == 'manual_credit'
        assert audit_data['items'][0]['after']['value']['amount'] == '250'

        # Step 10: Category 1 (Top-Up) via Platega Topups.callback -> emits finance.topup.credited
        platega_tx = _PlategaTransportFixture(merchant_id, 'dw04-top-secret-key-999')
        platega_cfg = PlategaConfig(
            merchant=merchant_id,
            secret='dw04-top-secret-key-999',
            enabled=True,
            return_url=cfg.platega_return,
            failed_url=cfg.platega_failed,
        )
        async with httpx.AsyncClient(base_url='https://pay.platega.invalid', transport=httpx.MockTransport(platega_tx)) as pay_http:
            topups = Topups(pool, cfg, CheckoutClient(platega_cfg, pay_http))
            ord1 = await topups.quote(user_uid, USER_TG, 100_00, uuid4().hex[:12])
            order_id = ord1['id']
            await topups.create(user_uid, order_id)
            assert await topups.callback(
                {'X-MerchantId': merchant_id, 'X-Secret': 'dw04-top-secret-key-999'},
                platega_tx.callback_body(order_id, 'CONFIRMED'),
            ) == 'paid'
        topup_ev = await pool.fetchrow(
            "SELECT event_type, safe_payload FROM domain_events WHERE event_type='finance.topup.credited' AND aggregate_id=$1",
            str(order_id),
        )
        assert topup_ev is not None and 'dw04-top-secret-key-999' not in json.dumps(dict(topup_ev))

        # Steps 11-13: Categories 2, 3, 5 (image succeeded, video failed, music uncertain) via TaskLaunch
        pricing = Pricing(pool, cfg, {'clodex': _FixedPriceAdapter()})
        for mid in ('dw04/img', 'dw04/vid', 'dw04/mus'):
            await pricing.set_rule(owner, ADMIN_TG, 'clodex', mid, 'fixed', Decimal('0'))
        b_img = await _seed_model(pool, owner, provider='clodex', model_id='dw04/img', operation='images.generate', category='image', title='DW04 Image', amount='25')
        b_vid = await _seed_model(pool, owner, provider='clodex', model_id='dw04/vid', operation='video', category='video', title='DW04 Video', amount='25')
        b_mus = await _seed_model(pool, owner, provider='clodex', model_id='dw04/mus', operation='audio.generate', category='music', title='DW04 Music', amount='25')
        await _publish_studio_route(pool, owner, 'image', [b_img], enabled=True)
        await _publish_studio_route(pool, owner, 'video', [b_vid], enabled=True)
        await _publish_studio_route(pool, owner, 'music', [b_mus], enabled=True)

        adapter = _FourCategoryAdapter(refuse_ops={'video'}, uncertain_ops={'audio.generate'})
        launch = TaskLaunch(pricing, {'clodex': adapter}, authorize=lambda c, u, e: svc.authorize(c, u))

        # 2: Photo / image succeeded
        q_img = await pricing.quote(user_uid, Request('clodex', 'dw04/img', 'images.generate', 'Image', 'SECRET_TOKEN=xyz hidden prompt'))
        _q, ok_i, _res = await launch.confirm(
            user_uid, USER_TG, q_img.id, -9901, progress=_noop_progress, background=lambda *a: None,
        )
        assert ok_i is True

        # 3: Video failed (ProviderRefused)
        q_vid = await pricing.quote(user_uid, Request('clodex', 'dw04/vid', 'video', 'Video', 'vid secret prompt'))
        with pytest.raises(ProviderRefused):
            await launch.confirm(
                user_uid, USER_TG, q_vid.id, -9902, progress=_noop_progress, background=lambda *a: None,
            )

        # 5: Music uncertain (UnknownOutcome)
        q_mus = await pricing.quote(user_uid, Request('clodex', 'dw04/mus', 'audio.generate', 'Music', 'music secret prompt'))
        with pytest.raises(UnknownOutcome):
            await launch.confirm(
                user_uid, USER_TG, q_mus.id, -9903, progress=_noop_progress, background=lambda *a: None,
                allow_audio_generate=True,
            )

        # Step 14: Category 4 (Audio / speech succeeded) via real Service + Worker.run_one
        voice_id = catalog(cfg)[0]['id']
        aud_q, _ = await svc.quote(user_uid, 'SECRET_SPEECH_TEXT', voice_id)
        await svc.confirm(user_uid, aud_q)
        outbox_sender = _DummySender()
        worker = Worker(pool, cfg, MockProvider(), outbox_sender)
        assert await worker.run_one() is True

        # Step 15: Category 6 (Support report ticket_created + operator reply_recorded) via HTTP
        r_tk = await client.post(
            '/api/v1/support',
            json={'text': 'RAW_USER_SUPPORT_BODY https://private.signed/secret-url', 'request_id': str(uuid4())},
            headers={**user_h, 'Idempotency-Key': str(uuid4())},
        )
        assert r_tk.status == 201
        tk_id = _unwrap(await r_tk.json())['id']
        r_rep = await client.post(
            '/api/v1/admin/support/reply',
            json={'ticket_id': tk_id, 'text': 'RAW_ADMIN_REPLY_TEXT', 'request_id': str(uuid4())},
            headers={**admin_h, 'Idempotency-Key': str(uuid4())},
        )
        assert r_rep.status == 201

        # Deliver all pending outbox items via Worker.notification_one and verify secret hygiene
        for _ in range(16):
            if not await worker.notification_one():
                break

        delivered_rows = await pool.fetch(
            """SELECT e.event_type, e.kind, o.delivery_purpose, o.target_chat_id, o.target_thread_id, o.state
               FROM notification_outbox o
               LEFT JOIN domain_events e ON e.id = o.event_id
               ORDER BY o.created_at ASC"""
        )
        seen_events = {(r['event_type'], r['kind'], r['delivery_purpose'], r['state']) for r in delivered_rows}
        assert ('finance.topup.credited', None, 'admin_group', 'sent') in seen_events
        assert ('generation.succeeded', 'image', 'admin_group', 'sent') in seen_events
        assert ('generation.failed', 'video', 'admin_group', 'sent') in seen_events
        assert ('generation.succeeded', 'audio', 'admin_group', 'sent') in seen_events
        assert ('generation.uncertain', 'music', 'admin_group', 'sent') in seen_events
        assert ('support.ticket_created', None, 'admin_group', 'sent') in seen_events
        assert ('support.reply_recorded', None, 'user_direct', 'sent') in seen_events
        assert ('finance.manual.credited', None, 'user_direct', 'sent') in seen_events

        all_rendered = '\n'.join(m['text'] for m in outbox_sender.messages)
        for forbidden in ('dw04-top-secret-key-999', 'SECRET_TOKEN=xyz', 'SECRET_SPEECH_TEXT', 'RAW_USER_SUPPORT_BODY', 'https://private.signed/secret-url', 'RAW_ADMIN_REPLY_TEXT'):
            assert forbidden not in all_rendered

        # Step 16: Timeout -> unknown (0 auto-retries) + API114 filter + API125 evidence-based reconcile + reconciliation 0
        async with pool.acquire() as conn, conn.transaction():
            unk_ev = await r123.record_domain_event_and_enqueue(
                conn,
                event_type='payment.failed',
                aggregate_type='topup_order',
                aggregate_id=str(uuid4()),
                source_key=f'dw04-timeout-{uuid4()}',
                raw_payload={'status': 'cancelled'},
            )

        async def _timeout_sender(_row):
            raise TimeoutError('Network timeout after POST started')

        res_unk = await r123.process_one_delivery(pool, _timeout_sender)
        assert res_unk['state'] == 'unknown' and res_unk['id'] == unk_ev['outbox_id']
        assert await worker.notification_one() is False

        r_list_unk = await client.get('/api/v1/admin/notification-deliveries?state=unknown', headers=admin_h)
        assert r_list_unk.status == 200
        unk_items = _unwrap(await r_list_unk.json())['items']
        assert any(item['id'] == unk_ev['outbox_id'] for item in unk_items)

        # Non-existent synthetic evidence must fail closed with 422 INSUFFICIENT_EVIDENCE
        r_rec_missing = await client.post(
            f"/api/v1/admin/notification-deliveries/{unk_ev['outbox_id']}/reconcile",
            json={
                'expected_revision': str(res_unk['revision']),
                'confirmed_outcome': 'sent',
                'evidence_ref': 'tg:msg:99001',
                'reason': 'Not recorded yet',
            },
            headers={**admin_h, 'Idempotency-Key': str(uuid4())},
        )
        assert r_rec_missing.status == 422 and (await r_rec_missing.json())['error']['code'] == 'INSUFFICIENT_EVIDENCE'

        async with pool.acquire() as conn, conn.transaction():
            await r123.record_delivery_evidence(
                conn,
                outbox_id=unk_ev['outbox_id'],
                evidence_ref='tg:msg:99001',
                verified_outcome='sent',
                source_kind='telegram_receipt',
                message_ids=[99001],
                recorded_by_user_id=owner,
            )

        r_rec = await client.post(
            f"/api/v1/admin/notification-deliveries/{unk_ev['outbox_id']}/reconcile",
            json={
                'expected_revision': str(res_unk['revision']),
                'confirmed_outcome': 'sent',
                'evidence_ref': 'tg:msg:99001',
                'reason': 'Verified manually in Telegram admin group',
            },
            headers={**admin_h, 'Idempotency-Key': str(uuid4())},
        )
        assert r_rec.status == 200
        d_rec = _unwrap(await r_rec.json())
        assert d_rec['state'] == 'sent' and d_rec['message_ids'] == ['99001']

        async with pool.acquire() as conn:
            rep = await read_report(conn, 100)
        assert rep['wallet_mismatches'] == 0
        assert rep['funding_mismatches'] == 0
        assert rep['r120_manual_credit_mismatches'] == 0
        assert rep['r118_referral_v2_mismatches'] == 0
