"""Scoped HTTP adapter for R1-18 Referral Policy (API89-93) and Allowlisted Admin Audit (API129)."""
from datetime import datetime, timezone
import json
import re
from uuid import UUID, uuid4

import asyncpg
from aiohttp import web

from elevenbot.core import Rejected, Service
from elevenbot.referrals import own_finances, own_info, own_referral_info, referral_link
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

AUDIT_DOMAINS = frozenset({'admins', 'admission', 'referral', 'gateways', 'presets', 'manual_credit'})
_REV_RE = re.compile(r'^(0|[1-9][0-9]{0,17})$')
_OFFSET_RE = re.compile(r'^(0|[1-9][0-9]{0,6})$')


def _r118():
    from elevenbot import r118_referrals as core
    return core


def _is_r1(request):
    return request.headers.get('X-Contract-Version', '').strip().lower() == 'r1'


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


def _parse_revision(value):
    if type(value) is int and 0 <= value < 2**63:
        return value
    if isinstance(value, str) and _REV_RE.fullmatch(value.strip()):
        parsed = int(value.strip())
        if parsed < 2**63:
            return parsed
    raise _AdapterError('VALIDATION_ERROR', 'Некорректная ревизия.', 422)


def _parse_paging(request, *, default_limit=20, max_limit=50):
    raw_limit = request.query.get('limit')
    if raw_limit is None:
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
        offset = 0
    else:
        if not _OFFSET_RE.fullmatch(raw_cursor):
            raise _AdapterError('VALIDATION_ERROR', 'Некорректный cursor.', 422)
        offset = int(raw_cursor)
        if offset > 5000:
            raise _AdapterError('VALIDATION_ERROR', 'Смещение cursor превышает допустимый предел.', 422)
    return limit, offset


def _parse_utc_timestamp(raw, *, name):
    if raw is None or raw == '':
        return None
    if not isinstance(raw, str):
        raise _AdapterError('VALIDATION_ERROR', f'Некорректный формат времени {name}.', 422)
    try:
        dt = datetime.fromisoformat(raw.strip().replace('Z', '+00:00'))
    except ValueError:
        raise _AdapterError('VALIDATION_ERROR', f'Некорректный формат времени {name}.', 422) from None
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=timezone.utc)
    return dt.astimezone(timezone.utc)


def _audit_entry(
    *,
    entry_id,
    source_namespace,
    source_id,
    operation,
    target_type,
    target_id,
    occurred_at,
    request_id=None,
    actor_id=None,
    before=None,
    after=None,
    reason=None,
    receipt_id=None,
):
    return {
        'id': str(entry_id),
        'source_namespace': source_namespace,
        'source_id': str(source_id),
        'request_id': str(request_id) if request_id is not None else None,
        'actor_id': str(actor_id) if actor_id is not None else None,
        'operation': operation,
        'target_type': target_type,
        'target_id': str(target_id),
        'before': before,
        'after': after,
        'reason': reason,
        'occurred_at': occurred_at.isoformat() if isinstance(occurred_at, datetime) else str(occurred_at),
        'receipt_id': str(receipt_id) if receipt_id is not None else None,
    }


async def _read_admins_audit(conn, *, target_id=None, receipt_id=None, dt_from=None, dt_to=None, limit=20, offset=0):
    if receipt_id is not None:
        return [], False
    try:
        async with conn.transaction():
            rows = await conn.fetch("""
                SELECT e.id, e.telegram_id, e.user_id, e.enabled, e.revision,
                       e.actor_id, e.reason, e.created_at
                FROM r1_admin_role_events e
                WHERE ($1::text IS NULL OR e.user_id::text = $1 OR e.telegram_id::text = $1)
                  AND ($2::timestamptz IS NULL OR e.created_at >= $2)
                  AND ($3::timestamptz IS NULL OR e.created_at < $3)
                ORDER BY e.created_at DESC, e.id DESC
                LIMIT $4 OFFSET $5
            """, target_id, dt_from, dt_to, limit + 1, offset)
    except Exception as exc:
        if type(exc).__name__ not in ('UndefinedTableError', 'UndefinedColumnError'):
            raise
        rows = []
    has_more = len(rows) > limit
    items = [
        _audit_entry(
            entry_id=f"admins:{r['id']}",
            source_namespace='r1_admin_role_events',
            source_id=r['id'],
            actor_id=r['actor_id'],
            operation='admin.grant' if r['enabled'] else 'admin.revoke',
            target_type='admin',
            target_id=str(r['user_id'] or r['telegram_id']),
            before=None,
            after={
                'domain': 'admins',
                'value': {
                    'telegram_id': str(r['telegram_id']),
                    'user_id': str(r['user_id']) if r['user_id'] is not None else None,
                    'active': bool(r['enabled']),
                    'revision': str(r['revision']),
                },
            },
            reason=r['reason'],
            occurred_at=r['created_at'],
        )
        for r in rows[:limit]
    ]
    return items, has_more


