"""Private Telegram broadcasts with a durable, at-most-once delivery queue."""

import asyncio
import json
from uuid import UUID, uuid4

import asyncpg
from aiogram.exceptions import (
    ClientDecodeError,
    TelegramAPIError,
    TelegramBadRequest,
    TelegramForbiddenError,
    TelegramNotFound,
    TelegramRetryAfter,
    TelegramUnauthorizedError,
)
from aiogram.types import MessageEntity

from .core import Rejected


ROUTES = {'brlist', 'brnew', 'brview', 'brreplace', 'braudience', 'brself', 'brall',
          'brconfirm', 'brcancel', 'brstop'}
RECIPIENTS = """
    SELECT i.external_id FROM identities i
    WHERE i.platform='telegram' AND i.telegram_private AND r121_consent_current(i.user_id)
      AND ($1='all' OR i.external_id=$2)
"""
# Current exact published pair consent is mandatory for every recipient.
STALE = 'Кнопка рассылки устарела. Откройте «📣 Рассылки».'
TITLE = 'Системные уведомления'
ALL_USERS = 'Всем пользователям бота'
CAPTION_MEDIA = ('photo', 'animation', 'video', 'audio', 'voice', 'document')
VISUAL_MEDIA = ('photo', 'animation', 'video')
MEDIA = (*CAPTION_MEDIA, 'sticker', 'video_note')
# PostgreSQL's two-integer key space is separate from the project's bigint locks.
BROADCAST_LOCK = (921190, 0)
SEND_TIMEOUT = 60


async def send_post(bot, chat, row, markup=None):
    entities = [MessageEntity.model_validate(entity) for entity in json.loads(row['entities'])]
    kind = row['media_kind']
    if kind is None:
        return await bot.send_message(chat, row['body'], entities=entities, reply_markup=markup)
    options = {'reply_markup': markup}
    if kind in CAPTION_MEDIA:
        options.update(caption=row['body'], caption_entities=entities)
    if kind in VISUAL_MEDIA:
        if row['media_spoiler']:
            options['has_spoiler'] = True
        if row['caption_above_media']:
            options['show_caption_above_media'] = True
    return await getattr(bot, f'send_{kind}')(chat, row['media_file_id'], **options)


