"""Synthetic legal text only, on the project's guarded disposable PostgreSQL."""
import asyncio
import hashlib
import json
import os
from pathlib import Path
from uuid import UUID, uuid4

import asyncpg
import pytest
import pytest_asyncio

from elevenbot import r121_legal as legal
from elevenbot.db import migrate
from scripts.disposable_test_db import require_disposable_dsn


@pytest_asyncio.fixture
async def env(synthetic_package,monkeypatch):
    """Test the separate schema/import phases without an explicit user accept."""
    from unittest.mock import AsyncMock
    from elevenbot.core import Service
    from elevenbot.config import Config
    from elevenbot.admin_authority import bootstrap_authority
    dsn=require_disposable_dsn(os.environ);schema='test_'+uuid4().hex
    control=await asyncpg.connect(dsn);pool=None
    try:
        await control.execute("DO $$ BEGIN IF to_regrole('elevenbot_app') IS NULL THEN CREATE ROLE elevenbot_app NOLOGIN; END IF; END $$")
        await control.execute(f'CREATE SCHEMA {schema}')
        pool=await asyncpg.create_pool(dsn,min_size=1,max_size=5,server_settings={'search_path':schema})
        with monkeypatch.context() as patch:
            patch.setattr(legal,'bootstrap',AsyncMock())
            await migrate(pool)
        cfg=Config(access_mode='public');svc=Service(pool,cfg);owner=await svc.identity(100)
        await pool.execute("UPDATE identities SET terms_version='1',accepted_at=now() WHERE user_id=$1",owner)
        async with pool.acquire() as conn:
            await bootstrap_authority(conn,100,[],approval='synthetic legal fixture owner')
        yield pool,cfg,svc,owner
    finally:
        if pool:await pool.close()
        await control.execute(f'DROP SCHEMA IF EXISTS {schema} CASCADE');await control.close()


@pytest.fixture
def synthetic_package(tmp_path, monkeypatch):
    root = tmp_path/'synthetic_package'
    (root/'legal').mkdir(parents=True)
    terms = b'\xef\xbb\xbf# Synthetic terms\r\n\r\nNo real legal effect.  \r\n'
    privacy = b'# Synthetic privacy\n\n- Fake fixture data only\n'
    (root/'legal'/'terms.md').write_bytes(terms)
    (root/'legal'/'privacy.md').write_bytes(privacy)
    monkeypatch.setattr(legal,'files',lambda package:root)
    return terms,privacy


@pytest_asyncio.fixture
async def ready(env, synthetic_package):
    pool,_,_,owner = env
    async with pool.acquire() as conn:
        await legal.bootstrap(conn)
    return pool,owner


async def stage(conn, owner, text='# Synthetic replacement\n\nKeep this whitespace.  \n', kind='terms'):
    current = await legal.current(conn,kind)
    draft = await legal.save_draft(conn,owner,kind,{
        'markdown':text,'expected_revision':current['revision'],'reason':'Synthetic edit'})
    preview = await legal.preview(conn,owner,kind,{
        'draft_version':draft['id'],'expected_revision':draft['revision']})
    command = {'expected_revision':draft['revision'],'preview_id':preview['preview']['id'],
               'fingerprint':preview['preview']['fingerprint'],'reason':'Synthetic test publication'}
    return draft,preview,command


async def test_bootstrap_exact_hash_restart_no_legacy_backfill_and_fail_closed(env, synthetic_package):
    pool,_,_,owner = env
    identities = await pool.fetch('SELECT * FROM identities ORDER BY platform,external_id')
    async with pool.acquire() as conn:
        with pytest.raises(legal.LegalError) as error:
            await legal.bundle(conn)
        assert (error.value.status,error.value.code)==(503,'DOCUMENT_NOT_PUBLISHED')
        initial = await legal.bootstrap(conn)
        assert initial['test_only'] and len(initial['version'])==64
        terms = await legal.current(conn,'terms')
        assert terms['markdown']=='# Synthetic terms\n\nNo real legal effect.  \n'
        assert terms['raw_source_hash']==hashlib.sha256(synthetic_package[0]).hexdigest()
        assert terms['hash']==hashlib.sha256(terms['markdown'].encode()).hexdigest()
        assert not await legal.is_current(conn,owner)
        assert await conn.fetchval('SELECT count(*) FROM legal_consents')==0
    # Reconnect/restart: content is DB-owned and not re-read from changed package.
    async with pool.acquire() as conn:
        assert await legal.bootstrap(conn)==initial
        draft,_,command = await stage(conn,owner)
        assert await legal.bundle(conn)==initial
        published = await legal.publish(conn,owner,'terms',command)
        after = await legal.bundle(conn)
        assert after!=initial
        assert await legal.bootstrap(conn)==after
        assert (await legal.current(conn,'terms'))['id']==published['id']
        assert draft['id']!=published['id']
    assert await pool.fetch('SELECT * FROM identities ORDER BY platform,external_id')==identities
    assert await pool.fetchval('SELECT count(*) FROM legal_document_versions')==4


