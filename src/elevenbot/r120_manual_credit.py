"""R1-20 Confirmed Manual Credit via Immutable Ledger, Previews, Receipts, and Direct User Notice.

Guarantees:
- Zero phantom users/identities created during target resolution.
- Ambiguous username resolution (>1 matching account) fails closed with 409 TARGET_AMBIGUOUS.
- Preview validates integer bounds (1..100000), unit ('darkflow_token'), mode ('demo'|'live'),
  reason (5..500), target identity, and wallet_revision without moving money.
- Confirm re-checks current ADMIN authority, canonical lock order, preview TTL/fingerprint/CAS,
  and writes ledger(kind='manual_credit') + PROMOTIONAL lot + manual_credit_receipts +
  domain_events('finance.manual.credited') + user_direct notification_outbox atomically.
- Never creates payments rows or CAPTURE_V1/TOPUP_V2 referral rewards.
"""
from __future__ import annotations

from datetime import datetime, timezone
import hashlib
import json
import re
from uuid import UUID, uuid4

from .core import Rejected

MIN_AMOUNT = 1
MAX_AMOUNT = 100000
UNIT = 'darkflow_token'
ALLOWED_MODES = ('demo', 'live')
ALLOWED_SELECTOR_KINDS = ('telegram_id', 'username')
MIN_REASON_LEN = 5
MAX_REASON_LEN = 500
PREVIEW_TTL_MINUTES = 5
MAX_TELEGRAM_ID = (1 << 52) - 1

FUNDING_ORIGIN = 'PROMOTIONAL'
SOURCE_KIND = 'MANUAL'
REFERRAL_ELIGIBILITY = 'INELIGIBLE'
REFERRAL_SETTLEMENT_LOCK_KEY = (921181, 52)

_TG_ID_RE = re.compile(r'^[1-9][0-9]{0,15}$')
_USERNAME_RE = re.compile(r'^[A-Za-z0-9_]{2,64}$')
_REV_RE = re.compile(r'^(0|[1-9][0-9]{0,17})$')
_OFFSET_RE = re.compile(r'^(0|[1-9][0-9]{0,6})$')
_SECRET_SCRUB_RE = re.compile(r'(?i)(?:bearer\s+\S+|bot[0-9]+:[A-Za-z0-9_-]+|sk-[A-Za-z0-9_-]{8,}|token=\S+)')


class ManualCreditError(Rejected):
    def __init__(self, code: str, message: str | None = None, status: int = 422, *, current_revision=None, details=None):
        super().__init__(message or code)
        self.code = code
        self.message = message or code
        self.status = status
        self.current_revision = current_revision
        self.details = details


def _json(value) -> str:
    return json.dumps(value, sort_keys=True, separators=(',', ':'), ensure_ascii=True, default=str)


def _decode(value):
    if value is None:
        return None
    return json.loads(value) if isinstance(value, str) else value


def _parse_uuid(value, *, code='INVALID_INPUT', status=422, message='Некорректный UUID.') -> UUID:
    if isinstance(value, UUID):
        return value
    if not isinstance(value, str):
        raise ManualCreditError(code, message, status)
    try:
        return UUID(value.strip())
    except (ValueError, TypeError, AttributeError):
        raise ManualCreditError(code, message, status) from None


def _parse_telegram_id(value, *, code='INVALID_INPUT', status=422) -> int:
    if isinstance(value, bool) or isinstance(value, float):
        raise ManualCreditError(code, 'Telegram ID должен быть положительным целым числом.', status)
    if isinstance(value, int):
        tg_id = value
    elif isinstance(value, str):
        raw = value.strip()
        if not _TG_ID_RE.fullmatch(raw):
            raise ManualCreditError(code, 'Telegram ID должен быть положительным целым числом.', status)
        tg_id = int(raw)
    else:
        raise ManualCreditError(code, 'Telegram ID должен быть положительным целым числом.', status)
    if not 1 <= tg_id <= MAX_TELEGRAM_ID:
        raise ManualCreditError(code, 'Telegram ID выходит за допустимые пределы.', status)
    return tg_id


def _parse_username(value, *, code='INVALID_INPUT', status=422) -> str:
    if not isinstance(value, str) or '\x00' in value:
        raise ManualCreditError(code, 'Username должен быть строкой.', status)
    cleaned = value.strip()
    if cleaned.startswith('@'):
        cleaned = cleaned[1:].strip()
    if not _USERNAME_RE.fullmatch(cleaned):
        raise ManualCreditError(code, 'Некорректный формат Telegram username.', status)
    return cleaned


def _parse_revision(value, *, code='INVALID_INPUT', status=422) -> int:
    if isinstance(value, bool) or isinstance(value, float):
        raise ManualCreditError(code, 'Некорректная ревизия кошелька.', status)
    if isinstance(value, int) and 0 <= value < 2**63:
        return value
    if isinstance(value, str) and _REV_RE.fullmatch(value.strip()):
        parsed = int(value.strip())
        if parsed < 2**63:
            return parsed
    raise ManualCreditError(code, 'Некорректная ревизия кошелька.', status)


