"""LOCAL_FIXTURE: observer security, not Telegram/native launch evidence."""
import json
import time
from contextlib import asynccontextmanager
from uuid import uuid4

import pytest
from aiohttp import web
from aiohttp.test_utils import TestClient, TestServer

from elevenbot.config import Config
from miniapp.backend.native_probe import register_native_probe
from miniapp.backend.web import headers, verified_identity
from miniapp.tests.test_session_security import signed_fixture

TOKEN = 'synthetic-probe-token'
ORIGIN = 'https://flowgen.jcmir.ru'
HEADERS = {'Host': 'flowgen.jcmir.ru', 'Origin': ORIGIN}


class ReadSpy:
    def __init__(self, *, admin=True):
        self.queries = []
        self.admin = admin
        self.actor = uuid4()

    @asynccontextmanager
    async def acquire(self):
        yield self

    @asynccontextmanager
    async def transaction(self):
        yield self

    async def execute(self, sql, *args):
        assert sql.lstrip().startswith('SELECT '), 'observer must never write'
        self.queries.append(sql)

    async def fetchval(self, sql, *args):
        assert sql.lstrip().startswith('SELECT '), 'observer must never write'
        self.queries.append(sql)
        return self.actor if sql.startswith('SELECT user_id') else self.admin


def observer(monkeypatch, *, enabled=True, until=None, admin=True, **config):
    monkeypatch.setenv('R1_NATIVE_PROBE_ENABLED', 'true' if enabled else 'false')
    monkeypatch.setenv('R1_NATIVE_PROBE_UNTIL', str(until or int(time.time()) + 600))
    cfg = Config(token=TOKEN, Global_admin=101, access_mode='private', **config)
    spy = ReadSpy(admin=admin)
    app = web.Application(client_max_size=12 * 1024, middlewares=[headers])
    register_native_probe(app, spy, cfg, verified_identity)
    return app, spy


def payload(proof=''):
    return {'case': 'reply-user', 'init_data': proof, 'platform': 'tdesktop', 'sdk_version': '10.5'}


@pytest.mark.parametrize('config', [dict(enabled=False), dict(until=1), dict(generation_enabled=True), dict(payments_enabled=True)])
async def test_observer_fails_closed_outside_approved_unpaid_window(monkeypatch, config):
    app, spy = observer(monkeypatch, **config)
    assert not list(app.router.routes()), 'disabled diagnostics must not extend the product API inventory'
    async with TestClient(TestServer(app)) as client:
        assert (await client.get('/_native/launch', headers=HEADERS)).status == 404
        assert (await client.post('/api/v1/native/launch-probe', headers=HEADERS, json=payload())).status == 404
    assert not spy.queries


async def test_missing_proof_is_explicit_untrusted_observation_not_login(monkeypatch, capsys):
    app, spy = observer(monkeypatch)
    async with TestClient(TestServer(app)) as client:
        response = await client.post('/api/v1/native/launch-probe', headers=HEADERS, json=payload())
        report = await response.json()
        assert response.status == 200 and report['result'] == 'MISSING_SIGNED_INIT_DATA'
        assert not report['signature_valid'] and not report['current_admin'] and not report['session_created']
        assert report['client_fields_are_untrusted'] and report['native_observation_required']
        assert response.headers.get('Set-Cookie') is None
        assert 'init_data' not in report and 'telegram_id' not in report and 'token' not in report
    assert not spy.queries
    assert 'MISSING_SIGNED_INIT_DATA' in capsys.readouterr().out


@pytest.mark.parametrize('proof', [
    signed_fixture(token='wrong-bot', user=101, auth_date=int(time.time())),
    signed_fixture(token=TOKEN, user=101, auth_date=int(time.time()) - 1000),
    'user=%7B%22id%22%3A101%7D',
])
async def test_bad_wrong_bot_or_expired_proof_never_accesses_authority(monkeypatch, proof, capsys):
    app, spy = observer(monkeypatch)
    async with TestClient(TestServer(app)) as client:
        response = await client.post('/api/v1/native/launch-probe', headers=HEADERS, json=payload(proof))
        report = await response.json()
        assert response.status == 401 and not report['signature_valid'] and not report['session_created']
        assert proof not in json.dumps(report)
    assert not spy.queries and proof not in capsys.readouterr().out


