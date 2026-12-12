"""Single-attempt CLODEX music pilot, with an isolated ledger and durable audio job."""

import asyncio
import json
import hmac
from contextlib import asynccontextmanager
from decimal import Decimal, InvalidOperation
from datetime import datetime, timezone

import httpx
from aiogram.exceptions import ClientDecodeError, TelegramAPIError
from aiogram.types import BufferedInputFile

from .anymodel_speech import validate_mp3
from .anymodel import AnyModelError
from .core import Rejected
from .interaction import trace_interaction
from .pricing import PriceUnavailable, ProviderCost, Request
from .progress import TaskProgress, UNKNOWN
from .submission import ProviderRefused, check_submission_refusal
from .video import ID_PATTERN, VideoAPI, VideoProtocolError

MODEL = 'clodex-video/music-v1'
TITLE = 'Leonardo Music'
OPERATION = 'audio.generate'
AUDIOS = '/v1/audios'
ROUTES = {'music', 'musicprompt', 'musicconfirm', 'musiccancel', 'musicwork'}
MAX_MP3 = 48 * 1024 * 1024


class MusicAPI(VideoAPI):
    @staticmethod
    def payload(prompt):
        return {'model': MODEL, 'prompt': prompt, 'n': 1}

    async def cost(self, request):
        if (request.provider, request.model, request.operation, request.params) != ('clodex', MODEL, OPERATION, {'n': 1}):
            raise PriceUnavailable()
        if not request.prompt.strip() or len(request.prompt) > 5000 or '\x00' in request.prompt:
            raise PriceUnavailable()
        try:
            body = await self.json('POST', AUDIOS+'/estimate', json=self.payload(request.prompt))
            data = body['data']
            if body.get('success') is not True or data.get('model') != MODEL:
                raise ValueError()
            price = Decimal(str(data['cost_usd']))
            if not price.is_finite() or not 0 < price <= 100:
                raise ValueError()
        except (httpx.HTTPError, TimeoutError, VideoProtocolError, KeyError, AttributeError,
                TypeError, InvalidOperation, ValueError):
            raise PriceUnavailable() from None
        return ProviderCost(price, 'USD', True, 'CLODEX /v1/audios/estimate · cost_usd', '1 трек')

    async def create(self, prompt):
        async with asyncio.timeout(25), self.client() as client:
            async with client.stream('POST', AUDIOS, json=self.payload(prompt)) as response:
                raw = bytearray()
                async for chunk in response.aiter_bytes(chunk_size=8192):
                    raw.extend(chunk)
                    if len(raw) > 65_536:
                        raise VideoProtocolError('music_create_size')
                body = json.loads(raw)
                if not isinstance(body, dict):
                    raise VideoProtocolError('music_create_shape')
                data = body.get('data') if isinstance(body.get('data'), dict) else {}
                task = data.get('task_id') or data.get('id') or body.get('task_id') or body.get('id')
                if not response.is_success and not task:
                    if response.status_code in (400, 422) and body.get('code') == 'invalid_request' and body.get('data') is None:
                        raise ProviderRefused('CLODEX отклонил аудиозапрос.')
                    rejection = httpx.Response(response.status_code, content=bytes(raw))
                    await check_submission_refusal(rejection)
                response.raise_for_status()
        if not isinstance(task, str) or not ID_PATTERN.fullmatch(task):
            raise VideoProtocolError('music_task_id')
        return task

    async def status(self, task):
        body = await self.json('GET', f'{AUDIOS}/{task}')
        data = body.get('data') if isinstance(body.get('data'), dict) else body
        status = str(data.get('status', '')).lower()
        if status in ('done', 'completed', 'succeeded', 'success'):
            return 'ready'
        if status in ('failed', 'error', 'cancelled', 'canceled'):
            return 'failed'
        return 'polling'

    async def download(self, task):
        raw = bytearray()
        async with asyncio.timeout(60), self.client() as client:
            async with client.stream('GET', f'{AUDIOS}/{task}/content', params={'index': 0}) as response:
                response.raise_for_status()
                media = response.headers.get('content-type', '').split(';', 1)[0].lower()
                if media not in ('audio/mpeg', 'audio/mp3', 'application/octet-stream'):
                    raise VideoProtocolError('music_media')
                async for chunk in response.aiter_bytes(chunk_size=65536):
                    raw.extend(chunk)
                    if len(raw) > MAX_MP3:
                        raise VideoProtocolError('music_size')
        audio = bytes(raw)
        await asyncio.to_thread(validate_mp3, audio)
        return audio


