"""Guarded real PG; synthetic poll messages/updates only, never Telegram I/O."""
import asyncio
import json
from itertools import count
from uuid import UUID,uuid4

import asyncpg
import pytest

from elevenbot import r110_polls as polls
from elevenbot.broadcasts import Broadcasts
from elevenbot.r109_segments import save_segment
from elevenbot.r121_legal import revoke


async def setup(env,multiple=False):
    pool,cfg,svc,owner=env
    respondent=await svc.identity(101);await svc.accept(respondent)
    await pool.execute("UPDATE identities SET telegram_private=true WHERE platform='telegram'")
    async with pool.acquire() as conn:
        segment=await save_segment(conn,owner,{'name':'Synthetic poll recipients','expected_revision':'0',
            'predicate':{'combine':'ALL','clauses':[{'type':'all_eligible'}]}},uuid4())
    body={'kind':'poll','title':'Synthetic poll','expected_revision':'0','reason':'Synthetic test only',
        'segment_id':segment['id'],'segment_revision':segment['revision'],
        'content':{'question':'Synthetic question?','options':[{'id':str(uuid4()),'text':'Alpha'},
            {'id':str(uuid4()),'text':'Beta'}],'multiple_answers':multiple,'anonymous':False,'close_at':None}}
    return pool,cfg,owner,respondent,body


async def confirmed(env,multiple=False):
    pool,cfg,owner,respondent,body=await setup(env,multiple)
    async with pool.acquire() as conn:
        draft=await polls.save_draft(conn,owner,body,uuid4())
        preview=await polls.preview(conn,cfg,owner,draft['id'],{'expected_revision':draft['revision']})
        command={'expected_revision':draft['revision'],'preview_id':preview['preview']['id'],
            'fingerprint':preview['preview']['fingerprint'],'reason':'Synthetic isolated confirm'}
        campaign=await polls.confirm(conn,cfg,owner,draft['id'],command)
        assert await polls.confirm(conn,cfg,owner,draft['id'],command)==campaign
    return pool,cfg,owner,respondent,campaign


_MESSAGE_IDS=count(1)


def sent_message(spec,chat,id):
    return {'chat':{'id':chat},'message_id':next(_MESSAGE_IDS),'poll':{'id':id,'question':spec['question'],
        'options':[{'text':text} for text in spec['options']],'type':'regular',
        'is_anonymous':False,'allows_multiple_answers':spec['allows_multiple_answers']}}


async def mapped(pool,cfg,campaign,*,isolated=True):
    queue=Broadcasts(pool,test_transport=True,cfg=cfg)
    mapping={}
    while (claim:=await queue.claim()) is not None:
        row,chat=claim
        assert row['id']==UUID(campaign['queue_campaign_id'])
        assert await queue.dispatch(row['id'],chat,row['_claim_token'])
        async with pool.acquire() as conn:
            spec=await polls.delivery_spec(conn,row['id'])
            message=sent_message(spec,chat,'synthetic-native-'+spec['poll_version_id']+'-'+str(chat))
            receipt=await polls.record_sent_poll(conn,row['id'],chat,message,
                row['_claim_token'],isolated=isolated,verified_transport=not isolated)
            mapping[chat]=receipt['poll_id']
        assert await queue.complete(row['id'],chat,'sent',message['message_id'],claim_token=row['_claim_token'])
    return mapping


