"""R1-19 payment gateways, versioned settings, preset governance, and shared user validation authority.

Zero plaintext secrets are ever returned. UI enabled=true never bypasses deployment or live-payments gates.
Telegram Stars (XTR) new active presets remain blocked pending owner policy approval.
"""
from fractions import Fraction
import hashlib
import json
import re
from uuid import UUID, uuid4

from .core import Rejected

ZERO_GATEWAYS_MESSAGE = 'На данный момент пополнения не принимаются'
MAX_ACTIVE_PRESETS_PER_SCOPE = 12
MIN_ORDER = 0
MAX_ORDER = 9999
MIN_AMOUNT_MINOR = 1
MAX_AMOUNT_MINOR = 1_000_000_000

SUPPORTED_GATEWAYS = ('platega', 'telegram_stars')
SUPPORTED_CURRENCIES = ('RUB', 'XTR')
GATEWAY_CURRENCIES = {
    'platega': 'RUB',
    'telegram_stars': 'XTR',
}
AVAILABILITY_STATES = (
    'ready',
    'disabled',
    'unconfigured',
    'unavailable',
    'deployment_prohibited',
)

_REV_RE = re.compile(r'^(0|[1-9][0-9]{0,17})$')

_DEFAULT_STATUS = {
    'TOPUPS_DISABLED': 403,
    'PRESET_STALE': 409,
    'CUSTOM_AMOUNT_DISABLED': 422,
    'AMOUNT_OUT_OF_RANGE': 422,
    'AMOUNT_SELECTOR_CONFLICT': 422,
    'CURRENCY_UNSUPPORTED': 422,
    'GATEWAY_UNAVAILABLE': 403,
    'PRESET_DUPLICATE': 409,
    'INVALID_LIMITS': 422,
    'LIVE_GATE_CLOSED': 403,
    'XTR_POLICY_UNAPPROVED': 403,
    'REVISION_CONFLICT': 409,
    'VALIDATION_ERROR': 422,
    'NOT_FOUND': 404,
    'FORBIDDEN': 403,
    'IDEMPOTENCY_CONFLICT': 409,
    'STALE_PREVIEW': 409,
}


class GatewayError(Rejected):
    def __init__(self, code, message=None, status=None):
        super().__init__(message or code)
        self.code = code
        self.message = message or code
        self.status = _DEFAULT_STATUS.get(code, 422) if status is None else status


def _json(value):
    return json.dumps(value, sort_keys=True, separators=(',', ':'), ensure_ascii=True, default=str)


def _decode(value):
    if value is None:
        return None
    return json.loads(value) if isinstance(value, str) else value


def _parse_uuid(value, *, code='VALIDATION_ERROR', status=422):
    try:
        parsed = UUID(str(value))
        return parsed
    except (ValueError, TypeError, AttributeError):
        raise GatewayError(code, 'Некорректный идентификатор.', status) from None


def _parse_revision(value, *, code='VALIDATION_ERROR'):
    if type(value) is int and 0 <= value < 2**63:
        return value
    if isinstance(value, str) and _REV_RE.fullmatch(value):
        parsed = int(value)
        if parsed < 2**63:
            return parsed
    raise GatewayError(code, 'Некорректная ревизия.', 422)


def _parse_reason(body, *, required=False, default='Admin update'):
    if 'reason' not in body or body['reason'] is None:
        if required:
            raise GatewayError('VALIDATION_ERROR', 'Укажите причину изменения.', 422)
        return default
    value = body['reason']
    if not isinstance(value, str) or not 1 <= len(value.strip()) <= 200 or '\x00' in value:
        raise GatewayError('VALIDATION_ERROR', 'Причина должна быть непустой строкой до 200 символов.', 422)
    return value.strip()


def _parse_bool(value, field_name):
    if type(value) is not bool:
        raise GatewayError('VALIDATION_ERROR', f'Поле {field_name} должно быть логическим.', 422)
    return value


def _parse_int(value, field_name, *, code='VALIDATION_ERROR'):
    if type(value) is not int:
        raise GatewayError(code, f'Поле {field_name} должно быть целым числом.', 422)
    return value


def _parse_display_name(value):
    if not isinstance(value, str) or not 1 <= len(value.strip()) <= 100 or '\x00' in value:
        raise GatewayError('VALIDATION_ERROR', 'Название шлюза должно быть непустой строкой до 100 символов.', 422)
    return value.strip()


def _parse_order(value):
    order = _parse_int(value, 'display_order')
    if not MIN_ORDER <= order <= MAX_ORDER:
        raise GatewayError(
            'VALIDATION_ERROR',
            f'Порядок отображения должен быть от {MIN_ORDER} до {MAX_ORDER}.',
            422,
        )
    return order


def _validate_limits(minimum_minor, maximum_minor):
    if type(minimum_minor) is not int or type(maximum_minor) is not int:
        raise GatewayError('INVALID_LIMITS', 'Лимиты суммы должны быть целыми числами в минимальных единицах.', 422)
    if minimum_minor < MIN_AMOUNT_MINOR or maximum_minor > MAX_AMOUNT_MINOR or maximum_minor < minimum_minor:
        raise GatewayError(
            'INVALID_LIMITS',
            f'Некорректные лимиты: требуется {MIN_AMOUNT_MINOR} <= minimum_minor <= maximum_minor <= {MAX_AMOUNT_MINOR}.',
            422,
        )
    return minimum_minor, maximum_minor


def _config_hash(gateway_id, display_name, enabled, currency, minimum_minor, maximum_minor, custom_enabled, display_order):
    payload = {
        'gateway_id': gateway_id,
        'display_name': display_name,
        'enabled': bool(enabled),
        'currency': currency,
        'minimum_minor': int(minimum_minor),
        'maximum_minor': int(maximum_minor),
        'custom_enabled': bool(custom_enabled),
        'display_order': int(display_order),
    }
    return hashlib.sha256(_json(payload).encode('utf-8')).hexdigest()


def _mask_identifier(value):
    if not value or not isinstance(value, str):
        return None
    clean = value.strip()
    if not clean:
        return None
    if len(clean) <= 8:
        return '***'
    return f'{clean[:4]}…{clean[-4:]}'


