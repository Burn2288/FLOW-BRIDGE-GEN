"""R1-13 functional PG + loopback HTTP tests; no external provider calls or paid jobs."""
from copy import deepcopy
from datetime import datetime, timedelta, timezone
import json
from uuid import UUID, uuid4

import asyncpg
import pytest
from aiohttp.test_utils import TestClient, TestServer

from elevenbot import provider_lifecycle as core
from elevenbot.aggregate import ProviderRegistry
from elevenbot.r112_egress import EgressError
from elevenbot.r112_templates import TemplateError, example_template, normalize_response, validate_template
from miniapp.backend import r112_providers as adapter
from miniapp.backend.web import create_app
from test_r111_integration import ADMIN, USER, runtime_pool, sessions
from test_r112_registry import body, post, verified


async def create_and_publish(client, key, *, title=None, kind='sync_json', config=None):
    payload = body(kind, key)
    if title is not None:
        payload['title'] = title
    if config is not None:
        payload['config'] = config
    dto = await post(client, '/api/v1/admin/providers', payload)
    return await post(client, f'/api/v1/admin/providers/{key}/publish', await verified(client, dto))


def test_r113_balance_unit_template_validation_and_normalization():
    cfg = example_template('sync_json')
    cfg['operations']['balance']['response']['unit'] = ['unit']
    validated = validate_template(cfg, 'sync_json')
    assert validated['operations']['balance']['response']['unit'] == ['unit']

    known = normalize_response(cfg, 'sync_json', 'balance', {'available': '0.00', 'currency': 'USD', 'unit': 'credits'})
    assert known == {'state': 'known', 'amount': '0.00', 'currency': 'USD', 'unit': 'credits'}

    for bad_unit in ('', '   ', 'u' * 33, 'bad\x07unit', 123, None):
        with pytest.raises(TemplateError, match='INVALID_RESPONSE'):
            normalize_response(cfg, 'sync_json', 'balance', {'available': '1.00', 'currency': 'USD', 'unit': bad_unit})

    default_cfg = example_template('sync_json')
    fallback = normalize_response(default_cfg, 'sync_json', 'balance', {'available': '5.25', 'currency': 'EUR'})
    assert fallback == {'state': 'known', 'amount': '5.25', 'currency': 'EUR', 'unit': 'EUR'}


async def test_r113_01_identical_display_name_distinct_binding_id_and_real_timestamps(env):
    pool, cfg, svc, owner = env
    other = await svc.identity(101)
    await svc.accept(other)
    await sessions(pool, owner, other)

    async with runtime_pool(pool) as runtime, TestClient(TestServer(create_app(runtime, cfg)), headers=ADMIN) as client:
        a = await create_and_publish(client, 'agg-a', title='Общий агрегатор')
        b = await create_and_publish(client, 'agg-b', title='Общий агрегатор')
        assert a['binding_id'] == 'agg-a' and b['binding_id'] == 'agg-b'
        assert a['display_name'] == b['display_name'] == 'Общий агрегатор'
        assert a['catalog_revision'] == '0' and a['archived'] is False
        assert datetime.fromisoformat(a['created_at']) <= datetime.fromisoformat(a['updated_at'])

        listing = (await (await client.get('/api/v1/admin/providers')).json())['data']
        by_id = {item['binding_id']: item for item in listing['items']}
        assert set(by_id) == {'agg-a', 'agg-b'}
        for key in ('agg-a', 'agg-b'):
            item = by_id[key]
            assert item['display_name'] == 'Общий агрегатор'
            assert item['title'] == 'Общий агрегатор'
            assert item['provider_key'] == key
            assert item['catalog_revision'] == '0'
            assert item['archived'] is False
            assert datetime.fromisoformat(item['created_at'])
            assert datetime.fromisoformat(item['updated_at'])
            assert item['balance']['state'] == 'unavailable'
            assert item['catalog']['state'] == 'unavailable'
            assert item['secret'] == {'ref': None, 'configured': False, 'masked': None, 'available': None}

        assert (await client.get('/api/v1/admin/providers', headers=USER)).status == 403
        assert (await client.get('/api/v1/admin/providers/agg-a', headers=USER)).status == 403


