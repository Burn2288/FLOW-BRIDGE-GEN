"""Versioned capability schemas attached to admitted provider/model/operation bindings."""
from copy import deepcopy
import hashlib
import json
import math
import re
from uuid import UUID, uuid4

from .core import Rejected

FLUX_MODEL = 'flux-schnell'
POLICY_LOCK = 921189
NAME = re.compile(r'^[a-z][a-z0-9_]{0,63}$')
MODE_RE = re.compile(r'^[a-z][a-z0-9_.-]{0,31}$')

FIELD_TYPES = frozenset({'string', 'enum', 'integer', 'number', 'boolean', 'files'})
SAFE_MIME_ALLOWLIST = frozenset({
    'image/png',
    'image/jpeg',
    'image/gif',
    'video/mp4',
    'audio/wav',
    'audio/mpeg',
})
MAX_FILE_BYTES = 52_428_800
_COMMON_FIELD_KEYS = frozenset({'type', 'title', 'label', 'description', 'default', 'incompatible_with', 'adapter_modes'})
_TYPE_FIELD_KEYS = {
    'string': frozenset({'min_length', 'max_length'}),
    'enum': frozenset({'values'}),
    'integer': frozenset({'minimum', 'maximum'}),
    'number': frozenset({'minimum', 'maximum'}),
    'boolean': frozenset(),
    'files': frozenset({'allowed_mime', 'max_size_bytes', 'min_count', 'max_count', 'required_file'}),
}


def schema_hash(schema):
    canonical = json.dumps(schema, sort_keys=True, separators=(',', ':'), ensure_ascii=True)
    return hashlib.sha256(canonical.encode('utf-8')).hexdigest()


def _is_int(value):
    return type(value) is int


def _is_number(value):
    return type(value) in (int, float) and math.isfinite(value)


def _validate_modes(modes):
    if not isinstance(modes, list) or not 1 <= len(modes) <= 16:
        raise Rejected('Некорректный список режимов адаптера.')
    if any(type(m) is not str or not MODE_RE.fullmatch(m) for m in modes) or len(modes) != len(set(modes)):
        raise Rejected('Некорректный список режимов адаптера.')
    return list(modes)


def _check_control_free(value, *, max_len, allow_newlines=False):
    if type(value) is not str or len(value) > max_len or '\x00' in value:
        raise Rejected('Некорректное текстовое поле схемы.')
    if any(ord(ch) < 32 and (not allow_newlines or ch not in '\n\r\t') for ch in value):
        raise Rejected('Некорректное текстовое поле схемы.')


def validate_schema(schema):
    """Legacy FT019 integer-only schema validator preserved for backward compatibility."""
    if not isinstance(schema, dict) or set(schema) != {'properties', 'required'}:
        raise Rejected('Некорректная схема параметров модели.')
    props, required = schema['properties'], schema['required']
    if not isinstance(props, dict) or len(props) > 30 or not isinstance(required, list):
        raise Rejected('Некорректная схема параметров модели.')
    if any(not isinstance(k, str) or not NAME.fullmatch(k) for k in props):
        raise Rejected('Некорректная схема параметров модели.')
    if any(not isinstance(k, str) or k not in props for k in required) or len(required) != len(set(required)):
        raise Rejected('Некорректная схема параметров модели.')
    for spec in props.values():
        if not isinstance(spec, dict) or set(spec) - {'type', 'minimum', 'maximum'} or spec.get('type') != 'integer':
            raise Rejected('Поддерживаются только целочисленные параметры.')
        if any(type(spec[k]) is not int for k in ('minimum', 'maximum') if k in spec):
            raise Rejected('Некорректные границы параметров.')
        if 'minimum' in spec and 'maximum' in spec and spec['minimum'] > spec['maximum']:
            raise Rejected('Некорректные границы параметров.')
    return schema


