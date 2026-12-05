"""Canonical PG registry + scoped loopback HTTP; no external provider requests."""
from copy import deepcopy
from uuid import UUID,uuid4
import json
import asyncpg
import pytest
from aiohttp.test_utils import TestClient,TestServer
from elevenbot import provider_lifecycle as core
from elevenbot.r112_templates import example_template,KINDS
from miniapp.backend.web import create_app
from test_r111_integration import sessions,runtime_pool,ADMIN,USER


def body(kind,key):
    return {'provider_key':key,'title':'Synthetic '+kind,'template_kind':kind,'config':example_template(kind),'expected_revision':'0','reason':'Synthetic isolated registry fixture'}


async def post(client,path,data,operation=None):
    r=await client.post(path,json=data,headers={'Idempotency-Key':operation or str(uuid4())})
    assert r.status in (200,201,202),(r.status,await r.text())
    return (await r.json())['data']


async def verified(client,dto):
    path='/api/v1/admin/providers/'+dto['provider_key']
    command={'draft_version':dto['draft_version'],'expected_revision':dto['revision']}
    preview=await post(client,path+'/preview',command)
    tested=await post(client,path+'/test',command|{'fixture_id':dto['draft']['template_kind']})
    assert tested['version_id']==dto['draft_version'] and tested['paid_jobs_created']==0 and not tested['network_used']
    return {'preview_id':preview['preview']['id'],'fingerprint':preview['preview']['fingerprint'],'expected_revision':dto['revision'],'reason':'Publish synthetic tested version'}


async def test_three_types_persist_exact_evidence_and_scoped_runtime_acl(env):
    pool,cfg,svc,owner=env;other=await svc.identity(101);await svc.accept(other);await sessions(pool,owner,other)
    jobs=await pool.fetchval('SELECT count(*) FROM task_price_quotes')
    async with runtime_pool(pool) as runtime,TestClient(TestServer(create_app(runtime,cfg)),headers=ADMIN) as client:
        root='/api/v1/admin/providers'
        listing=(await (await client.get(root)).json())['data'];assert set(listing['templates'])==set(KINDS)
        for index,kind in enumerate(KINDS):
            value=body(kind,'fixture'+str(index));operation=str(uuid4());dto=await post(client,root,value,operation)
            assert await post(client,root,value,operation)==dto
            assert (await client.post(root,json=value|{'title':'different'},headers={'Idempotency-Key':operation})).status==409
            path=root+'/'+dto['provider_key'];saved=(await (await client.get(path+'/draft')).json())['data'];assert saved==dto
            assert (await client.post(path+'/publish',json={'expected_revision':dto['revision'],'preview_id':str(uuid4()),'fingerprint':'x'*64,'reason':'Missing evidence'},headers={'Idempotency-Key':str(uuid4())})).status==409
            confirm=await verified(client,dto);dto=await post(client,path+'/publish',confirm)
            assert dto['state']=='published' and dto['draft'] is None and dto['generation_enabled'] is False and dto['live_verified'] is False
            from elevenbot.aggregate import ProviderRegistry
            async with runtime.acquire() as c,c.transaction(): assert (await ProviderRegistry().configured_binding(c,dto['provider_key']))['id']==dto['published_version']
            assert (await client.get(path,headers=USER)).status==403
            bad=value|{'config':value['config']|{'secret_value':'not-a-real-secret'}};bad['provider_key']='bad'+str(index)
            assert (await client.post(root,json=bad,headers={'Idempotency-Key':str(uuid4())})).status==422
        assert await pool.fetchval('SELECT count(*) FROM task_price_quotes')==jobs
        assert await pool.fetchval('SELECT count(*) FROM provider_registry_heads')==3
        # SQL privileges and immutable trigger both guard historical evidence.
        async with runtime.acquire() as c:
            with pytest.raises(asyncpg.InsufficientPrivilegeError): await c.execute('DELETE FROM provider_config_versions')
            with pytest.raises(asyncpg.InsufficientPrivilegeError): await c.execute("UPDATE provider_registry_heads SET created_by=$1",other)
        with pytest.raises(asyncpg.RaiseError): await pool.execute("UPDATE provider_config_versions SET title='tampered'")


