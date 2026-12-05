"""Synthetic owned works and isolated transport, real guarded PostgreSQL16."""
import json
from uuid import UUID,uuid4

import asyncpg
import pytest
from aiogram.exceptions import TelegramRetryAfter
from aiogram.methods import SendMessage

from elevenbot import r111_broadcasts as core,r111_transport as wire
from elevenbot.broadcasts import Broadcasts
from elevenbot.r109_segments import save_segment
from elevenbot.r121_legal import revoke
from elevenbot.interaction import MOCK_IMAGE
from scripts.disposable_test_db import require_disposable_dsn
import os


async def setup(env,album=True,buttons=True):
    pool,cfg,svc,owner=env;respondent=await svc.identity(101);await svc.accept(respondent)
    await pool.execute("UPDATE identities SET telegram_private=(external_id=101) WHERE platform='telegram'")
    refs=[]
    if album:
        for _ in range(2):
            id=uuid4()
            await pool.execute("INSERT INTO image_works(id,update_id,user_id,model_id,prompt,image,filename) VALUES($1,$2,$3,'synthetic-image','Owned fixture',$4,'test.png')",id,-(id.int%10**15),owner,MOCK_IMAGE)
            refs.append({'type':'photo','work_id':str(id)})
    async with pool.acquire() as conn:
        segment=await save_segment(conn,owner,{'name':'Synthetic recipients','expected_revision':'0',
            'predicate':{'combine':'ALL','clauses':[{'type':'all_eligible'}]}},uuid4())
    body={'kind':'broadcast','title':'Synthetic broadcast','segment_id':segment['id'],'segment_revision':segment['revision'],
        'expected_revision':'0','reason':'Synthetic test only','content':{'text':'Hello fixture','parse_entities':[{'type':'bold','offset':0,'length':5}],
        'media':refs,'buttons':[[{'id':str(uuid4()),'label':'Information','url':'https://flowgen.jcmir.ru/information','style':'primary'}]] if buttons else []}}
    return pool,cfg,owner,respondent,body


async def confirmed(env,album=True,buttons=True):
    pool,cfg,owner,respondent,body=await setup(env,album,buttons)
    async with pool.acquire() as conn:
        draft=await core.save_draft(conn,cfg,owner,body,uuid4())
        p=await core.preview(conn,cfg,owner,draft['id'],{'expected_revision':'1'})
        command={'expected_revision':'1','preview_id':p['preview']['id'],'fingerprint':p['preview']['fingerprint'],'reason':'Synthetic freeze'}
        campaign=await core.confirm(conn,cfg,owner,draft['id'],command)
        assert await core.confirm(conn,cfg,owner,draft['id'],command)==campaign
    return pool,cfg,owner,respondent,campaign


async def deliver(pool,cfg,campaign,transport):
    queue=Broadcasts(pool,test_transport=True,cfg=cfg)
    claim=await queue.claim(UUID(campaign['queue_campaign_id']))
    assert claim is not None
    row,chat=claim;assert chat==101
    assert await queue.dispatch(row['id'],chat,row['_claim_token'])
    assert await wire.deliver_claim(queue,transport,row,chat)
    return queue


class Companion429(wire.IsolatedBroadcastTransport):
    def __init__(self,always=False):super().__init__();self.attempts=0;self.always=always
    async def send_message(self,chat_id,**payload):
        self.attempts+=1
        if self.attempts==1 or self.always:raise TelegramRetryAfter(SendMessage(chat_id=chat_id,text='fixture'),'fixture rejection before acceptance',1)
        return await super().send_message(chat_id,**payload)


