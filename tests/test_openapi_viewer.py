import json
from pathlib import Path

from aiohttp.test_utils import TestClient, TestServer
from elevenbot.config import Config
from miniapp.backend.web import create_app
from scripts.openapi_viewer import app, render


def test_contract_matches_existing_http_routes():
    spec = json.loads(Path('miniapp/openapi.json').read_text(encoding='utf8'))
    assert spec['openapi'] == '3.1.0'
    real = create_app(object(), Config(token='test'))
    actual = {(route.method, route.resource.canonical) for route in real.router.routes()
              if route.method not in ('HEAD',) and (route.resource.canonical.startswith('/api/')
                                                   or route.resource.canonical == '/healthz')}
    documented = {(method.upper(), path) for path, methods in spec['paths'].items() for method in methods}
    assert actual == documented
    assert all('401' in op['responses'] for path, methods in spec['paths'].items()
               for method, op in methods.items() if path.startswith('/api/'))
    assert spec['paths']['/api/v1/wallet']['get']['security'] == [{'bearerAuth': []}]
    assert spec['paths']['/api/v1/admin/capabilities']['get']['security'] == [{'bearerAuth': []}]
    assert 'Mini App API' in render(spec)


async def test_viewer_serves_schema_and_html():
    async with TestClient(TestServer(app()), headers={'Host':'flowgen.jcmir.ru','Origin':'https://flowgen.jcmir.ru'}) as client:
        response = await client.get('/')
        assert response.status == 200 and '/api/v1/wallet' in await response.text()
        response = await client.get('/openapi.json')
        assert response.status == 200 and (await response.json())['openapi'] == '3.1.0'

async def test_existing_http_rejects_unauthenticated_access():
    class NoDatabase:
        def acquire(self):
            raise AssertionError('unauthenticated request reached the database')
    async with TestClient(TestServer(create_app(NoDatabase(), Config(token='fixture'))), headers={'Host':'flowgen.jcmir.ru','Origin':'https://flowgen.jcmir.ru'}) as client:
        for path in ('/api/v1/catalogue', '/api/v1/wallet', '/api/v1/settings', '/api/v1/works', '/api/v1/referral/finances', '/api/v1/admin/capabilities'):
            scope_headers = {'Host':'admin.flowgen.jcmir.ru','Origin':'https://admin.flowgen.jcmir.ru'} if '/admin/' in path else {}
            assert (await client.get(path,headers=scope_headers)).status == 401
        assert (await client.post('/api/v1/session', json={'initData': 'forged'})).status == 401


def test_api139_preserves_uuid_revoke_and_shared_contract():
    """The approved extension keeps both transports typed and one Member DTO."""
    spec=json.loads(Path('miniapp/openapi.json').read_text(encoding='utf8'))
    uuid_route=spec['paths']['/api/v1/admin/admins/{id}/revoke']['post']
    extension=spec['paths']['/api/v1/admin/admins/by-telegram-id/{telegram_id}/revoke']['post']
    assert extension['x-contract-id']=='API139' and extension['x-business-contract']=='BC02'
    assert sum(op.get('x-contract-id')=='API139' for methods in spec['paths'].values() for op in methods.values())==1
    assert next(p for p in uuid_route['parameters'] if p['in']=='path')['schema']['format']=='uuid'
    assert next(p for p in extension['parameters'] if p['in']=='path')['name']=='telegram_id'
    assert extension['requestBody']==uuid_route['requestBody']
    assert extension['responses']['200']==uuid_route['responses']['200']
    assert {'403','404','409','422','503'}<=extension['responses'].keys()
    assert {p['name'] for p in extension['parameters'] if p['in']=='header' and p['required']}=={'X-Request-ID','Idempotency-Key'}