def test_safe_renderer_and_canonical_bytes():
    text, digest, raw = legal.canonicalize(b'\xef\xbb\xbf# Fake\r\n\r\nA  \r\n')
    assert text=='# Fake\n\nA  \n' and digest!=raw
    assert legal.canonicalize('A  \n')[1]!=legal.canonicalize('A\n')[1]
    rendered = legal.render('# Fixture\n\n- Safe & text\n- [Site](https://example.test/a?x=1&y=2)\n\n1. Item')
    assert '<h1>Fixture</h1>' in rendered and '<ul>' in rendered and '<ol>' in rendered
    assert 'Safe &amp; text' in rendered and 'x=1&amp;y=2' in rendered
    for unsafe in ('<script>alert(1)</script>','<!-- comment -->','[x](javascript:alert(1))',
                   '[x](data:text/html,test)','![remote](https://example.test/a.png)',
                   '[x](http://example.test)','[x](https://user:pass@example.test)'):
        with pytest.raises(legal.LegalError) as error:
            legal.render(unsafe)
        assert (error.value.status,error.value.code)==(422,'UNSAFE_MARKDOWN')
    for invalid in ('x'*(100*1024+1),'\x00',b'\xff'):
        with pytest.raises(legal.LegalError):
            legal.canonicalize(invalid)


async def test_durable_preview_cas_rollback_immutable_history_export_and_consent(ready):
    pool,owner = ready
    async with pool.acquire() as conn:
        before = await legal.bundle(conn)
        accepted = await legal.accept(conn,owner,before['documents'],'bot',uuid4())
        assert accepted['current'] and await legal.is_current(conn,owner)
        first = await legal.current(conn,'terms')
        draft,p,command = await stage(conn,owner)
        assert p['document']['hash']==draft['hash'] and p['diff']['before']==first['markdown']
        # A draft alone is not consent authority. Publish cannot take arbitrary source.
        assert await legal.is_current(conn,owner)
        with pytest.raises(legal.LegalError) as error:
            await legal.publish(conn,owner,'terms',command|{'markdown':'unpreviewed'})
        assert error.value.status==422
        with pytest.raises(legal.LegalError) as error:
            await legal.publish(conn,owner,'terms',command|{'fingerprint':'0'*64})
        assert error.value.code=='PREVIEW_STALE'
        published = await legal.publish(conn,owner,'terms',command)
        assert published['state']=='published' and published['hash']==draft['hash']
        assert not await legal.is_current(conn,owner)
        with pytest.raises(legal.LegalError) as error:
            await legal.accept(conn,owner,before['documents'],'user_app',uuid4())
        assert (error.value.status,error.value.code)==(409,'LEGAL_VERSION_STALE')
        with pytest.raises(legal.LegalError) as error:
            await legal.publish(conn,owner,'terms',command)
        assert error.value.code=='STALE_REVISION'
        pair = await legal.bundle(conn)
        request = uuid4()
        receipt = await legal.accept(conn,owner,pair['documents'],'user_app',request)
        assert receipt['current'] and not receipt['replay']
        replay = await legal.accept(conn,owner,list(reversed(pair['documents'])),'user_app',request)
        assert replay==receipt|{'replay':True}
        with pytest.raises(legal.LegalError) as error:
            await legal.accept(conn,owner,pair['documents'],'bot',request)
        assert error.value.code=='IDEMPOTENCY_CONFLICT'
        revoke_key = uuid4()
        assert not (await legal.revoke(conn,owner,'bot',revoke_key))['current']
        assert (await legal.revoke(conn,owner,'bot',revoke_key))['replay']
        assert not await legal.is_current(conn,owner)
        # Retrying the old accept command must not undo the later revocation.
        assert not (await legal.accept(conn,owner,pair['documents'],'user_app',request))['current']
        await legal.accept(conn,owner,pair['documents'],'bot',uuid4())
        assert await legal.is_current(conn,owner)
        preview = await legal.preview(conn,owner,'terms',{
            'draft_version':first['id'],'expected_revision':published['revision']})
        restored = await legal.rollback(conn,owner,'terms',{
            'source_version':first['id'],'expected_revision':published['revision'],
            'preview_id':preview['preview']['id'],'fingerprint':preview['preview']['fingerprint'],
            'reason':'Synthetic rollback'})
        assert restored['rollback_of']==first['id'] and restored['id']!=first['id']
        assert restored['hash']==first['hash'] and restored['markdown']==first['markdown']
        assert not await legal.is_current(conn,owner)
        history = await legal.versions(conn,'terms',limit=2)
        remaining = await legal.versions(conn,'terms',cursor=history['next_cursor'],limit=2)
        assert [x['version_revision'] for x in history['items']+remaining['items']]==['4','3','2','1']
        assert history['items'][0]['state']=='published' and remaining['items'][-1]['state']=='superseded'
        with pytest.raises(legal.LegalError):
            await legal.versions(conn,'privacy',cursor=history['next_cursor'])
        exported = await legal.export(conn)
        assert json.dumps(exported,sort_keys=True)==json.dumps(await legal.export(conn),sort_keys=True)
        own = await legal.export(conn,owner)
        assert len(own['legal_consents'])==3 and len(own['legal_consent_events'])==4
        assert all(row['user_id']==str(owner) for row in own['legal_consents'])
        for table in ('legal_document_versions','legal_consents','legal_consent_events','legal_audit','legal_previews'):
            with pytest.raises(asyncpg.RaiseError,match='immutable'):
                async with conn.transaction():
                    await conn.execute(f'DELETE FROM {table}')


