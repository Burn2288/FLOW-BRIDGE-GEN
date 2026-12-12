"""R1-14 canonical model/category bindings, guarded capability/route lifecycle, and pinned job snapshots."""
from copy import deepcopy
import hashlib
import json
import re
from uuid import UUID, uuid4

from .core import Rejected
from .model_capabilities import build_form_preview, schema_hash, validate_r14_schema

CANONICAL_CATEGORIES = ('image', 'video', 'audio', 'music')
ALL_MODEL_CATEGORIES = ('image', 'video', 'audio', 'music', 'chat')
SELECTION_POLICIES = ('deterministic_priority', 'explicit_user_choice')
OP_TO_CATEGORY = {
    'images.generate': 'image',
    'video': 'video',
    'audio.speech': 'audio',
    'audio.generate': 'music',
    'chat': 'chat',
}
_REV_RE = re.compile(r'^(0|[1-9][0-9]{0,17})$')


class RoutingError(Rejected):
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


def _parse_uuid(value, *, code='INVALID_INPUT', status=422):
    try:
        return UUID(str(value))
    except (ValueError, TypeError, AttributeError):
        raise RoutingError(code, 'Некорректный идентификатор.', status) from None


def _parse_revision(value):
    if type(value) is int and 0 <= value < 2**63:
        return value
    if isinstance(value, str) and _REV_RE.fullmatch(value):
        parsed = int(value)
        if parsed < 2**63:
            return parsed
    raise RoutingError('INVALID_REVISION', 'Некорректная ревизия.', 422)


def _parse_reason(body, *, required=True, default=''):
    value = body.get('reason')
    if value is None:
        if not required:
            return default
        raise RoutingError('REASON_REQUIRED', 'Укажите причину изменения.', 422)
    if not isinstance(value, str) or not 1 <= len(value.strip()) <= 200 or '\x00' in value:
        raise RoutingError('REASON_REQUIRED', 'Причина должна быть непустой строкой до 200 символов.', 422)
    return value.strip()


def _parse_category(value, *, allow_chat=False):
    allowed = ALL_MODEL_CATEGORIES if allow_chat else CANONICAL_CATEGORIES
    if not isinstance(value, str) or value not in allowed:
        raise RoutingError('INVALID_CATEGORY', 'Недопустимая категория.', 422)
    return value


def _route_config_hash(category, enabled, selection_policy, bindings):
    payload = {
        'category': category,
        'enabled': bool(enabled),
        'selection_policy': selection_policy,
        'bindings': bindings,
        'allow_paid_fallback_after_unknown': False,
    }
    return hashlib.sha256(_json(payload).encode('utf-8')).hexdigest()


async def _authority(conn, actor, *, lock=True):
    from .admin_authority import current_capabilities
    if await current_capabilities(conn, actor, lock=lock) is None:
        raise RoutingError('ADMIN_REQUIRED', 'Требуются права администратора.', 403)


async def _operation(conn, actor, operation_id, command):
    await _authority(conn, actor, lock=True)
    op = _parse_uuid(operation_id, code='INVALID_IDEMPOTENCY_KEY', status=422)
    digest = hashlib.sha256(_json(command).encode('utf-8')).hexdigest()
    await conn.execute('SELECT pg_advisory_xact_lock(hashtextextended($1, 114))', f'{actor}:{op}')
    old = await conn.fetchrow(
        'SELECT request_hash, result FROM r114_admin_operations WHERE actor_id=$1 AND operation_id=$2',
        actor, op,
    )
    if old:
        if old['request_hash'] != digest:
            raise RoutingError('IDEMPOTENCY_CONFLICT', 'Ключ идемпотентности уже использован для другой команды.', 409)
        return op, digest, _decode(old['result'])
    return op, digest, None


async def _receipt(conn, actor, op, digest, result):
    await conn.execute(
        'INSERT INTO r114_admin_operations(actor_id, operation_id, request_hash, result) VALUES($1,$2,$3,$4::jsonb)',
        actor, op, digest, _json(result),
    )
    return result


def _provider_active(row):
    if row['ph_key'] is None:
        return True
    return bool(row['ph_enabled'] and not row['ph_archived'])


def _model_dto(row):
    prov_ver = row['provider_config_version'] or row['ph_published_id']
    return {
        'id': str(row['binding_id']),
        'binding_id': str(row['binding_id']),
        'provider': row['provider'],
        'model_id': row['model_id'],
        'operation': row['operation'],
        'category': row['category'],
        'title': row['title'],
        'display_name': row['title'],
        'visibility': row['visibility'],
        'visibility_version': str(row['visibility_version']),
        'provider_enabled': _provider_active(row),
        'provider_config_version': str(prov_ver) if prov_ver is not None else None,
        'capability_version': str(row['published_version']) if row['published_version'] is not None else None,
        'capability_revision': str(row['capability_revision']),
        'draft_version': str(row['capability_draft_id']) if row['capability_draft_id'] is not None else None,
        'allow_auto_approve': False,
    }


_MODEL_SELECT = """
    SELECT m.binding_id, m.provider, m.model_id, m.operation, m.category, m.title,
           m.visibility, m.visibility_version, m.provider_config_version,
           m.capability_revision, m.capability_draft_id,
           pv.version AS published_version, pv.schema AS published_schema,
           dv.schema AS draft_schema,
           ph.provider_key AS ph_key, ph.enabled AS ph_enabled, ph.archived AS ph_archived,
           ph.published_id AS ph_published_id
    FROM approved_models m
    LEFT JOIN model_capability_versions pv
           ON (pv.provider, pv.model_id, pv.operation) = (m.provider, m.model_id, m.operation)
          AND pv.published
    LEFT JOIN model_capability_versions dv
           ON dv.version = m.capability_draft_id
    LEFT JOIN provider_registry_heads ph
           ON ph.provider_key = m.provider
"""


async def _fetch_model_row(conn, binding_id, *, for_update=False):
    bid = _parse_uuid(binding_id)
    if for_update:
        await conn.execute('SELECT pg_advisory_xact_lock(hashtextextended($1, 1141))', str(bid))
        locked = await conn.fetchval('SELECT binding_id FROM approved_models WHERE binding_id=$1 FOR UPDATE', bid)
        if locked is None:
            raise RoutingError('NOT_FOUND', 'Модель не найдена.', 404)
    row = await conn.fetchrow(_MODEL_SELECT + ' WHERE m.binding_id=$1', bid)
    if row is None:
        raise RoutingError('NOT_FOUND', 'Модель не найдена.', 404)
    return row


async def resolve_model_key(conn, binding_id):
    bid = _parse_uuid(binding_id)
    row = await conn.fetchrow(
        'SELECT binding_id, provider, model_id, operation, title, visibility, visibility_version '
        'FROM approved_models WHERE binding_id=$1',
        bid,
    )
    if row is None:
        raise RoutingError('NOT_FOUND', 'Модель не найдена.', 404)
    return dict(row)


async def list_models(conn, *, category=None, cursor=None, limit=20):
    if type(limit) is not int or not 1 <= limit <= 50:
        raise RoutingError('INVALID_LIMIT', 'Недопустимый размер страницы.', 422)
    cat = _parse_category(category, allow_chat=True) if category is not None else None
    cur_bid = _parse_uuid(cursor) if cursor is not None else None
    rows = await conn.fetch(
        _MODEL_SELECT + """
        WHERE ($1::text IS NULL OR m.category=$1)
          AND ($2::uuid IS NULL OR m.binding_id > $2)
        ORDER BY m.binding_id ASC
        LIMIT $3
        """,
        cat, cur_bid, limit + 1,
    )
    items = [_model_dto(r) for r in rows[:limit]]
    next_cursor = str(rows[limit - 1]['binding_id']) if len(rows) > limit else None
    return {'items': items, 'next_cursor': next_cursor}


async def get_model(conn, binding_id):
    row = await _fetch_model_row(conn, binding_id)
    dto = _model_dto(row)
    pub_schema = _decode(row['published_schema'])
    draft_schema = _decode(row['draft_schema'])
    shown = draft_schema if draft_schema is not None else pub_schema
    dto.update({
        'published_version': dto['capability_version'],
        'revision': dto['capability_revision'],
        'input_schema': pub_schema,
        'draft_schema': draft_schema,
        'form_preview': build_form_preview(shown) if shown is not None else None,
    })
    return dto


async def get_model_capabilities(conn, binding_id):
    return await get_model(conn, binding_id)


