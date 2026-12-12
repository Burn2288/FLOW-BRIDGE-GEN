"""Cross-package DUAL-WAVE-03 integration tests: R1-17 Mini App Studios + R1-18 Referral Top-Up V2
on shared real non-ADMIN auth, owned_uploads, TaskLaunch + AnyModelExecution (httpx.MockTransport),
atomic credit/refund/repay-first ledger, reconciliation, and dual-client R1-06 library parity.
"""
from __future__ import annotations

from base64 import b64encode
from dataclasses import replace
from decimal import Decimal
import json
import os
from pathlib import Path
from uuid import UUID, uuid4

from aiohttp import FormData
from aiohttp.test_utils import TestClient, TestServer
import httpx
import pytest

from elevenbot import r118_referrals as r118
from elevenbot.admin_authority import current_capabilities
from elevenbot.anymodel_pricing import AnyModelPricing
from elevenbot.anymodel_video import AnyModelVideoPilot, AnyModelVideoProvider
from elevenbot.core import Service
from elevenbot.platega import PlategaConfig
from elevenbot.pricing import Pricing
from elevenbot.r115_pricing import preview_tariff, publish_tariff, save_tariff_draft
from elevenbot.referrals import attribute_new_user, own_referral_info
from elevenbot.task_wallet import reserve_task_tokens, settle_task_tokens
from elevenbot.telegram import TelegramApp
from elevenbot.topups import CheckoutClient, Topups
from miniapp.backend.web import create_app
from miniapp.tests.test_miniapp import signed
from test_r111_integration import ADMIN, USER
from test_r116_telegram_studios import (
    StudioBot,
    _publish_studio_route,
    _seed_model,
    encoded_image,
)

_HAS_DISPOSABLE_PG = (
    os.environ.get('DISPOSABLE_POSTGRES_CONFIRM') == 'YES'
    and 'TEST' in os.environ.get('TEST_DATABASE_URL', '').upper()
)
_SKIP_NO_PG = pytest.mark.skipif(not _HAS_DISPOSABLE_PG, reason='Disposable PostgreSQL required')


def _unwrap(body):
    return body['data'] if isinstance(body, dict) and 'data' in body else body


class _PlategaTransportFixture:
    def __init__(self, merchant_id: str, secret: str):
        self.merchant_id = merchant_id
        self.secret = secret
        self.orders = {}
        self.states = {}
        self.refunds = {}

    def __call__(self, req: httpx.Request) -> httpx.Response:
        assert req.headers['X-MerchantId'] == self.merchant_id
        assert req.headers['X-Secret'] == self.secret
        if req.url.path == '/transaction/process':
            payload = json.loads(req.content, parse_float=Decimal)
            order_id = payload['payload']
            remote_id = str(uuid4())
            self.orders[order_id] = {'remote': remote_id, 'payload': payload}
            return httpx.Response(200, json={
                'transactionId': remote_id,
                'redirect': 'https://pay.platega.io/dw03-fixture',
                'expiresIn': '00:15:00',
                'merchantId': self.merchant_id,
            })
        remote_id = req.url.path.rsplit('/', 1)[-1]
        order_id, row = next((k, r) for k, r in self.orders.items() if r['remote'] == remote_id)
        data = {
            'id': remote_id,
            'payload': order_id,
            'status': self.states.get(order_id, 'CONFIRMED'),
            'mechantId': self.merchant_id,
            'paymentDetails': {
                'amount': float(row['payload']['paymentDetails']['amount']),
                'currency': 'RUB',
            },
        }
        if order_id in self.refunds:
            data['refundedAmount'] = self.refunds[order_id]
        return httpx.Response(200, json=data)

    def callback_body(self, order_id, status: str, *, refunded_amount=None) -> bytes:
        row = self.orders[str(order_id)]
        body = {
            'id': row['remote'],
            'payload': str(order_id),
            'amount': float(row['payload']['paymentDetails']['amount']),
            'currency': 'RUB',
            'status': status,
        }
        if refunded_amount is not None:
            body['refundedAmount'] = refunded_amount
        return json.dumps(body).encode()


