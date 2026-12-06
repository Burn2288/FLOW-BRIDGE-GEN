"""Referral attribution, durable V1/V2 policy read models, owner history, and Telegram TG60-TG64 helpers."""
from datetime import datetime, timezone
import re
import secrets

from .core import Rejected

CODE = re.compile(r'^[A-Za-z0-9_-]{16}$', re.ASCII)
BOT_USERNAME = re.compile(r'^[A-Za-z0-9_]{2,29}bot$', re.ASCII | re.IGNORECASE)
LEGACY_POLICY_VERSION = 'C-011-v1-functional-test'
RETAIL_UNIT = 'darkflow_token'
DEFAULT_TERMS = 'Бонусы действуют только в функциональном тесте. Вывод и перевод недоступны.'


def valid_bot_username(username):
    return isinstance(username, str) and bool(BOT_USERNAME.fullmatch(username))


def referral_link(username, code):
    if valid_bot_username(username) and isinstance(code, str) and CODE.fullmatch(code):
        return f'https://t.me/{username}?start=ref_{code}'
    return None


def start_code(text):
    if not isinstance(text, str):
        return None
    parts = text.strip().split()
    if len(parts) != 2 or parts[0].lower().partition('@')[0] != '/start' or not parts[1].startswith('ref_'):
        return None
    candidate = parts[1][4:]
    return candidate if CODE.fullmatch(candidate) else None


async def attribute_new_user(conn, user, code):
    if not isinstance(code, str) or not CODE.fullmatch(code):
        return
    await conn.execute('''INSERT INTO referral_attributions(user_id,referrer_id)
        SELECT $1,user_id FROM referral_codes WHERE code=$2 AND user_id<>$1
        ON CONFLICT(user_id) DO NOTHING''', user, code)


async def _ensure_code(conn, user):
    for _ in range(8):
        existing = await conn.fetchval('SELECT code FROM referral_codes WHERE user_id=$1', user)
        if existing:
            return existing
        # ON CONFLICT handles both a collision and concurrent issuance without
        # putting the transaction into PostgreSQL's aborted state.
        candidate = secrets.token_urlsafe(12)
        existing = await conn.fetchval('''INSERT INTO referral_codes(user_id,code)
            VALUES($1,$2) ON CONFLICT DO NOTHING RETURNING code''', user, candidate)
        if existing:
            return existing
    raise Rejected('Не удалось получить код приглашения. Попробуйте позже.')


async def _read_current_policy(conn):
    """Read durable referral policy head + active version, returning None if table unavailable."""
    try:
        if conn.is_in_transaction():
            async with conn.transaction():
                row = await conn.fetchrow("""
                    SELECT h.revision, h.active_version_id, h.trigger_mode, h.rate_bps,
                           h.cutoff_activated_at, h.updated_at,
                           v.min_eligible_units, v.effective_from
                    FROM referral_policy_heads h
                    LEFT JOIN referral_policy_versions v ON v.id = h.active_version_id
                    WHERE h.id = 'default'
                """)
        else:
            row = await conn.fetchrow("""
                SELECT h.revision, h.active_version_id, h.trigger_mode, h.rate_bps,
                       h.cutoff_activated_at, h.updated_at,
                       v.min_eligible_units, v.effective_from
                FROM referral_policy_heads h
                LEFT JOIN referral_policy_versions v ON v.id = h.active_version_id
                WHERE h.id = 'default'
            """)
    except Exception as exc:
        if type(exc).__name__ in ('UndefinedTableError', 'UndefinedColumnError'):
            return None
        raise
    if not row:
        return None
    rev = int(row['revision'])
    mode = row['trigger_mode']
    policy_version = f"r118-{mode.lower()}-rev-{rev}" if mode else LEGACY_POLICY_VERSION
    return {
        'policy_version': policy_version,
        'policy_version_id': str(row['active_version_id']) if row['active_version_id'] else None,
        'policy_revision': rev,
        'trigger_mode': mode,
        'rate_bps': int(row['rate_bps']),
        'min_eligible_units': int(row['min_eligible_units']) if row['min_eligible_units'] is not None else 1,
        'cutoff_activated_at': row['cutoff_activated_at'].isoformat() if row['cutoff_activated_at'] else None,
        'updated_at': row['updated_at'].isoformat() if row['updated_at'] else None,
    }


