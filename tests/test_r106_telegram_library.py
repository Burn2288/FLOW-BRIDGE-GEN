"""Synthetic transport tests against the agreed S1 Service seams, no native/PG claim."""
from copy import deepcopy
from types import SimpleNamespace
from unittest.mock import AsyncMock

import pytest

from elevenbot import library
from elevenbot.core import Rejected
from elevenbot.telegram_navigation import Page
from test_ui import app


def work(index, kind='image', prompt=None):
    prompt = prompt if prompt is not None else f'Historical prompt {index}'
    return {'id': f'image-job:{index}' if kind == 'image' else f'{kind}-source:{index}',
            'kind': kind, 'prompt': prompt, 'excerpt': prompt[:32], 'date': '2026-12-04T00:00:00Z',
            'modelidentity': {'provider': 'fixture', 'model': 'old'}, 'status': 'succeeded',
            'inputs': {'prompt': prompt, 'seed': index},
            'price': {'amount': None, 'unit': 'credits', 'funding': 'unknown', 'source': 'legacy'},
            'media': {'state': 'available', 'download_path': '/owned/path-not-fetched'}}


@pytest.fixture
def setup(monkeypatch):
    # S1's shared label helpers are not in the common BASE yet. Only stub the
    # declared formatting seam, not Telegram routing or the production Service.
    monkeypatch.setattr(library, 'price_label', lambda p: 'Цена неизвестна' if p['amount'] is None else str(p['amount']) + ' ' + p['unit'], raising=False)
    monkeypatch.setattr(library, 'work_label', lambda w: w['excerpt'] + ' | ' + library.price_label(w['price']), raising=False)
    application, bot = app()
    bot.send_video = AsyncMock()
    svc = application.svc
    svc.accepted = True
    records = []

    async def library_page(user, kind, cursor=None, limit=5):
        assert user == svc.u and limit == 5
        start = int(cursor or 0)
        selected = [w for w in records if w['kind'] == kind]
        return {'items': deepcopy(selected[start:start+limit]),
                'next_cursor': str(start+limit) if start+limit < len(selected) else None,
                'as_of': 'snapshot'}

    async def library_work(user, kind, id):
        if user != svc.u:
            raise Rejected('Работа не найдена.')
        for w in records:
            if w['id'] == id and w['kind'] == kind:
                return deepcopy(w)
        raise Rejected('Работа не найдена.')

    async def repeat(user, kind, id):
        w = await library_work(user, kind, id)
        return {'draft': {'binding_id': 'fixture:old:images.generate', 'category': kind,
                         'inputs': deepcopy(w['inputs']), 'upload_ids': [], 'mode': 'live'},
                'warnings': ['Параметры будут проверены по текущей модели.']}

    async def media(user, kind, id):
        await library_work(user, kind, id)
        return {'data': b'owned fixture bytes', 'filename': 'owned.bin'}

    svc.library_page = AsyncMock(side_effect=library_page)
    svc.library_work = AsyncMock(side_effect=library_work)
    svc.library_repeat = AsyncMock(side_effect=repeat)
    svc.library_media = AsyncMock(side_effect=media)
    application.pricing.quote = AsyncMock(side_effect=AssertionError('view/repeat cannot price automatically'))
    application.pricing.confirm = AsyncMock(side_effect=AssertionError('no dispatch/reserve'))

    async def click(label):
        markup = bot.sent[-1][1]
        token = next(b.callback_data for row in markup.inline_keyboard for b in row if b.text == label)
        await application.callback(svc.u, 100, token)

    return application, bot, svc, records, click


