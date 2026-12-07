"""Mini App over the same account and work services as Telegram."""

import asyncio
import hashlib
import hmac
import json
import os
import secrets
import time
from pathlib import Path
from urllib.parse import parse_qsl
from uuid import UUID, uuid4

from .session_security import ORIGINS, bearer, request_scope, scoped_hash

from aiohttp import web

from elevenbot.model_capabilities import FLUX_MODEL, flux_card, veo_card
from elevenbot.providers import catalog
from elevenbot.core import Rejected, ConsentRequired, Service
from elevenbot.library import LibraryItem
from elevenbot.job_timeline import get_timeline

INIT_MAX_AGE = 300
SESSION_SECONDS = 600
WEB_ROOT = Path(__file__).resolve().parents[1] / "frontend"


def verified_identity(raw, bot_token, *, now):
    if not isinstance(raw, str) or len(raw) > 8192 or not bot_token:
        raise ValueError('Invalid Telegram data')
    pairs = parse_qsl(raw, strict_parsing=True, keep_blank_values=True,
                      errors='strict', max_num_fields=32)
    data = dict(pairs)
    if len(data) != len(pairs) or any(
        not key.isascii() or not key.replace('_', '').isalnum() or '\n' in value or '\r' in value
        for key, value in pairs
    ):
        raise ValueError('Invalid Telegram fields')
    supplied = data.pop('hash', '')
    message = '\n'.join(f'{key}={value}' for key, value in sorted(data.items()))
    key = hmac.digest(b'WebAppData', bot_token.encode(), 'sha256')
    expected = hmac.digest(key, message.encode(), 'sha256')
    if len(supplied) != 64 or not hmac.compare_digest(expected, bytes.fromhex(supplied)):
        raise ValueError('Invalid Telegram signature')
    age = now - int(data.get('auth_date', '0'))
    if not -30 <= age <= INIT_MAX_AGE:
        raise ValueError('Expired Telegram data')
    user = json.loads(data.get('user', 'null'))
    external = user.get('id') if isinstance(user, dict) else None
    if type(external) is not int or not 0 < external < 2**52:
        raise ValueError('Invalid Telegram user')
    return external, expected


def token_hash(token):
    return hashlib.sha256(token.encode()).digest()


def session_json(raw):
    """Reject ambiguous request objects and non-JSON numeric constants."""
    def fields(pairs):
        result = dict(pairs)
        if len(result) != len(pairs):
            raise ValueError('Duplicate session field')
        return result

    def constant(value):
        raise ValueError('Invalid JSON constant')

    try:
        return json.loads(raw, object_pairs_hook=fields, parse_constant=constant)
    except RecursionError:
        raise ValueError('Invalid session JSON nesting') from None


@web.middleware
async def headers(request, handler):
    try:
        response = await handler(request)
    except web.HTTPException as error:
        response = web.Response(status=error.status, body=error.body, headers=error.headers)
    response.headers['Cache-Control'] = 'no-store'
    response.headers['X-Content-Type-Options'] = 'nosniff'
    response.headers['Referrer-Policy'] = 'no-referrer'
    response.headers['Content-Security-Policy'] = (
        "default-src 'none'; script-src 'self' https://telegram.org; connect-src 'self'; "
        "style-src 'self'; img-src 'self' blob:; media-src blob:; base-uri 'none'; form-action 'none'"
    )
    return response