async def test_r113_02_balance_states_unit_genuine_zero_stale_and_last_known(env, monkeypatch):
    pool, cfg, svc, owner = env
    other = await svc.identity(101)
    await svc.accept(other)
    await sessions(pool, owner, other)

    outcome = {'mode': 'zero'}

    async def fake_probe(config, kind, operation):
        assert operation == 'balance'
        if outcome['mode'] == 'zero':
            return {'state': 'known', 'amount': '0.00', 'currency': 'USD', 'unit': 'credits'}
        raise EgressError('PROBE_UNAVAILABLE')

    monkeypatch.setattr(adapter, 'probe', fake_probe)

    async with runtime_pool(pool) as runtime, TestClient(TestServer(create_app(runtime, cfg)), headers=ADMIN) as client:
        unsup_cfg = example_template('sync_json')
        del unsup_cfg['operations']['balance']
        await create_and_publish(client, 'bal-unsup', title='No Balance Op', config=unsup_cfg)

        bal_unsup = (await (await client.get('/api/v1/admin/providers/bal-unsup/balance')).json())['data']
        assert bal_unsup['state'] == 'unsupported'
        assert bal_unsup['amount'] is None and bal_unsup['currency'] is None and bal_unsup['unit'] is None
        assert bal_unsup['observed_at'] is None and bal_unsup['checked_at'] is None
        assert bal_unsup['synthetic'] is False and bal_unsup['last_known'] is None

        unit_cfg = example_template('sync_json')
        unit_cfg['operations']['balance']['response']['unit'] = ['unit']
        dto = await create_and_publish(client, 'bal-states', title='Balance States', config=unit_cfg)
        path = '/api/v1/admin/providers/bal-states'

        initial = (await (await client.get(path + '/balance')).json())['data']
        assert initial['state'] == 'unavailable'
        assert initial['amount'] is None and initial['unit'] is None and initial['last_known'] is None

        receipt = await post(client, path + '/balance/refresh', {'expected_revision': dto['revision']})
        assert receipt['state'] == 'known' and receipt['amount'] == '0.00' and receipt['unit'] == 'credits'

        known = (await (await client.get(path + '/balance')).json())['data']
        assert known['state'] == 'known'
        assert known['amount'] == '0.00' and known['currency'] == 'USD' and known['unit'] == 'credits'
        assert known['observed_at'] and known['checked_at'] and known['synthetic'] is False and known['last_known'] is None

        outcome['mode'] = 'fail'
        failed_receipt = await post(client, path + '/balance/refresh', {'expected_revision': dto['revision']})
        assert failed_receipt['state'] == 'unavailable' and failed_receipt['error_code'] == 'PROBE_UNAVAILABLE'

        unavailable = (await (await client.get(path + '/balance')).json())['data']
        assert unavailable['state'] == 'unavailable'
        assert unavailable['amount'] is None and unavailable['currency'] is None and unavailable['unit'] is None
        assert unavailable['error_code'] == 'PROBE_UNAVAILABLE'
        assert unavailable['checked_at'] and unavailable['observed_at'] == known['observed_at']
        assert unavailable['last_known'] == {
            'amount': '0.00',
            'currency': 'USD',
            'unit': 'credits',
            'observed_at': known['observed_at'],
            'version_id': dto['published_version'],
        }

        stale_dto = await create_and_publish(client, 'bal-stale', title='Stale Balance', config=unit_cfg)
        old_ts = datetime.now(timezone.utc) - timedelta(minutes=10)
        await pool.execute(
            'INSERT INTO provider_status_observations(id,provider_key,version_id,kind,result,created_at) '
            'VALUES($1,$2,$3,$4,$5::jsonb,$6)',
            uuid4(), 'bal-stale', UUID(stale_dto['published_version']), 'balance',
            json.dumps({'state': 'known', 'amount': '12.50', 'currency': 'USD', 'unit': 'credits'}), old_ts,
        )
        stale = (await (await client.get('/api/v1/admin/providers/bal-stale/balance')).json())['data']
        assert stale['state'] == 'stale'
        assert stale['amount'] == '12.50' and stale['currency'] == 'USD' and stale['unit'] == 'credits'
        assert stale['observed_at'] and stale['last_known'] is None