def _parse_amount(value) -> int:
    if type(value) is not int:
        raise ManualCreditError('INVALID_INPUT', 'Сумма должна быть целым числом (1..100000).', 422)
    if not MIN_AMOUNT <= value <= MAX_AMOUNT:
        raise ManualCreditError('INVALID_INPUT', f'Сумма должна быть в диапазоне {MIN_AMOUNT}..{MAX_AMOUNT}.', 422)
    return value


def _parse_reason(value) -> str:
    if not isinstance(value, str) or '\x00' in value:
        raise ManualCreditError('INVALID_INPUT', 'Причина начисления обязательна (5..500 символов).', 422)
    cleaned = value.strip()
    if not MIN_REASON_LEN <= len(cleaned) <= MAX_REASON_LEN:
        raise ManualCreditError('INVALID_INPUT', f'Длина причины должна быть от {MIN_REASON_LEN} до {MAX_REASON_LEN} символов.', 422)
    return cleaned


async def _require_admin(conn, actor_id, *, lock: bool = True) -> UUID:
    actor_uid = _parse_uuid(actor_id, code='FORBIDDEN', status=403, message='Требуются права администратора.')
    from .admin_authority import current_capabilities
    if await current_capabilities(conn, actor_uid, lock=lock) is None:
        raise ManualCreditError('FORBIDDEN', 'Требуются действующие права администратора.', 403)
    return actor_uid


_EFFECTIVE_IDENTITIES_CTE = """
    WITH inbox_latest AS (
        SELECT DISTINCT ON (ext_id)
               ext_id,
               uname AS inbox_username
        FROM (
            SELECT
                COALESCE(
                    NULLIF(payload->'message'->'from'->>'id', ''),
                    NULLIF(payload->'callback_query'->'from'->>'id', '')
                )::bigint AS ext_id,
                COALESCE(
                    NULLIF(payload->'message'->'from'->>'username', ''),
                    NULLIF(payload->'callback_query'->'from'->>'username', '')
                ) AS uname,
                update_id
            FROM inbox
            WHERE (payload->'message'->'from'->>'id' ~ '^[0-9]+$'
                   OR payload->'callback_query'->'from'->>'id' ~ '^[0-9]+$')
        ) raw_in
        WHERE ext_id IS NOT NULL AND uname IS NOT NULL
        ORDER BY ext_id, update_id DESC
    ),
    effective AS (
        SELECT i.user_id,
               i.external_id,
               u.blocked,
               (SELECT count(*)::bigint FROM ledger l WHERE l.user_id = i.user_id) AS wallet_revision,
               COALESCE(NULLIF(btrim(ou.current_username), ''), il.inbox_username) AS effective_username
        FROM identities i
        JOIN users u ON u.id = i.user_id
        LEFT JOIN r120_observed_usernames ou ON ou.user_id = i.user_id
        LEFT JOIN inbox_latest il ON il.ext_id = i.external_id
        WHERE i.platform = 'telegram'
    )
"""


async def _fetch_wallet_balances(conn, user_id: UUID) -> dict:
    rows = await conn.fetch(
        "SELECT mode, available, reserved FROM wallets WHERE user_id=$1 AND mode IN ('demo','live')",
        user_id,
    )
    by_mode = {r['mode']: (int(r['available']), int(r['reserved'])) for r in rows}
    live_a, live_r = by_mode.get('live', (0, 0))
    demo_a, demo_r = by_mode.get('demo', (0, 0))
    return {
        'live': {'available': str(live_a), 'reserved': str(live_r)},
        'demo': {'available': str(demo_a), 'reserved': str(demo_r)},
    }


async def _fetch_wallet_mode_balance(conn, user_id: UUID, mode: str) -> tuple[int, int]:
    row = await conn.fetchrow(
        'SELECT available, reserved FROM wallets WHERE user_id=$1 AND mode=$2',
        user_id, mode,
    )
    if row is None:
        return 0, 0
    return int(row['available']), int(row['reserved'])


