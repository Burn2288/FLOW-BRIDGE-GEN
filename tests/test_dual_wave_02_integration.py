"""Cross-package DUAL-WAVE-02 integration tests: R1-16 studios + R1-22 report-only ban isolation
on shared identity, consent, real auth/admission, wallet/ledger, job snapshots, and R1-06 library.
"""
from __future__ import annotations

from dataclasses import replace
import json
import os
from pathlib import Path
from unittest.mock import AsyncMock
from uuid import uuid4

from aiohttp.test_utils import TestClient, TestServer
import httpx
import pytest

from elevenbot.admin_authority import current_capabilities
from elevenbot.core import Rejected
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


async def _financial_and_job_fingerprint(pool, user_id):
    wallet = dict(await pool.fetchrow(
        "SELECT available, reserved FROM wallets WHERE user_id=$1 AND mode='live'",
        user_id,
    ))
    ledger_rows = [
        (r['kind'], int(r['da']), int(r['dr']), str(r['task_quote_id']) if r['task_quote_id'] else None)
        for r in await pool.fetch(
            'SELECT kind, da, dr, task_quote_id FROM ledger WHERE user_id=$1 ORDER BY created_at ASC, kind DESC, id ASC',
            user_id,
        )
    ]
    works = [
        str(r['id'])
        for r in await pool.fetch('SELECT id FROM image_works WHERE user_id=$1 ORDER BY created_at ASC, id ASC', user_id)
    ]
    dispatches = [
        (str(r['quote_id']), r['state'])
        for r in await pool.fetch(
            """SELECT d.quote_id, d.state
               FROM task_dispatch d
               JOIN task_price_quotes q ON q.id = d.quote_id
               WHERE q.user_id = $1
               ORDER BY q.created_at ASC, d.quote_id ASC""",
            user_id,
        )
    ]
    blocked = await pool.fetchval('SELECT blocked FROM users WHERE id=$1', user_id)
    return {
        'wallet': wallet,
        'ledger': ledger_rows,
        'works': works,
        'dispatches': dispatches,
        'blocked': bool(blocked),
    }