async def test_saved_immutable_version_preview_cas_and_existing_isolated_queue(env):
    pool,cfg,owner,respondent,body=await setup(env)
    async with pool.acquire() as conn:
        key=uuid4();draft=await polls.save_draft(conn,owner,body,key)
        assert await polls.save_draft(conn,owner,body,key)==draft
        assert await conn.fetchval('SELECT count(*) FROM telegram_broadcasts')==0
        assert draft['disclosure'] and draft['state']=='draft'
        with pytest.raises(polls.PollError) as error:
            await polls.save_draft(conn,owner,body|{'title':'different'},key)
        assert error.value.code=='IDEMPOTENCY_CONFLICT'
        p=await polls.preview(conn,cfg,owner,draft['id'],{'expected_revision':'1'})
        assert p['audience']['unique_count']=='2' and p['rendered']=={**body['content'],'question':polls.WIRE_NOTICE+body['content']['question']}
        edited=await polls.save_draft(conn,owner,body|{'expected_revision':'1','title':'Edited synthetic'},uuid4(),poll_id=draft['id'])
        with pytest.raises(polls.PollError) as error:
            await polls.confirm(conn,cfg,owner,draft['id'],{'expected_revision':'1','preview_id':p['preview']['id'],
                'fingerprint':p['preview']['fingerprint'],'reason':'Stale preview'})
        assert error.value.code=='STALE_REVISION'
        p=await polls.preview(conn,cfg,owner,draft['id'],{'expected_revision':'2'})
        campaign=await polls.confirm(conn,cfg,owner,draft['id'],{'expected_revision':'2','preview_id':p['preview']['id'],
            'fingerprint':p['preview']['fingerprint'],'reason':'Synthetic freeze'})
        queue=await conn.fetchrow('SELECT * FROM telegram_broadcasts WHERE id=$1',UUID(campaign['queue_campaign_id']))
        assert (queue['owner_chat'],queue['state'],queue['r109_test_only'],queue['expected_count'])==(0,'r109_queued',True,2)
        assert await Broadcasts(pool).claim() is None
        assert await conn.fetchval('SELECT count(*) FROM campaign_recipients')==2
        with pytest.raises(polls.PollError) as error:
            await polls.save_draft(conn,owner,body|{'expected_revision':'2'},uuid4(),poll_id=draft['id'])
        assert error.value.code=='INVALID_STATE'
        assert await conn.fetchval('SELECT count(*) FROM r110_poll_versions')==2
        with pytest.raises(asyncpg.RaiseError,match='immutable'):
            async with conn.transaction():await conn.execute('DELETE FROM r110_poll_versions')
        assert (await polls.history(conn,owner,limit=1))['items'][0]['title']=='Edited synthetic'


async def test_isolated_receipts_and_answers_cannot_be_actual_segment_source(env):
    pool,cfg,owner,respondent,campaign=await confirmed(env,True)
    mapping=await mapped(pool,cfg,campaign)
    assert all(value.startswith('isolated:') for value in mapping.values())
    async with pool.acquire() as conn:
        assert await conn.fetchval('SELECT count(*) FROM campaign_polls')==0
        assert (await polls.source_polls(conn,owner))['items']==[]
        # A fake ID on actual verified-update path is quarantined, never promoted.
        result=await polls.ingest_answer(conn,1,mapping[101],101,[0],verified_update=True)
        assert result['reason']=='POLL_UNKNOWN'
        assert await conn.fetchval('SELECT count(*) FROM poll_current_answers')==0
        r=await polls.ingest_answer(conn,1,mapping[101],101,[0,1],verified_update=True,isolated=True)
        assert r['disposition']=='applied'
        assert (await polls.ingest_answer(conn,1,mapping[101],101,[1,0],verified_update=True,isolated=True))['replay']
        result=await polls.results(conn,owner,campaign['id'])
        assert result['recorded_deliveries']=='2' and result['responses']=='1'
        assert [x['votes'] for x in result['options']]==['1','1']
        assert result['participation_percent']=='50.0' and result['read_receipts'] is None
        await polls.ingest_answer(conn,2,mapping[101],101,[],verified_update=True,isolated=True)
        assert (await polls.results(conn,owner,campaign['id']))['responses']=='0'
        events=await polls.answer_history(conn,owner,campaign['id'],limit=1)
        assert events['items'][0]['change']=='retracted'
        assert events['items'][0]['previous_option_ids']==[o['id'] for o in campaign['content']['options']]
        older=await polls.answer_history(conn,owner,campaign['id'],cursor=events['next_cursor'])
        assert older['items'][0]['previous_option_ids'] is None
        assert older['items'][0]['occurred_at'] is None


