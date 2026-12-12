"""R1-17 User Mini App 4-Studio HTTP & Telegram parity tests (AC17 / BC07 / BC08)."""
from __future__ import annotations

import asyncio
from base64 import b64encode
from dataclasses import replace
from datetime import datetime, timedelta, timezone
import json
import os
from pathlib import Path
from unittest.mock import AsyncMock
from uuid import UUID, uuid4

import aiohttp
from aiohttp import web
from aiohttp.test_utils import TestClient, TestServer
import httpx
import pytest

from elevenbot.anymodel_pricing import AnyModelPricing
from elevenbot.anymodel_speech import FISH, SpeechPilot
from elevenbot.anymodel_video import AnyModelVideoPilot, AnyModelVideoProvider, MODEL as ANYMODEL_VIDEO_MODEL
from elevenbot.core import Rejected, Service
from elevenbot.fal import LYRIA, FalMusicPilot, FalProvider
from elevenbot.pricing import NoProviderPrice, Request
from elevenbot.provider_execution import AnyModelExecution
from elevenbot.providers import UnknownOutcome
from elevenbot.r114_routing import (
    preview_capabilities,
    preview_route,
    publish_capabilities,
    publish_route,
    save_capability_draft,
    save_route_draft,
)
from elevenbot.r115_pricing import preview_tariff, publish_tariff, save_tariff_draft
from elevenbot.r116_studios import TelegramStudiosUI, read_job_status
from elevenbot.task_wallet import settle_task_tokens
from elevenbot.telegram import TelegramApp
from miniapp.backend import r117_studios
from miniapp.backend.session_security import bearer, scoped_hash
from miniapp.backend.web import create_app
from miniapp.tests.test_miniapp import signed
from test_image_validation import encoded_image
from test_r111_integration import runtime_pool
from test_r116_telegram_studios import StudioBot, _find_cb, _msg
from test_video import video  # noqa: F401 (pytest fixture)

_NO_PG = os.environ.get('DISPOSABLE_POSTGRES_CONFIRM') != 'YES'
_SKIP_NO_PG = pytest.mark.skipif(_NO_PG, reason='Disposable PostgreSQL not configured locally')

PNG_BYTES = encoded_image('PNG')
WAV_BYTES = b'RIFF\x24\x00\x00\x00WAVEfmt ' + b'\x00' * 24


async def _seed_model(
    pool,
    owner,
    *,
    provider: str,
    model_id: str,
    operation: str,
    category: str,
    title: str,
    schema: dict | None = None,
) -> UUID:
    bid = await pool.fetchval(
        """INSERT INTO approved_models(provider, model_id, operation, title, category, visibility)
           VALUES($1, $2, $3, $4, $5, 'VISIBLE')
           ON CONFLICT (provider, model_id, operation)
           DO UPDATE SET title=EXCLUDED.title, category=EXCLUDED.category, visibility='VISIBLE'
           RETURNING binding_id""",
        provider, model_id, operation, title, category,
    )
    if schema is not None:
        async with pool.acquire() as conn, conn.transaction():
            rev = await conn.fetchval('SELECT capability_revision FROM approved_models WHERE binding_id=$1', bid)
            d = await save_capability_draft(conn, owner, bid, {
                'schema': schema,
                'expected_revision': str(rev),
                'reason': f'R1-17 seed cap {model_id}',
            }, uuid4())
            p = await preview_capabilities(conn, owner, bid, {
                'draft_version': d['draft_version'],
                'expected_revision': d['revision'],
            })
            await publish_capabilities(conn, owner, bid, {
                'preview_id': p['preview_id'],
                'fingerprint': p['fingerprint'],
                'expected_revision': p['revision'],
                'reason': f'R1-17 pub cap {model_id}',
            }, uuid4())
    return bid


async def _seed_fx_tariff(
    pool,
    owner,
    bid: UUID,
    *,
    source_cost: str = '1',
    source_unit: str = 'darkflow_token',
    source_currency: str = 'darkflow_token',
    conv_num: int = 1,
    conv_den: int = 1,
    basis: str = 'request',
    fx_source: str = '',
    fx_expires_at: str | None = None,
):
    now = datetime.now(timezone.utc)
    async with pool.acquire() as conn, conn.transaction():
        rev = await conn.fetchval(
            'SELECT COALESCE((SELECT revision FROM r115_tariff_heads WHERE binding_id=$1), 0)',
            bid,
        )
        td = await save_tariff_draft(conn, owner, bid, {
            'source_cost': source_cost,
            'source_currency': source_currency,
            'source_unit': source_unit,
            'basis': basis,
            'conversion_num': conv_num,
            'conversion_den': conv_den,
            'conversion_revision': '1',
            'fx_source': fx_source,
            'fx_expires_at': fx_expires_at,
            'cost_observed_at': now.isoformat(),
            'markup_kind': 'fixed',
            'markup_bps': None,
            'markup_fixed': 0,
            'expected_revision': str(rev),
            'reason': 'R1-17 seed tariff',
        }, uuid4())
        tp = await preview_tariff(conn, owner, bid, {
            'draft_version': td['draft_version'],
            'expected_revision': td['revision'],
        })
        await publish_tariff(conn, owner, bid, {
            'preview_id': tp['preview_id'],
            'fingerprint': tp['fingerprint'],
            'expected_revision': tp['revision'],
            'reason': 'R1-17 pub tariff',
        }, uuid4())


async def _publish_route(pool, owner, category: str, binding_ids: list[UUID], *, enabled: bool = True):
    async with pool.acquire() as conn, conn.transaction():
        rev = await conn.fetchval(
            'SELECT COALESCE((SELECT revision FROM r114_studio_route_heads WHERE category=$1), 0)',
            category,
        )
        d = await save_route_draft(conn, owner, category, {
            'enabled': enabled,
            'selection_policy': 'deterministic_priority',
            'ordered_binding_ids': [str(b) for b in binding_ids],
            'expected_revision': str(rev),
            'reason': f'R1-17 route {category}',
        }, uuid4())
        p = await preview_route(conn, owner, category, {
            'draft_version': d['draft_version'],
            'expected_revision': d['revision'],
        })
        return await publish_route(conn, owner, category, {
            'preview_id': p['preview_id'],
            'fingerprint': p['fingerprint'],
            'expected_revision': p['revision'],
            'reason': f'R1-17 pub route {category}',
        }, uuid4())


def _build_r117_extension_app(pool, cfg, view):
    """Mount R1-17 endpoints with real miniapp_sessions auth until Coordinator wires web.py."""
    service = Service(pool, cfg)
    app = web.Application(client_max_size=12 * 1024)

    async def r1_account(request, conn=None):
        tok = bearer(request)
        if conn is None:
            async with pool.acquire() as c:
                return await r1_account(request, c)
        user = await conn.fetchval(
            'SELECT user_id FROM miniapp_sessions WHERE token_hash=$1 AND expires_at>now() AND NOT revoked FOR SHARE',
            scoped_hash(tok, 'user'),
        )
        if user is None:
            raise web.HTTPUnauthorized()
        external = await conn.fetchval("SELECT external_id FROM identities WHERE platform='telegram' AND user_id=$1", user)
        from elevenbot.admission import is_admitted
        if not await is_admitted(conn, cfg, external):
            raise web.HTTPForbidden()
        await service.authorize(conn, user, terms=True)
        return user

    r117_studios.register_r117_studios(app, pool, cfg, r1_account, view=view)

    async def r117_catalogue(request):
        from elevenbot.r114_routing import catalogue_enrichment
        await r1_account(request)
        async with pool.acquire() as conn:
            enrichment = await catalogue_enrichment(conn)
            rows = []
            for (prov, mid, op), meta in enrichment['by_model'].items():
                if not meta['provider_enabled']:
                    continue
                rows.append({
                    'id': mid,
                    'title': meta.get('display_name') or meta.get('title') or mid,
                    'operation': op,
                    'binding_id': meta['binding_id'],
                    'category': meta['category'],
                    'capability_version': meta['capability_version'],
                    'input_schema': meta['input_schema'],
                })
        return web.json_response(
            r117_studios.enrich_catalogue_payload(rows, {}, enrichment['categories']),
        )

    async def r117_works(request):
        user = await r1_account(request)
        async def _media_access(_u, work):
            return work
        try:
            payload = await r117_studios.works_list_payload(
                pool, service, view, user, request.query,
                lambda _u: asyncio.sleep(0, result=True),
                _media_access,
                is_r1=r117_studios.is_r1_contract(request),
            )
            return web.json_response(payload)
        except r117_studios.StudioApiError as exc:
            return r117_studios.error_envelope(r117_studios.request_id_for(request), exc.code, exc.message, exc.status)

    app.router.add_get('/api/v1/catalogue', r117_catalogue)
    app.router.add_get('/api/v1/works', r117_works)
    return app


async def _login_user_session(client, token_secret: str, telegram_id: int) -> dict:
    resp = await client.post(
        '/api/v1/session',
        json={'initData': signed(token_secret, telegram_id)},
        headers={'Host': 'flowgen.jcmir.ru', 'Origin': 'https://flowgen.jcmir.ru'},
    )
    assert resp.status == 200, await resp.text()
    tok = (await resp.json())['token']
    return {
        'Host': 'flowgen.jcmir.ru',
        'Origin': 'https://flowgen.jcmir.ru',
        'Authorization': f'Bearer {tok}',
        'X-Contract-Version': 'r1',
    }


# ---------------------------------------------------------------------------
# Pure Unit Tests (no disposable PG required)
# ---------------------------------------------------------------------------

