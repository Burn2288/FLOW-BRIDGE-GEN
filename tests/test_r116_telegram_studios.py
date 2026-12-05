"""R1-16 (R1-16.01..05, AC16) synthetic Telegram 4-studio UI & disposable-PG E2E tests."""
from __future__ import annotations

import asyncio
from contextlib import nullcontext
from datetime import datetime, timedelta, timezone
from decimal import Decimal
import json
import os
from types import SimpleNamespace
from unittest.mock import AsyncMock
from uuid import UUID, uuid4

import asyncpg
import httpx
import pytest

from elevenbot.aggregate import ProviderRegistry
from elevenbot.core import Rejected
from elevenbot.pricing import BOT_UNIT, NoProviderPrice, Request
from elevenbot.providers import UnknownOutcome
from elevenbot.r114_routing import (
    preview_capabilities,
    preview_route,
    publish_capabilities,
    publish_route,
    save_capability_draft,
    save_route_draft,
)
from elevenbot.r115_pricing import UNKNOWN_PRICE_TEXT, preview_tariff, publish_tariff, save_tariff_draft
from elevenbot.r116_studios import (
    EMPTY_MODELS_TEXT,
    EXPIRED_QUOTE_TEXT,
    INSUFFICIENT_FUNDS_TEXT,
    LOCALIZED_STATES,
    NOT_FOUND_TEXT,
    STALE_HANDLE_TEXT,
    STUDIO_DISABLED_TEXT,
    StudioError,
    StaleHandleError,
    StudioNotFoundError,
    TelegramStudiosUI,
    _describe_constraints,
    _format_inputs_summary,
    _normalize_category,
    _scrub,
    cancel_job,
    format_quote_confirmation,
    is_studio_enabled,
    list_eligible_models,
    read_job_status,
    resolve_studio_upload,
)
from elevenbot.telegram import TelegramApp
from test_provider_extensibility import FixtureAggregator
from test_ui import Bot

_NO_PG = os.environ.get('DISPOSABLE_POSTGRES_CONFIRM') != 'YES'
_SKIP_NO_PG = pytest.mark.skipif(_NO_PG, reason='Disposable PostgreSQL not configured locally')

PNG_BYTES = b'\x89PNG\r\n\x1a\n' + b'\x00' * 32
MP4_BYTES = b'\x00\x00\x00\x18ftypmp42' + b'\x00' * 32
MP3_BYTES = b'ID3\x03\x00\x00\x00\x00\x00\x00\xff\xfb\x90\x00' + b'\x00' * 32


class StudioBot(Bot):
    """Test Bot capturing messages, photos, videos, audio, and documents."""

    def __init__(self):
        super().__init__()
        self.videos = []
        self.documents = []

    async def send_document(self, chat, document, *, caption=None, **kw):
        self.documents.append((document, caption, kw))
        return SimpleNamespace(message_id=2000 + len(self.documents))

    async def send_video(self, chat, video, *, caption=None, **kw):
        self.videos.append((video, caption, kw))
        return SimpleNamespace(message_id=3000 + len(self.videos))

    async def send_audio(self, chat, audio, *, caption=None, **kw):
        self.audio.append((audio, caption, kw))
        return SimpleNamespace(message_id=4000 + len(self.audio))


def _buttons(bot, index=-1):
    markup = bot.sent[index][1]
    if markup is None:
        return []
    return [btn for row in markup.inline_keyboard for btn in row]


def _find_cb(bot, label_substring, *, index=-1, exact=False):
    for btn in _buttons(bot, index=index):
        if (btn.text == label_substring) if exact else (label_substring in btn.text):
            return btn.callback_data
    labels = [b.text for b in _buttons(bot, index=index)]
    raise AssertionError(f'Button {label_substring!r} not found in {labels}')


def _msg(text=None, *, chat_id=100, chat_type='private', caption=None, photo=None, document=None):
    return SimpleNamespace(
        chat=SimpleNamespace(id=chat_id, type=chat_type),
        text=text,
        caption=caption,
        photo=photo,
        document=document,
        video=None,
        audio=None,
        voice=None,
    )


