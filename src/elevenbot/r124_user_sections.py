"""R1-24 shared user section helpers (wallet summary/history, profile, legal, test help)."""
import base64
from datetime import datetime, timezone
import re
from uuid import UUID

from . import r121_legal
from .wallet_history import LABELS

ALLOWED_THEMES = ('dark', 'light')
HELP_VERSION = 'r1-functional-test-v1'
RETAIL_UNIT = 'darkflow_token'
LEDGER_LABELS = dict(LABELS)

_SAFE_EVENT_PREFIXES = (
    'manual-credit:',
    'referral-topup-reward:',
    'referral-topup-reversal:',
    'referral-topup-debt-repay:',
    'referral-reward:',
    'referral-reversal:',
    'referral-debt-repay:',
)


def parse_uuid(value):
    """Parse a strict UUID string or UUID instance, raising ValueError otherwise."""
    if isinstance(value, UUID):
        return value
    if not isinstance(value, str):
        raise ValueError('Invalid UUID value')
    cleaned = value.strip()
    if not cleaned or len(cleaned) > 64:
        raise ValueError('Invalid UUID value')
    return UUID(cleaned)


def parse_limit(limit, *, default=20, max_limit=100):
    """Parse and bound a positive integer page limit."""
    if limit is None or limit == '':
        return default
    if isinstance(limit, bool):
        raise ValueError('Invalid limit')
    if isinstance(limit, str):
        raw = limit.strip()
        if not raw.isascii() or not raw.isdigit():
            raise ValueError('Invalid limit')
        val = int(raw)
    elif isinstance(limit, int):
        val = limit
    else:
        raise ValueError('Invalid limit')
    if not 1 <= val <= max_limit:
        raise ValueError(f'Limit must be between 1 and {max_limit}')
    return val


def _encode_cursor(created_at, ledger_id):
    dt = _parse_ts(created_at)
    if dt is None:
        raise ValueError('Invalid cursor timestamp')
    payload = f'{dt.isoformat()}|{parse_uuid(ledger_id)}'
    return base64.urlsafe_b64encode(payload.encode('utf-8')).decode('ascii').rstrip('=')


def parse_cursor(cursor):
    """Decode an opaque (created_at, ledger_id) keyset cursor, or return None."""
    if cursor is None:
        return None
    if not isinstance(cursor, str):
        raise ValueError('Invalid cursor')
    raw = cursor.strip()
    if not raw:
        return None
    if len(raw) > 256:
        raise ValueError('Invalid cursor')
    try:
        padded = raw + '=' * (-len(raw) % 4)
        decoded = base64.b64decode(
            padded.encode('ascii'), altchars=b'-_', validate=True
        ).decode('utf-8')
        ts_str, sep, id_str = decoded.partition('|')
        if not sep or not ts_str or not id_str:
            raise ValueError('Invalid cursor')
        dt = _parse_ts(ts_str)
        if dt is None:
            raise ValueError('Invalid cursor')
        uid_val = UUID(id_str)
    except (ValueError, TypeError, UnicodeError) as exc:
        raise ValueError('Invalid cursor') from exc
    return dt, uid_val


def is_safe_theme(theme):
    """Return True only when theme is in ALLOWED_THEMES."""
    return isinstance(theme, str) and theme in ALLOWED_THEMES


def format_signed_amount(da, dr=0):
    """Format signed token delta from ledger (da, dr) preserving capture/refund signs."""
    if isinstance(da, bool) or isinstance(dr, bool):
        raise ValueError('Invalid amount')
    da_i = int(da or 0)
    dr_i = int(dr or 0)
    val = da_i if da_i != 0 else dr_i
    return f'+{val}' if val > 0 else str(val)


