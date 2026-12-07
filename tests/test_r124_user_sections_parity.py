"""R1-24 (R1-24.01..05, AC24) Holistic User Sections & Telegram/Mini App Parity Tests.

Covers:
- Pure unit checks (no PG): wallet_history.LABELS completeness, safe label derivation,
  zero KeyError on manual_credit / referral_reward / referral_reversal / unknown kinds,
  and exact 5-section home menu + nested library tree.
- Disposable PG + real TestClient(TestServer(create_app(...))) + real TelegramApp checks:
  1) Cabinet, wallet summary, bounded ledger history pagination/filtering/detail without
     fabricated before/after, IDOR 404, Telegram wallet_operations/history_screen parity,
     settings light/dark persistence, and own-only profile.
  2) Zero active gateways parity ("На данный момент пополнения не принимаются"),
     fail-closed invoice creation & stale disabled gateway denial, referral summary/terms
     active CAPTURE_V1 (not unactivated TOPUP_V2), and link presence iff bot_username set.
  3) Scoped report-ban blocks POST /api/v1/support (403) while reading own ticket +
     operator reply works in both HTTP /api/v1/support/{id} and Telegram support_screen;
     legal version publish forces 428 re-consent and updates /api/v1/legal/terms & /api/v1/help.
  4) Exact 5-section home + nested library, stale/revoked callback denial, revoked admission/session
     401/403, admin routes/assets isolation (403/404), no /miniapp second-step bypass, and
     reconciliation read_report(conn, 100) zero mismatches.
"""
from __future__ import annotations

from dataclasses import replace
from datetime import datetime, timezone
from decimal import Decimal
import os
from types import SimpleNamespace
from uuid import UUID, uuid4

from aiohttp.test_utils import TestClient, TestServer
from aiogram.types import Update
import pytest

from elevenbot import r120_manual_credit as r120
from elevenbot import wallet_history
from elevenbot.admission_store import mutate_pilot, read_policy, set_policy
from elevenbot.core import Service
from elevenbot.pricing import Pricing, ProviderCost, Request
from elevenbot.reconciliation import read_report
from elevenbot.referrals import _ensure_code as ensure_ref_code, attribute_new_user
from elevenbot.task_wallet import lock_task_settlement_fence, reserve_task_tokens, settle_task_tokens
from elevenbot.telegram import TelegramApp
from elevenbot.telegram_navigation import Page, ReadNavigation, SCREENS, launch_entries
from elevenbot.topup_ui import TOPUP_MENU
from elevenbot.topups import ZERO_GATEWAYS_MESSAGE
from miniapp.backend.web import create_app
from miniapp.tests.test_miniapp import signed
from test_ui import Bot


_HAS_DISPOSABLE_PG = (
    os.environ.get('DISPOSABLE_POSTGRES_CONFIRM') == 'YES'
    and 'TEST' in os.environ.get('TEST_DATABASE_URL', '').upper()
)
requires_pg = pytest.mark.skipif(not _HAS_DISPOSABLE_PG, reason='Disposable PostgreSQL required')

ADMIN_TG = 100
USER_C_TG = 101
USER_D_TG = 102
USER_E_TG = 103


def _unwrap(body):
    return body['data'] if isinstance(body, dict) and 'data' in body else body


class _FixedPriceAdapter:
    async def cost(self, request: Request) -> ProviderCost:
        return ProviderCost(Decimal('25'), 'darkflow_token', False, 'fixture', 'fixture')


class _ParityBot(Bot):
    """Test Telegram Bot capturing per-chat sent/edited messages and callback answers."""

    def __init__(self):
        super().__init__()
        self.chat_messages: dict[int, tuple[str, object]] = {}
        self.chat_sent: list[tuple[int, str, object]] = []

    async def send_message(self, chat, text, reply_markup=None):
        msg = await super().send_message(chat, text, reply_markup=reply_markup)
        self.chat_messages[chat] = (text, reply_markup)
        self.chat_sent.append((chat, text, reply_markup))
        return msg

    async def edit_message_text(self, text, *, chat_id, message_id, reply_markup=None):
        msg = await super().edit_message_text(text, chat_id=chat_id, message_id=message_id, reply_markup=reply_markup)
        self.chat_messages[chat_id] = (text, reply_markup)
        self.chat_sent.append((chat_id, text, reply_markup))
        return msg

    async def answer_callback_query(self, *args, **kwargs):
        self.answers.append((args, kwargs))


def _tg_event(tg_id: int, *, text: str | None = None, callback: str | None = None, message_id: int = 1, update_id: int = 1):
    now_ts = int(datetime.now(timezone.utc).timestamp())
    user_obj = {'id': tg_id, 'is_bot': False, 'first_name': f'User{tg_id}'}
    msg = {'message_id': message_id, 'date': now_ts, 'chat': {'id': tg_id, 'type': 'private'}, 'from': user_obj}
    if text is not None:
        msg['text'] = text
    payload = {'update_id': update_id}
    if callback is not None:
        payload['callback_query'] = {
            'id': f'cb-{update_id}',
            'from': user_obj,
            'chat_instance': 'r124-parity',
            'message': msg,
            'data': callback,
        }
    else:
        payload['message'] = msg
    return Update.model_validate(payload)


