"""R1-10 poll definitions, R109 queue binding and trusted answer ingestion.

No network, Bot, extra sender or delivery queue. All mutators take asyncpg conn
and own a transaction/savepoint. PollError exposes status/code/message.
ADMIN save_draft(conn,actor,body,operation_id,*,poll_id=None): CampaignDraft
{kind:'poll',title,segment_id,segment_revision,content:{question,options:[{id,
text}],multiple_answers,anonymous:false,close_at:null},expected_revision,reason}.
New expected_revision='0'; options use distinct stable UUIDs,2..10, text1..100,
question1..200; regular only. Revision history/operation receipts immutable.
get(conn,id) and history(conn,actor,cursor=None,limit=20) -> definition DTO/Page.
Definition id identifies a poll editor, NOT a second delivery authority; state
comes only from queue_campaign_id's telegram_broadcasts row after confirmation.

preview(conn,cfg,actor,id,body={expected_revision}) -> {preview:{id,preview_id,
fingerprint,revision,expires_at},audience:existing R109 preview,rendered:content,
disclosure}. confirm(...,body={expected_revision,preview_id,fingerprint,reason})
reuses r109_campaigns.materialize; freezes same version + audience atomically;
returns get DTO with queue_campaign_id. All materialization is isolated only,
owner0/r109_queued/true; no real delivery authorization. stop(conn,actor,id,reason)
delegates existing R109 stop. No schedule/quiz/anonymous/close_at in this slice.

delivery_spec(conn,queue_id) -> {poll_version_id,question,options (text strings),
type:'regular',is_anonymous:False,allows_multiple_answers,disclosure} or None
for nonpoll queues. Chief worker uses this AFTER existing claim+dispatch gates,
must show disclosure to user; Telegram native nonanonymous indication remains.
record_sent_poll(conn,queue_id,chat,result,claim_token,*,isolated=True,
verified_transport=False) validates full sendPoll Message response (chat/message,
poll/question/options/mode), sending fence+lease and frozen recipient identity.
Isolated responses get server-owned 'isolated:' IDs in r110_isolated_polls only.
Actual campaign_polls insertion requires explicit verified_transport=True from
trusted sendPoll-response adapter, never a public payload; helper does not
authorize/perform real sending. Queue.complete remains chief worker's existing
outcome mechanism; commit mapping before completion. Unknown outcome never
calls this method or fabricates a poll ID. Persisted mapping is immutable.

ingest_answer(conn,update_id,poll_id,telegram_user_id,option_ids,*,
verified_update=False,isolated=False,occurred_at=None) -> {disposition,reason,
replay}. ONLY trusted Telegram update dispatcher may set verified_update=True;
isolated fixture adapter also explicitly opts in. Verified unknown/foreign or
invalid option updates are durably quarantined; no identity creation. update_id
dedup+history+current projection atomic. Empty options=retract, larger ID wins,
obsolete updates remain history without rewriting later evidence. No guessed
event time: occurred_at stays null unless trusted transport supplied it.

results(conn,actor,id,*,isolated=True), answer_history(conn,actor,id,*,
isolated=True,cursor=None,limit=20,respondent_user_id=None,option_id=None) use
current answers, preserve changes/retracts, map native indices to stable UUIDs.
Missing historical updates/read receipts are unknown, not zero/read claims.
source_polls(conn,actor,cursor=None,limit=20) -> only ACTUAL native groups,
id=poll_version_id, options stable UUIDs, native_poll_count. R109 chief MUST
resolve selected logical version(s) via campaign_polls.poll_version_id and
aggregate poll_current_answers across those native IDs, NOT cast version UUID
to Telegram poll ID. Native consumer columns are exactly telegram_poll_id,
anonymous,option_map(index->UUID),recipient_user_id and current user_id/int[].
Isolated mappings/answers never appear in either actual consumer table.

403 ADMIN_REQUIRED/VERIFIED_TRANSPORT_REQUIRED;404 POLL_NOT_FOUND;
409 STALE_REVISION/INVALID_STATE/PREVIEW_STALE/IDEMPOTENCY_CONFLICT/
DELIVERY_FENCE_STALE/POLL_MAPPING_CONFLICT;422 INVALID_INPUT/TELEGRAM_LIMIT.
R109 SegmentConflict becomes409 PREVIEW_STALE; source unavailability propagates
to chief's existing source-error handling. Static elevenbot_app grants in074;
dynamic runtime ACL/HTTP/Telegram integration belong to chief.
"""
import json
from datetime import datetime
from uuid import UUID, uuid4