async def test_publish_lock_rejects_concurrent_stale_accept_atomically(ready):
    pool,owner = ready
    async with pool.acquire() as publishing, pool.acquire() as accepting:
        old = await legal.bundle(accepting)
        _,_,command = await stage(publishing,owner)
        pub_pid = await publishing.fetchval('SELECT pg_backend_pid()')
        accept_pid = await accepting.fetchval('SELECT pg_backend_pid()')
        async with publishing.transaction():
            await legal.publish(publishing,owner,'terms',command)
            task = asyncio.create_task(legal.accept(accepting,owner,old['documents'],'bot',uuid4()))
            try:
                async with asyncio.timeout(5):
                    while not await pool.fetchval('SELECT $1::int=ANY(pg_blocking_pids($2::int))',pub_pid,accept_pid):
                        assert not task.done()
                        await asyncio.sleep(.01)
            except BaseException:
                task.cancel()
                await asyncio.gather(task,return_exceptions=True)
                raise
        with pytest.raises(legal.LegalError) as error:
            await task
        assert (error.value.status,error.value.code)==(409,'LEGAL_VERSION_STALE')
        assert await pool.fetchval('SELECT count(*) FROM legal_consents')==0
        assert await pool.fetchval('SELECT count(*) FROM legal_consent_events')==0
        now = await legal.bundle(accepting)
        receipts = await asyncio.gather(
            legal.accept(accepting,owner,now['documents'],'bot',uuid4()),
            legal.accept(publishing,owner,now['documents'],'user_app',uuid4()))
        assert all(receipt['current'] for receipt in receipts)
        assert await pool.fetchval('SELECT count(*) FROM legal_consents')==2
        assert await pool.fetchval('SELECT count(*) FROM legal_consent_events')==2


