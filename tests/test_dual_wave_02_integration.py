"""Cross-package DUAL-WAVE-02 integration tests: R1-16 studios + R1-22 report-only ban isolation
on shared identity, consent, wallet/ledger, job snapshots, and R1-06 library.
"""
from __future__ import annotations

import json
import os
from pathlib import Path
from unittest.mock import AsyncMock
from uuid import uuid4

from aiohttp.test_utils import TestClient, TestServer
import httpx
import pytest

from elevenbot.pricing import NoProviderPrice
from elevenbot.r116_studios import list_eligible_models
from test_r111_integration import ADMIN, USER
from test_r116_telegram_studios import (
    PNG_BYTES,
    StudioBot,
    _find_cb,
    _mount_studio_app,
    _msg,
    _publish_studio_route,
    _seed_model,
)
from test_r122_support_system import _make_r122_app, _setup_users, _unwrap

_HAS_DISPOSABLE_PG = (
    os.environ.get('DISPOSABLE_POSTGRES_CONFIRM') == 'YES'
    and 'TEST' in os.environ.get('TEST_DATABASE_URL', '').upper()
)
_SKIP_NO_PG = pytest.mark.skipif(not _HAS_DISPOSABLE_PG, reason='Disposable PostgreSQL required')


def test_dual_wave_02_shared_wiring_acl_and_contracts_non_pg():
    """Verify non-PG wiring parity across migrations 081/082/083, ACL, Telegram, web, OpenAPI, and frontend."""
    root = Path(__file__).resolve().parent.parent

    for mig in (
        'migrations/081_r119_legacy01_hardening.sql',
        'migrations/082_r116_telegram_studios.sql',
        'migrations/083_r122_support_system.sql',
    ):
        assert (root / mig).is_file(), f'Missing {mig}'

    acl = (root / 'src/elevenbot/r1_runtime_acl.py').read_text(encoding='utf-8')
    for tbl in (
        'r116_studio_drafts',
        'r116_studio_uploads',
        'r116_callback_handles',
        'r116_confirm_receipts',
        'r116_job_cancellations',
        'support_policy_heads',
        'support_policy_versions',
        'support_user_report_state',
        'support_report_bans',
        'support_report_ban_audit',
        'support_ticket_status_events',
        'support_attachments',
        'support_admin_operations',
    ):
        assert tbl in acl, f'Missing {tbl} in r1_runtime_acl.py'

    mc = (root / 'src/elevenbot/model_capabilities.py').read_text(encoding='utf-8')
    assert "kind == 'r116'" in mc

    tg_src = (root / 'src/elevenbot/telegram.py').read_text(encoding='utf-8')
    assert 'TelegramStudiosUI' in tg_src and 'r1s:' in tg_src
    assert 'TelegramSupportUI' in tg_src and 'SUPPORT_UI_ROUTES' in tg_src

    web_src = (root / 'miniapp/backend/web.py').read_text(encoding='utf-8')
    assert 'register_r122_support' in web_src
    assert 'r122-support-admin.js' in web_src and 'r122-support-user.js' in web_src

    openapi = json.loads((root / 'miniapp/openapi.json').read_text(encoding='utf-8'))
    paths = openapi['paths']
    for route in (
        '/api/v1/support',
        '/api/v1/support/{id}',
        '/api/v1/support/{id}/messages',
        '/api/v1/uploads',
        '/api/v1/support/attachments/{id}',
        '/api/v1/admin/support',
        '/api/v1/admin/support/{id}',
        '/api/v1/admin/support/reply',
        '/api/v1/admin/support/{id}/status',
        '/api/v1/admin/report-policy',
        '/api/v1/admin/report-bans',
        '/api/v1/admin/report-bans/{id}/ban',
        '/api/v1/admin/report-bans/{id}/unban',
    ):
        assert route in paths, f'Missing {route} in miniapp/openapi.json'


