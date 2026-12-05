"""R1-14 backend tests: canonical bindings, FieldSpec capabilities, studio/route switches, snapshots, and zero paid fallback."""
import asyncio
from contextlib import nullcontext
from copy import deepcopy
from dataclasses import replace
from datetime import datetime, timedelta, timezone
from decimal import Decimal
import json
from pathlib import Path
from unittest.mock import AsyncMock
from uuid import UUID, uuid4

import asyncpg
import httpx
import pytest
from aiohttp.test_utils import TestClient, TestServer

from elevenbot.aggregate import make_snapshot
from elevenbot.config import Config
from elevenbot.core import Rejected
from elevenbot.discovery import SnapshotStore
from elevenbot.model_capabilities import (
    SAFE_MIME_ALLOWLIST,
    build_form_preview,
    normalize_inputs,
    validate_r14_schema,
    validate_schema,
    validate_submission_inputs,
)
from elevenbot.operations_read_model import read_operations_report
from elevenbot.pricing import NoProviderPrice, ProviderCost, Request
from elevenbot.providers import UnknownOutcome
from elevenbot.r112_templates import example_template
from elevenbot.r114_routing import (
    RoutingError,
    assert_no_paid_fallback_after_unknown,
    get_job_snapshot,
    resolve_route,
)
from elevenbot.task_wallet import settle_task_tokens
from elevenbot.telegram import TelegramApp
from miniapp.backend.web import create_app
from test_admin_access import event
from test_provider_extensibility import app_with_fixture
from test_r111_integration import ADMIN, USER, runtime_pool, sessions
from test_ui import Bot


def _sample_r14_schema():
    return {
        'adapter_modes': ['sync_json', 'multipart'],
        'properties': {
            'prompt_style': {
                'type': 'string',
                'label': 'Стиль',
                'min_length': 2,
                'max_length': 40,
                'default': 'cinematic',
            },
            'aspect_ratio': {
                'type': 'enum',
                'label': 'Соотношение сторон',
                'values': ['1:1', '16:9', '9:16'],
                'default': '1:1',
            },
            'steps': {
                'type': 'integer',
                'minimum': 1,
                'maximum': 50,
                'default': 20,
            },
            'guidance': {
                'type': 'number',
                'minimum': 0.5,
                'maximum': 15.0,
                'default': 7.5,
            },
            'enhance': {
                'type': 'boolean',
                'default': False,
                'incompatible_with': ['fast_mode'],
            },
            'fast_mode': {
                'type': 'boolean',
                'incompatible_with': ['enhance'],
                'adapter_modes': ['sync_json'],
            },
            'reference_images': {
                'type': 'files',
                'label': 'Референс',
                'allowed_mime': ['image/png', 'image/jpeg'],
                'max_size_bytes': 1024 * 1024,
                'min_count': 0,
                'max_count': 2,
                'required_file': False,
            },
        },
        'required': ['aspect_ratio'],
    }


async def _admin_req(client, method, path, payload=None, *, idem=True, expected=200):
    headers = {'Idempotency-Key': str(uuid4())} if idem else {}
    resp = await getattr(client, method)(path, json=payload, headers=headers)
    assert resp.status == expected, f'{method.upper()} {path} -> {resp.status}: {await resp.text()}'
    if expected == 204:
        return None
    body = await resp.json()
    assert 'data' in body and body.get('request_id')
    return body['data']


# ---------------------------------------------------------------------------
# Unit & Mocked-App Tests (runnable without disposable PostgreSQL)
# ---------------------------------------------------------------------------

def test_r114_02_fieldspec_schema_validation_normalization_and_preview():
    schema = _sample_r14_schema()
    clean = validate_r14_schema(schema)
    assert set(clean['properties']) == set(schema['properties'])

    # Defaults applied when optional fields omitted; incompatible default skipped when peer supplied.
    norm = normalize_inputs(clean, {'aspect_ratio': '16:9', 'fast_mode': True}, mode='sync_json')
    assert norm == {
        'prompt_style': 'cinematic',
        'aspect_ratio': '16:9',
        'steps': 20,
        'guidance': 7.5,
        'fast_mode': True,
    }

    # Incompatible explicit combination rejected symmetrically.
    with pytest.raises(Rejected):
        normalize_inputs(clean, {'aspect_ratio': '1:1', 'enhance': True, 'fast_mode': True}, mode='sync_json')

    # Adapter mode restriction rejected at both top-level and field-level.
    with pytest.raises(Rejected):
        normalize_inputs(clean, {'aspect_ratio': '1:1'}, mode='async_json')
    with pytest.raises(Rejected):
        normalize_inputs(clean, {'aspect_ratio': '1:1', 'fast_mode': True}, mode='multipart')

    # Unknown parameter rejected.
    with pytest.raises(Rejected):
        normalize_inputs(clean, {'aspect_ratio': '1:1', 'injected': 1})

    # Build deterministic dynamic form preview without launching generation.
    preview = build_form_preview(clean)
    assert preview['field_count'] == len(schema['properties'])
    assert preview['has_files'] is True
    assert preview['required'] == ['aspect_ratio']
    by_name = {f['name']: f for f in preview['fields']}
    assert by_name['aspect_ratio']['required'] is True
    assert by_name['reference_images']['constraints']['allowed_mime'] == ['image/png', 'image/jpeg']

    # Invalid schemas strictly rejected.
    invalid_schemas = [
        {'properties': {'x': {'type': 'object'}}, 'required': []},
        {'properties': {'x': {'type': 'integer', 'unknown_prop': 1}}, 'required': []},
        {'properties': {'x': {'type': 'integer', 'minimum': 5, 'maximum': 1}}, 'required': []},
        {'properties': {'x': {'type': 'integer', 'minimum': 1, 'maximum': 5, 'default': 9}}, 'required': []},
        {'properties': {'x': {'type': 'integer', 'default': True}}, 'required': []},
        {'properties': {'x': {'type': 'number', 'default': float('nan')}}, 'required': []},
        {'properties': {'x': {'type': 'enum', 'values': []}}, 'required': []},
        {'properties': {'x': {'type': 'enum', 'values': ['a', 'b'], 'default': 'c'}}, 'required': []},
        {'properties': {'x': {'type': 'files', 'allowed_mime': ['text/html'], 'max_size_bytes': 100}}, 'required': []},
        {'properties': {'x': {'type': 'files', 'allowed_mime': ['image/png'], 'max_size_bytes': 99_999_999}}, 'required': []},
        {'properties': {'x': {'type': 'files', 'allowed_mime': ['image/png'], 'max_size_bytes': 1024, 'min_count': 3, 'max_count': 1}}, 'required': []},
        {'properties': {'a': {'type': 'boolean', 'incompatible_with': ['b']}, 'b': {'type': 'boolean'}}, 'required': ['a', 'b']},
        {'properties': {'a': {'type': 'boolean', 'incompatible_with': ['a']}}, 'required': []},
        {'properties': {}, 'required': [], 'extra_top': 1},
    ]
    for bad in invalid_schemas:
        with pytest.raises(Rejected):
            validate_r14_schema(bad)

    # Legacy FT019 validate_schema remains strict integer-only for backward compatibility.
    assert SAFE_MIME_ALLOWLIST == {'image/png', 'image/jpeg', 'image/gif', 'video/mp4', 'audio/wav', 'audio/mpeg'}
    with pytest.raises(Rejected):
        validate_schema({'properties': {'s': {'type': 'string'}}, 'required': []})


async def test_r114_02_shared_submission_validator_magic_bytes_size_and_ownership():
    owner_id = uuid4()
    other_id = uuid4()
    schema = {
        'properties': {
            'ref_img': {
                'type': 'files',
                'allowed_mime': ['image/png'],
                'max_size_bytes': 64,
                'min_count': 1,
                'max_count': 2,
                'required_file': True,
            },
        },
        'required': ['ref_img'],
    }
    png_bytes = b'\x89PNG\r\n\x1a\n' + b'\x00' * 16
    spoofed_html_named_png = b'<html><script>alert(1)</script></html>'
    oversized_png = b'\x89PNG\r\n\x1a\n' + b'\x00' * 100
    store = {
        'image:owned-ok': {'user_id': owner_id, 'data': png_bytes},
        'image:spoof.png': {'user_id': owner_id, 'data': spoofed_html_named_png},
        'image:too-big.png': {'user_id': owner_id, 'data': oversized_png},
        'image:foreign.png': {'user_id': other_id, 'data': png_bytes},
    }

    async def resolver(conn, user, ref):
        return store.get(ref)

    cfg = Config(token='fixture')
    ok = await validate_submission_inputs(None, cfg, owner_id, schema, {'ref_img': ['image:owned-ok']}, upload_resolver=resolver)
    assert len(ok['ref_img']) == 1
    assert ok['ref_img'][0]['mime'] == 'image/png'
    assert ok['ref_img'][0]['size_bytes'] == len(png_bytes)
    assert 'data' not in ok['ref_img'][0]

    # Spoofed extension/content rejected by magic-byte inspection.
    with pytest.raises(Rejected):
        await validate_submission_inputs(None, cfg, owner_id, schema, {'ref_img': ['image:spoof.png']}, upload_resolver=resolver)
    # Oversize rejected.
    with pytest.raises(Rejected):
        await validate_submission_inputs(None, cfg, owner_id, schema, {'ref_img': ['image:too-big.png']}, upload_resolver=resolver)
    # Foreign ownership rejected.
    with pytest.raises(Rejected):
        await validate_submission_inputs(None, cfg, owner_id, schema, {'ref_img': ['image:foreign.png']}, upload_resolver=resolver)
    # Missing required file rejected.
    with pytest.raises(Rejected):
        await validate_submission_inputs(None, cfg, owner_id, schema, {}, upload_resolver=resolver)
    # Count exceeding max_count rejected.
    with pytest.raises(Rejected):
        await validate_submission_inputs(
            None, cfg, owner_id, schema,
            {'ref_img': ['image:owned-ok', 'image:owned-ok', 'image:owned-ok']},
            upload_resolver=resolver,
        )


