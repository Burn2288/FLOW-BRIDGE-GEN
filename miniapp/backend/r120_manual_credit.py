"""Scoped HTTP adapter for R1-20 Confirmed Manual Credit (API86, API87, API88)."""
import json
import re
from uuid import UUID, uuid4

import asyncpg
from aiohttp import web

from elevenbot import r120_manual_credit as core
from elevenbot.core import Rejected
from .session_security import bearer

_STATUS_CODES = {
    400: 'MALFORMED_REQUEST',
    401: 'AUTH_REQUIRED',
    403: 'FORBIDDEN',
    404: 'NOT_FOUND',
    409: 'CONFLICT',
    422: 'VALIDATION_ERROR',
    428: 'CONSENT_REQUIRED',
    429: 'RATE_LIMITED',
    503: 'SERVICE_UNAVAILABLE',
}

_RESOLVE_ALLOWED = frozenset({'kind', 'value'})
_PREVIEW_ALLOWED = frozenset({
    'target_user_id', 'target_telegram_id', 'telegram_id',
    'selector_kind', 'selector_value',
    'mode', 'amount', 'unit', 'reason', 'expected_revision',
})
_PREVIEW_REQUIRED = frozenset({
    'target_user_id', 'selector_kind', 'selector_value',
    'mode', 'amount', 'unit', 'reason',
})
_CONFIRM_ALLOWED = frozenset({'expected_revision', 'preview_id', 'fingerprint'})
_CONFIRM_REQUIRED = frozenset({'expected_revision', 'preview_id', 'fingerprint'})