async def get_user_model_capabilities(conn, binding_id):
    """Authenticated user capability read; blocks hidden models, disabled studios, or disabled providers."""
    row = await _fetch_model_row(conn, binding_id)
    if row['visibility'] != 'VISIBLE':
        raise RoutingError('MODEL_HIDDEN', 'Модель недоступна.', 403)
    if not _provider_active(row):
        raise RoutingError('PROVIDER_DISABLED', 'Агрегатор временно отключён.', 403)
    category = row['category']
    if category in CANONICAL_CATEGORIES:
        head = await conn.fetchrow('SELECT enabled, published_id FROM r114_studio_route_heads WHERE category=$1', category)
        if head is not None:
            if not head['enabled']:
                raise RoutingError('STUDIO_DISABLED', 'Студия временно отключена.', 403)
            if head['published_id'] is not None:
                pub = await conn.fetchrow(
                    'SELECT enabled, bindings FROM generation_route_versions WHERE id=$1',
                    head['published_id'],
                )
                if pub is not None:
                    if not pub['enabled']:
                        raise RoutingError('STUDIO_DISABLED', 'Студия временно отключена.', 403)
                    entries = _decode(pub['bindings']) or []
                    bid_str = str(row['binding_id'])
                    if not any(e.get('binding_id') == bid_str and e.get('enabled', True) for e in entries):
                        raise RoutingError('NO_ELIGIBLE_ROUTE', 'Модель недоступна в активном маршруте.', 403)
    pub_schema = _decode(row['published_schema'])
    return {
        'binding_id': str(row['binding_id']),
        'provider': row['provider'],
        'model_id': row['model_id'],
        'operation': row['operation'],
        'category': category,
        'title': row['title'],
        'display_name': row['title'],
        'capability_version': str(row['published_version']) if row['published_version'] is not None else None,
        'input_schema': pub_schema,
        'form_preview': build_form_preview(pub_schema) if pub_schema is not None else None,
    }


def _schema_diff(before, after):
    before_props = (before or {}).get('properties', {})
    after_props = (after or {}).get('properties', {})
    before_keys, after_keys = set(before_props), set(after_props)
    added = sorted(after_keys - before_keys)
    removed = sorted(before_keys - after_keys)
    changed = sorted(k for k in (before_keys & after_keys) if before_props[k] != after_props[k])
    unchanged = sorted(k for k in (before_keys & after_keys) if before_props[k] == after_props[k])
    return {
        'added_fields': added,
        'removed_fields': removed,
        'changed_fields': changed,
        'unchanged_fields': unchanged,
        'required_before': list((before or {}).get('required', [])),
        'required_after': list((after or {}).get('required', [])),
    }


def _cap_version_dto(row):
    return {
        'id': str(row['version']),
        'version': str(row['version']),
        'revision': str(row['revision']),
        'state': row['state'],
        'published': bool(row['published']),
        'schema': _decode(row['schema']),
        'schema_hash': row['schema_hash'],
        'actor_id': str(row['actor_id']) if row['actor_id'] is not None else None,
        'reason': row['reason'],
        'source_version': str(row['source_version']) if row['source_version'] is not None else None,
        'created_at': row['created_at'].isoformat(),
    }


async def save_capability_draft(conn, actor, binding_id, body, operation_id):
    bid = _parse_uuid(binding_id)
    reason = _parse_reason(body)
    expected = _parse_revision(body.get('expected_revision'))
    if 'schema' not in body:
        raise RoutingError('INVALID_SCHEMA', 'Требуется схема параметров.', 422)
    clean_schema = validate_r14_schema(body['schema'])
    op, digest, replay = await _operation(conn, actor, operation_id, {
        'action': 'cap.draft', 'binding_id': str(bid), 'expected_revision': expected,
        'reason': reason, 'schema': clean_schema,
    })
    if replay is not None:
        return replay
    row = await _fetch_model_row(conn, bid, for_update=True)
    if row['capability_revision'] != expected:
        raise RoutingError('STALE_REVISION', 'Ревизия возможностей модели изменилась.', 409)
    if row['capability_draft_id'] is not None:
        await conn.execute(
            "UPDATE model_capability_versions SET state='discarded', published=false WHERE version=$1 AND state='draft'",
            row['capability_draft_id'],
        )
    new_rev = expected + 1
    ver = uuid4()
    s_hash = schema_hash(clean_schema)
    await conn.execute(
        """INSERT INTO model_capability_versions(
               provider, model_id, operation, version, schema, published,
               revision, state, actor_id, reason, schema_hash)
           VALUES($1,$2,$3,$4,$5::jsonb,false,$6,'draft',$7,$8,$9)""",
        row['provider'], row['model_id'], row['operation'], ver,
        _json(clean_schema), new_rev, actor, reason, s_hash,
    )
    await conn.execute(
        'UPDATE approved_models SET capability_revision=$2, capability_draft_id=$3 WHERE binding_id=$1',
        bid, new_rev, ver,
    )
    await conn.execute(
        """INSERT INTO r114_capability_audit(
               id, binding_id, provider, model_id, operation, revision, version_id, actor_id, action, reason)
           VALUES($1,$2,$3,$4,$5,$6,$7,$8,'capabilities.draft_saved',$9)""",
        uuid4(), bid, row['provider'], row['model_id'], row['operation'], new_rev, ver, actor, reason,
    )
    result = {
        'binding_id': str(bid),
        'revision': str(new_rev),
        'draft_version': str(ver),
        'published_version': str(row['published_version']) if row['published_version'] is not None else None,
        'schema': clean_schema,
        'schema_hash': s_hash,
        'form_preview': build_form_preview(clean_schema),
    }
    return await _receipt(conn, actor, op, digest, result)


async def discard_capability_draft(conn, actor, binding_id, body, operation_id=None):
    bid = _parse_uuid(binding_id)
    reason = _parse_reason(body, required=False, default='Draft discarded')
    expected = _parse_revision(body.get('expected_revision'))
    if operation_id is not None:
        op, digest, replay = await _operation(conn, actor, operation_id, {
            'action': 'cap.discard', 'binding_id': str(bid), 'expected_revision': expected, 'reason': reason,
        })
        if replay is not None:
            return replay
    else:
        await _authority(conn, actor, lock=True)
        op = digest = None
    row = await _fetch_model_row(conn, bid, for_update=True)
    if row['capability_revision'] != expected:
        raise RoutingError('STALE_REVISION', 'Ревизия возможностей модели изменилась.', 409)
    if row['capability_draft_id'] is None:
        raise RoutingError('NO_DRAFT', 'Активный черновик отсутствует.', 404)
    draft_id = row['capability_draft_id']
    new_rev = expected + 1
    await conn.execute(
        "UPDATE model_capability_versions SET state='discarded', published=false WHERE version=$1 AND state='draft'",
        draft_id,
    )
    await conn.execute(
        'UPDATE approved_models SET capability_revision=$2, capability_draft_id=NULL WHERE binding_id=$1',
        bid, new_rev,
    )
    await conn.execute(
        """INSERT INTO r114_capability_audit(
               id, binding_id, provider, model_id, operation, revision, version_id, actor_id, action, reason)
           VALUES($1,$2,$3,$4,$5,$6,$7,$8,'capabilities.draft_discarded',$9)""",
        uuid4(), bid, row['provider'], row['model_id'], row['operation'], new_rev, draft_id, actor, reason,
    )
    result = {'binding_id': str(bid), 'revision': str(new_rev), 'discarded_version': str(draft_id)}
    if op is not None:
        return await _receipt(conn, actor, op, digest, result)
    return result


