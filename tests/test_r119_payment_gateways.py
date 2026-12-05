"""R1-19 payment gateways, presets, Telegram/Mini App parity, post-disable reconciliation, and callback tests."""
import asyncio
from contextlib import asynccontextmanager
from dataclasses import replace
from datetime import datetime, timedelta, timezone
from decimal import Decimal
import json
import os
from types import SimpleNamespace
from uuid import UUID, uuid4

from aiohttp import web
from aiohttp.test_utils import TestClient, TestServer
import asyncpg
import httpx
import pytest

from elevenbot.config import Config
from elevenbot.core import Rejected, Service, uid
from elevenbot.platega import PaymentInvalid, PaymentUnknown, PlategaConfig, kopecks
from elevenbot.platega_web import PaymentRouter, create_app as create_platega_app
from elevenbot import topups as topups_mod
from elevenbot import topup_ui as topup_ui_mod
from elevenbot.topups import CheckoutClient, Topups, ZERO_GATEWAYS_MESSAGE, amount, rubles
from elevenbot.topup_ui import TOPUP_MENU, TopupUI
from elevenbot.telegram import TelegramApp
from test_admin_access import event
from test_broadcasts import BroadcastTransport, routes
from test_r111_integration import ADMIN, USER, sessions


MERCHANT = str(UUID(int=1001))
SECRET = 'fixture-secret-never-leak-r119'
_HAS_DISPOSABLE_PG = os.environ.get('DISPOSABLE_POSTGRES_CONFIRM') == 'YES'
requires_pg = pytest.mark.skipif(not _HAS_DISPOSABLE_PG, reason='Disposable PostgreSQL not configured')


class SyntheticPlategaGateway:
    """Offline Platega mock transport; zero real network calls or real money."""

    def __init__(self, *, merchant=MERCHANT, secret=SECRET):
        self.merchant = merchant
        self.secret = secret
        self.orders = {}
        self.posts = []
        self.exports = 0
        self.drop_response = False
        self.currency = 'RUB'
        self.override_amount = None
        self.override_merchant = None
        self.states = {}
        self.refunds = {}

    def handler(self, req):
        assert req.headers['X-MerchantId'] == self.merchant
        assert req.headers['X-Secret'] == self.secret
        if req.url.path == '/transaction/process':
            payload = json.loads(req.content, parse_float=Decimal)
            order = payload['payload']
            assert order not in self.orders, 'Duplicate /transaction/process for same order!'
            remote = str(uuid4())
            self.orders[order] = {'remote': remote, 'payload': payload}
            self.posts.append(order)
            if self.drop_response:
                raise httpx.ReadTimeout('synthetic lost response', request=req)
            return httpx.Response(200, json={
                'transactionId': remote,
                'redirect': 'https://pay.platega.io/synthetic',
                'expiresIn': '00:15:00',
                'merchantId': self.merchant,
            })
        if req.url.path == '/transaction/export/json':
            self.exports += 1
            return httpx.Response(200, json=[
                {'recordId': row['remote'], 'payload': key}
                for key, row in self.orders.items()
            ])
        remote = req.url.path.rsplit('/', 1)[-1]
        key, row = next((k, r) for k, r in self.orders.items() if r['remote'] == remote)
        data = {
            'id': remote,
            'payload': key,
            'status': self.states.get(key, 'CONFIRMED'),
            'mechantId': self.override_merchant or self.merchant,
            'paymentDetails': {
                'amount': float(row['payload']['paymentDetails']['amount'])
                if self.override_amount is None else self.override_amount,
                'currency': self.currency,
            },
        }
        if key in self.refunds:
            data['refundedAmount'] = self.refunds[key]
        return httpx.Response(200, json=data)

    def event(self, order, status='CONFIRMED', *, amount_override=None, currency_override=None, refunded_amount=None):
        row = self.orders[str(order)]
        body = {
            'id': row['remote'],
            'payload': str(order),
            'amount': float(row['payload']['paymentDetails']['amount'])
            if amount_override is None else amount_override,
            'currency': currency_override or 'RUB',
            'status': status,
        }
        if refunded_amount is not None:
            body['refundedAmount'] = refunded_amount
        return json.dumps(body).encode()


def _unwrap(body):
    return body['data'] if isinstance(body, dict) and 'data' in body else body


def _make_client(gateway):
    pc = PlategaConfig(
        merchant=gateway.merchant,
        secret=gateway.secret,
        enabled=True,
        return_url='https://t.me/test_bot?start=pay_{order_id}',
        failed_url='https://example.org/fail',
    )
    return CheckoutClient(pc, httpx.AsyncClient(transport=httpx.MockTransport(gateway.handler)))


def _live_cfg(base_cfg=None, *, payments_enabled=True, topup_mode='live', platega_enabled=True,
              merchant=MERCHANT, secret=SECRET):
    cfg = base_cfg or Config()
    return replace(
        cfg,
        mode='clodex' if payments_enabled else 'mock',
        access_mode='private',
        admin_ids=(100,),
        pilot_user_ids=(101,),
        admin_password='fixture-password',
        payments_enabled=payments_enabled,
        payment_backend='platega',
        topup_mode=topup_mode,
        platega_enabled=platega_enabled,
        platega_merchant=merchant,
        platega_secret=secret,
        platega_return='https://t.me/test_bot?start=pay_{order_id}',
        platega_failed='https://example.org/fail',
    )


# ---------------------------------------------------------------------------
# Section 1: Self-Contained Non-PG Unit & Mocked-Runtime Tests
# ---------------------------------------------------------------------------

class _FakeGatewayError(Rejected):
    def __init__(self, code, message=None, status=409):
        super().__init__(message or code)
        self.code = code
        self.message = message or code
        self.status = status


class _FakeConn:
    def __init__(self, state):
        self.state = state

    @asynccontextmanager
    async def transaction(self):
        yield

    async def fetchval(self, sql, *args):
        q = ' '.join(sql.split()).lower()
        if 'from r119_gateway_heads where revision > 0' in q:
            return self.state.get('r119_active', True)
        if "from identities where platform='telegram'" in q:
            return self.state['user_id']
        if 'update topup_orders set state=\'creating\'' in q:
            order_id = args[0]
            order = self.state['orders'][order_id]
            if order['state'] != 'new':
                return None
            order['state'] = 'creating'
            return order_id
        return None

    async def fetchrow(self, sql, *args):
        q = ' '.join(sql.split()).lower()
        if 'from r119_gateway_heads h' in q and 'payment_gateway_versions v' in q:
            gid = args[0]
            return self.state.get('gateways', {}).get(gid)
        if 'from topup_settings' in q:
            return self.state.get('topup_settings', {'id': 1, 'minimum': 5000, 'maximum': 1000000, 'custom_enabled': True})
        if 'from task_ruble_equivalent' in q:
            return self.state.get('rate', {'id': 1, 'bot_amount': 100, 'rubles': 10})
        if 'from payments p join topup_orders t' in q:
            if 't.request_key=$2' in q:
                for order in self.state['orders'].values():
                    if order['user_id'] == args[0] and order['request_key'] == args[1]:
                        return order
                return None
            order_id = args[0]
            return self.state['orders'].get(order_id)
        return None

    async def fetch(self, sql, *args):
        q = ' '.join(sql.split()).lower()
        if 'from topup_presets' in q:
            return list(self.state.get('legacy_presets', []))
        return []

    async def execute(self, sql, *args):
        q = ' '.join(sql.split()).lower()
        if q.startswith('insert into payments('):
            order_id, user_id, minor, tokens, currency, provider = args
            self.state['payment_inserts'].append(order_id)
            self.state['payments'][order_id] = {
                'id': order_id, 'user_id': user_id, 'amount': minor, 'credits': tokens,
                'currency': currency, 'status': 'pending', 'provider': provider, 'remote_id': None,
            }
        elif q.startswith('insert into topup_orders('):
            (order_id, user_id, chat_id, key, mode, merchant, rate_tokens, rate_rubles,
             gateway_id, gateway_version_id, preset_id, preset_revision, selector_kind) = args
            self.state['order_inserts'].append(order_id)
            base = dict(self.state['payments'][order_id])
            base.update({
                'payment_id': order_id, 'chat_id': chat_id, 'request_key': key, 'mode': mode,
                'merchant_id': merchant, 'rate_tokens': rate_tokens, 'rate_rubles': rate_rubles,
                'state': 'new', 'expires_at': datetime.now(timezone.utc) + timedelta(minutes=15),
                'returned_minor': 0, 'returned_tokens': 0, 'notice_state': 'none',
                'last_error': None, 'next_check_at': datetime.now(timezone.utc),
                'gateway_id': gateway_id, 'gateway_version_id': gateway_version_id,
                'preset_id': preset_id, 'preset_revision': preset_revision,
                'selector_kind': selector_kind,
            })
            self.state['orders'][order_id] = base
        elif 'update payments set remote_id=$2' in q:
            order_id, remote, url = args
            self.state['orders'][order_id]['remote_id'] = remote
            self.state['orders'][order_id]['checkout_url'] = url
        elif 'update topup_orders set state=case' in q:
            order_id, expires = args
            if self.state['orders'][order_id]['state'] == 'creating':
                self.state['orders'][order_id]['state'] = 'pending'
            self.state['orders'][order_id]['expires_at'] = expires
        elif 'update topup_orders set state=$2,last_error=$3' in q:
            order_id, new_state, last_error = args
            if self.state['orders'][order_id]['state'] == 'creating':
                self.state['orders'][order_id]['state'] = new_state
                self.state['orders'][order_id]['last_error'] = last_error


class _FakePool:
    def __init__(self, state):
        self.state = state
        self.conn = _FakeConn(state)

    @asynccontextmanager
    async def acquire(self):
        yield self.conn

    async def fetchrow(self, sql, *args):
        return await self.conn.fetchrow(sql, *args)

    async def fetch(self, sql, *args):
        return await self.conn.fetch(sql, *args)

    async def fetchval(self, sql, *args):
        return await self.conn.fetchval(sql, *args)

    async def execute(self, sql, *args):
        return await self.conn.execute(sql, *args)


@pytest.mark.parametrize('text,expected', [('50', 5000), ('100,25', 10025), ('10.01', 1001)])
def test_r119_amount_validation_accepts_positive_minor(text, expected):
    assert amount(text) == expected
    assert kopecks(text.replace(',', '.')) == expected
    assert rubles(expected)


@pytest.mark.parametrize('bad', ['0', '-1', '-100', '0.00', 'nan', 'inf', '1e2', '0.001', '1.2.3', 'abc', ''])
def test_r119_amount_validation_rejects_invalid_strings(bad):
    with pytest.raises(Rejected):
        amount(bad)


@pytest.mark.parametrize('bad', [0, -1, -5000, True, False, Decimal('0'), Decimal('-1'), Decimal('NaN'), Decimal('Infinity'), '10.001'])
def test_r119_kopecks_rejects_zero_negative_bool_and_non_finite(bad):
    with pytest.raises(PaymentInvalid):
        kopecks(bad)