async def test_verified_native_mapping_groups_reorder_identity_binding_and_restart(env):
    pool,cfg,owner,respondent,campaign=await confirmed(env)
    queue=Broadcasts(pool,test_transport=True,cfg=cfg)
    claim=await queue.claim();row,chat=claim
    assert await queue.dispatch(row['id'],chat,row['_claim_token'])
    async with pool.acquire() as conn:
        spec=await polls.delivery_spec(conn,row['id']);message=sent_message(spec,chat,'synthetic-native-'+str(chat))
        with pytest.raises(polls.PollError) as error:
            await polls.record_sent_poll(conn,row['id'],chat,message,row['_claim_token'],isolated=False)
        assert error.value.code=='VERIFIED_TRANSPORT_REQUIRED'
        with pytest.raises(polls.PollError) as error:
            await polls.record_sent_poll(conn,row['id'],chat,message,uuid4(),isolated=False,verified_transport=True)
        assert error.value.code=='DELIVERY_FENCE_STALE'
        assert await conn.fetchval('SELECT count(*) FROM campaign_polls')==0
        # Explicit fixture response adapter; no actual sendPoll call exists here.
        first=await polls.record_sent_poll(conn,row['id'],chat,message,row['_claim_token'],isolated=False,verified_transport=True)
    await queue.complete(row['id'],chat,'sent',message['message_id'],claim_token=row['_claim_token'])
    mapping=await mapped(pool,cfg,campaign,isolated=False);mapping[chat]=first['poll_id']
    async with pool.acquire() as conn:
        sources=await polls.source_polls(conn,owner)
        assert len(sources['items'])==1 and sources['items'][0]['native_poll_count']=='2'
        assert sources['items'][0]['id']==campaign['poll_version_id']
        identities=await conn.fetchval('SELECT count(*) FROM identities')
        foreign=await polls.ingest_answer(conn,1,mapping[101],100,[0],verified_update=True)
        unknown=await polls.ingest_answer(conn,2,mapping[101],999,[0],verified_update=True)
        assert foreign['reason']=='POLL_RECIPIENT_MISMATCH' and unknown['reason']=='RESPONDENT_UNKNOWN'
        assert await conn.fetchval('SELECT count(*) FROM identities')==identities
        with pytest.raises(polls.PollError):await polls.ingest_answer(conn,3,mapping[101],101,[0])
    async with pool.acquire() as one,pool.acquire() as two:
        await asyncio.gather(polls.ingest_answer(one,20,mapping[101],101,[1],verified_update=True),
                             polls.ingest_answer(two,10,mapping[101],101,[0],verified_update=True))
    async with pool.acquire() as conn:
        current=await conn.fetchrow('SELECT * FROM poll_current_answers WHERE telegram_poll_id=$1',mapping[101])
        assert current['latest_update_id']==20 and current['option_ids']==[1]
        with pytest.raises(asyncpg.ForeignKeyViolationError):
            async with conn.transaction():
                await conn.execute('''INSERT INTO poll_answer_events(update_id,telegram_poll_id,user_id,telegram_user_id,
                    option_ids,disposition) VALUES(999,$1,$2,100,ARRAY[0],'applied')''',mapping[101],owner)
        assert (await polls.ingest_answer(conn,20,mapping[101],101,[1],verified_update=True))['replay']
        with pytest.raises(polls.PollError) as error:
            await polls.ingest_answer(conn,20,mapping[101],101,[0],verified_update=True)
        assert error.value.code=='IDEMPOTENCY_CONFLICT'
        assert (await polls.ingest_answer(conn,21,mapping[101],101,[9],verified_update=True))['reason']=='INVALID_POLL_OPTIONS'
        assert (await polls.ingest_answer(conn,22,mapping[101],101,[0,1],verified_update=True))['reason']=='INVALID_POLL_OPTIONS'
        result=await polls.results(conn,owner,campaign['id'],isolated=False)
        assert [o['votes'] for o in result['options']]==['0','1']
        await polls.ingest_answer(conn,30,mapping[101],101,[],verified_update=True)
        # Out-of-order update cannot undo withdrawal; new larger ID can re-answer.
        assert (await polls.ingest_answer(conn,25,mapping[101],101,[0],verified_update=True))['disposition']=='obsolete'
        assert (await polls.results(conn,owner,campaign['id'],isolated=False))['responses']=='0'
        await polls.ingest_answer(conn,31,mapping[101],101,[0],verified_update=True)
        assert (await polls.results(conn,owner,campaign['id'],isolated=False))['responses']=='1'
        events=await polls.answer_history(conn,owner,campaign['id'],isolated=False,respondent_user_id=respondent)
        assert [e['update_id'] for e in events['items']]==['31','30','25','20','10']
        assert events['items'][1]['change']=='retracted'


