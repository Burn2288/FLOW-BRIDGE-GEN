"""Real HTTP + disposable PostgreSQL adapter checks, no native Telegram claims."""
import asyncio
from dataclasses import replace
from uuid import uuid4
import pytest
from aiohttp.test_utils import TestClient, TestServer
from miniapp.backend.web import create_app
from elevenbot.admin_authority import bootstrap_authority,mutate_admin
from elevenbot.admission_store import import_pilots
from test_ft022_referrals import signed_start

ADMIN={'Host':'admin.flowgen.jcmir.ru','Origin':'https://admin.flowgen.jcmir.ru','X-Contract-Version':'r1'}
USER={'Host':'flowgen.jcmir.ru','Origin':'https://flowgen.jcmir.ru','X-Contract-Version':'r1'}

async def prepare(env):
    pool,cfg,svc,a=env
    b=await svc.identity(101);await svc.accept(b)
    c=await svc.identity(102);await svc.accept(c)
    async with pool.acquire() as conn:
        await bootstrap_authority(conn,100,[101],approval='synthetic HTTP roster')
        await import_pilots(conn,actor=a,telegram_ids=[102],approval='synthetic HTTP tester roster')
    return pool,replace(cfg,token='fixture',access_mode='private'),a,b,c

async def login(client,cfg,external,scope='admin'):
    h=dict(ADMIN if scope=='admin' else USER)
    response=await client.post('/api/v1/session',headers=h,json={'launch_proof':signed_start(cfg.token,external,str(uuid4())),
        'requested_scope':scope,'origin':h['Origin']})
    assert response.status==201,await response.text()
    data=await response.json();assert data['request_id']==response.headers['X-Request-ID']
    return h|{'Authorization':'Bearer '+data['data']['token']}

def mutation(headers,op=None):
    return headers|{'X-Request-ID':str(uuid4()),'Idempotency-Key':str(op or uuid4())}

async def test_real_admin_pilot_http_crud_policy_cas_replay_and_revoke(uninitialized_env):
    pool,cfg,a,b,c=await prepare(uninitialized_env)
    async with TestClient(TestServer(create_app(pool,cfg))) as client:
        h=await login(client,cfg,100);bh=await login(client,cfg,101);ch=await login(client,cfg,102,'user')
        actor=await client.get('/api/v1/session',headers=h)
        assert (await actor.json())['data']['protected_owner'] is True
        listing=await client.get('/api/v1/admin/admins?limit=1',headers=h)
        assert listing.status==200
        data=(await listing.json())['data'];assert len(data['items'])==1 and data['next_cursor']
        assert set(data['items'][0])=={'user_id','telegram_id','active','state','protected_owner','revision','updated_at'}
        cursor=data['next_cursor']
        page=await client.get('/api/v1/admin/admins',headers=h,params={'cursor':cursor,'limit':1})
        assert (await page.json())['data']['items'][0]['telegram_id']=='101'
        bad=await client.get('/api/v1/admin/testers',headers=h,params={'cursor':cursor})
        assert bad.status==422
        op=uuid4();payload={'telegram_id':'103','expected_revision':'0','reason':'synthetic pending assignment'}
        mh=mutation(h,op)
        first=await client.post('/api/v1/admin/admins',headers=mh,json=payload)
        assert first.status==201,await first.text()
        value=await first.json();assert value['data']['state']=='pending' and value['data']['user_id'] is None and not value['replay']
        assert await pool.fetchval("SELECT count(*) FROM identities WHERE external_id=103")==0
        replay=await client.post('/api/v1/admin/admins',headers=mutation(h,op),json=payload)
        assert replay.status==201 and (await replay.json())['replay']
        conflict=await client.post('/api/v1/admin/admins',headers=mutation(h,op),json=payload|{'telegram_id':'104'})
        assert conflict.status==409 and (await conflict.json())['error']['code']=='IDEMPOTENCY_CONFLICT'
        protected=await client.post(f'/api/v1/admin/admins/{a}/revoke',headers=mutation(h),json={'expected_revision':'1','reason':'cannot revoke owner'})
        assert protected.status==403 and (await protected.json())['error']['code']=='PROTECTED_OWNER'
        assert (await client.get('/api/v1/admin/admins',headers=ch)).status==403
        assert (await client.post('/api/v1/admin/testers',headers=h,json=payload)).status==422
        p=await client.get('/api/v1/admin/admission-policy',headers=h)
        assert (await p.json())['data']=={'mode':'private','revision':'0'}
        public=await client.put('/api/v1/admin/admission-policy',headers=mutation(h),json={'mode':'public','expected_revision':'0','reason':'synthetic public fixture'})
        assert public.status==200 and (await public.json())['data']['revision']=='1'
        private=await client.put('/api/v1/admin/admission-policy',headers=mutation(h),json={'mode':'private','expected_revision':'1','reason':'restore synthetic private'})
        assert private.status==200
        revoke=await client.post('/api/v1/admin/testers/102/revoke',headers=mutation(h),json={'expected_revision':'2','reason':'revoke tester'})
        assert revoke.status==200,await revoke.text()
        assert (await client.get('/api/v1/session',headers=ch)).status==403
        revoke_admin=await client.post(f'/api/v1/admin/admins/{b}/revoke',headers=mutation(h),json={'expected_revision':'1','reason':'revoke ordinary administrator'})
        assert revoke_admin.status==200,await revoke_admin.text()
        assert (await client.get('/api/v1/admin/admins',headers=bh)).status==403
        # Admin-origin assets never appear on the user origin; shared shell is real.
        assert (await client.get('/assets/admin.js',headers=USER)).status==404
        assert (await client.get('/assets/shell.js',headers=USER)).status==200
        assert (await client.get('/',headers=ADMIN)).status==200