def test_r117_pure_catalogue_enrichment_and_contracts():
    assert r117_studios.STUDIO_ORDER == ('image', 'video', 'audio', 'music')
    assert [c['title'] for c in r117_studios.WORKS_CATEGORIES] == ['Фото', 'Видео', 'Озвучка текста', 'Музыка']

    models = [
        {'id': 'm-mus', 'binding_id': 'b-mus', 'operation': 'audio.generate', 'title': 'M1', 'price': '999'},
        {'id': 'm-img-b', 'binding_id': 'b-2', 'operation': 'images.generate', 'title': 'Same'},
        {'id': 'm-img-a', 'binding_id': 'b-1', 'operation': 'images.generate', 'title': 'Same', 'total_cost': '50'},
    ]
    categories = {
        'image': {'enabled': True, 'revision': '1', 'published_id': 'r1'},
        'video': {'enabled': False, 'revision': '1', 'published_id': 'r2'},
        'audio': {'enabled': True, 'revision': '1', 'published_id': 'r3'},
        'music': {'enabled': True, 'revision': '1', 'published_id': 'r4'},
    }
    enriched = r117_studios.enrich_catalogue_payload(models, {}, categories)
    assert enriched['price_preview_source'] == 'server_quote_only'
    assert [s['category'] for s in enriched['studios']] == ['image', 'video', 'audio', 'music']
    assert [m['binding_id'] for m in enriched['models']] == ['b-1', 'b-2', 'b-mus']
    assert all('price' not in m and 'total_cost' not in m for m in enriched['models'])

    by_cat = {s['category']: s for s in enriched['studios']}
    assert by_cat['image']['model_count'] == 2 and by_cat['image']['empty_reason'] is None
    assert by_cat['video']['enabled'] is False and 'отключена' in by_cat['video']['empty_reason']
    assert by_cat['audio']['enabled'] is True and by_cat['audio']['model_count'] == 0 and by_cat['audio']['empty_reason']

    assert r117_studios._canonical_job_state('pending') == 'queued'
    assert r117_studios._canonical_job_state('delegated') == 'dispatching'
    assert r117_studios._canonical_job_state('unknown') == 'uncertain'
    assert r117_studios._canonical_job_state('completed') == 'succeeded'
    assert r117_studios._canonical_job_state('rejected') == 'failed'
    assert r117_studios._canonical_job_state('pending', cancelled=True) == 'cancelled'


# ---------------------------------------------------------------------------
# API117: Canonical owned_uploads (purpose='generation')
# ---------------------------------------------------------------------------

@_SKIP_NO_PG
async def test_r117_api117_generation_uploads_over_owned_uploads(env, confirmed_credit):
    pool, cfg, svc, owner = env
    user_a = await svc.identity(101)
    await svc.accept(user_a)
    user_b = await svc.identity(102)
    await svc.accept(user_b)
    await confirmed_credit(pool, cfg, user_a, 1000)

    schema = {
        'properties': {
            'ref_img': {
                'type': 'files',
                'label': 'Референс',
                'allowed_mime': ['image/png', 'audio/wav'],
                'max_size_bytes': 1024 * 1024,
                'min_count': 1,
                'max_count': 2,
                'required_file': True,
            },
        },
        'required': ['ref_img'],
    }
    bid = await _seed_model(
        pool, owner,
        provider='fixture', model_id='fixture/up-img', operation='images.generate',
        category='image', title='Upload Image', schema=schema,
    )
    await _seed_fx_tariff(pool, owner, bid, source_cost='10')
    await _publish_route(pool, owner, 'image', [bid], enabled=True)

    test_cfg = replace(
        cfg,
        token='fixture',
        access_mode='private',
        generation_enabled=True,
        public_image_models=('fixture:fixture/up-img',),
        admin_ids=(100,),
        pilot_user_ids=(101, 102),
    )

    async with httpx.AsyncClient(base_url='https://fixture.invalid', transport=httpx.MockTransport(lambda r: httpx.Response(200, json={}))) as http:
        from test_provider_extensibility import app_with_fixture
        view = app_with_fixture(pool, test_cfg, StudioBot(), http)
        view.pricing.adapters['fixture'].cost = AsyncMock(side_effect=NoProviderPrice)
        assert view.launch.authorize is None

        async def _run_up_prepare(conn, user, external, quote, update_id):
            return None

        async def _run_up_exec(user, quote, update_id, prepared, on_accepted):
            wid = uuid4()
            await pool.execute(
                "INSERT INTO image_works(id, update_id, user_id, model_id, prompt, image, filename) "
                "VALUES($1, $2, $3, $4, $5, $6, 'result.png')",
                wid, update_id, user, quote.request.model, quote.request.prompt, PNG_BYTES,
            )
            return wid

        view.providers.launches['fixture'].prepare = _run_up_prepare
        view.providers.launches['fixture'].run = _run_up_exec

        async with runtime_pool(pool) as runtime, TestClient(TestServer(create_app(runtime, test_cfg, view=view))) as client:
            hdrs_a = await _login_user_session(client, 'fixture', 101)
            hdrs_b = await _login_user_session(client, 'fixture', 102)

            async def post_upload(headers, filename, content_type, data):
                form = aiohttp.FormData()
                form.add_field('purpose', 'generation')
                form.add_field('file', data, filename=filename, content_type=content_type)
                return await client.post('/api/v1/uploads', data=form, headers=headers)

            # Valid PNG and WAV stored in canonical owned_uploads (purpose='generation', state='staged').
            up_png = await post_upload(hdrs_a, 'ref.png', 'image/png', PNG_BYTES)
            assert up_png.status == 201, await up_png.text()
            png_dto = (await up_png.json())['data']
            assert png_dto['purpose'] == 'generation' and png_dto['mime_type'] == 'image/png'
            assert png_dto['media_ref'] == f"owned_upload:{png_dto['upload_id']}"

            up_wav = await post_upload(hdrs_a, 'clip.wav', 'audio/wav', WAV_BYTES)
            assert up_wav.status == 201, await up_wav.text()
            wav_dto = (await up_wav.json())['data']
            assert wav_dto['mime_type'] == 'audio/wav'

            row = await pool.fetchrow('SELECT owner_id, purpose, state, mime FROM owned_uploads WHERE id=$1', UUID(png_dto['upload_id']))
            assert row['owner_id'] == user_a and row['purpose'] == 'generation' and row['state'] == 'staged'

            # Invalid SVG, HTML, spoofed PNG extension, and >10 MiB rejected.
            assert (await post_upload(hdrs_a, 'bad.svg', 'image/svg+xml', b'<svg></svg>')).status == 415
            assert (await post_upload(hdrs_a, 'bad.png', 'image/png', b'<html><script>alert(1)</script></html>')).status == 415
            assert (await post_upload(hdrs_a, 'huge.png', 'image/png', PNG_BYTES + b'\x00' * (10 * 1024 * 1024 + 64))).status == 413

            # Foreign user B cannot reference user A's upload_id in POST /api/v1/quotes -> 404.
            q_for = await client.post('/api/v1/quotes', json={
                'binding_id': str(bid),
                'params': {'prompt': 'hi'},
                'upload_ids': [png_dto['upload_id']],
            }, headers=hdrs_b)
            assert q_for.status == 404

            # User A quotes & confirms -> upload transitions from staged -> attached!
            q_ok = await client.post('/api/v1/quotes', json={
                'binding_id': str(bid),
                'prompt': 'with ref',
                'params': {},
                'upload_ids': [png_dto['upload_id']],
            }, headers=hdrs_a)
            assert q_ok.status == 201, await q_ok.text()
            qid = (await q_ok.json())['data']['quote_id']

            j_ok = await client.post('/api/v1/jobs', json={'quote_id': qid}, headers={**hdrs_a, 'Idempotency-Key': str(uuid4())})
            assert j_ok.status == 201, await j_ok.text()
            assert await pool.fetchval('SELECT state FROM owned_uploads WHERE id=$1', UUID(png_dto['upload_id'])) == 'attached'


# ---------------------------------------------------------------------------
# 4-Flow R1-16 / R1-17 Parity over Real Execution Adapters
# ---------------------------------------------------------------------------