async def preview_capabilities(conn, actor, binding_id, body):
    await _authority(conn, actor, lock=True)
    bid = _parse_uuid(binding_id)
    expected = _parse_revision(body.get('expected_revision'))
    row = await _fetch_model_row(conn, bid)
    if row['capability_revision'] != expected:
        raise RoutingError('STALE_REVISION', 'Ревизия возможностей модели изменилась.', 409)
    source_raw = body.get('source_version') or body.get('draft_version')
    if not source_raw:
        raise RoutingError('INVALID_INPUT', 'Требуется идентификатор версии черновика.', 422)
    target_ver = _parse_uuid(source_raw)
    if not body.get('source_version') and target_ver != row['capability_draft_id']:
        raise RoutingError('STALE_PREVIEW', 'Черновик устарел или заменён.', 409)
    ver_row = await conn.fetchrow(
        """SELECT version, schema, schema_hash, state FROM model_capability_versions
           WHERE version=$1 AND provider=$2 AND model_id=$3 AND operation=$4""",
        target_ver, row['provider'], row['model_id'], row['operation'],
    )
    if ver_row is None or ver_row['state'] == 'discarded':
        raise RoutingError('STALE_PREVIEW', 'Версия недоступна для предпросмотра.', 409)
    target_schema = validate_r14_schema(_decode(ver_row['schema']))
    fp = ver_row['schema_hash'] or schema_hash(target_schema)
    pub_schema = _decode(row['published_schema'])
    diff = _schema_diff(pub_schema, target_schema)
    form_preview = build_form_preview(target_schema)
    preview_id = uuid4()
    preview_payload = {
        'diff': diff,
        'form_preview': form_preview,
        'affected_categories': [row['category']],
    }
    await conn.execute(
        """INSERT INTO r114_capability_previews(
               id, binding_id, provider, model_id, operation, version_id,
               head_revision, fingerprint, actor_id, result)
           VALUES($1,$2,$3,$4,$5,$6,$7,$8,$9,$10::jsonb)""",
        preview_id, bid, row['provider'], row['model_id'], row['operation'],
        target_ver, row['capability_revision'], fp, actor, _json(preview_payload),
    )
    return {
        'preview_id': str(preview_id),
        'fingerprint': fp,
        'revision': str(row['capability_revision']),
        'version_id': str(target_ver),
        'diff': diff,
        'form_preview': form_preview,
        'affected_categories': [row['category']],
    }


async def publish_capabilities(conn, actor, binding_id, body, operation_id):
    bid = _parse_uuid(binding_id)
    reason = _parse_reason(body)
    expected = _parse_revision(body.get('expected_revision'))
    preview_id = _parse_uuid(body.get('preview_id'), code='STALE_PREVIEW', status=409)
    fp = body.get('fingerprint')
    if not isinstance(fp, str) or not fp:
        raise RoutingError('STALE_PREVIEW', 'Отпечаток предпросмотра обязателен.', 409)
    op, digest, replay = await _operation(conn, actor, operation_id, {
        'action': 'cap.publish', 'binding_id': str(bid), 'expected_revision': expected,
        'preview_id': str(preview_id), 'fingerprint': fp, 'reason': reason,
    })
    if replay is not None:
        return replay
    row = await _fetch_model_row(conn, bid, for_update=True)
    if row['capability_revision'] != expected:
        raise RoutingError('STALE_REVISION', 'Ревизия возможностей модели изменилась.', 409)
    draft_id = row['capability_draft_id']
    if draft_id is None:
        raise RoutingError('NO_DRAFT', 'Нет черновика для публикации.', 409)
    draft_row = await conn.fetchrow(
        "SELECT version, schema, schema_hash, state FROM model_capability_versions WHERE version=$1 AND state='draft' FOR UPDATE",
        draft_id,
    )
    if draft_row is None:
        raise RoutingError('STALE_PREVIEW', 'Черновик больше не активен.', 409)
    draft_schema = validate_r14_schema(_decode(draft_row['schema']))
    draft_fp = draft_row['schema_hash'] or schema_hash(draft_schema)
    valid_preview = await conn.fetchval(
        """SELECT EXISTS(
               SELECT 1 FROM r114_capability_previews
               WHERE id=$1 AND binding_id=$2 AND version_id=$3
                 AND head_revision=$4 AND fingerprint=$5 AND actor_id=$6 AND expires_at > now()
           )""",
        preview_id, bid, draft_id, expected, fp, actor,
    )
    if not valid_preview or draft_fp != fp:
        raise RoutingError('STALE_PREVIEW', 'Предпросмотр устарел. Выполните предпросмотр заново.', 409)
    new_rev = expected + 1
    await conn.execute(
        """UPDATE model_capability_versions SET published=false, state='superseded'
           WHERE provider=$1 AND model_id=$2 AND operation=$3 AND published""",
        row['provider'], row['model_id'], row['operation'],
    )
    await conn.execute(
        "UPDATE model_capability_versions SET published=true, state='published' WHERE version=$1",
        draft_id,
    )
    await conn.execute(
        'UPDATE approved_models SET capability_revision=$2, capability_draft_id=NULL WHERE binding_id=$1',
        bid, new_rev,
    )
    await conn.execute(
        """INSERT INTO r114_capability_audit(
               id, binding_id, provider, model_id, operation, revision, version_id, actor_id, action, reason)
           VALUES($1,$2,$3,$4,$5,$6,$7,$8,'capabilities.published',$9)""",
        uuid4(), bid, row['provider'], row['model_id'], row['operation'], new_rev, draft_id, actor, reason,
    )
    result = {
        'binding_id': str(bid),
        'revision': str(new_rev),
        'published_version': str(draft_id),
        'schema': draft_schema,
        'schema_hash': draft_fp,
        'form_preview': build_form_preview(draft_schema),
    }
    return await _receipt(conn, actor, op, digest, result)


async def rollback_capabilities(conn, actor, binding_id, body, operation_id):
    bid = _parse_uuid(binding_id)
    reason = _parse_reason(body)
    expected = _parse_revision(body.get('expected_revision'))
    source_id = _parse_uuid(body.get('source_version'))
    preview_raw = body.get('preview_id')
    fp_raw = body.get('fingerprint')
    op, digest, replay = await _operation(conn, actor, operation_id, {
        'action': 'cap.rollback', 'binding_id': str(bid), 'expected_revision': expected,
        'source_version': str(source_id), 'preview_id': preview_raw, 'fingerprint': fp_raw, 'reason': reason,
    })
    if replay is not None:
        return replay
    row = await _fetch_model_row(conn, bid, for_update=True)
    if row['capability_revision'] != expected:
        raise RoutingError('STALE_REVISION', 'Ревизия возможностей модели изменилась.', 409)
    source = await conn.fetchrow(
        """SELECT version, schema, schema_hash, state FROM model_capability_versions
           WHERE version=$1 AND provider=$2 AND model_id=$3 AND operation=$4
             AND state IN ('published', 'superseded')""",
        source_id, row['provider'], row['model_id'], row['operation'],
    )
    if source is None:
        raise RoutingError('NOT_FOUND', 'Историческая версия для отката не найдена.', 404)
    src_schema = validate_r14_schema(_decode(source['schema']))
    src_fp = source['schema_hash'] or schema_hash(src_schema)
    if preview_raw is not None or fp_raw is not None:
        p_id = _parse_uuid(preview_raw, code='STALE_PREVIEW', status=409)
        valid_preview = await conn.fetchval(
            """SELECT EXISTS(
                   SELECT 1 FROM r114_capability_previews
                   WHERE id=$1 AND binding_id=$2 AND version_id=$3
                     AND head_revision=$4 AND fingerprint=$5 AND actor_id=$6 AND expires_at > now()
               )""",
            p_id, bid, source_id, expected, fp_raw, actor,
        )
        if not valid_preview or src_fp != fp_raw:
            raise RoutingError('STALE_PREVIEW', 'Предпросмотр отката устарел.', 409)
    new_rev = expected + 1
    new_ver = uuid4()
    if row['capability_draft_id'] is not None:
        await conn.execute(
            "UPDATE model_capability_versions SET state='discarded', published=false WHERE version=$1 AND state='draft'",
            row['capability_draft_id'],
        )
    await conn.execute(
        """UPDATE model_capability_versions SET published=false, state='superseded'
           WHERE provider=$1 AND model_id=$2 AND operation=$3 AND published""",
        row['provider'], row['model_id'], row['operation'],
    )
    await conn.execute(
        """INSERT INTO model_capability_versions(
               provider, model_id, operation, version, schema, published,
               revision, state, actor_id, reason, source_version, schema_hash)
           VALUES($1,$2,$3,$4,$5::jsonb,true,$6,'published',$7,$8,$9,$10)""",
        row['provider'], row['model_id'], row['operation'], new_ver,
        _json(src_schema), new_rev, actor, reason, source_id, src_fp,
    )
    await conn.execute(
        'UPDATE approved_models SET capability_revision=$2, capability_draft_id=NULL WHERE binding_id=$1',
        bid, new_rev,
    )
    await conn.execute(
        """INSERT INTO r114_capability_audit(
               id, binding_id, provider, model_id, operation, revision, version_id, actor_id, action, reason)
           VALUES($1,$2,$3,$4,$5,$6,$7,$8,'capabilities.rollback',$9)""",
        uuid4(), bid, row['provider'], row['model_id'], row['operation'], new_rev, new_ver, actor, reason,
    )
    result = {
        'binding_id': str(bid),
        'revision': str(new_rev),
        'published_version': str(new_ver),
        'source_version': str(source_id),
        'schema': src_schema,
        'schema_hash': src_fp,
        'form_preview': build_form_preview(src_schema),
    }
    return await _receipt(conn, actor, op, digest, result)