async def test_r119_topups_quote_and_create_enforce_gate_without_pg(monkeypatch):
    user_id = uuid4()
    gw_ver_id = uuid4()
    preset_id = uuid4()
    state = {
        'user_id': user_id,
        'r119_active': True,
        'gateways': {
            'platega': {'id': gw_ver_id, 'gateway_id': 'platega', 'enabled': True, 'currency': 'RUB'},
        },
        'payments': {},
        'orders': {},
        'payment_inserts': [],
        'order_inserts': [],
    }
    pool = _FakePool(state)
    cfg = _live_cfg()
    gateway = SyntheticPlategaGateway()
    client = _make_client(gateway)
    payments = Topups(pool, cfg, client)

    async def _noop_auth(conn, u):
        return None

    async def _noop_econ(conn, u):
        return None

    monkeypatch.setattr(payments.svc, 'authorize', _noop_auth)
    import elevenbot.financial_review as fr_mod
    monkeypatch.setattr(fr_mod, 'require_economic_admission', _noop_econ)

    async def fake_validate(conn, cfg_arg, *, gateway_id, preset_id=None, amount_minor=None,
                            currency=None, expected_config_revision=None):
        gw = state['gateways'].get(gateway_id)
        if not gw or not gw['enabled']:
            raise _FakeGatewayError('TOPUPS_DISABLED', ZERO_GATEWAYS_MESSAGE, 409)
        if (preset_id is None) == (amount_minor is None):
            raise _FakeGatewayError('AMOUNT_SELECTOR_CONFLICT', 'Укажите preset_id либо amount_minor.', 422)
        return {
            'gateway_version_id': gw['id'],
            'gateway_id': gateway_id,
            'currency': 'RUB',
            'minor_amount': 10000 if preset_id is not None else amount_minor,
            'selector_kind': 'preset' if preset_id is not None else 'custom',
            'preset_id': preset_id,
            'preset_revision': 3 if preset_id is not None else None,
        }

    fake_r119 = SimpleNamespace(
        ZERO_GATEWAYS_MESSAGE=ZERO_GATEWAYS_MESSAGE,
        GatewayError=_FakeGatewayError,
        validate_topup_request=fake_validate,
        evaluate_gateway_availability=lambda c, g: {'availability': 'ready' if g.get('enabled') else 'disabled'},
    )
    monkeypatch.setattr(topups_mod, '_import_r119', lambda: fake_r119)

    try:
        # 1. Disabled gateway on quote -> ZERO inserts, ZERO external checkout calls.
        state['gateways']['platega']['enabled'] = False
        with pytest.raises(_FakeGatewayError) as err:
            await payments.quote(user_id, 100, None, 'a' * 12, gateway_id='platega', preset_id=preset_id, enforce_r119_gate=True)
        assert err.value.code == 'TOPUPS_DISABLED'
        assert ZERO_GATEWAYS_MESSAGE in str(err.value)
        assert state['payment_inserts'] == [] and state['order_inserts'] == [] and gateway.posts == []

        # 2. Enabled gateway -> persists gateway_id, gateway_version_id, preset_id, preset_revision, selector_kind.
        state['gateways']['platega']['enabled'] = True
        order_a = await payments.quote(user_id, 100, None, 'b' * 12, gateway_id='platega', preset_id=preset_id, enforce_r119_gate=True)
        assert order_a['gateway_id'] == 'platega'
        assert order_a['gateway_version_id'] == gw_ver_id
        assert order_a['preset_id'] == preset_id
        assert order_a['preset_revision'] == 3
        assert order_a['selector_kind'] == 'preset'
        assert order_a['amount'] == 10000

        # 3. Stale `new` order cannot trigger external checkout after gateway disable!
        state['gateways']['platega']['enabled'] = False
        with pytest.raises(_FakeGatewayError) as err2:
            await payments.create(user_id, order_a['id'])
        assert err2.value.code == 'TOPUPS_DISABLED'
        assert state['orders'][order_a['id']]['state'] == 'new'
        assert gateway.posts == []

        # 4. Re-enable -> unknown create outcome stays `unknown` without duplicate POST on retry.
        state['gateways']['platega']['enabled'] = True
        gateway.drop_response = True
        with pytest.raises(Rejected, match='Исход создания платежа неизвестен'):
            await payments.create(user_id, order_a['id'])
        assert state['orders'][order_a['id']]['state'] == 'unknown'
        assert len(gateway.posts) == 1
        # Even after disable or retry, `create()` returns without second POST.
        state['gateways']['platega']['enabled'] = False
        again = await payments.create(user_id, order_a['id'])
        assert again['state'] == 'unknown'
        assert len(gateway.posts) == 1
    finally:
        await client.close()


async def test_r119_topup_ui_parity_zero_gateways_and_stale_button_without_pg(monkeypatch):
    user_id = uuid4()
    preset_1 = uuid4()
    preset_2 = uuid4()
    gw_ver = uuid4()
    state = {
        'user_id': user_id,
        'r119_active': False,
        'legacy_presets': [{'id': preset_1, 'amount': 5000, 'enabled': True, 'position': 10}],
        'topup_settings': {'id': 1, 'minimum': 5000, 'maximum': 1000000, 'custom_enabled': True},
        'rate': {'id': 1, 'bot_amount': 100, 'rubles': 10},
        'orders': {},
        'payments': {},
        'payment_inserts': [],
        'order_inserts': [],
    }
    pool = _FakePool(state)
    screens = []
    ctx_store = {}
    quote_calls = []

    class _FakeSvc:
        async def conversation(self, u, name):
            return None

        async def aggregate_context(self, u, value=None):
            if value is not None:
                ctx_store[u] = dict(value)
                return ctx_store[u]
            return ctx_store.get(u)

    class _FakePayments:
        async def settings(self):
            return state['topup_settings']

        async def quote(self, *args, **kwargs):
            quote_calls.append((args, kwargs))
            oid = uuid4()
            state['orders'][oid] = {
                'id': oid, 'amount': args[2], 'credits': 1000, 'currency': 'RUB', 'mode': 'live', 'state': 'new',
            }
            return state['orders'][oid]

        async def owned(self, u, oid):
            return state['orders'][oid]

    class _FakeApp:
        def __init__(self, cfg):
            self.cfg = cfg
            self.pool = pool
            self.svc = _FakeSvc()
            self.topups = _FakePayments()

        def has_admin_session(self, chat):
            return False

        async def catalogue_screen(self, chat, text, markup, panel=None):
            screens.append((text, markup))

    def _kb(rows):
        return rows

    authority_box = {'data': {'gateways': [], 'presets': [], 'message': ZERO_GATEWAYS_MESSAGE}, 'preset_rev': 1}

    async def fake_get_user_gateways(conn, cfg_arg):
        return authority_box['data']

    async def fake_validate(conn, cfg_arg, *, gateway_id, preset_id=None, amount_minor=None,
                            currency=None, expected_config_revision=None):
        gws = authority_box['data']['gateways']
        gw = next((g for g in gws if g['gateway_id'] == gateway_id), None)
        if gw is None:
            raise _FakeGatewayError('TOPUPS_DISABLED', ZERO_GATEWAYS_MESSAGE, 409)
        if expected_config_revision is not None and gw.get('revision') != expected_config_revision:
            raise _FakeGatewayError('REVISION_CONFLICT', 'Настройки устарели.', 409)
        if preset_id is not None:
            preset = next((p for p in authority_box['data']['presets'] if p['id'] == preset_id), None)
            if preset is None:
                raise _FakeGatewayError('PRESET_STALE', 'Пресет недоступен.', 409)
            return {
                'gateway_version_id': gw_ver,
                'gateway_id': gateway_id,
                'currency': preset['currency'],
                'minor_amount': preset['minor_amount'],
                'selector_kind': 'preset',
                'preset_id': preset_id,
                'preset_revision': authority_box['preset_rev'],
            }
        return {
            'gateway_version_id': gw_ver,
            'gateway_id': gateway_id,
            'currency': 'RUB',
            'minor_amount': amount_minor,
            'selector_kind': 'custom',
            'preset_id': None,
            'preset_revision': None,
        }

    fake_r119 = SimpleNamespace(
        ZERO_GATEWAYS_MESSAGE=ZERO_GATEWAYS_MESSAGE,
        GatewayError=_FakeGatewayError,
        get_user_payment_gateways=fake_get_user_gateways,
        validate_topup_request=fake_validate,
    )
    monkeypatch.setattr(topup_ui_mod, '_import_r119', lambda: fake_r119)
    monkeypatch.setattr(topups_mod, '_import_r119', lambda: fake_r119)

    app = _FakeApp(_live_cfg(payments_enabled=False, topup_mode='off', platega_enabled=False))
    ui = TopupUI(app, _kb)

    # 1. Untouched rev=0 keeps legacy behavior (test_navigation.py compatibility).
    await ui.panel(user_id, 100)
    assert 'Пополнение баланса' in screens[-1][0]
    flat_legacy = [label for row in screens[-1][1] for label, _ in row]
    assert '✏️ Своя сумма' in flat_legacy

    # 2. R1-19 active (revision > 0) with 0 ready gateways -> exact ZERO_GATEWAYS_MESSAGE, no fallback buttons!
    state['r119_active'] = True
    app.cfg = _live_cfg()
    await ui.panel(user_id, 100)
    assert screens[-1][0] == ZERO_GATEWAYS_MESSAGE
    assert screens[-1][1] == [[('Мои платежи', 'tuhistory:0')], [('← Назад', 'section:2')]]

    # 3. 1 ready gateway with ordered presets + custom_enabled=True.
    authority_box['data'] = {
        'gateways': [{
            'gateway_id': 'platega', 'display_name': 'Platega (RUB)', 'currency': 'RUB',
            'minimum_minor': 5000, 'maximum_minor': 500000, 'custom_enabled': True, 'revision': 1,
        }],
        'presets': [
            {'id': preset_2, 'gateway_id': 'platega', 'minor_amount': 20000, 'currency': 'RUB', 'order': 10, 'revision': 1},
            {'id': preset_1, 'gateway_id': 'platega', 'minor_amount': 10000, 'currency': 'RUB', 'order': 20, 'revision': 1},
        ],
        'message': None,
    }
    await ui.panel(user_id, 100)
    assert 'Platega (RUB)' in screens[-1][0]
    btn_map = {label: cb for row in screens[-1][1] for label, cb in row}
    preset_labels = [label for row in screens[-1][1] for label, cb in row if cb.startswith('tupick:')]
    assert preset_labels[0].startswith('200 ₽') and preset_labels[1].startswith('100 ₽')
    assert '✏️ Своя сумма' in btn_map
    stale_pick_cb = next(cb for _, cb in [item for row in screens[-1][1] for item in row] if cb.startswith(f'tupick:{preset_2}:'))
    stale_own_cb = btn_map['✏️ Своя сумма']

    # 4. Preset edited (revision 1 -> 2) -> stale preset button rejected!
    authority_box['preset_rev'] = 2
    with pytest.raises(_FakeGatewayError) as stale_err:
        await ui.callback(user_id, 100, 'tupick', stale_pick_cb.split(':', 1)[1])
    assert stale_err.value.code == 'PRESET_STALE'
    assert quote_calls == []

    # 5. Gateway disabled -> stale tupick AND stale tuown BOTH rejected cleanly, 0 orders!
    authority_box['preset_rev'] = 1
    authority_box['data'] = {'gateways': [], 'presets': [], 'message': ZERO_GATEWAYS_MESSAGE}
    with pytest.raises(_FakeGatewayError) as dis_pick:
        await ui.callback(user_id, 100, 'tupick', stale_pick_cb.split(':', 1)[1])
    assert dis_pick.value.code == 'TOPUPS_DISABLED'
    with pytest.raises(_FakeGatewayError) as dis_own:
        await ui.callback(user_id, 100, 'tuown', stale_own_cb.split(':', 1)[1])
    assert dis_own.value.code == 'TOPUPS_DISABLED'
    assert quote_calls == []

    # 6. Multiple gateways -> renders server-ordered gateway selector.
    authority_box['data'] = {
        'gateways': [
            {'gateway_id': 'platega', 'display_name': 'Platega', 'currency': 'RUB', 'custom_enabled': False, 'revision': 2},
            {'gateway_id': 'alt_gw', 'display_name': 'Alt Gateway', 'currency': 'RUB', 'custom_enabled': False, 'revision': 1},
        ],
        'presets': [],
        'message': None,
    }
    await ui.panel(user_id, 100)
    gw_btns = [(label, cb) for row in screens[-1][1] for label, cb in row if cb.startswith('topups:0:')]
    assert gw_btns == [('Platega', 'topups:0:platega'), ('Alt Gateway', 'topups:0:alt_gw')]

    # 7. PY-02 preserved: tucreate always blocked in Telegram.
    with pytest.raises(Rejected):
        await ui.callback(user_id, 100, 'tucreate', str(uuid4()))