@_SKIP_NO_PG
async def test_r117_4_flow_telegram_and_miniapp_parity(funded_env, tmp_path, video):
    pool, cfg, svc, owner = funded_env
    user_101 = await svc.identity(101)
    await svc.accept(user_101)
    await pool.execute(
        """INSERT INTO ledger(id, user_id, mode, event_key, kind, da, dr)
           VALUES($1, $2, 'live', $3, 'payment', 500000, 0)""",
        uuid4(), user_101, f'seed-101-{uuid4()}',
    )

    mp3 = (Path(__file__).resolve().parents[1] / 'assets' / 'demo.mp3').read_bytes()
    png = encoded_image('PNG')
    bot = StudioBot()
    http_posts = {'image': 0, 'video': 0, 'audio': 0, 'music': 0}

    image_model = 'fixture/real-img'
    video_model = ANYMODEL_VIDEO_MODEL
    speech_model = FISH
    music_model = LYRIA

    def anymodel_respond(req):
        path = req.url.path
        if path == '/v1/models/info':
            mid = req.url.params['id']
            if mid == image_model:
                return httpx.Response(200, json={
                    'id': image_model, 'endpoint': '/v1/images/generations', 'params': [],
                    'billing': {'unit': 'image', 'base_tokens': 100, 'coefficient': {'input': 1, 'output': 1}},
                })
            if mid == video_model:
                return httpx.Response(200, json={
                    'id': video_model, 'endpoint': '/v1/videos/generations',
                    'params': ['duration', 'resolution', 'aspect_ratio'],
                    'billing': {'unit': 'second', 'rates': {'480p': 800000}, 'coefficient': {'input': 1, 'output': 1}},
                })
            if mid == speech_model:
                return httpx.Response(200, json={
                    'id': speech_model, 'endpoint': '/v1/audio/speech', 'params': [],
                    'billing': {'unit': 'character', 'base_tokens': 5, 'coefficient': {'input': 1, 'output': 1}},
                })
            return httpx.Response(404)
        if req.method == 'POST' and path == '/v1/images/generations':
            http_posts['image'] += 1
            return httpx.Response(202, json={'id': f"real-img-{http_posts['image']}"})
        if req.method == 'GET' and path.startswith('/v1/images/generations/real-img-'):
            return httpx.Response(200, json={'data': [{'b64_json': b64encode(png).decode()}]})
        if req.method == 'POST' and path == '/v1/videos/generations':
            http_posts['video'] += 1
            return httpx.Response(
                202,
                json={'request_id': f"real-vid-{http_posts['video']}"},
                headers={'x-9router-connection-id': 'real-conn-1'},
            )
        if req.method == 'GET' and path.startswith('/v1/videos/real-vid-') and path.endswith('/content'):
            return httpx.Response(200, content=video, headers={'Content-Type': 'video/mp4'})
        if req.method == 'GET' and path.startswith('/v1/videos/real-vid-'):
            return httpx.Response(200, json={'status': 'done', 'video': {'url': 'https://unused.invalid/clip.mp4'}})
        if req.method == 'POST' and path == '/v1/audio/speech':
            http_posts['audio'] += 1
            return httpx.Response(200, content=mp3, headers={'Content-Type': 'audio/mpeg'})
        raise AssertionError(f'Unexpected AnyModel HTTP request: {req.method} {req.url}')

    def fal_respond(req):
        path = req.url.path
        if req.url.host == 'v3.fal.media':
            return httpx.Response(200, content=mp3, headers={'content-type': 'audio/mpeg'})
        if path == '/v1/models/pricing':
            return httpx.Response(200, json={'prices': [
                {'endpoint_id': music_model, 'currency': 'USD', 'unit': 'generation', 'unit_price': 0.10},
            ]})
        if path == '/v1/models/pricing/estimate':
            return httpx.Response(200, json={'estimate_type': 'unit_price', 'currency': 'USD', 'total_cost': 0.10})
        if req.method == 'POST' and path == f'/{music_model}':
            http_posts['music'] += 1
            return httpx.Response(200, json={'request_id': f"real-fal-{http_posts['music']}"})
        if path.startswith(f'/{music_model}/requests/real-fal-') and path.endswith('/status'):
            return httpx.Response(200, json={'status': 'COMPLETED'})
        if path.startswith(f'/{music_model}/requests/real-fal-'):
            return httpx.Response(200, json={'audio': {'url': 'https://v3.fal.media/files/real-music.mp3'}})
        raise AssertionError(f'Unexpected fal HTTP request: {req.method} {req.url}')

    real_cfg = replace(
        cfg,
        token='fixture',
        access_mode='private',
        generation_enabled=True,
        public_image_models=(f'anymodel:{image_model}',),
        payments_enabled=False,
        admin_ids=(100,),
        admin_password='fixture-password',
        pilot_user_ids=(101,),
        interaction_limit=100,
        anymodel_test_enabled=True,
        anymodel_key='fixture-any',
        anymodel_image_live=True,
        anymodel_video_live=True,
        anymodel_speech_live=True,
        fal_key='fixture-fal',
        fal_music_owner=100,
        fal_music_live=True,
        catalogue_path=str(tmp_path / 'models.json'),
    )

    async with httpx.AsyncClient(transport=httpx.MockTransport(anymodel_respond)) as any_http:
        any_api = AnyModelVideoProvider(real_cfg.anymodel_key, client=any_http)
        fal_api = FalProvider(real_cfg.fal_key, transport=httpx.MockTransport(fal_respond))

        tg = TelegramApp(pool, real_cfg, bot)
        tg.pricing.adapters['anymodel'] = AnyModelPricing(real_cfg.anymodel_key, api=any_api)
        tg.anymodel_images.adapter = any_api
        tg.anymodel_speech = SpeechPilot(pool, real_cfg, api=any_api)
        tg.anymodel_video = AnyModelVideoPilot(pool, real_cfg, api=any_api)
        tg.providers.adapters['fal'] = tg.providers.prices['fal'] = fal_api
        fal_pilot = tg.providers.launches['fal'] = FalMusicPilot(pool, real_cfg, api=fal_api)
        tg.r116_studios = TelegramStudiosUI(tg)
        assert tg.launch.authorize is None

        assert type(tg.providers.launches['anymodel']) is AnyModelExecution
        assert type(tg.providers.launches['fal']) is FalMusicPilot

        now_iso = (datetime.now(timezone.utc) + timedelta(hours=1)).isoformat()
        img_bid = await _seed_model(
            pool, owner, provider='anymodel', model_id=image_model, operation='images.generate',
            category='image', title='Real AnyModel Image',
            schema={'properties': {'n': {'type': 'integer', 'label': 'Шт', 'minimum': 1, 'maximum': 1, 'default': 1}}, 'required': ['n']},
        )
        await _seed_fx_tariff(pool, owner, img_bid, source_unit='anymodel_balance_token', source_currency='anymodel_balance_token', conv_num=1, conv_den=10, basis='image', fx_source='fx', fx_expires_at=now_iso)

        nonpub_img_bid = await _seed_model(
            pool, owner, provider='anymodel', model_id='fixture/non-public-img', operation='images.generate',
            category='image', title='Non-Public Image',
            schema={'properties': {'n': {'type': 'integer', 'label': 'Шт', 'minimum': 1, 'maximum': 1, 'default': 1}}, 'required': ['n']},
        )
        await _seed_fx_tariff(pool, owner, nonpub_img_bid, source_unit='anymodel_balance_token', source_currency='anymodel_balance_token', conv_num=1, conv_den=10, basis='image', fx_source='fx', fx_expires_at=now_iso)
        await _publish_route(pool, owner, 'image', [img_bid, nonpub_img_bid], enabled=True)

        vid_bid = await _seed_model(
            pool, owner, provider='anymodel', model_id=video_model, operation='video',
            category='video', title='Real AnyModel Video',
            schema={
                'properties': {
                    'duration': {'type': 'integer', 'label': 'Сек', 'minimum': 4, 'maximum': 8, 'default': 4},
                    'resolution': {'type': 'enum', 'label': 'Разр', 'values': ['480p'], 'default': '480p'},
                    'aspect_ratio': {'type': 'enum', 'label': 'Формат', 'values': ['16:9'], 'default': '16:9'},
                },
                'required': ['duration', 'resolution', 'aspect_ratio'],
            },
        )
        await _seed_fx_tariff(pool, owner, vid_bid, source_unit='anymodel_balance_token', source_currency='anymodel_balance_token', conv_num=1, conv_den=100000, basis='second', fx_source='fx', fx_expires_at=now_iso)
        await _publish_route(pool, owner, 'video', [vid_bid], enabled=True)

        tts_bid = await _seed_model(
            pool, owner, provider='anymodel', model_id=speech_model, operation='audio.speech',
            category='audio', title='Real AnyModel Speech',
            schema={'properties': {}, 'required': []},
        )
        await _seed_fx_tariff(pool, owner, tts_bid, source_unit='anymodel_balance_token', source_currency='anymodel_balance_token', conv_num=1, conv_den=1, basis='utf16', fx_source='fx', fx_expires_at=now_iso)
        await _publish_route(pool, owner, 'audio', [tts_bid], enabled=True)

        mus_bid = await _seed_model(
            pool, owner, provider='fal', model_id=music_model, operation='audio.generate',
            category='music', title='Real Fal Music',
            schema={'properties': {}, 'required': []},
        )
        await _seed_fx_tariff(pool, owner, mus_bid, source_unit='USD', source_currency='USD', conv_num=1000, conv_den=1, basis='request', fx_source='fx', fx_expires_at=now_iso)
        await _publish_route(pool, owner, 'music', [mus_bid], enabled=True)

        deferred_tasks = []
        ext_app = _build_r117_extension_app(pool, real_cfg, tg)
        main_app = create_app(pool, real_cfg, view=tg, job_scheduler=lambda run: deferred_tasks.append(asyncio.create_task(run())))

        async with (
            TestClient(TestServer(main_app)) as client,
            TestClient(TestServer(ext_app)) as ext_client,
        ):
            from elevenbot.admin_authority import current_capabilities
            async with pool.acquire() as conn:
                assert await current_capabilities(conn, user_101) is None

            hdrs_101 = await _login_user_session(client, 'fixture', 101)
            hdrs_100 = await _login_user_session(client, 'fixture', 100)

            # Verify R1-17 API12 catalogue & API13 model capabilities as ordinary non-admin user 101.
            cat_resp = await ext_client.get('/api/v1/catalogue', headers=hdrs_101)
            assert cat_resp.status == 200
            cat_data = await cat_resp.json()
            assert [s['category'] for s in cat_data['studios']] == ['image', 'video', 'audio', 'music']
            assert cat_data['price_preview_source'] == 'server_quote_only'

            cap_resp = await ext_client.get(f'/api/v1/models/{img_bid}/capabilities', headers=hdrs_101)
            assert cap_resp.status == 200
            cap_data = (await cap_resp.json())['data']
            assert cap_data['binding_id'] == str(img_bid) and cap_data['studio_enabled'] is True

            # Negative authorization checks for non-ADMIN user 101 (with real TaskLaunch.authorize_request):
            # 1) Non-public image model -> DENIED (0 reserve, 0 dispatch).
            q_nonpub = await client.post('/api/v1/quotes', json={
                'binding_id': str(nonpub_img_bid), 'prompt': 'non-public img', 'params': {'n': 1},
            }, headers=hdrs_101)
            if q_nonpub.status == 201:
                np_qid = UUID((await q_nonpub.json())['data']['quote_id'])
                j_nonpub = await client.post('/api/v1/jobs', json={'quote_id': str(np_qid)}, headers={**hdrs_101, 'Idempotency-Key': str(uuid4())})
                assert j_nonpub.status == 409
                assert await pool.fetchval("SELECT count(*) FROM ledger WHERE task_quote_id=$1 AND kind='task_reserve'", np_qid) == 0
                assert await pool.fetchval("SELECT count(*) FROM task_dispatch WHERE quote_id=$1", np_qid) == 0

            # 2) settings.halted=True blocks even the public image model (0 reserve, 0 dispatch).
            await pool.execute('UPDATE settings SET halted=true WHERE id=1')
            try:
                q_halt = await client.post('/api/v1/quotes', json={
                    'binding_id': str(img_bid), 'prompt': 'halted img', 'params': {'n': 1},
                }, headers=hdrs_101)
                assert q_halt.status == 201
                halt_qid = UUID((await q_halt.json())['data']['quote_id'])
                j_halt = await client.post('/api/v1/jobs', json={'quote_id': str(halt_qid)}, headers={**hdrs_101, 'Idempotency-Key': str(uuid4())})
                assert j_halt.status == 409
                assert await pool.fetchval("SELECT count(*) FROM ledger WHERE task_quote_id=$1 AND kind='task_reserve'", halt_qid) == 0
                assert await pool.fetchval("SELECT count(*) FROM task_dispatch WHERE quote_id=$1", halt_qid) == 0
            finally:
                await pool.execute('UPDATE settings SET halted=false WHERE id=1')

            # 3) Admin-scoped pilots (video, audio.speech, music) deny ordinary non-ADMIN user 101 (0 reserve, 0 dispatch).
            for denied_bid, denied_params in (
                (vid_bid, {'duration': 4, 'resolution': '480p', 'aspect_ratio': '16:9'}),
                (tts_bid, {}),
                (mus_bid, {}),
            ):
                q_den = await client.post('/api/v1/quotes', json={
                    'binding_id': str(denied_bid), 'prompt': 'denied pilot', 'params': denied_params,
                }, headers=hdrs_101)
                if q_den.status == 201:
                    den_qid = UUID((await q_den.json())['data']['quote_id'])
                    j_den = await client.post('/api/v1/jobs', json={'quote_id': str(den_qid)}, headers={**hdrs_101, 'Idempotency-Key': str(uuid4())})
                    assert j_den.status == 409
                    assert await pool.fetchval("SELECT count(*) FROM ledger WHERE task_quote_id=$1 AND kind='task_reserve'", den_qid) == 0
                    assert await pool.fetchval("SELECT count(*) FROM task_dispatch WHERE quote_id=$1", den_qid) == 0

            # Parity check:
            # - image runs as ordinary non-ADMIN user 101 (public_image_models)
            # - video & audio.speech run under ADMIN pilot owner 100 (access_mode='private', payments_enabled=False)
            for actor_user, actor_chat, actor_hdrs, category, screen, bid, prompt_text, params, expected_bytes in [
                (user_101, 101, hdrs_101, 'image', 'photo', img_bid, 'parity image prompt', {'n': 1}, png),
                (owner, 100, hdrs_100, 'video', 'video', vid_bid, 'parity video prompt', {'duration': 4, 'resolution': '480p', 'aspect_ratio': '16:9'}, video),
                (owner, 100, hdrs_100, 'audio', 'speech', tts_bid, 'Привет', {}, mp3),
            ]:
                # Telegram quote price
                await tg.r116_studios.open_category(actor_user, actor_chat, screen)
                await tg.r116_studios.select_model(actor_user, actor_chat, category, str(bid))
                await tg.r116_studios.handle_message(actor_user, actor_chat, _msg(prompt_text, chat_id=actor_chat))
                await tg.r116_studios.handle_callback(actor_user, actor_chat, _find_cb(bot, 'Рассчитать стоимость'))
                tg_qid = await pool.fetchval('SELECT active_quote_id FROM r116_studio_drafts WHERE user_id=$1 AND category=$2', actor_user, category)
                tg_price = await pool.fetchval('SELECT retail_units FROM task_price_quotes WHERE id=$1', tg_qid)

                # Mini App HTTP quote -> identical retail_units!
                q_resp = await client.post('/api/v1/quotes', json={
                    'binding_id': str(bid),
                    'prompt': prompt_text,
                    'params': params,
                }, headers=actor_hdrs)
                assert q_resp.status == 201, await q_resp.text()
                q_data = (await q_resp.json())['data']
                assert q_data['retail_units'] == tg_price
                http_qid = UUID(q_data['quote_id'])

                # Confirm via POST /api/v1/jobs (and verify duplicate confirm idempotency!).
                ikey = str(uuid4())
                j1 = await client.post('/api/v1/jobs', json={'quote_id': str(http_qid)}, headers={**actor_hdrs, 'Idempotency-Key': ikey})
                assert j1.status == 201, await j1.text()
                j2 = await client.post('/api/v1/jobs', json={'quote_id': str(http_qid)}, headers={**actor_hdrs, 'Idempotency-Key': ikey})
                assert j2.status == 200
                if deferred_tasks:
                    await asyncio.gather(*deferred_tasks)
                    deferred_tasks.clear()

                if category == 'image':
                    await pool.execute("UPDATE anymodel_image_jobs SET next_at=now() WHERE user_id=$1", actor_user)
                    assert await tg.anymodel_images.poll_one(bot) is True
                    await settle_task_tokens(pool, http_qid)
                elif category == 'video':
                    await pool.execute("UPDATE video_jobs SET next_poll_at=now() WHERE id=$1", http_qid)
                    assert await tg.anymodel_video.poll_one(bot) is True
                    await settle_task_tokens(pool, http_qid)

                assert http_posts[category] == 1
                assert await pool.fetchval("SELECT count(*) FROM ledger WHERE task_quote_id=$1 AND kind='task_capture'", http_qid) == 1

                j_get = await client.get(f'/api/v1/jobs/{http_qid}', headers=actor_hdrs)
                assert j_get.status == 200
                j_dto = (await j_get.json())['data']
                assert j_dto['state'] == 'succeeded' and j_dto['work_id'] is not None
                assert j_dto['charged_cost'] == str(tg_price)

                # Visible in BOTH R1-06 Telegram library AND R1-17 Mini App library!
                tg_work = await svc.library_work(actor_user, category, j_dto['work_id'])
                assert tg_work['price']['amount'] == str(tg_price)

                works_resp = await ext_client.get(f'/api/v1/works?kind={category}&limit=5', headers=actor_hdrs)
                assert works_resp.status == 200
                works_json = await works_resp.json()
                assert [c['title'] for c in works_json['categories']] == ['Фото', 'Видео', 'Озвучка текста', 'Музыка']
                assert any(item['id'] == j_dto['work_id'] for item in works_json['items'])

                dl = await client.get(f"/api/v1/works/{category}/{j_dto['work_id']}", headers=actor_hdrs)
                assert dl.status == 200 and await dl.read() == expected_bytes

            # Music parity check via FalMusicPilot (admin-scoped pilot owner 100 with active admin music session).
            grant_q = await tg.pricing.quote(owner, Request('fal', music_model, 'audio.generate', 'Real Fal Music', 'grant seed', {}))
            assert await fal_pilot.grant(owner, 100, grant_q.id) == 100
            await tg.r116_studios.open_category(owner, 100, 'music')
            await tg.r116_studios.select_model(owner, 100, 'music', str(mus_bid))
            await tg.r116_studios.handle_message(owner, 100, _msg('parity fal music', chat_id=100))
            await tg.r116_studios.handle_callback(owner, 100, _find_cb(bot, 'Рассчитать стоимость'))
            tg_mus_qid = await pool.fetchval("SELECT active_quote_id FROM r116_studio_drafts WHERE user_id=$1 AND category='music'", owner)
            tg_mus_price = await pool.fetchval('SELECT retail_units FROM task_price_quotes WHERE id=$1', tg_mus_qid)

            async with pool.acquire() as mconn:
                row_pid = await mconn.fetchrow('SELECT pid, backend_start FROM pg_stat_activity WHERE pid=pg_backend_pid()')
                await pool.execute(
                    """INSERT INTO miniapp_music_sessions VALUES($1,$2,$3,clock_timestamp()+interval '10 minutes',$4)
                       ON CONFLICT(chat_id) DO UPDATE SET backend_pid=excluded.backend_pid,
                       backend_started_at=excluded.backend_started_at,expires_at=excluded.expires_at,password_tag=excluded.password_tag""",
                    100, row_pid['pid'], row_pid['backend_start'], fal_pilot.password_tag(),
                )
                try:
                    q_mus = await client.post('/api/v1/quotes', json={
                        'binding_id': str(mus_bid),
                        'prompt': 'parity fal music',
                        'params': {},
                    }, headers=hdrs_100)
                    assert q_mus.status == 201, await q_mus.text()
                    q_mus_data = (await q_mus.json())['data']
                    assert q_mus_data['retail_units'] == tg_mus_price
                    mus_qid = UUID(q_mus_data['quote_id'])
                    j_mus = await client.post('/api/v1/jobs', json={'quote_id': str(mus_qid)}, headers={**hdrs_100, 'Idempotency-Key': str(uuid4())})
                    assert j_mus.status == 201, await j_mus.text()
                    for _ in range(3):
                        await pool.execute('UPDATE clodex_music_jobs SET next_at=now() WHERE id=$1', mus_qid)
                        assert await fal_pilot.tick(bot) is True
                    assert http_posts['music'] == 1
                    assert (await svc.library_media(owner, 'music', str(mus_qid)))['data'] == mp3
                finally:
                    await pool.execute('DELETE FROM miniapp_music_sessions WHERE chat_id=$1', 100)


