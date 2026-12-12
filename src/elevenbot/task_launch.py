"""One durable dispatch boundary shared by registered execution adapters."""

from copy import deepcopy
from dataclasses import dataclass, replace
from typing import Protocol

from .core import Rejected
from .submission import ProviderRefused
from .task_wallet import lock_task_settlement_fence, reserve_task_tokens, settle_task_tokens


def _r123_kind(operation):
    op = str(operation or '').lower()
    if op == 'images.generate' or op.startswith('images.'):
        return 'image'
    if op == 'video' or op.startswith('videos.'):
        return 'video'
    if op == 'audio.generate' or op.startswith('music.'):
        return 'music'
    if op == 'audio.speech' or op.startswith('audio.') or op.startswith('speech.'):
        return 'audio'
    return None


@dataclass
class Outcome:
    kind: str
    value: object
    label: str = ''


class ExecutionAdapter(Protocol):
    def background(self, operation): ...
    async def prepare(self,conn,user,external,quote,update_id): ...
    async def run(self,user,quote,update_id,prepared,on_accepted): ...


class TaskLaunch:
    def __init__(self,pricing,adapters,*,authorize=None):
        self.pricing,self.adapters = pricing,adapters
        self.authorize = authorize

    async def authorize_pilot(self,conn,user,external):
        # Paid pilot eligibility is independent of the Admin Edition session.
        cfg = self.pricing.config
        if cfg.access_mode!='private' or cfg.payments_enabled:
            raise Rejected('Тестовый запуск для этого аккаунта недоступен.')
        await self.pricing.admin(conn,user,external)

    async def authorize_request(self, conn, user, external, request):
        if self.authorize is not None:
            await self.authorize(conn, user, external)
            return
        cfg = self.pricing.config
        if request.provider == 'demo' and getattr(cfg, 'demo_studios_enabled', False):
            from .core import Service
            await Service(self.pricing.pool, cfg).authorize(conn, user)
            linked = await conn.fetchval(
                "SELECT user_id FROM identities WHERE platform='telegram' AND external_id=$1", external
            )
            halted = await conn.fetchval("SELECT halted FROM settings WHERE id=1 FOR SHARE")
            if linked != user or not cfg.generation_enabled or cfg.payments_enabled or halted is not False:
                raise Rejected('Демо-запуск временно недоступен.')
            return
        if cfg.allows_public_image(request.provider, request.model, request.operation):
            from .core import Service
            await Service(self.pricing.pool, cfg).authorize(conn, user)
            linked = await conn.fetchval(
                "SELECT user_id FROM identities WHERE platform='telegram' AND external_id=$1", external
            )
            halted = await conn.fetchval("SELECT halted FROM settings WHERE id=1 FOR SHARE")
            if linked != user or not cfg.generation_enabled or halted is not False:
                raise Rejected('Запуск изображения пока недоступен.')
            return
        await self.authorize_pilot(conn, user, external)

    async def confirm(
        self,
        user,
        external,
        quote_id,
        update_id,
        *,
        progress,
        background,
        defer=None,
        allow_audio_generate=False,
        music_session=None,
        music_pilot=None,
        on_prepare=None,
    ):
        pool = self.pricing.pool

        if allow_audio_generate:
            async with pool.acquire() as conn:
                qmeta = await conn.fetchrow(
                    'SELECT provider, operation FROM task_price_quotes WHERE id=$1 AND user_id=$2',
                    quote_id, user,
                )
            if qmeta is not None and qmeta['operation'] == 'audio.generate':
                from .clodex_music import MusicPilot
                provider = qmeta['provider']
                pilot = self.adapters.get(provider)
                if not isinstance(pilot, MusicPilot) and provider == 'clodex' and isinstance(music_pilot, MusicPilot):
                    pilot = music_pilot
                if isinstance(pilot, MusicPilot) and pilot.owner(external):
                    quote, accepted = await pilot.confirm(
                        self.pricing, user, external, quote_id, update_id, music_session,
                        on_prepare=on_prepare,
                    )
                    return quote, accepted, None

        adapter = prepared = None
        async def validate(conn, request):
            from .model_policy import admitted
            from .model_capabilities import validate_pinned
            from .r114_routing import enforce_launch_allowed
            await enforce_launch_allowed(conn, request)
            if ((not allow_audio_generate and request.operation=='audio.generate')
                    or not await admitted(conn,request.provider,request.model,request.operation)):
                raise Rejected('Модель не допущена к этой операции.')
            await validate_pinned(conn, request, user=user, cfg=self.pricing.config)

        async def prepare(conn,quote):
            nonlocal adapter,prepared
            await self.authorize_request(conn,user,external,quote.request)
            adapter = self.adapters.get(quote.request.provider)
            if adapter is None:
                raise Rejected('Агрегатор недоступен.')
            prepared = await adapter.prepare(conn,user,external,quote,update_id)
            await conn.execute("INSERT INTO task_dispatch VALUES($1,'pending',false)",quote.id)
            wallet_mode = 'demo' if (quote.request.provider == 'demo' and getattr(self.pricing.config, 'demo_studios_enabled', False)) else 'live'
            await reserve_task_tokens(conn,user,quote.id,int(quote.price['total']),mode=wallet_mode)
            if on_prepare is not None:
                await on_prepare(conn, quote)

        quote,accepted = await self.pricing.confirm(user,quote_id,update_id,prepare,live_wallet=True,validate=validate)
        if not accepted:
            return quote,False,None
        request = quote.request
        dispatch_quote = quote
        kind = adapter.background(request.operation)
        wallet_mode = 'demo' if (request.provider == 'demo' and getattr(self.pricing.config, 'demo_studios_enabled', False)) else 'live'

        async def dispatch(on_accepted=None):
            nonlocal dispatch_quote
            claimed = await pool.fetchval("""
                UPDATE task_dispatch SET state='dispatching' WHERE quote_id=$1 AND state='pending'
                RETURNING quote_id
                """,quote.id)
            if not claimed:
                raise Rejected('Задача уже принята. Повтора не будет.')
            from .r114_routing import load_pinned_execution_context
            async with pool.acquire() as conn:
                pinned_ctx = await load_pinned_execution_context(conn, quote.id)
            dispatch_quote = quote
            if pinned_ctx is not None:
                snap = pinned_ctx['snapshot']
                prev_rs = quote.request.routing_snapshot if isinstance(quote.request.routing_snapshot, dict) else {}
                pinned_rs = {
                    **prev_rs,
                    'binding_id': snap['binding_id'],
                    'category': snap['category'],
                    'route_id': snap['route_id'],
                    'route_revision': snap['route_revision'],
                    'provider_config_version': snap['provider_config_version'],
                    'provider_config': pinned_ctx['provider_config'],
                    'selection_reason': snap['selection_reason'],
                    'allow_paid_fallback_after_unknown': False,
                }
                pinned_mv = (
                    {'version': snap['capability_version'], 'schema': deepcopy(snap['capability_schema'])}
                    if snap['capability_version'] is not None else quote.request.model_version
                )
                pinned_req = replace(
                    quote.request,
                    provider=snap['provider'],
                    model=snap['model_id'],
                    operation=snap['operation'],
                    params=deepcopy(snap['normalized_inputs']),
                    model_version=pinned_mv,
                    routing_snapshot=pinned_rs,
                )
                dispatch_quote = replace(quote, request=pinned_req)
            try:
                result = await adapter.run(user,dispatch_quote,update_id,prepared,on_accepted)
            except Exception as error:
                from .providers import UnknownOutcome
                # Zero paid fallback after unknown outcome: UnknownOutcome / transport timeout
                # always transitions to 'uncertain' without retrying or failing over to another provider.
                is_refusal = isinstance(error, ProviderRefused) and not isinstance(error, UnknownOutcome)
                state = 'rejected' if is_refusal else 'uncertain'
                outcome_tag = 'failed' if state == 'rejected' else 'uncertain'
                async with pool.acquire() as conn, conn.transaction():
                    await lock_task_settlement_fence(conn, user_id=user, mode=wallet_mode)
                    await conn.execute('UPDATE task_dispatch SET state=$2 WHERE quote_id=$1',quote.id,state)
                    await settle_task_tokens(conn,quote.id)
                    g_kind = _r123_kind(getattr(dispatch_quote.request, 'operation', None))
                    if g_kind is not None:
                        from . import r123_notifications as r123
                        await r123.try_record_domain_event(
                            conn,
                            event_type=f'generation.{outcome_tag}',
                            kind=g_kind,
                            aggregate_type='task_quote',
                            aggregate_id=str(quote.id),
                            source_key=f'generation:{quote.id}:{outcome_tag}',
                            user_id=user,
                            raw_payload={'quote_id': str(quote.id), 'model_id': getattr(dispatch_quote.request, 'model', None), 'state': state},
                        )
                raise
            async with pool.acquire() as conn, conn.transaction():
                await lock_task_settlement_fence(conn, user_id=user, mode=wallet_mode)
                await conn.execute('UPDATE task_dispatch SET state=$2 WHERE quote_id=$1',
                                   quote.id,'delegated' if kind else 'completed')
                await settle_task_tokens(conn,quote.id)
                if not kind:
                    g_kind = _r123_kind(getattr(dispatch_quote.request, 'operation', None))
                    if g_kind is not None:
                        from . import r123_notifications as r123
                        await r123.try_record_domain_event(
                            conn,
                            event_type='generation.succeeded',
                            kind=g_kind,
                            aggregate_type='task_quote',
                            aggregate_id=str(quote.id),
                            source_key=f'generation:{quote.id}:succeeded',
                            user_id=user,
                            raw_payload={'quote_id': str(quote.id), 'model_id': getattr(dispatch_quote.request, 'model', None)},
                        )
            return result

        async def run():
            if kind:
                return await dispatch(lambda job:background(dispatch_quote.request,kind,job))
            async with progress(request):
                return await dispatch()

        if defer is not None:
            defer(quote, run)
            return quote,True,None
        return quote,True,await run()