async def test_album_retry_restart_preserves_accepted_stage_and_click_evidence(env):
    pool,cfg,owner,respondent,campaign=await confirmed(env)
    transport=Companion429();await deliver(pool,cfg,campaign,transport)
    assert [c[0] for c in transport.calls]==['album']
    async with pool.acquire() as conn:
        r=await core.results(conn,owner,campaign['id'])
        assert r['partial_recipients']=='1' and r['stage_counts']=={'sent':'1','pending':'1'}
        assert r['platform_accepted'] is None and r['read_receipts'] is None
        token=await conn.fetchval('SELECT token FROM r111_button_tokens')
        with pytest.raises(core.BroadcastError):await core.resolve_click(conn,token)
        # Already accepted album must not even re-read expiring source media.
        await conn.execute("UPDATE image_works SET expires_at=now()-interval '1 second'")
        await conn.execute("UPDATE telegram_broadcast_deliveries SET retry_at=now()-interval '1 second'")
    restarted=await deliver(pool,cfg,campaign,transport)
    assert transport.attempts==2 and [c[0] for c in transport.calls]==['album','message']
    assert await restarted.claim(UUID(campaign['queue_campaign_id'])) is None
    async with pool.acquire() as conn:
        r=await core.results(conn,owner,campaign['id'])
        assert r['delivered']=='1' and r['partial_recipients']=='0' and r['stage_counts']=={'sent':'2'}
        assert await core.resolve_click(conn,token)=='https://flowgen.jcmir.ru/information'
        event=uuid4()
        await core.record_click(conn,token,event,actor=respondent,verified_subject=True)
        await core.record_click(conn,token,event,actor=respondent,verified_subject=True)
        await core.record_click(conn,token,uuid4(),actor=respondent,verified_subject=True)
        await core.record_click(conn,token,uuid4())
        with pytest.raises(core.BroadcastError):await core.record_click(conn,token,uuid4(),actor=owner,verified_subject=True)
        r=await core.results(conn,owner,campaign['id'])
        assert r['clicks']['total']=='2' and r['clicks']['unique']=='1' and r['clicks']['unverified_visits']=='1'
        assert r['clicks']['ctr']=='100.0' and r['clicks']['buttons'][0]['total']=='2'
        with pytest.raises(asyncpg.RaiseError,match='immutable accepted stage'):
            async with conn.transaction():await conn.execute("UPDATE r111_delivery_stages SET status='pending' WHERE stage='album'")
        with pytest.raises(asyncpg.RaiseError,match='immutable'):
            async with conn.transaction():await conn.execute('DELETE FROM r111_click_events')


@pytest.mark.parametrize('action',['stop','withdraw'])
async def test_next_stage_rechecks_stop_and_consent_after_known_album(env,action):
    pool,cfg,owner,respondent,campaign=await confirmed(env)
    class StopBetween(wire.IsolatedBroadcastTransport):
        async def send_media_group(self,chat_id,**payload):
            response=await super().send_media_group(chat_id,**payload)
            async with pool.acquire() as conn:
                if action=='stop':await core.stop(conn,owner,campaign['id'],'Synthetic stop between stages')
                else:await revoke(conn,respondent,'bot',uuid4())
            return response
    transport=StopBetween();await deliver(pool,cfg,campaign,transport)
    assert [c[0] for c in transport.calls]==['album']
    async with pool.acquire() as conn:
        r=await core.results(conn,owner,campaign['id'])
        assert r['state']=='partial' and r['delivered']=='0' and r['partial_recipients']=='1'
        assert r['stage_counts']=={'sent':'1','stopped':'1'}
        assert r['counts']==({'stopped':'1'} if action=='stop' else {'opted_out':'1'})


@pytest.mark.parametrize('mode',['network','crash'])
async def test_ambiguous_stage_never_replayed_after_restart(env,monkeypatch,mode):
    pool,cfg,owner,_,campaign=await confirmed(env)
    class NetworkUnknown(wire.IsolatedBroadcastTransport):
        async def send_media_group(self,chat_id,**payload):
            await super().send_media_group(chat_id,**payload)
            raise TimeoutError('synthetic ambiguous accepted response')
    class SimulatedCrash(BaseException):pass
    transport=NetworkUnknown() if mode=='network' else wire.IsolatedBroadcastTransport()
    if mode=='crash':
        async def crash(*args,**kwargs):raise SimulatedCrash()
        with monkeypatch.context() as patch:
            patch.setattr(wire,'_finish',crash)
            with pytest.raises(SimulatedCrash):await deliver(pool,cfg,campaign,transport)
        await pool.execute("UPDATE telegram_broadcast_deliveries SET lease_until=now()-interval '1 second'")
    else:await deliver(pool,cfg,campaign,transport)
    queue=Broadcasts(pool,test_transport=True,cfg=cfg);await queue.recover()
    assert await queue.claim(UUID(campaign['queue_campaign_id'])) is None
    assert [c[0] for c in transport.calls]==['album']
    async with pool.acquire() as conn:
        r=await core.results(conn,owner,campaign['id'])
        assert r['counts']=={'unknown':'1'} and r['stage_counts']['unknown']=='1'
        assert r['read_receipts'] is None and r['blocked_after'] is None