def _masked_credentials(cfg, gateway_id):
    if gateway_id == 'platega':
        merchant = getattr(cfg, 'platega_merchant', '') or ''
        secret = getattr(cfg, 'platega_secret', '') or ''
        return_url = getattr(cfg, 'platega_return', '') or ''
        failed_url = getattr(cfg, 'platega_failed', '') or ''
        return {
            'merchant_configured': bool(merchant),
            'merchant_masked': _mask_identifier(merchant),
            'secret_configured': bool(secret),
            'secret_ref': 'PLATEGA_SECRET',
            'secret_value': '[configured]' if secret else '[missing]',
            'return_url_configured': bool(return_url),
            'failed_url_configured': bool(failed_url),
            'payment_method': int(getattr(cfg, 'platega_method', 2)),
            'credentials_complete': bool(merchant and secret),
        }
    if gateway_id == 'telegram_stars':
        token = getattr(cfg, 'token', '') or ''
        return {
            'bot_token_configured': bool(token),
            'secret_ref': 'TELEGRAM_BOT_TOKEN',
            'secret_value': '[configured]' if token else '[missing]',
            'credentials_complete': bool(token),
        }
    return {'credentials_complete': False}


def _compute_credits_estimate(amount_minor, currency, rate):
    if currency != 'RUB' or rate is None:
        return None
    tokens = int(Fraction(amount_minor) * Fraction(rate['bot_amount']) / (100 * Fraction(rate['rubles'])))
    return tokens if 1 <= tokens <= 10**12 else None


async def _authority(conn, actor, *, lock=True):
    from .admin_authority import current_capabilities
    if await current_capabilities(conn, actor, lock=lock) is None:
        raise GatewayError('FORBIDDEN', 'Требуются права администратора.', 403)


async def _operation(conn, actor, operation_id, command):
    await _authority(conn, actor, lock=True)
    op = _parse_uuid(operation_id, code='VALIDATION_ERROR', status=422)
    digest = hashlib.sha256(_json(command).encode('utf-8')).hexdigest()
    await conn.execute('SELECT pg_advisory_xact_lock(hashtextextended($1, 119))', f'{actor}:{op}')
    old = await conn.fetchrow(
        'SELECT request_hash, result FROM r119_admin_operations WHERE actor_id=$1 AND operation_id=$2',
        actor, op,
    )
    if old:
        if old['request_hash'] != digest:
            raise GatewayError(
                'IDEMPOTENCY_CONFLICT',
                'Ключ идемпотентности уже использован для другой команды.',
                409,
            )
        return op, digest, _decode(old['result'])
    return op, digest, None


async def _receipt(conn, actor, op, digest, result):
    await conn.execute(
        'INSERT INTO r119_admin_operations(actor_id, operation_id, request_hash, result) VALUES($1,$2,$3,$4::jsonb)',
        actor, op, digest, _json(result),
    )
    return result


def evaluate_gateway_availability(cfg, gateway_row, *, halted=False):
    """Evaluate real deployment/payments availability and return masked credential metadata only.

    UI enabled=true NEVER bypasses deployment or live-payments gates.
    """
    gateway_id = gateway_row['gateway_id']
    ui_enabled = bool(gateway_row['enabled'])
    stored_cap = gateway_row['deployment_capability'] if 'deployment_capability' in gateway_row else None
    mode = getattr(cfg, 'mode', 'mock')
    payments_enabled = bool(getattr(cfg, 'payments_enabled', False))
    payment_backend = getattr(cfg, 'payment_backend', 'platega')
    topup_mode = getattr(cfg, 'topup_mode', 'off')
    creds = _masked_credentials(cfg, gateway_id)

    reason = 'ready'
    live_gate_open = False
    dep_cap = 'deployment_prohibited'

    if gateway_id == 'platega':
        platega_enabled = bool(getattr(cfg, 'platega_enabled', False))
        if mode in ('mock', 'catalogue') or not payments_enabled:
            dep_cap = 'deployment_prohibited'
            reason = 'payments_gate_closed'
        elif not creds['credentials_complete']:
            dep_cap = 'unconfigured'
            reason = 'credentials_missing'
        elif payment_backend != 'platega' or not platega_enabled or topup_mode != 'live':
            dep_cap = 'unavailable'
            reason = 'backend_or_mode_inactive'
        else:
            dep_cap = 'ready'
            live_gate_open = True
    elif gateway_id == 'telegram_stars':
        if stored_cap == 'deployment_prohibited' or mode in ('mock', 'catalogue') or not payments_enabled:
            dep_cap = 'deployment_prohibited'
            reason = 'deployment_prohibited'
        elif not creds['credentials_complete']:
            dep_cap = 'unconfigured'
            reason = 'credentials_missing'
        elif payment_backend != 'stars':
            dep_cap = 'unavailable'
            reason = 'backend_inactive'
        else:
            dep_cap = 'ready'
            live_gate_open = True
    else:
        dep_cap = 'unavailable'
        reason = 'unknown_gateway'

    if dep_cap != 'ready':
        availability = dep_cap
    elif halted:
        availability = 'unavailable'
        reason = 'intake_halted'
    elif not ui_enabled:
        availability = 'disabled'
        reason = 'disabled_by_admin'
    else:
        availability = 'ready'
        reason = 'ready'

    return {
        'gateway_id': gateway_id,
        'availability': availability,
        'deployment_capability': dep_cap,
        'ui_enabled': ui_enabled,
        'checkout_available': availability == 'ready',
        'live_gate_open': live_gate_open,
        'reason': reason,
        'credentials': creds,
    }


_GATEWAY_SELECT = """
    SELECT h.gateway_id, h.revision AS head_revision, h.published_id, h.draft_id, h.updated_at,
           v.id AS version_id, v.revision, v.state, v.display_name, v.enabled, v.currency,
           v.minimum_minor, v.maximum_minor, v.custom_enabled, v.display_order,
           v.deployment_capability, v.actor_id, v.reason, v.rollback_of, v.config_hash, v.created_at
    FROM r119_gateway_heads h
    JOIN payment_gateway_versions v ON v.id = h.published_id
"""


async def _is_halted(conn):
    val = await conn.fetchval('SELECT halted FROM settings WHERE id=1')
    return bool(val)


async def _fetch_gateway_row(conn, gateway_id, *, for_update=False):
    if not isinstance(gateway_id, str) or not gateway_id:
        raise GatewayError('NOT_FOUND', 'Платёжный шлюз не найден.', 404)
    if for_update:
        await conn.execute('SELECT pg_advisory_xact_lock(hashtextextended($1, 1191))', gateway_id)
        locked = await conn.fetchval(
            'SELECT gateway_id FROM r119_gateway_heads WHERE gateway_id=$1 FOR UPDATE',
            gateway_id,
        )
        if locked is None:
            raise GatewayError('NOT_FOUND', 'Платёжный шлюз не найден.', 404)
    row = await conn.fetchrow(_GATEWAY_SELECT + ' WHERE h.gateway_id=$1', gateway_id)
    if row is None:
        raise GatewayError('NOT_FOUND', 'Платёжный шлюз не найден.', 404)
    return row


