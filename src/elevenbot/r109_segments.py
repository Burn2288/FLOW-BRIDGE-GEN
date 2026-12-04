"""Finite ALL/ANY segments over existing sources; no SQL from a client.

Published PostgreSQL legal versions and exact pair consent are shared with
both clients. These isolated snapshots never authorize real delivery.
"""
from datetime import datetime, timedelta, timezone
import hashlib
import json
import re
from uuid import UUID, uuid4

from .r121_legal import bundle as legal_bundle
from .r108_finance import _FACTS

MAX_AUDIENCE = 5000
async def consent_basis(conn):
    return 'published_legal_pair:' + (await legal_bundle(conn))['version']


class SegmentConflict(Exception):
    pass


class SourceUnavailable(Exception):
    pass


def canonical(value):
    return json.dumps(value,ensure_ascii=False,sort_keys=True,separators=(',',':'))


def digest(value):
    return hashlib.sha256(canonical(value).encode()).hexdigest()


def revision(value):
    if not isinstance(value,str) or not re.fullmatch('0|[1-9][0-9]{0,18}',value) or int(value)>=2**63:
        raise ValueError('Invalid revision')
    return int(value)


def interval(clause,now):
    if ('from' in clause)!=('to' in clause):
        raise ValueError('Both interval boundaries required')
    start=datetime.fromisoformat(clause['from']) if 'from' in clause else datetime(1970,1,1,tzinfo=timezone.utc)
    end=datetime.fromisoformat(clause['to']) if 'to' in clause else now
    if start.tzinfo is None or end.tzinfo is None or start>=end or end>now:
        raise ValueError('Invalid UTC interval')
    if 'from' in clause and end-start>timedelta(days=366):
        raise ValueError('Window exceeds366 days')
    return start.astimezone(timezone.utc),end.astimezone(timezone.utc)


def validate(predicate):
    if not isinstance(predicate,dict) or set(predicate)!={'combine','clauses'} or predicate['combine'] not in ('ALL','ANY'):
        raise ValueError('Invalid ALL/ANY predicate')
    clauses=predicate['clauses']
    if not isinstance(clauses,list) or not 1<=len(clauses)<=20:
        raise ValueError('Explicit selection of all eligible users or1..20 clauses required')
    fields={'all_eligible':set(),'consent_current':set(),'admitted':set(),
      'registered_between':{'from','to'},'active_between':{'from','to','channel'},
      'paid_topup':{'from','to','currency'},'poll_answer':{'poll_id','poll_version_id','option_ids','match'},
      'poll_nonresponse':{'poll_id','poll_version_id'},'last_delivery':{'campaign_id','status'}}
    for c in clauses:
        if not isinstance(c,dict) or c.get('type') not in fields or set(c)-({'type'}|fields[c['type']]):
            raise ValueError('Unsupported predicate/field')
        if c['type'] in ('registered_between','active_between') and not {'from','to'}<=c.keys():
            raise ValueError('Explicit interval required')
        if c['type']=='active_between' and c.get('channel','all') not in ('all','bot','app'):
            raise ValueError('Invalid channel')
        if c['type']=='paid_topup' and 'currency' in c and not re.fullmatch('[A-Z]{3}',c['currency']):
            raise ValueError('Invalid currency')
        if c['type'].startswith('poll_'):
            if ('poll_id' in c)==('poll_version_id' in c):raise ValueError('One native poll or logical campaign required')
            if 'poll_version_id' in c:
                if str(UUID(c['poll_version_id']))!=c['poll_version_id']:raise ValueError('Canonical campaign UUID required')
            elif not isinstance(c.get('poll_id'),str) or not 1<=len(c['poll_id'])<=200:
                raise ValueError('Invalid poll source')
        if c['type']=='poll_answer':
            options=c.get('option_ids',[])
            if not isinstance(options,list) or len(options)>10 or len(set(options))!=len(options) or c.get('match','any') not in ('any','all'):
                raise ValueError('Invalid answer options')
            for value in options:
                if str(UUID(value))!=value:raise ValueError('Canonical option UUID required')
        if c['type']=='last_delivery':
            UUID(c['campaign_id'])
            if c.get('status') not in ('sent','pending','claimed','sending','unavailable','error','unknown','stopped','opted_out','suppressed'):
                raise ValueError('Invalid delivery status')
    return predicate