async def test_r114_05_zero_paid_fallback_guard_and_unauthenticated_isolation():
    for state in ('uncertain', 'unknown', 'unknown_outcome', 'timeout'):
        with pytest.raises(RoutingError) as exc:
            assert_no_paid_fallback_after_unknown(state)
        assert exc.value.code == 'PAID_FALLBACK_FORBIDDEN' and exc.value.status == 409
    assert assert_no_paid_fallback_after_unknown('rejected') is False

    class NoDatabase:
        def acquire(self):
            raise AssertionError('unauthenticated request reached database')

    app = create_app(NoDatabase(), Config(token='fixture'))
    async with TestClient(TestServer(app), headers={'Host': 'flowgen.jcmir.ru', 'Origin': 'https://flowgen.jcmir.ru'}) as client:
        # Admin JS asset is strictly blocked on USER origin.
        assert (await client.get('/assets/r114-routing.js')).status == 404
        # Unauthenticated R1-14 endpoints return 401 JSON envelope without touching DB.
        r_user = await client.get(f'/api/v1/models/{uuid4()}/capabilities')
        assert r_user.status == 401
        assert (await r_user.json())['error']['code'] == 'AUTH_REQUIRED'

        admin_hdrs = {'Host': 'admin.flowgen.jcmir.ru', 'Origin': 'https://admin.flowgen.jcmir.ru'}
        for path in ('/api/v1/admin/models', f'/api/v1/admin/models/{uuid4()}', '/api/v1/admin/routes', '/api/v1/admin/routes/image'):
            r = await client.get(path, headers=admin_hdrs)
            assert r.status == 401
            assert (await r.json())['error']['code'] == 'AUTH_REQUIRED'


def test_r114_migration_078_and_runtime_acl_invariants():
    root = Path(__file__).resolve().parents[1]
    sql = (root / 'migrations' / '078_r114_routing_capabilities.sql').read_text(encoding='utf8')
    acl = (root / 'src' / 'elevenbot' / 'r1_runtime_acl.py').read_text(encoding='utf8')
    for token in (
        'approved_models_binding_id_key',
        "md5('r114-binding:'",
        'r114_approved_models_defaults',
        'model_capability_versions_r114_guard',
        'r114_capability_previews',
        'r114_capability_audit',
        'r114_studio_route_heads',
        'generation_route_versions',
        'generation_route_one_published',
        'CHECK (allow_paid_fallback_after_unknown = false)',
        'r114_route_previews',
        'r114_route_audit',
        'r114_admin_operations',
        'r114_job_snapshots',
        'elevenbot_app',
    ):
        assert token in sql, f'Missing expected migration 078 token: {token}'
    for tbl in (
        'r114_capability_previews',
        'r114_capability_audit',
        'r114_route_previews',
        'r114_route_audit',
        'r114_admin_operations',
        'r114_job_snapshots',
        'r114_studio_route_heads',
        'generation_route_versions',
        'model_capability_versions',
    ):
        assert tbl in acl, f'Missing runtime ACL entry for {tbl}'


async def test_r114_http_routes_envelopes_and_error_mapping(monkeypatch):
    """Exercise all 21 R1-14 HTTP routes, status codes, and JSON envelopes via mocked pool/core."""
    from contextlib import asynccontextmanager
    from elevenbot import model_visibility as vis_mod
    from elevenbot import r114_routing as core_mod

    actor_id = uuid4()
    bid = str(uuid4())
    ver_id = str(uuid4())
    prev_id = str(uuid4())
    req_uuid = str(uuid4())

    class FakeConn:
        async def execute(self, *args, **kwargs):
            return 'OK'

        async def fetchval(self, sql, *args):
            if 'miniapp_sessions' in sql:
                return actor_id
            if 'identities' in sql:
                return 100
            return True

        @asynccontextmanager
        async def transaction(self):
            yield

    class FakePool:
        @asynccontextmanager
        async def acquire(self):
            yield FakeConn()

    # Patch admission, authority, service.authorize, and core/visibility methods for unit HTTP verification.
    import elevenbot.admission as adm_mod
    import elevenbot.admin_authority as auth_mod
    from elevenbot.core import Service

    monkeypatch.setattr(adm_mod, 'is_admitted', AsyncMock(return_value=True))
    monkeypatch.setattr(auth_mod, 'current_capabilities', AsyncMock(return_value={'role': 'ADMIN', 'capabilities': ['settings.visibility'], 'protected_owner': True}))
    monkeypatch.setattr(Service, 'authorize', AsyncMock(return_value=None))

    monkeypatch.setattr(core_mod, 'get_user_model_capabilities', AsyncMock(return_value={'binding_id': bid, 'input_schema': None}))
    monkeypatch.setattr(core_mod, 'list_models', AsyncMock(return_value={'items': [{'binding_id': bid}], 'next_cursor': None}))
    monkeypatch.setattr(core_mod, 'get_model', AsyncMock(return_value={'binding_id': bid, 'category': 'image'}))
    monkeypatch.setattr(core_mod, 'get_model_capabilities', AsyncMock(return_value={'binding_id': bid, 'revision': '0'}))
    monkeypatch.setattr(core_mod, 'save_capability_draft', AsyncMock(return_value={'binding_id': bid, 'revision': '1', 'draft_version': ver_id}))
    monkeypatch.setattr(core_mod, 'discard_capability_draft', AsyncMock(return_value={'binding_id': bid, 'revision': '2'}))
    monkeypatch.setattr(core_mod, 'preview_capabilities', AsyncMock(return_value={'preview_id': prev_id, 'fingerprint': 'a' * 64, 'revision': '1'}))
    monkeypatch.setattr(core_mod, 'publish_capabilities', AsyncMock(return_value={'binding_id': bid, 'revision': '2', 'published_version': ver_id}))
    monkeypatch.setattr(core_mod, 'capability_versions', AsyncMock(return_value={'items': [], 'audit': [], 'next_cursor': None}))
    monkeypatch.setattr(core_mod, 'rollback_capabilities', AsyncMock(return_value={'binding_id': bid, 'revision': '3', 'published_version': ver_id}))
    monkeypatch.setattr(core_mod, 'resolve_model_key', AsyncMock(return_value={
        'binding_id': UUID(bid), 'provider': 'clodex', 'model_id': 'flux-schnell',
        'operation': 'images.generate', 'title': 'FLUX', 'visibility': 'VISIBLE', 'visibility_version': 0,
    }))
    monkeypatch.setattr(vis_mod, 'preview', AsyncMock(return_value={'visibility': 'VISIBLE', 'desired_visibility': 'HIDDEN', 'version': 0}))
    monkeypatch.setattr(vis_mod, 'confirm', AsyncMock(return_value={'visibility': 'HIDDEN', 'version': 1}))

    monkeypatch.setattr(core_mod, 'list_routes', AsyncMock(return_value={'items': [{'category': 'image'}], 'next_cursor': None}))
    monkeypatch.setattr(core_mod, 'create_route', AsyncMock(return_value={'category': 'image', 'revision': '1', 'draft_version': ver_id}))
    monkeypatch.setattr(core_mod, 'get_route', AsyncMock(return_value={'revision': '1', 'studio_enabled': True}))
    monkeypatch.setattr(core_mod, 'save_route_draft', AsyncMock(return_value={'category': 'image', 'revision': '1', 'draft_version': ver_id}))
    monkeypatch.setattr(core_mod, 'discard_route_draft', AsyncMock(return_value={'category': 'image', 'revision': '2'}))
    monkeypatch.setattr(core_mod, 'preview_route', AsyncMock(return_value={'preview_id': prev_id, 'fingerprint': 'b' * 64, 'revision': '1'}))
    monkeypatch.setattr(core_mod, 'publish_route', AsyncMock(return_value={'revision': '2', 'studio_enabled': True}))
    monkeypatch.setattr(core_mod, 'route_versions', AsyncMock(return_value={'items': [], 'audit': [], 'next_cursor': None}))
    monkeypatch.setattr(core_mod, 'rollback_route', AsyncMock(return_value={'revision': '3', 'studio_enabled': True}))

    app = create_app(FakePool(), Config(token='fixture'))
    async with TestClient(TestServer(app), headers=ADMIN) as client:
        # User capability read on USER origin
        r = await client.get(f'/api/v1/models/{bid}/capabilities', headers=USER)
        assert r.status == 200 and (await r.json())['data']['binding_id'] == bid

        # Admin models + capabilities + visibility routes
        assert (await _admin_req(client, 'get', '/api/v1/admin/models?category=image&limit=10', idem=False))['items'][0]['binding_id'] == bid
        assert (await _admin_req(client, 'get', f'/api/v1/admin/models/{bid}', idem=False))['binding_id'] == bid
        assert (await _admin_req(client, 'get', f'/api/v1/admin/models/{bid}/capabilities', idem=False))['revision'] == '0'
        assert (await _admin_req(client, 'put', f'/api/v1/admin/models/{bid}/capabilities/draft', {'schema': {'properties': {}, 'required': []}, 'expected_revision': '0', 'reason': 'draft'}))['revision'] == '1'
        await _admin_req(client, 'delete', f'/api/v1/admin/models/{bid}/capabilities/draft', {'expected_revision': '1', 'reason': 'discard'}, idem=False, expected=204)
        assert (await _admin_req(client, 'post', f'/api/v1/admin/models/{bid}/capabilities/preview', {'draft_version': ver_id, 'expected_revision': '1'}, idem=False))['preview_id'] == prev_id
        assert (await _admin_req(client, 'post', f'/api/v1/admin/models/{bid}/capabilities/publish', {'preview_id': prev_id, 'fingerprint': 'a' * 64, 'expected_revision': '1', 'reason': 'pub'}))['revision'] == '2'
        assert (await _admin_req(client, 'get', f'/api/v1/admin/models/{bid}/capabilities/versions', idem=False))['items'] == []
        assert (await _admin_req(client, 'post', f'/api/v1/admin/models/{bid}/capabilities/rollback', {'source_version': ver_id, 'expected_revision': '2', 'reason': 'rb'}))['revision'] == '3'
        assert (await _admin_req(client, 'post', f'/api/v1/admin/models/{bid}/visibility/preview', {'visible': False, 'expected_revision': '0', 'reason': 'hide'}, idem=False))['desired_visibility'] == 'HIDDEN'
        assert (await _admin_req(client, 'post', f'/api/v1/admin/models/{bid}/visibility/confirm', {'visible': False, 'expected_revision': '0', 'request_id': req_uuid}, idem=False))['visibility'] == 'HIDDEN'

        # Admin routes lifecycle
        assert (await _admin_req(client, 'get', '/api/v1/admin/routes', idem=False))['items'][0]['category'] == 'image'
        assert (await _admin_req(client, 'post', '/api/v1/admin/routes', {'category': 'image', 'enabled': True, 'ordered_binding_ids': [bid], 'expected_revision': '0', 'reason': 'create'}, expected=201))['revision'] == '1'
        assert (await _admin_req(client, 'get', '/api/v1/admin/routes/image', idem=False))['studio_enabled'] is True
        assert (await _admin_req(client, 'put', '/api/v1/admin/routes/image/draft', {'enabled': True, 'ordered_binding_ids': [bid], 'expected_revision': '0', 'reason': 'draft'}))['revision'] == '1'
        await _admin_req(client, 'delete', '/api/v1/admin/routes/image/draft', {'expected_revision': '1', 'reason': 'discard'}, idem=False, expected=204)
        assert (await _admin_req(client, 'post', '/api/v1/admin/routes/image/preview', {'draft_version': ver_id, 'expected_revision': '1'}, idem=False))['preview_id'] == prev_id
        assert (await _admin_req(client, 'post', '/api/v1/admin/routes/image/publish', {'preview_id': prev_id, 'fingerprint': 'b' * 64, 'expected_revision': '1', 'reason': 'pub'}))['revision'] == '2'
        assert (await _admin_req(client, 'get', '/api/v1/admin/routes/image/versions', idem=False))['items'] == []
        assert (await _admin_req(client, 'post', '/api/v1/admin/routes/image/rollback', {'source_version': ver_id, 'expected_revision': '2', 'reason': 'rb'}))['revision'] == '3'

        # Error envelope mappings: 409, 404, 422, 503
        monkeypatch.setattr(core_mod, 'get_route', AsyncMock(side_effect=RoutingError('NOT_FOUND', 'Not found', 404)))
        r404 = await client.get('/api/v1/admin/routes/image')
        assert r404.status == 404 and (await r404.json())['error']['code'] == 'NOT_FOUND'

        monkeypatch.setattr(core_mod, 'publish_route', AsyncMock(side_effect=RoutingError('STALE_REVISION', 'Stale', 409)))
        r409 = await client.post('/api/v1/admin/routes/image/publish', json={'preview_id': prev_id, 'fingerprint': 'b' * 64, 'expected_revision': '0', 'reason': 'stale'}, headers={'Idempotency-Key': str(uuid4())})
        assert r409.status == 409 and (await r409.json())['error']['code'] == 'STALE_REVISION'

        # Missing Idempotency-Key -> 422
        r422 = await client.post('/api/v1/admin/routes/image/publish', json={'preview_id': prev_id, 'fingerprint': 'b' * 64, 'expected_revision': '0', 'reason': 'no key'})
        assert r422.status == 422 and (await r422.json())['error']['code'] == 'INVALID_IDEMPOTENCY_KEY'

        monkeypatch.setattr(core_mod, 'list_routes', AsyncMock(side_effect=TimeoutError('db down')))
        r503 = await client.get('/api/v1/admin/routes')
        assert r503.status == 503 and (await r503.json())['error']['retryable'] is True