async def _read_v2_totals(conn, user):
    try:
        if conn.is_in_transaction():
            async with conn.transaction():
                row = await conn.fetchrow("""
                    SELECT
                        coalesce((SELECT sum(amount) FROM referral_topup_rewards WHERE referrer_id=$1), 0)::bigint AS earned_v2,
                        coalesce((
                            SELECT sum(v.delta_reversed)
                            FROM referral_topup_reversals v
                            JOIN referral_topup_rewards r ON r.id = v.topup_reward_id
                            WHERE r.referrer_id = $1
                        ), 0)::bigint AS reversed_v2
                """, user)
        else:
            row = await conn.fetchrow("""
                SELECT
                    coalesce((SELECT sum(amount) FROM referral_topup_rewards WHERE referrer_id=$1), 0)::bigint AS earned_v2,
                    coalesce((
                        SELECT sum(v.delta_reversed)
                        FROM referral_topup_reversals v
                        JOIN referral_topup_rewards r ON r.id = v.topup_reward_id
                        WHERE r.referrer_id = $1
                    ), 0)::bigint AS reversed_v2
            """, user)
    except Exception as exc:
        if type(exc).__name__ in ('UndefinedTableError', 'UndefinedColumnError'):
            return 0, 0
        raise
    return int(row['earned_v2']), int(row['reversed_v2'])


async def own_info(service, user, *, include_policy=False):
    async with service.pool.acquire() as conn, conn.transaction():
        await service.authorize(conn, user)
        existing = await _ensure_code(conn, user)
        attr = await conn.fetchrow(
            'SELECT referrer_id, created_at FROM referral_attributions WHERE user_id=$1',
            user,
        )
        referred = attr is not None
        if not include_policy:
            return {'code': existing, 'has_referrer': referred}

        policy = await _read_current_policy(conn)
        totals_row = await conn.fetchrow("""
            SELECT
                (SELECT count(*) FROM referral_attributions WHERE referrer_id=$1)::bigint AS invitee_count,
                (SELECT coalesce(sum(available), 0) FROM wallet_funding_lots
                 WHERE user_id=$1 AND mode='live' AND origin='REFERRAL')::bigint AS available_referral,
                coalesce((SELECT sum(amount) FROM referral_rewards WHERE referrer_id=$1), 0)::bigint AS earned_v1,
                coalesce((SELECT outstanding FROM referral_debt_balances WHERE user_id=$1), 0)::bigint AS referral_debt
        """, user)
        earned_v2, reversed_v2 = await _read_v2_totals(conn, user)

    bot_username = getattr(getattr(service, 'cfg', None), 'bot_username', '')
    link = referral_link(bot_username, existing)
    earned_v1 = int(totals_row['earned_v1'])
    available_ref = int(totals_row['available_referral'])
    ref_debt = int(totals_row['referral_debt'])
    invited = int(totals_row['invitee_count'])

    result = {
        'code': existing,
        'has_referrer': referred,
        'attribution': (
            {'referrer_user_id': str(attr['referrer_id']), 'attributed_at': attr['created_at'].isoformat()}
            if attr is not None else None
        ),
        'start_command': f'/start ref_{existing}',
        'policy_version': policy['policy_version'] if policy else None,
        'policy_revision': policy['policy_revision'] if policy else None,
        'trigger_mode': policy['trigger_mode'] if policy else None,
        'rate_bps': policy['rate_bps'] if policy else None,
        'cutoff_activated_at': policy['cutoff_activated_at'] if policy else None,
        'policy': (
            {
                'version': policy['policy_version'],
                'revision': str(policy['policy_revision']),
                'trigger': policy['trigger_mode'],
                'rate_bps': policy['rate_bps'],
                'basis': 'confirmed_purchased_units' if policy['trigger_mode'] == 'TOPUP_V2' else 'confirmed_paid_capture',
                'cutoff_activated_at': policy['cutoff_activated_at'],
            }
            if policy else None
        ),
        'invited_count': invited,
        'invitee_count': invited,
        'available_referral': str(available_ref),
        'referral_debt': str(ref_debt),
        'total_earned_v1': str(earned_v1),
        'total_earned_v2': str(earned_v2),
        'total_reversed_v2': str(reversed_v2),
        'totals': {
            'reward_units': str(earned_v1 + earned_v2),
            'available_units': str(available_ref),
            'debt_units': str(ref_debt),
            'unit': RETAIL_UNIT,
        },
        'conditions': _conditions_text(policy),
    }
    if link:
        result['link'] = link
        result['invite_url'] = link
    else:
        result['invite_url'] = None
    return result