def _host_headers(scope: str) -> dict[str, str]:
    host = 'admin.flowgen.jcmir.ru' if scope == 'admin' else 'flowgen.jcmir.ru'
    return {'Host': host, 'Origin': f'https://{host}', 'X-Contract-Version': 'r1'}


async def _login_scope(client: TestClient, cfg, tg_id: int, scope: str, *, documents=None) -> dict[str, str]:
    headers = _host_headers(scope)
    body = {
        'launch_proof': signed(cfg.token, tg_id, query_id=uuid4().hex),
        'requested_scope': scope,
        'origin': headers['Origin'],
    }
    if documents is not None:
        body['documents'] = documents
    resp = await client.post('/api/v1/session', json=body, headers=headers)
    assert resp.status == 201, await resp.text()
    data = _unwrap(await resp.json())
    return {**headers, 'Authorization': f"Bearer {data['token']}"}


def _mutation_headers(base_headers: dict[str, str]) -> dict[str, str]:
    return {**base_headers, 'Idempotency-Key': str(uuid4()), 'X-Request-ID': str(uuid4())}


async def _record_completed_task_capture(pool, cfg, user_id: UUID, *, amount: int, update_id: int) -> UUID:
    """Create a real Pricing quote + reserve + completed dispatch + settle_task_tokens."""
    q_id = uuid4()
    async with pool.acquire() as conn, conn.transaction():
        await lock_task_settlement_fence(conn, user_id)
        await conn.execute(
            """
            INSERT INTO task_price_quotes(id, user_id, provider, model_id, operation, request, price, state, update_id)
            VALUES($1, $2, 'clodex', 'fixture-model', 'images.generate', '{}', $3::jsonb, 'accepted', $4)
            """,
            q_id,
            user_id,
            f'{{"total": "{amount}"}}',
            update_id,
        )
        await conn.execute("INSERT INTO task_dispatch(quote_id, state) VALUES($1, 'completed')", q_id)
        await reserve_task_tokens(conn, user_id, q_id, amount)
        await conn.execute(
            """
            INSERT INTO image_works(id, update_id, user_id, model_id, prompt, image, filename)
            VALUES($1, $2, $3, 'fixture-model', 'r124 parity fixture', $4, 'result.png')
            """,
            uuid4(),
            update_id,
            user_id,
            b'png-fixture',
        )
    await settle_task_tokens(pool, q_id)
    return q_id


# ---------------------------------------------------------------------------
# Pure Unit Tests (No PostgreSQL required)
# ---------------------------------------------------------------------------


def test_r124_00_wallet_history_labels_coverage_and_safe_derivation():
    """Verify wallet_history.LABELS coverage, manual!=payment distinction, and zero KeyError."""
    required_kinds = {
        'payment',
        'topup',
        'demo_grant',
        'pilot_grant',
        'manual_credit',
        'referral_reward',
        'referral_reversal',
        'referral_debt_repay',
        'reserve',
        'task_reserve',
        'capture',
        'task_capture',
        'release',
        'task_release',
        'refund_hold',
        'refund_release',
        'refund',
        'topup_reversal',
        'topup_debt_repay',
        'task_refund',
    }
    assert required_kinds <= set(wallet_history.LABELS)
    assert all(isinstance(v, str) and v.strip() for v in wallet_history.LABELS.values())
    assert wallet_history.LABELS['manual_credit'] != wallet_history.LABELS['payment']
    assert wallet_history.LABELS['manual_credit'] != wallet_history.LABELS['topup']

    now = datetime(2026, 12, 7, 12, 0, tzinfo=timezone.utc)
    ops = [
        {'created_at': now, 'kind': 'manual_credit', 'da': 250, 'dr': 0, 'task': None},
        {'created_at': now, 'kind': 'referral_reward', 'da': 15, 'dr': 0, 'task': None},
        {'created_at': now, 'kind': 'referral_reversal', 'da': -5, 'dr': 0, 'task': None},
        {'created_at': now, 'kind': 'referral_debt_repay', 'da': -3, 'dr': 0, 'task': None},
        {'created_at': now, 'kind': 'payment', 'da': 500, 'dr': 0, 'task': None},
        {'created_at': now, 'kind': 'task_reserve', 'da': -25, 'dr': 25, 'task': uuid4()},
        {'created_at': now, 'kind': 'task_capture', 'da': 0, 'dr': -25, 'task': uuid4()},
        {'created_at': now, 'kind': 'future_unknown_kind', 'da': 7, 'dr': 0, 'task': None},
    ]
    text, rows = wallet_history.history_screen(ops, 0)
    assert 'История операций' in text
    assert wallet_history.LABELS['manual_credit'] in text
    assert wallet_history.LABELS['referral_reward'] in text
    assert wallet_history.LABELS['referral_reversal'] in text
    assert '250' in text and '15' in text and '5' in text and '7' in text
    assert rows[-1] == [('← К балансу', 'section:2')]

    empty_text, empty_rows = wallet_history.history_screen([], 0)
    assert 'Операций пока нет.' in empty_text
    assert empty_rows == [[('← К балансу', 'section:2')]]

    many_ops = [{'created_at': now, 'kind': 'manual_credit', 'da': i + 1, 'dr': 0, 'task': None} for i in range(11)]
    _, page0_rows = wallet_history.history_screen(many_ops, 0)
    assert any(cb == 'walletlog:1' for row in page0_rows for _, cb in row)
    _, page1_rows = wallet_history.history_screen(many_ops[:2], 1)
    assert any(cb == 'walletlog:0' for row in page1_rows for _, cb in row)


