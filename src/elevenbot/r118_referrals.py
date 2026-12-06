"""R1-18 Referral Top-Up V2 + Mixed Settlement core policy, locking, reward/reversal, and audit engine.

All money math is exact integer arithmetic (zero binary floating point).
CAPTURE_V1 and TOPUP_V2 are strictly mutually exclusive per purchased unit.
Initial TOPUP_V2 cutover requires explicit owner approval evidence (approval_reference + confirmation).
"""
from datetime import datetime, timezone
import hashlib
import json
import re
from uuid import UUID, uuid4

from .core import Rejected

TRIGGER_CAPTURE_V1 = 'CAPTURE_V1'
TRIGGER_TOPUP_V2 = 'TOPUP_V2'
VALID_TRIGGER_MODES = (TRIGGER_CAPTURE_V1, TRIGGER_TOPUP_V2)

ELIGIBLE_V2_SOURCE_KINDS = frozenset({'paid_topup', 'stars_topup', 'gateway_topup'})
EXCLUDED_SOURCE_KINDS = frozenset({
    'test', 'demo', 'manual', 'promo', 'promotional', 'referral', 'unverified', 'unknown_legacy',
})
EXCLUDED_SOURCES_DISPLAY = (
    'test', 'demo', 'manual', 'promotional', 'referral', 'unknown_legacy', 'self_referral',
)

MIN_RATE_BPS = 0
MAX_RATE_BPS = 10_000
DEFAULT_RATE_BPS = 500
RETAIL_UNIT = 'darkflow_token'
REFERRAL_SETTLEMENT_LOCK_KEY = (921181, 52)

_REV_RE = re.compile(r'^(0|[1-9][0-9]{0,17})$')

_DEFAULT_STATUS = {
    'INVALID_INPUT': 422,
    'ADMIN_REQUIRED': 403,
    'FORBIDDEN': 403,
    'CUTOFF_NOT_APPROVED': 403,
    'NOT_FOUND': 404,
    'REVISION_CONFLICT': 409,
    'STALE_REVISION': 409,
    'PREVIEW_STALE': 409,
    'IDEMPOTENCY_CONFLICT': 409,
    'RECONCILIATION_REQUIRED': 409,
    'REFUND_MAPPING_UNAPPROVED': 409,
    'REFUND_REGRESSION': 409,
    'POLICY_UNAVAILABLE': 503,
}


class ReferralPolicyError(Rejected):
    def __init__(self, code, message=None, status=None, *, current_revision=None):
        super().__init__(message or code)
        self.code = code
        self.message = message or code
        self.status = _DEFAULT_STATUS.get(code, 422) if status is None else status
        self.current_revision = current_revision


class ReconciliationRequiredError(ReferralPolicyError):
    def __init__(self, code='RECONCILIATION_REQUIRED', message=None, status=409):
        super().__init__(code, message or code, status=status)


def _json(value):
    return json.dumps(value, sort_keys=True, separators=(',', ':'), ensure_ascii=True, default=str)


def _decode(value):
    if value is None:
        return None
    return json.loads(value) if isinstance(value, str) else value


def _parse_uuid(value, *, code='INVALID_INPUT', status=422, message='Некорректный UUID.'):
    if isinstance(value, UUID):
        return value
    try:
        return UUID(str(value))
    except (ValueError, TypeError, AttributeError):
        raise ReferralPolicyError(code, message, status) from None


def _parse_revision(value):
    if type(value) is int and 0 <= value < 2**63:
        return value
    if isinstance(value, str) and _REV_RE.fullmatch(value):
        parsed = int(value)
        if parsed < 2**63:
            return parsed
    raise ReferralPolicyError('INVALID_INPUT', 'Некорректная ревизия политики.', 422)


def _parse_reason(reason, *, required=True, default='Referral policy preview'):
    if reason is None or (isinstance(reason, str) and not reason.strip() and not required):
        if required:
            raise ReferralPolicyError('INVALID_INPUT', 'Укажите причину изменения (1–200 символов).', 422)
        return default
    if not isinstance(reason, str) or '\x00' in reason or any(0xD800 <= ord(c) <= 0xDFFF for c in reason):
        raise ReferralPolicyError('INVALID_INPUT', 'Некорректная причина изменения.', 422)
    trimmed = reason.strip()
    if not 1 <= len(trimmed) <= 200:
        raise ReferralPolicyError('INVALID_INPUT', 'Причина изменения должна содержать от 1 до 200 символов.', 422)
    return trimmed


def _parse_optional_ref(value):
    if value is None:
        return None
    if not isinstance(value, str) or '\x00' in value or any(0xD800 <= ord(c) <= 0xDFFF for c in value):
        raise ReferralPolicyError('INVALID_INPUT', 'Некорректная ссылка подтверждения approval_reference.', 422)
    cleaned = value.strip()
    if not cleaned:
        return None
    if len(cleaned) > 200:
        raise ReferralPolicyError('INVALID_INPUT', 'approval_reference не должен превышать 200 символов.', 422)
    return cleaned


def _validate_policy_inputs(trigger_mode, rate_bps, min_eligible_units=1):
    if trigger_mode not in VALID_TRIGGER_MODES:
        raise ReferralPolicyError('INVALID_INPUT', 'Допустимый trigger_mode: CAPTURE_V1 или TOPUP_V2.', 422)
    if type(rate_bps) is not int or not MIN_RATE_BPS <= rate_bps <= MAX_RATE_BPS:
        raise ReferralPolicyError(
            'INVALID_INPUT',
            f'Ставка rate_bps должна быть целым числом от {MIN_RATE_BPS} до {MAX_RATE_BPS}.',
            422,
        )
    if type(min_eligible_units) is not int or min_eligible_units < 1 or min_eligible_units > 10**12:
        raise ReferralPolicyError('INVALID_INPUT', 'min_eligible_units должен быть положительным целым числом.', 422)
    return trigger_mode, rate_bps, min_eligible_units