from .admin_authority import require_admin, AuthorityDenied
from .r109_segments import canonical, digest, revision, preview as audience_preview, SegmentConflict
from . import r109_campaigns

WIRE_NOTICE = 'Неанонимный опрос: ответы видны администратору и используются для аудитории.\n'
DISCLOSURE = 'Неанонимный опрос: ваш ответ связан с аккаунтом и доступен администраторам; его можно изменить или отозвать в Telegram.'


class PollError(Exception):
    def __init__(self,status,code):
        self.status,self.code,self.message=status,code,code
        super().__init__(code)


def fail(status,code):
    raise PollError(status,code)


def uid(value):
    try:return value if isinstance(value,UUID) else UUID(value)
    except (ValueError,TypeError,AttributeError):fail(422,'INVALID_INPUT')


def number(value):
    if type(value) is not int or not 0<=value<2**63:fail(422,'INVALID_INPUT')
    return value


def fields(body,expected):
    if not isinstance(body,dict) or set(body)!=set(expected):fail(422,'INVALID_INPUT')
    if 'reason' in body and (not isinstance(body['reason'],str) or not body['reason'].strip() or len(body['reason'])>200):fail(422,'INVALID_INPUT')
    try:return revision(body['expected_revision'])
    except (KeyError,ValueError,TypeError):fail(422,'INVALID_INPUT')


async def admin(conn,actor):
    try:await require_admin(conn,uid(actor))
    except AuthorityDenied:fail(403,'ADMIN_REQUIRED')


def content(value):
    if not isinstance(value,dict) or set(value)!={'question','options','multiple_answers','anonymous','close_at'}:fail(422,'INVALID_INPUT')
    if value['anonymous'] is not False or type(value['multiple_answers']) is not bool or value['close_at'] is not None:fail(422,'INVALID_INPUT')
    if not isinstance(value['question'],str) or not value['question'].strip() or not 1<=len(value['question'])<=200:fail(422,'TELEGRAM_LIMIT')
    options=value['options']
    if not isinstance(options,list) or not 2<=len(options)<=10:fail(422,'TELEGRAM_LIMIT')
    normalized=[]
    for option in options:
        if not isinstance(option,dict) or set(option)!={'id','text'}:fail(422,'INVALID_INPUT')
        if not isinstance(option['text'],str) or not option['text'].strip() or not 1<=len(option['text'])<=100:fail(422,'TELEGRAM_LIMIT')
        normalized.append({'id':str(uid(option['id'])),'text':option['text']})
    if len({x['id'] for x in normalized})!=len(options) or len({x['text'] for x in normalized})!=len(options):fail(422,'INVALID_INPUT')
    return {**value,'options':normalized}


async def row(conn,id,lock=False):
    value=await conn.fetchrow('SELECT * FROM r110_polls WHERE id=$1'+(' FOR UPDATE' if lock else ''),uid(id))
    if value is None:fail(404,'POLL_NOT_FOUND')
    return value


async def get(conn,id):
    p=await row(conn,id)
    v=await conn.fetchrow('SELECT * FROM r110_poll_versions WHERE id=$1',p['version_id'])
    state=await conn.fetchval('SELECT state FROM telegram_broadcasts WHERE id=$1',p['queue_campaign_id']) if p['queue_campaign_id'] else 'draft'
    return {'id':str(p['id']),'kind':'poll','revision':str(p['revision']),'poll_version_id':str(v['id']),
        'queue_campaign_id':str(p['queue_campaign_id']) if p['queue_campaign_id'] else None,'state':state,
        'title':v['title'],'content':{'question':v['question'],'options':json.loads(v['options']),
        'multiple_answers':v['multiple_answers'],'anonymous':False,'close_at':None},'disclosure':v['disclosure'],
        'content_hash':v['content_hash'],'segment_id':str(v['segment_id']),'segment_revision':str(v['segment_revision']),
        'created_at':p['created_at'].isoformat(),'actor_id':str(v['actor_id']),'transport':'isolated'}