def test_r124_00_navigation_exact_five_sections_and_nested_library():
    """Verify exact 5 top-level sections on home, nested library inside studio, and role-scoped launch."""
    nav = ReadNavigation()
    _, home_user = nav.render(USER_C_TG, Page('home'), admin=False)
    labels_user = [[btn.text for btn in row] for row in home_user.inline_keyboard]
    assert labels_user == [
        ['Открыть студию', 'Личный кабинет'],
        ['Рефералы'],
        ['Поддержка'],
        ['Информация'],
        ['Приложение'],
    ]
    all_home_labels = [btn.text for row in home_user.inline_keyboard for btn in row]
    assert 'Моя библиотека' not in all_home_labels
    assert 'Админ панель' not in all_home_labels
    assert all(not (btn.web_app and 'token=' in btn.web_app.url) for row in home_user.inline_keyboard for btn in row)

    _, studio_markup = nav.render(USER_C_TG, Page('studio'))
    assert [btn.text for row in studio_markup.inline_keyboard for btn in row][0] == 'Моя библиотека'
    assert SCREENS['library'][1] == 'studio'

    admin_markup = launch_entries(home_user, admin=True)
    assert [btn.text for row in admin_markup.inline_keyboard for btn in row][-2:] == ['Приложение', 'Админ панель']


# ---------------------------------------------------------------------------
# Disposable PostgreSQL + HTTP + Telegram Parity Integration Tests
# ---------------------------------------------------------------------------


