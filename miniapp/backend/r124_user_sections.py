"""Scoped HTTP adapter for R1-24 User Sections: Wallet Summary, History (API121/U25), and Help (U38)."""
from datetime import datetime, timezone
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
    409: 'CONFLICT',
    422: 'VALIDATION_ERROR',
    428: 'CONSENT_REQUIRED',
    429: 'RATE_LIMITED',
    503: 'SERVICE_UNAVAILABLE',
}

_OFFSET_RE = re.compile(r'^(0|[1-9][0-9]{0,6})$')
_LIMIT_RE = re.compile(r'^[1-9][0-9]*$')
_VALID_MODES = frozenset({'live', 'demo'})

_SUMMARY_ALLOWED_QUERY = frozenset({'mode'})
_HISTORY_ALLOWED_QUERY = frozenset({'cursor', 'limit', 'mode', 'kind', 'from', 'to'})

LEDGER_LABELS = {
    'payment': 'Пополнение (Telegram Stars)',
    'topup': 'Пополнение баланса',
    'manual_credit': 'Ручное промо-начисление',
    'demo_grant': 'Демо-начисление',
    'pilot_grant': 'Тестовое начисление',
    'referral_reward': 'Реферальное начисление',
    'referral_reversal': 'Корректировка реферального начисления',
    'referral_debt_repay': 'Погашение реферальной задолженности',
    'reserve': 'В резерв под задание',
    'task_reserve': 'В резерв под задание',
    'capture': 'Списание из резерва за задание',
    'task_capture': 'Списание из резерва за задание',
    'release': 'Возврат из резерва',
    'task_release': 'Возврат из резерва',
    'task_refund': 'Возврат за задание',
    'refund_hold': 'В резерв для возврата платежа',
    'refund_release': 'Снятие резерва возврата',
    'refund': 'Возврат платежа из резерва',
    'topup_reversal': 'Отмена пополнения',
    'topup_debt_repay': 'Погашение задолженности по пополнению',
}

_HELP_DOCUMENT = {
    'version': 'r1-functional-test-v1',
    'completion_level': 'FUNCTIONAL_TEST',
    'title': 'Помощь / правила теста',
    'sections': [
        {
            'id': 'scope',
            'title': 'Режим работы (FUNCTIONAL_TEST)',
            'body': (
                'Текущая сборка работает исключительно на уровне функционального теста '
                '(FUNCTIONAL_TEST) и не является финальной промышленной версией (STANDARD / HIGH_PRODUCTION).'
            ),
            'items': [
                'Операции в Mini App и Telegram используют общие серверные проверки, права доступа и журнал изменений.',
                'Реальные денежные списания и боевые платные вызовы провайдеров не подтверждаются данным режимом.',
                'Согласия на условия использования и политику конфиденциальности проверяются сервером при каждом обращении.',
            ],
        },
        {
            'id': 'wallet_and_topups',
            'title': 'Баланс, история и пополнения',
            'body': (
                'Токены (darkflow_token) учитываются в неизменяемом журнале операций (ledger) '
                'с разделением режимов учёта (live / demo), резерва и возможной задолженности.'
            ),
            'items': [
                'Ручные промо-начисления, реферальные награды, тестовые начисления и пополнения различаются в истории операций.',
                'Статус пополнения pending или unknown не означает успешную оплату; зачисление происходит только после подтверждения.',
                'При наличии задолженности новые начисления могут частично или полностью направляться на её погашение.',
            ],
        },
        {
            'id': 'studios_and_jobs',
            'title': 'Студии генерации и задания',
            'body': (
                'Доступные модели, параметры и тарифы определяются сервером. '
                'Перед запуском задания рассчитывается котировка и резервируются токены.'
            ),
            'items': [
                'В случае неопределённого ответа внешнего провайдера (uncertain) резерв удерживается до сверки; повторный платный запрос не отправляется.',
                'Библиотека работ хранит ограниченную историю пользовательских генераций.',
            ],
        },
        {
            'id': 'support_and_safety',
            'title': 'Поддержка и ограничения',
            'body': (
                'Обращения в поддержку защищены общим интервалом повторной отправки (cooldown) и проверкой вложений.'
            ),
            'items': [
                'Изображения во вложениях проверяются по сигнатуре файла, а метаданные EXIF удаляются сервером.',
                'Клиентские формы не обладают правами администратора и не задают цену или владельца операции.',
            ],
        },
    ],
}


