"""Ephemeral localhost-only Caddy/Unix-socket/Mini App/PostgreSQL exercise."""
import asyncio
import os
import socket
import ssl
import subprocess
import sys
from dataclasses import replace
from pathlib import Path
from urllib.parse import urlsplit
from uuid import uuid4

import aiohttp
import asyncpg
import pytest
from aiohttp import web
from aiohttp.test_utils import TestClient, TestServer

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / 'tests'))

from elevenbot.config import Config
from elevenbot.db import migrate
from elevenbot.telegram import TelegramApp
from elevenbot.core import Service
from elevenbot.admin_authority import bootstrap_authority
from elevenbot.admission_store import import_pilots, mutate_pilot
from miniapp.backend.web import create_app
from miniapp.tests.test_miniapp import signed
from test_ui import Bot, event
from verification.op01.miniapp_journey import check_miniapp_journey

FIXTURE_TOKEN = 'op01-test-token-not-a-real-telegram-token'
USER_ORIGIN = 'https://flowgen.jcmir.ru'
ADMIN_ORIGIN = 'https://admin.flowgen.jcmir.ru'


class LoopbackResolver(aiohttp.abc.AbstractResolver):
    """Fixture DNS pins canonical HTTPS names to loopback without external DNS."""
    async def resolve(self, host, port=0, family=socket.AF_INET):
        if host not in ('flowgen.jcmir.ru','admin.flowgen.jcmir.ru','localhost'):
            raise OSError('fixture resolver rejects external destination')
        return [{'hostname':host,'host':'127.0.0.1','port':port,'family':socket.AF_INET,
                 'proto':0,'flags':socket.AI_NUMERICHOST}]

    async def close(self):
        pass



def safe_dsn(raw, marker):
    u=urlsplit(raw)
    if not (marker=='YES' and u.scheme=='postgresql' and u.hostname=='127.0.0.1'
            and u.port==55432 and u.path=='/op01_test' and u.username=='postgres'
            and not u.query and not u.fragment):
        raise ValueError('OP01 requires its explicitly disposable local PostgreSQL service')
    return raw


def port():
    with socket.socket() as s:
        s.bind(('127.0.0.1',0))
        return s.getsockname()[1]


def test_dsn_guard_fails_before_connect():
    for value in ('postgresql://postgres:x@production.example:55432/op01_test',
                  'postgresql://postgres:x@127.0.0.1:5432/op01_test',
                  'postgresql://postgres:x@127.0.0.1:55432/other'):
        with pytest.raises(ValueError):safe_dsn(value,'YES')
    with pytest.raises(ValueError):safe_dsn('postgresql://postgres:x@127.0.0.1:55432/op01_test','NO')


async def test_unavailable_database_health_has_no_details():
    class BrokenPool:
        async def fetchval(self,sql):
            raise RuntimeError('fixture-dsn-must-not-appear')
    async with TestClient(TestServer(create_app(BrokenPool(),Config(token=FIXTURE_TOKEN)))) as client:
        response=await client.get('/healthz')
        body=await response.text()
        assert response.status==503 and 'fixture-dsn-must-not-appear' not in body and 'Traceback' not in body
        assert await response.json()=={'status':'unavailable'}


