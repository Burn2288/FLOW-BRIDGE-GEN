"""Cross-package DUAL-WAVE-01 integration tests: R1-19 top-up credit -> R1-15 immutable quote reserve/capture
on the single shared wallets/ledger, plus API106 post-disable reconciliation and historical price integrity.
"""
from contextlib import nullcontext
from dataclasses import replace
from datetime import datetime, timedelta, timezone
from decimal import Decimal
import hashlib
import json
import os
from pathlib import Path
from unittest.mock import AsyncMock
from uuid import UUID, uuid4

import httpx
import pytest
from aiohttp.test_utils import TestClient, TestServer

from elevenbot.core import Service, uid
from elevenbot.platega import PlategaConfig
from elevenbot.pricing import BOT_TOKEN, NoProviderPrice, Request
from elevenbot.r115_pricing import UNKNOWN_PRICE_TEXT, publish_tariff, preview_tariff, rollback_tariff, save_tariff_draft
from elevenbot.r119_gateways import ZERO_GATEWAYS_MESSAGE
from elevenbot.telegram import TelegramApp
from elevenbot.topups import CheckoutClient, Topups
from miniapp.backend.session_security import ORIGINS, scoped_hash
from miniapp.backend.web import create_app
from test_provider_extensibility import app_with_fixture
from test_ui import Bot

MERCHANT = str(UUID(int=2001))
SECRET = 'dual-wave-secret'

_HAS_DISPOSABLE_PG = (
    os.environ.get('DISPOSABLE_POSTGRES_CONFIRM') == 'YES'
    and 'TEST' in os.environ.get('TEST_DATABASE_URL', '').upper()
)
_SKIP_NO_PG = pytest.mark.skipif(not _HAS_DISPOSABLE_PG, reason='Disposable PostgreSQL required')


def _unwrap(body):
    return body['data'] if isinstance(body, dict) and 'data' in body else body


class _PlategaGateway:
    def __init__(self):
        self.orders = {}
        self.posts = []

    def handler(self, req):
        assert req.headers['X-MerchantId'] == MERCHANT
        assert req.headers['X-Secret'] == SECRET
        if req.url.path == '/transaction/process':
            payload = json.loads(req.content, parse_float=Decimal)
            order = payload['payload']
            remote = str(uuid4())
            self.orders[order] = {'remote': remote, 'payload': payload}
            self.posts.append(order)
            return httpx.Response(200, json={
                'transactionId': remote,
                'redirect': 'https://pay.platega.io/dw01',
                'expiresIn': '00:15:00',
                'merchantId': MERCHANT,
            })
        remote = req.url.path.rsplit('/', 1)[-1]
        order, row = next((k, v) for k, v in self.orders.items() if v['remote'] == remote)
        return httpx.Response(200, json={
            'id': remote,
            'payload': order,
            'status': 'CONFIRMED',
            'mechantId': MERCHANT,
            'paymentDetails': {
                'amount': float(row['payload']['paymentDetails']['amount']),
                'currency': 'RUB',
            },
        })

    def callback_bytes(self, order_id):
        row = self.orders[str(order_id)]
        return json.dumps({
            'id': row['remote'],
            'payload': str(order_id),
            'amount': float(row['payload']['paymentDetails']['amount']),
            'currency': 'RUB',
            'status': 'CONFIRMED',
        }).encode()


