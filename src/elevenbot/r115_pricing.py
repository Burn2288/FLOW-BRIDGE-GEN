"""R1-15 versioned pricing/tariff policies, exact Decimal/Fraction arithmetic, and quote read/cancel APIs."""
from datetime import datetime, timedelta, timezone
from decimal import Decimal, InvalidOperation, localcontext
from fractions import Fraction
import hashlib
import json
import math
import re
from uuid import UUID, uuid4

from .core import Rejected

UNKNOWN_PRICE_TEXT = 'Цена недоступна. Запуск закрыт.'
RETAIL_UNIT = 'darkflow_token'
ROUNDING_MODE = 'CEILING'
MAX_PERCENT_BPS = 100000
MAX_FIXED_UNITS = 1000000
MAX_RETAIL_UNITS = 1000000
QUOTE_TTL_MINUTES = 10
DEFAULT_COST_FRESHNESS_MINUTES = 15
MAX_DECIMAL_PLACES = 12

ALLOWED_BASES = ('request', 'utf16', 'image', 'second', 'started_minute', 'token')
ALLOWED_MARKUP_KINDS = ('percent', 'fixed')
ALLOWED_CATEGORIES = ('image', 'video', 'audio', 'music', 'chat')
_REV_RE = re.compile(r'^(0|[1-9][0-9]{0,17})$')
_INT_RE = re.compile(r'^[0-9]{1,38}$')


class PricingError(Rejected):
    def __init__(self, code, message=None, status=422):
        super().__init__(message or code)
        self.code = code
        self.message = message or code
        self.status = status


def _json(value):
    return json.dumps(value, sort_keys=True, separators=(',', ':'), ensure_ascii=True, default=str)


def _decode(value):
    if value is None:
        return None
    return json.loads(value) if isinstance(value, str) else value


def _fmt_dec(value: Decimal) -> str:
    text = format(value, 'f')
    if '.' in text:
        text = text.rstrip('0').rstrip('.')
    return text or '0'


def _parse_uuid(value, *, code='VALIDATION_ERROR', status=422):
    try:
        return UUID(str(value))
    except (ValueError, TypeError, AttributeError):
        raise PricingError(code, 'Некорректный идентификатор.', status) from None


def _parse_revision(value):
    if type(value) is int and 0 <= value < 2**63:
        return value
    if isinstance(value, str) and _REV_RE.fullmatch(value):
        parsed = int(value)
        if parsed < 2**63:
            return parsed
    raise PricingError('VALIDATION_ERROR', 'Некорректная ревизия.', 422)


def _parse_reason(body, *, required=True, default=''):
    value = body.get('reason')
    if value is None:
        if not required:
            return default
        raise PricingError('VALIDATION_ERROR', 'Укажите причину изменения.', 422)
    if not isinstance(value, str) or not 1 <= len(value.strip()) <= 200 or '\x00' in value:
        raise PricingError('VALIDATION_ERROR', 'Причина должна быть непустой строкой до 200 символов.', 422)
    return value.strip()


def _parse_text(value, field_name, *, required=True, max_len=64, default=''):
    if value is None:
        if not required:
            return default
        raise PricingError('VALIDATION_ERROR', f'Поле {field_name} обязательно.', 422)
    if not isinstance(value, str) or any(ord(c) < 32 for c in value):
        raise PricingError('VALIDATION_ERROR', f'Некорректное значение поля {field_name}.', 422)
    stripped = value.strip()
    if required and not stripped:
        raise PricingError('VALIDATION_ERROR', f'Поле {field_name} не может быть пустым.', 422)
    if len(stripped) > max_len:
        raise PricingError('VALIDATION_ERROR', f'Поле {field_name} превышает допустимую длину.', 422)
    return stripped


def _parse_ts(value, field_name):
    if value is None:
        return None
    if isinstance(value, datetime):
        dt = value
    elif isinstance(value, str) and value.strip():
        try:
            raw = value.strip()
            if raw.endswith('Z'):
                raw = raw[:-1] + '+00:00'
            dt = datetime.fromisoformat(raw)
        except ValueError:
            raise PricingError('VALIDATION_ERROR', f'Некорректная дата ISO 8601 в поле {field_name}.', 422) from None
    else:
        raise PricingError('VALIDATION_ERROR', f'Некорректная дата в поле {field_name}.', 422)
    if dt.tzinfo is None:
        raise PricingError('VALIDATION_ERROR', f'Поле {field_name} должно содержать часовой пояс.', 422)
    return dt


def _parse_decimal_amount(value, *, allow_none=False):
    if value is None:
        if allow_none:
            return None
        raise PricingError('COST_UNKNOWN', UNKNOWN_PRICE_TEXT, 422)
    if isinstance(value, (bool, float)):
        raise PricingError('VALIDATION_ERROR', 'Денежные значения должны передаваться точно (Decimal/int/str), без float/bool.', 422)
    if isinstance(value, Decimal):
        dec = value
    elif isinstance(value, int):
        dec = Decimal(value)
    elif isinstance(value, str):
        raw = value.strip()
        if not raw or '_' in raw:
            raise PricingError('VALIDATION_ERROR', 'Некорректное десятичное число.', 422)
        try:
            dec = Decimal(raw)
        except InvalidOperation:
            raise PricingError('VALIDATION_ERROR', 'Некорректное десятичное число.', 422) from None
    else:
        raise PricingError('VALIDATION_ERROR', 'Некорректный тип денежного значения.', 422)
    if not dec.is_finite():
        raise PricingError('VALIDATION_ERROR', 'Недопустимое значение NaN/Infinity.', 422)
    if dec < 0:
        raise PricingError('VALIDATION_ERROR', 'Стоимость не может быть отрицательной.', 422)
    exp = dec.as_tuple().exponent
    if isinstance(exp, int) and exp < -MAX_DECIMAL_PLACES:
        raise PricingError('VALIDATION_ERROR', f'Максимум {MAX_DECIMAL_PLACES} знаков после запятой.', 422)
    if dec >= Decimal('1e26'):
        raise PricingError('VALIDATION_ERROR', 'Стоимость превышает допустимый диапазон.', 422)
    return dec


