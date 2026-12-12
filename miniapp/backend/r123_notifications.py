"""Scoped HTTP adapter for R1-23 Notification Routing & Delivery History (API111..114, API125)."""
import json
import re
from uuid import UUID, uuid4

import asyncpg
from aiohttp import web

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

_OFFSET_RE = re.compile(r'^(0|[1-9][0-9]{0,6})$')


def _r123():
    from elevenbot import r123_notifications as core
    return core


class _AdapterError(Rejected):
    def __init__(self, code, message, status=422):
        super().__init__(message)
        self.code = code
        self.message = message
        self.status = status


def _parse_uuid(value, *, message='Некорректный UUID.'):
    if isinstance(value, UUID):
        return value
    if not isinstance(value, str):
        raise _AdapterError('VALIDATION_ERROR', message, 422)
    try:
        return UUID(value.strip())
    except (ValueError, TypeError, AttributeError):
        raise _AdapterError('VALIDATION_ERROR', message, 422) from None


def _parse_paging(request, *, default_limit=20, max_limit=50):
    raw_limit = request.query.get('limit')
    if raw_limit is None or raw_limit == '':
        limit = default_limit
    else:
        try:
            limit = int(raw_limit)
        except ValueError:
            raise _AdapterError('VALIDATION_ERROR', 'Некорректный параметр limit.', 422) from None
        if not 1 <= limit <= max_limit:
            raise _AdapterError('VALIDATION_ERROR', f'Параметр limit должен быть от 1 до {max_limit}.', 422)

    raw_cursor = request.query.get('cursor')
    if raw_cursor is None or raw_cursor == '':
        cursor = None
    else:
        if not _OFFSET_RE.fullmatch(raw_cursor.strip()):
            raise _AdapterError('VALIDATION_ERROR', 'Некорректный cursor.', 422)
        if int(raw_cursor.strip()) > 5000:
            raise _AdapterError('VALIDATION_ERROR', 'Смещение cursor превышает допустимый предел.', 422)
        cursor = raw_cursor.strip()
    return limit, cursor


