"""R1-11 broadcast editor and stage evidence, no second queue or network.

ADMIN save_draft(conn,cfg,actor,body,operation_id,*,broadcast_id=None) accepts
CampaignDraft{kind:'broadcast',title,segment_id,segment_revision,
expected_revision,reason,content:{text,parse_entities,media,buttons}}.
media=[{type:'photo'|'video',work_id:opaque owned library ID}], not upload IDs,
paths, remote URLs or arbitrary file_ids. Saved refs pin SHA256/size; source
ownership, expiry, consent/admission and bytes are read through r106_library.
Buttons=[[{id:UUID,label (<=32 graphemes),url:approved HTTPS,style:
default|primary|success|danger}]], <=8 total, <=2/row. Approved hosts are only
the two existing canonical app origins. Entities support bounded UTF16 ranges
for bold/italic/underline/strikethrough/spoiler/code/pre/text_link; text_link
shares URL policy. No parse_mode, raw HTML/JS, arbitrary mentions/custom emoji.
Text<=4096 UTF16; media caption<=1024; albums2..10 photo/video. Album keyboard
is a separate fixed-text companion, absent when there are no buttons.

get(conn,id), history(conn,actor,cursor=None,limit=20); preview(conn,cfg,actor,
id,{expected_revision}) -> {preview,audience,rendered:{content,stages}};
confirm(...,{expected_revision,preview_id,fingerprint,reason}) delegates existing
R109 materialize, returns editor DTO with queue_campaign_id. Immutable versions,
operation receipts, previews; current ADMIN/CAS; no real delivery capability.
stop(conn,actor,id,reason), results(conn,actor,id) -> bounded stage errors and
current delivery/stage/click counts; partial derived from accepted stage evidence,
never replacing the original delivery outcome. No read/block attribution claims.

Stage protocol (transport module): AFTER queue.dispatch, deliver_claim(queue,
transport,row,chat)->bool. False=not this kind; True=hook called queue.complete,
worker MUST return without another send/complete. r111_delivery_stages has NO
claims/leases/retry schedule; dispatch_fence copies the one queue fence. Known
429 uses queue.complete pending/retry_after and its existing budget. Accepted
stages never reset/resend. Sending/expired/prior ambiguous stages become unknown,
not automatic retry. Every next stage checks existing queue stop/lease/fence,
recipient identity/private/optout and shared consent/admission before network.
No network in DB tx. Stage events and accepted receipts are immutable.

resolve_click(conn,token)->saved safe URL; accepts ONLY opaque token, no target
parameter. record_click(conn,token,event_id,*,actor=None,verified_subject=False)
records verified bound subject separately from unverified visits. Chief supplies
verified session/Telegram subject; GET alone never counts as a human click.
Repeated distinct event IDs increase total; unique is per recipient/button.
Both helpers require the keyboard's stage accepted; never an unsent token.

BroadcastError is existing PollError with .status/.code/.message; shared ADMIN,
revision, cursor/input helpers reused. 404 BROADCAST_NOT_FOUND/MEDIA_UNAVAILABLE/
CLICK_NOT_FOUND,409 STALE_REVISION/INVALID_STATE/PREVIEW_STALE/
IDEMPOTENCY_CONFLICT/MEDIA_CHANGED,422 INVALID_INPUT/TELEGRAM_LIMIT/UNSAFE_URL.
Only assigned new files; chief owns queue hook, HTTP/UI/ACL. No real send, VDS,
anonymous redirect, new users or media store. Payload bytes are never duplicated
in the editor tables. Public media preview must use existing owned download API.
"""
from contextlib import asynccontextmanager
from datetime import datetime
import hashlib
import json
import re
import secrets
from urllib.parse import urlsplit,unquote
from uuid import uuid4

import regex

from .r110_polls import PollError as BroadcastError,uid,admin,fields,page_limit
from .r109_segments import canonical,digest,revision,preview as audience_preview,SegmentConflict
from . import r109_campaigns
from .core import Service,Rejected
from .r106_library import media_type

APPROVED_LINK_HOSTS=frozenset(('flowgen.jcmir.ru','admin.flowgen.jcmir.ru'))
COMPANION='Действия к сообщению выше'


def fail(status,code):raise BroadcastError(status,code)


