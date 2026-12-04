"""Synthetic identities + real HTTP/PG and fake transport; no Telegram network."""
import json
from uuid import UUID,uuid4
from aiohttp.test_utils import TestClient,TestServer
from miniapp.backend.web import create_app
from miniapp.backend.session_security import scoped_hash
from elevenbot import r121_legal as legal
from elevenbot.r109_segments import evaluate,save_segment,preview
from elevenbot.r109_campaigns import materialize
from elevenbot.broadcasts import Broadcasts,BroadcastWorker
from elevenbot.db import migrate
from test_consent_contract import publish_fixture

ALL={'combine':'ALL','clauses':[{'type':'all_eligible'}]}


async def test_exact_hash_clients_segments_withdrawal_and_existing_queue(env):
    pool,cfg,svc,owner=env
    other=await svc.identity(101);await svc.accept(other)
    await pool.execute("UPDATE identities SET telegram_private=true WHERE platform='telegram'")
    shown=await svc.consent_documents()
    async with pool.acquire() as conn,conn.transaction():
        segment=await save_segment(conn,owner,{'name':'Synthetic legal gate','expected_revision':'0','predicate':ALL},uuid4())
        snap=await preview(conn,cfg,owner,UUID(segment['id']),int(segment['revision']))
        assert snap['unique_count']=='2' and snap['consent_basis']=='published_legal_pair:'+shown['version']
        campaign=await materialize(conn,cfg,owner,UUID(snap['preview_id']),snap['fingerprint'])
    queue=Broadcasts(pool,test_transport=True,cfg=cfg)
    updated=await publish_fixture(pool,owner,shown['terms']+'\n\nSynthetic changed legal edition.\n')
    async with pool.acquire() as conn,conn.transaction():
        members,excluded,_,_=await evaluate(conn,cfg,ALL)
        assert members==[] and excluded['no_consent']==2
    # Existing queue rechecks exact authority after the frozen preview.
    class FakeBot:
        async def send_message(self,*a,**kw):raise AssertionError('stale consent was delivered')
    worker=BroadcastWorker(queue,FakeBot(),lambda rows:rows)
    while (claim:=await queue.claim()) is not None:await worker.deliver(claim)
    assert await pool.fetchval("SELECT count(*) FROM telegram_broadcast_deliveries WHERE broadcast_id=$1 AND status='opted_out'",UUID(campaign['id']))==2
    await svc.accept(other,updated['documents'],channel='bot')
    async with pool.acquire() as conn,conn.transaction():
        members,_,_,_=await evaluate(conn,cfg,ALL);assert [u for u,_ in members]==[other]
        await legal.revoke(conn,other,'user_app',uuid4())
    async with pool.acquire() as conn,conn.transaction():
        members,_,_,_=await evaluate(conn,cfg,ALL);assert members==[]
    assert await pool.fetchval('SELECT count(*) FROM legal_consents WHERE user_id=$1',other)==3
    assert not await pool.fetchval("SELECT count(*) FROM telegram_broadcasts WHERE r109_test_only AND state='running'")


async def test_http_publish_stale_session_exact_accept_export_restart(env):
    pool,cfg,svc,owner=env
    ordinary=await svc.identity(101);await svc.accept(ordinary)
    for token,user,scope in [('a'*43,owner,'admin'),('b'*43,ordinary,'user')]:
        await pool.execute("INSERT INTO miniapp_sessions(token_hash,init_hash,user_id,expires_at) VALUES($1,$2,$3,now()+interval '10 minutes')",scoped_hash(token,scope),uuid4().bytes,user)
    admin={'Host':'admin.flowgen.jcmir.ru','Origin':'https://admin.flowgen.jcmir.ru','Authorization':'Bearer '+'a'*43,'X-Contract-Version':'r1'}
    user={'Host':'flowgen.jcmir.ru','Origin':'https://flowgen.jcmir.ru','Authorization':'Bearer '+'b'*43,'X-Request-ID':str(uuid4())}
    async with TestClient(TestServer(create_app(pool,cfg)),headers=admin) as client:
        assert (await client.post('/api/v1/session',data='x'*13000,headers={'Content-Type':'application/json'})).status==413
        response=await client.get('/api/v1/legal/terms');assert response.status==200
        current=(await response.json())['data'];old=await svc.consent_documents()
        assert (await client.post('/api/v1/admin/legal/terms/draft',json={'markdown':'<script>bad</script>','expected_revision':current['revision'],'reason':'Synthetic unsafe'})).status==422
        # A legal draft may exceed the old12KiB API envelope; its own UTF8
        # document budget remains100KiB even when JSON expands Cyrillic text.
        cancelled=(await (await client.post('/api/v1/admin/legal/terms/draft',json={'markdown':'# Cancelled synthetic draft\n\n'+'Условия теста. '*1000,'expected_revision':current['revision'],'reason':'Synthetic cancellation'})).json())['data']
        response=await client.delete('/api/v1/admin/legal/terms/draft',json={'expected_revision':cancelled['revision'],'reason':'Synthetic explicit cancel'})
        assert response.status==200,await response.text()
        current=(await response.json())['data'];assert current['markdown']==old['terms']
        assert await pool.fetchval("SELECT draft_id IS NULL FROM legal_document_heads WHERE kind='terms'")
        payload={'markdown':current['markdown']+'\n\nSynthetic HTTP edition.\n','expected_revision':current['revision'],'reason':'Synthetic HTTP change'}
        response=await client.post('/api/v1/admin/legal/terms/draft',json=payload);assert response.status==200,await response.text()
        draft=(await response.json())['data']
        response=await client.post('/api/v1/admin/legal/terms/preview',json={'draft_version':draft['id'],'expected_revision':draft['revision']});assert response.status==200,await response.text()
        shown=(await response.json())['data']
        response=await client.post('/api/v1/admin/legal/terms/publish',json={'expected_revision':draft['revision'],'preview_id':shown['preview']['id'],'fingerprint':shown['preview']['fingerprint'],'reason':'Synthetic explicit publication'});assert response.status==200,await response.text()
        assert (await client.get('/api/v1/profile',headers=user)).status==428
        response=await client.post('/api/v1/consents',headers=user,json={'documents':old['documents']});assert response.status==409,await response.text()
        docs=await svc.consent_documents()
        response=await client.post('/api/v1/consents',headers=user,json={'documents':docs['documents']});assert response.status==200,await response.text()
        receipt=(await response.json())['data'];assert receipt['current'] and receipt['accepted_at']
        repeat=(await (await client.post('/api/v1/consents',headers=user,json={'documents':docs['documents']})).json())['data'];assert repeat['accepted_at']==receipt['accepted_at'] and repeat['replay']
        assert (await client.get('/api/v1/profile',headers=user)).status==200
        assert (await client.get('/api/v1/admin/legal/terms/versions',headers=user)).status==403
        export=(await (await client.get('/api/v1/legal/export',headers=user)).json())['data']
        await migrate(pool)  # same DB, new service instance: no package overwrite
        assert await svc.consent_documents()==docs
        assert (await (await client.get('/api/v1/legal/export',headers=user)).json())['data']==export
        assert len(export['legal_consent_events'])==2
        assert await pool.fetchval('SELECT count(*) FROM legal_document_versions WHERE kind=\'terms\'')==4
