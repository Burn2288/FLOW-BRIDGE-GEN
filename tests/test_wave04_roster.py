"""Synthetic accounts over real disposable PostgreSQL/HTTP; no native evidence."""
import json
from uuid import uuid4

import pytest
from aiohttp.test_utils import TestClient, TestServer

from miniapp.backend.web import create_app
from test_r1_http_access import prepare, login, mutation, ADMIN, USER

LOOKUP = '/api/v1/admin/roster/lookup'
MEMBER = '/api/v1/admin/roster/member'


async def observation(pool, update, external, username=None, name='Synthetic profile'):
    await pool.execute('INSERT INTO inbox(update_id,payload,done) VALUES($1,$2::jsonb,true)', update,
        json.dumps({'message': {'from': {'id': external, 'username': username, 'first_name': name},
                                'text': 'PRIVATE_BODY_MUST_NOT_LEAK'}}))


async def test_lookup_latest_db_observation_numeric_contracts_and_no_identity_creation(uninitialized_env):
    pool, cfg, a, b, c = await prepare(uninitialized_env)
    await observation(pool, 1, 102, 'OldFixture')
    await observation(pool, 2, 102, 'CurrentFixture', '<script>synthetic</script>')
    await observation(pool, 3, 999, 'UnknownFixture')
    count = await pool.fetchval('SELECT count(*) FROM identities')
    async with TestClient(TestServer(create_app(pool,cfg))) as client:
        h = await login(client,cfg,100)
        response = await client.get(LOOKUP, headers=h, params={'username':'@currentfixture'})
        assert response.status == 200
        profile = (await response.json())['data']['profile']
        assert profile['telegram_id'] == '102' and profile['username'] == 'CurrentFixture'
        assert profile['first_name'] == '<script>synthetic</script>'  # frontend must render text
        assert 'PRIVATE_BODY_MUST_NOT_LEAK' not in await response.text()
        for username in ('OldFixture','UnknownFixture','AbsentFixture'):
            response = await client.get(LOOKUP, headers=h, params={'username': username})
            assert (await response.json())['data']['profile'] is None
        numeric = await client.get(LOOKUP, headers=h, params={'telegram_id':'101'})
        profile = (await numeric.json())['data']['profile']
        assert profile['telegram_id']=='101' and profile['username'] is None and profile['observed_at'] is None
        # API04/API07 remain exact numeric and retain their closed DTOs.
        for resource in ('admins','testers'):
            assert (await client.get('/api/v1/admin/'+resource, headers=h, params={'search':'CurrentFixture'})).status == 422
        response = await client.get('/api/v1/admin/admins', headers=h, params={'search':'101'})
        item = (await response.json())['data']['items'][0]
        assert set(item)=={'user_id','telegram_id','active','state','protected_owner','revision','updated_at'}
    assert await pool.fetchval('SELECT count(*) FROM identities') == count


async def test_ambiguous_username_and_latest_removal_are_honest(uninitialized_env):
    pool,cfg,*_ = await prepare(uninitialized_env)
    await observation(pool,1,101,'SharedFixture')
    await observation(pool,2,102,'sharedfixture')
    async with TestClient(TestServer(create_app(pool,cfg))) as client:
        h=await login(client,cfg,100)
        response=await client.get(LOOKUP,headers=h,params={'username':'SharedFixture'})
        assert response.status==409 and (await response.json())['error']['code']=='AMBIGUOUS_USERNAME'
        await observation(pool,3,102,None)
        response=await client.get(LOOKUP,headers=h,params={'username':'SharedFixture'})
        assert (await response.json())['data']['profile']['telegram_id']=='101'
        await pool.execute('DELETE FROM inbox')
        response=await client.get(LOOKUP,headers=h,params={'username':'SharedFixture'})
        assert (await response.json())['data']['profile'] is None


async def test_real_member_metadata_bootstrap_and_history_pagination(uninitialized_env):
    pool,cfg,a,b,c=await prepare(uninitialized_env)
    await observation(pool,1,100,'OwnerFixture')
    await observation(pool,2,102,'PilotFixture')
    async with TestClient(TestServer(create_app(pool,cfg))) as client:
        h=await login(client,cfg,100)
        # Pilot import has no recorded actor: no fabricated person or audit event.
        response=await client.get(MEMBER,headers=h,params={'domain':'testers','telegram_id':'102'})
        data=(await response.json())['data']
        assert data['added_at'] and data['added_by'] is None and data['history']==[]
        for enabled,rev in ((False,0),(True,1),(False,2)):
            path='/api/v1/admin/testers'+('' if enabled else '/102/revoke')
            body={'expected_revision':str(rev),'reason':'synthetic roster history'}
            if enabled: body['telegram_id']='102'
            assert (await client.post(path,headers=mutation(h),json=body)).status in (200,201)
        params={'domain':'testers','telegram_id':'102','limit':'2'}
        response=await client.get(MEMBER,headers=h,params=params)
        data=(await response.json())['data']
        assert data['added_by']['user_id']==str(a)
        assert data['added_by']['telegram_id']=='100'
        assert data['profile']['username']=='PilotFixture'
        assert [x['revision'] for x in data['history']]==['3','2']
        assert [x['before_active'] for x in data['history']]==[True,False]
        assert data['next_before_revision']=='2'
        response=await client.get(MEMBER,headers=h,params=params|{'before_revision':'2'})
        data=(await response.json())['data']
        assert len(data['history'])==1 and data['history'][0]['before_active'] is None
        # Preserve existing legacy namespace, including bootstrap event.
        response=await client.get(MEMBER,headers=h,params={'domain':'admins','telegram_id':'101','history_source':'legacy'})
        data=(await response.json())['data']
        assert data['added_by']['telegram_id']=='100'
        assert data['history'][0]['after_role']=='ADMIN'
        assert data['history'][0]['source_namespace']=='http_admin_role_events'
        assert data['history'][0]['before_role'] is None
        assert 'PRIVATE_BODY_MUST_NOT_LEAK' not in await response.text()


