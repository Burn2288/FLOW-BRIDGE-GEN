"""R1-23 Canonical Domain Events, Notification Routing, Outbox, and Delivery Lifecycle engine.

Implements OS-04, API111..API114, API125, and RP-S4-076..084:
- Versioned Telegram group/topic routing with default, per-selector override, and explicit disable;
- Transactional canonical domain_events + notification_outbox pinning route_version_id/revision;
- Strict payload minimization (no secrets, tokens, initData, launch URLs, webhooks, prompts, private URLs, raw bodies);
- Fenced outbox worker lifecycle with network calls strictly outside DB transactions, RetryAfter priority,
  bounded 10/60/300/1800s backoff, max 5 attempts / 24h deadline, non-recursive operations.delivery_failed,
  zero auto-retries on unknown, and evidence-based API125 reconciliation.
- Critical boundary: finance.manual.credited NEVER routes into admin group top-up routes (user_direct only).
"""
from contextlib import asynccontextmanager
from datetime import datetime, timedelta, timezone
import hashlib
import json
import random
import re
from uuid import UUID, uuid4

from .core import Rejected

MAX_DELIVERY_ATTEMPTS = 5
DELIVERY_DEADLINE_HOURS = 24
RETRY_BACKOFF_SECONDS = (10, 60, 300, 1800)
DEFAULT_MAX_JITTER_SECONDS = 5
DEFAULT_LEASE_SECONDS = 60
ROUTE_LOCK_KEY = (921231, 1)

DEFAULT_EVENT_FAMILY = '__default__'
GENERATION_EVENT_FAMILIES = frozenset({
    'generation.succeeded',
    'generation.failed',
    'generation.uncertain',
})
GENERATION_KINDS = ('image', 'video', 'audio', 'music')

DOMAIN_EVENT_TYPES = frozenset({
    'finance.topup.credited',
    'finance.manual.credited',
    'payment.failed',
    'payment.reconciliation_required',
    'generation.succeeded',
    'generation.failed',
    'generation.uncertain',
    'support.ticket_created',
    'support.reply_recorded',
    'operations.delivery_failed',
})

ROUTABLE_EVENT_FAMILIES = frozenset({
    DEFAULT_EVENT_FAMILY,
    'finance.topup.credited',
    'payment.failed',
    'payment.reconciliation_required',
    'generation.succeeded',
    'generation.failed',
    'generation.uncertain',
    'support.ticket_created',
    'support.reply_recorded',
    'operations.delivery_failed',
})

DELIVERY_STATES = frozenset({
    'pending',
    'claimed',
    'sending',
    'sent',
    'retry_wait',
    'unavailable',
    'failed',
    'unknown',
    'suppressed',
})
TERMINAL_STATES = frozenset({'sent', 'failed', 'unavailable', 'suppressed'})
DELIVERY_PURPOSES = frozenset({'admin_group', 'user_direct', 'route_test'})

_REV_RE = re.compile(r'^(0|[1-9][0-9]{0,17})$')
_OFFSET_RE = re.compile(r'^(0|[1-9][0-9]{0,6})$')
_NEG_INT64_RE = re.compile(r'^-[1-9][0-9]{0,18}$')
_POS_INT32_RE = re.compile(r'^[1-9][0-9]{0,9}$')
_ERROR_CODE_RE = re.compile(r'^[A-Za-z0-9_.:-]{1,64}$')

_SAFE_PAYLOAD_ALLOWLIST = frozenset({
    'event_id',
    'correlation_id',
    'request_id',
    'occurred_at',
    'created_at',
    'status',
    'state',
    'error_code',
    'safe_reason',
    'code',
    'unit',
    'currency',
    'amount',
    'credits',
    'masked_account',
    'receipt_ref',
    'receipt_id',
    'operation_id',
    'payment_id',
    'job_id',
    'quote_id',
    'model_id',
    'model',
    'category',
    'kind',
    'provider',
    'ticket_id',
    'reply_id',
    'attachment_count',
    'attachment_types',
    'delivery_id',
    'failed_event_type',
    'attempts',
    'is_synthetic',
    'mode',
    'funding_origin',
    'source_kind',
})

_FORBIDDEN_KEY_FRAGMENTS = (
    'secret',
    'token',
    'password',
    'passwd',
    'bearer',
    'auth',
    'init_data',
    'initdata',
    'launch',
    'webhook',
    'raw',
    'prompt',
    'body',
    'text',
    'message',
    'url',
    'link',
    'download',
    'media',
    'card',
    'phone',
    'email',
    'cookie',
    'signature',
    'header',
    'pii',
)

_FORBIDDEN_VALUE_RE = re.compile(
    r'(https?://|tg://|ftp://|data:|bearer\s+|initdata|auth_date=|query_id=|\b\d{6,}:[A-Za-z0-9_-]{20,})',
    re.IGNORECASE,
)

_WEAK_EVIDENCE_REFS = frozenset({
    'unknown',
    'ok',
    'yes',
    'no',
    'manual',
    'retry',
    'force',
    'admin',
    'confirmed',
    'sent',
    'not_sent',
    'n/a',
    'na',
    'none',
    'null',
    'test',
    'checked',
    'approved',
    'placeholder',
})

VALID_EVIDENCE_SOURCE_KINDS = frozenset({
    'telegram_receipt',
    'admin_chat_audit',
    'transport_log',
    'synthetic_test',
})

_DEFAULT_STATUS = {
    'INVALID_INPUT': 422,
    'INVALID_GROUP_OR_TOPIC': 422,
    'INVALID_TARGET': 422,
    'UNKNOWN_EVENT': 422,
    'INVALID_EVENT_SELECTOR': 422,
    'INSUFFICIENT_EVIDENCE': 422,
    'ADMIN_REQUIRED': 403,
    'FORBIDDEN': 403,
    'TEST_TARGET_DENIED': 403,
    'TARGET_NOT_APPROVED': 403,
    'NOT_FOUND': 404,
    'REVISION_CONFLICT': 409,
    'IDEMPOTENCY_CONFLICT': 409,
    'UNSAFE_RETRY': 409,
    'DELIVERY_NOT_UNKNOWN': 409,
    'SERVICE_UNAVAILABLE': 503,
}


class NotificationError(Rejected):
    def __init__(self, code, message=None, status=None, *, current_revision=None):
        super().__init__(message or code)
        self.code = code
        self.message = message or code
        self.status = _DEFAULT_STATUS.get(code, 422) if status is None else status
        self.current_revision = current_revision


def _json(value):
    return json.dumps(value, sort_keys=True, separators=(',', ':'), ensure_ascii=True, default=str)


def _decode(value):
    if value is None:
        return None
    return json.loads(value) if isinstance(value, str) else value


def _now(override=None):
    if override is None:
        return datetime.now(timezone.utc)
    if override.tzinfo is None:
        return override.replace(tzinfo=timezone.utc)
    return override.astimezone(timezone.utc)


@asynccontextmanager
async def _acquire_tx(pool_or_conn):
    if hasattr(pool_or_conn, 'acquire'):
        async with pool_or_conn.acquire() as conn, conn.transaction():
            yield conn
    elif pool_or_conn.is_in_transaction():
        yield pool_or_conn
    else:
        async with pool_or_conn.transaction():
            yield pool_or_conn


def _parse_uuid(value, *, code='INVALID_INPUT', status=422, message='Некорректный UUID.'):
    if isinstance(value, UUID):
        return value
    if not isinstance(value, str):
        raise NotificationError(code, message, status)
    try:
        return UUID(value.strip())
    except (ValueError, TypeError, AttributeError):
        raise NotificationError(code, message, status) from None


def _parse_revision(value):
    if type(value) is int and 0 <= value < 2**63:
        return value
    if isinstance(value, str) and _REV_RE.fullmatch(value.strip()):
        parsed = int(value.strip())
        if parsed < 2**63:
            return parsed
    raise NotificationError('INVALID_INPUT', 'Некорректная ревизия.', 422)


def _parse_reason(value, *, required=True, default='Notification routing update'):
    if value is None or (isinstance(value, str) and not value.strip() and not required):
        if required:
            raise NotificationError('INVALID_INPUT', 'Укажите причину изменения (1–200 символов).', 422)
        return default
    if not isinstance(value, str) or '\x00' in value or any(0xD800 <= ord(c) <= 0xDFFF for c in value):
        raise NotificationError('INVALID_INPUT', 'Некорректная причина изменения.', 422)
    trimmed = value.strip()
    if not 1 <= len(trimmed) <= 200:
        raise NotificationError('INVALID_INPUT', 'Причина изменения должна содержать от 1 до 200 символов.', 422)
    return trimmed


def _parse_group_id(value, *, required=False):
    if value is None or value == '':
        if required:
            raise NotificationError('INVALID_GROUP_OR_TOPIC', 'Требуется отрицательный Telegram group_id.', 422)
        return None
    if type(value) is int:
        parsed = value
    elif isinstance(value, str) and _NEG_INT64_RE.fullmatch(value.strip()):
        parsed = int(value.strip())
    else:
        raise NotificationError(
            'INVALID_GROUP_OR_TOPIC',
            'group_id должен быть отрицательным 64-битным целым числом Telegram.',
            422,
        )
    if not -(2**63) <= parsed < 0:
        raise NotificationError(
            'INVALID_GROUP_OR_TOPIC',
            'group_id должен быть отрицательным 64-битным целым числом Telegram.',
            422,
        )
    return parsed


def _parse_thread_id(value):
    if value is None or value == '':
        return None
    if type(value) is int:
        parsed = value
    elif isinstance(value, str) and _POS_INT32_RE.fullmatch(value.strip()):
        parsed = int(value.strip())
    else:
        raise NotificationError(
            'INVALID_GROUP_OR_TOPIC',
            'thread_id должен быть положительным 32-битным целым числом или null.',
            422,
        )
    if not 1 <= parsed <= 2**31 - 1:
        raise NotificationError(
            'INVALID_GROUP_OR_TOPIC',
            'thread_id должен быть положительным 32-битным целым числом или null.',
            422,
        )
    return parsed