def _gateway_admin_dto(row, eval_info, *, active_preset_count=0):
    return {
        'id': row['gateway_id'],
        'gateway_id': row['gateway_id'],
        'version_id': str(row['version_id']),
        'revision': str(row['head_revision']),
        'display_name': row['display_name'],
        'enabled': bool(row['enabled']),
        'currency': row['currency'],
        'minimum_minor': int(row['minimum_minor']),
        'maximum_minor': int(row['maximum_minor']),
        'custom_enabled': bool(row['custom_enabled']),
        'display_order': int(row['display_order']),
        'availability': eval_info['availability'],
        'deployment_capability': eval_info['deployment_capability'],
        'checkout_available': eval_info['checkout_available'],
        'live_gate_open': eval_info['live_gate_open'],
        'availability_reason': eval_info['reason'],
        'credentials': eval_info['credentials'],
        'active_preset_count': int(active_preset_count),
        'max_active_presets': MAX_ACTIVE_PRESETS_PER_SCOPE,
        'config_hash': row['config_hash'],
        'updated_at': row['updated_at'].isoformat(),
    }


def _preset_admin_dto(row, *, rate=None, referenced_by_orders=False):
    return {
        'id': str(row['id']),
        'gateway_id': row['gateway_id'],
        'currency': row['currency'],
        'amount_minor': int(row['amount']),
        'amount': int(row['amount']),
        'display_order': int(row['position']),
        'position': int(row['position']),
        'enabled': bool(row['enabled']),
        'archived': bool(row['archived']),
        'revision': str(row['revision']),
        'credits_estimate': _compute_credits_estimate(int(row['amount']), row['currency'], rate),
        'changed_by': str(row['changed_by']) if row['changed_by'] is not None else None,
        'changed_at': row['changed_at'].isoformat() if row['changed_at'] is not None else None,
        'referenced_by_orders': bool(referenced_by_orders),
    }


# ---------------------------------------------------------------------------
# Admin APIs
# ---------------------------------------------------------------------------

async def list_admin_gateways(conn, cfg, actor=None):
    if actor is not None:
        await _authority(conn, actor, lock=False)
    halted = await _is_halted(conn)
    rows = await conn.fetch(_GATEWAY_SELECT + ' ORDER BY v.display_order ASC, h.gateway_id ASC')
    counts = await conn.fetch(
        """SELECT gateway_id, count(*) AS cnt
           FROM topup_presets
           WHERE enabled AND NOT archived
           GROUP BY gateway_id"""
    )
    count_map = {r['gateway_id']: int(r['cnt']) for r in counts}
    items = []
    ready_count = 0
    for row in rows:
        info = evaluate_gateway_availability(cfg, row, halted=halted)
        if info['availability'] == 'ready':
            ready_count += 1
        items.append(_gateway_admin_dto(row, info, active_preset_count=count_map.get(row['gateway_id'], 0)))
    return {
        'items': items,
        'active_ready_count': ready_count,
        'zero_gateways_message': ZERO_GATEWAYS_MESSAGE if ready_count == 0 else None,
    }


async def get_admin_gateway(conn, cfg, gateway_id, actor=None):
    if actor is not None:
        await _authority(conn, actor, lock=False)
    halted = await _is_halted(conn)
    row = await _fetch_gateway_row(conn, gateway_id)
    info = evaluate_gateway_availability(cfg, row, halted=halted)
    rate = await conn.fetchrow('SELECT * FROM task_ruble_equivalent WHERE id=1')
    preset_rows = await conn.fetch(
        """SELECT p.*, EXISTS(SELECT 1 FROM topup_orders o WHERE o.preset_id = p.id) AS referenced
           FROM topup_presets p
           WHERE p.gateway_id=$1
           ORDER BY p.archived ASC, p.position ASC, p.id ASC""",
        gateway_id,
    )
    active_count = sum(1 for p in preset_rows if p['enabled'] and not p['archived'])
    version_rows = await conn.fetch(
        """SELECT id, revision, state, display_name, enabled, currency, minimum_minor, maximum_minor,
                  custom_enabled, display_order, deployment_capability, actor_id, reason, rollback_of,
                  config_hash, created_at
           FROM payment_gateway_versions
           WHERE gateway_id=$1
           ORDER BY revision DESC, created_at DESC
           LIMIT 20""",
        gateway_id,
    )
    audit_rows = await conn.fetch(
        """SELECT id, revision, version_id, preset_id, actor_id, action, reason, details, created_at
           FROM r119_gateway_audit
           WHERE gateway_id=$1
           ORDER BY created_at DESC, id DESC
           LIMIT 50""",
        gateway_id,
    )
    dto = _gateway_admin_dto(row, info, active_preset_count=active_count)
    dto['presets'] = [
        _preset_admin_dto(p, rate=rate, referenced_by_orders=p['referenced'])
        for p in preset_rows
    ]
    dto['versions'] = [{
        'id': str(v['id']),
        'revision': str(v['revision']),
        'state': v['state'],
        'display_name': v['display_name'],
        'enabled': bool(v['enabled']),
        'currency': v['currency'],
        'minimum_minor': int(v['minimum_minor']),
        'maximum_minor': int(v['maximum_minor']),
        'custom_enabled': bool(v['custom_enabled']),
        'display_order': int(v['display_order']),
        'deployment_capability': v['deployment_capability'],
        'actor_id': str(v['actor_id']) if v['actor_id'] is not None else None,
        'reason': v['reason'],
        'rollback_of': str(v['rollback_of']) if v['rollback_of'] is not None else None,
        'config_hash': v['config_hash'],
        'created_at': v['created_at'].isoformat(),
    } for v in version_rows]
    dto['audit'] = [{
        'id': str(a['id']),
        'revision': str(a['revision']),
        'version_id': str(a['version_id']) if a['version_id'] is not None else None,
        'preset_id': str(a['preset_id']) if a['preset_id'] is not None else None,
        'actor_id': str(a['actor_id']),
        'action': a['action'],
        'reason': a['reason'],
        'details': _decode(a['details']) or {},
        'created_at': a['created_at'].isoformat(),
    } for a in audit_rows]
    return dto


