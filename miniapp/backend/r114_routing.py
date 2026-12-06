"""Scoped HTTP adapter for R1-14 models, versioned capabilities, studio switches, and category routing."""
import re
from uuid import UUID, uuid4

import asyncpg
from aiohttp import web

from elevenbot import model_visibility as visibility
from elevenbot import r114_routing as core
from elevenbot.core import Rejected
from .session_security import bearer

_STATUS_CODES = {
    400: 'MALFORMED_REQUEST',
    401: 'AUTH_REQUIRED',
    403: 'ADMIN_REQUIRED',
    404: 'NOT_FOUND',
    409: 'STALE_REVISION',
    422: 'INVALID_INPUT',
    428: 'CONSENT_REQUIRED',
    429: 'RATE_LIMITED',
    503: 'SERVICE_UNAVAILABLE',
}


def register_r114_routing(app, pool, cfg, account):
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

    async def read_body(request, allowed, required=None, *, large=False):
        from .web import session_json
        target = request.clone(client_max_size=64 * 1024) if large else request
        try:
            data = await target.json(loads=session_json)
        except Exception:
            raise core.RoutingError('INVALID_INPUT', 'Некорректное тело JSON.', 422) from None
        if not isinstance(data, dict):
            raise core.RoutingError('INVALID_INPUT', 'Ожидался JSON-объект.', 422)
        if set(data) - set(allowed):
            raise core.RoutingError('INVALID_INPUT', 'Переданы недопустимые поля.', 422)
        req = set(required if required is not None else allowed)
        if not req <= data.keys():
            raise core.RoutingError('INVALID_INPUT', 'Отсутствуют обязательные поля.', 422)
        return data

    def paging(request, *, allow_category=False):
        allowed = {'cursor', 'limit'} | ({'category'} if allow_category else set())
        if set(request.query) - allowed or any(len(request.query.getall(k)) != 1 for k in request.query):
            raise core.RoutingError('INVALID_INPUT', 'Недопустимые параметры запроса.', 422)
        try:
            limit = int(request.query.get('limit', '20'))
        except ValueError:
            raise core.RoutingError('INVALID_LIMIT', 'Недопустимый размер страницы.', 422) from None
        if not 1 <= limit <= 50:
            raise core.RoutingError('INVALID_LIMIT', 'Размер страницы должен быть от 1 до 50.', 422)
        return request.query.get('category'), request.query.get('cursor'), limit

    def idempotency_key(request, *, required=True):
        raw = request.headers.get('Idempotency-Key')
        if raw is None:
            if not required:
                return None
            raise core.RoutingError('INVALID_IDEMPOTENCY_KEY', 'Заголовок Idempotency-Key обязателен.', 422)
        return core._parse_uuid(raw, code='INVALID_IDEMPOTENCY_KEY', status=422)

    def wrap_error(rid, exc):
        if isinstance(exc, core.RoutingError):
            return error_response(rid, exc.code, exc.message, exc.status)
        if isinstance(exc, visibility.VisibilityDenied):
            return error_response(rid, 'ADMIN_REQUIRED', 'Требуются права администратора.', 403)
        if isinstance(exc, visibility.MissingModel):
            return error_response(rid, 'NOT_FOUND', 'Модель не найдена.', 404)
        if isinstance(exc, visibility.VisibilityConflict):
            return error_response(rid, 'STALE_REVISION', 'Настройка видимости изменилась. Запросите новый предпросмотр.', 409)
        if isinstance(exc, Rejected):
            return error_response(rid, 'INVALID_SCHEMA', str(exc), 422)
        if isinstance(exc, web.HTTPException):
            raw_text = exc.text or ''
            code = raw_text if raw_text and re.fullmatch(r'[A-Z][A-Z0-9_]*', raw_text) else _STATUS_CODES.get(exc.status, 'INTERNAL_ERROR')
            return error_response(rid, code, raw_text or code, exc.status)
        if isinstance(exc, (asyncpg.PostgresError, OSError, TimeoutError)):
            return error_response(rid, 'SERVICE_UNAVAILABLE', 'Сервис временно недоступен.', 503)
        return error_response(rid, 'INVALID_INPUT', 'Некорректные входные данные.', 422)

    def wrap_admin(fn, *, status=200, no_content=False):
        async def handler(request):
            rid = rid_for(request)
            try:
                bearer(request)
                if request.method != 'GET' and request.query:
                    raise core.RoutingError('INVALID_INPUT', 'Параметры строки запроса не поддерживаются.', 422)
                async with pool.acquire() as conn, conn.transaction():
                    await conn.execute("SET LOCAL statement_timeout='5s'")
                    actor = await account(request, conn)
                    await core._authority(conn, actor, lock=request.method != 'GET')
                    result = await fn(request, conn, actor)
                if no_content:
                    return web.Response(status=204, headers={'X-Request-ID': rid})
                return ok_response(rid, result, status=status)
            except (core.RoutingError, visibility.VisibilityDenied, visibility.MissingModel,
                    visibility.VisibilityConflict, Rejected, web.HTTPException,
                    asyncpg.PostgresError, OSError, TimeoutError,
                    ValueError, TypeError, KeyError, AttributeError) as exc:
                return wrap_error(rid, exc)
        return handler

    # --- Authenticated User Capability Read ---

    async def user_model_capabilities(request):
        rid = rid_for(request)
        try:
            bearer(request)
            allowed_q = {'operation', 'category'}
            if set(request.query) - allowed_q:
                raise core.RoutingError('INVALID_INPUT', 'Параметры строки запроса не поддерживаются.', 422)
            model_ref = request.match_info['id']
            from . import r117_studios
            is_uuid = r117_studios._parse_uuid_or_none(model_ref) is not None
            async with pool.acquire() as conn, conn.transaction():
                await conn.execute("SET LOCAL statement_timeout='5s'")
                await account(request, conn)
                if is_uuid:
                    if request.query:
                        raise core.RoutingError('INVALID_INPUT', 'Параметры строки запроса не поддерживаются.', 422)
                    result = await core.get_user_model_capabilities(conn, model_ref)
                    schema = result.get('input_schema')
                    if schema is None:
                        schema = result.get('schema')
                    schema_dict = schema if isinstance(schema, dict) and isinstance(schema.get('properties'), dict) else {'properties': {}, 'required': []}
                    max_uploads, allowed_mimes = r117_studios._capability_upload_limits(schema_dict)
                    cat = result.get('category') or ''
                    op = result.get('operation') or ''
                    if result.get('binding_id') is not None:
                        result.setdefault('id', result['binding_id'])
                    if cat:
                        result.setdefault('studio_title', r117_studios.STUDIO_TITLES.get(cat, cat))
                        result.setdefault('studio_enabled', True)
                    result.setdefault('model_enabled', True)
                    if op and 'fields' not in result:
                        result.setdefault('fields', r117_studios._ui_fields_from_schema(schema_dict, op))
                    result.setdefault('max_uploads', max_uploads)
                    result.setdefault('allowed_mimes', allowed_mimes)
                    result.setdefault('price_preview_source', r117_studios.PRICE_PREVIEW_SOURCE)
                else:
                    result = await r117_studios.get_model_capabilities_payload(
                        conn, cfg, model_ref,
                        operation=request.query.get('operation'),
                        category=request.query.get('category'),
                    )
            return ok_response(rid, result, status=200)
        except (core.RoutingError, Rejected, web.HTTPException,
                asyncpg.PostgresError, OSError, TimeoutError,
                ValueError, TypeError, KeyError, AttributeError) as exc:
            return wrap_error(rid, exc)

    # --- Admin Models & Capabilities ---

    async def admin_list_models(request, conn, actor):
        cat, cursor, limit = paging(request, allow_category=True)
        return await core.list_models(conn, category=cat, cursor=cursor, limit=limit)

    async def admin_get_model(request, conn, actor):
        if request.query:
            raise core.RoutingError('INVALID_INPUT', 'Параметры строки запроса не поддерживаются.', 422)
        return await core.get_model(conn, request.match_info['id'])

    async def admin_get_capabilities(request, conn, actor):
        if request.query:
            raise core.RoutingError('INVALID_INPUT', 'Параметры строки запроса не поддерживаются.', 422)
        return await core.get_model_capabilities(conn, request.match_info['id'])

    async def admin_save_cap_draft(request, conn, actor):
        op = idempotency_key(request, required=True)
        data = await read_body(request, {'schema', 'expected_revision', 'reason'}, large=True)
        return await core.save_capability_draft(conn, actor, request.match_info['id'], data, op)

    async def admin_discard_cap_draft(request, conn, actor):
        op = idempotency_key(request, required=False)
        data = await read_body(request, {'expected_revision', 'reason'}, {'expected_revision'})
        return await core.discard_capability_draft(conn, actor, request.match_info['id'], data, op)

    async def admin_preview_cap(request, conn, actor):
        data = await read_body(request, {'draft_version', 'source_version', 'expected_revision'}, {'expected_revision'})
        return await core.preview_capabilities(conn, actor, request.match_info['id'], data)

    async def admin_publish_cap(request, conn, actor):
        op = idempotency_key(request, required=True)
        data = await read_body(request, {'preview_id', 'fingerprint', 'expected_revision', 'reason'})
        return await core.publish_capabilities(conn, actor, request.match_info['id'], data, op)

    async def admin_cap_versions(request, conn, actor):
        _, cursor, limit = paging(request, allow_category=False)
        return await core.capability_versions(conn, request.match_info['id'], cursor=cursor, limit=limit)

    async def admin_rollback_cap(request, conn, actor):
        op = idempotency_key(request, required=True)
        data = await read_body(
            request,
            {'source_version', 'expected_revision', 'reason', 'preview_id', 'fingerprint'},
            {'source_version', 'expected_revision', 'reason'},
        )
        return await core.rollback_capabilities(conn, actor, request.match_info['id'], data, op)

    def _visibility_value(data):
        if 'visible' in data:
            if type(data['visible']) is not bool:
                raise core.RoutingError('INVALID_INPUT', 'Поле visible должно быть логическим.', 422)
            return 'VISIBLE' if data['visible'] else 'HIDDEN'
        if 'visibility' in data and data['visibility'] in visibility.VISIBILITIES:
            return data['visibility']
        raise core.RoutingError('INVALID_INPUT', 'Укажите visible или visibility.', 422)

    async def admin_visibility_preview(request, conn, actor):
        data = await read_body(
            request,
            {'visible', 'visibility', 'expected_revision', 'expected_version', 'reason', 'rollback_of'},
            set(),
        )
        vis = _visibility_value(data)
        row = await core.resolve_model_key(conn, request.match_info['id'])
        if 'expected_revision' in data or 'expected_version' in data:
            expected = core._parse_revision(data.get('expected_revision', data.get('expected_version')))
            if row['visibility_version'] != expected:
                raise core.RoutingError('STALE_REVISION', 'Версия видимости изменилась.', 409)
        res = await visibility.preview(
            conn, actor, row['provider'], row['model_id'], row['operation'],
            vis, rollback_of=data.get('rollback_of'),
        )
        return {**res, 'binding_id': str(row['binding_id']), 'revision': str(res['version'])}

    async def admin_visibility_confirm(request, conn, actor):
        data = await read_body(
            request,
            {'visible', 'visibility', 'expected_revision', 'expected_version', 'request_id', 'reason', 'rollback_of'},
            set(),
        )
        vis = _visibility_value(data)
        raw_exp = data.get('expected_revision') if 'expected_revision' in data else data.get('expected_version')
        expected = core._parse_revision(raw_exp)
        req_raw = data.get('request_id') or request.headers.get('Idempotency-Key')
        req_id = core._parse_uuid(req_raw, code='INVALID_INPUT', status=422)
        row = await core.resolve_model_key(conn, request.match_info['id'])
        res = await visibility.confirm(
            conn, actor, row['provider'], row['model_id'], row['operation'],
            vis, expected, req_id, rollback_of=data.get('rollback_of'),
        )
        return {**res, 'binding_id': str(row['binding_id']), 'revision': str(res['version'])}

    # --- Admin Studio Switches & Category Routes ---

    async def admin_list_routes(request, conn, actor):
        cat, cursor, limit = paging(request, allow_category=True)
        return await core.list_routes(conn, category=cat, cursor=cursor, limit=limit)

    async def admin_create_route(request, conn, actor):
        op = idempotency_key(request, required=True)
        data = await read_body(
            request,
            {'category', 'enabled', 'selection_policy', 'ordered_binding_ids', 'bindings',
             'allow_paid_fallback_after_unknown', 'expected_revision', 'reason'},
            {'category', 'expected_revision', 'reason'},
            large=True,
        )
        return await core.create_route(conn, actor, data, op)

    async def admin_get_route(request, conn, actor):
        if set(request.query) - {'version'} or any(len(request.query.getall(k)) != 1 for k in request.query):
            raise core.RoutingError('INVALID_INPUT', 'Недопустимые параметры запроса.', 422)
        return await core.get_route(conn, request.match_info['id'], version_id=request.query.get('version'))

    async def admin_save_route_draft(request, conn, actor):
        op = idempotency_key(request, required=True)
        data = await read_body(
            request,
            {'enabled', 'selection_policy', 'ordered_binding_ids', 'bindings',
             'allow_paid_fallback_after_unknown', 'expected_revision', 'reason'},
            {'expected_revision', 'reason'},
            large=True,
        )
        return await core.save_route_draft(conn, actor, request.match_info['id'], data, op)

    async def admin_discard_route_draft(request, conn, actor):
        op = idempotency_key(request, required=False)
        data = await read_body(request, {'expected_revision', 'reason'}, {'expected_revision'})
        return await core.discard_route_draft(conn, actor, request.match_info['id'], data, op)

    async def admin_preview_route(request, conn, actor):
        data = await read_body(request, {'draft_version', 'source_version', 'expected_revision'}, {'expected_revision'})
        return await core.preview_route(conn, actor, request.match_info['id'], data)

    async def admin_publish_route(request, conn, actor):
        op = idempotency_key(request, required=True)
        data = await read_body(request, {'preview_id', 'fingerprint', 'expected_revision', 'reason'})
        return await core.publish_route(conn, actor, request.match_info['id'], data, op)

    async def admin_route_versions(request, conn, actor):
        _, cursor, limit = paging(request, allow_category=False)
        return await core.route_versions(conn, request.match_info['id'], cursor=cursor, limit=limit)

    async def admin_rollback_route(request, conn, actor):
        op = idempotency_key(request, required=True)
        data = await read_body(
            request,
            {'source_version', 'expected_revision', 'reason', 'preview_id', 'fingerprint'},
            {'source_version', 'expected_revision', 'reason'},
        )
        return await core.rollback_route(conn, actor, request.match_info['id'], data, op)

    # Register exact API_CONTRACTS routes.
    app.router.add_get('/api/v1/models/{id}/capabilities', user_model_capabilities)

    app.router.add_get('/api/v1/admin/models', wrap_admin(admin_list_models))
    app.router.add_get('/api/v1/admin/models/{id}', wrap_admin(admin_get_model))
    app.router.add_get('/api/v1/admin/models/{id}/capabilities', wrap_admin(admin_get_capabilities))
    app.router.add_put('/api/v1/admin/models/{id}/capabilities/draft', wrap_admin(admin_save_cap_draft))
    app.router.add_delete('/api/v1/admin/models/{id}/capabilities/draft', wrap_admin(admin_discard_cap_draft, no_content=True))
    app.router.add_post('/api/v1/admin/models/{id}/capabilities/preview', wrap_admin(admin_preview_cap))
    app.router.add_post('/api/v1/admin/models/{id}/capabilities/publish', wrap_admin(admin_publish_cap))
    app.router.add_get('/api/v1/admin/models/{id}/capabilities/versions', wrap_admin(admin_cap_versions))
    app.router.add_post('/api/v1/admin/models/{id}/capabilities/rollback', wrap_admin(admin_rollback_cap))
    app.router.add_post('/api/v1/admin/models/{id}/visibility/preview', wrap_admin(admin_visibility_preview))
    app.router.add_post('/api/v1/admin/models/{id}/visibility/confirm', wrap_admin(admin_visibility_confirm))

    app.router.add_get('/api/v1/admin/routes', wrap_admin(admin_list_routes))
    app.router.add_post('/api/v1/admin/routes', wrap_admin(admin_create_route, status=201))
    app.router.add_get('/api/v1/admin/routes/{id}', wrap_admin(admin_get_route))
    app.router.add_put('/api/v1/admin/routes/{id}/draft', wrap_admin(admin_save_route_draft))
    app.router.add_delete('/api/v1/admin/routes/{id}/draft', wrap_admin(admin_discard_route_draft, no_content=True))
    app.router.add_post('/api/v1/admin/routes/{id}/preview', wrap_admin(admin_preview_route))
    app.router.add_post('/api/v1/admin/routes/{id}/publish', wrap_admin(admin_publish_route))
    app.router.add_get('/api/v1/admin/routes/{id}/versions', wrap_admin(admin_route_versions))
    app.router.add_post('/api/v1/admin/routes/{id}/rollback', wrap_admin(admin_rollback_route))