class _AdapterError(Rejected):
    """Typed HTTP validation/domain error for R1-24 user sections."""

    def __init__(self, code, message, status=422):
        super().__init__(message)
        self.code = code
        self.message = message
        self.status = status


def _check_query_keys(request, allowed):
    """Reject unknown or duplicate query parameters with 422 VALIDATION_ERROR."""
    if set(request.query) - allowed or any(len(request.query.getall(k)) != 1 for k in request.query):
        raise _AdapterError('VALIDATION_ERROR', 'Недопустимые параметры запроса.', 422)


def _parse_uuid(value, *, message='Некорректный UUID.'):
    """Parse a UUID string strictly or raise 422 VALIDATION_ERROR."""
    if isinstance(value, UUID):
        return value
    if not isinstance(value, str) or not value.strip():
        raise _AdapterError('VALIDATION_ERROR', message, 422)
    try:
        return UUID(value.strip())
    except (ValueError, TypeError, AttributeError):
        raise _AdapterError('VALIDATION_ERROR', message, 422) from None


def _parse_mode(request, *, default=None):
    """Validate optional mode query parameter ('live'|'demo')."""
    if 'mode' not in request.query:
        return default
    mode = request.query['mode']
    if mode not in _VALID_MODES:
        raise _AdapterError('VALIDATION_ERROR', 'Некорректный параметр mode. Допустимы: live, demo.', 422)
    return mode


def _parse_paging(request, *, default_limit=20, max_limit=50):
    """Parse bounded offset-style cursor (0..5000) and limit (1..50)."""
    if 'limit' in request.query:
        raw_limit = request.query['limit']
        if not _LIMIT_RE.fullmatch(raw_limit):
            raise _AdapterError('VALIDATION_ERROR', 'Некорректный параметр limit.', 422)
        limit = int(raw_limit)
        if not 1 <= limit <= max_limit:
            raise _AdapterError('VALIDATION_ERROR', f'Параметр limit должен быть от 1 до {max_limit}.', 422)
    else:
        limit = default_limit

    if 'cursor' in request.query:
        raw_cursor = request.query['cursor']
        if raw_cursor == '':
            offset = 0
        else:
            if not _OFFSET_RE.fullmatch(raw_cursor):
                raise _AdapterError('VALIDATION_ERROR', 'Некорректный параметр cursor.', 422)
            offset = int(raw_cursor)
            if offset > 5000:
                raise _AdapterError('VALIDATION_ERROR', 'Смещение cursor превышает допустимый предел (5000).', 422)
    else:
        offset = 0
    return limit, offset


def _parse_utc_timestamp(raw, *, name):
    """Parse an ISO-8601 timestamp query parameter into UTC datetime."""
    if not isinstance(raw, str) or not raw.strip():
        raise _AdapterError('VALIDATION_ERROR', f'Некорректный формат времени {name}.', 422)
    try:
        dt = datetime.fromisoformat(raw.strip().replace('Z', '+00:00'))
    except ValueError:
        raise _AdapterError('VALIDATION_ERROR', f'Некорректный формат времени {name}.', 422) from None
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=timezone.utc)
    return dt.astimezone(timezone.utc)


def _signed_amount(da: int, dr: int) -> str:
    """Format signed token delta from immutable ledger (da, dr) without fabricating state."""
    value = da if da != 0 else dr
    return f'+{value}' if value > 0 else str(value)