def _normalize_gateway_patch(current_row, body):
    gateway_id = current_row['gateway_id']
    if 'currency' in body and body['currency'] is not None:
        if body['currency'] != current_row['currency']:
            raise GatewayError(
                'CURRENCY_UNSUPPORTED',
                f"Валюта шлюза {gateway_id} фиксирована ({current_row['currency']}).",
                422,
            )
    display_name = (
        _parse_display_name(body['display_name'])
        if 'display_name' in body
        else current_row['display_name']
    )
    enabled = _parse_bool(body['enabled'], 'enabled') if 'enabled' in body else bool(current_row['enabled'])
    minimum_minor = (
        body['minimum_minor']
        if 'minimum_minor' in body
        else int(current_row['minimum_minor'])
    )
    maximum_minor = (
        body['maximum_minor']
        if 'maximum_minor' in body
        else int(current_row['maximum_minor'])
    )
    minimum_minor, maximum_minor = _validate_limits(minimum_minor, maximum_minor)
    custom_enabled = (
        _parse_bool(body['custom_enabled'], 'custom_enabled')
        if 'custom_enabled' in body
        else bool(current_row['custom_enabled'])
    )
    display_order = (
        _parse_order(body['display_order'])
        if 'display_order' in body
        else int(current_row['display_order'])
    )
    currency = current_row['currency']
    cfg_hash = _config_hash(
        gateway_id, display_name, enabled, currency,
        minimum_minor, maximum_minor, custom_enabled, display_order,
    )
    return {
        'gateway_id': gateway_id,
        'display_name': display_name,
        'enabled': enabled,
        'currency': currency,
        'minimum_minor': minimum_minor,
        'maximum_minor': maximum_minor,
        'custom_enabled': custom_enabled,
        'display_order': display_order,
        'deployment_capability': current_row['deployment_capability'],
        'config_hash': cfg_hash,
    }


def _gateway_diff(before_row, after_dict):
    fields = ('display_name', 'enabled', 'minimum_minor', 'maximum_minor', 'custom_enabled', 'display_order')
    changes = {}
    for key in fields:
        old_val = before_row[key]
        new_val = after_dict[key]
        if old_val != new_val:
            changes[key] = {'before': old_val, 'after': new_val}
    return changes


def _check_gateway_policy(cfg, gateway_id, proposed, avail):
    blocking = []
    if gateway_id == 'telegram_stars' and proposed['custom_enabled']:
        blocking.append('XTR_POLICY_UNAPPROVED')
    if proposed['enabled']:
        if not avail['live_gate_open']:
            blocking.append('LIVE_GATE_CLOSED')
        if gateway_id == 'telegram_stars' and avail['deployment_capability'] == 'deployment_prohibited':
            if 'XTR_POLICY_UNAPPROVED' not in blocking:
                blocking.append('XTR_POLICY_UNAPPROVED')
    return blocking


async def preview_gateway_update(conn, cfg, actor, gateway_id, body):
    await _authority(conn, actor, lock=True)
    expected = _parse_revision(body.get('expected_revision'))
    _parse_reason(body, required=False, default='Preview')
    row = await _fetch_gateway_row(conn, gateway_id)
    if row['head_revision'] != expected:
        raise GatewayError('REVISION_CONFLICT', 'Ревизия платёжного шлюза изменилась.', 409)
    proposed = _normalize_gateway_patch(row, body)
    halted = await _is_halted(conn)
    avail = evaluate_gateway_availability(cfg, proposed, halted=halted)
    blocking = _check_gateway_policy(cfg, gateway_id, proposed, avail)
    diff = _gateway_diff(row, proposed)
    affected = await conn.fetch(
        """SELECT id, amount, position, revision
           FROM topup_presets
           WHERE gateway_id=$1 AND enabled AND NOT archived
             AND (amount < $2 OR amount > $3)
           ORDER BY position ASC, id ASC""",
        gateway_id, proposed['minimum_minor'], proposed['maximum_minor'],
    )
    affected_list = [{
        'id': str(p['id']),
        'amount_minor': int(p['amount']),
        'display_order': int(p['position']),
        'revision': str(p['revision']),
    } for p in affected]
    before_view = {
        'display_name': row['display_name'],
        'enabled': bool(row['enabled']),
        'currency': row['currency'],
        'minimum_minor': int(row['minimum_minor']),
        'maximum_minor': int(row['maximum_minor']),
        'custom_enabled': bool(row['custom_enabled']),
        'display_order': int(row['display_order']),
    }
    after_view = {
        'display_name': proposed['display_name'],
        'enabled': proposed['enabled'],
        'currency': proposed['currency'],
        'minimum_minor': proposed['minimum_minor'],
        'maximum_minor': proposed['maximum_minor'],
        'custom_enabled': proposed['custom_enabled'],
        'display_order': proposed['display_order'],
    }
    preview_id = uuid4()
    fp = proposed['config_hash']
    preview_payload = {
        'before': before_view,
        'after': after_view,
        'diff': diff,
        'availability': avail,
        'affected_presets': affected_list,
        'can_apply': len(blocking) == 0,
        'blocking_reasons': blocking,
    }
    await conn.execute(
        """INSERT INTO r119_gateway_previews(id, gateway_id, head_revision, fingerprint, actor_id, result)
           VALUES($1,$2,$3,$4,$5,$6::jsonb)""",
        preview_id, gateway_id, expected, fp, actor, _json(preview_payload),
    )
    return {
        'preview_id': str(preview_id),
        'gateway_id': gateway_id,
        'revision': str(expected),
        'fingerprint': fp,
        'before': before_view,
        'after': after_view,
        'diff': diff,
        'availability': avail,
        'affected_presets': affected_list,
        'can_apply': len(blocking) == 0,
        'blocking_reasons': blocking,
    }