async def test_companion_retry_budget_does_not_replay_album(env):
    pool,cfg,owner,_,campaign=await confirmed(env)
    transport=Companion429(always=True)
    for _ in range(4):
        await deliver(pool,cfg,campaign,transport)
        await pool.execute("UPDATE telegram_broadcast_deliveries SET retry_at=now()-interval '1 second'")
    assert transport.attempts==4 and [c[0] for c in transport.calls]==['album']
    async with pool.acquire() as conn:
        r=await core.results(conn,owner,campaign['id'])
        assert r['counts']=={'error':'1'} and r['stage_counts']=={'sent':'1','error':'1'} and r['partial_recipients']=='1'
        assert r['stage_errors'][0]['safe_error']=='RETRY_BUDGET_EXHAUSTED'


@pytest.mark.parametrize('kind',['photo','video','expired'])
async def test_single_owned_media_and_known_expiry_before_dispatch(env,kind):
    pool,cfg,owner,_,body=await setup(env,True,False)
    refs=body['content']['media'][:1]
    if kind=='video':
        work=uuid4()
        await pool.execute("INSERT INTO video_jobs(id,user_id,model_id,prompt,cost_usd,status,video,expires_at) VALUES($1,$2,'synthetic-video','Owned fixture',0,'succeeded',$3,now()+interval '1 day')",work,owner,b'\x00\x00\x00\x18ftypisom-fixture')
        refs=[{'type':'video','work_id':str(work)}]
    body['content']['media']=refs
    async with pool.acquire() as conn:
        draft=await core.save_draft(conn,cfg,owner,body,uuid4())
        p=await core.preview(conn,cfg,owner,draft['id'],{'expected_revision':'1'})
        campaign=await core.confirm(conn,cfg,owner,draft['id'],{'expected_revision':'1','preview_id':p['preview']['id'],'fingerprint':p['preview']['fingerprint'],'reason':'Synthetic owned media'})
    if kind=='expired':await pool.execute("UPDATE image_works SET expires_at=now()-interval '1 second'")
    transport=wire.IsolatedBroadcastTransport();await deliver(pool,cfg,campaign,transport)
    async with pool.acquire() as conn:
        result=await core.results(conn,owner,campaign['id'])
        if kind=='expired':
            assert transport.calls==[] and result['counts']=={'error':'1'}
            assert result['stage_errors'][0]['safe_error']=='MEDIA_UNAVAILABLE'
        else:
            assert [c[0] for c in transport.calls]==[kind] and result['delivered']=='1'
            assert transport.calls[0][2]['caption']==body['content']['text']


async def test_editor_cas_snapshot_owned_media_and_available_sources(env):
    pool,cfg,owner,ordinary,body=await setup(env)
    async with pool.acquire() as conn:
        with pytest.raises(core.BroadcastError) as error:await core.save_draft(conn,cfg,ordinary,body,uuid4())
        assert error.value.code=='ADMIN_REQUIRED'
        key=uuid4();draft=await core.save_draft(conn,cfg,owner,body,key)
        assert await core.save_draft(conn,cfg,owner,body,key)==draft
        assert await conn.fetchval('SELECT count(*) FROM telegram_broadcasts')==0
        assert 'sha256' in draft['content']['media'][0] and 'data' not in draft['content']['media'][0]
        p=await core.preview(conn,cfg,owner,draft['id'],{'expected_revision':'1'})
        assert p['audience']['unique_count']=='1'
        assert [s['stage'] for s in p['rendered']['stages']]==['album','companion']
        assert p['rendered']['stages'][1]['text']==core.COMPANION
        assert p['rendered']['stages'][0]['buttons']==[]
        command={'expected_revision':'1','preview_id':p['preview']['id'],'fingerprint':p['preview']['fingerprint'],'reason':'Synthetic confirm'}
        await conn.execute('UPDATE image_works SET image=$1 WHERE id=$2',MOCK_IMAGE+b'changed',UUID(body['content']['media'][0]['work_id']))
        with pytest.raises(core.BroadcastError) as error:await core.confirm(conn,cfg,owner,draft['id'],command)
        assert error.value.code=='MEDIA_CHANGED' and await conn.fetchval('SELECT count(*) FROM telegram_broadcasts')==0
        await conn.execute('UPDATE image_works SET image=$1',MOCK_IMAGE)
        changed=await core.save_draft(conn,cfg,owner,body|{'title':'Edited','expected_revision':'1'},uuid4(),broadcast_id=draft['id'])
        with pytest.raises(core.BroadcastError) as error:await core.confirm(conn,cfg,owner,draft['id'],command)
        assert error.value.code=='STALE_REVISION'
        foreign=body|{'content':body['content']|{'media':[{'type':'photo','work_id':str(uuid4())}]}}
        with pytest.raises(core.BroadcastError) as error:await core.save_draft(conn,cfg,owner,foreign,uuid4())
        assert error.value.code=='MEDIA_UNAVAILABLE'
        await conn.execute('UPDATE image_works SET user_id=$1 WHERE id=$2',ordinary,UUID(body['content']['media'][1]['work_id']))
        with pytest.raises(core.BroadcastError) as error:await core.save_draft(conn,cfg,owner,body,uuid4())
        assert error.value.code=='MEDIA_UNAVAILABLE'
        assert (await core.history(conn,owner))['items'][0]['revision']==changed['revision']
        with pytest.raises(asyncpg.RaiseError,match='immutable'):
            async with conn.transaction():await conn.execute('DELETE FROM r111_broadcast_versions')
    # Text-only and one photo have no unnecessary album/companion stage.
    for media in ([],body['content']['media'][:1]):
        assert [s['stage'] for s in core.stages(body['content']|{'media':media})]==['primary']
    assert [s['stage'] for s in core.stages(body['content']|{'buttons':[]})]==['album']