def _parse_pos_int(value, field_name):
    if value is None:
        raise PricingError('FX_MISSING', UNKNOWN_PRICE_TEXT, 422)
    if isinstance(value, (bool, float)):
        raise PricingError('VALIDATION_ERROR', f'Поле {field_name} должно быть целым положительным числом.', 422)
    if isinstance(value, int):
        num = value
    elif isinstance(value, Decimal):
        if not value.is_finite() or value != value.to_integral_value():
            raise PricingError('VALIDATION_ERROR', f'Поле {field_name} должно быть целым числом.', 422)
        num = int(value)
    elif isinstance(value, str):
        raw = value.strip()
        if not _INT_RE.fullmatch(raw):
            raise PricingError('VALIDATION_ERROR', f'Поле {field_name} должно быть целым положительным числом.', 422)
        num = int(raw)
    else:
        raise PricingError('VALIDATION_ERROR', f'Некорректный тип поля {field_name}.', 422)
    if num <= 0 or num >= 10**38:
        raise PricingError('VALIDATION_ERROR', f'Поле {field_name} должно быть строго больше нуля.', 422)
    return num


def _parse_nonneg_int(value, field_name, max_val):
    if isinstance(value, (bool, float)):
        raise PricingError('VALIDATION_ERROR', f'Поле {field_name} должно быть целым числом.', 422)
    if isinstance(value, int):
        num = value
    elif isinstance(value, str) and re.fullmatch(r'[0-9]{1,9}', value.strip()):
        num = int(value.strip())
    else:
        raise PricingError('VALIDATION_ERROR', f'Поле {field_name} должно быть целым числом.', 422)
    if not 0 <= num <= max_val:
        raise PricingError('VALIDATION_ERROR', f'Поле {field_name} должно быть в диапазоне 0..{max_val}.', 422)
    return num


def calculate_retail(
    *,
    provider_amount,
    source_unit,
    source_currency,
    conversion_num,
    conversion_den,
    markup_kind,
    markup_bps=None,
    markup_fixed=None,
    free_route_approved=False,
    fx_source=None,
    fx_expires_at=None,
    cost_observed_at=None,
    cost_valid_until=None,
    now=None,
    expected_source_unit=None,
    expected_source_currency=None,
) -> dict:
    """Exact Decimal + Fraction retail calculation with zero intermediate rounding and single final ceiling."""
    if type(free_route_approved) is not bool:
        raise PricingError('VALIDATION_ERROR', 'Поле free_route_approved должно быть логическим.', 422)
    now_dt = datetime.now(timezone.utc) if now is None else _parse_ts(now, 'now')
    src_unit = _parse_text(source_unit, 'source_unit', required=True, max_len=64)
    src_currency = _parse_text(source_currency, 'source_currency', required=True, max_len=32)

    if expected_source_unit is not None:
        exp_unit = _parse_text(expected_source_unit, 'expected_source_unit', required=True, max_len=64)
        if src_unit != exp_unit:
            raise PricingError('UNIT_MISMATCH', UNKNOWN_PRICE_TEXT, 422)
    if expected_source_currency is not None:
        exp_currency = _parse_text(expected_source_currency, 'expected_source_currency', required=True, max_len=32)
        if src_currency != exp_currency:
            raise PricingError('UNIT_MISMATCH', UNKNOWN_PRICE_TEXT, 422)

    amount_dec = _parse_decimal_amount(provider_amount, allow_none=False)
    conv_num = _parse_pos_int(conversion_num, 'conversion_num')
    conv_den = _parse_pos_int(conversion_den, 'conversion_den')

    if markup_kind not in ALLOWED_MARKUP_KINDS:
        raise PricingError('VALIDATION_ERROR', 'Недопустимый тип наценки (percent или fixed).', 422)
    if markup_kind == 'percent':
        if markup_fixed is not None or markup_bps is None:
            raise PricingError('VALIDATION_ERROR', 'Для percent требуется markup_bps и запрещён markup_fixed.', 422)
        bps = _parse_nonneg_int(markup_bps, 'markup_bps', MAX_PERCENT_BPS)
        fixed = None
    else:
        if markup_bps is not None or markup_fixed is None:
            raise PricingError('VALIDATION_ERROR', 'Для fixed требуется markup_fixed и запрещён markup_bps.', 422)
        fixed = _parse_nonneg_int(markup_fixed, 'markup_fixed', MAX_FIXED_UNITS)
        bps = None

    fx_exp = _parse_ts(fx_expires_at, 'fx_expires_at')
    obs_at = _parse_ts(cost_observed_at, 'cost_observed_at')
    valid_until = _parse_ts(cost_valid_until, 'cost_valid_until')

    if src_unit == RETAIL_UNIT or src_currency == RETAIL_UNIT:
        if src_unit != RETAIL_UNIT or src_currency != RETAIL_UNIT:
            raise PricingError('UNIT_MISMATCH', UNKNOWN_PRICE_TEXT, 422)
        if conv_num != conv_den:
            raise PricingError('VALIDATION_ERROR', 'Для darkflow_token требуется точный коэффициент конверсии 1:1.', 422)
        if fx_exp is not None and fx_exp <= now_dt:
            raise PricingError('RATE_STALE', UNKNOWN_PRICE_TEXT, 422)
    else:
        if not isinstance(fx_source, str) or not fx_source.strip() or fx_exp is None:
            raise PricingError('FX_MISSING', UNKNOWN_PRICE_TEXT, 422)
        if fx_exp <= now_dt:
            raise PricingError('RATE_STALE', UNKNOWN_PRICE_TEXT, 422)

    if valid_until is None and obs_at is None:
        raise PricingError('RATE_STALE', UNKNOWN_PRICE_TEXT, 422)
    if valid_until is not None and obs_at is not None and valid_until < obs_at:
        raise PricingError('VALIDATION_ERROR', 'Срок действия стоимости не может предшествовать времени наблюдения.', 422)
    if valid_until is not None:
        if valid_until <= now_dt:
            raise PricingError('RATE_STALE', UNKNOWN_PRICE_TEXT, 422)
    elif (now_dt - obs_at) > timedelta(minutes=DEFAULT_COST_FRESHNESS_MINUTES):
        raise PricingError('RATE_STALE', UNKNOWN_PRICE_TEXT, 422)

    amount_frac = Fraction(amount_dec)
    conv_frac = Fraction(conv_num, conv_den)
    base_exact = amount_frac * conv_frac
    if markup_kind == 'percent':
        markup_exact = base_exact * Fraction(bps, 10000)
    else:
        markup_exact = Fraction(fixed, 1)
    total_exact = base_exact + markup_exact
    retail_units = math.ceil(total_exact)

    if retail_units > MAX_RETAIL_UNITS:
        raise PricingError('PRICE_OVERFLOW', 'Итоговая розничная цена превышает допустимый предел.', 422)
    if retail_units == 0 and not free_route_approved:
        raise PricingError('ZERO_RETAIL_FORBIDDEN', 'Нулевая цена запрещена без одобрения бесплатного маршрута.', 422)

    with localcontext() as ctx:
        ctx.prec = 48
        base_dec = Decimal(base_exact.numerator) / Decimal(base_exact.denominator)
        markup_dec = Decimal(markup_exact.numerator) / Decimal(markup_exact.denominator)
        total_dec = Decimal(total_exact.numerator) / Decimal(total_exact.denominator)

    return {
        'retail_units': retail_units,
        'total': str(retail_units),
        'unit': RETAIL_UNIT,
        'retail_unit': RETAIL_UNIT,
        'rounding': ROUNDING_MODE,
        'provider_amount': _fmt_dec(amount_dec),
        'source_cost': _fmt_dec(amount_dec),
        'source_unit': src_unit,
        'source_currency': src_currency,
        'conversion_num': str(conv_num),
        'conversion_den': str(conv_den),
        'base_exact': f'{base_exact.numerator}/{base_exact.denominator}',
        'base': _fmt_dec(base_dec),
        'markup_kind': markup_kind,
        'markup_bps': bps,
        'markup_fixed': fixed,
        'markup_exact': f'{markup_exact.numerator}/{markup_exact.denominator}',
        'markup': _fmt_dec(markup_dec),
        'pre_ceil_exact': f'{total_exact.numerator}/{total_exact.denominator}',
        'pre_ceil': _fmt_dec(total_dec),
        'free_route_approved': free_route_approved,
    }