def _mount_studio_app(pool, cfg, bot, http, *, adapters=None, file_downloader=None, defer_dispatch=False):
    base = FixtureAggregator(pool, http)
    tg_cfg = cfg.__class__(**{
        **cfg.__dict__,
        'access_mode': 'private',
        'admin_ids': (100,),
        'pilot_user_ids': (101,),
        'interaction_limit': 100,
    })
    tg = TelegramApp(pool, tg_cfg, bot)
    for name, ad in (adapters or {'fixture': base, 'anymodel': base}).items():
        if name in tg.providers.adapters:
            tg.providers.adapters[name] = ad
            tg.providers.prices[name] = ad
            tg.providers.launches[name] = ad
            tg.providers.interactive[name] = f'Provider {name}'
        else:
            tg.providers.register(name, ad, price=ad, launch=ad, title=f'Provider {name}')
    tg.r116_studios = TelegramStudiosUI(tg, file_downloader=file_downloader, defer_dispatch=defer_dispatch)
    return tg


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
    visibility: str = 'VISIBLE',
    amount: str | None = '10',
    basis: str = 'request',
) -> UUID:
    bid = await pool.fetchval(
        """INSERT INTO approved_models(provider, model_id, operation, title, category, visibility)
           VALUES($1, $2, $3, $4, $5, $6)
           ON CONFLICT (provider, model_id, operation)
           DO UPDATE SET title=EXCLUDED.title, category=EXCLUDED.category, visibility=EXCLUDED.visibility
           RETURNING binding_id""",
        provider, model_id, operation, title, category, visibility,
    )
    if schema is not None:
        async with pool.acquire() as conn, conn.transaction():
            rev = await conn.fetchval('SELECT capability_revision FROM approved_models WHERE binding_id=$1', bid)
            d = await save_capability_draft(conn, owner, bid, {
                'schema': schema,
                'expected_revision': str(rev),
                'reason': f'Seed capability for {model_id}',
            }, uuid4())
            p = await preview_capabilities(conn, owner, bid, {
                'draft_version': d['draft_version'],
                'expected_revision': d['revision'],
            })
            await publish_capabilities(conn, owner, bid, {
                'preview_id': p['preview_id'],
                'fingerprint': p['fingerprint'],
                'expected_revision': p['revision'],
                'reason': f'Publish capability for {model_id}',
            }, uuid4())
    if amount is not None:
        now = datetime.now(timezone.utc)
        async with pool.acquire() as conn, conn.transaction():
            rev = await conn.fetchval(
                'SELECT COALESCE((SELECT revision FROM r115_tariff_heads WHERE binding_id=$1), 0)',
                bid,
            )
            td = await save_tariff_draft(conn, owner, bid, {
                'source_cost': amount,
                'source_currency': 'darkflow_token',
                'source_unit': 'darkflow_token',
                'basis': basis,
                'conversion_num': 1,
                'conversion_den': 1,
                'conversion_revision': '1',
                'fx_source': '',
                'fx_expires_at': None,
                'cost_observed_at': now.isoformat(),
                'markup_kind': 'fixed',
                'markup_bps': None,
                'markup_fixed': 0,
                'expected_revision': str(rev),
                'reason': f'Seed tariff for {model_id}',
            }, uuid4())
            tp = await preview_tariff(conn, owner, bid, {
                'draft_version': td['draft_version'],
                'expected_revision': td['revision'],
            })
            await publish_tariff(conn, owner, bid, {
                'preview_id': tp['preview_id'],
                'fingerprint': tp['fingerprint'],
                'expected_revision': tp['revision'],
                'reason': f'Publish tariff for {model_id}',
            }, uuid4())
    return bid


async def _publish_studio_route(pool, owner, category: str, binding_ids: list[UUID | str], *, enabled: bool = True):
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
            'reason': f'Route {category} enabled={enabled}',
        }, uuid4())
        p = await preview_route(conn, owner, category, {
            'draft_version': d['draft_version'],
            'expected_revision': d['revision'],
        })
        return await publish_route(conn, owner, category, {
            'preview_id': p['preview_id'],
            'fingerprint': p['fingerprint'],
            'expected_revision': p['revision'],
            'reason': f'Publish route {category}',
        }, uuid4())


# ---------------------------------------------------------------------------
# Pure Unit Tests (no disposable PostgreSQL required)
# ---------------------------------------------------------------------------

def test_r116_pure_templates_sanitization_and_contracts():
    assert _normalize_category('photo') == 'image'
    assert _normalize_category('image') == 'image'
    assert _normalize_category('video') == 'video'
    assert _normalize_category('speech') == 'audio'
    assert _normalize_category('audio') == 'audio'
    assert _normalize_category('music') == 'music'
    with pytest.raises(StudioNotFoundError):
        _normalize_category('unknown_cat')

    assert issubclass(StaleHandleError, StudioError)
    assert issubclass(StudioNotFoundError, StudioError)
    assert issubclass(StudioError, Rejected)

    rendered = format_quote_confirmation(
        model_name='Flux Pro',
        input_summary='Запрос: «гора»',
        billing_unit='1 запрос',
        price_text=f'15 {BOT_UNIT}',
        balance_text=f'100 {BOT_UNIT}',
        expires_at_text='05.12.2026 12:00 UTC',
    )
    for line in (
        'Подтверждение генерации',
        'Модель: Flux Pro.',
        'Параметры: Запрос: «гора».',
        'Единица тарификации: 1 запрос.',
        f'Стоимость: 15 {BOT_UNIT}.',
        f'Доступный баланс: 100 {BOT_UNIT}.',
        'Предложение действительно до: 05.12.2026 12:00 UTC.',
    ):
        assert line in rendered

    scrubbed = _scrub('Bearer sk-secret123456 https://signed.example.invalid/file?token=abc')
    assert 'sk-secret' not in scrubbed and 'https://' not in scrubbed
    assert '[ссылка скрыта]' in scrubbed

    assert 'enum' not in _describe_constraints({'type': 'enum', 'values': ['1:1', '16:9']})
    assert '1:1, 16:9' in _describe_constraints({'type': 'enum', 'values': ['1:1', '16:9']})
    assert 'целое число (1..10)' in _describe_constraints({'type': 'integer', 'minimum': 1, 'maximum': 10})
    assert _format_inputs_summary('Привет', {'ratio': '16:9'}, {'properties': {'ratio': {'label': 'Формат'}}}) == 'Запрос: «Привет»; Формат: 16:9'
    assert LOCALIZED_STATES['uncertain'] == 'Результат уточняется'
    assert STUDIO_DISABLED_TEXT == 'Студия временно отключена. Ранее созданные работы доступны в библиотеке.'
    assert EMPTY_MODELS_TEXT == 'Нет доступных моделей.'
    assert UNKNOWN_PRICE_TEXT == 'Цена недоступна. Запуск закрыт.'