def safe_url(url):
    try:
        p=urlsplit(url)
        valid=(isinstance(url,str) and len(url)<=2048 and p.scheme=='https' and p.hostname in APPROVED_LINK_HOSTS
            and p.port in (None,443) and p.username is None and p.password is None
            and not any(ord(c)<33 or c in '\\"<>' for c in unquote(url)))
    except (ValueError,TypeError,AttributeError):valid=False
    if not valid:fail(422,'UNSAFE_URL')
    return url


def utf16(text):
    try:return len(text.encode('utf-16-le'))//2
    except UnicodeError:fail(422,'INVALID_INPUT')


def validate(value):
    if not isinstance(value,dict) or set(value)!={'text','parse_entities','media','buttons'}:fail(422,'INVALID_INPUT')
    text=value['text'];media=value['media'];buttons=value['buttons'];entities=value['parse_entities']
    if not isinstance(text,str) or re.search(r'<\s*[!/A-Za-z]|(?i:javascript\s*:)',text):fail(422,'INVALID_INPUT')
    if not isinstance(media,list) or len(media)>10:fail(422,'TELEGRAM_LIMIT')
    if utf16(text)>(1024 if media else 4096) or (not media and not text.strip()):fail(422,'TELEGRAM_LIMIT')
    for m in media:
        if not isinstance(m,dict) or set(m)!={'type','work_id'} or m['type'] not in ('photo','video') or not isinstance(m['work_id'],str) or not 1<=len(m['work_id'])<=100:fail(422,'INVALID_INPUT')
    if not isinstance(entities,list) or len(entities)>100:fail(422,'INVALID_INPUT')
    boundaries={0};offset=0
    for c in text:offset+=utf16(c);boundaries.add(offset)
    for e in entities:
        if not isinstance(e,dict) or e.get('type') not in ('bold','italic','underline','strikethrough','spoiler','code','pre','text_link'):fail(422,'INVALID_INPUT')
        allowed={'type','offset','length'}|({'url'} if e['type']=='text_link' else {'language'} if e['type']=='pre' else set())
        if set(e)-allowed or not {'type','offset','length'}<=e.keys() or type(e['offset']) is not int or type(e['length']) is not int or e['length']<=0 or e['offset'] not in boundaries or e['offset']+e['length'] not in boundaries:fail(422,'INVALID_INPUT')
        if e['type']=='text_link':safe_url(e.get('url'))
        if 'language' in e and (not isinstance(e['language'],str) or len(e['language'])>32):fail(422,'INVALID_INPUT')
    if not isinstance(buttons,list) or len(buttons)>8:fail(422,'INVALID_INPUT')
    ids=[]
    for row in buttons:
        if not isinstance(row,list) or not 1<=len(row)<=2:fail(422,'INVALID_INPUT')
        for b in row:
            if not isinstance(b,dict) or set(b)!={'id','label','url','style'} or not isinstance(b['label'],str) or not 1<=len(regex.findall(r'\X',b['label']))<=32 or not b['label'].strip() or b['style'] not in ('default','primary','success','danger'):fail(422,'INVALID_INPUT')
            ids.append(str(uid(b['id'])));safe_url(b['url'])
    if len(ids)>8 or len(set(ids))!=len(ids):fail(422,'INVALID_INPUT')
    return json.loads(canonical(value))


class _BoundPool:
    """Use existing library ownership/media readers on this one connection."""
    def __init__(self,conn):self.conn=conn
    @asynccontextmanager
    async def acquire(self):yield self.conn


async def media_bytes(conn,cfg,owner,ref):
    try:
        value=await Service(_BoundPool(conn),cfg).library_media(uid(owner),'image' if ref['type']=='photo' else 'video',ref['work_id'])
    except (Rejected,ValueError):fail(404,'MEDIA_UNAVAILABLE')
    data=value['data'];mime=media_type(data)
    if (ref['type']=='photo' and (mime not in ('image/png','image/jpeg') or len(data)>10*1024**2)) or (ref['type']=='video' and (mime!='video/mp4' or len(data)>50*1024**2)):fail(422,'TELEGRAM_LIMIT')
    sha=hashlib.sha256(data).hexdigest()
    if 'sha256' in ref and (sha!=ref['sha256'] or len(data)!=ref['size']):fail(409,'MEDIA_CHANGED')
    return {'data':data,'filename':value['filename'],'sha256':sha,'size':len(data)}


async def checked_content(conn,cfg,actor,value):
    value=validate(value)
    for ref in value['media']:
        checked=await media_bytes(conn,cfg,actor,ref)
        ref.update(sha256=checked['sha256'],size=checked['size'])
    return value