def _parse_paging(cursor=None, limit=50, *, max_limit=50):
    if type(limit) is not int or not 1 <= limit <= max_limit:
        raise NotificationError('INVALID_INPUT', f'Параметр limit должен быть от 1 до {max_limit}.', 422)
    if cursor is None or str(cursor).strip() == '':
        return limit, 0
    raw = str(cursor).strip()
    if not _OFFSET_RE.fullmatch(raw):
        raise NotificationError('INVALID_INPUT', 'Некорректный cursor.', 422)
    offset = int(raw)
    if offset > 5000:
        raise NotificationError('INVALID_INPUT', 'Смещение cursor превышает допустимый предел.', 422)
    return limit, offset


def _validate_selector(event_family, kind=None, *, allow_default=True):
    if not isinstance(event_family, str) or not event_family.strip():
        raise NotificationError('UNKNOWN_EVENT', 'Не указан тип события event_family.', 422)
    family = event_family.strip()
    if family not in ROUTABLE_EVENT_FAMILIES or (not allow_default and family == DEFAULT_EVENT_FAMILY):
        raise NotificationError('UNKNOWN_EVENT', f'Неподдерживаемое событие маршрутизации: {family}.', 422)
    if kind is not None and not isinstance(kind, str):
        raise NotificationError('INVALID_EVENT_SELECTOR', 'Некорректный тип студии kind.', 422)
    clean_kind = kind.strip() if isinstance(kind, str) and kind.strip() else None
    if family in GENERATION_EVENT_FAMILIES:
        if clean_kind not in GENERATION_KINDS:
            raise NotificationError(
                'INVALID_EVENT_SELECTOR',
                'Для событий generation.* обязателен kind: image, video, audio или music.',
                422,
            )
    else:
        if clean_kind is not None:
            raise NotificationError(
                'INVALID_EVENT_SELECTOR',
                f'Для события {family} параметр kind должен быть null.',
                422,
            )
    return family, clean_kind


def _validate_safe_error_code(error_code):
    if error_code is None:
        return None
    raw = str(error_code).strip()
    if not raw:
        return None
    if _ERROR_CODE_RE.fullmatch(raw) and not _FORBIDDEN_VALUE_RE.search(raw):
        return raw
    return 'DELIVERY_ERROR'


def _validate_evidence_ref(evidence_ref):
    if not isinstance(evidence_ref, str) or '\x00' in evidence_ref:
        raise NotificationError(
            'INSUFFICIENT_EVIDENCE',
            'Требуется структурированное подтверждающее доказательство evidence_ref.',
            422,
        )
    if any(ord(c) < 32 or 0xD800 <= ord(c) <= 0xDFFF for c in evidence_ref):
        raise NotificationError('INSUFFICIENT_EVIDENCE', 'evidence_ref содержит недопустимые символы.', 422)
    cleaned = evidence_ref.strip()
    if not 8 <= len(cleaned) <= 200:
        raise NotificationError(
            'INSUFFICIENT_EVIDENCE',
            'evidence_ref должен содержать от 8 до 200 символов.',
            422,
        )
    if cleaned.lower() in _WEAK_EVIDENCE_REFS:
        raise NotificationError(
            'INSUFFICIENT_EVIDENCE',
            'Формальная заглушка не является достаточным доказательством доставки.',
            422,
        )
    has_structured_sep = any(sep in cleaned for sep in (':', '#', '-', '/', '='))
    has_digit = any(ch.isdigit() for ch in cleaned)
    has_alpha = any(ch.isalpha() for ch in cleaned)
    if not (has_alpha and (has_digit or has_structured_sep)):
        raise NotificationError(
            'INSUFFICIENT_EVIDENCE',
            'evidence_ref должен ссылаться на конкретную запись или идентификатор проверки (например tg-msg:12345).',
            422,
        )
    return cleaned


def sanitize_safe_payload(event_type, raw_payload=None):
    """Build strictly allowlisted, minimized safe_payload for domain_events.

    Drops secrets, tokens, initData, launch URLs, raw webhooks, full prompts,
    private media/download URLs, raw report bodies, and non-allowlisted keys.
    """
    if raw_payload is None:
        return {}
    if not isinstance(raw_payload, dict):
        return {}
    safe = {}
    for raw_key, val in raw_payload.items():
        if not isinstance(raw_key, str):
            continue
        key = raw_key.strip()
        lowered = key.lower()
        if key not in _SAFE_PAYLOAD_ALLOWLIST:
            continue
        if any(frag in lowered for frag in _FORBIDDEN_KEY_FRAGMENTS):
            continue
        if val is None or type(val) is bool or type(val) is int:
            safe[key] = val
        elif isinstance(val, UUID):
            safe[key] = str(val)
        elif isinstance(val, str):
            cleaned = val.strip()
            if (
                not cleaned
                or len(cleaned) > 128
                or '\x00' in cleaned
                or '\n' in cleaned
                or '\r' in cleaned
                or _FORBIDDEN_VALUE_RE.search(cleaned)
            ):
                continue
            safe[key] = cleaned
        elif key == 'attachment_types' and isinstance(val, (list, tuple)):
            items = []
            for item in val[:10]:
                if isinstance(item, str):
                    s = item.strip()
                    if s and len(s) <= 32 and not _FORBIDDEN_VALUE_RE.search(s):
                        items.append(s)
            safe[key] = items
    return safe


def format_notification_text(delivery_row, event_row=None):
    """Render concise, secret-free notification text strictly from safe_payload metadata."""
    if delivery_row.get('is_synthetic') or delivery_row.get('delivery_purpose') == 'route_test':
        return (
            f"[SYNTHETIC TEST] Notification route check "
            f"(delivery={delivery_row['id']}, route_rev={delivery_row.get('route_revision')})"
        )
    event_type = (event_row or {}).get('event_type') or delivery_row.get('event_type') or 'event'
    kind = (event_row or {}).get('kind') or delivery_row.get('kind')
    agg_id = (event_row or {}).get('aggregate_id') or str(delivery_row.get('event_id') or delivery_row['id'])
    payload = _decode((event_row or {}).get('safe_payload')) or {}
    if not isinstance(payload, dict):
        payload = {}
    parts = [f"[{event_type}{(':' + kind) if kind else ''}] ref={agg_id}"]
    for key in (
        'status',
        'state',
        'amount',
        'credits',
        'unit',
        'currency',
        'model',
        'model_id',
        'masked_account',
        'attachment_count',
        'error_code',
        'safe_reason',
        'funding_origin',
        'source_kind',
    ):
        if key in payload and payload[key] is not None:
            parts.append(f'{key}={payload[key]}')
    return ' | '.join(parts)[:512]


# ---------------------------------------------------------------------------
# Authority & Admin Idempotency Helpers
# ---------------------------------------------------------------------------

async def _require_admin_authority(conn, actor_id, *, lock=True):
    actor_uid = _parse_uuid(actor_id, code='ADMIN_REQUIRED', status=403, message='Требуются права администратора.')
    from .admin_authority import current_capabilities
    authority = await current_capabilities(conn, actor_uid, lock=lock)
    if authority is None:
        raise NotificationError('ADMIN_REQUIRED', 'Требуются права администратора.', 403)
    return actor_uid, authority


async def _require_admin(conn, actor_id, *, lock=True):
    actor_uid, _ = await _require_admin_authority(conn, actor_id, lock=lock)
    return actor_uid


async def _admin_operation(conn, actor_uid, operation_id, command):
    op = _parse_uuid(operation_id, code='INVALID_INPUT', status=422, message='Некорректный Idempotency-Key.')
    digest = hashlib.sha256(_json(command).encode('utf-8')).hexdigest()
    await conn.execute('SELECT pg_advisory_xact_lock(hashtextextended($1, 1230))', f'{actor_uid}:{op}')
    old = await conn.fetchrow(
        'SELECT request_hash, result FROM notification_admin_operations WHERE actor_id=$1 AND operation_id=$2',
        actor_uid,
        op,
    )
    if old is not None:
        if old['request_hash'] != digest:
            raise NotificationError(
                'IDEMPOTENCY_CONFLICT',
                'Ключ идемпотентности уже использован для другой команды.',
                409,
            )
        return op, digest, _decode(old['result'])
    return op, digest, None


async def _save_admin_receipt(conn, actor_uid, op, digest, result):
    await conn.execute(
        'INSERT INTO notification_admin_operations(actor_id, operation_id, request_hash, result) VALUES($1,$2,$3,$4::jsonb)',
        actor_uid,
        op,
        digest,
        _json(result),
    )
    return result


async def lock_notification_routes(conn):
    row = await conn.fetchrow("SELECT * FROM notification_route_heads WHERE id='default' FOR UPDATE")
    if row is None:
        raise NotificationError('SERVICE_UNAVAILABLE', 'Реестр маршрутов уведомлений не инициализирован.', 503)
    await conn.execute('SELECT pg_advisory_xact_lock($1::int, $2::int)', ROUTE_LOCK_KEY[0], ROUTE_LOCK_KEY[1])
    return row


# ---------------------------------------------------------------------------
# Approved Synthetic Test Targets (Owner-Managed)
# ---------------------------------------------------------------------------

async def register_approved_test_target(
    conn,
    actor_id,
    *,
    group_id,
    thread_id=None,
    label,
    approval_reference,
):
    """Register an owner-approved synthetic group/topic target for API113 test sends."""
    actor_uid, authority = await _require_admin_authority(conn, actor_id, lock=True)
    if not authority.get('protected_owner'):
        raise NotificationError(
            'FORBIDDEN',
            'Регистрация разрешённых тестовых целей доступна только владельцу (protected_owner).',
            403,
        )
    gid = _parse_group_id(group_id, required=True)
    tid = _parse_thread_id(thread_id)
    if not isinstance(label, str) or not 1 <= len(label.strip()) <= 120:
        raise NotificationError('INVALID_INPUT', 'Укажите label (1–120 символов).', 422)
    clean_ref = _parse_reason(approval_reference, required=True)
    target_id = uuid4()
    try:
        row = await conn.fetchrow(
            """INSERT INTO notification_approved_test_targets(
                   id, group_id, thread_id, label, approved_by_user_id, approval_reference, active)
               VALUES($1,$2,$3,$4,$5,$6,true)
               RETURNING *""",
            target_id,
            gid,
            tid,
            label.strip(),
            actor_uid,
            clean_ref,
        )
    except Exception as exc:
        if type(exc).__name__ == 'UniqueViolationError':
            raise NotificationError('IDEMPOTENCY_CONFLICT', 'approval_reference уже существует.', 409) from None
        raise
    return {
        'id': str(row['id']),
        'group_id': str(row['group_id']),
        'thread_id': int(row['thread_id']) if row['thread_id'] is not None else None,
        'label': row['label'],
        'approved_by_user_id': str(row['approved_by_user_id']),
        'approval_reference': row['approval_reference'],
        'active': bool(row['active']),
        'created_at': row['created_at'].isoformat(),
    }


