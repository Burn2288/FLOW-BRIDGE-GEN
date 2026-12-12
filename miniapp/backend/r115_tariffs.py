"""Scoped HTTP adapter for R1-15 user quotes (API48-49) and ADMIN versioned tariffs (API50-51, API59-61)."""
import re
from uuid import UUID, uuid4

import asyncpg
from aiohttp import web

from elevenbot import r115_pricing as core
from elevenbot.core import Rejected
from .session_security import bearer

_STATUS_CODES = {
    400: 'MALFORMED_REQUEST',
    401: 'AUTH_REQUIRED',
    403: 'FORBIDDEN',
    404: 'NOT_FOUND',
    409: 'REVISION_CONFLICT',
    422: 'VALIDATION_ERROR',
    428: 'CONSENT_REQUIRED',
    429: 'RATE_LIMITED',
    503: 'SERVICE_UNAVAILABLE',
}

_DRAFT_ALLOWED = frozenset({
    'source_cost', 'source_currency', 'source_unit', 'basis',
    'conversion_num', 'conversion_den', 'conversion_revision',
    'fx_source', 'fx_expires_at', 'cost_observed_at', 'cost_valid_until',
    'markup_kind', 'markup_bps', 'markup_fixed', 'free_route_approved',
    'expected_revision', 'reason',
})
_DRAFT_REQUIRED = frozenset({
    'source_currency', 'source_unit', 'conversion_num', 'conversion_den',
    'conversion_revision', 'markup_kind', 'expected_revision', 'reason',
})