async def own_referral_info(service, user):
    """Explicit R1-18 API89 read model with durable policy metadata & totals."""
    return await own_info(service, user, include_policy=True)


def _conditions_text(policy):
    if not policy:
        return 'Условия программы временно недоступны.'
    rate_pct = f"{policy['rate_bps'] / 100:.2f}".rstrip('0').rstrip('.')
    if policy['trigger_mode'] == 'TOPUP_V2':
        mode_desc = f'Вознаграждение {rate_pct}% ({policy["rate_bps"]} bps) начисляется с подтверждённых оплаченных пополнений.'
    else:
        mode_desc = f'Вознаграждение {rate_pct}% ({policy["rate_bps"]} bps) начисляется с подтверждённых оплаченных списаний.'
    return f'{mode_desc} {DEFAULT_TERMS}'


def _parse_finances_paging(page, cursor, limit):
    if type(limit) is not int or not 1 <= limit <= 50:
        raise ValueError('Invalid referral history limit')
    if cursor is not None and cursor != '':
        if not isinstance(cursor, str) or not re.fullmatch(r'(0|[1-9][0-9]{0,6})', cursor):
            raise ValueError('Invalid referral history cursor')
        offset = int(cursor)
        if offset > 5000:
            raise ValueError('Invalid referral history cursor')
        effective_page = offset // limit
        return effective_page, offset, limit
    if type(page) is not int or not 0 <= page <= 1000:
        raise ValueError('Invalid referral history page')
    return page, page * limit, limit