# ---------------------------------------------------------------------------
# R1-16.01: 4 Studios, Disambiguation, Disabled/Empty, Pagination, Stale, Back
# ---------------------------------------------------------------------------

@_SKIP_NO_PG
async def test_r116_01_four_studios_disambiguation_pagination_disabled_and_stale(env):
    pool, cfg, svc, owner = env
    bot = StudioBot()
    async with httpx.AsyncClient(base_url='https://fixture.invalid', transport=httpx.MockTransport(lambda r: httpx.Response(200, json={}))) as http:
        tg = _mount_studio_app(pool, cfg, bot, http)
        studio = tg.r116_studios

        # Seed 6 visible image models (2 sharing identical title!) -> forces pagination (5/page) & binding_id disambiguation.
        image_bids = []
        for idx in range(6):
            title = 'Shared Studio Model' if idx < 2 else f'Image Model {idx}'
            bid = await _seed_model(
                pool, owner,
                provider='fixture',
                model_id=f'fixture/img-{idx}',
                operation='images.generate',
                category='image',
                title=title,
                schema={'properties': {}, 'required': []},
                amount='10',
            )
            image_bids.append(bid)
        await _publish_studio_route(pool, owner, 'image', image_bids, enabled=True)

        # Video disabled, audio enabled but empty catalogue, music enabled with 1 model.
        vid_bid = await _seed_model(pool, owner, provider='anymodel', model_id='anymodel/vid-1', operation='video', category='video', title='Veo Studio', schema={'properties': {}, 'required': []})
        await _publish_studio_route(pool, owner, 'video', [vid_bid], enabled=False)
        await _publish_studio_route(pool, owner, 'audio', [], enabled=True)
        mus_bid = await _seed_model(pool, owner, provider='fixture', model_id='fixture/mus-1', operation='audio.generate', category='music', title='Music Studio', schema={'properties': {}, 'required': []})
        await _publish_studio_route(pool, owner, 'music', [mus_bid], enabled=True)

        # 1. Image category -> 5/page + duplicate title disambiguated by binding_id prefix, NO aggregator step.
        p0 = await studio.open_category(owner, 100, 'photo', page=0)
        assert p0['screen'] == 'TG10' and len(p0['models']) == 5 and p0['total_pages'] == 2
        dup_labels = [m['display_label'] for m in p0['models'][:2]]
        assert dup_labels[0] != dup_labels[1]
        assert str(image_bids[0])[:8] in dup_labels[0] and str(image_bids[1])[:8] in dup_labels[1]
        assert 'Агрегатор' not in p0['text']

        # Pagination -> page 2 -> back to page 1 -> open model card -> Back -> Back to studio.
        await studio.handle_callback(owner, 100, _find_cb(bot, 'Следующая'))
        assert 'Страница 2 из 2' in bot.sent[-1][0]
        await studio.handle_callback(owner, 100, _find_cb(bot, 'Предыдущая'))
        assert 'Страница 1 из 2' in bot.sent[-1][0]

        await studio.handle_callback(owner, 100, _find_cb(bot, dup_labels[0]))
        assert 'Допустимые входы:' in bot.sent[-1][0]
        await studio.handle_callback(owner, 100, _find_cb(bot, 'Назад', exact=True))
        assert 'Страница 1 из 2' in bot.sent[-1][0]
        await studio.handle_callback(owner, 100, _find_cb(bot, 'Назад', exact=True))
        assert 'Студия' in bot.sent[-1][0] or 'категор' in bot.sent[-1][0].lower()

        # 2. Disabled studio (TG04) -> exact STUDIO_DISABLED_TEXT.
        disabled_res = await studio.open_category(owner, 100, 'video')
        assert disabled_res['screen'] == 'TG04' and disabled_res['text'] == STUDIO_DISABLED_TEXT

        # 3. Empty catalogue (audio) -> exact EMPTY_MODELS_TEXT.
        empty_res = await studio.open_category(owner, 100, 'speech')
        assert empty_res['screen'] == 'TG30' and EMPTY_MODELS_TEXT in empty_res['text']

        # 4. Music studio reachable directly.
        mus_res = await studio.open_category(owner, 100, 'music')
        assert mus_res['screen'] == 'TG40' and len(mus_res['models']) == 1

        # 5. Stale / expired / foreign callback handle -> StaleHandleError.
        with pytest.raises(StaleHandleError) as stale_exc:
            await studio.handle_callback(owner, 100, 'r1s:invalid-token-123456')
        assert str(stale_exc.value) == STALE_HANDLE_TEXT

        other = await svc.identity(101)
        await svc.accept(other)
        fresh_cb = _find_cb(bot, 'Music Studio', index=-1)
        with pytest.raises(StaleHandleError):
            await studio.handle_callback(other, 101, fresh_cb)


# ---------------------------------------------------------------------------
# R1-16.02: Dynamic FieldSpecs, Validation, Magic-Byte Uploads, Quote Cleanup
# ---------------------------------------------------------------------------