async def deactivate_approved_test_target(conn, actor_id, *, approval_reference=None, target_id=None):
    actor_uid, authority = await _require_admin_authority(conn, actor_id, lock=True)
    if not authority.get('protected_owner'):
        raise NotificationError('FORBIDDEN', 'Отзыв тестовой цели доступен только владельцу.', 403)
    if target_id is not None:
        tid = _parse_uuid(target_id)
        row = await conn.fetchrow(
            'UPDATE notification_approved_test_targets SET active=false WHERE id=$1 RETURNING *',
            tid,
        )
    elif approval_reference is not None:
        row = await conn.fetchrow(
            'UPDATE notification_approved_test_targets SET active=false WHERE approval_reference=$1 RETURNING *',
            str(approval_reference).strip(),
        )
    else:
        raise NotificationError('INVALID_INPUT', 'Укажите target_id или approval_reference.', 422)
    if row is None:
        raise NotificationError('NOT_FOUND', 'Тестовая цель не найдена.', 404)
    return {'id': str(row['id']), 'active': bool(row['active'])}


# ---------------------------------------------------------------------------
# Route DTOs, Resolution, API111 & API112
# ---------------------------------------------------------------------------

def _route_dto(row):
    return {
        'id': str(row['id']),
        'revision': str(row['revision']),
        'event_family': row['event_family'],
        'kind': row['kind'],
        'selector_key': row['selector_key'],
        'is_default': bool(row['is_default']),
        'enabled': bool(row['enabled']),
        'group_id': str(row['group_id']) if row['group_id'] is not None else None,
        'thread_id': int(row['thread_id']) if row['thread_id'] is not None else None,
        'state': row['state'],
        'configured_status': 'configured_unverified' if row['enabled'] else 'disabled',
        'updated_at': (row['published_at'] or row['created_at']).isoformat(),
    }


async def get_notification_routes(conn, actor_id=None, *, limit=50, cursor=None):
    """API111: Read active published/disabled notification routes with decimal string int64 group IDs."""
    if actor_id is not None:
        await _require_admin(conn, actor_id, lock=False)
    lim, offset = _parse_paging(cursor=cursor, limit=limit, max_limit=50)
    head = await conn.fetchrow("SELECT * FROM notification_route_heads WHERE id='default'")
    if head is None:
        raise NotificationError('SERVICE_UNAVAILABLE', 'Реестр маршрутов уведомлений не инициализирован.', 503)
    rows = await conn.fetch(
        """SELECT *
           FROM notification_route_versions
           WHERE state = 'published'
           ORDER BY is_default DESC, event_family ASC, kind ASC NULLS FIRST, id ASC
           LIMIT $1 OFFSET $2""",
        lim + 1,
        offset,
    )
    items = [_route_dto(r) for r in rows[:lim]]
    has_enabled = any(item['enabled'] for item in items)
    return {
        'items': items,
        'routes': items,
        'revision': str(head['revision']),
        'configured_status': 'configured_unverified' if has_enabled else 'unconfigured',
        'updated_at': head['updated_at'].isoformat(),
        'next_cursor': str(offset + lim) if len(rows) > lim else None,
    }


async def put_notification_routes(
    conn,
    actor_id,
    *,
    expected_revision,
    routes,
    reason,
    operation_id=None,
):
    """API112: Validate & publish full notification route batch atomically under CAS."""
    actor_uid = await _require_admin(conn, actor_id, lock=True)
    expected = _parse_revision(expected_revision)
    clean_reason = _parse_reason(reason, required=True)
    if not isinstance(routes, list):
        raise NotificationError('INVALID_INPUT', 'Поле routes должно быть списком.', 422)
    if len(routes) > 50:
        raise NotificationError('INVALID_INPUT', 'Слишком много маршрутов в одном пакете.', 422)

    normalized = []
    seen_selectors = set()
    for raw in routes:
        if not isinstance(raw, dict):
            raise NotificationError('INVALID_INPUT', 'Каждый маршрут должен быть объектом.', 422)
        family, kind = _validate_selector(raw.get('event_family'), raw.get('kind'), allow_default=True)
        enabled = raw.get('enabled')
        if type(enabled) is not bool:
            raise NotificationError('INVALID_INPUT', 'Поле enabled должно быть логическим.', 422)
        raw_gid = raw.get('group_id')
        raw_tid = raw.get('thread_id')
        gid = _parse_group_id(raw_gid, required=enabled)
        tid = _parse_thread_id(raw_tid)
        if tid is not None and gid is None:
            raise NotificationError(
                'INVALID_GROUP_OR_TOPIC',
                'Нельзя указать thread_id без отрицательного group_id.',
                422,
            )
        selector_key = f'{family}:{kind or ""}'
        if selector_key in seen_selectors:
            raise NotificationError(
                'INVALID_EVENT_SELECTOR',
                f'Дублирующийся селектор маршрута в одном пакете: {selector_key}.',
                422,
            )
        seen_selectors.add(selector_key)
        normalized.append({
            'event_family': family,
            'kind': kind,
            'selector_key': selector_key,
            'is_default': family == DEFAULT_EVENT_FAMILY,
            'enabled': enabled,
            'group_id': gid,
            'thread_id': tid,
        })

    normalized.sort(key=lambda r: (not r['is_default'], r['event_family'], r['kind'] or ''))

    if operation_id is not None:
        op, digest, replay = await _admin_operation(conn, actor_uid, operation_id, {
            'action': 'notification.routes.put',
            'expected_revision': expected,
            'reason': clean_reason,
            'routes': normalized,
        })
        if replay is not None:
            return replay
    else:
        op = digest = None

    head = await lock_notification_routes(conn)
    if int(head['revision']) != expected:
        raise NotificationError(
            'REVISION_CONFLICT',
            'Ревизия маршрутов уведомлений изменилась.',
            409,
            current_revision=str(head['revision']),
        )

    prior_rows = await conn.fetch(
        "SELECT * FROM notification_route_versions WHERE state = 'published' ORDER BY selector_key ASC FOR UPDATE"
    )
    before_snapshot = [_route_dto(r) for r in prior_rows]
    prior_by_selector = {r['selector_key']: r['id'] for r in prior_rows}

    if prior_rows:
        await conn.execute(
            "UPDATE notification_route_versions SET state = 'superseded' WHERE state = 'published'"
        )

    new_rev = expected + 1
    now_ts = _now()
    inserted_rows = []
    for item in normalized:
        ver_id = uuid4()
        row = await conn.fetchrow(
            """INSERT INTO notification_route_versions(
                   id, revision, event_family, kind, is_default, enabled,
                   group_id, thread_id, state, supersedes_id, reason, created_by, published_at)
               VALUES($1,$2,$3,$4,$5,$6,$7,$8,'published',$9,$10,$11,$12)
               RETURNING *""",
            ver_id,
            new_rev,
            item['event_family'],
            item['kind'],
            item['is_default'],
            item['enabled'],
            item['group_id'],
            item['thread_id'],
            prior_by_selector.get(item['selector_key']),
            clean_reason,
            actor_uid,
            now_ts,
        )
        inserted_rows.append(row)

    updated_head = await conn.fetchrow(
        """UPDATE notification_route_heads
           SET revision = $1, reason = $2, updated_by = $3, updated_at = $4
           WHERE id = 'default'
           RETURNING *""",
        new_rev,
        clean_reason,
        actor_uid,
        now_ts,
    )

    after_items = [_route_dto(r) for r in inserted_rows]
    await conn.execute(
        """INSERT INTO notification_admin_audit(
               id, actor_id, operation, route_version_id, outbox_id,
               before_state, after_state, reason, request_id)
           VALUES($1,$2,'notification.route_published',$3,NULL,$4::jsonb,$5::jsonb,$6,$7)""",
        uuid4(),
        actor_uid,
        inserted_rows[0]['id'] if inserted_rows else None,
        _json({'revision': str(expected), 'routes': before_snapshot}),
        _json({'revision': str(new_rev), 'routes': after_items}),
        clean_reason,
        op,
    )

    has_enabled = any(item['enabled'] for item in after_items)
    result = {
        'items': after_items,
        'routes': after_items,
        'revision': str(new_rev),
        'configured_status': 'configured_unverified' if has_enabled else 'unconfigured',
        'updated_at': updated_head['updated_at'].isoformat(),
    }
    if op is not None:
        return await _save_admin_receipt(conn, actor_uid, op, digest, result)
    return result