async def capability_versions(conn, binding_id, *, cursor=None, limit=20):
    if type(limit) is not int or not 1 <= limit <= 50:
        raise RoutingError('INVALID_LIMIT', 'Недопустимый размер страницы.', 422)
    row = await _fetch_model_row(conn, binding_id)
    after = _parse_revision(cursor) if cursor is not None else 2**63 - 1
    rows = await conn.fetch(
        """SELECT version, revision, state, published, schema, schema_hash,
                  actor_id, reason, source_version, created_at
           FROM model_capability_versions
           WHERE provider=$1 AND model_id=$2 AND operation=$3 AND revision < $4
           ORDER BY revision DESC, created_at DESC
           LIMIT $5""",
        row['provider'], row['model_id'], row['operation'], after, limit + 1,
    )
    audit_rows = await conn.fetch(
        """SELECT id, revision, version_id, actor_id, action, reason, created_at
           FROM r114_capability_audit
           WHERE binding_id=$1
           ORDER BY revision DESC, created_at DESC
           LIMIT 100""",
        row['binding_id'],
    )
    return {
        'items': [_cap_version_dto(r) for r in rows[:limit]],
        'next_cursor': str(rows[limit - 1]['revision']) if len(rows) > limit else None,
        'audit': [{
            'id': str(a['id']),
            'revision': str(a['revision']),
            'version_id': str(a['version_id']) if a['version_id'] is not None else None,
            'actor_id': str(a['actor_id']),
            'action': a['action'],
            'reason': a['reason'],
            'created_at': a['created_at'].isoformat(),
        } for a in audit_rows],
    }


# ---------------------------------------------------------------------------
# Studio switches & versioned category routing
# ---------------------------------------------------------------------------

async def _resolve_route_category(conn, route_ref):
    if isinstance(route_ref, str) and route_ref in CANONICAL_CATEGORIES:
        return route_ref, None
    try:
        vid = UUID(str(route_ref))
    except (ValueError, TypeError, AttributeError):
        raise RoutingError('NOT_FOUND', 'Маршрут категории не найден.', 404) from None
    cat = await conn.fetchval('SELECT category FROM generation_route_versions WHERE id=$1', vid)
    if cat is None:
        raise RoutingError('NOT_FOUND', 'Маршрут категории не найден.', 404)
    return cat, vid


async def _category_models_map(conn, category):
    rows = await conn.fetch(
        _MODEL_SELECT + ' WHERE m.category=$1 ORDER BY m.binding_id ASC',
        category,
    )
    return {str(r['binding_id']): r for r in rows}


def _enrich_bindings(raw_bindings, models_by_id):
    enriched = []
    if raw_bindings is None:
        for idx, (bid, row) in enumerate(sorted(models_by_id.items()), start=1):
            active = _provider_active(row)
            enriched.append({
                'binding_id': bid,
                'provider': row['provider'],
                'model_id': row['model_id'],
                'operation': row['operation'],
                'title': row['title'],
                'display_name': row['title'],
                'priority': idx,
                'enabled': row['visibility'] == 'VISIBLE' and active,
                'compatible': True,
                'visibility': row['visibility'],
                'provider_enabled': active,
            })
        return enriched
    for idx, entry in enumerate(raw_bindings, start=1):
        bid = str(entry['binding_id'])
        row = models_by_id.get(bid)
        if row is None:
            enriched.append({
                'binding_id': bid,
                'provider': None,
                'model_id': None,
                'operation': None,
                'title': bid,
                'display_name': bid,
                'priority': int(entry.get('priority', idx)),
                'enabled': False,
                'compatible': False,
                'visibility': 'MISSING',
                'provider_enabled': False,
            })
            continue
        active = _provider_active(row)
        enriched.append({
            'binding_id': bid,
            'provider': row['provider'],
            'model_id': row['model_id'],
            'operation': row['operation'],
            'title': row['title'],
            'display_name': row['title'],
            'priority': int(entry.get('priority', idx)),
            'enabled': bool(entry.get('enabled', True)),
            'compatible': True,
            'visibility': row['visibility'],
            'provider_enabled': active,
        })
    enriched.sort(key=lambda b: (b['priority'], b['binding_id']))
    return enriched


def _route_version_dto(row):
    if row is None:
        return None
    return {
        'id': str(row['id']),
        'category': row['category'],
        'revision': str(row['revision']),
        'state': row['state'],
        'enabled': bool(row['enabled']),
        'selection_policy': row['selection_policy'],
        'bindings': _decode(row['bindings']) or [],
        'allow_paid_fallback_after_unknown': False,
        'actor_id': str(row['actor_id']),
        'reason': row['reason'],
        'source_version': str(row['source_version']) if row['source_version'] is not None else None,
        'config_hash': row['config_hash'],
        'created_at': row['created_at'].isoformat(),
    }


async def _route_head(conn, category, *, for_update=False):
    cat = _parse_category(category)
    if for_update:
        await conn.execute('SELECT pg_advisory_xact_lock(hashtextextended($1, 1142))', cat)
        row = await conn.fetchrow('SELECT * FROM r114_studio_route_heads WHERE category=$1 FOR UPDATE', cat)
    else:
        row = await conn.fetchrow('SELECT * FROM r114_studio_route_heads WHERE category=$1', cat)
    if row is None:
        raise RoutingError('NOT_FOUND', 'Категория не найдена.', 404)
    return row


async def list_routes(conn, *, category=None, cursor=None, limit=20):
    if type(limit) is not int or not 1 <= limit <= 50:
        raise RoutingError('INVALID_LIMIT', 'Недопустимый размер страницы.', 422)
    cat = _parse_category(category) if category is not None else None
    if cursor is not None and cursor not in CANONICAL_CATEGORIES:
        raise RoutingError('INVALID_CURSOR', 'Некорректный курсор.', 422)
    heads = await conn.fetch(
        """SELECT * FROM r114_studio_route_heads
           WHERE ($1::text IS NULL OR category=$1)
             AND ($2::text IS NULL OR category > $2)
           ORDER BY category ASC
           LIMIT $3""",
        cat, cursor, limit + 1,
    )
    items = []
    for head in heads[:limit]:
        h_cat = head['category']
        models_by_id = await _category_models_map(conn, h_cat)
        pub = await conn.fetchrow('SELECT * FROM generation_route_versions WHERE id=$1', head['published_id']) if head['published_id'] else None
        draft = await conn.fetchrow('SELECT * FROM generation_route_versions WHERE id=$1', head['draft_id']) if head['draft_id'] else None
        raw_bindings = _decode(pub['bindings']) if pub is not None else None
        enriched = _enrich_bindings(raw_bindings, models_by_id)
        draft_dto = _route_version_dto(draft)
        if draft_dto is not None:
            draft_dto['enriched_bindings'] = _enrich_bindings(_decode(draft['bindings']), models_by_id)
        items.append({
            'id': h_cat,
            'category': h_cat,
            'revision': str(head['revision']),
            'enabled': bool(head['enabled']),
            'studio_enabled': bool(head['enabled']),
            'selection_policy': pub['selection_policy'] if pub is not None else 'deterministic_priority',
            'allow_paid_fallback_after_unknown': False,
            'bindings': enriched,
            'ordered_binding_ids': [b['binding_id'] for b in enriched],
            'published_id': str(head['published_id']) if head['published_id'] is not None else None,
            'draft_id': str(head['draft_id']) if head['draft_id'] is not None else None,
            'draft': draft_dto,
            'updated_at': head['updated_at'].isoformat(),
        })
    next_cursor = heads[limit - 1]['category'] if len(heads) > limit else None
    return {'items': items, 'next_cursor': next_cursor}