@_SKIP_NO_PG
async def test_r116_02_dynamic_params_upload_validation_and_quote_cleanup(funded_env):
    pool, cfg, svc, owner = funded_env
    other = await svc.identity(101)
    await svc.accept(other)

    bot = StudioBot()
    upload_blobs = {
        'good_png': PNG_BYTES,
        'spoof_html': b'<html><script>alert(1)</script></html>',
        'big_png': b'\x89PNG\r\n\x1a\n' + b'\x00' * 128,
    }

    async def fake_download(file_id, _message):
        return upload_blobs[file_id]

    schema = {
        'properties': {
            'ratio': {'type': 'enum', 'label': 'Формат', 'values': ['1:1', '16:9'], 'default': '1:1'},
            'duration': {'type': 'integer', 'label': 'Длительность', 'minimum': 2, 'maximum': 10, 'default': 5},
            'voice': {'type': 'enum', 'label': 'Голос', 'values': ['nova', 'onyx']},
            'lyrics': {'type': 'string', 'label': 'Текст', 'min_length': 3, 'max_length': 100, 'incompatible_with': ['instrumental']},
            'instrumental': {'type': 'boolean', 'label': 'Без слов', 'default': False, 'incompatible_with': ['lyrics']},
            'ref_img': {
                'type': 'files',
                'label': 'Референс',
                'allowed_mime': ['image/png'],
                'max_size_bytes': 64,
                'min_count': 1,
                'max_count': 1,
                'required_file': True,
            },
        },
        'required': ['voice', 'ref_img'],
    }

    async with httpx.AsyncClient(base_url='https://fixture.invalid', transport=httpx.MockTransport(lambda r: httpx.Response(200, json={}))) as http:
        tg = _mount_studio_app(pool, cfg, bot, http, file_downloader=fake_download)
        tg.pricing.adapters['fixture'].cost = AsyncMock(side_effect=NoProviderPrice)
        studio = tg.r116_studios

        bid = await _seed_model(
            pool, owner,
            provider='fixture', model_id='fixture/dyn-model', operation='images.generate',
            category='image', title='Dynamic Model', schema=schema, amount='15',
        )
        await _publish_studio_route(pool, owner, 'image', [bid], enabled=True)

        await studio.select_model(owner, 100, 'image', str(bid))
        # Set prompt via ordinary chat message.
        consumed = await studio.handle_message(owner, 100, _msg('красивый пейзаж'))
        assert consumed is True

        # Missing required fields (voice / ref_img) blocks quote with clear label notice.
        await studio.handle_callback(owner, 100, _find_cb(bot, 'Рассчитать стоимость'))
        assert 'Заполните поле: Голос' in bot.sent[-1][0]

        # Open parameters -> choose voice = nova.
        await studio.handle_callback(owner, 100, _find_cb(bot, 'Параметры'))
        await studio.handle_callback(owner, 100, _find_cb(bot, 'Голос'))
        await studio.handle_callback(owner, 100, _find_cb(bot, 'nova'))

        # Invalid duration (99 > max 10) rejected while preserving valid draft!
        await studio.handle_callback(owner, 100, _find_cb(bot, 'Длительность'))
        await studio.handle_message(owner, 100, _msg('99'))
        assert 'Не удалось принять Длительность' in bot.sent[-1][0]
        # Valid duration 8 accepted.
        await studio.handle_message(owner, 100, _msg('8'))
        assert 'Длительность: 8' in bot.sent[-1][0]

        # Incompatible combo (instrumental=True + lyrics) rejected!
        await studio.handle_callback(owner, 100, _find_cb(bot, 'Без слов'))
        await studio.handle_callback(owner, 100, _find_cb(bot, 'Да'))
        await studio.handle_callback(owner, 100, _find_cb(bot, 'Текст'))
        await studio.handle_message(owner, 100, _msg('Куплет первый'))
        assert 'Не удалось принять Текст' in bot.sent[-1][0]

        # Required file upload validation: spoofed MIME & oversized rejected; valid PNG accepted.
        await studio.handle_callback(owner, 100, _find_cb(bot, 'Назад', exact=True))
        await studio.handle_callback(owner, 100, _find_cb(bot, 'Референс'))
        doc_spoof = SimpleNamespace(file_id='spoof_html', file_name='fake.png')
        await studio.handle_message(owner, 100, _msg(document=doc_spoof))
        assert 'фактический формат файла' in bot.sent[-1][0]

        doc_big = SimpleNamespace(file_id='big_png', file_name='big.png')
        await studio.handle_message(owner, 100, _msg(document=doc_big))
        assert 'превышает допустимый лимит' in bot.sent[-1][0]

        doc_ok = SimpleNamespace(file_id='good_png', file_name='ref.png')
        await studio.handle_message(owner, 100, _msg(document=doc_ok))
        assert 'Референс: файлов: 1' in bot.sent[-1][0]

        # Count limit (max_count = 1) rejects second upload.
        await studio.handle_callback(owner, 100, _find_cb(bot, 'Референс'))
        await studio.handle_message(owner, 100, _msg(document=doc_ok))
        assert 'максимальное число файлов' in bot.sent[-1][0]

        # Foreign user cannot resolve owner's r116 upload!
        async with pool.acquire() as conn:
            uid_up = await conn.fetchval('SELECT id FROM r116_studio_uploads WHERE user_id=$1 LIMIT 1', owner)
            assert await resolve_studio_upload(conn, owner, f'r116:{uid_up}') is not None
            assert await resolve_studio_upload(conn, other, f'r116:{uid_up}') is None

        # Go back to composer -> create quote -> also seed an UNRELATED pending quote.
        await studio.handle_callback(owner, 100, _find_cb(bot, 'Назад', exact=True))
        await studio.handle_callback(owner, 100, _find_cb(bot, 'Готово'))
        await studio.handle_callback(owner, 100, _find_cb(bot, 'Рассчитать стоимость'))
        assert 'Подтверждение генерации' in bot.sent[-1][0]
        linked_qid = await pool.fetchval(
            "SELECT active_quote_id FROM r116_studio_drafts WHERE user_id=$1 AND category='image'",
            owner,
        )
        unrelated_qid = uuid4()
        await pool.execute(
            """INSERT INTO task_price_quotes(id, user_id, provider, model_id, operation, request, price, state)
               VALUES($1, $2, 'fixture', 'fixture/dyn-model', 'images.generate', '{}'::jsonb, '{"total":"15"}'::jsonb, 'pending')""",
            unrelated_qid, owner,
        )

        # Back from quote -> edit prompt -> cancels ONLY linked_qid, NOT unrelated_qid!
        await studio.handle_callback(owner, 100, _find_cb(bot, 'Назад', exact=True))
        await studio.handle_message(owner, 100, _msg('обновлённый пейзаж'))
        assert await pool.fetchval('SELECT state FROM task_price_quotes WHERE id=$1', linked_qid) == 'cancelled'
        assert await pool.fetchval('SELECT state FROM task_price_quotes WHERE id=$1', unrelated_qid) == 'pending'