def _derive_source(row, *, manual_credit_operation_id=None):
    """Derive safe source_ref and optional typed link from owned FK columns only."""
    if row['payment_id'] is not None:
        pid = str(row['payment_id'])
        return f'payment:{pid}', 'payment', pid
    if row['task_quote_id'] is not None:
        qid = str(row['task_quote_id'])
        return f'task_quote:{qid}', 'task_quote', qid
    if row['job_id'] is not None:
        jid = str(row['job_id'])
        return f'job:{jid}', 'job', jid
    if row['kind'] == 'manual_credit':
        op_str = str(manual_credit_operation_id) if manual_credit_operation_id is not None else None
        return f"manual_credit:{op_str or row['id']}", 'manual_credit', op_str
    return f"{row['kind']}:{row['id']}", None, None


def _serialize_history_item(row, *, include_linked=False, manual_credit_operation_id=None):
    """Serialize an owned ledger movement row into a safe API121/U25 payload."""
    da = int(row['da'])
    dr = int(row['dr'])
    kind = str(row['kind'])
    source_ref, linked_type, linked_id = _derive_source(
        row, manual_credit_operation_id=manual_credit_operation_id,
    )
    created = row['created_at']
    created_str = created.astimezone(timezone.utc).isoformat() if isinstance(created, datetime) else str(created)
    item = {
        'ledger_id': str(row['id']),
        'kind': kind,
        'label': LEDGER_LABELS.get(kind, kind),
        'mode': row['mode'],
        'da': str(da),
        'dr': str(dr),
        'signed_amount': _signed_amount(da, dr),
        'unit': 'darkflow_token',
        'source_ref': source_ref,
        'created_at': created_str,
    }
    if include_linked:
        item['linked_type'] = linked_type
        item['linked_id'] = linked_id
    return item