# ---------------------------------------------------------------------------
# Full Disposable PostgreSQL + Loopback HTTP Integration Tests
# ---------------------------------------------------------------------------

async def test_r114_01_canonical_bindings_duplicate_titles_no_auto_approve_and_user_caps(env):
    pool, cfg, svc, owner = env
    other = await svc.identity(101)
    await svc.accept(other)
    await sessions(pool, owner, other)

    # Seed two different provider models sharing the EXACT same display title.
    await pool.execute("INSERT INTO approved_models VALUES('prov_alpha','img/shared','images.generate','Duplicate Studio Title')")
    await pool.execute("INSERT INTO approved_models VALUES('prov_beta','img/shared','images.generate','Duplicate Studio Title')")

    # Seed an unapproved provider_catalog_models row; must NEVER be auto-approved.
    await pool.execute(
        "INSERT INTO provider_registry_heads(provider_key,revision,enabled,archived,catalog_revision,created_by) VALUES('prov_alpha',1,true,false,1,$1)",
        owner,
    )
    await pool.execute(
        "INSERT INTO provider_catalog_models(stable_model_id,provider_key,external_model_id,display_name,first_seen_revision,last_seen_revision,present_in_latest) "
        "VALUES($1,'prov_alpha','unapproved/ext-model','Unapproved Catalog Entry',1,1,true)",
        uuid4(),
    )

    async with runtime_pool(pool) as runtime, TestClient(TestServer(create_app(runtime, cfg)), headers=ADMIN) as client:
        # Non-admin USER strictly denied on all admin endpoints.
        assert (await client.get('/api/v1/admin/models', headers=USER)).status == 403
        assert (await client.get('/api/v1/admin/routes', headers=USER)).status == 403

        data = await _admin_req(client, 'get', '/api/v1/admin/models?category=image&limit=50', idem=False)
        dups = [m for m in data['items'] if m['display_name'] == 'Duplicate Studio Title']
        assert len(dups) == 2
        assert dups[0]['binding_id'] != dups[1]['binding_id']
        assert {m['provider'] for m in dups} == {'prov_alpha', 'prov_beta'}
        assert all(m['allow_auto_approve'] is False for m in data['items'])
        assert not any(m['model_id'] == 'unapproved/ext-model' for m in data['items'])

        # Cursor pagination works deterministically.
        page1 = await _admin_req(client, 'get', '/api/v1/admin/models?category=image&limit=1', idem=False)
        assert len(page1['items']) == 1 and page1['next_cursor']
        page2 = await _admin_req(client, 'get', f"/api/v1/admin/models?category=image&limit=1&cursor={page1['next_cursor']}", idem=False)
        assert len(page2['items']) == 1 and page2['items'][0]['binding_id'] != page1['items'][0]['binding_id']

        # Authenticated USER can read published capabilities of visible active model.
        bid_alpha = next(m['binding_id'] for m in dups if m['provider'] == 'prov_alpha')
        r_ok = await client.get(f'/api/v1/models/{bid_alpha}/capabilities', headers=USER)
        assert r_ok.status == 200
        assert (await r_ok.json())['data']['binding_id'] == bid_alpha

        # Unknown binding_id -> 404.
        assert (await client.get(f'/api/v1/models/{uuid4()}/capabilities', headers=USER)).status == 404

        # Disabling provider_alpha blocks user capabilities read (403).
        await pool.execute("UPDATE provider_registry_heads SET enabled=false WHERE provider_key='prov_alpha'")
        r_dis = await client.get(f'/api/v1/models/{bid_alpha}/capabilities', headers=USER)
        assert r_dis.status == 403 and (await r_dis.json())['error']['code'] == 'PROVIDER_DISABLED'

        # GET /api/v1/catalogue includes additive categories object.
        cat_resp = await client.get('/api/v1/catalogue', headers=USER)
        assert cat_resp.status == 200
        cat_json = await cat_resp.json()
        assert 'models' in cat_json and 'availability' in cat_json
        assert set(cat_json['categories']) == {'image', 'video', 'audio', 'music'}
        assert all(cat_json['categories'][c]['enabled'] is True for c in ('image', 'video', 'audio', 'music'))