def validate_r14_schema(schema):
    """Validate and normalize an R1-14 finite FieldSpec capability schema."""
    if not isinstance(schema, dict):
        raise Rejected('Некорректная схема параметров модели.')
    unknown_top = set(schema) - {'properties', 'required', 'adapter_modes'}
    if unknown_top or 'properties' not in schema:
        raise Rejected('Некорректная схема параметров модели.')
    props = schema['properties']
    required = schema.get('required', [])
    if not isinstance(props, dict) or len(props) > 30 or not isinstance(required, list):
        raise Rejected('Некорректная схема параметров модели.')
    if any(type(k) is not str or not NAME.fullmatch(k) for k in props):
        raise Rejected('Некорректное имя параметра модели.')
    if any(type(k) is not str or k not in props for k in required) or len(required) != len(set(required)):
        raise Rejected('Некорректный список обязательных параметров.')

    top_modes = None
    if 'adapter_modes' in schema:
        top_modes = _validate_modes(schema['adapter_modes'])

    normalized_props = {}
    required_set = set(required)

    for key, spec in props.items():
        if not isinstance(spec, dict):
            raise Rejected('Некорректное описание параметра модели.')
        ftype = spec.get('type')
        if type(ftype) is not str or ftype not in FIELD_TYPES:
            raise Rejected('Неподдерживаемый тип параметра модели.')
        allowed_keys = _COMMON_FIELD_KEYS | _TYPE_FIELD_KEYS[ftype]
        if set(spec) - allowed_keys:
            raise Rejected('Неизвестное свойство параметра модели.')

        if 'title' in spec:
            _check_control_free(spec['title'], max_len=80)
            if not spec['title'].strip():
                raise Rejected('Пустое название параметра модели.')
        if 'label' in spec:
            _check_control_free(spec['label'], max_len=80)
            if not spec['label'].strip():
                raise Rejected('Пустая подпись параметра модели.')
        if 'description' in spec:
            _check_control_free(spec['description'], max_len=240, allow_newlines=True)

        if 'adapter_modes' in spec:
            fmodes = _validate_modes(spec['adapter_modes'])
            if top_modes is not None and not set(fmodes) <= set(top_modes):
                raise Rejected('Режимы параметра не входят в режимы адаптера модели.')

        if 'incompatible_with' in spec:
            incompat = spec['incompatible_with']
            if (not isinstance(incompat, list)
                    or len(incompat) != len(set(incompat))
                    or any(type(item) is not str or item not in props or item == key for item in incompat)):
                raise Rejected('Некорректный список несовместимых параметров.')

        if ftype == 'string':
            min_len = spec.get('min_length', 0)
            max_len = spec.get('max_length', 10_000)
            if not _is_int(min_len) or not _is_int(max_len) or not 0 <= min_len <= max_len <= 10_000:
                raise Rejected('Некорректные ограничения длины строки.')
            if 'default' in spec:
                default = spec['default']
                if type(default) is not str or '\x00' in default or not min_len <= len(default) <= max_len:
                    raise Rejected('Значение по умолчанию выходит за границы строки.')

        elif ftype == 'enum':
            if 'values' not in spec or not isinstance(spec['values'], list) or not 1 <= len(spec['values']) <= 50:
                raise Rejected('Перечисление должно содержать конечный непустой список значений.')
            vals = spec['values']
            seen = set()
            for v in vals:
                if type(v) not in (str, int):
                    raise Rejected('Значения перечисления должны быть строками или целыми числами.')
                if type(v) is str and (not 1 <= len(v) <= 128 or '\x00' in v):
                    raise Rejected('Некорректное строковое значение перечисления.')
                marker = (type(v), v)
                if marker in seen:
                    raise Rejected('Дублирующиеся значения перечисления.')
                seen.add(marker)
            if 'default' in spec:
                default = spec['default']
                if type(default) not in (str, int) or (type(default), default) not in seen:
                    raise Rejected('Значение по умолчанию отсутствует в перечислении.')

        elif ftype == 'integer':
            if any(not _is_int(spec[k]) for k in ('minimum', 'maximum') if k in spec):
                raise Rejected('Некорректные целочисленные границы.')
            if 'minimum' in spec and 'maximum' in spec and spec['minimum'] > spec['maximum']:
                raise Rejected('Некорректные целочисленные границы.')
            if 'default' in spec:
                default = spec['default']
                if not _is_int(default):
                    raise Rejected('Значение по умолчанию должно быть целым числом.')
                if ('minimum' in spec and default < spec['minimum']) or ('maximum' in spec and default > spec['maximum']):
                    raise Rejected('Значение по умолчанию выходит за границы.')

        elif ftype == 'number':
            if any(not _is_number(spec[k]) for k in ('minimum', 'maximum') if k in spec):
                raise Rejected('Некорректные числовые границы.')
            if 'minimum' in spec and 'maximum' in spec and spec['minimum'] > spec['maximum']:
                raise Rejected('Некорректные числовые границы.')
            if 'default' in spec:
                default = spec['default']
                if not _is_number(default):
                    raise Rejected('Значение по умолчанию должно быть числом.')
                if ('minimum' in spec and default < spec['minimum']) or ('maximum' in spec and default > spec['maximum']):
                    raise Rejected('Значение по умолчанию выходит за границы.')

        elif ftype == 'boolean':
            if 'default' in spec and type(spec['default']) is not bool:
                raise Rejected('Значение по умолчанию должно быть логическим.')

        elif ftype == 'files':
            if 'default' in spec:
                raise Rejected('Файловый параметр не поддерживает значение по умолчанию.')
            mimes = spec.get('allowed_mime')
            if (not isinstance(mimes, list) or not mimes
                    or len(mimes) != len(set(mimes))
                    or any(type(m) is not str or m not in SAFE_MIME_ALLOWLIST for m in mimes)):
                raise Rejected('Некорректный список допустимых MIME-типов.')
            max_size = spec.get('max_size_bytes')
            if not _is_int(max_size) or not 1 <= max_size <= MAX_FILE_BYTES:
                raise Rejected('Некорректный максимальный размер файла.')
            min_count = spec.get('min_count', 0)
            max_count = spec.get('max_count', 1)
            if (not _is_int(min_count) or not _is_int(max_count)
                    or not 0 <= min_count <= 10 or not 1 <= max_count <= 10 or min_count > max_count):
                raise Rejected('Некорректные ограничения количества файлов.')
            req_file = spec.get('required_file', False)
            if type(req_file) is not bool:
                raise Rejected('Некорректный флаг обязательности файла.')

        normalized_props[key] = deepcopy(spec)

    # Reject schemas where two effectively required fields are incompatible with each other.
    effectively_required = set(required_set)
    for key, spec in normalized_props.items():
        if spec['type'] == 'files' and (spec.get('required_file') or spec.get('min_count', 0) > 0):
            effectively_required.add(key)
    for key, spec in normalized_props.items():
        for other in spec.get('incompatible_with', ()):
            if key in effectively_required and other in effectively_required:
                raise Rejected('Обязательные параметры конфликтуют между собой.')

    result = {'properties': normalized_props, 'required': list(required)}
    if top_modes is not None:
        result['adapter_modes'] = top_modes
    return result