def compute_input_hash(request) -> str:
    if isinstance(request, dict):
        payload = {
            'provider': request.get('provider'),
            'model': request.get('model') or request.get('model_id'),
            'operation': request.get('operation'),
            'prompt': request.get('prompt', ''),
            'params': request.get('params') or {},
            'history': request.get('history') or [],
        }
    else:
        payload = {
            'provider': getattr(request, 'provider', None),
            'model': getattr(request, 'model', None),
            'operation': getattr(request, 'operation', None),
            'prompt': getattr(request, 'prompt', ''),
            'params': getattr(request, 'params', None) or {},
            'history': getattr(request, 'history', None) or [],
        }
    return hashlib.sha256(_json(payload).encode('utf-8')).hexdigest()


def _tariff_config_hash(fields: dict) -> str:
    canonical = {
        'source_cost': _fmt_dec(fields['source_cost']) if fields['source_cost'] is not None else None,
        'source_currency': fields['source_currency'],
        'source_unit': fields['source_unit'],
        'basis': fields['basis'],
        'conversion_num': str(fields['conversion_num']),
        'conversion_den': str(fields['conversion_den']),
        'conversion_revision': fields['conversion_revision'],
        'fx_source': fields['fx_source'],
        'fx_expires_at': fields['fx_expires_at'].isoformat() if fields['fx_expires_at'] is not None else None,
        'cost_observed_at': fields['cost_observed_at'].isoformat() if fields['cost_observed_at'] is not None else None,
        'cost_valid_until': fields['cost_valid_until'].isoformat() if fields['cost_valid_until'] is not None else None,
        'markup_kind': fields['markup_kind'],
        'markup_bps': fields['markup_bps'],
        'markup_fixed': fields['markup_fixed'],
        'retail_unit': RETAIL_UNIT,
        'rounding': ROUNDING_MODE,
        'free_route_approved': bool(fields['free_route_approved']),
    }
    return hashlib.sha256(_json(canonical).encode('utf-8')).hexdigest()


def _parse_tariff_payload(body: dict) -> dict:
    source_cost = _parse_decimal_amount(body.get('source_cost'), allow_none=True)
    source_currency = _parse_text(body.get('source_currency'), 'source_currency', required=True, max_len=32)
    source_unit = _parse_text(body.get('source_unit'), 'source_unit', required=True, max_len=64)
    basis = body.get('basis', 'request')
    if basis not in ALLOWED_BASES:
        raise PricingError('VALIDATION_ERROR', 'Недопустимое основание тарифа (basis).', 422)
    conversion_num = _parse_pos_int(body.get('conversion_num'), 'conversion_num')
    conversion_den = _parse_pos_int(body.get('conversion_den'), 'conversion_den')
    conversion_revision = _parse_text(body.get('conversion_revision'), 'conversion_revision', required=True, max_len=128)
    fx_source = _parse_text(body.get('fx_source'), 'fx_source', required=False, max_len=128, default='')
    fx_expires_at = _parse_ts(body.get('fx_expires_at'), 'fx_expires_at')
    cost_observed_at = _parse_ts(body.get('cost_observed_at'), 'cost_observed_at')
    cost_valid_until = _parse_ts(body.get('cost_valid_until'), 'cost_valid_until')

    markup_kind = body.get('markup_kind')
    if markup_kind not in ALLOWED_MARKUP_KINDS:
        raise PricingError('VALIDATION_ERROR', 'Недопустимый тип наценки (percent или fixed).', 422)
    markup_bps = body.get('markup_bps')
    markup_fixed = body.get('markup_fixed')
    if markup_kind == 'percent':
        if markup_fixed is not None or markup_bps is None:
            raise PricingError('VALIDATION_ERROR', 'Для percent требуется markup_bps и запрещён markup_fixed.', 422)
        markup_bps = _parse_nonneg_int(markup_bps, 'markup_bps', MAX_PERCENT_BPS)
    else:
        if markup_bps is not None or markup_fixed is None:
            raise PricingError('VALIDATION_ERROR', 'Для fixed требуется markup_fixed и запрещён markup_bps.', 422)
        markup_fixed = _parse_nonneg_int(markup_fixed, 'markup_fixed', MAX_FIXED_UNITS)

    free_route_approved = body.get('free_route_approved', False)
    if type(free_route_approved) is not bool:
        raise PricingError('VALIDATION_ERROR', 'Поле free_route_approved должно быть логическим.', 422)

    fields = {
        'source_cost': source_cost,
        'source_currency': source_currency,
        'source_unit': source_unit,
        'basis': basis,
        'conversion_num': conversion_num,
        'conversion_den': conversion_den,
        'conversion_revision': conversion_revision,
        'fx_source': fx_source,
        'fx_expires_at': fx_expires_at,
        'cost_observed_at': cost_observed_at,
        'cost_valid_until': cost_valid_until,
        'markup_kind': markup_kind,
        'markup_bps': markup_bps,
        'markup_fixed': markup_fixed,
        'free_route_approved': free_route_approved,
    }
    fields['config_hash'] = _tariff_config_hash(fields)
    return fields


