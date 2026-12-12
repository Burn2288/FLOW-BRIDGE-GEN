"""Disposable PostgreSQL and fake send_message only; never actual Telegram."""
from types import SimpleNamespace
from uuid import uuid4

from aiogram.exceptions import TelegramNetworkError, TelegramRetryAfter
from aiogram.methods import SendMessage

from elevenbot.broadcasts import Broadcasts, BroadcastWorker


class FakeBot:
    def __init__(self,error=None):
        self.calls=[]
        self.error=error

    async def send_message(self,chat,text,**kwargs):
        self.calls.append((chat,text))
        if self.error:
            raise self.error
        return SimpleNamespace(message_id=len(self.calls))


async def campaign(env, *, test=True):
    pool,_,svc,_=env
    user=await svc.identity(101)
    await svc.accept(user)
    queue=Broadcasts(pool,test_transport=test)
    await queue.observe_private(101)
    id=uuid4()
    await pool.execute("""INSERT INTO telegram_broadcasts(id,owner_chat,state,awaiting_post,body,r109_test_only,expected_count)
        VALUES($1,$3,$4,false,'synthetic text only',$2,1)""",id,test,
        0 if test else 100,'r109_queued' if test else 'running')
    await pool.execute('INSERT INTO telegram_broadcast_deliveries(broadcast_id,chat_id) VALUES($1,101)',id)
    return queue,id,user


def worker(queue,bot):
    return BroadcastWorker(queue,bot,lambda rows:rows)


async def test_real_worker_cannot_claim_or_recover_test_campaign_and_withdrawal_denies(env):
    pool,*_=env
    queue,id,_=await campaign(env)
    normal=Broadcasts(pool)
    assert await normal.claim() is None
    await pool.execute('UPDATE telegram_broadcasts SET report_id=77 WHERE id=$1',id)
    assert await normal.next_report() is None
    claim=await queue.claim()
    await normal.recover()
    assert await pool.fetchval('SELECT status FROM telegram_broadcast_deliveries WHERE broadcast_id=$1',id)=='claimed'
    # Consent changed after root materialized its preview recipients.
    await pool.execute("UPDATE identities SET accepted_at=NULL WHERE platform='telegram' AND external_id=101")
    bot=FakeBot()
    await worker(queue,bot).deliver(claim)
    assert bot.calls==[]
    assert await queue.counts(id)=={'opted_out':1}
    legacy,legacy_id,_=await campaign(env,test=False)
    assert await queue.claim() is None  # Test queue cannot claim legacy rows either.
    assert (await legacy.claim())[0]['id']==legacy_id


async def test_claim_fence_recovery_and_accepted_delivery_is_not_resent(env):
    pool,*_=env
    queue,id,_=await campaign(env)
    first=await queue.claim()
    assert await Broadcasts(pool,test_transport=True).claim() is None
    await pool.execute("UPDATE telegram_broadcast_deliveries SET lease_until=now()-interval '1 second' WHERE broadcast_id=$1",id)
    await queue.recover()  # Claimed, never dispatched: safe to reclaim.
    second=await queue.claim()
    assert first[0]['_claim_token']!=second[0]['_claim_token']
    bot=FakeBot()
    await worker(queue,bot).deliver(first)
    assert bot.calls==[]
    await worker(queue,bot).deliver(second)
    assert len(bot.calls)==1
    assert not await queue.complete(id,101,'sent',999,claim_token=first[0]['_claim_token'])
    restarted=Broadcasts(pool,test_transport=True)
    await restarted.recover()
    assert await restarted.claim() is None
    assert await queue.counts(id)=={'sent':1}
    row=await pool.fetchrow('SELECT attempt,message_id FROM telegram_broadcast_deliveries WHERE broadcast_id=$1',id)
    assert tuple(row)==(1,1)


async def test_delivery_opt_out_and_current_admission_before_send(env):
    from elevenbot.admission_store import set_policy, mutate_pilot
    pool,_,_,owner=env
    queue,id,_=await campaign(env)
    claim=await queue.claim()
    await pool.execute("UPDATE telegram_broadcast_deliveries SET status='opted_out' WHERE broadcast_id=$1",id)
    bot=FakeBot()
    await worker(queue,bot).deliver(claim)
    assert bot.calls==[] and await queue.counts(id)=={'opted_out':1}
    queue,id,_=await campaign(env)
    claim=await queue.claim()
    await pool.execute("UPDATE identities SET broadcast_opt_out=true WHERE platform='telegram' AND external_id=101")
    await worker(queue,bot).deliver(claim)
    assert bot.calls==[] and await queue.counts(id)=={'opted_out':1}
    assert await pool.fetchval('SELECT safe_error FROM telegram_broadcast_deliveries WHERE broadcast_id=$1',id)=='BROADCAST_OPT_OUT'
    await pool.execute("UPDATE identities SET broadcast_opt_out=false WHERE platform='telegram' AND external_id=101")
    queue,id,_=await campaign(env)
    claim=await queue.claim()
    async with pool.acquire() as conn:
        await set_policy(conn,actor=owner,mode='private',expected_revision=0,
                         operation_id=uuid4(),reason='synthetic private policy')
        await mutate_pilot(conn,actor=owner,telegram_id=101,enabled=False,expected_revision=1,
                           operation_id=uuid4(),reason='synthetic admission withdrawal')
    await worker(queue,bot).deliver(claim)
    assert bot.calls==[] and await queue.counts(id)=={'suppressed':1}


