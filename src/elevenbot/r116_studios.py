"""R1-16: Telegram 4-studio generation flows (TG04, TG10-TG45, TG81, TG90, TG91).

Reuses existing R1-14 routing/capabilities, R1-15 pricing/quotes, TaskLaunch/MusicPilot,
task_wallet settlement, and R1-06 owned library/media authorities without creating any
second provider registry, pricing engine, or upload subsystem.
"""

from __future__ import annotations

import asyncio
from copy import deepcopy
from datetime import datetime, timedelta, timezone
import hashlib
import io
import json
import re
import secrets
from uuid import UUID, uuid4

from aiogram.exceptions import TelegramBadRequest
from aiogram.types import BufferedInputFile, InlineKeyboardButton, InlineKeyboardMarkup

from .core import Rejected
from .model_capabilities import (
    MAX_FILE_BYTES,
    SAFE_MIME_ALLOWLIST,
    _default_upload_resolver,
    build_form_preview,
    normalize_inputs,
    validate_r14_schema,
    validate_submission_inputs,
)
from .pricing import (
    BOT_UNIT,
    PriceUnavailable,
    Request,
    display,
    total_text,
)
from .r106_library import media_type
from .r114_routing import (
    CANONICAL_CATEGORIES,
    RoutingError,
    enforce_launch_allowed,
    get_job_snapshot,
    get_user_model_capabilities,
)
from .r115_pricing import (
    UNKNOWN_PRICE_TEXT,
    PricingError,
    calculate_retail,
    resolve_published_tariff,
)
from .task_wallet import check_task_balance, settle_task_tokens
from .telegram_navigation import Page, STALE as STALE_HANDLE_TEXT, style_unsupported, unstyled

PREFIX = 'r1s:'
STUDIO_SCREENS = frozenset({'photo', 'video', 'speech', 'music'})
SCREEN_TO_CATEGORY = {
    'photo': 'image',
    'image': 'image',
    'video': 'video',
    'speech': 'audio',
    'audio': 'audio',
    'music': 'music',
}
CATEGORY_TO_SCREEN = {
    'image': 'photo',
    'video': 'video',
    'audio': 'speech',
    'music': 'music',
}
CATEGORY_TO_OPERATION = {
    'image': 'images.generate',
    'video': 'video',
    'audio': 'audio.speech',
    'music': 'audio.generate',
}
OPERATION_TO_CATEGORY = {v: k for k, v in CATEGORY_TO_OPERATION.items()}

STUDIO_TITLES = {
    'image': 'Фото студия',
    'video': 'Видео студия',
    'audio': 'Озвучка текста',
    'music': 'Создание песен',
}
STUDIO_PURPOSES = {
    'image': 'Генерация изображений по описанию и разрешённым параметрам.',
    'video': 'Создание видео по описанию и разрешённым параметрам.',
    'audio': 'Озвучка текста выбранной моделью.',
    'music': 'Создание музыкального трека по описанию.',
}

STUDIO_DISABLED_TEXT = 'Студия временно отключена. Ранее созданные работы доступны в библиотеке.'
EMPTY_MODELS_TEXT = 'Нет доступных моделей.'
CARD_UNKNOWN_PRICE_TEXT = 'Расчёт стоимости временно недоступен.'
EXPIRED_QUOTE_TEXT = 'Расчёт устарел. Рассчитайте стоимость снова.'
INSUFFICIENT_FUNDS_TEXT = 'Недостаточно средств.'
NOT_FOUND_TEXT = 'Объект не найден или недоступен.'
NO_PARAMS_TEXT = 'У этой модели нет дополнительных параметров.'
PRIVATE_ONLY_TEXT = 'Откройте личный чат с ботом.'
OUTSIDE_INPUT_TEXT = 'Выберите действие в меню.'
RESULT_NOT_READY_TEXT = 'Результат пока не готов.'
RESULT_MISSING_TEXT = 'Файл временно недоступен. Работа сохранена в библиотеке.'

LOCALIZED_STATES = {
    'queued': 'В очереди',
    'dispatching': 'Передаётся провайдеру',
    'uncertain': 'Результат уточняется',
    'succeeded': 'Готово',
    'failed': 'Ошибка',
    'cancelled': 'Отменено',
}
STATE_EXPLANATIONS = {
    'queued': 'Задание принято и ожидает отправки.',
    'dispatching': 'Запрос передаётся провайдеру.',
    'uncertain': 'Запрос мог быть принят. Мы проверяем результат. Повторный платный запуск не выполняется.',
    'succeeded': 'Результат готов. Вы можете открыть его или перейти в библиотеку.',
    'failed': 'Выполнение завершилось ошибкой.',
    'cancelled': 'Задание отменено.',
}
BILLING_UNIT_LABELS = {
    'request': '1 запрос',
    'utf16': 'за символы UTF-16',
    'image': 'за изображение',
    'second': 'за секунду',
    'started_minute': 'за начатую минуту',
    'token': 'за токен',
}

PAGE_SIZE = 5
ENUM_PAGE_SIZE = 8
PROMPT_MAX_LEN = 6000
NAV_TTL_SECONDS = 86400
MUTATION_TTL_SECONDS = 900

_URL_RE = re.compile(r'https?://\S+', re.IGNORECASE)
_SECRET_RE = re.compile(r'(?i)\b(?:bearer\s+\S+|sk-[a-z0-9_-]{8,}|api[_-]?key\s*[:=]\s*\S+)\b')


class StudioError(Rejected):
    """Safe user-facing studio error."""

    def __init__(self, message: str, *, code: str = 'STUDIO_ERROR'):
        super().__init__(message)
        self.code = code


class StaleHandleError(StudioError):
    def __init__(self, message: str = STALE_HANDLE_TEXT):
        super().__init__(message, code='STALE_HANDLE')


class StudioNotFoundError(StudioError):
    def __init__(self, message: str = NOT_FOUND_TEXT):
        super().__init__(message, code='NOT_FOUND')


def _json_dumps(value) -> str:
    return json.dumps(value, sort_keys=True, separators=(',', ':'), ensure_ascii=False, default=str)


def _decode(value):
    if value is None:
        return None
    return json.loads(value) if isinstance(value, str) else value


def _scrub(text: str | None) -> str:
    if not text:
        return ''
    cleaned = _URL_RE.sub('[ссылка скрыта]', str(text))
    cleaned = _SECRET_RE.sub('[скрыто]', cleaned)
    return cleaned.replace('\x00', '').strip()


def _parse_uuid(value) -> UUID | None:
    try:
        return UUID(str(value))
    except (ValueError, TypeError, AttributeError):
        return None


def _normalize_category(category_or_screen: str) -> str:
    cat = SCREEN_TO_CATEGORY.get(str(category_or_screen or '').lower())
    if cat not in CANONICAL_CATEGORIES:
        raise StudioNotFoundError(STALE_HANDLE_TEXT)
    return cat


def _format_ts(dt: datetime | None) -> str:
    if dt is None:
        return 'неизвестно'
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=timezone.utc)
    return dt.astimezone(timezone.utc).strftime('%d.%m.%Y %H:%M UTC')


def _format_value(value) -> str:
    if value is None:
        return 'не задано'
    if isinstance(value, bool):
        return 'Да' if value else 'Нет'
    if isinstance(value, list):
        if not value:
            return 'нет файлов'
        return f'файлов: {len(value)}'
    return str(value)


def _describe_constraints(spec: dict) -> str:
    ftype = spec['type']
    parts: list[str] = []
    if ftype == 'string':
        parts.append(f"текст {spec.get('min_length', 0)}..{spec.get('max_length', 10_000)} симв.")
    elif ftype == 'enum':
        vals = ', '.join(str(v) for v in spec.get('values', ())[:10])
        if len(spec.get('values', ())) > 10:
            vals += ', …'
        parts.append(f'одно из: {vals}')
    elif ftype == 'integer':
        lo = spec.get('minimum', '-∞')
        hi = spec.get('maximum', '+∞')
        parts.append(f'целое число ({lo}..{hi})')
    elif ftype == 'number':
        lo = spec.get('minimum', '-∞')
        hi = spec.get('maximum', '+∞')
        parts.append(f'число ({lo}..{hi})')
    elif ftype == 'boolean':
        parts.append('Да или Нет')
    elif ftype == 'files':
        mimes = ', '.join(spec.get('allowed_mime', ()))
        mb = round(spec.get('max_size_bytes', MAX_FILE_BYTES) / (1024 * 1024), 2)
        min_c = max(spec.get('min_count', 0), 1 if spec.get('required_file') else 0)
        max_c = spec.get('max_count', 1)
        parts.append(f'файлы {min_c}..{max_c} шт., до {mb} МБ ({mimes})')
    if spec.get('incompatible_with'):
        parts.append('несовместимо с: ' + ', '.join(spec['incompatible_with']))
    return '; '.join(parts) or 'без ограничений'


def _schema_defaults(schema: dict | None) -> dict:
    if not isinstance(schema, dict):
        return {}
    try:
        clean = validate_r14_schema(schema)
    except Rejected:
        return {}
    defaults = {}
    for key, spec in clean['properties'].items():
        if 'default' in spec:
            defaults[key] = deepcopy(spec['default'])
    return defaults


def _format_inputs_summary(prompt: str, params: dict, schema: dict | None) -> str:
    parts: list[str] = []
    clean_prompt = (prompt or '').strip().replace('\n', ' ')
    if clean_prompt:
        excerpt = clean_prompt[:120] + ('…' if len(clean_prompt) > 120 else '')
        parts.append(f'Запрос: «{excerpt}»')
    props = schema.get('properties', {}) if isinstance(schema, dict) else {}
    for key, value in (params or {}).items():
        if value is None or (isinstance(value, list) and not value):
            continue
        spec = props.get(key, {})
        label = spec.get('label') or spec.get('title') or key
        parts.append(f'{label}: {_format_value(value)}')
    return '; '.join(parts) if parts else 'стандартные'


def format_quote_confirmation(
    *,
    model_name: str,
    input_summary: str,
    billing_unit: str,
    price_text: str,
    balance_text: str,
    expires_at_text: str,
) -> str:
    """Exact TG14/24/34/44 confirmation template."""
    return (
        'Подтверждение генерации\n'
        f'Модель: {model_name}.\n'
        f'Параметры: {input_summary}.\n'
        f'Единица тарификации: {billing_unit}.\n'
        f'Стоимость: {price_text}.\n'
        f'Доступный баланс: {balance_text}.\n'
        f'Предложение действительно до: {expires_at_text}.'
    )


async def resolve_studio_upload(conn, user_id, ref):
    """Shared upload resolver: verifies owner for r116_studio_uploads and existing library media."""
    kind = None
    ident = None
    if isinstance(ref, str):
        kind, sep, ident = ref.partition(':')
        if not sep:
            kind, ident = 'image', ref
    elif isinstance(ref, dict):
        kind = ref.get('kind', 'image')
        ident = ref.get('id') or ref.get('upload_id') or ref.get('ref')
    if kind == 'r116' and ident:
        uid = _parse_uuid(ident)
        if uid is None:
            return None
        row = await conn.fetchrow(
            """SELECT user_id, payload FROM r116_studio_uploads
               WHERE id=$1 AND user_id=$2 AND expires_at > now()""",
            uid, user_id,
        )
        if row is None:
            return None
        return {'user_id': row['user_id'], 'data': bytes(row['payload'])}
    return await _default_upload_resolver(conn, user_id, ref)


async def is_studio_enabled(conn, category: str) -> bool:
    """Check canonical studio switch in r114_studio_route_heads and published route version."""
    cat = _normalize_category(category)
    head = await conn.fetchrow(
        'SELECT enabled, published_id FROM r114_studio_route_heads WHERE category=$1',
        cat,
    )
    if head is None or not head['enabled']:
        return False
    if head['published_id'] is not None:
        pub_enabled = await conn.fetchval(
            'SELECT enabled FROM generation_route_versions WHERE id=$1',
            head['published_id'],
        )
        if pub_enabled is False:
            return False
    return True