async def test_r119_callback_auth_and_malformed_rejections_without_pg():
    gateway = SyntheticPlategaGateway()
    client = _make_client(gateway)
    cfg = _live_cfg()
    payments = Topups(None, cfg, client)
    app = create_platega_app(payments)
    good_headers = {'X-MerchantId': MERCHANT, 'X-Secret': SECRET}
    sample_order = str(uuid4())
    sample_remote = str(uuid4())
    try:
        async with TestClient(TestServer(app)) as http:
            # Missing / wrong credentials -> 401
            r = await http.post('/payments/platega/callback', data=b'{}')
            assert r.status == 401
            r = await http.post('/payments/platega/callback', data=b'{}',
                                headers={'X-MerchantId': MERCHANT, 'X-Secret': 'wrong'})
            assert r.status == 401

            # Malformed JSON / unsupported status / invalid currency / bad amount -> 400
            for bad_body in [
                b'not-json',
                json.dumps({'id': sample_remote, 'payload': sample_order, 'amount': 100, 'currency': 'RUB', 'status': 'PENDING'}).encode(),
                json.dumps({'id': sample_remote, 'payload': sample_order, 'amount': 100, 'currency': 'USD', 'status': 'CONFIRMED'}).encode(),
                json.dumps({'id': sample_remote, 'payload': sample_order, 'amount': -10, 'currency': 'RUB', 'status': 'CONFIRMED'}).encode(),
                json.dumps({'id': sample_remote, 'payload': sample_order, 'amount': 0, 'currency': 'RUB', 'status': 'CONFIRMED'}).encode(),
                json.dumps({'id': sample_remote, 'payload': sample_order, 'amount': True, 'currency': 'RUB', 'status': 'CONFIRMED'}).encode(),
                json.dumps({'id': sample_remote, 'payload': 'not-uuid', 'amount': 100, 'currency': 'RUB', 'status': 'CONFIRMED'}).encode(),
            ]:
                resp = await http.post('/payments/platega/callback', data=bad_body, headers=good_headers)
                assert resp.status == 400
    finally:
        await client.close()


# ---------------------------------------------------------------------------
# Section 2: R1-19 Core Module Unit Tests (auto-activate with elevenbot.r119_gateways)
# ---------------------------------------------------------------------------

def test_r119_01_availability_masked_credentials_and_deployment_gate():
    r119 = pytest.importorskip('elevenbot.r119_gateways')
    assert r119.ZERO_GATEWAYS_MESSAGE == 'На данный момент пополнения не принимаются'
    assert r119.MAX_ACTIVE_PRESETS_PER_SCOPE == 12
    assert r119.MIN_ORDER == 0 and r119.MAX_ORDER == 9999

    enabled_row = {'gateway_id': 'platega', 'enabled': True, 'currency': 'RUB', 'deployment_capability': 'ready'}
    disabled_row = {'gateway_id': 'platega', 'enabled': False, 'currency': 'RUB', 'deployment_capability': 'disabled'}
    xtr_row = {'gateway_id': 'telegram_stars', 'enabled': True, 'currency': 'XTR', 'deployment_capability': 'deployment_prohibited'}

    # UI enabled=True MUST NEVER bypass closed deployment/payments gate!
    closed_cfg = _live_cfg(payments_enabled=False, topup_mode='off', platega_enabled=False)
    closed_info = r119.evaluate_gateway_availability(closed_cfg, enabled_row)
    assert closed_info['availability'] != 'ready'
    assert SECRET not in json.dumps(closed_info, default=str)

    # Missing credentials -> unconfigured (never ready)
    unconf_cfg = _live_cfg(payments_enabled=True, topup_mode='live', platega_enabled=True, merchant='', secret='')
    unconf_info = r119.evaluate_gateway_availability(unconf_cfg, enabled_row)
    assert unconf_info['availability'] in ('unconfigured', 'unavailable', 'disabled', 'deployment_prohibited')
    assert unconf_info['availability'] != 'ready'

    # Valid deployment gate + UI disabled -> disabled
    open_cfg = _live_cfg(payments_enabled=True, topup_mode='live', platega_enabled=True)
    dis_info = r119.evaluate_gateway_availability(open_cfg, disabled_row)
    assert dis_info['availability'] == 'disabled'
    assert SECRET not in json.dumps(dis_info, default=str)

    # Valid deployment gate + UI enabled -> ready, secret still masked!
    ready_info = r119.evaluate_gateway_availability(open_cfg, enabled_row)
    assert ready_info['availability'] == 'ready'
    serialized = json.dumps(ready_info, default=str)
    assert SECRET not in serialized

    # XTR blocked without owner policy
    xtr_info = r119.evaluate_gateway_availability(open_cfg, xtr_row)
    assert xtr_info['availability'] != 'ready'


async def test_r119_http_normalized_callback_rejections_without_pg():
    r119_web = pytest.importorskip('miniapp.backend.r119_gateways')
    gateway = SyntheticPlategaGateway()
    client = _make_client(gateway)
    cfg = _live_cfg()
    payments = Topups(None, cfg, client)
    stub_view = SimpleNamespace(topups=payments)
    app = web.Application()

    async def fake_account(request):
        raise web.HTTPUnauthorized()

    r119_web.register_r119_gateways(app, None, cfg, fake_account, view=stub_view)
    try:
        async with TestClient(TestServer(app)) as http:
            # Unknown gateway -> 422
            r_unknown = await http.post('/api/v1/payments/nonexistent_gw/callbacks', data=b'{}')
            assert r_unknown.status == 422
            # Unauthenticated Platega callback -> 401
            r_unauth = await http.post('/api/v1/payments/platega/callbacks', data=b'{}')
            assert r_unauth.status == 401
            # Malformed authenticated callback -> 400 or 422
            r_bad = await http.post(
                '/api/v1/payments/platega/callbacks',
                data=b'{"id":"not-a-uuid","status":"CONFIRMED"}',
                headers={'X-MerchantId': MERCHANT, 'X-Secret': SECRET},
            )
            assert r_bad.status in (400, 422)
    finally:
        await client.close()


# ---------------------------------------------------------------------------
# Section 3: Disposable PostgreSQL Integration Tests (run in CI `env` fixture)
# ---------------------------------------------------------------------------

async def _pg_setup(env, *, payments_enabled=True, topup_mode='live', platega_enabled=True):
    r119 = pytest.importorskip('elevenbot.r119_gateways')
    pool, base_cfg, svc, owner = env
    ordinary = await svc.identity(101)
    await svc.accept(ordinary)
    cfg = _live_cfg(
        base_cfg,
        payments_enabled=payments_enabled,
        topup_mode=topup_mode,
        platega_enabled=platega_enabled,
    )
    gateway = SyntheticPlategaGateway()
    client = _make_client(gateway)
    payments = Topups(pool, cfg, client)
    from elevenbot.pricing import Pricing
    await Pricing(pool, cfg, {}).set_ruble_rate(owner, 100, '100', '10')
    await sessions(pool, owner, ordinary)
    return r119, pool, cfg, owner, ordinary, payments, gateway


