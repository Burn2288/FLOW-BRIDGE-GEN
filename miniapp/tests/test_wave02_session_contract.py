"""LOCAL_FIXTURE: real HTTP/PostgreSQL, synthetic HMACs; never native LX07 proof."""
import asyncio
from contextlib import asynccontextmanager
from dataclasses import replace
import hmac
import json
import os
import time
from types import SimpleNamespace
from urllib.parse import urlencode
from uuid import uuid4

import asyncpg
import pytest
import pytest_asyncio
from aiohttp.test_utils import TestClient, TestServer

from elevenbot.admin_authority import bootstrap_authority
from elevenbot.admission_store import import_pilots
from elevenbot.config import Config
from elevenbot.core import Rejected, Service
from elevenbot.db import migrate
from miniapp.backend import web as routes
from miniapp.backend.session_security import ORIGINS, scoped_hash
from scripts.disposable_test_db import require_disposable_dsn


def proof(user=100, *, age=0, bot_token='wave02-synthetic-token', **fields):
    fields = {'auth_date': str(int(time.time()) - age),
              'user': json.dumps({'id': user}), 'query_id': str(uuid4()), **fields}
    message = '\n'.join(f'{key}={value}' for key, value in sorted(fields.items()))
    key = hmac.digest(b'WebAppData', bot_token.encode(), 'sha256')
    return urlencode({**fields, 'hash': hmac.digest(key, message.encode(), 'sha256').hex()})


def headers(scope='user', token=None):
    result = {'Host': ORIGINS[scope].removeprefix('https://'),
              'Origin': ORIGINS[scope], 'X-Contract-Version': 'r1'}
    if token:
        result['Authorization'] = 'Bearer ' + token
    return result


def body(raw, scope='user', **extra):
    return {'launch_proof': raw, 'requested_scope': scope, 'origin': ORIGINS[scope], **extra}


@pytest_asyncio.fixture
async def session_db(tmp_path):
    # Exact supported loopback profile + explicit confirmation before connecting.
    dsn = require_disposable_dsn(os.environ)
    schema = 'wave02_s2_' + uuid4().hex
    admin = await asyncpg.connect(dsn)
    pool = None
    created = False
    try:
        await admin.execute("DO $$ BEGIN IF to_regrole('elevenbot_app') IS NULL THEN CREATE ROLE elevenbot_app NOLOGIN; END IF; END $$")
        await admin.execute(f'CREATE SCHEMA {schema}')
        created = True
        pool = await asyncpg.create_pool(dsn, min_size=2, max_size=4,
            server_settings={'search_path': schema, 'statement_timeout': '5000', 'lock_timeout': '5000'})
        await migrate(pool)
        cfg = Config(token='wave02-synthetic-token', access_mode='public', storage=tmp_path/'audio')
        service = Service(pool, cfg)
        owner = await service.identity(100)
        await service.accept(owner)
        async with pool.acquire() as conn:
            await bootstrap_authority(conn, 100, [], approval='synthetic WAVE02 S2 fixture')
            await import_pilots(conn, actor=owner, telegram_ids=[103], approval='synthetic pending pilot')
        yield pool, replace(cfg, access_mode='private')
    finally:
        if pool is not None:
            await pool.close()
        try:
            if created:
                await admin.execute(f'DROP SCHEMA {schema} CASCADE')
        finally:
            await admin.close()


async def snapshot(pool):
    # Check every app table, including identity/consent, wallets, ledger, authority
    # and sessions. Sequence increments are not transactional and are not asserted.
    async with pool.acquire() as conn:
        tables = await conn.fetch("SELECT tablename FROM pg_tables WHERE schemaname=current_schema() ORDER BY tablename")
        return {row['tablename']: await conn.fetchval(
            f'SELECT COALESCE(jsonb_agg(to_jsonb(t) ORDER BY to_jsonb(t)::text),\'[]\'::jsonb) FROM "{row["tablename"]}" t')
            for row in tables}


@asynccontextmanager
async def client_for(pool, cfg):
    async with TestClient(TestServer(routes.create_app(pool, cfg))) as client:
        yield client