class Broadcasts:
    def __init__(self, pool, *, test_transport=False, cfg=None):
        self.pool = pool
        self.test_transport = test_transport
        self.queue_state = 'r109_queued' if test_transport else 'running'
        from .config import Config
        self.cfg = cfg if cfg is not None else Config()

    async def require_actor(self,conn,chat):
        from .admin_authority import is_admin_telegram
        if not await is_admin_telegram(conn,chat):
            raise Rejected('Действие доступно только администратору.')

    async def observe_private(self, chat):
        await self.pool.execute("""
            UPDATE identities SET telegram_private=true
            WHERE platform='telegram' AND external_id=$1 AND NOT telegram_private
            """, chat)

    async def recent(self, chat):
        return await self.pool.fetch("""
            SELECT * FROM telegram_broadcasts WHERE owner_chat=$1 AND state<>'cancelled'
            ORDER BY (state='draft') DESC, (state='running') DESC, created_at DESC LIMIT 8
            """, chat)

    async def draft(self, chat):
        async with self.pool.acquire() as conn, conn.transaction():
            await self.require_actor(conn,chat)
            await conn.execute("""
                INSERT INTO telegram_broadcasts(id,owner_chat) VALUES($1,$2)
                ON CONFLICT(owner_chat) WHERE state='draft' DO NOTHING
                """, uuid4(), chat)
            return await conn.fetchrow("""
                SELECT * FROM telegram_broadcasts WHERE owner_chat=$1 AND state='draft'
                """, chat)

    async def get(self, chat, id, revision=None):
        row = await self.pool.fetchrow(
            'SELECT * FROM telegram_broadcasts WHERE id=$1 AND owner_chat=$2', id, chat,
        )
        if not row or (revision is not None and revision != row['revision']):
            raise Rejected(STALE)
        return row

    async def replace(self, chat, id, revision):
        async with self.pool.acquire() as conn,conn.transaction():
            await self.require_actor(conn,chat)
            row = await conn.fetchrow("""
                UPDATE telegram_broadcasts SET awaiting_post=true,revision=revision+1,
                    audience=NULL,expected_count=NULL
                WHERE id=$1 AND owner_chat=$2 AND revision=$3 AND state='draft' RETURNING *
                """, id, chat, revision)
            if not row:
                raise Rejected(STALE)
            return row

    async def save_post(self, chat, id, revision, message):
        async with self.pool.acquire() as conn,conn.transaction():
            await self.require_actor(conn,chat)
            if not message:
                raise Rejected('Пришлите сообщение с текстом или вложением.')
            if message.media_group_id:
                raise Rejected('Пришлите один файл отдельным сообщением. Альбомы пока не поддерживаются.')
            # Telegram also exposes an animation as a document for older clients.
            kind = next((kind for kind in MEDIA if getattr(message, kind)), None)
            file_id = None
            if kind:
                media = message.photo[-1] if kind == 'photo' else getattr(message, kind)
                file_id = media.file_id
                body, entities = message.caption, message.caption_entities
            else:
                body, entities = message.text, message.entities
                if not body or not body.strip():
                    raise Rejected('Пришлите текст, фото, видео, GIF, аудио, голосовое, файл, стикер или кружок.')
            row = await conn.fetchrow("""
                UPDATE telegram_broadcasts SET body=$4,media_file_id=$5,entities=$6::jsonb,awaiting_post=false,
                    media_kind=$7,media_spoiler=$8,caption_above_media=$9,
                    revision=revision+1,audience=NULL,expected_count=NULL
                WHERE id=$1 AND owner_chat=$2 AND revision=$3 AND state='draft' AND awaiting_post RETURNING *
                """, id, chat, revision, body, file_id,
                json.dumps([entity.model_dump(mode='json', exclude_none=True) for entity in (entities or ())]),
                kind, bool(message.has_media_spoiler), bool(message.show_caption_above_media))
            if not row:
                raise Rejected(STALE)
            return row

    async def select_audience(self, chat, id, revision, audience):
        async with self.pool.acquire() as conn,conn.transaction():
            await self.require_actor(conn,chat)
            row = await conn.fetchrow(f"""
                UPDATE telegram_broadcasts SET audience=$1,revision=revision+1,
                    expected_count=(SELECT count(*) FROM ({RECIPIENTS}) recipients)
                WHERE id=$3 AND owner_chat=$2 AND revision=$4 AND state='draft' AND NOT awaiting_post
                RETURNING *
                """, audience, chat, id, revision)
            if not row:
                raise Rejected(STALE)
            return row

    async def confirm(self, chat, id, revision):
        async with self.pool.acquire() as conn, conn.transaction():
            await self.require_actor(conn,chat)
            row = await conn.fetchrow("""
                SELECT * FROM telegram_broadcasts WHERE id=$1 AND owner_chat=$2 FOR UPDATE
                """, id, chat)
            if not row or row['revision'] != revision or row['state'] == 'cancelled':
                raise Rejected(STALE)
            if row['state'] != 'draft':
                return row
            if row['awaiting_post'] or not row['audience'] or not row['expected_count']:
                raise Rejected('Сначала выберите получателей.')
            recipients = await conn.fetch(RECIPIENTS, row['audience'], chat)
            if len(recipients) != row['expected_count']:
                return await conn.fetchrow("""
                    UPDATE telegram_broadcasts SET expected_count=$2,revision=revision+1
                    WHERE id=$1 RETURNING *
                    """, id, len(recipients))
            await conn.execute("""
                INSERT INTO telegram_broadcast_deliveries(broadcast_id,chat_id)
                SELECT $1, unnest($2::bigint[])
                """, id, [recipient['external_id'] for recipient in recipients])
            return await conn.fetchrow("""
                UPDATE telegram_broadcasts SET state='running',changed_at=clock_timestamp()
                WHERE id=$1 RETURNING *
                """, id)

    async def cancel(self, chat, id, revision):
        async with self.pool.acquire() as conn,conn.transaction():
            await self.require_actor(conn,chat)
            cancelled = await conn.fetchval("""
                UPDATE telegram_broadcasts SET state='cancelled'
                WHERE id=$1 AND owner_chat=$2 AND revision=$3 AND state='draft' RETURNING true
                """, id, chat, revision)
            if not cancelled:
                raise Rejected(STALE)

    async def stop(self, chat, id):
        async with self.pool.acquire() as conn, conn.transaction():
            await self.require_actor(conn,chat)
            row = await conn.fetchrow("""
                SELECT state FROM telegram_broadcasts WHERE id=$1 AND owner_chat=$2 FOR UPDATE
                """, id, chat)
            if not row or row['state'] not in ('running', 'done', 'stopped'):
                raise Rejected(STALE)
            if row['state'] == 'running':
                await conn.execute("UPDATE telegram_broadcast_deliveries SET status='stopped' "
                                   "WHERE broadcast_id=$1 AND status IN ('pending','claimed')", id)
                await conn.execute("UPDATE telegram_broadcasts SET state='stopped',changed_at=clock_timestamp() "
                                   "WHERE id=$1", id)

    async def claim(self, campaign_id=None):
        await self.recover()  # Expiry also progresses while the process stays alive.
        async with self.pool.acquire() as conn, conn.transaction():
            # A RetryAfter may not extend the original delivery's 24h budget.
            expired = await conn.fetch("""UPDATE telegram_broadcast_deliveries d
                SET status='error',safe_error='RETRY_BUDGET_EXHAUSTED'
                FROM telegram_broadcasts b WHERE b.id=d.broadcast_id AND b.r109_test_only=$1 AND b.state=$2
                  AND d.status='pending' AND (d.retry_deadline<=clock_timestamp() OR d.attempt>=4)
                RETURNING d.broadcast_id
                """,self.test_transport,self.queue_state)
            for id in {item['broadcast_id'] for item in expired}:
                await self.finish_if_empty(conn,id)
            row = await conn.fetchrow("""
                SELECT b.* FROM telegram_broadcasts b WHERE b.state=$2
                  AND b.r109_test_only=$1 AND ($3::uuid IS NULL OR b.id=$3)
                  AND (SELECT resume_at<=now() FROM telegram_broadcast_throttle)
                  AND EXISTS (SELECT 1 FROM telegram_broadcast_deliveries d
                              WHERE d.broadcast_id=b.id AND d.status='pending' AND d.retry_at<=now())
                ORDER BY b.created_at LIMIT 1 FOR UPDATE OF b SKIP LOCKED
                """,self.test_transport,self.queue_state,campaign_id)
            if not row:
                return None
            chat = await conn.fetchval("""
                SELECT chat_id FROM telegram_broadcast_deliveries WHERE broadcast_id=$1
                  AND status='pending' AND retry_at<=now() ORDER BY chat_id LIMIT 1
                """, row['id'])
            if chat is None:
                return None
            fence = uuid4()
            await conn.execute("""
                UPDATE telegram_broadcast_deliveries SET status='claimed',claim_token=$3,
                  lease_until=clock_timestamp()+interval '120 seconds',dispatched_at=NULL
                WHERE broadcast_id=$1 AND chat_id=$2 AND status='pending'
                """, row['id'], chat, fence)
            return {**dict(row),'_claim_token':fence}, chat

    async def dispatch(self, id, chat, fence):
        """Durable pre-send marker plus current shared eligibility, no network in tx."""
        from .core import Service
        from .consent import is_current
        async with self.pool.acquire() as conn, conn.transaction():
            campaign = await conn.fetchrow('SELECT * FROM telegram_broadcasts WHERE id=$1 FOR UPDATE',id)
            if not campaign or campaign['r109_test_only'] != self.test_transport or campaign['state'] not in (self.queue_state,'stopped','done'):
                return False
            row = await conn.fetchrow("""SELECT * FROM telegram_broadcast_deliveries
                WHERE broadcast_id=$1 AND chat_id=$2 AND status='claimed' AND claim_token=$3
                  AND lease_until>clock_timestamp() FOR UPDATE""",id,chat,fence)
            if not row:
                await self.finish_if_empty(conn,id)
                return False
            status, reason = None, None
            if campaign['state']!=self.queue_state:
                status,reason='stopped','CAMPAIGN_STOPPED'
            elif row['retry_deadline']<=await conn.fetchval('SELECT clock_timestamp()') or row['attempt']>=4:
                status,reason='error','RETRY_BUDGET_EXHAUSTED'
            else:
                recipient = await conn.fetchrow("""SELECT i.user_id,i.telegram_private,i.broadcast_opt_out,u.blocked
                    FROM identities i JOIN users u ON u.id=i.user_id
                    WHERE i.platform='telegram' AND i.external_id=$1""",chat)
                if not recipient or not recipient['telegram_private']:
                    status,reason='unavailable','PRIVATE_CHAT_UNAVAILABLE'
                elif recipient['broadcast_opt_out']:
                    status,reason='opted_out','BROADCAST_OPT_OUT'
                elif recipient['blocked']:
                    status,reason='suppressed','ACCOUNT_BLOCKED'
                elif not await is_current(conn,recipient['user_id']):
                    status,reason='opted_out','CONSENT_WITHDRAWN'
                else:
                    try:
                        await Service(self.pool,self.cfg).authorize(conn,recipient['user_id'])
                    except Rejected:
                        status,reason='suppressed','ADMISSION_DENIED'
            if status:
                await conn.execute("""UPDATE telegram_broadcast_deliveries SET status=$4,safe_error=$5,
                    claim_token=NULL,lease_until=NULL WHERE broadcast_id=$1 AND chat_id=$2 AND claim_token=$3""",
                    id,chat,fence,status,reason)
                await self.finish_if_empty(conn,id)
                return False
            await conn.execute("""UPDATE telegram_broadcast_deliveries SET status='sending',
                dispatched_at=clock_timestamp(),attempt=attempt+1 WHERE broadcast_id=$1 AND chat_id=$2 AND claim_token=$3""",id,chat,fence)
            return True

    async def finish_if_empty(self, conn, id):
        await conn.execute("""
            UPDATE telegram_broadcasts SET changed_at=clock_timestamp(),
                state=CASE WHEN state=$2 AND NOT EXISTS (
                    SELECT 1 FROM telegram_broadcast_deliveries WHERE broadcast_id=$1
                      AND status IN ('pending','claimed','sending')
                ) THEN 'done' ELSE state END WHERE id=$1
            """, id,self.queue_state)

    async def complete(self, id, chat, status, message_id=None, retry_after=None, *, claim_token=None):
        async with self.pool.acquire() as conn, conn.transaction():
            campaign = await conn.fetchrow('SELECT state,r109_test_only FROM telegram_broadcasts WHERE id=$1 FOR UPDATE', id)
            if not campaign or campaign['r109_test_only']!=self.test_transport or campaign['state'] not in (self.queue_state,'stopped','done'):
                return False
            row = await conn.fetchrow("""SELECT * FROM telegram_broadcast_deliveries
                WHERE broadcast_id=$1 AND chat_id=$2 AND status='sending' AND claim_token=$3
                FOR UPDATE""",id,chat,claim_token)
            if not row:
                return False
            now = await conn.fetchval('SELECT clock_timestamp()')
            reason = None
            if row['lease_until'] is None or row['lease_until']<=now:
                status,retry_after,reason,message_id='unknown',None,'LEASE_EXPIRED',None
            if retry_after is not None:
                retry_after = max(1,retry_after)
                if campaign['state']!=self.queue_state:
                    status,retry_after='stopped',None
                elif row['attempt']>=4 or (row['retry_deadline']-now).total_seconds()<=retry_after:
                    status,retry_after,reason='error',None,'RETRY_BUDGET_EXHAUSTED'
                else:
                    if not self.test_transport:
                        await self.pause(conn, retry_after)
                    status='pending'
            await conn.execute("""
                UPDATE telegram_broadcast_deliveries SET status=$3,message_id=$4,
                    retry_at=clock_timestamp()+make_interval(secs=>$5),safe_error=$7,
                    claim_token=NULL,lease_until=NULL
                WHERE broadcast_id=$1 AND chat_id=$2 AND status='sending' AND claim_token=$6
                """, id, chat, status, message_id, retry_after or 0,claim_token,reason)
            await self.finish_if_empty(conn, id)
            return True

    @staticmethod
    async def pause(conn, seconds):
        await conn.execute("""
            UPDATE telegram_broadcast_throttle
            SET resume_at=greatest(resume_at,now()+make_interval(secs=>$1))
            """, max(1, seconds))

    async def recover(self):
        async with self.pool.acquire() as conn, conn.transaction():
            rows = await conn.fetch("""
                UPDATE telegram_broadcast_deliveries d SET
                  status=CASE WHEN d.status='sending' THEN 'unknown'
                    WHEN b.state=$2 THEN 'pending' ELSE 'stopped' END,
                  safe_error=CASE WHEN d.status='sending' THEN 'LEASE_EXPIRED' ELSE d.safe_error END,
                  claim_token=NULL,lease_until=NULL
                FROM telegram_broadcasts b WHERE d.broadcast_id=b.id AND b.r109_test_only=$1
                  AND b.state IN ($2,'stopped','done')
                  AND d.status IN ('sending','claimed') AND (d.lease_until IS NULL OR d.lease_until<=clock_timestamp())
                RETURNING d.broadcast_id
                """,self.test_transport,self.queue_state)
            for id in {row['broadcast_id'] for row in rows}:
                await self.finish_if_empty(conn, id)

    async def counts(self, id):
        rows = await self.pool.fetch("""
            SELECT status,count(*) AS n FROM telegram_broadcast_deliveries
            WHERE broadcast_id=$1 GROUP BY status
            """, id)
        return {row['status']: row['n'] for row in rows}

    async def attach_report(self, id, message_id):
        await self.pool.execute("""
            UPDATE telegram_broadcasts SET report_id=$2,report_at=NULL WHERE id=$1
            """, id, message_id)

    async def next_report(self):
        return await self.pool.fetchrow("""
            SELECT * FROM telegram_broadcasts WHERE report_id IS NOT NULL
              AND r109_test_only=$1
              AND (SELECT resume_at<=now() FROM telegram_broadcast_throttle)
              AND (report_at IS NULL OR (report_at<changed_at
                AND (state<>'running' OR report_at<now()-interval '5 seconds')))
            ORDER BY changed_at LIMIT 1
            """,self.test_transport)

    async def reported(self, row):
        await self.pool.execute("""
            UPDATE telegram_broadcasts SET report_at=greatest($3,clock_timestamp()-interval '1 second')
            WHERE id=$1 AND report_id=$2
            """, row['id'], row['report_id'], row['changed_at'])