async def _read_admission_audit(conn, *, target_id=None, receipt_id=None, dt_from=None, dt_to=None, limit=20, offset=0):
    if receipt_id is not None:
        return [], False
    try:
        async with conn.transaction():
            rows = await conn.fetch("""
                SELECT e.id, e.telegram_id, e.user_id, e.admitted, e.revision,
                       e.actor_id, e.reason, e.created_at
                FROM admission_events e
                WHERE ($1::text IS NULL OR e.user_id::text = $1 OR e.telegram_id::text = $1)
                  AND ($2::timestamptz IS NULL OR e.created_at >= $2)
                  AND ($3::timestamptz IS NULL OR e.created_at < $3)
                ORDER BY e.created_at DESC, e.id DESC
                LIMIT $4 OFFSET $5
            """, target_id, dt_from, dt_to, limit + 1, offset)
    except Exception as exc:
        if type(exc).__name__ not in ('UndefinedTableError', 'UndefinedColumnError'):
            raise
        rows = []
    has_more = len(rows) > limit
    items = [
        _audit_entry(
            entry_id=f"admission:{r['id']}",
            source_namespace='admission_events',
            source_id=r['id'],
            actor_id=r['actor_id'],
            operation='admission.admit' if r['admitted'] else 'admission.revoke',
            target_type='admission',
            target_id=str(r['user_id'] or r['telegram_id']),
            before=None,
            after={
                'domain': 'admission',
                'value': {
                    'telegram_id': str(r['telegram_id']),
                    'user_id': str(r['user_id']) if r['user_id'] is not None else None,
                    'active': bool(r['admitted']),
                    'revision': str(r['revision']),
                },
            },
            reason=r['reason'],
            occurred_at=r['created_at'],
        )
        for r in rows[:limit]
    ]
    return items, has_more


async def _read_gateways_audit(conn, *, target_id=None, receipt_id=None, dt_from=None, dt_to=None, limit=20, offset=0):
    if receipt_id is not None:
        return [], False
    try:
        async with conn.transaction():
            rows = await conn.fetch("""
                SELECT a.id, a.gateway_id, a.action, a.actor_id, a.reason, a.created_at,
                       v.enabled, v.minimum_minor, v.maximum_minor, v.currency
                FROM r119_gateway_audit a
                LEFT JOIN payment_gateway_versions v ON v.id = a.version_id
                WHERE a.preset_id IS NULL
                  AND ($1::text IS NULL OR a.gateway_id = $1)
                  AND ($2::timestamptz IS NULL OR a.created_at >= $2)
                  AND ($3::timestamptz IS NULL OR a.created_at < $3)
                ORDER BY a.created_at DESC, a.id DESC
                LIMIT $4 OFFSET $5
            """, target_id, dt_from, dt_to, limit + 1, offset)
    except Exception as exc:
        if type(exc).__name__ not in ('UndefinedTableError', 'UndefinedColumnError'):
            raise
        rows = []
    has_more = len(rows) > limit
    items = []
    for r in rows[:limit]:
        after_val = (
            {
                'domain': 'gateways',
                'value': {
                    'gateway_id': r['gateway_id'],
                    'enabled': bool(r['enabled']),
                    'minimum_minor': str(r['minimum_minor']),
                    'maximum_minor': str(r['maximum_minor']),
                    'currency': r['currency'],
                },
            }
            if r['currency'] is not None else None
        )
        items.append(_audit_entry(
            entry_id=f"gateways:{r['id']}",
            source_namespace='r119_gateway_audit',
            source_id=r['id'],
            actor_id=r['actor_id'],
            operation=r['action'],
            target_type='gateway',
            target_id=r['gateway_id'],
            before=None,
            after=after_val,
            reason=r['reason'],
            occurred_at=r['created_at'],
        ))
    return items, has_more