def create_app(pool, cfg, *, view=None, job_scheduler=None):
    service = Service(pool, cfg)
    from elevenbot.telegram import TelegramApp, STORE_SECTIONS, anymodel_available
    view = view if view is not None else TelegramApp(pool, cfg, None)
    app = web.Application(client_max_size=12 * 1024, middlewares=[headers])
    # Research-only named-app transition: no routes unless explicit confirmed,
    # expiring private/unpaid configuration is supplied. Never authenticates.
    from .launch_transition import register_launch_transition
    register_launch_transition(app, cfg)

    async def health(request):
        try:
            healthy = await pool.fetchval('SELECT 1') == 1
        except Exception:
            healthy = False
        return web.json_response({'status': 'ok' if healthy else 'unavailable'}, status=200 if healthy else 503)

    @web.middleware
    async def origin_guard(request, handler):
        is_payment_callback = (
            request.method == 'POST'
            and request.path.startswith('/api/v1/payments/')
            and request.path.endswith('/callbacks')
        )
        if request.path.startswith('/api/') and not is_payment_callback:
            request['session_scope'] = request_scope(request)
        try:
            return await handler(request)
        except (OSError, TimeoutError):
            raise web.HTTPServiceUnavailable() from None
        except Exception as error:
            import asyncpg
            if isinstance(error, asyncpg.PostgresError):
                raise web.HTTPServiceUnavailable() from None
            raise

    from .r1_access import r1_errors
    app.middlewares.extend([r1_errors,origin_guard])

    async def login(request):
        try:
            body = await request.json(loads=session_json)
            r1 = request.headers.get('X-Contract-Version') == 'r1'
            proof_key = 'launch_proof' if r1 else 'initData'
            allowed = {proof_key, 'terms_version', 'documents', 'requested_scope', 'origin'}
            if not isinstance(body, dict) or set(body) - allowed:
                raise ValueError('Invalid session fields')
            scope = request['session_scope']
            if body.get('requested_scope', scope) != scope:
                raise web.HTTPForbidden(text='SCOPE_DENIED')
            if body.get('origin', ORIGINS[scope]) != ORIGINS[scope]:
                raise web.HTTPForbidden(text='ORIGIN_DENIED')
            if r1 and not {'launch_proof', 'requested_scope', 'origin'} <= body.keys():
                raise ValueError('Missing session fields')
            external, signed = verified_identity(body.get(proof_key), cfg.token, now=time.time())
        except (AttributeError, ValueError):
            raise web.HTTPUnauthorized(text='Откройте приложение заново из Telegram.') from None
        token = secrets.token_urlsafe(32)
        async with pool.acquire() as conn, conn.transaction():
            from elevenbot.admission import is_admitted
            from elevenbot.admin_authority import current_capabilities
            # No shared admission lock may precede a new-identity writer lock:
            # two concurrent signed first logins would otherwise upgrade-deadlock.
            known=await conn.fetchval("SELECT user_id FROM identities WHERE platform='telegram' AND external_id=$1",external)
            if known is None and (body.get('documents') is not None or body.get('terms_version') is not None):
                await conn.execute('SELECT r1_lock_identity()')
            if not await is_admitted(conn, cfg, external):
                raise web.HTTPForbidden(text='Доступ к закрытому пилоту ограничен.')
            user = await conn.fetchval(
                "SELECT user_id FROM identities WHERE platform='telegram' AND external_id=$1", external
            )
            needs_consent = user is None or not await service.has_current_consent(conn, user)
            # Consent can be presented without creating a phantom account or
            # consuming its signed launch proof. The same proof is then exchanged
            # atomically with identity creation and versioned consent acceptance.
            if needs_consent:
                shown = await service.consent_documents(conn)
                offered = body.get('documents',body.get('terms_version'))
                if offered is None or (not isinstance(offered,list) and offered not in (shown['version'],'1')):
                    return web.json_response(shown, status=428)
            try:
                if user is None:
                    user = await service.identity(external, connection=conn)
                await service.authorize(conn, user, terms=False)
            except Rejected:
                raise web.HTTPForbidden(text='Доступ временно ограничен.') from None
            authority = await current_capabilities(conn, user)
            if scope == 'admin' and authority is None:
                raise web.HTTPForbidden(text='SCOPE_DENIED')
            await conn.execute('DELETE FROM miniapp_sessions WHERE expires_at<=now()')
            created = await conn.fetchval(
                """INSERT INTO miniapp_sessions(token_hash,init_hash,user_id,expires_at) VALUES($1,$2,$3,now()+$4*interval '1 second')
                   ON CONFLICT(init_hash) DO NOTHING RETURNING expires_at""",
                scoped_hash(token, scope), signed, user, SESSION_SECONDS
            )
            if not created:
                if r1:
                    raise web.HTTPConflict(text='SESSION_REPLAY')
                raise web.HTTPUnauthorized(text='Откройте приложение заново из Telegram.')
            if needs_consent:
                try:
                    await service.accept(user, offered, connection=conn, channel='user_app')
                except ConsentRequired:
                    # The transaction must roll back identity/session creation on stale proof.
                    raise web.HTTPConflict(text='LEGAL_VERSION_CHANGED') from None
                except Rejected:
                    raise web.HTTPForbidden() from None
            if getattr(cfg, 'demo_studios_enabled', False):
                from elevenbot.demo_studios import ensure_demo_wallet_grant
                await ensure_demo_wallet_grant(conn, cfg, user)
            from elevenbot.r108_activity import record_event
            await record_event(conn,user,'app','app.launch','app:'+str(uuid4()))
        observe_owner_session(external, scope, authority)
        if r1:
            return web.json_response({'data': {
                'token': token, 'scope': scope,
                'expires_at': created.isoformat(),
                'actor': actor_dto(user, external, authority, scope),
            }, 'request_id': request['r1_request_id']}, status=201)
        return web.json_response({'token': token, 'expires_in': SESSION_SECONDS})

    def session_token(request):
        return bearer(request)

    def actor_dto(user, external, authority, scope):
        return {'user_id': str(user), 'telegram_id': str(external),
                'admin': authority is not None,
                'protected_owner': bool(authority and authority.get('protected_owner', False)),
                'admitted': True, 'consent_current': True, 'scope': scope}

    async def account(request, connection=None):
        token = session_token(request)
        if connection is None:
            async with pool.acquire() as conn:
                return await account(request, conn)
        conn = connection
        user = await conn.fetchval(
            'SELECT user_id FROM miniapp_sessions WHERE token_hash=$1 AND expires_at>now() AND NOT revoked FOR SHARE',
            scoped_hash(token, request['session_scope'])
        )
        if user is None:
            raise web.HTTPUnauthorized()
        external = await conn.fetchval("SELECT external_id FROM identities WHERE platform='telegram' AND user_id=$1",user)
        from elevenbot.admission import is_admitted
        from elevenbot.admin_authority import current_capabilities
        if not await is_admitted(conn, cfg, external):
            raise web.HTTPForbidden()
        if request['session_scope'] == 'admin' and await current_capabilities(conn, user) is None:
            raise web.HTTPForbidden(text='SCOPE_DENIED')
        try:
            await service.authorize(conn, user,terms=request.path not in ('/api/v1/consents', '/api/v1/consents/revoke', '/api/v1/legal/export'))
        except ConsentRequired:
            raise web.HTTPPreconditionRequired(text='CONSENT_REQUIRED') from None
        except Rejected:
            raise web.HTTPForbidden() from None
        return user

    async def admin_capabilities(request):
        import asyncpg
        from elevenbot.admin_authority import current_capabilities
        try:
            user = await account(request)
            async with pool.acquire() as conn:
                capability = await current_capabilities(conn, user)
        except (asyncpg.PostgresError, OSError, TimeoutError):
            raise web.HTTPServiceUnavailable() from None
        if capability is None:
            raise web.HTTPForbidden()
        return web.json_response(capability)

    async def operations_report(request):
        import asyncpg
        from datetime import datetime
        from elevenbot.admin_authority import current_capabilities, has_capability
        from elevenbot.operations_read_model import read_operations_report
        try:
            user = await account(request)
            async with pool.acquire() as conn:
                authority = await current_capabilities(conn, user)
            if not has_capability(authority, 'operations.read'):
                raise web.HTTPForbidden()
            try:
                start = datetime.fromisoformat(request.query['start'])
                end = datetime.fromisoformat(request.query['end'])
                limit = int(request.query.get('limit', '100'))
                report = await read_operations_report(pool, start, end,
                    timezone_name=request.query.get('timezone', 'UTC'), limit=limit)
            except (KeyError, ValueError, OverflowError):
                raise web.HTTPBadRequest() from None
        except (asyncpg.PostgresError, OSError, TimeoutError):
            raise web.HTTPServiceUnavailable() from None
        return web.json_response(report)

    async def statistics(request):
        from elevenbot.admin_authority import current_capabilities, has_capability
        from elevenbot.r108_statistics import read_statistics
        from zoneinfo import ZoneInfoNotFoundError
        user = await account(request)
        async with pool.acquire() as conn, conn.transaction(isolation='repeatable_read', readonly=True):
            await conn.execute("SET LOCAL statement_timeout='5s'")
            if not has_capability(await current_capabilities(conn,user,lock=False),'operations.read'):
                raise web.HTTPForbidden()
            # Current ADMIN membership itself admits this actor. Recheck session
            # and consent in the same read-only snapshot as the aggregates.
            from elevenbot.consent import is_current
            live_session=await conn.fetchval('SELECT EXISTS(SELECT 1 FROM miniapp_sessions WHERE token_hash=$1 AND user_id=$2 AND expires_at>now() AND NOT revoked)',scoped_hash(session_token(request),'admin'),user)
            if not live_session or not await is_current(conn,user):
                raise web.HTTPForbidden()
            try:
                result = await read_statistics(conn,request.query)
            except (ValueError,ZoneInfoNotFoundError):
                raise web.HTTPUnprocessableEntity(text='INVALID_INPUT') from None
            except (OverflowError,RuntimeError):
                raise web.HTTPServiceUnavailable() from None
        return web.json_response({'data':result,'request_id':request['r1_request_id']})

    async def operations_objects(request):
        import asyncpg
        from elevenbot.operations_objects import OperationsDenied, read_objects

        try:
            actor = await account(request)
            async with pool.acquire() as conn, conn.transaction(isolation='repeatable_read'):
                result = await read_objects(conn, actor, view.providers, request.match_info['section'],
                    object_id=request.query.get('id'), offset=request.query.get('offset', 0),
                    limit=request.query.get('limit', 20))
        except OperationsDenied:
            raise web.HTTPForbidden() from None
        except KeyError:
            raise web.HTTPNotFound() from None
        except ValueError:
            raise web.HTTPBadRequest() from None
        except (asyncpg.PostgresError, OSError, TimeoutError):
            raise web.HTTPServiceUnavailable() from None
        if result is None:
            raise web.HTTPNotFound()
        return web.json_response(result)

    async def admin_model_visibility(request):
        import asyncpg
        from elevenbot import model_visibility as visibility

        session_token(request)
        try:
            if request.method == 'POST':
                async with pool.acquire() as conn:
                    await visibility.authorize(conn, await account(request, conn))
                body = await request.json()
            async with pool.acquire() as conn, conn.transaction():
                actor = await account(request, conn)
                if request.method in ('GET', 'HEAD'):
                    result = {'models': await visibility.list_models(conn, actor)}
                else:
                    keys = [body[key] for key in ('provider', 'model_id', 'operation', 'visibility')]
                    rollback_of = body.get('rollback_of')
                    if request.match_info['action'] == 'preview':
                        result = await visibility.preview(conn, actor, *keys, rollback_of=rollback_of)
                    else:
                        result = await visibility.confirm(conn, actor, *keys, body['expected_version'],
                            UUID(body['request_id']), rollback_of=rollback_of)
        except visibility.VisibilityDenied:
            raise web.HTTPForbidden() from None
        except visibility.MissingModel:
            raise web.HTTPNotFound(text='Модель недоступна.') from None
        except visibility.VisibilityConflict:
            raise web.HTTPConflict(text='Настройка изменилась. Запросите новый предпросмотр.') from None
        except (KeyError, TypeError, ValueError, AttributeError):
            raise web.HTTPBadRequest() from None
        except (asyncpg.PostgresError, OSError, TimeoutError):
            raise web.HTTPServiceUnavailable() from None
        return web.json_response(result)

    async def admin_flux_tariff(request):
        import asyncpg
        from elevenbot import fixture_tariff

        session_token(request)
        try:
            if request.method == 'POST':
                async with pool.acquire() as conn:
                    await fixture_tariff.authorize(conn, await account(request, conn))
                body = await request.json()
                confirm = request.match_info['action'] == 'confirm'
                required = {'amount', 'expected_version', 'request_id'} if confirm else {'amount'}
                if not isinstance(body, dict) or not required <= body.keys() <= required | {'rollback_of'}:
                    raise ValueError('Invalid tariff fields')
            async with pool.acquire() as conn, conn.transaction():
                actor = await account(request, conn)
                if request.method in ('GET', 'HEAD'):
                    result = await fixture_tariff.get(conn, actor)
                elif confirm:
                    result = await fixture_tariff.confirm(conn, actor, body['amount'], body['expected_version'],
                        UUID(body['request_id']), rollback_of=body.get('rollback_of'))
                else:
                    result = await fixture_tariff.preview(conn, actor, body['amount'], rollback_of=body.get('rollback_of'))
        except fixture_tariff.TariffDenied:
            raise web.HTTPForbidden(text='Тестовый тариф доступен только владельцу стенда.') from None
        except fixture_tariff.TariffConflict:
            raise web.HTTPConflict(text='Версия или состояние тарифа изменились. Откройте новый предпросмотр.') from None
        except (TypeError, ValueError, AttributeError):
            raise web.HTTPBadRequest() from None
        except (asyncpg.PostgresError, OSError, TimeoutError):
            raise web.HTTPServiceUnavailable() from None
        return web.json_response(result)

    def support_json(value):
        # Support DTOs contain only database timestamps, UUIDs and bounded text.
        return web.json_response(value, dumps=lambda item: json.dumps(item, default=str))

    async def owner_support(request):
        from elevenbot.support_tickets import SupportTickets
        user = await account(request)
        subject = await pool.fetchval("SELECT external_id FROM identities WHERE platform='telegram' AND user_id=$1",user)
        support = SupportTickets(pool,cfg)
        try:
            if request.method=='POST':
                body=await request.json()
                if not isinstance(body,dict):
                    raise ValueError()
                result=await support.create(subject,UUID(body['request_id']),body['text'],
                                            attachment=body.get('attachment'))
            elif 'ticket_id' in request.query:
                result=await support.read(subject,UUID(request.query['ticket_id']))
            else:
                result=await support.list(subject)
        except Rejected as error:
            if request.method=='GET':
                raise web.HTTPNotFound() from None
            raise web.HTTPBadRequest(text=str(error)) from None
        except (KeyError, TypeError, ValueError):
            raise web.HTTPBadRequest() from None
        return support_json(result)

    async def support_inbox(request):
        import asyncpg
        from elevenbot.support_tickets import operator_inbox
        from elevenbot.admin_authority import current_capabilities, has_capability
        try:
            async with pool.acquire() as conn, conn.transaction(isolation='repeatable_read'):
                actor=await account(request,conn)
                if not has_capability(await current_capabilities(conn,actor),'support.operate'):
                    raise web.HTTPForbidden()
                try:
                    ticket=UUID(request.query['ticket_id']) if 'ticket_id' in request.query else None
                except ValueError:
                    raise web.HTTPBadRequest() from None
                result=await operator_inbox(conn,ticket)
                if result is None:
                    raise web.HTTPNotFound()
        except (asyncpg.PostgresError,OSError,TimeoutError):
            raise web.HTTPServiceUnavailable() from None
        return support_json(result)

    async def support_reply(request):
        import asyncpg
        from elevenbot.support_tickets import operator_reply
        try:
            async with pool.acquire() as conn, conn.transaction():
                actor = await account(request, conn)
                await conn.execute('SELECT r1_lock_authority()')
                from elevenbot.admin_authority import current_capabilities, has_capability
                if not has_capability(await current_capabilities(conn, actor), 'support.operate'):
                    raise web.HTTPForbidden()
                try:
                    body = await request.json()
                    if not isinstance(body, dict) or body.get('attachment') is not None:
                        raise ValueError()
                    ticket = UUID(body['ticket_id'])
                    operation = UUID(body['request_id'])
                    result = await operator_reply(conn, actor, ticket, operation, body['text'])
                except (KeyError, TypeError, ValueError, Rejected):
                    raise web.HTTPBadRequest() from None
                if result is None:
                    raise web.HTTPNotFound()
        except (asyncpg.PostgresError, OSError, TimeoutError):
            raise web.HTTPServiceUnavailable() from None
        return web.json_response({'reply_id': str(result)})

    async def wallet(request):
        user = await account(request)
        row = await service.wallet(user)
        return web.json_response({key: str(row[key]) for key in ('available', 'reserved')})

    async def profile(request):
        session_token(request)
        async with pool.acquire() as conn, conn.transaction():
            user = await account(request, conn)
            subject = await conn.fetchval(
                "SELECT external_id FROM identities WHERE platform='telegram' AND user_id=$1", user
            )
            documents = await service.consent_documents(conn)
        return web.json_response({
            'telegram_id': str(subject),
            'terms_accepted': True,
            'documents': documents,
        })

    async def referral(request):
        user = await account(request)
        from elevenbot.referrals import referral_link
        info = await service.referral_info(user)
        link = referral_link(cfg.bot_username, info['code'])
        if link:
            info['link'] = link
        return web.json_response(info)

    async def referral_finances(request):
        from elevenbot.referrals import own_finances
        user = await account(request)
        try:
            page = int(request.query.get('page', '0'))
            return web.json_response(await own_finances(service, user, page))
        except ValueError:
            raise web.HTTPBadRequest() from None

    async def music_access(user):
        if not cfg.clodex_music_owner:
            return False
        chat = await pool.fetchval("SELECT external_id FROM identities WHERE platform='telegram' AND user_id=$1", user)
        return await view.music.miniapp_access(pool, chat)

    async def library_media_access(user, work):
        # A USER library never inherits a legacy Admin Edition music capability.
        prov = work['model']['provider']
        if prov == 'demo' and getattr(cfg, 'demo_studios_enabled', False):
            return work
        if (work['kind']=='music' and work['media']['state']=='available'
                and (prov!=view.music.provider or not await music_access(user))):
            work['media']={'state':'restricted','download_path':None}
        return work

    async def music_providers_for(user):
        provs = []
        if await music_access(user):
            provs.append(view.music.provider)
        if getattr(cfg, 'demo_studios_enabled', False):
            provs.append('demo')
        return provs

    async def catalogue(request):
        from elevenbot.r114_routing import OP_TO_CATEGORY, catalogue_enrichment
        user = await account(request)
        rows = []
        row_providers = []
        availability = {}
        async with pool.acquire() as conn:
            enrichment = await catalogue_enrichment(conn)
        categories = enrichment['categories']
        by_model = enrichment['by_model']
        try:
            snap = view.catalogue_snapshot()
        except Rejected:
            snap = None
        label = view.provider_title(None, 'clodex')
        availability[label] = snap is not None
        if snap is not None:
            veo_titles = {}
            pilot = False
            if view.video.enabled() or cfg.speech_pilot:
                external = await pool.fetchval("SELECT external_id FROM identities WHERE platform='telegram' AND user_id=$1", user)
                try:
                    await view.launch.authorize_pilot(pool, user, external)
                except Rejected:
                    pass
                else:
                    pilot = True
            if pilot and view.video.enabled():
                veo_titles = {model: 'Veo 3.1 · '+label for model,label,_ in
                                  (await view.admitted_veo_modes(snap)).values()}
            for section, (_, operation) in STORE_SECTIONS.items():
                for index in await view.store_models(snap, section, None):
                    item = snap['models'][index]
                    row = dict(aggregator=label,id=item['id'],title=item['title'],operation=operation)
                    if item['id'] == FLUX_MODEL and operation == 'images.generate' and view.public_clodex_image(FLUX_MODEL, operation):
                        card = await flux_card(pool)
                        if card:
                            row['image_card'] = card
                    if operation == 'video' and item['id'] in veo_titles:
                        card = await veo_card(pool, item['id'])
                        if card:
                            row.update(title=veo_titles[item['id']], video_card=card)
                    if pilot and cfg.speech_pilot and operation == 'audio.speech' and view.model_can_run(item, operation):
                        voices = [voice['task_speech_capability'] for voice in catalog(cfg)]
                        row['speech_card'] = {'model': cfg.clodex_model, 'voices': voices}
                    rows.append(row)
                    row_providers.append('clodex')

        if anymodel_available(cfg):
            label = view.provider_title(None, 'anymodel')
            try:
                snap = view.anymodel_snapshot(None)
            except Rejected:
                snap = None
            ready = view.anymodel_catalogue_ready(snap)
            availability[label] = ready
            if ready:
                approved = {(row['model_id'], row['operation']) for row in await view.models.list('anymodel')}
                for item in snap['models']:
                    if item['availability'] == 'key_available':
                        for operation in item['operations']:
                            if (item['id'], operation) in approved:
                                rows.append(dict(aggregator=label,id=item['id'],title=item['title'],operation=operation))
                                row_providers.append('anymodel')
        if view.music.enabled() and await music_access(user):
            rows.append(dict(aggregator='CLODEX', id=view.music.model, title=view.music.title, operation='audio.generate',
                             music_card={'used': await view.music.used(user)}))
            row_providers.append('clodex')
        if getattr(cfg, 'demo_studios_enabled', False):
            availability['DEMO (тест)'] = True
            async with pool.acquire() as conn:
                demo_rows = await conn.fetch(
                    """SELECT provider, model_id, operation, title
                       FROM approved_models
                       WHERE provider='demo' AND visibility='VISIBLE'
                       ORDER BY binding_id ASC"""
                )
            for dr in demo_rows:
                rows.append(dict(
                    aggregator='DEMO (тест)',
                    id=dr['model_id'],
                    title=dr['title'],
                    operation=dr['operation'],
                    demo=True,
                ))
                row_providers.append('demo')

        enriched_rows = []
        for row, prov in zip(rows, row_providers):
            meta = by_model.get((prov, row['id'], row['operation']))
            cat = meta['category'] if meta else OP_TO_CATEGORY.get(row['operation'])
            if cat in categories and not categories[cat]['enabled']:
                continue
            if meta is not None:
                if not meta['provider_enabled']:
                    continue
                row['binding_id'] = meta['binding_id']
                row['category'] = meta['category']
                if meta['capability_version'] is not None:
                    row['capability_version'] = meta['capability_version']
                if meta['input_schema'] is not None:
                    row['input_schema'] = meta['input_schema']
            elif cat is not None:
                row['category'] = cat
            enriched_rows.append(row)
        # fal is restricted in the bot to its owner's active Admin Edition.
        # A regular HTTP session never inherits that privilege.
        from .r117_studios import enrich_catalogue_payload
        return web.json_response(enrich_catalogue_payload(enriched_rows, availability, categories, sort_models=False))

    async def history(request):
        user = await account(request)
        if request.headers.get('X-Contract-Version', '').strip().lower() == 'r1':
            from .r117_studios import StudioApiError, _wrap_studio_error, request_id_for, works_list_payload
            rid = request_id_for(request)
            try:
                m_provs = await music_providers_for(user) if getattr(cfg, 'demo_studios_enabled', False) else None
                data = await works_list_payload(
                    pool, service, view, user, request.query, music_access, library_media_access,
                    is_r1=True, music_providers=m_provs,
                )
                return web.json_response(data, headers={'X-Request-ID': rid})
            except StudioApiError as exc:
                return _wrap_studio_error(rid, exc, is_r1=True)
        if 'kind' in request.query:
            from elevenbot.r106_library import LibraryError
            try:
                if set(request.query)-{'kind','cursor','limit'}:
                    raise ValueError()
                data = await service.library_page(user, request.query['kind'], request.query.get('cursor'), int(request.query.get('limit','5')))
                data['items']=[await library_media_access(user,work) for work in data['items']]
            except LibraryError as error:
                return web.json_response({'error':{'code':'LIBRARY_ERROR','message':str(error)}},status=error.status)
            except ValueError:
                raise web.HTTPUnprocessableEntity() from None
            return web.json_response(data)
        try:
            page = int(request.query.get('page', '0'))
            if not 0 <= page <= 10000:
                raise ValueError()
        except ValueError:
            raise web.HTTPBadRequest() from None
        extra_music = {'music_providers': await music_providers_for(user)} if getattr(cfg, 'demo_studios_enabled', False) else {}
        rows = await service.history(user, page * 10, include_pending_tasks=True,
                                     include_music=await music_access(user),
                                     **extra_music)
        return web.json_response({'works': [LibraryItem.from_history(row).as_dict() for row in rows]})

    async def library_metadata(request):
        from elevenbot.r106_library import LibraryError
        user = await account(request)
        try:
            work=await service.library_work(user,request.match_info['kind'],request.match_info['id'])
            return web.json_response(await library_media_access(user,work))
        except LibraryError as error:
            return web.json_response({'error':{'code':'LIBRARY_ERROR','message':str(error)}},status=error.status)

    async def library_repeat(request):
        from elevenbot.r106_library import LibraryError
        user = await account(request)
        try:
            return web.json_response(await service.library_repeat(user,request.match_info['kind'],request.match_info['id']))
        except LibraryError as error:
            return web.json_response({'error':{'code':'LIBRARY_ERROR','message':str(error)}},status=error.status)

    async def library_requote(request):
        from elevenbot.r106_library import LibraryError
        from elevenbot.r106_telegram_library import requote_library_draft
        user = await account(request)
        try:
            work = await service.library_work(user,request.match_info['kind'],request.match_info['id'])
            draft = await request.json()
            if not isinstance(draft,dict) or draft.get('binding_id')!=work['model']['binding_id'] or draft.get('category')!=work['kind']:
                raise ValueError()
            external = await pool.fetchval("SELECT external_id FROM identities WHERE platform='telegram' AND user_id=$1",user)
            estimate = await requote_library_draft(view,user,external,draft)
            return web.json_response({'quote_id':str(estimate.id),'price':estimate.price},status=201)
        except LibraryError as error:
            return web.json_response({'error':{'code':'LIBRARY_ERROR','message':str(error)}},status=error.status)
        except (ValueError,TypeError):
            raise web.HTTPUnprocessableEntity() from None
        except Rejected as error:
            # An unsupported model/quote is not loss of the user's account access.
            return web.json_response({'error':{'code':'REPEAT_UNAVAILABLE','message':str(error)}},status=422)

    async def timeline(request):
        user = await account(request)
        try:
            data = await get_timeline(pool, service, user, request.match_info['kind'], request.match_info['id'])
        except Rejected:
            raise web.HTTPNotFound() from None
        return web.json_response(data)

    async def result(request):
        user = await account(request)
        kind = request.match_info['kind']
        if kind in ('image','video','audio','music'):
            from elevenbot.r106_library import LibraryError, media_type
            try:
                if kind=='music':
                    work=await service.library_work(user,kind,request.match_info['id'])
                    prov = work['model']['provider']
                    demo_music_ok = (prov == 'demo' and getattr(cfg, 'demo_studios_enabled', False))
                    if not demo_music_ok and (prov!=view.music.provider or not await music_access(user)):
                        raise web.HTTPNotFound()
                media = await service.library_media(user,kind,request.match_info['id'])
            except LibraryError as error:
                if error.status == 404:
                    raise web.HTTPNotFound() from None
                return web.json_response({'error':{'code':'MEDIA_UNAVAILABLE','message':str(error)}},status=error.status)
            # Keep the existing download filename contract for old callers.
            suffix = ({'result.jpg':'jpg','result.bin':'bin'}.get(media['filename'],'png')
                      if kind=='image' else 'mp4' if kind=='video' else 'mp3')
            is_demo_media = bool(media.get('demo') or str(media.get('filename', '')).startswith('demo'))
            dl_name = f'demo-{kind}.{suffix}' if is_demo_media else f'darkflow.{suffix}'
            resp_headers = {'Content-Disposition': f'attachment; filename="{dl_name}"'}
            if is_demo_media:
                resp_headers['X-Demo-Result'] = 'true'
            return web.Response(body=media['data'],content_type=media_type(media['data']),headers=resp_headers)
        try:
            work_id = UUID(request.match_info['id'])
            if kind == 'music':
                if not await music_access(user):
                    raise web.HTTPNotFound()
                data = await view.music.work(user, work_id)
                suffix = 'mp3'
            elif kind == 'chat':
                data = (await service.chat_work(user, work_id)).encode()
                suffix = 'txt'
            else:
                method, suffix = {'image': (service.image_work, 'png'),
                                  'audio': (service.audio_work, 'mp3'),
                                  'video': (service.video_work, 'mp4')}[kind]
                row = await method(user, work_id)
                data = row[kind]
                if kind == 'image':
                    suffix = {'result.jpg': 'jpg', 'result.bin': 'bin'}.get(row['filename'], 'png')
        except (KeyError, ValueError, Rejected):
            raise web.HTTPNotFound() from None
        return web.Response(body=data, content_type='application/octet-stream',
                            headers={'Content-Disposition': f'attachment; filename="darkflow.{suffix}"'})

    async def read_session(request):
        from elevenbot.admin_authority import current_capabilities
        async with pool.acquire() as conn, conn.transaction():
            user = await account(request, conn)
            external = await conn.fetchval("SELECT external_id FROM identities WHERE platform='telegram' AND user_id=$1", user)
            authority = await current_capabilities(conn, user)
        return web.json_response({'data': actor_dto(user, external, authority, request['session_scope']), 'request_id': request['r1_request_id']})

    async def logout(request):
        # Revocation is idempotent and remains available after admission/role loss.
        token = session_token(request)
        await pool.execute('UPDATE miniapp_sessions SET revoked=true WHERE token_hash=$1',
                           scoped_hash(token, request['session_scope']))
        return web.Response(status=204)

    async def settings(request):
        user = await account(request)
        if request.method == 'PUT':
            try:
                body = await request.json()
            except ValueError:
                raise web.HTTPBadRequest() from None
            if not isinstance(body, dict) or set(body) != {'theme'} or body['theme'] not in ('dark', 'light'):
                raise web.HTTPBadRequest()
            theme = await pool.fetchval(
                'UPDATE users SET miniapp_theme=$2 WHERE id=$1 AND NOT blocked RETURNING miniapp_theme',
                user, body['theme'])
        else:
            theme = await pool.fetchval(
                'SELECT miniapp_theme FROM users WHERE id=$1 AND NOT blocked', user)
        if theme is None:
            raise web.HTTPForbidden()
        return web.json_response({'theme': theme})

    async def asset(request):
        scope = request_scope(request)
        name = request.match_info.get('asset', 'admin.html' if scope == 'admin' else 'index.html')
        if name in ('admin.html', 'admin.js', 'r114-routing.js', 'r115-tariffs.js', 'r119-gateways.js', 'r120-manual-credit.js', 'r122-support-admin.js', 'r123-notifications.js', 'r118-referrals-admin.js') and scope != 'admin':
            raise web.HTTPNotFound()
        mime = {'index.html': ('index.html', 'text/html'), 'admin.html': ('admin.html', 'text/html'),
                'admin.js': ('admin.js', 'text/javascript'), 'r114-routing.js': ('r114-routing.js', 'text/javascript'),
                'r115-tariffs.js': ('r115-tariffs.js', 'text/javascript'),
                'r119-gateways.js': ('r119-gateways.js', 'text/javascript'),
                'r120-manual-credit.js': ('r120-manual-credit.js', 'text/javascript'),
                'r122-support-admin.js': ('r122-support-admin.js', 'text/javascript'),
                'r123-notifications.js': ('r123-notifications.js', 'text/javascript'),
                'r122-support-user.js': ('r122-support-user.js', 'text/javascript'),
                'r117-studios-user.js': ('r117-studios-user.js', 'text/javascript'),
                'r118-referrals-admin.js': ('r118-referrals-admin.js', 'text/javascript'),
                'r118-referrals-user.js': ('r118-referrals-user.js', 'text/javascript'),
                'r124-user-sections.js': ('r124-user-sections.js', 'text/javascript'),
                'shell.js': ('shell.js', 'text/javascript'), 'app.js': ('app.js', 'text/javascript'),
                'style.css': ('style.css', 'text/css'), 'legal-view.js': ('legal-view.js','text/javascript'),
                'campaign-click.js': ('campaign-click.js','text/javascript'),
                'darkflow-banner.png': ('assets/darkflow-banner.png', 'image/png')}
        if name not in mime:
            raise web.HTTPNotFound()
        path, content_type = mime[name]
        return web.Response(body=await asyncio.to_thread((WEB_ROOT / path).read_bytes),
                            content_type=content_type)

    app.router.add_get('/', asset)
    app.router.add_get('/healthz', health)
    from .native_probe import register_native_probe
    observe_owner_session = register_native_probe(app, pool, cfg, verified_identity)
    app.router.add_get('/assets/{asset}', asset)
    app.router.add_get('/api/v1/session', read_session)
    app.router.add_post('/api/v1/session', login)
    app.router.add_delete('/api/v1/session', logout)
    app.router.add_get('/api/v1/catalogue', catalogue)
    app.router.add_get('/api/v1/wallet', wallet)
    app.router.add_get('/api/v1/profile', profile)
    from .r1_access import register_access_routes
    register_access_routes(app,pool,cfg,account)
    from .r109_communications import register_communications
    register_communications(app,pool,cfg,account)
    from .r110_polls import register_polls
    register_polls(app,pool,cfg,account)
    from .r112_providers import register_providers
    register_providers(app,pool,cfg,account,getattr(view,'providers',None))
    from .r114_routing import register_r114_routing
    register_r114_routing(app, pool, cfg, account)
    from .r115_tariffs import register_r115_tariffs
    register_r115_tariffs(app, pool, cfg, account)
    from .r119_gateways import register_r119_gateways
    register_r119_gateways(app, pool, cfg, account, view)
    from .r111_campaigns import register_clicks
    register_clicks(app,pool,cfg,account)
    from .r121_legal import register_legal
    register_legal(app,pool,cfg,account)
    app.router.add_get('/api/v1/admin/capabilities', admin_capabilities)
    app.router.add_get('/api/v1/admin/statistics', statistics)
    app.router.add_get('/api/v1/admin/model-visibility', admin_model_visibility)
    app.router.add_post('/api/v1/admin/model-visibility/{action:preview|confirm}', admin_model_visibility)
    app.router.add_get('/api/v1/admin/flux-tariff', admin_flux_tariff)
    app.router.add_post('/api/v1/admin/flux-tariff/{action:preview|confirm}', admin_flux_tariff)
    app.router.add_get('/api/v1/admin/operations', operations_report)
    app.router.add_get('/api/v1/admin/objects/{section}', operations_objects)
    from .r122_support import register_r122_support
    register_r122_support(app, pool, cfg, account, view=view)
    from .stars import add_stars_routes
    add_stars_routes(app, service, account, cfg, view.bot)
    from .r118_referrals import register_r118_referrals
    register_r118_referrals(app, pool, cfg, account, register_user_routes=True)
    from .r124_user_sections import register_r124_user_sections
    register_r124_user_sections(app, pool, cfg, account, service=service)
    async def _r120_sender(chat_id, text):
        bot = getattr(view, 'bot', None)
        if bot is None:
            return None
        return await bot.send_message(chat_id, text)
    from .r120_manual_credit import register_r120_manual_credit
    register_r120_manual_credit(app, pool, cfg, account, sender=_r120_sender if getattr(view, 'bot', None) is not None else None)
    from .r123_notifications import register_r123_notifications
    register_r123_notifications(app, pool, cfg, account)
    app.router.add_get('/api/v1/settings', settings)
    app.router.add_put('/api/v1/settings', settings)
    app.router.add_get('/api/v1/works', history)
    app.router.add_get('/api/v1/works/{kind}/{id}/metadata', library_metadata)
    app.router.add_post('/api/v1/works/{kind}/{id}/repeat', library_repeat)
    app.router.add_post('/api/v1/works/{kind}/{id}/repeat/quote', library_requote)
    app.router.add_get('/api/v1/works/{kind}/{id}/timeline', timeline)
    app.router.add_get('/api/v1/works/{kind}/{id}', result)
    from .image_commands import add_routes
    add_routes(app, pool=pool, cfg=cfg, view=view, account=account, scheduler=job_scheduler)
    from .r117_studios import register_r117_studios
    register_r117_studios(app, pool, cfg, account, view=view, scheduler=job_scheduler)
    return app


async def serve(pool, cfg):
    if not cfg.token:
        raise ValueError('TELEGRAM_BOT_TOKEN required')
    if getattr(cfg, 'demo_studios_enabled', False):
        from elevenbot.demo_studios import ensure_demo_studios_seeded
        await ensure_demo_studios_seeded(pool, cfg)
    runner = web.AppRunner(create_app(pool, cfg), access_log=None)
    await runner.setup()
    try:
        await web.TCPSite(runner, '0.0.0.0', int(os.getenv('MINIAPP_PORT', '8091'))).start()
        await asyncio.Event().wait()
    finally:
        await runner.cleanup()