def test_dual_wave_01_shared_contracts_and_migrations_non_pg():
    """Verify non-PG parity of R1-15 + R1-19 shared constants, routes, ACLs, and migrations."""
    from elevenbot.config import Config

    assert UNKNOWN_PRICE_TEXT == 'Цена недоступна. Запуск закрыт.'
    assert ZERO_GATEWAYS_MESSAGE == 'На данный момент пополнения не принимаются'

    root = Path(__file__).resolve().parents[1]
    assert (root / 'migrations' / '079_r115_pricing_tariffs.sql').is_file()
    assert (root / 'migrations' / '080_r119_payment_gateways.sql').is_file()

    acl_src = (root / 'src' / 'elevenbot' / 'r1_runtime_acl.py').read_text(encoding='utf-8')
    for table in (
        'r115_tariff_heads', 'pricing_policy_versions', 'r115_tariff_previews',
        'r115_tariff_audit', 'r115_admin_operations',
        'r119_gateway_heads', 'payment_gateway_versions', 'r119_preset_versions',
        'r119_gateway_previews', 'r119_gateway_audit', 'r119_admin_operations',
    ):
        assert table in acl_src, f'Missing {table} in r1_runtime_acl.py'

    app = create_app(object(), Config(token='test'))
    routes = {(r.method, r.resource.canonical) for r in app.router.routes() if r.method != 'HEAD'}
    expected_routes = {
        ('GET', '/api/v1/quotes/{id}'),
        ('POST', '/api/v1/quotes/{id}/cancel'),
        ('GET', '/api/v1/admin/tariffs'),
        ('GET', '/api/v1/admin/tariffs/{id}'),
        ('POST', '/api/v1/admin/tariffs/{id}/draft'),
        ('POST', '/api/v1/admin/tariffs/{id}/preview'),
        ('POST', '/api/v1/admin/tariffs/{id}/publish'),
        ('POST', '/api/v1/admin/tariffs/{id}/rollback'),
        ('GET', '/api/v1/admin/tariffs/{id}/versions'),
        ('GET', '/api/v1/admin/payment-gateways'),
        ('GET', '/api/v1/admin/payment-gateways/{id}'),
        ('PUT', '/api/v1/admin/payment-gateways/{id}'),
        ('POST', '/api/v1/admin/payment-gateways/{id}/preview'),
        ('GET', '/api/v1/admin/presets'),
        ('POST', '/api/v1/admin/presets'),
        ('POST', '/api/v1/admin/topup-preview'),
        ('GET', '/api/v1/payment-gateways'),
        ('POST', '/api/v1/topups'),
        ('GET', '/api/v1/topups/{id}'),
        ('POST', '/api/v1/payments/{gateway_id}/callbacks'),
    }
    assert expected_routes <= routes