async def _read_presets_audit(conn, *, target_id=None, receipt_id=None, dt_from=None, dt_to=None, limit=20, offset=0):
    if receipt_id is not None:
        return [], False
    try:
        async with conn.transaction():
            rows = await conn.fetch("""
                SELECT pv.id, pv.preset_id, pv.gateway_id, pv.amount, pv.currency,
                       pv.enabled, pv.position, pv.actor_id, pv.action, pv.reason, pv.created_at
                FROM r119_preset_versions pv
                WHERE ($1::text IS NULL OR pv.preset_id::text = $1 OR pv.gateway_id = $1)
                  AND ($2::timestamptz IS NULL OR pv.created_at >= $2)
                  AND ($3::timestamptz IS NULL OR pv.created_at < $3)
                ORDER BY pv.created_at DESC, pv.id DESC
                LIMIT $4 OFFSET $5
            """, target_id, dt_from, dt_to, limit + 1, offset)
    except Exception as exc:
        if type(exc).__name__ not in ('UndefinedTableError', 'UndefinedColumnError'):
            raise
        rows = []
    has_more = len(rows) > limit
    items = [
        _audit_entry(
            entry_id=f"presets:{r['id']}",
            source_namespace='r119_preset_versions',
            source_id=r['id'],
            actor_id=r['actor_id'],
            operation=r['action'],
            target_type='preset',
            target_id=str(r['preset_id']),
            before=None,
            after={
                'domain': 'presets',
                'value': {
                    'id': str(r['preset_id']),
                    'gateway_id': r['gateway_id'],
                    'amount_minor': str(r['amount']),
                    'currency': r['currency'],
                    'enabled': bool(r['enabled']),
                    'position': int(r['position']),
                },
            },
            reason=r['reason'],
            occurred_at=r['created_at'],
        )
        for r in rows[:limit]
    ]
    return items, has_more