async def resolve_manual_credit_target(conn, actor_id, *, kind: str, value) -> dict:
    """R1-20.01: Resolve existing user by Telegram ID or observed username without creating phantom users."""
    await _require_admin(conn, actor_id, lock=False)
    if kind not in ALLOWED_SELECTOR_KINDS:
        raise ManualCreditError('INVALID_INPUT', 'Поле kind должно быть telegram_id или username.', 422)

    if kind == 'telegram_id':
        tg_id = _parse_telegram_id(value)
        row = await conn.fetchrow(
            _EFFECTIVE_IDENTITIES_CTE + """
            SELECT user_id, external_id, blocked, wallet_revision, effective_username
            FROM effective
            WHERE external_id = $1
            """,
            tg_id,
        )
        if row is None:
            raise ManualCreditError('TARGET_NOT_FOUND', 'Пользователь с указанным Telegram ID не найден.', 404)
        selector_value = str(tg_id)
    else:
        uname = _parse_username(value)
        rows = await conn.fetch(
            _EFFECTIVE_IDENTITIES_CTE + """
            SELECT user_id, external_id, blocked, wallet_revision, effective_username
            FROM effective
            WHERE effective_username IS NOT NULL
              AND lower(effective_username) = lower($1)
            ORDER BY user_id ASC
            """,
            uname,
        )
        if not rows:
            raise ManualCreditError('TARGET_NOT_FOUND', 'Пользователь с указанным username не найден.', 404)
        if len(rows) > 1:
            raise ManualCreditError(
                'TARGET_AMBIGUOUS',
                'Найдено несколько аккаунтов с таким username. Укажите точный Telegram ID.',
                409,
                details={'match_count': len(rows)},
            )
        row = rows[0]
        selector_value = uname

    balances = await _fetch_wallet_balances(conn, row['user_id'])
    return {
        'target_user_id': str(row['user_id']),
        'telegram_id': str(row['external_id']),
        'target_telegram_id': str(row['external_id']),
        'username': row['effective_username'],
        'selector_kind': kind,
        'selector_value': selector_value,
        'wallet_revision': str(row['wallet_revision']),
        'expected_revision': str(row['wallet_revision']),
        'blocked': bool(row['blocked']),
        'mode_balances': balances,
    }


def _preview_fingerprint(payload: dict) -> str:
    return hashlib.sha256(_json(payload).encode('utf-8')).hexdigest()


async def _verify_target_identity(conn, *, target_user_id: UUID, target_telegram_id: int, selector_kind: str, selector_value: str) -> dict:
    row = await conn.fetchrow(
        _EFFECTIVE_IDENTITIES_CTE + """
        SELECT user_id, external_id, blocked, wallet_revision, effective_username
        FROM effective
        WHERE user_id = $1
        """,
        target_user_id,
    )
    if row is None:
        raise ManualCreditError('TARGET_NOT_FOUND', 'Целевой пользователь не найден.', 404)
    if int(row['external_id']) != target_telegram_id:
        raise ManualCreditError('TARGET_CHANGED', 'Идентификатор Telegram получателя изменился или не совпадает.', 409)

    if selector_kind == 'telegram_id':
        sel_tg = _parse_telegram_id(selector_value, code='TARGET_CHANGED', status=409)
        if sel_tg != target_telegram_id:
            raise ManualCreditError('TARGET_CHANGED', 'Telegram ID в селекторе не совпадает с получателем.', 409)
    else:
        clean_sel = _parse_username(selector_value)
        eff = row['effective_username']
        if not eff or eff.lower() != clean_sel.lower():
            raise ManualCreditError('TARGET_CHANGED', 'Username получателя изменился с момента поиска.', 409)
        matches = await conn.fetchval(
            _EFFECTIVE_IDENTITIES_CTE + """
            SELECT count(*) FROM effective
            WHERE effective_username IS NOT NULL AND lower(effective_username) = lower($1)
            """,
            clean_sel,
        )
        if int(matches or 0) > 1:
            raise ManualCreditError('TARGET_AMBIGUOUS', 'Username стал неоднозначным. Используйте Telegram ID.', 409)
    return dict(row)


