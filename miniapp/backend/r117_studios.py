"""R1-17 User Mini App 4-Studio backend (AC17 / BC07 / BC08).

Reuses canonical R1-14 routing/capabilities, R1-15 pricing/quotes, TaskLaunch/MusicPilot,
task_wallet settlement, owned_uploads (purpose='generation'), and R1-06 owned works library
without introducing any second provider registry, pricing engine, upload store, or dispatcher.
"""
from __future__ import annotations

import asyncio
from contextlib import nullcontext
from copy import deepcopy
from dataclasses import replace
import hashlib
import json
import re
from uuid import UUID, uuid4

import asyncpg
from aiohttp import web

from elevenbot.clodex_music import MODEL as MUSIC_MODEL, request as music_request
from elevenbot.core import Rejected
from elevenbot.model_capabilities import (
    FLUX_MODEL,
    SAFE_MIME_ALLOWLIST,
    _default_upload_resolver,
    build_form_preview,
    validate_r14_schema,
    validate_submission_inputs,
)
from elevenbot.model_policy import admitted
from elevenbot.pricing import Request
from elevenbot.providers import UnknownOutcome
from elevenbot.r106_library import LibraryError, media_type
from elevenbot.r114_routing import (
    CANONICAL_CATEGORIES,
    OP_TO_CATEGORY,
    RoutingError,
    catalogue_enrichment,
    enforce_launch_allowed,
)
from elevenbot.r115_pricing import (
    RETAIL_UNIT,
    PricingError,
    cancel_quote as r115_cancel_quote,
    get_quote_dto as r115_get_quote_dto,
)
from elevenbot.r116_studios import (
    EMPTY_MODELS_TEXT,
    EXPIRED_QUOTE_TEXT,
    LOCALIZED_STATES,
    STUDIO_DISABLED_TEXT,
    StudioError,
    StudioNotFoundError,
    cancel_job as r116_cancel_job,
)
from elevenbot.tariff_admin import default_params
from elevenbot.task_wallet import lock_task_settlement_fence, settle_task_tokens
from elevenbot.video import DEFAULT_VIDEO_MODELS, VIDEO_PARAMS
from .session_security import bearer

KEY_RE = re.compile(r'^[A-Za-z0-9_-]{8,96}$')

STUDIO_ORDER = ('image', 'video', 'audio', 'music')
STUDIO_TITLES = {
    'image': 'Фото',
    'video': 'Видео',
    'audio': 'Озвучка текста',
    'music': 'Музыка',
}
CATEGORY_TO_OP = {
    'image': 'images.generate',
    'video': 'video',
    'audio': 'audio.speech',
    'music': 'audio.generate',
}
WORKS_CATEGORIES = [
    {'kind': cat, 'title': STUDIO_TITLES[cat]} for cat in STUDIO_ORDER
]
PRICE_PREVIEW_SOURCE = 'server_quote_only'

_FORBIDDEN_CLIENT_FIELDS = frozenset({
    'price', 'total', 'total_cost', 'retail_units', 'amount', 'cost',
    'user_id', 'owner_id', 'charged_cost', 'quoted_cost',
})
_STATUS_CODES = {
    400: 'MALFORMED_REQUEST',
    401: 'AUTH_REQUIRED',
    403: 'FORBIDDEN',
    404: 'NOT_FOUND',
    409: 'CONFLICT',
    410: 'GONE',
    413: 'PAYLOAD_TOO_LARGE',
    415: 'UNSUPPORTED_MEDIA_TYPE',
    422: 'VALIDATION_ERROR',
    428: 'CONSENT_REQUIRED',
    429: 'RATE_LIMITED',
    503: 'SERVICE_UNAVAILABLE',
}


class StudioApiError(Rejected):
    def __init__(self, code: str, message: str, status: int = 422):
        super().__init__(message)
        self.code = code
        self.message = message
        self.status = status


def is_r1_contract(request) -> bool:
    return request.headers.get('X-Contract-Version', '').strip().lower() == 'r1'


def request_id_for(request) -> str:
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


def ok_envelope(rid: str, data, status: int = 200):
    return web.json_response(
        {'data': data, 'request_id': rid},
        status=status,
        headers={'X-Request-ID': rid},
        dumps=lambda item: json.dumps(item, default=str),
    )


def error_envelope(rid: str, code: str, message: str, status: int):
    return web.json_response(
        {'error': {'code': code, 'message': message, 'retryable': status in (429, 503)}, 'request_id': rid},
        status=status,
        headers={'X-Request-ID': rid},
    )


def _decode(value):
    if value is None:
        return None
    return json.loads(value) if isinstance(value, str) else value


def _parse_uuid_or_none(value) -> UUID | None:
    try:
        return UUID(str(value).strip())
    except (ValueError, TypeError, AttributeError):
        return None


def _valid_idempotency_key(value) -> str | None:
    if not isinstance(value, str):
        return None
    trimmed = value.strip()
    if KEY_RE.fullmatch(trimmed):
        return trimmed
    if _parse_uuid_or_none(trimmed) is not None and len(trimmed) <= 96:
        return trimmed
    return None


def _extract_upload_uuid(ref) -> UUID | None:
    if isinstance(ref, str):
        raw = ref.strip()
        if ':' in raw:
            prefix, _, ident = raw.partition(':')
            if prefix in ('owned_upload', 'upload', 'r116'):
                return _parse_uuid_or_none(ident)
            return None
        return _parse_uuid_or_none(raw)
    if isinstance(ref, dict):
        kind = ref.get('kind')
        ident = ref.get('upload_id') or ref.get('id') or ref.get('ref')
        if kind in (None, 'owned_upload', 'upload', 'r116'):
            return _extract_upload_uuid(ident) if isinstance(ident, str) else None
    return None


async def resolve_r117_upload(conn, user, ref):
    """Canonical owned_uploads resolver supporting owned_upload:<uuid>, upload:<uuid>, r116:<uuid>, raw UUID, and library refs."""
    if isinstance(ref, str):
        raw = ref.strip()
        if ':' in raw:
            kind, _, ident = raw.partition(':')
        else:
            kind, ident = 'owned_upload', raw
    elif isinstance(ref, dict):
        kind = ref.get('kind') or 'owned_upload'
        ident = ref.get('upload_id') or ref.get('id') or ref.get('ref')
        if isinstance(ident, str) and ':' in ident:
            kind, _, ident = ident.partition(':')
    else:
        return None

    if kind in ('owned_upload', 'upload', 'r116'):
        uid = _parse_uuid_or_none(ident)
        if uid is None:
            return None
        row = await conn.fetchrow(
            """SELECT owner_id, payload FROM owned_uploads
               WHERE id=$1 AND purpose='generation'
                 AND state IN ('staged', 'attached')
                 AND (state = 'attached' OR expires_at > now())""",
            uid,
        )
        if row is None or row['owner_id'] != user:
            return None
        return bytes(row['payload'])

    return await _default_upload_resolver(conn, user, ref)


async def validate_owned_uploads(conn, user, upload_ids, *, allowed_mimes=None, max_size_bytes=None):
    """Verify every upload_id belongs to user, has purpose='generation', is unexpired, and matches MIME/size bounds."""
    if not upload_ids:
        return []
    if not isinstance(upload_ids, list) or len(upload_ids) > 10:
        raise StudioApiError('VALIDATION_ERROR', 'Список upload_ids должен содержать от 0 до 10 идентификаторов.', 422)
    verified = []
    seen = set()
    allowed_set = set(allowed_mimes) if allowed_mimes else None
    for raw_ref in upload_ids:
        uid = _extract_upload_uuid(raw_ref)
        if uid is None:
            raise StudioApiError('VALIDATION_ERROR', 'Некорректный идентификатор файла (upload_id).', 422)
        if uid in seen:
            continue
        seen.add(uid)
        row = await conn.fetchrow(
            """SELECT id, owner_id, purpose, mime, size, sha256, filename, payload, state, expires_at
               FROM owned_uploads
               WHERE id=$1 AND purpose='generation'""",
            uid,
        )
        if row is None or row['owner_id'] != user:
            raise StudioApiError('NOT_FOUND', 'Файл не найден или недоступен.', 404)
        if row['state'] not in ('staged', 'attached'):
            raise StudioApiError('UPLOAD_EXPIRED', 'Срок хранения файла истёк. Загрузите файл заново.', 410)
        is_expired = await conn.fetchval(
            "SELECT (state = 'staged' AND expires_at <= now()) FROM owned_uploads WHERE id=$1",
            uid,
        )
        if is_expired:
            raise StudioApiError('UPLOAD_EXPIRED', 'Срок хранения файла истёк. Загрузите файл заново.', 410)
        raw_bytes = bytes(row['payload'])
        if max_size_bytes is not None and len(raw_bytes) > max_size_bytes:
            raise StudioApiError('VALIDATION_ERROR', 'Размер файла превышает лимит модели.', 422)
        detected = media_type(raw_bytes)
        actual_mime = row['mime'] if detected == 'application/octet-stream' else detected
        if allowed_set is not None and actual_mime not in allowed_set and row['mime'] not in allowed_set:
            raise StudioApiError('UNSUPPORTED_MEDIA_TYPE', 'Формат файла не поддерживается выбранной моделью.', 415)
        verified.append({
            'upload_id': str(row['id']),
            'media_ref': f"owned_upload:{row['id']}",
            'mime_type': row['mime'],
            'byte_size': int(row['size']),
            'sha256': row['sha256'],
            'filename': row['filename'],
        })
    return verified