def register_r115_tariffs(app, pool, cfg, account):
    def rid_for(request):
        rid = request.get('r1_request_id')
        if rid:
            return rid
        header = request.headers.get('X-Request-ID')
        if header:
            try:
                parsed = UUID(header)
                if str(parsed) == header:
                    return header
            except (ValueError, TypeError, AttributeError):
                pass
        return str(uuid4())

    def error_response(rid, code, message, status):
        return web.json_response(
            {'error': {'code': code, 'message': message, 'retryable': status in (429, 503)}, 'request_id': rid},
            status=status,
            headers={'X-Request-ID': rid},
        )

    def ok_response(rid, data, status=200):
        return web.json_response(
            {'data': data, 'request_id': rid},
            status=status,
            headers={'X-Request-ID': rid},
        )

    async def read_body(request, allowed, required=None, *, allow_empty=False):
        from .web import session_json
        if allow_empty:
            raw = await request.read()
            if not raw or not raw.strip():
                return {}
            try:
                data = session_json(raw.decode('utf-8'))
            except Exception:
                raise core.PricingError('VALIDATION_ERROR', 'Некорректное тело JSON.', 422) from None
        else:
            try:
                data = await request.json(loads=session_json)
            except Exception:
                raise core.PricingError('VALIDATION_ERROR', 'Некорректное тело JSON.', 422) from None
        if not isinstance(data, dict):
            raise core.PricingError('VALIDATION_ERROR', 'Ожидался JSON-объект.', 422)
        if set(data) - set(allowed):
            raise core.PricingError('VALIDATION_ERROR', 'Переданы недопустимые поля.', 422)
        req = set(required if required is not None else allowed)
        if not req <= data.keys():
            raise core.PricingError('VALIDATION_ERROR', 'Отсутствуют обязательные поля.', 422)
        return data

    def paging(request, *, allow_category=False):
        allowed = {'cursor', 'limit'} | ({'category'} if allow_category else set())
        if set(request.query) - allowed or any(len(request.query.getall(k)) != 1 for k in request.query):
            raise core.PricingError('VALIDATION_ERROR', 'Недопустимые параметры запроса.', 422)
        try:
            limit = int(request.query.get('limit', '20'))
        except ValueError:
            raise core.PricingError('VALIDATION_ERROR', 'Недопустимый размер страницы.', 422) from None
        if not 1 <= limit <= 50:
            raise core.PricingError('VALIDATION_ERROR', 'Размер страницы должен быть от 1 до 50.', 422)
        return request.query.get('category'), request.query.get('cursor'), limit

    def idempotency_key(request):
        raw = request.headers.get('Idempotency-Key')
        if raw is None:
            raise core.PricingError('VALIDATION_ERROR', 'Заголовок Idempotency-Key обязателен.', 422)
        return core._parse_uuid(raw, code='VALIDATION_ERROR', status=422)

    def wrap_error(rid, exc):
        if isinstance(exc, core.PricingError):
            return error_response(rid, exc.code, exc.message, exc.status)
        if isinstance(exc, Rejected):
            return error_response(rid, 'VALIDATION_ERROR', str(exc), 422)
        if isinstance(exc, web.HTTPException):
            raw_text = exc.text or ''
            code = raw_text if raw_text and re.fullmatch(r'[A-Z][A-Z0-9_]*', raw_text) else _STATUS_CODES.get(exc.status, 'INTERNAL_ERROR')
            return error_response(rid, code, raw_text or code, exc.status)
        if isinstance(exc, (asyncpg.PostgresError, OSError, TimeoutError)):
            return error_response(rid, 'SERVICE_UNAVAILABLE', 'Сервис временно недоступен.', 503)
        return error_response(rid, 'VALIDATION_ERROR', 'Некорректные входные данные.', 422)

    def wrap_user(fn):
        async def handler(request):
            rid = rid_for(request)
            try:
                bearer(request)
                if request.query:
                    raise core.PricingError('VALIDATION_ERROR', 'Параметры строки запроса не поддерживаются.', 422)
                async with pool.acquire() as conn, conn.transaction():
                    await conn.execute("SET LOCAL statement_timeout='5s'")
                    user = await account(request, conn)
                    result = await fn(request, conn, user)
                return ok_response(rid, result, status=200)
            except (core.PricingError, Rejected, web.HTTPException,
                    asyncpg.PostgresError, OSError, TimeoutError,
                    ValueError, TypeError, KeyError, AttributeError) as exc:
                return wrap_error(rid, exc)
        return handler

    def wrap_admin(fn):
        async def handler(request):
            rid = rid_for(request)
            try:
                bearer(request)
                if request.method != 'GET' and request.query:
                    raise core.PricingError('VALIDATION_ERROR', 'Параметры строки запроса не поддерживаются.', 422)
                async with pool.acquire() as conn, conn.transaction():
                    await conn.execute("SET LOCAL statement_timeout='5s'")
                    actor = await account(request, conn)
                    await core._authority(conn, actor, lock=request.method != 'GET')
                    result = await fn(request, conn, actor)
                return ok_response(rid, result, status=200)
            except (core.PricingError, Rejected, web.HTTPException,
                    asyncpg.PostgresError, OSError, TimeoutError,
                    ValueError, TypeError, KeyError, AttributeError) as exc:
                return wrap_error(rid, exc)
        return handler

    # --- User Quote Endpoints (API48, API49) ---

    async def user_get_quote(request, conn, user):
        return await core.get_quote_dto(conn, user, request.match_info['id'])

    async def user_cancel_quote(request, conn, user):
        await read_body(request, set(), set(), allow_empty=True)
        return await core.cancel_quote(conn, user, request.match_info['id'])

    # --- Admin Tariff Endpoints (API50, API51, API59, API60, API61) ---

    async def admin_list_tariffs(request, conn, actor):
        cat, cursor, limit = paging(request, allow_category=True)
        return await core.list_tariffs(conn, category=cat, cursor=cursor, limit=limit)

    async def admin_get_tariff(request, conn, actor):
        if request.query:
            raise core.PricingError('VALIDATION_ERROR', 'Параметры строки запроса не поддерживаются.', 422)
        return await core.get_tariff(conn, request.match_info['id'])

    async def admin_save_draft(request, conn, actor):
        op = idempotency_key(request)
        data = await read_body(request, _DRAFT_ALLOWED, _DRAFT_REQUIRED)
        return await core.save_tariff_draft(conn, actor, request.match_info['id'], data, op)

    async def admin_preview_tariff(request, conn, actor):
        data = await read_body(request, {'expected_revision', 'draft_version', 'source_version'}, {'expected_revision'})
        return await core.preview_tariff(conn, actor, request.match_info['id'], data)

    async def admin_publish_tariff(request, conn, actor):
        op = idempotency_key(request)
        data = await read_body(request, {'expected_revision', 'preview_id', 'fingerprint', 'reason'})
        return await core.publish_tariff(conn, actor, request.match_info['id'], data, op)

    async def admin_rollback_tariff(request, conn, actor):
        op = idempotency_key(request)
        data = await read_body(
            request,
            {'expected_revision', 'source_version', 'reason', 'preview_id', 'fingerprint'},
            {'expected_revision', 'source_version', 'reason'},
        )
        return await core.rollback_tariff(conn, actor, request.match_info['id'], data, op)

    async def admin_tariff_versions(request, conn, actor):
        _, cursor, limit = paging(request, allow_category=False)
        return await core.list_tariff_versions(conn, request.match_info['id'], cursor=cursor, limit=limit)

    app.router.add_get('/api/v1/quotes/{id}', wrap_user(user_get_quote))
    app.router.add_post('/api/v1/quotes/{id}/cancel', wrap_user(user_cancel_quote))

    app.router.add_get('/api/v1/admin/tariffs', wrap_admin(admin_list_tariffs))
    app.router.add_get('/api/v1/admin/tariffs/{id}', wrap_admin(admin_get_tariff))
    app.router.add_post('/api/v1/admin/tariffs/{id}/draft', wrap_admin(admin_save_draft))
    app.router.add_post('/api/v1/admin/tariffs/{id}/preview', wrap_admin(admin_preview_tariff))
    app.router.add_post('/api/v1/admin/tariffs/{id}/publish', wrap_admin(admin_publish_tariff))
    app.router.add_post('/api/v1/admin/tariffs/{id}/rollback', wrap_admin(admin_rollback_tariff))
    app.router.add_get('/api/v1/admin/tariffs/{id}/versions', wrap_admin(admin_tariff_versions))