async def preview_manual_credit(
    conn,
    actor_id,
    *,
    target_user_id,
    target_telegram_id,
    selector_kind: str,
    selector_value,
    mode: str,
    amount,
    unit: str,
    reason: str,
    expected_revision=None,
) -> dict:
    """R1-20.02: Validate target/amount/reason and persist 5-minute preview snapshot without moving money."""
    actor_uid = await _require_admin(conn, actor_id, lock=True)
    target_uid = _parse_uuid(target_user_id, code='INVALID_INPUT', status=422, message='Некорректный target_user_id.')
    target_tg = _parse_telegram_id(target_telegram_id)
    if selector_kind not in ALLOWED_SELECTOR_KINDS:
        raise ManualCreditError('INVALID_INPUT', 'Поле selector_kind должно быть telegram_id или username.', 422)
    clean_selector = str(_parse_telegram_id(selector_value)) if selector_kind == 'telegram_id' else _parse_username(selector_value)
    if mode not in ALLOWED_MODES:
        raise ManualCreditError('INVALID_INPUT', 'Поле mode должно быть demo или live.', 422)
    amt = _parse_amount(amount)
    if unit != UNIT:
        raise ManualCreditError('INVALID_INPUT', f'Поддерживается только единица {UNIT}.', 422)
    clean_reason = _parse_reason(reason)

    target = await _verify_target_identity(
        conn,
        target_user_id=target_uid,
        target_telegram_id=target_tg,
        selector_kind=selector_kind,
        selector_value=clean_selector,
    )
    current_rev = int(target['wallet_revision'])
    if expected_revision is not None:
        exp_rev = _parse_revision(expected_revision)
        if exp_rev != current_rev:
            raise ManualCreditError(
                'PREVIEW_STALE',
                'Состояние кошелька изменилось. Обновите данные получателя.',
                409,
                current_revision=str(current_rev),
            )
    else:
        exp_rev = current_rev

    before_available, before_reserved = await _fetch_wallet_mode_balance(conn, target_uid, mode)
    projected_after_available = before_available + amt
    projected_after_reserved = before_reserved

    fp_input = {
        'actor_id': str(actor_uid),
        'target_user_id': str(target_uid),
        'target_telegram_id': str(target_tg),
        'selector_kind': selector_kind,
        'selector_value': clean_selector,
        'observed_username': target['effective_username'],
        'mode': mode,
        'amount': amt,
        'unit': UNIT,
        'reason': clean_reason,
        'expected_revision': exp_rev,
        'before_available': before_available,
        'before_reserved': before_reserved,
        'projected_after_available': projected_after_available,
        'projected_after_reserved': projected_after_reserved,
        'funding_origin': FUNDING_ORIGIN,
        'source_kind': SOURCE_KIND,
        'referral_eligibility': REFERRAL_ELIGIBILITY,
    }
    fingerprint = _preview_fingerprint(fp_input)
    preview_id = uuid4()

    row = await conn.fetchrow(
        """INSERT INTO manual_credit_previews(
               id, actor_id, target_user_id, target_telegram_id, selector_kind, selector_value,
               observed_username, mode, amount, unit, reason, funding_origin, source_kind,
               referral_eligibility, expected_revision, before_available, before_reserved,
               projected_after_available, projected_after_reserved, fingerprint)
           VALUES($1,$2,$3,$4,$5,$6,$7,$8,$9,$10,$11,$12,$13,$14,$15,$16,$17,$18,$19,$20)
           RETURNING id, created_at, expires_at""",
        preview_id, actor_uid, target_uid, target_tg, selector_kind, clean_selector,
        target['effective_username'], mode, amt, UNIT, clean_reason, FUNDING_ORIGIN, SOURCE_KIND,
        REFERRAL_ELIGIBILITY, exp_rev, before_available, before_reserved,
        projected_after_available, projected_after_reserved, fingerprint,
    )

    return {
        'id': str(row['id']),
        'preview_id': str(row['id']),
        'fingerprint': fingerprint,
        'preview_hash': fingerprint,
        'actor_id': str(actor_uid),
        'target_user_id': str(target_uid),
        'target_telegram_id': str(target_tg),
        'telegram_id': str(target_tg),
        'selector_kind': selector_kind,
        'selector_value': clean_selector,
        'observed_username': target['effective_username'],
        'username': target['effective_username'],
        'mode': mode,
        'amount': amt,
        'amount_text': str(amt),
        'unit': UNIT,
        'reason': clean_reason,
        'funding_origin': FUNDING_ORIGIN,
        'source_kind': SOURCE_KIND,
        'referral_eligibility': REFERRAL_ELIGIBILITY,
        'expected_revision': str(exp_rev),
        'wallet_revision': str(exp_rev),
        'before_available': before_available,
        'before_reserved': before_reserved,
        'projected_after_available': projected_after_available,
        'projected_after_reserved': projected_after_reserved,
        'before': {'available': str(before_available), 'reserved': str(before_reserved)},
        'after': {'available': str(projected_after_available), 'reserved': str(projected_after_reserved)},
        'created_at': row['created_at'].isoformat(),
        'expires_at': row['expires_at'].isoformat(),
    }


def _receipt_dto(row, *, outbox_id=None, notification_state='pending', wallet_revision=None, replayed=False) -> dict:
    return {
        'operation_id': str(row['operation_id']),
        'receipt_id': str(row['operation_id']),
        'actor_id': str(row['actor_id']),
        'target_user_id': str(row['target_user_id']),
        'target_telegram_id': str(row['target_telegram_id']),
        'telegram_id': str(row['target_telegram_id']),
        'mode': row['mode'],
        'amount': int(row['amount']),
        'amount_text': str(row['amount']),
        'unit': row['unit'],
        'reason': row['reason'],
        'preview_id': str(row['preview_id']),
        'preview_hash': row['preview_hash'],
        'expected_revision': str(row['expected_revision']),
        'wallet_revision': str(wallet_revision) if wallet_revision is not None else str(int(row['expected_revision']) + 1),
        'before_available': int(row['before_available']),
        'before_reserved': int(row['before_reserved']),
        'after_available': int(row['after_available']),
        'after_reserved': int(row['after_reserved']),
        'before': {'available': str(row['before_available']), 'reserved': str(row['before_reserved'])},
        'after': {'available': str(row['after_available']), 'reserved': str(row['after_reserved'])},
        'ledger_id': str(row['ledger_id']),
        'domain_event_id': str(row['domain_event_id']),
        'request_id': str(row['request_id']),
        'funding_origin': row['funding_origin'],
        'source_kind': row['source_kind'],
        'referral_eligibility': row['referral_eligibility'],
        'outbox_id': str(outbox_id) if outbox_id is not None else None,
        'notification': {
            'outbox_id': str(outbox_id) if outbox_id is not None else None,
            'delivery_purpose': 'user_direct',
            'state': notification_state,
        },
        'replayed': bool(replayed),
        'created_at': row['created_at'].isoformat(),
    }