@pytest.mark.parametrize('scopes', [('user', 'user'), ('user', 'admin'), ('admin', 'admin')])
async def test_same_proof_two_connections_one_winner(session_db, monkeypatch, scopes):
    pool, cfg = session_db
    raw = proof()
    before = await snapshot(pool)
    entered = asyncio.Event()
    pids = []
    original = Service.authorize

    async def synchronize(self, conn, user, terms=True):
        await original(self, conn, user, terms)
        if not terms:
            pids.append(await conn.fetchval('SELECT pg_backend_pid()'))
            if len(pids) == 2:
                entered.set()
            await asyncio.wait_for(entered.wait(), 3)

    monkeypatch.setattr(Service, 'authorize', synchronize)
    async with client_for(pool, cfg) as one, client_for(pool, cfg) as two:
        responses = await asyncio.wait_for(asyncio.gather(*(
            client.post('/api/v1/session', headers=headers(scope), json=body(raw, scope))
            for client, scope in zip((one, two), scopes))), 8)
        assert len(set(pids)) == 2  # Actual distinct PostgreSQL backends overlap.
        assert sorted(response.status for response in responses) == [201, 409]
        assert await pool.fetchval('SELECT count(*) FROM miniapp_sessions') == 1
        after = await snapshot(pool)
        assert {name for name in before if before[name] != after[name]} == {
            'miniapp_sessions','meaningful_events','user_activity_first_seen'}
        assert await pool.fetchval('SELECT count(*) FROM meaningful_events') == 1
        assert await pool.fetchval("SELECT count(*) FROM meaningful_events WHERE channel='app' AND event_type='app.launch'") == 1
        assert await pool.fetchval('SELECT sum(event_count) FROM user_activity_first_seen') == 1
        for client, scope, response in zip((one, two), scopes, responses):
            result = await response.json()
            if response.status == 409:
                assert result['error']['code'] == 'SESSION_REPLAY'
                continue
            token = result['data']['token']
            assert result['data']['actor']['telegram_id'] == '100'
            assert result['data']['scope'] == scope
            assert (await client.get('/api/v1/session', headers=headers(scope, token))).status == 200
            other = 'admin' if scope == 'user' else 'user'
            assert (await client.get('/api/v1/session', headers=headers(other, token))).status == 401
        assert await snapshot(pool) == after  # Session GET/cross-scope denial never adds activity.


async def test_same_first_login_proof_materializes_once(session_db):
    pool, cfg = session_db
    raw = proof(103)
    before = await snapshot(pool)
    async with client_for(pool, cfg) as one, client_for(pool, cfg) as two:
        responses = await asyncio.wait_for(asyncio.gather(*(
            client.post('/api/v1/session', headers=headers(), json=body(raw, terms_version='1'))
            for client in (one, two))), 8)
        assert sorted(response.status for response in responses) == [201, 409]
        assert await pool.fetchval("SELECT count(*) FROM identities WHERE external_id=103 AND terms_version='1' AND accepted_at IS NOT NULL") == 1
        assert await pool.fetchval('SELECT count(*) FROM users') == 2
        assert await pool.fetchval('SELECT count(*) FROM wallets') == 4
        assert await pool.fetchval('SELECT count(*) FROM conversations') == 2
        assert await pool.fetchval('SELECT count(*) FROM miniapp_sessions') == 1
        # A further losing exchange cannot repeat consent/demo grant or any write.
        after = await snapshot(pool)
        # Private pilot consent must not grant funds or alter existing ledger.
        assert after['ledger'] == before['ledger']
        assert (await one.post('/api/v1/session', headers=headers(), json=body(raw, terms_version='1'))).status == 409
        assert await snapshot(pool) == after