def _parse_ts(value):
    if value is None or value == '':
        return None
    if isinstance(value, datetime):
        return value.replace(tzinfo=timezone.utc) if value.tzinfo is None else value.astimezone(timezone.utc)
    if isinstance(value, str):
        raw = value.strip()
        if not raw:
            return None
        if raw.endswith('Z'):
            raw = raw[:-1] + '+00:00'
        dt = datetime.fromisoformat(raw)
        return dt.replace(tzinfo=timezone.utc) if dt.tzinfo is None else dt.astimezone(timezone.utc)
    raise ValueError('Invalid timestamp')


def _safe_source_ref(row):
    if row['payment_id'] is not None:
        return f"payment:{row['payment_id']}"
    if row['task_quote_id'] is not None:
        return f"task:{row['task_quote_id']}"
    if row['job_id'] is not None:
        return f"job:{row['job_id']}"
    ev = row['event_key'] or ''
    for prefix in _SAFE_EVENT_PREFIXES:
        if ev.startswith(prefix):
            return ev
    if row['kind'] in ('demo_grant', 'pilot_grant'):
        return row['kind']
    return f"ledger:{row['id']}"


def _ledger_item_dto(row):
    dt = _parse_ts(row['created_at'])
    kind = row['kind']
    da = int(row['da'])
    dr = int(row['dr'])
    return {
        'ledger_id': str(row['id']),
        'kind': kind,
        'label': LEDGER_LABELS.get(kind, kind),
        'mode': row['mode'],
        'da': da,
        'dr': dr,
        'signed_amount': format_signed_amount(da, dr),
        'unit': RETAIL_UNIT,
        'source_ref': _safe_source_ref(row),
        'created_at': dt.isoformat() if dt is not None else None,
    }


async def _safe_fetchrow(conn, query, *args):
    tx = getattr(conn, 'transaction', None)
    try:
        if callable(tx):
            async with tx():
                return await conn.fetchrow(query, *args)
        return await conn.fetchrow(query, *args)
    except Exception as exc:
        if type(exc).__name__ in ('UndefinedTableError', 'UndefinedColumnError'):
            return None
        raise


async def _safe_fetchval(conn, query, *args):
    tx = getattr(conn, 'transaction', None)
    try:
        if callable(tx):
            async with tx():
                return await conn.fetchval(query, *args)
        return await conn.fetchval(query, *args)
    except Exception as exc:
        if type(exc).__name__ in ('UndefinedTableError', 'UndefinedColumnError'):
            return None
        raise


async def get_user_wallet_summary(conn, cfg, user_id):
    """Return exact owned {mode, available, reserved, debt, unit} for user_id."""
    uid_val = parse_uuid(user_id)
    mode = getattr(cfg, 'balance_wallet_mode', None) or 'live'
    if mode not in ('demo', 'live'):
        raise ValueError(f'Unsupported wallet mode: {mode}')
    row = await conn.fetchrow(
        """SELECT
               coalesce((SELECT available FROM wallets WHERE user_id=$1 AND mode=$2), 0)::bigint AS available,
               coalesce((SELECT reserved FROM wallets WHERE user_id=$1 AND mode=$2), 0)::bigint AS reserved,
               coalesce((SELECT amount FROM wallet_debts WHERE user_id=$1 AND mode=$2), 0)::bigint AS payment_debt,
               CASE WHEN $2 = 'live'
                    THEN coalesce((SELECT outstanding FROM referral_debt_balances WHERE user_id=$1), 0)::bigint
                    ELSE 0::bigint
               END AS referral_debt""",
        uid_val,
        mode,
    )
    available = int(row['available']) if row else 0
    reserved = int(row['reserved']) if row else 0
    debt = int(row['payment_debt']) + int(row['referral_debt']) if row else 0
    return {
        'mode': mode,
        'available': available,
        'reserved': reserved,
        'debt': max(0, debt),
        'unit': RETAIL_UNIT,
    }


