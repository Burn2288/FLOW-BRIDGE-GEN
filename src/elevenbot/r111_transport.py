"""Isolated-only stage hook under the ONE existing broadcast delivery fence.

Chief worker: after dispatch, `if await deliver_claim(queue,bot,row,chat): return`.
Never call legacy send_post or queue.complete again after True. Raises on DB
failure so existing worker may record unknown; no new claims/leases/timers here.
run_isolated uses the same queue.claim(target)/dispatch/complete, max50/call.
"""
import asyncio
from itertools import count
from types import SimpleNamespace
from uuid import uuid4

from aiogram.types import BufferedInputFile,InputMediaPhoto,InputMediaVideo,InlineKeyboardMarkup,MessageEntity
from aiogram.methods import SendMessage,SendPhoto,SendVideo,SendMediaGroup

from aiogram.exceptions import (TelegramRetryAfter,TelegramBadRequest,TelegramForbiddenError,
    TelegramNotFound,TelegramUnauthorizedError)

from .broadcasts import Broadcasts
from .core import Service,Rejected
from .consent import is_current
from .r111_broadcasts import delivery_plan,media_bytes,keyboard,_BoundPool,uid,BroadcastError

_IDS=count(1)


class IsolatedBroadcastTransport:
    """No token/client/network; subclasses may simulate known/ambiguous failures."""
    def __init__(self,*,record_calls=True):self.calls=[];self.record_calls=record_calls
    def _message(self,chat):return SimpleNamespace(message_id=next(_IDS),chat=SimpleNamespace(id=chat))
    async def send_message(self,chat_id,**payload):
        SendMessage(chat_id=chat_id,**payload)  # Actual SDK schema, no Bot/network.
        if self.record_calls:self.calls.append(('message',chat_id,payload))
        return self._message(chat_id)
    async def send_photo(self,chat_id,**payload):
        SendPhoto(chat_id=chat_id,**payload)  # Actual SDK schema, no Bot/network.
        if self.record_calls:self.calls.append(('photo',chat_id,payload))
        return self._message(chat_id)
    async def send_video(self,chat_id,**payload):
        SendVideo(chat_id=chat_id,**payload)  # Actual SDK schema, no Bot/network.
        if self.record_calls:self.calls.append(('video',chat_id,payload))
        return self._message(chat_id)
    async def send_media_group(self,chat_id,**payload):
        SendMediaGroup(chat_id=chat_id,**payload)  # Actual SDK schema, no Bot/network.
        if self.record_calls:self.calls.append(('album',chat_id,payload))
        return [self._message(chat_id) for _ in payload['media']]


async def _event(conn,campaign,chat,stage,status,fence,ids,error):
    await conn.execute('''INSERT INTO r111_stage_events(id,campaign_id,chat_id,stage,status,dispatch_fence,message_ids,safe_error)
        VALUES($1,$2,$3,$4,$5,$6,$7,$8)''',uuid4(),campaign,chat,stage,status,fence,ids,error)


async def _gate(conn,queue,campaign,chat,fence):
    b=await conn.fetchrow('SELECT * FROM telegram_broadcasts WHERE id=$1 FOR UPDATE',campaign)
    d=await conn.fetchrow('SELECT * FROM telegram_broadcast_deliveries WHERE broadcast_id=$1 AND chat_id=$2 FOR UPDATE',campaign,chat)
    if not b or not d or d['status']!='sending' or d['claim_token']!=fence or d['lease_until'] is None or d['lease_until']<=await conn.fetchval('SELECT clock_timestamp()'):
        return 'stale','DELIVERY_FENCE_STALE'
    if not queue.test_transport or not b['r109_test_only']:return 'error','REAL_BROADCAST_NOT_AUTHORIZED'
    if b['state']!='r109_queued':return 'stopped','CAMPAIGN_STOPPED'
    r=await conn.fetchrow('''SELECT i.user_id,i.telegram_private,i.broadcast_opt_out,u.blocked
        FROM campaign_recipients r JOIN identities i ON i.platform='telegram' AND i.external_id=r.telegram_id AND i.user_id=r.user_id
        JOIN users u ON u.id=i.user_id WHERE r.campaign_id=$1 AND r.telegram_id=$2''',campaign,chat)
    if not r or not r['telegram_private']:return 'unavailable','PRIVATE_CHAT_UNAVAILABLE'
    if r['broadcast_opt_out']:return 'opted_out','BROADCAST_OPT_OUT'
    if r['blocked']:return 'suppressed','ACCOUNT_BLOCKED'
    if not await is_current(conn,r['user_id']):return 'opted_out','CONSENT_WITHDRAWN'
    try:await Service(_BoundPool(conn),queue.cfg).authorize(conn,r['user_id'])
    except Rejected:return 'suppressed','ADMISSION_DENIED'
    return None,None