def _validate_value(spec, value):
    ftype = spec['type']
    if ftype == 'string':
        if type(value) is not str or '\x00' in value:
            raise Rejected('Недопустимое строковое значение параметра.')
        min_len = spec.get('min_length', 0)
        max_len = spec.get('max_length', 10_000)
        if not min_len <= len(value) <= max_len:
            raise Rejected('Длина строки выходит за допустимые пределы.')
        return value
    if ftype == 'enum':
        if type(value) not in (str, int):
            raise Rejected('Недопустимое значение перечисления.')
        if not any(type(v) is type(value) and v == value for v in spec['values']):
            raise Rejected('Значение отсутствует в допустимом перечислении.')
        return value
    if ftype == 'integer':
        if not _is_int(value):
            raise Rejected('Недопустимое целочисленное значение параметра.')
        if ('minimum' in spec and value < spec['minimum']) or ('maximum' in spec and value > spec['maximum']):
            raise Rejected('Значение параметра выходит за допустимые пределы.')
        return value
    if ftype == 'number':
        if not _is_number(value):
            raise Rejected('Недопустимое числовое значение параметра.')
        if ('minimum' in spec and value < spec['minimum']) or ('maximum' in spec and value > spec['maximum']):
            raise Rejected('Числовое значение выходит за допустимые пределы.')
        return float(value) if type(value) is float else value
    if ftype == 'boolean':
        if type(value) is not bool:
            raise Rejected('Ожидалось логическое значение параметра.')
        return value
    if ftype == 'files':
        if not isinstance(value, list):
            raise Rejected('Ожидался список ссылок на файлы.')
        min_count = max(spec.get('min_count', 0), 1 if spec.get('required_file') else 0)
        max_count = spec.get('max_count', 1)
        if not min_count <= len(value) <= max_count:
            raise Rejected('Количество файлов выходит за допустимые пределы.')
        cleaned = []
        for entry in value:
            if isinstance(entry, str) and 1 <= len(entry) <= 256 and '\x00' not in entry:
                cleaned.append(entry)
            elif isinstance(entry, dict) and set(entry) <= {'kind', 'id', 'upload_id', 'ref'} and entry:
                if any(type(v) is not str or not 1 <= len(v) <= 256 or '\x00' in v for v in entry.values()):
                    raise Rejected('Некорректная ссылка на файл.')
                cleaned.append(dict(entry))
            else:
                raise Rejected('Некорректная ссылка на файл.')
        return cleaned
    raise Rejected('Неподдерживаемый тип параметра.')