async def recover_interrupted(pool):
    # Called once after acquiring the Telegram polling lock. Never replays a POST.
    async with pool.acquire() as conn, conn.transaction():
        await lock_task_settlement_fence(conn)
        rows = await conn.fetch("""
            UPDATE task_dispatch d SET state=CASE
                WHEN d.state='pending' THEN 'interrupted'
                WHEN EXISTS(SELECT 1 FROM video_jobs v WHERE v.id=d.quote_id AND v.provider_id IS NOT NULL)
                  OR EXISTS(SELECT 1 FROM anymodel_image_jobs i WHERE i.update_id=q.update_id
                            AND (i.provider_id IS NOT NULL OR i.status IN ('ready','delivered')))
                  THEN 'delegated'
                WHEN EXISTS(SELECT 1 FROM task_chat_works w WHERE w.quote_id=d.quote_id)
                  OR EXISTS(SELECT 1 FROM task_speech_works s WHERE s.id=d.quote_id AND s.audio IS NOT NULL)
                  OR EXISTS(SELECT 1 FROM image_works i WHERE i.update_id=q.update_id) THEN 'completed'
                ELSE 'uncertain' END,
                recovery_notice=true
            FROM task_price_quotes q WHERE q.id=d.quote_id AND d.state IN ('pending','dispatching')
            RETURNING d.quote_id, d.state, q.user_id, q.operation, q.model_id
            """)
        await settle_task_tokens(conn)
        from . import r123_notifications as r123
        for rec in rows:
            g_kind = _r123_kind(rec['operation'])
            if g_kind is None:
                continue
            tag_map = {'completed': 'succeeded', 'interrupted': 'failed', 'uncertain': 'uncertain'}
            ev_tag = tag_map.get(rec['state'])
            if ev_tag is None:
                continue
            await r123.try_record_domain_event(
                conn,
                event_type=f'generation.{ev_tag}',
                kind=g_kind,
                aggregate_type='task_quote',
                aggregate_id=str(rec['quote_id']),
                source_key=f"generation:{rec['quote_id']}:{ev_tag}",
                user_id=rec['user_id'],
                raw_payload={'quote_id': str(rec['quote_id']), 'model_id': rec['model_id'], 'state': rec['state']},
            )