def _extract_upload_ids_from_params(params: dict) -> list[UUID]:
    found: list[UUID] = []
    seen = set()

    def scan(val):
        if isinstance(val, str):
            uid = _extract_upload_uuid(val)
            if uid is not None and uid not in seen:
                seen.add(uid)
                found.append(uid)
        elif isinstance(val, list):
            for item in val:
                scan(item)
        elif isinstance(val, dict):
            uid = _extract_upload_uuid(val)
            if uid is not None and uid not in seen:
                seen.add(uid)
                found.append(uid)
            else:
                for v in val.values():
                    scan(v)

    if isinstance(params, dict):
        scan(params)
    return found


def _fallback_schema_for_model(cfg, category: str, operation: str, model_id: str) -> dict:
    """Normalized R1-14 FieldSpec fallback when a legacy admitted model has no published capability schema yet."""
    props: dict = {
        'prompt': {
            'type': 'string',
            'label': 'Описание (промпт)',
            'min_length': 1,
            'max_length': 5000 if operation == 'audio.generate' else 3000,
        },
    }
    required = ['prompt']
    if operation == 'images.generate':
        props['n'] = {
            'type': 'integer',
            'label': 'Количество изображений',
            'minimum': 1,
            'maximum': 4,
            'default': 1,
        }
    elif operation == 'video':
        props['duration'] = {
            'type': 'enum',
            'label': 'Длительность (с)',
            'values': [4, 6, 8],
            'default': VIDEO_PARAMS.get('duration', 4),
        }
        props['resolution'] = {
            'type': 'enum',
            'label': 'Разрешение',
            'values': ['720p', '1080p'],
            'default': VIDEO_PARAMS.get('resolution', '720p'),
        }
        props['aspect_ratio'] = {
            'type': 'enum',
            'label': 'Соотношение сторон',
            'values': ['16:9', '9:16'],
            'default': VIDEO_PARAMS.get('aspect_ratio', '16:9'),
        }
    elif operation == 'audio.speech':
        voices = []
        try:
            from elevenbot.task_speech import catalog as speech_catalog
            voices = [v['task_speech_capability'] for v in speech_catalog(cfg) if v.get('task_speech_capability')]
        except Exception:
            voices = []
        if voices:
            props['voice'] = {
                'type': 'enum',
                'label': 'Голос',
                'values': voices,
                'default': voices[0],
            }
        else:
            props['voice'] = {
                'type': 'string',
                'label': 'Голос',
                'min_length': 1,
                'max_length': 128,
            }
        required.append('voice')
    return validate_r14_schema({'properties': props, 'required': required})


def _capability_upload_limits(schema: dict | None) -> tuple[int, list[str]]:
    if not isinstance(schema, dict):
        return 0, []
    props = schema.get('properties') or {}
    max_uploads = 0
    mimes: set[str] = set()
    for spec in props.values():
        if isinstance(spec, dict) and spec.get('type') == 'files':
            max_uploads += int(spec.get('max_count', 1))
            for m in spec.get('allowed_mime') or ():
                mimes.add(m)
    return max_uploads, sorted(mimes)


def _ui_fields_from_schema(schema: dict, operation: str) -> list[dict]:
    preview = build_form_preview(schema)
    fields = []
    has_prompt = False
    for f in preview['fields']:
        item = deepcopy(f)
        if item['name'] in ('prompt', 'text'):
            has_prompt = True
            item['widget'] = 'textarea'
        elif item['type'] == 'files':
            item['widget'] = 'file'
        elif item['type'] == 'enum':
            item['widget'] = 'select'
        else:
            item['widget'] = item['type']
        fields.append(item)
    if not has_prompt:
        fields.insert(0, {
            'name': 'prompt',
            'type': 'string',
            'widget': 'textarea',
            'label': 'Описание (промпт)',
            'description': '',
            'required': True,
            'default': None,
            'constraints': {'min_length': 1, 'max_length': 5000 if operation == 'audio.generate' else 3000},
        })
    return fields


def enrich_catalogue_payload(models: list[dict], availability: dict, categories: dict, *, sort_models: bool = True) -> dict:
    """Build API12 response covering all 4 studios in canonical Studio -> Category -> Model order by binding_id."""
    cat_index = {cat: idx for idx, cat in enumerate(STUDIO_ORDER)}
    normalized_models = []
    for raw in models:
        item = dict(raw)
        cat = item.get('category') or OP_TO_CATEGORY.get(item.get('operation', ''))
        if cat:
            item['category'] = cat
            if cat in STUDIO_TITLES:
                item['studio_title'] = STUDIO_TITLES[cat]
        # Never expose hardcoded client price constants in catalogue.
        for bad_key in ('price', 'total', 'total_cost', 'retail_units'):
            item.pop(bad_key, None)
        item['price_preview_source'] = PRICE_PREVIEW_SOURCE
        normalized_models.append(item)

    sorted_models = sorted(normalized_models, key=lambda m: (
        cat_index.get(m.get('category', ''), 99),
        str(m.get('binding_id') or m.get('id') or ''),
        str(m.get('operation') or ''),
    ))

    studios = []
    for cat in STUDIO_ORDER:
        cat_meta = categories.get(cat, {'enabled': True, 'revision': '0', 'published_id': None})
        enabled = bool(cat_meta.get('enabled', True))
        cat_models = [m for m in sorted_models if m.get('category') == cat] if enabled else []
        if not enabled:
            empty_reason = STUDIO_DISABLED_TEXT
        elif not cat_models:
            empty_reason = EMPTY_MODELS_TEXT
        else:
            empty_reason = None
        studios.append({
            'category': cat,
            'title': STUDIO_TITLES[cat],
            'enabled': enabled,
            'model_count': len(cat_models),
            'empty_reason': empty_reason,
            'models': cat_models,
        })

    return {
        'models': sorted_models if sort_models else normalized_models,
        'availability': availability,
        'categories': categories,
        'studios': studios,
        'price_preview_source': PRICE_PREVIEW_SOURCE,
    }


async def get_model_capabilities_payload(conn, cfg, model_ref: str, *, operation: str | None = None, category: str | None = None) -> dict:
    """API13: Resolve binding_id UUID or legacy model_id (+ optional operation/category), return 404 when missing/disabled."""
    if category is not None and category not in (*CANONICAL_CATEGORIES, 'chat'):
        raise StudioApiError('VALIDATION_ERROR', 'Недопустимая категория.', 422)
    op_filter = operation
    if op_filter is None and category in CATEGORY_TO_OP:
        op_filter = CATEGORY_TO_OP[category]

    bid = _parse_uuid_or_none(model_ref)
    base_sql = """
        SELECT m.binding_id, m.provider, m.model_id, m.operation, m.category, m.title,
               m.visibility, m.provider_config_version,
               pv.version AS published_version, pv.schema AS published_schema,
               ph.provider_key AS ph_key, ph.enabled AS ph_enabled, ph.archived AS ph_archived
        FROM approved_models m
        LEFT JOIN model_capability_versions pv
               ON (pv.provider, pv.model_id, pv.operation) = (m.provider, m.model_id, m.operation)
              AND pv.published
        LEFT JOIN provider_registry_heads ph
               ON ph.provider_key = m.provider
    """
    if bid is not None:
        row = await conn.fetchrow(base_sql + ' WHERE m.binding_id=$1', bid)
    else:
        row = await conn.fetchrow(
            base_sql + """
            WHERE m.model_id=$1
              AND ($2::text IS NULL OR m.operation=$2)
              AND ($3::text IS NULL OR m.category=$3)
            ORDER BY (m.visibility = 'VISIBLE') DESC, m.binding_id ASC
            LIMIT 1
            """,
            str(model_ref), op_filter, category,
        )

    if row is None:
        raise StudioApiError('NOT_FOUND', 'Модель не найдена или недоступна.', 404)
    if row['visibility'] != 'VISIBLE':
        raise StudioApiError('NOT_FOUND', 'Модель не найдена или недоступна.', 404)
    provider_enabled = True if row['ph_key'] is None else bool(row['ph_enabled'] and not row['ph_archived'])
    if not provider_enabled:
        raise StudioApiError('NOT_FOUND', 'Модель не найдена или недоступна.', 404)

    cat = row['category']
    if cat in CANONICAL_CATEGORIES:
        head = await conn.fetchrow('SELECT enabled, published_id FROM r114_studio_route_heads WHERE category=$1', cat)
        if head is not None:
            if not head['enabled']:
                raise StudioApiError('NOT_FOUND', 'Студия временно отключена.', 404)
            if head['published_id'] is not None:
                pub_route = await conn.fetchrow(
                    'SELECT enabled, bindings FROM generation_route_versions WHERE id=$1',
                    head['published_id'],
                )
                if pub_route is not None:
                    if not pub_route['enabled']:
                        raise StudioApiError('NOT_FOUND', 'Студия временно отключена.', 404)
                    entries = _decode(pub_route['bindings']) or []
                    bid_str = str(row['binding_id'])
                    if not any(e.get('binding_id') == bid_str and e.get('enabled', True) for e in entries):
                        raise StudioApiError('NOT_FOUND', 'Модель недоступна в активном маршруте.', 404)

    pub_schema = _decode(row['published_schema'])
    effective_schema = (
        validate_r14_schema(pub_schema)
        if pub_schema is not None
        else _fallback_schema_for_model(cfg, cat, row['operation'], row['model_id'])
    )
    fields = _ui_fields_from_schema(effective_schema, row['operation'])
    max_uploads, allowed_mimes = _capability_upload_limits(effective_schema)

    return {
        'id': str(row['binding_id']),
        'binding_id': str(row['binding_id']),
        'provider': row['provider'],
        'model_id': row['model_id'],
        'operation': row['operation'],
        'category': cat,
        'studio_title': STUDIO_TITLES.get(cat, cat),
        'title': row['title'],
        'display_name': row['title'],
        'studio_enabled': True,
        'model_enabled': True,
        'capability_version': str(row['published_version']) if row['published_version'] is not None else None,
        'input_schema': effective_schema,
        'fields': fields,
        'form_preview': build_form_preview(effective_schema),
        'max_uploads': max_uploads,
        'allowed_mimes': allowed_mimes,
        'price_preview_source': PRICE_PREVIEW_SOURCE,
    }


