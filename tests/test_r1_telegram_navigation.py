from elevenbot.telegram_navigation import ReadNavigation, Page, SCREENS, UNAVAILABLE
from elevenbot.telegram import menu


def labels(markup):
    return [[b.text for b in row] for row in markup.inline_keyboard]


def test_exact_tree_and_styles_fallback():
    nav = ReadNavigation()
    _, main = nav.render(101, Page('home'))
    assert labels(main) == [['Открыть студию','Личный кабинет'],['Реферальная система'],['Тех. поддержка'],['Информация']]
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
    assert [[b.text for b in row] for row in menu().keyboard] == [['Приложение']]
    admin = menu(admin_rates=True, miniapp_url='https://example.test/?token=forbidden')
    assert [[b.text for b in row] for row in admin.keyboard] == [['Приложение','Админ панель']]
    assert all(b.web_app is None for row in admin.keyboard for b in row)


async def test_reply_authority_is_fresh_and_fail_closed(monkeypatch):
    import sys
    from types import SimpleNamespace
    from elevenbot.telegram import TelegramApp
    current = [True]
    async def is_admin_telegram(pool, identity):
        assert identity == 101
        if current[0] is None:
            raise RuntimeError('fixture authority offline')
        return current[0]
    monkeypatch.setitem(sys.modules,'elevenbot.admin_authority',SimpleNamespace(is_admin_telegram=is_admin_telegram))
    app = object.__new__(TelegramApp)
    app.pool = object()
    assert len((await app.reply_menu(101)).keyboard[0]) == 2
    current[0] = False  # revoked role, existing transport instance
    assert len((await app.reply_menu(101)).keyboard[0]) == 1
    current[0] = None
    assert len((await app.reply_menu(101)).keyboard[0]) == 1