@_SKIP_NO_PG
async def test_dual_wave_01_r119_topup_to_r115_quote_capture_and_provenance(env):
    """End-to-end A+B integration on single wallets/ledger:
    1) Enable platega -> User creates pending Invoice A (100 RUB = 1000 darkflow_token).
    2) Disable platega -> API83 returns exact ZERO_GATEWAYS_MESSAGE, new API84 denied.
    3) Authenticated API106 callback arrives for pending Invoice A AFTER disable -> single +1000 PAID credit.
    4) Publish R1-15 Tariff N (FE01=11) -> Quote A -> Publish N+1 (25) -> Confirm A -> captures exact 11.
    5) Single wallets/ledger conservation & funding lineage trace directly from R1-19 top-up lot to R1-15 capture.
    """
    pool, cfg, svc, owner = env
    user = await svc.identity(101)
    await svc.accept(user)
    async with pool.acquire() as conn:
        await conn.execute('UPDATE identities SET telegram_private=true WHERE platform=\'telegram\'')
        from elevenbot.admission_store import import_pilots
        from elevenbot.admin_authority import current_capabilities
        await import_pilots(conn, actor=owner, telegram_ids=[101], approval='dw01 joint integration pilot')
        # Prove ordinary user 101 has zero admin capabilities (never promoted to ADMIN).
        assert await current_capabilities(conn, user) is None

    cfg = replace(
        cfg,
        mode='clodex',
        access_mode='private',
        admin_ids=(100,),
        pilot_user_ids=(100, 101),
        generation_enabled=True,
        public_image_models=('fixture:fixture/dw01-img',),
        topup_mode='live',
        payments_enabled=True,
        payment_backend='platega',
        platega_enabled=True,
        platega_merchant=MERCHANT,
        platega_secret=SECRET,
    )
    pc = PlategaConfig(
        merchant=MERCHANT, secret=SECRET, enabled=True,
        return_url='https://t.me/test_bot?start=pay_{order_id}',
        failed_url='https://example.org/fail',
    )
    gw = _PlategaGateway()
    async with httpx.AsyncClient(base_url='https://fixture.invalid', transport=httpx.MockTransport(gw.handler)) as pay_http, \
               httpx.AsyncClient(base_url='https://fixture.invalid', transport=httpx.MockTransport(lambda r: httpx.Response(200, json={}))) as gen_http:
        client = CheckoutClient(pc, pay_http)
        payments = Topups(pool, cfg, client)
        tg = app_with_fixture(pool, cfg, Bot(), gen_http)
        tg.topups = payments
        tg.topup_ui.payments = payments
        tg.pricing.adapters['fixture'].cost = AsyncMock(side_effect=NoProviderPrice)
        await tg.pricing.set_ruble_rate(owner, 100, '100', '10')

        await pool.execute("INSERT INTO approved_models VALUES('fixture','fixture/dw01-img','images.generate','DW01 Img')")
        bid = await pool.fetchval(
            "SELECT binding_id FROM approved_models WHERE provider='fixture' AND model_id='fixture/dw01-img' AND operation='images.generate'"
        )

        # Register scoped HTTP sessions for owner (admin) and user (101)
        admin_tok = 'A' * 43
        user_tok = 'U' * 43
        await pool.execute(
            "INSERT INTO miniapp_sessions(token_hash,init_hash,user_id,expires_at) VALUES($1,$2,$3,now()+interval '1 hour')",
            scoped_hash(admin_tok, 'admin'), hashlib.sha256(b'dw01-admin-init').digest(), owner,
        )
        await pool.execute(
            "INSERT INTO miniapp_sessions(token_hash,init_hash,user_id,expires_at) VALUES($1,$2,$3,now()+interval '1 hour')",
            scoped_hash(user_tok, 'user'), hashlib.sha256(b'dw01-user-init').digest(), user,
        )
        ADMIN_H = {'Host': 'admin.flowgen.jcmir.ru', 'Origin': ORIGINS['admin'], 'Authorization': 'Bearer ' + admin_tok, 'X-Contract-Version': 'r1'}
        USER_H = {'Host': 'flowgen.jcmir.ru', 'Origin': ORIGINS['user'], 'Authorization': 'Bearer ' + user_tok, 'X-Contract-Version': 'r1'}

        mini_app = create_app(pool, cfg, view=tg)
        async with TestClient(TestServer(mini_app)) as http:
            # 1. Enable platega & fetch 100 RUB preset (10000 kopecks = 1000 darkflow_token)
            r_en = await http.put(
                '/api/v1/admin/payment-gateways/platega',
                json={'enabled': True, 'minimum_minor': 5000, 'maximum_minor': 500000,
                      'custom_enabled': True, 'display_order': 10, 'expected_revision': 0, 'reason': 'enable dw01'},
                headers=ADMIN_H | {'Idempotency-Key': str(uuid4())},
            )
            assert r_en.status == 200, await r_en.text()
            preset_id = await pool.fetchval(
                "SELECT id FROM topup_presets WHERE gateway_id='platega' AND amount=10000 AND enabled AND NOT archived LIMIT 1"
            )
            assert preset_id is not None

            # User creates Invoice A
            r_top = await http.post(
                '/api/v1/topups',
                json={'gateway_id': 'platega', 'preset_id': str(preset_id)},
                headers=USER_H | {'Idempotency-Key': str(uuid4())},
            )
            assert r_top.status == 202, await r_top.text()
            inv_id = _unwrap(await r_top.json())['id']
            assert len(gw.posts) == 1

            # 2. Admin disables platega; API83 shows ZERO_GATEWAYS_MESSAGE, new API84 denied
            r_dis = await http.put(
                '/api/v1/admin/payment-gateways/platega',
                json={'enabled': False, 'minimum_minor': 5000, 'maximum_minor': 500000,
                      'custom_enabled': True, 'display_order': 10, 'expected_revision': 1, 'reason': 'disable dw01'},
                headers=ADMIN_H | {'Idempotency-Key': str(uuid4())},
            )
            assert r_dis.status == 200
            r_zero = await http.get('/api/v1/payment-gateways', headers=USER_H)
            assert r_zero.status == 200 and _unwrap(await r_zero.json())['message'] == ZERO_GATEWAYS_MESSAGE
            r_new_deny = await http.post(
                '/api/v1/topups',
                json={'gateway_id': 'platega', 'amount_minor': 5000},
                headers=USER_H | {'Idempotency-Key': str(uuid4())},
            )
            assert r_new_deny.status in (403, 409, 422)

            # 3. Authenticated API106 callback for Invoice A AFTER disable -> single +1000 credit + idempotent replay!
            cb_bytes = gw.callback_bytes(inv_id)
            cb_headers = {'Host': 'flowgen.jcmir.ru', 'X-MerchantId': MERCHANT, 'X-Secret': SECRET}
            r_cb1 = await http.post('/api/v1/payments/platega/callbacks', data=cb_bytes, headers=cb_headers)
            assert r_cb1.status == 200, await r_cb1.text()
            r_cb2 = await http.post('/api/v1/payments/platega/callbacks', data=cb_bytes, headers=cb_headers)
            assert r_cb2.status == 200

        assert (await tg.svc.wallet(user))['available'] == 1000
        assert await pool.fetchval("SELECT count(*) FROM ledger WHERE user_id=$1 AND kind='topup'", user) == 1

        # 4. Publish R1-15 Tariff N (FE01: 0.125 USD * 80 + 500 bps = 11 tokens) -> Quote A -> Publish N+1 (25)
        now = datetime.now(timezone.utc)
        future = now + timedelta(hours=2)

        async def pub_tariff(rev, fixed=None, bps=None, kind='percent', reason='dw01'):
            async with pool.acquire() as conn, conn.transaction():
                d = await save_tariff_draft(conn, owner, bid, {
                    'source_cost': '0.125', 'source_currency': 'USD', 'source_unit': 'USD',
                    'basis': 'request', 'conversion_num': 80, 'conversion_den': 1, 'conversion_revision': f'fx-{rev}',
                    'fx_source': 'cbr:dw01', 'fx_expires_at': future.isoformat(), 'cost_observed_at': now.isoformat(),
                    'markup_kind': kind, 'markup_bps': bps, 'markup_fixed': fixed,
                    'expected_revision': str(rev), 'reason': reason,
                }, uuid4())
                p = await preview_tariff(conn, owner, bid, {'draft_version': d['draft_version'], 'expected_revision': d['revision']})
                return await publish_tariff(conn, owner, bid, {
                    'preview_id': p['preview_id'], 'fingerprint': p['fingerprint'],
                    'expected_revision': d['revision'], 'reason': reason,
                }, uuid4())

        pub_n = await pub_tariff(0, bps=500, kind='percent', reason='DW01 N')
        req = Request('fixture', 'fixture/dw01-img', 'images.generate', 'DW01 Img', 'mountain', {'n': 1})
        quote_a = await tg.pricing.quote(user, req)
        assert quote_a.price['total'] == '11'

        pub_n1 = await pub_tariff(int(pub_n['revision']), fixed=15, kind='fixed', reason='DW01 N+1')
        assert int(pub_n1['retail_units']) == 25

        # Setup synthetic adapter execution producing valid PNG in image_works on the single tg instance
        png_bytes = b'\x89PNG\r\n\x1a\ndw01-joint'
        adapter = tg.providers.launches['fixture']
        adapter.prepare = AsyncMock(return_value=None)

        async def run_joint(u, quote, update_id, prepared, on_accepted):
            wid = uuid4()
            await pool.execute(
                "INSERT INTO image_works(id,update_id,user_id,model_id,prompt,image,filename,created_at) "
                "VALUES($1,$2,$3,$4,$5,$6,'result.png',now())",
                wid, update_id, u, quote.request.model, quote.request.prompt, png_bytes,
            )
            return wid

        adapter.run = run_joint

        # 5. Confirm Quote A under single wallets/ledger -> exact 11 captured, wallet available=989, reserved=0!
        accepted, ok, work_id = await tg.launch.confirm(
            user, 101, quote_a.id, 9901, progress=lambda _: nullcontext(), background=None,
        )
        assert ok is True and accepted.price['total'] == '11' and work_id is not None
        wallet_after = await tg.svc.wallet(user)
        assert (wallet_after['available'], wallet_after['reserved']) == (989, 0)
        assert await tg.svc.reconcile() == 0

        # Trace funding allocation from R1-19 topup credit lot -> R1-15 task_reserve!
        lineage = await pool.fetch("""
            SELECT l_topup.payment_id, f.origin, f.available AS lot_remaining, a.amount AS allocated
            FROM wallet_funding_allocations a
            JOIN wallet_funding_lots f ON f.id = a.lot_id
            JOIN ledger l_topup ON l_topup.id = f.credit_ledger_id
            JOIN ledger l_res ON l_res.id = a.debit_ledger_id
            WHERE l_res.task_quote_id = $1 AND l_res.kind = 'task_reserve'
        """, quote_a.id)
        assert len(lineage) == 1
        assert str(lineage[0]['payment_id']) == inv_id
        assert lineage[0]['origin'] == 'PAID'
        assert lineage[0]['lot_remaining'] == 989
        assert lineage[0]['allocated'] == 11

        # 6. Rollback tariff N+2 & verify historical library price stays 11
        async with pool.acquire() as conn, conn.transaction():
            await rollback_tariff(conn, owner, bid, {
                'source_version': pub_n['published_version'],
                'expected_revision': pub_n1['revision'],
                'reason': 'DW01 rollback N+2',
            }, uuid4())
        work_dto = await tg.svc.library_work(user, 'image', str(work_id))
        assert work_dto['price']['amount'] == '11' and work_dto['price']['funding'] == 'paid'