@requires_pg
async def test_r119_pg_admin_gateways_presets_cas_limits_and_preview(env):
    from miniapp.backend.web import create_app as create_miniapp
    r119, pool, cfg, owner, ordinary, payments, gateway = await _pg_setup(env)
    tg = TelegramApp(pool, cfg, BroadcastTransport(pool))
    tg.topups = payments
    tg.topup_ui.payments = payments
    app = create_miniapp(pool, cfg, view=tg)
    try:
        async with TestClient(TestServer(app)) as http:
            # Non-admin denied on admin endpoints (403)
            r_forbid = await http.get('/api/v1/admin/payment-gateways', headers=USER)
            assert r_forbid.status == 403

            # API123: list gateways (including ?limit=50 query support), verify NO plaintext secret anywhere
            r_list = await http.get('/api/v1/admin/payment-gateways?limit=50', headers=ADMIN)
            assert r_list.status == 200, await r_list.text()
            raw_list = await r_list.text()
            assert SECRET not in raw_list
            items = _unwrap(json.loads(raw_list))
            gws = items['items'] if isinstance(items, dict) and 'items' in items else (
                items['gateways'] if isinstance(items, dict) and 'gateways' in items else items
            )
            ids = {g.get('gateway_id') or g.get('id') for g in gws}
            assert {'platega', 'telegram_stars'} <= ids

            # API79: get single gateway
            r_get = await http.get('/api/v1/admin/payment-gateways/platega', headers=ADMIN)
            assert r_get.status == 200, await r_get.text()
            raw_get = await r_get.text()
            assert SECRET not in raw_get
            gw_data = _unwrap(json.loads(raw_get))
            cur_rev = gw_data.get('revision', gw_data.get('version', {}).get('revision', 0))

            # Preview diff (0 external calls)
            r_prev = await http.post(
                '/api/v1/admin/payment-gateways/platega/preview',
                json={'enabled': True, 'minimum_minor': 5000, 'maximum_minor': 500000,
                      'custom_enabled': True, 'display_order': 10, 'expected_revision': cur_rev},
                headers=ADMIN,
            )
            assert r_prev.status == 200, await r_prev.text()
            assert gateway.posts == []

            # API80: CAS conflict with stale revision -> 409
            r_stale = await http.put(
                '/api/v1/admin/payment-gateways/platega',
                json={'enabled': True, 'minimum_minor': 5000, 'maximum_minor': 500000,
                      'custom_enabled': True, 'display_order': 10,
                      'expected_revision': int(cur_rev) + 99, 'reason': 'stale cas'},
                headers=ADMIN | {'Idempotency-Key': str(uuid4())},
            )
            assert r_stale.status == 409

            # API80: valid enable -> bumps revision, syncs topup_settings one-way
            r_put = await http.put(
                '/api/v1/admin/payment-gateways/platega',
                json={'enabled': True, 'minimum_minor': 5000, 'maximum_minor': 500000,
                      'custom_enabled': True, 'display_order': 10,
                      'expected_revision': cur_rev, 'reason': 'enable synthetic platega'},
                headers=ADMIN | {'Idempotency-Key': str(uuid4())},
            )
            assert r_put.status == 200, await r_put.text()
            ts = await pool.fetchrow('SELECT minimum, maximum, custom_enabled FROM topup_settings WHERE id=1')
            assert (ts['minimum'], ts['maximum'], ts['custom_enabled']) == (5000, 500000, True)

            # UI enabled=True NEVER bypasses closed deployment gate!
            closed_cfg = _live_cfg(cfg, payments_enabled=False, topup_mode='off', platega_enabled=False)
            async with pool.acquire() as conn:
                closed_menu = await r119.get_user_payment_gateways(conn, closed_cfg)
            assert closed_menu['gateways'] == []
            assert closed_menu['message'] == ZERO_GATEWAYS_MESSAGE

            # API82: XTR preset blocked without owner policy
            r_xtr = await http.post(
                '/api/v1/admin/presets',
                json={'gateway_id': 'telegram_stars', 'currency': 'XTR', 'minor_amount': 100,
                      'order': 10, 'active': True, 'reason': 'xtr unapproved'},
                headers=ADMIN | {'Idempotency-Key': str(uuid4())},
            )
            assert r_xtr.status in (403, 409, 422)

            # API82: invalid minor amounts (0, negative, float, bool, out-of-range) and invalid order rejected
            for bad_payload in [
                {'gateway_id': 'platega', 'currency': 'RUB', 'minor_amount': 0, 'order': 10, 'active': True},
                {'gateway_id': 'platega', 'currency': 'RUB', 'minor_amount': -5000, 'order': 10, 'active': True},
                {'gateway_id': 'platega', 'currency': 'RUB', 'minor_amount': 100.5, 'order': 10, 'active': True},
                {'gateway_id': 'platega', 'currency': 'RUB', 'minor_amount': True, 'order': 10, 'active': True},
                {'gateway_id': 'platega', 'currency': 'RUB', 'minor_amount': 1000, 'order': 10, 'active': True},
                {'gateway_id': 'platega', 'currency': 'RUB', 'minor_amount': 15000, 'order': -1, 'active': True},
                {'gateway_id': 'platega', 'currency': 'RUB', 'minor_amount': 15000, 'order': 10000, 'active': True},
            ]:
                r_bad = await http.post(
                    '/api/v1/admin/presets',
                    json=bad_payload,
                    headers=ADMIN | {'Idempotency-Key': str(uuid4())},
                )
                assert r_bad.status == 422, f'Expected 422 for {bad_payload}, got {r_bad.status}'

            # Duplicate active preset (5000 already seeded by 034_topups.sql) rejected!
            r_dup = await http.post(
                '/api/v1/admin/presets',
                json={'gateway_id': 'platega', 'currency': 'RUB', 'minor_amount': 5000, 'order': 5, 'active': True},
                headers=ADMIN | {'Idempotency-Key': str(uuid4())},
            )
            assert r_dup.status in (409, 422)

            # <=12 active presets limit + deterministic order (0..9999 + UUID tie-break)
            existing_active = await pool.fetchval(
                "SELECT count(*) FROM topup_presets WHERE gateway_id='platega' AND enabled AND NOT archived"
            )
            # Fill up to 12 active presets (with two sharing order=50 to test UUID tie-break)
            needed = 12 - existing_active
            for idx in range(needed):
                order_val = 50 if idx < 2 else 100 + idx
                payload = (
                    {
                        'preset': {
                            'gateway_id': 'platega', 'currency': 'RUB',
                            'amount_minor': 30000 + idx * 1000, 'position': order_val, 'enabled': True,
                        },
                        'expected_revision': '0',
                        'reason': 'nested admin preset payload',
                    }
                    if idx == 0 else
                    {'gateway_id': 'platega', 'currency': 'RUB',
                     'minor_amount': 30000 + idx * 1000, 'order': order_val, 'active': True}
                )
                r_add = await http.post(
                    '/api/v1/admin/presets',
                    json=payload,
                    headers=ADMIN | {'Idempotency-Key': str(uuid4())},
                )
                assert r_add.status in (200, 201), await r_add.text()

            # 13th active preset MUST be rejected!
            r_over = await http.post(
                '/api/v1/admin/presets',
                json={'gateway_id': 'platega', 'currency': 'RUB', 'minor_amount': 490000, 'order': 500, 'active': True},
                headers=ADMIN | {'Idempotency-Key': str(uuid4())},
            )
            assert r_over.status in (409, 422)

            # API81: list presets (including ?limit=50 + nested preset create check) and verify order ascending + UUID tie-break
            r_plist = await http.get('/api/v1/admin/presets?limit=50&gateway_id=platega', headers=ADMIN)
            assert r_plist.status == 200, await r_plist.text()
            plist_data = _unwrap(await r_plist.json())
            presets = plist_data['items'] if isinstance(plist_data, dict) and 'items' in plist_data else (
                plist_data['presets'] if isinstance(plist_data, dict) and 'presets' in plist_data else plist_data
            )
            order_keys = [
                (p.get('order', p.get('position', 0)), str(p.get('id') or p.get('preset_id')))
                for p in presets
            ]
            assert order_keys == sorted(order_keys)

            # A68: admin topup-preview creates 0 orders and 0 external calls
            r_a68 = await http.post('/api/v1/admin/topup-preview', json={}, headers=ADMIN)
            assert r_a68.status == 200, await r_a68.text()
            a68 = _unwrap(await r_a68.json())
            assert len(a68.get('gateways') or []) == 1
            assert await pool.fetchval('SELECT count(*) FROM payments') == 0
            assert gateway.posts == []
    finally:
        await payments.client.close()


@requires_pg
async def test_r119_pg_zero_one_gateways_telegram_miniapp_parity_and_direct_api_deny(env):
    from miniapp.backend.web import create_app as create_miniapp
    r119, pool, cfg, owner, ordinary, payments, gateway = await _pg_setup(env)
    tg = TelegramApp(pool, cfg, BroadcastTransport(pool))
    tg.topups = payments
    tg.topup_ui.payments = payments
    app = create_miniapp(pool, cfg, view=tg)
    n = 0

    async def tg_send(text=None, callback=None, chat=101):
        nonlocal n
        n += 1
        await tg.handle(event(n, text, callback=callback, chat=chat))
        active = (await tg.navigation.read(chat)).active_id
        return tg.bot.messages.get(active)

    try:
        async with TestClient(TestServer(app)) as http:
            # Step 1: Explicitly publish rev=1 with enabled=False so both Mini App and Telegram enforce R1-19 zero-gateway parity
            r_dis0 = await http.put(
                '/api/v1/admin/payment-gateways/platega',
                json={'enabled': False, 'minimum_minor': 5000, 'maximum_minor': 500000,
                      'custom_enabled': True, 'display_order': 10,
                      'expected_revision': 0, 'reason': 'explicitly disabled'},
                headers=ADMIN | {'Idempotency-Key': str(uuid4())},
            )
            assert r_dis0.status == 200, await r_dis0.text()

            # API83: Mini App sees 0 gateways + exact ZERO_GATEWAYS_MESSAGE
            r_u0 = await http.get('/api/v1/payment-gateways', headers=USER)
            assert r_u0.status == 200, await r_u0.text()
            u0 = _unwrap(await r_u0.json())
            assert u0['gateways'] == [] and u0['message'] == ZERO_GATEWAYS_MESSAGE

            # Telegram TopupUI.panel() matches Mini App with exact ZERO_GATEWAYS_MESSAGE and only Мои платежи + ← Назад!
            panel0 = await tg_send(TOPUP_MENU, chat=101)
            assert panel0[1] == ZERO_GATEWAYS_MESSAGE
            assert set(routes(panel0).values()) == {'tuhistory:0', 'section:2'}

            # API84: Direct API topup while disabled -> denied, 0 orders, 0 checkout calls!
            r_deny = await http.post(
                '/api/v1/topups',
                json={'gateway_id': 'platega', 'amount_minor': 10000},
                headers=USER | {'Idempotency-Key': str(uuid4())},
            )
            assert r_deny.status in (403, 409, 422)
            assert await pool.fetchval('SELECT count(*) FROM payments') == 0
            assert await pool.fetchval('SELECT count(*) FROM topup_orders') == 0
            assert gateway.posts == []

            # Step 2: Enable platega (rev=2) -> parity between Mini App and Telegram!
            r_en = await http.put(
                '/api/v1/admin/payment-gateways/platega',
                json={'enabled': True, 'minimum_minor': 5000, 'maximum_minor': 500000,
                      'custom_enabled': True, 'display_order': 10,
                      'expected_revision': 1, 'reason': 'enable platega'},
                headers=ADMIN | {'Idempotency-Key': str(uuid4())},
            )
            assert r_en.status == 200, await r_en.text()

            r_u1 = await http.get('/api/v1/payment-gateways', headers=USER)
            assert r_u1.status == 200, await r_u1.text()
            u1 = _unwrap(await r_u1.json())
            assert len(u1['gateways']) == 1
            api_presets = u1.get('presets') or u1['gateways'][0].get('presets') or []
            assert len(api_presets) >= 1
            first_preset_id = str(api_presets[0].get('id') or api_presets[0].get('preset_id'))

            panel1 = await tg_send(TOPUP_MENU, chat=101)
            tg_routes1 = routes(panel1)
            assert '✏️ Своя сумма' in tg_routes1
            tg_preset_ids = [cb.split(':')[1] for cb in tg_routes1.values() if cb.startswith('tupick:')]
            api_preset_ids = [str(p.get('id') or p.get('preset_id')) for p in api_presets]
            assert tg_preset_ids == api_preset_ids[:len(tg_preset_ids)]

            # API84: preset_id XOR amount_minor enforced!
            r_xor = await http.post(
                '/api/v1/topups',
                json={'gateway_id': 'platega', 'preset_id': first_preset_id, 'amount_minor': 5000},
                headers=USER | {'Idempotency-Key': str(uuid4())},
            )
            assert r_xor.status == 422

            # API84: valid preset topup returns 202 and persists R1-19 snapshot columns
            r_ok = await http.post(
                '/api/v1/topups',
                json={'gateway_id': 'platega', 'preset_id': first_preset_id},
                headers=USER | {'Idempotency-Key': str(uuid4())},
            )
            assert r_ok.status == 202, await r_ok.text()
            created = _unwrap(await r_ok.json())
            order_id = created.get('id') or created.get('order_id') or created.get('payment_id')
            assert order_id
            db_order = await pool.fetchrow('SELECT * FROM topup_orders WHERE payment_id=$1', uid(order_id))
            assert db_order['gateway_id'] == 'platega'
            assert db_order['gateway_version_id'] is not None
            assert str(db_order['preset_id']) == first_preset_id
            assert db_order['selector_kind'] == 'preset'

            # API85: owner reads order -> 200; other user -> 404
            r_own = await http.get(f'/api/v1/topups/{order_id}', headers=USER)
            assert r_own.status == 200, await r_own.text()
            owner_user_headers = {
                'Host': 'flowgen.jcmir.ru',
                'Origin': 'https://flowgen.jcmir.ru',
                'Authorization': 'Bearer ' + 'c' * 43,
                'X-Contract-Version': 'r1',
            }
            r_other = await http.get(f'/api/v1/topups/{order_id}', headers=owner_user_headers)
            assert r_other.status == 404

            # Step 3: Capture stale Telegram buttons BEFORE disable, then disable platega (rev=3)
            stale_pick = next(cb for cb in tg_routes1.values() if cb.startswith('tupick:'))
            stale_own = tg_routes1['✏️ Своя сумма']
            orders_before_disable = await pool.fetchval('SELECT count(*) FROM topup_orders')
            posts_before_disable = len(gateway.posts)

            r_dis2 = await http.put(
                '/api/v1/admin/payment-gateways/platega',
                json={'enabled': False, 'minimum_minor': 5000, 'maximum_minor': 500000,
                      'custom_enabled': True, 'display_order': 10,
                      'expected_revision': 2, 'reason': 'disable before stale click'},
                headers=ADMIN | {'Idempotency-Key': str(uuid4())},
            )
            assert r_dis2.status == 200, await r_dis2.text()

            # Clicking stale tupick & tuown buttons in Telegram -> active message edited in-place with
            # ZERO_GATEWAYS_MESSAGE, callback acked cleanly, 0 new orders, 0 external POSTs!
            ev_before_stale = len(tg.bot.events)
            ans_before_stale = len(tg.bot.answers)
            res_stale = await tg_send(callback=stale_pick, chat=101)
            active_stale = (await tg.navigation.read(101)).active_id
            assert res_stale[1] == ZERO_GATEWAYS_MESSAGE
            assert ('edit', active_stale) in tg.bot.events[ev_before_stale:]
            assert len(tg.bot.answers) > ans_before_stale and tg.bot.answers[-1][1].get('text') is None

            ev_before_own = len(tg.bot.events)
            ans_before_own = len(tg.bot.answers)
            res_own = await tg_send(callback=stale_own, chat=101)
            active_own = (await tg.navigation.read(101)).active_id
            assert res_own[1] == ZERO_GATEWAYS_MESSAGE
            assert ('edit', active_own) in tg.bot.events[ev_before_own:]
            assert len(tg.bot.answers) > ans_before_own and tg.bot.answers[-1][1].get('text') is None
            assert await pool.fetchval('SELECT count(*) FROM topup_orders') == orders_before_disable
            assert len(gateway.posts) == posts_before_disable
    finally:
        await payments.client.close()


