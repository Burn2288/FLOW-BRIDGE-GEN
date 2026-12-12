"""Cross-package DUAL-WAVE-05 integration test (FUNCTIONAL_TEST):
R1-20 manual credit + R1-18 CAPTURE_V1 referral + R1-19 zero gateways + R1-21 legal re-consent
+ R1-22 report-ban/reply + R1-24 user sections parity + R1-25 synthetic restore drill + reconciliation.
"""
from __future__ import annotations

from dataclasses import replace
import hashlib
import json
import os
from pathlib import Path
import shutil
from uuid import uuid4

from aiohttp.test_utils import TestClient, TestServer
import pytest

from elevenbot import r120_manual_credit as r120
from elevenbot.core import Service
from elevenbot.r125_vds_prep import compute_dir_manifest, run_synthetic_restore_drill, verify_backup_manifest
from elevenbot.reconciliation import read_report
from elevenbot.telegram import TelegramApp
from elevenbot.topups import ZERO_GATEWAYS_MESSAGE
from miniapp.backend.web import create_app
from miniapp.tests.test_miniapp import signed
from scripts.disposable_test_db import require_disposable_dsn
from test_r124_user_sections_parity import (
    ADMIN_TG,
    USER_C_TG,
    USER_D_TG,
    _ParityBot,
    _host_headers,
    _login_scope,
    _mutation_headers,
    _unwrap,
    requires_pg,
)


