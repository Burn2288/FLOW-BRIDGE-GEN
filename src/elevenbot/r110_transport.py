"""Bounded isolated sendPoll adapter over the existing R109 queue only."""
from types import SimpleNamespace
from uuid import UUID,uuid4
from .broadcasts import Broadcasts,BroadcastWorker


class IsolatedPollTransport:
    """No token, network client or Telegram factory; synthetic response only."""
    async def send_poll(self,chat_id,question,options,**parameters):
        return SimpleNamespace(chat=SimpleNamespace(id=chat_id),message_id=uuid4().int%(2**31-1)+1,
            poll=SimpleNamespace(id='fixture-'+str(uuid4()),question=question,
            options=[SimpleNamespace(text=o.text) for o in options],is_anonymous=False,
            type='regular',allows_multiple_answers=parameters['allows_multiple_answers']))


async def send_claim(queue,bot,row,chat):
    from .r110_polls import delivery_spec,record_sent_poll
    from aiogram.types import InputPollOption
    async with queue.pool.acquire() as conn:
        spec=await delivery_spec(conn,row['id'])
    if spec is None:return None
    if not queue.test_transport or not isinstance(bot,IsolatedPollTransport):
        # Enabling real delivery requires a separately approved allowlist; no
        # runtime configuration or caller payload can enable it in this slice.
        raise ValueError('REAL_POLL_DELIVERY_NOT_AUTHORIZED')
    message=await bot.send_poll(chat_id=chat,question=spec['question'],
        options=[InputPollOption(text=t) for t in spec['options']],is_anonymous=False,
        type='regular',allows_multiple_answers=spec['allows_multiple_answers'])
    async with queue.pool.acquire() as conn,conn.transaction():
        await record_sent_poll(conn,row['id'],chat,message,row['_claim_token'],isolated=True)
    return message


async def run_isolated(pool,cfg,queue_id):
    """Process at most50 recipients of this poll, never another campaign."""
    queue=Broadcasts(pool,test_transport=True,cfg=cfg)
    worker=BroadcastWorker(queue,IsolatedPollTransport(),lambda rows:rows)
    for _ in range(50):
        claim=await queue.claim(UUID(str(queue_id)))
        if claim is None:break
        await worker.deliver(claim)