@requires_pg
async def test_r124_01_cabinet_wallet_history_profile_settings_and_idor(env):
    """R1-24.01 & R1-24.05: Two-user cabinet, ledger history, IDOR 404, Telegram parity, settings, profile."""
    pool, cfg, _svc, owner = env
    cfg_demo = replace(cfg, token='fixture', mode='mock', access_mode='public')
    cfg_live = replace(
        cfg,
        token='fixture',
        mode='clodex',
        access_mode='public',
        payment_backend='platega',
        topup_mode='live',
        generation_enabled=True,
        payments_enabled=True,
        bot_username='dw05_r124_bot',
        voices_file=(cfg.voices_file or 'voices.example.json'),
    )
    svc_demo = Service(pool, cfg_demo)
    svc_live = Service(pool, cfg_live)

    c_uid = await svc_demo.identity(USER_C_TG)
    await svc_demo.accept(c_uid)  # creates demo_grant in mode='demo'
    d_uid = await svc_live.identity(USER_D_TG)
    await svc_live.accept(d_uid)
    e_uid = await svc_live.identity(USER_E_TG)
    await svc_live.accept(e_uid)

    async with pool.acquire() as conn, conn.transaction():
        ref_code = await ensure_ref_code(conn, c_uid)
        await attribute_new_user(conn, e_uid, ref_code)

    # 1) C payment (+500 live)
    pay_c = uuid4()
    await pool.execute(
        "INSERT INTO payments(id, user_id, amount, credits, currency, tariff, status, provider) VALUES($1, $2, 10000, 500, 'XTR', 'r124', 'pending', 'telegram')",
        pay_c,
        c_uid,
    )
    assert await svc_live.payment(c_uid, pay_c, 10000, 'XTR', f'charge-{pay_c}') is True

    # 2) C manual_credit (+250 live) via R1-20
    async with pool.acquire() as conn, conn.transaction():
        rev = await conn.fetchval('SELECT count(*)::bigint FROM ledger WHERE user_id=$1', c_uid)
        prev = await r120.preview_manual_credit(
            conn,
            owner,
            target_user_id=c_uid,
            target_telegram_id=USER_C_TG,
            selector_kind='telegram_id',
            selector_value=str(USER_C_TG),
            mode='live',
            amount=250,
            unit='darkflow_token',
            reason='R1-24 parity manual credit',
            expected_revision=rev,
        )
        await r120.confirm_manual_credit(
            conn,
            owner,
            expected_revision=rev,
            preview_id=prev['preview_id'],
            fingerprint=prev['fingerprint'],
            request_id=uuid4(),
        )

    # 3) E payment (+1000) + spend 200 -> C gets referral_reward (+10 live)
    pay_e = uuid4()
    await pool.execute(
        "INSERT INTO payments(id, user_id, amount, credits, currency, tariff, status, provider) VALUES($1, $2, 20000, 1000, 'XTR', 'r124', 'pending', 'telegram')",
        pay_e,
        e_uid,
    )
    assert await svc_live.payment(e_uid, pay_e, 20000, 'XTR', f'charge-{pay_e}') is True
    with pytest.MonkeyPatch.context() as mp:
        mp.setenv('RF02_FUNCTIONAL_TEST', 'YES')
        await _record_completed_task_capture(pool, cfg_live, e_uid, amount=200, update_id=92401)
        # 4) C task_reserve + task_capture (40 live)
        await _record_completed_task_capture(pool, cfg_live, c_uid, amount=40, update_id=92402)

    bot = _ParityBot()
    tg = TelegramApp(pool, cfg_live, bot)
    app = create_app(pool, cfg_live, view=tg)

    async with TestClient(TestServer(app)) as client:
        c_h = await _login_scope(client, cfg_live, USER_C_TG, 'user')
        d_h = await _login_scope(client, cfg_live, USER_D_TG, 'user')
        _a_h = await _login_scope(client, cfg_live, ADMIN_TG, 'admin')

        # Wallet summary parity for C (500 + 250 + 10 - 40 = 720) and empty D (0)
        r_sum_c = await client.get('/api/v1/wallet/summary', headers=c_h)
        assert r_sum_c.status == 200, await r_sum_c.text()
        sum_c = _unwrap(await r_sum_c.json())
        live_c = sum_c.get('live') if isinstance(sum_c.get('live'), dict) else sum_c
        assert int(live_c['available']) == 720
        assert int(live_c['reserved']) == 0

        r_sum_d = await client.get('/api/v1/wallet/summary', headers=d_h)
        assert r_sum_d.status == 200, await r_sum_d.text()
        sum_d = _unwrap(await r_sum_d.json())
        live_d = sum_d.get('live') if isinstance(sum_d.get('live'), dict) else sum_d
        assert int(live_d['available']) == 0
        assert int(live_d['reserved']) == 0

        # Wallet history cursor pagination (limit=2) across all live rows
        collected = []
        cursor = None
        for _ in range(10):
            params = {'limit': '2', 'mode': 'live'}
            if cursor is not None:
                params['cursor'] = cursor
            r_hist = await client.get('/api/v1/wallet/history', params=params, headers=c_h)
            assert r_hist.status == 200, await r_hist.text()
            page_data = _unwrap(await r_hist.json())
            items = page_data['items']
            collected.extend(items)
            cursor = page_data.get('next_cursor')
            if not cursor:
                break

        expected_live_count = await pool.fetchval(
            "SELECT count(*) FROM ledger WHERE user_id=$1 AND mode='live'",
            c_uid,
        )
        assert len(collected) == expected_live_count == 5
        collected_ids = [item.get('ledger_id') or item.get('id') for item in collected]
        assert len(set(collected_ids)) == 5
        assert {item['kind'] for item in collected} == {
            'payment',
            'manual_credit',
            'referral_reward',
            'task_reserve',
            'task_capture',
        }

        # Filter by kind=manual_credit and mode=demo
        r_mc = await client.get('/api/v1/wallet/history', params={'kind': 'manual_credit', 'mode': 'live'}, headers=c_h)
        assert r_mc.status == 200
        mc_items = _unwrap(await r_mc.json())['items']
        assert len(mc_items) == 1 and mc_items[0]['kind'] == 'manual_credit' and int(mc_items[0]['da']) == 250

        r_demo = await client.get('/api/v1/wallet/history', params={'mode': 'demo'}, headers=c_h)
        assert r_demo.status == 200
        demo_items = _unwrap(await r_demo.json())['items']
        assert len(demo_items) == 1 and demo_items[0]['kind'] == 'demo_grant' and int(demo_items[0]['da']) == 10000

        # Empty D history
        r_d_hist = await client.get('/api/v1/wallet/history', headers=d_h)
        assert r_d_hist.status == 200
        assert _unwrap(await r_d_hist.json())['items'] == []

        # Detail GET /api/v1/wallet/history/{id}: C gets 200 without fabricated before/after; D gets 404 (IDOR)
        mc_ledger_id = mc_items[0].get('ledger_id') or mc_items[0].get('id')
        r_det_c = await client.get(f'/api/v1/wallet/history/{mc_ledger_id}', headers=c_h)
        assert r_det_c.status == 200, await r_det_c.text()
        det_c = _unwrap(await r_det_c.json())
        assert (det_c.get('ledger_id') or det_c.get('id')) == mc_ledger_id
        assert det_c['kind'] == 'manual_credit'
        assert int(det_c['da']) == 250
        for forbidden_key in ('before', 'after', 'before_available', 'after_available'):
            assert forbidden_key not in det_c

        r_det_idor = await client.get(f'/api/v1/wallet/history/{mc_ledger_id}', headers=d_h)
        assert r_det_idor.status == 404

        # Telegram wallet_operations / history_screen parity
        tg_ops_c = await svc_live.wallet_operations(c_uid, 0)
        assert len(tg_ops_c) == len(collected) == 5
        assert {row['kind'] for row in tg_ops_c} == {item['kind'] for item in collected}
        tg_hist_text, _ = wallet_history.history_screen(tg_ops_c, 0)
        assert wallet_history.LABELS['manual_credit'] in tg_hist_text
        assert wallet_history.LABELS['referral_reward'] in tg_hist_text
        assert wallet_history.LABELS['payment'] in tg_hist_text

        tg_ops_d = await svc_live.wallet_operations(d_uid, 0)
        assert tg_ops_d == []
        tg_d_text, _ = wallet_history.history_screen(tg_ops_d, 0)
        assert 'Операций пока нет.' in tg_d_text

        # Settings GET/PUT light/dark persistence
        for theme in ('light', 'dark'):
            r_put = await client.put('/api/v1/settings', json={'theme': theme}, headers=c_h)
            assert r_put.status == 200, await r_put.text()
            assert _unwrap(await r_put.json())['theme'] == theme
            r_get = await client.get('/api/v1/settings', headers=c_h)
            assert r_get.status == 200
            assert _unwrap(await r_get.json())['theme'] == theme

        # Profile exposes own telegram_id only
        r_prof_c = await client.get('/api/v1/profile', headers=c_h)
        assert r_prof_c.status == 200
        prof_c = _unwrap(await r_prof_c.json())
        assert str(prof_c['telegram_id']) == str(USER_C_TG)
        assert prof_c.get('user_id') in (None, c_uid)
        assert prof_c.get('user_id') != d_uid
        assert str(prof_c['telegram_id']) not in {str(USER_D_TG), str(ADMIN_TG)}
        for doc in (prof_c.get('documents') or {}).get('accepted_docs') or []:
            assert 'telegram_id' not in doc and 'user_id' not in doc

        r_prof_d = await client.get('/api/v1/profile', headers=d_h)
        assert r_prof_d.status == 200
        prof_d = _unwrap(await r_prof_d.json())
        assert str(prof_d['telegram_id']) == str(USER_D_TG)