async def resolve_route(conn, event_family, kind=None):
    """Resolve effective group/topic route for (event_family, kind).

    Exact OS-04 precedence:
    1) Exact selector override enabled -> use override group/topic;
    2) Exact selector override disabled -> suppressed ('override_disabled'), NEVER falls back to default;
    3) No override & __default__ enabled -> use default group/topic;
    4) Otherwise -> suppressed ('no_route').
    """
    family, clean_kind = _validate_selector(event_family, kind, allow_default=True)
    selector_key = f'{family}:{clean_kind or ""}'
    default_key = f'{DEFAULT_EVENT_FAMILY}:'
    rows = await conn.fetch(
        """SELECT *
           FROM notification_route_versions
           WHERE state = 'published' AND selector_key = ANY($1::text[])""",
        [selector_key, default_key] if family != DEFAULT_EVENT_FAMILY else [default_key],
    )
    by_key = {r['selector_key']: r for r in rows}

    if family == DEFAULT_EVENT_FAMILY:
        default_row = by_key.get(default_key)
        if default_row is not None and default_row['enabled'] and default_row['group_id'] is not None:
            return {
                'resolved': True,
                'suppressed_reason': None,
                'route_version_id': default_row['id'],
                'route_revision': int(default_row['revision']),
                'group_id': int(default_row['group_id']),
                'thread_id': int(default_row['thread_id']) if default_row['thread_id'] is not None else None,
                'is_default': True,
            }
        return {
            'resolved': False,
            'suppressed_reason': 'override_disabled' if default_row is not None else 'no_route',
            'route_version_id': default_row['id'] if default_row is not None else None,
            'route_revision': int(default_row['revision']) if default_row is not None else 0,
            'group_id': None,
            'thread_id': None,
            'is_default': True,
        }

    override = by_key.get(selector_key)
    if override is not None:
        if override['enabled'] and override['group_id'] is not None:
            return {
                'resolved': True,
                'suppressed_reason': None,
                'route_version_id': override['id'],
                'route_revision': int(override['revision']),
                'group_id': int(override['group_id']),
                'thread_id': int(override['thread_id']) if override['thread_id'] is not None else None,
                'is_default': False,
            }
        return {
            'resolved': False,
            'suppressed_reason': 'override_disabled',
            'route_version_id': override['id'],
            'route_revision': int(override['revision']),
            'group_id': None,
            'thread_id': None,
            'is_default': False,
        }

    default_row = by_key.get(default_key)
    if default_row is not None and default_row['enabled'] and default_row['group_id'] is not None:
        return {
            'resolved': True,
            'suppressed_reason': None,
            'route_version_id': default_row['id'],
            'route_revision': int(default_row['revision']),
            'group_id': int(default_row['group_id']),
            'thread_id': int(default_row['thread_id']) if default_row['thread_id'] is not None else None,
            'is_default': True,
        }
    return {
        'resolved': False,
        'suppressed_reason': 'no_route',
        'route_version_id': default_row['id'] if default_row is not None else None,
        'route_revision': int(default_row['revision']) if default_row is not None else 0,
        'group_id': None,
        'thread_id': None,
        'is_default': True,
    }


# ---------------------------------------------------------------------------
# Canonical Domain Event Producer & Transactional Outbox
# ---------------------------------------------------------------------------

async def record_domain_event_and_enqueue(
    conn,
    *,
    event_type,
    kind=None,
    aggregate_type,
    aggregate_id,
    aggregate_revision=None,
    source_key,
    user_id=None,
    actor_id=None,
    request_id=None,
    channel='server',
    raw_payload=None,
    financial_ledger_id=None,
    stage='notify',
    delivery_purpose=None,
    target_chat_id=None,
    is_synthetic=False,
):
    """Record canonical domain_events row & enqueue pinned notification_outbox inside caller tx.

    - Normalizes legacy 'payment.credited' -> 'finance.topup.credited' preserving source_key/aggregate_id.
    - Enforces proven kind in (image, video, audio, music) for generation.* events.
    - Enforces finance.manual.credited -> delivery_purpose='user_direct' (NEVER admin_group top-up routes).
    - Strictly minimizes safe_payload before persistence.
    """
    if not isinstance(event_type, str) or not event_type.strip():
        raise NotificationError('UNKNOWN_EVENT', 'Не указан event_type.', 422)
    canonical_type = event_type.strip()
    if canonical_type == 'payment.credited':
        canonical_type = 'finance.topup.credited'
    if canonical_type not in DOMAIN_EVENT_TYPES:
        raise NotificationError('UNKNOWN_EVENT', f'Неподдерживаемый event_type: {canonical_type}.', 422)

    if kind is not None and not isinstance(kind, str):
        raise NotificationError('INVALID_EVENT_SELECTOR', 'Некорректный kind события.', 422)
    clean_kind = kind.strip() if isinstance(kind, str) and kind.strip() else None
    if canonical_type in GENERATION_EVENT_FAMILIES:
        if clean_kind not in GENERATION_KINDS:
            raise NotificationError(
                'INVALID_EVENT_SELECTOR',
                'Для generation.* требуется достоверный kind (image, video, audio, music).',
                422,
            )
    else:
        if clean_kind is not None:
            raise NotificationError(
                'INVALID_EVENT_SELECTOR',
                f'Для {canonical_type} параметр kind должен быть null.',
                422,
            )

    if not isinstance(aggregate_type, str) or not 1 <= len(aggregate_type.strip()) <= 64:
        raise NotificationError('INVALID_INPUT', 'Некорректный aggregate_type.', 422)
    if not isinstance(aggregate_id, str) or not 1 <= len(aggregate_id.strip()) <= 128:
        raise NotificationError('INVALID_INPUT', 'Некорректный aggregate_id.', 422)
    if not isinstance(source_key, str) or not 1 <= len(source_key.strip()) <= 256:
        raise NotificationError('INVALID_INPUT', 'Некорректный source_key.', 422)
    if aggregate_revision is not None and (type(aggregate_revision) is not int or aggregate_revision < 0):
        raise NotificationError('INVALID_INPUT', 'Некорректный aggregate_revision.', 422)

    agg_type = aggregate_type.strip()
    agg_id = aggregate_id.strip()
    src_key = source_key.strip()
    clean_stage = stage.strip() if isinstance(stage, str) and stage.strip() else 'notify'
    clean_channel = channel.strip() if isinstance(channel, str) and channel.strip() else 'server'

    user_uid = _parse_uuid(user_id) if user_id is not None else None
    actor_uid = _parse_uuid(actor_id) if actor_id is not None else None
    req_uid = _parse_uuid(request_id) if request_id is not None else None
    ledger_uid = _parse_uuid(financial_ledger_id) if financial_ledger_id is not None else None

    # Critical boundary: finance.manual.credited MUST NEVER enter admin_group top-up routes!
    if canonical_type == 'finance.manual.credited':
        if delivery_purpose is not None and delivery_purpose != 'user_direct':
            raise NotificationError(
                'INVALID_EVENT_SELECTOR',
                'Событие finance.manual.credited допускает только delivery_purpose=user_direct.',
                422,
            )
        purpose = 'user_direct'
    elif delivery_purpose is None:
        purpose = 'user_direct' if canonical_type == 'support.reply_recorded' else 'admin_group'
    else:
        if delivery_purpose not in ('admin_group', 'user_direct'):
            raise NotificationError('INVALID_INPUT', 'Недопустимый delivery_purpose.', 422)
        purpose = delivery_purpose

    safe_payload = sanitize_safe_payload(canonical_type, raw_payload)
    new_event_id = uuid4()

    inserted_event_id = await conn.fetchval(
        """INSERT INTO domain_events(
               id, event_type, kind, aggregate_type, aggregate_id, aggregate_revision,
               source_key, user_id, actor_id, request_id, channel, schema_version,
               safe_payload, financial_ledger_id)
           VALUES($1,$2,$3,$4,$5,$6,$7,$8,$9,$10,$11,1,$12::jsonb,$13)
           ON CONFLICT DO NOTHING
           RETURNING id""",
        new_event_id,
        canonical_type,
        clean_kind,
        agg_type,
        agg_id,
        aggregate_revision,
        src_key,
        user_uid,
        actor_uid,
        req_uid,
        clean_channel,
        _json(safe_payload),
        ledger_uid,
    )

    if inserted_event_id is None:
        existing_ev = await conn.fetchrow(
            'SELECT * FROM domain_events WHERE source_key = $1',
            src_key,
        )
        if existing_ev is None and aggregate_revision is not None:
            existing_ev = await conn.fetchrow(
                """SELECT * FROM domain_events
                   WHERE aggregate_type=$1 AND aggregate_id=$2 AND event_type=$3 AND aggregate_revision=$4""",
                agg_type,
                agg_id,
                canonical_type,
                aggregate_revision,
            )
        if existing_ev is None:
            raise NotificationError('REVISION_CONFLICT', 'Конфликт записи доменного события.', 409)
        existing_outbox = await conn.fetchrow(
            """SELECT * FROM notification_outbox
               WHERE event_id=$1 AND delivery_purpose=$2 AND stage=$3
               ORDER BY created_at ASC LIMIT 1""",
            existing_ev['id'],
            purpose,
            clean_stage,
        )
        return {
            'event_id': str(existing_ev['id']),
            'event_type': existing_ev['event_type'],
            'kind': existing_ev['kind'],
            'duplicate': True,
            'outbox_id': str(existing_outbox['id']) if existing_outbox is not None else None,
            'delivery_id': str(existing_outbox['id']) if existing_outbox is not None else None,
            'state': existing_outbox['state'] if existing_outbox is not None else None,
            'suppressed_reason': existing_outbox['suppressed_reason'] if existing_outbox is not None else None,
            'route_version_id': (
                str(existing_outbox['route_version_id'])
                if existing_outbox is not None and existing_outbox['route_version_id'] is not None
                else None
            ),
            'route_revision': (
                str(existing_outbox['route_revision'])
                if existing_outbox is not None and existing_outbox['route_revision'] is not None
                else None
            ),
            'target_chat_id': (
                str(existing_outbox['target_chat_id'])
                if existing_outbox is not None and existing_outbox['target_chat_id'] is not None
                else None
            ),
            'target_thread_id': existing_outbox['target_thread_id'] if existing_outbox is not None else None,
        }

    event_id = inserted_event_id
    route_version_id = None
    route_revision = None
    eff_chat_id = None
    eff_thread_id = None
    suppressed_reason = None

    if purpose == 'admin_group':
        route = await resolve_route(conn, canonical_type, clean_kind)
        route_version_id = route['route_version_id']
        route_revision = route['route_revision']
        if route['resolved']:
            eff_chat_id = route['group_id']
            eff_thread_id = route['thread_id']
            outbox_state = 'pending'
        else:
            outbox_state = 'suppressed'
            suppressed_reason = route['suppressed_reason']
        delivery_key = f"{event_id}:{purpose}:{route_version_id or 'none'}:{clean_stage}"
    else:
        # user_direct: completely isolated from admin group route config!
        if target_chat_id is not None:
            if type(target_chat_id) is int and target_chat_id > 0:
                eff_chat_id = target_chat_id
            elif isinstance(target_chat_id, str) and re.fullmatch(r'^[1-9][0-9]{0,18}$', target_chat_id.strip()):
                eff_chat_id = int(target_chat_id.strip())
            else:
                raise NotificationError('INVALID_TARGET', 'Для user_direct требуется положительный Telegram chat_id.', 422)
        elif user_uid is not None:
            tg_ext = await conn.fetchval(
                "SELECT external_id FROM identities WHERE platform='telegram' AND user_id=$1",
                user_uid,
            )
            if tg_ext is not None and int(tg_ext) > 0:
                eff_chat_id = int(tg_ext)
        if eff_chat_id is not None:
            outbox_state = 'pending'
        else:
            outbox_state = 'suppressed'
            suppressed_reason = 'no_user_chat'
        delivery_key = f"{event_id}:user_direct:{eff_chat_id or 'none'}:{clean_stage}"

    now_ts = _now()
    deadline_ts = now_ts + timedelta(hours=DELIVERY_DEADLINE_HOURS)
    outbox_id = uuid4()
    outbox_row = await conn.fetchrow(
        """INSERT INTO notification_outbox(
               id, revision, event_id, delivery_purpose, stage, delivery_key,
               route_version_id, route_revision, target_chat_id, target_thread_id,
               user_id, state, suppressed_reason, attempts, max_attempts,
               next_at, deadline_at, is_synthetic, created_at, updated_at)
           VALUES($1,0,$2,$3,$4,$5,$6,$7,$8,$9,$10,$11,$12,0,$13,$14,$15,$16,$14,$14)
           ON CONFLICT (delivery_key) DO NOTHING
           RETURNING *""",
        outbox_id,
        event_id,
        purpose,
        clean_stage,
        delivery_key,
        route_version_id,
        route_revision,
        eff_chat_id,
        eff_thread_id,
        user_uid,
        outbox_state,
        suppressed_reason,
        MAX_DELIVERY_ATTEMPTS,
        now_ts,
        deadline_ts,
        bool(is_synthetic),
    )
    if outbox_row is None:
        outbox_row = await conn.fetchrow(
            'SELECT * FROM notification_outbox WHERE delivery_key = $1',
            delivery_key,
        )

    return {
        'event_id': str(event_id),
        'event_type': canonical_type,
        'kind': clean_kind,
        'duplicate': False,
        'outbox_id': str(outbox_row['id']),
        'delivery_id': str(outbox_row['id']),
        'state': outbox_row['state'],
        'suppressed_reason': outbox_row['suppressed_reason'],
        'route_version_id': str(outbox_row['route_version_id']) if outbox_row['route_version_id'] is not None else None,
        'route_revision': str(outbox_row['route_revision']) if outbox_row['route_revision'] is not None else None,
        'target_chat_id': str(outbox_row['target_chat_id']) if outbox_row['target_chat_id'] is not None else None,
        'target_thread_id': outbox_row['target_thread_id'],
    }