async def test_r114_02_04_capability_lifecycle_visibility_cas_rollback_and_immutability(env):
    pool, cfg, svc, owner = env
    other = await svc.identity(101)
    await svc.accept(other)
    await sessions(pool, owner, other)

    bid = str(await pool.fetchval(
        "SELECT binding_id FROM approved_models WHERE provider='clodex' AND model_id='flux-schnell' AND operation='images.generate'"
    ))
    base = f'/api/v1/admin/models/{bid}'

    async with runtime_pool(pool) as runtime, TestClient(TestServer(create_app(runtime, cfg)), headers=ADMIN) as client:
        # 1. Save draft + idempotent replay + conflict.
        schema_v1 = _sample_r14_schema()
        op1 = str(uuid4())
        body1 = {'schema': schema_v1, 'expected_revision': '0', 'reason': 'Initial R1-14 draft'}
        r1 = await client.put(base + '/capabilities/draft', json=body1, headers={'Idempotency-Key': op1})
        assert r1.status == 200, await r1.text()
        d1 = (await r1.json())['data']
        assert d1['revision'] == '1' and d1['draft_version'] and d1['form_preview']['has_files'] is True

        r1_replay = await client.put(base + '/capabilities/draft', json=body1, headers={'Idempotency-Key': op1})
        assert r1_replay.status == 200 and (await r1_replay.json())['data'] == d1

        r1_conflict = await client.put(
            base + '/capabilities/draft',
            json={**body1, 'reason': 'Different payload same key'},
            headers={'Idempotency-Key': op1},
        )
        assert r1_conflict.status == 409 and (await r1_conflict.json())['error']['code'] == 'IDEMPOTENCY_CONFLICT'

        # 2. Discard draft returns 204 and clears active draft.
        await _admin_req(
            client, 'delete', base + '/capabilities/draft',
            {'expected_revision': '1', 'reason': 'Discard first draft'}, idem=False, expected=204,
        )
        cap_after_discard = await _admin_req(client, 'get', base + '/capabilities', idem=False)
        assert cap_after_discard['draft_version'] is None and cap_after_discard['revision'] == '2'

        # 3. Re-save draft -> preview -> stale CAS & stale preview rejection -> publish v1.
        d2 = await _admin_req(client, 'put', base + '/capabilities/draft', {
            'schema': schema_v1, 'expected_revision': '2', 'reason': 'Ready for publish v1',
        })
        assert d2['revision'] == '3'

        prev1 = await _admin_req(client, 'post', base + '/capabilities/preview', {
            'draft_version': d2['draft_version'], 'expected_revision': '3',
        }, idem=False)
        assert prev1['fingerprint'] and prev1['affected_categories'] == ['image']
        assert 'aspect_ratio' in prev1['diff']['added_fields']

        # Stale revision -> 409; mismatched fingerprint -> 409.
        bad_rev = await client.post(base + '/capabilities/publish', json={
            'preview_id': prev1['preview_id'], 'fingerprint': prev1['fingerprint'],
            'expected_revision': '2', 'reason': 'Stale rev',
        }, headers={'Idempotency-Key': str(uuid4())})
        assert bad_rev.status == 409

        bad_fp = await client.post(base + '/capabilities/publish', json={
            'preview_id': prev1['preview_id'], 'fingerprint': '0' * 64,
            'expected_revision': '3', 'reason': 'Bad fingerprint',
        }, headers={'Idempotency-Key': str(uuid4())})
        assert bad_fp.status == 409

        pub1 = await _admin_req(client, 'post', base + '/capabilities/publish', {
            'preview_id': prev1['preview_id'], 'fingerprint': prev1['fingerprint'],
            'expected_revision': '3', 'reason': 'Publish v1',
        })
        assert pub1['revision'] == '4' and pub1['published_version'] == d2['draft_version']

        # 4. Publish v2 with modified schema, then rollback to v1 (new published version copying v1).
        schema_v2 = deepcopy(schema_v1)
        schema_v2['properties']['steps']['maximum'] = 30
        d3 = await _admin_req(client, 'put', base + '/capabilities/draft', {
            'schema': schema_v2, 'expected_revision': '4', 'reason': 'Tighten steps max to 30',
        })
        prev2 = await _admin_req(client, 'post', base + '/capabilities/preview', {
            'draft_version': d3['draft_version'], 'expected_revision': '5',
        }, idem=False)
        assert 'steps' in prev2['diff']['changed_fields']
        pub2 = await _admin_req(client, 'post', base + '/capabilities/publish', {
            'preview_id': prev2['preview_id'], 'fingerprint': prev2['fingerprint'],
            'expected_revision': '5', 'reason': 'Publish v2',
        })
        assert pub2['revision'] == '6'

        rb = await _admin_req(client, 'post', base + '/capabilities/rollback', {
            'source_version': pub1['published_version'], 'expected_revision': '6', 'reason': 'Rollback to v1',
        })
        assert rb['revision'] == '7'
        assert rb['published_version'] not in (pub1['published_version'], pub2['published_version'])
        assert rb['source_version'] == pub1['published_version']
        assert rb['schema']['properties']['steps']['maximum'] == 50

        hist = await _admin_req(client, 'get', base + '/capabilities/versions?limit=20', idem=False)
        assert len(hist['items']) >= 4
        assert any(a['action'] == 'capabilities.rollback' for a in hist['audit'])

        # 5. Visibility preview & confirm delegation via binding_id.
        vis_prev = await _admin_req(client, 'post', base + '/visibility/preview', {
            'visible': False, 'expected_revision': '0', 'reason': 'Hide model',
        }, idem=False)
        assert vis_prev['visibility'] == 'VISIBLE' and vis_prev['desired_visibility'] == 'HIDDEN'
        vis_conf = await _admin_req(client, 'post', base + '/visibility/confirm', {
            'visible': False, 'expected_revision': '0', 'request_id': str(uuid4()),
        }, idem=False)
        assert vis_conf['visibility'] == 'HIDDEN'
        assert (await client.get(f'/api/v1/models/{bid}/capabilities', headers=USER)).status == 403

        # Restore visibility.
        await _admin_req(client, 'post', base + '/visibility/confirm', {
            'visible': True, 'expected_revision': str(vis_conf['version']), 'request_id': str(uuid4()),
        }, idem=False)
        assert (await client.get(f'/api/v1/models/{bid}/capabilities', headers=USER)).status == 200

        # 6. Verify DB immutability triggers + runtime ACL.
        with pytest.raises(asyncpg.RaiseError):
            await pool.execute("DELETE FROM model_capability_versions WHERE version=$1", UUID(pub1['published_version']))
        with pytest.raises(asyncpg.RaiseError):
            await pool.execute("UPDATE model_capability_versions SET schema='{}'::jsonb WHERE version=$1", UUID(rb['published_version']))
        with pytest.raises(asyncpg.RaiseError):
            await pool.execute('DELETE FROM r114_capability_audit')
        async with runtime.acquire() as c:
            with pytest.raises(asyncpg.InsufficientPrivilegeError):
                await c.execute('DELETE FROM r114_capability_previews')
            with pytest.raises(asyncpg.InsufficientPrivilegeError):
                await c.execute('DELETE FROM r114_capability_audit')


async def test_r114_03_04_studio_switches_route_ordering_and_before_reserve_enforcement(env, confirmed_credit):
    pool, cfg, svc, owner = env
    other = await svc.identity(101)
    await svc.accept(other)
    await sessions(pool, owner, other)
    await confirmed_credit(pool, cfg, owner, 1000)

    b1 = str(await pool.fetchval(
        "SELECT binding_id FROM approved_models WHERE provider='clodex' AND model_id='flux-schnell' AND operation='images.generate'"
    ))
    b2 = str(await pool.fetchval(
        "SELECT binding_id FROM approved_models WHERE provider='clodex' AND model_id='gpt-image-2.5-sunburst' AND operation='images.generate'"
    ))
    video_bid = str(await pool.fetchval(
        "SELECT binding_id FROM approved_models WHERE provider='clodex' AND model_id='clodex-video/veo-3.1' AND operation='video'"
    ))

    async with runtime_pool(pool) as runtime, TestClient(TestServer(create_app(runtime, cfg)), headers=ADMIN) as client:
        routes = await _admin_req(client, 'get', '/api/v1/admin/routes', idem=False)
        assert {r['category'] for r in routes['items']} == {'image', 'video', 'audio', 'music'}

        # Reject paid fallback flag and incompatible category binding.
        r_fb = await client.put('/api/v1/admin/routes/image/draft', json={
            'enabled': True, 'selection_policy': 'deterministic_priority',
            'ordered_binding_ids': [b2, b1], 'allow_paid_fallback_after_unknown': True,
            'expected_revision': '0', 'reason': 'Attempt forbidden fallback',
        }, headers={'Idempotency-Key': str(uuid4())})
        assert r_fb.status == 422 and (await r_fb.json())['error']['code'] == 'PAID_FALLBACK_FORBIDDEN'

        r_bad_cat = await client.put('/api/v1/admin/routes/image/draft', json={
            'enabled': True, 'selection_policy': 'deterministic_priority',
            'ordered_binding_ids': [video_bid], 'expected_revision': '0', 'reason': 'Wrong category',
        }, headers={'Idempotency-Key': str(uuid4())})
        assert r_bad_cat.status == 422 and (await r_bad_cat.json())['error']['code'] == 'INCOMPATIBLE_BINDING'

        # Publish deterministic priority order [b2, b1].
        d1 = await _admin_req(client, 'put', '/api/v1/admin/routes/image/draft', {
            'enabled': True, 'selection_policy': 'deterministic_priority',
            'ordered_binding_ids': [b2, b1], 'expected_revision': '0', 'reason': 'Prioritize sunburst then flux',
        })
        p1 = await _admin_req(client, 'post', '/api/v1/admin/routes/image/preview', {
            'draft_version': d1['draft_version'], 'expected_revision': '1',
        }, idem=False)
        pub1 = await _admin_req(client, 'post', '/api/v1/admin/routes/image/publish', {
            'preview_id': p1['preview_id'], 'fingerprint': p1['fingerprint'],
            'expected_revision': '1', 'reason': 'Publish order [b2, b1]',
        })
        assert pub1['revision'] == '2' and pub1['payload']['ordered_binding_ids'] == [b2, b1]

        async with runtime.acquire() as c:
            resolved = await resolve_route(c, 'image')
            assert resolved['binding_id'] == b2 and resolved['selection_reason'] == 'deterministic_priority'
            explicit = await resolve_route(c, 'image', preferred_binding_id=b1)
            assert explicit['binding_id'] == b1 and explicit['selection_reason'] == 'explicit_user_choice'

        # Disable image studio -> preview -> publish -> quote & launch rejected BEFORE reserve_task_tokens!
        d2 = await _admin_req(client, 'put', '/api/v1/admin/routes/image/draft', {
            'enabled': False, 'selection_policy': 'deterministic_priority',
            'ordered_binding_ids': [b2, b1], 'expected_revision': '2', 'reason': 'Disable image studio',
        })
        p2 = await _admin_req(client, 'post', '/api/v1/admin/routes/image/preview', {
            'draft_version': d2['draft_version'], 'expected_revision': '3',
        }, idem=False)
        assert p2['affected']['studio_enabled_after'] is False
        pub2 = await _admin_req(client, 'post', '/api/v1/admin/routes/image/publish', {
            'preview_id': p2['preview_id'], 'fingerprint': p2['fingerprint'],
            'expected_revision': '3', 'reason': 'Turn off image studio',
        })
        assert pub2['studio_enabled'] is False

        async with runtime.acquire() as c:
            with pytest.raises(RoutingError) as exc:
                await resolve_route(c, 'image')
            assert exc.value.code == 'STUDIO_DISABLED'

        # Verify Pricing.quote rejects before provider cost call and with ZERO task_reserve ledger entries!
        async with httpx.AsyncClient(base_url='https://fixture.invalid', transport=httpx.MockTransport(lambda req: httpx.Response(200, json={}))) as http:
            app = app_with_fixture(pool, cfg, Bot(), http)
            await pool.execute("INSERT INTO approved_models VALUES('fixture','fixture/img','images.generate','Fixture Img')")
            app.pricing.adapters['fixture'].cost = AsyncMock(side_effect=NoProviderPrice)
            await app.pricing.set_tariff(owner, 100, 'fixture', 'fixture/img', 'images.generate', {},
                                         basis='request', unit='darkflow_token', amount='10', evidence='r114')
            with pytest.raises(RoutingError) as q_err:
                await app.pricing.quote(owner, Request('fixture', 'fixture/img', 'images.generate', 'Fixture Img', 'hello'))
            assert q_err.value.code == 'STUDIO_DISABLED'
            app.pricing.adapters['fixture'].cost.assert_not_awaited()
            assert await pool.fetchval("SELECT count(*) FROM ledger WHERE kind='task_reserve'") == 0

        # Rollback route to pub1 re-enables image studio as new immutable revision.
        rb = await _admin_req(client, 'post', '/api/v1/admin/routes/image/rollback', {
            'source_version': pub1['version']['id'], 'expected_revision': '4', 'reason': 'Re-enable image studio',
        })
        assert rb['revision'] == '5' and rb['studio_enabled'] is True
        assert rb['version']['id'] != pub1['version']['id']
        assert rb['version']['source_version'] == pub1['version']['id']

        # DB CHECK constraint forbids allow_paid_fallback_after_unknown=true even at SQL level.
        with pytest.raises(asyncpg.CheckViolationError):
            await pool.execute(
                """INSERT INTO generation_route_versions(
                       id, category, revision, state, enabled, selection_policy, bindings,
                       allow_paid_fallback_after_unknown, actor_id, reason, config_hash)
                   VALUES($1,'image',99,'draft',true,'deterministic_priority','[]'::jsonb,true,$2,'bad','0')""",
                uuid4(), owner,
            )