def _quote_summary_dto(quote, *, binding_id=None, category=None, model_title=None, expires_at=None, created_at=None, input_hash=None) -> dict:
    price = dict(quote.price or {})
    total_raw = price.get('total')
    try:
        retail_units = int(total_raw) if total_raw is not None else None
    except (ValueError, TypeError):
        retail_units = None
    cat = category or OP_TO_CATEGORY.get(quote.request.operation, 'image')
    return {
        'id': str(quote.id),
        'quote_id': str(quote.id),
        'state': 'pending',
        'binding_id': str(binding_id) if binding_id is not None else None,
        'category': cat,
        'provider': quote.request.provider,
        'model': quote.request.model,
        'model_id': quote.request.model,
        'model_title': model_title or quote.request.title,
        'operation': quote.request.operation,
        'total_cost': str(retail_units) if retail_units is not None else total_raw,
        'retail_units': retail_units,
        'unit': price.get('unit') or RETAIL_UNIT,
        'expires_at': expires_at.isoformat() if expires_at is not None else None,
        'created_at': created_at.isoformat() if created_at is not None else None,
        'input_hash': input_hash,
        'inputs_summary': {
            'prompt': quote.request.prompt,
            'params': deepcopy(quote.request.params or {}),
        },
        'price': price,
    }


async def create_studio_quote(pool, cfg, view, user, data: dict, *, is_r1: bool = False) -> tuple[dict, int]:
    """API47: Support both legacy {model,prompt,voice?,params?} and canonical {binding_id,params,upload_ids?,idempotency_key?}."""
    if not isinstance(data, dict):
        if is_r1:
            raise StudioApiError('VALIDATION_ERROR', 'Ожидался JSON-объект.', 422)
        raise web.HTTPBadRequest()

    if set(data) & _FORBIDDEN_CLIENT_FIELDS:
        if is_r1:
            raise StudioApiError('VALIDATION_ERROR', 'Клиентские поля цены и пользователя запрещены.', 422)
        raise web.HTTPBadRequest()

    external = await pool.fetchval("SELECT external_id FROM identities WHERE user_id=$1 AND platform='telegram'", user)

    # Canonical R1-17 binding_id flow
    if 'binding_id' in data:
        allowed = {'binding_id', 'params', 'upload_ids', 'prompt', 'voice', 'idempotency_key'}
        if set(data) - allowed:
            raise StudioApiError('VALIDATION_ERROR', 'Переданы недопустимые поля запроса.', 422)
        bid = _parse_uuid_or_none(data.get('binding_id'))
        if bid is None:
            raise StudioApiError('VALIDATION_ERROR', 'Некорректный binding_id.', 422)
        raw_params = data.get('params', {})
        if not isinstance(raw_params, dict):
            raise StudioApiError('VALIDATION_ERROR', 'Поле params должно быть объектом.', 422)
        upload_ids = data.get('upload_ids')
        if upload_ids is not None and not isinstance(upload_ids, list):
            raise StudioApiError('VALIDATION_ERROR', 'Поле upload_ids должно быть списком.', 422)

        async with pool.acquire() as conn:
            cap = await get_model_capabilities_payload(conn, cfg, str(bid))
            schema = cap['input_schema']
            props = schema.get('properties') or {}

            # Bind top-level upload_ids into first matching files field if not already explicitly provided.
            params_for_validation = deepcopy(raw_params)
            if 'prompt' in data and isinstance(data['prompt'], str) and 'prompt' in props and 'prompt' not in params_for_validation:
                params_for_validation['prompt'] = data['prompt']
            if 'voice' in data and isinstance(data['voice'], str) and 'voice' in props and 'voice' not in params_for_validation:
                params_for_validation['voice'] = data['voice']

            file_fields = [k for k, v in props.items() if isinstance(v, dict) and v.get('type') == 'files']
            if upload_ids:
                await validate_owned_uploads(
                    conn, user, upload_ids,
                    allowed_mimes=cap['allowed_mimes'] or None,
                    max_size_bytes=max((props[k].get('max_size_bytes', 10 * 1024 * 1024) for k in file_fields), default=10 * 1024 * 1024),
                )
                if file_fields and file_fields[0] not in params_for_validation:
                    params_for_validation[file_fields[0]] = [
                        (f'owned_upload:{_extract_upload_uuid(u)}' if _extract_upload_uuid(u) else u)
                        for u in upload_ids
                    ]

            # Validate submitted params against published R1-14 schema (if published) or fallback schema.
            has_published_schema = cap['capability_version'] is not None
            if has_published_schema:
                # Filter out prompt only if schema itself doesn't define prompt
                schema_input = {k: v for k, v in params_for_validation.items() if k in props or k != 'prompt'}
                try:
                    normalized = await validate_submission_inputs(
                        conn, cfg, user, schema, schema_input, upload_resolver=resolve_r117_upload,
                    )
                except Rejected as err:
                    raise StudioApiError('VALIDATION_ERROR', str(err), 422) from None
            else:
                try:
                    normalized = await validate_submission_inputs(
                        conn, cfg, user, schema, params_for_validation, upload_resolver=resolve_r117_upload,
                    )
                except Rejected as err:
                    raise StudioApiError('VALIDATION_ERROR', str(err), 422) from None

        raw_prompt = data.get('prompt')
        if raw_prompt is None:
            raw_prompt = raw_params.get('prompt') if isinstance(raw_params.get('prompt'), str) else raw_params.get('text')
        if not isinstance(raw_prompt, str):
            raise StudioApiError('VALIDATION_ERROR', 'Укажите текст запроса (prompt).', 422)
        op = cap['operation']
        prompt = raw_prompt if op == 'audio.speech' else raw_prompt.strip()
        max_prompt = 5000 if op == 'audio.generate' else 3000
        if not 1 <= len(prompt) <= max_prompt or any(ord(c) < 32 and c not in '\n\r\t' for c in prompt):
            raise StudioApiError('VALIDATION_ERROR', f'Промпт должен содержать от 1 до {max_prompt} допустимых символов.', 422)

        model_params = {}
        for k, v in normalized.items():
            if k == 'prompt' and 'prompt' not in props:
                continue
            if k in file_fields and isinstance(v, list):
                canonical_refs = []
                for entry in v:
                    raw_ref = entry.get('ref') if isinstance(entry, dict) else entry
                    uid = _extract_upload_uuid(raw_ref)
                    if uid is not None:
                        canonical_refs.append(f'upload:{uid}')
                    elif isinstance(raw_ref, str):
                        canonical_refs.append(raw_ref)
                model_params[k] = canonical_refs
            else:
                model_params[k] = v
        if op == 'audio.speech' and 'voice' not in model_params:
            voice_val = data.get('voice') or raw_params.get('voice')
            if isinstance(voice_val, str) and voice_val.strip():
                model_params['voice'] = voice_val.strip()

        req = Request(
            provider=cap['provider'],
            model=cap['model_id'],
            operation=op,
            title=cap['title'],
            prompt=prompt,
            params=model_params,
        )

        try:
            if op == 'audio.generate' and cap['model_id'] == MUSIC_MODEL:
                if not view.music.enabled() or not await view.music.miniapp_access(pool, external) or await view.music.used(user):
                    raise StudioApiError('FORBIDDEN', 'Студия музыки недоступна.', 403)
                req = replace(music_request(prompt), params=model_params or {})
            elif op == 'audio.speech' and cfg.speech_pilot and cfg.clodex_model and cap['model_id'] == cfg.clodex_model:
                await view.launch.authorize_pilot(pool, user, external)
                voice = model_params.get('voice') or data.get('voice') or ''
                req = view.speech_request(prompt, voice)
                if model_params:
                    req = replace(req, params={**req.params, **model_params})
            elif op == 'video' and cap['model_id'] in DEFAULT_VIDEO_MODELS:
                await view.launch.authorize_pilot(pool, user, external)
                req = replace(req, params={**VIDEO_PARAMS, **model_params})
            elif op == 'images.generate' and cap['model_id'] == FLUX_MODEL and not model_params:
                req = replace(req, params=default_params(cap['provider'], op))

            async with pool.acquire() as conn:
                await enforce_launch_allowed(conn, req)
                if not await admitted(conn, req.provider, req.model, req.operation):
                    raise StudioApiError('NOT_FOUND', 'Модель недоступна.', 404)

            quote = await view.pricing.quote(user, req)
        except StudioApiError:
            raise
        except (PricingError, RoutingError) as err:
            raise StudioApiError(err.code, err.message, err.status) from None
        except Rejected as err:
            raise StudioApiError('QUOTE_UNAVAILABLE', str(err), 422) from None

        meta = await pool.fetchrow(
            'SELECT created_at, expires_at, input_hash, binding_id FROM task_price_quotes WHERE id=$1',
            quote.id,
        )
        dto = _quote_summary_dto(
            quote,
            binding_id=(meta['binding_id'] if meta and meta['binding_id'] else bid),
            category=cap['category'],
            model_title=cap['title'],
            expires_at=meta['expires_at'] if meta else None,
            created_at=meta['created_at'] if meta else None,
            input_hash=meta['input_hash'] if meta else None,
        )
        return dto, 201

    # Legacy {model, prompt, voice?, params?} flow (100% compatible with test_ft020_http_image.py)
    speech = cfg.speech_pilot and cfg.clodex_model and data.get('model') == cfg.clodex_model
    required_fields = {'model', 'prompt', 'voice'} if speech else {'model', 'prompt'}
    if not (required_fields <= set(data) <= (required_fields | {'params'})) or not isinstance(data['prompt'], str):
        if is_r1:
            raise StudioApiError('VALIDATION_ERROR', 'Некорректные поля запроса оценки.', 422)
        raise web.HTTPBadRequest()
    if speech and not isinstance(data['voice'], str):
        if is_r1:
            raise StudioApiError('VALIDATION_ERROR', 'Поле voice должно быть строкой.', 422)
        raise web.HTTPBadRequest()
    if 'params' in data and not isinstance(data['params'], dict):
        if is_r1:
            raise StudioApiError('VALIDATION_ERROR', 'Поле params должно быть объектом.', 422)
        raise web.HTTPBadRequest()
    custom_params = deepcopy(data['params']) if 'params' in data else None
    if not speech and data['model'] not in (FLUX_MODEL, MUSIC_MODEL, *DEFAULT_VIDEO_MODELS):
        if is_r1:
            raise StudioApiError('VALIDATION_ERROR', 'Неизвестная модель.', 422)
        raise web.HTTPBadRequest()
    prompt = data['prompt'] if speech else data['prompt'].strip()
    if not 1 <= len(prompt) <= (5000 if data['model'] == MUSIC_MODEL else 3000) or any(ord(c) < 32 and c not in '\n\r\t' for c in prompt):
        if is_r1:
            raise StudioApiError('VALIDATION_ERROR', 'Некорректный текст запроса.', 422)
        raise web.HTTPBadRequest()

    model = data['model']
    try:
        if model == MUSIC_MODEL:
            if not view.music.enabled() or not await view.music.miniapp_access(pool, external) or await view.music.used(user):
                if is_r1:
                    raise StudioApiError('FORBIDDEN', 'Студия музыки недоступна.', 403)
                raise web.HTTPForbidden()
            req = music_request(prompt)
            if custom_params is not None:
                req = replace(req, params=custom_params)
            async with pool.acquire() as conn:
                await enforce_launch_allowed(conn, req)
            quote = await view.pricing.quote(user, req)
            if is_r1:
                meta = await pool.fetchrow('SELECT created_at, expires_at, input_hash, binding_id FROM task_price_quotes WHERE id=$1', quote.id)
                return _quote_summary_dto(
                    quote, binding_id=meta['binding_id'] if meta else None, category='music',
                    expires_at=meta['expires_at'] if meta else None, created_at=meta['created_at'] if meta else None,
                    input_hash=meta['input_hash'] if meta else None,
                ), 201
            return {'quote_id': str(quote.id), 'price': quote.price}, 201

        if speech:
            await view.launch.authorize_pilot(pool, user, external)
            req = view.speech_request(prompt, data['voice'])
            if custom_params is not None:
                req = replace(req, params=custom_params)
        elif model in DEFAULT_VIDEO_MODELS:
            await view.launch.authorize_pilot(pool, user, external)
            modes = await view.admitted_veo_modes(view.catalogue_snapshot())
            title = next((label for ident, label, _ in modes.values() if ident == model), None)
            if not view.video.enabled() or title is None:
                raise Rejected('Пилот видео недоступен.')
            req = Request('clodex', model, 'video', 'Veo 3.1 · ' + title, prompt,
                          custom_params if custom_params is not None else VIDEO_PARAMS.copy())
        else:
            if not cfg.allows_public_image('clodex', model, 'images.generate'):
                if is_r1:
                    raise StudioApiError('FORBIDDEN', 'Модель недоступна.', 403)
                raise web.HTTPForbidden()
            req = Request('clodex', model, 'images.generate', 'FLUX Schnell', prompt,
                          custom_params if custom_params is not None else default_params('clodex', 'images.generate'))

        async with pool.acquire() as conn:
            await enforce_launch_allowed(conn, req)
            if not await admitted(conn, req.provider, req.model, req.operation):
                raise Rejected('Model unavailable')
        if not view.clodex_launch_model(external, req):
            raise Rejected('Model unavailable')
        quote = await view.pricing.quote(user, req)
    except StudioApiError:
        raise
    except web.HTTPException:
        raise
    except Rejected as err:
        if is_r1:
            raise StudioApiError('QUOTE_UNAVAILABLE', str(err), 403) from None
        raise web.HTTPForbidden(text='Оценка недоступна.') from None

    if is_r1:
        meta = await pool.fetchrow('SELECT created_at, expires_at, input_hash, binding_id FROM task_price_quotes WHERE id=$1', quote.id)
        return _quote_summary_dto(
            quote, binding_id=meta['binding_id'] if meta else None,
            expires_at=meta['expires_at'] if meta else None, created_at=meta['created_at'] if meta else None,
            input_hash=meta['input_hash'] if meta else None,
        ), 201
    return {'quote_id': str(quote.id), 'price': quote.price}, 201


