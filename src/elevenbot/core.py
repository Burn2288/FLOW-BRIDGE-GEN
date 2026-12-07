"""Application services. No messenger SDK imports. All money is ledger-driven."""
import asyncio
import uuid
from decimal import Decimal
from datetime import datetime, timezone

class Rejected(Exception):
    pass

class ConsentRequired(Rejected):
    pass

def uid(value):
    try: return uuid.UUID(str(value))
    except (ValueError,TypeError,AttributeError): raise Rejected('Кнопка устарела. Откройте меню.') from None

class Service:
    def __init__(self,pool,config): self.pool,self.cfg=pool,config

    async def library_page(self,user,kind,cursor=None,limit=5):
        from .r106_library import library_page
        return await library_page(self,user,kind,cursor,limit)

    async def library_work(self,user,kind,ident):
        from .r106_library import library_work
        return await library_work(self,user,kind,ident)

    async def library_repeat(self,user,kind,ident):
        from .r106_library import library_repeat
        return await library_repeat(self,user,kind,ident)

    async def library_media(self,user,kind,ident):
        from .r106_library import library_media
        return await library_media(self,user,kind,ident)

    async def welcome_message(self,chat):
        return await self.pool.fetchval(
            "SELECT welcome_message_id FROM identities WHERE platform='telegram' AND external_id=$1",chat,
        )

    async def save_welcome_message(self,chat,message_id):
        await self.pool.execute(
            "UPDATE identities SET welcome_message_id=$2 WHERE platform='telegram' AND external_id=$1",chat,message_id,
        )

    async def identity(self,external,platform='telegram',*,referral_code=None,connection=None):
        from .admission import is_admitted
        async def materialize(c):
            existing=await c.fetchval('SELECT user_id FROM identities WHERE platform=$1 AND external_id=$2',platform,external)
            if existing is not None:
                if not await is_admitted(c,self.cfg,external,platform):
                    raise Rejected('Доступ к закрытому пилоту ограничен.')
                return existing
            await c.execute('SELECT r1_lock_identity()')
            if not await is_admitted(c,self.cfg,external,platform):
                raise Rejected('Доступ к закрытому пилоту ограничен.')
            await c.execute('SELECT pg_advisory_xact_lock(hashtextextended($1,0))',f'{platform}:{external}')
            u=await c.fetchval('SELECT user_id FROM identities WHERE platform=$1 AND external_id=$2',platform,external)
            if not u:
                u=uuid.uuid4()
                await c.execute('INSERT INTO users(id) VALUES($1)',u)
                await c.execute('INSERT INTO identities(platform,external_id,user_id) VALUES($1,$2,$3)',platform,external,u)
                await c.executemany('INSERT INTO wallets(user_id,mode) VALUES($1,$2)',[(u,'demo'),(u,'live')])
                await c.execute('INSERT INTO conversations(user_id) VALUES($1)',u)
                from .referrals import attribute_new_user
                await attribute_new_user(c,u,referral_code)
            if platform=='telegram':
                await c.execute('SELECT r1_materialize_admin($1,$2)',external,u)
            return u

        if connection is not None:
            if not connection.is_in_transaction():
                raise ValueError('identity transaction required')
            return await materialize(connection)
        async with self.pool.acquire() as c,c.transaction():
            return await materialize(c)

    async def referral_info(self,u):
        from .referrals import own_info
        return await own_info(self,u)

    async def authorize(self,c,u,terms=True):
        from .admission import is_admitted
        external = await c.fetchval("SELECT external_id FROM identities WHERE user_id=$1 AND platform='telegram'", u)
        if not await is_admitted(c,self.cfg,external):
            raise Rejected('Доступ к закрытому пилоту ограничен.')
        r=await c.fetchrow('SELECT * FROM users WHERE id=$1',u)
        if not r or r['blocked']: raise Rejected('Доступ временно ограничен. Обратитесь в поддержку.')
        if terms and not await self.has_current_consent(c,u):
            raise ConsentRequired('Сначала примите условия через /start.')

    def get_consent_documents(self):
        # Package bootstrap/demo compatibility only; runtime clients use DB below.
        from .consent import documents
        return documents()

    async def consent_documents(self, connection=None):
        from .r121_legal import bundle
        if connection is not None:
            return await bundle(connection)
        async with self.pool.acquire() as conn:
            return await bundle(conn)

    async def has_current_consent(self,c,u):
        from .consent import is_current
        return await is_current(c,u)

    async def accept(self,u,presented_version=None,*,connection=None,channel='bot'):
        if connection is None:
            async with self.pool.acquire() as c,c.transaction():
                await self._store_consent(c,u,presented_version,channel)
            return
        if not connection.is_in_transaction():
            raise RuntimeError('Consent must be saved in a transaction')
        await self._store_consent(connection,u,presented_version,channel)

    async def _store_consent(self,connection,u,presented_version,channel):
        from . import r121_legal as legal
        await self.authorize(connection,u,False)
        shown = await legal.bundle(connection)
        # Legacy internal callers may accept only the unmodified bootstrap pair.
        # New clients carry exact versions/hashes or the exact pair fingerprint.
        if not isinstance(presented_version,list):
            package = await connection.fetchval("SELECT bool_and(v.source_kind='package_import') FROM legal_document_heads h JOIN legal_document_versions v ON v.id=h.published_id")
            if presented_version != shown['version'] and not (package and presented_version in (None,'1')):
                raise ConsentRequired('Условия изменились. Откройте их заново.')
            presented_version = shown['documents']
        try:
            await legal.accept(connection,u,presented_version,channel,uuid.uuid4())
        except legal.LegalError as error:
            raise ConsentRequired('Условия изменились. Откройте их заново.') from error
        await self.project_consent(connection,u)

    async def project_consent(self,connection,u):
        from .r121_legal import bundle,is_current
        if not await is_current(connection,u):return
        shown=await bundle(connection)
        package=await connection.fetchval("SELECT bool_and(v.source_kind='package_import') FROM legal_document_heads h JOIN legal_document_versions v ON v.id=h.published_id")
        await connection.execute('UPDATE identities SET terms_version=$2,accepted_at=(SELECT recorded_at FROM legal_consent_events WHERE user_id=$1 ORDER BY id DESC LIMIT 1) WHERE user_id=$1',u,'1' if package else shown['version'])
        if self.cfg.balance_wallet_mode=='demo':
            await self.movement(connection,u,'demo',f'demo:{u}','demo_grant',10000,0)

    async def rate(self,u,*,navigation=False):
        column,limit=('navigation_n',60) if navigation else ('n',10)
        async with self.pool.acquire() as c:
            n=await c.fetchval(
                f"INSERT INTO rate_limits(user_id,minute,n,navigation_n) "
                f"VALUES($1,date_trunc('minute',now()),$2,$3) "
                f"ON CONFLICT(user_id,minute) DO UPDATE SET {column}=rate_limits.{column}+1 RETURNING {column}",
                u,int(not navigation),int(navigation),
            )
            if n>limit: raise Rejected('Слишком много действий. Подождите минуту.')

    async def movement(self,c,u,mode,key,kind,da,dr,job=None,payment=None):
        return await c.fetchval('INSERT INTO ledger(id,user_id,mode,event_key,kind,da,dr,job_id,payment_id) VALUES($1,$2,$3,$4,$5,$6,$7,$8,$9) ON CONFLICT(event_key) DO NOTHING RETURNING id',uuid.uuid4(),u,mode,key,kind,da,dr,job,payment)

    async def conversation(self,u,step=None,text=None,voice=None,speed=None):
        async with self.pool.acquire() as c:
            await self.authorize(c,u)
            if step is not None:
                await c.execute('UPDATE conversations SET step=$2,text_content=$3,voice=$4,speed=$5,aggregate_context=NULL,updated_at=now() WHERE user_id=$1',u,step,text,voice,Decimal(str(speed or 1.0)))
            return await c.fetchrow('SELECT * FROM conversations WHERE user_id=$1',u)

    async def aggregate_context(self,u,value=None):
        import json
        async with self.pool.acquire() as c:
            await self.authorize(c,u)
            if value is not None:
                await c.execute("UPDATE conversations SET step='aggregate',aggregate_context=$2::jsonb,updated_at=now() WHERE user_id=$1",u,json.dumps(value))
            raw=await c.fetchval('SELECT aggregate_context FROM conversations WHERE user_id=$1',u)
            return json.loads(raw) if raw else None

    async def reserve_interaction(self,u,update_id,*,operation,model_id):
        async with self.pool.acquire() as c,c.transaction():
            await self.authorize(c,u)
            unlimited=operation=='images.generate' and model_id=='nano-banana-2'
            return await self.reserve_interaction_on(c,u,update_id,unlimited=unlimited)

    async def reserve_interaction_on(self,c,u,update_id,*,unlimited):
        from .financial_review import require_economic_admission
        await require_economic_admission(c,u)
        await c.execute('SELECT pg_advisory_xact_lock(921186)')
        if await c.fetchval('SELECT halted FROM settings WHERE id=1 FOR SHARE'):
            raise Rejected('Запуск временно остановлен.')
        if not unlimited and (
            await c.fetchval('SELECT count(*) FROM interaction_attempts WHERE NOT unlimited')>=self.cfg.interaction_limit
        ):
            raise Rejected('Лимит запросов пилота исчерпан.')
        return bool(await c.fetchval(
            'INSERT INTO interaction_attempts(update_id,user_id,unlimited) VALUES($1,$2,$3) ON CONFLICT DO NOTHING RETURNING update_id',
            update_id,u,unlimited,
        ))

    async def grant_speech_pilot_credit(self,external,amount):
        if (
            not self.cfg.speech_pilot or self.cfg.mode!='clodex'
            or not self.cfg.generation_enabled or self.cfg.access_mode!='private'
            or self.cfg.payments_enabled
            or not 1<=amount<=3000
        ):
            raise Rejected('Пилотные кредиты доступны только администратору в закрытом режиме без платежей.')
        user=await self.identity(external)
        async with self.pool.acquire() as c,c.transaction():
            from .admin_authority import current_capabilities
            if await current_capabilities(c,user) is None:
                raise Rejected('Действие доступно только администратору.')
            await self.authorize(c,user)
            return bool(await self.movement(c,user,'live',f'speech-pilot:{user}','pilot_grant',amount,0))

    async def quote(self,u,text,voice,speed=1.0):
        if not isinstance(text,str) or not 1<=len(text.strip())<=3000 or any(ord(x)<32 and x not in '\n\t\r' for x in text):
            raise Rejected('Отправьте текст длиной от 1 до 3000 символов.')
        if speed not in (.9,1.0,1.1): raise Rejected('Недоступная скорость.')
        from .providers import catalog
        if voice not in {v['id'] for v in catalog(self.cfg)}: raise Rejected('Этот голос недоступен.')
        q=uuid.uuid4();mode=self.cfg.wallet_mode
        price=max(1,len(text)*self.cfg.retail_per_char)
        cost=max(1,len(text)*(self.cfg.cost_per_char if mode=='live' else 1))
        async with self.pool.acquire() as c,c.transaction():
            await self.authorize(c,u)
            from .financial_review import require_economic_admission
            await require_economic_admission(c,u)
            await c.execute('INSERT INTO quotes(id,user_id,mode,text_content,voice,speed,price,cost_bound,tariff) VALUES($1,$2,$3,$4,$5,$6,$7,$8,$9)',q,u,mode,text,voice,Decimal(str(speed)),price,cost,'retail-v1')
        return q,price

    async def confirm(self,u,q,*,telegram_delivery=False):
        q=uid(q)
        async with self.pool.acquire() as c,c.transaction():
            await self.authorize(c,u)
            from .financial_review import require_economic_admission
            await require_economic_admission(c,u)
            await c.fetchrow('SELECT * FROM wallets WHERE user_id=$1 AND mode=$2 FOR UPDATE',u,self.cfg.wallet_mode)
            old=await c.fetchrow('SELECT * FROM jobs WHERE quote_id=$1 AND user_id=$2',q,u)
            if old:return old['id']
            r=await c.fetchrow('SELECT * FROM quotes WHERE id=$1 AND user_id=$2 AND expires_at>now()',q,u)
            if not r or r['mode']!=self.cfg.wallet_mode: raise Rejected('Предложение устарело. Создайте новое.')
            if not self.cfg.generation_enabled or self.cfg.wallet_mode!=self.cfg.balance_wallet_mode:
                raise Rejected('Генерация временно выключена.')
            # Serialize capacity checks with other submissions and Worker.claim.
            await c.execute('SELECT pg_advisory_xact_lock(921182)')
            if await c.fetchval("SELECT count(*) FROM jobs WHERE status='queued'") >= self.cfg.queue_max_pending:
                raise Rejected('Очередь заполнена. Попробуйте позже.')
            if await c.fetchval('SELECT halted FROM settings WHERE id=1 FOR SHARE'): raise Rejected('Сервис на проверке. Попробуйте позже.')
            if await c.fetchval("SELECT EXISTS(SELECT 1 FROM jobs WHERE user_id=$1 AND status IN ('queued','dispatching','uncertain'))",u): raise Rejected('Дождитесь завершения текущей работы.')
            if await c.fetchval('SELECT EXISTS(SELECT 1 FROM wallet_debts WHERE user_id=$1 AND mode=$2 AND amount>0) '
                                "OR EXISTS(SELECT 1 FROM topup_orders WHERE user_id=$1 AND mode=$2 AND state='review')",u,r['mode']):
                raise Rejected('Расходы ограничены до урегулирования платежа.')
            money=await c.fetchval('SELECT available FROM wallets WHERE user_id=$1 AND mode=$2',u,r['mode'])
            if money<r['price']: raise Rejected('Недостаточно токенов')
            day=datetime.now(timezone.utc).date()
            await c.execute('INSERT INTO budgets(day) VALUES($1) ON CONFLICT DO NOTHING',day)
            spent=await c.fetchval('SELECT used FROM budgets WHERE day=$1 FOR UPDATE',day)
            limit=self.cfg.budget if r['mode']=='live' else 1000000
            if limit is not None and spent+r['cost_bound']>limit: raise Rejected('Дневной лимит сервиса исчерпан. Попробуйте позже.')
            await c.execute('UPDATE budgets SET used=used+$2 WHERE day=$1',day,r['cost_bound'])
            j=uuid.uuid4()
            await c.execute("INSERT INTO jobs(id,user_id,quote_id,mode,price,cost_bound,budget_day,status) VALUES($1,$2,$3,$4,$5,$6,$7,'queued')",j,u,q,r['mode'],r['price'],r['cost_bound'],day)
            if telegram_delivery:
                await c.execute('UPDATE jobs SET telegram_delivery=true WHERE id=$1', j)
            await self.movement(c,u,r['mode'],f'reserve:{j}','reserve',-r['price'],r['price'],j)
            return j

    async def settle(self,j,kind,fence=None,storage=None,cancel=False,operator_release=False,*,event_payload=None):
        if kind not in ('capture','release') or (operator_release and kind!='release'):raise ValueError('Invalid settlement')
        async with self.pool.acquire() as c,c.transaction():
            owner=await c.fetchrow('SELECT user_id,mode FROM jobs WHERE id=$1',uid(j))
            if not owner: raise Rejected('Работа не найдена.')
            await c.fetchrow('SELECT * FROM wallets WHERE user_id=$1 AND mode=$2 FOR UPDATE',owner['user_id'],owner['mode'])
            r=await c.fetchrow('SELECT * FROM jobs WHERE id=$1 FOR UPDATE',uid(j))
            if not r: raise Rejected('Работа не найдена.')
            if operator_release and r['status']!='uncertain':raise Rejected('Job not uncertain')
            if r['settlement']: return r['settlement']==kind
            if fence is not None and (r['fence']!=fence or r['status']!='dispatching' or not r['lease_until'] or r['lease_until']<=datetime.now(timezone.utc)):
                return False
            if cancel and r['status']!='queued': raise Rejected('Эту работу уже нельзя отменить.')
            await self.movement(c,r['user_id'],r['mode'],f'settlement:{j}',kind,r['price'] if kind=='release' else 0,-r['price'],r['id'])
            if kind=='release' and r['status']!='uncertain':
                await c.execute('UPDATE budgets SET used=used-$2 WHERE day=$1',r['budget_day'],r['cost_bound'])
            if kind=='capture':
                if not storage: raise ValueError('Artifact required')
                await c.execute("INSERT INTO files VALUES($1,$2,$3,$4,now()+interval '7 days',NULL)",r['id'],storage['key'],storage['sha256'],storage['size'])
                await c.execute('INSERT INTO deliveries(job_id) VALUES($1)',r['id'])
            await c.execute('UPDATE jobs SET status=$2,settlement=$3,completed_at=now(),lease_until=NULL WHERE id=$1',r['id'],'succeeded' if kind=='capture' else ('cancelled' if cancel else 'failed'),kind)
            if operator_release:
                await c.execute("INSERT INTO audit_events(action,target) VALUES('operator_release_possibly_billed',$1)",r['id'])
            if not cancel:
                from . import r123_notifications as r123
                ev_type = 'generation.succeeded' if kind == 'capture' else 'generation.failed'
                ev_tag = 'succeeded' if kind == 'capture' else 'failed'
                model_val = r['model_id'] if ('model_id' in r and r['model_id'] is not None) else (self.cfg.clodex_model if r['mode'] == 'live' else 'demo')
                payload = {'job_id': str(r['id']), 'model_id': model_val}
                if isinstance(event_payload, dict):
                    payload.update(event_payload)
                await r123.try_record_domain_event(
                    c,
                    event_type=ev_type,
                    kind='audio',
                    aggregate_type='job',
                    aggregate_id=str(r['id']),
                    source_key=f"worker-job:{r['id']}:{ev_tag}",
                    user_id=r['user_id'],
                    raw_payload=payload,
                )
            return True

    async def cancel(self,u,j):
        await self.owned(u,j)
        return await self.settle(j,'release',cancel=True)

    async def owned(self,u,j):
        async with self.pool.acquire() as c:
            await self.authorize(c,u)
            r=await c.fetchrow('SELECT j.*,f.storage_key,f.expires_at,f.deleted_at,f.sha256 AS file_sha256,f.size AS file_size FROM jobs j LEFT JOIN files f ON f.job_id=j.id WHERE j.id=$1 AND j.user_id=$2',uid(j),u)
            if not r: raise Rejected('Работа не найдена.')
            return r

    async def history(self,u,offset=0,model_id=None,*,include_music=False,music_providers=None,include_pending_tasks=False):
        async with self.pool.acquire() as c:
            await self.authorize(c,u)
            rows = await c.fetch("""
                SELECT * FROM (
                    SELECT j.id::text AS id,j.status,j.price,j.created_at,'audio' AS kind,j.model_id,
                           (f.deleted_at IS NULL AND f.expires_at>now()) AS file_available
                    FROM jobs j LEFT JOIN files f ON f.job_id=j.id
                    WHERE j.user_id=$1 AND ($3::text IS NULL OR j.model_id=$3)
                    UNION ALL
                    SELECT w.id::text,'succeeded',(q.price->>'total')::numeric,w.created_at,'image',w.model_id,true
                    FROM image_works w LEFT JOIN task_price_quotes q
                         ON q.update_id=w.update_id AND q.user_id=w.user_id AND q.state='accepted'
                    WHERE w.user_id=$1 AND w.expires_at>now()
                    AND ($3::text IS NULL OR w.model_id=$3)
                    UNION ALL
                    SELECT 'image-job:' || j.update_id::text,
                           CASE j.status WHEN 'pending' THEN 'queued' WHEN 'submitting' THEN 'dispatching'
                                WHEN 'failed' THEN 'failed' ELSE 'uncertain' END,
                           NULL,a.created_at,'image',j.model_id,false
                    FROM anymodel_image_jobs j JOIN interaction_attempts a ON a.update_id=j.update_id AND a.user_id=j.user_id
                    WHERE $5::boolean AND j.user_id=$1 AND j.expires_at>now()
                    AND j.status IN ('submitting','pending','failed','unknown','ready','delivered')
                    AND ($3::text IS NULL OR j.model_id=$3)
                    AND NOT EXISTS (SELECT 1 FROM image_works w WHERE w.update_id=j.update_id AND w.user_id=j.user_id)
                    UNION ALL
                    SELECT id::text,'succeeded',NULL,created_at,'video',model_id,(video IS NOT NULL)
                    FROM video_jobs WHERE user_id=$1 AND status='succeeded' AND expires_at>now()
                    AND ($3::text IS NULL OR model_id=$3)
                    UNION ALL
                    SELECT id::text,CASE WHEN status IN ('submitting','polling') THEN 'dispatching' ELSE status END,
                           NULL,created_at,'video',model_id,false
                    FROM video_jobs WHERE user_id=$1 AND status IN ('submitting','polling','failed','uncertain')
                    AND ($3::text IS NULL OR model_id=$3)
                    UNION ALL
                    SELECT q.id::text,CASE d.state WHEN 'pending' THEN 'queued' WHEN 'dispatching' THEN 'dispatching'
                           WHEN 'interrupted' THEN 'failed' ELSE 'uncertain' END,
                           NULL,q.accepted_at,CASE WHEN q.operation='chat' THEN 'chat' ELSE 'audio' END,
                           q.model_id,false
                    FROM task_dispatch d JOIN task_price_quotes q ON q.id=d.quote_id
                    WHERE $5::boolean AND q.user_id=$1 AND q.operation IN ('chat','audio.speech') AND q.accepted_at IS NOT NULL
                    AND d.state IN ('pending','dispatching','interrupted','uncertain')
                    AND ($3::text IS NULL OR q.model_id=$3)
                    AND NOT EXISTS (SELECT 1 FROM task_chat_works w WHERE w.quote_id=q.id)
                    AND NOT EXISTS (SELECT 1 FROM task_speech_works w WHERE w.id=q.id AND w.audio IS NOT NULL)
                    UNION ALL
                    SELECT id::text,'succeeded',NULL,created_at,'audio',model_id,true
                    FROM task_speech_works WHERE user_id=$1 AND audio IS NOT NULL AND expires_at>now()
                    AND ($3::text IS NULL OR model_id=$3)
                    UNION ALL
                    SELECT q.id::text,'succeeded',NULL,w.created_at,'chat',q.model_id,true
                    FROM task_chat_works w JOIN task_price_quotes q ON q.id=w.quote_id
                    WHERE q.user_id=$1 AND w.expires_at>now() AND ($3::text IS NULL OR q.model_id=$3)
                    UNION ALL
                    SELECT m.id::text,
                           CASE WHEN m.mp3 IS NOT NULL AND m.status IN ('ready','delivering','delivered','delivery_unknown') THEN 'succeeded'
                                WHEN m.status='queued' THEN 'queued'
                                WHEN m.status IN ('submitting','polling') THEN 'dispatching'
                                WHEN m.status='failed' THEN 'failed' ELSE 'uncertain' END,
                           NULL,m.created_at,CASE m.provider WHEN 'clodex' THEN 'music' ELSE 'music:'||m.provider END,q.model_id,
                           (m.mp3 IS NOT NULL AND m.status IN ('ready','delivering','delivered','delivery_unknown'))
                    FROM clodex_music_jobs m JOIN task_price_quotes q ON q.id=m.id
                    WHERE m.provider=ANY($4::text[]) AND m.user_id=$1 AND m.expires_at>now()
                    AND ((m.mp3 IS NOT NULL AND m.status IN ('ready','delivering','delivered','delivery_unknown'))
                         OR (m.mp3 IS NULL AND m.status IN ('queued','submitting','polling','failed','unknown')))
                    AND ($3::text IS NULL OR q.model_id=$3)
                ) works ORDER BY created_at DESC,id DESC LIMIT 10 OFFSET $2
                """,u,max(0,offset),model_id,music_providers if music_providers is not None else ['clodex'] if include_music else [],include_pending_tasks)
            from .library import project_history
            result = [project_history(row) for row in rows]
            ids = [row['id'] for row in result if row['kind'] == 'image' and row['status'] == 'succeeded']
            prompts = await c.fetch(
                'SELECT id,prompt FROM image_works WHERE user_id=$1 AND id=ANY($2::uuid[]) AND expires_at>now()',
                u, ids) if ids else []
            by_id = {row['id']: row['prompt'] for row in prompts}
            for row in result:
                row['prompt'] = by_id.get(row['id'])
            return result

    async def save_image_work(self,u,update_id,model_id,prompt,result):
        async with self.pool.acquire() as c:
            return await self.save_image_work_on(c,u,update_id,model_id,prompt,result)

    async def save_image_work_on(self,c,u,update_id,model_id,prompt,result):
        await self.authorize(c,u)
        job=await c.fetchval("""
            INSERT INTO image_works(id,update_id,user_id,model_id,prompt,image,filename)
            VALUES($1,$2,$3,$4,$5,$6,$7) ON CONFLICT(update_id) DO NOTHING RETURNING id
            """,uuid.uuid4(),update_id,u,model_id,prompt,result.image,result.filename)
        return job or await c.fetchval(
            'SELECT id FROM image_works WHERE update_id=$1 AND user_id=$2',update_id,u
        )

    async def image_work(self,u,j):
        async with self.pool.acquire() as c:
            await self.authorize(c,u)
            row=await c.fetchrow("""
                SELECT w.prompt,w.image,w.filename,w.model_id,q.request,
                       q.price->>'total' AS price
                FROM image_works w LEFT JOIN task_price_quotes q
                  ON q.update_id=w.update_id AND q.user_id=w.user_id AND q.state='accepted'
                WHERE w.id=$1 AND w.user_id=$2 AND w.expires_at>now()
                """,uid(j),u)
            if not row:raise Rejected('Файл недоступен или срок хранения истёк.')
            return row

    async def video_work(self,u,j):
        async with self.pool.acquire() as c:
            await self.authorize(c,u)
            row=await c.fetchrow("""
                SELECT v.prompt,v.video,
                       CASE WHEN v.provider='demo' THEN 'demo-video.mp4'
                            WHEN v.provider='anymodel' THEN 'video.mp4' ELSE 'veo.mp4' END AS filename,
                       COALESCE(q.request->>'title',CASE WHEN v.provider='demo' THEN 'DEMO · Видео-студия (тест)'
                            WHEN v.provider='anymodel' THEN 'Grok Imagine Video 1.5'
                            ELSE 'Veo 3.1' END) AS caption
                FROM video_jobs v LEFT JOIN task_price_quotes q ON q.id=v.id
                WHERE v.id=$1 AND v.user_id=$2 AND v.status='succeeded' AND v.video IS NOT NULL AND v.expires_at>now()
                """,uid(j),u)
            if not row:raise Rejected('Файл недоступен или срок хранения истёк.')
            return row

    async def audio_work(self,u,j):
        async with self.pool.acquire() as c:
            await self.authorize(c,u)
            speech=await c.fetchrow("""
                SELECT input AS prompt,audio,
                       CASE WHEN provider='demo' THEN 'demo-speech.mp3' ELSE provider || '.mp3' END AS filename,
                       CASE WHEN provider='demo' THEN title || ' · DEMO (синтетический тестовый звук)'
                            ELSE title || ' · ИИ-озвучка' END AS caption
                FROM task_speech_works WHERE id=$1 AND user_id=$2 AND audio IS NOT NULL AND expires_at>now()
                """,uid(j),u)
        if speech:
            return dict(speech)
        r=await self.owned(u,j)
        if r['status']!='succeeded' or not r['storage_key'] or r['deleted_at'] or r['expires_at']<=datetime.now(timezone.utc):
            raise Rejected('Файл недоступен или срок хранения истёк.')
        async with self.pool.acquire() as c:
            prompt=await c.fetchval('SELECT text_content FROM quotes WHERE id=$1',r['quote_id'])
        from .storage import Storage
        try:
            audio=await asyncio.to_thread(Storage(self.cfg.storage).path(r['storage_key']).read_bytes)
        except (OSError, ValueError):
            raise Rejected('Файл недоступен или срок хранения истёк.') from None
        import hashlib
        if len(audio) != r['file_size'] or hashlib.sha256(audio).hexdigest() != r['file_sha256']:
            raise Rejected('Файл недоступен или срок хранения истёк.')
        return {'prompt':prompt,'audio':audio,'filename':'ozvuchka.mp3'}

    async def chat_work(self,u,j):
        async with self.pool.acquire() as c:
            await self.authorize(c,u)
            row=await c.fetchrow("""
                SELECT w.answer FROM task_chat_works w JOIN task_price_quotes q ON q.id=w.quote_id
                WHERE q.id=$1 AND q.user_id=$2 AND w.expires_at>now()
                """,uid(j),u)
            if not row:raise Rejected('Ответ недоступен или срок хранения истёк.')
            return row['answer']

    async def wallet(self,u):
        async with self.pool.acquire() as c:
            await self.authorize(c,u)
            return await c.fetchrow('SELECT * FROM wallets WHERE user_id=$1 AND mode=$2',u,self.cfg.balance_wallet_mode)

    async def wallet_operations(self, user, page):
        async with self.pool.acquire() as conn:
            await self.authorize(conn, user)
            return await conn.fetch("""
                SELECT created_at, kind, da, dr, coalesce(task_quote_id, job_id) AS task
                FROM ledger WHERE user_id=$1 AND mode=$2
                ORDER BY created_at DESC, id DESC LIMIT 11 OFFSET $3
            """, user, self.cfg.balance_wallet_mode, page * 10)

    async def redeliver(self,u,j):
        r=await self.owned(u,j)
        if r['status']!='succeeded' or not r['storage_key'] or r['deleted_at'] or r['expires_at']<=datetime.now(timezone.utc): raise Rejected('Файл пока недоступен или срок хранения истёк.')
        async with self.pool.acquire() as c:
            await c.execute("UPDATE deliveries SET status='pending',next_at=now(),attempts=0 WHERE job_id=$1 AND status IN ('sent','retry','expired','uncertain')",r['id'])

    async def order(self,u):
        if not self.cfg.payments_enabled or self.cfg.mode=='mock' or self.cfg.payment_backend!='stars': raise Rejected('Покупка временно недоступна.')
        async with self.pool.acquire() as c,c.transaction():
            await self.authorize(c,u)
            from .financial_review import require_economic_admission
            await require_economic_admission(c,u)
            if await c.fetchval('SELECT halted FROM settings WHERE id=1 FOR SHARE'): raise Rejected('Покупка временно недоступна.')
            p=uuid.uuid4()
            await c.execute("INSERT INTO payments(id,user_id,amount,credits,currency,tariff,status) VALUES($1,$2,100,10000,'XTR','pack-v1','pending')",p,u)
            return p

    async def precheckout(self,u,p,amount,currency):
        if not self.cfg.payments_enabled or self.cfg.payment_backend!='stars':return False
        async with self.pool.acquire() as c:
            await self.authorize(c,u)
            r=await c.fetchrow("SELECT * FROM payments WHERE id=$1 AND user_id=$2 AND status='pending' AND provider='telegram'",uid(p),u)
            return bool(r and r['amount']==amount and r['currency']==currency and not await c.fetchval('SELECT halted FROM settings WHERE id=1'))

    async def payment(self,u,p,amount,currency,charge):
        # Must only be called by authenticated successful_payment transport handler.
        if self.cfg.mode=='mock': raise Rejected('Реальная оплата запрещена в деморежиме.')
        if not charge or len(charge)>512: raise Rejected('Не удалось проверить оплату.')
        async with self.pool.acquire() as c,c.transaction():
            await c.execute('SELECT pg_advisory_xact_lock(hashtextextended($1,0))','charge:'+charge)
            existing=await c.fetchval('SELECT id FROM payments WHERE charge_id=$1',charge)
            if existing and existing!=uid(p): raise Rejected('Оплата требует проверки поддержкой.')
            r=await c.fetchrow('SELECT * FROM payments WHERE id=$1 FOR UPDATE',uid(p))
            if not r or r['provider']!='telegram' or r['user_id']!=u or r['amount']!=amount or r['currency']!=currency: raise Rejected('Оплата требует проверки поддержкой.')
            if r['status'] in ('succeeded','refunding','refunded'):
                if r['charge_id']!=charge: raise Rejected('Оплата требует проверки поддержкой.')
                return False
            if r['status']!='pending': raise Rejected('Оплата требует проверки поддержкой.')
            await c.execute("UPDATE payments SET charge_id=$2,status='succeeded' WHERE id=$1",r['id'],charge)
            await self.movement(c,u,'live',f'payment:{p}','payment',r['credits'],0,payment=r['id'])
            return True

    async def prepare_refund(self,p,provider=None):
        async with self.pool.acquire() as c,c.transaction():
            r=await c.fetchrow('SELECT * FROM payments WHERE id=$1 FOR UPDATE',uid(p))
            if not r or r['status']!='succeeded' or (provider is not None and r['provider']!=provider): raise Rejected('Возврат уже начат или недоступен.')
            # Conservative full refund: no consumed credits or open reservations across account.
            w=await c.fetchrow("SELECT * FROM wallets WHERE user_id=$1 AND mode='live' FOR UPDATE",r['user_id'])
            if w['reserved'] or w['available']<r['credits']: raise Rejected('Нужна ручная сверка использованных кредитов.')
            await self.movement(c,r['user_id'],'live',f'refund-hold:{p}','refund_hold',-r['credits'],r['credits'],payment=r['id'])
            await c.execute("UPDATE payments SET status='refunding' WHERE id=$1",r['id'])
            return dict(r)

    async def complete_refund(self,p):
        async with self.pool.acquire() as c,c.transaction():
            r=await c.fetchrow('SELECT * FROM payments WHERE id=$1 FOR UPDATE',uid(p))
            if r and r['status']=='refunded': return False
            if not r or r['status']!='refunding': raise Rejected('Возврат не подготовлен.')
            await self.movement(c,r['user_id'],'live',f'refund:{p}','refund',0,-r['credits'],payment=r['id'])
            await c.execute("UPDATE payments SET status='refunded' WHERE id=$1",r['id'])
            return True

    async def reconcile(self):
        from .reconciliation import read_report
        async with self.pool.acquire() as c,c.transaction():
            bad=(await read_report(c,1))['wallet_mismatches']
            if bad: await c.execute('UPDATE settings SET halted=true WHERE id=1')
            return bad

    async def reconciliation_report(self,limit=100):
        from .reconciliation import read_report
        async with self.pool.acquire() as c,c.transaction(isolation='repeatable_read', readonly=True):
            return await read_report(c,limit)