def _evaluate_version_calc(row, *, now=None):
    if row is None:
        return False, None, 'COST_UNKNOWN', UNKNOWN_PRICE_TEXT
    try:
        calc = calculate_retail(
            provider_amount=row['source_cost'],
            source_unit=row['source_unit'],
            source_currency=row['source_currency'],
            conversion_num=row['conversion_num'],
            conversion_den=row['conversion_den'],
            markup_kind=row['markup_kind'],
            markup_bps=row['markup_bps'],
            markup_fixed=row['markup_fixed'],
            free_route_approved=bool(row['free_route_approved']),
            fx_source=row['fx_source'],
            fx_expires_at=row['fx_expires_at'],
            cost_observed_at=row['cost_observed_at'],
            cost_valid_until=row['cost_valid_until'],
            now=now,
        )
        return True, calc, None, None
    except PricingError as err:
        return False, None, err.code, UNKNOWN_PRICE_TEXT if err.code in ('COST_UNKNOWN', 'FX_MISSING', 'RATE_STALE') else err.message


def _version_dto(row, *, now=None):
    if row is None:
        return None
    available, calc, err_code, unavail_msg = _evaluate_version_calc(row, now=now)
    return {
        'id': str(row['id']),
        'version_id': str(row['id']),
        'binding_id': str(row['binding_id']),
        'revision': str(row['revision']),
        'state': row['state'],
        'source_cost': _fmt_dec(row['source_cost']) if row['source_cost'] is not None else None,
        'source_currency': row['source_currency'],
        'source_unit': row['source_unit'],
        'basis': row['basis'],
        'conversion_num': str(int(row['conversion_num'])),
        'conversion_den': str(int(row['conversion_den'])),
        'conversion_revision': row['conversion_revision'],
        'fx_source': row['fx_source'],
        'fx_expires_at': row['fx_expires_at'].isoformat() if row['fx_expires_at'] is not None else None,
        'cost_observed_at': row['cost_observed_at'].isoformat() if row['cost_observed_at'] is not None else None,
        'cost_valid_until': row['cost_valid_until'].isoformat() if row['cost_valid_until'] is not None else None,
        'markup_kind': row['markup_kind'],
        'markup_bps': row['markup_bps'],
        'markup_fixed': row['markup_fixed'],
        'retail_unit': row['retail_unit'],
        'rounding': row['rounding'],
        'free_route_approved': bool(row['free_route_approved']),
        'actor_id': str(row['actor_id']),
        'reason': row['reason'],
        'rollback_of': str(row['rollback_of']) if row['rollback_of'] is not None else None,
        'config_hash': row['config_hash'],
        'created_at': row['created_at'].isoformat(),
        'price_available': available,
        'retail_units': calc['retail_units'] if calc is not None else None,
        'total': calc['total'] if calc is not None else None,
        'calculation': calc,
        'price_error_code': err_code,
        'unavailable_reason': unavail_msg,
    }


async def _authority(conn, actor, *, lock=True):
    from .admin_authority import current_capabilities
    if await current_capabilities(conn, actor, lock=lock) is None:
        raise PricingError('FORBIDDEN', 'Требуются права администратора.', 403)


async def _operation(conn, actor, operation_id, command):
    await _authority(conn, actor, lock=True)
    op = _parse_uuid(operation_id, code='VALIDATION_ERROR', status=422)
    digest = hashlib.sha256(_json(command).encode('utf-8')).hexdigest()
    await conn.execute('SELECT pg_advisory_xact_lock(hashtextextended($1, 115))', f'{actor}:{op}')
    old = await conn.fetchrow(
        'SELECT request_hash, result FROM r115_admin_operations WHERE actor_id=$1 AND operation_id=$2',
        actor, op,
    )
    if old:
        if old['request_hash'] != digest:
            raise PricingError('REVISION_CONFLICT', 'Ключ идемпотентности уже использован для другой команды.', 409)
        return op, digest, _decode(old['result'])
    return op, digest, None


async def _receipt(conn, actor, op, digest, result):
    await conn.execute(
        'INSERT INTO r115_admin_operations(actor_id, operation_id, request_hash, result) VALUES($1,$2,$3,$4::jsonb)',
        actor, op, digest, _json(result),
    )
    return result


async def _fetch_binding(conn, binding_id, *, for_update=False):
    bid = _parse_uuid(binding_id)
    if for_update:
        await conn.execute('SELECT pg_advisory_xact_lock(hashtextextended($1, 1151))', str(bid))
        row = await conn.fetchrow(
            'SELECT binding_id, provider, model_id, operation, category, title, visibility '
            'FROM approved_models WHERE binding_id=$1 FOR UPDATE',
            bid,
        )
    else:
        row = await conn.fetchrow(
            'SELECT binding_id, provider, model_id, operation, category, title, visibility '
            'FROM approved_models WHERE binding_id=$1',
            bid,
        )
    if row is None:
        raise PricingError('NOT_FOUND', 'Привязка модели не найдена.', 404)
    return row


async def _ensure_head(conn, bid, *, for_update=False):
    if for_update:
        await conn.execute(
            'INSERT INTO r115_tariff_heads(binding_id, revision) VALUES($1, 0) ON CONFLICT(binding_id) DO NOTHING',
            bid,
        )
        return await conn.fetchrow('SELECT * FROM r115_tariff_heads WHERE binding_id=$1 FOR UPDATE', bid)
    return await conn.fetchrow('SELECT * FROM r115_tariff_heads WHERE binding_id=$1', bid)


async def _sync_compat_rule(conn, binding, version_row):
    """Project published R1-15 markup into compatible legacy task_price_rules/task_markup_modes."""
    if version_row['markup_kind'] == 'percent':
        amount = Decimal(version_row['markup_bps']) / Decimal(100)
    else:
        amount = Decimal(version_row['markup_fixed'])
    await conn.execute(
        """INSERT INTO task_price_rules(provider, model_id, kind, amount)
           VALUES($1, $2, $3, $4)
           ON CONFLICT(provider, model_id) DO UPDATE
           SET kind=excluded.kind, amount=excluded.amount, revision=nextval('task_price_rule_revision')""",
        binding['provider'], binding['model_id'], version_row['markup_kind'], amount,
    )
    await conn.execute(
        """INSERT INTO task_markup_modes(provider, model_id, mode)
           VALUES($1, $2, 'manual')
           ON CONFLICT(provider, model_id) DO UPDATE SET mode='manual'""",
        binding['provider'], binding['model_id'],
    )