async def _stop_pending(pool,campaign,chat,status,reason):
    async with pool.acquire() as conn,conn.transaction():
        changed=await conn.fetch('''UPDATE r111_delivery_stages SET status=$3,safe_error=$4,changed_at=clock_timestamp()
            WHERE campaign_id=$1 AND chat_id=$2 AND status='pending' RETURNING stage''',campaign,chat,status,reason)
        for r in changed:await _event(conn,campaign,chat,r['stage'],status,None,[],reason)


async def _finish(queue,campaign,chat,stage,fence,status,ids=None,error=None):
    ids=ids or []
    async with queue.pool.acquire() as conn,conn.transaction():
        await conn.fetchrow('SELECT id FROM telegram_broadcasts WHERE id=$1 FOR UPDATE',campaign)
        valid=await conn.fetchval('''SELECT EXISTS(SELECT 1 FROM telegram_broadcast_deliveries WHERE broadcast_id=$1 AND chat_id=$2
            AND status='sending' AND claim_token=$3 AND lease_until>clock_timestamp())''',campaign,chat,fence)
        if not valid:status,error='unknown','DELIVERY_FENCE_STALE'
        changed=await conn.fetchrow('''UPDATE r111_delivery_stages SET status=$5,message_ids=$6,safe_error=$7,
            dispatch_fence=CASE WHEN $5='pending' THEN NULL ELSE dispatch_fence END,changed_at=clock_timestamp()
            WHERE campaign_id=$1 AND chat_id=$2 AND stage=$3 AND dispatch_fence=$4 AND status='sending' RETURNING stage''',campaign,chat,stage,fence,status,ids,error)
        if changed:await _event(conn,campaign,chat,stage,status,fence,ids,error)
        return bool(valid and changed)


async def _prepare(queue,plan,campaign,chat,fence,s):
    """Persist pre-network marker, after bytes/keyboard and fresh shared gates."""
    async with queue.pool.acquire() as conn,conn.transaction():
        status,error=await _gate(conn,queue,campaign,chat,fence)
        if status:return status,error,None
        prior=await conn.fetchrow('SELECT * FROM r111_delivery_stages WHERE campaign_id=$1 AND chat_id=$2 AND stage=$3 FOR UPDATE',campaign,chat,s['stage'])
        if not prior:raise ValueError('STAGE_NOT_FOUND')
        if prior['status']=='sent':return 'accepted',None,prior['message_ids']
        if prior['status']!='pending':
            if prior['status']=='sending':
                await conn.execute("UPDATE r111_delivery_stages SET status='unknown',safe_error='PRIOR_DISPATCH_UNKNOWN',changed_at=clock_timestamp() WHERE campaign_id=$1 AND chat_id=$2 AND stage=$3",campaign,chat,s['stage'])
                await _event(conn,campaign,chat,s['stage'],'unknown',prior['dispatch_fence'],prior['message_ids'],'PRIOR_DISPATCH_UNKNOWN')
            return 'unknown' if prior['status']=='sending' else prior['status'],prior['safe_error'],None
        try:
            files=[await media_bytes(conn,queue.cfg,plan['owner'],m) for m in s['media']]
        except BroadcastError as e:return 'error',e.code,None
        markup=await keyboard(conn,campaign,chat,s['stage'],s['buttons']) if s['buttons'] else None
        await conn.execute("UPDATE r111_delivery_stages SET status='sending',dispatch_fence=$4,attempts=attempts+1,safe_error=NULL,changed_at=clock_timestamp() WHERE campaign_id=$1 AND chat_id=$2 AND stage=$3",campaign,chat,s['stage'],fence)
        await _event(conn,campaign,chat,s['stage'],'sending',fence,[],None)
        return None,None,{'files':files,'markup':markup}