async def list_wallet_history(
    conn,
    user_id,
    *,
    mode='live',
    kind=None,
    cursor=None,
    limit=20,
    from_ts=None,
    to_ts=None,
):
    """Return bounded owned ledger history ordered by created_at DESC, id DESC."""
    uid_val = parse_uuid(user_id)
    if mode not in ('live', 'demo'):
        raise ValueError('Invalid wallet mode')
    lim = parse_limit(limit, default=20, max_limit=100)
    parsed_cursor = parse_cursor(cursor)
    start_dt = _parse_ts(from_ts)
    end_dt = _parse_ts(to_ts)
    if start_dt is not None and end_dt is not None and start_dt > end_dt:
        raise ValueError('from_ts must be <= to_ts')

    where = ['user_id = $1', 'mode = $2']
    params = [uid_val, mode]

    if kind is not None:
        if not isinstance(kind, str) or kind not in LEDGER_LABELS:
            raise ValueError('Invalid ledger kind')
        params.append(kind)
        where.append(f'kind = ${len(params)}')

    if start_dt is not None:
        params.append(start_dt)
        where.append(f'created_at >= ${len(params)}')

    if end_dt is not None:
        params.append(end_dt)
        where.append(f'created_at <= ${len(params)}')

    if parsed_cursor is not None:
        c_ts, c_id = parsed_cursor
        params.append(c_ts)
        ts_idx = len(params)
        params.append(c_id)
        id_idx = len(params)
        where.append(f'(created_at, id) < (${ts_idx}, ${id_idx})')

    params.append(lim + 1)
    limit_idx = len(params)

    sql = (
        'SELECT id, user_id, mode, event_key, kind, da, dr, '
        'job_id, payment_id, task_quote_id, created_at '
        'FROM ledger '
        f"WHERE {' AND '.join(where)} "
        'ORDER BY created_at DESC, id DESC '
        f'LIMIT ${limit_idx}'
    )
    rows = await conn.fetch(sql, *params)
    page_rows = rows[:lim]
    has_more = len(rows) > lim
    next_cursor = (
        _encode_cursor(page_rows[-1]['created_at'], page_rows[-1]['id'])
        if has_more and page_rows
        else None
    )
    return {
        'items': [_ledger_item_dto(row) for row in page_rows],
        'has_more': has_more,
        'next_cursor': next_cursor,
    }


async def get_wallet_history_detail(conn, user_id, ledger_id):
    """Return single owned ledger operation detail, or None if missing/foreign."""
    uid_val = parse_uuid(user_id)
    lid_val = parse_uuid(ledger_id)
    row = await conn.fetchrow(
        """SELECT id, user_id, mode, event_key, kind, da, dr,
                  job_id, payment_id, task_quote_id, created_at
           FROM ledger
           WHERE id = $1 AND user_id = $2""",
        lid_val,
        uid_val,
    )
    if row is None:
        return None
    return _ledger_item_dto(row)


async def _observed_username(conn, uid_val, ext_id):
    uname = await _safe_fetchval(
        conn,
        'SELECT current_username FROM r120_observed_usernames WHERE user_id = $1',
        uid_val,
    )
    if not uname and ext_id is not None:
        uname = await _safe_fetchval(
            conn,
            """SELECT COALESCE(
                          NULLIF(btrim(payload->'message'->'from'->>'username'), ''),
                          NULLIF(btrim(payload->'callback_query'->'from'->>'username'), '')
                      ) AS uname
               FROM inbox
               WHERE (payload->'message'->'from'->>'id' = $1
                      OR payload->'callback_query'->'from'->>'id' = $1)
                 AND COALESCE(
                          NULLIF(btrim(payload->'message'->'from'->>'username'), ''),
                          NULLIF(btrim(payload->'callback_query'->'from'->>'username'), '')
                      ) IS NOT NULL
               ORDER BY update_id DESC
               LIMIT 1""",
            str(ext_id),
        )
    if not isinstance(uname, str):
        return None
    cleaned = uname.strip().lstrip('@')
    if not cleaned or len(cleaned) > 64 or not re.fullmatch(r'[A-Za-z0-9_]+', cleaned):
        return None
    return cleaned