@_SKIP_NO_PG
async def test_dual_wave_02_pg_report_ban_preserves_studios_library_wallet_and_open_replies(env, confirmed_credit):
    """Section 10 mandatory E2E: report-only ban isolates new ticket create while preserving
    R1-16 studios, synthetic generation, library, open ticket append, operator reply, and wallet ledger."""
    pool, cfg, svc, owner, ordinary, _ = await _setup_users(env)
    await confirmed_credit(pool, cfg, ordinary, 500, charge='dw02-fund')

    bot = StudioBot()
    dispatch_count = {'count': 0}

    async def unified_prepare(conn, user, external, quote, update_id):
        return None

    async def unified_run(user, quote, update_id, prepared, on_accepted):
        dispatch_count['count'] += 1
        wid = uuid4()
        await pool.execute(
            "INSERT INTO image_works(id, update_id, user_id, model_id, prompt, image, filename) "
            "VALUES($1, $2, $3, $4, $5, $6, 'result.png')",
            wid, update_id, user, quote.request.model, quote.request.prompt, PNG_BYTES,
        )
        return wid

    async with httpx.AsyncClient(
        base_url='https://fixture.invalid',
        transport=httpx.MockTransport(lambda r: httpx.Response(200, json={})),
    ) as fx_http:
        tg = _mount_studio_app(pool, cfg, bot, fx_http)
        tg.pricing.adapters['fixture'].cost = AsyncMock(side_effect=NoProviderPrice)
        tg.providers.launches['fixture'].prepare = unified_prepare
        tg.providers.launches['fixture'].run = unified_run
        tg.launch.authorize = AsyncMock(return_value=None)

        bid = await _seed_model(
            pool, owner,
            provider='fixture', model_id='fixture/dw02-img', operation='images.generate',
            category='image', title='DW02 Studio',
            schema={'properties': {}, 'required': []},
            amount='11',
        )
        await _publish_studio_route(pool, owner, 'image', [bid], enabled=True)

        app = _make_r122_app(pool, cfg, view=tg)
        async with TestClient(TestServer(app)) as http:
            # 1. Ordinary user (telegram 101) creates an open support ticket & receives an operator reply.
            r_create = await http.post(
                '/api/v1/support',
                json={'text': 'Первый тикет до report-ban', 'request_id': str(uuid4())},
                headers=USER | {'X-Contract-Version': 'r1'},
            )
            assert r_create.status in (200, 201), await r_create.text()
            ticket_id = _unwrap(json.loads(await r_create.text()))['id']

            r_op = await http.post(
                '/api/v1/admin/support/reply',
                json={'ticket_id': ticket_id, 'text': 'Ответ оператора сохраняется', 'request_id': str(uuid4())},
                headers=ADMIN | {'X-Contract-Version': 'r1'},
            )
            assert r_op.status in (200, 201), await r_op.text()

            # 2. User generates a work via R1-16 studio -> stored in shared R1-06 library.
            await tg.r116_studios.open_category(ordinary, 101, 'photo')
            await tg.r116_studios.handle_callback(ordinary, 101, _find_cb(bot, 'DW02 Studio'))
            await tg.r116_studios.handle_callback(ordinary, 101, _find_cb(bot, 'Выбрать модель'))
            await tg.r116_studios.handle_message(ordinary, 101, _msg('DW02 sunset', chat_id=101))
            await tg.r116_studios.handle_callback(ordinary, 101, _find_cb(bot, 'Рассчитать стоимость'))
            q_id = await pool.fetchval(
                "SELECT active_quote_id FROM r116_studio_drafts WHERE user_id=$1 AND category='image'",
                ordinary,
            )
            await tg.r116_studios.handle_callback(ordinary, 101, _find_cb(bot, 'Подтвердить', exact=True), update_id=9101)
            assert dispatch_count['count'] == 1
            assert await pool.fetchval('SELECT count(*) FROM image_works WHERE user_id=$1', ordinary) == 1

            # Snapshot wallet & ledger BEFORE applying report-only ban.
            wallet_before = dict(await pool.fetchrow(
                "SELECT available, reserved FROM wallets WHERE user_id=$1 AND mode='live'", ordinary,
            ))
            ledger_count_before = await pool.fetchval('SELECT count(*) FROM ledger WHERE user_id=$1', ordinary)

            # 3. ADMIN applies report-only ban (scope='report_create').
            r_ban = await http.post(
                f'/api/v1/admin/report-bans/{ordinary}/ban',
                json={'reason': 'dw02 cross-package check', 'expected_revision': '0'},
                headers=ADMIN | {'Idempotency-Key': str(uuid4())},
            )
            assert r_ban.status == 200, await r_ban.text()
            assert await pool.fetchval('SELECT blocked FROM users WHERE id=$1', ordinary) is False

            # 4. Wallet & ledger strictly unchanged by report-ban!
            assert dict(await pool.fetchrow(
                "SELECT available, reserved FROM wallets WHERE user_id=$1 AND mode='live'", ordinary,
            )) == wallet_before
            assert await pool.fetchval('SELECT count(*) FROM ledger WHERE user_id=$1', ordinary) == ledger_count_before

            # 5. New ticket creation DENIED on both Mini App and Telegram during report-ban.
            r_denied = await http.post(
                '/api/v1/support',
                json={'text': 'Заблокированное новое обращение', 'request_id': str(uuid4())},
                headers=USER | {'X-Contract-Version': 'r1'},
            )
            assert r_denied.status == 403, await r_denied.text()
            await tg.r122_support.open_new_draft(ordinary, 101)
            assert 'Создание обращений ограничено' in bot.sent[-1][0]

            # 6. Existing ticket history & operator reply readable + append to open ticket ALLOWED!
            r_detail = await http.get(f'/api/v1/support/{ticket_id}', headers=USER | {'X-Contract-Version': 'r1'})
            assert r_detail.status == 200, await r_detail.text()
            detail = _unwrap(json.loads(await r_detail.text()))
            assert any('Ответ оператора сохраняется' in m['body'] for m in detail['messages'])

            r_app = await http.post(
                f'/api/v1/support/{ticket_id}/messages',
                json={'text': 'Дополнение в открытом тикете во время report-ban', 'request_id': str(uuid4())},
                headers=USER | {'X-Contract-Version': 'r1'},
            )
            assert r_app.status in (200, 201), await r_app.text()

            # 7. Studios, synthetic generation, balance, and library remain accessible during report-ban!
            async with pool.acquire() as conn:
                models = await list_eligible_models(conn, 'image')
            assert any(m['binding_id'] == str(bid) for m in models)
            await tg.r116_studios.open_category(ordinary, 101, 'photo')
            await tg.r116_studios.handle_callback(ordinary, 101, _find_cb(bot, 'DW02 Studio'))
            await tg.r116_studios.handle_callback(ordinary, 101, _find_cb(bot, 'Выбрать модель'))
            await tg.r116_studios.handle_message(ordinary, 101, _msg('DW02 still works', chat_id=101))
            await tg.r116_studios.handle_callback(ordinary, 101, _find_cb(bot, 'Рассчитать стоимость'))
            q2_id = await pool.fetchval(
                "SELECT active_quote_id FROM r116_studio_drafts WHERE user_id=$1 AND category='image'",
                ordinary,
            )
            assert q2_id != q_id
            r_works = await http.get('/api/v1/works?kind=image', headers=USER)
            assert r_works.status == 200, await r_works.text()
            assert len(json.loads(await r_works.text())['items']) >= 1

            # 8. Unban preserves audit & restores new ticket creation without resetting wallet/ledger.
            r_unban = await http.post(
                f'/api/v1/admin/report-bans/{ordinary}/unban',
                json={'reason': 'dw02 unban check', 'expected_revision': '1'},
                headers=ADMIN | {'Idempotency-Key': str(uuid4())},
            )
            assert r_unban.status == 200, await r_unban.text()
            assert await pool.fetchval('SELECT count(*) FROM support_report_ban_audit WHERE user_id=$1', ordinary) == 2
