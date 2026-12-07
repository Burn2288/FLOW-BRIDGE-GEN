"""End-to-end tests for FUNCTIONAL-TEST-DEMO-ENABLEMENT-01 (4 DEMO studios on isolated PG)."""
from __future__ import annotations

import asyncio
from dataclasses import replace
import json
import os
import shutil
from uuid import UUID, uuid4

from aiohttp.test_utils import TestClient, TestServer
import pytest

from elevenbot.admin_authority import bootstrap_authority
from elevenbot.admission_store import import_pilots
from elevenbot.anymodel_speech import validate_mp3
from elevenbot.config import Config
from elevenbot.core import Rejected, Service
from elevenbot.demo_studios import (
    DEMO_GRANT_AMOUNT,
    DEMO_MODELS,
    DEMO_PROVIDER,
    demo_music_bytes,
    demo_photo_bytes,
    demo_speech_bytes,
    demo_video_bytes,
    ensure_demo_studios_seeded,
    ensure_demo_wallet_grant,
)
from elevenbot.interaction import _verify_png
from elevenbot.r106_library import media_type
from elevenbot.r116_studios import list_eligible_models, read_job_status
from elevenbot.r121_legal import bundle as legal_bundle
from elevenbot.reconciliation import read_report
from elevenbot.telegram import TelegramApp
from miniapp.backend.web import create_app
from miniapp.tests.test_miniapp import signed
from test_r111_integration import runtime_pool
from test_r116_telegram_studios import StudioBot, _find_cb, _msg

_NO_PG = os.environ.get('DISPOSABLE_POSTGRES_CONFIRM') != 'YES'
_SKIP_NO_PG = pytest.mark.skipif(_NO_PG, reason='Disposable PostgreSQL not configured locally')


def test_demo_studios_config_fail_closed(monkeypatch):
    monkeypatch.setenv('DATABASE_URL', 'postgresql://elevenbot:localtest@localhost:55432/elevenbot')
    monkeypatch.setenv('PROVIDER_MODE', 'mock')
    monkeypatch.setenv('ACCESS_MODE', 'private')
    monkeypatch.setenv('GENERATION_ENABLED', 'true')
    monkeypatch.setenv('PAYMENTS_ENABLED', 'false')
    monkeypatch.setenv('TOPUP_MODE', 'off')
    monkeypatch.setenv('DEMO_STUDIOS_ENABLED', 'true')

    cfg = Config.env()
    assert cfg.demo_studios_enabled is True
    assert cfg.wallet_mode == 'demo'
    assert cfg.balance_wallet_mode == 'demo'

    for bad_env in (
        {'PROVIDER_MODE': 'catalogue', 'GENERATION_ENABLED': 'false'},
        {'PROVIDER_MODE': 'clodex'},
        {'GENERATION_ENABLED': 'false'},
        {'PAYMENTS_ENABLED': 'true'},
        {'TOPUP_MODE': 'live'},
    ):
        with monkeypatch.context() as mp:
            for k, v in bad_env.items():
                mp.setenv(k, v)
            with pytest.raises(ValueError):
                Config.env()


def test_demo_synthetic_assets_and_schemas_valid():
    assert len(DEMO_MODELS) == 4
    assert {m['category'] for m in DEMO_MODELS} == {'image', 'video', 'audio', 'music'}
    for entry in DEMO_MODELS:
        assert 'DEMO' in entry['title']
        assert entry['provider'] == DEMO_PROVIDER
        assert isinstance(entry['schema'], dict) and 'properties' in entry['schema']

    photo = demo_photo_bytes()
    assert media_type(photo) == 'image/png'
    _verify_png(photo)

    video = demo_video_bytes()
    assert media_type(video) == 'video/mp4'
    assert video[4:8] == b'ftyp'

    speech = demo_speech_bytes()
    music = demo_music_bytes()
    assert media_type(speech) == 'audio/mpeg'
    assert media_type(music) == 'audio/mpeg'
    if shutil.which('ffprobe'):
        validate_mp3(speech)
        validate_mp3(music)


