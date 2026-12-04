"""Synthetic transport/proof checks. These are never native Telegram evidence."""
import hashlib
import hmac
import json
from urllib.parse import urlencode

import pytest
from aiohttp import web
from aiohttp.test_utils import TestClient, TestServer, make_mocked_request

from miniapp.backend.session_security import ORIGINS, bearer, request_scope, scoped_hash
from miniapp.backend.web import verified_identity


def signed_fixture(*, token='synthetic-bot-token', user=101, auth_date=1000, **extra):
    fields = {'auth_date': str(auth_date), 'user': json.dumps({'id': user}), **extra}
    message = '\n'.join(f'{k}={v}' for k, v in sorted(fields.items()))
    key = hmac.digest(b'WebAppData', token.encode(), 'sha256')
    return urlencode({**fields, 'hash': hmac.digest(key, message.encode(), 'sha256').hex()})


def request(method='POST', path='/api/v1/session', scope='user', **headers):
    return make_mocked_request(method, path, headers={
        'Host': ORIGINS[scope].removeprefix('https://'), 'Origin': ORIGINS[scope], **headers})


@pytest.mark.parametrize('scope', ['user', 'admin'])
async def test_origin_guard_http(scope):
    async def handler(req):
        return web.json_response({'scope': request_scope(req)})
    app = web.Application()
    app.router.add_route('*', '/api/v1/session', handler)
    async with TestClient(TestServer(app)) as client:
        headers = {'Host': ORIGINS[scope].removeprefix('https://'), 'Origin': ORIGINS[scope]}
        response = await client.post('/api/v1/session', headers=headers)
        assert response.status == 200
        assert await response.json() == {'scope': scope}
        for origin in ('https://evil.invalid', ORIGINS['admin' if scope == 'user' else 'user'], 'null'):
            assert (await client.post('/api/v1/session', headers={**headers, 'Origin': origin})).status == 403
        assert (await client.post('/api/v1/session', headers={'Host': headers['Host']})).status == 403


def test_exact_host_and_admin_scope_and_forwarded_headers():
    with pytest.raises(web.HTTPForbidden):
        request_scope(request(path='/api/v1/admin/capabilities'))
    assert request_scope(request(scope='admin', path='/api/v1/admin/capabilities')) == 'admin'
    for host in ('flowgen.jcmir.ru.evil', 'flowgen.jcmir.ru:443', 'localhost', 'evil.invalid'):
        with pytest.raises(web.HTTPForbidden):
            request_scope(request(Host=host, **{'X-Forwarded-Host': 'flowgen.jcmir.ru', 'Forwarded': 'host=flowgen.jcmir.ru'}))
    with pytest.raises(web.HTTPForbidden):
        request_scope(request(**{'Sec-Fetch-Site': 'cross-site'}))


def test_scope_hash_has_no_legacy_or_cross_scope_fallback():
    token = 'a' * 43
    assert scoped_hash(token, 'user') != scoped_hash(token, 'admin')
    assert scoped_hash(token, 'admin') != hashlib.sha256(token.encode()).digest()
    assert scoped_hash(token, 'user') == scoped_hash(token, 'user')


def test_url_never_provides_bearer_or_identity():
    with pytest.raises(web.HTTPUnauthorized):
        bearer(request('GET', '/api/v1/session?token=' + 'a' * 43 + '&user_id=101'))
    for token in ('a' * 42, 'a' * 44, '/' * 43, 'a' * 42 + ' '):
        with pytest.raises(web.HTTPUnauthorized):
            bearer(request(Authorization='Bearer ' + token))
    assert bearer(request(Authorization='Bearer ' + 'a' * 43)) == 'a' * 43


def test_signed_telegram_fixture_bot_identity_expiry_and_duplicates():
    raw = signed_fixture()
    assert verified_identity(raw, 'synthetic-bot-token', now=1000)[0] == 101
    for invalid, token, now in (
        (raw, 'wrong-bot', 1000), (raw, 'synthetic-bot-token', 1301),
        (raw, 'synthetic-bot-token', 969),
        (raw + '&user=101', 'synthetic-bot-token', 1000),
        (raw.replace('101', '102'), 'synthetic-bot-token', 1000),
        (signed_fixture(user=True), 'synthetic-bot-token', 1000),
        (signed_fixture(user='101'), 'synthetic-bot-token', 1000),
        (urlencode({'user': json.dumps({'id':101})}), 'synthetic-bot-token', 1000),
    ):
        with pytest.raises(ValueError):
            verified_identity(invalid, token, now=now)