def _canonical_job_state(raw_state: str, *, cancelled: bool = False) -> str:
    if cancelled or raw_state == 'cancelled':
        return 'cancelled'
    mapping = {
        'pending': 'queued',
        'queued': 'queued',
        'submitting': 'dispatching',
        'dispatching': 'dispatching',
        'delegated': 'dispatching',
        'completed': 'succeeded',
        'succeeded': 'succeeded',
        'ready': 'succeeded',
        'delivered': 'succeeded',
        'delivering': 'succeeded',
        'delivery_unknown': 'succeeded',
        'uncertain': 'uncertain',
        'unknown': 'uncertain',
        'failed': 'failed',
        'rejected': 'failed',
        'interrupted': 'failed',
    }
    return mapping.get(raw_state, 'dispatching')


async def list_studio_jobs(pool, cfg, view, user, *, job_id: UUID | None = None, category: str | None = None, limit: int = 100, is_r1: bool = False) -> list[dict]:
    """API53/API54: Project owned jobs across all 4 studios (legacy 6-key shape when not is_r1, canonical DTO when is_r1)."""
    if not is_r1:
        rows = await pool.fetch("""SELECT q.id,q.model_id,q.operation,h.cancelled_at,
                   CASE WHEN v.status='succeeded' THEN 'completed' WHEN v.status='failed' THEN 'failed'
                        WHEN v.status='uncertain' THEN 'uncertain' ELSE d.state END AS state,
                   CASE WHEN q.operation='video' AND v.status='succeeded' AND v.video IS NOT NULL
                             AND v.expires_at>now() THEN v.id
                        WHEN q.operation='audio.speech' THEN s.id ELSE w.id END AS work_id,
                   (h.quote_id IS NOT NULL OR q.update_id < 0) AS http_origin
            FROM task_price_quotes q JOIN task_dispatch d ON d.quote_id=q.id
            LEFT JOIN http_image_commands h ON h.quote_id=q.id AND h.user_id=q.user_id
            LEFT JOIN video_jobs v ON v.id=q.id AND v.user_id=q.user_id
            LEFT JOIN task_speech_works s ON s.id=q.id AND s.user_id=q.user_id AND s.audio IS NOT NULL AND s.expires_at>now()
            LEFT JOIN image_works w ON q.operation='images.generate' AND w.update_id=q.update_id AND w.user_id=q.user_id AND w.expires_at>now()
            WHERE q.user_id=$1 AND q.operation IN ('images.generate','video','audio.speech')
                  AND ($2::uuid IS NULL OR q.id=$2)
            ORDER BY q.accepted_at DESC LIMIT $3""", user, job_id, limit)
        kinds = {'video': 'video', 'audio.speech': 'audio', 'images.generate': 'image'}
        jobs = [{'id': str(r['id']), 'model': r['model_id'], 'operation': r['operation'],
                 'state': 'cancelled' if r['cancelled_at'] else r['state'],
                 'origin': 'http' if r['http_origin'] else 'telegram',
                 'result_url': f"/api/v1/works/{kinds[r['operation']]}/{r['work_id']}" if r['work_id'] else None}
                for r in rows]
        external = await pool.fetchval("SELECT external_id FROM identities WHERE user_id=$1 AND platform='telegram'", user)
        if (not job_id or not jobs) and view.music.enabled() and await view.music.miniapp_access(pool, external):
            music_jobs = await pool.fetch("""
                SELECT m.id,m.status,m.mp3 IS NOT NULL AND m.expires_at>now() AS available,
                       h.quote_id IS NOT NULL AS http_origin
                FROM clodex_music_jobs m
                LEFT JOIN http_image_commands h ON h.quote_id=m.id AND h.user_id=m.user_id
                WHERE m.user_id=$1 AND m.provider='clodex' AND ($2::uuid IS NULL OR m.id=$2)
                ORDER BY m.created_at DESC LIMIT $3
            """, user, job_id, limit)
            music_states = {'queued': 'pending', 'ready': 'completed', 'delivering': 'completed',
                            'delivered': 'completed', 'delivery_unknown': 'completed', 'unknown': 'uncertain',
                            'failed': 'failed'}
            jobs.extend({
                'id': str(row['id']), 'model': MUSIC_MODEL, 'operation': 'audio.generate',
                'state': music_states.get(row['status'], 'dispatching'),
                'origin': 'http' if row['http_origin'] else 'telegram',
                'result_url': f"/api/v1/works/music/{row['id']}" if row['available'] else None,
            } for row in music_jobs)
        return jobs

    # Canonical R1-17 job projection with financial truth + cancellation eligibility
    op_filter = CATEGORY_TO_OP.get(category) if category else None
    rows = await pool.fetch("""
        SELECT q.id, q.provider, q.model_id, q.operation, q.binding_id, q.price, q.retail_units,
               q.created_at, q.accepted_at, q.request,
               d.state AS dispatch_state,
               h.cancelled_at,
               c.released AS r116_released,
               (c.quote_id IS NOT NULL) AS r116_cancelled,
               v.status AS video_status, v.provider_id AS video_provider_id,
               CASE WHEN q.operation='video' AND v.status='succeeded' AND v.video IS NOT NULL AND v.expires_at>now() THEN v.id
                    WHEN q.operation='audio.speech' AND s.audio IS NOT NULL AND s.expires_at>now() THEN s.id
                    WHEN q.operation='images.generate' AND w.image IS NOT NULL AND w.expires_at>now() THEN w.id
                    ELSE NULL END AS work_id,
               (h.quote_id IS NOT NULL OR q.update_id < 0) AS http_origin,
               COALESCE((SELECT sum(-l.dr) FROM ledger l WHERE l.user_id=q.user_id AND l.task_quote_id=q.id AND l.kind='task_capture'), 0) AS captured_amt,
               COALESCE((SELECT sum(l.da) FROM ledger l WHERE l.user_id=q.user_id AND l.task_quote_id=q.id AND l.kind IN ('task_release','task_refund')), 0) AS refunded_amt
        FROM task_price_quotes q
        JOIN task_dispatch d ON d.quote_id=q.id
        LEFT JOIN http_image_commands h ON h.quote_id=q.id AND h.user_id=q.user_id
        LEFT JOIN r116_job_cancellations c ON c.quote_id=q.id AND c.user_id=q.user_id
        LEFT JOIN video_jobs v ON v.id=q.id AND v.user_id=q.user_id
        LEFT JOIN task_speech_works s ON s.id=q.id AND s.user_id=q.user_id
        LEFT JOIN image_works w ON q.operation='images.generate' AND w.update_id=q.update_id AND w.user_id=q.user_id
        WHERE q.user_id=$1
          AND q.operation IN ('images.generate','video','audio.speech')
          AND ($2::uuid IS NULL OR q.id=$2)
          AND ($3::text IS NULL OR q.operation=$3)
        ORDER BY q.accepted_at DESC NULLS LAST, q.id DESC
        LIMIT $4
    """, user, job_id, op_filter, limit)

    jobs: list[dict] = []
    for r in rows:
        cat = OP_TO_CATEGORY.get(r['operation'], 'image')
        cancelled = bool(r['cancelled_at'] or r['r116_cancelled'])
        raw_state = r['dispatch_state']
        if r['operation'] == 'video' and r['video_status'] in ('succeeded', 'failed', 'uncertain'):
            raw_state = r['video_status']
        if not cancelled and r['work_id'] is not None:
            raw_state = 'succeeded'
        state = _canonical_job_state(raw_state, cancelled=cancelled)
        can_cancel = bool(
            not cancelled
            and state == 'queued'
            and r['dispatch_state'] == 'pending'
            and r['video_provider_id'] is None
        )
        price = _decode(r['price']) or {}
        req_json = _decode(r['request']) or {}
        quoted_cost = str(r['retail_units']) if r['retail_units'] is not None else str(price.get('total') or '0')
        jobs.append({
            'id': str(r['id']),
            'job_id': str(r['id']),
            'quote_id': str(r['id']),
            'binding_id': str(r['binding_id']) if r['binding_id'] is not None else None,
            'category': cat,
            'provider': r['provider'],
            'demo': (r['provider'] == 'demo'),
            'model': r['model_id'],
            'model_id': r['model_id'],
            'model_title': req_json.get('title') or r['model_id'],
            'operation': r['operation'],
            'state': state,
            'localized_state': LOCALIZED_STATES.get(state, state),
            'reconciliation_required': state == 'uncertain',
            'can_cancel': can_cancel,
            'origin': 'http' if r['http_origin'] else 'telegram',
            'quoted_cost': quoted_cost,
            'charged_cost': str(int(r['captured_amt'] or 0)),
            'refunded_cost': str(int(r['refunded_amt'] or 0)),
            'unit': RETAIL_UNIT,
            'work_id': str(r['work_id']) if r['work_id'] is not None else None,
            'result_url': f"/api/v1/works/{cat}/{r['work_id']}" if r['work_id'] is not None else None,
            'created_at': r['created_at'].isoformat() if r['created_at'] is not None else None,
            'accepted_at': r['accepted_at'].isoformat() if r['accepted_at'] is not None else None,
        })

    if op_filter in (None, 'audio.generate') and (not job_id or not jobs):
        music_rows = await pool.fetch("""
            SELECT m.id, m.provider, m.status, m.provider_id, m.created_at,
                   m.mp3 IS NOT NULL AND m.expires_at>now() AS available,
                   q.binding_id, q.model_id AS quote_model_id, q.price, q.retail_units, q.accepted_at, q.request,
                   h.quote_id IS NOT NULL AS http_origin, h.cancelled_at,
                   (c.quote_id IS NOT NULL) AS r116_cancelled,
                   CASE WHEN m.provider='demo'
                        THEN COALESCE((SELECT sum(-l.dr) FROM ledger l WHERE l.user_id=m.user_id AND l.task_quote_id=m.id AND l.kind='task_capture'), 0)
                        ELSE COALESCE((SELECT sum(-l.dr) FROM clodex_music_ledger l WHERE l.user_id=m.user_id AND l.quote_id=m.id AND l.kind='capture'), 0)
                   END AS captured_amt,
                   CASE WHEN m.provider='demo'
                        THEN COALESCE((SELECT sum(l.da) FROM ledger l WHERE l.user_id=m.user_id AND l.task_quote_id=m.id AND l.kind IN ('task_release','task_refund')), 0)
                        ELSE COALESCE((SELECT sum(l.da) FROM clodex_music_ledger l WHERE l.user_id=m.user_id AND l.quote_id=m.id AND l.kind='release'), 0)
                   END AS refunded_amt
            FROM clodex_music_jobs m
            LEFT JOIN task_price_quotes q ON q.id=m.id AND q.user_id=m.user_id
            LEFT JOIN http_image_commands h ON h.quote_id=m.id AND h.user_id=m.user_id
            LEFT JOIN r116_job_cancellations c ON c.quote_id=m.id AND c.user_id=m.user_id
            WHERE m.user_id=$1 AND ($2::uuid IS NULL OR m.id=$2)
            ORDER BY m.created_at DESC
            LIMIT $3
        """, user, job_id, limit)
        for mr in music_rows:
            cancelled = bool(mr['cancelled_at'] or mr['r116_cancelled'])
            state = _canonical_job_state(mr['status'], cancelled=cancelled)
            can_cancel = bool(not cancelled and state == 'queued' and mr['status'] == 'queued' and mr['provider_id'] is None)
            price = _decode(mr['price']) or {}
            req_json = _decode(mr['request']) or {}
            actual_provider = mr['provider'] or 'clodex'
            actual_model = mr['quote_model_id'] or MUSIC_MODEL
            quoted_cost = str(mr['retail_units']) if mr['retail_units'] is not None else str(price.get('total') or '0')
            jobs.append({
                'id': str(mr['id']),
                'job_id': str(mr['id']),
                'quote_id': str(mr['id']),
                'binding_id': str(mr['binding_id']) if mr['binding_id'] is not None else None,
                'category': 'music',
                'provider': actual_provider,
                'demo': (actual_provider == 'demo'),
                'model': actual_model,
                'model_id': actual_model,
                'model_title': req_json.get('title') or actual_model,
                'operation': 'audio.generate',
                'state': state,
                'localized_state': LOCALIZED_STATES.get(state, state),
                'reconciliation_required': state == 'uncertain',
                'can_cancel': can_cancel,
                'origin': 'http' if mr['http_origin'] else 'telegram',
                'quoted_cost': quoted_cost,
                'charged_cost': str(int(mr['captured_amt'] or 0)),
                'refunded_cost': str(int(mr['refunded_amt'] or 0)),
                'unit': RETAIL_UNIT,
                'work_id': str(mr['id']) if mr['available'] else None,
                'result_url': f"/api/v1/works/music/{mr['id']}" if mr['available'] else None,
                'created_at': mr['created_at'].isoformat() if mr['created_at'] is not None else None,
                'accepted_at': mr['accepted_at'].isoformat() if mr['accepted_at'] is not None else None,
            })
    return jobs