async def get_route(conn, route_ref, *, version_id=None):
    category, ref_ver = await _resolve_route_category(conn, route_ref)
    head = await _route_head(conn, category)
    models_by_id = await _category_models_map(conn, category)
    target_vid = _parse_uuid(version_id) if version_id is not None else (ref_ver or head['published_id'])
    shown_row = None
    if target_vid is not None:
        shown_row = await conn.fetchrow(
            'SELECT * FROM generation_route_versions WHERE id=$1 AND category=$2',
            target_vid, category,
        )
        if shown_row is None:
            raise RoutingError('NOT_FOUND', 'Версия маршрута не найдена.', 404)
    draft_row = await conn.fetchrow('SELECT * FROM generation_route_versions WHERE id=$1', head['draft_id']) if head['draft_id'] else None
    enriched = _enrich_bindings(_decode(shown_row['bindings']) if shown_row is not None else None, models_by_id)
    draft_dto = _route_version_dto(draft_row)
    if draft_dto is not None:
        draft_dto['enriched_bindings'] = _enrich_bindings(_decode(draft_row['bindings']), models_by_id)
        draft_dto['ordered_binding_ids'] = [b['binding_id'] for b in draft_dto['enriched_bindings']]
    shown_enabled = bool(shown_row['enabled']) if shown_row is not None else bool(head['enabled'])
    shown_policy = shown_row['selection_policy'] if shown_row is not None else 'deterministic_priority'
    version_dto = _route_version_dto(shown_row) if shown_row is not None else {
        'id': None,
        'category': category,
        'revision': str(head['revision']),
        'state': 'published',
        'enabled': bool(head['enabled']),
        'selection_policy': 'deterministic_priority',
        'allow_paid_fallback_after_unknown': False,
        'created_at': head['updated_at'].isoformat(),
        'actor_id': None,
        'reason': '',
        'source_version': None,
        'config_hash': _route_config_hash(category, head['enabled'], 'deterministic_priority', []),
    }
    return {
        'version': version_dto,
        'payload': {
            'category': category,
            'enabled': shown_enabled,
            'selection_policy': shown_policy,
            'ordered_binding_ids': [b['binding_id'] for b in enriched],
            'bindings': enriched,
            'allow_paid_fallback_after_unknown': False,
        },
        'draft': draft_dto,
        'revision': str(head['revision']),
        'studio_enabled': bool(head['enabled']),
        'published_id': str(head['published_id']) if head['published_id'] is not None else None,
        'draft_id': str(head['draft_id']) if head['draft_id'] is not None else None,
    }


async def _validate_route_bindings(conn, category, body):
    models_by_id = await _category_models_map(conn, category)
    if 'allow_paid_fallback_after_unknown' in body and body['allow_paid_fallback_after_unknown'] is not False:
        raise RoutingError('PAID_FALLBACK_FORBIDDEN', 'Автоматический платный fallback после неизвестного исхода запрещён.', 422)

    enabled = body.get('enabled', True)
    if type(enabled) is not bool:
        raise RoutingError('INVALID_INPUT', 'Поле enabled должно быть логическим.', 422)

    policy = body.get('selection_policy', 'deterministic_priority')
    if not isinstance(policy, str) or policy not in SELECTION_POLICIES:
        raise RoutingError('INVALID_POLICY', 'Недопустимая политика выбора маршрута.', 422)

    normalized = []
    seen = set()
    if 'ordered_binding_ids' in body:
        ids = body['ordered_binding_ids']
        if not isinstance(ids, list) or len(ids) > 100:
            raise RoutingError('INVALID_BINDINGS', 'Некорректный список привязок моделей.', 422)
        for idx, raw_id in enumerate(ids, start=1):
            bid = str(_parse_uuid(raw_id))
            if bid in seen:
                raise RoutingError('DUPLICATE_BINDING', 'Дублирующаяся привязка модели в маршруте.', 422)
            if bid not in models_by_id:
                raise RoutingError('INCOMPATIBLE_BINDING', 'Привязка не найдена или не относится к этой категории.', 422)
            seen.add(bid)
            normalized.append({'binding_id': bid, 'priority': idx, 'enabled': True})
    elif 'bindings' in body:
        entries = body['bindings']
        if not isinstance(entries, list) or len(entries) > 100:
            raise RoutingError('INVALID_BINDINGS', 'Некорректный список привязок моделей.', 422)
        for idx, entry in enumerate(entries, start=1):
            if not isinstance(entry, dict) or set(entry) - {'binding_id', 'priority', 'enabled'} or 'binding_id' not in entry:
                raise RoutingError('INVALID_BINDINGS', 'Некорректная запись привязки модели.', 422)
            bid = str(_parse_uuid(entry['binding_id']))
            if bid in seen:
                raise RoutingError('DUPLICATE_BINDING', 'Дублирующаяся привязка модели в маршруте.', 422)
            if bid not in models_by_id:
                raise RoutingError('INCOMPATIBLE_BINDING', 'Привязка не найдена или не относится к этой категории.', 422)
            prio = entry.get('priority', idx)
            if type(prio) is not int or not 1 <= prio <= 1000:
                raise RoutingError('INVALID_BINDINGS', 'Некорректный приоритет привязки.', 422)
            en = entry.get('enabled', True)
            if type(en) is not bool:
                raise RoutingError('INVALID_BINDINGS', 'Некорректный флаг активности привязки.', 422)
            seen.add(bid)
            normalized.append({'binding_id': bid, 'priority': prio, 'enabled': en})
        normalized.sort(key=lambda b: (b['priority'], b['binding_id']))
    else:
        raise RoutingError('INVALID_BINDINGS', 'Укажите ordered_binding_ids или bindings.', 422)

    return enabled, policy, normalized, models_by_id


async def create_route(conn, actor, body, operation_id):
    category = _parse_category(body.get('category'))
    return await save_route_draft(conn, actor, category, body, operation_id)


async def save_route_draft(conn, actor, route_ref, body, operation_id):
    category, _ = await _resolve_route_category(conn, route_ref)
    reason = _parse_reason(body)
    expected = _parse_revision(body.get('expected_revision'))
    enabled, policy, normalized, models_by_id = await _validate_route_bindings(conn, category, body)
    op, digest, replay = await _operation(conn, actor, operation_id, {
        'action': 'route.draft', 'category': category, 'expected_revision': expected,
        'enabled': enabled, 'selection_policy': policy, 'bindings': normalized, 'reason': reason,
    })
    if replay is not None:
        return replay
    head = await _route_head(conn, category, for_update=True)
    if head['revision'] != expected:
        raise RoutingError('STALE_REVISION', 'Ревизия маршрута категории изменилась.', 409)
    if head['draft_id'] is not None:
        await conn.execute(
            "UPDATE generation_route_versions SET state='discarded' WHERE id=$1 AND state='draft'",
            head['draft_id'],
        )
    new_rev = expected + 1
    ver_id = uuid4()
    c_hash = _route_config_hash(category, enabled, policy, normalized)
    await conn.execute(
        """INSERT INTO generation_route_versions(
               id, category, revision, state, enabled, selection_policy,
               bindings, allow_paid_fallback_after_unknown, actor_id, reason, config_hash)
           VALUES($1,$2,$3,'draft',$4,$5,$6::jsonb,false,$7,$8,$9)""",
        ver_id, category, new_rev, enabled, policy, _json(normalized), actor, reason, c_hash,
    )
    await conn.execute(
        'UPDATE r114_studio_route_heads SET revision=$2, draft_id=$3, updated_at=now() WHERE category=$1',
        category, new_rev, ver_id,
    )
    await conn.execute(
        """INSERT INTO r114_route_audit(id, category, revision, version_id, actor_id, action, reason)
           VALUES($1,$2,$3,$4,$5,'route.draft_saved',$6)""",
        uuid4(), category, new_rev, ver_id, actor, reason,
    )
    draft_row = await conn.fetchrow('SELECT * FROM generation_route_versions WHERE id=$1', ver_id)
    draft_dto = _route_version_dto(draft_row)
    draft_dto['enriched_bindings'] = _enrich_bindings(normalized, models_by_id)
    draft_dto['ordered_binding_ids'] = [b['binding_id'] for b in draft_dto['enriched_bindings']]
    result = {
        'category': category,
        'revision': str(new_rev),
        'draft_version': str(ver_id),
        'draft': draft_dto,
    }
    return await _receipt(conn, actor, op, digest, result)