def _preview_fingerprint(head_revision, trigger_mode, rate_bps, min_eligible_units, is_initial_cutover):
    payload = {
        'head_revision': int(head_revision),
        'trigger_mode': trigger_mode,
        'rate_bps': int(rate_bps),
        'min_eligible_units': int(min_eligible_units),
        'is_initial_v2_cutover': bool(is_initial_cutover),
    }
    return hashlib.sha256(_json(payload).encode('utf-8')).hexdigest()


# ---------------------------------------------------------------------------
# Pure Exact Integer Math Helpers (FC11 / FC12 / FE07-FE13)
# ---------------------------------------------------------------------------

def compute_v2_reward(basis_units, rate_bps):
    """Exact floor(basis_units * rate_bps / 10000) in integer arithmetic."""
    if type(basis_units) is not int or basis_units <= 0:
        raise ReferralPolicyError('INVALID_INPUT', 'basis_units must be a positive integer.', 422)
    if type(rate_bps) is not int or not MIN_RATE_BPS <= rate_bps <= MAX_RATE_BPS:
        raise ReferralPolicyError('INVALID_INPUT', 'rate_bps must be an integer in 0..10000.', 422)
    return (basis_units * rate_bps) // 10_000


def compute_cumulative_returned_units(basis_units, cumulative_returned_minor, original_minor):
    """Exact ceil(basis_units * cumulative_returned_minor / original_minor) capped at basis_units."""
    if type(basis_units) is not int or basis_units <= 0:
        raise ReconciliationRequiredError('RECONCILIATION_REQUIRED', 'Некорректный basis_units.')
    if type(original_minor) is not int or original_minor <= 0:
        raise ReconciliationRequiredError('RECONCILIATION_REQUIRED', 'Отсутствует или некорректен original_minor.')
    if type(cumulative_returned_minor) is not int or cumulative_returned_minor < 0 or cumulative_returned_minor > original_minor:
        raise ReconciliationRequiredError('REFUND_REGRESSION', 'Некорректная накопленная сумма возврата.')
    if cumulative_returned_minor == 0:
        return 0
    returned_units = ((basis_units * cumulative_returned_minor) + original_minor - 1) // original_minor
    return min(basis_units, returned_units)


def compute_v2_reversal_delta(
    *,
    basis_units,
    original_rate_bps,
    original_reward,
    cumulative_returned_minor,
    original_minor,
    previously_reversed=0,
):
    """FC12 cumulative refund reversal calculation using original immutable snapshot rate."""
    if type(original_reward) is not int or original_reward <= 0:
        raise ReconciliationRequiredError('RECONCILIATION_REQUIRED', 'Некорректный original_reward.')
    if type(previously_reversed) is not int or previously_reversed < 0 or previously_reversed > original_reward:
        raise ReconciliationRequiredError('RECONCILIATION_REQUIRED', 'Некорректный previously_reversed.')
    returned_units = compute_cumulative_returned_units(basis_units, cumulative_returned_minor, original_minor)
    remaining_basis = max(0, basis_units - returned_units)
    permitted = (remaining_basis * original_rate_bps) // 10_000
    desired_cumulative = min(original_reward, max(0, original_reward - permitted))
    delta = max(0, desired_cumulative - previously_reversed)
    return {
        'cumulative_returned_units': returned_units,
        'permitted_remaining_reward': permitted,
        'desired_cumulative_reversed': desired_cumulative,
        'delta_reversed': delta,
    }


# ---------------------------------------------------------------------------
# Canonical FINANCE_CONTRACT Lock Helpers
# ---------------------------------------------------------------------------

async def lock_referral_policy_for_credit(conn):
    """Acquire shared policy head lock + referral settlement advisory lock (deadlock-free order)."""
    row = await conn.fetchrow("SELECT * FROM referral_policy_heads WHERE id='default' FOR SHARE")
    if row is None:
        raise ReferralPolicyError('POLICY_UNAVAILABLE', 'Политика реферальных начислений не инициализирована.', 503)
    await conn.execute(
        'SELECT pg_advisory_xact_lock($1::int, $2::int)',
        REFERRAL_SETTLEMENT_LOCK_KEY[0],
        REFERRAL_SETTLEMENT_LOCK_KEY[1],
    )
    return row


async def lock_referral_policy_for_publish(conn):
    """Acquire exclusive policy head lock + referral settlement advisory lock for boundary cutover."""
    row = await conn.fetchrow("SELECT * FROM referral_policy_heads WHERE id='default' FOR UPDATE")
    if row is None:
        raise ReferralPolicyError('POLICY_UNAVAILABLE', 'Политика реферальных начислений не инициализирована.', 503)
    await conn.execute(
        'SELECT pg_advisory_xact_lock($1::int, $2::int)',
        REFERRAL_SETTLEMENT_LOCK_KEY[0],
        REFERRAL_SETTLEMENT_LOCK_KEY[1],
    )
    return row


async def lock_wallets_sorted(conn, wallet_keys):
    """Lock wallets in deterministic ascending (user_id, mode) order to prevent cross-user deadlocks."""
    unique_sorted = sorted(
        {(UUID(str(u)), str(m)) for u, m in wallet_keys if u is not None},
        key=lambda pair: (str(pair[0]), pair[1]),
    )
    locked = {}
    for user_uid, mode in unique_sorted:
        row = await conn.fetchrow(
            'SELECT user_id, mode, available, reserved FROM wallets WHERE user_id=$1 AND mode=$2 FOR UPDATE',
            user_uid,
            mode,
        )
        if row is not None:
            locked[(user_uid, mode)] = row
    return locked