async def save_draft(conn,actor,body,operation_id,*,poll_id=None):
    expected=fields(body,('kind','title','segment_id','segment_revision','content','expected_revision','reason'))
    spec=content(body['content'])
    if body['kind']!='poll' or not isinstance(body['title'],str) or not body['title'].strip() or not 1<=len(body['title'])<=100:fail(422,'INVALID_INPUT')
    try:segment_revision=revision(body['segment_revision'])
    except (ValueError,TypeError):fail(422,'INVALID_INPUT')
    actor,operation_id,segment=uid(actor),uid(operation_id),uid(body['segment_id'])
    request_hash=digest({'poll_id':str(poll_id) if poll_id else None,'body':body})
    async with conn.transaction():
        await admin(conn,actor)
        await conn.execute("SELECT pg_advisory_xact_lock(hashtextextended('r110-operation:'||$1,0))",str(operation_id))
        old=await conn.fetchrow('SELECT * FROM r110_poll_operations WHERE actor_id=$1 AND operation_id=$2',actor,operation_id)
        if old:
            if old['request_hash']!=request_hash:fail(409,'IDEMPOTENCY_CONFLICT')
            return json.loads(old['result'])
        segment_exists=await conn.fetchval('SELECT EXISTS(SELECT 1 FROM audience_segments WHERE id=$1 AND revision=$2 AND NOT archived)',segment,segment_revision)
        if not segment_exists:fail(409,'STALE_REVISION')
        if poll_id:
            p=await row(conn,poll_id,True)
            if p['revision']!=expected:fail(409,'STALE_REVISION')
            if p['queue_campaign_id']:fail(409,'INVALID_STATE')
            id=p['id']
        else:
            if expected!=0:fail(409,'STALE_REVISION')
            id=uuid4()
            await conn.execute('INSERT INTO r110_polls(id,revision,created_by) VALUES($1,1,$2)',id,actor)
        version_id=uuid4()
        await conn.execute('''INSERT INTO r110_poll_versions(id,poll_id,revision,title,question,options,multiple_answers,
            disclosure,content_hash,segment_id,segment_revision,actor_id,reason)
            VALUES($1,$2,$3,$4,$5,$6::jsonb,$7,$8,$9,$10,$11,$12,$13)''',
            version_id,id,expected+1,body['title'],spec['question'],canonical(spec['options']),spec['multiple_answers'],
            DISCLOSURE,digest(spec),segment,segment_revision,actor,body['reason'])
        await conn.execute('UPDATE r110_polls SET revision=$2,version_id=$3 WHERE id=$1',id,expected+1,version_id)
        result=await get(conn,id)
        await conn.execute('INSERT INTO r110_poll_operations VALUES($1,$2,$3,$4::jsonb)',actor,operation_id,request_hash,canonical(result))
        return result


async def preview(conn,cfg,actor,id,body):
    expected=fields(body,('expected_revision',))
    async with conn.transaction():
        await admin(conn,actor)
        p=await row(conn,id,True)
        if p['revision']!=expected:fail(409,'STALE_REVISION')
        if p['queue_campaign_id']:fail(409,'INVALID_STATE')
        dto=await get(conn,id)
        try:audience=await audience_preview(conn,cfg,uid(actor),uid(dto['segment_id']),int(dto['segment_revision']))
        except SegmentConflict:fail(409,'PREVIEW_STALE')
        preview_id=uuid4()
        fp=digest({'id':str(preview_id),'poll_version_id':dto['poll_version_id'],'content_hash':dto['content_hash'],
                   'audience_preview_id':audience['preview_id'],'audience_fingerprint':audience['fingerprint']})
        await conn.execute('''INSERT INTO r110_poll_previews(id,poll_id,version_id,revision,audience_preview_id,actor_id,fingerprint,expires_at)
            VALUES($1,$2,$3,$4,$5,$6,$7,$8)''',preview_id,p['id'],p['version_id'],expected,uid(audience['preview_id']),uid(actor),fp,datetime.fromisoformat(audience['expires_at']))
        return {'preview':{'id':str(preview_id),'preview_id':str(preview_id),'fingerprint':fp,'revision':str(expected),
                           'expires_at':audience['expires_at']},'audience':audience,'rendered':{**dto['content'],'question':WIRE_NOTICE+dto['content']['question']},'disclosure':DISCLOSURE}


