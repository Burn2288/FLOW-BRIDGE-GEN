import asyncio,uuid,json,time,subprocess
from datetime import datetime,timezone
from .task_wallet import settle_task_tokens
from .core import Service
from .providers import UnknownOutcome,DefinitiveFailure
from .storage import Storage
from .interaction import provider_request_id, trace_interaction

class Worker:
    def __init__(self,pool,cfg,provider,sender=None):
        self.pool,self.cfg,self.provider,self.sender=pool,cfg,provider,sender
        self.svc=Service(pool,cfg)
        self.storage = Storage(cfg.storage) if provider is not None or sender is not None else None
        self.recovery_cursor = None
    async def claim(self):
        if not self.cfg.generation_enabled:return None
        async with self.pool.acquire() as c,c.transaction():
            await c.execute('SELECT pg_advisory_xact_lock(921182)')
            if await c.fetchval('SELECT halted FROM settings WHERE id=1'):return None
            n=await c.fetchval("SELECT count(*) FROM jobs WHERE status='dispatching'")
            if n>=self.cfg.concurrency:return None
            r=await c.fetchrow("SELECT j.*,q.text_content,q.voice,q.speed FROM jobs j JOIN quotes q ON q.id=j.quote_id WHERE j.status='queued' AND j.mode=$1 ORDER BY j.created_at FOR UPDATE OF j SKIP LOCKED LIMIT 1",self.cfg.wallet_mode)
            if not r:return None
            fence=uuid.uuid4()
            model_id=self.cfg.clodex_model if r['mode']=='live' else 'demo'
            await c.execute("UPDATE jobs SET status='dispatching',fence=$2,lease_until=now()+interval '180 seconds',model_id=$3 WHERE id=$1",r['id'],fence,model_id)
            return dict(r)|{'fence':fence}
    async def uncertain(self,j,fence,code,*,error_type=None):
        async with self.pool.acquire() as c, c.transaction():
            row=await c.fetchrow(
                "UPDATE jobs SET status='uncertain',error_code=$3,lease_until=NULL "
                "WHERE id=$1 AND fence=$2 AND status='dispatching' "
                "RETURNING id,user_id,mode,model_id",
                j,fence,code,
            )
            if row is None:
                return False
            from . import r123_notifications as r123
            payload = {
                'job_id': str(row['id']),
                'model_id': row['model_id'] if row['model_id'] is not None else (self.cfg.clodex_model if row['mode'] == 'live' else 'demo'),
                'error_code': code,
            }
            if error_type:
                payload['error_type'] = error_type
            await r123.try_record_domain_event(
                c,
                event_type='generation.uncertain',
                kind='audio',
                aggregate_type='job',
                aggregate_id=str(row['id']),
                source_key=f"worker-job:{row['id']}:uncertain",
                user_id=row['user_id'],
                raw_payload=payload,
            )
            return True
    async def run_one(self,fault=None):
        r=await self.claim()
        if not r:return False
        j,f=r['id'],r['fence']
        request_id=str(j)
        trace_interaction(request_id,'worker_started',operation='audio.speech',
                          model=self.cfg.clodex_model if r['mode']=='live' else 'demo',mode=r['mode'])
        stage='provider'
        if fault=='before_http':return True  # simulate process death, recover after lease
        try:
            token=provider_request_id.set(request_id)
            try:
                async with asyncio.timeout(150):
                    data=await self.provider.synthesize(r['text_content'],r['voice'],float(r['speed']))
            finally:
                provider_request_id.reset(token)
            trace_interaction(request_id,'audio_received',bytes=len(data))
            stage='provider_metadata'
            metadata=getattr(self.provider,'metadata',{})
            async with self.pool.acquire() as c:
                await c.execute("UPDATE jobs SET provider_request_id=$3,provider_usage_characters=$4 WHERE id=$1 AND fence=$2 AND status='dispatching'",j,f,metadata.get('request_id'),metadata.get('usage_characters'))
                if metadata.get('usage_characters') is not None and metadata['usage_characters']>len(r['text_content']):
                    await c.execute('UPDATE settings SET halted=true WHERE id=1')
            if fault in ('after_http','after_response'):return True
            stage='storage'
            artifact=await asyncio.to_thread(self.storage.save,j,f,data)
            trace_interaction(request_id,'audio_saved')
            if fault in ('after_file','before_commit'):return True
            stage='settlement'
            ok=await self.svc.settle(j,'capture',f,artifact)
            trace_interaction(request_id,'work_completed' if ok else 'work_uncertain')
            if not ok:await self.uncertain(j,f,'STALE_EXECUTOR')
            if fault=='after_commit':return True
        except DefinitiveFailure as error:
            trace_interaction(request_id,'generation_failed',failed_at=stage,error_type=type(error).__name__)
            await self.svc.settle(j,'release',f,event_payload={'error_type': type(error).__name__})
        except (UnknownOutcome,ValueError,TimeoutError,OSError,subprocess.SubprocessError) as error:
            trace_interaction(request_id,'work_uncertain',failed_at=stage,error_type=type(error).__name__)
            await self.uncertain(j,f,'RESULT_UNKNOWN',error_type=type(error).__name__)
            if self.cfg.mode=='clodex':
                async with self.pool.acquire() as c:await c.execute('UPDATE settings SET halted=true WHERE id=1')
        except Exception as error:
            trace_interaction(request_id,'worker_failed',failed_at=stage,error_type=type(error).__name__)
            raise
        # DB failures propagate to supervisor; persisted dispatching is never requeued.
        return True
    async def recover(self):
        async with self.pool.acquire() as c, c.transaction():
            rows=await c.fetch(
                "UPDATE jobs SET status='uncertain',error_code='LEASE_EXPIRED',lease_until=NULL "
                "WHERE status='dispatching' AND lease_until<now() "
                "RETURNING id,user_id,mode,model_id"
            )
            from . import r123_notifications as r123
            for row in rows:
                await r123.try_record_domain_event(
                    c,
                    event_type='generation.uncertain',
                    kind='audio',
                    aggregate_type='job',
                    aggregate_id=str(row['id']),
                    source_key=f"worker-job:{row['id']}:uncertain",
                    user_id=row['user_id'],
                    raw_payload={
                        'job_id': str(row['id']),
                        'model_id': row['model_id'] if row['model_id'] is not None else (self.cfg.clodex_model if row['mode'] == 'live' else 'demo'),
                        'error_code': 'LEASE_EXPIRED',
                    },
                )
            await c.execute("UPDATE deliveries SET status='uncertain',lease_until=NULL WHERE status='sending' AND lease_until<now()")
        try:
            from . import r123_notifications as r123
            await r123.recover_expired_leases(self.pool)
        except Exception as exc:
            if type(exc).__name__ not in ('UndefinedTableError', 'UndefinedColumnError'):
                raise
    async def reconcile_saved(self):
        # A valid private artifact with the exact persisted job/fence is evidence of a
        # completed response. Never call provider during reconciliation.
        async with self.pool.acquire() as c:
            rows=await c.fetch(
                "SELECT id,fence FROM jobs WHERE status='uncertain' AND fence IS NOT NULL "
                "AND ($1::uuid IS NULL OR id>$1) ORDER BY id LIMIT 100", self.recovery_cursor)
        self.recovery_cursor = rows[-1]['id'] if len(rows) == 100 else None
        for r in rows:
            key=f"{r['id']}_{r['fence']}.mp3"
            path=self.storage.path(key)
            if path.is_file():
                try:
                    data=await asyncio.to_thread(path.read_bytes)
                    artifact=await asyncio.to_thread(self.storage.save,r['id'],r['fence'],data)
                    await self.svc.settle(r['id'],'capture',storage=artifact)
                except (ValueError,OSError,subprocess.SubprocessError):
                    pass  # Keep uncertainty; never re-generate or discard evidence.

    async def delivery_one(self, *, telegram_delivery=None):
        if self.sender is None and telegram_delivery is None:
            return False
        async with self.pool.acquire() as c,c.transaction():
            r=await c.fetchrow("""SELECT d.*,j.user_id,f.storage_key,f.expires_at,f.deleted_at,i.external_id FROM deliveries d
                JOIN jobs j ON j.id=d.job_id JOIN files f ON f.job_id=j.id
                JOIN identities i ON i.user_id=j.user_id AND i.platform='telegram'
                WHERE d.status IN ('pending','retry') AND d.next_at<=now()
                    AND ($1::boolean = j.telegram_delivery)
                ORDER BY d.next_at FOR UPDATE OF d SKIP LOCKED LIMIT 1""", telegram_delivery is not None)
            if not r:return False
            if r['deleted_at'] or r['expires_at']<=datetime.now(timezone.utc) or r['attempts']>=8:
                await c.execute("UPDATE deliveries SET status='expired' WHERE job_id=$1",r['job_id']);return True
            f=uuid.uuid4()
            await c.execute("UPDATE deliveries SET status='sending',attempts=attempts+1,fence=$2,lease_until=now()+interval '180 seconds' WHERE job_id=$1",r['job_id'],f)
        try:
            async with asyncio.timeout(120):
                if telegram_delivery is None:
                    message_id=await self.sender.send_audio(r['external_id'],self.storage.path(r['storage_key']))
                else:
                    message_id=await telegram_delivery(r['user_id'],r['external_id'],r['job_id'])
        except Exception:
            # Do not log exception object: SDK exception can include URL token/private data.
            async with self.pool.acquire() as c:
                await c.execute("UPDATE deliveries SET status='uncertain',lease_until=NULL WHERE job_id=$1 AND fence=$2 AND status='sending'",r['job_id'],f)
        else:
            async with self.pool.acquire() as c:
                await c.execute("UPDATE deliveries SET status='sent',platform_message_id=$3,lease_until=NULL WHERE job_id=$1 AND fence=$2 AND status='sending'",r['job_id'],f,message_id)
        return True

    async def notification_one(self, *, telegram_sender=None):
        sender_fn = telegram_sender
        if sender_fn is None:
            bot = getattr(self.sender, 'bot', None)
            if bot is not None and hasattr(bot, 'send_message'):
                sender_fn = bot.send_message
            elif hasattr(self.sender, 'send_message'):
                sender_fn = self.sender.send_message
        if sender_fn is None:
            return False
        from . import r123_notifications as r123

        async def _dispatch_outbox(row):
            text = r123.render_outbox_message(row)
            kwargs = {}
            if row.get('target_thread_id') is not None:
                kwargs['message_thread_id'] = int(row['target_thread_id'])
            sent = await sender_fn(int(row['target_chat_id']), text, **kwargs)
            msg_id = sent if type(sent) is int else getattr(sent, 'message_id', None)
            return {'outcome': 'sent', 'message_ids': [int(msg_id)] if msg_id is not None else []}

        try:
            res = await r123.process_one_delivery(self.pool, _dispatch_outbox)
            return res is not None
        except Exception as exc:
            if type(exc).__name__ in ('UndefinedTableError', 'UndefinedColumnError'):
                return False
            raise
    async def cleanup(self):
        async with self.pool.acquire() as c,c.transaction():
            # Serialize deletion against explicit redelivery/claim using delivery row locks.
            rows=await c.fetch("SELECT f.* FROM files f JOIN deliveries d USING(job_id) WHERE f.expires_at<now() AND f.deleted_at IS NULL AND d.status<>'sending' FOR UPDATE OF f,d SKIP LOCKED")
            for r in rows:
                self.storage.path(r['storage_key']).unlink(missing_ok=True)
                await c.execute('UPDATE files SET deleted_at=now() WHERE job_id=$1',r['job_id'])
                await c.execute("UPDATE deliveries SET status='expired' WHERE job_id=$1",r['job_id'])
            await c.execute("UPDATE quotes SET text_content=NULL WHERE created_at<now()-interval '7 days' AND id NOT IN (SELECT quote_id FROM jobs)")
            known={r['storage_key'] for r in await c.fetch('SELECT storage_key FROM files')}
            active={str(r['id']) for r in await c.fetch("SELECT id FROM jobs WHERE status IN ('dispatching','uncertain')")}
            for path in self.storage.root.iterdir():
                if path.is_symlink() or not path.is_file():continue
                if path.name in known or path.name.split('_')[0] in active:continue
                if time.time()-path.stat().st_mtime>7*86400:path.unlink(missing_ok=True)
            await c.execute("UPDATE conversations SET aggregate_context=NULL,text_content=NULL,step='home' WHERE updated_at<now()-interval '1 day'")
            await c.execute("UPDATE image_works SET image=NULL WHERE expires_at<=now() AND image IS NOT NULL")
            await c.execute("UPDATE task_speech_works SET audio=NULL WHERE expires_at<=now() AND audio IS NOT NULL")
            await c.execute("DELETE FROM task_chat_works WHERE expires_at<=now()")
            await settle_task_tokens(c)
            await c.execute("DELETE FROM anymodel_image_jobs WHERE expires_at<=now()")
            await c.execute("UPDATE video_jobs SET video=NULL WHERE expires_at<=now() AND video IS NOT NULL")
            await c.execute("DELETE FROM video_jobs WHERE status='quoted' AND quote_expires_at<=now()")
            await c.execute("DELETE FROM rate_limits WHERE minute<now()-interval '1 day'")
            await c.execute("DELETE FROM inbox WHERE done AND error_code IS NULL AND created_at<now()-interval '1 day'")
    async def _poll_work(self, operation):
        while True:
            await operation()
            await asyncio.sleep(1)

    async def _maintenance(self):
        last_cleanup = time.monotonic()
        while True:
            async with self.pool.acquire() as c:
                await c.execute("INSERT INTO heartbeat VALUES('worker',now()) ON CONFLICT(component) DO UPDATE SET seen_at=now()")
            await asyncio.sleep(15)
            await self.recover()
            await self.reconcile_saved()
            await self.svc.reconcile()
            if time.monotonic() - last_cleanup >= 300:
                await self.cleanup()
                last_cleanup = time.monotonic()

    async def loop(self):
        await self.recover()
        await self.reconcile_saved()
        await self.svc.reconcile()
        await self.cleanup()
        async with asyncio.TaskGroup() as tasks:
            tasks.create_task(self._poll_work(self.run_one))
            if self.sender:
                tasks.create_task(self._poll_work(self.delivery_one))
                tasks.create_task(self._poll_work(self.notification_one))
            tasks.create_task(self._maintenance())