async def lock_credit_settlement_boundary(conn, payer_user_id, *, mode='live'):
    """Single canonical lock sequence for confirmed paid credit / refund settlement:
    1) referral_policy_heads FOR SHARE + pg_advisory_xact_lock(921181, 52)
    2) lookup referrer_id from referral_attributions
    3) lock wallets in sorted (user_id, mode) order (payer + referrer if attributed)
    """
    payer_uid = _parse_uuid(payer_user_id)
    policy = await lock_referral_policy_for_credit(conn)
    referrer_id = await conn.fetchval(
        'SELECT referrer_id FROM referral_attributions WHERE user_id=$1',
        payer_uid,
    )
    keys = [(payer_uid, mode)]
    if referrer_id is not None and referrer_id != payer_uid:
        keys.append((referrer_id, 'live'))
    wallets = await lock_wallets_sorted(conn, keys)
    return {
        'policy': policy,
        'referrer_id': referrer_id,
        'wallets': wallets,
    }


# ---------------------------------------------------------------------------
# V2 Top-Up Reward Recognition & Refund Reversal (FC11 / FC12)
# ---------------------------------------------------------------------------

async def grant_topup_v2_reward(
    conn,
    *,
    credit_ledger_id,
    payment_id,
    payer_user_id,
    basis_units,
    source_kind,
    wallet_mode='live',
):
    """Grant immutable TOPUP_V2 referral reward + repay-first referral debt atomically inside tx.

    Excludes test/demo/manual/promo/referral/unverified credits and self-referrals.
    Idempotent by payment_id and credit_ledger_id.
    """
    if not conn.is_in_transaction():
        raise RuntimeError('grant_topup_v2_reward requires an active transaction')

    if wallet_mode != 'live' or source_kind not in ELIGIBLE_V2_SOURCE_KINDS:
        return {'granted': False, 'replay': False, 'reason': 'ineligible_source', 'reward_amount': 0}

    credit_uid = _parse_uuid(credit_ledger_id)
    pay_uid = _parse_uuid(payment_id)
    payer_uid = _parse_uuid(payer_user_id)
    if type(basis_units) is not int or basis_units <= 0:
        return {'granted': False, 'replay': False, 'reason': 'invalid_basis', 'reward_amount': 0}

    policy = await lock_referral_policy_for_credit(conn)

    # Idempotency check by payment_id / credit_ledger_id (economic uniqueness).
    existing = await conn.fetchrow(
        """SELECT r.*, coalesce(d.amount, 0) AS debt_repaid
           FROM referral_topup_rewards r
           LEFT JOIN referral_topup_debt_repayments d ON d.topup_reward_id = r.id
           WHERE r.payment_id=$1 OR r.credit_ledger_id=$2""",
        pay_uid,
        credit_uid,
    )
    if existing is not None:
        return {
            'granted': True,
            'replay': True,
            'id': str(existing['id']),
            'topup_reward_id': str(existing['id']),
            'credit_ledger_id': str(existing['credit_ledger_id']),
            'payment_id': str(existing['payment_id']),
            'payer_user_id': str(existing['payer_user_id']),
            'referrer_id': str(existing['referrer_id']),
            'policy_version_id': str(existing['policy_version_id']),
            'policy_revision': str(existing['policy_revision']),
            'rate_bps': int(existing['rate_bps']),
            'basis_units': int(existing['basis_units']),
            'reward_amount': int(existing['amount']),
            'debt_repaid': int(existing['debt_repaid']),
            'net_reward': int(existing['amount']) - int(existing['debt_repaid']),
            'reward_ledger_id': str(existing['reward_ledger_id']),
        }

    # Check lot lineage stamped by track_wallet_funding() at credit time.
    lot = await conn.fetchrow(
        """SELECT origin, referral_policy_marker, referral_policy_version_id, referral_policy_revision
           FROM wallet_funding_lots
           WHERE credit_ledger_id=$1 AND payment_id=$2 AND user_id=$3 AND mode='live'""",
        credit_uid,
        pay_uid,
        payer_uid,
    )
    if lot is None or lot['origin'] != 'PAID' or lot['referral_policy_marker'] != TRIGGER_TOPUP_V2:
        return {'granted': False, 'replay': False, 'reason': 'not_topup_v2_lot', 'reward_amount': 0}

    if policy['trigger_mode'] != TRIGGER_TOPUP_V2:
        return {'granted': False, 'replay': False, 'reason': 'capture_v1_active', 'reward_amount': 0}

    if basis_units < int(policy['min_eligible_units']):
        return {'granted': False, 'replay': False, 'reason': 'below_min_eligible_units', 'reward_amount': 0}

    referrer_id = await conn.fetchval(
        'SELECT referrer_id FROM referral_attributions WHERE user_id=$1',
        payer_uid,
    )
    if referrer_id is None or referrer_id == payer_uid:
        return {'granted': False, 'replay': False, 'reason': 'no_attribution', 'reward_amount': 0}

    rate_bps = int(policy['rate_bps'])
    reward_amount = compute_v2_reward(basis_units, rate_bps)
    if reward_amount <= 0:
        return {'granted': False, 'replay': False, 'reason': 'zero_reward', 'reward_amount': 0}

    await lock_wallets_sorted(conn, [(payer_uid, 'live'), (referrer_id, 'live')])

    topup_reward_id = uuid4()
    reward_ledger_id = uuid4()
    inserted = await conn.fetchval(
        """INSERT INTO referral_topup_rewards(
               id, credit_ledger_id, payment_id, payer_user_id, referrer_id,
               policy_version_id, policy_revision, rate_bps, basis_units, amount, reward_ledger_id)
           VALUES($1,$2,$3,$4,$5,$6,$7,$8,$9,$10,$11)
           ON CONFLICT DO NOTHING
           RETURNING id""",
        topup_reward_id,
        credit_uid,
        pay_uid,
        payer_uid,
        referrer_id,
        lot['referral_policy_version_id'],
        int(lot['referral_policy_revision']),
        rate_bps,
        basis_units,
        reward_amount,
        reward_ledger_id,
    )
    if inserted is None:
        return await grant_topup_v2_reward(
            conn,
            credit_ledger_id=credit_uid,
            payment_id=pay_uid,
            payer_user_id=payer_uid,
            basis_units=basis_units,
            source_kind=source_kind,
            wallet_mode=wallet_mode,
        )

    await conn.execute(
        """INSERT INTO ledger(id, user_id, mode, event_key, kind, da, dr)
           VALUES($1, $2, 'live', $3, 'referral_reward', $4, 0)""",
        reward_ledger_id,
        referrer_id,
        f'referral-topup-reward:{credit_uid}',
        reward_amount,
    )

    debt = await conn.fetchval(
        'SELECT coalesce((SELECT outstanding FROM referral_debt_balances WHERE user_id=$1), 0)::bigint',
        referrer_id,
    )
    debt_repaid = min(int(debt or 0), reward_amount)
    if debt_repaid > 0:
        repay_ledger_id = uuid4()
        await conn.execute(
            'INSERT INTO referral_topup_debt_repayments(topup_reward_id, amount, ledger_id) VALUES($1,$2,$3)',
            topup_reward_id,
            debt_repaid,
            repay_ledger_id,
        )
        await conn.execute(
            """INSERT INTO ledger(id, user_id, mode, event_key, kind, da, dr)
               VALUES($1, $2, 'live', $3, 'referral_debt_repay', -$4::bigint, 0)""",
            repay_ledger_id,
            referrer_id,
            f'referral-topup-debt-repay:{topup_reward_id}',
            debt_repaid,
        )

    return {
        'granted': True,
        'replay': False,
        'id': str(topup_reward_id),
        'topup_reward_id': str(topup_reward_id),
        'credit_ledger_id': str(credit_uid),
        'payment_id': str(pay_uid),
        'payer_user_id': str(payer_uid),
        'referrer_id': str(referrer_id),
        'policy_version_id': str(lot['referral_policy_version_id']),
        'policy_revision': str(lot['referral_policy_revision']),
        'rate_bps': rate_bps,
        'basis_units': basis_units,
        'reward_amount': reward_amount,
        'debt_repaid': debt_repaid,
        'net_reward': reward_amount - debt_repaid,
        'reward_ledger_id': str(reward_ledger_id),
    }