async def confirm(conn,cfg,actor,id,body):
    expected=fields(body,('expected_revision','preview_id','fingerprint','reason'))
    async with conn.transaction():
        await admin(conn,actor)
        p=await row(conn,id,True)
        if p['revision']!=expected:fail(409,'STALE_REVISION')
        v=await conn.fetchrow('SELECT * FROM r110_poll_previews WHERE id=$1',uid(body['preview_id']))
        if not v or v['poll_id']!=p['id'] or v['version_id']!=p['version_id'] or v['actor_id']!=uid(actor) or v['fingerprint']!=body['fingerprint']:fail(409,'PREVIEW_STALE')
        if p['queue_campaign_id']:return await get(conn,id)
        if v['expires_at']<=await conn.fetchval('SELECT clock_timestamp()'):fail(409,'PREVIEW_STALE')
        a=await conn.fetchrow('SELECT fingerprint FROM audience_previews WHERE id=$1',v['audience_preview_id'])
        try:campaign=await r109_campaigns.materialize(conn,cfg,uid(actor),v['audience_preview_id'],a['fingerprint'])
        except SegmentConflict:fail(409,'PREVIEW_STALE')
        await conn.execute('UPDATE r110_polls SET queue_campaign_id=$2 WHERE id=$1',p['id'],uid(campaign['id']))
        await conn.execute("INSERT INTO audit_events(action,target) VALUES('r110_poll_confirmed',$1)",p['id'])
        return await get(conn,id)


async def stop(conn,actor,id,reason):
    if not isinstance(reason,str) or not reason.strip() or len(reason)>200:fail(422,'INVALID_INPUT')
    async with conn.transaction():
        await admin(conn,actor)
        p=await row(conn,id,True)
        if not p['queue_campaign_id']:fail(409,'INVALID_STATE')
        await r109_campaigns.stop(conn,p['queue_campaign_id'],uid(actor),reason)
        return await get(conn,id)


async def delivery_spec(conn,queue_id):
    v=await conn.fetchrow('''SELECT v.* FROM r110_polls p JOIN r110_poll_versions v ON v.id=p.version_id
        WHERE p.queue_campaign_id=$1''',uid(queue_id))
    if v is None:return None
    return {'poll_version_id':str(v['id']),'question':WIRE_NOTICE+v['question'],'options':[o['text'] for o in json.loads(v['options'])],
            'type':'regular','is_anonymous':False,'allows_multiple_answers':v['multiple_answers'],'disclosure':v['disclosure']}


def attr(obj,name):
    return obj.get(name) if isinstance(obj,dict) else getattr(obj,name,None)