# ---------------------------------------------------------------------------
# API113: Synthetic Approved-Target Test Send
# ---------------------------------------------------------------------------

async def request_route_test_send(
    conn,
    actor_id,
    *,
    event_family,
    kind=None,
    target_revision,
    operation_id=None,
):
    """API113: Enqueue synthetic test delivery to a pre-approved test group/topic only (202)."""
    actor_uid = await _require_admin(conn, actor_id, lock=True)
    family, clean_kind = _validate_selector(event_family, kind, allow_default=True)
    expected_rev = _parse_revision(target_revision)

    if operation_id is not None:
        op, digest, replay = await _admin_operation(conn, actor_uid, operation_id, {
            'action': 'notification.routes.test',
            'event_family': family,
            'kind': clean_kind,
            'target_revision': expected_rev,
        })
        if replay is not None:
            return replay
    else:
        op = digest = None

    head = await conn.fetchrow("SELECT * FROM notification_route_heads WHERE id='default' FOR SHARE")
    if head is None:
        raise NotificationError('SERVICE_UNAVAILABLE', 'Реестр маршрутов уведомлений не инициализирован.', 503)
    if int(head['revision']) != expected_rev:
        raise NotificationError(
            'REVISION_CONFLICT',
            'Ревизия маршрутов изменилась; обновите конфигурацию перед тестом.',
            409,
            current_revision=str(head['revision']),
        )

    route = await resolve_route(conn, family, clean_kind)
    if not route['resolved'] or route['group_id'] is None:
        raise NotificationError(
            'TARGET_NOT_APPROVED',
            'Для выбранного события не настроен активный маршрут.',
            422,
            current_revision=str(head['revision']),
        )

    approved = await conn.fetchrow(
        """SELECT *
           FROM notification_approved_test_targets
           WHERE active = true
             AND group_id = $1
             AND thread_id IS NOT DISTINCT FROM $2
           LIMIT 1""",
        route['group_id'],
        route['thread_id'],
    )
    if approved is None:
        raise NotificationError(
            'TARGET_NOT_APPROVED',
            'Целевая группа/тема не входит в утверждённый владельцем список тестовых целей.',
            403,
            current_revision=str(head['revision']),
        )

    now_ts = _now()
    delivery_id = uuid4()
    delivery_key = f'route-test:{op or delivery_id}'
    await conn.execute(
        """INSERT INTO notification_outbox(
               id, revision, event_id, delivery_purpose, stage, delivery_key,
               route_version_id, route_revision, target_chat_id, target_thread_id,
               user_id, state, suppressed_reason, attempts, max_attempts,
               next_at, deadline_at, is_synthetic, created_at, updated_at)
           VALUES($1,0,NULL,'route_test','test',$2,$3,$4,$5,$6,NULL,'pending',NULL,0,$7,$8,$9,true,$8,$8)""",
        delivery_id,
        delivery_key,
        route['route_version_id'],
        expected_rev,
        route['group_id'],
        route['thread_id'],
        MAX_DELIVERY_ATTEMPTS,
        now_ts,
        now_ts + timedelta(hours=DELIVERY_DEADLINE_HOURS),
    )

    await conn.execute(
        """INSERT INTO notification_admin_audit(
               id, actor_id, operation, route_version_id, outbox_id,
               before_state, after_state, reason, request_id)
           VALUES($1,$2,'notification.test_requested',$3,$4,NULL,$5::jsonb,$6,$7)""",
        uuid4(),
        actor_uid,
        route['route_version_id'],
        delivery_id,
        _json({
            'event_family': family,
            'kind': clean_kind,
            'route_revision': str(expected_rev),
            'target_chat_id': str(route['group_id']),
            'target_thread_id': route['thread_id'],
            'approved_target_id': str(approved['id']),
            'is_synthetic': True,
        }),
        'Synthetic route test requested',
        op,
    )

    result = {
        'delivery_id': str(delivery_id),
        'id': str(delivery_id),
        'state': 'pending',
        'event_family': family,
        'kind': clean_kind,
        'route_revision': str(expected_rev),
        'target_chat_id': str(route['group_id']),
        'target_thread_id': route['thread_id'],
        'is_synthetic': True,
    }
    if op is not None:
        return await _save_admin_receipt(conn, actor_uid, op, digest, result)
    return result


# ---------------------------------------------------------------------------
# Worker Delivery Lifecycle (Fenced Claim -> Network Outside TX -> CAS Outcome)
# ---------------------------------------------------------------------------

async def _emit_delivery_failed_diagnostic(conn, outbox_row, *, error_code, now_ts):
    """Emit non-recursive operations.delivery_failed diagnostic event on terminal outbox failure."""
    if outbox_row['is_synthetic'] or outbox_row['event_id'] is None:
        return None
    orig = await conn.fetchrow(
        'SELECT event_type, kind FROM domain_events WHERE id=$1',
        outbox_row['event_id'],
    )
    if orig is None or orig['event_type'] == 'operations.delivery_failed':
        # Strict non-recursion guard: never notify about a failed operations.delivery_failed!
        return None
    return await record_domain_event_and_enqueue(
        conn,
        event_type='operations.delivery_failed',
        kind=None,
        aggregate_type='notification_outbox',
        aggregate_id=str(outbox_row['id']),
        source_key=f"delivery-failed:{outbox_row['id']}",
        channel='worker',
        raw_payload={
            'delivery_id': str(outbox_row['id']),
            'failed_event_type': orig['event_type'],
            'error_code': _validate_safe_error_code(error_code) or 'DELIVERY_FAILED',
            'attempts': int(outbox_row['attempts']),
        },
        stage='diagnostic',
        delivery_purpose='admin_group',
    )