def stages(content):
    if len(content['media'])>=2:
        result=[{'stage':'album','text':content['text'],'parse_entities':content['parse_entities'],'media':content['media'],'buttons':[]}]
        if content['buttons']:result.append({'stage':'companion','text':COMPANION,'parse_entities':[],'media':[],'buttons':content['buttons']})
        return result
    return [{'stage':'primary',**content}]


async def row(conn,id,lock=False):
    p=await conn.fetchrow('SELECT * FROM r111_broadcasts WHERE id=$1'+(' FOR UPDATE' if lock else ''),uid(id))
    if p is None:fail(404,'BROADCAST_NOT_FOUND')
    return p


async def get(conn,id):
    p=await row(conn,id);v=await conn.fetchrow('SELECT * FROM r111_broadcast_versions WHERE id=$1',p['version_id'])
    return {'id':str(p['id']),'kind':'broadcast','revision':str(p['revision']),'version_id':str(v['id']),
        'queue_campaign_id':str(p['queue_campaign_id']) if p['queue_campaign_id'] else None,
        'state':await conn.fetchval('SELECT state FROM telegram_broadcasts WHERE id=$1',p['queue_campaign_id']) if p['queue_campaign_id'] else 'draft',
        'title':v['title'],'content':json.loads(v['content']),'content_hash':v['content_hash'],
        'segment_id':str(v['segment_id']),'segment_revision':str(v['segment_revision']),
        'actor_id':str(v['actor_id']),'created_at':p['created_at'].isoformat(),'transport':'isolated'}


async def save_draft(conn,cfg,actor,body,operation_id,*,broadcast_id=None):
    expected=fields(body,('kind','title','segment_id','segment_revision','content','expected_revision','reason'))
    if body['kind']!='broadcast' or not isinstance(body['title'],str) or not body['title'].strip() or len(body['title'])>100:fail(422,'INVALID_INPUT')
    try:rev=revision(body['segment_revision'])
    except (ValueError,TypeError):fail(422,'INVALID_INPUT')
    actor,operation_id,segment=uid(actor),uid(operation_id),uid(body['segment_id']);request_hash=digest({'id':str(broadcast_id) if broadcast_id else None,'body':body})
    async with conn.transaction():
        await admin(conn,actor)
        await conn.execute("SELECT pg_advisory_xact_lock(hashtextextended('r111-operation:'||$1,0))",str(operation_id))
        old=await conn.fetchrow('SELECT * FROM r111_broadcast_operations WHERE actor_id=$1 AND operation_id=$2',actor,operation_id)
        if old:
            if old['request_hash']!=request_hash:fail(409,'IDEMPOTENCY_CONFLICT')
            return json.loads(old['result'])
        if not await conn.fetchval('SELECT EXISTS(SELECT 1 FROM audience_segments WHERE id=$1 AND revision=$2 AND NOT archived)',segment,rev):fail(409,'STALE_REVISION')
        content=await checked_content(conn,cfg,actor,body['content'])
        if broadcast_id:
            p=await row(conn,broadcast_id,True)
            if p['revision']!=expected:fail(409,'STALE_REVISION')
            if p['queue_campaign_id']:fail(409,'INVALID_STATE')
            id=p['id']
        else:
            if expected!=0:fail(409,'STALE_REVISION')
            id=uuid4();await conn.execute('INSERT INTO r111_broadcasts(id,revision,created_by) VALUES($1,1,$2)',id,actor)
        version=uuid4()
        await conn.execute('''INSERT INTO r111_broadcast_versions(id,broadcast_id,revision,title,content,content_hash,segment_id,segment_revision,actor_id,reason)
            VALUES($1,$2,$3,$4,$5::jsonb,$6,$7,$8,$9,$10)''',version,id,expected+1,body['title'],canonical(content),digest(content),segment,rev,actor,body['reason'])
        await conn.execute('UPDATE r111_broadcasts SET revision=$2,version_id=$3 WHERE id=$1',id,expected+1,version)
        result=await get(conn,id)
        await conn.execute('INSERT INTO r111_broadcast_operations VALUES($1,$2,$3,$4::jsonb)',actor,operation_id,request_hash,canonical(result))
        return result