async def notify_interrupted(pool,bot):
    import asyncio
    from aiogram.exceptions import ClientDecodeError, TelegramAPIError, TelegramRetryAfter
    rows = await pool.fetch("""
        SELECT d.quote_id,d.state,i.external_id,q.request->>'title' AS title
        FROM task_dispatch d JOIN task_price_quotes q ON q.id=d.quote_id
        JOIN users u ON u.id=q.user_id AND NOT u.blocked
        JOIN identities i ON i.user_id=u.id AND i.platform='telegram' AND i.accepted_at IS NOT NULL
        WHERE d.recovery_notice AND d.state IN ('interrupted','uncertain') LIMIT 20
        """)
    for row in rows:
        detail = ('Задача остановлена до отправки после перезапуска.' if row['state']=='interrupted'
                  else 'Исход запуска после перезапуска неизвестен.')
        claimed = await pool.fetchval("""
            UPDATE task_dispatch SET recovery_notice=false WHERE quote_id=$1 AND recovery_notice
            RETURNING true
            """,row['quote_id'])
        if not claimed:
            continue
        try:
            async with asyncio.timeout(8):
                await bot.send_message(row['external_id'],f"⚠️ {row['title']} · {detail} Автоповтора нет.")
        except TelegramRetryAfter as error:
            await pool.execute("UPDATE task_dispatch SET recovery_notice=true WHERE quote_id=$1",row['quote_id'])
            await asyncio.sleep(max(error.retry_after, 1))
            return
        except (ClientDecodeError, TelegramAPIError, TimeoutError):
            # Telegram may have received the message. The task state remains in PostgreSQL.
            pass