def register_r123_notifications(app, pool, cfg, account):
    """Mount R1-23 admin routes (API111, API112, API113, API114, API125) on the aiohttp app."""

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

    def error_response(rid, code, message, status, *, extra=None):
        err = {'code': code, 'message': message, 'retryable': status in (429, 503)}
        if extra:
            err.update(extra)
        return web.json_response(
            {'error': err, 'request_id': rid},
            status=status,
            headers={'X-Request-ID': rid},
        )

    def ok_response(rid, data, status=200):
        return web.json_response(
            {'data': data, 'request_id': rid},
            status=status,
            headers={'X-Request-ID': rid},
            dumps=lambda item: json.dumps(item, default=str),
        )

    def parse_body(raw_bytes, allowed, required=None):
        from .web import session_json
        try:
            data = session_json(raw_bytes.decode('utf-8'))
        except Exception:
            raise _AdapterError('VALIDATION_ERROR', 'Некорректное тело JSON.', 422) from None
        if not isinstance(data, dict):
            raise _AdapterError('VALIDATION_ERROR', 'Ожидался JSON-объект.', 422)
        if set(data) - set(allowed):
            raise _AdapterError('VALIDATION_ERROR', 'Переданы недопустимые поля.', 422)
        req = set(required if required is not None else set())
        if not req <= data.keys():
            raise _AdapterError('VALIDATION_ERROR', 'Отсутствуют обязательные поля.', 422)
        return data

    def idempotency_key(request, *, body=None):
        raw = request.headers.get('Idempotency-Key')
        if raw is None and isinstance(body, dict):
            raw = body.get('request_id') or body.get('operation_id')
        if raw is None:
            return None
        return _parse_uuid(raw, message='Некорректный Idempotency-Key / request_id.')

    async def require_admin(conn, actor, *, lock=False):
        from elevenbot.admin_authority import current_capabilities
        caps = await current_capabilities(conn, actor, lock=lock)
        if caps is None:
            raise _AdapterError('FORBIDDEN', 'Требуются права администратора.', 403)
        return caps

    def wrap_error(rid, exc):
        if isinstance(exc, _AdapterError):
            return error_response(rid, exc.code, exc.message, exc.status)
        core = None
        try:
            core = _r123()
        except ImportError:
            core = None
        if core is not None:
            notif_err = getattr(core, 'NotificationError', None)
            if notif_err is not None and isinstance(exc, notif_err):
                extra = {}
                if getattr(exc, 'current_revision', None) is not None:
                    extra['current_revision'] = exc.current_revision
                return error_response(rid, exc.code, exc.message, exc.status, extra=extra or None)
        if isinstance(exc, Rejected):
            return error_response(rid, 'VALIDATION_ERROR', str(exc), 422)
        if isinstance(exc, web.HTTPException):
            raw_text = exc.text or ''
            code = (
                raw_text
                if raw_text and re.fullmatch(r'[A-Z][A-Z0-9_]*', raw_text)
                else _STATUS_CODES.get(exc.status, 'INTERNAL_ERROR')
            )
            return error_response(rid, code, raw_text or code, exc.status)
        if isinstance(exc, (asyncpg.PostgresError, OSError, TimeoutError)):
            return error_response(rid, 'SERVICE_UNAVAILABLE', 'Сервис временно недоступен.', 503)
        return error_response(rid, 'VALIDATION_ERROR', 'Некорректные входные данные.', 422)

    # ------------------------------------------------------------------
    # API111: GET /api/v1/admin/notification-routes
    # ------------------------------------------------------------------

    async def admin_get_routes(request):
        rid = rid_for(request)
        try:
            bearer(request)
            allowed_q = {'cursor', 'limit'}
            if set(request.query) - allowed_q or any(len(request.query.getall(k)) != 1 for k in request.query):
                raise _AdapterError('VALIDATION_ERROR', 'Недопустимые параметры запроса.', 422)
            limit, cursor = _parse_paging(request, default_limit=50, max_limit=50)
            core = _r123()
            async with pool.acquire() as conn, conn.transaction(isolation='repeatable_read'):
                await conn.execute("SET LOCAL statement_timeout='5s'")
                actor = await account(request, conn)
                await require_admin(conn, actor, lock=False)
                data = await core.get_notification_routes(conn, actor, limit=limit, cursor=cursor)
            return ok_response(rid, data, status=200)
        except Exception as exc:
            return wrap_error(rid, exc)

    # ------------------------------------------------------------------
    # API112: PUT /api/v1/admin/notification-routes
    # ------------------------------------------------------------------

    async def admin_put_routes(request):
        rid = rid_for(request)
        try:
            bearer(request)
            if request.query:
                raise _AdapterError('VALIDATION_ERROR', 'Параметры строки запроса не поддерживаются.', 422)
            raw_body = await request.read()
            core = _r123()
            async with pool.acquire() as conn, conn.transaction():
                await conn.execute("SET LOCAL statement_timeout='5s'")
                actor = await account(request, conn)
                await require_admin(conn, actor, lock=True)
                body = parse_body(
                    raw_body,
                    {'routes', 'expected_revision', 'reason', 'request_id', 'operation_id'},
                    {'routes', 'expected_revision', 'reason'},
                )
                op_id = idempotency_key(request, body=body)
                data = await core.put_notification_routes(
                    conn,
                    actor,
                    expected_revision=body['expected_revision'],
                    routes=body['routes'],
                    reason=body['reason'],
                    operation_id=op_id,
                )
            return ok_response(rid, data, status=200)
        except Exception as exc:
            return wrap_error(rid, exc)

    # ------------------------------------------------------------------
    # API113: POST /api/v1/admin/notification-routes/test
    # ------------------------------------------------------------------

    async def admin_test_route(request):
        rid = rid_for(request)
        try:
            bearer(request)
            if request.query:
                raise _AdapterError('VALIDATION_ERROR', 'Параметры строки запроса не поддерживаются.', 422)
            raw_body = await request.read()
            core = _r123()
            async with pool.acquire() as conn, conn.transaction():
                await conn.execute("SET LOCAL statement_timeout='5s'")
                actor = await account(request, conn)
                await require_admin(conn, actor, lock=True)
                body = parse_body(
                    raw_body,
                    {'event_family', 'kind', 'target_revision', 'request_id', 'operation_id'},
                    {'event_family', 'target_revision'},
                )
                op_id = idempotency_key(request, body=body)
                data = await core.request_route_test_send(
                    conn,
                    actor,
                    event_family=body['event_family'],
                    kind=body.get('kind'),
                    target_revision=body['target_revision'],
                    operation_id=op_id,
                )
            return ok_response(rid, data, status=202)
        except Exception as exc:
            return wrap_error(rid, exc)

    # ------------------------------------------------------------------
    # API114: GET /api/v1/admin/notification-deliveries
    # ------------------------------------------------------------------

    async def admin_list_deliveries(request):
        rid = rid_for(request)
        try:
            bearer(request)
            allowed_q = {'cursor', 'limit', 'event_id', 'status', 'state'}
            if set(request.query) - allowed_q or any(len(request.query.getall(k)) != 1 for k in request.query):
                raise _AdapterError('VALIDATION_ERROR', 'Недопустимые параметры запроса.', 422)
            limit, cursor = _parse_paging(request, default_limit=20, max_limit=50)
            raw_event_id = request.query.get('event_id') or None
            event_id = _parse_uuid(raw_event_id, message='Некорректный event_id.') if raw_event_id else None
            raw_state = request.query.get('state') or None
            raw_status = request.query.get('status') or None
            if raw_state is not None and raw_status is not None and raw_state != raw_status:
                raise _AdapterError('VALIDATION_ERROR', 'Конфликтующие фильтры state и status.', 422)
            core = _r123()
            async with pool.acquire() as conn, conn.transaction(isolation='repeatable_read'):
                await conn.execute("SET LOCAL statement_timeout='5s'")
                actor = await account(request, conn)
                await require_admin(conn, actor, lock=False)
                data = await core.list_notification_deliveries(
                    conn,
                    actor,
                    state=raw_state,
                    status=raw_status,
                    event_id=event_id,
                    cursor=cursor,
                    limit=limit,
                )
            return ok_response(rid, data, status=200)
        except Exception as exc:
            return wrap_error(rid, exc)

    # ------------------------------------------------------------------
    # API125: POST /api/v1/admin/notification-deliveries/{id}/reconcile
    # ------------------------------------------------------------------

    async def admin_reconcile_delivery(request):
        rid = rid_for(request)
        try:
            bearer(request)
            if request.query:
                raise _AdapterError('VALIDATION_ERROR', 'Параметры строки запроса не поддерживаются.', 422)
            raw_body = await request.read()
            core = _r123()
            async with pool.acquire() as conn, conn.transaction():
                await conn.execute("SET LOCAL statement_timeout='5s'")
                actor = await account(request, conn)
                await require_admin(conn, actor, lock=True)
                delivery_id = _parse_uuid(request.match_info.get('id'), message='Некорректный delivery_id.')
                body = parse_body(
                    raw_body,
                    {
                        'expected_revision',
                        'confirmed_outcome',
                        'evidence_ref',
                        'reason',
                        'request_id',
                        'operation_id',
                    },
                    {'expected_revision', 'confirmed_outcome', 'evidence_ref', 'reason'},
                )
                op_id = idempotency_key(request, body=body)
                data = await core.reconcile_notification_delivery(
                    conn,
                    actor,
                    delivery_id,
                    expected_revision=body['expected_revision'],
                    confirmed_outcome=body['confirmed_outcome'],
                    evidence_ref=body['evidence_ref'],
                    reason=body['reason'],
                    operation_id=op_id,
                )
            return ok_response(rid, data, status=200)
        except Exception as exc:
            return wrap_error(rid, exc)

    app.router.add_get('/api/v1/admin/notification-routes', admin_get_routes)
    app.router.add_put('/api/v1/admin/notification-routes', admin_put_routes)
    app.router.add_post('/api/v1/admin/notification-routes/test', admin_test_route)
    app.router.add_get('/api/v1/admin/notification-deliveries', admin_list_deliveries)
    app.router.add_post('/api/v1/admin/notification-deliveries/{id}/reconcile', admin_reconcile_delivery)
