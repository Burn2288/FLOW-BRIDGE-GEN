"""WAVE02 S3: UI command transitions through real HTTP/PG and fake Telegram.

The common disposable DSN/schema fixtures guard every database connection.
No browser/native launch, real account, external message or provider is used.
Transport validation and immutable replay are covered in test_r1_api139.py;
these cases cover independent membership changes with already-open sessions.
"""
from dataclasses import replace

import pytest
from aiohttp.test_utils import TestClient, TestServer

from elevenbot.admin_authority import current_capabilities
from elevenbot.admission import is_admitted
from elevenbot.telegram import TelegramApp
from miniapp.backend.web import create_app
from test_admin_access import event
from test_r1_correction_telegram import TelegramTransport, launch_labels
from test_r1_http_access import ADMIN, login, mutation, prepare


@pytest.fixture
def admin_already_signed_in():
    """Keep real authority checks instead of the global legacy-session stub."""


async def command(client, headers, path, revision, *, external=None):
    body = {'expected_revision': str(revision), 'reason': 'synthetic wave02 review'}
    if external is not None:
        body['telegram_id'] = str(external)
    response = await client.post(path, headers=mutation(headers), json=body)
    assert response.status in (200, 201), await response.text()
    return (await response.json())['data']


@pytest.mark.parametrize('separate_pilot', [False, True])
async def test_admin_revoke_preserves_only_independent_pilot_sessions(
        uninitialized_env, separate_pilot):
    pool, cfg, owner, member, _ = await prepare(uninitialized_env)
    async with TestClient(TestServer(create_app(pool, cfg))) as client:
        a = await login(client, cfg, 100)
        b_admin = await login(client, cfg, 101)
        b_user = await login(client, cfg, 101, 'user')
        if separate_pilot:
            await command(client, a, '/api/v1/admin/testers', 0, external=101)
        revoked = await command(client, a, f'/api/v1/admin/admins/{member}/revoke', 0)
        assert revoked['state'] == 'revoked'
        assert await current_capabilities(pool, member) is None
        assert await is_admitted(pool, cfg, 101) is separate_pilot
        assert (await client.get('/api/v1/admin/admins', headers=b_admin)).status == 403
        response = await client.get('/api/v1/session', headers=b_user)
        assert response.status == (200 if separate_pilot else 403)
        if separate_pilot:
            actor = (await response.json())['data']
            assert actor['admin'] is False and actor['admitted'] is True
        # A stale review by B must not execute even if B remains a pilot.
        before = await pool.fetchval('SELECT count(*) FROM r1_pilot_audit')
        stale = await client.post('/api/v1/admin/testers', headers=mutation(b_admin), json={
            'telegram_id': '104', 'expected_revision': str(int(separate_pilot)),
            'reason': 'prepared before actor revoke'})
        assert stale.status == 403
        assert await pool.fetchval('SELECT count(*) FROM r1_pilot_audit') == before
        assert not await pool.fetchval('SELECT EXISTS(SELECT 1 FROM r1_pilot_members WHERE telegram_id=104)')
        assert (await client.get('/api/v1/admin/admins', headers=a)).status == 200
        assert (await current_capabilities(pool, owner))['protected_owner'] is True


async def test_pilot_revoke_keeps_admin_controls_then_admin_revoke_denies_both(
        uninitialized_env, tmp_path):
    pool, cfg, _, member, _ = await prepare(uninitialized_env)
    cfg = replace(cfg, catalogue_path=str(tmp_path / 'catalogue.json'))
    bot = TelegramTransport()
    app = TelegramApp(pool, cfg, bot)
    try:
        async with TestClient(TestServer(create_app(pool, cfg, view=app))) as client:
            a = await login(client, cfg, 100)
            b_admin = await login(client, cfg, 101)
            b_user = await login(client, cfg, 101, 'user')
            await command(client, a, '/api/v1/admin/testers', 0, external=101)
            await command(client, a, '/api/v1/admin/testers/101/revoke', 1)
            assert await is_admitted(pool, cfg, 101)
            assert (await current_capabilities(pool, member))['role'] == 'ADMIN'
            assert (await client.get('/api/v1/session', headers=b_user)).status == 200
            assert (await client.get('/api/v1/admin/testers', headers=b_admin)).status == 200
            assert (await app.reply_menu(101)).remove_keyboard is True
            markup = await app.main_menu(101)
            assert sum(map(len, markup.inline_keyboard)) == 7
            assert launch_labels(markup) == [['Приложение', 'Админ панель']]
            # The legacy callback must still work while current ADMIN is active.
            sent = len(bot.sent)
            await app.handle(event(93001, callback='tariffs', chat=101))
            assert len(bot.sent) > sent
            assert 'Тарифы моделей' in bot.sent[-1][0]
            await command(client, a, f'/api/v1/admin/admins/{member}/revoke', 0)
            assert not await is_admitted(pool, cfg, 101)
            assert (await client.get('/api/v1/session', headers=b_user)).status == 403
            assert (await client.get('/api/v1/admin/testers', headers=b_admin)).status == 403
            sent = len(bot.sent)
            await app.handle(event(93002, callback='tariffs', chat=101))
            assert len(bot.sent) == sent
            assert bot.answers[-1][1]['text'] == 'Доступ к закрытому пилоту ограничен.'
            assert not app.has_admin_session(101)
            markup = await app.main_menu(101)
            assert sum(map(len, markup.inline_keyboard)) == 6
            assert launch_labels(markup) == [['Приложение']]
            assert (await app.reply_menu(101)).remove_keyboard is True
    finally:
        await app.topups.client.close()


async def test_promotion_changes_current_actor_without_upgrading_existing_user_scope(
        uninitialized_env):
    pool, cfg, _, _, pilot = await prepare(uninitialized_env)
    async with TestClient(TestServer(create_app(pool, cfg))) as client:
        a = await login(client, cfg, 100)
        c_user = await login(client, cfg, 102, 'user')
        actor = (await (await client.get('/api/v1/session', headers=c_user)).json())['data']
        assert actor['admin'] is False
        granted = await command(client, a, '/api/v1/admin/admins', 0, external=102)
        assert granted['state'] == 'active' and granted['user_id'] == str(pilot)
        actor = (await (await client.get('/api/v1/session', headers=c_user)).json())['data']
        assert actor['admin'] is True and actor['scope'] == 'user'
        assert (await client.get('/api/v1/admin/admins', headers=c_user)).status == 403
        moved = c_user | {'Host': ADMIN['Host'], 'Origin': ADMIN['Origin']}
        assert (await client.get('/api/v1/admin/admins', headers=moved)).status == 401
        c_admin = await login(client, cfg, 102)
        assert (await client.get('/api/v1/admin/admins', headers=c_admin)).status == 200
        await command(client, a, f'/api/v1/admin/admins/{pilot}/revoke', 1)
        assert (await client.get('/api/v1/admin/admins', headers=c_admin)).status == 403
        actor = (await (await client.get('/api/v1/session', headers=c_user)).json())['data']
        assert actor['admin'] is False and actor['admitted'] is True