async def _pricing_description(conn, binding_id: UUID) -> tuple[str, str]:
    """Return (pricing_description, billing_unit_label) from published R1-15 tariff or manual tariff."""
    tariff = await resolve_published_tariff(conn, binding_id)
    if tariff is not None:
        basis = tariff.get('basis') or 'request'
        unit_label = BILLING_UNIT_LABELS.get(basis, basis)
        if tariff['source_cost'] is None:
            return CARD_UNKNOWN_PRICE_TEXT, unit_label
        try:
            calc = calculate_retail(
                provider_amount=tariff['source_cost'],
                source_unit=tariff['source_unit'],
                source_currency=tariff['source_currency'],
                conversion_num=tariff['conversion_num'],
                conversion_den=tariff['conversion_den'],
                markup_kind=tariff['markup_kind'],
                markup_bps=tariff['markup_bps'],
                markup_fixed=tariff['markup_fixed'],
                free_route_approved=bool(tariff['free_route_approved']),
                fx_source=tariff['fx_source'],
                fx_expires_at=tariff['fx_expires_at'],
                cost_observed_at=tariff['cost_observed_at'],
                cost_valid_until=tariff['cost_valid_until'],
            )
            retail = int(calc['retail_units'])
            return f'от {display(retail)} {BOT_UNIT} ({unit_label})', unit_label
        except PricingError:
            return CARD_UNKNOWN_PRICE_TEXT, unit_label
    return 'точный расчёт выполняется перед запуском', '1 запрос'


async def list_eligible_models(conn, category: str) -> list[dict]:
    """Deterministically list eligible visible models for a category without aggregator selector."""
    cat = _normalize_category(category)
    head = await conn.fetchrow(
        'SELECT enabled, published_id FROM r114_studio_route_heads WHERE category=$1',
        cat,
    )
    if head is None or not head['enabled']:
        return []
    pub = (
        await conn.fetchrow(
            'SELECT enabled, bindings FROM generation_route_versions WHERE id=$1',
            head['published_id'],
        )
        if head['published_id'] is not None
        else None
    )
    if pub is not None and not pub['enabled']:
        return []

    rows = await conn.fetch(
        """SELECT m.binding_id, m.provider, m.model_id, m.operation, m.category, m.title,
                  m.visibility, pv.version AS capability_version, pv.schema AS capability_schema,
                  ph.provider_key AS ph_key, ph.enabled AS ph_enabled, ph.archived AS ph_archived
           FROM approved_models m
           LEFT JOIN model_capability_versions pv
                  ON (pv.provider, pv.model_id, pv.operation) = (m.provider, m.model_id, m.operation)
                 AND pv.published
           LEFT JOIN provider_registry_heads ph
                  ON ph.provider_key = m.provider
           WHERE m.category = $1
             AND m.visibility = 'VISIBLE'
             AND (ph.provider_key IS NULL OR (ph.enabled AND NOT ph.archived))
           ORDER BY m.binding_id ASC""",
        cat,
    )
    by_bid = {str(r['binding_id']): r for r in rows}
    ordered: list[tuple[int, str, object]] = []
    if pub is not None:
        raw_bindings = _decode(pub['bindings']) or []
        for idx, entry in enumerate(raw_bindings, start=1):
            if not entry.get('enabled', True):
                continue
            bid = str(entry.get('binding_id') or '')
            row = by_bid.get(bid)
            if row is None:
                continue
            ordered.append((int(entry.get('priority', idx)), bid, row))
        ordered.sort(key=lambda item: (item[0], item[1]))
    else:
        for idx, (bid, row) in enumerate(sorted(by_bid.items()), start=1):
            ordered.append((idx, bid, row))

    title_counts: dict[str, int] = {}
    for _, _, row in ordered:
        key = (row['title'] or row['model_id']).strip().lower()
        title_counts[key] = title_counts.get(key, 0) + 1

    items: list[dict] = []
    for priority, bid, row in ordered:
        base_title = (row['title'] or row['model_id']).strip()
        is_dup = title_counts.get(base_title.lower(), 0) > 1
        display_label = f'{base_title} ({bid[:8]})' if is_dup else base_title
        schema = _decode(row['capability_schema'])
        preview = None
        if schema is not None:
            try:
                preview = build_form_preview(schema)
            except Rejected:
                preview = None
        items.append({
            'binding_id': bid,
            'provider': row['provider'],
            'model_id': row['model_id'],
            'operation': row['operation'],
            'category': row['category'],
            'title': base_title,
            'display_label': display_label,
            'priority': priority,
            'capability_version': str(row['capability_version']) if row['capability_version'] is not None else None,
            'input_schema': schema,
            'form_preview': preview,
        })
    return items


async def read_job_status(conn, user_id: UUID, quote_id: UUID | str) -> dict:
    """Owner-only durable job status projection across all 4 studio categories."""
    qid = _parse_uuid(quote_id)
    if qid is None:
        raise StudioNotFoundError(NOT_FOUND_TEXT)
    qrow = await conn.fetchrow(
        """SELECT id, user_id, provider, model_id, operation, request, price,
                  state, created_at, update_id
           FROM task_price_quotes
           WHERE id=$1 AND user_id=$2""",
        qid, user_id,
    )
    if qrow is None:
        raise StudioNotFoundError(NOT_FOUND_TEXT)

    req = _decode(qrow['request']) or {}
    operation = qrow['operation']
    category = OPERATION_TO_CATEGORY.get(operation, 'image')
    model_name = req.get('title') or qrow['model_id']
    update_id = qrow['update_id']

    cancelled_row = await conn.fetchrow(
        'SELECT released, created_at FROM r116_job_cancellations WHERE quote_id=$1 AND user_id=$2',
        qid, user_id,
    )
    dispatch = await conn.fetchrow(
        'SELECT state FROM task_dispatch WHERE quote_id=$1',
        qid,
    )
    video_row = await conn.fetchrow(
        'SELECT id, status, provider_id, video IS NOT NULL AS has_media, expires_at FROM video_jobs WHERE id=$1 AND user_id=$2',
        qid, user_id,
    ) if category == 'video' else None
    img_job_row = await conn.fetchrow(
        'SELECT update_id, status, provider_id FROM anymodel_image_jobs WHERE update_id=$1 AND user_id=$2',
        update_id, user_id,
    ) if category == 'image' and update_id is not None else None
    img_work_row = await conn.fetchrow(
        'SELECT id, image IS NOT NULL AS has_media, expires_at FROM image_works WHERE update_id=$1 AND user_id=$2',
        update_id, user_id,
    ) if category == 'image' and update_id is not None else None
    speech_work_row = await conn.fetchrow(
        'SELECT id, audio IS NOT NULL AS has_media, expires_at FROM task_speech_works WHERE id=$1 AND user_id=$2',
        qid, user_id,
    ) if category == 'audio' else None
    music_row = await conn.fetchrow(
        'SELECT id, status, provider_id, mp3 IS NOT NULL AS has_media, expires_at FROM clodex_music_jobs WHERE id=$1 AND user_id=$2',
        qid, user_id,
    ) if category == 'music' else None

    now_utc = datetime.now(timezone.utc)
    state = 'queued'
    cancel_allowed = False
    result_available = False
    work_id: str | None = None

    if cancelled_row is not None:
        state = 'cancelled'
        cancel_allowed = False
    elif category == 'music' and music_row is not None:
        m_status = music_row['status']
        if m_status == 'queued':
            state = 'queued'
            cancel_allowed = music_row['provider_id'] is None
        elif m_status in ('submitting', 'polling'):
            state = 'dispatching'
        elif m_status in ('ready', 'delivering', 'delivered', 'delivery_unknown'):
            state = 'succeeded'
            work_id = str(music_row['id'])
            result_available = bool(
                music_row['has_media']
                and (music_row['expires_at'] is None or music_row['expires_at'] > now_utc)
            )
        elif m_status == 'failed':
            state = 'failed'
        else:
            state = 'uncertain'
    elif dispatch is not None:
        d_state = dispatch['state']
        if d_state == 'pending':
            state = 'queued'
            has_provider_id = bool(
                (video_row and video_row['provider_id'])
                or (img_job_row and img_job_row['provider_id'])
                or (music_row and music_row['provider_id'])
            )
            cancel_allowed = not has_provider_id
        elif d_state == 'dispatching':
            state = 'dispatching'
        elif d_state == 'completed':
            state = 'succeeded'
        elif d_state == 'uncertain':
            state = 'uncertain'
        elif d_state in ('rejected', 'interrupted'):
            state = 'failed'
        elif d_state == 'delegated':
            if video_row is not None:
                v_status = video_row['status']
                if v_status == 'succeeded':
                    state = 'succeeded'
                elif v_status == 'failed':
                    state = 'failed'
                elif v_status == 'uncertain':
                    state = 'uncertain'
                else:
                    state = 'dispatching'
            elif img_job_row is not None:
                i_status = img_job_row['status']
                if i_status in ('ready', 'delivered'):
                    state = 'succeeded'
                elif i_status == 'failed':
                    state = 'failed'
                elif i_status == 'unknown':
                    state = 'uncertain'
                elif i_status == 'pending':
                    state = 'queued'
                else:
                    state = 'dispatching'
            else:
                state = 'dispatching'
    elif qrow['state'] == 'cancelled':
        state = 'cancelled'

    # Check materialized owned work records for result availability.
    if cancelled_row is None and category == 'image' and img_work_row is not None:
        state = 'succeeded'
        work_id = str(img_work_row['id'])
        result_available = bool(
            img_work_row['has_media']
            and (img_work_row['expires_at'] is None or img_work_row['expires_at'] > now_utc)
        )
    elif cancelled_row is None and category == 'video' and video_row is not None and video_row['status'] == 'succeeded':
        state = 'succeeded'
        work_id = str(video_row['id'])
        result_available = bool(
            video_row['has_media']
            and (video_row['expires_at'] is None or video_row['expires_at'] > now_utc)
        )
    elif cancelled_row is None and category == 'audio' and speech_work_row is not None and speech_work_row['has_media']:
        state = 'succeeded'
        work_id = str(speech_work_row['id'])
        result_available = bool(
            speech_work_row['expires_at'] is None or speech_work_row['expires_at'] > now_utc
        )

    # Check durable ledger release/capture state so refund wording is strictly factual.
    ledger_kinds = {
        r['kind']
        for r in await conn.fetch(
            "SELECT kind FROM ledger WHERE user_id=$1 AND task_quote_id=$2",
            user_id, qid,
        )
    }
    if category == 'music':
        music_kinds = {
            r['kind']
            for r in await conn.fetch(
                "SELECT kind FROM clodex_music_ledger WHERE user_id=$1 AND quote_id=$2",
                user_id, qid,
            )
        }
        ledger_kinds |= music_kinds
    had_reserve = bool(ledger_kinds & {'task_reserve', 'reserve'})
    refund_released = bool(ledger_kinds & {'task_release', 'release'}) or (
        cancelled_row is not None and bool(cancelled_row['released']) and not had_reserve
    )

    explanation = STATE_EXPLANATIONS[state]
    if state == 'cancelled':
        if refund_released:
            explanation = 'Задание отменено, резерв возвращён.'
        elif had_reserve:
            explanation = 'Задание отменено. Возврат резерва уточняется.'
    elif state == 'failed' and refund_released:
        explanation = 'Выполнение завершилось ошибкой, резерв возвращён.'

    pinned = await get_job_snapshot(conn, qid)
    return {
        'quote_id': str(qid),
        'public_ref': str(qid)[:8],
        'category': category,
        'model_name': model_name,
        'state': state,
        'localized_state': LOCALIZED_STATES[state],
        'explanation': explanation,
        'cancel_allowed': cancel_allowed,
        'result_available': result_available,
        'work_id': work_id,
        'refund_released': refund_released,
        'pinned_snapshot': pinned,
    }