async def confirm_manual_credit(
    conn,
    actor_id,
    *,
    expected_revision,
    preview_id,
    fingerprint: str,
    operation_id=None,
    request_id,
    manual_enabled: bool = True,
) -> dict:
    """R1-20.03-05: Atomically credit immutable ledger, receipt, PROMOTIONAL lot, domain_event & user_direct outbox."""
    if not manual_enabled:
        raise ManualCreditError('MANUAL_CREDIT_DISABLED', 'Операция ручного начисления отключена.', 503)

    expected_rev = _parse_revision(expected_revision)
    prev_uid = _parse_uuid(preview_id, code='INVALID_INPUT', status=422, message='Некорректный preview_id.')
    req_uid = _parse_uuid(request_id, code='INVALID_INPUT', status=422, message='Некорректный request_id / Idempotency-Key.')
    op_uid = _parse_uuid(operation_id, code='INVALID_INPUT', status=422, message='Некорректный operation_id.') if operation_id is not None else uuid4()
    if not isinstance(fingerprint, str) or len(fingerprint.strip()) != 64:
        raise ManualCreditError('PREVIEW_STALE', 'Некорректный отпечаток предпросмотра.', 409)
    fp = fingerprint.strip()

    # 1. Authority lock (canonical lock order step 1)
    actor_uid = await _require_admin(conn, actor_id, lock=True)

    # 2. Request & preview advisory locks for deterministic concurrent confirm serialization
    await conn.execute('SELECT pg_advisory_xact_lock(hashtextextended($1, 120))', f'r120-req:{actor_uid}:{req_uid}')
    await conn.execute('SELECT pg_advisory_xact_lock(hashtextextended($1, 120))', f'r120-prev:{prev_uid}')

    # 3. Idempotent replay check on (actor_id, request_id)
    existing = await conn.fetchrow(
        'SELECT * FROM manual_credit_receipts WHERE actor_id=$1 AND request_id=$2',
        actor_uid, req_uid,
    )
    if existing is not None:
        if (
            existing['preview_id'] != prev_uid
            or existing['preview_hash'] != fp
            or int(existing['expected_revision']) != expected_rev
        ):
            raise ManualCreditError(
                'IDEMPOTENCY_CONFLICT',
                'Ключ идемпотентности уже использован для другой команды ручного начисления.',
                409,
            )
        outbox_row = await conn.fetchrow(
            "SELECT id, state FROM notification_outbox WHERE event_id=$1 AND delivery_purpose='user_direct'",
            existing['domain_event_id'],
        )
        cur_rev = await conn.fetchval('SELECT count(*)::bigint FROM ledger WHERE user_id=$1', existing['target_user_id'])
        return _receipt_dto(
            existing,
            outbox_id=outbox_row['id'] if outbox_row else None,
            notification_state=outbox_row['state'] if outbox_row else 'pending',
            wallet_revision=cur_rev,
            replayed=True,
        )

    # 4. Peek preview target so remaining locks follow canonical order
    peek = await conn.fetchrow(
        'SELECT target_user_id, mode FROM manual_credit_previews WHERE id=$1',
        prev_uid,
    )
    if peek is None:
        raise ManualCreditError('NOT_FOUND', 'Предпросмотр начисления не найден.', 404)

    target_uid = peek['target_user_id']
    target_mode = peek['mode']

    # 5. Referral settlement fence (canonical order before wallets lock)
    await conn.execute(
        'SELECT pg_advisory_xact_lock($1::integer, $2::integer)',
        REFERRAL_SETTLEMENT_LOCK_KEY[0], REFERRAL_SETTLEMENT_LOCK_KEY[1],
    )

    # 6. Lock wallet rows deterministically for target user (no FOR UPDATE on users to prevent FK deadlocks)
    await conn.execute(
        'INSERT INTO wallets(user_id, mode, available, reserved) VALUES($1, $2, 0, 0) ON CONFLICT(user_id, mode) DO NOTHING',
        target_uid, target_mode,
    )
    await conn.fetch('SELECT mode FROM wallets WHERE user_id=$1 ORDER BY mode FOR UPDATE', target_uid)
    wallet_row = await conn.fetchrow(
        'SELECT available, reserved FROM wallets WHERE user_id=$1 AND mode=$2',
        target_uid, target_mode,
    )

    # 7. Read target user state (blocked check)
    user_row = await conn.fetchrow(
        'SELECT id, blocked FROM users WHERE id=$1',
        target_uid,
    )
    if user_row is None:
        raise ManualCreditError('TARGET_NOT_FOUND', 'Целевой пользователь не найден.', 404)

    # 8. Lock manual_credit_previews row
    preview = await conn.fetchrow(
        'SELECT *, (expires_at <= now()) AS expired FROM manual_credit_previews WHERE id=$1 FOR UPDATE',
        prev_uid,
    )
    if preview is None:
        raise ManualCreditError('NOT_FOUND', 'Предпросмотр начисления не найден.', 404)
    if preview['actor_id'] != actor_uid:
        raise ManualCreditError('FORBIDDEN', 'Предпросмотр принадлежит другому администратору.', 403)
    if preview['consumed_operation_id'] is not None:
        raise ManualCreditError('IDEMPOTENCY_CONFLICT', 'Предпросмотр уже был использован.', 409)
    if preview['expired']:
        raise ManualCreditError('PREVIEW_EXPIRED', 'Срок действия предпросмотра (5 мин) истёк. Создайте новый предпросмотр.', 409)
    if preview['fingerprint'] != fp or int(preview['expected_revision']) != expected_rev:
        raise ManualCreditError('PREVIEW_STALE', 'Отпечаток или ревизия предпросмотра устарели.', 409)

    actual_rev = int(await conn.fetchval('SELECT count(*)::bigint FROM ledger WHERE user_id=$1', target_uid))
    actual_avail = int(wallet_row['available'])
    actual_res = int(wallet_row['reserved'])
    if (
        actual_rev != expected_rev
        or actual_avail != int(preview['before_available'])
        or actual_res != int(preview['before_reserved'])
    ):
        raise ManualCreditError(
            'PREVIEW_STALE',
            'Баланс или ревизия кошелька изменились с момента предпросмотра.',
            409,
            current_revision=str(actual_rev),
        )

    # Re-verify target identity and selector haven't changed since preview
    await _verify_target_identity(
        conn,
        target_user_id=preview['target_user_id'],
        target_telegram_id=int(preview['target_telegram_id']),
        selector_kind=preview['selector_kind'],
        selector_value=preview['selector_value'],
    )

    amt = int(preview['amount'])
    ledger_id = uuid4()
    domain_event_id = uuid4()
    outbox_id = uuid4()
    event_key = f'manual-credit:{op_uid}'

    # Atomic write 1: immutable ledger row (updates wallets, creates PROMOTIONAL lot, bumps wallet_revision)
    await conn.execute(
        """INSERT INTO ledger(id, user_id, mode, event_key, kind, da, dr)
           VALUES($1, $2, $3, $4, 'manual_credit', $5, 0)""",
        ledger_id, target_uid, target_mode, event_key, amt,
    )

    after_wallet = await conn.fetchrow(
        'SELECT available, reserved FROM wallets WHERE user_id=$1 AND mode=$2',
        target_uid, target_mode,
    )
    after_avail = int(after_wallet['available'])
    after_res = int(after_wallet['reserved'])
    new_rev = int(await conn.fetchval('SELECT count(*)::bigint FROM ledger WHERE user_id=$1', target_uid))

    # Atomic write 2: canonical domain_events row (minimal non-secret payload)
    safe_payload = {
        'operation_id': str(op_uid),
        'mode': target_mode,
        'amount': amt,
        'unit': UNIT,
        'funding_origin': FUNDING_ORIGIN,
        'source_kind': SOURCE_KIND,
        'referral_eligibility': REFERRAL_ELIGIBILITY,
        'after_available': after_avail,
    }
    await conn.execute(
        """INSERT INTO domain_events(
               id, event_type, kind, aggregate_type, aggregate_id, aggregate_revision,
               source_key, user_id, actor_id, request_id, channel, schema_version,
               safe_payload, financial_ledger_id)
           VALUES($1, 'finance.manual.credited', NULL, 'manual_credit', $2, $3,
                  $4, $5, $6, $7, 'admin', 1, $8::jsonb, $9)""",
        domain_event_id, str(op_uid), new_rev, event_key,
        target_uid, actor_uid, req_uid, _json(safe_payload), ledger_id,
    )

    # Atomic write 3: immutable manual_credit_receipts row
    receipt_row = await conn.fetchrow(
        """INSERT INTO manual_credit_receipts(
               operation_id, actor_id, target_user_id, target_telegram_id, mode, amount, unit,
               reason, preview_id, preview_hash, expected_revision,
               before_available, before_reserved, after_available, after_reserved,
               ledger_id, funding_origin, source_kind, referral_eligibility,
               request_id, domain_event_id)
           VALUES($1,$2,$3,$4,$5,$6,$7,$8,$9,$10,$11,$12,$13,$14,$15,$16,$17,$18,$19,$20,$21)
           RETURNING *""",
        op_uid, actor_uid, target_uid, int(preview['target_telegram_id']), target_mode, amt, UNIT,
        preview['reason'], prev_uid, fp, expected_rev,
        actual_avail, actual_res, after_avail, after_res,
        ledger_id, FUNDING_ORIGIN, SOURCE_KIND, REFERRAL_ELIGIBILITY,
        req_uid, domain_event_id,
    )

    # Atomic write 4: one-time consumption of preview
    consumed = await conn.fetchval(
        """UPDATE manual_credit_previews
           SET consumed_operation_id = $2
           WHERE id = $1 AND consumed_operation_id IS NULL
           RETURNING id""",
        prev_uid, op_uid,
    )
    if consumed is None:
        raise ManualCreditError('IDEMPOTENCY_CONFLICT', 'Предпросмотр уже был использован.', 409)

    # Atomic write 5: durable user_direct outbox row (NEVER routes into admin_group top-up routes!)
    await conn.execute(
        """INSERT INTO notification_outbox(
               id, event_id, delivery_purpose, stage, delivery_key,
               route_version_id, route_revision, target_chat_id, target_thread_id,
               user_id, state, is_synthetic)
           VALUES($1, $2, 'user_direct', 'notify', $3,
                  NULL, NULL, $4, NULL,
                  $5, 'pending', false)""",
        outbox_id, domain_event_id, f'manual-credit:{op_uid}:user_direct',
        int(preview['target_telegram_id']), target_uid,
    )

    return _receipt_dto(
        receipt_row,
        outbox_id=outbox_id,
        notification_state='pending',
        wallet_revision=new_rev,
        replayed=False,
    )