async def record_sent_poll(conn,queue_id,chat,result,claim_token,*,isolated=True,verified_transport=False):
    if type(isolated) is not bool or (not isolated and verified_transport is not True):fail(403,'VERIFIED_TRANSPORT_REQUIRED')
    spec=await delivery_spec(conn,queue_id)
    if not spec:fail(404,'POLL_NOT_FOUND')
    poll=attr(result,'poll');native_id=attr(poll,'id');message_id=attr(result,'message_id')
    if (not isinstance(native_id,str) or not 1<=len(native_id)<=200 or native_id.startswith('isolated:')
        or type(message_id) is not int or message_id<=0 or attr(attr(result,'chat'),'id')!=chat
        or attr(poll,'question')!=spec['question'] or attr(poll,'is_anonymous') is not False
        or attr(poll,'type')!='regular' or attr(poll,'allows_multiple_answers')!=spec['allows_multiple_answers']
        or not isinstance(attr(poll,'options'),list) or [attr(o,'text') for o in attr(poll,'options')]!=spec['options']):fail(422,'INVALID_INPUT')
    table='r110_isolated_polls' if isolated else 'campaign_polls'
    async with conn.transaction():
        # Same campaign lock order as existing dispatch/complete/stop.
        await conn.fetchrow('SELECT id FROM telegram_broadcasts WHERE id=$1 FOR UPDATE',uid(queue_id))
        recipient=await conn.fetchrow('''SELECT r.user_id FROM campaign_recipients r JOIN identities i
            ON i.platform='telegram' AND i.external_id=r.telegram_id AND i.user_id=r.user_id
            WHERE r.campaign_id=$1 AND r.telegram_id=$2''',uid(queue_id),chat)
        if recipient is None:fail(409,'POLL_MAPPING_CONFLICT')
        existing=await conn.fetchrow(f'SELECT * FROM {table} WHERE campaign_id=$1 AND recipient_user_id=$2',uid(queue_id),recipient['user_id'])
        if existing:
            if existing['message_id']!=message_id or (not isolated and existing['telegram_poll_id']!=native_id):fail(409,'POLL_MAPPING_CONFLICT')
            return {'poll_id':existing['telegram_poll_id'],'source':'isolated' if isolated else 'telegram'}
        valid=await conn.fetchval('''SELECT EXISTS(SELECT 1 FROM telegram_broadcast_deliveries
            WHERE broadcast_id=$1 AND chat_id=$2 AND status='sending' AND claim_token=$3 AND lease_until>clock_timestamp())''',uid(queue_id),chat,uid(claim_token))
        if not valid:fail(409,'DELIVERY_FENCE_STALE')
        v=await conn.fetchrow('SELECT * FROM r110_poll_versions WHERE id=$1',uid(spec['poll_version_id']))
        poll_id='isolated:'+str(uuid4()) if isolated else native_id
        collision=await conn.fetchval(f'SELECT EXISTS(SELECT 1 FROM {table} WHERE telegram_poll_id=$1 OR (chat_id=$2 AND message_id=$3))',poll_id,chat,message_id)
        if collision:fail(409,'POLL_MAPPING_CONFLICT')
        mapping={str(i):o['id'] for i,o in enumerate(json.loads(v['options']))}
        await conn.execute(f'''INSERT INTO {table}(telegram_poll_id,campaign_id,poll_version_id,campaign_revision,
            recipient_user_id,chat_id,message_id,anonymous,multiple_answers,option_map,verified_transport)
            VALUES($1,$2,$3,$4,$5,$6,$7,false,$8,$9::jsonb,true)''',poll_id,uid(queue_id),v['id'],v['revision'],recipient['user_id'],chat,message_id,v['multiple_answers'],canonical(mapping))
        return {'poll_id':poll_id,'source':'isolated' if isolated else 'telegram'}