class _IdempotentReplay(Exception):
    """Internal signal when concurrent confirm hits an already-recorded same-quote command."""


async def _record_http_command_and_attach(
    conn,
    user: UUID,
    key: str,
    quote_id: UUID,
    correlation: int,
    upload_uuids: list[UUID],
    *,
    is_r1: bool = False,
) -> None:
    """Atomically record http_image_commands and attach staged uploads inside the confirm transaction."""
    await conn.execute('SELECT pg_advisory_xact_lock(hashtextextended($1, 0))', f'{user}:{key}')
    existing = await conn.fetchrow(
        'SELECT quote_id FROM http_image_commands WHERE user_id=$1 AND idempotency_key=$2',
        user, key,
    )
    if existing is not None:
        if existing['quote_id'] != quote_id:
            if is_r1:
                raise StudioApiError('IDEMPOTENCY_CONFLICT', 'Ключ идемпотентности уже использован для другой оценки.', 409)
            raise web.HTTPConflict(text='Ключ уже использован для другой команды.')
        raise _IdempotentReplay()
    if upload_uuids:
        await validate_owned_uploads(conn, user, [str(u) for u in upload_uuids])
    await conn.execute(
        """INSERT INTO http_image_commands(user_id, idempotency_key, quote_id, correlation_id)
           VALUES($1, $2, $3, $4)""",
        user, key, quote_id, correlation,
    )
    if upload_uuids:
        await conn.execute(
            "UPDATE owned_uploads SET state='attached' WHERE id=ANY($1::uuid[]) AND owner_id=$2 AND purpose='generation' AND state='staged'",
            upload_uuids, user,
        )