# ---------------------------------------------------------------------------
# Negative, Security, IDOR, Expiry, UnknownOutcome, Cancel & Revocation Tests
# ---------------------------------------------------------------------------

@_SKIP_NO_PG
async def test_r117_negative_idor_expiry_unknown_cancel_and_revoked_session(env, confirmed_credit):
    pool, cfg, svc, owner = env
    user_a = await svc.identity(101)
    await svc.accept(user_a)
    user_b = await svc.identity(102)
    await svc.accept(user_b)
    await confirmed_credit(pool, cfg, user_a, 1000)

    bid = await _seed_model(
        pool, owner,
        provider='fixture', model_id='fixture/sec-img', operation='images.generate',
        category='image', title='Security Model',
        schema={'properties': {}, 'required': []},
    )
    await _seed_fx_tariff(pool, owner, bid, source_cost='25')
    await _publish_route(pool, owner, 'image', [bid], enabled=True)

    test_cfg = replace(
        cfg,
        token='fixture',
        access_mode='private',
        generation_enabled=True,
        public_image_models=('fixture:fixture/sec-img',),
        admin_ids=(100,),
        pilot_user_ids=(101, 102),
    )
    posts = {'count': 0}

    async with httpx.AsyncClient(base_url='https://fixture.invalid', transport=httpx.MockTransport(lambda r: httpx.Response(200, json={}))) as http:
        from test_provider_extensibility import app_with_fixture
        view = app_with_fixture(pool, test_cfg, StudioBot(), http)
        view.pricing.adapters['fixture'].cost = AsyncMock(side_effect=NoProviderPrice)
        assert view.launch.authorize is None

        async def _prep(conn, user, external, quote, update_id):
            return None

        async def _run_uncertain(user, quote, update_id, prepared, on_accepted):
            posts['count'] += 1
            raise UnknownOutcome('network timeout after provider POST')

        view.providers.launches['fixture'].prepare = _prep
        view.providers.launches['fixture'].run = _run_uncertain

        deferred = []
        main_app = create_app(pool, test_cfg, view=view, job_scheduler=lambda run: deferred.append(run))
        ext_app = _build_r117_extension_app(pool, test_cfg, view)

        async with (
            TestClient(TestServer(main_app)) as client,
            TestClient(TestServer(ext_app)) as ext_client,
        ):
            hdrs_a = await _login_user_session(client, 'fixture', 101)
            hdrs_b = await _login_user_session(client, 'fixture', 102)

            # 1. Tampered client price / user_id fields rejected (422).
            for bad_field in ({'price': '0'}, {'total': '0'}, {'total_cost': '1'}, {'user_id': str(user_b)}):
                bad_q = await client.post('/api/v1/quotes', json={
                    'binding_id': str(bid), 'prompt': 'tamper', 'params': {}, **bad_field,
                }, headers=hdrs_a)
                assert bad_q.status == 422

            # 2. Expired quote -> 409 QUOTE_EXPIRED, zero silent repricing, zero reserve.
            q_exp_resp = await client.post('/api/v1/quotes', json={'binding_id': str(bid), 'prompt': 'expire me', 'params': {}}, headers=hdrs_a)
            assert q_exp_resp.status == 201
            q_exp_id = (await q_exp_resp.json())['data']['quote_id']
            await pool.execute("UPDATE task_price_quotes SET expires_at=now() - interval '1 second' WHERE id=$1", UUID(q_exp_id))
            j_exp = await client.post('/api/v1/jobs', json={'quote_id': q_exp_id}, headers={**hdrs_a, 'Idempotency-Key': str(uuid4())})
            assert j_exp.status == 409 and (await j_exp.json())['error']['code'] == 'QUOTE_EXPIRED'
            assert await pool.fetchval("SELECT count(*) FROM ledger WHERE task_quote_id=$1 AND kind='task_reserve'", UUID(q_exp_id)) == 0

            # 3. Queued job -> cancel succeeds (task_release=1); second cancel -> 409 CANCEL_NOT_ALLOWED.
            q_can_resp = await client.post('/api/v1/quotes', json={'binding_id': str(bid), 'prompt': 'cancel queued', 'params': {}}, headers=hdrs_a)
            q_can_id = (await q_can_resp.json())['data']['quote_id']
            j_can = await client.post('/api/v1/jobs', json={'quote_id': q_can_id}, headers={**hdrs_a, 'Idempotency-Key': str(uuid4())})
            assert j_can.status == 201
            assert (await j_can.json())['data']['can_cancel'] is True
            c_ok = await client.post(f'/api/v1/jobs/{q_can_id}/cancel', headers=hdrs_a)
            assert c_ok.status == 200 and (await c_ok.json())['data']['state'] == 'cancelled'
            assert await pool.fetchval("SELECT count(*) FROM ledger WHERE task_quote_id=$1 AND kind='task_release'", UUID(q_can_id)) == 1
            c_dup = await client.post(f'/api/v1/jobs/{q_can_id}/cancel', headers=hdrs_a)
            assert c_dup.status == 409
            deferred.clear()

            # 4. UnknownOutcome -> state='uncertain', reconciliation_required=True, reserve held, ZERO second paid POST, cancel rejected (409).
            q_unc_resp = await client.post('/api/v1/quotes', json={'binding_id': str(bid), 'prompt': 'uncertain test', 'params': {}}, headers=hdrs_a)
            q_unc_id = (await q_unc_resp.json())['data']['quote_id']
            ikey = str(uuid4())
            j_unc1 = await client.post('/api/v1/jobs', json={'quote_id': q_unc_id}, headers={**hdrs_a, 'Idempotency-Key': ikey})
            j_unc2 = await client.post('/api/v1/jobs', json={'quote_id': q_unc_id}, headers={**hdrs_a, 'Idempotency-Key': ikey})
            assert j_unc1.status == 201 and j_unc2.status == 200
            for fn in list(deferred):
                deferred.remove(fn)
                try:
                    await fn()
                except UnknownOutcome:
                    pass
            assert posts['count'] == 1
            assert await pool.fetchval("SELECT count(*) FROM ledger WHERE task_quote_id=$1 AND kind='task_reserve'", UUID(q_unc_id)) == 1
            assert await pool.fetchval("SELECT count(*) FROM ledger WHERE task_quote_id=$1 AND kind='task_capture'", UUID(q_unc_id)) == 0
            st_unc = await client.get(f'/api/v1/jobs/{q_unc_id}', headers=hdrs_a)
            st_unc_dto = (await st_unc.json())['data']
            assert st_unc_dto['state'] == 'uncertain' and st_unc_dto['reconciliation_required'] is True and st_unc_dto['can_cancel'] is False
            assert (await client.post(f'/api/v1/jobs/{q_unc_id}/cancel', headers=hdrs_a)).status == 409

            # 5. Foreign user B gets identical 404 on quote, job, cancel, and work endpoints as nonexistent UUID.
            ghost = str(uuid4())
            for req_fn in (
                lambda tid: ext_client.get(f'/api/v1/quotes/{tid}', headers=hdrs_b),
                lambda tid: ext_client.post(f'/api/v1/quotes/{tid}/cancel', headers=hdrs_b),
                lambda tid: client.get(f'/api/v1/jobs/{tid}', headers=hdrs_b),
                lambda tid: client.post(f'/api/v1/jobs/{tid}/cancel', headers=hdrs_b),
                lambda tid: client.get(f'/api/v1/works/image/{tid}', headers=hdrs_b),
                lambda tid: client.get(f'/api/v1/works/image/{tid}/metadata', headers=hdrs_b),
            ):
                r_foreign = await req_fn(q_unc_id)
                r_ghost = await req_fn(ghost)
                assert r_foreign.status == 404 and r_ghost.status == 404

            # 6. Revoked session returns 401 and blocks confirm.
            q_rev_resp = await client.post('/api/v1/quotes', json={'binding_id': str(bid), 'prompt': 'after revoke', 'params': {}}, headers=hdrs_a)
            q_rev_id = (await q_rev_resp.json())['data']['quote_id']
            await pool.execute('UPDATE miniapp_sessions SET revoked=true WHERE user_id=$1', user_a)
            assert (await client.post('/api/v1/jobs', json={'quote_id': q_rev_id}, headers={**hdrs_a, 'Idempotency-Key': str(uuid4())})).status == 401
            assert (await ext_client.get(f'/api/v1/models/{bid}/capabilities', headers=hdrs_a)).status == 401