def register_r124_user_sections(app, pool, cfg, account, service=None):
    """Mount R1-24 user section routes (wallet summary, history, detail, and help)."""
    del service  # Read-only endpoints use the shared DB pool and account authority directly.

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

    def error_response(rid, code, message, status):
        return web.json_response(
            {
                'error': {
                    'code': code,
                    'message': message,
                    'retryable': status in (429, 503),
                },
                'request_id': rid,
            },
            status=status,
            headers={'X-Request-ID': rid},
        )

    def wrap_error(rid, exc):
        if isinstance(exc, _AdapterError):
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

    async def wallet_summary(request):
        rid = rid_for(request)
        try:
            bearer(request)
            _check_query_keys(request, _SUMMARY_ALLOWED_QUERY)
            default_mode = getattr(cfg, 'balance_wallet_mode', 'live')
            if default_mode not in _VALID_MODES:
                default_mode = 'live'
            mode = _parse_mode(request, default=default_mode)

            async with pool.acquire() as conn, conn.transaction(isolation='repeatable_read'):
                await conn.execute("SET LOCAL statement_timeout='5s'")
                user = await account(request, conn)
                wallet_row = await conn.fetchrow(
                    'SELECT available, reserved FROM wallets WHERE user_id = $1 AND mode = $2',
                    user, mode,
                )
                debt_amount = await conn.fetchval(
                    'SELECT amount FROM wallet_debts WHERE user_id = $1 AND mode = $2',
                    user, mode,
                )
            return ok_response(rid, {
                'mode': mode,
                'available': str(int(wallet_row['available'])) if wallet_row is not None else '0',
                'reserved': str(int(wallet_row['reserved'])) if wallet_row is not None else '0',
                'debt': str(int(debt_amount)) if debt_amount is not None else '0',
                'unit': 'darkflow_token',
                'consent_current': True,
            })
        except Exception as exc:
            return wrap_error(rid, exc)

    async def wallet_history(request):
        rid = rid_for(request)
        try:
            bearer(request)
            _check_query_keys(request, _HISTORY_ALLOWED_QUERY)
            limit, offset = _parse_paging(request, default_limit=20, max_limit=50)
            mode = _parse_mode(request, default=None)

            kind = None
            if 'kind' in request.query:
                kind = request.query['kind']
                if kind not in LEDGER_LABELS:
                    raise _AdapterError('VALIDATION_ERROR', 'Некорректный фильтр kind.', 422)

            dt_from = _parse_utc_timestamp(request.query['from'], name='from') if 'from' in request.query else None
            dt_to = _parse_utc_timestamp(request.query['to'], name='to') if 'to' in request.query else None
            if dt_from is not None and dt_to is not None and dt_from >= dt_to:
                raise _AdapterError('VALIDATION_ERROR', 'Параметр from должен быть строго меньше to.', 422)

            async with pool.acquire() as conn, conn.transaction(isolation='repeatable_read'):
                await conn.execute("SET LOCAL statement_timeout='5s'")
                user = await account(request, conn)
                rows = await conn.fetch(
                    """
                    SELECT l.id, l.mode, l.kind, l.da, l.dr,
                           l.job_id, l.payment_id, l.task_quote_id, l.created_at
                    FROM ledger l
                    WHERE l.user_id = $1
                      AND ($2::text IS NULL OR l.mode = $2)
                      AND ($3::text IS NULL OR l.kind = $3)
                      AND ($4::timestamptz IS NULL OR l.created_at >= $4)
                      AND ($5::timestamptz IS NULL OR l.created_at < $5)
                    ORDER BY l.created_at DESC, l.id DESC
                    LIMIT $6 OFFSET $7
                    """,
                    user, mode, kind, dt_from, dt_to, limit + 1, offset,
                )

            has_more = len(rows) > limit
            items = [_serialize_history_item(row) for row in rows[:limit]]
            next_cursor = str(offset + limit) if has_more else None
            return ok_response(rid, {
                'items': items,
                'has_more': has_more,
                'next_cursor': next_cursor,
            })
        except Exception as exc:
            return wrap_error(rid, exc)

    async def wallet_history_detail(request):
        rid = rid_for(request)
        try:
            bearer(request)
            if request.query:
                raise _AdapterError('VALIDATION_ERROR', 'Параметры строки запроса не поддерживаются.', 422)
            ledger_id = _parse_uuid(request.match_info.get('id'), message='Некорректный идентификатор операции.')

            async with pool.acquire() as conn, conn.transaction(isolation='repeatable_read'):
                await conn.execute("SET LOCAL statement_timeout='5s'")
                user = await account(request, conn)
                row = await conn.fetchrow(
                    """
                    SELECT l.id, l.mode, l.kind, l.da, l.dr,
                           l.job_id, l.payment_id, l.task_quote_id, l.created_at
                    FROM ledger l
                    WHERE l.id = $1 AND l.user_id = $2
                    """,
                    ledger_id, user,
                )
                if row is None:
                    raise _AdapterError('NOT_FOUND', 'Операция не найдена.', 404)

                manual_op_id = None
                if row['kind'] == 'manual_credit':
                    has_receipts = await conn.fetchval(
                        "SELECT to_regclass('manual_credit_receipts') IS NOT NULL"
                    )
                    if has_receipts:
                        manual_op_id = await conn.fetchval(
                            """
                            SELECT operation_id
                            FROM manual_credit_receipts
                            WHERE ledger_id = $1 AND target_user_id = $2
                            """,
                            ledger_id, user,
                        )

            return ok_response(
                rid,
                _serialize_history_item(
                    row, include_linked=True, manual_credit_operation_id=manual_op_id,
                ),
            )
        except Exception as exc:
            return wrap_error(rid, exc)

    async def help_info(request):
        rid = rid_for(request)
        try:
            if request.query:
                raise _AdapterError('VALIDATION_ERROR', 'Параметры строки запроса не поддерживаются.', 422)
            if request.headers.get('Authorization') is not None:
                bearer(request)
                async with pool.acquire() as conn, conn.transaction(isolation='repeatable_read'):
                    await conn.execute("SET LOCAL statement_timeout='5s'")
                    await account(request, conn)
            return ok_response(rid, _HELP_DOCUMENT)
        except Exception as exc:
            return wrap_error(rid, exc)

    app.router.add_get('/api/v1/wallet/summary', wallet_summary)
    app.router.add_get('/api/v1/wallet/history', wallet_history)          # API121
    app.router.add_get('/api/v1/wallet/history/{id}', wallet_history_detail)  # U25
    app.router.add_get('/api/v1/help', help_info)                         # U38