async def update_admin_gateway(conn, cfg, actor, gateway_id, body, operation_id=None):
    expected = _parse_revision(body.get('expected_revision'))
    reason = _parse_reason(body, required=False, default='Admin gateway update')
    preview_raw = body.get('preview_id')
    fp_raw = body.get('fingerprint')
    if operation_id is not None:
        op, digest, replay = await _operation(conn, actor, operation_id, {
            'action': 'gateway.update',
            'gateway_id': gateway_id,
            'expected_revision': expected,
            'body': {k: v for k, v in body.items() if k != 'reason'},
            'reason': reason,
        })
        if replay is not None:
            return replay
    else:
        await _authority(conn, actor, lock=True)
        op = digest = None

    row = await _fetch_gateway_row(conn, gateway_id, for_update=True)
    if row['head_revision'] != expected:
        raise GatewayError('REVISION_CONFLICT', 'Ревизия платёжного шлюза изменилась.', 409)

    proposed = _normalize_gateway_patch(row, body)
    halted = await _is_halted(conn)
    avail = evaluate_gateway_availability(cfg, proposed, halted=halted)

    if preview_raw is not None or fp_raw is not None:
        p_id = _parse_uuid(preview_raw, code='STALE_PREVIEW', status=409)
        valid_preview = await conn.fetchval(
            """SELECT EXISTS(
                   SELECT 1 FROM r119_gateway_previews
                   WHERE id=$1 AND gateway_id=$2 AND head_revision=$3
                     AND fingerprint=$4 AND actor_id=$5 AND expires_at > now()
               )""",
            p_id, gateway_id, expected, fp_raw, actor,
        )
        if not valid_preview or fp_raw != proposed['config_hash']:
            raise GatewayError('STALE_PREVIEW', 'Предпросмотр устарел. Выполните предпросмотр заново.', 409)

    if gateway_id == 'telegram_stars' and proposed['custom_enabled']:
        raise GatewayError(
            'XTR_POLICY_UNAPPROVED',
            'Произвольная сумма Telegram Stars (XTR) запрещена до утверждения политики владельцем.',
            403,
        )
    if proposed['enabled'] and not avail['live_gate_open']:
        raise GatewayError(
            'LIVE_GATE_CLOSED',
            'Включение платёжного шлюза запрещено: контур реальных платежей закрыт или не настроен.',
            403,
        )
    if proposed['enabled'] and gateway_id == 'telegram_stars' and avail['deployment_capability'] == 'deployment_prohibited':
        raise GatewayError(
            'XTR_POLICY_UNAPPROVED',
            'Активация Telegram Stars (XTR) заблокирована политикой.',
            403,
        )

    diff = _gateway_diff(row, proposed)
    new_rev = expected + 1
    new_ver_id = uuid4()
    stored_dep_cap = 'deployment_prohibited' if gateway_id == 'telegram_stars' and row['deployment_capability'] == 'deployment_prohibited' else avail['deployment_capability']

    await conn.execute(
        "UPDATE payment_gateway_versions SET state='superseded' WHERE id=$1 AND state='published'",
        row['version_id'],
    )
    await conn.execute(
        """INSERT INTO payment_gateway_versions(
               id, gateway_id, revision, state, display_name, enabled, currency,
               minimum_minor, maximum_minor, custom_enabled, display_order,
               deployment_capability, actor_id, reason, rollback_of, config_hash)
           VALUES($1,$2,$3,'published',$4,$5,$6,$7,$8,$9,$10,$11,$12,$13,NULL,$14)""",
        new_ver_id,
        gateway_id,
        new_rev,
        proposed['display_name'],
        proposed['enabled'],
        proposed['currency'],
        proposed['minimum_minor'],
        proposed['maximum_minor'],
        proposed['custom_enabled'],
        proposed['display_order'],
        stored_dep_cap,
        actor,
        reason,
        proposed['config_hash'],
    )
    await conn.execute(
        """UPDATE r119_gateway_heads
           SET revision=$2, published_id=$3, updated_at=now()
           WHERE gateway_id=$1""",
        gateway_id, new_rev, new_ver_id,
    )

    # One-way compatibility projection to topup_settings for Platega.
    if gateway_id == 'platega':
        await conn.execute(
            """UPDATE topup_settings
               SET custom_enabled=$1, minimum=$2, maximum=$3, revision=revision+1
               WHERE id=1""",
            proposed['custom_enabled'],
            proposed['minimum_minor'],
            proposed['maximum_minor'],
        )

    if row['enabled'] != proposed['enabled']:
        action = 'gateway.enabled' if proposed['enabled'] else 'gateway.disabled'
    else:
        action = 'gateway.updated'

    await conn.execute(
        """INSERT INTO r119_gateway_audit(
               id, gateway_id, revision, version_id, preset_id, actor_id, action, reason, details)
           VALUES($1,$2,$3,$4,NULL,$5,$6,$7,$8::jsonb)""",
        uuid4(), gateway_id, new_rev, new_ver_id, actor, action, reason, _json({'diff': diff}),
    )

    updated_row = await _fetch_gateway_row(conn, gateway_id)
    updated_avail = evaluate_gateway_availability(cfg, updated_row, halted=halted)
    active_count = await conn.fetchval(
        'SELECT count(*) FROM topup_presets WHERE gateway_id=$1 AND enabled AND NOT archived',
        gateway_id,
    )
    result = _gateway_admin_dto(updated_row, updated_avail, active_preset_count=active_count)
    if op is not None:
        return await _receipt(conn, actor, op, digest, result)
    return result


async def list_admin_presets(conn, cfg, *, gateway_id=None, include_archived=False, actor=None):
    if actor is not None:
        await _authority(conn, actor, lock=False)
    if gateway_id is not None:
        await _fetch_gateway_row(conn, gateway_id)
    rate = await conn.fetchrow('SELECT * FROM task_ruble_equivalent WHERE id=1')
    rows = await conn.fetch(
        """SELECT p.*, EXISTS(SELECT 1 FROM topup_orders o WHERE o.preset_id = p.id) AS referenced
           FROM topup_presets p
           WHERE ($1::text IS NULL OR p.gateway_id = $1)
             AND ($2::boolean OR NOT p.archived)
           ORDER BY p.gateway_id ASC, p.position ASC, p.id ASC""",
        gateway_id, bool(include_archived),
    )
    return {
        'items': [_preset_admin_dto(r, rate=rate, referenced_by_orders=r['referenced']) for r in rows],
        'max_active_per_scope': MAX_ACTIVE_PRESETS_PER_SCOPE,
    }


async def ensure_preset_version_snapshot(conn, row, *, actor=None, reason='Preserved pre-mutation preset revision snapshot'):
    """Persist the pre-mutation preset revision row immutably when absent."""
    row_actor = row['changed_by'] if 'changed_by' in row else None
    await conn.execute(
        """INSERT INTO r119_preset_versions(
               id, preset_id, gateway_id, revision, amount, currency,
               enabled, archived, position, actor_id, action, reason)
           VALUES($1,$2,$3,$4,$5,$6,$7,$8,$9,$10,'preset.baseline_snapshot',$11)
           ON CONFLICT (preset_id, revision) DO NOTHING""",
        uuid4(),
        row['id'],
        row['gateway_id'],
        row['revision'],
        row['amount'],
        row['currency'],
        row['enabled'],
        row['archived'],
        row['position'],
        actor if actor is not None else row_actor,
        reason,
    )