# ---------------------------------------------------------------------------
# DW03-A02: Atomic Single-Transaction Command Receipt, Rollback & Recovery
# ---------------------------------------------------------------------------

@_SKIP_NO_PG
async def test_r117_dw03_a02_atomic_command_receipt_and_replay(funded_env, monkeypatch, tmp_path):
    import asyncpg

    pool, cfg, svc, owner = funded_env
    user_a = await svc.identity(101)
    await svc.accept(user_a)
    user_b = await svc.identity(102)
    await svc.accept(user_b)
    await pool.execute(
        """INSERT INTO ledger(id, user_id, mode, event_key, kind, da, dr)
           VALUES($1, $2, 'live', $3, 'payment', 5000, 0)""",
        uuid4(), user_a, f'seed-a02-{uuid4()}',
    )

    schema = {
        'properties': {
            'ref_img': {
                'type': 'files', 'label': 'Референс',
                'allowed_mime': ['image/png'], 'max_size_bytes': 1024 * 1024,
                'min_count': 0, 'max_count': 1,
            },
        },
        'required': [],
    }
    bid = await _seed_model(
        pool, owner, provider='fixture', model_id='fixture/a02-img',
        operation='images.generate', category='image', title='Atomic Model', schema=schema,
    )
    await _seed_fx_tariff(pool, owner, bid, source_cost='20')
    await _publish_route(pool, owner, 'image', [bid], enabled=True)

    mus_bid = await _seed_model(
        pool, owner, provider='fal', model_id=LYRIA,
        operation='audio.generate', category='music', title='Atomic Music',
        schema={'properties': {}, 'required': []},
    )
    now_iso = (datetime.now(timezone.utc) + timedelta(hours=1)).isoformat()
    await _seed_fx_tariff(pool, owner, mus_bid, source_unit='USD', source_currency='USD', conv_num=1000, conv_den=1, fx_source='fx', fx_expires_at=now_iso)
    await _publish_route(pool, owner, 'music', [mus_bid], enabled=True)

    def fal_ok(req):
        if req.url.path == '/v1/models/pricing':
            return httpx.Response(200, json={'prices': [{'endpoint_id': LYRIA, 'currency': 'USD', 'unit': 'generation', 'unit_price': 0.10}]})
        if req.url.path == '/v1/models/pricing/estimate':
            return httpx.Response(200, json={'estimate_type': 'unit_price', 'currency': 'USD', 'total_cost': 0.10})
        return httpx.Response(200, json={})

    test_cfg = replace(
        cfg,
        token='fixture',
        access_mode='private',
        generation_enabled=True,
        public_image_models=('fixture:fixture/a02-img',),
        payments_enabled=False,
        admin_ids=(100,),
        admin_password='fixture-password',
        pilot_user_ids=(101, 102),
        fal_key='fixture-fal',
        fal_music_owner=100,
        fal_music_live=True,
        catalogue_path=str(tmp_path / 'models.json'),
    )
    enqueue_calls = []
    fail_enqueue = {'flag': False}

    def scheduler(run):
        if fail_enqueue['flag']:
            raise asyncpg.PostgresError('simulated post-commit enqueue failure')
        enqueue_calls.append(run)

    async with httpx.AsyncClient(base_url='https://fixture.invalid', transport=httpx.MockTransport(lambda r: httpx.Response(200, json={}))) as http:
        from test_provider_extensibility import app_with_fixture
        view = app_with_fixture(pool, test_cfg, StudioBot(), http)
        view.pricing.adapters['fixture'].cost = AsyncMock(side_effect=NoProviderPrice)
        fal_api = FalProvider(test_cfg.fal_key, transport=httpx.MockTransport(fal_ok))
        view.providers.adapters['fal'] = view.providers.prices['fal'] = fal_api
        fal_pilot = view.providers.launches['fal'] = FalMusicPilot(pool, test_cfg, api=fal_api)
        assert view.launch.authorize is None

        async def _prep(conn, user, external, quote, update_id):
            return None

        async def _run_noop(user, quote, update_id, prepared, on_accepted):
            return uuid4()

        view.providers.launches['fixture'].prepare = _prep
        view.providers.launches['fixture'].run = _run_noop

        main_app = create_app(pool, test_cfg, view=view, job_scheduler=scheduler)
        async with TestClient(TestServer(main_app)) as client:
            hdrs_a = await _login_user_session(client, 'fixture', 101)
            hdrs_b = await _login_user_session(client, 'fixture', 102)

            form = aiohttp.FormData()
            form.add_field('purpose', 'generation')
            form.add_field('file', PNG_BYTES, filename='a02.png', content_type='image/png')
            up_resp = await client.post('/api/v1/uploads', data=form, headers=hdrs_a)
            assert up_resp.status == 201
            up_id = UUID((await up_resp.json())['data']['upload_id'])

            q1_resp = await client.post('/api/v1/quotes', json={
                'binding_id': str(bid), 'prompt': 'atomic 1', 'params': {}, 'upload_ids': [str(up_id)],
            }, headers=hdrs_a)
            assert q1_resp.status == 201
            q1_id = UUID((await q1_resp.json())['data']['quote_id'])
            bal_before = await pool.fetchval("SELECT available FROM wallets WHERE user_id=$1 AND mode='live'", user_a)

            # 1) Fault inside on_prepare AFTER reserve_task_tokens -> rolls back quote, dispatch, reserve, upload state!
            orig_record = r117_studios._record_http_command_and_attach

            async def failing_record(conn, user, key, qid, corr, upload_uuids, *, is_r1=False):
                assert await conn.fetchval("SELECT count(*) FROM ledger WHERE task_quote_id=$1 AND kind='task_reserve'", qid) == 1
                raise asyncpg.PostgresError('simulated receipt DB failure')

            monkeypatch.setattr(r117_studios, '_record_http_command_and_attach', failing_record)
            r_fail = await client.post('/api/v1/jobs', json={'quote_id': str(q1_id)}, headers={**hdrs_a, 'Idempotency-Key': str(uuid4())})
            assert r_fail.status == 503
            assert await pool.fetchval('SELECT state FROM task_price_quotes WHERE id=$1', q1_id) == 'pending'
            assert await pool.fetchval('SELECT count(*) FROM task_dispatch WHERE quote_id=$1', q1_id) == 0
            assert await pool.fetchval("SELECT count(*) FROM ledger WHERE task_quote_id=$1 AND kind='task_reserve'", q1_id) == 0
            assert await pool.fetchval('SELECT count(*) FROM http_image_commands WHERE quote_id=$1', q1_id) == 0
            assert await pool.fetchval('SELECT state FROM owned_uploads WHERE id=$1', up_id) == 'staged'
            assert await pool.fetchval("SELECT available FROM wallets WHERE user_id=$1 AND mode='live'", user_a) == bal_before

            # 2) Normal atomic confirm -> all rows committed together; same-key replay -> 200; different-quote -> 409.
            monkeypatch.setattr(r117_studios, '_record_http_command_and_attach', orig_record)
            ikey_1 = str(uuid4())
            r_ok = await client.post('/api/v1/jobs', json={'quote_id': str(q1_id)}, headers={**hdrs_a, 'Idempotency-Key': ikey_1})
            assert r_ok.status == 201
            assert len(enqueue_calls) == 1
            assert await pool.fetchval('SELECT state FROM task_price_quotes WHERE id=$1', q1_id) == 'accepted'
            assert await pool.fetchval('SELECT count(*) FROM task_dispatch WHERE quote_id=$1', q1_id) == 1
            assert await pool.fetchval("SELECT count(*) FROM ledger WHERE task_quote_id=$1 AND kind='task_reserve'", q1_id) == 1
            assert await pool.fetchval('SELECT count(*) FROM http_image_commands WHERE quote_id=$1', q1_id) == 1
            assert await pool.fetchval('SELECT state FROM owned_uploads WHERE id=$1', up_id) == 'attached'

            r_rep = await client.post('/api/v1/jobs', json={'quote_id': str(q1_id)}, headers={**hdrs_a, 'Idempotency-Key': ikey_1})
            assert r_rep.status == 200
            assert len(enqueue_calls) == 1
            assert await pool.fetchval("SELECT count(*) FROM ledger WHERE task_quote_id=$1 AND kind='task_reserve'", q1_id) == 1

            q2_resp = await client.post('/api/v1/quotes', json={'binding_id': str(bid), 'prompt': 'atomic 2', 'params': {}}, headers=hdrs_a)
            assert q2_resp.status == 201
            q2_id = UUID((await q2_resp.json())['data']['quote_id'])
            r_conf = await client.post('/api/v1/jobs', json={'quote_id': str(q2_id)}, headers={**hdrs_a, 'Idempotency-Key': ikey_1})
            assert r_conf.status == 409 and (await r_conf.json())['error']['code'] == 'IDEMPOTENCY_CONFLICT'
            assert await pool.fetchval('SELECT state FROM task_price_quotes WHERE id=$1', q2_id) == 'pending'

            # 3) Post-commit enqueue failure -> pre-dispatch settle/release; same-key replay returns truthful failed job without 2nd reserve/dispatch!
            ikey_2 = str(uuid4())
            fail_enqueue['flag'] = True
            r_post_fail = await client.post('/api/v1/jobs', json={'quote_id': str(q2_id)}, headers={**hdrs_a, 'Idempotency-Key': ikey_2})
            assert r_post_fail.status == 503
            assert (await r_post_fail.json())['error']['code'] == 'DISPATCH_UNAVAILABLE'
            assert await pool.fetchval('SELECT state FROM task_price_quotes WHERE id=$1', q2_id) == 'accepted'
            assert await pool.fetchval('SELECT state FROM task_dispatch WHERE quote_id=$1', q2_id) == 'interrupted'
            assert await pool.fetchval('SELECT count(*) FROM http_image_commands WHERE quote_id=$1', q2_id) == 1
            assert await pool.fetchval("SELECT count(*) FROM ledger WHERE task_quote_id=$1 AND kind='task_reserve'", q2_id) == 1
            assert await pool.fetchval("SELECT count(*) FROM ledger WHERE task_quote_id=$1 AND kind='task_release'", q2_id) == 1
            assert await pool.fetchval("SELECT coalesce(sum(dr), 0) FROM ledger WHERE task_quote_id=$1", q2_id) == 0
            assert await pool.fetchval("SELECT reserved FROM wallets WHERE user_id=$1 AND mode='live'", user_a) == 20  # only unsettled q1 reserve remains
            assert await pool.fetchval("SELECT available FROM wallets WHERE user_id=$1 AND mode='live'", user_a) == bal_before - 20

            fail_enqueue['flag'] = False
            r_recover = await client.post('/api/v1/jobs', json={'quote_id': str(q2_id)}, headers={**hdrs_a, 'Idempotency-Key': ikey_2})
            assert r_recover.status == 200
            rec_dto = (await r_recover.json())['data']
            assert rec_dto['id'] == str(q2_id)
            assert rec_dto['state'] == 'failed'
            assert rec_dto['can_cancel'] is False
            assert rec_dto['refunded_cost'] == '20'
            assert len(enqueue_calls) == 1  # zero second dispatch!
            assert await pool.fetchval("SELECT count(*) FROM ledger WHERE task_quote_id=$1 AND kind='task_reserve'", q2_id) == 1
            assert await pool.fetchval("SELECT count(*) FROM ledger WHERE task_quote_id=$1 AND kind='task_release'", q2_id) == 1
            assert await pool.fetchval("SELECT count(*) FROM ledger WHERE task_quote_id=$1 AND kind='task_capture'", q2_id) == 0
            assert (await client.get(f'/api/v1/jobs/{q2_id}', headers=hdrs_b)).status == 404
            rep_a02 = await svc.reconciliation_report()
            assert rep_a02['wallet_mismatches'] == 0
            assert rep_a02['funding_mismatches'] == 0
            assert rep_a02['referral_obligation_mismatches'] == 0
            assert rep_a02['r118_referral_v2_mismatches'] == 0

            # 4) MusicPilot atomic receipt rollback on on_prepare error.
            grant_q = await view.pricing.quote(owner, Request('fal', LYRIA, 'audio.generate', 'Atomic Music', 'grant', {}))
            assert await fal_pilot.grant(owner, 100, grant_q.id) == 100
            hdrs_100 = await _login_user_session(client, 'fixture', 100)
            async with pool.acquire() as mconn:
                row_pid = await mconn.fetchrow('SELECT pid, backend_start FROM pg_stat_activity WHERE pid=pg_backend_pid()')
                await pool.execute(
                    """INSERT INTO miniapp_music_sessions VALUES($1,$2,$3,clock_timestamp()+interval '10 minutes',$4)
                       ON CONFLICT(chat_id) DO UPDATE SET backend_pid=excluded.backend_pid,
                       backend_started_at=excluded.backend_started_at,expires_at=excluded.expires_at,password_tag=excluded.password_tag""",
                    100, row_pid['pid'], row_pid['backend_start'], fal_pilot.password_tag(),
                )
                try:
                    qm = await client.post('/api/v1/quotes', json={'binding_id': str(mus_bid), 'prompt': 'music rollback', 'params': {}}, headers=hdrs_100)
                    qm_id = UUID((await qm.json())['data']['quote_id'])

                    async def failing_music_record(conn, user, key, qid, corr, upload_uuids, *, is_r1=False):
                        assert await conn.fetchval("SELECT count(*) FROM clodex_music_ledger WHERE quote_id=$1 AND kind='reserve'", qid) == 1
                        assert await conn.fetchval('SELECT count(*) FROM clodex_music_jobs WHERE id=$1', qid) == 1
                        raise asyncpg.PostgresError('simulated music receipt DB failure')

                    monkeypatch.setattr(r117_studios, '_record_http_command_and_attach', failing_music_record)
                    rm_fail = await client.post('/api/v1/jobs', json={'quote_id': str(qm_id)}, headers={**hdrs_100, 'Idempotency-Key': str(uuid4())})
                    assert rm_fail.status == 503
                    assert await pool.fetchval('SELECT state FROM task_price_quotes WHERE id=$1', qm_id) == 'pending'
                    assert await pool.fetchval('SELECT count(*) FROM clodex_music_jobs WHERE id=$1', qm_id) == 0
                    assert await pool.fetchval("SELECT count(*) FROM clodex_music_ledger WHERE quote_id=$1 AND kind='reserve'", qm_id) == 0
                    assert await pool.fetchval('SELECT count(*) FROM http_image_commands WHERE quote_id=$1', qm_id) == 0
                finally:
                    await pool.execute('DELETE FROM miniapp_music_sessions WHERE chat_id=$1', 100)