async def test_real_verifier_checks_owner_then_reads_current_authority_without_writes(monkeypatch, capsys):
    app, spy = observer(monkeypatch)
    proof = signed_fixture(token=TOKEN, user=101, auth_date=int(time.time()))
    async with TestClient(TestServer(app)) as client:
        for _ in range(2):
            response = await client.post('/api/v1/native/launch-probe', headers=HEADERS, json=payload(proof))
            report = await response.json()
            assert response.status == 200 and report['signature_valid'] and report['protected_owner']
            assert report['current_admin'] and report['approved_owner_verified'] and not report['session_created']
            assert 'token' not in report and proof not in json.dumps(report)
    assert spy.queries and all(sql.lstrip().startswith('SELECT ') for sql in spy.queries)
    assert proof not in capsys.readouterr().out


async def test_global_admin_number_alone_does_not_override_database_authority(monkeypatch):
    app, _ = observer(monkeypatch, admin=False)
    async with TestClient(TestServer(app)) as client:
        proof = signed_fixture(token=TOKEN, user=101, auth_date=int(time.time()))
        response = await client.post('/api/v1/native/launch-probe', headers=HEADERS, json=payload(proof))
        report = await response.json()
        assert report['approved_owner_verified'] and not report['current_admin'] and not report['protected_owner']


async def test_other_signed_actor_scope_and_host_are_denied(monkeypatch):
    app, spy = observer(monkeypatch)
    async with TestClient(TestServer(app)) as client:
        proof = signed_fixture(token=TOKEN, user=102, auth_date=int(time.time()))
        assert (await client.post('/api/v1/native/launch-probe', headers=HEADERS, json=payload(proof))).status == 403
        assert (await client.post('/api/v1/native/launch-probe', headers={**HEADERS, 'Origin': 'https://foreign.invalid'}, json=payload())).status == 403
        assert (await client.post('/api/v1/native/launch-probe', headers={**HEADERS, 'Host': 'foreign.invalid'}, json=payload())).status == 403
        assert (await client.post('/api/v1/native/launch-probe', headers=HEADERS, json={**payload(), 'case': 'reply-admin'})).status == 400
    assert not spy.queries


async def test_research_reply_survives_normal_navigation_but_only_for_approved_owner(monkeypatch):
    from unittest.mock import AsyncMock
    from elevenbot import admin_authority
    from elevenbot.telegram import TelegramApp
    monkeypatch.setenv('R1_NATIVE_PROBE_ENABLED', 'true')
    monkeypatch.setenv('R1_NATIVE_PROBE_UNTIL', str(int(time.time()) + 600))
    authority = AsyncMock(return_value=True)
    monkeypatch.setattr(admin_authority, 'is_admin_telegram', authority)
    app = object.__new__(TelegramApp)
    app.pool = object()
    app.cfg = Config(token=TOKEN, Global_admin=101, access_mode='private')
    markup = await app.reply_menu(101)
    assert markup.is_persistent and len(markup.keyboard[0]) == 2
    assert [b.web_app.url for b in markup.keyboard[0]] == [
        'https://flowgen.jcmir.ru/_native/launch?case=reply-user',
        'https://admin.flowgen.jcmir.ru/_native/launch?case=reply-admin',
    ]
    authority.return_value = False
    assert len((await app.reply_menu(101)).keyboard[0]) == 1
    other = await app.reply_menu(102)
    assert all(b.web_app is None for b in other.keyboard[0])
    monkeypatch.setenv('R1_NATIVE_PROBE_UNTIL', '1')
    expired = await app.reply_menu(101)
    assert all(b.web_app is None for b in expired.keyboard[0])