@requires_pg
async def test_dual_wave_05_cross_package_r124_and_r125_prep(env, tmp_path):
    """Real-auth end-to-end DUAL-WAVE-05 cross-package flow + isolated synthetic AT-RECOVERY drill."""
    assert shutil.which('pg_dump'), 'pg_dump binary is required'
    assert shutil.which('pg_restore'), 'pg_restore binary is required'

    pool, cfg, _svc, owner = env
    dsn = require_disposable_dsn(os.environ)

    cfg_live = replace(
        cfg,
        token='fixture',
        mode='clodex',
        access_mode='public',
        payment_backend='platega',
        topup_mode='live',
        generation_enabled=True,
        payments_enabled=True,
        bot_username='dw05_cross_bot',
        support='Тестовая поддержка DW05',
        voices_file=(cfg.voices_file or 'voices.example.json'),
    )
    svc = Service(pool, cfg_live)
    c_uid = await svc.identity(USER_C_TG)
    await svc.accept(c_uid)
    d_uid = await svc.identity(USER_D_TG)
    await svc.accept(d_uid)

    # 1) R1-20 manual credit (+150 live darkflow_token)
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
            amount=150,
            unit='darkflow_token',
            reason='DW05 cross-package integration manual credit',
            expected_revision=rev,
        )
        mc_receipt = await r120.confirm_manual_credit(
            conn,
            owner,
            expected_revision=rev,
            preview_id=prev['preview_id'],
            fingerprint=prev['fingerprint'],
            request_id=uuid4(),
        )

    bot = _ParityBot()
    tg = TelegramApp(pool, cfg_live, bot)
    app = create_app(pool, cfg_live, view=tg)

    async with TestClient(TestServer(app)) as client:
        admin_h = await _login_scope(client, cfg_live, ADMIN_TG, 'admin')
        c_h = await _login_scope(client, cfg_live, USER_C_TG, 'user')
        d_h = await _login_scope(client, cfg_live, USER_D_TG, 'user')

        # 2) R1-24 wallet summary, manual_credit history (API121), detail (U25), Telegram parity, IDOR 404
        r_sum = await client.get('/api/v1/wallet/summary', headers=c_h)
        assert r_sum.status == 200, await r_sum.text()
        sum_data = _unwrap(await r_sum.json())
        assert sum_data['available'] == '150'

        r_hist = await client.get('/api/v1/wallet/history?kind=manual_credit', headers=c_h)
        assert r_hist.status == 200, await r_hist.text()
        hist_items = _unwrap(await r_hist.json())['items']
        assert len(hist_items) == 1
        mc_item = hist_items[0]
        assert mc_item['kind'] == 'manual_credit'
        assert mc_item['da'] == '150'

        r_det = await client.get(f"/api/v1/wallet/history/{mc_item['ledger_id']}", headers=c_h)
        assert r_det.status == 200, await r_det.text()
        det_data = _unwrap(await r_det.json())
        assert det_data['linked_type'] == 'manual_credit'
        assert det_data['linked_id'] == mc_receipt['operation_id']

        assert (await client.get(f"/api/v1/wallet/history/{mc_item['ledger_id']}", headers=d_h)).status == 404

        await tg.callback(c_uid, USER_C_TG, 'walletlog:0')
        tg_hist_text, _ = bot.chat_messages[USER_C_TG]
        assert 'Ручное промо-начисление: 150' in tg_hist_text

        # 3) R1-18 CAPTURE_V1 referral parity + R1-19 zero active gateways parity
        r_ref = await client.get('/api/v1/referral', headers=c_h)
        assert r_ref.status == 200, await r_ref.text()
        ref_data = _unwrap(await r_ref.json())
        assert ref_data['trigger_mode'] == 'CAPTURE_V1'
        assert ref_data['link'] == f"https://t.me/dw05_cross_bot?start=ref_{ref_data['code']}"

        r_dis0 = await client.put(
            '/api/v1/admin/payment-gateways/platega',
            json={
                'enabled': False,
                'minimum_minor': 5000,
                'maximum_minor': 500000,
                'custom_enabled': True,
                'display_order': 10,
                'expected_revision': '0',
                'reason': 'DW05 0-gateway parity',
            },
            headers=_mutation_headers(admin_h),
        )
        assert r_dis0.status == 200, await r_dis0.text()

        r_gw = await client.get('/api/v1/payment-gateways', headers=c_h)
        assert r_gw.status == 200
        assert _unwrap(await r_gw.json())['gateways'] == []
        await tg.topup_ui.panel(c_uid, USER_C_TG, fresh=True)
        topup_text, _ = bot.chat_messages[USER_C_TG]
        assert ZERO_GATEWAYS_MESSAGE in topup_text or 'не принимаются' in topup_text.lower()

        # 4) R1-22 ticket + operator reply + report-ban blocks new ticket while reading reply works in HTTP & Telegram
        r_tk = await client.post(
            '/api/v1/support',
            json={'text': 'DW05 support question body', 'request_id': str(uuid4())},
            headers=_mutation_headers(c_h),
        )
        assert r_tk.status == 201, await r_tk.text()
        ticket_id = _unwrap(await r_tk.json())['id']

        r_rep = await client.post(
            '/api/v1/admin/support/reply',
            json={'ticket_id': ticket_id, 'text': 'DW05 operator reply body', 'request_id': str(uuid4())},
            headers=_mutation_headers(admin_h),
        )
        assert r_rep.status == 201, await r_rep.text()

        r_ban = await client.post(
            f'/api/v1/admin/report-bans/{c_uid}/ban',
            json={'expected_revision': '0', 'reason': 'DW05 cross-package ban check'},
            headers=_mutation_headers(admin_h),
        )
        assert r_ban.status == 200, await r_ban.text()
        assert (
            await client.post(
                '/api/v1/support',
                json={'text': 'Blocked during ban', 'request_id': str(uuid4())},
                headers=_mutation_headers(c_h),
            )
        ).status == 403

        tk_http = _unwrap(await (await client.get(f'/api/v1/support/{ticket_id}', headers=c_h)).json())
        assert any(m['body'] == 'DW05 operator reply body' for m in tk_http['messages'])
        await tg.support_screen(USER_C_TG, 'supportread', f'{ticket_id}:1')
        assert 'DW05 operator reply body' in bot.chat_messages[USER_C_TG][0]

        # 5) R1-24 /api/v1/help works public + authenticated + rejects invalid query; R1-21 legal update forces 428
        assert (await client.get('/api/v1/help', headers=_host_headers('user'))).status == 200
        assert (await client.get('/api/v1/help', headers=c_h)).status == 200
        assert (await client.get('/api/v1/help?bad=1', headers=_host_headers('user'))).status == 422

        terms_before = _unwrap(await (await client.get('/api/v1/legal/terms', headers=_host_headers('user'))).json())
        r_draft = await client.post(
            '/api/v1/admin/legal/terms/draft',
            json={'markdown': '# DW05 Terms V2\n\nSynthetic functional test.', 'expected_revision': terms_before['revision'], 'reason': 'DW05 legal update'},
            headers=_mutation_headers(admin_h),
        )
        assert r_draft.status == 200, await r_draft.text()
        draft = _unwrap(await r_draft.json())

        prev_legal = _unwrap(
            await (
                await client.post(
                    '/api/v1/admin/legal/terms/preview',
                    json={'draft_version': draft['id'], 'expected_revision': draft['revision']},
                    headers=_mutation_headers(admin_h),
                )
            ).json()
        )['preview']
        r_pub = await client.post(
            '/api/v1/admin/legal/terms/publish',
            json={
                'expected_revision': draft['revision'],
                'preview_id': prev_legal['id'],
                'fingerprint': prev_legal['fingerprint'],
                'reason': 'DW05 publish legal v2',
            },
            headers=_mutation_headers(admin_h),
        )
        assert r_pub.status == 200, await r_pub.text()
        assert (
            await client.post(
                '/api/v1/session',
                json={
                    'launch_proof': signed(cfg_live.token, USER_C_TG, query_id=uuid4().hex),
                    'requested_scope': 'user',
                    'origin': _host_headers('user')['Origin'],
                },
                headers=_host_headers('user'),
            )
        ).status == 428

    # 6) R1-25 isolated synthetic restore drill on the populated disposable DB schema
    media_dir = tmp_path / 'media'
    media_dir.mkdir(parents=True, exist_ok=True)
    (media_dir / 'dw05_fixture.png').write_bytes(b'\x89PNG\r\n\x1a\nDW05')
    cat_path = tmp_path / 'catalogue.json'
    cat_bytes = json.dumps({'version': 1, 'dw05': True}).encode('utf-8')
    cat_path.write_bytes(cat_bytes)
    pre_media = compute_dir_manifest(media_dir)
    pre_cat_sha = hashlib.sha256(cat_bytes).hexdigest()

    async with pool.acquire() as conn:
        schema = await conn.fetchval('SELECT current_schema()')

    drill = await run_synthetic_restore_drill(
        dsn,
        work_dir=tmp_path / 'dw05_drill',
        media_dir=media_dir,
        catalogue_path=cat_path,
        schema=schema,
    )
    assert drill['ok'] is True
    assert drill['status'] == 'SYNTHETIC_RESTORE_DRILL_PASS'
    assert drill['classification'] == 'synthetic_restore_drill'
    assert drill['actual_vds_backup_restore_drill'] == 'NOT_RUN'
    assert drill['formal_r125_acceptance'] == 'PREP_ONLY_0_OF_5'
    assert drill['temp_database_dropped'] is True
    manifest = verify_backup_manifest(drill['backup_dir'])
    assert manifest['dump_sha256'] == drill['dump_sha256']
    assert compute_dir_manifest(os.path.join(drill['restore_dir'], 'media')) == pre_media
    assert hashlib.sha256((Path(drill['restore_dir']) / 'catalogue' / 'models.json').read_bytes()).hexdigest() == pre_cat_sha

    # 7) Reconciliation invariant across all domains
    async with pool.acquire() as conn:
        rep = await read_report(conn, 100)
    assert rep['wallet_mismatches'] == 0
    assert rep['funding_mismatches'] == 0
    assert rep['r120_manual_credit_mismatches'] == 0
    assert rep['r118_referral_v2_mismatches'] == 0
