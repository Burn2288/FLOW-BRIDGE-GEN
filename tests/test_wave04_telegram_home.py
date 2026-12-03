"""Original home media and GIF/text transport regression; no native claims."""
import hashlib

import pytest
from aiogram.exceptions import TelegramBadRequest, TelegramNetworkError
from aiogram.methods import SendAnimation

from elevenbot import telegram
from elevenbot.telegram_navigation import Page
from test_ui import app


def test_original_home_animation_matches_frozen_asset():
    data = telegram.AGGREGATORS_ANIMATION.read_bytes()
    assert telegram.AGGREGATORS_ANIMATION.name == 'darkflow-energy-strip-1200x80-2x.mp4'
    assert data[4:8] == b'ftyp'
    assert hashlib.sha256(data).hexdigest() == 'a46188231431e988b3b568c3798f9e2c8b66060a1c849c98b4e323f1233c0162'


async def test_home_animation_text_children_and_back_keep_exact_tree():
    application, bot = app()
    await application.r1_screen(100, Page('home'))
    assert len(bot.animations) == 1
    assert bot.animations[0].data == telegram.AGGREGATORS_ANIMATION.read_bytes()
    home = await application.navigation.read(100)
    assert home.animation == str(telegram.AGGREGATORS_ANIMATION)
    markup = bot.sent[-1][1]
    assert [[b.text for b in row] for row in markup.inline_keyboard] == [
        ['Открыть студию', 'Личный кабинет'], ['Реферальная система'], ['Тех. поддержка'], ['Информация']]
    studio = application.read_navigation.resolve(markup.inline_keyboard[0][0].callback_data, 100)
    await application.r1_screen(100, studio)
    assert (await application.navigation.read(100)).animation is None
    assert len(bot.animations) == 1
    assert bot.sent[-1][0] == 'Студия\nВыберите действие.'
    # Library Back retains the server-owned parent page/cursor.
    parent = Page('library', 2, 'synthetic-server-cursor')
    await application.r1_screen(100, parent)
    child = application.read_navigation.resolve(bot.sent[-1][1].inline_keyboard[0][0].callback_data, 100)
    await application.r1_screen(100, child)
    back = application.read_navigation.resolve(bot.sent[-1][1].inline_keyboard[-1][0].callback_data, 100)
    assert back == parent
    await application.r1_screen(100, back)
    await application.r1_screen(100, Page('studio'))
    home_back = application.read_navigation.resolve(bot.sent[-1][1].inline_keyboard[-1][0].callback_data, 100)
    assert home_back == Page('home')
    await application.r1_screen(100, home_back)
    assert len(bot.animations) == 2
    state = await application.navigation.read(100)
    assert state.animation == str(telegram.AGGREGATORS_ANIMATION)
    # Re-render same home edits caption; no duplicate animation upload.
    await application.r1_screen(100, Page('home'))
    assert len(bot.animations) == 2
    assert (await application.navigation.read(100)).active_id == state.active_id
    assert application.read_navigation.resolve(markup.inline_keyboard[0][0].callback_data, 200) is None


async def test_style_rejection_retries_same_animation_and_handles_without_styles():
    application, bot = app()
    original = bot.send_animation
    attempts = []

    async def send(chat, animation, *, caption, reply_markup):
        attempts.append((animation.data, reply_markup))
        if len(attempts) == 1:
            raise TelegramBadRequest(SendAnimation(chat_id=chat, animation='fixture'), 'button style is not supported')
        return await original(chat, animation, caption=caption, reply_markup=reply_markup)

    bot.send_animation = send
    await application.r1_screen(100, Page('home'))
    assert len(attempts) == 2 and len(bot.animations) == 1
    assert attempts[0][0] == attempts[1][0] == telegram.AGGREGATORS_ANIMATION.read_bytes()
    for left, right in zip(attempts[0][1].inline_keyboard, attempts[1][1].inline_keyboard):
        assert [(b.text, b.callback_data) for b in left] == [(b.text, b.callback_data) for b in right]
        assert all(not b.model_dump().get('style') for b in right)
    assert (await application.navigation.read(100)).animation == str(telegram.AGGREGATORS_ANIMATION)


async def test_missing_media_is_readable_text_but_unknown_send_is_not_retried(monkeypatch, tmp_path):
    application, bot = app()
    with monkeypatch.context() as patch:
        patch.setattr(telegram, 'AGGREGATORS_ANIMATION', tmp_path / 'missing.mp4')
        await application.r1_screen(100, Page('home'))
    assert not bot.animations
    assert bot.sent[-1][0] == 'Добро пожаловать!\nВыберите раздел.'
    state = await application.navigation.read(100)
    assert state.animation is None
    attempts = []

    async def failed(*args, **kwargs):
        attempts.append(1)
        raise TelegramNetworkError(SendAnimation(chat_id=100, animation='fixture'), 'unknown outcome')

    bot.send_animation = failed
    with pytest.raises(TelegramNetworkError):
        await application.r1_screen(100, Page('home'))
    assert attempts == [1]
    assert (await application.navigation.read(100)).active_id == state.active_id