async def test_r114_05_pinned_job_snapshots_survive_mutations_and_zero_paid_fallback(env, confirmed_credit):
    pool, cfg, svc, owner = env
    await sessions(pool, owner, owner)
    await confirmed_credit(pool, cfg, owner, 500)

    await pool.execute("INSERT INTO approved_models VALUES('fixture','fixture/img-snap','images.generate','Fixture Snap')")
    bid = str(await pool.fetchval(
        "SELECT binding_id FROM approved_models WHERE provider='fixture' AND model_id='fixture/img-snap' AND operation='images.generate'"
    ))

    posts = []
    mode = {'outcome': 'ok'}

    def respond(request):
        posts.append(request.url.path)
        if mode['outcome'] == 'timeout':
            raise httpx.ReadTimeout('synthetic timeout after dispatch')
        return httpx.Response(200, json={'answer': 'snap-result'})

    async with runtime_pool(pool) as runtime, TestClient(TestServer(create_app(runtime, cfg)), headers=ADMIN) as client:
        # Publish capability v1 and route v1 for image category including fixture/img-snap.
        schema_v1 = {'properties': {'steps': {'type': 'integer', 'minimum': 1, 'maximum': 20, 'default': 10}}, 'required': ['steps']}
        cap_d1 = await _admin_req(client, 'put', f'/api/v1/admin/models/{bid}/capabilities/draft', {
            'schema': schema_v1, 'expected_revision': '0', 'reason': 'Cap v1',
        })
        cap_p1 = await _admin_req(client, 'post', f'/api/v1/admin/models/{bid}/capabilities/preview', {
            'draft_version': cap_d1['draft_version'], 'expected_revision': '1',
        }, idem=False)
        cap_pub1 = await _admin_req(client, 'post', f'/api/v1/admin/models/{bid}/capabilities/publish', {
            'preview_id': cap_p1['preview_id'], 'fingerprint': cap_p1['fingerprint'],
            'expected_revision': '1', 'reason': 'Publish cap v1',
        })

        rt_d1 = await _admin_req(client, 'put', '/api/v1/admin/routes/image/draft', {
            'enabled': True, 'selection_policy': 'deterministic_priority',
            'ordered_binding_ids': [bid], 'expected_revision': '0', 'reason': 'Route v1',
        })
        rt_p1 = await _admin_req(client, 'post', '/api/v1/admin/routes/image/preview', {
            'draft_version': rt_d1['draft_version'], 'expected_revision': '1',
        }, idem=False)
        rt_pub1 = await _admin_req(client, 'post', '/api/v1/admin/routes/image/publish', {
            'preview_id': rt_p1['preview_id'], 'fingerprint': rt_p1['fingerprint'],
            'expected_revision': '1', 'reason': 'Publish route v1',
        })

        async with httpx.AsyncClient(base_url='https://fixture.invalid', transport=httpx.MockTransport(respond)) as http:
            app = app_with_fixture(pool, cfg, Bot(), http)
            app.request_admin.set((100, True))
            app.pricing.adapters['fixture'].cost = AsyncMock(side_effect=NoProviderPrice)
            adapter = app.providers.launches['fixture']
            png_bytes = b'\x89PNG\r\n\x1a\nr114-pinned-work-bytes'

            async def img_prepare(conn, user, external, quote, update_id):
                assert quote.request.operation == 'images.generate'

            async def img_run(user, quote, update_id, prepared, on_accepted):
                r = await http.post('/generate', json={'model': quote.request.model, 'prompt': quote.request.prompt})
                r.raise_for_status()
                wid = uuid4()
                await pool.execute(
                    "INSERT INTO image_works(id,update_id,user_id,model_id,prompt,image,filename,created_at) "
                    "VALUES($1,$2,$3,$4,$5,$6,'result.png',now())",
                    wid, update_id, user, quote.request.model, quote.request.prompt, png_bytes,
                )
                return wid

            adapter.prepare = img_prepare
            adapter.run = img_run

            await app.pricing.set_tariff(owner, 100, 'fixture', 'fixture/img-snap', 'images.generate', {'steps': 10},
                                         basis='request', unit='darkflow_token', amount='15', evidence='r114')

            req = Request('fixture', 'fixture/img-snap', 'images.generate', 'Fixture Snap', 'draw mountain', {'steps': 10})
            quote_a = await app.pricing.quote(owner, req)
            accepted_a, ok_a, work_a_id = await app.launch.confirm(
                owner, 100, quote_a.id, 7701, progress=lambda _: nullcontext(), background=None,
            )
            assert ok_a and len(posts) == 1 and work_a_id is not None

            async with pool.acquire() as conn:
                snap_before = await get_job_snapshot(conn, quote_a.id)
            assert snap_before is not None
            assert snap_before['binding_id'] == bid
            assert snap_before['route_id'] == rt_pub1['version']['id']
            assert snap_before['capability_version'] == cap_pub1['published_version']
            assert snap_before['normalized_inputs'] == {'steps': 10}

            # Now mutate current capability to v2, disable studio, then verify Job A snapshot & library survive.
            schema_v2 = {'properties': {'steps': {'type': 'integer', 'minimum': 1, 'maximum': 50, 'default': 25}}, 'required': ['steps']}
            cap_d2 = await _admin_req(client, 'put', f'/api/v1/admin/models/{bid}/capabilities/draft', {
                'schema': schema_v2, 'expected_revision': '2', 'reason': 'Cap v2',
            })
            cap_p2 = await _admin_req(client, 'post', f'/api/v1/admin/models/{bid}/capabilities/preview', {
                'draft_version': cap_d2['draft_version'], 'expected_revision': '3',
            }, idem=False)
            await _admin_req(client, 'post', f'/api/v1/admin/models/{bid}/capabilities/publish', {
                'preview_id': cap_p2['preview_id'], 'fingerprint': cap_p2['fingerprint'],
                'expected_revision': '3', 'reason': 'Publish cap v2',
            })
            rt_d2 = await _admin_req(client, 'put', '/api/v1/admin/routes/image/draft', {
                'enabled': False, 'selection_policy': 'deterministic_priority',
                'ordered_binding_ids': [bid], 'expected_revision': '2', 'reason': 'Disable studio',
            })
            rt_p2 = await _admin_req(client, 'post', '/api/v1/admin/routes/image/preview', {
                'draft_version': rt_d2['draft_version'], 'expected_revision': '3',
            }, idem=False)
            await _admin_req(client, 'post', '/api/v1/admin/routes/image/publish', {
                'preview_id': rt_p2['preview_id'], 'fingerprint': rt_p2['fingerprint'],
                'expected_revision': '3', 'reason': 'Disable studio',
            })

            # Job A's pinned snapshot NEVER mutates and remains readable even while studio is disabled!
            async with pool.acquire() as conn:
                snap_after = await get_job_snapshot(conn, quote_a.id)
                assert snap_after == snap_before
                # Legacy quote without snapshot returns None without fabricating versions.
                assert await get_job_snapshot(conn, uuid4()) is None

            # Owned r106_library work and media bytes remain readable while studio is disabled.
            owner_user_hdrs = {**USER, 'Authorization': 'Bearer ' + 'c' * 43}
            lib_resp = await client.get('/api/v1/works?kind=image', headers=owner_user_hdrs)
            assert lib_resp.status == 200
            assert any(item['id'] == str(work_a_id) for item in (await lib_resp.json())['items'])
            media_resp = await client.get(f'/api/v1/works/image/{work_a_id}', headers=owner_user_hdrs)
            assert media_resp.status == 200 and await media_resp.read() == png_bytes

            # Snapshot row is strictly immutable in PG.
            with pytest.raises(asyncpg.RaiseError):
                await pool.execute("UPDATE r114_job_snapshots SET selection_reason='tampered' WHERE quote_id=$1", quote_a.id)
            with pytest.raises(asyncpg.RaiseError):
                await pool.execute('DELETE FROM r114_job_snapshots WHERE quote_id=$1', quote_a.id)

            # Re-enable studio via rollback, then test UnknownOutcome -> 'uncertain', zero retry, zero paid fallback!
            await _admin_req(client, 'post', '/api/v1/admin/routes/image/rollback', {
                'source_version': rt_pub1['version']['id'], 'expected_revision': '4', 'reason': 'Re-enable for timeout test',
            })
            quote_b = await app.pricing.quote(owner, req)
            orig_run = adapter.run

            async def timeout_run(*args, **kwargs):
                posts.append('/paid-unknown')
                raise UnknownOutcome('transport timeout after paid POST')

            adapter.run = timeout_run
            try:
                with pytest.raises(UnknownOutcome):
                    await app.launch.confirm(owner, 100, quote_b.id, 7702, progress=lambda _: nullcontext(), background=None)
            finally:
                adapter.run = orig_run

            assert posts.count('/paid-unknown') == 1
            assert await pool.fetchval('SELECT state FROM task_dispatch WHERE quote_id=$1', quote_b.id) == 'uncertain'