def report_text(counts):
    def count(status):
        return counts.get(status, 0)
    return (f"📣 {TITLE}\nОтправлено {count('sent')} из {sum(counts.values())}"
            f" · Недоступные чаты: {count('unavailable')} · Ошибки: {count('error')}"
            f"\nВ очереди: {count('pending')} · Отправляется: {count('sending')}"
            f"\nОстановлено: {count('stopped')} · Исход неизвестен: {count('unknown')}")


class BroadcastWorker:
    def __init__(self, queue, bot, buttons):
        from aiogram import Bot
        if queue.test_transport and isinstance(bot,Bot):
            raise ValueError('Test-only campaigns require an isolated fake transport, not Telegram Bot')
        self.queue, self.bot, self.buttons = queue, bot, buttons

    async def deliver(self, claim):
        from .r110_polls import PollError
        row, chat = claim
        id = row['id']
        fence = row.get('_claim_token')
        if not await self.queue.dispatch(id,chat,fence):
            return
        async def complete(status, **fields):
            return await self.queue.complete(id,chat,status,claim_token=fence,**fields)
        try:
            async with asyncio.timeout(SEND_TIMEOUT):
                from .r111_transport import deliver_claim
                if await deliver_claim(self.queue,self.bot,row,chat):return
                from .r110_transport import send_claim
                poll_message=await send_claim(self.queue,self.bot,row,chat)
                markup = None
                if poll_message is None and row.get('r109_test_only'):
                    from .r109_campaigns import prepare_callback
                    async with self.queue.pool.acquire() as conn, conn.transaction():
                        markup = await prepare_callback(conn,id,chat)
                message = poll_message if poll_message is not None else await send_post(self.bot, chat, row,markup)
        except TelegramRetryAfter as error:
            await complete('pending', retry_after=max(1, error.retry_after))
        except (TelegramForbiddenError, TelegramNotFound):
            await complete('unavailable')
        except TelegramBadRequest as error:
            status = 'unavailable' if 'chat not found' in str(error).lower() else 'error'
            await complete(status)
        except TelegramUnauthorizedError:
            await complete('error')
        except (ClientDecodeError, TelegramAPIError, TimeoutError, OSError):
            await complete('unknown')
        except (PollError,ValueError,TypeError,asyncpg.PostgresError):
            # A sendPoll response may already have been accepted; never replay
            # an unpersisted mapping as if the platform had rejected it.
            await complete('unknown')
        except asyncio.CancelledError:
            await complete('unknown')
            raise
        else:
            await complete('sent', message_id=message.message_id)

    def report_buttons(self, row):
        rows = [[('Остановить рассылку', f"brstop:{row['id']}")]] if row['state'] == 'running' else []
        return self.buttons(rows + [[('← К рассылкам', 'brlist')]])

    async def report(self, row):
        try:
            await self.bot.edit_message_text(
                report_text(await self.queue.counts(row['id'])), chat_id=row['owner_chat'],
                message_id=row['report_id'], reply_markup=self.report_buttons(row),
            )
        except TelegramRetryAfter as error:
            await self.queue.pause(self.queue.pool, error.retry_after)
            return
        except (ClientDecodeError, TelegramAPIError):
            pass
        await self.queue.reported(row)

    async def loop(self):
        while True:
            try:
                async with self.queue.pool.acquire() as lock:
                    if await lock.fetchval('SELECT pg_try_advisory_lock($1, $2)', *BROADCAST_LOCK):
                        try:
                            await self.queue.recover()
                            while True:
                                row = await self.queue.next_report()
                                if row:
                                    await self.report(row)
                                claim = await self.queue.claim()
                                if claim:
                                    await self.deliver(claim)
                                await asyncio.sleep(1.05 if claim or row else 0.75)
                        finally:
                            await lock.execute('SELECT pg_advisory_unlock($1, $2)', *BROADCAST_LOCK)
            except (asyncpg.PostgresError, TimeoutError, OSError):
                pass
            await asyncio.sleep(3)