async def _observed_display_name(conn, ext_id, username):
    if ext_id is not None:
        row = await _safe_fetchrow(
            conn,
            """SELECT COALESCE(
                          NULLIF(btrim(payload->'message'->'from'->>'first_name'), ''),
                          NULLIF(btrim(payload->'callback_query'->'from'->>'first_name'), '')
                      ) AS first_name,
                      COALESCE(
                          NULLIF(btrim(payload->'message'->'from'->>'last_name'), ''),
                          NULLIF(btrim(payload->'callback_query'->'from'->>'last_name'), '')
                      ) AS last_name
               FROM inbox
               WHERE (payload->'message'->'from'->>'id' = $1
                      OR payload->'callback_query'->'from'->>'id' = $1)
               ORDER BY update_id DESC
               LIMIT 1""",
            str(ext_id),
        )
        if row is not None:
            parts = [p.strip() for p in (row['first_name'], row['last_name']) if isinstance(p, str) and p.strip()]
            if parts:
                joined = ' '.join(' '.join(parts).split())
                return joined[:128]
    if username:
        return f'@{username}'
    if ext_id is not None:
        return f'Telegram {ext_id}'
    return 'Пользователь'


async def get_user_profile_bundle(conn, cfg, user_id, *, include_docs=True):
    """Return owned profile, observed username/display_name, legal consent state, and theme."""
    uid_val = parse_uuid(user_id)
    user_row = await conn.fetchrow(
        """SELECT u.id, u.blocked, u.miniapp_theme,
                  i.external_id, i.terms_version, i.accepted_at
           FROM users u
           LEFT JOIN identities i ON i.user_id = u.id AND i.platform = 'telegram'
           WHERE u.id = $1""",
        uid_val,
    )
    if user_row is None:
        return None

    ext_id = user_row['external_id']
    username = await _observed_username(conn, uid_val, ext_id)
    display_name = await _observed_display_name(conn, ext_id, username)

    terms_accepted = False
    documents = None
    try:
        terms_accepted = bool(await r121_legal.is_current(conn, uid_val))
    except r121_legal.LegalError:
        terms_accepted = False

    if include_docs:
        try:
            documents = await r121_legal.bundle(conn)
        except r121_legal.LegalError:
            documents = None

    raw_theme = user_row['miniapp_theme']
    theme = raw_theme if is_safe_theme(raw_theme) else 'dark'

    return {
        'user_id': str(uid_val),
        'telegram_id': str(ext_id) if ext_id is not None else None,
        'username': username,
        'display_name': display_name,
        'terms_accepted': terms_accepted,
        'consent_required': not terms_accepted,
        'documents': documents,
        'theme': theme,
    }


def get_test_help_bundle():
    """Return versioned U38/TG75 test-level help rules."""
    return {
        'level': 'FUNCTIONAL_TEST',
        'version': HELP_VERSION,
        'title': 'Помощь / правила теста',
        'test_only': True,
        'cards': [
            {
                'id': 'functional-test-boundaries',
                'title': 'Границы уровня FUNCTIONAL_TEST',
                'body': (
                    'Сервис работает исключительно в контуре функционального тестирования '
                    '(FUNCTIONAL_TEST). Опубликованные документы и экраны не являются '
                    'коммерческим запуском или финальной юридической офертой.'
                ),
            },
            {
                'id': 'zero-real-payments-generations',
                'title': 'Оплата и генерации в тесте',
                'body': (
                    'Реальные платежи, реальные списания денежных средств и платные '
                    'боевые генерации отключены. Все операции учитываются в токенах '
                    '(darkflow_token) с неизменяемой историей операций.'
                ),
            },
            {
                'id': 'support-and-legal',
                'title': 'Поддержка и правовые документы',
                'body': (
                    'По вопросам тестирования, ошибкам и спорным операциям используйте '
                    'раздел «Тех. поддержка» (кнопка «Поддержка» или команда /support). '
                    'Актуальные тестовые документы доступны в разделе «Информация» '
                    '(/terms и /privacy).'
                ),
            },
        ],
    }