# ---------------------------------------------------------------------------
# R1-16.03: Quote Confirmation, Cancel, Duplicate Confirm, Expiry, Disabled, Funds, Unknown Cost
# ---------------------------------------------------------------------------

@_SKIP_NO_PG
async def test_r116_03_quote_gates_expiry_funds_unknown_and_idempotent_confirm(env, confirmed_credit):
    pool, cfg, svc, owner = env
    await confirmed_credit(pool, cfg, owner, 20)
    bot = StudioBot()
    posts = []

    async with httpx.AsyncClient(base_url='https://fixture.invalid', transport=httpx.MockTransport(lambda r: httpx.Response(200, json={}))) as http:
        tg = _mount_studio_app(pool, cfg, bot, http)
        tg.pricing.adapters['fixture'].cost = AsyncMock(side_effect=NoProviderPrice)
        adapter = tg.providers.launches['fixture']

        async def img_prepare(conn, user, external, quote, update_id):
            return None

        async def img_run(user, quote, update_id, prepared, on_accepted):
            posts.append(quote.id)
            wid = uuid4()
            await pool.execute(
                "INSERT INTO image_works(id, update_id, user_id, model_id, prompt, image, filename) "
                "VALUES($1, $2, $3, $4, $5, $6, 'result.png')",
                wid, update_id, user, quote.request.model, quote.request.prompt, PNG_BYTES,
            )
            return wid

        adapter.prepare = img_prepare
        adapter.run = img_run

        # Model 1: normal price 15 (user has 20). Model 2: expensive 500 (insufficient). Model 3: unknown cost.
        bid_ok = await _seed_model(pool, owner, provider='fixture', model_id='fixture/q-ok', operation='images.generate', category='image', title='Q OK', schema={'properties': {}, 'required': []}, amount='15')
        bid_exp = await _seed_model(pool, owner, provider='fixture', model_id='fixture/q-exp', operation='images.generate', category='image', title='Q Exp', schema={'properties': {}, 'required': []}, amount='500')
        bid_unk = await _seed_model(pool, owner, provider='fixture', model_id='fixture/q-unk', operation='images.generate', category='image', title='Q Unk', schema={'properties': {}, 'required': []}, amount=None)
        await _publish_studio_route(pool, owner, 'image', [bid_ok, bid_exp, bid_unk], enabled=True)

        # 1. Unknown price -> exact UNKNOWN_PRICE_TEXT and 0 reserve.
        await tg.r116_studios.select_model(owner, 100, 'image', str(bid_unk))
        await tg.r116_studios.handle_message(owner, 100, _msg('test unknown'))
        await tg.r116_studios.handle_callback(owner, 100, _find_cb(bot, 'Рассчитать стоимость'))
        assert bot.sent[-1][0] == UNKNOWN_PRICE_TEXT
        assert await pool.fetchval("SELECT count(*) FROM ledger WHERE kind='task_reserve'") == 0

        # 2. Insufficient funds (500 > 20) -> INSUFFICIENT_FUNDS_TEXT and 0 reserve.
        await tg.r116_studios.select_model(owner, 100, 'image', str(bid_exp))
        await tg.r116_studios.handle_message(owner, 100, _msg('test expensive'))
        await tg.r116_studios.handle_callback(owner, 100, _find_cb(bot, 'Рассчитать стоимость'))
        assert INSUFFICIENT_FUNDS_TEXT in bot.sent[-1][0]
        assert await pool.fetchval("SELECT count(*) FROM ledger WHERE kind='task_reserve'") == 0

        # 3. Normal quote -> Cancel without reserve.
        await tg.r116_studios.select_model(owner, 100, 'image', str(bid_ok))
        await tg.r116_studios.handle_message(owner, 100, _msg('cancel me'))
        await tg.r116_studios.handle_callback(owner, 100, _find_cb(bot, 'Рассчитать стоимость'))
        assert 'Подтверждение генерации' in bot.sent[-1][0]
        await tg.r116_studios.handle_callback(owner, 100, _find_cb(bot, 'Отменить', exact=True))
        assert await pool.fetchval("SELECT count(*) FROM ledger WHERE kind='task_reserve'") == 0

        # 4. Expired quote -> EXPIRED_QUOTE_TEXT with NO silent repricing and NO reserve.
        await tg.r116_studios.handle_callback(owner, 100, _find_cb(bot, 'Рассчитать стоимость'))
        confirm_cb = _find_cb(bot, 'Подтвердить', exact=True)
        qid_exp = await pool.fetchval("SELECT active_quote_id FROM r116_studio_drafts WHERE user_id=$1 AND category='image'", owner)
        await pool.execute("UPDATE task_price_quotes SET expires_at=now() - interval '1 second' WHERE id=$1", qid_exp)
        await tg.r116_studios.handle_callback(owner, 100, confirm_cb)
        assert bot.sent[-1][0] == EXPIRED_QUOTE_TEXT
        assert await pool.fetchval("SELECT count(*) FROM ledger WHERE kind='task_reserve'") == 0

        # 5. Disabled route between quote and confirm -> STUDIO_DISABLED_TEXT with NO reserve.
        await tg.r116_studios.handle_callback(owner, 100, _find_cb(bot, 'Рассчитать стоимость'))
        confirm_cb2 = _find_cb(bot, 'Подтвердить', exact=True)
        await _publish_studio_route(pool, owner, 'image', [bid_ok, bid_exp, bid_unk], enabled=False)
        await tg.r116_studios.handle_callback(owner, 100, confirm_cb2)
        assert bot.sent[-1][0] == STUDIO_DISABLED_TEXT
        assert await pool.fetchval("SELECT count(*) FROM ledger WHERE kind='task_reserve'") == 0

        # Re-enable route -> Confirm -> Duplicate Confirm -> exactly 1 job + 1 reserve + 1 capture!
        await _publish_studio_route(pool, owner, 'image', [bid_ok, bid_exp, bid_unk], enabled=True)
        await tg.r116_studios.open_category(owner, 100, 'image')
        await tg.r116_studios.select_model(owner, 100, 'image', str(bid_ok))
        await tg.r116_studios.handle_message(owner, 100, _msg('confirm once'))
        await tg.r116_studios.handle_callback(owner, 100, _find_cb(bot, 'Рассчитать стоимость'))
        confirm_cb3 = _find_cb(bot, 'Подтвердить', exact=True)
        await tg.r116_studios.handle_callback(owner, 100, confirm_cb3, update_id=9001)
        # Duplicate confirm callback replay!
        await tg.r116_studios.handle_callback(owner, 100, confirm_cb3, update_id=9002)

        assert len(posts) == 1
        assert await pool.fetchval("SELECT count(*) FROM ledger WHERE kind='task_reserve'") == 1
        assert await pool.fetchval("SELECT count(*) FROM ledger WHERE kind='task_capture'") == 1


