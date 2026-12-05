"""Scoped HTTP adapter for R1-19 payment gateways, presets, user top-ups, and normalized callbacks."""
import hashlib
import re
from uuid import UUID, uuid4

import asyncpg
from aiohttp import web

from elevenbot import r119_gateways as core
from elevenbot.core import Rejected
from elevenbot.platega import PaymentInvalid, PaymentUnknown
from elevenbot.topups import Topups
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

_REQUEST_KEY_RE = re.compile(r'^[a-f0-9]{12}$')

_ORDER_SELECT = """
    SELECT p.id, p.user_id, p.amount, p.credits, p.currency, p.status AS payment_status,
           p.provider, p.checkout_url, p.creation_state, p.created_at,
           t.state, t.mode, t.expires_at, t.returned_minor, t.returned_tokens,
           t.gateway_id, t.gateway_version_id, t.preset_id, t.preset_revision, t.selector_kind
    FROM payments p
    JOIN topup_orders t ON t.payment_id = p.id
"""


def _order_dto(row):
    return {
        'id': str(row['id']),
        'gateway_id': row['gateway_id'] or row['provider'],
        'gateway_version_id': str(row['gateway_version_id']) if row['gateway_version_id'] is not None else None,
        'preset_id': str(row['preset_id']) if row['preset_id'] is not None else None,
        'preset_revision': str(row['preset_revision']) if row['preset_revision'] is not None else None,
        'selector_kind': row['selector_kind'],
        'amount_minor': int(row['amount']),
        'currency': row['currency'],
        'credits': int(row['credits']),
        'status': row['state'],
        'payment_status': row['payment_status'],
        'creation_state': row['creation_state'],
        'checkout_url': row['checkout_url'],
        'returned_minor': int(row['returned_minor']),
        'returned_tokens': int(row['returned_tokens']),
        'expires_at': row['expires_at'].isoformat() if row['expires_at'] is not None else None,
        'created_at': row['created_at'].isoformat() if row['created_at'] is not None else None,
    }