async def own_finances(service, user, page=0, *, cursor=None, limit=10):
    """Read an authorized user's unified legacy V1 + V2 reward events on a single snapshot."""
    effective_page, offset, page_limit = _parse_finances_paging(page, cursor, limit)
    fetch_limit = page_limit + 1

    async with service.pool.acquire() as conn, conn.transaction(isolation='repeatable_read'):
        await service.authorize(conn, user)
        policy = await _read_current_policy(conn)
        summary = await conn.fetchrow("""
            WITH own AS (
                SELECT * FROM referral_rewards WHERE referrer_id=$1
            )
            SELECT
                (SELECT code FROM referral_codes WHERE user_id=$1) AS code,
                EXISTS(SELECT 1 FROM referral_attributions WHERE user_id=$1) AS has_referrer,
                (SELECT count(*) FROM referral_attributions WHERE referrer_id=$1) AS invitee_count,
                (SELECT coalesce(sum(available),0) FROM wallet_funding_lots
                 WHERE user_id=$1 AND mode='live' AND origin='REFERRAL') AS available,
                (SELECT coalesce(sum(amount),0) FROM own) AS earned,
                coalesce((SELECT outstanding FROM referral_debt_balances WHERE user_id=$1),0) AS debt
        """, user)
        earned_v2, reversed_v2 = await _read_v2_totals(conn, user)

        try:
            async with conn.transaction():
                rows = await conn.fetch("""
                    WITH own_rewards AS (
                        SELECT r.*, p.policy_version, p.rate_bps
                        FROM referral_rewards r
                        JOIN referral_policy_snapshots p ON p.reserve_ledger_id=r.reserve_id
                        WHERE r.referrer_id=$1
                    ), own_v2_rewards AS (
                        SELECT r.*, ('r118-topup_v2-rev-' || r.policy_revision)::text AS policy_version
                        FROM referral_topup_rewards r
                        WHERE r.referrer_id=$1
                    ), own_events AS (
                        SELECT l.id, l.created_at, l.kind, l.da, r.policy_version,
                               'CAPTURE_V1'::text AS trigger_mode, r.rate_bps::integer AS rate_bps,
                               ('capture:' || r.capture_id)::text AS source_id,
                               r.amount AS recognized, 0::bigint AS debt_added
                        FROM own_rewards r JOIN ledger l ON l.id=r.reward_ledger_id
                        UNION ALL
                        SELECT f.id, f.created_at, 'referral_reversal'::text, -v.debited, r.policy_version,
                               'CAPTURE_V1'::text, r.rate_bps::integer,
                               ('capture-refund:' || v.capture_id)::text,
                               v.amount, v.debt_added
                        FROM own_rewards r JOIN referral_reversals v USING(capture_id)
                        JOIN ledger f ON f.id=v.refund_id
                        UNION ALL
                        SELECT l.id, l.created_at, l.kind, l.da, r.policy_version,
                               'CAPTURE_V1'::text, r.rate_bps::integer,
                               ('debt-repay:' || d.capture_id)::text,
                               d.amount, 0::bigint
                        FROM own_rewards r JOIN referral_debt_repayments d USING(capture_id)
                        JOIN ledger l ON l.id=d.ledger_id
                        UNION ALL
                        SELECT l.id, l.created_at, l.kind, l.da, 'C-011-v1-functional-test'::text,
                               'CAPTURE_V1'::text, NULL::integer,
                               ('restoration:' || l.id)::text,
                               r.amount, 0::bigint
                        FROM referral_restoration_repayments r JOIN ledger l ON l.id=r.ledger_id
                        WHERE r.user_id=$1 AND l.user_id=$1
                        UNION ALL
                        SELECT l.id, l.created_at, l.kind, l.da, r.policy_version,
                               'TOPUP_V2'::text, r.rate_bps::integer,
                               ('topup:' || r.payment_id)::text,
                               r.amount, 0::bigint
                        FROM own_v2_rewards r JOIN ledger l ON l.id=r.reward_ledger_id
                        UNION ALL
                        SELECT v.id, v.created_at, 'referral_reversal'::text, -v.debited, r.policy_version,
                               'TOPUP_V2'::text, r.rate_bps::integer,
                               ('topup-refund:' || v.payment_id || ':' || v.id)::text,
                               v.delta_reversed, v.debt_added
                        FROM own_v2_rewards r JOIN referral_topup_reversals v ON v.topup_reward_id=r.id
                        WHERE v.delta_reversed > 0
                        UNION ALL
                        SELECT l.id, l.created_at, l.kind, l.da, r.policy_version,
                               'TOPUP_V2'::text, r.rate_bps::integer,
                               ('topup-debt-repay:' || r.payment_id)::text,
                               d.amount, 0::bigint
                        FROM own_v2_rewards r JOIN referral_topup_debt_repayments d ON d.topup_reward_id=r.id
                        JOIN ledger l ON l.id=d.ledger_id
                    )
                    SELECT * FROM own_events ORDER BY created_at DESC, id DESC LIMIT $2 OFFSET $3
                """, user, fetch_limit, offset)
        except Exception as exc:
            if type(exc).__name__ not in ('UndefinedTableError', 'UndefinedColumnError'):
                raise
            rows = await conn.fetch("""
                WITH own_rewards AS (
                    SELECT r.*, p.policy_version, p.rate_bps
                    FROM referral_rewards r
                    JOIN referral_policy_snapshots p ON p.reserve_ledger_id=r.reserve_id
                    WHERE r.referrer_id=$1
                ), own_events AS (
                    SELECT l.id, l.created_at, l.kind, l.da, r.policy_version,
                           'CAPTURE_V1'::text AS trigger_mode, r.rate_bps::integer AS rate_bps,
                           ('capture:' || r.capture_id)::text AS source_id,
                           r.amount AS recognized, 0::bigint AS debt_added
                    FROM own_rewards r JOIN ledger l ON l.id=r.reward_ledger_id
                    UNION ALL
                    SELECT f.id, f.created_at, 'referral_reversal'::text, -v.debited, r.policy_version,
                           'CAPTURE_V1'::text, r.rate_bps::integer,
                           ('capture-refund:' || v.capture_id)::text,
                           v.amount, v.debt_added
                    FROM own_rewards r JOIN referral_reversals v USING(capture_id)
                    JOIN ledger f ON f.id=v.refund_id
                    UNION ALL
                    SELECT l.id, l.created_at, l.kind, l.da, r.policy_version,
                           'CAPTURE_V1'::text, r.rate_bps::integer,
                           ('debt-repay:' || d.capture_id)::text,
                           d.amount, 0::bigint
                    FROM own_rewards r JOIN referral_debt_repayments d USING(capture_id)
                    JOIN ledger l ON l.id=d.ledger_id
                    UNION ALL
                    SELECT l.id, l.created_at, l.kind, l.da, 'C-011-v1-functional-test'::text,
                           'CAPTURE_V1'::text, NULL::integer,
                           ('restoration:' || l.id)::text,
                           r.amount, 0::bigint
                    FROM referral_restoration_repayments r JOIN ledger l ON l.id=r.ledger_id
                    WHERE r.user_id=$1 AND l.user_id=$1
                )
                SELECT * FROM own_events ORDER BY created_at DESC, id DESC LIMIT $2 OFFSET $3
            """, user, fetch_limit, offset)

    has_more = len(rows) > page_limit
    page_rows = rows[:page_limit]
    earned_v1 = int(summary['earned'])
    total_earned = earned_v1 + earned_v2
    history_items = [
        {
            'source_id': row['source_id'],
            'at': row['created_at'].isoformat(),
            'created_at': row['created_at'].isoformat(),
            'kind': row['kind'],
            'amount': str(row['da']),
            'unit': RETAIL_UNIT,
            'recognized': str(row['recognized']),
            'debt_added': str(row['debt_added']),
            'policy_version': row['policy_version'],
            'trigger_mode': row['trigger_mode'],
            'rate_bps': int(row['rate_bps']) if row['rate_bps'] is not None else None,
        }
        for row in page_rows
    ]
    bot_username = getattr(getattr(service, 'cfg', None), 'bot_username', '')
    link = referral_link(bot_username, summary['code']) if summary['code'] else None
    result = {
        'code': summary['code'],
        'has_referrer': summary['has_referrer'],
        'start_command': '/start ref_' + summary['code'] if summary['code'] else None,
        'terms': DEFAULT_TERMS,
        'availability': 'FUNCTIONAL_TEST_ONLY',
        'invitee_count': int(summary['invitee_count']),
        'invited_count': int(summary['invitee_count']),
        'available': str(summary['available']),
        'available_referral': str(summary['available']),
        'total_rewards': str(total_earned),
        'total_earned_v1': str(earned_v1),
        'total_earned_v2': str(earned_v2),
        'total_reversed_v2': str(reversed_v2),
        'debt': str(summary['debt']),
        'referral_debt': str(summary['debt']),
        'policy_version': policy['policy_version'] if policy else LEGACY_POLICY_VERSION,
        'policy_revision': policy['policy_revision'] if policy else 0,
        'trigger_mode': policy['trigger_mode'] if policy else 'CAPTURE_V1',
        'rate_bps': policy['rate_bps'] if policy else None,
        'cutoff_activated_at': policy['cutoff_activated_at'] if policy else None,
        'page': effective_page,
        'limit': page_limit,
        'offset': offset,
        'has_more': has_more,
        'next_cursor': str(offset + page_limit) if has_more else None,
        'history': history_items,
        'items': history_items,
    }
    if link:
        result['link'] = link
    return result