def normalize_inputs(schema, params, *, mode=None):
    """Validate and normalize params against an R1-14 FieldSpec schema."""
    clean_schema = validate_r14_schema(schema)
    props = clean_schema['properties']
    if mode is not None:
        if type(mode) is not str or not MODE_RE.fullmatch(mode):
            raise Rejected('Некорректный режим адаптера.')
        if 'adapter_modes' in clean_schema and mode not in clean_schema['adapter_modes']:
            raise Rejected('Режим адаптера не поддерживается этой моделью.')

    if not isinstance(params, dict) or set(params) - set(props):
        raise Rejected('Недопустимые параметры модели.')

    # Build symmetric incompatibility graph.
    incompat = {k: set(v.get('incompatible_with', ())) for k, v in props.items()}
    for key, peers in list(incompat.items()):
        for peer in peers:
            incompat[peer].add(key)

    provided_keys = set(params.keys())
    for key in provided_keys:
        if incompat[key] & provided_keys:
            raise Rejected('Обнаружена несовместимая комбинация параметров.')
        if mode is not None and 'adapter_modes' in props[key] and mode not in props[key]['adapter_modes']:
            raise Rejected('Параметр недоступен для выбранного режима адаптера.')

    normalized = {}
    for key, value in params.items():
        normalized[key] = _validate_value(props[key], value)

    # Apply defaults for omitted fields that do not conflict with explicitly provided fields.
    for key, spec in props.items():
        if key in normalized:
            continue
        if 'default' in spec:
            if incompat[key] & provided_keys:
                continue
            if mode is not None and 'adapter_modes' in spec and mode not in spec['adapter_modes']:
                continue
            normalized[key] = deepcopy(spec['default'])

    # Verify required fields and required files.
    for key in clean_schema['required']:
        if key not in normalized:
            raise Rejected('Не указан обязательный параметр модели.')
    for key, spec in props.items():
        if spec['type'] == 'files':
            min_count = max(spec.get('min_count', 0), 1 if spec.get('required_file') else 0)
            if min_count > 0 and (key not in normalized or len(normalized[key]) < min_count):
                raise Rejected('Не прикреплён обязательный файл.')

    # Final symmetric incompatibility check across normalized inputs.
    final_keys = set(normalized.keys())
    for key in final_keys:
        if incompat[key] & final_keys:
            raise Rejected('Обнаружена несовместимая комбинация параметров.')

    return normalized


def build_form_preview(schema):
    """Build deterministic UI-ready form preview metadata without launching generation."""
    clean_schema = validate_r14_schema(schema)
    props = clean_schema['properties']
    required_set = set(clean_schema['required'])
    fields = []
    for name, spec in props.items():
        ftype = spec['type']
        constraints = {}
        for ck in ('min_length', 'max_length', 'minimum', 'maximum', 'values',
                   'allowed_mime', 'max_size_bytes', 'min_count', 'max_count',
                   'required_file', 'incompatible_with', 'adapter_modes'):
            if ck in spec:
                constraints[ck] = deepcopy(spec[ck])
        fields.append({
            'name': name,
            'type': ftype,
            'label': spec.get('label') or spec.get('title') or name,
            'description': spec.get('description', ''),
            'required': name in required_set or (ftype == 'files' and (bool(spec.get('required_file')) or spec.get('min_count', 0) > 0)),
            'default': deepcopy(spec['default']) if 'default' in spec else None,
            'constraints': constraints,
        })
    return {
        'fields': fields,
        'required': list(clean_schema['required']),
        'adapter_modes': list(clean_schema['adapter_modes']) if 'adapter_modes' in clean_schema else None,
        'field_count': len(fields),
        'has_files': any(f['type'] == 'files' for f in fields),
    }