async def discard_route_draft(conn, actor, route_ref, body, operation_id=None):
    category, _ = await _resolve_route_category(conn, route_ref)
    reason = _parse_reason(body, required=False, default='Draft discarded')
    expected = _parse_revision(body.get('expected_revision'))
    if operation_id is not None:
        op, digest, replay = await _operation(conn, actor, operation_id, {
            'action': 'route.discard', 'category': category, 'expected_revision': expected, 'reason': reason,
        })
        if replay is not None:
            return replay
    else:
        await _authority(conn, actor, lock=True)
        op = digest = None
    head = await _route_head(conn, category, for_update=True)
    if head['revision'] != expected:
        raise RoutingError('STALE_REVISION', 'Ревизия маршрута категории изменилась.', 409)
    if head['draft_id'] is None:
        raise RoutingError('NO_DRAFT', 'Активный черновик маршрута отсутствует.', 404)
    draft_id = head['draft_id']
    new_rev = expected + 1
    await conn.execute(
        "UPDATE generation_route_versions SET state='discarded' WHERE id=$1 AND state='draft'",
        draft_id,
    )
    await conn.execute(
        'UPDATE r114_studio_route_heads SET revision=$2, draft_id=NULL, updated_at=now() WHERE category=$1',
        category, new_rev,
    )
    await conn.execute(
        """INSERT INTO r114_route_audit(id, category, revision, version_id, actor_id, action, reason)
           VALUES($1,$2,$3,$4,$5,'route.draft_discarded',$6)""",
        uuid4(), category, new_rev, draft_id, actor, reason,
    )
    result = {'category': category, 'revision': str(new_rev), 'discarded_version': str(draft_id)}
    if op is not None:
        return await _receipt(conn, actor, op, digest, result)
    return result


async def preview_route(conn, actor, route_ref, body):
    await _authority(conn, actor, lock=True)
    category, _ = await _resolve_route_category(conn, route_ref)
    expected = _parse_revision(body.get('expected_revision'))
    head = await _route_head(conn, category)
    if head['revision'] != expected:
        raise RoutingError('STALE_REVISION', 'Ревизия маршрута категории изменилась.', 409)
    source_raw = body.get('source_version') or body.get('draft_version')
    if not source_raw:
        raise RoutingError('INVALID_INPUT', 'Требуется идентификатор версии маршрута.', 422)
    target_ver = _parse_uuid(source_raw)
    if not body.get('source_version') and target_ver != head['draft_id']:
        raise RoutingError('STALE_PREVIEW', 'Черновик маршрута устарел или заменён.', 409)
    ver_row = await conn.fetchrow(
        'SELECT * FROM generation_route_versions WHERE id=$1 AND category=$2',
        target_ver, category,
    )
    if ver_row is None or ver_row['state'] == 'discarded':
        raise RoutingError('STALE_PREVIEW', 'Версия маршрута недоступна для предпросмотра.', 409)
    pub_row = await conn.fetchrow('SELECT * FROM generation_route_versions WHERE id=$1', head['published_id']) if head['published_id'] else None
    models_by_id = await _category_models_map(conn, category)

    before_ids = [b['binding_id'] for b in (_decode(pub_row['bindings']) or [])] if pub_row else sorted(models_by_id.keys())
    after_bindings = _decode(ver_row['bindings']) or []
    after_ids = [b['binding_id'] for b in after_bindings]
    eligible_after = [
        b['binding_id'] for b in after_bindings
        if b.get('enabled', True) and b['binding_id'] in models_by_id
        and models_by_id[b['binding_id']]['visibility'] == 'VISIBLE'
        and _provider_active(models_by_id[b['binding_id']])
    ]

    diff = {
        'enabled_before': bool(head['enabled']),
        'enabled_after': bool(ver_row['enabled']),
        'selection_policy_before': pub_row['selection_policy'] if pub_row else 'deterministic_priority',
        'selection_policy_after': ver_row['selection_policy'],
        'ordered_binding_ids_before': before_ids,
        'ordered_binding_ids_after': after_ids,
        'added_bindings': [b for b in after_ids if b not in set(before_ids)],
        'removed_bindings': [b for b in before_ids if b not in set(after_ids)],
    }
    affected = {
        'category': category,
        'studio_enabled_before': bool(head['enabled']),
        'studio_enabled_after': bool(ver_row['enabled']),
        'eligible_count': len(eligible_after),
    }
    if not ver_row['enabled']:
        notice = 'Отключение студии заблокирует новые оценки и запуски до резервирования токенов. Существующие работы и библиотека сохранятся.'
    elif not eligible_after:
        notice = 'В активном маршруте не останется доступных моделей. Новые запуски категории будут отклонены до резервирования токенов.'
    else:
        notice = 'Изменения вступят в силу только для новых оценок и запусков. Активные задания сохранят закреплённые снимки.'

    preview_id = uuid4()
    preview_payload = {'diff': diff, 'affected': affected, 'form_notice': notice}
    await conn.execute(
        """INSERT INTO r114_route_previews(
               id, category, version_id, head_revision, fingerprint, actor_id, result)
           VALUES($1,$2,$3,$4,$5,$6,$7::jsonb)""",
        preview_id, category, target_ver, head['revision'], ver_row['config_hash'], actor, _json(preview_payload),
    )
    return {
        'preview_id': str(preview_id),
        'fingerprint': ver_row['config_hash'],
        'revision': str(head['revision']),
        'version_id': str(target_ver),
        'diff': diff,
        'affected': affected,
        'form_notice': notice,
    }


async def publish_route(conn, actor, route_ref, body, operation_id):
    category, _ = await _resolve_route_category(conn, route_ref)
    reason = _parse_reason(body)
    expected = _parse_revision(body.get('expected_revision'))
    preview_id = _parse_uuid(body.get('preview_id'), code='STALE_PREVIEW', status=409)
    fp = body.get('fingerprint')
    if not isinstance(fp, str) or not fp:
        raise RoutingError('STALE_PREVIEW', 'Отпечаток предпросмотра обязателен.', 409)
    op, digest, replay = await _operation(conn, actor, operation_id, {
        'action': 'route.publish', 'category': category, 'expected_revision': expected,
        'preview_id': str(preview_id), 'fingerprint': fp, 'reason': reason,
    })
    if replay is not None:
        return replay
    head = await _route_head(conn, category, for_update=True)
    if head['revision'] != expected:
        raise RoutingError('STALE_REVISION', 'Ревизия маршрута категории изменилась.', 409)
    draft_id = head['draft_id']
    if draft_id is None:
        raise RoutingError('NO_DRAFT', 'Нет черновика маршрута для публикации.', 409)
    draft_row = await conn.fetchrow(
        "SELECT * FROM generation_route_versions WHERE id=$1 AND category=$2 AND state='draft' FOR UPDATE",
        draft_id, category,
    )
    if draft_row is None:
        raise RoutingError('STALE_PREVIEW', 'Черновик маршрута больше не активен.', 409)
    valid_preview = await conn.fetchval(
        """SELECT EXISTS(
               SELECT 1 FROM r114_route_previews
               WHERE id=$1 AND category=$2 AND version_id=$3
                 AND head_revision=$4 AND fingerprint=$5 AND actor_id=$6 AND expires_at > now()
           )""",
        preview_id, category, draft_id, expected, fp, actor,
    )
    if not valid_preview or draft_row['config_hash'] != fp:
        raise RoutingError('STALE_PREVIEW', 'Предпросмотр маршрута устарел. Выполните предпросмотр заново.', 409)
    new_rev = expected + 1
    await conn.execute(
        "UPDATE generation_route_versions SET state='superseded' WHERE category=$1 AND state='published'",
        category,
    )
    await conn.execute(
        "UPDATE generation_route_versions SET state='published' WHERE id=$1",
        draft_id,
    )
    await conn.execute(
        """UPDATE r114_studio_route_heads
           SET revision=$2, enabled=$3, published_id=$4, draft_id=NULL, updated_at=now()
           WHERE category=$1""",
        category, new_rev, draft_row['enabled'], draft_id,
    )
    await conn.execute(
        """INSERT INTO r114_route_audit(id, category, revision, version_id, actor_id, action, reason)
           VALUES($1,$2,$3,$4,$5,'route.published',$6)""",
        uuid4(), category, new_rev, draft_id, actor, reason,
    )
    result = await get_route(conn, category)
    return await _receipt(conn, actor, op, digest, result)