def _assemble_tariff_dto(binding, head, pub_row, draft_row):
    pub_dto = _version_dto(pub_row)
    draft_dto = _version_dto(draft_row)
    if pub_dto is not None:
        price_available = pub_dto['price_available']
        retail_units = pub_dto['retail_units']
        err_code = pub_dto['price_error_code']
        unavail_reason = pub_dto['unavailable_reason']
    else:
        price_available = False
        retail_units = None
        err_code = 'COST_UNKNOWN'
        unavail_reason = UNKNOWN_PRICE_TEXT
    revision = str(head['revision']) if head is not None else '0'
    status = 'published' if pub_row is not None else ('draft' if draft_row is not None else 'unconfigured')
    return {
        'id': str(binding['binding_id']),
        'binding_id': str(binding['binding_id']),
        'provider': binding['provider'],
        'model_id': binding['model_id'],
        'operation': binding['operation'],
        'category': binding['category'],
        'title': binding['title'],
        'display_name': binding['title'],
        'visibility': binding['visibility'],
        'revision': revision,
        'status': status,
        'published_id': str(head['published_id']) if head and head['published_id'] is not None else None,
        'published_version': str(head['published_id']) if head and head['published_id'] is not None else None,
        'draft_id': str(head['draft_id']) if head and head['draft_id'] is not None else None,
        'draft_version': str(head['draft_id']) if head and head['draft_id'] is not None else None,
        'published': pub_dto,
        'draft': draft_dto,
        'price_available': price_available,
        'retail_units': retail_units,
        'retail_unit': RETAIL_UNIT,
        'rounding': ROUNDING_MODE,
        'price_error_code': err_code,
        'unavailable_reason': unavail_reason,
        'unknown_price_text': UNKNOWN_PRICE_TEXT,
        'updated_at': head['updated_at'].isoformat() if head is not None else None,
    }


async def list_tariffs(conn, *, category=None, cursor=None, limit=20):
    if type(limit) is not int or not 1 <= limit <= 50:
        raise PricingError('VALIDATION_ERROR', 'Размер страницы должен быть от 1 до 50.', 422)
    if category is not None and category not in ALLOWED_CATEGORIES:
        raise PricingError('VALIDATION_ERROR', 'Недопустимая категория.', 422)
    cur_bid = _parse_uuid(cursor) if cursor is not None else None
    rows = await conn.fetch(
        """SELECT m.binding_id, m.provider, m.model_id, m.operation, m.category, m.title, m.visibility
           FROM approved_models m
           WHERE ($1::text IS NULL OR m.category=$1)
             AND ($2::uuid IS NULL OR m.binding_id > $2)
           ORDER BY m.binding_id ASC
           LIMIT $3""",
        category, cur_bid, limit + 1,
    )
    items = []
    for binding in rows[:limit]:
        bid = binding['binding_id']
        head = await conn.fetchrow('SELECT * FROM r115_tariff_heads WHERE binding_id=$1', bid)
        pub_row = await conn.fetchrow('SELECT * FROM pricing_policy_versions WHERE id=$1', head['published_id']) if head and head['published_id'] else None
        draft_row = await conn.fetchrow('SELECT * FROM pricing_policy_versions WHERE id=$1', head['draft_id']) if head and head['draft_id'] else None
        items.append(_assemble_tariff_dto(binding, head, pub_row, draft_row))
    next_cursor = str(rows[limit - 1]['binding_id']) if len(rows) > limit else None
    return {'items': items, 'next_cursor': next_cursor, 'unknown_price_text': UNKNOWN_PRICE_TEXT}


async def get_tariff(conn, binding_id):
    binding = await _fetch_binding(conn, binding_id)
    bid = binding['binding_id']
    head = await conn.fetchrow('SELECT * FROM r115_tariff_heads WHERE binding_id=$1', bid)
    pub_row = await conn.fetchrow('SELECT * FROM pricing_policy_versions WHERE id=$1', head['published_id']) if head and head['published_id'] else None
    draft_row = await conn.fetchrow('SELECT * FROM pricing_policy_versions WHERE id=$1', head['draft_id']) if head and head['draft_id'] else None
    return _assemble_tariff_dto(binding, head, pub_row, draft_row)


async def resolve_published_tariff(conn, binding_id):
    """Canonical published R1-15 tariff lookup for quote generation; returns None if not configured."""
    if binding_id is None:
        return None
    bid = _parse_uuid(binding_id)
    row = await conn.fetchrow(
        "SELECT * FROM pricing_policy_versions WHERE binding_id=$1 AND state='published'",
        bid,
    )
    if row is None:
        return None
    return {
        'id': row['id'],
        'version_id': str(row['id']),
        'binding_id': row['binding_id'],
        'revision': int(row['revision']),
        'source_cost': row['source_cost'],
        'source_currency': row['source_currency'],
        'source_unit': row['source_unit'],
        'basis': row['basis'],
        'conversion_num': int(row['conversion_num']),
        'conversion_den': int(row['conversion_den']),
        'conversion_revision': row['conversion_revision'],
        'fx_source': row['fx_source'],
        'fx_expires_at': row['fx_expires_at'],
        'cost_observed_at': row['cost_observed_at'],
        'cost_valid_until': row['cost_valid_until'],
        'markup_kind': row['markup_kind'],
        'markup_bps': row['markup_bps'],
        'markup_fixed': row['markup_fixed'],
        'retail_unit': row['retail_unit'],
        'rounding': row['rounding'],
        'free_route_approved': bool(row['free_route_approved']),
        'config_hash': row['config_hash'],
        'created_at': row['created_at'],
    }