async def _default_upload_resolver(conn, user, ref):
    """Resolve an owned media file from existing library/work tables; never creates a second upload store."""
    if isinstance(ref, str):
        kind, sep, ident = ref.partition(':')
        if not sep:
            kind, ident = 'image', ref
    elif isinstance(ref, dict):
        kind = ref.get('kind', 'image')
        ident = ref.get('id') or ref.get('upload_id') or ref.get('ref')
    else:
        return None
    if not ident:
        return None
    try:
        uid = UUID(str(ident))
    except (ValueError, TypeError):
        return None
    if kind == 'image':
        data = await conn.fetchval(
            'SELECT image FROM image_works WHERE id=$1 AND user_id=$2 AND expires_at>now()',
            uid, user,
        )
    elif kind == 'video':
        data = await conn.fetchval(
            "SELECT video FROM video_jobs WHERE id=$1 AND user_id=$2 AND status='succeeded' AND expires_at>now()",
            uid, user,
        )
    elif kind == 'audio':
        data = await conn.fetchval(
            'SELECT audio FROM task_speech_works WHERE id=$1 AND user_id=$2 AND expires_at>now()',
            uid, user,
        )
    elif kind == 'music':
        data = await conn.fetchval(
            "SELECT mp3 FROM clodex_music_jobs WHERE id=$1 AND user_id=$2 AND expires_at>now() AND status IN ('ready','delivering','delivered','delivery_unknown')",
            uid, user,
        )
    elif kind in ('r116', 'upload'):
        data = await conn.fetchval(
            """SELECT payload FROM owned_uploads
               WHERE id=$1 AND owner_id=$2 AND purpose='generation'
                 AND state IN ('staged', 'attached')
                 AND (state = 'attached' OR expires_at > now())""",
            uid, user,
        )
    else:
        return None
    if data is None:
        return None
    return bytes(data)


async def validate_submission_inputs(conn, cfg, user, schema, params, *, mode=None, upload_resolver=None):
    """Shared input + owned file magic-byte validator used by HTTP and bot launch seams."""
    from .r106_library import media_type

    normalized = normalize_inputs(schema, params, mode=mode)
    props = schema['properties']
    resolver = upload_resolver or _default_upload_resolver

    for key, spec in props.items():
        if spec['type'] != 'files' or key not in normalized:
            continue
        allowed = set(spec['allowed_mime']) & SAFE_MIME_ALLOWLIST
        max_size = spec['max_size_bytes']
        verified_files = []
        for ref in normalized[key]:
            resolved = await resolver(conn, user, ref)
            if isinstance(resolved, dict):
                owner = resolved.get('user_id')
                data = resolved.get('data')
                if owner is not None and str(owner) != str(user):
                    raise Rejected('Файл не принадлежит текущему пользователю.')
            else:
                data = resolved
            if not isinstance(data, (bytes, bytearray)) or not data:
                raise Rejected('Файл не найден или недоступен.')
            raw = bytes(data)
            if len(raw) > max_size:
                raise Rejected('Размер файла превышает допустимый лимит.')
            detected = media_type(raw)
            if detected not in allowed:
                raise Rejected('Фактический тип файла не соответствует разрешённым форматам.')
            verified_files.append({
                'ref': ref if isinstance(ref, str) else f"{ref.get('kind', 'file')}:{ref.get('id') or ref.get('upload_id') or ref.get('ref')}",
                'mime': detected,
                'size_bytes': len(raw),
                'sha256': hashlib.sha256(raw).hexdigest(),
            })
        normalized[key] = verified_files

    return normalized


def validate_params(schema, params):
    """Validate params against either a legacy integer schema or an R1-14 FieldSpec schema."""
    normalize_inputs(schema, params)


async def published_version(conn, provider, model, operation):
    from .model_policy import canonical
    model = canonical(provider, model, operation)
    row = await conn.fetchrow('''
        SELECT v.version, v.schema::text FROM model_capability_versions v
        JOIN approved_models a ON (a.provider,a.model_id,a.operation)=(v.provider,v.model_id,v.operation)
        WHERE v.provider=$1 AND v.model_id=$2 AND v.operation=$3 AND v.published
        ''', provider, model, operation)
    if not row:
        return None
    return {'version': str(row['version']), 'schema': json.loads(row['schema'])}


