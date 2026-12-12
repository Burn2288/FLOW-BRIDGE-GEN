"""Owner-operated VDS migration/ACL gate; credentials stay in container env."""
import asyncio, hashlib, json, os, sys
from pathlib import Path
from urllib.parse import urlsplit, urlunsplit, quote
import asyncpg
from elevenbot import db
from elevenbot.r1_runtime_acl import apply_runtime_acl, FUNCTIONS, READ_TABLES

async def main():
    target=sys.argv[1]
    if target not in ('flowbridge_restore_20261202','elevenbot'):
        raise ValueError('unexpected qualification database')
    owner=urlsplit(os.environ['DATABASE_URL'])
    if owner.hostname!='db' or owner.username!='elevenbot' or owner.path!='/elevenbot':
        raise ValueError('database binding mismatch')
    dsn=urlunsplit(owner._replace(path='/'+target))
    runtime=urlunsplit(owner._replace(netloc='elevenbot_app:'+quote(os.environ['APP_DB_PASSWORD'],safe='')+'@db:5432',path='/'+target))
    pool=await asyncpg.create_pool(dsn,min_size=1,max_size=2,server_settings={'search_path':'public'})
    try:
        files=sorted((Path(db.__file__).resolve().parents[2]/'migrations').glob('*.sql'))
        expected={p.name:hashlib.sha256(p.read_text(encoding='utf-8').encode()).hexdigest() for p in files}
        async with pool.acquire() as c:
            applied={r['version']:r['sha256'] for r in await c.fetch('SELECT version,sha256 FROM schema_migrations')}
            if set(applied)-set(expected) or any(expected[k]!=v for k,v in applied.items()):
                raise ValueError('migration manifest divergence')
        await db.migrate(pool)
        async with pool.acquire() as c:
            await apply_runtime_acl(c,'elevenbot_app')
            assert await c.fetchval('SELECT count(*) FROM schema_migrations')==len(expected)
        c=await asyncpg.connect(runtime,server_settings={'search_path':'public'})
        try:
            role=await c.fetchrow('SELECT rolsuper,rolcreatedb,rolcreaterole FROM pg_roles WHERE rolname=current_user')
            assert not any(role.values())
            assert not await c.fetchval("SELECT pg_has_role(current_user,'elevenbot','MEMBER')")
            assert not await c.fetchval("SELECT EXISTS(SELECT 1 FROM pg_tables WHERE schemaname='public' AND tableowner=current_user)")
            assert not await c.fetchval("SELECT has_schema_privilege(current_user,'public','CREATE')")
            for name in (*READ_TABLES,'r1_mutation_receipts','r1_authority_member_receipts','r1_pilot_member_receipts','http_admin_role_events'):
                for privilege in ('INSERT','UPDATE','DELETE','TRUNCATE'):
                    assert not await c.fetchval('SELECT has_table_privilege(current_user,$1,$2)',name,privilege),(name,privilege)
            for name in ('r1_mutation_receipts','r1_authority_member_receipts','r1_pilot_member_receipts'):
                assert not await c.fetchval('SELECT has_table_privilege(current_user,$1,\'SELECT\')',name)
            assert not await c.fetchval("SELECT has_table_privilege(current_user,'audit_events','TRUNCATE')")
            for signature in FUNCTIONS:
                assert await c.fetchval('SELECT has_function_privilege(current_user,$1,\'EXECUTE\')',signature)
            for signature in ('r1_mutate_authority(uuid,bigint,boolean,bigint,uuid,text)','r1_mutate_pilot(uuid,bigint,boolean,bigint,uuid,text)'):
                assert not await c.fetchval('SELECT has_function_privilege(current_user,$1,\'EXECUTE\')',signature)
            denied=0
            if target!='elevenbot':
                for sql in ('UPDATE r1_admin_members SET active=active WHERE false','DELETE FROM r1_mutation_receipts WHERE false','TRUNCATE audit_events','SELECT * FROM r1_authority_member_receipts LIMIT 0','SELECT r1_mutate_authority(NULL,NULL,NULL,NULL,NULL,NULL)'):
                    tx=c.transaction(); await tx.start()
                    try:
                        await c.execute(sql)
                    except asyncpg.InsufficientPrivilegeError:
                        denied+=1
                    finally:
                        await tx.rollback()
                assert denied==5
                async with c.transaction():
                    await c.execute('SELECT r1_lock_authority(); SELECT r1_lock_admission()')
            print(json.dumps({'classification':'VDS_RUNTIME','target':'isolated_restore' if target!='elevenbot' else 'source_sandbox','manifest_before':len(applied),'manifest_after':len(expected),'new_migrations':sorted(set(expected)-set(applied)),'actual_runtime_acl':'PASS','rolled_back_denial_probes':denied}))
        finally:
            await c.close()
    finally:
        await pool.close()

asyncio.run(main())