def test_text_entities_buttons_and_safe_url_limits():
    valid={'text':'😀 hello','parse_entities':[{'type':'bold','offset':0,'length':2}], 'media':[],
        'buttons':[[{'id':str(uuid4()),'label':'Go','url':'https://flowgen.jcmir.ru/info','style':'success'}]]}
    assert core.validate(valid)==valid
    for bad in (valid|{'text':'x'*4097},valid|{'text':'<script>bad</script>'},
        valid|{'parse_entities':[{'type':'bold','offset':1,'length':1}]},valid|{'parse_entities':[{'type':'text_mention','offset':0,'length':2}]},
        valid|{'media':[{'type':'photo','url':'https://arbitrary.invalid/a'}]}):
        with pytest.raises(core.BroadcastError):core.validate(bad)
    for url in ('http://flowgen.jcmir.ru','javascript:alert(1)','https://attacker.invalid','https://user:pass@flowgen.jcmir.ru',
                'https://flowgen.jcmir.ru/%0aLocation:evil','https://flowgen.jcmir.ru:8443/path'):
        with pytest.raises(core.BroadcastError):core.safe_url(url)


async def test_static_runtime_grants_and_text_delivery(env):
    pool,cfg,owner,respondent,body=await setup(env,False)
    schema=await pool.fetchval('SELECT current_schema()');role='r111_runtime_'+uuid4().hex;runtime=None
    await pool.execute(f'CREATE ROLE {role} NOLOGIN')
    try:
        await pool.execute(f'GRANT elevenbot_app TO {role}')
        await pool.execute(f'GRANT USAGE ON SCHEMA {schema} TO {role}')
        await pool.execute(f'GRANT USAGE,SELECT ON ALL SEQUENCES IN SCHEMA {schema} TO {role}')
        for r in await pool.fetch('SELECT tablename FROM pg_tables WHERE schemaname=$1',schema):
            if not r['tablename'].startswith('r111_'):await pool.execute(f'GRANT SELECT,INSERT,UPDATE,DELETE ON {schema}."{r["tablename"]}" TO {role}')
        async def set_role(conn):await conn.execute(f'SET ROLE {role}')
        runtime=await asyncpg.create_pool(require_disposable_dsn(os.environ),min_size=1,max_size=4,server_settings={'search_path':schema},setup=set_role)
        async with runtime.acquire() as conn:
            draft=await core.save_draft(conn,cfg,owner,body,uuid4())
            p=await core.preview(conn,cfg,owner,draft['id'],{'expected_revision':'1'})
            campaign=await core.confirm(conn,cfg,owner,draft['id'],{'expected_revision':'1','preview_id':p['preview']['id'],'fingerprint':p['preview']['fingerprint'],'reason':'Synthetic runtime'})
        transport=wire.IsolatedBroadcastTransport();await deliver(runtime,cfg,campaign,transport)
        assert [c[0] for c in transport.calls]==['message']
        async with runtime.acquire() as conn:
            r=await core.results(conn,owner,campaign['id']);assert r['delivered']=='1'
            token=await conn.fetchval('SELECT token FROM r111_button_tokens')
            await core.record_click(conn,token,uuid4(),actor=respondent,verified_subject=True)
            for sql in ('DELETE FROM r111_stage_events','DELETE FROM r111_click_events','UPDATE r111_broadcast_versions SET title=\'forged\''):
                with pytest.raises(asyncpg.InsufficientPrivilegeError):
                    async with conn.transaction():await conn.execute(sql)
    finally:
        if runtime:await runtime.close()
        await pool.execute(f'DROP OWNED BY {role}');await pool.execute(f'DROP ROLE {role}')