async def reverse_topup_v2_on_refund(
    conn,
    *,
    payment_id,
    cumulative_returned_minor,
    original_minor,
    refund_event_key,
    currency='RUB',
    approved_mapping=False,
):
    """Reverse TOPUP_V2 referral reward on cumulative payment refund using original snapshot rate.

    Debits ONLY REFERRAL lots and records shortfall in referral_debt_balances (NEVER debits PAID lots
    or touches wallet_debts). Raises ReconciliationRequiredError on missing original_minor/currency or
    unapproved XTR refund mapping.
    """
    if not conn.is_in_transaction():
        raise RuntimeError('reverse_topup_v2_on_refund requires an active transaction')

    pay_uid = _parse_uuid(payment_id)
    if not isinstance(refund_event_key, str) or not refund_event_key.strip():
        raise ReconciliationRequiredError('RECONCILIATION_REQUIRED', 'Отсутствует ключ события возврата.')
    event_key = refund_event_key.strip()

    await lock_referral_policy_for_credit(conn)

    # Idempotency replay by refund_event_key.
    existing = await conn.fetchrow(
        """SELECT tv.*, tr.referrer_id
           FROM referral_topup_reversals tv
           JOIN referral_topup_rewards tr ON tr.id = tv.topup_reward_id
           WHERE tv.refund_event_key = $1""",
        event_key,
    )
    if existing is not None:
        return {
            'reversed': True,
            'replay': True,
            'id': str(existing['id']),
            'topup_reward_id': str(existing['topup_reward_id']),
            'payment_id': str(existing['payment_id']),
            'referrer_id': str(existing['referrer_id']),
            'cumulative_returned_minor': int(existing['cumulative_returned_minor']),
            'original_minor': int(existing['original_minor']),
            'cumulative_returned_units': int(existing['cumulative_returned_units']),
            'permitted_remaining_reward': int(existing['permitted_remaining_reward']),
            'cumulative_reversed': int(existing['cumulative_reversed']),
            'delta_reversed': int(existing['delta_reversed']),
            'debited': int(existing['debited']),
            'debt_added': int(existing['debt_added']),
            'ledger_id': str(existing['ledger_id']) if existing['ledger_id'] is not None else None,
        }

    reward = await conn.fetchrow(
        'SELECT * FROM referral_topup_rewards WHERE payment_id=$1',
        pay_uid,
    )
    if reward is None:
        return {'reversed': False, 'replay': False, 'reason': 'no_v2_reward', 'delta_reversed': 0}

    # Validate currency & mapping BEFORE mutating anything.
    if not currency or not isinstance(currency, str):
        raise ReconciliationRequiredError('RECONCILIATION_REQUIRED', 'Отсутствует валюта платежа для возврата.')
    if currency == 'XTR' and not approved_mapping:
        raise ReconciliationRequiredError(
            'REFUND_MAPPING_UNAPPROVED',
            'Правило пересчёта возврата XTR не утверждено; требуется ручная сверка.',
        )
    if currency != 'RUB' and not approved_mapping:
        raise ReconciliationRequiredError(
            'RECONCILIATION_REQUIRED',
            f'Неподдерживаемая валюта возврата {currency}; требуется сверка.',
        )
    if type(original_minor) is not int or original_minor <= 0:
        raise ReconciliationRequiredError(
            'RECONCILIATION_REQUIRED',
            'Отсутствует исходная сумма original_minor для пересчёта возврата.',
        )
    if type(cumulative_returned_minor) is not int or cumulative_returned_minor <= 0 or cumulative_returned_minor > original_minor:
        raise ReconciliationRequiredError(
            'REFUND_REGRESSION',
            'Некорректная накопленная сумма возврата cumulative_returned_minor.',
        )

    await lock_wallets_sorted(conn, [(reward['payer_user_id'], 'live'), (reward['referrer_id'], 'live')])

    prev = await conn.fetchrow(
        """SELECT coalesce(max(cumulative_returned_minor), 0) AS prev_minor,
                  coalesce(max(cumulative_reversed), 0) AS prev_rev
           FROM referral_topup_reversals
           WHERE topup_reward_id=$1""",
        reward['id'],
    )
    prev_minor = int(prev['prev_minor'])
    prev_rev = int(prev['prev_rev'])
    if cumulative_returned_minor < prev_minor:
        raise ReconciliationRequiredError(
            'REFUND_REGRESSION',
            'Накопленная сумма возврата меньше ранее обработанной.',
        )
    if cumulative_returned_minor == prev_minor:
        return {
            'reversed': False,
            'replay': False,
            'reason': 'no_new_refund_increment',
            'delta_reversed': 0,
            'cumulative_reversed': prev_rev,
        }

    calc = compute_v2_reversal_delta(
        basis_units=int(reward['basis_units']),
        original_rate_bps=int(reward['rate_bps']),
        original_reward=int(reward['amount']),
        cumulative_returned_minor=cumulative_returned_minor,
        original_minor=original_minor,
        previously_reversed=prev_rev,
    )
    delta = calc['delta_reversed']
    if delta <= 0:
        return {
            'reversed': False,
            'replay': False,
            'reason': 'zero_delta',
            'delta_reversed': 0,
            'cumulative_returned_units': calc['cumulative_returned_units'],
            'permitted_remaining_reward': calc['permitted_remaining_reward'],
            'cumulative_reversed': prev_rev,
        }

    available_ref = await conn.fetchval(
        """SELECT coalesce(sum(available), 0)::bigint
           FROM wallet_funding_lots
           WHERE user_id=$1 AND mode='live' AND origin='REFERRAL'""",
        reward['referrer_id'],
    )
    debited = min(delta, int(available_ref or 0))
    debt_added = delta - debited
    reversal_id = uuid4()
    ledger_id = uuid4() if debited > 0 else None

    await conn.execute(
        """INSERT INTO referral_topup_reversals(
               id, topup_reward_id, refund_event_key, payment_id,
               cumulative_returned_minor, original_minor, cumulative_returned_units,
               permitted_remaining_reward, cumulative_reversed, delta_reversed,
               debited, debt_added, ledger_id)
           VALUES($1,$2,$3,$4,$5,$6,$7,$8,$9,$10,$11,$12,$13)""",
        reversal_id,
        reward['id'],
        event_key,
        pay_uid,
        cumulative_returned_minor,
        original_minor,
        calc['cumulative_returned_units'],
        calc['permitted_remaining_reward'],
        calc['desired_cumulative_reversed'],
        delta,
        debited,
        debt_added,
        ledger_id,
    )
    if debited > 0:
        await conn.execute(
            """INSERT INTO ledger(id, user_id, mode, event_key, kind, da, dr)
               VALUES($1, $2, 'live', $3, 'referral_reversal', -$4::bigint, 0)""",
            ledger_id,
            reward['referrer_id'],
            f'referral-topup-reversal:{reversal_id}',
            debited,
        )

    return {
        'reversed': True,
        'replay': False,
        'id': str(reversal_id),
        'topup_reward_id': str(reward['id']),
        'payment_id': str(pay_uid),
        'referrer_id': str(reward['referrer_id']),
        'cumulative_returned_minor': cumulative_returned_minor,
        'original_minor': original_minor,
        'cumulative_returned_units': calc['cumulative_returned_units'],
        'permitted_remaining_reward': calc['permitted_remaining_reward'],
        'cumulative_reversed': calc['desired_cumulative_reversed'],
        'delta_reversed': delta,
        'debited': debited,
        'debt_added': debt_added,
        'ledger_id': str(ledger_id) if ledger_id is not None else None,
    }