async def test_retry_after_is_bounded_by_attempts_and_original_deadline(env):
    pool,*_=env
    queue,id,_=await campaign(env)
    bot=FakeBot(TelegramRetryAfter(SendMessage(chat_id=101,text='fixture'),'not accepted',1))
    for attempt in range(4):
        claim=await queue.claim()
        assert claim is not None
        await worker(queue,bot).deliver(claim)
        await pool.execute("UPDATE telegram_broadcast_deliveries SET retry_at=now()-interval '1 second' WHERE broadcast_id=$1",id)
    assert len(bot.calls)==4  # Initial + at most3 retries, not four retries.
    assert await queue.claim() is None
    assert await queue.counts(id)=={'error':1}
    assert await pool.fetchval('SELECT safe_error FROM telegram_broadcast_deliveries WHERE broadcast_id=$1',id)=='RETRY_BUDGET_EXHAUSTED'
    queue,second,_=await campaign(env)
    await pool.execute("UPDATE telegram_broadcast_deliveries SET retry_deadline=now()+interval '10 seconds' WHERE broadcast_id=$1",second)
    bot=FakeBot(TelegramRetryAfter(SendMessage(chat_id=101,text='fixture'),'not accepted',60))
    await worker(queue,bot).deliver(await queue.claim())
    assert await queue.counts(second)=={'error':1}
    assert await queue.claim() is None


async def test_stop_prevents_dispatch_and_expired_sending_is_unknown_without_replay(env):
    pool,*_=env
    queue,id,_=await campaign(env)
    claim=await queue.claim()
    # Root's ADMIN stop endpoint owns this update; owner0 is never a Telegram actor.
    async with pool.acquire() as conn, conn.transaction():
        await conn.execute("SELECT id FROM telegram_broadcasts WHERE id=$1 FOR UPDATE",id)
        await conn.execute("UPDATE telegram_broadcasts SET state='stopped' WHERE id=$1",id)
        await conn.execute("UPDATE telegram_broadcast_deliveries SET status='stopped' WHERE broadcast_id=$1 AND status IN ('pending','claimed')",id)
    bot=FakeBot()
    await worker(queue,bot).deliver(claim)
    assert bot.calls==[] and await queue.counts(id)=={'stopped':1}
    queue,id,_=await campaign(env)
    claim=await queue.claim()
    assert await queue.dispatch(id,101,claim[0]['_claim_token'])
    await pool.execute("UPDATE telegram_broadcasts SET state='stopped' WHERE id=$1",id)
    # RetryAfter arriving after ADMIN stop cannot resurrect a test campaign.
    assert await queue.complete(id,101,'pending',retry_after=1,claim_token=claim[0]['_claim_token'])
    assert await queue.counts(id)=={'stopped':1}
    assert await queue.claim() is None
    queue,id,_=await campaign(env)
    claim=await queue.claim()
    assert await queue.dispatch(id,101,claim[0]['_claim_token'])
    await pool.execute("UPDATE telegram_broadcast_deliveries SET lease_until=now()-interval '1 second' WHERE broadcast_id=$1",id)
    await queue.recover()
    assert not await queue.complete(id,101,'sent',123,claim_token=claim[0]['_claim_token'])
    assert await queue.counts(id)=={'unknown':1}
    assert await queue.claim() is None
    queue,id,_=await campaign(env)
    bot=FakeBot(TelegramNetworkError(SendMessage(chat_id=101,text='fixture'),'connection reset'))
    await worker(queue,bot).deliver(await queue.claim())
    assert len(bot.calls)==1 and await queue.counts(id)=={'unknown':1}
    assert await queue.claim() is None


async def test_root_campaign_shape_is_invisible_to_rollback_worker_and_fake_finishes(env):
    pool,*_=env
    queue,id,_=await campaign(env)
    row=await pool.fetchrow('SELECT owner_chat,state,r109_test_only,expected_count FROM telegram_broadcasts WHERE id=$1',id)
    assert tuple(row)==(0,'r109_queued',True,1)
    # Old worker at rollback e321 selects only running, with no flag awareness.
    assert await pool.fetchval("SELECT count(*) FROM telegram_broadcasts WHERE state='running'")==0
    assert await Broadcasts(pool).claim() is None
    bot=FakeBot()
    claim=await queue.claim()
    assert claim[0]['state']=='r109_queued'
    await worker(queue,bot).deliver(claim)
    assert bot.calls==[(101,'synthetic text only')]
    assert await queue.counts(id)=={'sent':1}
    assert await pool.fetchval('SELECT state FROM telegram_broadcasts WHERE id=$1',id)=='done'