class BroadcastUI:
    def __init__(self, app, queue, buttons):
        self.app, self.queue, self.buttons = app, queue, buttons

    def authorize(self, chat):
        if not self.app.has_admin_session(chat):
            raise Rejected(self.app.admin_denial(chat))

    async def list(self, user, chat):
        await self.app.svc.conversation(user, 'home')
        states = {'draft': 'Продолжить черновик', 'running': 'Идёт', 'done': 'Завершена', 'stopped': 'Остановлена'}
        rows = [[('Создать рассылку', 'brnew')]]
        for row in await self.queue.recent(chat):
            label = states[row['state']]
            if row['state'] != 'draft':
                label += f" · {str(row['id'])[:8]}"
            rows.append([(label, f"brview:{row['id']}")])
        await self.app.catalogue_screen(chat, TITLE, self.buttons(rows + [[('← Назад', 'providers')]]))

    async def request_post(self, user, chat, row):
        key = f"{row['id']}:{row['revision']}"
        await self.app.svc.aggregate_context(user, {'broadcast_post': key})
        await self.app.catalogue_screen(chat, 'Пришлите текст или одно вложение. '
                                        'Можно отправить фото, видео, GIF, аудио, голосовое, файл, стикер или кружок.',
                                        self.buttons([[('Отменить', f'brcancel:{key}')]]))

    async def post(self, user, chat, key, message):
        self.authorize(chat)
        id, revision = key.split(':')
        row = await self.queue.save_post(chat, UUID(id), int(revision), message)
        await self.app.svc.conversation(user, 'home')
        await self.preview(chat, row)

    async def preview(self, chat, row):
        key = f"{row['id']}:{row['revision']}"
        await send_post(self.app.bot, chat, row, self.buttons([
            [('Заменить пост', f'brreplace:{key}')], [('Выбрать получателей', f'braudience:{key}')],
            [('Отменить', f'brcancel:{key}')],
        ]))

    async def confirm_screen(self, chat, row):
        key = f"{row['id']}:{row['revision']}"
        count = row['expected_count']
        audience = 'Только мне' if row['audience'] == 'self' else ALL_USERS
        recipient = 'пользователю' if count % 10 == 1 and count % 100 != 11 else 'пользователям'
        rows = [[(f'Разослать {count} {recipient}', f'brconfirm:{key}')]] if count else []
        rows.extend([[('Выбрать получателей', f'braudience:{key}')], [('Отменить', f'brcancel:{key}')]])
        await self.app.catalogue_screen(chat, f'{audience}\nПолучателей: {count}', self.buttons(rows))

    async def show_report(self, chat, row):
        worker = BroadcastWorker(self.queue, self.app.bot, self.buttons)
        if row['report_id'] is not None:
            await worker.report(row)
            return
        message = await self.app.say(chat, report_text(await self.queue.counts(row['id'])),
                                     worker.report_buttons(row))
        await self.queue.attach_report(row['id'], message.message_id)

    async def callback(self, user, chat, route, argument):
        self.authorize(chat)
        await self.app.svc.authorize(self.app.pool, user)
        if route == 'brlist':
            await self.list(user, chat)
            return
        if route == 'brnew':
            row = await self.queue.draft(chat)
            if row['awaiting_post']:
                await self.request_post(user, chat, row)
            else:
                await self.preview(chat, row)
            return
        value, _, version = argument.partition(':')
        id, revision = UUID(value), int(version) if version else None
        if route == 'brview':
            row = await self.queue.get(chat, id)
            if row['state'] != 'draft':
                await self.show_report(chat, row)
            elif row['awaiting_post']:
                await self.request_post(user, chat, row)
            else:
                await self.preview(chat, row)
        elif route == 'brreplace':
            await self.request_post(user, chat, await self.queue.replace(chat, id, revision))
        elif route == 'braudience':
            row = await self.queue.get(chat, id, revision)
            if row['state'] != 'draft' or row['awaiting_post']:
                raise Rejected(STALE)
            key = f'{id}:{revision}'
            await self.app.catalogue_screen(chat, 'Выберите получателей.', self.buttons([
                [('Только мне', f'brself:{key}')],
                [(ALL_USERS, f'brall:{key}')],
                [('Отменить', f'brcancel:{key}')],
            ]), fresh_panel=True)
        elif route in ('brself', 'brall'):
            row = await self.queue.select_audience(chat, id, revision, 'self' if route == 'brself' else 'all')
            await self.confirm_screen(chat, row)
        elif route == 'brconfirm':
            row = await self.queue.confirm(chat, id, revision)
            if row['state'] == 'draft':
                await self.confirm_screen(chat, row)
            else:
                await self.list(user, chat)
                await self.show_report(chat, row)
        elif route == 'brcancel':
            await self.queue.cancel(chat, id, revision)
            await self.list(user, chat)
        elif route == 'brstop':
            await self.queue.stop(chat, id)
            await self.show_report(chat, await self.queue.get(chat, id))