async def test_new_reads_current_authority_scope_origin_and_input_guards(uninitialized_env):
    pool,cfg,a,b,c=await prepare(uninitialized_env)
    async with TestClient(TestServer(create_app(pool,cfg))) as client:
        owner=await login(client,cfg,100); bh=await login(client,cfg,101); user=await login(client,cfg,102,'user')
        queries=[(LOOKUP,{'username':'MissingFixture'}),(MEMBER,{'domain':'admins','telegram_id':'100'})]
        for path,params in queries:
            assert (await client.get(path,headers=ADMIN,params=params)).status==401
            assert (await client.get(path,headers=user,params=params)).status==403
            assert (await client.get(path,headers=owner|{'Origin':'https://foreign.invalid'},params=params)).status==403
        denied=await client.post(f'/api/v1/admin/admins/{b}/revoke',headers=mutation(owner),json={'expected_revision':'0','reason':'synthetic revoke'})
        assert denied.status==200
        for path,params in queries: assert (await client.get(path,headers=bh,params=params)).status==403
        for params in ({},{'username':'bad*name'},{'username':'MissingFixture','telegram_id':'100'}, {'telegram_id':'0001'}):
            assert (await client.get(LOOKUP,headers=owner,params=params)).status==422
        for params in ({'domain':'arbitrary','telegram_id':'100'},{'domain':'admins','telegram_id':'100','limit':'1000'}, {'domain':'testers','telegram_id':'102','history_source':'legacy'}):
            assert (await client.get(MEMBER,headers=owner,params=params)).status==422
        assert (await client.get(MEMBER,headers=owner,params={'domain':'admins','telegram_id':'999'})).status==404


async def test_extension_errors_without_version_header_and_pending_metadata(uninitialized_env):
    pool,cfg,*_=await prepare(uninitialized_env)
    async with TestClient(TestServer(create_app(pool,cfg))) as client:
        h=await login(client,cfg,100)
        h.pop('X-Contract-Version')
        missing=await client.get(LOOKUP,headers=h,params={'username':'bad?name'})
        assert missing.status==422 and (await missing.json())['error']['code']=='INVALID_INPUT'
        dup=await client.get(LOOKUP,headers=h,params=[('username','KnownFixture'),('username','OtherFixture')])
        assert dup.status==422
        created=await client.post('/api/v1/admin/admins',headers=mutation(h),json={'telegram_id':'103','reason':'synthetic pending','expected_revision':'0'})
        assert created.status==201
        count=await pool.fetchval('SELECT count(*) FROM identities')
        response=await client.get(MEMBER,headers=h,params={'domain':'admins','telegram_id':'103'})
        data=(await response.json())['data']
        assert data['profile'] is None and data['added_by']['user_id']
        assert data['history'][0]['before_active'] is None
        assert data['history'][0]['after_active'] is True
        assert data['history'][0]['source_namespace']=='r1_authority_audit'
        assert set(data)=={'telegram_id','profile','added_at','added_by','history','next_before_revision','profile_coverage'}
        assert await pool.fetchval('SELECT count(*) FROM identities')==count


async def test_bootstrap_grant_actor_survives_self_revoke(uninitialized_env):
    pool,cfg,a,b,c=await prepare(uninitialized_env)
    async with TestClient(TestServer(create_app(pool,cfg))) as client:
        owner=await login(client,cfg,100);ordinary=await login(client,cfg,101)
        response=await client.post(f'/api/v1/admin/admins/{b}/revoke',headers=mutation(ordinary),json={'expected_revision':'0','reason':'synthetic self revoke'})
        assert response.status==200
        response=await client.get(MEMBER,headers=owner,params={'domain':'admins','telegram_id':'101'})
        data=(await response.json())['data']
        assert data['added_by']['user_id']==str(a)  # original grant, not last revoker b
        assert data['history'][0]['actor_user_id']==str(b)