def test_dual_wave_03_shared_wiring_and_contracts_non_pg():
    """Verify non-PG wiring, 084 non-activation baseline, ACL, frontend mounts, and OpenAPI parity."""
    root = Path(__file__).resolve().parent.parent

    mig084 = (root / 'migrations/084_r118_referral_topup_v2.sql').read_text(encoding='utf-8')
    assert "INSERT INTO referral_policy_heads(" in mig084
    assert "'default',\n    0," in mig084 or "'default',\r\n    0," in mig084
    assert "'CAPTURE_V1',\n    500," in mig084 or "'CAPTURE_V1',\r\n    500," in mig084
    assert "CHECK (referral_policy_marker IN ('CAPTURE_V1', 'TOPUP_V2', 'UNKNOWN_LEGACY'))" in mig084

    acl = (root / 'src/elevenbot/r1_runtime_acl.py').read_text(encoding='utf-8')
    for tbl in (
        'referral_policy_heads',
        'referral_policy_versions',
        'referral_policy_previews',
        'referral_admin_operations',
        'referral_topup_rewards',
        'referral_topup_reversals',
        'referral_topup_debt_repayments',
        'referral_debt_balances',
    ):
        assert tbl in acl, f'Missing {tbl} in r1_runtime_acl.py'

    web_src = (root / 'miniapp/backend/web.py').read_text(encoding='utf-8')
    assert 'register_r118_referrals' in web_src
    assert 'register_r117_studios' in web_src
    assert 'enrich_catalogue_payload' in web_src
    assert 'r117-studios-user.js' in web_src
    assert 'r118-referrals-admin.js' in web_src and 'r118-referrals-user.js' in web_src

    index_html = (root / 'miniapp/frontend/index.html').read_text(encoding='utf-8')
    admin_html = (root / 'miniapp/frontend/admin.html').read_text(encoding='utf-8')
    assert 'r117-studios-user.js' in index_html and 'r118-referrals-user.js' in index_html
    assert 'r118-referrals-admin.js' in admin_html and 'admin-referrals' in admin_html

    openapi = json.loads((root / 'miniapp/openapi.json').read_text(encoding='utf-8'))
    for path in (
        '/api/v1/catalogue',
        '/api/v1/models/{id}/capabilities',
        '/api/v1/uploads',
        '/api/v1/quotes',
        '/api/v1/jobs',
        '/api/v1/works',
        '/api/v1/referral',
        '/api/v1/referral/finances',
        '/api/v1/admin/referral-policy',
        '/api/v1/admin/referral-policy/preview',
        '/api/v1/admin/referral-policy/publish',
        '/api/v1/admin/audit',
    ):
        assert path in openapi['paths'], f'Missing {path} in miniapp/openapi.json'