async def upsert_admin_preset(conn, cfg, actor, body, operation_id=None):
    reason = _parse_reason(body, required=False, default='Admin preset change')
    preset_id_raw = body.get('id') if body.get('id') is not None else body.get('preset_id')
    preset_id = _parse_uuid(preset_id_raw) if preset_id_raw is not None else None

    if operation_id is not None:
        op, digest, replay = await _operation(conn, actor, operation_id, {
            'action': 'preset.upsert',
            'preset_id': str(preset_id) if preset_id is not None else None,
            'body': {k: v for k, v in body.items() if k != 'reason'},
            'reason': reason,
        })
        if replay is not None:
            return replay
    else:
        await _authority(conn, actor, lock=True)
        op = digest = None

    existing = None
    if preset_id is not None:
        existing = await conn.fetchrow('SELECT * FROM topup_presets WHERE id=$1', preset_id)
        if existing is None:
            raise GatewayError('NOT_FOUND', 'Пресет пополнения не найден.', 404)
        gateway_id = existing['gateway_id']
        if 'gateway_id' in body and body['gateway_id'] is not None and body['gateway_id'] != gateway_id:
            raise GatewayError('VALIDATION_ERROR', 'Нельзя переносить пресет на другой шлюз.', 422)
    else:
        gateway_id = body.get('gateway_id', 'platega')
        if not isinstance(gateway_id, str) or not gateway_id:
            raise GatewayError('VALIDATION_ERROR', 'Некорректный идентификатор шлюза.', 422)

    gw_row = await _fetch_gateway_row(conn, gateway_id, for_update=True)

    if existing is not None:
        existing = await conn.fetchrow('SELECT * FROM topup_presets WHERE id=$1 FOR UPDATE', preset_id)
        if 'expected_revision' in body and body['expected_revision'] is not None:
            exp_rev = _parse_revision(body['expected_revision'])
            if existing['revision'] != exp_rev:
                raise GatewayError('REVISION_CONFLICT', 'Ревизия пресета изменилась.', 409)

    currency = body.get('currency', gw_row['currency'])
    if currency not in SUPPORTED_CURRENCIES or currency != gw_row['currency']:
        raise GatewayError(
            'CURRENCY_UNSUPPORTED',
            f"Шлюз {gateway_id} поддерживает только валюту {gw_row['currency']}.",
            422,
        )

    has_amount_minor = 'amount_minor' in body and body['amount_minor'] is not None
    has_minor_amount = 'minor_amount' in body and body['minor_amount'] is not None
    has_amount = 'amount' in body and body['amount'] is not None
    amt_candidates = [
        body[k] for k in ('amount_minor', 'minor_amount', 'amount')
        if k in body and body[k] is not None
    ]
    if len(set(amt_candidates)) > 1:
        raise GatewayError('VALIDATION_ERROR', 'Поля суммы пресета не совпадают.', 422)
    if has_amount_minor:
        amount_minor = _parse_int(body['amount_minor'], 'amount_minor')
    elif has_minor_amount:
        amount_minor = _parse_int(body['minor_amount'], 'minor_amount')
    elif has_amount:
        amount_minor = _parse_int(body['amount'], 'amount')
    elif existing is not None:
        amount_minor = int(existing['amount'])
    else:
        raise GatewayError('VALIDATION_ERROR', 'Требуется положительная сумма amount_minor.', 422)

    if not MIN_AMOUNT_MINOR <= amount_minor <= MAX_AMOUNT_MINOR:
        raise GatewayError('AMOUNT_OUT_OF_RANGE', 'Сумма пресета вне допустимых границ.', 422)

    has_display_order = 'display_order' in body and body['display_order'] is not None
    has_position = 'position' in body and body['position'] is not None
    has_order = 'order' in body and body['order'] is not None
    ord_candidates = [
        body[k] for k in ('display_order', 'position', 'order')
        if k in body and body[k] is not None
    ]
    if len(set(ord_candidates)) > 1:
        raise GatewayError('VALIDATION_ERROR', 'Поля порядка пресета не совпадают.', 422)
    if has_display_order:
        order = _parse_order(body['display_order'])
    elif has_position:
        order = _parse_order(body['position'])
    elif has_order:
        order = _parse_order(body['order'])
    elif existing is not None:
        order = int(existing['position'])
    else:
        order = 0

    delete_requested = _parse_bool(body['delete'], 'delete') if 'delete' in body and body['delete'] is not None else False
    archived_requested = _parse_bool(body['archived'], 'archived') if 'archived' in body and body['archived'] is not None else (
        bool(existing['archived']) if existing is not None else False
    )
    archived = True if delete_requested else archived_requested

    if archived:
        enabled = False
    elif 'enabled' in body and body['enabled'] is not None:
        enabled = _parse_bool(body['enabled'], 'enabled')
    elif 'active' in body and body['active'] is not None:
        enabled = _parse_bool(body['active'], 'active')
    elif existing is not None:
        enabled = bool(existing['enabled'])
    else:
        enabled = True

    will_be_active = enabled and not archived

    # XTR new active presets blocked pending owner policy.
    if (gateway_id == 'telegram_stars' or currency == 'XTR') and will_be_active:
        raise GatewayError(
            'XTR_POLICY_UNAPPROVED',
            'Создание и активация пресетов Telegram Stars (XTR) заблокированы до утверждения политики владельцем.',
            403,
        )

    # Active/non-archived preset amount must respect gateway min/max limits.
    if not archived and not (int(gw_row['minimum_minor']) <= amount_minor <= int(gw_row['maximum_minor'])):
        raise GatewayError(
            'AMOUNT_OUT_OF_RANGE',
            f"Сумма пресета должна находиться в пределах от {gw_row['minimum_minor']} до {gw_row['maximum_minor']}.",
            422,
        )

    if will_be_active:
        dup = await conn.fetchval(
            """SELECT id FROM topup_presets
               WHERE gateway_id=$1 AND currency=$2 AND amount=$3
                 AND enabled AND NOT archived
                 AND ($4::uuid IS NULL OR id <> $4)""",
            gateway_id, currency, amount_minor, preset_id,
        )
        if dup is not None:
            raise GatewayError(
                'PRESET_DUPLICATE',
                'Активный пресет с такой суммой уже существует для выбранного шлюза.',
                409,
            )
        active_cnt = await conn.fetchval(
            """SELECT count(*) FROM topup_presets
               WHERE gateway_id=$1 AND currency=$2
                 AND enabled AND NOT archived
                 AND ($3::uuid IS NULL OR id <> $3)""",
            gateway_id, currency, preset_id,
        )
        if active_cnt >= MAX_ACTIVE_PRESETS_PER_SCOPE:
            raise GatewayError(
                'VALIDATION_ERROR',
                f'Достигнут лимит активных пресетов ({MAX_ACTIVE_PRESETS_PER_SCOPE}) для шлюза.',
                422,
            )

    referenced = False
    if existing is None:
        new_id = uuid4()
        saved = await conn.fetchrow(
            """INSERT INTO topup_presets(
                   id, amount, enabled, position, gateway_id, currency, revision, archived, changed_by, changed_at)
               VALUES($1,$2,$3,$4,$5,$6,1,$7,$8,now())
               RETURNING *""",
            new_id, amount_minor, enabled, order, gateway_id, currency, archived, actor,
        )
        action = 'preset.archived' if archived else 'preset.created'
    else:
        referenced = bool(await conn.fetchval(
            'SELECT EXISTS(SELECT 1 FROM topup_orders WHERE preset_id=$1)',
            preset_id,
        ))
        # Preserve pre-mutation revision snapshot (e.g. legacy/initial rev=1) before bumping revision.
        await ensure_preset_version_snapshot(
            conn,
            existing,
            actor=actor,
            reason='Preserved pre-mutation preset revision snapshot',
        )
        # Always archive instead of hard delete to preserve topup_orders FK and immutable preset version history.
        saved = await conn.fetchrow(
            """UPDATE topup_presets
               SET amount=$2, enabled=$3, position=$4, archived=$5,
                   revision=revision+1, changed_by=$6, changed_at=now()
               WHERE id=$1
               RETURNING *""",
            preset_id, amount_minor, enabled, order, archived, actor,
        )
        action = 'preset.archived' if archived else 'preset.updated'

    await conn.execute(
        """INSERT INTO r119_preset_versions(
               id, preset_id, gateway_id, revision, amount, currency,
               enabled, archived, position, actor_id, action, reason)
           VALUES($1,$2,$3,$4,$5,$6,$7,$8,$9,$10,$11,$12)""",
        uuid4(),
        saved['id'],
        saved['gateway_id'],
        saved['revision'],
        saved['amount'],
        saved['currency'],
        saved['enabled'],
        saved['archived'],
        saved['position'],
        actor,
        action,
        reason,
    )
    await conn.execute(
        """INSERT INTO r119_gateway_audit(
               id, gateway_id, revision, version_id, preset_id, actor_id, action, reason, details)
           VALUES($1,$2,$3,$4,$5,$6,$7,$8,$9::jsonb)""",
        uuid4(),
        gateway_id,
        gw_row['head_revision'],
        gw_row['version_id'],
        saved['id'],
        actor,
        action,
        reason,
        _json({
            'preset_revision': int(saved['revision']),
            'amount_minor': int(saved['amount']),
            'currency': saved['currency'],
            'display_order': int(saved['position']),
            'enabled': bool(saved['enabled']),
            'archived': bool(saved['archived']),
            'referenced_by_orders': referenced,
        }),
    )

    rate = await conn.fetchrow('SELECT * FROM task_ruble_equivalent WHERE id=1')
    dto = _preset_admin_dto(saved, rate=rate, referenced_by_orders=referenced)
    if op is not None:
        return await _receipt(conn, actor, op, digest, dto)
    return dto