async def clause_members(conn,c,rows,now):
    kind=c['type']
    if kind in ('all_eligible','consent_current','admitted'):
        return {r['user_id'] for r in rows}
    if kind in ('registered_between','active_between','paid_topup'):
        start,end=interval(c,now)
        if kind=='registered_between':
            return {r['user_id'] for r in rows if start<=r['created_at']<end}
        if kind=='active_between':
            coverage=await conn.fetchval('SELECT started_at FROM r108_activity_coverage WHERE id=1')
            if coverage is None or start<coverage:
                raise SourceUnavailable('ACTIVITY_HISTORY_UNKNOWN')
            matched=await conn.fetch('''SELECT DISTINCT user_id FROM meaningful_events
              WHERE occurred_at >= $1 AND occurred_at < $2 AND ($3='all' OR channel=$3) LIMIT 5001''',start,end,c.get('channel','all'))
        else:
            matched=await conn.fetch(_FACTS+'''SELECT DISTINCT user_id FROM facts WHERE provenance='real'
              AND credited AND state IN ('confirmed','partially_refunded') LIMIT 5001''',start,end,c.get('currency'))
        if len(matched)>MAX_AUDIENCE:raise SourceUnavailable('AUDIENCE_TOO_LARGE')
        return {r['user_id'] for r in matched}
    if kind=='last_delivery':
        matched=await conn.fetch('''SELECT DISTINCT i.user_id FROM telegram_broadcast_deliveries d
           JOIN identities i ON i.platform='telegram' AND i.external_id=d.chat_id
           WHERE d.broadcast_id=$1 AND d.status=$2 LIMIT 5001''',UUID(c['campaign_id']),c['status'])
        if len(matched)>MAX_AUDIENCE:raise SourceUnavailable('AUDIENCE_TOO_LARGE')
        return {r['user_id'] for r in matched}
    # Consumer only. R1-10 owns verified native mapping and current-answer ingestion.
    for name in ('campaign_polls','poll_current_answers'):
        if not await conn.fetchval('SELECT to_regclass($1)',name):
            raise SourceUnavailable('POLL_SOURCE_UNAVAILABLE_R1_10')
    if 'poll_version_id' in c:
        polls=await conn.fetch('SELECT telegram_poll_id,anonymous,option_map,recipient_user_id FROM campaign_polls WHERE poll_version_id=$1 LIMIT 5001',UUID(c['poll_version_id']))
    else:
        polls=await conn.fetch('SELECT telegram_poll_id,anonymous,option_map,recipient_user_id FROM campaign_polls WHERE telegram_poll_id=$1',c['poll_id'])
    if len(polls)>MAX_AUDIENCE:raise SourceUnavailable('AUDIENCE_TOO_LARGE')
    if not polls or any(p['anonymous'] for p in polls):raise ValueError('POLL_NOT_TARGETABLE')
    mappings={}
    for p in polls:
        mapping=json.loads(p['option_map']) if isinstance(p['option_map'],str) else p['option_map']
        if not isinstance(mapping,dict):raise SourceUnavailable('POLL_MAPPING_UNAVAILABLE')
        mappings[p['telegram_poll_id']]=mapping
    # One logical poll freezes one option version across all recipient messages.
    if len({canonical(m) for m in mappings.values()})!=1:raise SourceUnavailable('POLL_VERSION_MISMATCH')
    known={str(v) for v in next(iter(mappings.values())).values()}
    options=set(c.get('option_ids',[]))
    if options-known:raise ValueError('UNKNOWN_POLL_OPTION')
    answers=await conn.fetch('SELECT telegram_poll_id,user_id,option_ids FROM poll_current_answers WHERE telegram_poll_id=ANY($1::text[]) LIMIT 5001',list(mappings))
    if len(answers)>MAX_AUDIENCE:raise SourceUnavailable('AUDIENCE_TOO_LARGE')
    matched=set()
    for row in answers:
        mapping=mappings[row['telegram_poll_id']]
        selected={str(mapping[str(i)]) for i in row['option_ids'] if str(i) in mapping}
        if selected and (not options or (options<=selected if c.get('match','any')=='all' else bool(options&selected))):
            matched.add(row['user_id'])
    if kind=='poll_nonresponse':
        return {p['recipient_user_id'] for p in polls if p['recipient_user_id'] is not None}-matched
    return matched


async def evaluate(conn,cfg,predicate):
    async with conn.transaction():
        return await _evaluate(conn,cfg,predicate)


async def _evaluate(conn,cfg,predicate):
    basis=await consent_basis(conn)
    validate(predicate)
    now=await conn.fetchval('SELECT transaction_timestamp()')
    rows=await conn.fetch('''SELECT DISTINCT ON(u.id) u.id AS user_id,u.blocked,u.created_at,i.external_id AS telegram_id,
      i.telegram_private,i.broadcast_opt_out,
      r121_consent_current(u.id) AS consent_current,
      coalesce((SELECT mode FROM r1_pilot_state WHERE id=1),$1)='public' OR
       EXISTS(SELECT 1 FROM r1_pilot_state ps,r1_pilot_members m WHERE ps.id=1 AND m.telegram_id=i.external_id AND m.active) OR
       EXISTS(SELECT 1 FROM r1_authority_state a,r1_admin_members m WHERE a.id=1 AND m.telegram_id=i.external_id AND m.active) AS admitted
      FROM users u JOIN identities i ON i.user_id=u.id AND i.platform='telegram'
      ORDER BY u.id,admitted DESC,i.broadcast_opt_out,i.telegram_private DESC,i.external_id LIMIT 5001''',cfg.access_mode)
    if len(rows)>MAX_AUDIENCE:raise SourceUnavailable('AUDIENCE_TOO_LARGE')
    exclusions={k:0 for k in ('no_consent','no_admission','unreachable','opted_out','not_matching')}
    eligible={}
    for row in rows:
        reason=('no_consent' if not row['consent_current'] else
          'no_admission' if row['blocked'] or not row['admitted'] else 'unreachable' if not row['telegram_private'] else
          'opted_out' if row['broadcast_opt_out'] else None)
        if reason:exclusions[reason]+=1
        else:eligible[row['user_id']]=row
    sets=[await clause_members(conn,c,rows,now) for c in predicate['clauses']]
    selected=(set.intersection(*sets) if predicate['combine']=='ALL' else set.union(*sets))&eligible.keys()
    exclusions['not_matching']=len(eligible)-len(selected)
    members=[(u,eligible[u]['telegram_id']) for u in sorted(selected,key=str)]
    fp=digest({'predicate':predicate,'members':[(str(u),str(t)) for u,t in members],
      'exclusions':exclusions,'consent_basis':basis})
    return members,exclusions,fp,now