async def _finalize_failed_enqueue(pool, user: UUID, quote_id: UUID, *, unknown_outcome: bool = False) -> str:
    """Reconcile dispatch state and token reserve after a post-commit enqueue failure."""
    async with pool.acquire() as conn, conn.transaction():
        # Acquire canonical FINANCE_CONTRACT lock fence BEFORE locking task_dispatch / quote rows.
        await lock_task_settlement_fence(conn, user_id=user)
        row = await conn.fetchrow(
            """SELECT d.state, q.update_id,
                      (EXISTS(SELECT 1 FROM video_jobs v WHERE v.id=d.quote_id AND v.provider_id IS NOT NULL)
                       OR EXISTS(SELECT 1 FROM anymodel_image_jobs i WHERE i.update_id=q.update_id AND i.user_id=q.user_id
                                 AND (i.provider_id IS NOT NULL OR i.status IN ('ready','delivered')))
                       OR EXISTS(SELECT 1 FROM task_chat_works w WHERE w.quote_id=d.quote_id)
                       OR EXISTS(SELECT 1 FROM task_speech_works s WHERE s.id=d.quote_id AND s.audio IS NOT NULL)
                       OR EXISTS(SELECT 1 FROM image_works iw WHERE iw.update_id=q.update_id AND iw.user_id=q.user_id))
                      AS has_provider_or_work
               FROM task_dispatch d
               JOIN task_price_quotes q ON q.id=d.quote_id
               WHERE d.quote_id=$1 AND q.user_id=$2
               FOR UPDATE OF d""",
            quote_id, user,
        )
        if row is None:
            return 'missing'
        if row['state'] != 'pending' or row['has_provider_or_work']:
            return 'already_started'
        if unknown_outcome:
            await conn.execute(
                "UPDATE task_dispatch SET state='uncertain', recovery_notice=true WHERE quote_id=$1",
                quote_id,
            )
            return 'uncertain'
        await conn.execute(
            "UPDATE task_dispatch SET state='interrupted', recovery_notice=true WHERE quote_id=$1",
            quote_id,
        )
        await settle_task_tokens(conn, quote_id)
        return 'interrupted'


async def create_studio_job(
    pool, cfg, view, user, data: dict, header_key: str, enqueue, background_started, *, is_r1: bool = False,
) -> tuple[dict, int]:
    """API52: Idempotent quote confirmation delegating exclusively to existing TaskLaunch / MusicPilot."""
    if not isinstance(data, dict):
        if is_r1:
            raise StudioApiError('VALIDATION_ERROR', 'Ожидался JSON-объект.', 422)
        raise web.HTTPBadRequest()

    if set(data) & _FORBIDDEN_CLIENT_FIELDS:
        if is_r1:
            raise StudioApiError('VALIDATION_ERROR', 'Клиентские поля цены и пользователя запрещены.', 422)
        raise web.HTTPBadRequest()

    allowed = {'quote_id', 'idempotency_key'} if is_r1 else {'quote_id'}
    if not ({'quote_id'} <= set(data) <= allowed):
        if is_r1:
            raise StudioApiError('VALIDATION_ERROR', 'Укажите quote_id (и опционально idempotency_key).', 422)
        raise web.HTTPBadRequest()

    body_key = data.get('idempotency_key')
    if header_key and body_key and header_key.strip() != str(body_key).strip():
        raise StudioApiError('VALIDATION_ERROR', 'Заголовок Idempotency-Key не совпадает с idempotency_key в теле.', 422)
    raw_key = header_key or (str(body_key) if body_key is not None else '')
    key = _valid_idempotency_key(raw_key)
    if key is None:
        if is_r1:
            raise StudioApiError('VALIDATION_ERROR', 'Требуется корректный Idempotency-Key.', 422)
        raise web.HTTPBadRequest()

    quote_id = _parse_uuid_or_none(data['quote_id'])
    if quote_id is None:
        if is_r1:
            raise StudioApiError('VALIDATION_ERROR', 'Некорректный quote_id.', 422)
        raise web.HTTPBadRequest()

    deferred = []
    replayed = False
    external = None
    qrow = None
    upload_uuids: list[UUID] = []
    correlation = None
    is_clodex_music = False

    async with pool.acquire() as conn:
        external = await conn.fetchval("SELECT external_id FROM identities WHERE user_id=$1 AND platform='telegram'", user)
        old = await conn.fetchrow(
            'SELECT quote_id FROM http_image_commands WHERE user_id=$1 AND idempotency_key=$2',
            user, key,
        )
        if old is not None:
            if old['quote_id'] != quote_id:
                if is_r1:
                    raise StudioApiError('IDEMPOTENCY_CONFLICT', 'Ключ идемпотентности уже использован для другой оценки.', 409)
                raise web.HTTPConflict(text='Ключ уже использован для другой команды.')
            replayed = True
        else:
            qrow = await conn.fetchrow(
                """SELECT id, provider, model_id, operation, request::text AS req_text,
                          state, binding_id, (expires_at <= clock_timestamp()) AS expired
                   FROM task_price_quotes
                   WHERE id=$1 AND user_id=$2""",
                quote_id, user,
            )
            if qrow is None:
                if is_r1:
                    raise StudioApiError('NOT_FOUND', 'Оценка не найдена.', 404)
                raise web.HTTPNotFound()

            is_clodex_music = (
                qrow['operation'] == 'audio.generate'
                and qrow['provider'] == 'clodex'
                and qrow['model_id'] == MUSIC_MODEL
            )
            if not is_r1 and not is_clodex_music and qrow['binding_id'] is None:
                legacy_ok = (
                    qrow['provider'] == 'clodex'
                    and (
                        (qrow['model_id'] == FLUX_MODEL and qrow['operation'] == 'images.generate')
                        or (qrow['model_id'] in DEFAULT_VIDEO_MODELS and qrow['operation'] == 'video')
                        or (cfg.speech_pilot and qrow['model_id'] == cfg.clodex_model and qrow['operation'] == 'audio.speech')
                    )
                )
                if not legacy_ok:
                    raise web.HTTPNotFound()

            if is_r1:
                if qrow['state'] == 'cancelled':
                    raise StudioApiError('QUOTE_CANCELLED', 'Оценка была отменена. Создайте новый расчёт.', 409)
                if qrow['state'] == 'superseded' or (qrow['state'] == 'pending' and qrow['expired']):
                    raise StudioApiError('QUOTE_EXPIRED', EXPIRED_QUOTE_TEXT, 409)

            req_obj = Request(**json.loads(qrow['req_text']))
            upload_uuids = _extract_upload_ids_from_params(req_obj.params)
            if upload_uuids:
                await validate_owned_uploads(conn, user, [str(u) for u in upload_uuids])
            correlation = await conn.fetchval("SELECT -nextval('http_image_correlation_seq')")

    if not replayed:
        async def on_prepare(conn, quote):
            await _record_http_command_and_attach(
                conn, user, key, quote.id, correlation, upload_uuids, is_r1=is_r1,
            )

        try:
            if is_clodex_music:
                quote, accepted = await view.music.confirm(
                    view.pricing, user, external, quote_id, correlation, None,
                    http_key=key, on_prepare=on_prepare,
                )
            else:
                quote, accepted, _ = await view.launch.confirm(
                    user, external, quote_id, correlation,
                    progress=lambda _: nullcontext(), background=background_started,
                    defer=lambda q, run: deferred.append(run),
                    allow_audio_generate=(qrow['operation'] == 'audio.generate'),
                    music_pilot=getattr(view, 'music', None),
                    on_prepare=on_prepare,
                )
            if not accepted:
                if is_r1:
                    raise StudioApiError('QUOTE_EXPIRED', EXPIRED_QUOTE_TEXT, 409)
                raise web.HTTPConflict(text='Стоимость изменилась. Запросите новую оценку.')
        except _IdempotentReplay:
            replayed = True
            deferred.clear()
        except StudioApiError:
            raise
        except web.HTTPException:
            raise
        except (PricingError, RoutingError) as err:
            if is_r1:
                raise StudioApiError(err.code, err.message, err.status) from None
            raise web.HTTPConflict(text='Задание недоступно для подтверждения.') from None
        except Rejected as err:
            old_after = await pool.fetchrow(
                'SELECT quote_id FROM http_image_commands WHERE user_id=$1 AND idempotency_key=$2',
                user, key,
            )
            if old_after is not None:
                if old_after['quote_id'] != quote_id:
                    if is_r1:
                        raise StudioApiError('IDEMPOTENCY_CONFLICT', 'Ключ идемпотентности уже использован для другой оценки.', 409) from None
                    raise web.HTTPConflict(text='Ключ уже использован для другой команды.') from None
                replayed = True
                deferred.clear()
            else:
                if is_r1:
                    raise StudioApiError('CONFIRM_CONFLICT', str(err), 409) from None
                raise web.HTTPConflict(text='Задание недоступно для подтверждения.') from None

    if deferred:
        try:
            enqueue(deferred[0])
        except Exception as exc:
            unknown = isinstance(exc, UnknownOutcome)
            try:
                outcome = await _finalize_failed_enqueue(pool, user, quote_id, unknown_outcome=unknown)
            except Exception:
                outcome = 'uncertain'
            if is_r1:
                if outcome == 'interrupted':
                    raise StudioApiError(
                        'DISPATCH_UNAVAILABLE',
                        'Не удалось поставить задание в очередь. Резерв средств освобождён.',
                        503,
                    ) from None
                raise StudioApiError(
                    'DISPATCH_UNCERTAIN',
                    'Не удалось подтвердить постановку задания в очередь. Проверьте список заданий перед повторным запуском.',
                    503,
                ) from None
            raise web.HTTPServiceUnavailable(
                text='Не удалось поставить задание в очередь. Проверьте статус задания без повторного списания.',
            ) from None

    status = 200 if replayed else 201
    if is_r1:
        try:
            found = await list_studio_jobs(pool, cfg, view, user, job_id=quote_id, is_r1=True)
        except (asyncpg.PostgresError, OSError, TimeoutError):
            raise StudioApiError(
                'JOB_PROJECTION_UNAVAILABLE',
                'Задание принято, но его актуальный статус временно недоступен. Обновите список заданий без повторного запуска.',
                503,
            ) from None
        if not found:
            raise StudioApiError(
                'JOB_PROJECTION_UNAVAILABLE',
                'Задание принято, но его актуальный статус временно недоступен. Обновите список заданий без повторного запуска.',
                503,
            )
        return found[0], status
    return {'id': str(quote_id)}, status


