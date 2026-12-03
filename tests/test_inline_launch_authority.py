"""Ordinary inline-shaped Telegram proofs over real HTTP/disposable PG.

Synthetic HMAC data, not a native Telegram launch or holder-binding claim.
No research probe, special owner entry, SDK injection or auth stub is used.
"""
import hmac
import json
import time
from urllib.parse import urlencode
from uuid import uuid4

import pytest
from aiohttp.test_utils import TestClient, TestServer

from miniapp.backend.web import create_app
from test_r1_http_access import ADMIN, USER, mutation, prepare


@pytest.fixture
def admin_already_signed_in():
    """Retain real PostgreSQL authority instead of legacy-session stubbing."""


def inline_proof(bot_token, external):
    fields = {'auth_date': str(int(time.time())), 'query_id': str(uuid4()),
              'user': json.dumps({'id': external, 'first_name': 'Synthetic'})}
    key = hmac.digest(b'WebAppData', bot_token.encode(), 'sha256')
    canonical = '\n'.join(f'{name}={value}' for name, value in sorted(fields.items()))
    return urlencode(fields | {'hash': hmac.digest(key, canonical.encode(), 'sha256').hex()})


async def exchange(client, cfg, external, scope):
    headers = ADMIN if scope == 'admin' else USER
    body = {'launch_proof': inline_proof(cfg.token, external),
            'requested_scope': scope, 'origin': headers['Origin']}
    response = await client.post('/api/v1/session', headers=headers, json=body)
    return response, body, headers


@pytest.mark.parametrize(('external', 'scope', 'is_admin'), [(102, 'user', False), (101, 'admin', True)])
async def test_ordinary_inline_session_for_nonowner_eligible_actor(uninitialized_env, external, scope, is_admin):
    pool, cfg, *_ = await prepare(uninitialized_env)
    async with TestClient(TestServer(create_app(pool, cfg))) as client:
        response, body, headers = await exchange(client, cfg, external, scope)
        assert response.status == 201
        data = (await response.json())['data']
        assert data['scope'] == scope
        assert data['actor']['telegram_id'] == str(external)
        assert data['actor']['admin'] is is_admin
        assert data['actor']['protected_owner'] is False
        authenticated = headers | {'Authorization': 'Bearer ' + data['token']}
        current = await client.get('/api/v1/session', headers=authenticated)
        assert current.status == 200
        assert (await current.json())['data'] == data['actor']
        assert (await client.post('/api/v1/session', headers=headers, json=body)).status == 409
        assert (await client.delete('/api/v1/session', headers=authenticated)).status == 204
        assert (await client.delete('/api/v1/session', headers=authenticated)).status == 204
        assert (await client.get('/api/v1/session', headers=authenticated)).status == 401
        # A fresh ordinary signed launch works without any owner/research path.
        fresh, _, _ = await exchange(client, cfg, external, scope)
        assert fresh.status == 201


async def test_inline_admin_revoke_denies_old_and_new_admin_entry_preserves_pilot(uninitialized_env):
    pool, cfg, *_ = await prepare(uninitialized_env)
    async with TestClient(TestServer(create_app(pool, cfg))) as client:
        owner_response, _, ah = await exchange(client, cfg, 100, 'admin')
        assert owner_response.status == 201
        ah = ah | {'Authorization': 'Bearer ' + (await owner_response.json())['data']['token']}
        grant = await client.post('/api/v1/admin/testers', headers=mutation(ah), json={
            'telegram_id': '101', 'expected_revision': '0', 'reason': 'synthetic independent pilot'})
        assert grant.status == 201
        admin_response, _, bh = await exchange(client, cfg, 101, 'admin')
        user_response, _, uh = await exchange(client, cfg, 101, 'user')
        assert admin_response.status == user_response.status == 201
        bh = bh | {'Authorization': 'Bearer ' + (await admin_response.json())['data']['token']}
        uh = uh | {'Authorization': 'Bearer ' + (await user_response.json())['data']['token']}
        assert (await client.get('/api/v1/admin/admins', headers=bh)).status == 200
        revoked = await client.post('/api/v1/admin/admins/by-telegram-id/101/revoke',
            headers=mutation(ah), json={'expected_revision': '0', 'reason': 'synthetic inline actor revoke'})
        assert revoked.status == 200
        assert (await client.get('/api/v1/admin/admins', headers=bh)).status == 403
        denied, _, _ = await exchange(client, cfg, 101, 'admin')
        assert denied.status == 403
        user = await client.get('/api/v1/session', headers=uh)
        assert user.status == 200
        actor = (await user.json())['data']
        assert actor['admitted'] is True and actor['admin'] is False
        assert (await client.get('/api/v1/admin/admins', headers=uh)).status == 403
        assert (await client.delete('/api/v1/session', headers=bh)).status == 204
        assert (await client.get('/api/v1/admin/admins', headers=ah)).status == 200