@pytest.mark.parametrize('failure,expected', [('rejected', 403), ('outage', 503), ('postgres', 503)])
async def test_post_consent_failure_rolls_back_all_writes_and_allows_retry(session_db, monkeypatch, failure, expected):
    pool, cfg = session_db
    raw = proof(103)
    original = Service.accept
    before = await snapshot(pool)

    async def fail_after_writes(self, user, presented_version=None, *, connection=None, channel='bot'):
        await original(self, user, presented_version, connection=connection,channel=channel)
        # Real identity + consent + session writes have happened.
        assert await connection.fetchval('SELECT count(*) FROM miniapp_sessions') == 1
        assert await connection.fetchval("SELECT accepted_at IS NOT NULL AND terms_version='1' FROM identities WHERE user_id=$1", user)
        if failure == 'rejected':
            raise Rejected('synthetic failure after consent')
        if failure == 'outage':
            raise OSError('synthetic unavailable dependency')
        await connection.execute('SELECT 1/0')  # Actual PostgreSQL error/aborted transaction.

    monkeypatch.setattr(Service, 'accept', fail_after_writes)
    async with client_for(pool, cfg) as client:
        response = await client.post('/api/v1/session', headers=headers(), json=body(raw, terms_version='1'))
        assert response.status == expected
        assert await snapshot(pool) == before
        monkeypatch.setattr(Service, 'accept', original)
        assert (await client.post('/api/v1/session', headers=headers(), json=body(raw, terms_version='1'))).status == 201
        assert await pool.fetchval('SELECT count(*) FROM miniapp_sessions') == 1


async def test_consent_and_scope_denial_do_not_materialize_or_consume(session_db):
    pool, cfg = session_db
    raw = proof(103)
    before = await snapshot(pool)
    async with client_for(pool, cfg) as client:
        for terms in (None, 'outdated'):
            response = await client.post('/api/v1/session', headers=headers(), json=body(raw, terms_version=terms))
            assert response.status == 428
            assert await snapshot(pool) == before
        response = await client.post('/api/v1/session', headers=headers('admin'), json=body(raw, 'admin', terms_version='1'))
        assert response.status == 403
        assert await snapshot(pool) == before  # Includes rolled-back new identity/wallets.
        assert (await client.post('/api/v1/session', headers=headers(), json=body(raw, terms_version='1'))).status == 201


async def test_logout_expiry_replay_and_cleanup_rollback(session_db, monkeypatch):
    pool, cfg = session_db
    raw = proof()
    async with client_for(pool, cfg) as client:
        response = await client.post('/api/v1/session', headers=headers(), json=body(raw))
        token = (await response.json())['data']['token']
        stored_hash = scoped_hash(token, 'user')
        expiry = await pool.fetchval('SELECT expires_at FROM miniapp_sessions WHERE token_hash=$1', stored_hash)
        for _ in range(2):
            assert (await client.get('/api/v1/session', headers=headers(token=token))).status == 200
        assert await pool.fetchval('SELECT expires_at FROM miniapp_sessions WHERE token_hash=$1', stored_hash) == expiry
        for _ in range(2):
            assert (await client.delete('/api/v1/session', headers=headers(token=token))).status == 204
        assert (await client.get('/api/v1/session', headers=headers(token=token))).status == 401
        # Failed replay must also roll back the expired-session cleanup DELETE.
        await pool.execute("INSERT INTO miniapp_sessions VALUES($1,$2,$3,now()-interval '1 second',false)",
            b'expired-token', b'expired-proof', await pool.fetchval('SELECT user_id FROM miniapp_sessions WHERE token_hash=$1', stored_hash))
        before = await snapshot(pool)
        assert (await client.post('/api/v1/session', headers=headers(), json=body(raw))).status == 409
        reordered = '&'.join(reversed(raw.split('&')))
        assert (await client.post('/api/v1/session', headers=headers(), json=body(reordered))).status == 409
        assert await snapshot(pool) == before
        fresh = proof()
        response = await client.post('/api/v1/session', headers=headers(), json=body(fresh))
        fresh_token = (await response.json())['data']['token']
        await pool.execute("UPDATE miniapp_sessions SET expires_at=now()-interval '1 second'")
        assert (await client.get('/api/v1/session', headers=headers(token=fresh_token))).status == 401
        # Advance verifier clock consistently with an expired 600-second session.
        monkeypatch.setattr(routes, 'time', SimpleNamespace(time=lambda: time.time() + routes.SESSION_SECONDS + 1))
        before = await snapshot(pool)
        assert (await client.post('/api/v1/session', headers=headers(), json=body(fresh))).status == 401
        assert await snapshot(pool) == before
        monkeypatch.undo()
        assert (await client.post('/api/v1/session', headers=headers(), json=body(proof()))).status == 201