async def save_tariff_draft(conn, actor, binding_id, body, operation_id):
    bid = _parse_uuid(binding_id)
    expected = _parse_revision(body.get('expected_revision'))
    reason = _parse_reason(body)
    fields = _parse_tariff_payload(body)

    # Reject hard arithmetic violations (overflow, forbidden zero retail) immediately when cost & FX are calculable.
    if fields['source_cost'] is not None:
        try:
            calculate_retail(
                provider_amount=fields['source_cost'],
                source_unit=fields['source_unit'],
                source_currency=fields['source_currency'],
                conversion_num=fields['conversion_num'],
                conversion_den=fields['conversion_den'],
                markup_kind=fields['markup_kind'],
                markup_bps=fields['markup_bps'],
                markup_fixed=fields['markup_fixed'],
                free_route_approved=fields['free_route_approved'],
                fx_source=fields['fx_source'],
                fx_expires_at=fields['fx_expires_at'],
                cost_observed_at=fields['cost_observed_at'],
                cost_valid_until=fields['cost_valid_until'],
            )
        except PricingError as err:
            if err.code not in ('COST_UNKNOWN', 'FX_MISSING', 'RATE_STALE'):
                raise

    op, digest, replay = await _operation(conn, actor, operation_id, {
        'action': 'tariff.draft', 'binding_id': str(bid), 'expected_revision': expected,
        'reason': reason, 'config_hash': fields['config_hash'],
    })
    if replay is not None:
        return replay

    binding = await _fetch_binding(conn, bid, for_update=True)
    head = await _ensure_head(conn, bid, for_update=True)
    if head['revision'] != expected:
        raise PricingError('REVISION_CONFLICT', 'Ревизия тарифа изменилась.', 409)
    if head['draft_id'] is not None:
        await conn.execute(
            "UPDATE pricing_policy_versions SET state='discarded' WHERE id=$1 AND state='draft'",
            head['draft_id'],
        )

    new_rev = expected + 1
    draft_id = uuid4()
    await conn.execute(
        """INSERT INTO pricing_policy_versions(
               id, binding_id, revision, state, source_cost, source_currency, source_unit, basis,
               conversion_num, conversion_den, conversion_revision, fx_source, fx_expires_at,
               cost_observed_at, cost_valid_until, markup_kind, markup_bps, markup_fixed,
               retail_unit, rounding, free_route_approved, actor_id, reason, config_hash)
           VALUES($1,$2,$3,'draft',$4,$5,$6,$7,$8,$9,$10,$11,$12,$13,$14,$15,$16,$17,$18,$19,$20,$21,$22,$23)""",
        draft_id, bid, new_rev,
        fields['source_cost'], fields['source_currency'], fields['source_unit'], fields['basis'],
        fields['conversion_num'], fields['conversion_den'], fields['conversion_revision'],
        fields['fx_source'], fields['fx_expires_at'], fields['cost_observed_at'], fields['cost_valid_until'],
        fields['markup_kind'], fields['markup_bps'], fields['markup_fixed'],
        RETAIL_UNIT, ROUNDING_MODE, fields['free_route_approved'], actor, reason, fields['config_hash'],
    )
    await conn.execute(
        'UPDATE r115_tariff_heads SET revision=$2, draft_id=$3, updated_at=now() WHERE binding_id=$1',
        bid, new_rev, draft_id,
    )
    await conn.execute(
        """INSERT INTO r115_tariff_audit(id, binding_id, revision, version_id, actor_id, action, reason)
           VALUES($1,$2,$3,$4,$5,'tariff.draft_saved',$6)""",
        uuid4(), bid, new_rev, draft_id, actor, reason,
    )
    result = await get_tariff(conn, bid)
    return await _receipt(conn, actor, op, digest, result)


def _tariff_diff(before_dto, after_dto):
    keys = (
        'source_cost', 'source_currency', 'source_unit', 'basis',
        'conversion_num', 'conversion_den', 'conversion_revision',
        'fx_source', 'fx_expires_at', 'cost_observed_at', 'cost_valid_until',
        'markup_kind', 'markup_bps', 'markup_fixed', 'free_route_approved', 'retail_units',
    )
    changes = {}
    for k in keys:
        old_val = before_dto.get(k) if before_dto else None
        new_val = after_dto.get(k) if after_dto else None
        if old_val != new_val:
            changes[k] = {'before': old_val, 'after': new_val}
    return {
        'changed_fields': sorted(changes.keys()),
        'changes': changes,
        'before_retail_units': before_dto['retail_units'] if before_dto else None,
        'after_retail_units': after_dto['retail_units'] if after_dto else None,
    }


async def preview_tariff(conn, actor, binding_id, body):
    await _authority(conn, actor, lock=True)
    bid = _parse_uuid(binding_id)
    expected = _parse_revision(body.get('expected_revision'))
    await _fetch_binding(conn, bid)
    head = await _ensure_head(conn, bid, for_update=False)
    head_rev = head['revision'] if head is not None else 0
    if head_rev != expected:
        raise PricingError('REVISION_CONFLICT', 'Ревизия тарифа изменилась.', 409)

    source_raw = body.get('source_version')
    draft_raw = body.get('draft_version')
    if source_raw is not None:
        target_id = _parse_uuid(source_raw)
    elif draft_raw is not None:
        target_id = _parse_uuid(draft_raw)
        if head is None or target_id != head['draft_id']:
            raise PricingError('PREVIEW_STALE', 'Черновик тарифа устарел или заменён.', 409)
    else:
        if head is None or head['draft_id'] is None:
            raise PricingError('PREVIEW_STALE', 'Активный черновик тарифа отсутствует.', 409)
        target_id = head['draft_id']

    target_row = await conn.fetchrow(
        'SELECT * FROM pricing_policy_versions WHERE id=$1 AND binding_id=$2',
        target_id, bid,
    )
    if target_row is None or target_row['state'] == 'discarded':
        raise PricingError('PREVIEW_STALE', 'Версия тарифа недоступна для предпросмотра.', 409)

    pub_row = await conn.fetchrow('SELECT * FROM pricing_policy_versions WHERE id=$1', head['published_id']) if head and head['published_id'] else None
    before_dto = _version_dto(pub_row)
    after_dto = _version_dto(target_row)
    if not after_dto['price_available'] and after_dto['price_error_code'] not in ('COST_UNKNOWN', 'FX_MISSING', 'RATE_STALE'):
        raise PricingError(after_dto['price_error_code'], after_dto['unavailable_reason'], 422)

    diff = _tariff_diff(before_dto, after_dto)
    preview_id = uuid4()
    fp = target_row['config_hash']
    preview_payload = {
        'price_available': after_dto['price_available'],
        'retail_units': after_dto['retail_units'],
        'unit': RETAIL_UNIT,
        'rounding': ROUNDING_MODE,
        'calculation': after_dto['calculation'],
        'price_error_code': after_dto['price_error_code'],
        'unavailable_reason': after_dto['unavailable_reason'],
        'diff': diff,
        'prospective_only': True,
        'reprices_existing_quotes': False,
    }
    await conn.execute(
        """INSERT INTO r115_tariff_previews(
               id, binding_id, version_id, head_revision, fingerprint, actor_id, result)
           VALUES($1,$2,$3,$4,$5,$6,$7::jsonb)""",
        preview_id, bid, target_id, head_rev, fp, actor, _json(preview_payload),
    )
    return {
        'preview_id': str(preview_id),
        'fingerprint': fp,
        'revision': str(head_rev),
        'version_id': str(target_id),
        'binding_id': str(bid),
        **preview_payload,
    }