async def rollback_route(conn, actor, route_ref, body, operation_id):
    category, _ = await _resolve_route_category(conn, route_ref)
    reason = _parse_reason(body)
    expected = _parse_revision(body.get('expected_revision'))
    source_id = _parse_uuid(body.get('source_version'))
    preview_raw = body.get('preview_id')
    fp_raw = body.get('fingerprint')
    op, digest, replay = await _operation(conn, actor, operation_id, {
        'action': 'route.rollback', 'category': category, 'expected_revision': expected,
        'source_version': str(source_id), 'preview_id': preview_raw, 'fingerprint': fp_raw, 'reason': reason,
    })
    if replay is not None:
        return replay
    head = await _route_head(conn, category, for_update=True)
    if head['revision'] != expected:
        raise RoutingError('STALE_REVISION', 'Ревизия маршрута категории изменилась.', 409)
    source = await conn.fetchrow(
        """SELECT * FROM generation_route_versions
           WHERE id=$1 AND category=$2 AND state IN ('published', 'superseded')""",
        source_id, category,
    )
    if source is None:
        raise RoutingError('NOT_FOUND', 'Историческая версия маршрута не найдена.', 404)
    if preview_raw is not None or fp_raw is not None:
        p_id = _parse_uuid(preview_raw, code='STALE_PREVIEW', status=409)
        valid_preview = await conn.fetchval(
            """SELECT EXISTS(
                   SELECT 1 FROM r114_route_previews
                   WHERE id=$1 AND category=$2 AND version_id=$3
                     AND head_revision=$4 AND fingerprint=$5 AND actor_id=$6 AND expires_at > now()
               )""",
            p_id, category, source_id, expected, fp_raw, actor,
        )
        if not valid_preview or source['config_hash'] != fp_raw:
            raise RoutingError('STALE_PREVIEW', 'Предпросмотр отката маршрута устарел.', 409)
    new_rev = expected + 1
    new_id = uuid4()
    if head['draft_id'] is not None:
        await conn.execute(
            "UPDATE generation_route_versions SET state='discarded' WHERE id=$1 AND state='draft'",
            head['draft_id'],
        )
    await conn.execute(
        "UPDATE generation_route_versions SET state='superseded' WHERE category=$1 AND state='published'",
        category,
    )
    await conn.execute(
        """INSERT INTO generation_route_versions(
               id, category, revision, state, enabled, selection_policy, bindings,
               allow_paid_fallback_after_unknown, actor_id, reason, source_version, config_hash)
           VALUES($1,$2,$3,'published',$4,$5,$6::jsonb,false,$7,$8,$9,$10)""",
        new_id, category, new_rev, source['enabled'], source['selection_policy'],
        source['bindings'] if isinstance(source['bindings'], str) else _json(source['bindings']),
        actor, reason, source_id, source['config_hash'],
    )
    await conn.execute(
        """UPDATE r114_studio_route_heads
           SET revision=$2, enabled=$3, published_id=$4, draft_id=NULL, updated_at=now()
           WHERE category=$1""",
        category, new_rev, source['enabled'], new_id,
    )
    await conn.execute(
        """INSERT INTO r114_route_audit(id, category, revision, version_id, actor_id, action, reason)
           VALUES($1,$2,$3,$4,$5,'route.rollback',$6)""",
        uuid4(), category, new_rev, new_id, actor, reason,
    )
    result = await get_route(conn, category)
    return await _receipt(conn, actor, op, digest, result)


async def route_versions(conn, route_ref, *, cursor=None, limit=20):
    if type(limit) is not int or not 1 <= limit <= 50:
        raise RoutingError('INVALID_LIMIT', 'Недопустимый размер страницы.', 422)
    category, _ = await _resolve_route_category(conn, route_ref)
    await _route_head(conn, category)
    after = _parse_revision(cursor) if cursor is not None else 2**63 - 1
    rows = await conn.fetch(
        """SELECT * FROM generation_route_versions
           WHERE category=$1 AND revision < $2
           ORDER BY revision DESC, created_at DESC
           LIMIT $3""",
        category, after, limit + 1,
    )
    audit_rows = await conn.fetch(
        """SELECT id, revision, version_id, actor_id, action, reason, created_at
           FROM r114_route_audit
           WHERE category=$1
           ORDER BY revision DESC, created_at DESC
           LIMIT 100""",
        category,
    )
    return {
        'items': [_route_version_dto(r) for r in rows[:limit]],
        'next_cursor': str(rows[limit - 1]['revision']) if len(rows) > limit else None,
        'audit': [{
            'id': str(a['id']),
            'revision': str(a['revision']),
            'version_id': str(a['version_id']) if a['version_id'] is not None else None,
            'actor_id': str(a['actor_id']),
            'action': a['action'],
            'reason': a['reason'],
            'created_at': a['created_at'].isoformat(),
        } for a in audit_rows],
    }


# ---------------------------------------------------------------------------
# Runtime resolution, launch switches, pinned snapshots, and fallback guard
# ---------------------------------------------------------------------------

async def resolve_route(conn, category, *, preferred_binding_id=None):
    """Deterministically resolve the active route binding for a generation category."""
    cat = _parse_category(category)
    head = await conn.fetchrow('SELECT * FROM r114_studio_route_heads WHERE category=$1', cat)
    if head is None or not head['enabled']:
        raise RoutingError('STUDIO_DISABLED', 'Студия временно отключена администратором.', 403)
    pub = await conn.fetchrow('SELECT * FROM generation_route_versions WHERE id=$1', head['published_id']) if head['published_id'] else None
    if pub is not None and not pub['enabled']:
        raise RoutingError('STUDIO_DISABLED', 'Студия временно отключена администратором.', 403)

    models_by_id = await _category_models_map(conn, cat)
    candidates = []
    if pub is not None:
        raw_bindings = _decode(pub['bindings']) or []
        for idx, entry in enumerate(raw_bindings, start=1):
            if not entry.get('enabled', True):
                continue
            bid = str(entry['binding_id'])
            row = models_by_id.get(bid)
            if row is None or row['visibility'] != 'VISIBLE' or not _provider_active(row):
                continue
            candidates.append((int(entry.get('priority', idx)), bid, row))
        candidates.sort(key=lambda item: (item[0], item[1]))
        selection_policy = pub['selection_policy']
        route_id = str(pub['id'])
        route_revision = pub['revision']
    else:
        for idx, (bid, row) in enumerate(sorted(models_by_id.items()), start=1):
            if row['visibility'] != 'VISIBLE' or not _provider_active(row):
                continue
            candidates.append((idx, bid, row))
        selection_policy = 'deterministic_priority'
        route_id = None
        route_revision = head['revision']

    if not candidates:
        raise RoutingError('NO_ELIGIBLE_ROUTE', 'Нет доступных моделей в маршруте категории.', 403)

    if preferred_binding_id is not None:
        pref = str(_parse_uuid(preferred_binding_id))
        match = next((item for item in candidates if item[1] == pref), None)
        if match is None:
            raise RoutingError('NO_ELIGIBLE_ROUTE', 'Выбранная модель недоступна в активном маршруте.', 403)
        prio, bid, row = match
        reason = 'explicit_user_choice'
    else:
        prio, bid, row = candidates[0]
        reason = 'deterministic_priority'

    prov_ver = row['provider_config_version'] or row['ph_published_id']
    return {
        'binding_id': bid,
        'provider': row['provider'],
        'model_id': row['model_id'],
        'operation': row['operation'],
        'category': cat,
        'title': row['title'],
        'priority': prio,
        'route_id': route_id,
        'route_revision': route_revision,
        'selection_policy': selection_policy,
        'selection_reason': reason,
        'provider_config_version': str(prov_ver) if prov_ver is not None else None,
        'capability_version': str(row['published_version']) if row['published_version'] is not None else None,
        'allow_paid_fallback_after_unknown': False,
        'eligible_count': len(candidates),
    }