async def test_r114_01_active_pinned_execution_consumes_snapshot_and_historical_provider_config(env, confirmed_credit):
    pool, cfg, svc, owner = env
    await sessions(pool, owner, owner)
    await confirmed_credit(pool, cfg, owner, 500)

    await pool.execute("INSERT INTO approved_models VALUES('fixture','fixture/img-active','images.generate','Fixture Active')")
    bid = str(await pool.fetchval(
        "SELECT binding_id FROM approved_models WHERE provider='fixture' AND model_id='fixture/img-active' AND operation='images.generate'"
    ))

    async def publish_provider_cfg(client, gen_path, *, draft_rev, reason):
        cfg_body = example_template('sync_json')
        cfg_body['base_url'] = 'https://sync.example.invalid'
        cfg_body['operations']['generate']['path'] = gen_path
        if draft_rev == '0':
            dto = await _admin_req(client, 'post', '/api/v1/admin/providers', {
                'provider_key': 'fixture', 'title': 'Fixture Active ' + reason,
                'template_kind': 'sync_json', 'config': cfg_body,
                'expected_revision': draft_rev, 'reason': reason,
            }, expected=201)
        else:
            dto = await _admin_req(client, 'put', '/api/v1/admin/providers/fixture/draft', {
                'title': 'Fixture Active ' + reason, 'template_kind': 'sync_json',
                'config': cfg_body, 'expected_revision': draft_rev, 'reason': reason,
            })
        cmd = {'draft_version': dto['draft_version'], 'expected_revision': dto['revision']}
        prev = await _admin_req(client, 'post', '/api/v1/admin/providers/fixture/preview', cmd)
        await _admin_req(client, 'post', '/api/v1/admin/providers/fixture/test', cmd | {'fixture_id': 'sync_json'})
        pub = await _admin_req(client, 'post', '/api/v1/admin/providers/fixture/publish', {
            'preview_id': prev['preview']['id'], 'fingerprint': prev['preview']['fingerprint'],
            'expected_revision': dto['revision'], 'reason': reason,
        })
        return pub

    async with runtime_pool(pool) as runtime, TestClient(TestServer(create_app(runtime, cfg)), headers=ADMIN) as client:
        # 1. Publish provider v1, capability v1, and route v1 (revision N).
        prov_pub1 = await publish_provider_cfg(client, '/v1/generate', draft_rev='0', reason='Provider v1')
        prov_v1_id = prov_pub1['published_version']

        schema_v1 = {
            'properties': {
                'steps': {'type': 'integer', 'minimum': 1, 'maximum': 20, 'default': 10},
                'style': {'type': 'enum', 'values': ['cinematic', 'sketch'], 'default': 'cinematic'},
            },
            'required': ['steps', 'style'],
        }
        cap_d1 = await _admin_req(client, 'put', f'/api/v1/admin/models/{bid}/capabilities/draft', {
            'schema': schema_v1, 'expected_revision': '0', 'reason': 'Cap v1',
        })
        cap_p1 = await _admin_req(client, 'post', f'/api/v1/admin/models/{bid}/capabilities/preview', {
            'draft_version': cap_d1['draft_version'], 'expected_revision': '1',
        }, idem=False)
        cap_pub1 = await _admin_req(client, 'post', f'/api/v1/admin/models/{bid}/capabilities/publish', {
            'preview_id': cap_p1['preview_id'], 'fingerprint': cap_p1['fingerprint'],
            'expected_revision': '1', 'reason': 'Publish cap v1',
        })

        rt_d1 = await _admin_req(client, 'put', '/api/v1/admin/routes/image/draft', {
            'enabled': True, 'selection_policy': 'deterministic_priority',
            'ordered_binding_ids': [bid], 'expected_revision': '0', 'reason': 'Route v1',
        })
        rt_p1 = await _admin_req(client, 'post', '/api/v1/admin/routes/image/preview', {
            'draft_version': rt_d1['draft_version'], 'expected_revision': '1',
        }, idem=False)
        rt_pub1 = await _admin_req(client, 'post', '/api/v1/admin/routes/image/publish', {
            'preview_id': rt_p1['preview_id'], 'fingerprint': rt_p1['fingerprint'],
            'expected_revision': '1', 'reason': 'Publish route v1',
        })

        started_a = asyncio.Event()
        release_a = asyncio.Event()
        consumed = {}
        transport_posts = []

        def respond(request):
            transport_posts.append((request.url.path, json.loads(request.content.decode('utf-8'))))
            return httpx.Response(200, json={'answer': 'active-ok'})

        async with httpx.AsyncClient(base_url='https://fixture.invalid', transport=httpx.MockTransport(respond)) as http:
            app = app_with_fixture(pool, cfg, Bot(), http)
            app.request_admin.set((100, True))
            app.pricing.adapters['fixture'].cost = AsyncMock(side_effect=NoProviderPrice)
            adapter = app.providers.launches['fixture']

            async def active_prepare(conn, user, external, quote, update_id):
                assert quote.request.operation == 'images.generate'

            async def active_run(user, quote, update_id, prepared, on_accepted):
                rs = deepcopy(quote.request.routing_snapshot)
                mv = deepcopy(quote.request.model_version)
                consumed[quote.id] = {
                    'params': deepcopy(quote.request.params),
                    'routing_snapshot': rs,
                    'model_version': mv,
                }
                if update_id == 8101:
                    started_a.set()
                    await asyncio.wait_for(release_a.wait(), 5)
                gen_path = rs['provider_config']['config']['operations']['generate']['path']
                r = await http.post(gen_path, json={'gen_path': gen_path, 'params': quote.request.params})
                r.raise_for_status()
                wid = uuid4()
                await pool.execute(
                    "INSERT INTO image_works(id,update_id,user_id,model_id,prompt,image,filename,created_at) "
                    "VALUES($1,$2,$3,$4,$5,$6,'result.png',now())",
                    wid, update_id, user, quote.request.model, quote.request.prompt, b'\x89PNG\r\n\x1a\nactive-pinned',
                )
                return wid

            adapter.prepare = active_prepare
            adapter.run = active_run

            pinned_params = {'steps': 10, 'style': 'cinematic'}
            await app.pricing.set_tariff(owner, 100, 'fixture', 'fixture/img-active', 'images.generate', pinned_params,
                                         basis='request', unit='darkflow_token', amount='15', evidence='r114-01')

            req = Request('fixture', 'fixture/img-active', 'images.generate', 'Fixture Active', 'active job', pinned_params)
            deferred_runs = []

            quote_a = await app.pricing.quote(owner, req)
            _, ok_a, _ = await app.launch.confirm(
                owner, 100, quote_a.id, 8101,
                progress=lambda _: nullcontext(), background=None,
                defer=lambda _q, run: deferred_runs.append(run),
            )
            assert ok_a
            run_a_task = asyncio.create_task(deferred_runs.pop()())
            await asyncio.wait_for(started_a.wait(), 5)
            assert await pool.fetchval('SELECT state FROM task_dispatch WHERE quote_id=$1', quote_a.id) == 'dispatching'

            # Also accept Job A2 on revision N and keep it pending before dispatch().
            quote_a2 = await app.pricing.quote(owner, req)
            _, ok_a2, _ = await app.launch.confirm(
                owner, 100, quote_a2.id, 8102,
                progress=lambda _: nullcontext(), background=None,
                defer=lambda _q, run: deferred_runs.append(run),
            )
            assert ok_a2
            run_a2 = deferred_runs.pop()
            assert await pool.fetchval('SELECT state FROM task_dispatch WHERE quote_id=$1', quote_a2.id) == 'pending'

            # 2. Mutate current configuration to N+1 while Job A is in-flight and Job A2 is pending.
            prov_pub2 = await publish_provider_cfg(client, '/v2/generate', draft_rev=prov_pub1['revision'], reason='Provider v2')
            prov_v2_id = prov_pub2['published_version']
            assert prov_v2_id != prov_v1_id

            schema_v2 = {
                'properties': {
                    'steps': {'type': 'integer', 'minimum': 1, 'maximum': 50, 'default': 25},
                    'style': {'type': 'enum', 'values': ['sketch'], 'default': 'sketch'},
                },
                'required': ['steps', 'style'],
            }
            cap_d2 = await _admin_req(client, 'put', f'/api/v1/admin/models/{bid}/capabilities/draft', {
                'schema': schema_v2, 'expected_revision': '2', 'reason': 'Cap v2',
            })
            cap_p2 = await _admin_req(client, 'post', f'/api/v1/admin/models/{bid}/capabilities/preview', {
                'draft_version': cap_d2['draft_version'], 'expected_revision': '3',
            }, idem=False)
            await _admin_req(client, 'post', f'/api/v1/admin/models/{bid}/capabilities/publish', {
                'preview_id': cap_p2['preview_id'], 'fingerprint': cap_p2['fingerprint'],
                'expected_revision': '3', 'reason': 'Publish cap v2',
            })

            rt_d2 = await _admin_req(client, 'put', '/api/v1/admin/routes/image/draft', {
                'enabled': False, 'selection_policy': 'deterministic_priority',
                'ordered_binding_ids': [bid], 'expected_revision': '2', 'reason': 'Disable studio on N+1',
            })
            rt_p2 = await _admin_req(client, 'post', '/api/v1/admin/routes/image/preview', {
                'draft_version': rt_d2['draft_version'], 'expected_revision': '3',
            }, idem=False)
            await _admin_req(client, 'post', '/api/v1/admin/routes/image/publish', {
                'preview_id': rt_p2['preview_id'], 'fingerprint': rt_p2['fingerprint'],
                'expected_revision': '3', 'reason': 'Disable studio on N+1',
            })

            # 3. Resume Job A and run accepted pending Job A2: both must consume pinned N snapshot + historical provider v1!
            release_a.set()
            await asyncio.wait_for(run_a_task, 5)
            await asyncio.wait_for(run_a2(), 5)

            for qid in (quote_a.id, quote_a2.id):
                assert await pool.fetchval('SELECT state FROM task_dispatch WHERE quote_id=$1', qid) == 'completed'
                used = consumed[qid]
                assert used['params'] == {'steps': 10, 'style': 'cinematic'}
                assert used['routing_snapshot']['route_id'] == rt_pub1['version']['id']
                assert used['routing_snapshot']['provider_config_version'] == prov_v1_id
                assert used['routing_snapshot']['provider_config']['id'] == prov_v1_id
                assert used['routing_snapshot']['provider_config']['config']['operations']['generate']['path'] == '/v1/generate'
                assert used['model_version']['version'] == cap_pub1['published_version']
            assert len(transport_posts) == 2 and all(
                path == '/v1/generate' and body['gen_path'] == '/v1/generate' for path, body in transport_posts
            )

            # 4. Perform rollback N+2 on both route and capability, then verify snapshots remain untouched on N.
            await _admin_req(client, 'post', '/api/v1/admin/routes/image/rollback', {
                'source_version': rt_pub1['version']['id'], 'expected_revision': '4', 'reason': 'Rollback N+2',
            })
            await _admin_req(client, 'post', f'/api/v1/admin/models/{bid}/capabilities/rollback', {
                'source_version': cap_pub1['published_version'], 'expected_revision': '4', 'reason': 'Rollback N+2',
            })
            async with pool.acquire() as conn:
                for qid in (quote_a.id, quote_a2.id):
                    snap = await get_job_snapshot(conn, qid)
                    assert snap is not None
                    assert snap['route_id'] == rt_pub1['version']['id']
                    assert snap['provider_config_version'] == prov_v1_id
                    assert snap['capability_version'] == cap_pub1['published_version']
                    assert snap['normalized_inputs'] == {'steps': 10, 'style': 'cinematic'}