# ---------------------------------------------------------------------------
# DW03-A03: Truthful Job Projection Unavailable (503 JOB_PROJECTION_UNAVAILABLE)
# ---------------------------------------------------------------------------

@_SKIP_NO_PG
async def test_r117_dw03_a03_truthful_job_projection_unavailable(funded_env, monkeypatch):
    import asyncpg

    pool, cfg, svc, owner = funded_env
    user_a = await svc.identity(101)
    await svc.accept(user_a)
    await pool.execute(
        """INSERT INTO ledger(id, user_id, mode, event_key, kind, da, dr)
           VALUES($1, $2, 'live', $3, 'payment', 2000, 0)""",
        uuid4(), user_a, f'seed-a03-{uuid4()}',
    )

    bid = await _seed_model(
        pool, owner, provider='fixture', model_id='fixture/a03-img',
        operation='images.generate', category='image', title='Truthful Projection',
        schema={'properties': {}, 'required': []},
    )
    await _seed_fx_tariff(pool, owner, bid, source_cost='15')
    await _publish_route(pool, owner, 'image', [bid], enabled=True)

    test_cfg = replace(
        cfg, token='fixture', access_mode='private',
        generation_enabled=True, public_image_models=('fixture:fixture/a03-img',),
        admin_ids=(100,), pilot_user_ids=(101,),
    )
    deferred = []

    async with httpx.AsyncClient(base_url='https://fixture.invalid', transport=httpx.MockTransport(lambda r: httpx.Response(200, json={}))) as http:
        from test_provider_extensibility import app_with_fixture
        view = app_with_fixture(pool, test_cfg, StudioBot(), http)
        view.pricing.adapters['fixture'].cost = AsyncMock(side_effect=NoProviderPrice)
        view.providers.launches['fixture'].prepare = lambda *a, **kw: asyncio.sleep(0)
        view.providers.launches['fixture'].run = lambda *a, **kw: asyncio.sleep(0, result=uuid4())
        assert view.launch.authorize is None

        main_app = create_app(pool, test_cfg, view=view, job_scheduler=lambda run: deferred.append(run))
        async with TestClient(TestServer(main_app)) as client:
            hdrs_a = await _login_user_session(client, 'fixture', 101)
            q_resp = await client.post('/api/v1/quotes', json={'binding_id': str(bid), 'prompt': 'proj test', 'params': {}}, headers=hdrs_a)
            assert q_resp.status == 201
            qid = UUID((await q_resp.json())['data']['quote_id'])
            ikey = str(uuid4())

            orig_list = r117_studios.list_studio_jobs
            monkeypatch.setattr(r117_studios, 'list_studio_jobs', AsyncMock(return_value=[]))
            r_unavail = await client.post('/api/v1/jobs', json={'quote_id': str(qid)}, headers={**hdrs_a, 'Idempotency-Key': ikey})
            assert r_unavail.status == 503
            err_body = await r_unavail.json()
            assert err_body['error']['code'] == 'JOB_PROJECTION_UNAVAILABLE'
            assert await pool.fetchval('SELECT state FROM task_price_quotes WHERE id=$1', qid) == 'accepted'
            assert await pool.fetchval("SELECT count(*) FROM ledger WHERE task_quote_id=$1 AND kind='task_reserve'", qid) == 1
            assert await pool.fetchval('SELECT count(*) FROM http_image_commands WHERE quote_id=$1', qid) == 1

            # Also verify PostgresError projection failure returns 503 JOB_PROJECTION_UNAVAILABLE.
            monkeypatch.setattr(r117_studios, 'list_studio_jobs', AsyncMock(side_effect=asyncpg.PostgresError('read down')))
            r_err = await client.post('/api/v1/jobs', json={'quote_id': str(qid)}, headers={**hdrs_a, 'Idempotency-Key': ikey})
            assert r_err.status == 503 and (await r_err.json())['error']['code'] == 'JOB_PROJECTION_UNAVAILABLE'

            # Once projection recovers, same-key replay returns the real durable job (no 2nd reserve/dispatch).
            monkeypatch.setattr(r117_studios, 'list_studio_jobs', orig_list)
            r_ok = await client.post('/api/v1/jobs', json={'quote_id': str(qid)}, headers={**hdrs_a, 'Idempotency-Key': ikey})
            assert r_ok.status == 200
            dto = (await r_ok.json())['data']
            assert dto['id'] == str(qid) and dto['state'] == 'queued' and dto['can_cancel'] is True
            assert len(deferred) == 1
            assert await pool.fetchval("SELECT count(*) FROM ledger WHERE task_quote_id=$1 AND kind='task_reserve'", qid) == 1

            # Cancel projection unavailability also returns 503 JOB_PROJECTION_UNAVAILABLE (never fake success).
            monkeypatch.setattr(r117_studios, 'list_studio_jobs', AsyncMock(return_value=[]))
            r_can_unavail = await client.post(f'/api/v1/jobs/{qid}/cancel', headers=hdrs_a)
            assert r_can_unavail.status == 503 and (await r_can_unavail.json())['error']['code'] == 'JOB_PROJECTION_UNAVAILABLE'
            assert await pool.fetchval("SELECT count(*) FROM ledger WHERE task_quote_id=$1 AND kind='task_release'", qid) == 1


