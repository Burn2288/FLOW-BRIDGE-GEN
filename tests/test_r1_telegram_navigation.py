from elevenbot.telegram_navigation import ReadNavigation, Page, SCREENS, UNAVAILABLE
from elevenbot.telegram import menu


def labels(markup):
    return [[b.text for b in row] for row in markup.inline_keyboard]


def test_exact_tree_and_styles_fallback():
    nav = ReadNavigation()
    _, main = nav.render(101, Page('home'))
    assert labels(main) == [['Открыть студию','Личный кабинет'],['Рефералы'],['Поддержка'],['Информация'],['Приложение']]
    assert main.inline_keyboard[0][0].model_dump()['style'] == 'success'
    assert main.inline_keyboard[0][1].model_dump()['style'] == 'primary'
    _, studio = nav.render(101, Page('studio'))
    assert labels(studio) == [['Моя библиотека'],['Фото студия'],['Видео студия'],['Озвучка текста'],['Создание песен'],['Назад']]
    assert studio.inline_keyboard[-1][0].model_dump()['style'] == 'danger'
    _, plain = nav.render(101, Page('studio'), styles=False)
    assert labels(plain) == labels(studio)
    assert all(not b.model_dump().get('style') for row in plain.inline_keyboard for b in row)
    _, library = nav.render(101, Page('library'))
    assert labels(library) == [['🖼 Фото','📹 Видео'],['🗣 Озвучка текста'],['🎧 Музыка'],['Назад']]


def test_owned_handles_replay_expiry_restart_and_parent():
    now = [0]
    nav = ReadNavigation(clock=lambda: now[0])
    _, markup = nav.render(101, Page('library'))
    handle = markup.inline_keyboard[0][0].callback_data
    assert len(handle.encode()) <= 64
    assert nav.resolve(handle, 202) is None
    assert nav.resolve(handle, 101) == Page('library-photo')
    assert nav.resolve(handle, 101) == Page('library-photo')  # read replay
    assert ReadNavigation().resolve(handle, 101) is None
    now[0] = 86400
    assert nav.resolve(handle, 101) is None
    now[0] = 0
    _, leaf = nav.render(101, Page('library-photo'))
    assert nav.resolve(handle, 101) is None  # superseded screen
    assert nav.resolve(leaf.inline_keyboard[-1][0].callback_data,101) == Page('library')
    assert SCREENS['library-photo'][0] == UNAVAILABLE  # no invented empty collection


def test_all_back_edges_and_reply_gate():
    nav = ReadNavigation()
    for screen, (_, parent, _) in SCREENS.items():
        _, markup = nav.render(101, Page(screen))
        if parent:
            assert nav.resolve(markup.inline_keyboard[-1][0].callback_data,101) == Page(parent)
    # Explicit owner Option B supersedes the frozen reply location.
    assert menu().remove_keyboard is True
    assert menu(admin_rates=True, miniapp_url='https://example.test/?token=forbidden').remove_keyboard is True
    _, admin = nav.render(101, Page('home'), admin=True)
    assert sum(map(len, admin.inline_keyboard)) == 7
    assert [b.web_app.url for row in admin.inline_keyboard for b in row if b.web_app] == [
        'https://flowgen.jcmir.ru/', 'https://admin.flowgen.jcmir.ru/']
    assert all(not b.callback_data for row in admin.inline_keyboard for b in row if b.web_app)


async def test_inline_authority_is_fresh_and_fail_closed(monkeypatch):
    from unittest.mock import AsyncMock
    from test_ui import app
    application, _ = app()
    application.pool = object()
    authority = AsyncMock(return_value=True)
    monkeypatch.setattr('elevenbot.admin_authority.is_admin_telegram', authority)
    assert sum(map(len, (await application.main_menu(101)).inline_keyboard)) == 7
    authority.return_value = False
    assert sum(map(len, (await application.main_menu(101)).inline_keyboard)) == 6
    authority.side_effect = OSError('fixture authority offline')
    markup = await application.main_menu(101)
    assert sum(map(len, markup.inline_keyboard)) == 6
    assert markup.inline_keyboard[-1][0].web_app.url == 'https://flowgen.jcmir.ru/'
    assert authority.await_count == 3