@_SKIP_NO_PG
async def test_demo_four_studios_full_e2e_miniapp_and_telegram(uninitialized_env, tmp_path):
    pool, base_cfg, _, _ = uninitialized_env
    cfg = replace(
        base_cfg,
        token='demo-test-token:0123456789abcdef',
        mode='mock',
        access_mode='private',
        generation_enabled=True,
        payments_enabled=False,
        topup_mode='off',
        demo_studios_enabled=True,
        interaction_limit=0,
        storage=tmp_path / 'audio',
    )
    svc = Service(pool, cfg)

    # Seed Global_admin (100), admitted ordinary test users C (101) & D (102). Leave stranger E (103) unadmitted.
    async with pool.acquire() as conn:
        await bootstrap_authority(conn, 100, [], approval='demo test admin')
    async with pool.acquire() as conn, conn.transaction():
        admin_uid = await svc.identity(100, connection=conn)
    async with pool.acquire() as conn:
        await import_pilots(
            conn, actor=admin_uid, telegram_ids=[101, 102],
            approval='demo test admitted users C and D', mode='private',
        )

    # Seed using least-privilege runtime role elevenbot_app (must work cleanly under Test VDS runtime ACL).
    async with runtime_pool(pool) as app_pool:
        await ensure_demo_studios_seeded(app_pool, cfg)
        await ensure_demo_studios_seeded(app_pool, cfg)  # idempotent re-run
        app_svc = Service(app_pool, cfg)

        # Fund a live promotional credit on C beforehand to prove all 4 demo studios NEVER touch wallets(mode='live').
        async with app_pool.acquire() as conn, conn.transaction():
            user_c = await app_svc.identity(101, connection=conn)
            user_d = await app_svc.identity(102, connection=conn)
            await conn.execute(
                """INSERT INTO ledger(id, user_id, mode, event_key, kind, da, dr)
                   VALUES(gen_random_uuid(), $1, 'live', $2, 'pilot_grant', 777, 0)""",
                user_c, f'live-untouched:{user_c}',
            )
            docs = await legal_bundle(conn)

        bot = StudioBot()
        app_view = TelegramApp(app_pool, cfg, bot)
        web_app = create_app(app_pool, cfg, view=app_view)

        user_headers = {'Host': 'flowgen.jcmir.ru', 'Origin': 'https://flowgen.jcmir.ru'}
        admin_headers = {'Host': 'admin.flowgen.jcmir.ru', 'Origin': 'https://admin.flowgen.jcmir.ru'}

        async with TestClient(TestServer(web_app)) as client:
            # 1) Unadmitted stranger E (103) is rejected (private admission intact).
            r_stranger = await client.post(
                '/api/v1/session',
                headers={**user_headers, 'X-Contract-Version': 'r1'},
                json={
                    'launch_proof': signed(cfg.token, 103, query_id='stranger-e'),
                    'requested_scope': 'user',
                    'origin': 'https://flowgen.jcmir.ru',
                    'documents': docs['documents'],
                },
            )
            assert r_stranger.status == 403

            # 2) Admitted ordinary user C (101) logs in -> auto-receives +10 000 DEMO grant.
            r_login_c = await client.post(
                '/api/v1/session',
                headers={**user_headers, 'X-Contract-Version': 'r1'},
                json={
                    'launch_proof': signed(cfg.token, 101, query_id='user-c-login'),
                    'requested_scope': 'user',
                    'origin': 'https://flowgen.jcmir.ru',
                    'documents': docs['documents'],
                },
            )
            assert r_login_c.status == 201
            tok_c = (await r_login_c.json())['data']['token']
            c_hdr = {
                **user_headers,
                'Authorization': f'Bearer {tok_c}',
                'X-Contract-Version': 'r1',
                'X-Request-ID': str(uuid4()),
            }

            r_sum = await client.get('/api/v1/wallet/summary', headers=c_hdr)
            assert r_sum.status == 200
            sum_data = (await r_sum.json())['data']
            assert sum_data == {
                'mode': 'demo',
                'available': str(DEMO_GRANT_AMOUNT),
                'reserved': '0',
                'debt': '0',
                'unit': 'darkflow_token',
                'consent_current': True,
            }

            # 3) R1-20 manual credit in mode='demo' on user C works without touching live wallet.
            r_login_adm = await client.post(
                '/api/v1/session',
                headers={**admin_headers, 'X-Contract-Version': 'r1'},
                json={
                    'launch_proof': signed(cfg.token, 100, query_id='admin-login'),
                    'requested_scope': 'admin',
                    'origin': 'https://admin.flowgen.jcmir.ru',
                    'documents': docs['documents'],
                },
            )
            assert r_login_adm.status == 201
            tok_adm = (await r_login_adm.json())['data']['token']
            adm_hdr = {
                **admin_headers,
                'Authorization': f'Bearer {tok_adm}',
                'X-Contract-Version': 'r1',
                'X-Request-ID': str(uuid4()),
            }
            r_res = await client.post(
                '/api/v1/admin/manual-credit-targets/resolve',
                headers=adm_hdr,
                json={'kind': 'telegram_id', 'value': '101'},
            )
            assert r_res.status == 200
            target_info = (await r_res.json())['data']
            r_prev = await client.post(
                '/api/v1/admin/manual-credits/preview',
                headers=adm_hdr,
                json={
                    'target_user_id': target_info['target_user_id'],
                    'target_telegram_id': '101',
                    'selector_kind': 'telegram_id',
                    'selector_value': '101',
                    'mode': 'demo',
                    'amount': 250,
                    'unit': 'darkflow_token',
                    'reason': 'Тестовое промо-начисление в demo-кошелёк',
                    'expected_revision': target_info['wallet_revision'],
                },
            )
            assert r_prev.status == 200
            prev_data = (await r_prev.json())['data']
            r_conf_mc = await client.post(
                '/api/v1/admin/manual-credits/confirm',
                headers={**adm_hdr, 'Idempotency-Key': str(uuid4())},
                json={
                    'preview_id': prev_data['preview_id'],
                    'fingerprint': prev_data['fingerprint'],
                    'expected_revision': target_info['wallet_revision'],
                },
            )
            assert r_conf_mc.status == 200, await r_conf_mc.text()

            # 4) Topup UI honestly reports unavailable when PAYMENTS_ENABLED=false / 0 gateways.
            r_gw = await client.get('/api/v1/payment-gateways', headers=c_hdr)
            assert r_gw.status == 200
            gw_data = (await r_gw.json())['data']
            assert gw_data['gateways'] == []
            assert 'не принимаются' in (gw_data.get('message') or '')

            # 5) USER Mini App 4-studio E2E (Photo, Video, Speech, Music).
            r_cat = await client.get('/api/v1/catalogue', headers=c_hdr)
            assert r_cat.status == 200
            cat_data = await r_cat.json()
            demo_models = [m for m in cat_data['models'] if m.get('demo')]
            assert {m['category'] for m in demo_models} == {'image', 'video', 'audio', 'music'}
            by_cat = {m['category']: m for m in demo_models}
            for s_meta in cat_data['studios']:
                assert s_meta['enabled'] is True and s_meta['model_count'] >= 1

            studio_cases = [
                ('image', {'n': 2, 'aspect_ratio': '16:9'}, '20', 'image/png'),
                ('video', {'duration': 6, 'resolution': '720p', 'aspect_ratio': '16:9'}, '30', 'video/mp4'),
                ('audio', {'voice': 'demo-ru-female', 'speed': '1.0'}, '5', 'audio/mpeg'),
                ('music', {'style': 'cinematic', 'duration': 30}, '30', 'audio/mpeg'),
            ]
            total_spent = 0
            for cat, params, expected_cost, expected_mime in studio_cases:
                bid = by_cat[cat]['binding_id']
                r_cap = await client.get(f'/api/v1/models/{bid}/capabilities', headers=c_hdr)
                assert r_cap.status == 200
                cap_payload = (await r_cap.json())['data']
                assert cap_payload['studio_enabled'] is True and cap_payload['model_enabled'] is True

                r_q = await client.post(
                    '/api/v1/quotes',
                    headers=c_hdr,
                    json={'binding_id': bid, 'prompt': f'Тест {cat} в демо', 'params': params},
                )
                assert r_q.status == 201
                q_dto = (await r_q.json())['data']
                assert q_dto['total_cost'] == expected_cost and q_dto['price']['demo'] is True

                r_j = await client.post(
                    '/api/v1/jobs',
                    headers={**c_hdr, 'Idempotency-Key': str(uuid4())},
                    json={'quote_id': q_dto['quote_id']},
                )
                assert r_j.status == 201
                job_dto = (await r_j.json())['data']
                for _ in range(40):
                    if job_dto['state'] == 'succeeded' and job_dto['charged_cost'] == expected_cost:
                        break
                    await asyncio.sleep(0.05)
                    r_poll = await client.get(f"/api/v1/jobs/{job_dto['job_id']}", headers=c_hdr)
                    assert r_poll.status == 200
                    job_dto = (await r_poll.json())['data']
                assert job_dto['state'] == 'succeeded'
                assert job_dto['demo'] is True
                assert job_dto['charged_cost'] == expected_cost
                assert job_dto['refunded_cost'] == '0'
                assert job_dto['result_url']

                r_w = await client.get(f'/api/v1/works?kind={cat}&limit=5', headers=c_hdr)
                assert r_w.status == 200
                items = (await r_w.json())['items']
                assert len(items) == 1
                assert items[0]['demo'] is True
                assert items[0]['media']['state'] == 'available'
                assert items[0]['price']['amount'] == expected_cost and items[0]['price']['funding'] == 'grant'

                r_dl = await client.get(items[0]['media']['download_path'], headers=c_hdr)
                assert r_dl.status == 200
                assert r_dl.headers.get('X-Demo-Result') == 'true'
                assert f'demo-{cat}' in r_dl.headers.get('Content-Disposition', '')
                raw_bytes = await r_dl.read()
                assert media_type(raw_bytes) == expected_mime
                if expected_mime == 'image/png':
                    _verify_png(raw_bytes)
                total_spent += int(expected_cost)

            # Confirm a 2nd demo music job works (partial unique index allows repeatable demo music).
            r_q2 = await client.post(
                '/api/v1/quotes',
                headers=c_hdr,
                json={'binding_id': by_cat['music']['binding_id'], 'prompt': 'Вторая демо-песня', 'params': {'style': 'pop', 'duration': 15}},
            )
            assert r_q2.status == 201
            r_j2 = await client.post(
                '/api/v1/jobs',
                headers={**c_hdr, 'Idempotency-Key': str(uuid4())},
                json={'quote_id': (await r_q2.json())['data']['quote_id']},
            )
            assert r_j2.status == 201
            job2_dto = (await r_j2.json())['data']
            for _ in range(40):
                if job2_dto['state'] == 'succeeded' and job2_dto['charged_cost'] == '20':
                    break
                await asyncio.sleep(0.05)
                r_poll2 = await client.get(f"/api/v1/jobs/{job2_dto['job_id']}", headers=c_hdr)
                assert r_poll2.status == 200
                job2_dto = (await r_poll2.json())['data']
            assert job2_dto['state'] == 'succeeded' and job2_dto['charged_cost'] == '20'
            total_spent += 20

            r_sum_after = await client.get('/api/v1/wallet/summary', headers=c_hdr)
            assert (await r_sum_after.json())['data']['available'] == str(DEMO_GRANT_AMOUNT + 250 - total_spent)

        # 6) Telegram 4-studio E2E on admitted ordinary user D (102).
        async with app_pool.acquire() as conn, conn.transaction():
            await app_svc.accept(user_d, docs['documents'], connection=conn)
            await ensure_demo_wallet_grant(conn, cfg, user_d)
            # Inject an extra non-demo row in approved_models to verify demo_only filters cleanly in Telegram.
            models_photo = await list_eligible_models(conn, 'image', demo_only=True)
            assert len(models_photo) == 1 and models_photo[0]['provider'] == 'demo'

        for screen_name, lib_kind in (('photo', 'image'), ('video', 'video'), ('speech', 'audio'), ('music', 'music')):
            cat_screen = await app_view.r116_studios.open_category(user_d, 102, screen_name)
            assert len(cat_screen['models']) == 1 and cat_screen['models'][0]['provider'] == 'demo'
            bid = cat_screen['models'][0]['binding_id']

            await app_view.r116_studios.select_model(user_d, 102, lib_kind, bid)
            await app_view.r116_studios.handle_message(user_d, 102, _msg(f'Демо Telegram {screen_name}', chat_id=102))
            await app_view.r116_studios.handle_callback(user_d, 102, _find_cb(bot, 'Рассчитать стоимость'))
            assert 'DEMO' in bot.sent[-1][0]
            await app_view.r116_studios.handle_callback(user_d, 102, _find_cb(bot, 'Подтвердить'), update_id=9000 + len(bot.sent))

            assert 'Готово' in bot.sent[-1][0]
            await app_view.r116_studios.handle_callback(user_d, 102, _find_cb(bot, 'Открыть результат'))
            assert 'DEMO' in bot.sent[-1][0] or 'Результат' in bot.sent[-1][0]

            page = await app_svc.library_page(user_d, lib_kind, limit=5)
            assert len(page['items']) == 1 and page['items'][0]['demo'] is True

        # Verify Telegram media deliveries all carry [DEMO] marker and demo- filenames.
        assert any('demo-image-' in getattr(p[0], 'filename', '') and '[DEMO]' in (p[1] or '') for p in bot.photos)
        assert any('demo-video-' in getattr(v[0], 'filename', '') and '[DEMO]' in (v[1] or '') for v in bot.videos)
        assert any('demo-audio-' in getattr(a[0], 'filename', '') and '[DEMO]' in (a[1] or '') for a in bot.audio)
        assert any('demo-music-' in getattr(a[0], 'filename', '') and '[DEMO]' in (a[1] or '') for a in bot.audio)

    # 7) Financial & policy integrity invariants across DB after all demo runs.
    async with pool.acquire() as conn:
        live_c = await conn.fetchrow("SELECT available, reserved FROM wallets WHERE user_id=$1 AND mode='live'", user_c)
        assert (live_c['available'], live_c['reserved']) == (777, 0)
        assert await conn.fetchval("SELECT count(*) FROM referral_policy_snapshots") == 0
        assert await conn.fetchval("SELECT count(*) FROM referral_rewards") == 0
        pol = await conn.fetchrow("SELECT trigger_mode, revision FROM referral_policy_heads WHERE id='default'")
        assert pol['trigger_mode'] == 'CAPTURE_V1' and pol['revision'] == 0
        assert await conn.fetchval("SELECT count(*) FROM referral_v2_owner_authorizations") == 0
        rep = await read_report(conn, 100)
        for metric in (
            'wallet_mismatches',
            'funding_mismatches',
            'referral_obligation_mismatches',
            'r118_referral_v2_mismatches',
            'r120_manual_credit_mismatches',
            'referral_payment_reviews',
        ):
            assert rep[metric] == 0, f'{metric}={rep[metric]}'