# ---------------------------------------------------------------------------
# Admin Policy APIs (API91, API92, API93, API129 domain=referral)
# ---------------------------------------------------------------------------

async def _require_admin(conn, actor_id, *, lock=True):
    actor_uid = _parse_uuid(actor_id, code='ADMIN_REQUIRED', status=403, message='Требуются права администратора.')
    from .admin_authority import current_capabilities
    if await current_capabilities(conn, actor_uid, lock=lock) is None:
        raise ReferralPolicyError('ADMIN_REQUIRED', 'Требуются права администратора.', 403)
    return actor_uid


async def _admin_operation(conn, actor_uid, operation_id, command):
    op = _parse_uuid(operation_id, code='INVALID_INPUT', status=422, message='Некорректный Idempotency-Key.')
    digest = hashlib.sha256(_json(command).encode('utf-8')).hexdigest()
    await conn.execute('SELECT pg_advisory_xact_lock(hashtextextended($1, 1180))', f'{actor_uid}:{op}')
    old = await conn.fetchrow(
        'SELECT request_hash, result FROM referral_admin_operations WHERE actor_id=$1 AND operation_id=$2',
        actor_uid,
        op,
    )
    if old is not None:
        if old['request_hash'] != digest:
            raise ReferralPolicyError(
                'IDEMPOTENCY_CONFLICT',
                'Ключ идемпотентности уже использован для другой команды.',
                409,
            )
        return op, digest, _decode(old['result'])
    return op, digest, None


async def _save_admin_receipt(conn, actor_uid, op, digest, result):
    await conn.execute(
        'INSERT INTO referral_admin_operations(actor_id, operation_id, request_hash, result) VALUES($1,$2,$3,$4::jsonb)',
        actor_uid,
        op,
        digest,
        _json(result),
    )
    return result


def _policy_dto(head, version_row=None):
    return {
        'id': head['id'],
        'revision': str(head['revision']),
        'active_version_id': str(head['active_version_id']),
        'policy_version': f"r118-rev-{head['revision']}-{head['trigger_mode'].lower()}",
        'trigger_mode': head['trigger_mode'],
        'rate_bps': int(head['rate_bps']),
        'min_eligible_units': int(head['min_eligible_units']),
        'v2_activated': head['cutoff_activated_at'] is not None,
        'cutoff_activated_at': head['cutoff_activated_at'].isoformat() if head['cutoff_activated_at'] is not None else None,
        'cutoff_approved_by': str(head['cutoff_approved_by']) if head['cutoff_approved_by'] is not None else None,
        'approval_reference': version_row['approval_reference'] if version_row is not None else None,
        'reason': version_row['reason'] if version_row is not None else None,
        'updated_at': head['updated_at'].isoformat(),
        'exclude_sources': list(EXCLUDED_SOURCES_DISPLAY),
        'unit': RETAIL_UNIT,
    }