@requires_pg
async def test_r119_pg_mandatory_e2e_invoice_a_edit_preset_invoice_b_disable_reconcile_refund_unknown(env):
    """Full R1-19 mandatory E2E: Invoice A -> edit preset -> Invoice B -> disable -> stale deny ->
    post-disable callback A once -> replay idempotent -> mismatch rejected -> partial/full refund -> unknown no retry."""
    from miniapp.backend.web import create_app as create_miniapp
    r119, pool, cfg, owner, ordinary, payments, gateway = await _pg_setup(env)
    tg = TelegramApp(pool, cfg, BroadcastTransport(pool))
    tg.topups = payments
    tg.topup_ui.payments = payments
    app = create_miniapp(pool, cfg, view=tg)
    headers = {'X-MerchantId': MERCHANT, 'X-Secret': SECRET}
    n = 0

    async def tg_send(text=None, callback=None, chat=101):
        nonlocal n
        n += 1
        await tg.handle(event(n, text, callback=callback, chat=chat))
        active = (await tg.navigation.read(chat)).active_id
        return tg.bot.messages.get(active)

    try:
        async with TestClient(TestServer(app)) as http:
            # 1. Enable platega (rev 0 -> 1)
            r_en = await http.put(
                '/api/v1/admin/payment-gateways/platega',
                json={'enabled': True, 'minimum_minor': 5000, 'maximum_minor': 500000,
                      'custom_enabled': True, 'display_order': 10,
                      'expected_revision': 0, 'reason': 'enable for mandatory e2e'},
                headers=ADMIN | {'Idempotency-Key': str(uuid4())},
            )
            assert r_en.status == 200, await r_en.text()

            # Pick existing 100 RUB (10000 kopecks) preset
            preset_row = await pool.fetchrow(
                "SELECT id, amount, revision FROM topup_presets WHERE gateway_id='platega' AND amount=10000 AND enabled LIMIT 1"
            )
            assert preset_row is not None
            p1_id = preset_row['id']

            # 2. Create synthetic pending Invoice A via preset P1 (10000 kopecks = 1000 tokens)
            inv_a = await payments.quote(
                ordinary, 101, None, uuid4().hex[:12],
                gateway_id='platega', preset_id=p1_id, enforce_r119_gate=True,
            )
            assert inv_a['amount'] == 10000 and inv_a['credits'] == 1000
            assert inv_a['preset_id'] == p1_id and inv_a['gateway_version_id'] is not None
            inv_a = await payments.create(ordinary, inv_a['id'])
            assert inv_a['state'] == 'pending' and len(gateway.posts) == 1

            # 3. Edit preset P1 (10000 -> 15000 kopecks) and create Invoice B
            r_edit = await http.post(
                '/api/v1/admin/presets',
                json={'id': str(p1_id), 'gateway_id': 'platega', 'currency': 'RUB',
                      'minor_amount': 15000, 'order': 20, 'active': True, 'reason': 'edit preset P1'},
                headers=ADMIN | {'Idempotency-Key': str(uuid4())},
            )
            assert r_edit.status in (200, 201), await r_edit.text()

            inv_b = await payments.quote(
                ordinary, 101, None, uuid4().hex[:12],
                gateway_id='platega', preset_id=p1_id, enforce_r119_gate=True,
            )
            assert inv_b['amount'] == 15000 and inv_b['credits'] == 1500
            assert inv_b['preset_revision'] != inv_a['preset_revision']
            inv_b = await payments.create(ordinary, inv_b['id'])
            assert inv_b['state'] == 'pending' and len(gateway.posts) == 2

            # Invoice A's immutable terms are untouched!
            inv_a_recheck = await payments.owned(ordinary, inv_a['id'])
            assert inv_a_recheck['amount'] == 10000 and inv_a_recheck['credits'] == 1000

            # Quote a stale `new` Order C and open Telegram panel BEFORE disabling gateway
            order_c = await payments.quote(
                ordinary, 101, None, uuid4().hex[:12],
                gateway_id='platega', preset_id=p1_id, enforce_r119_gate=True,
            )
            assert order_c['state'] == 'new'
            panel_before = await tg_send(TOPUP_MENU, chat=101)
            stale_tg_cb = next(cb for cb in routes(panel_before).values() if cb.startswith('tupick:'))

            # 4. Disable gateway platega (rev 1 -> 2)
            r_dis = await http.put(
                '/api/v1/admin/payment-gateways/platega',
                json={'enabled': False, 'minimum_minor': 5000, 'maximum_minor': 500000,
                      'custom_enabled': True, 'display_order': 10,
                      'expected_revision': 1, 'reason': 'disable platega'},
                headers=ADMIN | {'Idempotency-Key': str(uuid4())},
            )
            assert r_dis.status == 200, await r_dis.text()

            # 5. Stale Telegram button, direct API quote, and stale `new` Order C create are ALL denied!
            orders_count = await pool.fetchval('SELECT count(*) FROM topup_orders')
            await tg_send(callback=stale_tg_cb, chat=101)
            assert await pool.fetchval('SELECT count(*) FROM topup_orders') == orders_count
            with pytest.raises(r119.GatewayError):
                await payments.quote(
                    ordinary, 101, None, uuid4().hex[:12],
                    gateway_id='platega', preset_id=p1_id, enforce_r119_gate=True,
                )
            with pytest.raises(r119.GatewayError):
                await payments.create(ordinary, order_c['id'])
            assert (await payments.owned(ordinary, order_c['id']))['state'] == 'new'
            assert len(gateway.posts) == 2

            # 6. Authenticated callback for Invoice A AFTER gateway disable -> settles ONCE!
            before_bal = await pool.fetchval(
                "SELECT available FROM wallets WHERE user_id=$1 AND mode='live'", ordinary
            )
            cb_a = gateway.event(inv_a['id'], 'CONFIRMED')
            # Unauthenticated API106 callback -> 401
            r_cb_unauth = await http.post('/api/v1/payments/platega/callbacks', data=cb_a)
            assert r_cb_unauth.status == 401
            # Unknown gateway API106 -> 422
            r_cb_unk = await http.post('/api/v1/payments/unknown_gw/callbacks', data=cb_a)
            assert r_cb_unk.status == 422
            # Authenticated callback A via API106 -> 200 and settles ONCE
            r_cb1 = await http.post('/api/v1/payments/platega/callbacks', data=cb_a, headers=headers)
            assert r_cb1.status == 200, await r_cb1.text()
            assert await pool.fetchval("SELECT count(*) FROM ledger WHERE payment_id=$1 AND kind='topup'", inv_a['id']) == 1
            assert await pool.fetchval(
                "SELECT available FROM wallets WHERE user_id=$1 AND mode='live'", ordinary
            ) == before_bal + 1000

            # 7. Idempotent webhook replay AFTER disable -> still 1 ledger credit!
            r_cb2 = await http.post('/api/v1/payments/platega/callbacks', data=cb_a, headers=headers)
            assert r_cb2.status == 200
            assert await pool.fetchval("SELECT count(*) FROM ledger WHERE payment_id=$1 AND kind='topup'", inv_a['id']) == 1
            assert await pool.fetchval(
                "SELECT available FROM wallets WHERE user_id=$1 AND mode='live'", ordinary
            ) == before_bal + 1000

            # 8. Tampered / mismatched callbacks (amount, currency, merchant) rejected!
            bad_amount_cb = gateway.event(inv_b['id'], 'CONFIRMED', amount_override=999)
            r_bad_amt = await http.post('/api/v1/payments/platega/callbacks', data=bad_amount_cb, headers=headers)
            assert r_bad_amt.status in (400, 422)
            bad_cur_cb = gateway.event(inv_b['id'], 'CONFIRMED', currency_override='USD')
            r_bad_cur = await http.post('/api/v1/payments/platega/callbacks', data=bad_cur_cb, headers=headers)
            assert r_bad_cur.status in (400, 422)
            gateway.override_merchant = str(UUID(int=9999))
            r_bad_merch = await http.post(
                '/api/v1/payments/platega/callbacks',
                data=gateway.event(inv_b['id'], 'CONFIRMED'),
                headers=headers,
            )
            assert r_bad_merch.status in (400, 422)
            gateway.override_merchant = None
            assert await pool.fetchval("SELECT count(*) FROM ledger WHERE payment_id=$1 AND kind='topup'", inv_b['id']) == 0

            # 9. Synthetic partial & full refund reconciliation of Invoice A AFTER gateway disable!
            gateway.states[str(inv_a['id'])] = 'PARTIALLY_REFUNDED'
            gateway.refunds[str(inv_a['id'])] = 25
            r_part = await http.post(
                '/api/v1/payments/platega/callbacks',
                data=gateway.event(inv_a['id'], 'PARTIALLY_REFUNDED', refunded_amount=25),
                headers=headers,
            )
            assert r_part.status == 200, await r_part.text()
            assert await pool.fetchval(
                "SELECT available FROM wallets WHERE user_id=$1 AND mode='live'", ordinary
            ) == before_bal + 750

            gateway.states[str(inv_a['id'])] = 'CHARGEBACKED'
            await payments.check(ordinary, inv_a['id'])
            assert (await payments.owned(ordinary, inv_a['id']))['state'] == 'refunded'
            assert await pool.fetchval(
                "SELECT available FROM wallets WHERE user_id=$1 AND mode='live'", ordinary
            ) == before_bal
            assert await pool.fetchval(
                'SELECT count(*) FROM topup_adjustments WHERE payment_id=$1', inv_a['id']
            ) == 2

            # 10. Unknown create outcome stays `unknown` without duplicate POST and recovers after disable!
            r_reen = await http.put(
                '/api/v1/admin/payment-gateways/platega',
                json={'enabled': True, 'minimum_minor': 5000, 'maximum_minor': 500000,
                      'custom_enabled': True, 'display_order': 10,
                      'expected_revision': 2, 'reason': 're-enable for unknown outcome'},
                headers=ADMIN | {'Idempotency-Key': str(uuid4())},
            )
            assert r_reen.status == 200
            inv_u = await payments.quote(
                ordinary, 101, 10000, uuid4().hex[:12],
                gateway_id='platega', selector_kind='custom', enforce_r119_gate=True,
            )
            gateway.drop_response = True
            with pytest.raises(Rejected, match='Исход создания платежа неизвестен'):
                await payments.create(ordinary, inv_u['id'])
            assert (await payments.owned(ordinary, inv_u['id']))['state'] == 'unknown'
            assert len(gateway.posts) == 3

            # Disable again, verify NO duplicate POST on create(), and recovery via export works!
            r_dis3 = await http.put(
                '/api/v1/admin/payment-gateways/platega',
                json={'enabled': False, 'minimum_minor': 5000, 'maximum_minor': 500000,
                      'custom_enabled': True, 'display_order': 10,
                      'expected_revision': 3, 'reason': 'disable after unknown'},
                headers=ADMIN | {'Idempotency-Key': str(uuid4())},
            )
            assert r_dis3.status == 200
            await payments.create(ordinary, inv_u['id'])
            assert len(gateway.posts) == 3
            await payments.check(ordinary, inv_u['id'])
            assert len(gateway.posts) == 3 and gateway.exports == 1
            assert (await payments.owned(ordinary, inv_u['id']))['state'] == 'paid'
    finally:
        await payments.client.close()