async def preview(conn,cfg,actor,id,body):
    expected=fields(body,('expected_revision',))
    async with conn.transaction():
        await admin(conn,actor);p=await row(conn,id,True)
        if p['revision']!=expected:fail(409,'STALE_REVISION')
        if p['queue_campaign_id']:fail(409,'INVALID_STATE')
        dto=await get(conn,id)
        for ref in dto['content']['media']:await media_bytes(conn,cfg,dto['actor_id'],ref)
        try:a=await audience_preview(conn,cfg,uid(actor),uid(dto['segment_id']),int(dto['segment_revision']))
        except SegmentConflict:fail(409,'PREVIEW_STALE')
        pid=uuid4();fp=digest({'id':str(pid),'version':dto['version_id'],'content_hash':dto['content_hash'],'audience':a['preview_id'],'fingerprint':a['fingerprint']})
        await conn.execute('INSERT INTO r111_broadcast_previews(id,broadcast_id,version_id,actor_id,audience_preview_id,fingerprint,expires_at) VALUES($1,$2,$3,$4,$5,$6,$7)',pid,p['id'],p['version_id'],uid(actor),uid(a['preview_id']),fp,datetime.fromisoformat(a['expires_at']))
        return {'preview':{'id':str(pid),'preview_id':str(pid),'fingerprint':fp,'revision':str(expected),'expires_at':a['expires_at']},
            'audience':a,'rendered':{'content':dto['content'],'stages':stages(dto['content'])}}


async def confirm(conn,cfg,actor,id,body):
    expected=fields(body,('expected_revision','preview_id','fingerprint','reason'))
    async with conn.transaction():
        await admin(conn,actor);p=await row(conn,id,True)
        if p['revision']!=expected:fail(409,'STALE_REVISION')
        v=await conn.fetchrow('SELECT * FROM r111_broadcast_previews WHERE id=$1',uid(body['preview_id']))
        if not v or v['broadcast_id']!=p['id'] or v['version_id']!=p['version_id'] or v['actor_id']!=uid(actor) or v['fingerprint']!=body['fingerprint']:fail(409,'PREVIEW_STALE')
        if p['queue_campaign_id']:return await get(conn,id)
        if v['expires_at']<=await conn.fetchval('SELECT clock_timestamp()'):fail(409,'PREVIEW_STALE')
        dto=await get(conn,id)
        for ref in dto['content']['media']:await media_bytes(conn,cfg,dto['actor_id'],ref)
        a=await conn.fetchrow('SELECT fingerprint FROM audience_previews WHERE id=$1',v['audience_preview_id'])
        if await conn.fetchval('SELECT EXISTS(SELECT 1 FROM r109_communication_campaigns WHERE preview_id=$1)',v['audience_preview_id']):fail(409,'PREVIEW_STALE')
        try:campaign=await r109_campaigns.materialize(conn,cfg,uid(actor),v['audience_preview_id'],a['fingerprint'])
        except SegmentConflict:fail(409,'PREVIEW_STALE')
        queue_id=uid(campaign['id']);await conn.execute('UPDATE r111_broadcasts SET queue_campaign_id=$2 WHERE id=$1',p['id'],queue_id)
        recipients=await conn.fetch('SELECT chat_id FROM telegram_broadcast_deliveries WHERE broadcast_id=$1',queue_id)
        await conn.executemany('INSERT INTO r111_delivery_stages(campaign_id,chat_id,stage,position,version_id) VALUES($1,$2,$3,$4,$5)',
            [(queue_id,r['chat_id'],s['stage'],i,p['version_id']) for r in recipients for i,s in enumerate(stages(dto['content']))])
        await conn.execute("INSERT INTO audit_events(action,target) VALUES('r111_broadcast_confirmed',$1)",p['id'])
        return await get(conn,id)


async def delivery_plan(conn,queue_id):
    v=await conn.fetchrow('SELECT v.* FROM r111_broadcasts b JOIN r111_broadcast_versions v ON v.id=b.version_id WHERE b.queue_campaign_id=$1',uid(queue_id))
    if v is None:return None
    return {'version_id':v['id'],'owner':v['actor_id'],'stages':stages(json.loads(v['content']))}


async def stop(conn,actor,id,reason):
    if not isinstance(reason,str) or not reason.strip() or len(reason)>200:fail(422,'INVALID_INPUT')
    async with conn.transaction():
        await admin(conn,actor);p=await row(conn,id,True)
        if not p['queue_campaign_id']:fail(409,'INVALID_STATE')
        await r109_campaigns.stop(conn,p['queue_campaign_id'],uid(actor),reason)
        return await get(conn,id)


