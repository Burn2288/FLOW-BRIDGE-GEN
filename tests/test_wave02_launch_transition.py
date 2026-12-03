"""Synthetic HTTP guards only; no native Telegram, DB, account or session."""
from types import SimpleNamespace

from aiohttp import web
from aiohttp.test_utils import TestClient, TestServer
import pytest

from miniapp.backend import launch_transition as transition
from miniapp.backend.session_security import ORIGINS

ENV = {
    'R1_LAUNCH_TRANSITION_ENABLED': 'true',
    'R1_LAUNCH_TRANSITION_LINKS_CONFIRMED': 'true',
    'R1_LAUNCH_TRANSITION_UNTIL': '1600',
    'R1_LAUNCH_TRANSITION_USER_LINK': 'https://t.me/FixtureBot/userFixture',
    'R1_LAUNCH_TRANSITION_ADMIN_LINK': 'https://t.me/FixtureBot/adminFixture',
}


def test_integrated_application_has_no_default_transition_routes(monkeypatch):
    from elevenbot.config import Config
    from miniapp.backend.web import create_app
    for key in ENV:
        monkeypatch.delenv(key, raising=False)
    app = create_app(object(), Config(token='synthetic', bot_username='FixtureBot'))
    assert not any(route.resource.canonical.startswith(transition.PREFIX)
                   for route in app.router.routes())


async def test_integrated_research_route_uses_guards_without_database(monkeypatch, clock):
    from elevenbot.config import Config
    from miniapp.backend.web import create_app
    for key, value in ENV.items():
        monkeypatch.setenv(key, value)
    app = create_app(object(), Config(token='synthetic', bot_username='FixtureBot',
                                     access_mode='private'))
    async with TestClient(TestServer(app)) as client:
        response = await client.get(transition.PREFIX + '/user/config', headers={
            'Host': 'flowgen.jcmir.ru', 'Origin': 'https://flowgen.jcmir.ru'})
        assert response.status == 200
        data = await response.json()
        assert set(data) == {'scope', 'origin', 'destination', 'valid_for_ms'}
        assert data['scope'] == 'user' and data['destination'] == ENV['R1_LAUNCH_TRANSITION_USER_LINK']
        assert response.headers['Cache-Control'] == 'no-store'
        assert 'Set-Cookie' not in response.headers
        denied = await client.get(transition.PREFIX + '/admin/config', headers={
            'Host': 'flowgen.jcmir.ru', 'Origin': 'https://flowgen.jcmir.ru'})
        assert denied.status == 403


@pytest.fixture
def clock(monkeypatch):
    now = [1000.0]
    monkeypatch.setattr(transition.time, 'time', lambda: now[0])
    monkeypatch.setattr(transition.time, 'monotonic', lambda: now[0])
    return now


def build(*, env=None, **profile):
    cfg = SimpleNamespace(**dict(bot_username='FixtureBot', access_mode='private',
                                generation_enabled=False, payments_enabled=False) | profile)
    app = web.Application()
    # A sentinel stands for existing inventory. The helper may not disturb it.
    async def existing(request):
        return web.Response(text='existing')
    app.router.add_get('/existing', existing)
    before = tuple(app.router.routes())
    registered = transition.register_launch_transition(app, cfg, environ=ENV if env is None else env)
    return app, cfg, before, registered


def headers(scope='user', **overrides):
    return {'Host': ORIGINS[scope].removeprefix('https://'), 'Origin': ORIGINS[scope], **overrides}


@pytest.mark.parametrize('env', [
    {}, {**ENV, 'R1_LAUNCH_TRANSITION_ENABLED': 'false'},
    {**ENV, 'R1_LAUNCH_TRANSITION_LINKS_CONFIRMED': 'false'},
    {**ENV, 'R1_LAUNCH_TRANSITION_LINKS_CONFIRMED': ''},
    {**ENV, 'R1_LAUNCH_TRANSITION_UNTIL': '1000'},
    {**ENV, 'R1_LAUNCH_TRANSITION_UNTIL': 'invalid'},
    {**ENV, 'R1_LAUNCH_TRANSITION_UNTIL': '87401'},
])
async def test_disabled_invalid_expired_or_unconfirmed_adds_no_routes(clock, env):
    app, _, before, registered = build(env=env)
    assert not registered and tuple(app.router.routes()) == before
    async with TestClient(TestServer(app)) as client:
        assert (await client.get('/_native/transition/user', headers=headers())).status == 404


@pytest.mark.parametrize('profile', [dict(access_mode='public'), dict(generation_enabled=True),
    dict(payments_enabled=True), dict(generation_enabled=None), dict(bot_username=''),
    dict(bot_username='@FixtureBot')])
def test_unsafe_or_incomplete_profile_has_no_routes(clock, profile):
    app, _, before, registered = build(**profile)
    assert not registered and tuple(app.router.routes()) == before