async def test_real_session_routes_scope_replay_logout_revoke_and_failure(monkeypatch):
    """Exercise the real HTTP adapters with deterministic service/DB seams.

    PostgreSQL constraints/migrations and native launch are separate checks.
    """
    from contextlib import asynccontextmanager
    from datetime import datetime, timedelta, timezone
    from types import SimpleNamespace
    from uuid import uuid4
    from unittest.mock import AsyncMock
    import elevenbot.admission as admission
    import elevenbot.admin_authority as authority
    import miniapp.backend.web as routes

    user = uuid4()
    state = {'admin': True, 'admitted': True, 'outage': False, 'known': True}
    sessions, proofs = {}, set()

    class Database:
        @asynccontextmanager
        async def acquire(self):
            yield self

        @asynccontextmanager
        async def transaction(self):
            yield self

        async def execute(self, sql, *args):
            if sql.startswith('UPDATE miniapp_sessions') and args[0] in sessions:
                sessions[args[0]]['revoked'] = True

        async def fetchval(self, sql, *args):
            if sql.startswith('SELECT user_id FROM identities'):
                return user if args[0] == 101 and state['known'] else None
            if sql.startswith('SELECT external_id'):
                return 101
            if 'INSERT INTO miniapp_sessions' in sql:
                if args[1] in proofs:
                    return None
                proofs.add(args[1])
                expiry = datetime.now(timezone.utc) + timedelta(seconds=args[3])
                sessions[args[0]] = {'expires_at': expiry, 'revoked': False}
                return expiry
            if sql.startswith('SELECT user_id FROM miniapp_sessions'):
                session = sessions.get(args[0])
                if session and not session['revoked'] and session['expires_at'] > datetime.now(timezone.utc):
                    return user
                return None
            raise AssertionError(sql)

    async def admitted(conn, cfg, external):
        if state['outage']:
            raise OSError('synthetic authority outage')
        return state['admitted']

    async def current(conn, actor):
        return {'role': 'ADMIN', 'protected_owner': True, 'capabilities': []} if state['admin'] else None

    async def identify(external, *, connection):
        assert external == 101 and connection is not None
        state['known'] = True
        return user

    service = SimpleNamespace(authorize=AsyncMock(), has_current_consent=AsyncMock(return_value=True),
        identity=AsyncMock(side_effect=identify), accept=AsyncMock(),
        consent_documents=AsyncMock(return_value={'version':'1','terms':'synthetic','privacy':'synthetic'}),
        get_consent_documents=lambda: {'version': '1', 'terms': 'synthetic', 'privacy': 'synthetic'})
    monkeypatch.setattr(routes, 'Service', lambda *args: service)
    monkeypatch.setattr(admission, 'is_admitted', admitted, raising=False)
    monkeypatch.setattr(authority, 'current_capabilities', current)
    # This HTTP seam deliberately has no PostgreSQL; durable receipt semantics
    # are exercised by the real-PG concurrent session and R1-08 tests.
    import elevenbot.r108_activity as activity
    recorded = AsyncMock(return_value=True)
    monkeypatch.setattr(activity, 'record_event', recorded)
    cfg = SimpleNamespace(token='synthetic-bot-token')
    async with TestClient(TestServer(routes.create_app(Database(), cfg, view=SimpleNamespace(bot=None)))) as client:
        def headers(scope='user', token=None, r1=False):
            result = {'Host': ORIGINS[scope].removeprefix('https://'), 'Origin': ORIGINS[scope]}
            if token:
                result['Authorization'] = 'Bearer ' + token
            if r1:
                result['X-Contract-Version'] = 'r1'
            return result

        raw = signed_fixture(auth_date=int(__import__('time').time()))
        response = await client.post('/api/v1/session', headers=headers(), json={'initData': raw})
        assert response.status == 200
        token = (await response.json())['token']
        assert recorded.await_count == 1
        assert (await client.get('/api/v1/session', headers=headers(token=token))).status == 200
        assert (await client.get('/api/v1/admin/capabilities', headers=headers(token=token))).status == 403
        assert (await client.get('/api/v1/session', headers=headers('admin',token))).status == 401
        assert (await client.post('/api/v1/session', headers=headers(), json={'initData': raw})).status == 401
        # Replay policy is global across scope; changing Host cannot reconsume proof.
        r1body = {'launch_proof': raw, 'requested_scope': 'admin', 'origin': ORIGINS['admin']}
        assert (await client.post('/api/v1/session', headers=headers('admin',r1=True), json=r1body)).status == 409
        assert recorded.await_count == 1  # Scope changes/replay/GET create no activity.
        fresh = signed_fixture(auth_date=int(__import__('time').time()), query_id='admin-fresh')
        response = await client.post('/api/v1/session', headers=headers('admin',r1=True), json={**r1body,'launch_proof':fresh})
        assert response.status == 201
        data = (await response.json())['data']
        admin_token = data['token']
        assert data['scope'] == 'admin' and data['actor']['protected_owner'] is True
        assert recorded.await_count == 2
        state['admin'] = False
        assert (await client.get('/api/v1/session', headers=headers('admin',admin_token))).status == 403
        state['admitted'] = False
        assert (await client.get('/api/v1/session', headers=headers(token=token))).status == 403
        # Revocation remains available even after access loss; retries are safe.
        assert (await client.delete('/api/v1/session', headers=headers(token=token))).status == 204
        assert (await client.delete('/api/v1/session', headers=headers(token=token))).status == 204
        state['admitted'] = True
        assert (await client.get('/api/v1/session', headers=headers(token=token))).status == 401
        state['admin'] = True
        sessions[scoped_hash(admin_token,'admin')]['expires_at'] = datetime.now(timezone.utc) - timedelta(seconds=1)
        assert (await client.get('/api/v1/session', headers=headers('admin',admin_token))).status == 401
        # Fresh nonrevoked session cannot authorize through an authority outage.
        fresh = signed_fixture(auth_date=int(__import__('time').time()), query_id='outage')
        response = await client.post('/api/v1/session', headers=headers(), json={'initData': fresh})
        outage_token = (await response.json())['token']
        state['outage'] = True
        assert (await client.get('/api/v1/session', headers=headers(token=outage_token))).status == 503

        # Independent trusted-onboarding seam: proof is already signed by the
        # configured bot; no /start or URL identity is accepted or required.
        state.update(known=False, outage=False, admitted=True)
        fresh = signed_fixture(auth_date=int(__import__('time').time()), query_id='new-account')
        response = await client.post('/api/v1/session', headers=headers(), json={'initData': fresh})
        assert response.status == 428 and (await response.json())['version'] == '1'
        assert not state['known'] and service.identity.await_count == 0
        assert (await client.post('/api/v1/session', headers=headers(),
            json={'initData': fresh, 'terms_version': 'outdated'})).status == 428
        assert service.identity.await_count == 0
        state['admitted'] = False
        assert (await client.post('/api/v1/session', headers=headers(),
            json={'initData': fresh, 'terms_version': '1'})).status == 403
        assert service.identity.await_count == 0
        state['admitted'] = True
        assert (await client.post('/api/v1/session', headers=headers(),
            json={'initData': fresh.replace('101', '102'), 'terms_version': '1'})).status == 401
        assert (await client.post('/api/v1/session?user_id=101', headers=headers(),
            json={'initData': '', 'terms_version': '1'})).status == 401
        assert service.identity.await_count == 0
        response = await client.post('/api/v1/session', headers=headers(),
            json={'initData': fresh, 'terms_version': '1'})
        assert response.status == 200 and state['known']
        service.identity.assert_awaited_once()
        service.accept.assert_awaited_once_with(user, '1', connection=service.identity.await_args.kwargs['connection'],channel='user_app')
        assert (await client.post('/api/v1/session', headers=headers(),
            json={'initData': fresh, 'terms_version': '1'})).status == 401
        assert service.identity.await_count == 1