@pytest.mark.skipif(os.name=='nt',reason='Unix socket and test Caddy profile require Linux')
async def test_https_proxy_security_and_shared_postgres(tmp_path, caplog):
    dsn=safe_dsn(os.environ.get('OP01_TEST_DATABASE_URL',''),os.environ.get('OP01_DISPOSABLE_POSTGRES',''))
    schema='op01_'+uuid4().hex
    admin=await asyncpg.connect(dsn)
    pool=runner=proxy=None
    sock=tmp_path/'backend.sock'
    cert=tmp_path/'fixture-cert.pem';key=tmp_path/'fixture-key.pem';proxy_log=tmp_path/'caddy.log'
    # Exact production origins require the default HTTPS port. The listener is
    # bound only to loopback; no public DNS or ingress is involved.
    http_port,tls_port=port(),443
    assert http_port!=tls_port
    try:
        await admin.execute('CREATE SCHEMA '+schema)
        pool=await asyncpg.create_pool(dsn,min_size=1,max_size=4,server_settings={'search_path':schema})
        await migrate(pool)
        migration = await pool.fetchval("SELECT sha256 FROM schema_migrations WHERE version='044_miniapp_music_session.sql'")
        assert migration and await pool.fetchval("SELECT to_regclass('miniapp_music_sessions') IS NOT NULL")
        referral = await pool.fetchval("SELECT sha256 FROM schema_migrations WHERE version='044_referral_attribution.sql'")
        assert referral
        await migrate(pool)
        assert await pool.fetchval("SELECT sha256 FROM schema_migrations WHERE version='044_miniapp_music_session.sql'") == migration
        assert await pool.fetchval("SELECT sha256 FROM schema_migrations WHERE version='044_referral_attribution.sql'") == referral
        cfg=Config(token=FIXTURE_TOKEN,mode='clodex',access_mode='private',admin_ids=(100,),pilot_user_ids=(101,103),
                   clodex_music_owner=100, clodex_music_live=True, admin_password='fixture-password',
                   payments_enabled=False,generation_enabled=True,economy_verified=True,clodex_key='fixture-only',
                   public_image_models=('clodex:flux-schnell',),interaction_limit=100,storage=tmp_path/'storage',
                   miniapp_url=USER_ORIGIN+'/', interaction_mode='live', video_pilot=True, speech_pilot=True, clodex_model='eleven_v4',
                   catalogue_path=str(tmp_path/'catalogue.json'))
        # Explicit synthetic provisioning is separate from runtime/env authority.
        provisioning=Service(pool,replace(cfg,access_mode='public'))
        owner=await provisioning.identity(100)
        admin_actor=await provisioning.identity(104)
        async with pool.acquire() as conn:
            await bootstrap_authority(conn,100,[104],approval='OP01 approved synthetic identities')
            await import_pilots(conn,actor=owner,telegram_ids=[101,103],
                                approval='OP01 approved synthetic pilot roster',mode='private')
        await provisioning.accept(admin_actor)
        telegram=TelegramApp(pool,cfg,Bot())
        await telegram.handle(event('/start'))
        await telegram.handle(event(callback=telegram.bot.sent[-1][1].inline_keyboard[0][0].callback_data))
        owner=await telegram.svc.identity(100)
        tester=await telegram.svc.identity(101);await telegram.svc.accept(tester)
        assert await pool.fetchval("SELECT count(*) FROM identities WHERE platform='telegram' AND external_id=100")==1
        assert await pool.fetchval('SELECT count(*) FROM wallets WHERE user_id=$1',owner)==2
        assert not telegram.has_admin_session(101)

        pending_jobs=[]

        async def start_backend(config):
            app=create_app(pool,config,view=telegram if config is cfg else None,job_scheduler=pending_jobs.append)
            async def observed(request):
                return web.json_response({k:request.headers.get(k,'') for k in
                    ('Host','Forwarded','X-Forwarded-For','X-Forwarded-Proto','X-Forwarded-Host')})
            async def crash(request):
                raise RuntimeError('fixture-exception-marker')
            app.router.add_get('/api/v1/_op01-observed',observed)
            app.router.add_get('/api/v1/_op01-error',crash)
            r=web.AppRunner(app,access_log=None);await r.setup()
            site=web.UnixSite(r,str(sock));await site.start()
            assert site._server.sockets[0].family==socket.AF_UNIX
            os.chmod(sock,0o600)
            return r

        runner=await start_backend(cfg)
        subprocess.run(['openssl','req','-x509','-newkey','rsa:2048','-nodes','-days','1',
                        '-keyout',str(key),'-out',str(cert),'-subj','/CN=localhost',
                        '-addext','subjectAltName=DNS:localhost,DNS:flowgen.jcmir.ru,DNS:admin.flowgen.jcmir.ru'],check=True,stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL)
        template=(ROOT/'deploy/test/op01/Caddyfile.template').read_text(encoding='utf-8')
        for name,value in {'__HTTP_PORT__':str(http_port),'__HTTPS_PORT__':str(tls_port),
                           '__CERT_PATH__':str(cert),'__KEY_PATH__':str(key),'__SOCKET_PATH__':str(sock)}.items():
            template=template.replace(name,value)
        # Adapt only the ephemeral ingress to the same two canonical authorities.
        # Origin is passed unchanged, including hostile origins used below.
        template=template.replace('@invalid_host not host localhost',
            '@invalid_host not host localhost flowgen.jcmir.ru admin.flowgen.jcmir.ru')
        template=template.replace(f'redir https://localhost:{tls_port}{{uri}} 308',
            'redir https://{host}{uri} 308')
        template=template.replace('header_up Host localhost','header_up Host {host}')
        template=template.replace('header_up X-Forwarded-Host localhost','header_up X-Forwarded-Host {host}')
        conf=tmp_path/'Caddyfile';conf.write_text(template,encoding='utf-8')
        subprocess.run(['caddy','validate','--config',str(conf),'--adapter','caddyfile'],check=True,stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL)
        with proxy_log.open('wb') as output:
            proxy=await asyncio.create_subprocess_exec('caddy','run','--config',str(conf),'--adapter','caddyfile',stdout=output,stderr=output)
        tls=ssl.create_default_context(cafile=str(cert))
        async with aiohttp.ClientSession(connector=aiohttp.TCPConnector(ssl=tls,force_close=True,resolver=LoopbackResolver()),headers={'Origin':USER_ORIGIN}) as client:
            base=USER_ORIGIN
            for _ in range(100):
                if proxy.returncode is not None:raise RuntimeError('test Caddy exited before readiness')
                try:
                    response=await client.get(base+'/healthz');break
                except aiohttp.ClientConnectorError:
                    await asyncio.sleep(.1)
            else:raise RuntimeError('test Caddy did not become ready')
            assert response.status==200 and await response.json()=={'status':'ok'}
            assert response.headers.get('Set-Cookie') is None
            print('HTTPS_HEALTH=200; backend=unix-socket; tls=fixture-ca-verified')
            async with aiohttp.ClientSession(connector=aiohttp.TCPConnector(resolver=LoopbackResolver())) as untrusted:
                with pytest.raises(aiohttp.ClientConnectorCertificateError):await untrusted.get(base+'/healthz')
            response=await client.get(f'http://flowgen.jcmir.ru:{http_port}/healthz',allow_redirects=False)
            assert response.status==308 and response.headers['Location']==base+'/healthz'
            assert (await client.get(f'http://flowgen.jcmir.ru:{http_port}/healthz',headers={'Host':'attacker.invalid'})).status==421
            assert (await client.get(base+'/healthz',headers={'Host':'attacker.invalid'})).status in (400,404,421)
            assert (await client.get(base+'/_private')).status==404
            response=await client.get(base+'/api/v1/_op01-observed',headers={'Forwarded':'for=8.8.8.8;proto=http',
                'X-Forwarded-For':'8.8.8.8','X-Forwarded-Proto':'http','X-Forwarded-Host':'attacker.invalid'})
            observed=await response.json()
            assert observed=={'Host':'flowgen.jcmir.ru','Forwarded':'','X-Forwarded-For':'127.0.0.1',
                              'X-Forwarded-Proto':'https','X-Forwarded-Host':'flowgen.jcmir.ru'}
            print('PROXY_HEADERS=rewritten; external-listeners=loopback; nonallowlisted=404; http=308')
            response=await client.get(base+'/api/v1/wallet',headers={'Origin':'https://attacker.invalid',
                'X-Forwarded-For':'127.0.0.1','X-Forwarded-Proto':'https'})
            assert response.status==403 and 'Access-Control-Allow-Origin' not in response.headers
            assert response.headers.get('Set-Cookie') is None
            preflight=await client.options(base+'/api/v1/wallet',headers={'Origin':'https://attacker.invalid','Access-Control-Request-Method':'GET'})
            assert preflight.status==403 and 'Access-Control-Allow-Origin' not in preflight.headers
            assert (await client.post(base+'/api/v1/session',json={'initData':signed('incorrect',100)})).status==401
            assert (await client.post(base+'/api/v1/session',json={'initData':signed(FIXTURE_TOKEN,100,age=360)})).status==401
            assert (await client.post(base+'/api/v1/session',json={'initData':signed(FIXTURE_TOKEN,102)})).status==403
            assert not await pool.fetchval("SELECT EXISTS(SELECT 1 FROM identities WHERE external_id=102)")
            owner_proof=signed(FIXTURE_TOKEN,100,query_id='op01-owner')
            response=await client.post(base+'/api/v1/session',json={'initData':owner_proof})
            assert response.status==200 and response.headers.get('Set-Cookie') is None
            owner_token=(await response.json())['token']
            assert (await client.post(base+'/api/v1/session',json={'initData':owner_proof})).status==401
            response=await client.post(base+'/api/v1/session',json={'initData':signed(FIXTURE_TOKEN,101)})
            assert response.status==200
            tester_token=(await response.json())['token']
            headers={'Authorization':'Bearer '+owner_token}
            assert (await client.get(base+'/api/v1/wallet',headers=headers)).status==200
            assert (await client.get(base+'/api/v1/admin',headers={'Authorization':'Bearer '+tester_token})).status==404
            assert (await client.get(base+'/api/v1/admin/capabilities',headers={'Authorization':'Bearer '+tester_token})).status==403
            admin_headers={'Origin':ADMIN_ORIGIN}
            response=await client.post(ADMIN_ORIGIN+'/api/v1/session',headers=admin_headers,
                json={'initData':signed(FIXTURE_TOKEN,104,query_id='op01-approved-admin')})
            assert response.status==200
            admin_token=(await response.json())['token']
            assert (await client.get(ADMIN_ORIGIN+'/api/v1/admin/capabilities',
                headers={**admin_headers,'Authorization':'Bearer '+admin_token})).status==200
            assert (await client.get(ADMIN_ORIGIN+'/api/v1/admin/capabilities',
                headers={**admin_headers,'Authorization':'Bearer '+owner_token})).status==401
            assert (await client.get(base+'/api/v1/wallet',
                headers={'Authorization':'Bearer '+admin_token})).status==401
            assert (await client.post(ADMIN_ORIGIN+'/api/v1/session',headers=admin_headers,
                json={'initData':signed(FIXTURE_TOKEN,101,query_id='op01-pilot-admin-denied')})).status==403
            print('HTTPS_SESSION_SCOPES=pass; canonical-origins=true; native-launch=NOT_RUN')
            await check_miniapp_journey(telegram,owner,tester,base,cert,client,pending_jobs)
            assert (await client.post(base+'/api/v1/session',data='x'*13000,headers={'Content-Type':'application/json'})).status==413
            crash=await client.get(base+'/api/v1/_op01-error');crash_body=await crash.text()
            assert crash.status==500 and 'Traceback' not in crash_body and 'fixture-exception-marker' not in crash_body
            assert FIXTURE_TOKEN not in crash_body and owner_token not in crash_body and tester_token not in crash_body
            assert await telegram.svc.identity(100)==owner
            assert await pool.fetchval('SELECT count(*) FROM wallets WHERE user_id=$1',owner)==2
            print('HTTPS_AUTH=pass; outsider=403; tester_admin=denied; foreign_work=404; body_limit=413; no-cors/no-cookie')
            await runner.cleanup();runner=None
            sock.unlink(missing_ok=True)
            async with pool.acquire() as conn:
                await mutate_pilot(conn,actor=owner,telegram_id=101,enabled=False,expected_revision=0,
                    operation_id=uuid4(),reason='OP01 explicit synthetic revoke')
            # Old allowlist deliberately remains present: restart cannot restore it.
            runner=await start_backend(replace(cfg,pilot_user_ids=(101,103)))
            assert (await client.get(base+'/api/v1/wallet',headers={'Authorization':'Bearer '+tester_token})).status==403
            assert (await client.post(base+'/api/v1/session',json={'initData':signed(FIXTURE_TOKEN,101,age=1)})).status==403
            assert await pool.fetchval('SELECT count(*) FROM wallets WHERE user_id=$1',tester)==2
            print('REVOKE_AFTER_BACKEND_RESTART=pass; existing_wallets=preserved')
        proxy.terminate();await asyncio.wait_for(proxy.wait(),10)
        assert proxy.returncode is not None
        async with aiohttp.ClientSession() as stopped:
            with pytest.raises(aiohttp.ClientConnectorError):await stopped.get(f'http://127.0.0.1:{http_port}/')
        with pytest.raises(OSError):await asyncio.open_connection('127.0.0.1',tls_port)
        log=proxy_log.read_text(encoding='utf-8',errors='replace')
        assert FIXTURE_TOKEN not in log and owner_token not in log and tester_token not in log and admin_token not in log
        assert FIXTURE_TOKEN not in caplog.text and owner_token not in caplog.text and tester_token not in caplog.text and admin_token not in caplog.text
        print('SHUTDOWN=pass; fixture-tokens-absent-from-logs=true')
    finally:
        if proxy and proxy.returncode is None:
            proxy.terminate()
            try:await asyncio.wait_for(proxy.wait(),10)
            except TimeoutError:proxy.kill();await proxy.wait()
        if runner:await runner.cleanup()
        sock.unlink(missing_ok=True)
        assert not sock.exists()
        if pool:await pool.close()
        await admin.execute('DROP SCHEMA IF EXISTS '+schema+' CASCADE')
        assert not await admin.fetchval('SELECT EXISTS(SELECT 1 FROM pg_namespace WHERE nspname=$1)',schema)
        print('TEMP_SCHEMA_AND_UNIX_SOCKET_CLEANUP=pass')
        await admin.close()