@_SKIP_NO_PG
async def test_dual_wave_03_pg_15_step_cross_package_flow(env, monkeypatch):
    """15-step cross-package real-auth flow (ordinary non-ADMIN inviter & invitee):
    1. Establish immutable attribution (inviter 101 <- admin 100 separate, invitee 102 -> inviter 101).
    2. Activate isolated TOPUP_V2 (500 bps) via API92/API93 with explicit initial cutover approval gate.
    3. Confirm paid RUB top-up for invitee 102 (1000 tokens) -> 1 TOPUP_V2 lot & 1 V2 reward (50 tokens).
    4. Duplicate webhook replay -> still 1 reward.
    5. Invitee uploads image reference via API117 (purpose='generation') into canonical owned_uploads.
    6. Invitee loads API12 catalogue & API13 capability schema for AnyModel image binding.
    7. Invitee requests server quote via API47 referencing owned_uploads ref (price=100 tokens).
    8. Invitee confirms via API52 through unified TaskLaunch + real AnyModelExecution (httpx.MockTransport).
    9. Duplicate API52 confirm with same Idempotency-Key -> same job, single reserve/capture/POST.
    10. Verify spent lot kept TOPUP_V2 lineage and generated ZERO V1 capture reward for inviter.
    11. Verify completed work visible in BOTH Mini App API57/58 AND Telegram svc.library_work.
    12. Inviter spends part (20) of their 50 REFERRAL reward tokens -> remaining available_referral = 30.
    13. Synthetic full payment refund of invitee top-up -> FC12 debits ONLY remaining 30 REFERRAL + creates 20 referral_debt (bought PAID funds never touched!).
    14. Second confirmed eligible top-up by invitee (2000 tokens -> 100 V2 reward) repays 20 referral_debt first via separate posting -> net +80.
    15. Reconciliation read_report passes cleanly with zero obligations or mismatch findings.
    """
    pool, cfg, _base_svc, owner = env
    merchant_id = str(UUID(int=30003))
    secret = 'dw03-platega-secret-fixture'
    png_in = encoded_image('PNG', color=(15, 110, 210))
    png_out = encoded_image('PNG', color=(210, 90, 40))

    real_cfg = replace(
        cfg,
        token='fixture',
        bot_username='dw03_test_bot',
        mode='clodex',
        access_mode='private',
        payments_enabled=True,
        payment_backend='platega',
        topup_mode='live',
        platega_enabled=True,
        platega_merchant=merchant_id,
        platega_secret=secret,
        platega_return='https://t.me/dw03_test_bot?start=pay_{order_id}',
        platega_failed='https://example.org/fail',
        admin_ids=(100,),
        pilot_user_ids=(101, 102),
        interaction_limit=100,
        anymodel_test_enabled=True,
        anymodel_key='fixture-any',
        anymodel_image_live=True,
        generation_enabled=True,
        public_image_models=('anymodel:anymodel/dw03-img',),
    )
    svc = Service(pool, real_cfg)

    await svc.accept(owner)
    inviter = await svc.identity(101)
    await svc.accept(inviter)
    invitee = await svc.identity(102)
    await svc.accept(invitee)

    # Admit invitee (102) in private pilot (101 is already admitted by env at revision 0) and confirm non-ADMIN.
    from elevenbot.admission_store import mutate_pilot
    async with pool.acquire() as conn, conn.transaction():
        await mutate_pilot(
            conn, actor=owner, telegram_id=102, enabled=True,
            expected_revision=0, operation_id=uuid4(),
            reason='dw03 non-admin pilot admission',
        )
        assert await current_capabilities(conn, inviter) is None
        assert await current_capabilities(conn, invitee) is None
    await pool.execute('UPDATE settings SET halted=false WHERE id=1')
    await Pricing(pool, real_cfg, {}).set_ruble_rate(owner, 100, '100', '10')
    await pool.execute('UPDATE topup_settings SET minimum=1000 WHERE id=1')

    # Step 1: Immutable referral attribution invitee (102) -> inviter (101).
    inv_info = await own_referral_info(svc, inviter)
    async with pool.acquire() as conn, conn.transaction():
        await attribute_new_user(conn, invitee, inv_info['code'])
    assert await pool.fetchval('SELECT referrer_id FROM referral_attributions WHERE user_id=$1', invitee) == inviter

    # Seed approved R1-14 model + capability schema (file + prompt) + FX tariff (100 darkflow_token).
    from datetime import datetime, timezone, timedelta
    schema = {
        'properties': {
            'prompt': {'type': 'string', 'label': 'Промпт', 'min_length': 1, 'max_length': 500},
            'ref_image': {
                'type': 'files', 'label': 'Референс', 'min_count': 1, 'max_count': 1,
                'allowed_mime': ['image/png', 'image/jpeg'], 'max_size_bytes': 1048576,
            },
        },
        'required': ['prompt', 'ref_image'],
    }
    bid = await _seed_model(
        pool, owner,
        provider='anymodel',
        model_id='anymodel/dw03-img',
        operation='images.generate',
        category='image',
        title='DW03 AnyModel Img',
        schema=schema,
        amount=None,
    )
    nonpub_bid = await _seed_model(
        pool, owner,
        provider='anymodel',
        model_id='anymodel/dw03-pilot-only',
        operation='images.generate',
        category='image',
        title='DW03 Pilot Only Img',
        schema={'properties': {'prompt': {'type': 'string', 'label': 'Промпт', 'min_length': 1, 'max_length': 200}}, 'required': ['prompt']},
        amount='50',
    )
    now = datetime.now(timezone.utc)
    async with pool.acquire() as conn, conn.transaction():
        td = await save_tariff_draft(conn, owner, bid, {
            'source_cost': '100',
            'source_currency': 'anymodel_balance_token',
            'source_unit': 'anymodel_balance_token',
            'basis': 'image',
            'conversion_num': 1,
            'conversion_den': 1,
            'conversion_revision': '1',
            'fx_source': 'dw03-fx',
            'fx_expires_at': (now + timedelta(hours=1)).isoformat(),
            'cost_observed_at': now.isoformat(),
            'markup_kind': 'fixed',
            'markup_bps': None,
            'markup_fixed': 0,
            'expected_revision': '0',
            'reason': 'dw03 tariff 100',
        }, uuid4())
        tp = await preview_tariff(conn, owner, bid, {
            'draft_version': td['draft_version'],
            'expected_revision': td['revision'],
        })
        await publish_tariff(conn, owner, bid, {
            'preview_id': tp['preview_id'],
            'fingerprint': tp['fingerprint'],
            'expected_revision': tp['revision'],
            'reason': 'publish tariff 100',
        }, uuid4())
    await _publish_studio_route(pool, owner, 'image', [bid, nonpub_bid], enabled=True)

    platega_fx = _PlategaTransportFixture(merchant_id, secret)
    provider_posts = {'count': 0}

    def anymodel_handler(req: httpx.Request) -> httpx.Response:
        if req.url.path == '/v1/models/info':
            mid = req.url.params.get('id', 'anymodel/dw03-img')
            return httpx.Response(200, json={
                'id': mid,
                'endpoint': '/v1/images/generations',
                'params': [],
                'billing': {'unit': 'image', 'base_tokens': 100, 'coefficient': {'input': 1, 'output': 1}},
            })
        if req.method == 'POST' and req.url.path == '/v1/images/generations':
            provider_posts['count'] += 1
            return httpx.Response(202, json={'id': f"dw03-job-{provider_posts['count']}"})
        if req.method == 'GET' and req.url.path.startswith('/v1/images/generations/dw03-job-'):
            return httpx.Response(200, json={'data': [{'b64_json': b64encode(png_out).decode()}]})
        raise AssertionError(f'Unexpected provider HTTP request: {req.method} {req.url}')

    async with (
        httpx.AsyncClient(base_url='https://pay.platega.invalid', transport=httpx.MockTransport(platega_fx)) as pay_http,
        httpx.AsyncClient(transport=httpx.MockTransport(anymodel_handler)) as ai_http,
    ):
        platega_cfg = PlategaConfig(
            merchant=merchant_id, secret=secret, enabled=True,
            return_url='https://t.me/dw03_test_bot?start=pay_{order_id}', failed_url='https://example.org/fail',
        )
        topups = Topups(pool, real_cfg, CheckoutClient(platega_cfg, pay_http))
        bot = StudioBot()
        any_api = AnyModelVideoProvider(real_cfg.anymodel_key, client=ai_http)
        tg = TelegramApp(pool, real_cfg, bot)
        tg.pricing.adapters['anymodel'] = AnyModelPricing(real_cfg.anymodel_key, api=any_api)
        tg.anymodel_images.adapter = any_api
        tg.anymodel_video = AnyModelVideoPilot(pool, real_cfg, api=any_api)
        # DW03-A01: Never bypass TaskLaunch.authorize in cross-package integration tests.
        assert tg.launch.authorize is None

        scheduled = []
        app = create_app(pool, real_cfg, view=tg, job_scheduler=scheduled.append)
        async with TestClient(TestServer(app)) as client:
            async def _login(ext: int, scope: str) -> dict[str, str]:
                origin = 'https://admin.flowgen.jcmir.ru' if scope == 'admin' else 'https://flowgen.jcmir.ru'
                host = 'admin.flowgen.jcmir.ru' if scope == 'admin' else 'flowgen.jcmir.ru'
                r = await client.post(
                    '/api/v1/session',
                    json={'initData': signed(real_cfg.token, ext)},
                    headers={'Host': host, 'Origin': origin},
                )
                assert r.status == 200, await r.text()
                tok = (await r.json())['token']
                base = ADMIN if scope == 'admin' else USER
                return {**base, 'Authorization': f'Bearer {tok}', 'X-Contract-Version': 'r1'}

            hdr_admin = await _login(100, 'admin')
            hdr_inviter = await _login(101, 'user')
            hdr_invitee = await _login(102, 'user')

            # Step 2: Isolated V2 activation (500 bps) with owner durable authorization + API92/API93.
            async with pool.acquire() as conn, conn.transaction():
                await r118.record_owner_v2_authorization(
                    conn,
                    owner,
                    approval_reference='DW03-ISOLATED-TEST',
                    reason='DW03 isolated cross-package integration test',
                    scope='isolated_synthetic_test',
                    approved_rate_bps=500,
                )
            r_prev = await client.post(
                '/api/v1/admin/referral-policy/preview',
                json={
                    'trigger_mode': 'TOPUP_V2',
                    'rate_bps': 500,
                    'expected_revision': '0',
                    'reason': 'dw03 activate v2',
                    'approval_reference': 'DW03-ISOLATED-TEST',
                },
                headers=hdr_admin,
            )
            assert r_prev.status == 200, await r_prev.text()
            prev = _unwrap(await r_prev.json())
            assert prev['is_synthetic'] is True and prev['requires_initial_cutover_approval'] is True

            r_pub = await client.post(
                '/api/v1/admin/referral-policy/publish',
                json={
                    'trigger_mode': 'TOPUP_V2',
                    'rate_bps': 500,
                    'expected_revision': '0',
                    'reason': 'dw03 activate v2',
                    'preview_id': prev['preview_id'],
                    'fingerprint': prev['fingerprint'],
                    'initial_cutover_approved': True,
                    'approval_reference': 'DW03-ISOLATED-TEST',
                },
                headers=hdr_admin | {'Idempotency-Key': str(uuid4())},
            )
            assert r_pub.status == 200, await r_pub.text()

            # Step 3 & 4: Confirmed eligible top-up (1000 credits for 100 RUB) + duplicate callback replay.
            ord1 = await topups.quote(invitee, 102, 100_00, uuid4().hex[:12])
            assert ord1['credits'] == 1000
            p1 = ord1['id']
            await topups.create(invitee, p1)
            cb_body = platega_fx.callback_body(p1, 'CONFIRMED')
            assert await topups.callback({'X-MerchantId': merchant_id, 'X-Secret': secret}, cb_body) == 'paid'
            assert await topups.callback({'X-MerchantId': merchant_id, 'X-Secret': secret}, cb_body) == 'paid'
            assert await pool.fetchval("SELECT count(*) FROM referral_topup_rewards WHERE payment_id=$1", p1) == 1
            assert await pool.fetchval("SELECT amount FROM referral_topup_rewards WHERE payment_id=$1", p1) == 50
            assert await pool.fetchval(
                "SELECT referral_policy_marker FROM wallet_funding_lots WHERE payment_id=$1", p1,
            ) == 'TOPUP_V2'

            # Step 5: Invitee uploads generation reference file via API117 into canonical owned_uploads.
            form = FormData()
            form.add_field('purpose', 'generation')
            form.add_field('file', png_in, filename='ref.png', content_type='image/png')
            r_up = await client.post('/api/v1/uploads', data=form, headers=hdr_invitee)
            assert r_up.status == 201, await r_up.text()
            up_dto = _unwrap(await r_up.json())
            assert up_dto['purpose'] == 'generation' and up_dto['mime_type'] == 'image/png'
            assert await pool.fetchval("SELECT owner_id FROM owned_uploads WHERE id=$1", UUID(up_dto['upload_id'])) == invitee

            # Step 6: Invitee reads API12 catalogue & API13 capability schema.
            r_cat = await client.get('/api/v1/catalogue', headers=hdr_invitee)
            assert r_cat.status == 200
            r_cap = await client.get(f'/api/v1/models/{bid}/capabilities', headers=hdr_invitee)
            assert r_cap.status == 200, await r_cap.text()
            cap_dto = _unwrap(await r_cap.json())
            assert cap_dto['binding_id'] == str(bid)

            # DW03-A01 negative check: ordinary non-ADMIN invitee (102) is DENIED on non-public pilot model.
            r_q_denied = await client.post('/api/v1/quotes', json={
                'binding_id': str(nonpub_bid),
                'params': {'prompt': 'denied non-public'},
            }, headers=hdr_invitee)
            if r_q_denied.status == 201:
                den_qid = UUID(_unwrap(await r_q_denied.json())['quote_id'])
                r_j_denied = await client.post(
                    '/api/v1/jobs',
                    json={'quote_id': str(den_qid)},
                    headers=hdr_invitee | {'Idempotency-Key': str(uuid4())},
                )
                assert r_j_denied.status == 409
                assert await pool.fetchval("SELECT count(*) FROM ledger WHERE task_quote_id=$1 AND kind='task_reserve'", den_qid) == 0
                assert await pool.fetchval("SELECT count(*) FROM task_dispatch WHERE quote_id=$1", den_qid) == 0
                assert provider_posts['count'] == 0

            # Step 7: Invitee requests server quote via API47 (total=100).
            r_q = await client.post('/api/v1/quotes', json={
                'binding_id': str(bid),
                'params': {'prompt': 'DW03 integration art', 'ref_image': [up_dto['media_ref']]},
            }, headers=hdr_invitee)
            assert r_q.status == 201, await r_q.text()
            q_dto = _unwrap(await r_q.json())
            assert str(q_dto.get('total_cost') or q_dto.get('retail_units') or q_dto['price']['total']) == '100'
            q_id = UUID(q_dto['quote_id'])

            # DW03-A02 atomic rollback verification: fault inside confirm tx rolls back quote/reserve/dispatch/upload.
            import asyncpg
            from miniapp.backend import r117_studios
            orig_record = r117_studios._record_http_command_and_attach

            async def _failing_record(conn, user, key, qid, corr, upload_uuids, *, is_r1=False):
                assert await conn.fetchval("SELECT count(*) FROM ledger WHERE task_quote_id=$1 AND kind='task_reserve'", qid) == 1
                raise asyncpg.PostgresError('simulated dw03 receipt write error')

            monkeypatch.setattr(r117_studios, '_record_http_command_and_attach', _failing_record)
            r_tx_fail = await client.post('/api/v1/jobs', json={'quote_id': q_dto['quote_id']}, headers=hdr_invitee | {'Idempotency-Key': str(uuid4())})
            assert r_tx_fail.status == 503
            assert await pool.fetchval('SELECT state FROM task_price_quotes WHERE id=$1', q_id) == 'pending'
            assert await pool.fetchval("SELECT count(*) FROM ledger WHERE task_quote_id=$1 AND kind='task_reserve'", q_id) == 0
            assert await pool.fetchval('SELECT count(*) FROM task_dispatch WHERE quote_id=$1', q_id) == 0
            assert await pool.fetchval('SELECT count(*) FROM http_image_commands WHERE quote_id=$1', q_id) == 0
            assert await pool.fetchval('SELECT state FROM owned_uploads WHERE id=$1', UUID(up_dto['upload_id'])) == 'staged'
            assert provider_posts['count'] == 0
            monkeypatch.setattr(r117_studios, '_record_http_command_and_attach', orig_record)

            # Step 8 & 9: Confirm via API52 + duplicate API52 with same Idempotency-Key.
            idem = str(uuid4())
            r_j1 = await client.post('/api/v1/jobs', json={'quote_id': q_dto['quote_id']}, headers=hdr_invitee | {'Idempotency-Key': idem})
            assert r_j1.status == 201, await r_j1.text()
            r_j2 = await client.post('/api/v1/jobs', json={'quote_id': q_dto['quote_id']}, headers=hdr_invitee | {'Idempotency-Key': idem})
            assert r_j2.status in (200, 201)
            assert _unwrap(await r_j1.json())['job_id'] == _unwrap(await r_j2.json())['job_id']
            assert len(scheduled) == 1
            await scheduled.pop(0)()
            assert provider_posts['count'] == 1
            await pool.execute("UPDATE anymodel_image_jobs SET next_at=now() WHERE user_id=$1", invitee)
            assert await tg.anymodel_images.poll_one(bot) is True
            async with pool.acquire() as conn, conn.transaction():
                await settle_task_tokens(conn, UUID(q_dto['quote_id']))

            # Step 10: Spent lot stayed TOPUP_V2 and yielded ZERO V1 capture rewards; owned_upload attached.
            assert await pool.fetchval('SELECT state FROM owned_uploads WHERE id=$1', UUID(up_dto['upload_id'])) == 'attached'
            assert await pool.fetchval("SELECT count(*) FROM referral_rewards WHERE referrer_id=$1", inviter) == 0
            assert await pool.fetchval("SELECT referral_policy_marker FROM wallet_funding_lots WHERE payment_id=$1", p1) == 'TOPUP_V2'
            assert await pool.fetchval("SELECT available FROM wallets WHERE user_id=$1 AND mode='live'", invitee) == 900

            # Step 11: Work visible in BOTH Mini App API57/58 AND Telegram svc.library_work!
            r_works = await client.get('/api/v1/works?kind=image&limit=5', headers=hdr_invitee)
            assert r_works.status == 200, await r_works.text()
            works_dto = _unwrap(await r_works.json())
            assert len(works_dto['items']) == 1
            wid = works_dto['items'][0]['id']
            tg_work = await svc.library_work(invitee, 'image', wid)
            assert tg_work['id'] == wid
            assert (await svc.library_media(invitee, 'image', wid))['data'] == png_out

            # Step 12: Inviter buys an extra PAID credit (200) + spends 20 of 50 REFERRAL balance.
            #Wait: give inviter a PAID lot (no attribution) OR confirm spend debits REFERRAL (20) leaving PAID (200) + REFERRAL (30).
            q_inv = uuid4()
            async with pool.acquire() as conn, conn.transaction():
                await conn.execute("SELECT pg_advisory_xact_lock(921181, 52)")
                await conn.execute("""
                    INSERT INTO task_price_quotes(id,user_id,provider,model_id,operation,request,price,state,update_id)
                    VALUES($1,$2,'clodex','fixture-model','images.generate','{}','{"total": "20"}','accepted',9501)
                """, q_inv, inviter)
                await conn.execute("INSERT INTO task_dispatch(quote_id,state) VALUES($1,'completed')", q_inv)
                await conn.execute("""
                    INSERT INTO image_works(id,update_id,user_id,model_id,prompt,image,filename)
                    VALUES($1,9501,$2,'fixture-model','fixture',$3,'result.png')
                """, uuid4(), inviter, png_out)
                await reserve_task_tokens(conn, inviter, q_inv, 20)
                await settle_task_tokens(conn, q_inv)
            # Also grant inviter bought PAID funds (200 credits = 20 RUB) -> REFERRAL available=30 and bought=200 untouched!
            ord_inv = await topups.quote(inviter, 101, 20_00, uuid4().hex[:12])
            assert ord_inv['credits'] == 200
            p_inv_paid = ord_inv['id']
            await topups.create(inviter, p_inv_paid)
            await topups.callback({'X-MerchantId': merchant_id, 'X-Secret': secret}, platega_fx.callback_body(p_inv_paid, 'CONFIRMED'))
            assert await pool.fetchval("SELECT available FROM wallets WHERE user_id=$1 AND mode='live'", inviter) == 230

            # Step 13: Full refund of invitee's 1000-credit top-up (original reward 50 -> reversal 50: 30 debited from REFERRAL + 20 debt!).
            platega_fx.states[str(p1)] = 'CHARGEBACKED'
            assert await topups.callback({'X-MerchantId': merchant_id, 'X-Secret': secret}, platega_fx.callback_body(p1, 'CHARGEBACKED')) == 'refunded'
            # Bought funds (200) MUST NOT be debited arbitrarily!
            assert await pool.fetchval("SELECT coalesce(sum(available),0) FROM wallet_funding_lots WHERE user_id=$1 AND origin='REFERRAL'", inviter) == 0
            assert await pool.fetchval("SELECT coalesce(sum(available),0) FROM wallet_funding_lots WHERE user_id=$1 AND origin='PAID'", inviter) == 200
            assert await pool.fetchval("SELECT available FROM wallets WHERE user_id=$1 AND mode='live'", inviter) == 200
            assert await pool.fetchval("SELECT outstanding FROM referral_debt_balances WHERE user_id=$1", inviter) == 20

            # Step 14: Second confirmed top-up by invitee (2000 credits -> 100 V2 reward) repays 20 debt first!
            ord2 = await topups.quote(invitee, 102, 200_00, uuid4().hex[:12])
            assert ord2['credits'] == 2000
            p2 = ord2['id']
            await topups.create(invitee, p2)
            assert await topups.callback({'X-MerchantId': merchant_id, 'X-Secret': secret}, platega_fx.callback_body(p2, 'CONFIRMED')) == 'paid'
            assert await pool.fetchval("SELECT outstanding FROM referral_debt_balances WHERE user_id=$1", inviter) == 0
            assert await pool.fetchval("SELECT coalesce(sum(available),0) FROM wallet_funding_lots WHERE user_id=$1 AND origin='REFERRAL'", inviter) == 80
            assert await pool.fetchval("SELECT available FROM wallets WHERE user_id=$1 AND mode='live'", inviter) == 280

            # Step 15: Reconciliation passes cleanly!
            rep = await svc.reconciliation_report()
            assert rep['wallet_mismatches'] == 0
            assert rep['funding_mismatches'] == 0
            assert rep['referral_obligation_mismatches'] == 0
            assert rep['r118_referral_v2_mismatches'] == 0