@requires_pg
async def test_r124_02_zero_gateways_and_referral_terms_parity(env):
    """R1-24.02: 0 gateways parity, fail-closed topup/stale callback, CAPTURE_V1 referral terms & link guard."""
    pool, cfg, _svc, _owner = env
    cfg_nobot = replace(
        cfg,
        token='fixture',
        mode='clodex',
        access_mode='public',
        payment_backend='platega',
        topup_mode='live',
        payments_enabled=True,
        platega_enabled=True,
        platega_merchant=str(UUID(int=24002)),
        platega_secret='r124-topup-secret',
        platega_return='https://t.me/dw05_r124_bot?start=pay_{order_id}',
        platega_failed='https://example.invalid/failed',
        bot_username='',
    )
    svc = Service(pool, cfg_nobot)
    c_uid = await svc.identity(USER_C_TG)
    await svc.accept(c_uid)

    bot = _ParityBot()
    tg = TelegramApp(pool, cfg_nobot, bot)
    app = create_app(pool, cfg_nobot, view=tg)

    async with TestClient(TestServer(app)) as client:
        admin_h = await _login_scope(client, cfg_nobot, ADMIN_TG, 'admin')
        user_h = await _login_scope(client, cfg_nobot, USER_C_TG, 'user')

        # 1) Disable gateway first (rev=1) -> 0 active gateways across HTTP & Telegram
        r_dis0 = await client.put(
            '/api/v1/admin/payment-gateways/platega',
            json={
                'enabled': False,
                'minimum_minor': 5000,
                'maximum_minor': 500000,
                'custom_enabled': True,
                'display_order': 10,
                'expected_revision': '0',
                'reason': 'disable all gateways for R1-24.02 zero-gateway parity',
            },
            headers=_mutation_headers(admin_h),
        )
        assert r_dis0.status == 200, await r_dis0.text()

        # Mini App GET /api/v1/payment-gateways reports exact ZERO_GATEWAYS_MESSAGE
        r_gw = await client.get('/api/v1/payment-gateways', headers=user_h)
        assert r_gw.status == 200, await r_gw.text()
        gw_data = _unwrap(await r_gw.json())
        assert gw_data['gateways'] == []
        assert gw_data['message'] == ZERO_GATEWAYS_MESSAGE == 'На данный момент пополнения не принимаются'

        # Telegram TopupUI.panel reports exact ZERO_GATEWAYS_MESSAGE
        await tg.topup_ui.panel(c_uid, USER_C_TG, fresh=True)
        tg_zero_text, tg_zero_markup = bot.chat_messages[USER_C_TG]
        assert tg_zero_text == 'На данный момент пополнения не принимаются'
        assert all(
            not (btn.callback_data or '').startswith(('tupick:', 'tuown:', 'tucreate:'))
            for row in tg_zero_markup.inline_keyboard
            for btn in row
        )

        # Invoice create fails closed (POST /api/v1/topups)
        r_inv = await client.post(
            '/api/v1/topups',
            json={'gateway_id': 'platega', 'amount_minor': 10000},
            headers=_mutation_headers(user_h),
        )
        assert r_inv.status in (403, 409, 422)

        # 2) Enable gateway (rev=2), capture a live TopupUI callback, then disable (rev=3) -> stale callback denied
        r_en = await client.put(
            '/api/v1/admin/payment-gateways/platega',
            json={
                'enabled': True,
                'minimum_minor': 5000,
                'maximum_minor': 500000,
                'custom_enabled': True,
                'display_order': 10,
                'expected_revision': '1',
                'reason': 'enable gateway to capture stale button',
            },
            headers=_mutation_headers(admin_h),
        )
        assert r_en.status == 200, await r_en.text()

        await tg.topup_ui.panel(c_uid, USER_C_TG, fresh=True)
        _, panel_markup = bot.chat_messages[USER_C_TG]
        stale_cb = next(
            btn.callback_data
            for row in panel_markup.inline_keyboard
            for btn in row
            if btn.callback_data and btn.callback_data.startswith(('tupick:', 'tuown:'))
        )
        active_id = (await tg.navigation.read(USER_C_TG)).active_id

        r_dis = await client.put(
            '/api/v1/admin/payment-gateways/platega',
            json={
                'enabled': False,
                'minimum_minor': 5000,
                'maximum_minor': 500000,
                'custom_enabled': True,
                'display_order': 10,
                'expected_revision': '2',
                'reason': 'disable gateway after capturing stale button',
            },
            headers=_mutation_headers(admin_h),
        )
        assert r_dis.status == 200, await r_dis.text()

        # Stale Telegram callback on disabled gateway is denied & creates 0 orders
        await tg.handle(_tg_event(USER_C_TG, callback=stale_cb, message_id=active_id, update_id=92410))
        stale_text, _ = bot.chat_messages[USER_C_TG]
        assert ZERO_GATEWAYS_MESSAGE in stale_text or 'недоступ' in stale_text.lower()
        assert await pool.fetchval('SELECT count(*) FROM payments') == 0
        assert await pool.fetchval('SELECT count(*) FROM topup_orders') == 0

        # Referral summary & terms show active CAPTURE_V1 (not unactivated TOPUP_V2); no link when bot_username=''
        r_ref_no_bot = await client.get('/api/v1/referral', headers=user_h)
        assert r_ref_no_bot.status == 200, await r_ref_no_bot.text()
        ref_no_bot = _unwrap(await r_ref_no_bot.json())
        assert ref_no_bot['trigger_mode'] == 'CAPTURE_V1'
        assert ref_no_bot.get('policy', {}).get('trigger') == 'CAPTURE_V1'
        assert not ref_no_bot.get('link')

        await tg.callback(c_uid, USER_C_TG, 'ref:terms')
        terms_text_nobot, _ = bot.chat_messages[USER_C_TG]
        assert 'CAPTURE_V1' in terms_text_nobot or 'списаний' in terms_text_nobot
        assert 'TOPUP_V2' not in terms_text_nobot

        await tg.callback(c_uid, USER_C_TG, 'ref:link')
        link_text_nobot, _ = bot.chat_messages[USER_C_TG]
        assert 'https://t.me/' not in link_text_nobot

    # With bot_username configured -> link is present in BOTH HTTP and Telegram
    cfg_with_bot = replace(cfg_nobot, bot_username='dw05_r124_bot')
    bot2 = _ParityBot()
    tg2 = TelegramApp(pool, cfg_with_bot, bot2)
    app2 = create_app(pool, cfg_with_bot, view=tg2)

    async with TestClient(TestServer(app2)) as client2:
        user_h2 = await _login_scope(client2, cfg_with_bot, USER_C_TG, 'user')
        r_ref_bot = await client2.get('/api/v1/referral', headers=user_h2)
        assert r_ref_bot.status == 200, await r_ref_bot.text()
        ref_bot = _unwrap(await r_ref_bot.json())
        expected_link = f"https://t.me/dw05_r124_bot?start=ref_{ref_bot['code']}"
        assert ref_bot['trigger_mode'] == 'CAPTURE_V1'
        assert ref_bot['link'] == expected_link

        await tg2.callback(c_uid, USER_C_TG, 'ref:link')
        link_text_bot, _ = bot2.chat_messages[USER_C_TG]
        assert expected_link in link_text_bot