@pytest.mark.parametrize('count', [0, 1, 5, 6, 10, 11])
async def test_pages_card_and_back_same_snapshot(setup, count):
    application, bot, svc, records, click = setup
    records.extend(work(i) for i in range(count, 0, -1))
    await application.r1_screen(100, Page('library-photo'), user=svc.u)
    first = deepcopy(bot.sent[-1])
    labels = lambda: [b.text for row in bot.sent[-1][1].inline_keyboard for b in row]
    assert sum(' | ' in label for label in labels()) == min(count, 5)
    assert ('Следующая' in labels()) is (count > 5)
    assert 'Предыдущая' not in labels()
    if not count:
        assert 'Работ пока нет' in bot.sent[-1][0]
        return
    if count > 5:
        await click('Следующая')
        assert 'Предыдущая' in labels()
        assert ('Следующая' in labels()) is (count > 10)
        if count > 10:
            await click('Следующая')
            assert sum(' | ' in label for label in labels()) == 1
            assert 'Следующая' not in labels()
            await click('Предыдущая')
        await click('Предыдущая')
    await click(next(label for label in labels() if ' | ' in label))
    assert 'Историческая цена: Цена неизвестна' in bot.sent[-1][0]
    assert records[0]['prompt'] in bot.sent[-1][0]
    assert 'seed' in bot.sent[-1][0]
    # A new insert must not shift Back to a different first page.
    records.insert(0, work(999))
    await click('Назад')
    assert bot.sent[-1][0] == first[0]
    assert labels() == [b.text for row in first[1].inline_keyboard for b in row]
    application.pricing.quote.assert_not_awaited()
    application.pricing.confirm.assert_not_awaited()


@pytest.mark.parametrize(('screen', 'kind'), [('library-photo', 'image'), ('library-video', 'video'), ('library-speech', 'audio'), ('library-music', 'music')])
async def test_four_categories_reach_owned_card_and_download(setup, screen, kind):
    application, bot, svc, records, click = setup
    records.append(work(1, kind))
    if kind=='music':
        records[0]['model']={'provider':'clodex','model_id':'old','title':'Historical music'}
        application.music_access=lambda ext:True  # Existing pilot capability, not ownership alone.
    await application.r1_screen(100, Page(screen), user=svc.u)
    label = bot.sent[-1][1].inline_keyboard[0][0].text
    await click(label)
    await click('Скачать')
    assert bot.documents[-1].data == b'owned fixture bytes'
    svc.library_media.assert_awaited_once_with(svc.u, kind, records[0]['id'])
    await click('Назад')
    await click('Открыть')
    assert svc.library_media.await_count == 2  # Fresh resolver/ownership on every delivery.
    application.pricing.confirm.assert_not_awaited()


async def test_full_prompt_repeat_visible_new_draft_and_explicit_reestimate(setup):
    application, bot, svc, records, click = setup
    records.append(work(1, prompt='Полный промпт 👩‍💻 ' * 600))
    await application.r1_screen(100, Page('library-photo'), user=svc.u)
    await click(bot.sent[-1][1].inline_keyboard[0][0].text)
    assert len(bot.sent[-1][0]) < 4096
    await click('Полный промпт')
    assert bot.documents[-1].data.decode() == records[0]['prompt']
    await click('Назад')
    await click('Повторить')
    assert 'Новый черновик' in bot.sent[-1][0]
    assert any(d.filename == 'new-draft.json' and records[0]['prompt'].encode() in d.data for d in bot.documents)
    first_draft = application.read_navigation.pages[100].draft_id
    await click('Назад')
    await click('Повторить')
    assert application.read_navigation.pages[100].draft_id != first_draft
    application.pricing.quote.assert_not_awaited()
    application.pricing.confirm.assert_not_awaited()
    application.models.allowed = AsyncMock(return_value=False)
    await click('Пересчитать')
    assert 'Новый расчёт недоступен' in bot.sent[-1][0]
    assert 'Черновик сохранён' in bot.sent[-1][0]
    # Prefer the backend seam when supplied; disabled source denial above did
    # not replace the original draft or create/confirm a quote.
    quote = SimpleNamespace(id='fresh-quote')
    svc.library_requote = AsyncMock(return_value=quote)
    application.show_price = AsyncMock()
    await click('Пересчитать')
    svc.library_requote.assert_awaited_once()
    application.show_price.assert_awaited_once_with(100, quote)
    application.pricing.confirm.assert_not_awaited()


async def test_foreign_work_and_expired_media_never_deliver_or_repeat(setup):
    application, bot, svc, records, click = setup
    records.append(work(1))
    page = Page('library-work', kind='image', work_id=records[0]['id'])
    with pytest.raises(Rejected):
        await application.r1_screen(200, page, user='foreign-user')
    assert not bot.photos and not getattr(bot, 'documents', [])
    svc.library_repeat.assert_not_awaited()
    records[0]['media']['state'] = 'expired'
    await application.r1_screen(100, page, user=svc.u)
    assert 'Файл недоступен' in bot.sent[-1][0]
    assert all(b.text not in ('Открыть', 'Скачать') for row in bot.sent[-1][1].inline_keyboard for b in row)
    token = bot.sent[-1][1].inline_keyboard[0][0].callback_data
    assert application.read_navigation.resolve(token, 200) is None


