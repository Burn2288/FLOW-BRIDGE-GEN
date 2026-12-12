"""Snapshot materialization into the existing queue, isolated transport only.

No Telegram bot is constructed here. Legacy workers cannot claim r109_queued;
owner_chat=0 keeps these test resources out of legacy per-chat editors/reports.
"""
import hashlib
import json
from uuid import UUID,uuid4,uuid5,NAMESPACE_URL

from .r109_segments import SegmentConflict, evaluate


async def materialize(conn,cfg,actor,preview_id,fingerprint):
    await conn.execute("SELECT pg_advisory_xact_lock(hashtextextended('r109-preview:'||$1::text,0))",str(preview_id))
    row=await conn.fetchrow('SELECT * FROM audience_previews WHERE id=$1',preview_id)
    if row is None or row['actor_id']!=actor:
        raise LookupError('PREVIEW_NOT_FOUND')
    if row['fingerprint']!=fingerprint:
        raise SegmentConflict('PREVIEW_MISMATCH')
    existing=await conn.fetchval('SELECT campaign_id FROM r109_communication_campaigns WHERE preview_id=$1',preview_id)
    if existing is not None:
        return await result(conn,existing)
    if row['expires_at']<=await conn.fetchval('SELECT clock_timestamp()'):
        raise SegmentConflict('PREVIEW_EXPIRED')
    segment=await conn.fetchrow('SELECT predicate FROM audience_segments WHERE id=$1 AND revision=$2 AND NOT archived FOR SHARE',row['segment_id'],row['revision'])
    if segment is None:raise SegmentConflict('SEGMENT_CHANGED')
    members,excluded,fp,_=await evaluate(conn,cfg,json.loads(segment['predicate']))
    if fp!=fingerprint or len(members)!=row['unique_count']:
        raise SegmentConflict('AUDIENCE_CHANGED')
    stored=await conn.fetch('SELECT user_id,telegram_id FROM audience_preview_members WHERE preview_id=$1 ORDER BY user_id',preview_id)
    if {(r['user_id'],r['telegram_id']) for r in stored}!=set(members):
        raise SegmentConflict('SNAPSHOT_MISMATCH')
    id=uuid4()
    await conn.execute('''INSERT INTO telegram_broadcasts(id,owner_chat,state,awaiting_post,body,expected_count,r109_test_only)
      VALUES($1,0,$2,false,'R1-09: изолированная функциональная проверка. Не является отправкой Telegram.',$3,true)''',id,'r109_queued' if members else 'done',len(members))
    await conn.execute('INSERT INTO r109_communication_campaigns(campaign_id,preview_id,created_by) VALUES($1,$2,$3)',id,preview_id,actor)
    await conn.executemany('INSERT INTO campaign_recipients(campaign_id,user_id,telegram_id,segment_revision,eligibility_hash) VALUES($1,$2,$3,$4,$5)',[(id,u,t,row['revision'],fingerprint) for u,t in members])
    await conn.executemany('INSERT INTO telegram_broadcast_deliveries(broadcast_id,chat_id) VALUES($1,$2)',[(id,t) for u,t in members])
    await conn.execute("INSERT INTO audit_events(action,target) VALUES('r109_test_queue_created',$1)",id)
    return await result(conn,id)


async def result(conn,id):
    row=await conn.fetchrow('''SELECT b.id,b.state,b.created_at,b.expected_count,p.segment_id,p.revision,p.fingerprint,p.exclusions,p.consent_basis,c.stop_reason,c.stopped_at
      FROM r109_communication_campaigns c JOIN telegram_broadcasts b ON b.id=c.campaign_id
      JOIN audience_previews p ON p.id=c.preview_id WHERE b.id=$1''',id)
    if row is None:raise LookupError('CAMPAIGN_NOT_FOUND')
    counts={r['status']:r['n'] for r in await conn.fetch('SELECT status,count(*) AS n FROM telegram_broadcast_deliveries WHERE broadcast_id=$1 GROUP BY status',id)}
    clicks=await conn.fetchrow('''SELECT count(*) AS total,count(DISTINCT t.user_id) AS unique_users
      FROM campaign_click_tokens t JOIN campaign_click_events e ON e.token_hash=t.token_hash WHERE t.campaign_id=$1''',id)
    instruments=await conn.fetchval('SELECT count(*) FROM campaign_click_tokens WHERE campaign_id=$1',id)
    return {'as_of':(await conn.fetchval('SELECT transaction_timestamp()')).isoformat(),'id':str(row['id']),'state':row['state'],'transport':'isolated','created_at':row['created_at'].isoformat(),
      'segment_id':str(row['segment_id']),'segment_revision':str(row['revision']),'fingerprint':row['fingerprint'],
      'recipient_count':str(row['expected_count']),'counts':{k:str(v) for k,v in counts.items()},
      'platform_accepted':None,'test_transport_accepted':str(counts.get('sent',0)),
      'preview_exclusions':json.loads(row['exclusions']),'suppressed_before_send':str(counts.get('opted_out',0)+counts.get('suppressed',0)),
      'clicks':{'total':str(clicks['total']) if instruments else None,'unique':str(clicks['unique_users']) if instruments else None,
        'ctr_percent':str(round(clicks['unique_users']*100/counts['sent'],2)) if instruments and counts.get('sent') else None},
      'stop_reason':row['stop_reason'],'stopped_at':row['stopped_at'].isoformat() if row['stopped_at'] else None,
      'read_receipts':None,'consent_basis':row['consent_basis'],'legal_dependency_status':'OPEN_R1_21_05',
      'definitions':'sent означает принятие изолированным тестовым транспортом. Реальная отправка Telegram отключена. Прочтение недоступно; URL без подтверждённого события не является измеренным кликом.'}