async def cancel_studio_job(pool, cfg, view, user, job_id: UUID, *, is_r1: bool = False) -> dict:
    """API55: Cancel only queued/pending jobs (releasing reserve cleanly); 409 CANCEL_NOT_ALLOWED in R1 mode once dispatching/terminal."""
    if not is_r1:
        async with pool.acquire() as conn, conn.transaction():
            await lock_task_settlement_fence(conn, user_id=user)
            state = await conn.fetchval("""UPDATE task_dispatch d SET state='interrupted'
                FROM task_price_quotes q WHERE d.quote_id=q.id AND q.id=$1 AND q.user_id=$2
                AND q.operation='images.generate' AND d.state='pending'
                AND EXISTS (SELECT 1 FROM http_image_commands h WHERE h.quote_id=q.id AND h.user_id=q.user_id)
                RETURNING d.state""", job_id, user)
            if state:
                await conn.execute('UPDATE http_image_commands SET cancelled_at=now() WHERE quote_id=$1 AND user_id=$2', job_id, user)
                await settle_task_tokens(conn, job_id)
                return {'cancelled': True, 'state': 'cancelled'}
            row = await conn.fetchrow("""SELECT d.state,h.cancelled_at FROM task_dispatch d JOIN task_price_quotes q ON q.id=d.quote_id
                LEFT JOIN http_image_commands h ON h.quote_id=q.id AND h.user_id=q.user_id
                WHERE q.id=$1 AND q.user_id=$2 AND q.operation='images.generate'""", job_id, user)
            if row is None:
                raise web.HTTPNotFound()
            was_cancelled = row['cancelled_at'] is not None
            return {'cancelled': was_cancelled, 'state': 'cancelled' if was_cancelled else row['state']}

    async with pool.acquire() as conn, conn.transaction():
        existing = await conn.fetchrow(
            'SELECT quote_id FROM r116_job_cancellations WHERE quote_id=$1 AND user_id=$2',
            job_id, user,
        )
        http_cancelled = await conn.fetchval(
            'SELECT cancelled_at IS NOT NULL FROM http_image_commands WHERE quote_id=$1 AND user_id=$2',
            job_id, user,
        )
        if existing is not None or http_cancelled:
            raise StudioApiError('CANCEL_NOT_ALLOWED', 'Задание уже отменено.', 409)
        try:
            await r116_cancel_job(conn, user, job_id)
            await conn.execute(
                'UPDATE http_image_commands SET cancelled_at=now() WHERE quote_id=$1 AND user_id=$2 AND cancelled_at IS NULL',
                job_id, user,
            )
        except StudioNotFoundError as err:
            raise StudioApiError('NOT_FOUND', str(err), 404) from None
        except StudioError as err:
            status = 409 if err.code == 'CANCEL_NOT_ALLOWED' else 422
            raise StudioApiError(err.code, str(err), status) from None

    try:
        found = await list_studio_jobs(pool, cfg, view, user, job_id=job_id, is_r1=True)
    except (asyncpg.PostgresError, OSError, TimeoutError):
        raise StudioApiError(
            'JOB_PROJECTION_UNAVAILABLE',
            'Отмена зафиксирована, но актуальный статус временно недоступен. Обновите список заданий без повторного запуска.',
            503,
        ) from None
    if not found:
        raise StudioApiError(
            'JOB_PROJECTION_UNAVAILABLE',
            'Отмена зафиксирована, но актуальный статус временно недоступен. Обновите список заданий без повторного запуска.',
            503,
        )
    return {**found[0], 'cancelled': True}


async def works_list_payload(pool, service, view, user, query, music_access, library_media_access, *, is_r1: bool = False, music_providers=None) -> dict:
    """API56: Works listing preserving legacy page mode and enforcing max 5/page + exact category order on kind/r1."""
    if 'kind' in query or is_r1:
        allowed_params = {'kind', 'cursor', 'limit'}
        if set(query) - allowed_params:
            raise StudioApiError('VALIDATION_ERROR', 'Недопустимые параметры запроса библиотеки.', 422)
        kind = query.get('kind', 'image')
        if kind not in STUDIO_ORDER:
            raise StudioApiError('VALIDATION_ERROR', 'Допустимые категории: image, video, audio, music.', 422)
        try:
            limit = int(query.get('limit', '5'))
        except ValueError:
            raise StudioApiError('VALIDATION_ERROR', 'Некорректный параметр limit.', 422) from None
        if not 1 <= limit <= 5:
            raise StudioApiError('VALIDATION_ERROR', 'Размер страницы библиотеки должен быть от 1 до 5.', 422)
        try:
            data = await service.library_page(user, kind, query.get('cursor'), limit)
            data['items'] = [await library_media_access(user, work) for work in data['items']]
        except LibraryError as err:
            raise StudioApiError('LIBRARY_ERROR', str(err), err.status) from None
        if is_r1:
            data['categories'] = deepcopy(WORKS_CATEGORIES)
        return data

    from elevenbot.library import LibraryItem
    try:
        page = int(query.get('page', '0'))
        if not 0 <= page <= 10000:
            raise ValueError()
    except ValueError:
        raise web.HTTPBadRequest() from None
    extra_music = {'music_providers': music_providers} if music_providers is not None else {}
    rows = await service.history(
        user, page * 10, include_pending_tasks=True,
        include_music=await music_access(user),
        **extra_music,
    )
    return {'works': [LibraryItem.from_history(row).as_dict() for row in rows]}