# ---------------------------------------------------------------------------
# R1-16.04: Statuses, Cancel Pending Only, UnknownOutcome, Result MIME & Ownership
# ---------------------------------------------------------------------------

@_SKIP_NO_PG
async def test_r116_04_statuses_safe_cancel_unknown_outcome_and_ownership(funded_env):
    pool, cfg, svc, owner = funded_env
    stranger = await svc.identity(101)
    await svc.accept(stranger)
    bot = StudioBot()
    provider_calls = []

    async with httpx.AsyncClient(base_url='https://fixture.invalid', transport=httpx.MockTransport(lambda r: httpx.Response(200, json={}))) as http:
        tg = _mount_studio_app(pool, cfg, bot, http)
        tg.pricing.adapters['fixture'].cost = AsyncMock(side_effect=NoProviderPrice)
        adapter = tg.providers.launches['fixture']

        async def img_prepare(conn, user, external, quote, update_id):
            return None

        async def img_run_unknown(user, quote, update_id, prepared, on_accepted):
            provider_calls.append(quote.id)
            raise UnknownOutcome('timeout after POST; https://secret.example.invalid/?api_key=sk-leak12345')

        adapter.prepare = img_prepare
        adapter.run = img_run_unknown

        bid = await _seed_model(pool, owner, provider='fixture', model_id='fixture/uncertain-img', operation='images.generate', category='image', title='Uncertain Model', schema={'properties': {}, 'required': []}, amount='20')
        await _publish_studio_route(pool, owner, 'image', [bid], enabled=True)

        # 1. UnknownOutcome -> state='uncertain', 0 duplicate POSTs, 0 paid fallback, reserve preserved.
        await tg.r116_studios.select_model(owner, 100, 'image', str(bid))
        await tg.r116_studios.handle_message(owner, 100, _msg('uncertain run'))
        await tg.r116_studios.handle_callback(owner, 100, _find_cb(bot, 'Рассчитать стоимость'))
        qid_unc = await pool.fetchval("SELECT active_quote_id FROM r116_studio_drafts WHERE user_id=$1 AND category='image'", owner)
        with pytest.raises(UnknownOutcome):
            await tg.r116_studios.handle_callback(owner, 100, _find_cb(bot, 'Подтвердить', exact=True), update_id=9100)
        assert len(provider_calls) == 1
        st_unc = await tg.r116_studios.render_job_status(owner, 100, qid_unc)
        assert st_unc['status']['state'] == 'uncertain'
        assert st_unc['status']['localized_state'] == LOCALIZED_STATES['uncertain']
        assert st_unc['status']['cancel_allowed'] is False
        assert 'Готово' not in st_unc['text']
        assert 'sk-leak' not in st_unc['text'] and 'https://' not in st_unc['text']
        assert await pool.fetchval("SELECT count(*) FROM ledger WHERE task_quote_id=$1 AND kind='task_reserve'", qid_unc) == 1

        # 2. Cancellable queued job -> cancel preview -> confirm cancel -> reserve released!
        req = Request('fixture', 'fixture/uncertain-img', 'images.generate', 'Uncertain Model', 'cancel queued')
        q_queued = await tg.pricing.quote(owner, req)
        # Accept quote into pending task_dispatch without running provider (simulate deferred queued job).
        async def noop_prepare(conn, q):
            await conn.execute("INSERT INTO task_dispatch VALUES($1, 'pending', false)", q.id)
            from elevenbot.task_wallet import reserve_task_tokens
            await reserve_task_tokens(conn, owner, q.id, int(q.price['total']))
        await tg.pricing.confirm(owner, q_queued.id, 9101, noop_prepare, live_wallet=True)

        res_q = await tg.r116_studios.render_job_status(owner, 100, q_queued.id)
        assert res_q['status']['state'] == 'queued' and res_q['status']['cancel_allowed'] is True
        await tg.r116_studios.handle_callback(owner, 100, _find_cb(bot, 'Отменить задание'))
        assert 'Освобождён' in bot.sent[-1][0] or 'резерв' in bot.sent[-1][0].lower()
        await tg.r116_studios.handle_callback(owner, 100, _find_cb(bot, 'Отменить задание'))
        assert 'Отменено' in bot.sent[-1][0] and 'резерв возвращён' in bot.sent[-1][0]
        assert await pool.fetchval("SELECT count(*) FROM ledger WHERE task_quote_id=$1 AND kind='task_release'", q_queued.id) == 1

        # Once dispatching, cancel_job rejects with CANCEL_NOT_ALLOWED.
        q_disp = await tg.pricing.quote(owner, req)
        async def disp_prepare(conn, q):
            await conn.execute("INSERT INTO task_dispatch VALUES($1, 'dispatching', false)", q.id)
        await tg.pricing.confirm(owner, q_disp.id, 9102, disp_prepare, live_wallet=True)
        async with pool.acquire() as conn:
            st_disp = await read_job_status(conn, owner, q_disp.id)
            assert st_disp['state'] == 'dispatching' and st_disp['cancel_allowed'] is False
            with pytest.raises(StudioError) as exc_c:
                await cancel_job(conn, owner, q_disp.id)
            assert exc_c.value.code == 'CANCEL_NOT_ALLOWED'

        # 3. Foreign job/work/result denied for stranger (101).
        with pytest.raises(StudioNotFoundError) as exc_nf:
            await tg.r116_studios.render_job_status(stranger, 101, qid_unc)
        assert str(exc_nf.value) == NOT_FOUND_TEXT
        with pytest.raises(StudioNotFoundError):
            await tg.r116_studios.open_result(stranger, 101, qid_unc)
        async with pool.acquire() as conn:
            with pytest.raises(StudioNotFoundError):
                await cancel_job(conn, stranger, q_queued.id)