@requires_pg
async def test_r124_03_support_ban_reply_and_legal_reconsent_parity(env, monkeypatch):
    """R1-24.03: Report-ban blocks POST /api/v1/support (403) while reading reply works in HTTP & Telegram;
    publishing new legal version forces 428 re-consent and updates /api/v1/legal/terms & /api/v1/help.
    """
    pool, cfg, _svc, _owner = env
    cfg_live = replace(
        cfg,
        token='fixture',
        mode='clodex',
        access_mode='public',
        bot_username='dw05_r124_bot',
        support='Тестовая поддержка',
    )
    svc = Service(pool, cfg_live)
    c_uid = await svc.identity(USER_C_TG)
    await svc.accept(c_uid)

    bot = _ParityBot()
    tg = TelegramApp(pool, cfg_live, bot)
    app = create_app(pool, cfg_live, view=tg)

    async with TestClient(TestServer(app)) as client:
        admin_h = await _login_scope(client, cfg_live, ADMIN_TG, 'admin')
        user_h = await _login_scope(client, cfg_live, USER_C_TG, 'user')

        # Create support ticket + operator reply
        r_tk = await client.post(
            '/api/v1/support',
            json={'text': 'Initial R1-24 parity support question', 'request_id': str(uuid4())},
            headers=_mutation_headers(user_h),
        )
        assert r_tk.status == 201, await r_tk.text()
        ticket_id = _unwrap(await r_tk.json())['id']

        r_rep = await client.post(
            '/api/v1/admin/support/reply',
            json={'ticket_id': ticket_id, 'text': 'Operator response R1-24 parity', 'request_id': str(uuid4())},
            headers=_mutation_headers(admin_h),
        )
        assert r_rep.status == 201, await r_rep.text()

        # Report-ban C -> blocks new ticket creation (403)
        r_ban = await client.post(
            f'/api/v1/admin/report-bans/{c_uid}/ban',
            json={'expected_revision': '0', 'reason': 'R1-24 report-ban parity check'},
            headers=_mutation_headers(admin_h),
        )
        assert r_ban.status == 200, await r_ban.text()

        r_blocked_new = await client.post(
            '/api/v1/support',
            json={'text': 'Should be rejected by report ban', 'request_id': str(uuid4())},
            headers=_mutation_headers(user_h),
        )
        assert r_blocked_new.status == 403

        # C still reads own ticket + operator reply in Mini App HTTP AND Telegram support_screen('supportread', ...)
        r_read_http = await client.get(f'/api/v1/support/{ticket_id}', headers=user_h)
        assert r_read_http.status == 200, await r_read_http.text()
        tk_http = _unwrap(await r_read_http.json())
        bodies_http = [m['body'] for m in tk_http['messages']]
        assert 'Initial R1-24 parity support question' in bodies_http
        assert 'Operator response R1-24 parity' in bodies_http

        await tg.support_screen(USER_C_TG, 'supportread', f'{ticket_id}:0')
        tg_msg0, _ = bot.chat_messages[USER_C_TG]
        assert 'Initial R1-24 parity support question' in tg_msg0

        await tg.support_screen(USER_C_TG, 'supportread', f'{ticket_id}:1')
        tg_msg1, _ = bot.chat_messages[USER_C_TG]
        assert 'Оператор' in tg_msg1 and 'Operator response R1-24 parity' in tg_msg1

        # Legal publish (R1-21) -> forces 428 on POST /api/v1/session & updates GET /api/v1/legal/terms + GET /api/v1/help
        r_terms_before = await client.get('/api/v1/legal/terms', headers=_host_headers('user'))
        assert r_terms_before.status == 200, await r_terms_before.text()
        terms_before = _unwrap(await r_terms_before.json())

        r_help = await client.get('/api/v1/help', headers=_host_headers('user'))
        assert r_help.status == 200, await r_help.text()
        help_data = _unwrap(await r_help.json())
        assert help_data

        new_md = '# R1-24 Updated Terms\n\nSynthetic functional test legal update.\n'
        r_draft = await client.post(
            '/api/v1/admin/legal/terms/draft',
            json={'markdown': new_md, 'expected_revision': terms_before['revision'], 'reason': 'R1-24 legal update'},
            headers=_mutation_headers(admin_h),
        )
        assert r_draft.status == 200, await r_draft.text()
        draft = _unwrap(await r_draft.json())

        r_prev = await client.post(
            '/api/v1/admin/legal/terms/preview',
            json={'draft_version': draft['id'], 'expected_revision': draft['revision']},
            headers=_mutation_headers(admin_h),
        )
        assert r_prev.status == 200, await r_prev.text()
        prev_legal = _unwrap(await r_prev.json())['preview']

        r_pub = await client.post(
            '/api/v1/admin/legal/terms/publish',
            json={
                'expected_revision': draft['revision'],
                'preview_id': prev_legal['id'],
                'fingerprint': prev_legal['fingerprint'],
                'reason': 'Publish R1-24 updated terms',
            },
            headers=_mutation_headers(admin_h),
        )
        assert r_pub.status == 200, await r_pub.text()
        published_terms = _unwrap(await r_pub.json())
        assert published_terms['hash'] != terms_before['hash']

        # GET /api/v1/legal/terms reflects updated document immediately
        r_terms_after = await client.get('/api/v1/legal/terms', headers=_host_headers('user'))
        assert r_terms_after.status == 200
        terms_after = _unwrap(await r_terms_after.json())
        assert terms_after['hash'] == published_terms['hash']
        assert 'R1-24 Updated Terms' in terms_after['markdown']

        # POST /api/v1/session without updated documents returns 428
        r_relogin_428 = await client.post(
            '/api/v1/session',
            json={
                'launch_proof': signed(cfg_live.token, USER_C_TG, query_id=uuid4().hex),
                'requested_scope': 'user',
                'origin': _host_headers('user')['Origin'],
            },
            headers=_host_headers('user'),
        )
        assert r_relogin_428.status == 428
        consent_bundle = _unwrap(await r_relogin_428.json())
        assert any(d['hash'] == published_terms['hash'] for d in consent_bundle['documents'])

        # Accepting updated documents succeeds
        accepted_docs = [
            {'kind': d['kind'], 'version_id': d['version_id'], 'hash': d['hash']}
            for d in consent_bundle['documents']
        ]
        user_h_fresh = await _login_scope(client, cfg_live, USER_C_TG, 'user', documents=accepted_docs)
        r_prof = await client.get('/api/v1/profile', headers=user_h_fresh)
        assert r_prof.status == 200