def register_r119_gateways(app, pool, cfg, account, view=None):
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
                raise core.GatewayError('VALIDATION_ERROR', 'Некорректное тело JSON.', 422) from None
        else:
            try:
                data = await request.json(loads=session_json)
            except Exception:
                raise core.GatewayError('VALIDATION_ERROR', 'Некорректное тело JSON.', 422) from None
        if not isinstance(data, dict):
            raise core.GatewayError('VALIDATION_ERROR', 'Ожидался JSON-объект.', 422)
        if set(data) - set(allowed):
            raise core.GatewayError('VALIDATION_ERROR', 'Переданы недопустимые поля.', 422)
        req = set(required if required is not None else set())
        if not req <= data.keys():
            raise core.GatewayError('VALIDATION_ERROR', 'Отсутствуют обязательные поля.', 422)
        return data

    def idempotency_key(request, *, required=False):
        raw = request.headers.get('Idempotency-Key')
        if raw is None:
            if not required:
                return None
            raise core.GatewayError('VALIDATION_ERROR', 'Заголовок Idempotency-Key обязателен.', 422)
        return core._parse_uuid(raw, code='VALIDATION_ERROR', status=422)

    def wrap_error(rid, exc):
        if isinstance(exc, core.GatewayError):
            return error_response(rid, exc.code, exc.message, exc.status)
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

    def wrap_admin(fn):
        async def handler(request):
            rid = rid_for(request)
            try:
                bearer(request)
                if request.method != 'GET' and request.query:
                    raise core.GatewayError('VALIDATION_ERROR', 'Параметры строки запроса не поддерживаются.', 422)
                async with pool.acquire() as conn, conn.transaction():
                    await conn.execute("SET LOCAL statement_timeout='5s'")
                    actor = await account(request, conn)
                    await core._authority(conn, actor, lock=request.method != 'GET')
                    result, status = await fn(request, conn, actor)
                return ok_response(rid, result, status=status)
            except (core.GatewayError, Rejected, web.HTTPException,
                    asyncpg.PostgresError, OSError, TimeoutError,
                    ValueError, TypeError, KeyError, AttributeError) as exc:
                return wrap_error(rid, exc)
        return handler

    # --- Admin Routes ---

    _PRESET_INNER_KEYS = {
        'id', 'preset_id', 'gateway_id', 'currency',
        'amount_minor', 'minor_amount', 'amount',
        'display_order', 'position', 'order',
        'enabled', 'active', 'archived', 'delete',
    }
    _PRESET_OUTER_KEYS = _PRESET_INNER_KEYS | {'preset', 'expected_revision', 'reason'}

    def parse_query_limit(request, maximum=100):
        raw = request.query.get('limit')
        if raw is None:
            return None
        if not raw.isdigit() or not 1 <= int(raw) <= maximum:
            raise core.GatewayError('VALIDATION_ERROR', f'Некорректное значение limit (1..{maximum}).', 422)
        return int(raw)

    async def admin_list_gateways(request, conn, actor):
        allowed = {'limit'}
        if set(request.query) - allowed or any(len(request.query.getall(k)) != 1 for k in request.query):
            raise core.GatewayError('VALIDATION_ERROR', 'Недопустимые параметры запроса.', 422)
        limit = parse_query_limit(request)
        result = await core.list_admin_gateways(conn, cfg, actor=actor)
        if limit is not None and isinstance(result, dict) and isinstance(result.get('items'), list):
            result = {**result, 'items': result['items'][:limit]}
        return result, 200

    async def admin_get_gateway(request, conn, actor):
        if request.query:
            raise core.GatewayError('VALIDATION_ERROR', 'Параметры строки запроса не поддерживаются.', 422)
        return await core.get_admin_gateway(conn, cfg, request.match_info['id'], actor=actor), 200

    async def admin_update_gateway(request, conn, actor):
        op = idempotency_key(request, required=False)
        data = await read_body(
            request,
            {
                'display_name', 'enabled', 'minimum_minor', 'maximum_minor',
                'custom_enabled', 'display_order', 'currency',
                'expected_revision', 'reason', 'preview_id', 'fingerprint',
            },
            {'expected_revision'},
        )
        result = await core.update_admin_gateway(
            conn, cfg, actor, request.match_info['id'], data, operation_id=op,
        )
        return result, 200

    async def admin_preview_gateway(request, conn, actor):
        data = await read_body(
            request,
            {
                'display_name', 'enabled', 'minimum_minor', 'maximum_minor',
                'custom_enabled', 'display_order', 'currency',
                'expected_revision', 'reason',
            },
            {'expected_revision'},
        )
        result = await core.preview_gateway_update(conn, cfg, actor, request.match_info['id'], data)
        return result, 200

    async def admin_list_presets(request, conn, actor):
        allowed = {'gateway_id', 'include_archived', 'limit'}
        if set(request.query) - allowed or any(len(request.query.getall(k)) != 1 for k in request.query):
            raise core.GatewayError('VALIDATION_ERROR', 'Недопустимые параметры запроса.', 422)
        gw_id = request.query.get('gateway_id')
        raw_inc = request.query.get('include_archived', 'false').lower()
        if raw_inc not in ('true', 'false', '1', '0'):
            raise core.GatewayError('VALIDATION_ERROR', 'Некорректное значение include_archived.', 422)
        inc_archived = raw_inc in ('true', '1')
        limit = parse_query_limit(request)
        result = await core.list_admin_presets(
            conn, cfg, gateway_id=gw_id, include_archived=inc_archived, actor=actor,
        )
        if limit is not None and isinstance(result, dict) and isinstance(result.get('items'), list):
            result = {**result, 'items': result['items'][:limit]}
        return result, 200

    async def admin_upsert_preset(request, conn, actor):
        op = idempotency_key(request, required=False)
        data = await read_body(request, _PRESET_OUTER_KEYS, set())
        if 'preset' in data:
            nested = data.pop('preset')
            if not isinstance(nested, dict):
                raise core.GatewayError('VALIDATION_ERROR', 'Поле preset должно быть объектом.', 422)
            extra = set(nested) - _PRESET_INNER_KEYS
            if extra:
                raise core.GatewayError('VALIDATION_ERROR', 'Переданы недопустимые поля пресета.', 422)
            for k, v in nested.items():
                if k in data and data[k] is not None and v is not None and data[k] != v:
                    raise core.GatewayError('VALIDATION_ERROR', f'Конфликтующее значение поля {k}.', 422)
                if k not in data or data[k] is None:
                    data[k] = v
        is_create = data.get('id') is None and data.get('preset_id') is None
        result = await core.upsert_admin_preset(conn, cfg, actor, data, operation_id=op)
        return result, (201 if is_create else 200)

    async def admin_topup_preview(request, conn, actor):
        data = await read_body(request, {'gateway_id'}, set(), allow_empty=True)
        result = await core.preview_topup_menu(conn, cfg, actor, data)
        return result, 200

    # --- User Routes ---

    async def user_list_gateways(request):
        rid = rid_for(request)
        try:
            bearer(request)
            if request.query:
                raise core.GatewayError('VALIDATION_ERROR', 'Параметры строки запроса не поддерживаются.', 422)
            async with pool.acquire() as conn, conn.transaction():
                await conn.execute("SET LOCAL statement_timeout='5s'")
                await account(request, conn)
                result = await core.get_user_payment_gateways(conn, cfg)
            return ok_response(rid, result, status=200)
        except (core.GatewayError, Rejected, web.HTTPException,
                asyncpg.PostgresError, OSError, TimeoutError,
                ValueError, TypeError, KeyError, AttributeError) as exc:
            return wrap_error(rid, exc)

    async def user_create_topup(request):
        rid = rid_for(request)
        try:
            bearer(request)
            if request.query:
                raise core.GatewayError('VALIDATION_ERROR', 'Параметры строки запроса не поддерживаются.', 422)
            op = idempotency_key(request, required=False)
            data = await read_body(
                request,
                {
                    'gateway_id', 'preset_id', 'amount_minor', 'currency',
                    'expected_config_revision', 'request_key',
                },
                {'gateway_id'},
            )
            async with pool.acquire() as conn, conn.transaction():
                await conn.execute("SET LOCAL statement_timeout='5s'")
                user = await account(request, conn)
                from elevenbot.financial_review import require_economic_admission
                try:
                    await require_economic_admission(conn, user)
                except Rejected as exc:
                    raise core.GatewayError('FORBIDDEN', str(exc), 403) from None
                snapshot = await core.validate_topup_request(
                    conn,
                    cfg,
                    gateway_id=data['gateway_id'],
                    preset_id=data.get('preset_id'),
                    amount_minor=data.get('amount_minor'),
                    currency=data.get('currency'),
                    expected_config_revision=data.get('expected_config_revision'),
                )
                chat_id = await conn.fetchval(
                    "SELECT external_id FROM identities WHERE platform='telegram' AND user_id=$1",
                    user,
                )
                if chat_id is None or chat_id <= 0:
                    raise core.GatewayError('FORBIDDEN', 'Не найдена привязанная учётная запись Telegram.', 403)

            if op is not None:
                req_key = hashlib.sha256(f'{user}:{op}'.encode('utf-8')).hexdigest()[:12]
            elif data.get('request_key') is not None:
                raw_key = data['request_key']
                if not isinstance(raw_key, str) or _REQUEST_KEY_RE.fullmatch(raw_key) is None:
                    raise core.GatewayError('VALIDATION_ERROR', 'Некорректный request_key.', 422)
                req_key = raw_key
            else:
                req_key = uuid4().hex[:12]

            topups = getattr(view, 'topups', None) if view is not None else None
            if topups is None:
                topups = Topups(pool, cfg)

            quoted = await topups.quote(user, chat_id, snapshot['amount_minor'], req_key)
            await pool.execute(
                """UPDATE topup_orders
                   SET gateway_id=$2, gateway_version_id=$3, preset_id=$4,
                       preset_revision=$5, selector_kind=$6
                   WHERE payment_id=$1 AND selector_kind IS NULL""",
                quoted['id'],
                snapshot['gateway_id'],
                snapshot['gateway_version_id'],
                snapshot['preset_id'],
                snapshot['preset_revision'],
                snapshot['selector_kind'],
            )
            try:
                await topups.create(user, quoted['id'])
            except Rejected as exc:
                row = await pool.fetchrow(_ORDER_SELECT + ' WHERE p.id=$1 AND p.user_id=$2', quoted['id'], user)
                if row is not None and row['state'] == 'unknown':
                    return ok_response(rid, _order_dto(row), status=202)
                if row is not None and row['state'] == 'error':
                    raise core.GatewayError('GATEWAY_UNAVAILABLE', str(exc), 422) from None
                raise core.GatewayError('GATEWAY_UNAVAILABLE', str(exc), 403) from None

            row = await pool.fetchrow(_ORDER_SELECT + ' WHERE p.id=$1 AND p.user_id=$2', quoted['id'], user)
            if row is None:
                raise core.GatewayError('NOT_FOUND', 'Платёж не найден.', 404)
            return ok_response(rid, _order_dto(row), status=202)
        except (core.GatewayError, Rejected, web.HTTPException,
                asyncpg.PostgresError, OSError, TimeoutError,
                ValueError, TypeError, KeyError, AttributeError) as exc:
            return wrap_error(rid, exc)

    async def user_get_topup(request):
        rid = rid_for(request)
        try:
            bearer(request)
            if request.query:
                raise core.GatewayError('VALIDATION_ERROR', 'Параметры строки запроса не поддерживаются.', 422)
            order_id = core._parse_uuid(request.match_info['id'], code='VALIDATION_ERROR', status=422)
            async with pool.acquire() as conn, conn.transaction():
                await conn.execute("SET LOCAL statement_timeout='5s'")
                user = await account(request, conn)
                row = await conn.fetchrow(_ORDER_SELECT + ' WHERE p.id=$1 AND p.user_id=$2', order_id, user)
            if row is None:
                raise core.GatewayError('NOT_FOUND', 'Платёж не найден.', 404)
            return ok_response(rid, _order_dto(row), status=200)
        except (core.GatewayError, Rejected, web.HTTPException,
                asyncpg.PostgresError, OSError, TimeoutError,
                ValueError, TypeError, KeyError, AttributeError) as exc:
            return wrap_error(rid, exc)

    # --- Normalized Payment Callback (API106) ---
    # Works without user session and continues reconciling even after admin disables the gateway.

    async def payment_callback(request):
        rid = rid_for(request)
        gateway_id = request.match_info['gateway_id']
        if gateway_id != 'platega':
            return error_response(rid, 'UNSUPPORTED_GATEWAY', 'Неизвестный платёжный шлюз.', 422)
        try:
            sized = request.clone(client_max_size=65536)
            raw_body = await sized.read()
        except web.HTTPRequestEntityTooLarge:
            return error_response(rid, 'PAYLOAD_TOO_LARGE', 'Тело callback превышает допустимый размер.', 413)
        topups = getattr(view, 'topups', None) if view is not None else None
        if topups is None:
            topups = Topups(pool, cfg)
        try:
            result = await topups.callback(request.headers, raw_body)
        except PermissionError:
            return error_response(rid, 'INVALID_SIGNATURE', 'Неверная подпись callback.', 401)
        except (PaymentInvalid, Rejected) as exc:
            return error_response(rid, 'CALLBACK_MISMATCH', str(exc) or 'Некорректные данные callback.', 422)
        except PaymentUnknown:
            return error_response(rid, 'GATEWAY_UNAVAILABLE', 'Не удалось проверить статус платежа.', 503)
        except (asyncpg.PostgresError, OSError, TimeoutError):
            return error_response(rid, 'SERVICE_UNAVAILABLE', 'Сервис временно недоступен.', 503)
        return ok_response(rid, {'gateway_id': gateway_id, 'status': result}, status=200)

    # Register exact API routes.
    app.router.add_get('/api/v1/admin/payment-gateways', wrap_admin(admin_list_gateways))
    app.router.add_get('/api/v1/admin/payment-gateways/{id}', wrap_admin(admin_get_gateway))
    app.router.add_put('/api/v1/admin/payment-gateways/{id}', wrap_admin(admin_update_gateway))
    app.router.add_post('/api/v1/admin/payment-gateways/{id}/preview', wrap_admin(admin_preview_gateway))
    app.router.add_get('/api/v1/admin/presets', wrap_admin(admin_list_presets))
    app.router.add_post('/api/v1/admin/presets', wrap_admin(admin_upsert_preset))
    app.router.add_post('/api/v1/admin/topup-preview', wrap_admin(admin_topup_preview))

    app.router.add_get('/api/v1/payment-gateways', user_list_gateways)
    app.router.add_post('/api/v1/topups', user_create_topup)
    app.router.add_get('/api/v1/topups/{id}', user_get_topup)

    app.router.add_post('/api/v1/payments/{gateway_id}/callbacks', payment_callback)