async def publish_tariff(conn, actor, binding_id, body, operation_id):
    bid = _parse_uuid(binding_id)
    expected = _parse_revision(body.get('expected_revision'))
    reason = _parse_reason(body)
    preview_id = _parse_uuid(body.get('preview_id'), code='PREVIEW_STALE', status=409)
    fp = body.get('fingerprint')
    if not isinstance(fp, str) or not fp:
        raise PricingError('PREVIEW_STALE', 'Отпечаток предпросмотра обязателен.', 409)

    op, digest, replay = await _operation(conn, actor, operation_id, {
        'action': 'tariff.publish', 'binding_id': str(bid), 'expected_revision': expected,
        'preview_id': str(preview_id), 'fingerprint': fp, 'reason': reason,
    })
    if replay is not None:
        return replay

    binding = await _fetch_binding(conn, bid, for_update=True)
    head = await _ensure_head(conn, bid, for_update=True)
    if head['revision'] != expected:
        raise PricingError('REVISION_CONFLICT', 'Ревизия тарифа изменилась.', 409)
    draft_id = head['draft_id']
    if draft_id is None:
        raise PricingError('PREVIEW_STALE', 'Нет черновика для публикации.', 409)
    draft_row = await conn.fetchrow(
        "SELECT * FROM pricing_policy_versions WHERE id=$1 AND binding_id=$2 AND state='draft' FOR UPDATE",
        draft_id, bid,
    )
    if draft_row is None:
        raise PricingError('PREVIEW_STALE', 'Черновик тарифа больше не активен.', 409)

    valid_preview = await conn.fetchval(
        """SELECT EXISTS(
               SELECT 1 FROM r115_tariff_previews
               WHERE id=$1 AND binding_id=$2 AND version_id=$3
                 AND head_revision=$4 AND fingerprint=$5 AND actor_id=$6 AND expires_at > now()
           )""",
        preview_id, bid, draft_id, expected, fp, actor,
    )
    if not valid_preview or draft_row['config_hash'] != fp:
        raise PricingError('PREVIEW_STALE', 'Предпросмотр устарел. Выполните предпросмотр заново.', 409)

    new_rev = expected + 1
    await conn.execute(
        "UPDATE pricing_policy_versions SET state='superseded' WHERE binding_id=$1 AND state='published'",
        bid,
    )
    await conn.execute(
        "UPDATE pricing_policy_versions SET state='published' WHERE id=$1",
        draft_id,
    )
    await conn.execute(
        'UPDATE r115_tariff_heads SET revision=$2, published_id=$3, draft_id=NULL, updated_at=now() WHERE binding_id=$1',
        bid, new_rev, draft_id,
    )
    await _sync_compat_rule(conn, binding, draft_row)
    await conn.execute(
        """INSERT INTO r115_tariff_audit(id, binding_id, revision, version_id, actor_id, action, reason)
           VALUES($1,$2,$3,$4,$5,'tariff.published',$6)""",
        uuid4(), bid, new_rev, draft_id, actor, reason,
    )
    result = await get_tariff(conn, bid)
    return await _receipt(conn, actor, op, digest, result)


async def rollback_tariff(conn, actor, binding_id, body, operation_id):
    bid = _parse_uuid(binding_id)
    expected = _parse_revision(body.get('expected_revision'))
    reason = _parse_reason(body)
    source_id = _parse_uuid(body.get('source_version'))
    preview_raw = body.get('preview_id')
    fp_raw = body.get('fingerprint')

    op, digest, replay = await _operation(conn, actor, operation_id, {
        'action': 'tariff.rollback', 'binding_id': str(bid), 'expected_revision': expected,
        'source_version': str(source_id), 'preview_id': preview_raw, 'fingerprint': fp_raw, 'reason': reason,
    })
    if replay is not None:
        return replay

    binding = await _fetch_binding(conn, bid, for_update=True)
    head = await _ensure_head(conn, bid, for_update=True)
    if head['revision'] != expected:
        raise PricingError('REVISION_CONFLICT', 'Ревизия тарифа изменилась.', 409)

    source = await conn.fetchrow(
        "SELECT * FROM pricing_policy_versions WHERE id=$1 AND binding_id=$2 AND state IN ('published','superseded')",
        source_id, bid,
    )
    if source is None:
        raise PricingError('NOT_FOUND', 'Историческая версия тарифа для отката не найдена.', 404)

    if preview_raw is not None or fp_raw is not None:
        p_id = _parse_uuid(preview_raw, code='PREVIEW_STALE', status=409)
        valid_preview = await conn.fetchval(
            """SELECT EXISTS(
                   SELECT 1 FROM r115_tariff_previews
                   WHERE id=$1 AND binding_id=$2 AND version_id=$3
                     AND head_revision=$4 AND fingerprint=$5 AND actor_id=$6 AND expires_at > now()
               )""",
            p_id, bid, source_id, expected, fp_raw, actor,
        )
        if not valid_preview or source['config_hash'] != fp_raw:
            raise PricingError('PREVIEW_STALE', 'Предпросмотр отката устарел.', 409)

    new_rev = expected + 1
    new_id = uuid4()
    if head['draft_id'] is not None:
        await conn.execute(
            "UPDATE pricing_policy_versions SET state='discarded' WHERE id=$1 AND state='draft'",
            head['draft_id'],
        )
    await conn.execute(
        "UPDATE pricing_policy_versions SET state='superseded' WHERE binding_id=$1 AND state='published'",
        bid,
    )
    await conn.execute(
        """INSERT INTO pricing_policy_versions(
               id, binding_id, revision, state, source_cost, source_currency, source_unit, basis,
               conversion_num, conversion_den, conversion_revision, fx_source, fx_expires_at,
               cost_observed_at, cost_valid_until, markup_kind, markup_bps, markup_fixed,
               retail_unit, rounding, free_route_approved, actor_id, reason, rollback_of, config_hash)
           VALUES($1,$2,$3,'published',$4,$5,$6,$7,$8,$9,$10,$11,$12,$13,$14,$15,$16,$17,$18,$19,$20,$21,$22,$23,$24)""",
        new_id, bid, new_rev,
        source['source_cost'], source['source_currency'], source['source_unit'], source['basis'],
        source['conversion_num'], source['conversion_den'], source['conversion_revision'],
        source['fx_source'], source['fx_expires_at'], source['cost_observed_at'], source['cost_valid_until'],
        source['markup_kind'], source['markup_bps'], source['markup_fixed'],
        source['retail_unit'], source['rounding'], source['free_route_approved'],
        actor, reason, source['id'], source['config_hash'],
    )
    await conn.execute(
        'UPDATE r115_tariff_heads SET revision=$2, published_id=$3, draft_id=NULL, updated_at=now() WHERE binding_id=$1',
        bid, new_rev, new_id,
    )
    await _sync_compat_rule(conn, binding, source)
    await conn.execute(
        """INSERT INTO r115_tariff_audit(id, binding_id, revision, version_id, actor_id, action, reason)
           VALUES($1,$2,$3,$4,$5,'tariff.rollback',$6)""",
        uuid4(), bid, new_rev, new_id, actor, reason,
    )
    result = await get_tariff(conn, bid)
    result['rollback_of'] = str(source['id'])
    return await _receipt(conn, actor, op, digest, result)