async def enforce_launch_allowed(conn, request):
    """Enforce studio switch, provider active state, visibility, and route membership before reserve_task_tokens."""
    from .model_policy import canonical

    snap = getattr(request, 'routing_snapshot', None)
    if isinstance(snap, dict) and snap.get('allow_paid_fallback_after_unknown'):
        raise RoutingError('PAID_FALLBACK_FORBIDDEN', 'Платный fallback после неизвестного исхода запрещён.', 409)

    category = OP_TO_CATEGORY.get(request.operation)
    canon_model = canonical(request.provider, request.model, request.operation)

    if category in CANONICAL_CATEGORIES:
        head = await conn.fetchrow(
            'SELECT enabled, revision, published_id FROM r114_studio_route_heads WHERE category=$1',
            category,
        )
        if head is not None and not head['enabled']:
            raise RoutingError('STUDIO_DISABLED', 'Студия временно отключена администратором.', 403)
    else:
        head = None

    ph = await conn.fetchrow(
        'SELECT enabled, archived, published_id FROM provider_registry_heads WHERE provider_key=$1',
        request.provider,
    )
    if ph is not None and (not ph['enabled'] or ph['archived']):
        raise RoutingError('PROVIDER_DISABLED', 'Агрегатор временно отключён.', 403)

    model_row = await conn.fetchrow(
        """SELECT binding_id, category, visibility, provider_config_version
           FROM approved_models
           WHERE provider=$1 AND model_id=$2 AND operation=$3""",
        request.provider, canon_model, request.operation,
    )
    if model_row is not None and model_row['visibility'] != 'VISIBLE':
        raise RoutingError('MODEL_HIDDEN', 'Модель скрыта администратором.', 403)

    if head is not None and head['published_id'] is not None:
        pub = await conn.fetchrow(
            'SELECT id, revision, enabled, bindings, selection_policy FROM generation_route_versions WHERE id=$1',
            head['published_id'],
        )
        if pub is not None:
            if not pub['enabled']:
                raise RoutingError('STUDIO_DISABLED', 'Студия временно отключена администратором.', 403)
            if model_row is None:
                raise RoutingError('NO_ELIGIBLE_ROUTE', 'Модель не входит в активный маршрут категории.', 403)
            bid_str = str(model_row['binding_id'])
            entries = _decode(pub['bindings']) or []
            if not any(e.get('binding_id') == bid_str and e.get('enabled', True) for e in entries):
                raise RoutingError('NO_ELIGIBLE_ROUTE', 'Модель исключена из активного маршрута категории.', 403)


async def build_quote_routing_snapshot(conn, request):
    """Capture immutable routing/binding/provider references at quote time."""
    from .model_policy import canonical

    category = OP_TO_CATEGORY.get(request.operation)
    canon_model = canonical(request.provider, request.model, request.operation)
    model_row = await conn.fetchrow(
        """SELECT m.binding_id, m.category, m.provider_config_version, ph.published_id AS ph_published_id
           FROM approved_models m
           LEFT JOIN provider_registry_heads ph ON ph.provider_key = m.provider
           WHERE m.provider=$1 AND m.model_id=$2 AND m.operation=$3""",
        request.provider, canon_model, request.operation,
    )
    if model_row is None:
        return None

    route_id = None
    route_revision = None
    selection_reason = 'explicit_model_request'
    if category in CANONICAL_CATEGORIES:
        head = await conn.fetchrow(
            'SELECT revision, published_id FROM r114_studio_route_heads WHERE category=$1',
            category,
        )
        if head is not None:
            route_revision = head['revision']
            if head['published_id'] is not None:
                pub = await conn.fetchrow(
                    'SELECT id, revision, selection_policy FROM generation_route_versions WHERE id=$1',
                    head['published_id'],
                )
                if pub is not None:
                    route_id = str(pub['id'])
                    route_revision = pub['revision']
                    selection_reason = pub['selection_policy']

    prov_ver = model_row['provider_config_version'] or model_row['ph_published_id']
    return {
        'binding_id': str(model_row['binding_id']),
        'category': model_row['category'],
        'route_id': route_id,
        'route_revision': route_revision,
        'provider_config_version': str(prov_ver) if prov_ver is not None else None,
        'selection_reason': selection_reason,
        'allow_paid_fallback_after_unknown': False,
    }


async def pin_job_snapshot(conn, quote):
    """Persist an immutable r114_job_snapshots record frozen from quote.request at acceptance."""
    req = quote.request
    rs = getattr(req, 'routing_snapshot', None)
    mv = getattr(req, 'model_version', None)
    if rs is None and mv is None:
        # Legacy quotes without versioned metadata must not have historical versions fabricated.
        return None
    rs = rs if isinstance(rs, dict) else {}
    mv = mv if isinstance(mv, dict) else {}

    binding_id = UUID(rs['binding_id']) if rs.get('binding_id') else None
    route_id = UUID(rs['route_id']) if rs.get('route_id') else None
    route_revision = rs.get('route_revision')
    prov_ver = UUID(rs['provider_config_version']) if rs.get('provider_config_version') else None
    cap_ver = UUID(mv['version']) if mv.get('version') else None
    cap_schema = mv.get('schema')
    category = rs.get('category') or OP_TO_CATEGORY.get(req.operation)
    selection_reason = rs.get('selection_reason')

    await conn.execute(
        """INSERT INTO r114_job_snapshots(
               quote_id, binding_id, provider, model_id, operation, category,
               route_id, route_revision, provider_config_version,
               capability_version, capability_schema, normalized_inputs, selection_reason)
           VALUES($1,$2,$3,$4,$5,$6,$7,$8,$9,$10,$11::jsonb,$12::jsonb,$13)
           ON CONFLICT (quote_id) DO NOTHING""",
        quote.id, binding_id, req.provider, req.model, req.operation, category,
        route_id, route_revision, prov_ver,
        cap_ver, _json(cap_schema) if cap_schema is not None else None,
        _json(deepcopy(req.params or {})), selection_reason,
    )
    return await get_job_snapshot(conn, quote.id)


async def get_job_snapshot(conn, quote_id):
    """Read an immutable pinned job snapshot; returns None for legacy jobs without fabricating versions."""
    qid = _parse_uuid(quote_id)
    row = await conn.fetchrow('SELECT * FROM r114_job_snapshots WHERE quote_id=$1', qid)
    if row is None:
        return None
    return {
        'quote_id': str(row['quote_id']),
        'binding_id': str(row['binding_id']) if row['binding_id'] is not None else None,
        'provider': row['provider'],
        'model_id': row['model_id'],
        'operation': row['operation'],
        'category': row['category'],
        'route_id': str(row['route_id']) if row['route_id'] is not None else None,
        'route_revision': str(row['route_revision']) if row['route_revision'] is not None else None,
        'provider_config_version': str(row['provider_config_version']) if row['provider_config_version'] is not None else None,
        'capability_version': str(row['capability_version']) if row['capability_version'] is not None else None,
        'capability_schema': _decode(row['capability_schema']),
        'normalized_inputs': _decode(row['normalized_inputs']) or {},
        'selection_reason': row['selection_reason'],
        'pinned_at': row['pinned_at'].isoformat(),
    }


async def load_pinned_execution_context(conn, quote_id):
    """Load an immutable pinned job snapshot and its allowed historical provider config for execution."""
    snap = await get_job_snapshot(conn, quote_id)
    if snap is None:
        return None
    provider_config = None
    if snap['provider_config_version'] is not None:
        row = await conn.fetchrow(
            """SELECT id, provider_key, revision, title, template_kind, config, content_hash
               FROM provider_config_versions
               WHERE id=$1 AND provider_key=$2""",
            UUID(snap['provider_config_version']),
            snap['provider'],
        )
        if row is not None:
            provider_config = {
                'id': str(row['id']),
                'provider_key': row['provider_key'],
                'revision': str(row['revision']),
                'title': row['title'],
                'template_kind': row['template_kind'],
                'config': _decode(row['config']),
                'content_hash': row['content_hash'],
            }
    return {'snapshot': snap, 'provider_config': provider_config}


def assert_no_paid_fallback_after_unknown(outcome_state):
    """Explicit invariant guard: never retry or fail over to another paid provider after an unknown outcome."""
    if str(outcome_state or '').lower() in ('uncertain', 'unknown', 'unknown_outcome', 'timeout'):
        raise RoutingError(
            'PAID_FALLBACK_FORBIDDEN',
            'Повторная или резервная платная отправка после неизвестного исхода запрещена.',
            409,
        )
    return False


async def catalogue_enrichment(conn):
    """Read studio category switches and model binding/capability metadata for additive GET /api/v1/catalogue."""
    heads = await conn.fetch('SELECT category, enabled, revision, published_id FROM r114_studio_route_heads ORDER BY category ASC')
    categories = {
        h['category']: {
            'enabled': bool(h['enabled']),
            'revision': str(h['revision']),
            'published_id': str(h['published_id']) if h['published_id'] is not None else None,
        }
        for h in heads
    }
    rows = await conn.fetch(_MODEL_SELECT)
    by_model = {}
    for r in rows:
        pub_schema = _decode(r['published_schema'])
        by_model[(r['provider'], r['model_id'], r['operation'])] = {
            'binding_id': str(r['binding_id']),
            'category': r['category'],
            'capability_version': str(r['published_version']) if r['published_version'] is not None else None,
            'input_schema': pub_schema,
            'provider_enabled': _provider_active(r),
        }
    return {'categories': categories, 'by_model': by_model}