async def ingest_answer(conn,update_id,poll_id,telegram_user_id,option_ids,*,verified_update=False,isolated=False,occurred_at=None):
    if verified_update is not True or type(isolated) is not bool:fail(403,'VERIFIED_TRANSPORT_REQUIRED')
    number(update_id);number(telegram_user_id)
    if not telegram_user_id or not isinstance(poll_id,str) or not 1<=len(poll_id)<=200 or not isinstance(option_ids,list) or len(option_ids)>10 or any(type(i) is not int for i in option_ids):fail(422,'INVALID_INPUT')
    if occurred_at is not None and (not isinstance(occurred_at,datetime) or occurred_at.tzinfo is None):fail(422,'INVALID_INPUT')
    source='isolated' if isolated else 'telegram';prefix='r110_isolated_' if isolated else '';table='r110_isolated_polls' if isolated else 'campaign_polls'
    options=sorted(option_ids)
    payload_hash=digest({'poll_id':poll_id,'telegram_user_id':telegram_user_id,'option_ids':options,'occurred_at':occurred_at.isoformat() if occurred_at else None})
    async with conn.transaction():
        await conn.execute("SELECT pg_advisory_xact_lock(hashtextextended('r110-update:'||$1||':'||$2,0))",source,str(update_id))
        receipt=await conn.fetchrow('SELECT * FROM r110_poll_update_receipts WHERE source_kind=$1 AND update_id=$2',source,update_id)
        if receipt:
            if receipt['payload_hash']!=payload_hash:fail(409,'IDEMPOTENCY_CONFLICT')
            return {'disposition':receipt['disposition'],'reason':receipt['reason'],'replay':True}
        await conn.execute("SELECT pg_advisory_xact_lock(hashtextextended('r110-answer:'||$1||':'||$2,0))",source,poll_id)
        mapping=await conn.fetchrow(f'SELECT * FROM {table} WHERE telegram_poll_id=$1',poll_id)
        user=await conn.fetchval("SELECT user_id FROM identities WHERE platform='telegram' AND external_id=$1",telegram_user_id)
        reason=None;disposition='quarantined';previous=None
        if mapping is None:reason='POLL_UNKNOWN'
        elif user is None:reason='RESPONDENT_UNKNOWN'
        elif user!=mapping['recipient_user_id'] or telegram_user_id!=mapping['chat_id']:reason='POLL_RECIPIENT_MISMATCH'
        elif len(set(options))!=len(options) or any(str(i) not in json.loads(mapping['option_map']) for i in options) or (not mapping['multiple_answers'] and len(options)>1):reason='INVALID_POLL_OPTIONS'
        else:
            latest=await conn.fetchrow(f'SELECT * FROM {prefix}poll_current_answers WHERE telegram_poll_id=$1 AND user_id=$2',poll_id,user)
            disposition='obsolete' if latest and latest['latest_update_id']>update_id else 'applied'
            earlier=await conn.fetchrow(f'SELECT option_ids FROM {prefix}poll_answer_events WHERE telegram_poll_id=$1 AND user_id=$2 AND update_id<$3 ORDER BY update_id DESC LIMIT 1',poll_id,user,update_id)
            previous=earlier['option_ids'] if earlier else None
            await conn.execute(f'''INSERT INTO {prefix}poll_answer_events(update_id,telegram_poll_id,user_id,telegram_user_id,
                option_ids,previous_option_ids,disposition,occurred_at) VALUES($1,$2,$3,$4,$5,$6,$7,$8)''',update_id,poll_id,user,telegram_user_id,options,previous,disposition,occurred_at)
            if disposition=='applied':
                await conn.execute(f'''INSERT INTO {prefix}poll_current_answers(telegram_poll_id,user_id,latest_update_id,option_ids)
                    VALUES($1,$2,$3,$4) ON CONFLICT(telegram_poll_id,user_id) DO UPDATE
                    SET latest_update_id=EXCLUDED.latest_update_id,option_ids=EXCLUDED.option_ids,changed_at=clock_timestamp()
                    WHERE {prefix}poll_current_answers.latest_update_id<EXCLUDED.latest_update_id''',poll_id,user,update_id,options)
        await conn.execute('''INSERT INTO r110_poll_update_receipts(source_kind,update_id,telegram_poll_id,telegram_user_id,
            option_ids,payload_hash,disposition,reason) VALUES($1,$2,$3,$4,$5,$6,$7,$8)''',source,update_id,poll_id,telegram_user_id,options,payload_hash,disposition,reason)
        return {'disposition':disposition,'reason':reason,'replay':False}


def page_limit(limit):
    if type(limit) is not int or not 1<=limit<=100:fail(422,'INVALID_INPUT')


async def history(conn,actor,cursor=None,limit=20):
    page_limit(limit)
    async with conn.transaction():
        await admin(conn,actor)
        anchor=await row(conn,cursor) if cursor else None
        values=await conn.fetch('''SELECT id FROM r110_polls WHERE $1::timestamptz IS NULL OR (created_at,id)<($1,$2)
            ORDER BY created_at DESC,id DESC LIMIT $3''',anchor['created_at'] if anchor else None,anchor['id'] if anchor else None,limit+1)
        return {'items':[await get(conn,v['id']) for v in values[:limit]],'next_cursor':str(values[limit-1]['id']) if len(values)>limit else None,
                'as_of':(await conn.fetchval('SELECT transaction_timestamp()')).isoformat()}