async def claim_next_delivery(conn, *, now=None, lease_seconds=DEFAULT_LEASE_SECONDS):
    """Claim one due pending/retry_wait outbox item with durable fence & lease.

    Never claims sent, suppressed, failed, unavailable, or unknown rows.
    If a due row has already exhausted attempts or deadline_at, marks it terminal failed.
    """
    now_ts = _now(now)
    while True:
        row = await conn.fetchrow(
            """SELECT *
               FROM notification_outbox
               WHERE state IN ('pending', 'retry_wait')
                 AND next_at <= $1
               ORDER BY next_at ASC, created_at ASC, id ASC
               FOR UPDATE SKIP LOCKED
               LIMIT 1""",
            now_ts,
        )
        if row is None:
            return None

        if int(row['attempts']) >= int(row['max_attempts']) or now_ts >= row['deadline_at']:
            failed_row = await conn.fetchrow(
                """UPDATE notification_outbox
                   SET state = 'failed',
                       last_error = COALESCE(last_error, 'RETRY_EXHAUSTED'),
                       fence = NULL,
                       lease_until = NULL,
                       revision = revision + 1,
                       updated_at = $2
                   WHERE id = $1
                   RETURNING *""",
                row['id'],
                now_ts,
            )
            await conn.execute(
                """INSERT INTO notification_delivery_attempts(
                       id, outbox_id, attempt_no, fence, outcome, error_code, started_at, finished_at)
                   VALUES($1,$2,$3,NULL,'failed','RETRY_EXHAUSTED',$4,$4)""",
                uuid4(),
                row['id'],
                int(row['attempts']),
                now_ts,
            )
            await _emit_delivery_failed_diagnostic(conn, failed_row, error_code='RETRY_EXHAUSTED', now_ts=now_ts)
            continue

        fence = uuid4()
        attempt_no = int(row['attempts']) + 1
        lease_until = now_ts + timedelta(seconds=lease_seconds)
        claimed = await conn.fetchrow(
            """UPDATE notification_outbox
               SET state = 'sending',
                   attempts = $2,
                   fence = $3,
                   lease_until = $4,
                   revision = revision + 1,
                   updated_at = $5
               WHERE id = $1
               RETURNING *""",
            row['id'],
            attempt_no,
            fence,
            lease_until,
            now_ts,
        )
        attempt_id = uuid4()
        await conn.execute(
            """INSERT INTO notification_delivery_attempts(
                   id, outbox_id, attempt_no, fence, outcome, started_at)
               VALUES($1,$2,$3,$4,'in_flight',$5)""",
            attempt_id,
            claimed['id'],
            attempt_no,
            fence,
            now_ts,
        )

        event_row = None
        if claimed['event_id'] is not None:
            ev = await conn.fetchrow('SELECT * FROM domain_events WHERE id=$1', claimed['event_id'])
            if ev is not None:
                event_row = dict(ev)

        claimed_dict = dict(claimed)
        return {
            'id': claimed['id'],
            'outbox_id': claimed['id'],
            'attempt_id': attempt_id,
            'attempt_no': attempt_no,
            'fence': fence,
            'revision': int(claimed['revision']),
            'event_id': claimed['event_id'],
            'event_type': event_row['event_type'] if event_row is not None else None,
            'kind': event_row['kind'] if event_row is not None else None,
            'delivery_purpose': claimed['delivery_purpose'],
            'route_version_id': claimed['route_version_id'],
            'route_revision': claimed['route_revision'],
            'target_chat_id': claimed['target_chat_id'],
            'target_thread_id': claimed['target_thread_id'],
            'is_synthetic': bool(claimed['is_synthetic']),
            'safe_payload': _decode(event_row['safe_payload']) if event_row is not None else {},
            'text': format_notification_text(claimed_dict, event_row),
            'lease_until': lease_until,
        }


async def complete_delivery_attempt(
    pool,
    outbox_id,
    fence,
    *,
    outcome,
    message_ids=None,
    error_code=None,
    retry_after=None,
    now=None,
    max_jitter=DEFAULT_MAX_JITTER_SECONDS,
):
    """Finalize a fenced delivery attempt inside a short DB transaction."""
    oid = _parse_uuid(outbox_id)
    fence_uid = _parse_uuid(fence)
    if outcome not in ('sent', 'retryable', 'rejected', 'unavailable', 'unknown'):
        raise NotificationError('INVALID_INPUT', f'Некорректный исход доставки: {outcome}.', 422)
    safe_err = _validate_safe_error_code(error_code)
    now_ts = _now(now)

    msg_ids = None
    if message_ids is not None:
        if type(message_ids) is int:
            msg_ids = [message_ids]
        elif isinstance(message_ids, (list, tuple)) and all(type(m) is int for m in message_ids):
            msg_ids = list(message_ids)
        else:
            raise NotificationError('INVALID_INPUT', 'message_ids должен быть списком целых чисел.', 422)

    retry_after_val = None
    if retry_after is not None:
        if type(retry_after) is not int or retry_after < 0:
            raise NotificationError('INVALID_INPUT', 'retry_after должен быть неотрицательным целым числом.', 422)
        retry_after_val = retry_after

    async with _acquire_tx(pool) as conn:
        row = await conn.fetchrow('SELECT * FROM notification_outbox WHERE id=$1 FOR UPDATE', oid)
        if row is None:
            raise NotificationError('NOT_FOUND', 'Доставка не найдена.', 404)
        if row['state'] not in ('claimed', 'sending') or row['fence'] != fence_uid:
            raise NotificationError(
                'REVISION_CONFLICT',
                'Устаревший fence доставки или состояние уже завершено.',
                409,
                current_revision=str(row['revision']),
            )

        attempt_outcome = outcome
        new_next_at = row['next_at']
        new_last_error = safe_err
        emit_diag = False

        if outcome == 'sent':
            new_state = 'sent'
            new_last_error = None
        elif outcome == 'unknown':
            new_state = 'unknown'
            new_last_error = safe_err or 'DELIVERY_UNKNOWN'
        elif outcome in ('rejected', 'unavailable'):
            new_state = 'unavailable' if outcome == 'unavailable' else 'failed'
            new_last_error = safe_err or ('TARGET_UNAVAILABLE' if outcome == 'unavailable' else 'DELIVERY_REJECTED')
            emit_diag = True
        else:
            # retryable
            idx = min(max(int(row['attempts']) - 1, 0), len(RETRY_BACKOFF_SECONDS) - 1)
            base_delay = RETRY_BACKOFF_SECONDS[idx]
            jitter = random.randint(0, max_jitter) if max_jitter and max_jitter > 0 else 0
            delay = max(base_delay + jitter, retry_after_val or 0)
            candidate_next = now_ts + timedelta(seconds=delay)
            if int(row['attempts']) >= int(row['max_attempts']) or candidate_next >= row['deadline_at']:
                new_state = 'failed'
                attempt_outcome = 'failed'
                new_last_error = safe_err or 'RETRY_EXHAUSTED'
                emit_diag = True
            else:
                new_state = 'retry_wait'
                new_next_at = candidate_next
                new_last_error = safe_err or 'RETRYABLE_ERROR'

        updated = await conn.fetchrow(
            """UPDATE notification_outbox
               SET state = $2,
                   next_at = $3,
                   fence = NULL,
                   lease_until = NULL,
                   message_ids = COALESCE($4::bigint[], message_ids),
                   last_error = $5,
                   revision = revision + 1,
                   updated_at = $6
               WHERE id = $1
               RETURNING *""",
            oid,
            new_state,
            new_next_at,
            msg_ids,
            new_last_error,
            now_ts,
        )

        updated_att = await conn.fetchval(
            """UPDATE notification_delivery_attempts
               SET outcome = $3,
                   error_code = $4,
                   retry_after_seconds = $5,
                   message_ids = $6::bigint[],
                   finished_at = $7
               WHERE outbox_id = $1 AND fence = $2 AND outcome = 'in_flight'
               RETURNING id""",
            oid,
            fence_uid,
            attempt_outcome,
            new_last_error,
            retry_after_val,
            msg_ids,
            now_ts,
        )
        if updated_att is None:
            await conn.execute(
                """INSERT INTO notification_delivery_attempts(
                       id, outbox_id, attempt_no, fence, outcome, error_code,
                       retry_after_seconds, message_ids, started_at, finished_at)
                   VALUES($1,$2,$3,$4,$5,$6,$7,$8::bigint[],$9,$9)""",
                uuid4(),
                oid,
                int(updated['attempts']),
                fence_uid,
                attempt_outcome,
                new_last_error,
                retry_after_val,
                msg_ids,
                now_ts,
            )

        diagnostic = None
        if emit_diag:
            diagnostic = await _emit_delivery_failed_diagnostic(
                conn, updated, error_code=new_last_error, now_ts=now_ts
            )

        return {
            'id': str(updated['id']),
            'delivery_id': str(updated['id']),
            'revision': str(updated['revision']),
            'state': updated['state'],
            'attempts': int(updated['attempts']),
            'max_attempts': int(updated['max_attempts']),
            'next_at': updated['next_at'].isoformat() if updated['next_at'] is not None else None,
            'last_error': updated['last_error'],
            'message_ids': [str(m) for m in updated['message_ids']] if updated['message_ids'] else None,
            'diagnostic_delivery': diagnostic,
        }


async def process_one_delivery(
    pool,
    sender,
    *,
    now=None,
    max_jitter=DEFAULT_MAX_JITTER_SECONDS,
    lease_seconds=DEFAULT_LEASE_SECONDS,
):
    """Execute one delivery step: short claim TX -> network send OUTSIDE TX -> short completion TX."""
    now_ts = _now(now)
    async with _acquire_tx(pool) as conn:
        claimed = await claim_next_delivery(conn, now=now_ts, lease_seconds=lease_seconds)
    if claimed is None:
        return None

    outcome = 'unknown'
    message_ids = None
    error_code = None
    retry_after = None

    try:
        resp = await sender(claimed)
        if isinstance(resp, dict) and 'outcome' in resp:
            outcome = resp['outcome']
            message_ids = resp.get('message_ids')
            error_code = resp.get('error_code')
            retry_after = resp.get('retry_after')
        elif type(resp) is int:
            outcome = 'sent'
            message_ids = [resp]
        elif isinstance(resp, (list, tuple)) and all(type(x) is int for x in resp):
            outcome = 'sent'
            message_ids = list(resp)
        else:
            outcome = 'sent'
    except Exception as exc:
        exc_outcome = getattr(exc, 'outcome', None)
        exc_retry_after = getattr(exc, 'retry_after', None)
        exc_code = getattr(exc, 'error_code', None) or getattr(exc, 'code', None)
        if exc_outcome in ('retryable', 'rejected', 'unavailable', 'unknown'):
            outcome = exc_outcome
            error_code = exc_code or type(exc).__name__
            if exc_retry_after is not None:
                retry_after = int(exc_retry_after)
        elif exc_retry_after is not None:
            outcome = 'retryable'
            retry_after = max(0, int(exc_retry_after))
            error_code = exc_code or 'TELEGRAM_RETRY_AFTER'
        elif isinstance(exc, PermissionError):
            outcome = 'unavailable'
            error_code = exc_code or 'TELEGRAM_FORBIDDEN'
        elif isinstance(exc, (TimeoutError, OSError)):
            outcome = 'unknown'
            error_code = exc_code or 'DELIVERY_UNKNOWN'
        else:
            # Unknown transport/runtime error after send attempt started -> fail closed to unknown!
            outcome = 'unknown'
            error_code = exc_code or 'DELIVERY_UNKNOWN'

    return await complete_delivery_attempt(
        pool,
        claimed['id'],
        claimed['fence'],
        outcome=outcome,
        message_ids=message_ids,
        error_code=error_code,
        retry_after=retry_after,
        now=now_ts,
        max_jitter=max_jitter,
    )