def _wrap_studio_error(rid: str, exc: Exception, *, is_r1: bool):
    if isinstance(exc, StudioApiError):
        if is_r1:
            return error_envelope(rid, exc.code, exc.message, exc.status)
        raise {
            400: web.HTTPBadRequest,
            401: web.HTTPUnauthorized,
            403: web.HTTPForbidden,
            404: web.HTTPNotFound,
            409: web.HTTPConflict,
            410: web.HTTPGone,
            415: web.HTTPUnsupportedMediaType,
            422: web.HTTPUnprocessableEntity,
        }.get(exc.status, web.HTTPBadRequest)(text=exc.message) from None
    if isinstance(exc, (PricingError, RoutingError)):
        if is_r1:
            return error_envelope(rid, exc.code, exc.message, exc.status)
        raise web.HTTPConflict(text=exc.message) from None
    if isinstance(exc, web.HTTPException):
        if is_r1:
            raw = exc.text or ''
            code = raw if raw and re.fullmatch(r'[A-Z][A-Z0-9_]*', raw) else _STATUS_CODES.get(exc.status, 'INTERNAL_ERROR')
            return error_envelope(rid, code, raw or code, exc.status)
        raise exc
    if isinstance(exc, (asyncpg.PostgresError, OSError, TimeoutError)):
        if is_r1:
            return error_envelope(rid, 'SERVICE_UNAVAILABLE', 'Сервис временно недоступен.', 503)
        raise web.HTTPServiceUnavailable() from None
    if is_r1:
        return error_envelope(rid, 'VALIDATION_ERROR', 'Некорректные входные данные.', 422)
    raise web.HTTPBadRequest() from None


def make_studio_handlers(*, pool, cfg, view, account, scheduler=None):
    """Build reusable aiohttp handlers for R1-17 studio routes (shared by image_commands.py and web.py)."""
    running = set()

    async def run_safely(run):
        try:
            await run()
        except Exception:
            # TaskLaunch persists rejected/uncertain; never retry a provider POST.
            pass

    def enqueue(run):
        if scheduler is not None:
            scheduler(run)
            return
        task = asyncio.create_task(run_safely(run))
        running.add(task)
        task.add_done_callback(running.discard)

    async def background_started(request, kind, job):
        pass

    async def parse_json_body(request, *, is_r1: bool):
        try:
            value = await request.json()
        except (ValueError, TypeError):
            if is_r1:
                raise StudioApiError('VALIDATION_ERROR', 'Некорректное тело JSON.', 422) from None
            raise web.HTTPBadRequest() from None
        if not isinstance(value, dict):
            if is_r1:
                raise StudioApiError('VALIDATION_ERROR', 'Ожидался JSON-объект.', 422)
            raise web.HTTPBadRequest()
        return value

    async def model_capabilities_handler(request):
        rid = request_id_for(request)
        try:
            bearer(request)
            if set(request.query) - {'operation', 'category'}:
                raise StudioApiError('VALIDATION_ERROR', 'Недопустимые параметры запроса.', 422)
            async with pool.acquire() as conn, conn.transaction():
                await conn.execute("SET LOCAL statement_timeout='5s'")
                await account(request, conn)
                payload = await get_model_capabilities_payload(
                    conn, cfg, request.match_info['id'],
                    operation=request.query.get('operation'),
                    category=request.query.get('category'),
                )
            return ok_envelope(rid, payload, status=200)
        except Exception as exc:
            return _wrap_studio_error(rid, exc, is_r1=True)

    async def create_quote_handler(request):
        r1 = is_r1_contract(request)
        rid = request_id_for(request)
        try:
            user = await account(request)
            data = await parse_json_body(request, is_r1=r1)
            payload, status = await create_studio_quote(pool, cfg, view, user, data, is_r1=r1)
            return web.json_response({'data': payload, 'request_id': rid, **payload}, status=status, headers={'X-Request-ID': rid}) if r1 else web.json_response(payload, status=status)
        except Exception as exc:
            return _wrap_studio_error(rid, exc, is_r1=r1)

    async def get_quote_handler(request):
        rid = request_id_for(request)
        try:
            bearer(request)
            async with pool.acquire() as conn, conn.transaction():
                await conn.execute("SET LOCAL statement_timeout='5s'")
                user = await account(request, conn)
                payload = await r115_get_quote_dto(conn, user, request.match_info['id'])
            return ok_envelope(rid, payload, status=200)
        except Exception as exc:
            return _wrap_studio_error(rid, exc, is_r1=True)

    async def cancel_quote_handler(request):
        rid = request_id_for(request)
        try:
            bearer(request)
            async with pool.acquire() as conn, conn.transaction():
                await conn.execute("SET LOCAL statement_timeout='5s'")
                user = await account(request, conn)
                payload = await r115_cancel_quote(conn, user, request.match_info['id'])
            return ok_envelope(rid, payload, status=200)
        except Exception as exc:
            return _wrap_studio_error(rid, exc, is_r1=True)

    async def create_job_handler(request):
        r1 = is_r1_contract(request)
        rid = request_id_for(request)
        try:
            user = await account(request)
            data = await parse_json_body(request, is_r1=r1)
            payload, status = await create_studio_job(
                pool, cfg, view, user, data, request.headers.get('Idempotency-Key', ''),
                enqueue, background_started, is_r1=r1,
            )
            return web.json_response({'data': payload, 'request_id': rid, **payload}, status=status, headers={'X-Request-ID': rid}) if r1 else web.json_response(payload, status=status)
        except Exception as exc:
            return _wrap_studio_error(rid, exc, is_r1=r1)

    async def list_jobs_handler(request):
        r1 = is_r1_contract(request)
        rid = request_id_for(request)
        try:
            user = await account(request)
            cat = request.query.get('category') if r1 else None
            if cat is not None and cat not in STUDIO_ORDER:
                raise StudioApiError('VALIDATION_ERROR', 'Недопустимая категория.', 422)
            jobs = await list_studio_jobs(pool, cfg, view, user, category=cat, is_r1=r1)
            if r1:
                return ok_envelope(rid, {'jobs': jobs, 'items': jobs}, status=200)
            return web.json_response({'jobs': jobs})
        except Exception as exc:
            return _wrap_studio_error(rid, exc, is_r1=r1)

    async def get_job_handler(request):
        r1 = is_r1_contract(request)
        rid = request_id_for(request)
        try:
            user = await account(request)
            jid = _parse_uuid_or_none(request.match_info['id'])
            if jid is None:
                if r1:
                    raise StudioApiError('NOT_FOUND', 'Задание не найдено.', 404)
                raise web.HTTPBadRequest()
            rows = await list_studio_jobs(pool, cfg, view, user, job_id=jid, is_r1=r1)
            if not rows:
                if r1:
                    raise StudioApiError('NOT_FOUND', 'Задание не найдено.', 404)
                raise web.HTTPNotFound()
            return ok_envelope(rid, rows[0], status=200) if r1 else web.json_response(rows[0])
        except Exception as exc:
            return _wrap_studio_error(rid, exc, is_r1=r1)

    async def cancel_job_handler(request):
        r1 = is_r1_contract(request)
        rid = request_id_for(request)
        try:
            user = await account(request)
            jid = _parse_uuid_or_none(request.match_info['id'])
            if jid is None:
                if r1:
                    raise StudioApiError('NOT_FOUND', 'Задание не найдено.', 404)
                raise web.HTTPBadRequest()
            payload = await cancel_studio_job(pool, cfg, view, user, jid, is_r1=r1)
            return ok_envelope(rid, payload, status=200) if r1 else web.json_response(payload)
        except Exception as exc:
            return _wrap_studio_error(rid, exc, is_r1=r1)

    return {
        'model_capabilities': model_capabilities_handler,
        'create_quote': create_quote_handler,
        'get_quote': get_quote_handler,
        'cancel_quote': cancel_quote_handler,
        'create_job': create_job_handler,
        'list_jobs': list_jobs_handler,
        'get_job': get_job_handler,
        'cancel_job': cancel_job_handler,
    }


def register_r117_studios(app, pool, cfg, account, view=None, scheduler=None):
    """Register R1-17 studio routes on an app when not already registered; returns handler map for Coordinator web.py wiring."""
    handlers = make_studio_handlers(pool=pool, cfg=cfg, view=view, account=account, scheduler=scheduler)
    existing = {(r.method, r.resource.canonical) for r in app.router.routes() if r.method != 'HEAD'}
    candidates = [
        ('GET', '/api/v1/models/{id}/capabilities', handlers['model_capabilities']),
        ('POST', '/api/v1/quotes', handlers['create_quote']),
        ('GET', '/api/v1/quotes/{id}', handlers['get_quote']),
        ('POST', '/api/v1/quotes/{id}/cancel', handlers['cancel_quote']),
        ('POST', '/api/v1/jobs', handlers['create_job']),
        ('GET', '/api/v1/jobs', handlers['list_jobs']),
        ('GET', '/api/v1/jobs/{id}', handlers['get_job']),
        ('POST', '/api/v1/jobs/{id}/cancel', handlers['cancel_job']),
    ]
    for method, path, fn in candidates:
        if (method, path) not in existing:
            app.router.add_route(method, path, fn)
    return handlers