async def test_two_http_writers_one_cas_winner_and_current_revoke(uninitialized_env):
    pool,cfg,a,b,c=await prepare(uninitialized_env)
    async with TestClient(TestServer(create_app(pool,cfg))) as one,TestClient(TestServer(create_app(pool,cfg))) as two:
        h=await login(one,cfg,100)
        async def post(client,external):
            return await client.post('/api/v1/admin/testers',headers=mutation(h),json={'telegram_id':str(external),'expected_revision':'0','reason':'concurrent synthetic grant'})
        responses=await asyncio.gather(post(one,104),post(two,105))
        assert sorted(x.status for x in responses)==[201,409]
        assert await pool.fetchval('SELECT count(*) FROM r1_pilot_audit')==1
        assert (await two.get('/api/v1/admin/admins',headers=h|{'Host':'flowgen.jcmir.ru','Origin':'https://flowgen.jcmir.ru'})).status==403

async def test_pending_admin_first_signed_login_materializes_only_after_consent(uninitialized_env):
    pool,cfg,a,b,c=await prepare(uninitialized_env)
    async with TestClient(TestServer(create_app(pool,cfg))) as client:
        h=await login(client,cfg,100)
        result=await client.post('/api/v1/admin/admins',headers=mutation(h),json={'telegram_id':'103','expected_revision':'0','reason':'explicit synthetic pending assignment'})
        assert result.status==201
        proof=signed_start(cfg.token,103,str(uuid4()))
        body={'launch_proof':proof,'requested_scope':'admin','origin':ADMIN['Origin']}
        needed=await client.post('/api/v1/session',headers=ADMIN,json=body)
        assert needed.status==428
        assert await pool.fetchval('SELECT count(*) FROM identities WHERE external_id=103')==0
        accepted=await client.post('/api/v1/session',headers=ADMIN,json=body|{'terms_version':'1'})
        assert accepted.status==201,await accepted.text()
        data=(await accepted.json())['data'];assert data['actor']['admin'] and not data['actor']['protected_owner']
        assert await pool.fetchval("SELECT count(*) FROM identities WHERE external_id=103")==1
        assert (await client.post('/api/v1/session',headers=ADMIN,json=body|{'terms_version':'1'})).status==409