async def save_segment(conn,actor,body,operation):
    if not isinstance(body,dict) or set(body)-{'id','name','expected_revision','predicate'} or not {'name','expected_revision','predicate'}<=body.keys():
        raise ValueError('Invalid segment fields')
    name=body['name']
    if not isinstance(name,str) or not 1<=len(name.strip())<=100:raise ValueError('Invalid segment name')
    validate(body['predicate']);expected=revision(body['expected_revision']);request_hash=digest(body)
    await conn.execute("SELECT pg_advisory_xact_lock(hashtextextended('r109-save:'||$1::text,0))",str(operation))
    replay=await conn.fetchrow('SELECT * FROM audience_segment_versions WHERE operation_id=$1',operation)
    if replay:
        if replay['actor_id']!=actor or replay['request_hash']!=request_hash:raise SegmentConflict('OPERATION_CONFLICT')
        return {'id':str(replay['segment_id']),'revision':str(replay['revision'])}
    id=UUID(body['id']) if 'id' in body else uuid4()
    if expected>=2**63-1:raise ValueError('Revision exhausted')
    if 'id' in body:
        row=await conn.fetchrow('SELECT * FROM audience_segments WHERE id=$1 FOR UPDATE',id)
        if row is None or row['revision']!=expected:raise SegmentConflict('REVISION_CONFLICT')
        rev=expected+1
        await conn.execute('UPDATE audience_segments SET name=$2,predicate=$3::jsonb,revision=$4,updated_at=now() WHERE id=$1',id,name,canonical(body['predicate']),rev)
    else:
        if expected!=0:raise SegmentConflict('REVISION_CONFLICT')
        rev=1
        await conn.execute('INSERT INTO audience_segments(id,name,predicate,revision,created_by) VALUES($1,$2,$3::jsonb,$4,$5)',id,name,canonical(body['predicate']),rev,actor)
    await conn.execute('''INSERT INTO audience_segment_versions(segment_id,revision,name,predicate,predicate_hash,actor_id,operation_id,request_hash)
      VALUES($1,$2,$3,$4::jsonb,$5,$6,$7,$8)''',id,rev,name,canonical(body['predicate']),digest(body['predicate']),actor,operation,request_hash)
    return {'id':str(id),'revision':str(rev)}


async def preview(conn,cfg,actor,segment_id,rev):
    row=await conn.fetchrow('SELECT v.predicate FROM audience_segment_versions v JOIN audience_segments s ON s.id=v.segment_id AND s.revision=v.revision WHERE v.segment_id=$1 AND v.revision=$2 AND NOT s.archived',segment_id,rev)
    if row is None:raise SegmentConflict('SEGMENT_REVISION_NOT_FOUND')
    predicate=json.loads(row['predicate'])
    members,excluded,fp,now=await evaluate(conn,cfg,predicate);id=uuid4();basis=await consent_basis(conn)
    saved=await conn.fetchrow('''INSERT INTO audience_previews(id,segment_id,revision,actor_id,fingerprint,unique_count,exclusions,consent_basis)
      VALUES($1,$2,$3,$4,$5,$6,$7::jsonb,$8) RETURNING expires_at''',id,segment_id,rev,actor,fp,len(members),canonical(excluded),basis)
    await conn.executemany('INSERT INTO audience_preview_members VALUES($1,$2,$3)',[(id,u,t) for u,t in members])
    return {'preview_id':str(id),'segment_id':str(segment_id),'revision':str(rev),'fingerprint':fp,
      'unique_count':str(len(members)),'exclusions':[{'reason':k,'count':str(v)} for k,v in excluded.items()],
      'as_of':now.isoformat(),'expires_at':saved['expires_at'].isoformat(),'predicate':predicate,
      'consent_basis':basis,'legal_dependency_status':'IMPLEMENTED_PENDING_AUDIT_R1_21_05','delivery_mode':'isolated_only'}