def request(prompt):
    return Request('clodex', MODEL, OPERATION, TITLE, prompt, {'n': 1})


class MusicPilot:
    provider = 'clodex'
    model = MODEL
    title = TITLE
    provider_title = 'CLODEX'
    filename = 'leonardo-music.mp3'
    params = {'n': 1}

    def __init__(self, pool, cfg, *, api=None):
        self.pool, self.cfg = pool, cfg
        self.api = api or MusicAPI(cfg.clodex_key)

    session_host = None

    @asynccontextmanager
    async def host_miniapp_session(self):
        if not self.cfg.clodex_music_owner:
            yield
            return
        # Keep a backend exclusively for the lifetime of this bot. Its death
        # invalidates the proof even after an unclean shutdown or PID reuse.
        async with self.pool.acquire() as conn:
            self.session_host = await conn.fetchrow("""
                SELECT pid,backend_start FROM pg_stat_activity WHERE pid=pg_backend_pid()
            """)
            try:
                yield
            finally:
                self.session_host = None
                await conn.execute('DELETE FROM miniapp_music_sessions WHERE backend_pid=pg_backend_pid()')

    def password_tag(self):
        return hmac.digest(self.cfg.token.encode(), ('music:' + self.cfg.admin_password).encode(), 'sha256')

    async def publish_session(self, chat, remaining):
        if self.session_host and self.owner(chat):
            await self.pool.execute("""
                INSERT INTO miniapp_music_sessions VALUES($1,$2,$3,clock_timestamp()+$4*interval '1 second',$5)
                ON CONFLICT(chat_id) DO UPDATE SET backend_pid=excluded.backend_pid,
                    backend_started_at=excluded.backend_started_at,expires_at=excluded.expires_at,password_tag=excluded.password_tag
            """, chat, *self.session_host, remaining, self.password_tag())

    async def miniapp_access(self, conn, chat):
        from .admin_authority import is_admin_telegram
        return self.owner(chat) and await is_admin_telegram(conn,chat) and bool(self.cfg.admin_password) and await conn.fetchval("""
            SELECT EXISTS(SELECT 1 FROM miniapp_music_sessions s JOIN pg_stat_activity a
                ON a.pid=s.backend_pid AND a.backend_start=s.backend_started_at AND a.datname=current_database()
                WHERE s.chat_id=$1 AND s.expires_at>clock_timestamp() AND s.password_tag=$2)
        """, chat, self.password_tag())

    def owner(self, chat):
        return self.cfg.access_mode == 'private' and not self.cfg.payments_enabled and (
            chat > 0 and (chat == self.cfg.clodex_music_owner
                                           or chat in self.cfg.fixture_music_owners)
        )

    def enabled(self):
        return self.cfg.clodex_music_live

    async def validate_model(self, conn, request):
        pass

    async def used(self, user, conn=None):
        return await (conn or self.pool).fetchval(
            'SELECT EXISTS(SELECT 1 FROM clodex_music_jobs WHERE user_id=$1 AND provider=$2)',
            user,self.provider)

    async def balance(self, user, conn=None):
        return await (conn or self.pool).fetchrow("""
            SELECT coalesce(sum(da),0)::bigint AS available,coalesce(sum(dr),0)::bigint AS reserved
            FROM clodex_music_ledger WHERE user_id=$1 AND provider=$2
            """, user,self.provider)

    async def grant(self, user, chat, quote_id):
        if not self.owner(chat):
            raise Rejected('Пилот недоступен.')
        async with self.pool.acquire() as conn, conn.transaction():
            from .admin_authority import current_capabilities
            if await current_capabilities(conn,user) is None:
                raise Rejected('Действие доступно только администратору.')
            amount = await conn.fetchval("""
                SELECT (q.price->>'total')::bigint FROM task_price_quotes q
                JOIN identities i ON i.user_id=q.user_id AND i.platform='telegram'
                WHERE q.id=$1 AND q.user_id=$2 AND i.external_id=$3 AND r121_consent_current(i.user_id) AND q.state='pending' AND q.expires_at>now()
                  AND q.provider=$6 AND q.model_id=$4 AND q.operation=$5
                """, quote_id,user,chat,self.model,OPERATION,self.provider)
            if not amount or amount < 0:
                raise Rejected('Нужна свежая положительная оценка пилота.')
            return await conn.fetchval("""
                INSERT INTO clodex_music_ledger(user_id,quote_id,kind,da,dr,provider) VALUES($1,$2,'credit',$3,0,$4)
                ON CONFLICT DO NOTHING RETURNING da
                """, user,quote_id,amount,self.provider)

    async def confirm(self, pricing, user, chat, quote_id, update_id, session, *, http_key=None, on_prepare=None):
        async def validate(conn, req):
            from .model_capabilities import validate_pinned
            from .r114_routing import enforce_launch_allowed
            await enforce_launch_allowed(conn, req)
            if req.model_version is not None:
                await validate_pinned(conn, req, user=user, cfg=self.cfg)
            active = session() if session is not None else await self.miniapp_access(conn, chat)
            if not self.owner(chat) or not active or not self.enabled():
                raise Rejected('Пилот закрыт. Войдите через /admin.')
            if (req.provider, req.model, req.operation, req.params) != (self.provider,self.model,OPERATION,self.params):
                raise Rejected('Оценка недоступна.')
            await self.validate_model(conn,req)
            if await self.used(user,conn):
                raise Rejected('Единственная попытка уже использована.')

        async def prepare(conn, quote):
            await pricing.admin(conn, user, chat)
            amount = int(quote.price['total'])
            funds = await self.balance(user,conn)
            if amount<0 or funds['available'] < amount:
                raise Rejected(f'Недостаточно тестовых токенов для {self.title}.')
            await conn.execute("""
                INSERT INTO clodex_music_jobs(id,user_id,chat_id,status,provider) VALUES($1,$2,$3,'queued',$4)
                """, quote.id,user,chat,self.provider)
            if http_key is not None and on_prepare is None:
                await conn.execute('''INSERT INTO http_image_commands(user_id,idempotency_key,quote_id,correlation_id)
                                      VALUES($1,$2,$3,$4) ON CONFLICT (user_id, idempotency_key) DO NOTHING''', user,http_key,quote.id,update_id)
            if amount:
                await conn.execute("""
                    INSERT INTO clodex_music_ledger(user_id,quote_id,kind,da,dr,provider)
                    VALUES($1,$2,'reserve',-$3::bigint,$3,$4)
                    """, user,quote.id,amount,self.provider)
            if on_prepare is not None:
                await on_prepare(conn, quote)

        return await pricing.confirm(user,quote_id,update_id,prepare,validate=validate,track_interaction=False)

    async def work(self, user, job):
        row=await self.pool.fetchrow("""
            SELECT mp3 FROM clodex_music_jobs WHERE id=$1 AND user_id=$2 AND provider=$3 AND mp3 IS NOT NULL AND expires_at>now()
            """,job,user,self.provider)
        if not row:
            raise Rejected('Трек недоступен или срок хранения истёк.')
        return row['mp3']

    async def settle(self, job, status, audio=None):
        async with self.pool.acquire() as conn, conn.transaction():
            await conn.execute("""
                UPDATE clodex_music_jobs SET status=$2,mp3=$3,next_at=now(),last_error=NULL WHERE id=$1
                """,job,status,audio)
            await conn.execute("""
                INSERT INTO clodex_music_ledger(user_id,quote_id,kind,da,dr,provider)
                SELECT user_id,quote_id,$2,CASE WHEN $2='release' THEN dr ELSE 0 END,-dr,provider
                FROM clodex_music_ledger WHERE quote_id=$1 AND kind='reserve'
                ON CONFLICT DO NOTHING
                """,job,'capture' if audio is not None else 'release')

    async def send(self, bot, chat, audio):
        await bot.send_audio(chat, BufferedInputFile(audio,filename=self.filename),
                             title=self.title, caption=f'{self.title} · {self.provider_title}')

    async def tick(self, bot):
        row=await self.pool.fetchrow("""
            UPDATE clodex_music_jobs j SET next_at=now()+interval '2 minutes',
                status=CASE j.status WHEN 'queued' THEN 'submitting' WHEN 'ready' THEN 'delivering' ELSE j.status END
            FROM (
                SELECT m.id,m.status FROM clodex_music_jobs m
                JOIN identities i ON i.user_id=m.user_id AND i.platform='telegram' AND i.external_id=m.chat_id
                WHERE m.provider=$1 AND m.next_at<=now() AND m.status IN ('queued','submitting','polling','ready','delivering')
                ORDER BY m.next_at LIMIT 1 FOR UPDATE OF m SKIP LOCKED
            ) due,task_price_quotes q
            WHERE j.id=due.id AND q.id=j.id
            RETURNING j.*,due.status AS previous,q.request->>'prompt' AS prompt
            """,self.provider)
        if not row:
            return False
        progress=TaskProgress(bot,self.pool)
        job,chat,message,previous=row['id'],row['chat_id'],row['status_message_id'],row['previous']
        if previous=='queued':
            from .providers import UnknownOutcome
            from .r114_routing import load_pinned_execution_context
            async with self.pool.acquire() as conn:
                pinned_ctx = await load_pinned_execution_context(conn, job)
            prompt = row['prompt']
            if pinned_ctx is not None:
                snap = pinned_ctx.get('snapshot') or {}
                norm = snap.get('normalized_inputs')
                if isinstance(norm, dict) and isinstance(norm.get('prompt'), str) and norm['prompt'].strip():
                    prompt = norm['prompt']
            self.last_pinned_context = pinned_ctx
            message=await progress.start(chat,self.title,OPERATION)
            await self.pool.execute('UPDATE clodex_music_jobs SET status_message_id=$2 WHERE id=$1',job,message)
            try:
                if pinned_ctx is not None and getattr(self.api, 'accepts_pinned_context', False):
                    task=await self.api.create(prompt, pinned_context=pinned_ctx)
                else:
                    task=await self.api.create(prompt)
            except ProviderRefused:
                await self.settle(job,'failed')
                await progress.finish(chat,message,self.title,f'{self.provider_title} отклонил запрос. Резерв возвращён.')
            except (UnknownOutcome,httpx.HTTPError,TimeoutError,VideoProtocolError,ValueError) as error:
                await self.unknown(progress,row,message,'create_'+type(error).__name__)
            else:
                await self.pool.execute("""
                    UPDATE clodex_music_jobs SET provider_id=$2,status='polling',next_at=now() WHERE id=$1
                    """,job,task)
        elif previous=='submitting':
            await self.unknown(progress,row,message,'create_interrupted')
        elif previous=='polling':
            if row['expires_at']<=datetime.now(timezone.utc):
                await self.unknown(progress,row,message,'poll_expired')
                return True
            stage='poll'
            try:
                status=await self.api.status(row['provider_id'])
                if status=='ready':
                    stage='download'
                    audio=await self.api.download(row['provider_id'])
                    await self.settle(job,'ready',audio)
                elif status=='failed':
                    await self.settle(job,'failed')
                    await progress.finish(chat,message,self.title,f'{self.provider_title} сообщил об ошибке. Резерв возвращён.')
                else:
                    await self.reschedule(job)
            except ProviderRefused:
                await self.settle(job,'failed')
                await progress.finish(chat,message,self.title,f'{self.provider_title} сообщил об ошибке. Резерв возвращён.')
            except (httpx.HTTPError,TimeoutError,VideoProtocolError,ValueError,AnyModelError) as error:
                detail=str(error) if isinstance(error,VideoProtocolError) else type(error).__name__
                await self.reschedule(job,stage+'_'+detail)
        else:
            delivered=False
            if previous=='ready':
                try:
                    async with asyncio.timeout(60):
                        await self.send(bot,chat,row['mp3'])
                except (TelegramAPIError,ClientDecodeError,TimeoutError):
                    pass
                else:
                    delivered=True
            await self.pool.execute('UPDATE clodex_music_jobs SET status=$2 WHERE id=$1',
                                    job,'delivered' if delivered else 'delivery_unknown')
            await progress.finish(chat,message,self.title,'Готово.' if delivered else
                'Трек сохранён в «Моих работах». Доставка не подтверждена.',success=delivered)
        return True

    async def reschedule(self, job, code=None):
        await self.pool.execute("""
            UPDATE clodex_music_jobs SET next_at=now()+interval '5 seconds',last_error=$2 WHERE id=$1
            """,job,code)

    async def unknown(self, progress, row, message, code):
        await self.pool.execute("UPDATE clodex_music_jobs SET status='unknown',last_error=$2 WHERE id=$1",row['id'],code)
        await progress.finish(row['chat_id'],message,self.title,UNKNOWN+' Резерв на сверке.')

    async def loop(self, bot):
        while True:
            try:
                if await self.tick(bot):
                    continue
            except Exception as error:
                trace_interaction(self.provider+'-music','music_worker_error',error_type=type(error).__name__)
            await asyncio.sleep(2)