# ---------------------------------------------------------------------------
# DW03-A02-R2: Post-commit enqueue failure, started-dispatch race & UnknownOutcome
# ---------------------------------------------------------------------------

@_SKIP_NO_PG
async def test_r117_dw03_a02_r2_post_commit_enqueue_failure_race_and_unknown_outcome(funded_env, monkeypatch):
    pool, cfg, svc, owner = funded_env
    user_a = await svc.identity(101)
    await svc.accept(user_a)
    user_b = await svc.identity(102)
    await svc.accept(user_b)

    pay_order = uuid4()
    await pool.execute(
        """INSERT INTO payments(id, user_id, amount, credits, currency, tariff, status)
           VALUES($1, $2, 100, 2000, 'XTR', 'fixture', 'pending')""",
        pay_order, user_a,
    )
    assert await Service(pool, replace(cfg, mode='clodex')).payment(user_a, pay_order, 100, 'XTR', f'r2-{uuid4()}')

    bid = await _seed_model(
        pool, owner, provider='fixture', model_id='fixture/a02-r2-img',
        operation='images.generate', category='image', title='A02-R2 Model',
        schema={'properties': {}, 'required': []},
    )
    await _seed_fx_tariff(pool, owner, bid, source_cost='20')
    await _publish_route(pool, owner, 'image', [bid], enabled=True)

    test_cfg = replace(
        cfg,
        token='fixture',
        access_mode='private',
        generation_enabled=True,
        public_image_models=('fixture:fixture/a02-r2-img',),
        admin_ids=(100,),
        pilot_user_ids=(101, 102),
    )

    provider_posts = 0
    enqueue_attempts = 0
    run_calls = 0
    sched_mode = {'kind': 'raise_err'}

    def transport_handler(request):
        nonlocal provider_posts
        if request.method == 'POST':
            provider_posts += 1
        return httpx.Response(200, json={})

    def scheduler(run):
        nonlocal enqueue_attempts
        enqueue_attempts += 1
        if sched_mode['kind'] == 'unknown_outcome':
            raise UnknownOutcome('PROVIDER_TRANSPORT')
        if sched_mode['kind'] == 'raise_err':
            raise RuntimeError('simulated enqueue outage')
        raise AssertionError(f"Unexpected sched_mode: {sched_mode['kind']}")

    async with httpx.AsyncClient(base_url='https://fixture.invalid', transport=httpx.MockTransport(transport_handler)) as http:
        from test_provider_extensibility import app_with_fixture
        view = app_with_fixture(pool, test_cfg, StudioBot(), http)
        view.pricing.adapters['fixture'].cost = AsyncMock(side_effect=NoProviderPrice)
        view.providers.launches['fixture'].prepare = lambda *a, **kw: asyncio.sleep(0)

        async def _run_track(*a, **kw):
            nonlocal run_calls
            run_calls += 1
            return uuid4()

        view.providers.launches['fixture'].run = _run_track
        assert view.launch.authorize is None

        main_app = create_app(pool, test_cfg, view=view, job_scheduler=scheduler)
        async with TestClient(TestServer(main_app)) as client:
            hdrs_a = await _login_user_session(client, 'fixture', 101)
            hdrs_b = await _login_user_session(client, 'fixture', 102)
            bal_start = await pool.fetchval("SELECT available FROM wallets WHERE user_id=$1 AND mode='live'", user_a)
            assert bal_start == 2000

            # 1) Deterministic pre-dispatch enqueue failure -> 503 DISPATCH_UNAVAILABLE, state='interrupted', reserve released cleanly.
            q1_resp = await client.post('/api/v1/quotes', json={'binding_id': str(bid), 'prompt': 'pre-dispatch fail', 'params': {}}, headers=hdrs_a)
            assert q1_resp.status == 201
            q1_id = UUID((await q1_resp.json())['data']['quote_id'])
            ikey_1 = str(uuid4())
            sched_mode['kind'] = 'raise_err'

            r1_fail = await client.post('/api/v1/jobs', json={'quote_id': str(q1_id)}, headers={**hdrs_a, 'Idempotency-Key': ikey_1})
            assert r1_fail.status == 503
            assert (await r1_fail.json())['error']['code'] == 'DISPATCH_UNAVAILABLE'
            assert enqueue_attempts == 1
            assert run_calls == 0
            assert provider_posts == 0
            assert await pool.fetchval('SELECT state FROM task_price_quotes WHERE id=$1', q1_id) == 'accepted'
            assert await pool.fetchval('SELECT state FROM task_dispatch WHERE quote_id=$1', q1_id) == 'interrupted'
            assert await pool.fetchval('SELECT count(*) FROM http_image_commands WHERE quote_id=$1', q1_id) == 1
            assert await pool.fetchval("SELECT count(*) FROM ledger WHERE task_quote_id=$1 AND kind='task_reserve'", q1_id) == 1
            assert await pool.fetchval("SELECT count(*) FROM ledger WHERE task_quote_id=$1 AND kind='task_release'", q1_id) == 1
            assert await pool.fetchval("SELECT count(*) FROM ledger WHERE task_quote_id=$1 AND kind='task_capture'", q1_id) == 0
            assert await pool.fetchval("SELECT available FROM wallets WHERE user_id=$1 AND mode='live'", user_a) == bal_start
            assert await pool.fetchval("SELECT reserved FROM wallets WHERE user_id=$1 AND mode='live'", user_a) == 0

            # Same-key replay after pre-dispatch failure: returns 200 failed job with zero 2nd reserve/enqueue.
            r1_rep = await client.post('/api/v1/jobs', json={'quote_id': str(q1_id)}, headers={**hdrs_a, 'Idempotency-Key': ikey_1})
            assert r1_rep.status == 200
            dto1 = (await r1_rep.json())['data']
            assert dto1['id'] == str(q1_id) and dto1['state'] == 'failed' and dto1['can_cancel'] is False
            assert dto1['reconciliation_required'] is False and dto1['refunded_cost'] == '20' and dto1['charged_cost'] == '0'
            assert enqueue_attempts == 1
            assert (await client.post(f'/api/v1/jobs/{q1_id}/cancel', headers=hdrs_a)).status == 409

            # 2) Race with already-started dispatch/provider row -> must NOT downgrade to interrupted or release reserve!
            q2_resp = await client.post('/api/v1/quotes', json={'binding_id': str(bid), 'prompt': 'started race', 'params': {}}, headers=hdrs_a)
            assert q2_resp.status == 201
            q2_id = UUID((await q2_resp.json())['data']['quote_id'])
            ikey_2 = str(uuid4())

            orig_finalize = r117_studios._finalize_failed_enqueue
            race_active = {'flag': True}

            async def race_finalize(p, u, qid, *, unknown_outcome=False):
                if race_active['flag']:
                    uid = await p.fetchval('SELECT update_id FROM task_price_quotes WHERE id=$1', qid)
                    await p.execute("UPDATE task_dispatch SET state='dispatching' WHERE quote_id=$1", qid)
                    await p.execute(
                        """INSERT INTO anymodel_image_jobs(update_id, user_id, prompt, provider_id, status, next_at, model_id)
                           VALUES($1, $2, 'started race', 'prov-race-a02-r2', 'pending', clock_timestamp(), 'fixture/a02-r2-img')""",
                        uid, u,
                    )
                return await orig_finalize(p, u, qid, unknown_outcome=unknown_outcome)

            monkeypatch.setattr(r117_studios, '_finalize_failed_enqueue', race_finalize)
            r2_fail = await client.post('/api/v1/jobs', json={'quote_id': str(q2_id)}, headers={**hdrs_a, 'Idempotency-Key': ikey_2})
            assert r2_fail.status == 503
            assert (await r2_fail.json())['error']['code'] == 'DISPATCH_UNCERTAIN'
            assert enqueue_attempts == 2
            assert await pool.fetchval('SELECT state FROM task_dispatch WHERE quote_id=$1', q2_id) == 'dispatching'
            assert await pool.fetchval("SELECT count(*) FROM ledger WHERE task_quote_id=$1 AND kind='task_reserve'", q2_id) == 1
            assert await pool.fetchval("SELECT count(*) FROM ledger WHERE task_quote_id=$1 AND kind='task_release'", q2_id) == 0
            assert await pool.fetchval("SELECT reserved FROM wallets WHERE user_id=$1 AND mode='live'", user_a) == 20
            assert await pool.fetchval("SELECT available FROM wallets WHERE user_id=$1 AND mode='live'", user_a) == bal_start - 20

            race_active['flag'] = False
            monkeypatch.setattr(r117_studios, '_finalize_failed_enqueue', orig_finalize)

            r2_rep = await client.post('/api/v1/jobs', json={'quote_id': str(q2_id)}, headers={**hdrs_a, 'Idempotency-Key': ikey_2})
            assert r2_rep.status == 200
            dto2 = (await r2_rep.json())['data']
            assert dto2['id'] == str(q2_id) and dto2['state'] == 'dispatching' and dto2['can_cancel'] is False
            assert dto2['refunded_cost'] == '0'
            assert enqueue_attempts == 2
            assert (await client.post(f'/api/v1/jobs/{q2_id}/cancel', headers=hdrs_a)).status == 409

            # 3) UnknownOutcome raised by enqueue -> fail closed to uncertain, reserve held, reconciliation_required=True!
            q3_resp = await client.post('/api/v1/quotes', json={'binding_id': str(bid), 'prompt': 'unknown outcome', 'params': {}}, headers=hdrs_a)
            assert q3_resp.status == 201
            q3_id = UUID((await q3_resp.json())['data']['quote_id'])
            ikey_3 = str(uuid4())
            sched_mode['kind'] = 'unknown_outcome'

            r3_fail = await client.post('/api/v1/jobs', json={'quote_id': str(q3_id)}, headers={**hdrs_a, 'Idempotency-Key': ikey_3})
            assert r3_fail.status == 503
            assert (await r3_fail.json())['error']['code'] == 'DISPATCH_UNCERTAIN'
            assert enqueue_attempts == 3
            assert await pool.fetchval('SELECT state FROM task_dispatch WHERE quote_id=$1', q3_id) == 'uncertain'
            assert await pool.fetchval("SELECT count(*) FROM ledger WHERE task_quote_id=$1 AND kind='task_reserve'", q3_id) == 1
            assert await pool.fetchval("SELECT count(*) FROM ledger WHERE task_quote_id=$1 AND kind='task_release'", q3_id) == 0
            assert await pool.fetchval("SELECT reserved FROM wallets WHERE user_id=$1 AND mode='live'", user_a) == 40
            assert await pool.fetchval("SELECT available FROM wallets WHERE user_id=$1 AND mode='live'", user_a) == bal_start - 40

            r3_rep = await client.post('/api/v1/jobs', json={'quote_id': str(q3_id)}, headers={**hdrs_a, 'Idempotency-Key': ikey_3})
            assert r3_rep.status == 200
            dto3 = (await r3_rep.json())['data']
            assert dto3['id'] == str(q3_id) and dto3['state'] == 'uncertain'
            assert dto3['reconciliation_required'] is True and dto3['can_cancel'] is False and dto3['refunded_cost'] == '0'
            assert enqueue_attempts == 3
            assert (await client.post(f'/api/v1/jobs/{q3_id}/cancel', headers=hdrs_a)).status == 409
            assert (await client.get(f'/api/v1/jobs/{q3_id}', headers=hdrs_b)).status == 404
            assert provider_posts == 0

            rep = await svc.reconciliation_report()
            assert rep['wallet_mismatches'] == 0
            assert rep['funding_mismatches'] == 0
            assert rep['referral_obligation_mismatches'] == 0
            assert rep['r118_referral_v2_mismatches'] == 0