def canonical_draft():
    return {'binding_id': 'clodex:flux-schnell:images.generate', 'category': 'image',
            'inputs': {'prompt': '  original prompt  ', 'n': 1, 'seed': 17},
            'upload_ids': [], 'mode': 'live'}


async def test_requote_bridge_preserves_inputs_and_uses_existing_guards():
    from contextlib import asynccontextmanager
    from elevenbot.r106_telegram_library import requote_library_draft

    @asynccontextmanager
    async def transaction():
        yield

    conn = SimpleNamespace(transaction=transaction)

    @asynccontextmanager
    async def acquire():
        yield conn

    quote = SimpleNamespace(id='new-quote')
    application = SimpleNamespace(
        pool=SimpleNamespace(acquire=acquire),
        models=SimpleNamespace(allowed=AsyncMock(return_value=True)),
        svc=SimpleNamespace(authorize=AsyncMock()),
        launch=SimpleNamespace(authorize_request=AsyncMock()),
        check_registered_launch=lambda *args: None,
        pricing=SimpleNamespace(quote=AsyncMock(return_value=quote), confirm=AsyncMock()))
    draft = canonical_draft()
    original = deepcopy(draft)
    assert await requote_library_draft(application, 'user', 100, draft) is quote
    request = application.pricing.quote.await_args.args[1]
    assert (request.provider, request.model, request.operation) == ('clodex', 'flux-schnell', 'images.generate')
    assert request.prompt == original['inputs']['prompt']
    assert request.params == {'n': 1, 'seed': 17}
    assert request.model_version is None  # Pricing.quote captures the current version.
    application.models.allowed.assert_awaited_once_with('clodex', 'flux-schnell', 'images.generate')
    application.svc.authorize.assert_awaited_once_with(conn, 'user')
    application.launch.authorize_request.assert_awaited_once_with(conn, 'user', 100, request)
    application.pricing.quote.assert_awaited_once()
    application.pricing.confirm.assert_not_awaited()
    request.params['seed'] = 999
    assert draft == original  # No mutation of the original work/new draft.


@pytest.mark.parametrize('source', ['disabled', 'wrong_operation', 'uploads'])
async def test_requote_bridge_denies_unavailable_or_incompatible_without_pricing(source):
    from elevenbot.r106_telegram_library import requote_library_draft
    draft = canonical_draft()
    if source == 'wrong_operation':
        draft['binding_id'] = 'clodex:flux-schnell:audio.speech'
    if source == 'uploads':
        draft['upload_ids'] = ['preserve-this-upload']
    original = deepcopy(draft)
    application = SimpleNamespace(
        models=SimpleNamespace(allowed=AsyncMock(return_value=False)),
        pricing=SimpleNamespace(quote=AsyncMock(), confirm=AsyncMock()))
    with pytest.raises(Rejected):
        await requote_library_draft(application, 'user', 100, draft)
    application.pricing.quote.assert_not_awaited()
    application.pricing.confirm.assert_not_awaited()
    assert draft == original


async def test_owned_music_bytes_still_require_existing_pilot_capability(setup):
    application,bot,svc,records,click=setup
    records.append(work(1,kind='music'))
    records[0]['model']={'provider':'clodex','model_id':'old','title':'Historical music'}
    application.music_access=lambda ext:False
    await application.r1_screen(100,Page('library-music'),user=svc.u)
    await click(bot.sent[-1][1].inline_keyboard[0][0].text)
    assert 'история' in bot.sent[-1][0]
    assert all(b.text not in ('Открыть','Скачать') for row in bot.sent[-1][1].inline_keyboard for b in row)
    page=Page('library-download',kind='music',work_id=records[0]['id'])
    with pytest.raises(Rejected):await application.r1_screen(100,page,user=svc.u)
    svc.library_media.assert_not_awaited()
    application.music_access=lambda ext:True
    await application.r1_screen(100,page,user=svc.u)
    svc.library_media.assert_awaited_once()
    assert bot.documents[-1].data==b'owned fixture bytes'