async def preview_topup_menu(conn, cfg, actor, body=None):
    """A68: Admin preview of the user top-up menu without creating any invoice, order, or external call."""
    await _authority(conn, actor, lock=False)
    body = body or {}
    target_gateway = body.get('gateway_id')
    if target_gateway is not None:
        await _fetch_gateway_row(conn, target_gateway)
    user_menu = await get_user_payment_gateways(conn, cfg)
    admin_overview = await list_admin_gateways(conn, cfg)
    gateways = user_menu['gateways']
    presets = user_menu['presets']
    if target_gateway is not None:
        gateways = [g for g in gateways if g['gateway_id'] == target_gateway]
        presets = [p for p in presets if p['gateway_id'] == target_gateway]
    message = ZERO_GATEWAYS_MESSAGE if not gateways else None
    return {
        'preview_only': True,
        'orders_created': 0,
        'external_calls': 0,
        'gateways': gateways,
        'presets': presets,
        'message': message,
        'all_gateways_status': [
            {
                'gateway_id': g['gateway_id'],
                'display_name': g['display_name'],
                'availability': g['availability'],
                'deployment_capability': g['deployment_capability'],
                'enabled': g['enabled'],
            }
            for g in admin_overview['items']
            if target_gateway is None or g['gateway_id'] == target_gateway
        ],
    }


# ---------------------------------------------------------------------------
# Shared User Authority (Mini App & Telegram Bot parity)
# ---------------------------------------------------------------------------