def register_r118_referrals(app, pool, cfg, account, *, register_user_routes=False):
    service = Service(pool, cfg)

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

    async def read_body(request, allowed, required=None):
        from .web import session_json
        try:
            data = await request.json(loads=session_json)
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
        if lock:
            await conn.execute('SELECT r1_lock_authority()')
        caps = await current_capabilities(conn, actor)
        if caps is None:
            raise _AdapterError('FORBIDDEN', 'Требуются права администратора.', 403)
        return caps

    def wrap_error(rid, exc):
        if isinstance(exc, _AdapterError):
            return error_response(rid, exc.code, exc.message, exc.status)
        core = None
        try:
            core = _r118()
        except ImportError:
            core = None
        if core is not None:
            ref_err = getattr(core, 'ReferralPolicyError', None)
            if ref_err is not None and isinstance(exc, ref_err):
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
    # USER ROUTES (API89, API90 — optional replacement for web.py legacy routes)
    # ------------------------------------------------------------------

    async def user_referral(request):
        rid = rid_for(request)
        r1 = _is_r1(request)
        try:
            bearer(request)
            user = await account(request)
            if not r1:
                info = await own_info(service, user, include_policy=False)
                link = referral_link(cfg.bot_username, info['code'])
                if link:
                    info['link'] = link
                return web.json_response(info)
            info = await own_referral_info(service, user)
            return ok_response(rid, info, status=200)
        except Exception as exc:
            if not r1 and isinstance(exc, web.HTTPException):
                raise
            return wrap_error(rid, exc)

    async def user_referral_finances(request):
        rid = rid_for(request)
        r1 = _is_r1(request)
        try:
            bearer(request)
            user = await account(request)
            if not r1:
                try:
                    page = int(request.query.get('page', '0'))
                    return web.json_response(await own_finances(service, user, page))
                except ValueError:
                    raise web.HTTPBadRequest() from None
            allowed_q = {'cursor', 'limit', 'page'}
            if set(request.query) - allowed_q or any(len(request.query.getall(k)) != 1 for k in request.query):
                raise _AdapterError('VALIDATION_ERROR', 'Недопустимые параметры запроса.', 422)
            limit, offset = _parse_paging(request, default_limit=10, max_limit=50)
            cursor = request.query.get('cursor')
            raw_page = request.query.get('page')
            page = int(raw_page) if raw_page is not None else 0
            data = await own_finances(service, user, page, cursor=cursor, limit=limit)
            return ok_response(rid, data, status=200)
        except Exception as exc:
            if not r1 and isinstance(exc, web.HTTPException):
                raise
            return wrap_error(rid, exc)

    # ------------------------------------------------------------------
    # ADMIN REFERRAL POLICY ROUTES (API91, API92, API93)
    # ------------------------------------------------------------------

    async def admin_get_policy(request):
        rid = rid_for(request)
        try:
            bearer(request)
            if request.query:
                raise _AdapterError('VALIDATION_ERROR', 'Параметры строки запроса не поддерживаются.', 422)
            core = _r118()
            async with pool.acquire() as conn, conn.transaction(isolation='repeatable_read'):
                await conn.execute("SET LOCAL statement_timeout='5s'")
                actor = await account(request, conn)
                await require_admin(conn, actor, lock=False)
                policy = await core.get_policy(conn)
            return ok_response(rid, policy, status=200)
        except Exception as exc:
            return wrap_error(rid, exc)

    async def admin_preview_policy(request):
        rid = rid_for(request)
        try:
            bearer(request)
            if request.query:
                raise _AdapterError('VALIDATION_ERROR', 'Параметры строки запроса не поддерживаются.', 422)
            core = _r118()
            body = await read_body(
                request,
                {
                    'trigger_mode', 'trigger', 'rate_bps', 'min_eligible_units',
                    'expected_revision', 'reason', 'is_rollback', 'rollback_of_version_id',
                    'approval_reference', 'basis', 'basis_kind', 'exclude_sources',
                },
                set(),
            )
            is_rollback = bool(body.get('is_rollback', False))
            trigger_mode = body.get('trigger_mode') or body.get('trigger') or ('CAPTURE_V1' if is_rollback else None)
            if trigger_mode not in ('CAPTURE_V1', 'TOPUP_V2'):
                raise _AdapterError('VALIDATION_ERROR', 'Допустимы только режимы CAPTURE_V1 или TOPUP_V2.', 422)
            rate_bps = body.get('rate_bps')
            if rate_bps is not None and (type(rate_bps) is not int or not 0 <= rate_bps <= 10_000):
                raise _AdapterError('VALIDATION_ERROR', 'Ставка rate_bps должна быть целым числом от 0 до 10000.', 422)
            if rate_bps is None and not is_rollback:
                raise _AdapterError('VALIDATION_ERROR', 'Ставка rate_bps должна быть целым числом от 0 до 10000.', 422)
            expected_rev = (
                _parse_revision(body['expected_revision'])
                if body.get('expected_revision') is not None else None
            )
            min_units = body.get('min_eligible_units', 1)
            if type(min_units) is not int or min_units < 1:
                raise _AdapterError('VALIDATION_ERROR', 'min_eligible_units должно быть целым >= 1.', 422)
            reason = (body.get('reason') or '').strip() if isinstance(body.get('reason'), str) else ''
            approval_ref = body.get('approval_reference')
            if approval_ref is not None and not isinstance(approval_ref, str):
                raise _AdapterError('VALIDATION_ERROR', 'approval_reference должно быть строкой.', 422)
            basis_kind = body.get('basis_kind') if body.get('basis_kind') is not None else body.get('basis')
            exclude_sources = body.get('exclude_sources')
            async with pool.acquire() as conn, conn.transaction():
                await conn.execute("SET LOCAL statement_timeout='5s'")
                actor = await account(request, conn)
                await require_admin(conn, actor, lock=True)
                if expected_rev is None or rate_bps is None:
                    cur = await core.get_policy(conn)
                    if expected_rev is None:
                        expected_rev = int(cur.get('revision', 0))
                    if rate_bps is None:
                        rate_bps = int(cur.get('rate_bps', 500))
                preview = await core.preview_policy(
                    conn,
                    actor,
                    trigger_mode=trigger_mode,
                    rate_bps=rate_bps,
                    expected_revision=expected_rev,
                    reason=reason,
                    min_eligible_units=min_units,
                    approval_reference=approval_ref.strip() if isinstance(approval_ref, str) and approval_ref.strip() else None,
                    basis_kind=basis_kind,
                    exclude_sources=exclude_sources,
                )
            if isinstance(preview, dict):
                preview = dict(preview)
                preview['is_synthetic'] = True
            return ok_response(rid, preview, status=200)
        except Exception as exc:
            return wrap_error(rid, exc)

    async def admin_publish_policy(request):
        rid = rid_for(request)
        try:
            bearer(request)
            if request.query:
                raise _AdapterError('VALIDATION_ERROR', 'Параметры строки запроса не поддерживаются.', 422)
            core = _r118()
            body = await read_body(
                request,
                {
                    'trigger_mode', 'trigger', 'rate_bps', 'min_eligible_units',
                    'expected_revision', 'reason', 'preview_id', 'fingerprint',
                    'approval_reference', 'initial_cutover_approved', 'initial_v2_cutover_approved',
                    'is_rollback', 'rollback_of_version_id',
                    'basis', 'basis_kind', 'exclude_sources',
                    'request_id', 'operation_id',
                },
                {'expected_revision', 'reason'},
            )
            op_id = idempotency_key(request, body=body)
            is_rollback = bool(body.get('is_rollback', False))
            trigger_mode = body.get('trigger_mode') or body.get('trigger') or ('CAPTURE_V1' if is_rollback else None)
            if trigger_mode is None or trigger_mode not in ('CAPTURE_V1', 'TOPUP_V2'):
                raise _AdapterError('VALIDATION_ERROR', 'Допустимы только режимы CAPTURE_V1 или TOPUP_V2.', 422)
            rate_bps = body.get('rate_bps')
            if rate_bps is not None and (type(rate_bps) is not int or not 0 <= rate_bps <= 10_000):
                raise _AdapterError('VALIDATION_ERROR', 'Ставка rate_bps должна быть целым числом от 0 до 10000.', 422)
            expected_rev = _parse_revision(body['expected_revision'])
            reason = body.get('reason')
            if not isinstance(reason, str) or not reason.strip() or len(reason.strip()) > 500:
                raise _AdapterError('VALIDATION_ERROR', 'Необходимо указать непустую причину (до 500 символов).', 422)
            min_units = body.get('min_eligible_units', 1)
            if type(min_units) is not int or min_units < 1:
                raise _AdapterError('VALIDATION_ERROR', 'min_eligible_units должно быть целым >= 1.', 422)
            raw_preview_id = body.get('preview_id')
            raw_fingerprint = body.get('fingerprint')
            approval_ref = body.get('approval_reference')
            if approval_ref is not None and not isinstance(approval_ref, str):
                raise _AdapterError('VALIDATION_ERROR', 'approval_reference должно быть строкой.', 422)
            initial_cutover_approved = bool(
                body.get('initial_cutover_approved', body.get('initial_v2_cutover_approved', False))
            )
            basis_kind = body.get('basis_kind') if body.get('basis_kind') is not None else body.get('basis')
            exclude_sources = body.get('exclude_sources')

            async with pool.acquire() as conn, conn.transaction():
                await conn.execute("SET LOCAL statement_timeout='5s'")
                actor = await account(request, conn)
                await require_admin(conn, actor, lock=True)
                if raw_preview_id is None or not isinstance(raw_fingerprint, str) or not raw_fingerprint.strip():
                    raise _AdapterError(
                        'PREVIEW_REQUIRED',
                        'Для публикации политики требуется актуальный preview_id и fingerprint из предпросмотра.',
                        422,
                    )
                preview_id = _parse_uuid(raw_preview_id, message='Некорректный preview_id.')
                if rate_bps is None:
                    cur = await core.get_policy(conn)
                    rate_bps = int(cur.get('rate_bps', 500))
                published = await core.publish_policy(
                    conn,
                    actor,
                    trigger_mode=trigger_mode,
                    rate_bps=rate_bps,
                    expected_revision=expected_rev,
                    reason=reason.strip(),
                    min_eligible_units=min_units,
                    preview_id=preview_id,
                    fingerprint=raw_fingerprint.strip(),
                    approval_reference=approval_ref.strip() if isinstance(approval_ref, str) and approval_ref.strip() else None,
                    initial_cutover_approved=initial_cutover_approved,
                    basis_kind=basis_kind,
                    exclude_sources=exclude_sources,
                    operation_id=op_id,
                )
            return ok_response(rid, published, status=200)
        except Exception as exc:
            return wrap_error(rid, exc)

    # ------------------------------------------------------------------
    # ADMIN ALLOWLISTED AUDIT ROUTE (API129)
    # ------------------------------------------------------------------

    async def admin_audit(request):
        rid = rid_for(request)
        try:
            bearer(request)
            allowed_q = {'domain', 'cursor', 'limit', 'target_id', 'receipt_id', 'from', 'to'}
            if set(request.query) - allowed_q or any(len(request.query.getall(k)) != 1 for k in request.query):
                raise _AdapterError('VALIDATION_ERROR', 'Недопустимые параметры запроса.', 422)
            domain = request.query.get('domain')
            if domain not in AUDIT_DOMAINS:
                raise _AdapterError(
                    'VALIDATION_ERROR',
                    'Недопустимый domain аудита. Разрешены: admins, admission, referral, gateways, presets, manual_credit.',
                    422,
                )
            limit, offset = _parse_paging(request, default_limit=20, max_limit=50)
            target_id = request.query.get('target_id') or None
            receipt_id = (
                _parse_uuid(request.query['receipt_id'], message='Некорректный receipt_id.')
                if request.query.get('receipt_id') else None
            )
            dt_from = _parse_utc_timestamp(request.query.get('from'), name='from')
            dt_to = _parse_utc_timestamp(request.query.get('to'), name='to')
            if dt_from is not None and dt_to is not None and dt_from >= dt_to:
                raise _AdapterError('VALIDATION_ERROR', 'Параметр from должен быть строго меньше to.', 422)

            next_cursor_override = None
            async with pool.acquire() as conn, conn.transaction(isolation='repeatable_read'):
                await conn.execute("SET LOCAL statement_timeout='5s'")
                actor = await account(request, conn)
                await require_admin(conn, actor, lock=False)
                if domain == 'referral':
                    core = _r118()
                    audit_res = await core.read_referral_audit(
                        conn,
                        cursor=request.query.get('cursor'),
                        limit=limit,
                        target_id=target_id,
                        receipt_id=receipt_id,
                        from_ts=dt_from,
                        to_ts=dt_to,
                    )
                    if isinstance(audit_res, dict):
                        items = audit_res.get('items', [])
                        next_cursor_override = audit_res.get('next_cursor')
                        has_more = bool(audit_res.get('has_more') or next_cursor_override is not None)
                    else:
                        items, has_more = audit_res
                elif domain == 'admins':
                    items, has_more = await _read_admins_audit(
                        conn, target_id=target_id, receipt_id=receipt_id,
                        dt_from=dt_from, dt_to=dt_to, limit=limit, offset=offset,
                    )
                elif domain == 'admission':
                    items, has_more = await _read_admission_audit(
                        conn, target_id=target_id, receipt_id=receipt_id,
                        dt_from=dt_from, dt_to=dt_to, limit=limit, offset=offset,
                    )
                elif domain == 'gateways':
                    items, has_more = await _read_gateways_audit(
                        conn, target_id=target_id, receipt_id=receipt_id,
                        dt_from=dt_from, dt_to=dt_to, limit=limit, offset=offset,
                    )
                elif domain == 'presets':
                    items, has_more = await _read_presets_audit(
                        conn, target_id=target_id, receipt_id=receipt_id,
                        dt_from=dt_from, dt_to=dt_to, limit=limit, offset=offset,
                    )
                else:
                    from elevenbot import r120_manual_credit as _r120
                    mc_res = await _r120.read_manual_credit_audit(
                        conn,
                        cursor=request.query.get('cursor'),
                        limit=limit,
                        target_id=target_id,
                        receipt_id=receipt_id,
                        from_ts=dt_from,
                        to_ts=dt_to,
                    )
                    items = mc_res.get('items', [])
                    next_cursor_override = mc_res.get('next_cursor')
                    has_more = bool(mc_res.get('has_more') or next_cursor_override is not None)

            next_cursor = (
                next_cursor_override
                if domain in ('referral', 'manual_credit') and next_cursor_override is not None
                else (str(offset + limit) if has_more else None)
            )
            return ok_response(rid, {
                'domain': domain,
                'items': items,
                'has_more': has_more,
                'next_cursor': next_cursor,
            }, status=200)
        except Exception as exc:
            return wrap_error(rid, exc)

    if register_user_routes:
        app.router.add_get('/api/v1/referral', user_referral)                              # API89
        app.router.add_get('/api/v1/referral/finances', user_referral_finances)            # API90
    app.router.add_get('/api/v1/admin/referral-policy', admin_get_policy)                  # API91
    app.router.add_post('/api/v1/admin/referral-policy/preview', admin_preview_policy)     # API92
    app.router.add_post('/api/v1/admin/referral-policy/publish', admin_publish_policy)     # API93
    app.router.add_get('/api/v1/admin/audit', admin_audit)                                 # API129