async def test_r113_03_catalog_revision_stable_model_id_lifecycle_and_guards(env, monkeypatch):
    pool, cfg, svc, owner = env
    other = await svc.identity(101)
    await svc.accept(other)
    await sessions(pool, owner, other)

    responses = []

    async def fake_probe(config, kind, operation):
        assert operation == 'catalog'
        nxt = responses.pop(0)
        if isinstance(nxt, Exception):
            raise nxt
        return nxt

    monkeypatch.setattr(adapter, 'probe', fake_probe)

    async with runtime_pool(pool) as runtime, TestClient(TestServer(create_app(runtime, cfg)), headers=ADMIN) as client:
        unsup_cfg = example_template('sync_json')
        del unsup_cfg['operations']['catalog']
        await create_and_publish(client, 'cat-unsup', title='No Catalog', config=unsup_cfg)
        unsup_status = (await (await client.get('/api/v1/admin/providers/cat-unsup/status')).json())['data']['catalog']
        assert unsup_status['state'] == 'unsupported' and unsup_status['models'] == [] and unsup_status['auto_approved'] is False

        dto_a = await create_and_publish(client, 'cat-a', title='Catalog A')
        dto_b = await create_and_publish(client, 'cat-b', title='Catalog B')
        path_a = '/api/v1/admin/providers/cat-a'
        path_b = '/api/v1/admin/providers/cat-b'

        # Refresh #1: initial models m-1, m-2
        responses.append({'state': 'known', 'models': [
            {'external_model_id': 'm-1', 'display_name': 'Model One'},
            {'external_model_id': 'm-2', 'display_name': 'Model Two'},
        ], 'complete': False})
        r1 = await post(client, path_a + '/catalogue/refresh', {'expected_revision': dto_a['revision']})
        assert r1['catalog_revision'] == '1' and r1['auto_approved'] is False and len(r1['catalog_fingerprint']) == 64
        m_rev1 = {m['external_model_id']: m for m in r1['models']}
        assert set(m_rev1) == {'m-1', 'm-2'}
        stable_m1 = m_rev1['m-1']['stable_model_id']
        stable_m2 = m_rev1['m-2']['stable_model_id']
        assert UUID(stable_m1) != UUID(stable_m2)
        assert all(m['approved'] is False and m['present_in_latest'] is True for m in m_rev1.values())

        # Refresh #2: rename m-1, remove m-2, add m-3
        responses.append({'state': 'known', 'models': [
            {'external_model_id': 'm-1', 'display_name': 'Model One Renamed'},
            {'external_model_id': 'm-3', 'display_name': 'Model Three'},
        ], 'complete': False})
        r2 = await post(client, path_a + '/catalogue/refresh', {'expected_revision': dto_a['revision']})
        assert r2['catalog_revision'] == '2'
        m_rev2 = {m['external_model_id']: m for m in r2['models']}
        assert set(m_rev2) == {'m-1', 'm-3'}
        assert m_rev2['m-1']['stable_model_id'] == stable_m1
        assert m_rev2['m-1']['display_name'] == 'Model One Renamed'
        assert m_rev2['m-1']['first_seen_revision'] == '1' and m_rev2['m-1']['last_seen_revision'] == '2'
        assert m_rev2['m-3']['first_seen_revision'] == '2' and m_rev2['m-3']['last_seen_revision'] == '2'

        status2 = (await (await client.get(path_a + '/status')).json())['data']['catalog']
        assert status2['state'] == 'known' and status2['catalog_revision'] == '2' and status2['auto_approved'] is False
        persisted2 = {m['external_model_id']: m for m in status2['models']}
        assert persisted2['m-2']['stable_model_id'] == stable_m2
        assert persisted2['m-2']['present_in_latest'] is False
        assert persisted2['m-2']['first_seen_revision'] == '1' and persisted2['m-2']['last_seen_revision'] == '1'

        # Refresh #3: m-2 reappears and preserves original stable_model_id
        responses.append({'state': 'known', 'models': [
            {'external_model_id': 'm-1', 'display_name': 'Model One Renamed'},
            {'external_model_id': 'm-2', 'display_name': 'Model Two Back'},
            {'external_model_id': 'm-3', 'display_name': 'Model Three'},
        ], 'complete': False})
        r3 = await post(client, path_a + '/catalogue/refresh', {'expected_revision': dto_a['revision']})
        assert r3['catalog_revision'] == '3'
        m_rev3 = {m['external_model_id']: m for m in r3['models']}
        assert m_rev3['m-2']['stable_model_id'] == stable_m2
        assert m_rev3['m-2']['display_name'] == 'Model Two Back'
        assert m_rev3['m-2']['first_seen_revision'] == '1' and m_rev3['m-2']['last_seen_revision'] == '3'
        assert m_rev3['m-2']['present_in_latest'] is True

        # Second provider with identical external_model_id gets a distinct stable_model_id
        responses.append({'state': 'known', 'models': [
            {'external_model_id': 'm-1', 'display_name': 'Provider B Model One'},
        ], 'complete': False})
        rb = await post(client, path_b + '/catalogue/refresh', {'expected_revision': dto_b['revision']})
        assert rb['catalog_revision'] == '1'
        assert rb['models'][0]['stable_model_id'] != stable_m1

        # Refresh #4 fails: catalog_revision stays 3 and last_known preserves active models
        responses.append(EgressError('PROBE_TIMEOUT'))
        r4 = await post(client, path_a + '/catalogue/refresh', {'expected_revision': dto_a['revision']})
        assert r4['state'] == 'unavailable' and r4['error_code'] == 'PROBE_TIMEOUT'

        status4 = (await (await client.get(path_a + '/status')).json())['data']
        assert status4['provider']['catalog_revision'] == '3'
        cat4 = status4['catalog']
        assert cat4['state'] == 'unavailable' and cat4['models'] == [] and cat4['catalog_revision'] == '3'
        assert cat4['error_code'] == 'PROBE_TIMEOUT' and cat4['auto_approved'] is False
        assert cat4['last_known']['catalog_revision'] == '3'
        lk_ids = {m['external_model_id']: m['stable_model_id'] for m in cat4['last_known']['models']}
        assert lk_ids['m-1'] == stable_m1 and lk_ids['m-2'] == stable_m2 and set(lk_ids) == {'m-1', 'm-2', 'm-3'}

        # Runtime ACL and owner-level trigger guards both protect stable_model_id & rows
        async with runtime.acquire() as c:
            with pytest.raises(asyncpg.InsufficientPrivilegeError):
                await c.execute('DELETE FROM provider_catalog_models')
            with pytest.raises(asyncpg.InsufficientPrivilegeError):
                await c.execute('UPDATE provider_catalog_models SET stable_model_id=$1 WHERE provider_key=$2', uuid4(), 'cat-a')
            with pytest.raises(asyncpg.InsufficientPrivilegeError):
                await c.execute("UPDATE provider_catalog_models SET external_model_id='tampered' WHERE provider_key=$1", 'cat-a')
            with pytest.raises(asyncpg.InsufficientPrivilegeError):
                await c.execute('UPDATE provider_catalog_models SET first_seen_revision=99 WHERE provider_key=$1', 'cat-a')

        with pytest.raises(asyncpg.RaiseError):
            await pool.execute("DELETE FROM provider_catalog_models WHERE provider_key='cat-a'")
        with pytest.raises(asyncpg.RaiseError):
            await pool.execute("UPDATE provider_catalog_models SET stable_model_id=$1 WHERE provider_key='cat-a' AND external_model_id='m-1'", uuid4())
        with pytest.raises(asyncpg.RaiseError):
            await pool.execute("UPDATE provider_catalog_models SET provider_key='cat-b' WHERE provider_key='cat-a' AND external_model_id='m-1'")
        with pytest.raises(asyncpg.RaiseError):
            await pool.execute("UPDATE provider_catalog_models SET external_model_id='tampered' WHERE provider_key='cat-a' AND external_model_id='m-1'")
        with pytest.raises(asyncpg.RaiseError):
            await pool.execute("UPDATE provider_catalog_models SET first_seen_revision=99 WHERE provider_key='cat-a' AND external_model_id='m-1'")
        with pytest.raises(asyncpg.RaiseError):
            await pool.execute("UPDATE provider_catalog_models SET first_seen_at=now() - interval '1 day' WHERE provider_key='cat-a' AND external_model_id='m-1'")