def test_dual_wave_02_shared_wiring_acl_and_contracts_non_pg():
    """Verify non-PG wiring parity across migrations 081/082/083, ACL, Telegram, web, OpenAPI, and studios."""
    root = Path(__file__).resolve().parent.parent

    for mig in (
        'migrations/081_r119_legacy01_hardening.sql',
        'migrations/082_r116_telegram_studios.sql',
        'migrations/083_r122_support_system.sql',
    ):
        assert (root / mig).is_file(), f'Missing {mig}'

    acl = (root / 'src/elevenbot/r1_runtime_acl.py').read_text(encoding='utf-8')
    for tbl in (
        'owned_uploads',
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
    assert 'GRANT UPDATE(status,status_revision' not in acl
    assert 'GRANT UPDATE(ticket_id' not in acl
    assert 'support_tickets' in acl and 'REVOKE UPDATE,DELETE,TRUNCATE' in acl

    studios_src = (root / 'src/elevenbot/r116_studios.py').read_text(encoding='utf-8')
    assert '_confirm_via_adapter' not in studios_src

    mc = (root / 'src/elevenbot/model_capabilities.py').read_text(encoding='utf-8')
    assert "'r116'" in mc and 'owned_uploads' in mc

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
    """DW02-B04: Real non-ADMIN ordinary-user auth/admission + 10-step cross-package isolation
    across R1-16 studios, completed generation during active report-ban, wallet/ledger fingerprints,
    R1-06 library ownership, open support replies, unban, and audit preservation.
    """
    pool, cfg, svc, owner, ordinary, stranger = await _setup_users(env)
    await confirmed_credit(pool, cfg, ordinary, 500, charge='dw02-fund')

    # Verify ordinary user (101) has NO ADMIN capabilities and settings are active for real public auth.
    async with pool.acquire() as conn:
        assert await current_capabilities(conn, ordinary) is None
        assert await current_capabilities(conn, stranger) is None
    await pool.execute('UPDATE settings SET halted=false WHERE id=1')

    real_auth_cfg = replace(
        cfg,
        generation_enabled=True,
        public_image_models=('fixture:fixture/dw02-img',),
    )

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
        tg = _mount_studio_app(pool, real_auth_cfg, bot, fx_http)
        tg.pricing.adapters['fixture'].cost = AsyncMock(side_effect=NoProviderPrice)
        tg.providers.launches['fixture'].prepare = unified_prepare
        tg.providers.launches['fixture'].run = unified_run
        # NEVER bypass TaskLaunch.authorize in DW02-B04!
        assert tg.launch.authorize is None

        bid = await _seed_model(
            pool, owner,
            provider='fixture', model_id='fixture/dw02-img', operation='images.generate',
            category='image', title='DW02 Studio',
            schema={'properties': {}, 'required': []},
            amount='11',
        )
        await _publish_studio_route(pool, owner, 'image', [bid], enabled=True)

        app = _make_r122_app(pool, real_auth_cfg, view=tg)
        async with TestClient(TestServer(app)) as http:
            # Step 1: Ordinary user (telegram 101) completes initial generation via real TaskLaunch.authorize_request.
            await tg.r116_studios.open_category(ordinary, 101, 'photo')
            await tg.r116_studios.handle_callback(ordinary, 101, _find_cb(bot, 'DW02 Studio'))
            await tg.r116_studios.handle_callback(ordinary, 101, _find_cb(bot, 'Выбрать модель'))
            await tg.r116_studios.handle_message(ordinary, 101, _msg('DW02 sunset 1', chat_id=101))
            await tg.r116_studios.handle_callback(ordinary, 101, _find_cb(bot, 'Рассчитать стоимость'))
            q1_id = await pool.fetchval(
                "SELECT active_quote_id FROM r116_studio_drafts WHERE user_id=$1 AND category='image'",
                ordinary,
            )
            await tg.r116_studios.handle_callback(ordinary, 101, _find_cb(bot, 'Подтвердить', exact=True), update_id=9101)
            assert dispatch_count['count'] == 1
            assert await pool.fetchval('SELECT count(*) FROM image_works WHERE user_id=$1', ordinary) == 1
            assert await pool.fetchval("SELECT state FROM task_dispatch WHERE quote_id=$1", q1_id) == 'completed'
            assert await pool.fetchval("SELECT count(*) FROM ledger WHERE task_quote_id=$1 AND kind='task_capture'", q1_id) == 1

            # Step 2: Create open support ticket & record durable operator reply.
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

            # Step 3: Snapshot full fingerprint BEFORE ban -> apply report-only ban -> verify ZERO financial/job mutation.
            fp_before_ban = await _financial_and_job_fingerprint(pool, ordinary)
            r_ban = await http.post(
                f'/api/v1/admin/report-bans/{ordinary}/ban',
                json={'reason': 'dw02 cross-package check', 'expected_revision': '0'},
                headers=ADMIN | {'Idempotency-Key': str(uuid4())},
            )
            assert r_ban.status == 200, await r_ban.text()
            fp_after_ban = await _financial_and_job_fingerprint(pool, ordinary)
            assert fp_after_ban == fp_before_ban
            assert fp_after_ban['blocked'] is False

            # Step 4: New ticket creation DENIED on both Mini App and Telegram during report-ban.
            r_denied = await http.post(
                '/api/v1/support',
                json={'text': 'Заблокированное новое обращение', 'request_id': str(uuid4())},
                headers=USER | {'X-Contract-Version': 'r1'},
            )
            assert r_denied.status == 403, await r_denied.text()
            await tg.r122_support.open_new_draft(ordinary, 101)
            assert 'Создание обращений ограничено' in bot.sent[-1][0]

            # Step 5: Existing ticket history readable & append in open ticket ALLOWED.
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

            # Step 6: Execute AND COMPLETE a second allowed generation DURING active report-ban!
            async with pool.acquire() as conn:
                models = await list_eligible_models(conn, 'image')
            assert any(m['binding_id'] == str(bid) for m in models)
            await tg.r116_studios.open_category(ordinary, 101, 'photo')
            await tg.r116_studios.handle_callback(ordinary, 101, _find_cb(bot, 'DW02 Studio'))
            await tg.r116_studios.handle_callback(ordinary, 101, _find_cb(bot, 'Выбрать модель'))
            await tg.r116_studios.handle_message(ordinary, 101, _msg('DW02 sunset during report ban', chat_id=101))
            await tg.r116_studios.handle_callback(ordinary, 101, _find_cb(bot, 'Рассчитать стоимость'))
            q2_id = await pool.fetchval(
                "SELECT active_quote_id FROM r116_studio_drafts WHERE user_id=$1 AND category='image'",
                ordinary,
            )
            assert q2_id != q1_id
            await tg.r116_studios.handle_callback(ordinary, 101, _find_cb(bot, 'Подтвердить', exact=True), update_id=9102)

            # Step 7: Verify exactly ONE corresponding debit and completed dispatch for gen_2.
            assert dispatch_count['count'] == 2
            fp_after_gen2 = await _financial_and_job_fingerprint(pool, ordinary)
            assert fp_after_gen2['wallet'] == {
                'available': fp_after_ban['wallet']['available'] - 11,
                'reserved': 0,
            }
            assert len(fp_after_gen2['ledger']) == len(fp_after_ban['ledger']) + 2
            assert set(fp_after_ban['ledger']) <= set(fp_after_gen2['ledger'])
            new_ledger_entries = sorted(
                [row for row in fp_after_gen2['ledger'] if row not in fp_after_ban['ledger']],
                key=lambda row: (row[0] != 'task_reserve', row[0]),
            )
            assert new_ledger_entries == [
                ('task_reserve', -11, 11, str(q2_id)),
                ('task_capture', 0, -11, str(q2_id)),
            ]
            assert await pool.fetchval("SELECT state FROM task_dispatch WHERE quote_id=$1", q2_id) == 'completed'
            assert len(fp_after_gen2['works']) == 2

            # Step 8: Shared R1-06 library lists BOTH works, downloadable by owner, denied for stranger (102).
            r_works = await http.get('/api/v1/works?kind=image', headers=USER)
            assert r_works.status == 200, await r_works.text()
            listed_ids = {item['id'] for item in json.loads(await r_works.text())['items']}
            assert set(fp_after_gen2['works']) <= listed_ids
            for wid in fp_after_gen2['works']:
                media = await svc.library_media(ordinary, 'image', wid)
                assert media['data'] == PNG_BYTES
                with pytest.raises(Rejected):
                    await svc.library_work(stranger, 'image', wid)

            # Step 9: Unban preserves exact wallet/ledger/works and restores new ticket creation.
            r_unban = await http.post(
                f'/api/v1/admin/report-bans/{ordinary}/unban',
                json={'reason': 'dw02 unban check', 'expected_revision': '1'},
                headers=ADMIN | {'Idempotency-Key': str(uuid4())},
            )
            assert r_unban.status == 200, await r_unban.text()
            fp_after_unban = await _financial_and_job_fingerprint(pool, ordinary)
            assert fp_after_unban == fp_after_gen2

            # Disable cooldown to verify unban immediately restores ticket creation.
            r_pol = await http.put(
                '/api/v1/admin/report-policy',
                json={'cooldown_minutes': 0, 'expected_revision': '0', 'reason': 'verify unban ticket create'},
                headers=ADMIN | {'Idempotency-Key': str(uuid4())},
            )
            assert r_pol.status == 200, await r_pol.text()
            r_post_unban = await http.post(
                '/api/v1/support',
                json={'text': 'Тикет после снятия report-ban', 'request_id': str(uuid4())},
                headers=USER | {'X-Contract-Version': 'r1'},
            )
            assert r_post_unban.status in (200, 201), await r_post_unban.text()

            # Step 10: Verify audit preservation and unchanged non-blocking state.
            audit_rows = await pool.fetch(
                'SELECT revision, before_banned, after_banned FROM support_report_ban_audit WHERE user_id=$1 ORDER BY revision ASC',
                ordinary,
            )
            assert [(int(r['revision']), bool(r['before_banned']), bool(r['after_banned'])) for r in audit_rows] == [
                (1, False, True),
                (2, True, False),
            ]
            assert await pool.fetchval('SELECT blocked FROM users WHERE id=$1', ordinary) is False