async def test_transport_retries_only_explicit_style_rejection_with_same_handles():
    from aiogram.exceptions import TelegramBadRequest, TelegramNetworkError
    from aiogram.methods import SendMessage
    from test_ui import app
    application, bot = app()
    original = bot.send_message
    attempts = []
    async def send(chat, text, reply_markup=None):
        attempts.append(reply_markup)
        if len(attempts) == 1:
            raise TelegramBadRequest(SendMessage(chat_id=chat,text=text), 'button style is not supported')
        return await original(chat,text,reply_markup)
    bot.send_message = send
    await application.r1_screen(100,Page('home'))
    assert len(attempts) == 2
    assert labels(attempts[0]) == labels(attempts[1])
    assert [[b.callback_data for b in row] for row in attempts[0].inline_keyboard] == [[b.callback_data for b in row] for row in attempts[1].inline_keyboard]
    assert all(not b.model_dump().get('style') for row in attempts[1].inline_keyboard for b in row)
    assert len(bot.sent) == 1
    for error in (TelegramBadRequest(SendMessage(chat_id=100,text='fixture'),'chat not found'), TelegramNetworkError(SendMessage(chat_id=100,text='fixture'),'timeout')):
        from unittest.mock import AsyncMock
        application.catalogue_screen = AsyncMock(side_effect=error)
        import pytest
        with pytest.raises(type(error)):
            await application.r1_screen(100,Page('studio'))
        assert application.catalogue_screen.await_count == 1


async def test_transport_read_error_retry_preserves_page_and_back():
    from test_ui import app
    from unittest.mock import AsyncMock
    application, bot = app()
    application.navigation.read = AsyncMock(side_effect=OSError('fixture read offline'))
    original = Page('library-photo',2,'opaque-server-cursor')
    await application.r1_screen(100,original)
    text, markup = bot.sent[-1]
    assert text == 'Не удалось загрузить данные. Попробуйте ещё раз.'
    assert labels(markup) == [['Повторить'],['Назад']]
    assert application.read_navigation.resolve(markup.inline_keyboard[0][0].callback_data,100) == original
    assert application.read_navigation.resolve(markup.inline_keyboard[1][0].callback_data,100) == Page('library')
    assert application.read_navigation.resolve(markup.inline_keyboard[0][0].callback_data,200) is None


async def test_transport_stale_callback_and_current_admission(monkeypatch):
    import sys
    from types import SimpleNamespace
    from unittest.mock import AsyncMock
    from test_ui import app, event
    application, bot = app()
    application.svc.accepted = True
    allowed = [True]
    async def is_admitted(*args):
        return allowed[0]
    monkeypatch.setitem(sys.modules,'elevenbot.admission',SimpleNamespace(is_admitted=is_admitted))
    application.intercept_admin_update = AsyncMock(return_value=False)
    await application.r1_screen(100,Page('home'))
    original = bot.sent[-1][1].inline_keyboard[0][0].callback_data
    async def callback(token):
        update = event(callback=token)
        state = await application.navigation.read(100)
        update = update.model_copy(update={'callback_query': update.callback_query.model_copy(update={
            'message': update.callback_query.message.model_copy(update={'message_id': state.active_id})})})
        await application.handle(update)
    await callback(original)
    assert bot.sent[-1][0] == 'Студия\nВыберите действие.'
    # Old owner callback has been retired by the transition; returns safe home.
    await callback(original)
    assert bot.sent[-1][0] == 'Добро пожаловать!\nВыберите раздел.'
    current = bot.sent[-1][1].inline_keyboard[0][0].callback_data
    allowed[0] = False
    previous = len(bot.sent)
    await callback(current)
    assert len(bot.sent) == previous  # denial is callback-answer, no protected read
    assert len(bot.answers) == 3
    assert application.read_navigation.resolve(current,100) == Page('studio')


def test_back_restores_server_owned_parent_page_and_cursor():
    nav=ReadNavigation()
    parent=Page('library',page=2,cursor='server-owned-cursor')
    _,library=nav.render(101,parent)
    child=nav.resolve(library.inline_keyboard[0][0].callback_data,101)
    _,detail=nav.render(101,child)
    assert nav.resolve(detail.inline_keyboard[-1][0].callback_data,101)==parent
    assert nav.resolve(detail.inline_keyboard[-1][0].callback_data,202) is None
    assert len(nav.origins[101]) <= len(SCREENS)


async def test_old_reply_text_and_miniapp_command_open_single_inline_menu(monkeypatch):
    from unittest.mock import AsyncMock
    from test_ui import app, event
    application, bot = app()
    application.svc.accepted = True
    monkeypatch.setattr('elevenbot.admission.is_admitted', AsyncMock(return_value=True))
    application.intercept_admin_update = AsyncMock(return_value=False)
    for label in ('Приложение', 'Админ панель', '/miniapp'):
        await application.handle(event(text=label))
        assert bot.sent[-1][0] == 'Добро пожаловать!\nВыберите раздел.'
        assert sum(map(len, bot.sent[-1][1].inline_keyboard)) == 6
        assert (await application.reply_menu(100)).remove_keyboard