def _safe_error_text(exc: Exception) -> str:
    raw = f'{type(exc).__name__}: {exc}'
    cleaned = _SECRET_SCRUB_RE.sub('[redacted]', raw).replace('\x00', '').strip()
    return cleaned[:200] or 'DELIVERY_FAILED'


async def deliver_manual_credit_user_notification(pool, sender, outbox_id) -> dict:
    """Strictly post-commit direct user notification; failure keeps credit committed and never fakes 'sent'."""
    oid = _parse_uuid(outbox_id, code='INVALID_INPUT', status=422, message='Некорректный outbox_id.')
    fence = uuid4()

    async with pool.acquire() as conn, conn.transaction():
        row = await conn.fetchrow(
            """SELECT o.id, o.state, o.attempts, o.max_attempts, o.target_chat_id,
                      e.safe_payload
               FROM notification_outbox o
               JOIN domain_events e ON e.id = o.event_id
               WHERE o.id = $1 AND o.delivery_purpose = 'user_direct'
               FOR UPDATE OF o""",
            oid,
        )
        if row is None:
            return {'outbox_id': str(oid), 'state': 'not_found', 'duplicate_prevented': False}
        if row['state'] == 'sent':
            return {'outbox_id': str(oid), 'state': 'sent', 'duplicate_prevented': True}
        if row['state'] not in ('pending', 'retry_wait'):
            return {'outbox_id': str(oid), 'state': row['state'], 'duplicate_prevented': True}
        attempt_no = int(row['attempts']) + 1
        max_attempts = int(row['max_attempts'])
        await conn.execute(
            """UPDATE notification_outbox
               SET state = 'sending',
                   attempts = $2,
                   fence = $3,
                   lease_until = now() + interval '60 seconds',
                   revision = revision + 1,
                   updated_at = now()
               WHERE id = $1""",
            oid, attempt_no, fence,
        )
        chat_id = int(row['target_chat_id'])
        payload = _decode(row['safe_payload']) or {}

    mode_label = 'основной баланс' if payload.get('mode') == 'live' else 'демо-баланс'
    amount = payload.get('amount')
    after_avail = payload.get('after_available')
    text = (
        f'На ваш {mode_label} выполнено ручное начисление: +{amount} токенов DarkFlow | Gen '
        f'(промо-начисление). Доступно: {after_avail}.'
    )

    try:
        sent_result = await sender(chat_id, text)
    except Exception as exc:
        safe_err = _safe_error_text(exc)
        next_state = 'failed' if attempt_no >= max_attempts else 'retry_wait'
        async with pool.acquire() as conn, conn.transaction():
            await conn.execute(
                """UPDATE notification_outbox
                   SET state = $2,
                       last_error = $3,
                       next_at = now() + interval '60 seconds',
                       lease_until = NULL,
                       revision = revision + 1,
                       updated_at = now()
                   WHERE id = $1 AND fence = $4""",
                oid, next_state, safe_err, fence,
            )
        return {'outbox_id': str(oid), 'state': next_state, 'last_error': safe_err, 'duplicate_prevented': False}

    msg_ids = []
    if isinstance(sent_result, int) and not isinstance(sent_result, bool):
        msg_ids = [sent_result]
    elif isinstance(sent_result, dict) and isinstance(sent_result.get('message_id'), int):
        msg_ids = [sent_result['message_id']]
    elif hasattr(sent_result, 'message_id') and isinstance(getattr(sent_result, 'message_id'), int):
        msg_ids = [getattr(sent_result, 'message_id')]

    async with pool.acquire() as conn, conn.transaction():
        await conn.execute(
            """UPDATE notification_outbox
               SET state = 'sent',
                   message_ids = CASE WHEN cardinality($2::bigint[]) > 0 THEN $2::bigint[] ELSE message_ids END,
                   last_error = NULL,
                   lease_until = NULL,
                   revision = revision + 1,
                   updated_at = now()
               WHERE id = $1 AND fence = $3""",
            oid, msg_ids, fence,
        )
    return {'outbox_id': str(oid), 'state': 'sent', 'message_ids': msg_ids, 'duplicate_prevented': False}