async def test_r114_02_client_parity_telegram_and_miniapp_shared_validation_authority(env, confirmed_credit, tmp_path, monkeypatch):
    pool, original_cfg, svc, owner = env
    other = await svc.identity(101)
    await svc.accept(other)
    await sessions(pool, owner, other)
    await confirmed_credit(pool, original_cfg, owner, 500)

    cfg = replace(
        original_cfg,
        mode='clodex',
        generation_enabled=True,
        economy_verified=True,
        clodex_key='fixture-only',
        interaction_mode='off',
        interaction_limit=100,
        public_image_models=('clodex:flux-schnell',),
        payments_enabled=False,
        catalogue_path=str(tmp_path / 'catalogue.json'),
    )
    SnapshotStore(cfg.catalogue_path).write(make_snapshot(
        [{
            'provider': 'clodex', 'id': 'flux-schnell', 'title': 'FLUX Schnell',
            'operations': ['images.generate'], 'protocols': ['image-generation'],
            'availability': 'key_available',
        }],
        [], [{'provider': 'clodex', 'scope': 'key_available'}],
    ))

    bid = str(await pool.fetchval(
        "SELECT binding_id FROM approved_models WHERE provider='clodex' AND model_id='flux-schnell' AND operation='images.generate'"
    ))

    schema = {
        'properties': {
            'n': {'type': 'integer', 'minimum': 1, 'maximum': 1, 'default': 1},
            'style': {'type': 'enum', 'values': ['photo', 'anime']},
            'refs': {
                'type': 'files', 'allowed_mime': ['image/png'],
                'max_size_bytes': 64, 'min_count': 1, 'max_count': 1, 'required_file': True,
            },
        },
        'required': ['style', 'refs'],
    }
    valid_png_id, oversized_png_id, bad_mime_id, foreign_png_id = uuid4(), uuid4(), uuid4(), uuid4()
    await pool.execute(
        """INSERT INTO image_works(id,update_id,user_id,model_id,prompt,image,filename,created_at,expires_at)
           VALUES($1,9001,$5,'flux-schnell','ok',$6,'result.png',now(),now()+interval '1 day'),
                 ($2,9002,$5,'flux-schnell','big',$7,'result.png',now(),now()+interval '1 day'),
                 ($3,9003,$5,'flux-schnell','jpg',$8,'result.jpg',now(),now()+interval '1 day'),
                 ($4,9004,$9,'flux-schnell','other',$6,'test.png',now(),now()+interval '1 day')""",
        valid_png_id, oversized_png_id, bad_mime_id, foreign_png_id, owner,
        b'\x89PNG\r\n\x1a\n' + b'0' * 16,
        b'\x89PNG\r\n\x1a\n' + b'0' * 80,
        b'\xff\xd8\xff\xe0' + b'0' * 16,
        other,
    )

    bot = Bot()
    view = TelegramApp(pool, cfg, bot)
    # Route interactive clodex studio params through the real Telegram handle() -> Pricing.quote seam.
    view.providers.interactive['clodex'] = 'CLODEX'

    cost_spy = AsyncMock(return_value=ProviderCost(Decimal('10'), 'darkflow_token', True, 'fixture /price', '1 запрос'))
    view.pricing.adapters['clodex'].cost = cost_spy

    import elevenbot.model_capabilities as mc_mod
    orig_validate = mc_mod.validate_submission_inputs
    val_calls = []

    async def tracked_validate(conn, cfg_arg, user_arg, schema_arg, params_arg, **kw):
        val_calls.append(deepcopy(params_arg))
        return await orig_validate(conn, cfg_arg, user_arg, schema_arg, params_arg, **kw)

    monkeypatch.setattr(mc_mod, 'validate_submission_inputs', tracked_validate)

    owner_user_hdrs = {**USER, 'Authorization': 'Bearer ' + 'c' * 43}
    posts = []
    async with runtime_pool(pool) as runtime, TestClient(
        TestServer(create_app(runtime, cfg, view=view, job_scheduler=posts.append))
    ) as client:
        # Publish capability schema with Admin headers cleanly via request.
        r_d = await client.put(f'/api/v1/admin/models/{bid}/capabilities/draft', json={
            'schema': schema, 'expected_revision': '0', 'reason': 'Parity validation schema',
        }, headers={**ADMIN, 'Idempotency-Key': str(uuid4())})
        assert r_d.status == 200
        d1 = (await r_d.json())['data']
        r_p = await client.post(f'/api/v1/admin/models/{bid}/capabilities/preview', json={
            'draft_version': d1['draft_version'], 'expected_revision': '1',
        }, headers=ADMIN)
        assert r_p.status == 200
        p1 = (await r_p.json())['data']
        r_pub = await client.post(f'/api/v1/admin/models/{bid}/capabilities/publish', json={
            'preview_id': p1['preview_id'], 'fingerprint': p1['fingerprint'],
            'expected_revision': '1', 'reason': 'Publish parity schema',
        }, headers={**ADMIN, 'Idempotency-Key': str(uuid4())})
        assert r_pub.status == 200
        pub_cap_version = (await r_pub.json())['data']['published_version']

        invalid_cases = [
            ('invalid_enum', {'n': 1, 'style': 'oil_painting', 'refs': [f'image:{valid_png_id}']}),
            ('invalid_mime', {'n': 1, 'style': 'photo', 'refs': [f'image:{bad_mime_id}']}),
            ('excessive_size', {'n': 1, 'style': 'photo', 'refs': [f'image:{oversized_png_id}']}),
            ('excessive_count', {'n': 1, 'style': 'photo', 'refs': [f'image:{valid_png_id}', f'image:{valid_png_id}']}),
            ('missing_required_file', {'n': 1, 'style': 'photo'}),
            ('foreign_upload', {'n': 1, 'style': 'photo', 'refs': [f'image:{foreign_png_id}']}),
        ]
        opening_ledger_count = await pool.fetchval('SELECT count(*) FROM ledger')

        for idx, (label, bad_params) in enumerate(invalid_cases, start=1):
            # Mini App real entrypoint: POST /api/v1/quotes -> Pricing.quote -> validate_submission_inputs
            before_val = len(val_calls)
            app_resp = await client.post('/api/v1/quotes', headers=owner_user_hdrs, json={
                'model': 'flux-schnell', 'prompt': 'parity check', 'params': bad_params,
            })
            assert app_resp.status == 403, f'{label}: Mini App expected 403, got {app_resp.status}'
            assert len(val_calls) == before_val + 1, f'{label}: Mini App bypassed validate_submission_inputs'

            # Telegram real entrypoint: handle(Update) -> Pricing.quote -> validate_submission_inputs
            await svc.aggregate_context(owner, {
                'provider': 'clodex', 'model_id': 'flux-schnell', 'interaction': 'images.generate',
                'title': 'FLUX Schnell', 'params': bad_params, 'history': [],
            })
            mid_val = len(val_calls)
            before_msgs = len(bot.sent)
            await view.handle(event(9100 + idx, 'parity check', chat=100))
            new_msgs = bot.sent[before_msgs:]
            assert new_msgs and not any(
                markup and 'confirm:' in str(markup) for _, markup in new_msgs
            ), f'{label}: Telegram unexpectedly offered confirm button'
            assert len(val_calls) == mid_val + 1, f'{label}: Telegram bypassed validate_submission_inputs'

        assert await pool.fetchval('SELECT count(*) FROM task_price_quotes') == 0
        assert await pool.fetchval('SELECT count(*) FROM ledger') == opening_ledger_count
        assert posts == []
        assert len(val_calls) == 12
        assert cost_spy.call_count == 0

        # Valid submission succeeds identically on BOTH Mini App and Telegram with the same pinned capability version.
        good_params = {'n': 1, 'style': 'photo', 'refs': [f'image:{valid_png_id}']}
        app_ok = await client.post('/api/v1/quotes', headers=owner_user_hdrs, json={
            'model': 'flux-schnell', 'prompt': 'parity valid', 'params': good_params,
        })
        assert app_ok.status == 201, await app_ok.text()
        miniapp_qid = UUID((await app_ok.json())['quote_id'])

        await svc.aggregate_context(owner, {
            'provider': 'clodex', 'model_id': 'flux-schnell', 'interaction': 'images.generate',
            'title': 'FLUX Schnell', 'params': good_params, 'history': [],
        })
        before_msgs = len(bot.sent)
        await view.handle(event(9200, 'parity valid', chat=100))
        tg_msgs = bot.sent[before_msgs:]
        assert any(markup and 'Генерировать' in str(markup) for _, markup in tg_msgs)
        assert len(val_calls) == 16 and cost_spy.call_count == 2

        quotes = await pool.fetch("SELECT id, request::text AS req FROM task_price_quotes ORDER BY expires_at ASC")
        assert len(quotes) == 2
        for q in quotes:
            req_json = json.loads(q['req'])
            assert req_json['model_version']['version'] == pub_cap_version
            assert q['id'] == miniapp_qid or any(markup and str(q['id']) in str(markup) for _, markup in tg_msgs)


