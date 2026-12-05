"""WAVE03 S3: uncovered roster/peer ADMIN flows, real loopback HTTP and PG.

Synthetic signed proofs only. The shared fixtures require an exact disposable
DSN profile and create/drop an isolated schema. No native/enrollment claim.
"""
from uuid import uuid4

import pytest
from aiohttp.test_utils import TestClient, TestServer

from elevenbot.admin_authority import current_capabilities
from miniapp.backend.web import create_app
from test_r1_http_access import login, mutation, prepare


@pytest.fixture
def admin_already_signed_in():
    """Do not inherit the legacy AdminAccess.active feature-test stub."""


async def change(client, headers, path, rev, external=None):
    payload = {'expected_revision': str(rev), 'reason': 'synthetic wave03 review'}
    if external is not None:
        payload['telegram_id'] = str(external)
    response = await client.post(path, headers=mutation(headers), json=payload)
    assert response.status in (200, 201), await response.text()
    result = await response.json()
    assert result['replay'] is False
    return result['data']


async def page(client, headers, resource, **params):
    response = await client.get('/api/v1/admin/' + resource, headers=headers, params=params)
    assert response.status == 200, await response.text()
    return (await response.json())['data'], response.headers['ETag']


@pytest.mark.parametrize('resource', ['admins', 'testers'])
async def test_roster_exact_filter_and_domain_revision_bound_pagination(
        uninitialized_env, resource):
    pool, cfg, _, _, _ = await prepare(uninitialized_env)
    path = '/api/v1/admin/' + resource
    async with TestClient(TestServer(create_app(pool, cfg))) as client:
        a = await login(client, cfg, 100)
        initial_identities = await pool.fetchval('SELECT count(*) FROM identities')
        for rev, external in enumerate((103, 104)):
            assigned = await change(client, a, path, rev, external)
            assert assigned['user_id'] is None and assigned['active'] is True
        expected = ['100', '101', '103', '104'] if resource == 'admins' else ['102', '103', '104']
        first, etag = await page(client, a, resource, limit=2)
        assert etag == '"2"' and first['next_cursor']
        assert [row['telegram_id'] for row in first['items']] == expected[:2]
        assert all(row['revision'] == '2' for row in first['items'])
        cursor = first['next_cursor']
        second, _ = await page(client, a, resource, limit=2, cursor=cursor)
        assert [row['telegram_id'] for row in second['items']] == expected[2:]
        assert second['next_cursor'] is None
        # Numeric search is exact, not a substring match or a username lookup.
        exact, _ = await page(client, a, resource, search='103')
        assert [row['telegram_id'] for row in exact['items']] == ['103']
        partial, _ = await page(client, a, resource, search='10')
        assert partial['items'] == [] and partial['next_cursor'] is None
        wrong_filter = await client.get(path, headers=a, params={'cursor': cursor, 'search': '103'})
        assert wrong_filter.status == 422
        # Independent domain changes must not invalidate a stable roster page.
        other = 'testers' if resource == 'admins' else 'admins'
        await change(client, a, '/api/v1/admin/' + other, 0, 105)
        stable, unchanged = await page(client, a, resource, limit=2, cursor=cursor)
        assert stable['items'] == second['items'] and unchanged == etag
        # Same-domain changes invalidate old cursors; revoked assignments remain
        # discoverable without fabricating an identity for a pending member.
        revoke = (path + '/by-telegram-id/103/revoke' if resource == 'admins'
                  else path + '/103/revoke')
        await change(client, a, revoke, 2)
        stale = await client.get(path, headers=a, params={'cursor': cursor, 'limit': 2})
        assert stale.status == 422
        assert (await stale.json())['error']['code'] == 'INVALID_INPUT'
        latest, etag = await page(client, a, resource, search='103')
        assert etag == '"3"' and len(latest['items']) == 1
        row = latest['items'][0]
        assert row['active'] is False and row['user_id'] is None and row['revision'] == '3'
        if resource == 'admins':
            assert row['state'] == 'revoked' and row['protected_owner'] is False
        assert await pool.fetchval('SELECT count(*) FROM identities') == initial_identities


async def test_nonowner_admin_appoints_peer_who_can_revoke_grantor_and_self(
        uninitialized_env):
    pool, cfg, owner, b_user, c_user = await prepare(uninitialized_env)
    async with TestClient(TestServer(create_app(pool, cfg))) as client:
        a = await login(client, cfg, 100)
        b = await login(client, cfg, 101)
        c_user_session = await login(client, cfg, 102, 'user')
        assigned = await change(client, b, '/api/v1/admin/admins', 0, 102)
        assert assigned['user_id'] == str(c_user) and assigned['state'] == 'active'
        c = await login(client, cfg, 102)
        caps_a = await current_capabilities(pool, owner)
        caps_c = await current_capabilities(pool, c_user)
        assert caps_c['capabilities'] == caps_a['capabilities']
        assert caps_c['protected_owner'] is False and caps_a['protected_owner'] is True
        # Authority is equal: C can revoke the ADMIN who appointed C, using UUID.
        await change(client, c, f'/api/v1/admin/admins/{b_user}/revoke', 1)
        assert (await client.get('/api/v1/admin/admins', headers=b)).status == 403
        roster, _ = await page(client, c, 'admins', search='101')
        assert roster['items'][0]['state'] == 'revoked'
        before = await pool.fetchval('SELECT count(*) FROM r1_authority_audit')
        # C's equal capabilities cannot override the protected owner invariant.
        for target in (str(owner), 'by-telegram-id/100'):
            denied = await client.post('/api/v1/admin/admins/' + target + '/revoke',
                headers=mutation(c), json={'expected_revision': '2', 'reason': 'synthetic protected target'})
            assert denied.status == 403
            assert (await denied.json())['error']['code'] == 'PROTECTED_OWNER'
        assert await pool.fetchval('SELECT count(*) FROM r1_authority_audit') == before
        # A peer also manages admission; granting a pilot never grants ADMIN.
        pilot = await change(client, c, '/api/v1/admin/testers', 0, 103)
        assert pilot['user_id'] is None and pilot['active'] is True
        assert not await pool.fetchval('SELECT EXISTS(SELECT 1 FROM r1_admin_members WHERE telegram_id=103)')
        # Deliberate self-revoke through API139 returns its committed receipt,
        # then immediately denies further requests with the same scoped session.
        key = uuid4()
        payload = {'expected_revision': '2', 'reason': 'synthetic self revoke'}
        route = '/api/v1/admin/admins/by-telegram-id/102/revoke'
        response = await client.post(route, headers=mutation(c, key), json=payload)
        assert response.status == 200, await response.text()
        receipt = await response.json()
        assert receipt['data']['user_id'] == str(c_user) and receipt['data']['active'] is False
        replay = await client.post(route, headers=mutation(c, key), json=payload)
        assert replay.status == 403
        assert await pool.fetchval('SELECT count(*) FROM r1_authority_audit') == before + 1
        assert (await client.get('/api/v1/admin/testers', headers=c)).status == 403
        actor = (await (await client.get('/api/v1/session', headers=c_user_session)).json())['data']
        assert actor['admin'] is False and actor['admitted'] is True
        assert (await client.get('/api/v1/admin/admins', headers=a)).status == 200