async def keyboard(conn,queue_id,chat,stage,buttons):
    recipient=await conn.fetchrow('SELECT user_id FROM campaign_recipients WHERE campaign_id=$1 AND telegram_id=$2',uid(queue_id),chat)
    plan=await delivery_plan(conn,queue_id);result=[]
    if not recipient:fail(404,'CLICK_NOT_FOUND')
    for line in buttons:
        out=[]
        for b in line:
            token=secrets.token_urlsafe(32)
            await conn.execute('''INSERT INTO r111_button_tokens(token_hash,token,campaign_id,version_id,user_id,button_id,target_url,stage)
                VALUES($1,$2,$3,$4,$5,$6,$7,$8) ON CONFLICT(campaign_id,user_id,button_id) DO NOTHING''',hashlib.sha256(token.encode()).digest(),token,uid(queue_id),plan['version_id'],recipient['user_id'],uid(b['id']),safe_url(b['url']),stage)
            saved=await conn.fetchval('SELECT token FROM r111_button_tokens WHERE campaign_id=$1 AND user_id=$2 AND button_id=$3',uid(queue_id),recipient['user_id'],uid(b['id']))
            out.append({'text':b['label'],'url':'https://flowgen.jcmir.ru/r111/c/'+saved,**({'style':b['style']} if b['style']!='default' else {})})
        result.append(out)
    return result


async def _click_token(conn,token):
    if not isinstance(token,str) or re.fullmatch('[A-Za-z0-9_-]{43}',token) is None:fail(404,'CLICK_NOT_FOUND')
    t=await conn.fetchrow('''SELECT t.* FROM r111_button_tokens t JOIN campaign_recipients r ON r.campaign_id=t.campaign_id AND r.user_id=t.user_id
        JOIN r111_delivery_stages s ON s.campaign_id=t.campaign_id AND s.chat_id=r.telegram_id AND s.stage=t.stage
        WHERE t.token_hash=$1 AND s.status='sent' ''',hashlib.sha256(token.encode()).digest())
    if not t:fail(404,'CLICK_NOT_FOUND')
    return t


async def resolve_click(conn,token):return safe_url((await _click_token(conn,token))['target_url'])


async def record_click(conn,token,event_id,*,actor=None,verified_subject=False):
    async with conn.transaction():
        t=await _click_token(conn,token)
        if verified_subject is not False and verified_subject is not True:fail(422,'INVALID_INPUT')
        if verified_subject and (actor is None or uid(actor)!=t['user_id']):fail(404,'CLICK_NOT_FOUND')
        attribution='verified_subject' if verified_subject else 'unverified_visit'
        await conn.execute('INSERT INTO r111_click_events(event_id,token_hash,attribution) VALUES($1,$2,$3) ON CONFLICT(event_id) DO NOTHING',uid(event_id),t['token_hash'],attribution)
        old=await conn.fetchrow('SELECT * FROM r111_click_events WHERE event_id=$1',uid(event_id))
        if old['token_hash']!=t['token_hash'] or old['attribution']!=attribution:fail(409,'IDEMPOTENCY_CONFLICT')
        return {'url':safe_url(t['target_url']),'attribution':attribution}


async def history(conn,actor,cursor=None,limit=20):
    page_limit(limit)
    async with conn.transaction():
        await admin(conn,actor);anchor=await row(conn,cursor) if cursor else None
        rows=await conn.fetch('SELECT id FROM r111_broadcasts WHERE $1::timestamptz IS NULL OR (created_at,id)<($1,$2) ORDER BY created_at DESC,id DESC LIMIT $3',anchor['created_at'] if anchor else None,anchor['id'] if anchor else None,limit+1)
        items=[]
        for r in rows[:limit]:
            dto=await get(conn,r['id'])
            if dto['queue_campaign_id']:
                metrics=await results(conn,actor,r['id'])
                dto.update(state=metrics['state'],counts=metrics['counts'],stage_counts=metrics['stage_counts'],delivered=metrics['delivered'])
            items.append(dto)
        return {'items':items,'next_cursor':str(rows[limit-1]['id']) if len(rows)>limit else None,'as_of':(await conn.fetchval('SELECT transaction_timestamp()')).isoformat()}