async def get_user_payment_gateways(conn, cfg):
    """Return ready payment gateways and active presets for user top-up UI.

    Returns ZERO_GATEWAYS_MESSAGE when 0 gateways are ready/available.
    Never exposes secrets or unapproved/unavailable gateways.
    """
    halted = await _is_halted(conn)
    rate = await conn.fetchrow('SELECT * FROM task_ruble_equivalent WHERE id=1')
    rows = await conn.fetch(_GATEWAY_SELECT + ' ORDER BY v.display_order ASC, h.gateway_id ASC')
    gateways = []
    all_presets = []
    for row in rows:
        info = evaluate_gateway_availability(cfg, row, halted=halted)
        if info['availability'] != 'ready':
            continue
        preset_rows = await conn.fetch(
            """SELECT id, gateway_id, currency, amount, position, revision
               FROM topup_presets
               WHERE gateway_id=$1 AND currency=$2 AND enabled AND NOT archived
                 AND amount BETWEEN $3 AND $4
               ORDER BY position ASC, id ASC
               LIMIT $5""",
            row['gateway_id'],
            row['currency'],
            int(row['minimum_minor']),
            int(row['maximum_minor']),
            MAX_ACTIVE_PRESETS_PER_SCOPE,
        )
        gw_presets = [{
            'id': str(p['id']),
            'gateway_id': p['gateway_id'],
            'currency': p['currency'],
            'amount_minor': int(p['amount']),
            'display_order': int(p['position']),
            'revision': str(p['revision']),
            'credits_estimate': _compute_credits_estimate(int(p['amount']), p['currency'], rate),
        } for p in preset_rows]
        gateways.append({
            'id': row['gateway_id'],
            'gateway_id': row['gateway_id'],
            'display_name': row['display_name'],
            'currency': row['currency'],
            'minimum_minor': int(row['minimum_minor']),
            'maximum_minor': int(row['maximum_minor']),
            'custom_enabled': bool(row['custom_enabled']),
            'display_order': int(row['display_order']),
            'config_revision': str(row['head_revision']),
            'version_id': str(row['version_id']),
            'presets': gw_presets,
        })
        all_presets.extend(gw_presets)
    return {
        'gateways': gateways,
        'presets': all_presets,
        'available': len(gateways) > 0,
        'message': ZERO_GATEWAYS_MESSAGE if not gateways else None,
    }


async def validate_topup_request(
    conn,
    cfg,
    *,
    gateway_id,
    preset_id=None,
    amount_minor=None,
    currency=None,
    expected_config_revision=None,
):
    """Single server-side top-up validation authority shared by Mini App and Telegram Bot.

    Enforces preset_id XOR amount_minor, ignores/rejects client credits/fx, and validates
    deployment gate, payments gate, gateway availability, currency, and preset/custom limits.
    Produces zero orders and zero external calls.
    """
    has_preset = preset_id is not None
    has_amount = amount_minor is not None
    if has_preset == has_amount:
        raise GatewayError(
            'AMOUNT_SELECTOR_CONFLICT',
            'Укажите либо preset_id, либо amount_minor (не оба одновременно).',
            422,
        )

    gw_row = await _fetch_gateway_row(conn, gateway_id)
    halted = await _is_halted(conn)
    avail = evaluate_gateway_availability(cfg, gw_row, halted=halted)

    if avail['availability'] != 'ready':
        if avail['availability'] in ('unconfigured', 'unavailable'):
            raise GatewayError(
                'GATEWAY_UNAVAILABLE',
                'Выбранный платёжный шлюз временно недоступен.',
                403,
            )
        all_rows = await conn.fetch(_GATEWAY_SELECT)
        any_ready = any(
            evaluate_gateway_availability(cfg, r, halted=halted)['availability'] == 'ready'
            for r in all_rows
        )
        if not any_ready:
            raise GatewayError('TOPUPS_DISABLED', ZERO_GATEWAYS_MESSAGE, 403)
        raise GatewayError('GATEWAY_UNAVAILABLE', 'Выбранный платёжный шлюз недоступен.', 403)

    if expected_config_revision is not None:
        expected_rev = _parse_revision(expected_config_revision)
        if gw_row['head_revision'] != expected_rev:
            raise GatewayError(
                'REVISION_CONFLICT',
                'Настройки платёжного шлюза обновились. Обновите экран пополнения.',
                409,
            )

    gw_currency = gw_row['currency']
    if currency is not None:
        if not isinstance(currency, str) or currency != gw_currency:
            raise GatewayError(
                'CURRENCY_UNSUPPORTED',
                f'Шлюз {gateway_id} не поддерживает валюту {currency}.',
                422,
            )

    if gw_currency == 'XTR':
        raise GatewayError(
            'XTR_POLICY_UNAPPROVED',
            'Пополнение через Telegram Stars (XTR) заблокировано политикой.',
            403,
        )

    min_minor = int(gw_row['minimum_minor'])
    max_minor = int(gw_row['maximum_minor'])

    if has_preset:
        pid = _parse_uuid(preset_id, code='VALIDATION_ERROR', status=422)
        preset = await conn.fetchrow('SELECT * FROM topup_presets WHERE id=$1', pid)
        if (
            preset is None
            or preset['gateway_id'] != gateway_id
            or preset['currency'] != gw_currency
            or not preset['enabled']
            or preset['archived']
        ):
            raise GatewayError('PRESET_STALE', 'Выбранный вариант пополнения устарел или отключён.', 409)
        resolved_minor = int(preset['amount'])
        if not (min_minor <= resolved_minor <= max_minor):
            raise GatewayError(
                'PRESET_STALE',
                'Выбранный вариант пополнения не соответствует текущим лимитам шлюза.',
                409,
            )
        selector_kind = 'preset'
        resolved_preset_id = preset['id']
        preset_revision = int(preset['revision'])
    else:
        if not gw_row['custom_enabled']:
            raise GatewayError(
                'CUSTOM_AMOUNT_DISABLED',
                'Произвольная сумма отключена для выбранного платёжного шлюза.',
                422,
            )
        if type(amount_minor) is not int:
            raise GatewayError(
                'VALIDATION_ERROR',
                'Сумма должна быть целым положительным числом в минимальных единицах.',
                422,
            )
        if not (min_minor <= amount_minor <= max_minor):
            raise GatewayError(
                'AMOUNT_OUT_OF_RANGE',
                f'Допустимая сумма от {min_minor} до {max_minor}.',
                422,
            )
        resolved_minor = amount_minor
        selector_kind = 'custom'
        resolved_preset_id = None
        preset_revision = None

    rate = await conn.fetchrow('SELECT * FROM task_ruble_equivalent WHERE id=1 FOR SHARE')
    if rate is None:
        raise GatewayError('GATEWAY_UNAVAILABLE', 'Стоимость токенов бота пока не настроена.', 403)
    credits = _compute_credits_estimate(resolved_minor, gw_currency, rate)
    if credits is None:
        raise GatewayError('AMOUNT_OUT_OF_RANGE', 'Для этой суммы нельзя рассчитать зачисление.', 422)

    return {
        'gateway_id': gateway_id,
        'gateway_version_id': gw_row['version_id'],
        'gateway_revision': int(gw_row['head_revision']),
        'currency': gw_currency,
        'amount_minor': resolved_minor,
        'minor_amount': resolved_minor,
        'credits': credits,
        'rate': {
            'bot_amount': str(rate['bot_amount']),
            'rubles': str(rate['rubles']),
        },
        'selector_kind': selector_kind,
        'preset_id': resolved_preset_id,
        'preset_revision': preset_revision,
    }