# ---------------------------------------------------------------------------
# DW01-B01 & DW01-B02: Preset DB/UI/Concurrency Invariants & Snapshot Integrity
# ---------------------------------------------------------------------------

async def test_r119_dw01_b02_explicit_snapshot_validation_without_pg(monkeypatch):
    user_id = uuid4()
    gw_ver_id = uuid4()
    preset_id = uuid4()
    state = {
        'user_id': user_id,
        'r119_active': False,
        'payments': {},
        'orders': {},
        'payment_inserts': [],
        'order_inserts': [],
    }
    pool = _FakePool(state)
    cfg = _live_cfg()
    gateway = SyntheticPlategaGateway()
    client = _make_client(gateway)
    payments = Topups(pool, cfg, client)

    async def _noop(conn, u):
        return None

    monkeypatch.setattr(payments.svc, 'authorize', _noop)
    import elevenbot.financial_review as fr_mod
    monkeypatch.setattr(fr_mod, 'require_economic_admission', _noop)

    try:
        # 1. Legacy quote (no explicit snapshot args) persists clean NULL snapshot columns.
        legacy_order = await payments.quote(user_id, 100, 10000, 'c' * 12)
        assert legacy_order['gateway_id'] is None
        assert legacy_order['gateway_version_id'] is None
        assert legacy_order['preset_id'] is None
        assert legacy_order['preset_revision'] is None
        assert legacy_order['selector_kind'] is None

        # 2. Invalid explicit snapshot combinations rejected BEFORE any INSERT into payments/topup_orders!
        inserts_before = (len(state['payment_inserts']), len(state['order_inserts']))
        bad_cases = [
            {'selector_kind': 'preset', 'gateway_version_id': gw_ver_id, 'preset_id': None, 'preset_revision': 1},
            {'selector_kind': 'preset', 'gateway_version_id': gw_ver_id, 'preset_id': preset_id, 'preset_revision': None},
            {'selector_kind': 'preset', 'gateway_version_id': gw_ver_id, 'preset_id': preset_id, 'preset_revision': 0},
            {'selector_kind': 'preset', 'gateway_version_id': gw_ver_id, 'preset_id': preset_id, 'preset_revision': True},
            {'selector_kind': 'custom', 'gateway_version_id': gw_ver_id, 'preset_id': preset_id, 'preset_revision': None},
            {'selector_kind': 'custom', 'gateway_version_id': gw_ver_id, 'preset_id': None, 'preset_revision': 1},
            {'selector_kind': 'custom', 'gateway_version_id': None, 'preset_id': None, 'preset_revision': None},
            {'selector_kind': 'invalid', 'gateway_version_id': gw_ver_id, 'preset_id': None, 'preset_revision': None},
            {'selector_kind': None, 'gateway_version_id': gw_ver_id, 'preset_id': None, 'preset_revision': None},
        ]
        for idx, kwargs in enumerate(bad_cases):
            with pytest.raises(Rejected):
                await payments.quote(user_id, 100, 10000, f'{idx:012x}', **kwargs)
        assert (len(state['payment_inserts']), len(state['order_inserts'])) == inserts_before
    finally:
        await client.close()


@requires_pg
async def test_r119_pg_dw01_b01_topup_ui_invariants_archive_and_sql_trigger(env):
    """DW01-B01 (a)+(b): topup_ui admin paths & direct SQL enforce uniqueness, limit 12, XTR block, archive."""
    from miniapp.backend.web import create_app as create_miniapp
    r119, pool, cfg, owner, ordinary, payments, gateway = await _pg_setup(env)
    tg = TelegramApp(pool, cfg, BroadcastTransport(pool))
    tg.topups = payments
    tg.topup_ui.payments = payments
    app = create_miniapp(pool, cfg, view=tg)
    try:
        async with TestClient(TestServer(app)) as http:
            # Enable platega so gateway is R1-19 managed (revision=1, min=5000, max=500000)
            r_en = await http.put(
                '/api/v1/admin/payment-gateways/platega',
                json={'enabled': True, 'minimum_minor': 5000, 'maximum_minor': 500000,
                      'custom_enabled': True, 'display_order': 10,
                      'expected_revision': 0, 'reason': 'enable for dw01-b01'},
                headers=ADMIN | {'Idempotency-Key': str(uuid4())},
            )
            assert r_en.status == 200, await r_en.text()

            # (a) TopupUI legacy admin handlers enforce R1-19 invariants:
            # 1. tuadd duplicate active amount (100 RUB = 10000 already seeded) -> Rejected!
            with pytest.raises(Rejected):
                await tg.topup_ui.input(owner, 100, '100', {'topup_admin': {'action': 'add'}})

            # 2. tuadd out-of-range amount (10 RUB = 1000 < min 5000) -> Rejected!
            with pytest.raises(Rejected):
                await tg.topup_ui.input(owner, 100, '10', {'topup_admin': {'action': 'add'}})

            # 3. tuadd valid presets up to 12 active total -> sets changed_by + r119_preset_versions + audit!
            existing_active = await pool.fetchval(
                "SELECT count(*) FROM topup_presets WHERE gateway_id='platega' AND enabled AND NOT archived"
            )
            needed = 12 - existing_active
            for idx in range(needed):
                rub = 300 + idx * 10
                await tg.topup_ui.input(owner, 100, str(rub), {'topup_admin': {'action': 'add'}})
            assert await pool.fetchval(
                "SELECT count(*) FROM topup_presets WHERE gateway_id='platega' AND enabled AND NOT archived"
            ) == 12
            added_row = await pool.fetchrow(
                "SELECT * FROM topup_presets WHERE gateway_id='platega' AND amount=30000 AND NOT archived"
            )
            assert added_row is not None and added_row['changed_by'] == owner
            assert await pool.fetchval(
                "SELECT count(*) FROM r119_preset_versions WHERE preset_id=$1 AND action='preset.created'",
                added_row['id'],
            ) == 1
            assert await pool.fetchval(
                "SELECT count(*) FROM r119_gateway_audit WHERE preset_id=$1 AND action='preset.created'",
                added_row['id'],
            ) == 1

            # 4. tuadd 13th active preset -> Rejected!
            with pytest.raises(Rejected):
                await tg.topup_ui.input(owner, 100, '999', {'topup_admin': {'action': 'add'}})

            # 5. tuedit to duplicate active amount (100 RUB) -> Rejected!
            with pytest.raises(Rejected):
                await tg.topup_ui.input(
                    owner, 100, '100', {'topup_admin': {'action': 'edit', 'id': str(added_row['id'])}},
                )
            # tuedit to valid unique amount (305 RUB = 30500) -> bumps revision & records history!
            await tg.topup_ui.input(
                owner, 100, '305', {'topup_admin': {'action': 'edit', 'id': str(added_row['id'])}},
            )
            edited = await pool.fetchrow('SELECT * FROM topup_presets WHERE id=$1', added_row['id'])
            assert edited['amount'] == 30500 and edited['revision'] == 2 and edited['changed_by'] == owner

            # 6. tutoggle disable -> allows adding 12th slot with 305 RUB -> re-enabling old 305 RUB rejected!
            await tg.topup_ui.admin(owner, 100, 'tutoggle', str(added_row['id']))
            assert not await pool.fetchval('SELECT enabled FROM topup_presets WHERE id=$1', added_row['id'])
            await tg.topup_ui.input(owner, 100, '305', {'topup_admin': {'action': 'add'}})
            # Now 12 active AND 30500 is taken -> tutoggle enable MUST be rejected!
            with pytest.raises(Rejected):
                await tg.topup_ui.admin(owner, 100, 'tutoggle', str(added_row['id']))

            # 7. tudelete on preset referenced by topup_orders -> ARCHIVES instead of hard DELETE!
            ref_preset = await pool.fetchrow(
                "SELECT id FROM topup_presets WHERE gateway_id='platega' AND amount=10000 AND enabled LIMIT 1"
            )
            order = await payments.quote(
                ordinary, 101, None, uuid4().hex[:12],
                gateway_id='platega', preset_id=ref_preset['id'], enforce_r119_gate=True,
            )
            assert order['preset_id'] == ref_preset['id']
            await tg.topup_ui.admin(owner, 100, 'tudelete', str(ref_preset['id']))
            archived_row = await pool.fetchrow('SELECT enabled, archived, revision FROM topup_presets WHERE id=$1', ref_preset['id'])
            assert archived_row is not None and not archived_row['enabled'] and archived_row['archived']
            assert await pool.fetchval(
                "SELECT count(*) FROM r119_preset_versions WHERE preset_id=$1 AND action='preset.archived'",
                ref_preset['id'],
            ) == 1

            # (b) Direct SQL INSERT/UPDATE on managed gateway catches UniqueViolationError & CheckViolationError!
            # Fill back up to 12 active presets first
            cur_cnt = await pool.fetchval(
                "SELECT count(*) FROM topup_presets WHERE gateway_id='platega' AND enabled AND NOT archived"
            )
            if cur_cnt < 12:
                await pool.execute(
                    """INSERT INTO topup_presets(amount, enabled, position, gateway_id, currency)
                       VALUES(41000, true, 500, 'platega', 'RUB')"""
                )
            assert await pool.fetchval(
                "SELECT count(*) FROM topup_presets WHERE gateway_id='platega' AND enabled AND NOT archived"
            ) == 12

            # Direct SQL duplicate active amount -> UniqueViolationError
            with pytest.raises(asyncpg.UniqueViolationError):
                await pool.execute(
                    """INSERT INTO topup_presets(amount, enabled, position, gateway_id, currency)
                       VALUES(5000, true, 501, 'platega', 'RUB')"""
                )

            # Direct SQL 13th active preset (distinct amount) -> CheckViolationError
            with pytest.raises(asyncpg.CheckViolationError):
                await pool.execute(
                    """INSERT INTO topup_presets(amount, enabled, position, gateway_id, currency)
                       VALUES(42000, true, 502, 'platega', 'RUB')"""
                )

            # Direct SQL active XTR preset -> CheckViolationError
            with pytest.raises(asyncpg.CheckViolationError):
                await pool.execute(
                    """INSERT INTO topup_presets(amount, enabled, position, gateway_id, currency, changed_by)
                       VALUES(100, true, 10, 'telegram_stars', 'XTR', $1)""",
                    owner,
                )

            # Direct SQL UPDATE enabling disabled preset when 12 active exist -> CheckViolationError
            with pytest.raises(asyncpg.CheckViolationError):
                await pool.execute(
                    'UPDATE topup_presets SET amount=43000, enabled=true WHERE id=$1',
                    added_row['id'],
                )
    finally:
        await payments.client.close()