async def get_policy(conn):
    row = await conn.fetchrow(
        """SELECT h.*, v.approval_reference, v.reason
           FROM referral_policy_heads h
           JOIN referral_policy_versions v ON v.id = h.active_version_id
           WHERE h.id = 'default'"""
    )
    if row is None:
        raise ReferralPolicyError('POLICY_UNAVAILABLE', 'Политика реферальных начислений не инициализирована.', 503)
    return _policy_dto(row, row)


async def preview_policy(
    conn,
    actor_id,
    *,
    trigger_mode,
    rate_bps,
    expected_revision,
    reason='',
    min_eligible_units=1,
    approval_reference=None,
):
    """API92: Generate an explicitly synthetic preview snapshot (zero financial mutations)."""
    actor_uid = await _require_admin(conn, actor_id, lock=True)
    mode_val, bps_val, min_val = _validate_policy_inputs(trigger_mode, rate_bps, min_eligible_units)
    expected = _parse_revision(expected_revision)
    clean_reason = _parse_reason(reason, required=False, default='Synthetic referral policy preview')
    clean_ref = _parse_optional_ref(approval_reference)

    head = await conn.fetchrow(
        """SELECT h.*, v.approval_reference, v.reason
           FROM referral_policy_heads h
           JOIN referral_policy_versions v ON v.id = h.active_version_id
           WHERE h.id = 'default'"""
    )
    if head is None:
        raise ReferralPolicyError('POLICY_UNAVAILABLE', 'Политика реферальных начислений не инициализирована.', 503)
    if int(head['revision']) != expected:
        raise ReferralPolicyError(
            'REVISION_CONFLICT',
            'Ревизия реферальной политики изменилась.',
            409,
            current_revision=str(head['revision']),
        )

    is_initial_v2_cutover = head['cutoff_activated_at'] is None and mode_val == TRIGGER_TOPUP_V2
    is_rollback = head['trigger_mode'] == TRIGGER_TOPUP_V2 and mode_val == TRIGGER_CAPTURE_V1

    before = {
        'trigger_mode': head['trigger_mode'],
        'rate_bps': int(head['rate_bps']),
        'min_eligible_units': int(head['min_eligible_units']),
    }
    after = {
        'trigger_mode': mode_val,
        'rate_bps': bps_val,
        'min_eligible_units': min_val,
    }
    diff = {
        k: {'before': before[k], 'after': after[k]}
        for k in ('trigger_mode', 'rate_bps', 'min_eligible_units')
        if before[k] != after[k]
    }

    warnings = []
    if is_initial_v2_cutover:
        warnings.append(
            'Первичная активация TOPUP_V2 требует явного подтверждения владельца (approval_reference + чекбокс).'
        )
        warnings.append(
            'Ожидающие оплаты счета, подтверждённые после T0, получат маркер TOPUP_V2; ранее подтверждённые PAID-лоты останутся CAPTURE_V1.'
        )
    if is_rollback:
        warnings.append(
            'Откат к CAPTURE_V1 действует только проспективно для новых пополнений; существующие TOPUP_V2 лоты не станут capture-eligible.'
        )
    if bps_val == 0:
        warnings.append('Ставка 0 bps отключает будущие начисления, не затрагивая существующие долги и возвраты.')

    synthetic_examples = [
        {
            'basis_units': sample_basis,
            'rate_bps': bps_val,
            'reward_units': compute_v2_reward(sample_basis, bps_val),
            'unit': RETAIL_UNIT,
            'is_synthetic': True,
        }
        for sample_basis in (100, 1000)
    ]

    fp = _preview_fingerprint(expected, mode_val, bps_val, min_val, is_initial_v2_cutover)
    preview_id = uuid4()
    preview_payload = {
        'before': before,
        'after': after,
        'diff': diff,
        'reason': clean_reason,
        'is_synthetic': True,
        'is_initial_v2_cutover': is_initial_v2_cutover,
        'is_rollback': is_rollback,
        'requires_initial_cutover_approval': is_initial_v2_cutover,
        'approval_reference': clean_ref,
        'warnings': warnings,
        'exclude_sources': list(EXCLUDED_SOURCES_DISPLAY),
        'synthetic_examples': synthetic_examples,
    }
    saved = await conn.fetchrow(
        """INSERT INTO referral_policy_previews(
               id, actor_user_id, head_revision, fingerprint, is_synthetic,
               proposed_trigger_mode, proposed_rate_bps, proposed_min_eligible_units,
               requires_initial_cutover_approval, result)
           VALUES($1,$2,$3,$4,true,$5,$6,$7,$8,$9::jsonb)
           RETURNING expires_at""",
        preview_id,
        actor_uid,
        expected,
        fp,
        mode_val,
        bps_val,
        min_val,
        is_initial_v2_cutover,
        _json(preview_payload),
    )

    return {
        'preview_id': str(preview_id),
        'fingerprint': fp,
        'is_synthetic': True,
        'expires_at': saved['expires_at'].isoformat(),
        'revision': str(expected),
        'before': before,
        'after': after,
        'diff': diff,
        'is_initial_v2_cutover': is_initial_v2_cutover,
        'is_rollback': is_rollback,
        'requires_initial_cutover_approval': is_initial_v2_cutover,
        'approval_reference': clean_ref,
        'warnings': warnings,
        'exclude_sources': list(EXCLUDED_SOURCES_DISPLAY),
        'synthetic_examples': synthetic_examples,
        'valid': True,
    }