async def test_r113_04_disable_and_archive_block_new_bindings_preserve_history_and_works(env, monkeypatch):
    pool, cfg, svc, owner = env
    other = await svc.identity(101)
    await svc.accept(other)
    await sessions(pool, owner, other)

    work_id = uuid4()
    owned_bytes = b'\x89PNG\r\n\x1a\nr113-owned-work-bytes'
    await pool.execute(
        "INSERT INTO image_works(id,update_id,user_id,model_id,prompt,image,filename,created_at) "
        "VALUES($1,$2,$3,'fixture-image','Historical work prompt',$4,'historical.png',now())",
        work_id, -(work_id.int % 10**15), other, owned_bytes,
    )

    async def fake_probe(config, kind, operation):
        if operation == 'balance':
            return {'state': 'known', 'amount': '42.00', 'currency': 'USD', 'unit': 'USD'}
        return {'state': 'known', 'models': [{'external_model_id': 'hist-1', 'display_name': 'Historical Model'}], 'complete': False}

    monkeypatch.setattr(adapter, 'probe', fake_probe)

    async with runtime_pool(pool) as runtime, TestClient(TestServer(create_app(runtime, cfg)), headers=ADMIN) as client:
        dto = await create_and_publish(client, 'life-1', title='Lifecycle Aggregator')
        pub_ver = dto['published_version']
        path = '/api/v1/admin/providers/life-1'
        await post(client, path + '/balance/refresh', {'expected_revision': dto['revision']})
        await post(client, path + '/catalogue/refresh', {'expected_revision': dto['revision']})

        # Disable blocks new bindings & refresh, preserves historical_binding & read endpoints
        disabled = await post(client, path + '/disable', {'expected_revision': dto['revision'], 'reason': 'Pause binding'})
        assert disabled['state'] == 'disabled' and disabled['enabled'] is False and disabled['archived'] is False

        reg = ProviderRegistry()
        async with runtime.acquire() as c:
            with pytest.raises(core.RegistryError, match='PROVIDER_DISABLED'):
                await reg.configured_binding(c, 'life-1')
            hist = await reg.historical_binding(c, 'life-1')
            assert hist['id'] == pub_ver and hist['binding_id'] == 'life-1'
            assert (await reg.historical_binding(c, 'life-1', pub_ver))['id'] == pub_ver

        r_dis_ref = await client.post(path + '/balance/refresh', json={'expected_revision': disabled['revision']}, headers={'Idempotency-Key': str(uuid4())})
        assert r_dis_ref.status == 409 and (await r_dis_ref.json())['error']['code'] == 'PROVIDER_DISABLED'
        assert (await client.get(path + '/versions')).status == 200
        assert (await (await client.get(path + '/balance')).json())['data']['amount'] == '42.00'
        assert (await (await client.get(path + '/status')).json())['data']['catalog']['catalog_revision'] == '1'

        # Re-enable, then archive
        enabled = await post(client, path + '/enable', {'expected_revision': disabled['revision'], 'reason': 'Resume before archive'})
        archived = await post(client, path + '/archive', {'expected_revision': enabled['revision'], 'reason': 'Retire aggregator binding'})
        assert archived['state'] == 'archived' and archived['archived'] is True and archived['enabled'] is False and archived['executable'] is False

        async with runtime.acquire() as c:
            with pytest.raises(core.RegistryError, match='PROVIDER_ARCHIVED'):
                await reg.configured_binding(c, 'life-1')
            hist_arch = await reg.historical_binding(c, 'life-1')
            assert hist_arch['id'] == pub_ver and hist_arch['binding_id'] == 'life-1'
            assert (await reg.historical_binding(c, 'life-1', pub_ver))['id'] == pub_ver

        for suffix, payload in (
            ('/balance/refresh', {'expected_revision': archived['revision']}),
            ('/catalogue/refresh', {'expected_revision': archived['revision']}),
            ('/enable', {'expected_revision': archived['revision'], 'reason': 'Cannot unarchive'}),
        ):
            resp = await client.post(path + suffix, json=payload, headers={'Idempotency-Key': str(uuid4())})
            assert resp.status == 409 and (await resp.json())['error']['code'] == 'PROVIDER_ARCHIVED'

        versions_resp = (await (await client.get(path + '/versions')).json())['data']
        assert any(a['action'] == 'provider.archive' for a in versions_resp['audit'])
        assert len(versions_resp['items']) >= 1
        assert (await (await client.get(path + '/balance')).json())['data']['amount'] == '42.00'
        assert (await (await client.get(path + '/status')).json())['data']['catalog']['models'][0]['external_model_id'] == 'hist-1'

        # Owned image_works remain listed and downloadable with intact bytes
        works_resp = await client.get('/api/v1/works?kind=image', headers=USER)
        assert works_resp.status == 200
        works = await works_resp.json()
        assert any(w['id'] == str(work_id) for w in works['items'])
        media_resp = await client.get(f'/api/v1/works/image/{work_id}', headers=USER)
        assert media_resp.status == 200 and await media_resp.read() == owned_bytes