# ---------------------------------------------------------------------------
# Telegram TG60-TG64 View / Formatter Helpers
# ---------------------------------------------------------------------------

def telegram_referral_menu():
    """TG60: Referral root menu."""
    text = 'Реферальная система\nВыберите раздел.'
    rows = [
        [('Моя ссылка', 'ref:link')],
        [('Статистика / начисления', 'ref:stats')],
        [('Условия программы', 'ref:terms')],
        [('Назад', 'home')],
    ]
    return text, rows


def telegram_referral_link(info, bot_username=None):
    """TG61: Referral link screen; never fabricates a link when bot_username is absent."""
    code = (info or {}).get('code')
    link = (info or {}).get('link') or referral_link(bot_username, code)
    if link:
        text = f'Моя реферальная ссылка\n{link}\nПередайте эту ссылку другу.'
    elif code:
        text = (
            'Моя реферальная ссылка\n'
            'Ссылка недоступна: username бота не настроен.\n'
            f'Команда для приглашения: /start ref_{code}'
        )
    else:
        text = 'Моя реферальная ссылка\nКод приглашения временно недоступен.'
    return text, [[('Назад', 'ref:menu')]]


def telegram_referral_stats(info):
    """TG62: Referral stats screen separating referral balance & referral debt."""
    invited = (info or {}).get('invited_count', (info or {}).get('invitee_count', 0))
    reward_amount = (info or {}).get('total_rewards')
    if reward_amount is None:
        v1 = int((info or {}).get('total_earned_v1', 0) or 0)
        v2 = int((info or {}).get('total_earned_v2', 0) or 0)
        reward_amount = str(v1 + v2)
    debt_amount = (info or {}).get('referral_debt', (info or {}).get('debt', '0'))
    available_ref = (info or {}).get('available_referral', (info or {}).get('available', '0'))
    text = (
        'Статистика / начисления\n'
        f'Приглашено: {invited}.\n'
        f'Начислено: {reward_amount}.\n'
        f'Доступно реферальных бонусов: {available_ref}.\n'
        f'Долг по корректировкам: {debt_amount}.'
    )
    rows = [
        [('История начислений', 'ref:history:0')],
        [('Назад', 'ref:menu')],
    ]
    return text, rows