async def recover_expired_leases(pool, *, now=None):
    """Recover expired leases safely: sending -> unknown (NEVER blind resend!); claimed -> pending."""
    now_ts = _now(now)
    recovered = []
    async with _acquire_tx(pool) as conn:
        rows = await conn.fetch(
            """SELECT *
               FROM notification_outbox
               WHERE state IN ('claimed', 'sending')
                 AND lease_until IS NOT NULL
                 AND lease_until <= $1
               ORDER BY lease_until ASC, id ASC
               FOR UPDATE SKIP LOCKED""",
            now_ts,
        )
        for row in rows:
            if row['state'] == 'sending':
                new_state = 'unknown'
                err = 'LEASE_EXPIRED_UNKNOWN'
            else:
                new_state = 'pending'
                err = row['last_error']
            updated = await conn.fetchrow(
                """UPDATE notification_outbox
                   SET state = $2,
                       fence = NULL,
                       lease_until = NULL,
                       last_error = $3,
                       revision = revision + 1,
                       updated_at = $4
                   WHERE id = $1
                   RETURNING id, state, revision""",
                row['id'],
                new_state,
                err,
                now_ts,
            )
            if row['state'] == 'sending':
                await conn.execute(
                    """UPDATE notification_delivery_attempts
                       SET outcome = 'unknown',
                           error_code = 'LEASE_EXPIRED_UNKNOWN',
                           finished_at = $3
                       WHERE outbox_id = $1 AND fence = $2 AND outcome = 'in_flight'""",
                    row['id'],
                    row['fence'],
                    now_ts,
                )
            recovered.append({
                'id': str(updated['id']),
                'state': updated['state'],
                'revision': str(updated['revision']),
            })
    return recovered


# ---------------------------------------------------------------------------
# API114 (Delivery History) & API125 (Evidence-Based Unknown Reconciliation)
# ---------------------------------------------------------------------------

def _delivery_dto(row):
    return {
        'id': str(row['id']),
        'delivery_id': str(row['id']),
        'revision': str(row['revision']),
        'event_id': str(row['event_id']) if row['event_id'] is not None else None,
        'event_type': row['event_type'],
        'kind': row['kind'],
        'delivery_purpose': row['delivery_purpose'],
        'stage': row['stage'],
        'route_version_id': str(row['route_version_id']) if row['route_version_id'] is not None else None,
        'route_revision': str(row['route_revision']) if row['route_revision'] is not None else None,
        'target_chat_id': str(row['target_chat_id']) if row['target_chat_id'] is not None else None,
        'target_thread_id': int(row['target_thread_id']) if row['target_thread_id'] is not None else None,
        'state': row['state'],
        'status': row['state'],
        'suppressed_reason': row['suppressed_reason'],
        'attempts': int(row['attempts']),
        'max_attempts': int(row['max_attempts']),
        'next_at': row['next_at'].isoformat() if row['next_at'] is not None else None,
        'deadline_at': row['deadline_at'].isoformat() if row['deadline_at'] is not None else None,
        'error_code': row['last_error'],
        'last_error': row['last_error'],
        'is_synthetic': bool(row['is_synthetic']),
        'message_ids': [str(m) for m in row['message_ids']] if row['message_ids'] else None,
        'created_at': row['created_at'].isoformat(),
        'updated_at': row['updated_at'].isoformat(),
    }


async def list_notification_deliveries(
    conn,
    actor_id,
    *,
    state=None,
    status=None,
    event_id=None,
    cursor=None,
    limit=20,
):
    """API114: Bounded safe projection of notification outbox deliveries (no raw payloads/secrets)."""
    await _require_admin(conn, actor_id, lock=False)
    lim, offset = _parse_paging(cursor=cursor, limit=limit, max_limit=50)
    filter_state = state if state is not None else status
    if filter_state is not None:
        if not isinstance(filter_state, str) or filter_state.strip() not in DELIVERY_STATES:
            raise NotificationError('INVALID_INPUT', 'Некорректный фильтр состояния доставки.', 422)
        filter_state = filter_state.strip()
    ev_uid = _parse_uuid(event_id) if event_id is not None else None

    rows = await conn.fetch(
        """SELECT o.*, e.event_type, e.kind
           FROM notification_outbox o
           LEFT JOIN domain_events e ON e.id = o.event_id
           WHERE ($1::text IS NULL OR o.state = $1)
             AND ($2::uuid IS NULL OR o.event_id = $2)
           ORDER BY o.created_at DESC, o.id DESC
           LIMIT $3 OFFSET $4""",
        filter_state,
        ev_uid,
        lim + 1,
        offset,
    )
    items = [_delivery_dto(r) for r in rows[:lim]]
    return {
        'items': items,
        'next_cursor': str(offset + lim) if len(rows) > lim else None,
    }


def _evidence_dto(row):
    return {
        'id': str(row['id']),
        'evidence_ref': row['evidence_ref'],
        'outbox_id': str(row['outbox_id']),
        'attempt_id': str(row['attempt_id']),
        'attempt_no': int(row['attempt_no']),
        'verified_outcome': row['verified_outcome'],
        'source_kind': row['source_kind'],
        'message_ids': [int(m) for m in row['message_ids']] if row['message_ids'] else None,
        'recorded_by_user_id': str(row['recorded_by_user_id']) if row['recorded_by_user_id'] is not None else None,
        'recorded_at': row['recorded_at'].isoformat(),
    }


def _sanitize_evidence_details(details):
    if details is None:
        return {}
    if not isinstance(details, dict):
        raise NotificationError('INVALID_INPUT', 'details доказательства должен быть JSON-объектом.', 422)
    clean = {}
    for k, v in details.items():
        if not isinstance(k, str) or len(clean) >= 16:
            continue
        lk = k.lower()
        if any(bad in lk for bad in _FORBIDDEN_KEY_SUBSTRINGS):
            continue
        if isinstance(v, (str, int, float, bool)) or v is None:
            if isinstance(v, str):
                if '\x00' in v or _FORBIDDEN_VALUE_RE.search(v) or len(v) > 200:
                    continue
            clean[k[:64]] = v
    return clean


async def record_delivery_evidence(
    conn,
    *,
    outbox_id,
    evidence_ref,
    verified_outcome,
    attempt_id=None,
    attempt_no=None,
    source_kind='admin_chat_audit',
    message_ids=None,
    recorded_by_user_id=None,
    details=None,
    now=None,
):
    """Record a durable authoritative evidence item bound to an outbox delivery + unknown attempt + outcome."""
    oid = _parse_uuid(outbox_id)
    clean_ref = _validate_evidence_ref(evidence_ref)
    if verified_outcome not in ('sent', 'not_sent'):
        raise NotificationError('INVALID_INPUT', 'verified_outcome должен быть sent или not_sent.', 422)
    if source_kind not in VALID_EVIDENCE_SOURCE_KINDS:
        raise NotificationError('INVALID_INPUT', 'Некорректный source_kind доказательства.', 422)
    recorder_uid = _parse_uuid(recorded_by_user_id) if recorded_by_user_id is not None else None
    now_ts = _now(now)

    msg_ids = None
    if verified_outcome == 'sent':
        if type(message_ids) is int and 0 < message_ids < 2**63:
            msg_ids = [message_ids]
        elif (
            isinstance(message_ids, (list, tuple))
            and len(message_ids) >= 1
            and all(type(m) is int and 0 < m < 2**63 for m in message_ids)
        ):
            msg_ids = list(message_ids)
        else:
            raise NotificationError(
                'INSUFFICIENT_EVIDENCE',
                'Для доказательства sent требуется непустой список message_ids.',
                422,
            )
    elif message_ids is not None:
        if isinstance(message_ids, (list, tuple)) and len(message_ids) == 0:
            msg_ids = None
        else:
            raise NotificationError('INVALID_INPUT', 'Для доказательства not_sent список message_ids не допускается.', 422)

    safe_details = _sanitize_evidence_details(details)
    box = await conn.fetchrow('SELECT id, state, attempts FROM notification_outbox WHERE id=$1 FOR UPDATE', oid)
    if box is None:
        raise NotificationError('NOT_FOUND', 'Доставка уведомления не найдена.', 404)

    if attempt_id is not None:
        att_uid = _parse_uuid(attempt_id)
        att_row = await conn.fetchrow(
            'SELECT id, outbox_id, attempt_no, outcome FROM notification_delivery_attempts WHERE id=$1',
            att_uid,
        )
    else:
        att_row = await conn.fetchrow(
            """SELECT id, outbox_id, attempt_no, outcome
               FROM notification_delivery_attempts
               WHERE outbox_id=$1 AND outcome='unknown'
               ORDER BY attempt_no DESC, started_at DESC, id DESC
               LIMIT 1""",
            oid,
        )

    if att_row is None or att_row['outbox_id'] != oid or att_row['outcome'] != 'unknown':
        raise NotificationError(
            'INSUFFICIENT_EVIDENCE',
            'Доказательство может быть привязано только к существующей попытке в состоянии unknown для этой доставки.',
            422,
        )
    resolved_attempt_no = int(att_row['attempt_no'])
    if attempt_no is not None:
        if type(attempt_no) is not int or attempt_no != resolved_attempt_no:
            raise NotificationError(
                'INSUFFICIENT_EVIDENCE',
                'Номер попытки доказательства не совпадает с целевой попыткой.',
                422,
            )

    existing = await conn.fetchrow(
        'SELECT * FROM notification_delivery_evidence WHERE evidence_ref=$1',
        clean_ref,
    )
    if existing is not None:
        existing_msgs = [int(m) for m in existing['message_ids']] if existing['message_ids'] else None
        if (
            existing['outbox_id'] == oid
            and existing['attempt_id'] == att_row['id']
            and existing['verified_outcome'] == verified_outcome
            and existing_msgs == msg_ids
        ):
            return _evidence_dto(existing)
        raise NotificationError(
            'IDEMPOTENCY_CONFLICT',
            'evidence_ref уже зарегистрирован с другими параметрами.',
            409,
        )

    inserted = await conn.fetchrow(
        """INSERT INTO notification_delivery_evidence(
               id, evidence_ref, outbox_id, attempt_id, attempt_no,
               verified_outcome, source_kind, message_ids, recorded_by_user_id,
               details, recorded_at)
           VALUES($1,$2,$3,$4,$5,$6,$7,$8,$9,$10::jsonb,$11)
           RETURNING *""",
        uuid4(),
        clean_ref,
        oid,
        att_row['id'],
        resolved_attempt_no,
        verified_outcome,
        source_kind,
        msg_ids,
        recorder_uid,
        _json(safe_details),
        now_ts,
    )
    return _evidence_dto(inserted)