async def test_r113_05_masked_secret_redaction_and_restart_read_model(env, monkeypatch):
    pool, cfg, svc, owner = env
    other = await svc.identity(101)
    await svc.accept(other)
    await sessions(pool, owner, other)

    sentinel = 'r113-sentinel-secret-do-not-leak-987654321'
    monkeypatch.setenv('CLODEX_API_KEY', sentinel)
    monkeypatch.delenv('ANYMODEL_API_KEY', raising=False)

    async def fake_probe(config, kind, operation):
        if operation == 'balance':
            return {'state': 'known', 'amount': '7.50', 'currency': 'USD', 'unit': 'USD'}
        return {'state': 'known', 'models': [{'external_model_id': 'sec-m1', 'display_name': 'Secured Model'}], 'complete': False}

    monkeypatch.setattr(adapter, 'probe', fake_probe)

    async with runtime_pool(pool) as runtime:
        async with TestClient(TestServer(create_app(runtime, cfg)), headers=ADMIN) as client:
            sec_cfg = example_template('sync_json')
            sec_cfg.update(base_url='https://clodex.xyz', secret_ref='CLODEX_API_KEY', auth={'scheme': 'bearer'})
            dto = await create_and_publish(client, 'sec-1', title='Secured Aggregator', config=sec_cfg)
            assert dto['secret'] == {'ref': 'CLODEX_API_KEY', 'configured': True, 'masked': '[server-side]', 'available': True}

            unset_cfg = example_template('sync_json')
            unset_cfg.update(base_url='https://anymodel.org', secret_ref='ANYMODEL_API_KEY', auth={'scheme': 'bearer'})
            dto_unset = await post(client, '/api/v1/admin/providers', body('sync_json', 'sec-unset') | {'config': unset_cfg})
            assert dto_unset['secret'] == {'ref': 'ANYMODEL_API_KEY', 'configured': True, 'masked': '[server-side]', 'available': False}

            dto_none = await post(client, '/api/v1/admin/providers', body('sync_json', 'sec-none'))
            assert dto_none['secret'] == {'ref': None, 'configured': False, 'masked': None, 'available': None}

            path = '/api/v1/admin/providers/sec-1'
            cat_receipt = await post(client, path + '/catalogue/refresh', {'expected_revision': dto['revision']})
            bal_receipt = await post(client, path + '/balance/refresh', {'expected_revision': dto['revision']})
            stable_id = cat_receipt['models'][0]['stable_model_id']
            assert bal_receipt['amount'] == '7.50'

            # Verify sentinel never leaks in any normal or error response
            blobs = []
            for ep in ('/api/v1/admin/providers', path, path + '/versions', path + '/status', path + '/balance'):
                r = await client.get(ep)
                assert r.status == 200
                blobs.append(await r.text())
            err_resp = await client.post(path + '/balance/refresh', json={'expected_revision': '999'}, headers={'Idempotency-Key': str(uuid4())})
            assert err_resp.status == 409
            blobs.append(await err_resp.text())
            assert all(sentinel not in b for b in blobs)

            before_status = (await (await client.get(path + '/status')).json())['data']

        # Restart read-model: brand-new aiohttp app and fresh ProviderRegistry()
        fresh_registry = ProviderRegistry()
        async with TestClient(TestServer(create_app(runtime, cfg)), headers=ADMIN) as restarted:
            restarted_list = (await (await restarted.get('/api/v1/admin/providers')).json())['data']
            sec_item = next(i for i in restarted_list['items'] if i['binding_id'] == 'sec-1')
            assert sec_item['catalog_revision'] == '1'
            assert sec_item['balance']['state'] == 'known' and sec_item['balance']['amount'] == '7.50'
            assert sec_item['catalog']['models'][0]['stable_model_id'] == stable_id
            assert sec_item['secret'] == {'ref': 'CLODEX_API_KEY', 'configured': True, 'masked': '[server-side]', 'available': True}

            after_status = (await (await restarted.get('/api/v1/admin/providers/sec-1/status')).json())['data']
            assert after_status['catalog']['catalog_revision'] == before_status['catalog']['catalog_revision'] == '1'
            assert after_status['catalog']['models'][0]['stable_model_id'] == stable_id
            assert after_status['balance']['observed_at'] == before_status['balance']['observed_at']
            assert sentinel not in json.dumps(after_status) and sentinel not in json.dumps(restarted_list)

        async with runtime.acquire() as c:
            assert (await fresh_registry.configured_binding(c, 'sec-1'))['id'] == dto['published_version']
            assert (await fresh_registry.historical_binding(c, 'sec-1'))['id'] == dto['published_version']