async def test_r114_03_unknown_paid_outcome_uncertain_no_retry_no_fallback_reserve_held_reconciliation(env, confirmed_credit):
    pool, cfg, svc, owner = env
    await sessions(pool, owner, owner)
    await confirmed_credit(pool, cfg, owner, 500)

    await pool.execute("""
        INSERT INTO approved_models VALUES
            ('fixture','fixture/img-primary','images.generate','Primary Img'),
            ('backup','backup/img-secondary','images.generate','Backup Img')
    """)
    bid_primary = str(await pool.fetchval(
        "SELECT binding_id FROM approved_models WHERE provider='fixture' AND model_id='fixture/img-primary' AND operation='images.generate'"
    ))
    bid_backup = str(await pool.fetchval(
        "SELECT binding_id FROM approved_models WHERE provider='backup' AND model_id='backup/img-secondary' AND operation='images.generate'"
    ))

    async with runtime_pool(pool) as runtime, TestClient(TestServer(create_app(runtime, cfg)), headers=ADMIN) as client:
        d1 = await _admin_req(client, 'put', '/api/v1/admin/routes/image/draft', {
            'enabled': True, 'selection_policy': 'deterministic_priority',
            'ordered_binding_ids': [bid_primary, bid_backup],
            'expected_revision': '0', 'reason': 'Primary then backup route',
        })
        p1 = await _admin_req(client, 'post', '/api/v1/admin/routes/image/preview', {
            'draft_version': d1['draft_version'], 'expected_revision': '1',
        }, idem=False)
        await _admin_req(client, 'post', '/api/v1/admin/routes/image/publish', {
            'preview_id': p1['preview_id'], 'fingerprint': p1['fingerprint'],
            'expected_revision': '1', 'reason': 'Publish two-provider route',
        })

    primary_posts, backup_posts = [], []
    async with httpx.AsyncClient(base_url='https://fixture.invalid', transport=httpx.MockTransport(lambda r: httpx.Response(200))) as http:
        app = app_with_fixture(pool, cfg, Bot(), http)
        app.request_admin.set((100, True))
        app.pricing.adapters['fixture'].cost = AsyncMock(side_effect=NoProviderPrice)

        class _BackupLaunch:
            def background(self, operation): return None
            async def prepare(self, conn, user, external, quote, update_id):
                backup_posts.append(('prepare', str(quote.id)))
            async def run(self, user, quote, update_id, prepared, on_accepted):
                backup_posts.append(('run', str(quote.id)))
                raise AssertionError('backup provider must never execute on UnknownOutcome')

        app.providers.launches['backup'] = _BackupLaunch()
        adapter = app.providers.launches['fixture']

        async def primary_prepare(conn, user, external, quote, update_id):
            assert quote.request.operation == 'images.generate'

        async def primary_unknown_run(user, quote, update_id, prepared, on_accepted):
            primary_posts.append('/paid-dispatch')
            raise UnknownOutcome('synthetic transport timeout after single paid POST')

        adapter.prepare = primary_prepare
        adapter.run = primary_unknown_run

        await app.pricing.set_tariff(owner, 100, 'fixture', 'fixture/img-primary', 'images.generate', {},
                                     basis='request', unit='darkflow_token', amount='25', evidence='r114-03')
        quote_b = await app.pricing.quote(
            owner, Request('fixture', 'fixture/img-primary', 'images.generate', 'Primary Img', 'unknown outcome probe', {}),
        )

        with pytest.raises(UnknownOutcome):
            await app.launch.confirm(owner, 100, quote_b.id, 9301, progress=lambda _: nullcontext(), background=None)

        # 1. Single synthetic paid POST, zero dispatch to backup provider, state -> uncertain.
        assert primary_posts == ['/paid-dispatch']
        assert backup_posts == []
        assert await pool.fetchval('SELECT state FROM task_dispatch WHERE quote_id=$1', quote_b.id) == 'uncertain'

        with pytest.raises(RoutingError) as fb_err:
            assert_no_paid_fallback_after_unknown('uncertain')
        assert fb_err.value.code == 'PAID_FALLBACK_FORBIDDEN'

        # 2. Replay confirm is rejected and never causes a second paid POST.
        with pytest.raises(Rejected):
            await app.launch.confirm(owner, 100, quote_b.id, 9302, progress=lambda _: nullcontext(), background=None)
        assert primary_posts == ['/paid-dispatch'] and backup_posts == []

        # 3. Reserve stays held (no capture/release) even after running settle_task_tokens.
        await settle_task_tokens(pool, quote_b.id)
        ledger_kinds = [
            (r['kind'], int(r['da']), int(r['dr']))
            for r in await pool.fetch('SELECT kind, da, dr FROM ledger WHERE task_quote_id=$1 ORDER BY created_at', quote_b.id)
        ]
        assert ledger_kinds == [('task_reserve', -25, 25)]
        wallet = await pool.fetchrow("SELECT available, reserved FROM wallets WHERE user_id=$1 AND mode='live'", owner)
        assert (int(wallet['available']), int(wallet['reserved'])) == (475, 25)

        # 4. Existing reconciliation read-model exposes the uncertain task and held reserve for operator review.
        now = datetime.now(timezone.utc)
        report = await read_operations_report(pool, now - timedelta(hours=1), now + timedelta(hours=1))
        assert report['current_state']['quoted_running_or_uncertain'] >= 1
        assert int(report['current_state']['live_reserved_tokens']) >= 25
        assert any(
            g['source'] == 'task_dispatch' and g['status'] == 'uncertain'
            and g['provider'] == 'fixture' and g['operation'] == 'images.generate' and g['case_count'] == 1
            for g in report['reconciliation_queue']['groups']
        )