async def list_tariff_versions(conn, binding_id, *, cursor=None, limit=20):
    if type(limit) is not int or not 1 <= limit <= 50:
        raise PricingError('VALIDATION_ERROR', 'Размер страницы должен быть от 1 до 50.', 422)
    binding = await _fetch_binding(conn, binding_id)
    bid = binding['binding_id']
    after = _parse_revision(cursor) if cursor is not None else 2**63 - 1
    rows = await conn.fetch(
        """SELECT * FROM pricing_policy_versions
           WHERE binding_id=$1 AND revision < $2
           ORDER BY revision DESC, created_at DESC
           LIMIT $3""",
        bid, after, limit + 1,
    )
    audit_rows = await conn.fetch(
        """SELECT id, revision, version_id, actor_id, action, reason, created_at
           FROM r115_tariff_audit
           WHERE binding_id=$1
           ORDER BY revision DESC, created_at DESC
           LIMIT 100""",
        bid,
    )
    return {
        'binding_id': str(bid),
        'items': [_version_dto(r) for r in rows[:limit]],
        'next_cursor': str(rows[limit - 1]['revision']) if len(rows) > limit else None,
        'audit': [
            {
                'id': str(a['id']),
                'revision': str(a['revision']),
                'version_id': str(a['version_id']) if a['version_id'] is not None else None,
                'actor_id': str(a['actor_id']),
                'action': a['action'],
                'reason': a['reason'],
                'created_at': a['created_at'].isoformat(),
            }
            for a in audit_rows
        ],
    }


def _quote_row_dto(row):
    price = _decode(row['price']) or {}
    retail_units = row['retail_units']
    if retail_units is None and 'total' in price:
        try:
            retail_units = int(price['total'])
        except (ValueError, TypeError):
            retail_units = None
    return {
        'id': str(row['id']),
        'quote_id': str(row['id']),
        'state': row['state'],
        'expired': bool(row['expired']),
        'provider': row['provider'],
        'model_id': row['model_id'],
        'operation': row['operation'],
        'created_at': row['created_at'].isoformat() if row['created_at'] is not None else None,
        'expires_at': row['expires_at'].isoformat() if row['expires_at'] is not None else None,
        'accepted_at': row['accepted_at'].isoformat() if row['accepted_at'] is not None else None,
        'binding_id': str(row['binding_id']) if row['binding_id'] is not None else None,
        'provider_version_id': str(row['provider_version_id']) if row['provider_version_id'] is not None else None,
        'route_version_id': str(row['route_version_id']) if row['route_version_id'] is not None else None,
        'capability_version': str(row['capability_version']) if row['capability_version'] is not None else None,
        'tariff_version_id': str(row['tariff_version_id']) if row['tariff_version_id'] is not None else None,
        'input_hash': row['input_hash'],
        'retail_units': retail_units,
        'unit': row['unit'] or RETAIL_UNIT,
        'source_cost': _fmt_dec(row['source_cost']) if row['source_cost'] is not None else None,
        'source_currency': row['source_currency'],
        'source_unit': row['source_unit'],
        'snapshot_schema_version': row['snapshot_schema_version'],
        'price': price,
    }


async def get_quote_dto(conn, user_id, quote_id):
    """Owner-only quote inspection (API48); returns 404 for unknown or non-owned quotes."""
    try:
        qid = UUID(str(quote_id))
    except (ValueError, TypeError, AttributeError):
        raise PricingError('NOT_FOUND', 'Оценка не найдена.', 404) from None
    row = await conn.fetchrow(
        """SELECT id, provider, model_id, operation, price, state, created_at, expires_at, accepted_at,
                  binding_id, provider_version_id, route_version_id, capability_version,
                  tariff_version_id, input_hash, retail_units, unit, source_cost,
                  source_currency, source_unit, snapshot_schema_version,
                  (expires_at <= clock_timestamp()) AS expired
           FROM task_price_quotes
           WHERE id=$1 AND user_id=$2""",
        qid, user_id,
    )
    if row is None:
        raise PricingError('NOT_FOUND', 'Оценка не найдена.', 404)
    return _quote_row_dto(row)


async def cancel_quote(conn, user_id, quote_id):
    """Owner-only quote cancellation (API49): pending -> cancelled; accepted/other -> 409."""
    try:
        qid = UUID(str(quote_id))
    except (ValueError, TypeError, AttributeError):
        raise PricingError('NOT_FOUND', 'Оценка не найдена.', 404) from None
    row = await conn.fetchrow(
        """SELECT id, state FROM task_price_quotes WHERE id=$1 AND user_id=$2 FOR UPDATE""",
        qid, user_id,
    )
    if row is None:
        raise PricingError('NOT_FOUND', 'Оценка не найдена.', 404)
    if row['state'] != 'pending':
        raise PricingError('CANCEL_NOT_ALLOWED', 'Отменить можно только ожидающую оценку.', 409)
    updated = await conn.fetchrow(
        """UPDATE task_price_quotes SET state='cancelled' WHERE id=$1
           RETURNING id, provider, model_id, operation, price, state, created_at, expires_at, accepted_at,
                     binding_id, provider_version_id, route_version_id, capability_version,
                     tariff_version_id, input_hash, retail_units, unit, source_cost,
                     source_currency, source_unit, snapshot_schema_version,
                     (expires_at <= clock_timestamp()) AS expired""",
        qid,
    )
    return _quote_row_dto(updated)