async def test_edit_stale_revision_disable_enable_and_rollback_copy_preserves_history(env):
    pool,cfg,svc,owner=env;other=await svc.identity(101);await svc.accept(other);await sessions(pool,owner,other)
    async with TestClient(TestServer(create_app(pool,cfg)),headers=ADMIN) as client:
        root='/api/v1/admin/providers';dto=await post(client,root,body('sync_json','versions'))
        first=dto['draft_version'];dto=await post(client,root+'/versions/publish',await verified(client,dto));path=root+'/versions'
        config=deepcopy(dto['published']['config']);config['operations']['generate']['path']='/v2/generate'
        edit={'title':'New version','template_kind':'sync_json','config':config,'reason':'Second synthetic version','expected_revision':dto['revision']}
        r=await client.put(path+'/draft',json=edit,headers={'Idempotency-Key':str(uuid4())});assert r.status==200;draft=(await r.json())['data']
        assert draft['published_version']==first and draft['draft_version']!=first
        assert (await client.put(path+'/draft',json=edit,headers={'Idempotency-Key':str(uuid4())})).status==409
        old_preview=await verified(client,draft)
        # Another state change invalidates the old preview even if draft unchanged.
        dto=await post(client,path+'/disable',{'expected_revision':draft['revision'],'reason':'Pause synthetic connection'})
        assert not dto['enabled']
        async with pool.acquire() as c,c.transaction():
            with pytest.raises(core.RegistryError,match='PROVIDER_DISABLED'): await core.published_binding(c,'versions')
        assert (await client.post(path+'/publish',json=old_preview|{'expected_revision':dto['revision']},headers={'Idempotency-Key':str(uuid4())})).status==409
        dto=await post(client,path+'/enable',{'expected_revision':dto['revision'],'reason':'Resume synthetic connection'})
        dto=await post(client,path+'/publish',await verified(client,dto));second=dto['published_version'];assert second!=first
        preview=await post(client,path+'/preview',{'expected_revision':dto['revision'],'draft_version':first,'source_version':first})
        dto=await post(client,path+'/rollback',{'expected_revision':dto['revision'],'source_version':first,'preview_id':preview['preview']['id'],'fingerprint':preview['preview']['fingerprint'],'reason':'Restore previous tested template'})
        assert dto['published_version'] not in (first,second) and dto['published']['rollback_of']==first
        assert dto['published']['config']['operations']['generate']['path']=='/generate'
        history=(await (await client.get(path+'/versions')).json())['data']
        assert len(history['items'])==3 and any(x['action']=='provider.rollback' for x in history['audit'])
        # New app/pool reads PostgreSQL version authority rather than a local cache.
        assert (await core.get_provider(pool,'versions'))['published_version']==dto['published_version']
        assert (await client.get(path+'/balance')).status==200
        assert (await (await client.get(path+'/balance')).json())['data']['amount'] is None


async def test_readonly_observations_idempotency_no_fake_balance_and_reference_redaction(env,monkeypatch):
    from miniapp.backend import r112_providers as adapter
    pool,cfg,svc,owner=env;other=await svc.identity(101);await svc.accept(other);await sessions(pool,owner,other)
    secret='synthetic-not-a-real-provider-secret';monkeypatch.setenv('CLODEX_API_KEY',secret)
    value=body('sync_json','probe');value['config'].update(base_url='https://clodex.xyz',secret_ref='CLODEX_API_KEY',auth={'scheme':'bearer'})
    calls=[]
    async def fake(config,kind,operation):
        calls.append(operation)
        # This function runs outside every registry DB transaction.
        active=await pool.fetchval("SELECT count(*) FROM pg_stat_activity WHERE datname=current_database() AND state='idle in transaction'")
        assert active==0
        return {'state':'known','amount':'0','currency':'USD','unit':'USD'} if operation=='balance' else {'state':'known','models':[{'external_model_id':'model','display_name':'Synthetic observation'}],'complete':False}
    monkeypatch.setattr(adapter,'probe',fake)
    async with TestClient(TestServer(create_app(pool,cfg)),headers=ADMIN) as client:
        root='/api/v1/admin/providers';dto=await post(client,root,value);path=root+'/probe';dto=await post(client,path+'/publish',await verified(client,dto))
        op=str(uuid4());cmd={'expected_revision':dto['revision']}
        obs=await post(client,path+'/balance/refresh',cmd,op);assert await post(client,path+'/balance/refresh',cmd,op)==obs
        assert calls==['balance'] and obs['amount']=='0'
        status=(await (await client.get(path+'/status')).json())['data'];assert status['balance']['state']=='known' and status['balance']['observed_at']
        assert secret not in json.dumps(status)
        assert (await client.post(path+'/test',json={'draft_version':dto['published_version'],'expected_revision':dto['revision'],'fixture_id':'sync_json','live':True},headers={'Idempotency-Key':str(uuid4())})).status==422
        assert (await client.post('/api/v1/session',json={'initData':'x'*13000})).status==413
        assert await pool.fetchval('SELECT count(*) FROM provider_status_observations')==1