async def publish_policy(
    conn,
    actor_id,
    *,
    trigger_mode,
    rate_bps,
    expected_revision,
    reason,
    min_eligible_units=1,
    preview_id=None,
    fingerprint=None,
    approval_reference=None,
    initial_cutover_approved=False,
    operation_id=None,
):
    """API93: Publish new prospective referral policy revision with CAS & initial-V2 cutover approval gate."""
    actor_uid = await _require_admin(conn, actor_id, lock=True)
    mode_val, bps_val, min_val = _validate_policy_inputs(trigger_mode, rate_bps, min_eligible_units)
    expected = _parse_revision(expected_revision)
    clean_reason = _parse_reason(reason, required=True)
    clean_ref = _parse_optional_ref(approval_reference)
    if type(initial_cutover_approved) is not bool:
        raise ReferralPolicyError('INVALID_INPUT', 'Поле initial_cutover_approved должно быть логическим.', 422)

    if operation_id is not None:
        op, digest, replay = await _admin_operation(conn, actor_uid, operation_id, {
            'action': 'referral.policy.publish',
            'trigger_mode': mode_val,
            'rate_bps': bps_val,
            'min_eligible_units': min_val,
            'expected_revision': expected,
            'reason': clean_reason,
            'preview_id': str(preview_id) if preview_id is not None else None,
            'fingerprint': fingerprint,
            'approval_reference': clean_ref,
            'initial_cutover_approved': initial_cutover_approved,
        })
        if replay is not None:
            return replay
    else:
        op = digest = None

    head = await lock_referral_policy_for_publish(conn)
    if int(head['revision']) != expected:
        raise ReferralPolicyError(
            'REVISION_CONFLICT',
            'Ревизия реферальной политики изменилась.',
            409,
            current_revision=str(head['revision']),
        )

    is_initial_v2_cutover = head['cutoff_activated_at'] is None and mode_val == TRIGGER_TOPUP_V2
    is_rollback = head['trigger_mode'] == TRIGGER_TOPUP_V2 and mode_val == TRIGGER_CAPTURE_V1

    if preview_id is not None or fingerprint is not None:
        p_uid = _parse_uuid(preview_id, code='PREVIEW_STALE', status=409, message='Предпросмотр устарел.')
        expected_fp = _preview_fingerprint(expected, mode_val, bps_val, min_val, is_initial_v2_cutover)
        valid_preview = await conn.fetchval(
            """SELECT EXISTS(
                   SELECT 1 FROM referral_policy_previews
                   WHERE id=$1
                     AND actor_user_id=$2
                     AND head_revision=$3
                     AND fingerprint=$4
                     AND proposed_trigger_mode=$5
                     AND proposed_rate_bps=$6
                     AND proposed_min_eligible_units=$7
                     AND expires_at > now()
               )""",
            p_uid,
            actor_uid,
            expected,
            fingerprint,
            mode_val,
            bps_val,
            min_val,
        )
        if not valid_preview or fingerprint != expected_fp:
            raise ReferralPolicyError(
                'PREVIEW_STALE',
                'Предпросмотр устарел или не соответствует параметрам публикации.',
                409,
                current_revision=str(head['revision']),
            )

    if is_initial_v2_cutover:
        if not initial_cutover_approved or not clean_ref:
            raise ReferralPolicyError(
                'CUTOFF_NOT_APPROVED',
                'Первичная активация TOPUP_V2 требует явного подтверждения владельца и approval_reference.',
                403,
                current_revision=str(head['revision']),
            )

    new_rev = expected + 1
    new_ver_id = uuid4()
    rollback_of = head['active_version_id'] if is_rollback else None

    ver_row = await conn.fetchrow(
        """INSERT INTO referral_policy_versions(
               id, revision, trigger_mode, rate_bps, min_eligible_units,
               approval_reference, reason, actor_user_id,
               is_initial_v2_cutover, is_rollback, rollback_of_version_id)
           VALUES($1,$2,$3,$4,$5,$6,$7,$8,$9,$10,$11)
           RETURNING *""",
        new_ver_id,
        new_rev,
        mode_val,
        bps_val,
        min_val,
        clean_ref,
        clean_reason,
        actor_uid,
        is_initial_v2_cutover,
        is_rollback,
        rollback_of,
    )
    updated_head = await conn.fetchrow(
        """UPDATE referral_policy_heads
           SET revision = $1,
               active_version_id = $2,
               trigger_mode = $3,
               rate_bps = $4,
               min_eligible_units = $5,
               cutoff_activated_at = CASE WHEN $6 THEN now() ELSE cutoff_activated_at END,
               cutoff_approved_by = CASE WHEN $6 THEN $7 ELSE cutoff_approved_by END,
               updated_at = now()
           WHERE id = 'default'
           RETURNING *""",
        new_rev,
        new_ver_id,
        mode_val,
        bps_val,
        min_val,
        is_initial_v2_cutover,
        actor_uid,
    )

    result = {
        **_policy_dto(updated_head, ver_row),
        'version_id': str(new_ver_id),
        'is_initial_v2_cutover': is_initial_v2_cutover,
        'is_rollback': is_rollback,
        'rollback_of_version_id': str(rollback_of) if rollback_of is not None else None,
    }
    if op is not None:
        return await _save_admin_receipt(conn, actor_uid, op, digest, result)
    return result