async def test_current_admin_required_stale_draft_and_runtime_grants(ready, env):
    pool,owner = ready
    ordinary = await env[2].identity(101)
    async with pool.acquire() as conn:
        with pytest.raises(legal.LegalError) as error:
            await legal.save_draft(conn,ordinary,'terms',{'markdown':'Synthetic','expected_revision':'1','reason':'Denied'})
        assert (error.value.status,error.value.code)==(403,'ADMIN_REQUIRED')
        first,p,command = await stage(conn,owner)
        latest = await legal.save_draft(conn,owner,'terms',{
            'markdown':'New synthetic draft','expected_revision':first['revision'],'reason':'Supersede draft'})
        with pytest.raises(legal.LegalError) as error:
            await legal.publish(conn,owner,'terms',command)
        assert error.value.code=='STALE_REVISION'
        with pytest.raises(legal.LegalError):
            await legal.preview(conn,owner,'terms',{'draft_version':first['id'],'expected_revision':latest['revision']})
        await legal.delete_draft(conn,owner,'terms',{'expected_revision':latest['revision'],'reason':'Synthetic tombstone'})
        assert (await legal.current(conn,'terms'))['hash']!=latest['hash']
    schema = await pool.fetchval('SELECT current_schema()')
    role = 'r121_runtime_'+uuid4().hex
    await pool.execute(f'CREATE ROLE {role} NOLOGIN')
    try:
        await pool.execute(f'GRANT elevenbot_app TO {role}')
        await pool.execute(f'GRANT USAGE ON SCHEMA {schema} TO {role}')
        # Existing runtime privileges, not owner/table-wide grants on new tables.
        await pool.execute(f'GRANT SELECT,UPDATE ON users TO {role}')
        await pool.execute(f'GRANT SELECT ON identities,http_admin_role_events TO {role}')
        async with pool.acquire() as conn:
            await conn.execute(f'SET ROLE {role}')
            try:
                assert (await legal.current(conn,'terms'))['state']=='published'
                with pytest.raises(legal.LegalError) as error:
                    await legal.bootstrap(conn)
                assert error.value.status==403
                _,_,command = await stage(conn,owner,'# Synthetic runtime publication\n')
                await legal.publish(conn,owner,'terms',command)
                pair = await legal.bundle(conn)
                assert (await legal.accept(conn,ordinary,pair['documents'],'user_app',uuid4()))['current']
                assert await legal.is_current(conn,ordinary)
                assert not (await legal.revoke(conn,ordinary,'bot',uuid4()))['current']
                for sql in ('UPDATE legal_consents SET channel=\'bot\'','DELETE FROM legal_document_versions',
                            'DELETE FROM legal_document_heads','UPDATE legal_previews SET fingerprint=\'forged\''):
                    with pytest.raises(asyncpg.InsufficientPrivilegeError):
                        async with conn.transaction():
                            await conn.execute(sql)
            finally:
                await conn.execute('RESET ROLE')
    finally:
        await pool.execute(f'DROP OWNED BY {role}')
        await pool.execute(f'DROP ROLE {role}')


async def test_additive_upgrade_preserves_unknown_legacy_evidence_and_missing_schema_fails_closed(synthetic_package):
    dsn = require_disposable_dsn(os.environ)
    admin = await asyncpg.connect(dsn)
    schema = 'test_'+uuid4().hex
    pool = None
    try:
        await admin.execute(f'CREATE SCHEMA {schema}')
        pool = await asyncpg.create_pool(dsn,min_size=1,max_size=2,server_settings={'search_path':schema})
        async with pool.acquire() as conn:
            with pytest.raises(legal.LegalError) as error:
                await legal.bundle(conn)
            assert (error.value.status,error.value.code)==(503,'LEGAL_SCHEMA_UNAVAILABLE')
            await conn.execute('CREATE TABLE schema_migrations(version text PRIMARY KEY,sha256 text NOT NULL)')
            for path in sorted(Path('migrations').glob('*.sql')):
                if path.name>='072':
                    break
                sql = path.read_text(encoding='utf-8')
                await conn.execute(sql)
                await conn.execute('INSERT INTO schema_migrations VALUES($1,$2)',path.name,hashlib.sha256(sql.encode()).hexdigest())
            user = uuid4()
            await conn.execute('INSERT INTO users(id) VALUES($1)',user)
            await conn.execute("INSERT INTO identities(platform,external_id,user_id,terms_version,accepted_at) VALUES('telegram',789,$1,'1','2026-01-01T00:00:00Z')",user)
            before = await conn.fetch('SELECT * FROM identities')
        await migrate(pool)
        async with pool.acquire() as conn:
            await legal.bootstrap(conn)
            assert await conn.fetch('SELECT * FROM identities')==before
            assert not await legal.is_current(conn,user)
            assert await conn.fetchval('SELECT count(*) FROM legal_consents')==0
            legacy=await conn.fetchrow('SELECT terms_version,accepted_at,evidence_kind FROM legacy_legal_consents WHERE user_id=$1',user)
            assert legacy['terms_version']==before[0]['terms_version'] and legacy['accepted_at']==before[0]['accepted_at']
            assert legacy['evidence_kind']=='legacy_version_hash_unknown'
            initial = await legal.bundle(conn)
        await migrate(pool)
        async with pool.acquire() as conn:
            assert await legal.bootstrap(conn)==initial
            assert await conn.fetchval('SELECT count(*) FROM legal_document_versions')==2
    finally:
        if pool:
            await pool.close()
        await admin.execute(f'DROP SCHEMA IF EXISTS {schema} CASCADE')
        await admin.close()