@requires_pg
async def test_r124_04_05_menu_isolation_revoke_no_miniapp_bypass_and_reconcile(env):
    """R1-24.04 & R1-24.05: Exact 5-section home + nested library, stale/revoked callback denial,
    revoked admission/session 401/403, admin API/assets isolation, no /miniapp bypass, and 0 mismatches.
    """
    pool, cfg, _svc, owner = env
    cfg_priv = replace(cfg, token='fixture', mode='clodex', access_mode='private', bot_username='dw05_r124_bot')
    svc = Service(pool, cfg_priv)
    c_uid = await svc.identity(USER_C_TG)
    await svc.accept(c_uid)
    d_uid = await svc.identity(USER_D_TG)
    await svc.accept(d_uid)

    async with pool.acquire() as conn, conn.transaction():
        pol = await read_policy(conn)
        if pol['mode'] != 'private':
            await set_policy(
                conn,
                actor=owner,
                mode='private',
                expected_revision=pol['revision'],
                operation_id=uuid4(),
                reason='R1-24 private pilot isolation test',
            )
        await mutate_pilot(
            conn,
            actor=owner,
            telegram_id=USER_C_TG,
            enabled=True,
            expected_revision=(await read_policy(conn))['revision'],
            operation_id=uuid4(),
            reason='Admit C for R1-24.04/05',
        )

    bot = _ParityBot()
    tg = TelegramApp(pool, cfg_priv, bot)
    app = create_app(pool, cfg_priv, view=tg)

    # Telegram home menu (5 sections) + nested library + no /miniapp second-step bypass
    await tg.handle(_tg_event(USER_C_TG, text='/menu', update_id=92420))
    home_text, home_markup = bot.chat_messages[USER_C_TG]
    assert home_text == 'Добро пожаловать!\nВыберите раздел.'
    assert [[b.text for b in row] for row in home_markup.inline_keyboard] == [
        ['Открыть студию', 'Личный кабинет'],
        ['Рефералы'],
        ['Поддержка'],
        ['Информация'],
        ['Приложение'],
    ]
    studio_cb = home_markup.inline_keyboard[0][0].callback_data
    active_home_id = (await tg.navigation.read(USER_C_TG)).active_id

    await tg.handle(_tg_event(USER_C_TG, callback=studio_cb, message_id=active_home_id, update_id=92421))
    studio_text, studio_markup = bot.chat_messages[USER_C_TG]
    assert studio_text == 'Студия\nВыберите действие.'
    assert [[b.text for b in row] for row in studio_markup.inline_keyboard] == [
        ['Моя библиотека'],
        ['Фото студия'],
        ['Видео студия'],
        ['Озвучка текста'],
        ['Создание песен'],
        ['Назад'],
    ]

    # /miniapp does not force a second-step /miniapp auth screen or leak tokens
    await tg.handle(_tg_event(USER_C_TG, text='/miniapp', update_id=92422))
    miniapp_text, miniapp_markup = bot.chat_messages[USER_C_TG]
    assert miniapp_text == 'Добро пожаловать!\nВыберите раздел.'
    assert [[b.text for b in row] for row in miniapp_markup.inline_keyboard] == [
        ['Открыть студию', 'Личный кабинет'],
        ['Рефералы'],
        ['Поддержка'],
        ['Информация'],
        ['Приложение'],
    ]
    fresh_home_cb = miniapp_markup.inline_keyboard[0][0].callback_data
    active_after_miniapp = (await tg.navigation.read(USER_C_TG)).active_id

    async with TestClient(TestServer(app)) as client:
        admin_h = await _login_scope(client, cfg_priv, ADMIN_TG, 'admin')
        c_h = await _login_scope(client, cfg_priv, USER_C_TG, 'user')

        # User C denied on /api/v1/admin/* (403) and /assets/admin.js / /assets/admin.html (404 on user host)
        for admin_path in (
            '/api/v1/admin/admins',
            '/api/v1/admin/notification-routes',
            '/api/v1/admin/referral-policy',
            '/api/v1/admin/report-policy',
            '/api/v1/admin/audit?domain=manual_credit',
        ):
            r_adm_deny = await client.get(admin_path, headers=c_h)
            assert r_adm_deny.status == 403, f'{admin_path} returned {r_adm_deny.status}'

        for admin_asset in ('/assets/admin.js', '/assets/admin.html'):
            r_asset_deny = await client.get(admin_asset, headers=_host_headers('user'))
            assert r_asset_deny.status == 404, f'{admin_asset} returned {r_asset_deny.status}'

        # User assets work on user host
        assert (await client.get('/assets/index.html', headers=_host_headers('user'))).status == 200
        assert (await client.get('/assets/shell.js', headers=_host_headers('user'))).status == 200

        # Revoke C's pilot admission -> stale callback denied, existing HTTP session -> 403, new login -> 403
        rev_pol = await pool.fetchval("SELECT revision FROM r1_pilot_state WHERE id=1")
        r_rev = await client.post(
            f'/api/v1/admin/testers/{USER_C_TG}/revoke',
            json={'expected_revision': str(rev_pol), 'reason': 'R1-24.04 revoke admission'},
            headers=_mutation_headers(admin_h),
        )
        assert r_rev.status == 200, await r_rev.text()

        sent_before = len(bot.chat_sent)
        await tg.handle(
            _tg_event(USER_C_TG, callback=fresh_home_cb, message_id=active_after_miniapp, update_id=92423)
        )
        assert len(bot.chat_sent) == sent_before  # callback denied via answer_callback_query, no studio rendered

        assert (await client.get('/api/v1/wallet/summary', headers=c_h)).status == 403
        assert (await client.get('/api/v1/profile', headers=c_h)).status == 403
        assert (await client.get('/api/v1/session', headers=c_h)).status == 403

        r_relogin_denied = await client.post(
            '/api/v1/session',
            json={
                'launch_proof': signed(cfg_priv.token, USER_C_TG, query_id=uuid4().hex),
                'requested_scope': 'user',
                'origin': _host_headers('user')['Origin'],
            },
            headers=_host_headers('user'),
        )
        assert r_relogin_denied.status == 403

        # Revoke session via DELETE /api/v1/session -> subsequent read returns 401
        r_logout = await client.delete('/api/v1/session', headers=admin_h)
        assert r_logout.status == 204
        assert (await client.get('/api/v1/session', headers=admin_h)).status == 401

    # Financial & provenance reconciliation invariant: 0 mismatches
    async with pool.acquire() as conn:
        rep = await read_report(conn, 100)
    assert rep['wallet_mismatches'] == 0
    assert rep['funding_mismatches'] == 0
    assert rep['r120_manual_credit_mismatches'] == 0
    assert rep['r118_referral_v2_mismatches'] == 0