@pytest.mark.parametrize('destination', [
    '', 'http://t.me/FixtureBot/userFixture', 'https://t.me/OtherBot/userFixture',
    'https://t.me/FixtureBot', 'https://t.me/FixtureBot/123456',
    'https://t.me/FixtureBot/userFixture?token=credential',
    'https://t.me/FixtureBot/userFixture?initData=credential',
    'https://t.me/FixtureBot/userFixture#credential',
    'https://credential@t.me/FixtureBot/userFixture',
    'https://t.me:443/FixtureBot/userFixture',
    'https://t.me.evil.invalid/FixtureBot/userFixture',
    'https://t.me/FixtureBot/userFixture/', 'https://t.me/FixtureBot/user%46ixture',
    ' https://t.me/FixtureBot/userFixture', 'https://t.me/FixtureBot/userFixture\n',
    'https://flowgen.jcmir.ru/',
])
@pytest.mark.parametrize('scope', ['user', 'admin'])
def test_each_destination_must_be_explicit_canonical_bot_named_link(clock, scope, destination):
    env = {**ENV, 'R1_LAUNCH_TRANSITION_' + scope.upper() + '_LINK': destination}
    app, _, before, registered = build(env=env)
    assert not registered and tuple(app.router.routes()) == before


def test_scopes_cannot_share_destination(clock):
    app, _, before, registered = build(env={**ENV,
        'R1_LAUNCH_TRANSITION_ADMIN_LINK': ENV['R1_LAUNCH_TRANSITION_USER_LINK']})
    assert not registered and tuple(app.router.routes()) == before


async def test_both_origins_serve_only_matched_public_config_and_security_headers(clock, capsys):
    app, _, _, registered = build()
    assert registered
    async with TestClient(TestServer(app)) as client:
        for scope in ('user', 'admin'):
            path = '/_native/transition/' + scope
            response = await client.get(path + '/config', headers=headers(scope))
            assert response.status == 200
            assert await response.json() == dict(scope=scope, origin=ORIGINS[scope],
                destination=ENV['R1_LAUNCH_TRANSITION_' + scope.upper() + '_LINK'], valid_for_ms=600000)
            assert response.headers['Cache-Control'] == 'no-store'
            assert response.headers['Referrer-Policy'] == 'no-referrer'
            assert response.headers['X-Content-Type-Options'] == 'nosniff'
            assert "form-action 'none'" in response.headers['Content-Security-Policy']
            assert 'Set-Cookie' not in response.headers and 'Location' not in response.headers
            page = await client.get(path, headers=headers(scope))
            assert page.status == 200 and 'transition-status' in await page.text()
        script = await client.get('/_native/transition.js', headers=headers())
        assert script.status == 200 and 'openTelegramLink' in await script.text()
    assert capsys.readouterr().out == ''


@pytest.mark.parametrize('path,request_headers', [
    ('/user/config', headers('admin')), ('/admin', headers('user')),
    ('/user', headers(Host='evil.invalid')), ('/user', headers(Origin='https://evil.invalid')),
    ('/user', headers(**{'Sec-Fetch-Site': 'cross-site'})),
    ('.js', headers(Origin='https://admin.flowgen.jcmir.ru')),
])
async def test_cross_scope_origin_host_denied(clock, path, request_headers):
    app, *_ = build()
    async with TestClient(TestServer(app)) as client:
        response = await client.get('/_native/transition' + path, headers=request_headers)
        assert response.status == 403
        assert response.headers['Cache-Control'] == 'no-store'


async def test_no_query_body_or_post_inputs_and_no_reflection(clock, capsys):
    app, *_ = build()
    secret = 'synthetic-sensitive-marker'
    async with TestClient(TestServer(app)) as client:
        for suffix in ('?initData=' + secret, '?destination=https://evil.invalid', '?scope=admin'):
            response = await client.get('/_native/transition/user/config' + suffix, headers=headers())
            assert response.status == 400 and secret not in await response.text()
        response = await client.get('/_native/transition/user', headers=headers(), data=secret)
        assert response.status == 400 and secret not in await response.text()
        response = await client.post('/_native/transition/user/config', headers=headers(), json={'proof': secret})
        assert response.status == 405
    assert secret not in capsys.readouterr().out


@pytest.mark.parametrize('path', ['/user', '/user/config', '.js'])
async def test_expiry_is_checked_after_registration_on_all_routes(clock, path):
    app, *_ = build()
    async with TestClient(TestServer(app)) as client:
        clock[0] = 1600
        response = await client.get('/_native/transition' + path, headers=headers())
        assert response.status == 404 and response.headers['Cache-Control'] == 'no-store'


async def test_profile_change_revokes_research_and_window_cannot_extend(clock, monkeypatch):
    app, cfg, *_ = build()
    async with TestClient(TestServer(app)) as client:
        cfg.payments_enabled = True
        assert (await client.get('/_native/transition/user/config', headers=headers())).status == 404
        cfg.payments_enabled = False
        monkeypatch.setattr(transition.time, 'monotonic', lambda: 1601)
        clock[0] = 900  # wall clock rollback cannot extend the registered window
        assert (await client.get('/_native/transition/user/config', headers=headers())).status == 404