async def read_manual_credit_audit(
    conn,
    *,
    cursor=None,
    limit: int = 20,
    target_id=None,
    receipt_id=None,
    from_ts=None,
    to_ts=None,
) -> dict:
    """API129 domain=manual_credit allowlisted audit adapter returning tagged SafeAuditValue entries."""
    if type(limit) is not int or not 1 <= limit <= 50:
        raise ManualCreditError('INVALID_INPUT', 'Размер страницы audit должен быть от 1 до 50.', 422)
    offset = 0
    if cursor is not None and str(cursor).strip() != '':
        raw_cur = str(cursor).strip()
        if not _OFFSET_RE.fullmatch(raw_cur):
            raise ManualCreditError('INVALID_INPUT', 'Некорректный cursor.', 422)
        offset = int(raw_cur)
        if offset > 5000:
            raise ManualCreditError('INVALID_INPUT', 'Смещение cursor превышает допустимый предел.', 422)

    if from_ts is not None and to_ts is not None and from_ts >= to_ts:
        raise ManualCreditError('INVALID_INPUT', 'Интервал from должен быть строго меньше to.', 422)

    receipt_uid = _parse_uuid(receipt_id) if receipt_id is not None else None
    target_str = str(target_id).strip() if target_id is not None and str(target_id).strip() else None

    rows = await conn.fetch(
        """SELECT r.operation_id, r.actor_id, r.target_user_id, r.target_telegram_id,
                  r.mode, r.amount, r.unit, r.reason, r.preview_id, r.expected_revision,
                  r.before_available, r.before_reserved, r.after_available, r.after_reserved,
                  r.ledger_id, r.funding_origin, r.source_kind, r.referral_eligibility,
                  r.request_id, r.domain_event_id, r.created_at,
                  o.id AS outbox_id, o.state AS notification_state, o.last_error AS notification_error
           FROM manual_credit_receipts r
           LEFT JOIN notification_outbox o
                  ON o.event_id = r.domain_event_id AND o.delivery_purpose = 'user_direct'
           WHERE ($1::text IS NULL OR r.target_user_id::text = $1 OR r.target_telegram_id::text = $1)
             AND ($2::uuid IS NULL OR r.operation_id = $2)
             AND ($3::timestamptz IS NULL OR r.created_at >= $3)
             AND ($4::timestamptz IS NULL OR r.created_at < $4)
           ORDER BY r.created_at DESC, r.operation_id DESC
           LIMIT $5 OFFSET $6""",
        target_str, receipt_uid, from_ts, to_ts, limit + 1, offset,
    )
    has_more = len(rows) > limit
    items = []
    for r in rows[:limit]:
        items.append({
            'id': f"manual_credit:{r['operation_id']}",
            'source_namespace': 'manual_credit_receipts',
            'source_id': str(r['operation_id']),
            'request_id': str(r['request_id']),
            'actor_id': str(r['actor_id']),
            'operation': 'finance.manual.credited',
            'target_type': 'user',
            'target_id': str(r['target_user_id']),
            'before': {
                'domain': 'manual_credit',
                'value': {
                    'mode': r['mode'],
                    'available': str(r['before_available']),
                    'reserved': str(r['before_reserved']),
                    'wallet_revision': str(r['expected_revision']),
                },
            },
            'after': {
                'domain': 'manual_credit',
                'value': {
                    'operation_id': str(r['operation_id']),
                    'target_user_id': str(r['target_user_id']),
                    'target_telegram_id': str(r['target_telegram_id']),
                    'mode': r['mode'],
                    'amount': str(r['amount']),
                    'unit': r['unit'],
                    'available': str(r['after_available']),
                    'reserved': str(r['after_reserved']),
                    'funding_origin': r['funding_origin'],
                    'source_kind': r['source_kind'],
                    'referral_eligibility': r['referral_eligibility'],
                    'ledger_id': str(r['ledger_id']),
                    'notification_state': r['notification_state'] or 'pending',
                },
            },
            'reason': r['reason'],
            'occurred_at': r['created_at'].isoformat(),
            'receipt_id': str(r['operation_id']),
        })
    return {
        'items': items,
        'has_more': has_more,
        'next_cursor': str(offset + limit) if has_more else None,
    }