# ---------------------------------------------------------------------------
# R1-16.05 (AC16): 4 Distinct Full E2E Passes -> Shared R1-06 Library
# ---------------------------------------------------------------------------

@_SKIP_NO_PG
async def test_r116_05_ac16_four_studios_full_e2e_to_library(funded_env):
    pool, cfg, svc, owner = funded_env
    stranger = await svc.identity(101)
    await svc.accept(stranger)
    bot = StudioBot()
    dispatch_count = {'count': 0}

    async with httpx.AsyncClient(base_url='https://fixture.invalid', transport=httpx.MockTransport(lambda r: httpx.Response(200, json={}))) as http:
        tg = _mount_studio_app(pool, cfg, bot, http)
        tg.pricing.adapters['fixture'].cost = AsyncMock(side_effect=NoProviderPrice)
        tg.pricing.adapters['anymodel'].cost = AsyncMock(side_effect=NoProviderPrice)

        async def unified_prepare(conn, user, external, quote, update_id):
            return None

        async def unified_run(user, quote, update_id, prepared, on_accepted):
            dispatch_count['count'] += 1
            op = quote.request.operation
            if op == 'images.generate':
                wid = uuid4()
                await pool.execute(
                    "INSERT INTO image_works(id, update_id, user_id, model_id, prompt, image, filename) "
                    "VALUES($1, $2, $3, $4, $5, $6, 'result.png')",
                    wid, update_id, user, quote.request.model, quote.request.prompt, PNG_BYTES,
                )
                return wid
            if op == 'video':
                await pool.execute(
                    "INSERT INTO video_jobs(id, user_id, model_id, prompt, status, provider, video, expires_at) "
                    "VALUES($1, $2, $3, $4, 'succeeded', $5, $6, now() + interval '7 days')",
                    quote.id, user, quote.request.model, quote.request.prompt, quote.request.provider, MP4_BYTES,
                )
                return quote.id
            if op == 'audio.speech':
                await pool.execute(
                    "INSERT INTO task_speech_works(id, user_id, model_id, title, input, cost_tokens, claimed, audio, provider, expires_at) "
                    "VALUES($1, $2, $3, $4, $5, 12, true, $6, $7, now() + interval '7 days')",
                    quote.id, user, quote.request.model, quote.request.title, quote.request.prompt, MP3_BYTES, quote.request.provider,
                )
                return quote.id
            if op == 'audio.generate':
                await pool.execute(
                    "INSERT INTO clodex_music_jobs(id, user_id, chat_id, status, provider, mp3, expires_at) "
                    "VALUES($1, $2, 100, 'delivered', $3, $4, now() + interval '7 days')",
                    quote.id, user, quote.request.provider, MP3_BYTES,
                )
                return quote.id
            raise AssertionError(f'unexpected operation: {op}')

        for prov in ('fixture', 'anymodel'):
            tg.providers.launches[prov].prepare = unified_prepare
            tg.providers.launches[prov].run = unified_run

        specs = [
            ('photo', 'image', 'fixture', 'fixture/ac16-img', 'images.generate', 'AC16 Image', '11',
             {'properties': {'ratio': {'type': 'enum', 'label': 'Формат', 'values': ['1:1', '16:9'], 'default': '1:1'}}, 'required': ['ratio']},
             'alpine peak', 'image/png'),
            ('video', 'video', 'anymodel', 'anymodel/ac16-vid', 'video', 'AC16 Video', '22',
             {'properties': {'duration': {'type': 'integer', 'label': 'Длительность', 'minimum': 2, 'maximum': 10, 'default': 4}}, 'required': ['duration']},
             'ocean waves', 'video/mp4'),
            ('speech', 'audio', 'anymodel', 'anymodel/ac16-tts', 'audio.speech', 'AC16 Speech', '12',
             {'properties': {'voice': {'type': 'enum', 'label': 'Голос', 'values': ['nova', 'alloy'], 'default': 'nova'}}, 'required': ['voice']},
             'Привет мир', 'audio/mpeg'),
            ('music', 'music', 'fixture', 'fixture/ac16-mus', 'audio.generate', 'AC16 Music', '33',
             {'properties': {'style': {'type': 'string', 'label': 'Жанр', 'min_length': 2, 'max_length': 40, 'default': 'ambient'}}, 'required': ['style']},
             'космический эмбиент', 'audio/mpeg'),
        ]

        expected_dispatches = 0
        for screen, category, provider, model_id, operation, title, price_amt, schema, prompt_text, expected_mime in specs:
            bid = await _seed_model(
                pool, owner,
                provider=provider, model_id=model_id, operation=operation,
                category=category, title=title, schema=schema, amount=price_amt,
            )
            await _publish_studio_route(pool, owner, category, [bid], enabled=True)

            # 1. Category -> Model card -> Select -> Prompt -> Quote -> Confirm -> Duplicate Confirm -> Result -> Library.
            await tg.r116_studios.open_category(owner, 100, screen)
            await tg.r116_studios.handle_callback(owner, 100, _find_cb(bot, title))
            await tg.r116_studios.handle_callback(owner, 100, _find_cb(bot, 'Выбрать модель'))
            await tg.r116_studios.handle_message(owner, 100, _msg(prompt_text))
            await tg.r116_studios.handle_callback(owner, 100, _find_cb(bot, 'Рассчитать стоимость'))
            assert f'Стоимость: {price_amt} {BOT_UNIT}' in bot.sent[-1][0]

            confirm_cb = _find_cb(bot, 'Подтвердить', exact=True)
            qid = await pool.fetchval(
                'SELECT active_quote_id FROM r116_studio_drafts WHERE user_id=$1 AND category=$2',
                owner, category,
            )
            await tg.r116_studios.handle_callback(owner, 100, confirm_cb, update_id=9500 + expected_dispatches)
            # Duplicate confirm callback replay must NOT dispatch or charge a second time.
            await tg.r116_studios.handle_callback(owner, 100, confirm_cb, update_id=9600 + expected_dispatches)
            expected_dispatches += 1

            assert dispatch_count['count'] == expected_dispatches
            assert await pool.fetchval("SELECT count(*) FROM ledger WHERE task_quote_id=$1 AND kind='task_reserve'", qid) == 1
            assert await pool.fetchval("SELECT count(*) FROM ledger WHERE task_quote_id=$1 AND kind='task_capture'", qid) == 1

            # Open result + re-open as document (0 extra charges!).
            res_open = await tg.r116_studios.handle_callback(owner, 100, _find_cb(bot, 'Открыть результат'))
            assert res_open is True
            assert expected_mime in bot.sent[-1][0]
            await tg.r116_studios.handle_callback(owner, 100, _find_cb(bot, 'Скачать', exact=True))
            assert await pool.fetchval("SELECT count(*) FROM ledger WHERE task_quote_id=$1 AND kind='task_capture'", qid) == 1

            # Verify work appears in shared R1-06 library with exact historical price and strict ownership!
            async with pool.acquire() as conn:
                st = await read_job_status(conn, owner, qid)
            work_id = st['work_id']
            assert work_id is not None
            lib_work = await svc.library_work(owner, category, work_id)
            assert lib_work['price']['amount'] == price_amt
            lib_media = await svc.library_media(owner, category, work_id)
            assert lib_media['data']
            with pytest.raises(Rejected):
                await svc.library_work(stranger, category, work_id)