async def stage_rows(conn,queue):
    return await conn.fetch('''SELECT s.*,CASE WHEN s.status='sending' AND (d.status<>'sending' OR d.claim_token IS DISTINCT FROM s.dispatch_fence OR d.lease_until<=clock_timestamp()) THEN 'unknown'
            WHEN s.status='pending' AND d.status IN ('stopped','opted_out','suppressed','error','unavailable') THEN 'stopped' ELSE s.status END AS effective_status
            FROM r111_delivery_stages s JOIN telegram_broadcast_deliveries d ON d.broadcast_id=s.campaign_id AND d.chat_id=s.chat_id WHERE s.campaign_id=$1''',queue)


async def results(conn,actor,id):
    async with conn.transaction():
        await admin(conn,actor);dto=await get(conn,id);queue=uid(dto['queue_campaign_id']) if dto['queue_campaign_id'] else None
        counts={r['status']:r['n'] for r in await conn.fetch('SELECT status,count(*) AS n FROM telegram_broadcast_deliveries WHERE broadcast_id=$1 GROUP BY status',queue)}
        stages=await stage_rows(conn,queue)
        per_recipient={};stage_counts={}
        for s in stages:
            p=per_recipient.setdefault(s['chat_id'],{'all':True,'any':False});p['all'] &= s['effective_status']=='sent';p['any'] |= bool(s['message_ids'])
            stage_counts[s['effective_status']]=stage_counts.get(s['effective_status'],0)+1
        delivered=sum(p['all'] for p in per_recipient.values());partial=sum(p['any'] and not p['all'] for p in per_recipient.values())
        c=await conn.fetchrow('''SELECT count(*) FILTER(WHERE e.attribution='verified_subject') AS total,
            count(DISTINCT t.user_id) FILTER(WHERE e.attribution='verified_subject') AS unique,
            count(*) FILTER(WHERE e.attribution='unverified_visit') AS unverified FROM r111_button_tokens t JOIN r111_click_events e USING(token_hash) WHERE t.campaign_id=$1''',queue)
        buttons=[]
        for line in dto['content']['buttons']:
            for b in line:
                v=await conn.fetchrow('''SELECT count(*) AS total,count(DISTINCT t.user_id) AS unique FROM r111_button_tokens t JOIN r111_click_events e USING(token_hash)
                    WHERE t.campaign_id=$1 AND t.button_id=$2 AND e.attribution='verified_subject' ''',queue,uid(b['id']))
                buttons.append({'button_id':b['id'],'label':b['label'],'total':str(v['total']),'unique':str(v['unique']),'ctr':str(round(v['unique']*100/delivered,2)) if delivered else None})
        errors=[{'stage':s['stage'],'status':s['effective_status'],'safe_error':s['safe_error'],'message_ids':s['message_ids']} for s in stages if s['effective_status'] in ('error','unknown','stopped')][:100]
        summary={}
        for s in stages:
            key=(s['stage'],s['effective_status']);summary[key]=summary.get(key,0)+1
        return {'revision':dto['revision'],'title':dto['title'],'recipient_count':str(len(per_recipient)),
            'stages':[{'stage':stage,'status':status,'count':str(count)} for (stage,status),count in sorted(summary.items())],
            'definitions':'Подтверждённые события с проверенной привязкой к получателю. Обычные GET-посещения учтены отдельно и не считаются человеческими кликами. CTR — уникальные получатели / получатели с принятыми обязательными этапами. Прочтение и блокировки недоступны.',
            'id':dto['id'],'state':'partial' if partial else dto['state'],'queue_state':dto['state'],'queue_campaign_id':dto['queue_campaign_id'],
            'snapshot_users':str(len(per_recipient)),'delivered':str(delivered),'test_transport_accepted':str(delivered),'platform_accepted':None,
            'partial_recipients':str(partial),'counts':{k:str(v) for k,v in counts.items()},'stage_counts':{k:str(v) for k,v in stage_counts.items()},
            'stage_errors':errors,'stage_errors_truncated':sum(s['effective_status'] in ('error','unknown','stopped') for s in stages)>100,
            'clicks':{'total':str(c['total']),'unique':str(c['unique']),'unverified_visits':str(c['unverified']),
                'ctr':str(round(c['unique']*100/delivered,2)) if delivered else None,'buttons':buttons,
                'definition':'Verified bound-subject events; unique by recipient/button. GET/link-preview visits are separate, not human clicks. CTR denominator is recipients with all required isolated stages accepted.'},
            'read_receipts':None,'blocked_after':None,'as_of':(await conn.fetchval('SELECT transaction_timestamp()')).isoformat()}