def register_r120_manual_credit(app, pool, cfg, account, *, sender=None):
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

    def ok_response(rid, data, status=200):
        return web.json_response(
            {'data': data, 'request_id': rid},
            status=status,
            headers={'X-Request-ID': rid},
            dumps=lambda item: json.dumps(item, default=str),
        )

    def error_response(rid, code, message, status, *, extra=None):
        err = {'code': code, 'message': message, 'retryable': status in (429, 503)}
        if extra:
            err.update(extra)
        return web.json_response(
            {'error': err, 'request_id': rid},
            status=status,
            headers={'X-Request-ID': rid},
        )

    async def read_body(request, allowed, required):
        from .web import session_json
        try:
            data = await request.json(loads=session_json)
        except Exception:
            raise core.ManualCreditError('INVALID_INPUT', 'Некорректное тело JSON.', 422) from None
        if not isinstance(data, dict):
            raise core.ManualCreditError('INVALID_INPUT', 'Ожидался JSON-объект.', 422)
        extra_keys = set(data) - set(allowed)
        if extra_keys:
            raise core.ManualCreditError(
                'INVALID_INPUT',
                'Переданы недопустимые или переопределяющие поля запроса.',
                422,
            )
        if not set(required) <= data.keys():
            raise core.ManualCreditError('INVALID_INPUT', 'Отсутствуют обязательные поля запроса.', 422)
        return data

    def require_idempotency_key(request):
        raw = request.headers.get('Idempotency-Key')
        if raw is None or not raw.strip():
            raise core.ManualCreditError('INVALID_INPUT', 'Заголовок Idempotency-Key обязателен.', 422)
        return core._parse_uuid(raw, code='INVALID_INPUT', status=422, message='Некорректный заголовок Idempotency-Key.')

    def wrap_error(rid, exc):
        if isinstance(exc, core.ManualCreditError):
            extra = {}
            if exc.current_revision is not None:
                extra['current_revision'] = exc.current_revision
            if isinstance(exc.details, dict):
                extra.update(exc.details)
            return error_response(rid, exc.code, exc.message, exc.status, extra=extra or None)
        if isinstance(exc, Rejected):
            return error_response(rid, 'INVALID_INPUT', str(exc), 422)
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
        return error_response(rid, 'INVALID_INPUT', 'Некорректные входные данные.', 422)

    async def resolve_target(request):
        rid = rid_for(request)
        try:
            bearer(request)
            if request.query:
                raise core.ManualCreditError('INVALID_INPUT', 'Параметры строки запроса не поддерживаются.', 422)
            data = await read_body(request, _RESOLVE_ALLOWED, _RESOLVE_ALLOWED)
            async with pool.acquire() as conn, conn.transaction():
                await conn.execute("SET LOCAL statement_timeout='5s'")
                actor = await account(request, conn)
                result = await core.resolve_manual_credit_target(
                    conn, actor, kind=data['kind'], value=data['value'],
                )
            return ok_response(rid, result, status=200)
        except Exception as exc:
            return wrap_error(rid, exc)

    async def preview_credit(request):
        rid = rid_for(request)
        try:
            bearer(request)
            if request.query:
                raise core.ManualCreditError('INVALID_INPUT', 'Параметры строки запроса не поддерживаются.', 422)
            data = await read_body(request, _PREVIEW_ALLOWED, _PREVIEW_REQUIRED)
            has_target_tg = 'target_telegram_id' in data and data['target_telegram_id'] is not None
            has_tg = 'telegram_id' in data and data['telegram_id'] is not None
            if not has_target_tg and not has_tg:
                raise core.ManualCreditError('INVALID_INPUT', 'Поле target_telegram_id обязательно.', 422)
            if has_target_tg and has_tg and str(data['target_telegram_id']).strip() != str(data['telegram_id']).strip():
                raise core.ManualCreditError('INVALID_INPUT', 'Поля target_telegram_id и telegram_id не совпадают.', 422)
            target_tg = data['target_telegram_id'] if has_target_tg else data['telegram_id']

            async with pool.acquire() as conn, conn.transaction():
                await conn.execute("SET LOCAL statement_timeout='5s'")
                actor = await account(request, conn)
                result = await core.preview_manual_credit(
                    conn,
                    actor,
                    target_user_id=data['target_user_id'],
                    target_telegram_id=target_tg,
                    selector_kind=data['selector_kind'],
                    selector_value=data['selector_value'],
                    mode=data['mode'],
                    amount=data['amount'],
                    unit=data['unit'],
                    reason=data['reason'],
                    expected_revision=data.get('expected_revision'),
                )
            return ok_response(rid, result, status=200)
        except Exception as exc:
            return wrap_error(rid, exc)

    async def confirm_credit(request):
        rid = rid_for(request)
        try:
            bearer(request)
            if request.query:
                raise core.ManualCreditError('INVALID_INPUT', 'Параметры строки запроса не поддерживаются.', 422)
            idemp_key = require_idempotency_key(request)
            data = await read_body(request, _CONFIRM_ALLOWED, _CONFIRM_REQUIRED)
            manual_enabled = bool(getattr(cfg, 'manual_credit_enabled', True))

            async with pool.acquire() as conn, conn.transaction():
                await conn.execute("SET LOCAL statement_timeout='5s'")
                actor = await account(request, conn)
                receipt = await core.confirm_manual_credit(
                    conn,
                    actor,
                    expected_revision=data['expected_revision'],
                    preview_id=data['preview_id'],
                    fingerprint=data['fingerprint'],
                    request_id=idemp_key,
                    manual_enabled=manual_enabled,
                )

            # Strictly post-commit user_direct notification (never rolls back committed credit).
            if sender is not None and not receipt.get('replayed') and receipt.get('outbox_id'):
                notice = await core.deliver_manual_credit_user_notification(pool, sender, receipt['outbox_id'])
                receipt['notification'] = {
                    'outbox_id': receipt['outbox_id'],
                    'delivery_purpose': 'user_direct',
                    'state': notice.get('state', 'pending'),
                    **({'last_error': notice['last_error']} if notice.get('last_error') else {}),
                }
            return ok_response(rid, receipt, status=200)
        except Exception as exc:
            return wrap_error(rid, exc)

    app.router.add_post('/api/v1/admin/manual-credit-targets/resolve', resolve_target)  # API86
    app.router.add_post('/api/v1/admin/manual-credits/preview', preview_credit)         # API87
    app.router.add_post('/api/v1/admin/manual-credits/confirm', confirm_credit)         # API88