async def deliver_claim(queue,transport,row,chat):
    campaign,fence=uid(row['id']),uid(row['_claim_token'])
    async with queue.pool.acquire() as conn:plan=await delivery_plan(conn,campaign)
    if plan is None:return False
    async def complete(status,**kw):return await queue.complete(campaign,chat,status,claim_token=fence,**kw)
    if not queue.test_transport or not isinstance(transport,IsolatedBroadcastTransport):
        await _stop_pending(queue.pool,campaign,chat,'error','REAL_BROADCAST_NOT_AUTHORIZED');await complete('error');return True
    last_id=None
    for s in plan['stages']:
        status,error,prepared=await _prepare(queue,plan,campaign,chat,fence,s)
        if status=='accepted':
            last_id=prepared[-1] if prepared else last_id;continue
        if status:
            if status=='stale':return True  # Never complete or overwrite a newer claim.
            await _stop_pending(queue.pool,campaign,chat,'error' if status=='error' else 'stopped',error or 'PREVIOUS_STAGE_TERMINAL')
            await complete(status);return True
        ids=[]
        try:
            entities=[MessageEntity.model_validate(e) for e in s['parse_entities']]
            payload={'caption':s['text'],'caption_entities':entities}
            markup=InlineKeyboardMarkup(inline_keyboard=prepared['markup']) if prepared['markup'] else None
            if s['stage']=='album':
                media=[(InputMediaPhoto if m['type']=='photo' else InputMediaVideo)(media=BufferedInputFile(f['data'],filename=f['filename']),**(payload if i==0 else {})) for i,(m,f) in enumerate(zip(s['media'],prepared['files']))]
                response=await transport.send_media_group(chat_id=chat,media=media)
            elif s['media']:
                response=await getattr(transport,'send_'+s['media'][0]['type'])(chat_id=chat,
                    **{s['media'][0]['type']:BufferedInputFile(prepared['files'][0]['data'],filename=prepared['files'][0]['filename'])},**payload,reply_markup=markup)
            else:
                response=await transport.send_message(chat_id=chat,text=s['text'],entities=entities,reply_markup=markup)
            messages=response if isinstance(response,list) else [response]
            ids=[m.message_id for m in messages if type(getattr(m,'message_id',None)) is int and m.message_id>0 and getattr(getattr(m,'chat',None),'id',None)==chat]
            if len(messages)!=(len(s['media']) if s['stage']=='album' else 1) or len(ids)!=len(messages) or len(set(ids))!=len(ids):
                await _finish(queue,campaign,chat,s['stage'],fence,'unknown',ids,'INCOMPLETE_RESPONSE')
                await _stop_pending(queue.pool,campaign,chat,'stopped','PREVIOUS_STAGE_UNKNOWN');await complete('unknown');return True
        except TelegramRetryAfter as e:
            valid=await _finish(queue,campaign,chat,s['stage'],fence,'pending',error='RETRY_AFTER')
            if valid:
                await complete('pending',retry_after=max(1,e.retry_after))
                async with queue.pool.acquire() as conn:d=await conn.fetchrow('SELECT status,safe_error FROM telegram_broadcast_deliveries WHERE broadcast_id=$1 AND chat_id=$2',campaign,chat)
                if d['status']!='pending':await _stop_pending(queue.pool,campaign,chat,'error' if d['status']=='error' else 'stopped',d['safe_error'] or 'CAMPAIGN_STOPPED')
            return True
        except (TelegramBadRequest,TelegramForbiddenError,TelegramNotFound,TelegramUnauthorizedError) as e:
            await _finish(queue,campaign,chat,s['stage'],fence,'error',error=type(e).__name__)
            await _stop_pending(queue.pool,campaign,chat,'stopped','PREVIOUS_STAGE_ERROR')
            await complete('unavailable' if isinstance(e,(TelegramForbiddenError,TelegramNotFound)) else 'error');return True
        except asyncio.CancelledError:
            await _finish(queue,campaign,chat,s['stage'],fence,'unknown',error='CANCELLED_AFTER_DISPATCH')
            await _stop_pending(queue.pool,campaign,chat,'stopped','PREVIOUS_STAGE_UNKNOWN');await complete('unknown');raise
        except Exception as e:
            await _finish(queue,campaign,chat,s['stage'],fence,'unknown',error=type(e).__name__)
            await _stop_pending(queue.pool,campaign,chat,'stopped','PREVIOUS_STAGE_UNKNOWN');await complete('unknown');return True
        if not await _finish(queue,campaign,chat,s['stage'],fence,'sent',ids):return True
        last_id=ids[-1]
    await complete('sent',message_id=last_id)
    return True


async def run_isolated(pool,cfg,queue_id):
    async with pool.acquire() as conn:
        if await delivery_plan(conn,queue_id) is None:raise ValueError('BROADCAST_NOT_FOUND')
    queue=Broadcasts(pool,test_transport=True,cfg=cfg);transport=IsolatedBroadcastTransport(record_calls=False)
    for _ in range(50):
        claim=await queue.claim(uid(queue_id))
        if claim is None:break
        row,chat=claim
        if await queue.dispatch(row['id'],chat,row['_claim_token']):await deliver_claim(queue,transport,row,chat)