async def results(conn,actor,id,*,isolated=True):
    async with conn.transaction():
        await admin(conn,actor)
        dto=await get(conn,id);version=uid(dto['poll_version_id'])
        table='r110_isolated_polls' if isolated else 'campaign_polls';prefix='r110_isolated_' if isolated else ''
        answers=await conn.fetch(f'''SELECT a.option_ids FROM {table} p JOIN {prefix}poll_current_answers a
            USING(telegram_poll_id) WHERE p.poll_version_id=$1''',version)
        delivered=await conn.fetchval(f'SELECT count(*) FROM {table} WHERE poll_version_id=$1',version)
        respondents=sum(bool(a['option_ids']) for a in answers)
        distribution=[{'id':o['id'],'text':o['text'],'votes':str(sum(i in a['option_ids'] for a in answers))} for i,o in enumerate(dto['content']['options'])]
        queue_counts={r['status']:str(r['n']) for r in await conn.fetch('SELECT status,count(*) AS n FROM telegram_broadcast_deliveries WHERE broadcast_id=$1 GROUP BY status',uid(dto['queue_campaign_id']) if dto['queue_campaign_id'] else None)}
        return {'poll_version_id':dto['poll_version_id'],'source':'isolated' if isolated else 'telegram',
            'as_of':(await conn.fetchval('SELECT transaction_timestamp()')).isoformat(),
            'responses':str(respondents),'recorded_deliveries':str(delivered),'nonrespondents':str(delivered-respondents),
            'participation_percent':str(round(respondents*100/delivered,2)) if delivered else None,'options':distribution,
            'queue_counts':queue_counts,'read_receipts':None,'unobserved_answer_history':None,
            'definition':'Current recorded answers only; changes/retracts are not additional votes. Delivery means accepted transport response, not read. No response is absence of a recorded current choice, not proof the poll was seen.'}


async def answer_history(conn,actor,id,*,isolated=True,cursor=None,limit=20,respondent_user_id=None,option_id=None):
    page_limit(limit)
    async with conn.transaction():
        await admin(conn,actor)
        dto=await get(conn,id);opts=dto['content']['options'];known={o['id']:i for i,o in enumerate(opts)}
        if option_id is not None and str(uid(option_id)) not in known:fail(422,'INVALID_INPUT')
        try:before=int(cursor) if cursor is not None else 2**63-1
        except (ValueError,TypeError):fail(422,'INVALID_INPUT')
        number(before)
        table='r110_isolated_polls' if isolated else 'campaign_polls';prefix='r110_isolated_' if isolated else ''
        rows=await conn.fetch(f'''SELECT e.* FROM {prefix}poll_answer_events e JOIN {table} p USING(telegram_poll_id)
            WHERE p.poll_version_id=$1 AND e.update_id<$2 AND ($3::uuid IS NULL OR e.user_id=$3)
            AND ($4::int IS NULL OR $4=ANY(e.option_ids)) ORDER BY e.update_id DESC LIMIT $5''',uid(dto['poll_version_id']),before,
            uid(respondent_user_id) if respondent_user_id else None,known[str(uid(option_id))] if option_id else None,limit+1)
        items=[]
        for r in rows[:limit]:
            selected=[opts[i]['id'] for i in r['option_ids']]
            previous=[opts[i]['id'] for i in r['previous_option_ids']] if r['previous_option_ids'] is not None else None
            items.append({'update_id':str(r['update_id']),'poll_id':r['telegram_poll_id'],'respondent_user_id':str(r['user_id']),
                'option_ids':selected,'previous_option_ids':previous,'change':'retracted' if not selected else 'changed' if previous else 'answered',
                'disposition':r['disposition'],'occurred_at':r['occurred_at'].isoformat() if r['occurred_at'] else None,
                'recorded_at':r['recorded_at'].isoformat(),'previous_history_known':previous is not None})
        return {'items':items,'next_cursor':str(rows[limit-1]['update_id']) if len(rows)>limit else None,'history_coverage':'observed_updates_only',
                'as_of':(await conn.fetchval('SELECT transaction_timestamp()')).isoformat()}


async def source_polls(conn,actor,cursor=None,limit=20):
    page_limit(limit)
    async with conn.transaction():
        await admin(conn,actor)
        versions=await conn.fetch('''SELECT v.id,v.title,v.question,v.options,count(p.telegram_poll_id) AS n
            FROM r110_poll_versions v JOIN campaign_polls p ON p.poll_version_id=v.id
            WHERE $1::uuid IS NULL OR v.id<$1 GROUP BY v.id ORDER BY v.id DESC LIMIT $2''',uid(cursor) if cursor else None,limit+1)
        return {'items':[{'id':str(v['id']),'poll_version_id':str(v['id']),'title':v['title'],'question':v['question'],
                         'options':json.loads(v['options']),'anonymous':False,'native_poll_count':str(v['n'])} for v in versions[:limit]],
                'next_cursor':str(versions[limit-1]['id']) if len(versions)>limit else None,
                'as_of':(await conn.fetchval('SELECT transaction_timestamp()')).isoformat()}