async def cancel_job(conn, user_id: UUID, quote_id: UUID | str) -> dict:
    """Atomically cancel a cancellable queued job (TG91) and settle reserve if released."""
    qid = _parse_uuid(quote_id)
    if qid is None:
        raise StudioNotFoundError(NOT_FOUND_TEXT)

    qrow = await conn.fetchrow(
        'SELECT id, operation, state FROM task_price_quotes WHERE id=$1 AND user_id=$2 FOR UPDATE',
        qid, user_id,
    )
    if qrow is None:
        raise StudioNotFoundError(NOT_FOUND_TEXT)

    category = OPERATION_TO_CATEGORY.get(qrow['operation'], 'image')
    existing_cancel = await conn.fetchrow(
        'SELECT quote_id FROM r116_job_cancellations WHERE quote_id=$1 AND user_id=$2',
        qid, user_id,
    )
    if existing_cancel is not None:
        return await read_job_status(conn, user_id, qid)

    dispatch = await conn.fetchrow(
        'SELECT state FROM task_dispatch WHERE quote_id=$1 FOR UPDATE',
        qid,
    )
    if dispatch is not None:
        if dispatch['state'] != 'pending':
            raise StudioError('Задание уже выполняется или завершено и не может быть отменено.', code='CANCEL_NOT_ALLOWED')
        has_provider_id = False
        if category == 'video':
            has_provider_id = bool(await conn.fetchval(
                'SELECT provider_id IS NOT NULL FROM video_jobs WHERE id=$1 AND user_id=$2 FOR UPDATE',
                qid, user_id,
            ))
        if has_provider_id:
            raise StudioError('Задание уже передано провайдеру и не может быть отменено.', code='CANCEL_NOT_ALLOWED')

        await conn.execute(
            "UPDATE task_dispatch SET state='interrupted', recovery_notice=false WHERE quote_id=$1 AND state='pending'",
            qid,
        )
        await settle_task_tokens(conn, qid)
        had_reserve = await conn.fetchval(
            "SELECT EXISTS(SELECT 1 FROM ledger WHERE user_id=$1 AND task_quote_id=$2 AND kind='task_reserve')",
            user_id, qid,
        )
        released = bool(
            (not had_reserve)
            or await conn.fetchval(
                "SELECT EXISTS(SELECT 1 FROM ledger WHERE user_id=$1 AND task_quote_id=$2 AND kind='task_release')",
                user_id, qid,
            )
        )
        await conn.execute(
            """INSERT INTO r116_job_cancellations(quote_id, user_id, category, released)
               VALUES($1, $2, $3, $4)
               ON CONFLICT (quote_id) DO NOTHING""",
            qid, user_id, category, released,
        )
        return await read_job_status(conn, user_id, qid)

    if category == 'music':
        mrow = await conn.fetchrow(
            'SELECT id, status, provider_id, provider FROM clodex_music_jobs WHERE id=$1 AND user_id=$2 FOR UPDATE',
            qid, user_id,
        )
        if mrow is not None and mrow['status'] == 'queued' and mrow['provider_id'] is None:
            await conn.execute(
                "UPDATE clodex_music_jobs SET status='failed', last_error='cancelled_by_user' WHERE id=$1",
                qid,
            )
            await conn.execute(
                """INSERT INTO clodex_music_ledger(user_id, quote_id, kind, da, dr, provider)
                   SELECT user_id, quote_id, 'release', dr, -dr, provider
                   FROM clodex_music_ledger
                   WHERE user_id=$1 AND quote_id=$2 AND kind='reserve'
                   ON CONFLICT DO NOTHING""",
                user_id, qid,
            )
            had_reserve = await conn.fetchval(
                "SELECT EXISTS(SELECT 1 FROM clodex_music_ledger WHERE user_id=$1 AND quote_id=$2 AND kind='reserve')",
                user_id, qid,
            )
            released = bool(
                (not had_reserve)
                or await conn.fetchval(
                    "SELECT EXISTS(SELECT 1 FROM clodex_music_ledger WHERE user_id=$1 AND quote_id=$2 AND kind='release')",
                    user_id, qid,
                )
            )
            await conn.execute(
                """INSERT INTO r116_job_cancellations(quote_id, user_id, category, released)
                   VALUES($1, $2, 'music', $3)
                   ON CONFLICT (quote_id) DO NOTHING""",
                qid, user_id, released,
            )
            return await read_job_status(conn, user_id, qid)

    raise StudioError('Задание уже выполняется или завершено и не может быть отменено.', code='CANCEL_NOT_ALLOWED')