@pytest.mark.parametrize('case', ['duplicate-proof', 'duplicate-scope', 'nan', 'deep-json',
    'blank-user-duplicate', 'blank-hash-duplicate', 'blank-unsigned-field', 'unknown-field', 'non-object'])
async def test_invalid_request_has_no_side_effects(session_db, case):
    pool, cfg = session_db
    raw = proof()
    payload = json.dumps(body(raw))
    if case == 'duplicate-proof':
        payload = '{"launch_proof":"invalid",' + payload[1:]
    elif case == 'duplicate-scope':
        payload = '{"requested_scope":"admin",' + payload[1:]
    elif case == 'nan':
        payload = json.dumps(body(raw, terms_version=float('nan')))
    elif case == 'deep-json':
        payload = '{"launch_proof":' + '[' * 2000 + '0' + ']' * 2000 + '}'
    elif case.startswith('blank-'):
        suffix = {'blank-user-duplicate': '&user=', 'blank-hash-duplicate': '&hash=',
                  'blank-unsigned-field': '&unsigned='}[case]
        payload = json.dumps(body(raw + suffix))
    elif case == 'unknown-field':
        payload = json.dumps(body(raw, user_id='100'))
    elif case == 'non-object':
        payload = '[]'
    before = await snapshot(pool)
    async with client_for(pool, cfg) as client:
        response = await client.post('/api/v1/session', headers={**headers(), 'Content-Type': 'application/json'}, data=payload)
        assert response.status == 401
        assert await snapshot(pool) == before
        # Rejection cannot burn the legitimate proof.
        assert (await client.post('/api/v1/session', headers=headers(), json=body(raw))).status == 201


@pytest.mark.parametrize('change,expected', [('missing-scope', 401), ('missing-origin', 401),
    ('scope-mismatch', 403), ('origin-mismatch', 403), ('wrong-bot', 401), ('expired', 401)])
async def test_contract_denial_does_not_consume_proof(session_db, change, expected):
    pool, cfg = session_db
    raw = proof()
    payload = body(raw)
    if change.startswith('missing-'):
        payload.pop({'missing-scope': 'requested_scope', 'missing-origin': 'origin'}[change])
    elif change == 'scope-mismatch':
        payload['requested_scope'] = 'admin'
    elif change == 'origin-mismatch':
        payload['origin'] = ORIGINS['admin']
    elif change == 'wrong-bot':
        # A signature for another synthetic bot cannot authenticate this app.
        payload['launch_proof'] = proof(bot_token='other-synthetic-bot')
    else:
        payload['launch_proof'] = proof(age=301)
    before = await snapshot(pool)
    async with client_for(pool, cfg) as client:
        response = await client.post('/api/v1/session', headers=headers(), json=payload)
        assert response.status == expected
        assert await snapshot(pool) == before
        assert (await client.post('/api/v1/session', headers=headers(), json=body(raw))).status == 201


async def test_signed_empty_value_and_legacy_exchange_remain_supported(session_db):
    pool, cfg = session_db
    raw = proof(start_param='')
    legacy_headers = {key: value for key, value in headers().items() if key != 'X-Contract-Version'}
    async with client_for(pool, cfg) as client:
        response = await client.post('/api/v1/session', headers=legacy_headers, json={'initData': raw})
        assert response.status == 200
        token = (await response.json())['token']
        assert (await client.get('/api/v1/session', headers=headers(token=token))).status == 200
        assert (await client.post('/api/v1/session', headers=headers('admin'), json=body(raw, 'admin'))).status == 409
        before = await snapshot(pool)
        duplicate = '{"initData":"invalid",' + json.dumps({'initData': proof()})[1:]
        assert (await client.post('/api/v1/session', headers=legacy_headers, data=duplicate)).status == 401
        assert await snapshot(pool) == before