async def test_validation_preview_withdrawal_empty_and_stop(env):
    pool,cfg,owner,respondent,body=await setup(env)
    async with pool.acquire() as conn:
        for invalid in (body['content']|{'anonymous':True},body['content']|{'question':'x'*201},
                        body['content']|{'options':[body['content']['options'][0]]},body['content']|{'multiple_answers':1},
                        body['content']|{'close_at':'2030-01-01'},body['content']|{'options':[{'id':str(uuid4()),'text':'x'*101},body['content']['options'][1]]}):
            with pytest.raises(polls.PollError):await polls.save_draft(conn,owner,body|{'content':invalid},uuid4())
        assert await conn.fetchval('SELECT count(*) FROM r110_poll_versions')==0
        draft=await polls.save_draft(conn,owner,body,uuid4())
        p=await polls.preview(conn,cfg,owner,draft['id'],{'expected_revision':'1'})
        await revoke(conn,respondent,'bot',uuid4())
        command={'expected_revision':'1','preview_id':p['preview']['id'],'fingerprint':p['preview']['fingerprint'],'reason':'Synthetic freeze'}
        with pytest.raises(polls.PollError) as error:await polls.confirm(conn,cfg,owner,draft['id'],command)
        assert error.value.code=='PREVIEW_STALE'
        assert await conn.fetchval('SELECT count(*) FROM telegram_broadcasts')==0
        await conn.execute("UPDATE identities SET telegram_private=false WHERE platform='telegram'")
        p=await polls.preview(conn,cfg,owner,draft['id'],{'expected_revision':'1'})
        command.update(preview_id=p['preview']['id'],fingerprint=p['preview']['fingerprint'])
        empty=await polls.confirm(conn,cfg,owner,draft['id'],command)
        assert empty['state']=='done' and (await polls.results(conn,owner,draft['id']))['participation_percent'] is None
    # A separate materialized poll stops only through existing queue semantics.
    pool,cfg,owner,_,campaign=await confirmed(env)
    queue=Broadcasts(pool,test_transport=True,cfg=cfg)
    claim=await queue.claim()
    async with pool.acquire() as conn:await polls.stop(conn,owner,campaign['id'],'Synthetic stop')
    assert not await queue.dispatch(claim[0]['id'],claim[1],claim[0]['_claim_token'])


async def test_static_runtime_grants_and_admin_authority(env):
    pool,cfg,owner,ordinary,body=await setup(env)
    role='r110_runtime_'+uuid4().hex;schema=await pool.fetchval('SELECT current_schema()')
    await pool.execute(f'CREATE ROLE {role} NOLOGIN')
    try:
        await pool.execute(f'GRANT elevenbot_app TO {role}')
        await pool.execute(f'GRANT USAGE ON SCHEMA {schema} TO {role}')
        await pool.execute(f'GRANT USAGE,SELECT ON ALL SEQUENCES IN SCHEMA {schema} TO {role}')
        for r in await pool.fetch('SELECT tablename FROM pg_tables WHERE schemaname=$1',schema):
            name=r['tablename']
            if not name.startswith('r110_') and name not in {'campaign_polls','poll_answer_events','poll_current_answers'}:
                await pool.execute(f'GRANT SELECT,INSERT,UPDATE,DELETE ON {schema}."{name}" TO {role}')
        async with pool.acquire() as conn:
            await conn.execute(f'SET ROLE {role}')
            try:
                with pytest.raises(polls.PollError) as error:await polls.save_draft(conn,ordinary,body,uuid4())
                assert error.value.code=='ADMIN_REQUIRED'
                draft=await polls.save_draft(conn,owner,body,uuid4())
                p=await polls.preview(conn,cfg,owner,draft['id'],{'expected_revision':'1'})
                await polls.confirm(conn,cfg,owner,draft['id'],{'expected_revision':'1','preview_id':p['preview']['id'],
                    'fingerprint':p['preview']['fingerprint'],'reason':'Synthetic runtime freeze'})
                assert (await polls.history(conn,owner))['items'][0]['id']==draft['id']
                for sql in ('DELETE FROM r110_poll_versions','UPDATE campaign_polls SET anonymous=true',
                            'DELETE FROM r110_poll_update_receipts','UPDATE poll_answer_events SET option_ids=ARRAY[0]'):
                    with pytest.raises(asyncpg.InsufficientPrivilegeError):
                        async with conn.transaction():await conn.execute(sql)
            finally:await conn.execute('RESET ROLE')
    finally:
        await pool.execute(f'DROP OWNED BY {role}')
        await pool.execute(f'DROP ROLE {role}')