async def reconcile_notification_delivery(
    conn,
    actor_id,
    delivery_id,
    *,
    expected_revision,
    confirmed_outcome,
    evidence_ref,
    reason,
    operation_id=None,
    now=None,
):
    """API125: Evidence-based reconciliation of an 'unknown' notification delivery under CAS.

    - Requires an existing durable notification_delivery_evidence record bound to:
      this exact delivery (outbox_id), its latest unknown attempt, and matching verified_outcome;
    - confirmed_outcome='sent' -> marks 'sent' without resending and attaches verified message_ids;
    - confirmed_outcome='not_sent' -> marks 'retry_wait' if budget/deadline remain, else 'failed';
    - Rejects non-unknown deliveries, missing/foreign/mismatched/stale evidence, stale revision, or revoked ADMIN.
    """
    actor_uid = await _require_admin(conn, actor_id, lock=True)
    oid = _parse_uuid(delivery_id)
    expected = _parse_revision(expected_revision)
    if confirmed_outcome not in ('sent', 'not_sent'):
        raise NotificationError('INVALID_INPUT', 'confirmed_outcome должен быть sent или not_sent.', 422)
    clean_evidence = _validate_evidence_ref(evidence_ref)
    clean_reason = _parse_reason(reason, required=True)
    now_ts = _now(now)

    if operation_id is not None:
        op, digest, replay = await _admin_operation(conn, actor_uid, operation_id, {
            'action': 'notification.delivery.reconcile',
            'delivery_id': str(oid),
            'expected_revision': expected,
            'confirmed_outcome': confirmed_outcome,
            'evidence_ref': clean_evidence,
            'reason': clean_reason,
        })
        if replay is not None:
            return replay
    else:
        op = digest = None

    row = await conn.fetchrow('SELECT * FROM notification_outbox WHERE id=$1 FOR UPDATE', oid)
    if row is None:
        raise NotificationError('NOT_FOUND', 'Доставка уведомления не найдена.', 404)
    if int(row['revision']) != expected:
        raise NotificationError(
            'REVISION_CONFLICT',
            'Ревизия доставки изменилась.',
            409,
            current_revision=str(row['revision']),
        )
    if row['state'] != 'unknown':
        raise NotificationError(
            'UNSAFE_RETRY',
            'Сверка API125 применима только к доставке в состоянии unknown.',
            409,
            current_revision=str(row['revision']),
        )

    ev_row = await conn.fetchrow(
        'SELECT * FROM notification_delivery_evidence WHERE evidence_ref=$1',
        clean_evidence,
    )
    if ev_row is None:
        raise NotificationError(
            'INSUFFICIENT_EVIDENCE',
            'Авторитетная запись доказательства для указанного evidence_ref не найдена.',
            422,
        )
    if ev_row['outbox_id'] != oid:
        raise NotificationError(
            'INSUFFICIENT_EVIDENCE',
            'Указанное доказательство принадлежит другой доставке.',
            422,
        )
    latest_unknown = await conn.fetchrow(
        """SELECT id, attempt_no, outcome
           FROM notification_delivery_attempts
           WHERE outbox_id=$1 AND outcome='unknown'
           ORDER BY attempt_no DESC, started_at DESC, id DESC
           LIMIT 1""",
        oid,
    )
    if (
        latest_unknown is None
        or ev_row['attempt_id'] != latest_unknown['id']
        or int(ev_row['attempt_no']) != int(latest_unknown['attempt_no'])
        or int(ev_row['attempt_no']) != int(row['attempts'])
    ):
        raise NotificationError(
            'INSUFFICIENT_EVIDENCE',
            'Доказательство не привязано к актуальной неизвестной попытке доставки.',
            422,
        )
    if ev_row['verified_outcome'] != confirmed_outcome:
        raise NotificationError(
            'INSUFFICIENT_EVIDENCE',
            'Подтверждаемый исход не соответствует зафиксированному доказательству.',
            422,
        )

    ev_msg_ids = [int(m) for m in ev_row['message_ids']] if ev_row['message_ids'] else None
    before_state = {
        'state': row['state'],
        'revision': str(row['revision']),
        'attempts': int(row['attempts']),
        'last_error': row['last_error'],
    }

    emit_diag = False
    if confirmed_outcome == 'sent':
        new_state = 'sent'
        attempt_outcome = 'reconciled_sent'
        new_next_at = row['next_at']
        new_last_error = None
        new_message_ids = ev_msg_ids
        attempt_msg_ids = ev_msg_ids
    else:
        attempt_outcome = 'reconciled_not_sent'
        new_message_ids = row['message_ids']
        attempt_msg_ids = None
        if int(row['attempts']) < int(row['max_attempts']) and now_ts < row['deadline_at']:
            new_state = 'retry_wait'
            new_next_at = now_ts
            new_last_error = 'RECONCILED_NOT_SENT'
        else:
            new_state = 'failed'
            new_next_at = row['next_at']
            new_last_error = 'RETRY_EXHAUSTED'
            emit_diag = True

    new_rev = expected + 1
    updated = await conn.fetchrow(
        """UPDATE notification_outbox
           SET state = $2,
               revision = $3,
               next_at = $4,
               fence = NULL,
               lease_until = NULL,
               message_ids = $5,
               last_error = $6,
               updated_at = $7
           WHERE id = $1
           RETURNING *""",
        oid,
        new_state,
        new_rev,
        new_next_at,
        new_message_ids,
        new_last_error,
        now_ts,
    )

    await conn.execute(
        """INSERT INTO notification_delivery_attempts(
               id, outbox_id, attempt_no, fence, outcome, error_code,
               message_ids, evidence_ref, actor_id, started_at, finished_at)
           VALUES($1,$2,$3,NULL,$4,$5,$6,$7,$8,$9,$9)""",
        uuid4(),
        oid,
        int(updated['attempts']),
        attempt_outcome,
        new_last_error,
        attempt_msg_ids,
        clean_evidence,
        actor_uid,
        now_ts,
    )

    after_state = {
        'state': updated['state'],
        'revision': str(updated['revision']),
        'confirmed_outcome': confirmed_outcome,
        'evidence_id': str(ev_row['id']),
        'evidence_ref': clean_evidence,
        'attempt_id': str(ev_row['attempt_id']),
        'attempt_no': int(ev_row['attempt_no']),
        'verified_outcome': ev_row['verified_outcome'],
    }
    await conn.execute(
        """INSERT INTO notification_admin_audit(
               id, actor_id, operation, route_version_id, outbox_id,
               before_state, after_state, reason, request_id)
           VALUES($1,$2,'notification.delivery_reconciled',$3,$4,$5::jsonb,$6::jsonb,$7,$8)""",
        uuid4(),
        actor_uid,
        updated['route_version_id'],
        oid,
        _json(before_state),
        _json(after_state),
        clean_reason,
        op,
    )

    if emit_diag:
        await _emit_delivery_failed_diagnostic(conn, updated, error_code=new_last_error, now_ts=now_ts)

    result = {
        'id': str(oid),
        'delivery_id': str(oid),
        'revision': str(updated['revision']),
        'state': updated['state'],
        'status': updated['state'],
        'attempts': int(updated['attempts']),
        'max_attempts': int(updated['max_attempts']),
        'next_at': updated['next_at'].isoformat() if updated['next_at'] is not None else None,
        'message_ids': [str(m) for m in updated['message_ids']] if updated['message_ids'] else None,
        'evidence_id': str(ev_row['id']),
        'evidence_ref': clean_evidence,
        'attempt_id': str(ev_row['attempt_id']),
        'attempt_no': int(ev_row['attempt_no']),
    }
    if op is not None:
        return await _save_admin_receipt(conn, actor_uid, op, digest, result)
    return result


async def try_record_domain_event(conn, **kwargs):
    """Best-effort savepoint-guarded R1-23 producer hook inside existing domain transactions."""
    try:
        async with conn.transaction():
            return await record_domain_event_and_enqueue(conn, **kwargs)
    except Exception as exc:
        if type(exc).__name__ in ('UndefinedTableError', 'UndefinedColumnError'):
            return None
        raise


def render_outbox_message(outbox_row):
    """Render concise operator/user Telegram text strictly from already-sanitized outbox fields."""
    ev_type = outbox_row.get('event_type') or 'notification'
    kind = outbox_row.get('kind')
    payload = _decode(outbox_row.get('safe_payload')) or {}
    if outbox_row.get('is_synthetic'):
        return (
            f"[TEST R1-23] {ev_type}"
            + (f" ({kind})" if kind else '')
            + f" · route_rev={outbox_row.get('route_revision') or '0'}"
        )
    if ev_type == 'finance.manual.credited':
        mode_lbl = 'основной баланс' if payload.get('mode') == 'live' else 'демо-баланс'
        return f"На ваш {mode_lbl} выполнено ручное начисление: +{payload.get('amount', '?')} токенов DarkFlow | Gen (PROMOTIONAL)."
    if ev_type == 'support.reply_recorded':
        return f"Получен ответ оператора по обращению #{str(payload.get('ticket_id', ''))[:8]}."
    summary = ', '.join(f'{k}={v}' for k, v in sorted(payload.items()) if k != 'kind')
    return f"[{ev_type}" + (f"/{kind}" if kind else '') + "]" + (f" {summary}" if summary else '')