@requires_pg
async def test_r119_pg_dw01_b01_concurrent_preset_creation_duplicate_and_limit_12(env):
    """DW01-B01 (c): Concurrent asyncio.gather duplicate amount & 12th-slot race admit exactly 1 winner."""
    from miniapp.backend.web import create_app as create_miniapp
    r119, pool, cfg, owner, ordinary, payments, gateway = await _pg_setup(env)
    tg = TelegramApp(pool, cfg, BroadcastTransport(pool))
    tg.topups = payments
    tg.topup_ui.payments = payments
    app = create_miniapp(pool, cfg, view=tg)
    try:
        async with TestClient(TestServer(app)) as http:
            r_en = await http.put(
                '/api/v1/admin/payment-gateways/platega',
                json={'enabled': True, 'minimum_minor': 5000, 'maximum_minor': 500000,
                      'custom_enabled': True, 'display_order': 10,
                      'expected_revision': 0, 'reason': 'enable for concurrency'},
                headers=ADMIN | {'Idempotency-Key': str(uuid4())},
            )
            assert r_en.status == 200, await r_en.text()

            # 1. Duplicate amount race: 5 concurrent POSTs for 75000 -> exactly 1 succeeds (201), 4 get 409/422!
            async def post_preset(minor, order_val):
                resp = await http.post(
                    '/api/v1/admin/presets',
                    json={'gateway_id': 'platega', 'currency': 'RUB',
                          'minor_amount': minor, 'order': order_val, 'active': True,
                          'reason': f'race {minor}'},
                    headers=ADMIN | {'Idempotency-Key': str(uuid4())},
                )
                return resp.status

            dup_statuses = await asyncio.gather(*(post_preset(75000, 100 + i) for i in range(5)))
            assert dup_statuses.count(201) == 1, f'Expected 1 winner, got {dup_statuses}'
            assert all(s in (409, 422) for s in dup_statuses if s != 201), dup_statuses
            assert await pool.fetchval(
                "SELECT count(*) FROM topup_presets WHERE gateway_id='platega' AND amount=75000 AND enabled AND NOT archived"
            ) == 1

            # 2. Fill to 11 active presets, then race 5 distinct amounts for the 12th slot -> exactly 1 succeeds!
            cur = await pool.fetchval(
                "SELECT count(*) FROM topup_presets WHERE gateway_id='platega' AND enabled AND NOT archived"
            )
            for idx in range(11 - cur):
                st = await post_preset(60000 + idx * 1000, 200 + idx)
                assert st == 201
            assert await pool.fetchval(
                "SELECT count(*) FROM topup_presets WHERE gateway_id='platega' AND enabled AND NOT archived"
            ) == 11

            slot_statuses = await asyncio.gather(*(post_preset(81000 + i * 1000, 300 + i) for i in range(5)))
            assert slot_statuses.count(201) == 1, f'Expected 1 winner for 12th slot, got {slot_statuses}'
            assert all(s in (409, 422) for s in slot_statuses if s != 201), slot_statuses
            assert await pool.fetchval(
                "SELECT count(*) FROM topup_presets WHERE gateway_id='platega' AND enabled AND NOT archived"
            ) == 12
    finally:
        await payments.client.close()


@requires_pg
async def test_r119_pg_dw01_b02_topup_orders_snapshot_integrity_and_legacy_reconciliation(env):
    """DW01-B02: DB CHECK + trigger + Topups.quote reject all invalid snapshots while legacy & Invoice A reconcile."""
    from miniapp.backend.web import create_app as create_miniapp
    r119, pool, cfg, owner, ordinary, payments, gateway = await _pg_setup(env)
    tg = TelegramApp(pool, cfg, BroadcastTransport(pool))
    tg.topups = payments
    tg.topup_ui.payments = payments
    app = create_miniapp(pool, cfg, view=tg)
    headers = {'X-MerchantId': MERCHANT, 'X-Secret': SECRET}
    try:
        async with TestClient(TestServer(app)) as http:
            # Enable platega (rev 0 -> 1)
            r_en = await http.put(
                '/api/v1/admin/payment-gateways/platega',
                json={'enabled': True, 'minimum_minor': 5000, 'maximum_minor': 500000,
                      'custom_enabled': True, 'display_order': 10,
                      'expected_revision': 0, 'reason': 'enable for dw01-b02'},
                headers=ADMIN | {'Idempotency-Key': str(uuid4())},
            )
            assert r_en.status == 200, await r_en.text()

            platega_ver_id = await pool.fetchval(
                "SELECT published_id FROM r119_gateway_heads WHERE gateway_id='platega'"
            )
            stars_ver_id = await pool.fetchval(
                "SELECT published_id FROM r119_gateway_heads WHERE gateway_id='telegram_stars'"
            )
            platega_preset = await pool.fetchrow(
                "SELECT id, revision FROM topup_presets WHERE gateway_id='platega' AND amount=10000 AND enabled LIMIT 1"
            )
            # Seed a disabled telegram_stars preset (inactive so XTR active trigger allows it) to test cross-gateway preset FK!
            stars_preset_id = uuid4()
            await pool.execute(
                """INSERT INTO topup_presets(id, amount, enabled, position, gateway_id, currency, revision, archived)
                   VALUES($1, 100, false, 10, 'telegram_stars', 'XTR', 1, false)""",
                stars_preset_id,
            )

            # Helper to insert a raw payment + attempt raw topup_orders insert inside a rolled-back transaction
            async def assert_raw_snapshot_rejected(exc_type, *, gw_id, gw_ver, p_id, p_rev, sel):
                async with pool.acquire() as conn:
                    tx = conn.transaction()
                    await tx.start()
                    try:
                        pid = uuid4()
                        await conn.execute(
                            """INSERT INTO payments(id,user_id,amount,credits,currency,tariff,status,provider,creation_state)
                               VALUES($1,$2,10000,1000,'RUB','topup-v1','pending','platega','new')""",
                            pid, ordinary,
                        )
                        with pytest.raises(exc_type):
                            async with conn.transaction():
                                await conn.execute(
                                    """INSERT INTO topup_orders(
                                           payment_id,user_id,chat_id,request_key,mode,merchant_id,rate_tokens,rate_rubles,
                                           gateway_id,gateway_version_id,preset_id,preset_revision,selector_kind
                                       ) VALUES($1,$2,101,$3,'live',$4,100,10,$5,$6,$7,$8,$9)""",
                                    pid, ordinary, uuid4().hex[:12], UUID(MERCHANT),
                                    gw_id, gw_ver, p_id, p_rev, sel,
                                )
                    finally:
                        await tx.rollback()

            # 1. gateway_version_id of ANOTHER gateway -> ForeignKeyViolationError (SQL) & Rejected (Python)
            await assert_raw_snapshot_rejected(
                asyncpg.ForeignKeyViolationError,
                gw_id='platega', gw_ver=stars_ver_id, p_id=None, p_rev=None, sel='custom',
            )
            with pytest.raises(Rejected):
                await payments.quote(
                    ordinary, 101, 10000, uuid4().hex[:12],
                    gateway_id='platega', gateway_version_id=stars_ver_id, selector_kind='custom',
                )

            # 2. preset_id of ANOTHER gateway -> ForeignKeyViolationError (SQL) & Rejected (Python)
            await assert_raw_snapshot_rejected(
                asyncpg.ForeignKeyViolationError,
                gw_id='platega', gw_ver=platega_ver_id, p_id=stars_preset_id, p_rev=1, sel='preset',
            )
            with pytest.raises(Rejected):
                await payments.quote(
                    ordinary, 101, 10000, uuid4().hex[:12],
                    gateway_id='platega', gateway_version_id=platega_ver_id,
                    preset_id=stars_preset_id, preset_revision=1, selector_kind='preset',
                )

            # 3. Non-existent preset_revision=999 -> ForeignKeyViolationError (SQL) & Rejected (Python)
            await assert_raw_snapshot_rejected(
                asyncpg.ForeignKeyViolationError,
                gw_id='platega', gw_ver=platega_ver_id, p_id=platega_preset['id'], p_rev=999, sel='preset',
            )
            with pytest.raises(Rejected):
                await payments.quote(
                    ordinary, 101, 10000, uuid4().hex[:12],
                    gateway_id='platega', gateway_version_id=platega_ver_id,
                    preset_id=platega_preset['id'], preset_revision=999, selector_kind='preset',
                )

            # 4. selector_kind='preset' without preset_id -> CheckViolationError (SQL) & Rejected (Python)
            await assert_raw_snapshot_rejected(
                asyncpg.CheckViolationError,
                gw_id='platega', gw_ver=platega_ver_id, p_id=None, p_rev=1, sel='preset',
            )
            with pytest.raises(Rejected):
                await payments.quote(
                    ordinary, 101, 10000, uuid4().hex[:12],
                    gateway_id='platega', gateway_version_id=platega_ver_id,
                    preset_id=None, preset_revision=1, selector_kind='preset',
                )

            # 5. selector_kind='custom' WITH preset_id -> CheckViolationError (SQL) & Rejected (Python)
            await assert_raw_snapshot_rejected(
                asyncpg.CheckViolationError,
                gw_id='platega', gw_ver=platega_ver_id, p_id=platega_preset['id'], p_rev=None, sel='custom',
            )
            with pytest.raises(Rejected):
                await payments.quote(
                    ordinary, 101, 10000, uuid4().hex[:12],
                    gateway_id='platega', gateway_version_id=platega_ver_id,
                    preset_id=platega_preset['id'], preset_revision=None, selector_kind='custom',
                )

            # Verify zero orphan payments were leaked by the rejected Python quotes!
            assert await pool.fetchval('SELECT count(*) FROM payments') == 0

            # 6. Create BOTH a legacy invoice (NULL snapshot) AND an R1-19 Invoice A (preset rev 1)
            legacy_inv = await payments.quote(ordinary, 101, 10000, uuid4().hex[:12])
            assert legacy_inv['selector_kind'] is None and legacy_inv['gateway_id'] is None
            legacy_inv = await payments.create(ordinary, legacy_inv['id'])

            inv_a = await payments.quote(
                ordinary, 101, None, uuid4().hex[:12],
                gateway_id='platega', preset_id=platega_preset['id'], enforce_r119_gate=True,
            )
            assert inv_a['selector_kind'] == 'preset' and inv_a['preset_revision'] == 1
            inv_a = await payments.create(ordinary, inv_a['id'])

            # 7. Attempt to mutate snapshot on Invoice A -> blocked by immutability trigger!
            with pytest.raises(asyncpg.PostgresError, match='topup gateway snapshot immutable'):
                await pool.execute(
                    'UPDATE topup_orders SET preset_revision=2 WHERE payment_id=$1',
                    inv_a['id'],
                )

            # 8. Edit preset (rev 1 -> 2) AND disable gateway -> BOTH legacy invoice and Invoice A still reconcile!
            r_edit = await http.post(
                '/api/v1/admin/presets',
                json={'id': str(platega_preset['id']), 'gateway_id': 'platega', 'currency': 'RUB',
                      'minor_amount': 15000, 'order': 20, 'active': True, 'reason': 'edit preset after A'},
                headers=ADMIN | {'Idempotency-Key': str(uuid4())},
            )
            assert r_edit.status in (200, 201), await r_edit.text()

            r_dis = await http.put(
                '/api/v1/admin/payment-gateways/platega',
                json={'enabled': False, 'minimum_minor': 5000, 'maximum_minor': 500000,
                      'custom_enabled': True, 'display_order': 10,
                      'expected_revision': 1, 'reason': 'disable gateway after legacy + A'},
                headers=ADMIN | {'Idempotency-Key': str(uuid4())},
            )
            assert r_dis.status == 200, await r_dis.text()

            before_bal = await pool.fetchval(
                "SELECT available FROM wallets WHERE user_id=$1 AND mode='live'", ordinary
            )
            # Reconcile legacy invoice via authenticated callback AFTER disable
            r_leg = await http.post(
                '/api/v1/payments/platega/callbacks',
                data=gateway.event(legacy_inv['id'], 'CONFIRMED'),
                headers=headers,
            )
            assert r_leg.status == 200, await r_leg.text()
            assert (await payments.owned(ordinary, legacy_inv['id']))['state'] == 'paid'

            # Reconcile Invoice A via authenticated callback AFTER preset edit + disable
            r_a = await http.post(
                '/api/v1/payments/platega/callbacks',
                data=gateway.event(inv_a['id'], 'CONFIRMED'),
                headers=headers,
            )
            assert r_a.status == 200, await r_a.text()
            assert (await payments.owned(ordinary, inv_a['id']))['state'] == 'paid'
            assert await pool.fetchval(
                "SELECT available FROM wallets WHERE user_id=$1 AND mode='live'", ordinary
            ) == before_bal + 2000

            # Partial refund on Invoice A AFTER disable still reconciles cleanly
            gateway.states[str(inv_a['id'])] = 'PARTIALLY_REFUNDED'
            gateway.refunds[str(inv_a['id'])] = 25
            await payments.check(ordinary, inv_a['id'])
            assert await pool.fetchval(
                "SELECT available FROM wallets WHERE user_id=$1 AND mode='live'", ordinary
            ) == before_bal + 1750
    finally:
        await payments.client.close()