async def test_previous_keyboard_revision_is_removed_once():
    from dataclasses import replace
    from test_ui import app
    from elevenbot.telegram import KEYBOARD_REVISION
    application, bot = app()
    state = await application.navigation.read(100)
    await application.navigation.save(100, replace(
        state, keyboard_revision=3, keyboard_labels=('Приложение', 'Админ панель')))
    await application.refresh_balance_keyboard(100)
    assert len(bot.sent) == 1
    assert bot.sent[0][1].remove_keyboard is True
    assert (await application.navigation.read(100)).keyboard_revision == KEYBOARD_REVISION
    assert (await application.navigation.read(100)).keyboard_labels == ()
    await application.refresh_balance_keyboard(100)
    assert len(bot.sent) == 1


async def test_role_change_refreshes_main_on_next_private_interaction(monkeypatch):
    from unittest.mock import AsyncMock
    from test_ui import app, event
    application, bot = app()
    application.svc.accepted = True
    authority = AsyncMock(return_value=True)
    monkeypatch.setattr(application, 'current_menu_admin', authority)
    monkeypatch.setattr('elevenbot.admission.is_admitted', AsyncMock(return_value=True))
    await application.handle(event('/menu'))
    assert sum(map(len, bot.sent[-1][1].inline_keyboard)) == 7
    authority.return_value = False
    await application.handle(event('/unknown'))
    assert sum(map(len, bot.markup_edits[-1][2].inline_keyboard)) == 6
    authority.return_value = True
    await application.handle(event('/unknown'))
    assert sum(map(len, bot.markup_edits[-1][2].inline_keyboard)) == 7


async def test_role_refresh_edits_home_in_place_behind_legacy_history(monkeypatch):
    from unittest.mock import AsyncMock
    from test_ui import app
    from elevenbot.telegram import buttons
    application, bot = app()
    authority = AsyncMock(return_value=True)
    monkeypatch.setattr(application, 'current_menu_admin', authority)
    await application.r1_screen(100, Page('home'))
    home = (await application.navigation.read(100)).active_id
    callbacks = [b.callback_data for row in bot.sent[-1][1].inline_keyboard for b in row if b.callback_data]
    await application.catalogue_screen(100, 'История · 600 кредитов',
        buttons([[('📁 Мои работы', 'history:0')]]), panel='works')
    before = await application.navigation.read(100)
    visible = list(bot.sent)
    animations = list(bot.animations)
    authority.return_value = False
    await application.refresh_main_menu(100)
    assert bot.sent == visible and bot.animations == animations
    assert await application.navigation.read(100) == before
    chat, message_id, markup = bot.markup_edits[-1]
    assert (chat, message_id) == (100, home)
    assert sum(map(len, markup.inline_keyboard)) == 6
    assert [b.callback_data for row in markup.inline_keyboard for b in row if b.callback_data] == callbacks
    for token in callbacks:
        assert await application.navigation.allows(100, home, token)
        assert application.read_navigation.resolve(token, 100) is not None


async def test_restart_unknown_r1_controls_retire_without_new_visible_screen(monkeypatch):
    from unittest.mock import AsyncMock
    from test_ui import app
    application, bot = app()
    await application.r1_screen(100, Page('studio'))
    home = (await application.navigation.read(100)).active_id
    await application.catalogue_screen(100, 'История · 600 кредитов', panel='works')
    before = await application.navigation.read(100)
    visible = list(bot.sent)
    application.read_navigation = ReadNavigation()  # restart loses opaque handles/page
    monkeypatch.setattr(application, 'current_menu_admin', AsyncMock(return_value=False))
    await application.refresh_main_menu(100)
    assert bot.markup_edits == [(100, home, None)]
    await application.refresh_main_menu(100)
    assert bot.markup_edits == [(100, home, None)]
    assert bot.sent == visible and not bot.deleted
    assert await application.navigation.read(100) == before


async def test_uneditable_home_never_falls_back_to_replacement_send(monkeypatch):
    from unittest.mock import AsyncMock
    from aiogram.exceptions import TelegramBadRequest, TelegramNetworkError
    from aiogram.methods import EditMessageReplyMarkup
    from test_ui import app
    application, bot = app()
    authority = AsyncMock(return_value=True)
    monkeypatch.setattr(application, 'current_menu_admin', authority)
    await application.r1_screen(100, Page('home'))
    before = await application.navigation.read(100)
    visible = list(bot.sent)
    authority.return_value = False
    method = EditMessageReplyMarkup(chat_id=100, message_id=before.active_id)
    for error in (TelegramBadRequest(method, 'message to edit not found'),
                  TelegramNetworkError(method, 'unknown edit outcome')):
        bot.edit_message_reply_markup = AsyncMock(side_effect=error)
        await application.refresh_main_menu(100)
        assert bot.edit_message_reply_markup.await_count == 1
        assert bot.sent == visible and not bot.deleted
        assert await application.navigation.read(100) == before
        assert application.read_navigation.admin[100] is True  # retry on next interaction