async def stop(conn,id,actor,reason):
    row=await conn.fetchrow('SELECT b.* FROM telegram_broadcasts b JOIN r109_communication_campaigns c ON c.campaign_id=b.id WHERE b.id=$1 FOR UPDATE OF b',id)
    if row is None:raise LookupError('CAMPAIGN_NOT_FOUND')
    # In-flight network outcome remains recorded by its fence, never erased.
    await conn.execute("UPDATE telegram_broadcast_deliveries SET status='stopped',claim_token=NULL,lease_until=NULL WHERE broadcast_id=$1 AND status IN ('pending','claimed')",id)
    if row['state']=='r109_queued':
        await conn.execute('UPDATE r109_communication_campaigns SET stopped_by=$2,stop_reason=$3,stopped_at=now() WHERE campaign_id=$1 AND stopped_at IS NULL',id,actor,reason)
        await conn.execute("INSERT INTO audit_events(action,target) VALUES('r109_test_queue_stopped',$1)",id)
        await conn.execute("UPDATE telegram_broadcasts SET state='stopped',changed_at=clock_timestamp() WHERE id=$1",id)
    return await result(conn,id)


INFORMATION_BUTTON = uuid5(NAMESPACE_URL,'flow-bridge-r109-information')


def callback_hash(campaign,user):
    # This is an opaque event binding, not an authentication credential. Subject
    # authority comes from the signed Telegram update or scoped MiniApp session.
    return hashlib.sha256(('r109-information:'+str(campaign)+':'+str(user)).encode()).digest()


async def prepare_callback(conn,campaign,chat):
    user=await conn.fetchval('SELECT user_id FROM campaign_recipients WHERE campaign_id=$1 AND telegram_id=$2',campaign,chat)
    if user is None:
        return None  # Standalone/legacy queue fixtures have no R1-09 snapshot.
    await conn.execute('''INSERT INTO campaign_click_tokens(token_hash,campaign_id,user_id,button_id)
      VALUES($1,$2,$3,$4) ON CONFLICT(campaign_id,user_id,button_id) DO NOTHING''',callback_hash(campaign,user),campaign,user,INFORMATION_BUTTON)
    from aiogram.types import InlineKeyboardMarkup,InlineKeyboardButton
    return InlineKeyboardMarkup(inline_keyboard=[[InlineKeyboardButton(text='Сведения о сообщении',callback_data='r109click:'+str(campaign))]])


async def record_click(conn,actor,campaign,event):
    hashed=callback_hash(campaign,actor)
    permitted=await conn.fetchval('''SELECT EXISTS(SELECT 1 FROM campaign_click_tokens t
      JOIN campaign_recipients r ON r.campaign_id=t.campaign_id AND r.user_id=t.user_id
      JOIN r109_communication_campaigns c ON c.campaign_id=r.campaign_id
      JOIN telegram_broadcast_deliveries d ON d.broadcast_id=r.campaign_id AND d.chat_id=r.telegram_id
      WHERE t.token_hash=$1 AND t.user_id=$2 AND d.status='sent')''',hashed,actor)
    if not permitted:raise LookupError('CLICK_NOT_FOUND')
    await conn.execute('INSERT INTO campaign_click_events(event_id,token_hash) VALUES($1,$2) ON CONFLICT(event_id) DO NOTHING',event,hashed)
    previous=await conn.fetchval('SELECT token_hash FROM campaign_click_events WHERE event_id=$1',event)
    if previous!=hashed:raise SegmentConflict('EVENT_CONFLICT')
    return {'attribution':'authenticated_test_recipient','accepted':True,'read_receipt':None}