@requires_pg
async def test_r119_pg_legacy01_predeploy_gate_invariants_and_atomic_snapshot(env):
    """LEGACY-01 gate: unconditional rev-0 XTR ban, atomic Mini App snapshot, rev-1 baseline lock, and legacy admin block."""
    from miniapp.backend.web import create_app as create_miniapp
    r119, pool, cfg, owner, ordinary, payments, gateway = await _pg_setup(env)
    tg = TelegramApp(pool, cfg, BroadcastTransport(pool))
    tg.topups = payments
    tg.topup_ui.payments = payments
    app = create_miniapp(pool, cfg, view=tg)
    headers = {'X-MerchantId': MERCHANT, 'X-Secret': SECRET}
    try:
        async with TestClient(TestServer(app)) as http:
            # 1. Unconditional active XTR ban even at rev 0 with changed_by IS NULL.
            with pytest.raises(asyncpg.CheckViolationError):
                await pool.execute(
                    """INSERT INTO topup_presets(id, amount, enabled, position, gateway_id, currency, revision, archived, changed_by)
                       VALUES($1, 100, true, 1, 'telegram_stars', 'XTR', 1, false, NULL)""",
                    uuid4(),
                )

            # Enable platega via managed API (rev 0 -> 1).
            r_en = await http.put(
                '/api/v1/admin/payment-gateways/platega',
                json={'enabled': True, 'minimum_minor': 5000, 'maximum_minor': 500000,
                      'custom_enabled': True, 'display_order': 10,
                      'expected_revision': 0, 'reason': 'enable platega for legacy-01'},
                headers=ADMIN | {'Idempotency-Key': str(uuid4())},
            )
            assert r_en.status == 200, await r_en.text()

            platega_ver_id = await pool.fetchval(
                "SELECT published_id FROM r119_gateway_heads WHERE gateway_id='platega'"
            )
            platega_preset = await pool.fetchrow(
                "SELECT id, revision, amount FROM topup_presets WHERE gateway_id='platega' AND amount=10000 AND enabled LIMIT 1"
            )
            assert platega_preset['revision'] == 1

            # 2. Mini App POST /api/v1/topups writes immutable snapshot atomically and persists rev=1 baseline row.
            r_topup = await http.post(
                '/api/v1/topups',
                json={'gateway_id': 'platega', 'preset_id': str(platega_preset['id']), 'expected_config_revision': '1'},
                headers=USER | {'Idempotency-Key': str(uuid4())},
            )
            assert r_topup.status == 202, await r_topup.text()
            inv_id = UUID(_unwrap(json.loads(await r_topup.text()))['id'])
            ord_row = await pool.fetchrow('SELECT * FROM topup_orders WHERE payment_id=$1', inv_id)
            assert ord_row['gateway_id'] == 'platega'
            assert ord_row['gateway_version_id'] == platega_ver_id
            assert ord_row['preset_id'] == platega_preset['id']
            assert ord_row['preset_revision'] == 1
            assert ord_row['selector_kind'] == 'preset'
            snap_1 = await pool.fetchrow(
                "SELECT amount FROM r119_preset_versions WHERE preset_id=$1 AND revision=1",
                platega_preset['id'],
            )
            assert snap_1 is not None and snap_1['amount'] == 10000

            # 3. Admin edit of preset (10000 -> 15000, rev 1 -> 2) preserves both rev=1 and rev=2 snapshots; Invoice A reconciles.
            r_edit = await http.post(
                '/api/v1/admin/presets',
                json={'id': str(platega_preset['id']), 'gateway_id': 'platega', 'currency': 'RUB',
                      'minor_amount': 15000, 'order': 20, 'active': True, 'reason': 'edit after invoice'},
                headers=ADMIN | {'Idempotency-Key': str(uuid4())},
            )
            assert r_edit.status in (200, 201), await r_edit.text()
            revs = {
                r['revision']: r['amount']
                for r in await pool.fetch(
                    'SELECT revision, amount FROM r119_preset_versions WHERE preset_id=$1',
                    platega_preset['id'],
                )
            }
            assert revs == {1: 10000, 2: 15000}

            # Disable gateway and confirm Invoice A still reconciles at historical 10000 RUB (2000 tokens).
            r_dis = await http.put(
                '/api/v1/admin/payment-gateways/platega',
                json={'enabled': False, 'minimum_minor': 5000, 'maximum_minor': 500000,
                      'custom_enabled': True, 'display_order': 10,
                      'expected_revision': 1, 'reason': 'disable before callback'},
                headers=ADMIN | {'Idempotency-Key': str(uuid4())},
            )
            assert r_dis.status == 200, await r_dis.text()
            before_bal = await pool.fetchval(
                "SELECT available FROM wallets WHERE user_id=$1 AND mode='live'", ordinary
            )
            r_cb = await http.post(
                '/api/v1/payments/platega/callbacks',
                data=gateway.event(inv_id, 'CONFIRMED'),
                headers=headers,
            )
            assert r_cb.status == 200, await r_cb.text()
            assert (await payments.owned(ordinary, inv_id))['state'] == 'paid'
            assert await pool.fetchval(
                "SELECT available FROM wallets WHERE user_id=$1 AND mode='live'", ordinary
            ) == before_bal + 1000

            # 4. Preset mutated to rev=2 without rev=1 snapshot row in r119_preset_versions cannot anchor preset_revision=1 order.
            other_preset_id = await pool.fetchval(
                "SELECT id FROM topup_presets WHERE gateway_id='platega' AND id <> $1 AND enabled ORDER BY amount ASC LIMIT 1",
                platega_preset['id'],
            )
            assert other_preset_id is not None
            await pool.execute(
                'UPDATE topup_presets SET revision=2, changed_by=$2 WHERE id=$1',
                other_preset_id, owner,
            )
            async with pool.acquire() as conn:
                tx = conn.transaction()
                await tx.start()
                try:
                    pid = uuid4()
                    await conn.execute(
                        """INSERT INTO payments(id,user_id,amount,credits,currency,tariff,status,provider,creation_state)
                           VALUES($1,$2,5000,1000,'RUB','topup-v1','pending','platega','new')""",
                        pid, ordinary,
                    )
                    with pytest.raises(asyncpg.ForeignKeyViolationError):
                        async with conn.transaction():
                            await conn.execute(
                                """INSERT INTO topup_orders(
                                       payment_id,user_id,chat_id,request_key,mode,merchant_id,rate_tokens,rate_rubles,
                                       gateway_id,gateway_version_id,preset_id,preset_revision,selector_kind
                                   ) VALUES($1,$2,101,$3,'live',$4,100,10,'platega',$5,$6,1,'preset')""",
                                pid, ordinary, uuid4().hex[:12], UUID(MERCHANT),
                                platega_ver_id, other_preset_id,
                            )
                finally:
                    await tx.rollback()

            # 5. Legacy Telegram tulimits/tucustom blocked when R1-19 is active (revision > 0).
            before_settings = await pool.fetchrow('SELECT minimum, maximum, custom_enabled FROM topup_settings WHERE id=1')
            await tg.handle(event(1, '/admin', chat=100))
            await tg.handle(event(2, cfg.admin_password, chat=100))
            with pytest.raises(Rejected, match='Лимиты и произвольная сумма'):
                await tg.topup_ui.callback(owner, 100, 'tulimits', '')
            with pytest.raises(Rejected, match='Лимиты и произвольная сумма'):
                await tg.topup_ui.callback(owner, 100, 'tucustom', '')
            after_settings = await pool.fetchrow('SELECT minimum, maximum, custom_enabled FROM topup_settings WHERE id=1')
            assert dict(after_settings) == dict(before_settings)
    finally:
        await payments.client.close()