def _short_date(iso_str):
    if not iso_str:
        return '—'
    try:
        dt = datetime.fromisoformat(str(iso_str).replace('Z', '+00:00'))
        if dt.tzinfo is None:
            dt = dt.replace(tzinfo=timezone.utc)
        return dt.astimezone(timezone.utc).strftime('%d.%m %H:%M')
    except ValueError:
        return str(iso_str)[:16]


def telegram_referral_history(finances, *, page=0, page_size=5):
    """TG63: Paginated referral history (5 items/page)."""
    items = list((finances or {}).get('history') or (finances or {}).get('items') or [])
    has_more = bool((finances or {}).get('has_more'))
    labels = {
        'referral_reward': 'Начисление',
        'referral_reversal': 'Сторно',
        'referral_debt_repay': 'Погашение долга',
    }
    lines = [f'Реферальные начисления\nСтраница {page + 1}.']
    if not items:
        lines.append('Начислений пока нет.')
    else:
        for item in items[:page_size]:
            dt_short = _short_date(item.get('created_at') or item.get('at'))
            kind_label = labels.get(item.get('kind'), str(item.get('kind', '')))
            amt_raw = str(item.get('amount', '0'))
            signed = f'+{amt_raw}' if amt_raw.isdigit() and int(amt_raw) > 0 else amt_raw
            mode_tag = item.get('trigger_mode') or ''
            suffix = f' · {mode_tag}' if mode_tag else ''
            lines.append(f'{dt_short} · {kind_label} · {signed}{suffix}')
    rows = []
    nav = []
    if page > 0:
        nav.append(('◀ Предыдущая', f'ref:history:{page - 1}'))
    if has_more:
        nav.append(('Следующая ▶', f'ref:history:{page + 1}'))
    if nav:
        rows.append(nav)
    rows.append([('Назад', 'ref:stats')])
    return '\n'.join(lines), rows


def telegram_referral_terms(policy_info):
    """TG64: Published referral terms; never invents rate if policy is unknown."""
    if not policy_info or policy_info.get('trigger_mode') is None or policy_info.get('rate_bps') is None:
        return 'Условия программы\nУсловия временно недоступны.', [[('Назад', 'ref:menu')]]
    version = policy_info.get('policy_version') or f"rev-{policy_info.get('policy_revision', 0)}"
    body = _conditions_text(policy_info)
    text = f'Условия программы\n{body}\nВерсия: {version}.'
    return text, [[('Назад', 'ref:menu')]]