class TelegramStudiosUI:
    """Durable Telegram 4-studio UI controller wired into TelegramApp."""

    def __init__(self, app, *, file_downloader=None, defer_dispatch: bool = False):
        self.app = app
        self.file_downloader = file_downloader
        self.defer_dispatch = defer_dispatch

    # ------------------------------------------------------------------
    # Access, handle store & rendering helpers
    # ------------------------------------------------------------------

    async def _require_private_authorized(self, conn, user_id: UUID, chat_id: int) -> None:
        if not isinstance(chat_id, int) or chat_id <= 0:
            raise StudioError(PRIVATE_ONLY_TEXT, code='PRIVATE_ONLY')
        from .admission import is_admitted
        if not await is_admitted(self.app.pool, self.app.cfg, chat_id):
            raise StudioError('Доступ к закрытому пилоту ограничен.', code='ADMISSION_DENIED')
        await self.app.svc.authorize(conn, user_id)

    async def _issue_handle(
        self,
        conn,
        user_id: UUID,
        chat_id: int,
        *,
        screen: str,
        action: str,
        payload: dict | None = None,
        mutation: bool = False,
        expected_revision: int | None = None,
        idempotency_key: UUID | None = None,
    ) -> str:
        token = PREFIX + secrets.token_urlsafe(24)
        ttl_sec = MUTATION_TTL_SECONDS if mutation else NAV_TTL_SECONDS
        ikey = idempotency_key or (uuid4() if mutation else None)
        await conn.execute(
            """INSERT INTO r116_callback_handles(
                   token, user_id, chat_id, screen, action, mutation, payload,
                   expected_revision, idempotency_key, expires_at)
               VALUES($1, $2, $3, $4, $5, $6, $7::jsonb, $8, $9,
                      now() + ($10::int * interval '1 second'))""",
            token,
            user_id,
            chat_id,
            screen,
            action,
            mutation,
            _json_dumps(payload or {}),
            expected_revision,
            ikey,
            ttl_sec,
        )
        return token

    async def _resolve_handle(self, conn, token: str, user_id: UUID, chat_id: int, *, for_update: bool = False):
        if not isinstance(token, str) or not token.startswith(PREFIX) or len(token) > 60:
            raise StaleHandleError(STALE_HANDLE_TEXT)
        lock = ' FOR UPDATE' if for_update else ''
        row = await conn.fetchrow(
            f"""SELECT token, user_id, chat_id, screen, action, mutation, payload,
                       expected_revision, idempotency_key, consumed_at, result_ref,
                       (expires_at <= clock_timestamp()) AS expired
                FROM r116_callback_handles
                WHERE token = $1{lock}""",
            token,
        )
        if row is None or row['user_id'] != user_id or row['chat_id'] != chat_id or row['expired']:
            raise StaleHandleError(STALE_HANDLE_TEXT)
        return {
            **dict(row),
            'payload': _decode(row['payload']) or {},
            'result_ref': _decode(row['result_ref']),
        }

    async def _build_markup(self, conn, user_id: UUID, chat_id: int, screen: str, rows_spec: list[list[dict]]) -> InlineKeyboardMarkup:
        keyboard: list[list[InlineKeyboardButton]] = []
        for row in rows_spec:
            btn_row: list[InlineKeyboardButton] = []
            for item in row:
                token = await self._issue_handle(
                    conn,
                    user_id,
                    chat_id,
                    screen=screen,
                    action=item['action'],
                    payload=item.get('payload'),
                    mutation=bool(item.get('mutation', False)),
                    expected_revision=item.get('expected_revision'),
                    idempotency_key=item.get('idempotency_key'),
                )
                kwargs = {'text': item['label'], 'callback_data': token}
                if item.get('style'):
                    kwargs['style'] = item['style']
                btn_row.append(InlineKeyboardButton(**kwargs))
            if btn_row:
                keyboard.append(btn_row)
        return InlineKeyboardMarkup(inline_keyboard=keyboard)

    async def _send_screen(self, chat_id: int, text: str, markup: InlineKeyboardMarkup) -> None:
        sender = getattr(self.app, 'catalogue_screen', None)
        try:
            if sender is not None:
                await sender(chat_id, text, markup, panel='r1')
            else:
                await self.app.bot.send_message(chat_id, text, reply_markup=markup)
        except TelegramBadRequest as error:
            if not style_unsupported(error):
                raise
            plain = unstyled(markup)
            if sender is not None:
                await sender(chat_id, text, plain, panel='r1')
            else:
                await self.app.bot.send_message(chat_id, text, reply_markup=plain)

    async def _go_r1(self, user_id: UUID, chat_id: int, screen_name: str) -> None:
        r1_screen = getattr(self.app, 'r1_screen', None)
        if r1_screen is not None:
            await r1_screen(chat_id, Page(screen_name), user=user_id)
            return
        await self.app.bot.send_message(chat_id, f'Переход в раздел: {screen_name}.')

    async def _cancel_draft_quote(self, conn, user_id: UUID, draft_row) -> None:
        qid = draft_row['active_quote_id'] if draft_row is not None else None
        if qid is not None:
            await conn.execute(
                "UPDATE task_price_quotes SET state='cancelled' WHERE id=$1 AND user_id=$2 AND state='pending'",
                qid, user_id,
            )

    async def _load_draft(self, conn, user_id: UUID, category: str, *, for_update: bool = False):
        lock = ' FOR UPDATE' if for_update else ''
        row = await conn.fetchrow(
            f"""SELECT id, user_id, category, binding_id, capability_version, prompt,
                       params, uploads, active_field, active_quote_id, revision,
                       updated_at, expires_at
                FROM r116_studio_drafts
                WHERE user_id=$1 AND category=$2 AND expires_at > now(){lock}""",
            user_id, category,
        )
        if row is None:
            return None
        return {
            **dict(row),
            'params': _decode(row['params']) or {},
            'uploads': _decode(row['uploads']) or [],
        }

    async def _resolve_model_for_user(self, conn, binding_id: str | UUID) -> dict:
        try:
            cap = await get_user_model_capabilities(conn, binding_id)
        except RoutingError as err:
            if err.code == 'STUDIO_DISABLED':
                raise StudioError(STUDIO_DISABLED_TEXT, code='STUDIO_DISABLED') from None
            raise StudioError(_scrub(err.message) or 'Модель недоступна.', code=err.code) from None
        # Compute disambiguated display label consistent with list_eligible_models.
        models = await list_eligible_models(conn, cap['category'])
        match = next((m for m in models if m['binding_id'] == cap['binding_id']), None)
        display_label = match['display_label'] if match is not None else cap['title']
        return {**cap, 'display_label': display_label}

    # ------------------------------------------------------------------
    # R1-16.01: Category entry & model catalogue (TG04, TG10/20/30/40, TG11/21/31/41)
    # ------------------------------------------------------------------

    async def open_category(self, user_id: UUID, chat_id: int, category_or_screen: str, *, page: int = 0) -> dict:
        category = _normalize_category(category_or_screen)
        page = max(0, int(page))
        async with self.app.pool.acquire() as conn, conn.transaction():
            await self._require_private_authorized(conn, user_id, chat_id)
            if not await is_studio_enabled(conn, category):
                rows_spec = [
                    [{'label': 'Моя библиотека', 'action': 'NAV_LIBRARY', 'style': 'success'}],
                    [{'label': 'Назад', 'action': 'NAV_STUDIO', 'style': 'danger'}],
                ]
                markup = await self._build_markup(conn, user_id, chat_id, 'TG04', rows_spec)
                text = STUDIO_DISABLED_TEXT
                await self._send_screen(chat_id, text, markup)
                return {'screen': 'TG04', 'category': category, 'disabled': True, 'text': text}

            models = await list_eligible_models(conn, category)
            screen_id = {'image': 'TG10', 'video': 'TG20', 'audio': 'TG30', 'music': 'TG40'}[category]
            title = STUDIO_TITLES[category]
            if not models:
                text = f'{title}\n{EMPTY_MODELS_TEXT}'
                rows_spec = [[{'label': 'Назад', 'action': 'NAV_STUDIO', 'style': 'danger'}]]
                markup = await self._build_markup(conn, user_id, chat_id, screen_id, rows_spec)
                await self._send_screen(chat_id, text, markup)
                return {'screen': screen_id, 'category': category, 'models': [], 'text': text}

            total_pages = max(1, (len(models) + PAGE_SIZE - 1) // PAGE_SIZE)
            page = min(page, total_pages - 1)
            chunk = models[page * PAGE_SIZE:(page + 1) * PAGE_SIZE]
            header = f'{title}\nВыберите модель.'
            if total_pages > 1:
                header += f'\nСтраница {page + 1} из {total_pages}.'

            rows_spec: list[list[dict]] = [
                [{
                    'label': m['display_label'],
                    'action': 'MODEL_CARD',
                    'payload': {'category': category, 'binding_id': m['binding_id'], 'page': page},
                }]
                for m in chunk
            ]
            paging: list[dict] = []
            if page > 0:
                paging.append({
                    'label': '◀ Предыдущая',
                    'action': 'CAT_PAGE',
                    'payload': {'category': category, 'page': page - 1},
                })
            if page + 1 < total_pages:
                paging.append({
                    'label': 'Следующая ▶',
                    'action': 'CAT_PAGE',
                    'payload': {'category': category, 'page': page + 1},
                })
            if paging:
                rows_spec.append(paging)
            rows_spec.append([{'label': 'Назад', 'action': 'NAV_STUDIO', 'style': 'danger'}])

            markup = await self._build_markup(conn, user_id, chat_id, screen_id, rows_spec)
            await self._send_screen(chat_id, header, markup)
            return {
                'screen': screen_id,
                'category': category,
                'page': page,
                'total_pages': total_pages,
                'models': chunk,
                'text': header,
            }

    async def open_model_card(self, user_id: UUID, chat_id: int, category: str, binding_id: str, *, page: int = 0) -> dict:
        cat = _normalize_category(category)
        screen_id = {'image': 'TG11', 'video': 'TG21', 'audio': 'TG31', 'music': 'TG41'}[cat]
        async with self.app.pool.acquire() as conn, conn.transaction():
            await self._require_private_authorized(conn, user_id, chat_id)
            if not await is_studio_enabled(conn, cat):
                return await self._render_disabled_on_conn(conn, user_id, chat_id, cat)
            model = await self._resolve_model_for_user(conn, binding_id)
            schema = model.get('input_schema')
            preview = model.get('form_preview') or (build_form_preview(schema) if schema else None)
            inputs_parts = ['текстовый запрос']
            if preview and preview['fields']:
                inputs_parts.extend(f['label'] for f in preview['fields'])
            inputs_summary = ', '.join(inputs_parts)
            pricing_desc, _ = await _pricing_description(conn, UUID(model['binding_id']))
            purpose = STUDIO_PURPOSES[cat]
            text = (
                f"{model['display_label']}\n"
                f"{purpose}\n"
                f"Допустимые входы: {inputs_summary}.\n"
                f"Тарификация: {pricing_desc}."
            )
            rows_spec = [
                [{
                    'label': 'Выбрать модель',
                    'action': 'MODEL_SELECT',
                    'payload': {'category': cat, 'binding_id': model['binding_id'], 'page': page},
                    'style': 'success',
                }],
                [{
                    'label': 'Назад',
                    'action': 'CAT_PAGE',
                    'payload': {'category': cat, 'page': page},
                    'style': 'danger',
                }],
            ]
            markup = await self._build_markup(conn, user_id, chat_id, screen_id, rows_spec)
            await self._send_screen(chat_id, text, markup)
            return {'screen': screen_id, 'model': model, 'text': text}

    async def _render_disabled_on_conn(self, conn, user_id: UUID, chat_id: int, category: str) -> dict:
        rows_spec = [
            [{'label': 'Моя библиотека', 'action': 'NAV_LIBRARY', 'style': 'success'}],
            [{'label': 'Назад', 'action': 'NAV_STUDIO', 'style': 'danger'}],
        ]
        markup = await self._build_markup(conn, user_id, chat_id, 'TG04', rows_spec)
        await self._send_screen(chat_id, STUDIO_DISABLED_TEXT, markup)
        return {'screen': 'TG04', 'category': category, 'disabled': True, 'text': STUDIO_DISABLED_TEXT}

    # ------------------------------------------------------------------
    # R1-16.02: Dynamic draft composer, parameters & TG90 field editor
    # ------------------------------------------------------------------

    async def select_model(self, user_id: UUID, chat_id: int, category: str, binding_id: str, *, page: int = 0) -> dict:
        cat = _normalize_category(category)
        async with self.app.pool.acquire() as conn, conn.transaction():
            await self._require_private_authorized(conn, user_id, chat_id)
            if not await is_studio_enabled(conn, cat):
                return await self._render_disabled_on_conn(conn, user_id, chat_id, cat)
            model = await self._resolve_model_for_user(conn, binding_id)
            existing = await self._load_draft(conn, user_id, cat, for_update=True)
            same_model = existing is not None and str(existing['binding_id']) == model['binding_id']
            if not same_model:
                await self._cancel_draft_quote(conn, user_id, existing)
                defaults = _schema_defaults(model.get('input_schema'))
                cap_ver = _parse_uuid(model.get('capability_version'))
                if existing is None:
                    await conn.execute(
                        """INSERT INTO r116_studio_drafts(
                               id, user_id, category, binding_id, capability_version,
                               prompt, params, uploads, active_field, active_quote_id, revision, expires_at)
                           VALUES($1, $2, $3, $4, $5, '', $6::jsonb, '[]'::jsonb, 'prompt', NULL, 1,
                                  now() + interval '24 hours')""",
                        uuid4(), user_id, cat, UUID(model['binding_id']), cap_ver, _json_dumps(defaults),
                    )
                else:
                    await conn.execute(
                        """UPDATE r116_studio_drafts
                           SET binding_id=$3, capability_version=$4, prompt='',
                               params=$5::jsonb, uploads='[]'::jsonb, active_field='prompt',
                               active_quote_id=NULL, revision=revision+1,
                               updated_at=now(), expires_at=now() + interval '24 hours'
                           WHERE user_id=$1 AND category=$2""",
                        user_id, cat, UUID(model['binding_id']), cap_ver, _json_dumps(defaults),
                    )
            else:
                await conn.execute(
                    """UPDATE r116_studio_drafts
                       SET active_field='prompt', updated_at=now(), expires_at=now() + interval '24 hours'
                       WHERE user_id=$1 AND category=$2""",
                    user_id, cat,
                )
            draft = await self._load_draft(conn, user_id, cat)
            return await self._render_composer(conn, user_id, chat_id, cat, model, draft, page=page)

    async def _render_composer(
        self, conn, user_id: UUID, chat_id: int, category: str, model: dict, draft: dict, *, page: int = 0, notice: str | None = None
    ) -> dict:
        screen_id = {'image': 'TG12', 'video': 'TG22', 'audio': 'TG32', 'music': 'TG42'}[category]
        schema = model.get('input_schema')
        preview = model.get('form_preview') or (build_form_preview(schema) if schema else None)

        instructions: list[str] = ['Отправьте текстовое сообщение с запросом.']
        if preview and preview['has_files']:
            file_fields = [f for f in preview['fields'] if f['type'] == 'files']
            labels = ', '.join(f['label'] for f in file_fields)
            instructions.append(f'Разрешённые вложения ({labels}) можно отправить файлом или настроить в разделе «Параметры».')
        field_instructions = ' '.join(instructions)
        draft_summary = 'Текущий черновик: ' + _format_inputs_summary(draft['prompt'], draft['params'], schema) + '.'
        text = (
            f"{model['display_label']}\n"
            'Введите запрос и разрешённые материалы.\n'
            f'{field_instructions}\n'
            f'{draft_summary}'
        )
        if notice:
            text += f'\n\n{notice}'

        rows_spec = [
            [{
                'label': 'Параметры',
                'action': 'PARAM_LIST',
                'payload': {'category': category, 'page': page},
            }],
            [{
                'label': 'Рассчитать стоимость',
                'action': 'QUOTE_CREATE',
                'payload': {'category': category, 'page': page},
                'mutation': True,
                'expected_revision': draft['revision'],
                'style': 'success',
            }],
            [{
                'label': 'Очистить ввод',
                'action': 'INPUT_CLEAR',
                'payload': {'category': category, 'page': page},
                'mutation': True,
                'expected_revision': draft['revision'],
            }],
            [{
                'label': 'Назад',
                'action': 'MODEL_CARD',
                'payload': {'category': category, 'binding_id': model['binding_id'], 'page': page},
                'style': 'danger',
            }],
        ]
        markup = await self._build_markup(conn, user_id, chat_id, screen_id, rows_spec)
        await self._send_screen(chat_id, text, markup)
        return {'screen': screen_id, 'draft': draft, 'text': text}

    async def _render_params(
        self, conn, user_id: UUID, chat_id: int, category: str, model: dict, draft: dict, *, page: int = 0, notice: str | None = None
    ) -> dict:
        screen_id = {'image': 'TG13', 'video': 'TG23', 'audio': 'TG33', 'music': 'TG43'}[category]
        schema = model.get('input_schema')
        preview = model.get('form_preview') or (build_form_preview(schema) if schema else None)
        fields = preview['fields'] if preview else []

        if not fields:
            text = f"{model['display_label']} — параметры\n{NO_PARAMS_TEXT}"
        else:
            summary_lines = [
                f"• {f['label']}: {_format_value(draft['params'].get(f['name'], f.get('default')))}"
                for f in fields
            ]
            text = (
                f"{model['display_label']} — параметры\n"
                + '\n'.join(summary_lines)
                + '\nВыберите параметр.'
            )
        if notice:
            text += f'\n\n{notice}'

        rows_spec: list[list[dict]] = []
        for f in fields:
            cur = draft['params'].get(f['name'], f.get('default'))
            rows_spec.append([{
                'label': f"{f['label']}: {_format_value(cur)}",
                'action': 'PARAM_OPEN',
                'payload': {'category': category, 'field': f['name'], 'page': page, 'enum_page': 0},
            }])
        rows_spec.append([{
            'label': 'Готово',
            'action': 'COMPOSER_OPEN',
            'payload': {'category': category, 'page': page},
            'style': 'success',
        }])
        rows_spec.append([{
            'label': 'Назад',
            'action': 'COMPOSER_OPEN',
            'payload': {'category': category, 'page': page},
            'style': 'danger',
        }])
        markup = await self._build_markup(conn, user_id, chat_id, screen_id, rows_spec)
        await self._send_screen(chat_id, text, markup)
        return {'screen': screen_id, 'draft': draft, 'text': text}

    async def _render_field_editor(
        self,
        conn,
        user_id: UUID,
        chat_id: int,
        category: str,
        model: dict,
        draft: dict,
        field_name: str,
        *,
        page: int = 0,
        enum_page: int = 0,
        notice: str | None = None,
    ) -> dict:
        schema = model.get('input_schema')
        if not isinstance(schema, dict) or field_name not in schema.get('properties', {}):
            raise StaleHandleError(STALE_HANDLE_TEXT)
        spec = schema['properties'][field_name]
        label = spec.get('label') or spec.get('title') or field_name
        desc = spec.get('description') or 'Задайте значение параметра.'
        current_val = draft['params'].get(field_name, spec.get('default'))
        constraints = _describe_constraints(spec)
        text = (
            f'{label}\n'
            f'{desc}\n'
            f'Текущее значение: {_format_value(current_val)}.\n'
            f'Допустимо: {constraints}.'
        )
        ftype = spec['type']
        if ftype in ('string', 'integer', 'number'):
            text += '\nОтправьте новое значение обычным текстовым сообщением.'
        elif ftype == 'files':
            text += '\nОтправьте файл, фото, аудио или видео обычным сообщением.'
        if notice:
            text += f'\n\n{notice}'

        # Set active_field for message-based inputs so ordinary messages patch this field.
        if ftype in ('string', 'integer', 'number', 'files'):
            await conn.execute(
                'UPDATE r116_studio_drafts SET active_field=$3, updated_at=now() WHERE user_id=$1 AND category=$2',
                user_id, category, field_name,
            )

        rows_spec: list[list[dict]] = []
        if ftype == 'enum':
            values = list(spec.get('values') or [])
            total_pages = max(1, (len(values) + ENUM_PAGE_SIZE - 1) // ENUM_PAGE_SIZE)
            ep = max(0, min(int(enum_page), total_pages - 1))
            chunk = values[ep * ENUM_PAGE_SIZE:(ep + 1) * ENUM_PAGE_SIZE]
            for idx, val in enumerate(chunk, start=ep * ENUM_PAGE_SIZE):
                mark = ' ✓' if current_val == val and type(current_val) is type(val) else ''
                rows_spec.append([{
                    'label': f'{val}{mark}',
                    'action': 'PARAM_SET',
                    'payload': {'category': category, 'field': field_name, 'value_index': idx, 'page': page},
                    'mutation': True,
                    'expected_revision': draft['revision'],
                }])
            paging: list[dict] = []
            if ep > 0:
                paging.append({
                    'label': '◀ Предыдущая',
                    'action': 'PARAM_OPEN',
                    'payload': {'category': category, 'field': field_name, 'page': page, 'enum_page': ep - 1},
                })
            if ep + 1 < total_pages:
                paging.append({
                    'label': 'Следующая ▶',
                    'action': 'PARAM_OPEN',
                    'payload': {'category': category, 'field': field_name, 'page': page, 'enum_page': ep + 1},
                })
            if paging:
                rows_spec.append(paging)
        elif ftype == 'boolean':
            rows_spec.append([{
                'label': 'Да' + (' ✓' if current_val is True else ''),
                'action': 'PARAM_SET',
                'payload': {'category': category, 'field': field_name, 'bool_value': True, 'page': page},
                'mutation': True,
                'expected_revision': draft['revision'],
            }])
            rows_spec.append([{
                'label': 'Нет' + (' ✓' if current_val is False else ''),
                'action': 'PARAM_SET',
                'payload': {'category': category, 'field': field_name, 'bool_value': False, 'page': page},
                'mutation': True,
                'expected_revision': draft['revision'],
            }])

        is_required = field_name in schema.get('required', [])
        if (not is_required or 'default' in spec) and ftype != 'boolean':
            rows_spec.append([{
                'label': 'Сбросить',
                'action': 'PARAM_RESET',
                'payload': {'category': category, 'field': field_name, 'page': page},
                'mutation': True,
                'expected_revision': draft['revision'],
            }])
        rows_spec.append([{
            'label': 'Назад',
            'action': 'PARAM_LIST',
            'payload': {'category': category, 'page': page},
            'style': 'danger',
        }])

        markup = await self._build_markup(conn, user_id, chat_id, 'TG90', rows_spec)
        await self._send_screen(chat_id, text, markup)
        return {'screen': 'TG90', 'field': field_name, 'text': text}

    async def _patch_param_value(
        self, conn, user_id: UUID, category: str, model: dict, draft: dict, field_name: str, value, *, reset: bool = False
    ) -> dict:
        schema = model.get('input_schema')
        if not isinstance(schema, dict) or field_name not in schema.get('properties', {}):
            raise StaleHandleError(STALE_HANDLE_TEXT)
        spec = schema['properties'][field_name]
        label = spec.get('label') or spec.get('title') or field_name

        new_params = deepcopy(draft['params'])
        if reset:
            if 'default' in spec:
                new_params[field_name] = deepcopy(spec['default'])
            else:
                new_params.pop(field_name, None)
        else:
            new_params[field_name] = value

        # Validate the patched field and incompatibility rules via shared R1-14 validator.
        try:
            clean_schema = validate_r14_schema(schema)
            # Validate partially filled draft without failing on OTHER missing required fields yet,
            # while strictly enforcing bounds, enum, MIME, size, count, and incompatible_with!
            partial_schema = deepcopy(clean_schema)
            partial_schema['required'] = [k for k in clean_schema['required'] if k == field_name and not reset]
            for k, sp in partial_schema['properties'].items():
                if sp['type'] == 'files' and k != field_name:
                    sp['required_file'] = False
                    sp['min_count'] = 0
            await validate_submission_inputs(
                conn,
                self.app.cfg,
                user_id,
                partial_schema,
                new_params,
                upload_resolver=resolve_studio_upload,
            )
        except Rejected as err:
            raise StudioError(f'Не удалось принять {label}: {_scrub(str(err))}.', code='INVALID_PARAM') from None

        await self._cancel_draft_quote(conn, user_id, draft)
        await conn.execute(
            """UPDATE r116_studio_drafts
               SET params=$3::jsonb, active_field='prompt', active_quote_id=NULL,
                   revision=revision+1, updated_at=now(), expires_at=now() + interval '24 hours'
               WHERE user_id=$1 AND category=$2""",
            user_id, category, _json_dumps(new_params),
        )
        return await self._load_draft(conn, user_id, category)

    # ------------------------------------------------------------------
    # Inbound text & media message handler (ordinary chat messages)
    # ------------------------------------------------------------------

    async def _download_message_media(self, message) -> tuple[bytes, str] | None:
        file_id = None
        filename = 'upload'
        if getattr(message, 'photo', None):
            photo = message.photo[-1]
            file_id = photo.file_id
            filename = 'photo.jpg'
        elif getattr(message, 'document', None):
            file_id = message.document.file_id
            filename = message.document.file_name or 'document'
        elif getattr(message, 'video', None):
            file_id = message.video.file_id
            filename = message.video.file_name or 'video.mp4'
        elif getattr(message, 'audio', None):
            file_id = message.audio.file_id
            filename = message.audio.file_name or 'audio.mp3'
        elif getattr(message, 'voice', None):
            file_id = message.voice.file_id
            filename = 'voice.ogg'
        if not file_id:
            return None

        if self.file_downloader is not None:
            raw = await self.file_downloader(file_id, message)
            return bytes(raw), filename

        tg_file = await self.app.bot.get_file(file_id)
        buf = io.BytesIO()
        await self.app.bot.download_file(tg_file.file_path, destination=buf)
        return buf.getvalue(), filename

    async def handle_message(self, user_id: UUID, chat_id: int, message, *, update_id: int | None = None) -> bool:
        """Consume ordinary private-chat text/media input when a studio draft is awaiting input."""
        if getattr(message, 'chat', None) is not None:
            if message.chat.type != 'private' or message.chat.id != chat_id:
                return False
        text = getattr(message, 'text', None)
        if isinstance(text, str) and text.lstrip().startswith('/'):
            return False

        async with self.app.pool.acquire() as conn, conn.transaction():
            await self._require_private_authorized(conn, user_id, chat_id)
            row = await conn.fetchrow(
                """SELECT id, user_id, category, binding_id, capability_version, prompt,
                          params, uploads, active_field, active_quote_id, revision,
                          updated_at, expires_at
                   FROM r116_studio_drafts
                   WHERE user_id=$1 AND active_field IS NOT NULL AND expires_at > now()
                   ORDER BY updated_at DESC
                   LIMIT 1
                   FOR UPDATE""",
                user_id,
            )
            if row is None or row['binding_id'] is None:
                return False

            draft = {
                **dict(row),
                'params': _decode(row['params']) or {},
                'uploads': _decode(row['uploads']) or [],
            }
            category = draft['category']
            if not await is_studio_enabled(conn, category):
                await self._render_disabled_on_conn(conn, user_id, chat_id, category)
                return True

            model = await self._resolve_model_for_user(conn, draft['binding_id'])
            schema = model.get('input_schema')
            active_field = draft['active_field']

            has_media = any(
                getattr(message, attr, None) is not None
                for attr in ('photo', 'document', 'video', 'audio', 'voice')
            )

            # Route media uploaded on composer screen to first files field if schema has one.
            target_field = active_field
            if active_field == 'prompt' and has_media and isinstance(schema, dict):
                file_field = next(
                    (k for k, sp in schema.get('properties', {}).items() if sp.get('type') == 'files'),
                    None,
                )
                if file_field is not None:
                    target_field = file_field

            if target_field == 'prompt':
                raw_text = (getattr(message, 'text', None) or getattr(message, 'caption', None) or '').strip()
                if not raw_text or len(raw_text) > PROMPT_MAX_LEN or '\x00' in raw_text:
                    notice = f'Не удалось принять Запрос: укажите текст от 1 до {PROMPT_MAX_LEN} символов.'
                    await self._render_composer(conn, user_id, chat_id, category, model, draft, notice=notice)
                    return True
                await self._cancel_draft_quote(conn, user_id, draft)
                await conn.execute(
                    """UPDATE r116_studio_drafts
                       SET prompt=$3, active_quote_id=NULL, revision=revision+1,
                           updated_at=now(), expires_at=now() + interval '24 hours'
                       WHERE user_id=$1 AND category=$2""",
                    user_id, category, raw_text,
                )
                updated = await self._load_draft(conn, user_id, category)
                await self._render_composer(conn, user_id, chat_id, category, model, updated)
                return True

            # Dynamic schema field input (string, integer, number, boolean, enum, or files).
            if not isinstance(schema, dict) or target_field not in schema.get('properties', {}):
                await conn.execute(
                    "UPDATE r116_studio_drafts SET active_field='prompt' WHERE user_id=$1 AND category=$2",
                    user_id, category,
                )
                return False

            spec = schema['properties'][target_field]
            label = spec.get('label') or spec.get('title') or target_field
            ftype = spec['type']

            try:
                if ftype == 'files':
                    if not has_media:
                        raise StudioError(f'Не удалось принять {label}: отправьте поддерживаемый файл.')
                    downloaded = await self._download_message_media(message)
                    if downloaded is None or not downloaded[0]:
                        raise StudioError(f'Не удалось принять {label}: пустой файл.')
                    raw_bytes, filename = downloaded
                    max_size = min(int(spec.get('max_size_bytes', MAX_FILE_BYTES)), MAX_FILE_BYTES)
                    if len(raw_bytes) > max_size:
                        raise StudioError(f'Не удалось принять {label}: размер файла превышает допустимый лимит.')
                    # Server-side magic-byte MIME check; never trust filename or client MIME.
                    detected = media_type(raw_bytes)
                    allowed_mimes = set(spec.get('allowed_mime') or ()) & SAFE_MIME_ALLOWLIST
                    if detected not in allowed_mimes:
                        raise StudioError(
                            f'Не удалось принять {label}: фактический формат файла не соответствует разрешённым.'
                        )
                    current_files = list(draft['params'].get(target_field) or [])
                    max_count = int(spec.get('max_count', 1))
                    if len(current_files) >= max_count:
                        raise StudioError(f'Не удалось принять {label}: превышено максимальное число файлов ({max_count}).')
                    upload_id = uuid4()
                    digest = hashlib.sha256(raw_bytes).hexdigest()
                    await conn.execute(
                        """INSERT INTO r116_studio_uploads(
                               id, user_id, draft_id, field_name, detected_mime,
                               byte_size, sha256, filename, payload, expires_at)
                           VALUES($1, $2, $3, $4, $5, $6, $7, $8, $9, now() + interval '24 hours')""",
                        upload_id, user_id, draft['id'], target_field, detected,
                        len(raw_bytes), digest, filename[:120], raw_bytes,
                    )
                    new_list = [*current_files, f'r116:{upload_id}']
                    updated = await self._patch_param_value(conn, user_id, category, model, draft, target_field, new_list)
                    # Also capture caption as prompt if user attached caption on TG12.
                    caption_text = (getattr(message, 'caption', None) or '').strip()
                    if active_field == 'prompt' and caption_text and len(caption_text) <= PROMPT_MAX_LEN and '\x00' not in caption_text:
                        await conn.execute(
                            'UPDATE r116_studio_drafts SET prompt=$3, updated_at=now() WHERE user_id=$1 AND category=$2',
                            user_id, category, caption_text,
                        )
                        updated = await self._load_draft(conn, user_id, category)
                    if active_field == 'prompt':
                        await self._render_composer(conn, user_id, chat_id, category, model, updated)
                    else:
                        await self._render_params(conn, user_id, chat_id, category, model, updated)
                    return True

                raw_text = (getattr(message, 'text', None) or '').strip()
                if not raw_text:
                    raise StudioError(f'Не удалось принять {label}: отправьте текстовое значение.')
                if ftype == 'integer':
                    try:
                        parsed_val = int(raw_text)
                    except ValueError:
                        raise StudioError(f'Не удалось принять {label}: ожидается целое число.') from None
                elif ftype == 'number':
                    try:
                        parsed_val = float(raw_text.replace(',', '.'))
                    except ValueError:
                        raise StudioError(f'Не удалось принять {label}: ожидается число.') from None
                elif ftype == 'boolean':
                    low = raw_text.lower()
                    if low in ('да', 'yes', 'true', '1'):
                        parsed_val = True
                    elif low in ('нет', 'no', 'false', '0'):
                        parsed_val = False
                    else:
                        raise StudioError(f'Не удалось принять {label}: выберите Да или Нет.')
                elif ftype == 'enum':
                    matched = next((v for v in spec.get('values', ()) if str(v) == raw_text), None)
                    if matched is None:
                        raise StudioError(f'Не удалось принять {label}: значение отсутствует в списке.')
                    parsed_val = matched
                else:
                    parsed_val = raw_text

                updated = await self._patch_param_value(conn, user_id, category, model, draft, target_field, parsed_val)
                await self._render_params(conn, user_id, chat_id, category, model, updated)
                return True
            except StudioError as err:
                # Preserve last valid draft and zero ledger mutations on validation failure.
                if active_field == 'prompt':
                    await self._render_composer(conn, user_id, chat_id, category, model, draft, notice=str(err))
                else:
                    await self._render_field_editor(
                        conn, user_id, chat_id, category, model, draft, target_field, notice=str(err),
                    )
                return True

    # ------------------------------------------------------------------
    # R1-16.03: Server quote preview & confirmation (TG14/24/34/44)
    # ------------------------------------------------------------------

    async def _create_and_render_quote(
        self, user_id: UUID, chat_id: int, category: str, *, page: int = 0, expected_revision: int | None = None
    ) -> dict:
        cat = _normalize_category(category)
        screen_id = {'image': 'TG14', 'video': 'TG24', 'audio': 'TG34', 'music': 'TG44'}[cat]

        async with self.app.pool.acquire() as conn:
            await self._require_private_authorized(conn, user_id, chat_id)
            if not await is_studio_enabled(conn, cat):
                async with conn.transaction():
                    return await self._render_disabled_on_conn(conn, user_id, chat_id, cat)
            draft = await self._load_draft(conn, user_id, cat)
            if draft is None or draft['binding_id'] is None:
                raise StaleHandleError(STALE_HANDLE_TEXT)
            if expected_revision is not None and draft['revision'] != expected_revision:
                raise StaleHandleError(STALE_HANDLE_TEXT)
            model = await self._resolve_model_for_user(conn, draft['binding_id'])
            schema = model.get('input_schema')
            prompt = (draft['prompt'] or '').strip()
            if not prompt:
                async with conn.transaction():
                    return await self._render_composer(
                        conn, user_id, chat_id, cat, model, draft, page=page,
                        notice='Заполните поле: Запрос.',
                    )

            params_to_send = deepcopy(draft['params'])
            if schema is not None:
                # Check explicit missing required fields with clear Russian label message.
                for req_key in schema.get('required', []):
                    if req_key not in params_to_send or params_to_send[req_key] in (None, ''):
                        sp = schema['properties'].get(req_key, {})
                        lbl = sp.get('label') or sp.get('title') or req_key
                        async with conn.transaction():
                            return await self._render_composer(
                                conn, user_id, chat_id, cat, model, draft, page=page,
                                notice=f'Заполните поле: {lbl}.',
                            )
                for key, sp in schema.get('properties', {}).items():
                    if sp.get('type') == 'files':
                        min_c = max(sp.get('min_count', 0), 1 if sp.get('required_file') else 0)
                        cur = params_to_send.get(key) or []
                        if min_c > 0 and len(cur) < min_c:
                            lbl = sp.get('label') or sp.get('title') or key
                            async with conn.transaction():
                                return await self._render_composer(
                                    conn, user_id, chat_id, cat, model, draft, page=page,
                                    notice=f'Заполните поле: {lbl}.',
                                )
                try:
                    normalized_params = normalize_inputs(schema, params_to_send)
                    await validate_submission_inputs(
                        conn,
                        self.app.cfg,
                        user_id,
                        schema,
                        params_to_send,
                        upload_resolver=resolve_studio_upload,
                    )
                except Rejected as err:
                    async with conn.transaction():
                        return await self._render_composer(
                            conn, user_id, chat_id, cat, model, draft, page=page,
                            notice=_scrub(str(err)),
                        )
            else:
                normalized_params = params_to_send

            request = Request(
                provider=model['provider'],
                model=model['model_id'],
                operation=model['operation'],
                title=model['display_label'],
                prompt=prompt,
                params=normalized_params,
            )
            await enforce_launch_allowed(conn, request)
            _, billing_unit = await _pricing_description(conn, UUID(model['binding_id']))

        # Call authoritative Pricing.quote() (ZERO reserve!).
        try:
            quote = await self.app.pricing.quote(user_id, request)
        except (PriceUnavailable, PricingError):
            async with self.app.pool.acquire() as conn, conn.transaction():
                rows_spec = [
                    [{'label': 'Изменить параметры', 'action': 'PARAM_LIST', 'payload': {'category': cat, 'page': page}}],
                    [{'label': 'Назад', 'action': 'COMPOSER_OPEN', 'payload': {'category': cat, 'page': page}, 'style': 'danger'}],
                ]
                markup = await self._build_markup(conn, user_id, chat_id, screen_id, rows_spec)
                await self._send_screen(chat_id, UNKNOWN_PRICE_TEXT, markup)
                return {'screen': screen_id, 'price_available': False, 'text': UNKNOWN_PRICE_TEXT}

        async with self.app.pool.acquire() as conn, conn.transaction():
            await conn.execute(
                """UPDATE r116_studio_drafts
                   SET active_quote_id=$3, active_field=NULL, updated_at=now(),
                       expires_at=now() + interval '24 hours'
                   WHERE user_id=$1 AND category=$2""",
                user_id, cat, quote.id,
            )
            qmeta = await conn.fetchrow(
                'SELECT expires_at FROM task_price_quotes WHERE id=$1 AND user_id=$2',
                quote.id, user_id,
            )
            if cat == 'music' and hasattr(self.app, 'music') and self.app.music.owner(chat_id):
                bal_row = await self.app.music.balance(user_id, conn)
                available = int(bal_row['available']) if bal_row else 0
            else:
                available = int(await conn.fetchval(
                    "SELECT COALESCE(available, 0) FROM wallets WHERE user_id=$1 AND mode='live'",
                    user_id,
                ) or 0)

            total = int(quote.price['total'])
            input_summary = _format_inputs_summary(prompt, normalized_params, schema)
            price_str = total_text(quote.price)
            balance_str = f'{display(available)} {BOT_UNIT}'
            expires_str = _format_ts(qmeta['expires_at'] if qmeta else None)

            text = format_quote_confirmation(
                model_name=model['display_label'],
                input_summary=input_summary,
                billing_unit=billing_unit,
                price_text=price_str,
                balance_text=balance_str,
                expires_at_text=expires_str,
            )

            insufficient = available < total
            if insufficient:
                text += f'\n\n{INSUFFICIENT_FUNDS_TEXT}'
                rows_spec = [
                    [{'label': 'Пополнить баланс', 'action': 'NAV_TOPUP', 'style': 'success'}],
                    [{
                        'label': 'Изменить параметры',
                        'action': 'QUOTE_EDIT_PARAMS',
                        'payload': {'category': cat, 'quote_id': str(quote.id), 'page': page},
                    }],
                    [{
                        'label': 'Назад',
                        'action': 'QUOTE_CANCEL',
                        'payload': {'category': cat, 'quote_id': str(quote.id), 'page': page},
                        'style': 'danger',
                    }],
                ]
            else:
                rows_spec = [
                    [{
                        'label': 'Подтвердить',
                        'action': 'JOB_CONFIRM',
                        'payload': {'category': cat, 'quote_id': str(quote.id), 'page': page},
                        'mutation': True,
                        'idempotency_key': uuid4(),
                        'style': 'success',
                    }],
                    [{
                        'label': 'Изменить параметры',
                        'action': 'QUOTE_EDIT_PARAMS',
                        'payload': {'category': cat, 'quote_id': str(quote.id), 'page': page},
                    }],
                    [{
                        'label': 'Отменить',
                        'action': 'QUOTE_CANCEL',
                        'payload': {'category': cat, 'quote_id': str(quote.id), 'page': page},
                    }],
                    [{
                        'label': 'Назад',
                        'action': 'QUOTE_CANCEL',
                        'payload': {'category': cat, 'quote_id': str(quote.id), 'page': page},
                        'style': 'danger',
                    }],
                ]
            markup = await self._build_markup(conn, user_id, chat_id, screen_id, rows_spec)
            await self._send_screen(chat_id, text, markup)
            return {
                'screen': screen_id,
                'quote_id': str(quote.id),
                'insufficient_funds': insufficient,
                'text': text,
            }

    # ------------------------------------------------------------------
    # R1-16.03..05: Idempotent confirm, status, refresh, cancel & result
    # ------------------------------------------------------------------

    async def _confirm_quote(
        self,
        user_id: UUID,
        chat_id: int,
        handle: dict,
        *,
        update_id: int | None = None,
    ) -> dict:
        payload = handle['payload']
        cat = _normalize_category(payload.get('category', 'image'))
        qid = _parse_uuid(payload.get('quote_id'))
        page = int(payload.get('page', 0))
        if qid is None:
            raise StaleHandleError(STALE_HANDLE_TEXT)
        ikey = handle['idempotency_key'] or uuid4()

        # 1. Fast durable idempotency check: duplicate confirm returns single job with 0 extra reserve/capture.
        async with self.app.pool.acquire() as conn, conn.transaction():
            await self._require_private_authorized(conn, user_id, chat_id)
            await conn.execute('SELECT pg_advisory_xact_lock(hashtextextended($1, 116))', f'{user_id}:{qid}')
            receipt = await conn.fetchrow(
                """SELECT quote_id, job_ref, category FROM r116_confirm_receipts
                   WHERE user_id=$1 AND (quote_id=$2 OR idempotency_key=$3)""",
                user_id, qid, ikey,
            )
            if receipt is not None:
                return await self._render_job_status_on_conn(
                    conn, user_id, chat_id, receipt['quote_id'], page=page,
                )

            qrow = await conn.fetchrow(
                """SELECT id, provider, model_id, operation, request, price, state,
                          (expires_at <= clock_timestamp()) AS expired
                   FROM task_price_quotes
                   WHERE id=$1 AND user_id=$2
                   FOR UPDATE""",
                qid, user_id,
            )
            if qrow is None:
                raise StudioNotFoundError(NOT_FOUND_TEXT)
            if qrow['state'] == 'accepted':
                req = _decode(qrow['request']) or {}
                await conn.execute(
                    """INSERT INTO r116_confirm_receipts(
                           user_id, quote_id, idempotency_key, category, job_ref, binding_id, model_title)
                       VALUES($1, $2, $3, $4, $5, $6, $7)
                       ON CONFLICT DO NOTHING""",
                    user_id, qid, ikey, cat, str(qid),
                    _parse_uuid((req.get('routing_snapshot') or {}).get('binding_id')),
                    req.get('title') or qrow['model_id'],
                )
                return await self._render_job_status_on_conn(conn, user_id, chat_id, qid, page=page)

            if qrow['state'] != 'pending' or qrow['expired']:
                if qrow['state'] == 'pending' and qrow['expired']:
                    await conn.execute("UPDATE task_price_quotes SET state='superseded' WHERE id=$1", qid)
                return await self._render_expired_quote_on_conn(conn, user_id, chat_id, cat, page=page)

            # Re-verify studio/route switches BEFORE any reserve.
            req_dict = _decode(qrow['request']) or {}
            price_dict = _decode(qrow['price']) or {}
            request_obj = Request(**req_dict)
            try:
                await enforce_launch_allowed(conn, request_obj)
            except RoutingError as err:
                if err.code == 'STUDIO_DISABLED':
                    return await self._render_disabled_on_conn(conn, user_id, chat_id, cat)
                raise StudioError(_scrub(err.message), code=err.code) from None

            # Pre-check balance to show TG14 insufficient guidance cleanly with 0 financial mutation.
            total = int(price_dict.get('total', 0))
            if cat == 'music' and hasattr(self.app, 'music') and self.app.music.owner(chat_id):
                bal = await self.app.music.balance(user_id, conn)
                if total > int(bal['available'] if bal else 0):
                    return await self._render_insufficient_on_conn(conn, user_id, chat_id, cat, qid, page=page)
            else:
                try:
                    await check_task_balance(conn, user_id, total)
                except Rejected as err:
                    if 'Недостаточно' in str(err):
                        return await self._render_insufficient_on_conn(conn, user_id, chat_id, cat, qid, page=page)
                    raise

        # 2. Execute authoritative confirm + reserve + dispatch via existing launch pipeline.
        effective_update_id = int(update_id) if update_id is not None else (int(ikey.int % (2**62 - 1)) + 1)
        try:
            accepted, result = await self._dispatch_confirmed_quote(
                user_id, chat_id, cat, qid, request_obj, effective_update_id,
            )
        except Rejected as err:
            if 'Недостаточно' in str(err):
                async with self.app.pool.acquire() as conn, conn.transaction():
                    return await self._render_insufficient_on_conn(conn, user_id, chat_id, cat, qid, page=page)
            # If the provider returned UnknownOutcome/timeout or refusal after accept, show durable job status!
            async with self.app.pool.acquire() as conn, conn.transaction():
                q_after = await conn.fetchval(
                    'SELECT state FROM task_price_quotes WHERE id=$1 AND user_id=$2',
                    qid, user_id,
                )
                if q_after == 'accepted':
                    await self._record_confirm_receipt(conn, user_id, qid, ikey, cat, request_obj)
                    return await self._render_job_status_on_conn(
                        conn, user_id, chat_id, qid, page=page, notice=_scrub(str(err)),
                    )
            raise

        if not accepted:
            # Never auto-charge on a repriced/expired quote; require explicit re-quote confirmation.
            async with self.app.pool.acquire() as conn, conn.transaction():
                return await self._render_expired_quote_on_conn(conn, user_id, chat_id, cat, page=page)

        async with self.app.pool.acquire() as conn, conn.transaction():
            await self._record_confirm_receipt(conn, user_id, qid, ikey, cat, request_obj)
            await conn.execute(
                """UPDATE r116_callback_handles
                   SET consumed_at=COALESCE(consumed_at, now()),
                       result_ref=$2::jsonb
                   WHERE token=$1""",
                handle['token'], _json_dumps({'quote_id': str(qid), 'category': cat}),
            )
            await conn.execute(
                """UPDATE r116_studio_drafts
                   SET active_quote_id=NULL, active_field=NULL, updated_at=now()
                   WHERE user_id=$1 AND category=$2 AND active_quote_id=$3""",
                user_id, cat, qid,
            )
            return await self._render_job_status_on_conn(conn, user_id, chat_id, qid, page=page)

    async def _record_confirm_receipt(self, conn, user_id: UUID, quote_id: UUID, ikey: UUID, category: str, request_obj: Request) -> None:
        rs = request_obj.routing_snapshot if isinstance(request_obj.routing_snapshot, dict) else {}
        await conn.execute(
            """INSERT INTO r116_confirm_receipts(
                   user_id, quote_id, idempotency_key, category, job_ref, binding_id, model_title)
               VALUES($1, $2, $3, $4, $5, $6, $7)
               ON CONFLICT DO NOTHING""",
            user_id,
            quote_id,
            ikey,
            category,
            str(quote_id),
            _parse_uuid(rs.get('binding_id')),
            request_obj.title or request_obj.model,
        )

    async def _dispatch_confirmed_quote(
        self, user_id: UUID, chat_id: int, category: str, quote_id: UUID, request_obj: Request, update_id: int
    ) -> tuple[bool, object]:
        # Music category uses MusicPilot when configured for clodex/registered music pilot;
        # otherwise falls back to unified Pricing.confirm + adapter execution for synthetic/general music adapters.
        if category == 'music':
            from .clodex_music import MusicPilot
            pilot = self.app.providers.launches.get(request_obj.provider)
            if not isinstance(pilot, MusicPilot) and request_obj.provider == 'clodex':
                pilot = getattr(self.app, 'music', None)
            if isinstance(pilot, MusicPilot) and pilot.owner(chat_id):
                _, accepted = await pilot.confirm(
                    self.app.pricing,
                    user_id,
                    chat_id,
                    quote_id,
                    update_id,
                    lambda: self.app.has_admin_session(chat_id),
                )
                return accepted, None
            # General/synthetic music execution adapter using Pricing.confirm + task_dispatch + reserve_task_tokens.
            adapter = self.app.providers.launches.get(request_obj.provider)
            if adapter is None:
                raise StudioError('Агрегатор недоступен.', code='PROVIDER_UNAVAILABLE')
            return await self._confirm_via_adapter(user_id, chat_id, quote_id, update_id, adapter)

        # Standard image, video, audio categories go directly through TaskLaunch.confirm!
        from contextlib import asynccontextmanager

        @asynccontextmanager
        async def _noop_progress(_req):
            yield

        progress_factory = (
            (lambda req: self.app.progress.track(chat_id, req.title, req.operation))
            if hasattr(self.app, 'progress') and self.app.progress is not None
            else _noop_progress
        )
        background_cb = (
            (lambda req, kind, job: self.app.progress.start(chat_id, req.title, req.operation, **{kind + '_id': job}))
            if hasattr(self.app, 'progress') and self.app.progress is not None
            else (lambda _req, _kind, _job: asyncio.sleep(0))
        )

        def _defer(quote, run):
            task = asyncio.create_task(run())
            if hasattr(self.app, 'running_tasks'):
                self.app.running_tasks.add(task)
                task.add_done_callback(self.app.running_tasks.discard)

        _, accepted, result = await self.app.launch.confirm(
            user_id,
            chat_id,
            quote_id,
            update_id,
            progress=progress_factory,
            background=background_cb,
            defer=_defer if self.defer_dispatch else None,
        )
        return accepted, result

    async def _confirm_via_adapter(self, user_id: UUID, chat_id: int, quote_id: UUID, update_id: int, adapter):
        from .model_capabilities import validate_pinned
        from .model_policy import admitted
        from .providers import UnknownOutcome
        from .submission import ProviderRefused
        from .task_wallet import reserve_task_tokens

        pool = self.app.pool
        prepared = None

        async def validate(conn, request):
            await enforce_launch_allowed(conn, request)
            if not await admitted(conn, request.provider, request.model, request.operation):
                raise Rejected('Модель не допущена к этой операции.')
            await validate_pinned(conn, request, user=user_id, cfg=self.app.cfg)

        async def prepare(conn, quote):
            nonlocal prepared
            await self.app.launch.authorize_request(conn, user_id, chat_id, quote.request)
            prepared = await adapter.prepare(conn, user_id, chat_id, quote, update_id)
            await conn.execute("INSERT INTO task_dispatch VALUES($1, 'pending', false)", quote.id)
            await reserve_task_tokens(conn, user_id, quote.id, int(quote.price['total']))

        quote, accepted = await self.app.pricing.confirm(
            user_id, quote_id, update_id, prepare, live_wallet=True, validate=validate,
        )
        if not accepted:
            return False, None

        async def run():
            claimed = await pool.fetchval(
                "UPDATE task_dispatch SET state='dispatching' WHERE quote_id=$1 AND state='pending' RETURNING quote_id",
                quote.id,
            )
            if not claimed:
                return None
            try:
                res = await adapter.run(user_id, quote, update_id, prepared, None)
            except Exception as error:
                is_refusal = isinstance(error, ProviderRefused) and not isinstance(error, UnknownOutcome)
                state = 'rejected' if is_refusal else 'uncertain'
                async with pool.acquire() as conn, conn.transaction():
                    await conn.execute('UPDATE task_dispatch SET state=$2 WHERE quote_id=$1', quote.id, state)
                    await settle_task_tokens(conn, quote.id)
                raise
            kind = adapter.background(quote.request.operation)
            async with pool.acquire() as conn, conn.transaction():
                await conn.execute(
                    'UPDATE task_dispatch SET state=$2 WHERE quote_id=$1',
                    quote.id, 'delegated' if kind else 'completed',
                )
                await settle_task_tokens(conn, quote.id)
            return res

        if self.defer_dispatch:
            task = asyncio.create_task(run())
            if hasattr(self.app, 'running_tasks'):
                self.app.running_tasks.add(task)
                task.add_done_callback(self.app.running_tasks.discard)
            return True, None
        return True, await run()

    async def _render_expired_quote_on_conn(self, conn, user_id: UUID, chat_id: int, category: str, *, page: int = 0) -> dict:
        screen_id = {'image': 'TG14', 'video': 'TG24', 'audio': 'TG34', 'music': 'TG44'}[category]
        rows_spec = [
            [{
                'label': 'Рассчитать стоимость',
                'action': 'QUOTE_CREATE',
                'payload': {'category': category, 'page': page},
                'mutation': True,
                'style': 'success',
            }],
            [{
                'label': 'Назад',
                'action': 'COMPOSER_OPEN',
                'payload': {'category': category, 'page': page},
                'style': 'danger',
            }],
        ]
        markup = await self._build_markup(conn, user_id, chat_id, screen_id, rows_spec)
        await self._send_screen(chat_id, EXPIRED_QUOTE_TEXT, markup)
        return {'screen': screen_id, 'expired': True, 'text': EXPIRED_QUOTE_TEXT}

    async def _render_insufficient_on_conn(
        self, conn, user_id: UUID, chat_id: int, category: str, quote_id: UUID, *, page: int = 0
    ) -> dict:
        screen_id = {'image': 'TG14', 'video': 'TG24', 'audio': 'TG34', 'music': 'TG44'}[category]
        rows_spec = [
            [{'label': 'Пополнить баланс', 'action': 'NAV_TOPUP', 'style': 'success'}],
            [{
                'label': 'Изменить параметры',
                'action': 'QUOTE_EDIT_PARAMS',
                'payload': {'category': category, 'quote_id': str(quote_id), 'page': page},
            }],
            [{
                'label': 'Назад',
                'action': 'QUOTE_CANCEL',
                'payload': {'category': category, 'quote_id': str(quote_id), 'page': page},
                'style': 'danger',
            }],
        ]
        markup = await self._build_markup(conn, user_id, chat_id, screen_id, rows_spec)
        await self._send_screen(chat_id, INSUFFICIENT_FUNDS_TEXT, markup)
        return {'screen': screen_id, 'insufficient_funds': True, 'text': INSUFFICIENT_FUNDS_TEXT}

    async def render_job_status(
        self, user_id: UUID, chat_id: int, quote_id: UUID | str, *, page: int = 0, notice: str | None = None
    ) -> dict:
        async with self.app.pool.acquire() as conn, conn.transaction():
            await self._require_private_authorized(conn, user_id, chat_id)
            return await self._render_job_status_on_conn(conn, user_id, chat_id, quote_id, page=page, notice=notice)

    async def _render_job_status_on_conn(
        self, conn, user_id: UUID, chat_id: int, quote_id: UUID | str, *, page: int = 0, notice: str | None = None
    ) -> dict:
        status = await read_job_status(conn, user_id, quote_id)
        cat = status['category']
        screen_id = {'image': 'TG15', 'video': 'TG25', 'audio': 'TG35', 'music': 'TG45'}[cat]
        text = (
            f"Задание {status['public_ref']}\n"
            f"Модель: {status['model_name']}.\n"
            f"Статус: {status['localized_state']}.\n"
            f"{status['explanation']}"
        )
        if notice:
            text += f'\n\n{_scrub(notice)}'

        rows_spec: list[list[dict]] = [
            [{
                'label': 'Обновить статус',
                'action': 'JOB_REFRESH',
                'payload': {'quote_id': status['quote_id'], 'page': page},
            }],
        ]
        if status['cancel_allowed']:
            rows_spec.append([{
                'label': 'Отменить задание',
                'action': 'JOB_CANCEL_PREVIEW',
                'payload': {'quote_id': status['quote_id'], 'page': page},
                'style': 'danger',
            }])
        if status['state'] == 'succeeded':
            rows_spec.append([{
                'label': 'Открыть результат',
                'action': 'RESULT_OPEN',
                'payload': {'quote_id': status['quote_id'], 'page': page},
                'style': 'success',
            }])
        rows_spec.append([{'label': 'Моя библиотека', 'action': 'NAV_LIBRARY', 'style': 'primary'}])
        rows_spec.append([{
            'label': 'Назад',
            'action': 'CAT_PAGE',
            'payload': {'category': cat, 'page': page},
            'style': 'danger',
        }])

        markup = await self._build_markup(conn, user_id, chat_id, screen_id, rows_spec)
        await self._send_screen(chat_id, text, markup)
        return {'screen': screen_id, 'status': status, 'text': text}

    async def _render_cancel_preview(self, conn, user_id: UUID, chat_id: int, quote_id: str, *, page: int = 0) -> dict:
        status = await read_job_status(conn, user_id, quote_id)
        if not status['cancel_allowed']:
            return await self._render_job_status_on_conn(
                conn, user_id, chat_id, quote_id, page=page,
                notice='Задание уже выполняется или завершено и не может быть отменено.',
            )
        text = (
            f"Отменить задание {status['public_ref']}?\n"
            'Задание ещё не передано провайдеру. При подтверждении оно будет отменено, а удержанный резерв освобождён.'
        )
        rows_spec = [
            [{
                'label': 'Отменить задание',
                'action': 'JOB_CANCEL_CONFIRM',
                'payload': {'quote_id': status['quote_id'], 'page': page},
                'mutation': True,
                'style': 'danger',
            }],
            [{
                'label': 'Продолжить ожидание',
                'action': 'JOB_REFRESH',
                'payload': {'quote_id': status['quote_id'], 'page': page},
            }],
            [{
                'label': 'Назад',
                'action': 'JOB_REFRESH',
                'payload': {'quote_id': status['quote_id'], 'page': page},
                'style': 'danger',
            }],
        ]
        markup = await self._build_markup(conn, user_id, chat_id, 'TG91', rows_spec)
        await self._send_screen(chat_id, text, markup)
        return {'screen': 'TG91', 'status': status, 'text': text}

    async def open_result(
        self, user_id: UUID, chat_id: int, quote_id: UUID | str, *, page: int = 0, as_document: bool = False
    ) -> dict:
        """Deliver owned result media (TG81/TG82) with actual magic-byte MIME and zero secret/URL leaks."""
        async with self.app.pool.acquire() as conn:
            await self._require_private_authorized(conn, user_id, chat_id)
            status = await read_job_status(conn, user_id, quote_id)
            if status['state'] != 'succeeded':
                async with conn.transaction():
                    return await self._render_job_status_on_conn(
                        conn, user_id, chat_id, quote_id, page=page, notice=RESULT_NOT_READY_TEXT,
                    )
            cat = status['category']
            work_id = status['work_id']
            if not work_id or not status['result_available']:
                async with conn.transaction():
                    return await self._render_job_status_on_conn(
                        conn, user_id, chat_id, quote_id, page=page, notice=RESULT_MISSING_TEXT,
                    )

        # Fetch owned media bytes through shared R1-06 library_media authority.
        try:
            media = await self.app.svc.library_media(user_id, cat, work_id)
        except Rejected:
            async with self.app.pool.acquire() as conn, conn.transaction():
                return await self._render_job_status_on_conn(
                    conn, user_id, chat_id, quote_id, page=page, notice=RESULT_MISSING_TEXT,
                )

        raw = media.get('data')
        if not isinstance(raw, (bytes, bytearray)) or not raw:
            async with self.app.pool.acquire() as conn, conn.transaction():
                return await self._render_job_status_on_conn(
                    conn, user_id, chat_id, quote_id, page=page, notice=RESULT_MISSING_TEXT,
                )
        data = bytes(raw)
        detected_mime = media_type(data)
        ext_map = {
            'image/png': 'png',
            'image/jpeg': 'jpg',
            'image/gif': 'gif',
            'video/mp4': 'mp4',
            'audio/wav': 'wav',
            'audio/mpeg': 'mp3',
        }
        safe_ext = ext_map.get(detected_mime, 'bin')
        safe_filename = f"work-{status['public_ref']}.{safe_ext}"
        caption = f"Результат {status['public_ref']}\nМодель: {_scrub(status['model_name'])}."
        file_obj = BufferedInputFile(data, filename=safe_filename)

        if as_document:
            await self.app.bot.send_document(chat_id, file_obj, caption=caption)
        elif cat == 'image':
            from .image_delivery import send_saved_image
            await send_saved_image(self.app.bot, chat_id, data, safe_filename, caption=caption)
        elif cat == 'video':
            await self.app.bot.send_video(chat_id, file_obj, caption=caption)
        else:
            await self.app.bot.send_audio(chat_id, file_obj, caption=caption)

        async with self.app.pool.acquire() as conn, conn.transaction():
            rows_spec = [
                [{
                    'label': 'Скачать',
                    'action': 'RESULT_DOWNLOAD',
                    'payload': {'quote_id': status['quote_id'], 'page': page},
                }],
                [{'label': 'Моя библиотека', 'action': 'NAV_LIBRARY', 'style': 'primary'}],
                [{
                    'label': 'Назад',
                    'action': 'JOB_REFRESH',
                    'payload': {'quote_id': status['quote_id'], 'page': page},
                    'style': 'danger',
                }],
            ]
            screen_text = f"Результат {status['public_ref']}\nТип файла: {detected_mime}."
            markup = await self._build_markup(conn, user_id, chat_id, 'TG81', rows_spec)
            await self._send_screen(chat_id, screen_text, markup)
            return {
                'screen': 'TG81',
                'quote_id': status['quote_id'],
                'work_id': work_id,
                'mime': detected_mime,
                'filename': safe_filename,
                'text': screen_text,
            }

    # ------------------------------------------------------------------
    # Unified callback router for r1s:<token>
    # ------------------------------------------------------------------

    async def handle_callback(self, user_id: UUID, chat_id: int, data: str, *, update_id: int | None = None) -> bool:
        """Dispatch opaque r1s:<token> studio callbacks. Returns False if data is not a studio token."""
        if not isinstance(data, str) or not data.startswith(PREFIX):
            return False

        async with self.app.pool.acquire() as conn:
            await self._require_private_authorized(conn, user_id, chat_id)
            handle = await self._resolve_handle(conn, data, user_id, chat_id)

        action = handle['action']
        payload = handle['payload']
        page = int(payload.get('page', 0))

        if action == 'NAV_STUDIO':
            await self._go_r1(user_id, chat_id, 'studio')
            return True
        if action == 'NAV_LIBRARY':
            await self._go_r1(user_id, chat_id, 'library')
            return True
        if action == 'NAV_TOPUP':
            await self._go_r1(user_id, chat_id, 'topup')
            return True
        if action == 'CAT_PAGE':
            await self.open_category(user_id, chat_id, payload.get('category', 'image'), page=page)
            return True
        if action == 'MODEL_CARD':
            await self.open_model_card(
                user_id, chat_id, payload.get('category', 'image'), payload.get('binding_id', ''), page=page,
            )
            return True
        if action == 'MODEL_SELECT':
            await self.select_model(
                user_id, chat_id, payload.get('category', 'image'), payload.get('binding_id', ''), page=page,
            )
            return True
        if action == 'COMPOSER_OPEN':
            cat = _normalize_category(payload.get('category', 'image'))
            async with self.app.pool.acquire() as conn, conn.transaction():
                await self._require_private_authorized(conn, user_id, chat_id)
                if not await is_studio_enabled(conn, cat):
                    await self._render_disabled_on_conn(conn, user_id, chat_id, cat)
                    return True
                draft = await self._load_draft(conn, user_id, cat, for_update=True)
                if draft is None or draft['binding_id'] is None:
                    raise StaleHandleError(STALE_HANDLE_TEXT)
                await conn.execute(
                    "UPDATE r116_studio_drafts SET active_field='prompt', updated_at=now() WHERE user_id=$1 AND category=$2",
                    user_id, cat,
                )
                draft['active_field'] = 'prompt'
                model = await self._resolve_model_for_user(conn, draft['binding_id'])
                await self._render_composer(conn, user_id, chat_id, cat, model, draft, page=page)
            return True
        if action == 'INPUT_CLEAR':
            cat = _normalize_category(payload.get('category', 'image'))
            async with self.app.pool.acquire() as conn, conn.transaction():
                await self._require_private_authorized(conn, user_id, chat_id)
                draft = await self._load_draft(conn, user_id, cat, for_update=True)
                if draft is None or draft['binding_id'] is None:
                    raise StaleHandleError(STALE_HANDLE_TEXT)
                if handle['expected_revision'] is not None and draft['revision'] != handle['expected_revision']:
                    raise StaleHandleError(STALE_HANDLE_TEXT)
                model = await self._resolve_model_for_user(conn, draft['binding_id'])
                defaults = _schema_defaults(model.get('input_schema'))
                await self._cancel_draft_quote(conn, user_id, draft)
                await conn.execute(
                    """UPDATE r116_studio_drafts
                       SET prompt='', params=$3::jsonb, uploads='[]'::jsonb,
                           active_field='prompt', active_quote_id=NULL,
                           revision=revision+1, updated_at=now(), expires_at=now() + interval '24 hours'
                       WHERE user_id=$1 AND category=$2""",
                    user_id, cat, _json_dumps(defaults),
                )
                updated = await self._load_draft(conn, user_id, cat)
                await self._render_composer(conn, user_id, chat_id, cat, model, updated, page=page)
            return True
        if action == 'PARAM_LIST':
            cat = _normalize_category(payload.get('category', 'image'))
            async with self.app.pool.acquire() as conn, conn.transaction():
                await self._require_private_authorized(conn, user_id, chat_id)
                draft = await self._load_draft(conn, user_id, cat)
                if draft is None or draft['binding_id'] is None:
                    raise StaleHandleError(STALE_HANDLE_TEXT)
                model = await self._resolve_model_for_user(conn, draft['binding_id'])
                await self._render_params(conn, user_id, chat_id, cat, model, draft, page=page)
            return True
        if action == 'PARAM_OPEN':
            cat = _normalize_category(payload.get('category', 'image'))
            field_name = payload.get('field', '')
            enum_page = int(payload.get('enum_page', 0))
            async with self.app.pool.acquire() as conn, conn.transaction():
                await self._require_private_authorized(conn, user_id, chat_id)
                draft = await self._load_draft(conn, user_id, cat)
                if draft is None or draft['binding_id'] is None:
                    raise StaleHandleError(STALE_HANDLE_TEXT)
                model = await self._resolve_model_for_user(conn, draft['binding_id'])
                await self._render_field_editor(
                    conn, user_id, chat_id, cat, model, draft, field_name, page=page, enum_page=enum_page,
                )
            return True
        if action in ('PARAM_SET', 'PARAM_RESET'):
            cat = _normalize_category(payload.get('category', 'image'))
            field_name = payload.get('field', '')
            async with self.app.pool.acquire() as conn, conn.transaction():
                await self._require_private_authorized(conn, user_id, chat_id)
                draft = await self._load_draft(conn, user_id, cat, for_update=True)
                if draft is None or draft['binding_id'] is None:
                    raise StaleHandleError(STALE_HANDLE_TEXT)
                if handle['expected_revision'] is not None and draft['revision'] != handle['expected_revision']:
                    raise StaleHandleError(STALE_HANDLE_TEXT)
                model = await self._resolve_model_for_user(conn, draft['binding_id'])
                schema = model.get('input_schema')
                if not isinstance(schema, dict) or field_name not in schema.get('properties', {}):
                    raise StaleHandleError(STALE_HANDLE_TEXT)
                spec = schema['properties'][field_name]
                if action == 'PARAM_RESET':
                    value = None
                elif spec['type'] == 'enum':
                    idx = payload.get('value_index')
                    vals = spec.get('values', [])
                    if type(idx) is not int or not 0 <= idx < len(vals):
                        raise StaleHandleError(STALE_HANDLE_TEXT)
                    value = vals[idx]
                elif spec['type'] == 'boolean':
                    value = bool(payload.get('bool_value'))
                else:
                    raise StaleHandleError(STALE_HANDLE_TEXT)
                try:
                    updated = await self._patch_param_value(
                        conn, user_id, cat, model, draft, field_name, value, reset=(action == 'PARAM_RESET'),
                    )
                except StudioError as err:
                    await self._render_field_editor(
                        conn, user_id, chat_id, cat, model, draft, field_name, page=page, notice=str(err),
                    )
                    return True
                await self._render_params(conn, user_id, chat_id, cat, model, updated, page=page)
            return True
        if action == 'QUOTE_CREATE':
            await self._create_and_render_quote(
                user_id,
                chat_id,
                payload.get('category', 'image'),
                page=page,
                expected_revision=handle['expected_revision'],
            )
            return True
        if action in ('QUOTE_CANCEL', 'QUOTE_EDIT_PARAMS'):
            cat = _normalize_category(payload.get('category', 'image'))
            qid = _parse_uuid(payload.get('quote_id'))
            async with self.app.pool.acquire() as conn, conn.transaction():
                await self._require_private_authorized(conn, user_id, chat_id)
                if qid is not None:
                    await conn.execute(
                        "UPDATE task_price_quotes SET state='cancelled' WHERE id=$1 AND user_id=$2 AND state='pending'",
                        qid, user_id,
                    )
                draft = await self._load_draft(conn, user_id, cat, for_update=True)
                if draft is None or draft['binding_id'] is None:
                    raise StaleHandleError(STALE_HANDLE_TEXT)
                await conn.execute(
                    """UPDATE r116_studio_drafts
                       SET active_quote_id=NULL, active_field='prompt', updated_at=now()
                       WHERE user_id=$1 AND category=$2""",
                    user_id, cat,
                )
                draft['active_quote_id'] = None
                draft['active_field'] = 'prompt'
                model = await self._resolve_model_for_user(conn, draft['binding_id'])
                if action == 'QUOTE_EDIT_PARAMS':
                    await self._render_params(conn, user_id, chat_id, cat, model, draft, page=page)
                else:
                    await self._render_composer(conn, user_id, chat_id, cat, model, draft, page=page)
            return True
        if action == 'JOB_CONFIRM':
            await self._confirm_quote(user_id, chat_id, handle, update_id=update_id)
            return True
        if action == 'JOB_REFRESH':
            await self.render_job_status(user_id, chat_id, payload.get('quote_id', ''), page=page)
            return True
        if action == 'JOB_CANCEL_PREVIEW':
            async with self.app.pool.acquire() as conn, conn.transaction():
                await self._require_private_authorized(conn, user_id, chat_id)
                await self._render_cancel_preview(conn, user_id, chat_id, payload.get('quote_id', ''), page=page)
            return True
        if action == 'JOB_CANCEL_CONFIRM':
            async with self.app.pool.acquire() as conn, conn.transaction():
                await self._require_private_authorized(conn, user_id, chat_id)
                qid = payload.get('quote_id', '')
                try:
                    await cancel_job(conn, user_id, qid)
                    notice = None
                except StudioError as err:
                    notice = str(err)
                await self._render_job_status_on_conn(conn, user_id, chat_id, qid, page=page, notice=notice)
            return True
        if action == 'RESULT_OPEN':
            await self.open_result(user_id, chat_id, payload.get('quote_id', ''), page=page, as_document=False)
            return True
        if action == 'RESULT_DOWNLOAD':
            await self.open_result(user_id, chat_id, payload.get('quote_id', ''), page=page, as_document=True)
            return True

        raise StaleHandleError(STALE_HANDLE_TEXT)

    async def cleanup_expired(self, limit: int = 500) -> int:
        async with self.app.pool.acquire() as conn:
            return int(await conn.fetchval('SELECT r116_cleanup_expired($1)', int(limit)) or 0)