async def read_referral_audit(
    conn,
    *,
    cursor=None,
    limit=20,
    target_id=None,
    receipt_id=None,
    from_ts=None,
    to_ts=None,
):
    """API129 domain=referral allowlisted audit adapter returning tagged SafeAuditValue entries."""
    if type(limit) is not int or not 1 <= limit <= 50:
        raise ReferralPolicyError('INVALID_INPUT', 'Размер страницы audit должен быть от 1 до 50.', 422)
    offset = 0
    if cursor is not None and str(cursor).strip() != '':
        raw_cur = str(cursor).strip()
        if not re.fullmatch(r'(0|[1-9][0-9]{0,6})', raw_cur):
            raise ReferralPolicyError('INVALID_INPUT', 'Некорректный cursor.', 422)
        offset = int(raw_cur)
        if offset > 5000:
            raise ReferralPolicyError('INVALID_INPUT', 'Смещение cursor превышает допустимый предел.', 422)

    if from_ts is not None and to_ts is not None and from_ts >= to_ts:
        raise ReferralPolicyError('INVALID_INPUT', 'Интервал from должен быть строго меньше to.', 422)

    rows = await conn.fetch(
        """WITH entries AS (
               SELECT
                   'referral_policy_versions' AS source_namespace,
                   v.id::text AS source_id,
                   v.actor_user_id AS actor_id,
                   CASE
                       WHEN v.is_initial_v2_cutover THEN 'referral.policy.cutover_v2'
                       WHEN v.is_rollback THEN 'referral.policy.rollback_v1'
                       ELSE 'referral.policy.published'
                   END AS operation,
                   'referral_policy' AS target_type,
                   'default' AS target_id,
                   v.id::text AS policy_version,
                   v.trigger_mode AS trigger,
                   v.rate_bps AS rate_bps,
                   NULL::bigint AS amount,
                   v.reason AS reason,
                   v.created_at AS occurred_at,
                   NULL::uuid AS receipt_id
               FROM referral_policy_versions v
               UNION ALL
               SELECT
                   'referral_topup_rewards' AS source_namespace,
                   tr.id::text AS source_id,
                   tr.payer_user_id AS actor_id,
                   'referral.topup_v2_reward' AS operation,
                   'user' AS target_type,
                   tr.referrer_id::text AS target_id,
                   tr.policy_version_id::text AS policy_version,
                   'TOPUP_V2' AS trigger,
                   tr.rate_bps AS rate_bps,
                   tr.amount AS amount,
                   NULL::text AS reason,
                   tr.created_at AS occurred_at,
                   tr.reward_ledger_id AS receipt_id
               FROM referral_topup_rewards tr
               UNION ALL
               SELECT
                   'referral_topup_reversals' AS source_namespace,
                   tv.id::text AS source_id,
                   tr.payer_user_id AS actor_id,
                   'referral.topup_v2_reversal' AS operation,
                   'user' AS target_type,
                   tr.referrer_id::text AS target_id,
                   tr.policy_version_id::text AS policy_version,
                   'TOPUP_V2' AS trigger,
                   tr.rate_bps AS rate_bps,
                   -tv.delta_reversed AS amount,
                   NULL::text AS reason,
                   tv.created_at AS occurred_at,
                   tv.ledger_id AS receipt_id
               FROM referral_topup_reversals tv
               JOIN referral_topup_rewards tr ON tr.id = tv.topup_reward_id
               UNION ALL
               SELECT
                   'referral_topup_debt_repayments' AS source_namespace,
                   tp.topup_reward_id::text AS source_id,
                   tr.referrer_id AS actor_id,
                   'referral.topup_v2_debt_repay' AS operation,
                   'user' AS target_type,
                   tr.referrer_id::text AS target_id,
                   tr.policy_version_id::text AS policy_version,
                   'TOPUP_V2' AS trigger,
                   tr.rate_bps AS rate_bps,
                   -tp.amount AS amount,
                   NULL::text AS reason,
                   tp.created_at AS occurred_at,
                   tp.ledger_id AS receipt_id
               FROM referral_topup_debt_repayments tp
               JOIN referral_topup_rewards tr ON tr.id = tp.topup_reward_id
               UNION ALL
               SELECT
                   'referral_rewards' AS source_namespace,
                   r.capture_id::text AS source_id,
                   NULL::uuid AS actor_id,
                   'referral.capture_v1_reward' AS operation,
                   'user' AS target_type,
                   r.referrer_id::text AS target_id,
                   p.policy_version AS policy_version,
                   'CAPTURE_V1' AS trigger,
                   p.rate_bps AS rate_bps,
                   r.amount AS amount,
                   NULL::text AS reason,
                   l.created_at AS occurred_at,
                   r.reward_ledger_id AS receipt_id
               FROM referral_rewards r
               JOIN referral_policy_snapshots p ON p.reserve_ledger_id = r.reserve_id
               JOIN ledger l ON l.id = r.reward_ledger_id
           )
           SELECT * FROM entries
           WHERE ($1::text IS NULL OR target_id = $1)
             AND ($2::uuid IS NULL OR receipt_id = $2)
             AND ($3::timestamptz IS NULL OR occurred_at >= $3)
             AND ($4::timestamptz IS NULL OR occurred_at < $4)
           ORDER BY occurred_at DESC, source_namespace ASC, source_id DESC
           LIMIT $5 OFFSET $6""",
        target_id,
        _parse_uuid(receipt_id) if receipt_id is not None else None,
        from_ts,
        to_ts,
        limit + 1,
        offset,
    )

    items = [{
        'id': f"{r['source_namespace']}:{r['source_id']}",
        'source_namespace': r['source_namespace'],
        'source_id': r['source_id'],
        'request_id': None,
        'actor_id': str(r['actor_id']) if r['actor_id'] is not None else None,
        'operation': r['operation'],
        'target_type': r['target_type'],
        'target_id': r['target_id'],
        'before': None,
        'after': {
            'domain': 'referral',
            'value': {
                'policy_version': r['policy_version'],
                'trigger': r['trigger'],
                'rate_bps': int(r['rate_bps']),
                'source_id': r['source_id'],
                'amount': str(r['amount']) if r['amount'] is not None else None,
                'unit': RETAIL_UNIT if r['amount'] is not None else None,
            },
        },
        'reason': r['reason'],
        'occurred_at': r['occurred_at'].isoformat(),
        'receipt_id': str(r['receipt_id']) if r['receipt_id'] is not None else None,
    } for r in rows[:limit]]

    return {
        'items': items,
        'next_cursor': str(offset + limit) if len(rows) > limit else None,
    }