async def snapshot(conn, request, *, user=None, cfg=None, mode=None, upload_resolver=None):
    version = await published_version(conn, request.provider, request.model, request.operation)
    if version:
        if user is not None:
            await validate_submission_inputs(
                conn, cfg, user, version['schema'], request.params,
                mode=mode, upload_resolver=upload_resolver,
            )
        else:
            validate_params(version['schema'], request.params)
    return version


async def parameter_card(conn, model, operation, params, label):
    """Intersect the adapter request with the published rules."""
    version = await published_version(conn, 'clodex', model, operation) if conn is not None else None
    if version:
        try:
            validate_params(version['schema'], params)
        except Rejected:
            return None
    return {'params': params, 'label': label}


async def flux_card(conn):
    from .tariff_admin import default_params
    params = default_params('clodex', 'images.generate')
    return await parameter_card(conn, FLUX_MODEL, 'images.generate', params, f"Количество изображений: {params['n']}")


async def veo_card(conn, model):
    from .video import VIDEO_PARAMS
    p = VIDEO_PARAMS
    return await parameter_card(conn, model, 'video', p,
                                f"{p['duration']} с · {p['resolution']} · {p['aspect_ratio']}")


async def validate_pinned(conn, request, *, user=None, cfg=None, mode=None, upload_resolver=None):
    if request.model_version is None:
        return  # Existing quotes have no invented historical version.
    from .model_policy import canonical
    data = request.model_version
    if not isinstance(data, dict) or set(data) != {'version', 'schema'}:
        raise Rejected('Некорректная версия модели.')
    try:
        version = UUID(data['version'])
    except (ValueError, TypeError, AttributeError):
        raise Rejected('Некорректная версия модели.') from None
    saved = await conn.fetchval('''SELECT schema::text FROM model_capability_versions
        WHERE provider=$1 AND model_id=$2 AND operation=$3 AND version=$4''',
        request.provider, canonical(request.provider, request.model, request.operation), request.operation, version)
    if saved is None or json.loads(saved) != data['schema']:
        raise Rejected('Версия модели недоступна.')
    if user is not None:
        await validate_submission_inputs(
            conn, cfg, user, data['schema'], request.params,
            mode=mode, upload_resolver=upload_resolver,
        )
    else:
        validate_params(data['schema'], request.params)


async def stage(policy, user, external, provider, model, operation, schema):
    from .model_policy import admitted, canonical
    validate_schema(schema)
    model = canonical(provider, model, operation)
    async with policy.app.pool.acquire() as conn, conn.transaction():
        await policy.app.pricing.admin(conn, user, external)
        await conn.execute('SELECT pg_advisory_xact_lock($1::bigint)', POLICY_LOCK)
        if not await admitted(conn, provider, model, operation, include_hidden=True):
            raise Rejected('Модель не допущена.')
        version = uuid4()
        await conn.execute('''INSERT INTO model_capability_versions(provider,model_id,operation,version,schema,published,state,actor_id,schema_hash)
                              VALUES($1,$2,$3,$4,$5::jsonb,false,'draft',$6,$7)''',
                           provider, model, operation, version, json.dumps(schema), user, schema_hash(schema))
        return version


async def publish(policy, user, external, provider, model, operation, version):
    from .model_policy import admitted, canonical
    model = canonical(provider, model, operation)
    async with policy.app.pool.acquire() as conn, conn.transaction():
        await policy.app.pricing.admin(conn, user, external)
        await conn.execute('SELECT pg_advisory_xact_lock($1::bigint)', POLICY_LOCK)
        if not await admitted(conn, provider, model, operation, include_hidden=True):
            raise Rejected('Модель не допущена.')
        raw = await conn.fetchval('''SELECT schema::text FROM model_capability_versions
            WHERE provider=$1 AND model_id=$2 AND operation=$3 AND version=$4 FOR UPDATE''',
            provider, model, operation, version)
        if raw is None:
            raise Rejected('Версия модели не найдена.')
        validate_schema(json.loads(raw))
        await conn.execute('''UPDATE model_capability_versions SET published=false, state='superseded'
            WHERE provider=$1 AND model_id=$2 AND operation=$3 AND published''', provider, model, operation)
        await conn.execute('''UPDATE model_capability_versions SET published=true, state='published'
            WHERE provider=$1 AND model_id=$2 AND operation=$3 AND version=$4''', provider, model, operation, version)
