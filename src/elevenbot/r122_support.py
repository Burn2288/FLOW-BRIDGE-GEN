"""R1-22 support tickets, cooldown policy, scoped report-only bans, EXIF-stripped image attachments
over unified owned_uploads, and append-only ticket status lifecycle shared across Telegram and Mini App.

Report-only bans NEVER mutate users.blocked and NEVER hide history or block open-ticket replies.
support_tickets remains strictly immutable; canonical ticket status/revision are projected exclusively
from append-only support_ticket_status_events. Closed tickets reject all new owner/operator writes with
HTTP 409 TICKET_CLOSED until explicitly reopened by a current ADMIN via set_ticket_status.
"""
from datetime import datetime, timezone
import hashlib
import inspect
import io
import json
import os
import re
from uuid import UUID, uuid4

from .core import Rejected

DEFAULT_COOLDOWN_MINUTES = 5
DEFAULT_COOLDOWN_SECONDS = 300
MIN_COOLDOWN_MINUTES = 0
MAX_COOLDOWN_MINUTES = 1440

MAX_TEXT_CHARS = 2000
MAX_TEXT_BYTES = 8000

MAX_ATTACHMENTS_PER_MESSAGE = 3
MAX_ATTACHMENT_BYTES = 5 * 1024 * 1024           # 5 MiB
MAX_REQUEST_ATTACHMENT_BYTES = 15 * 1024 * 1024  # 15 MiB
MAX_IMAGE_PIXELS = 20_000_000                    # 20 MP
ALLOWED_ATTACHMENT_MIMES = ('image/jpeg', 'image/png', 'image/webp')
_MIME_TO_EXT = {
    'image/jpeg': 'jpg',
    'image/png': 'png',
    'image/webp': 'webp',
}
_MIME_TO_PIL_FORMAT = {
    'image/jpeg': 'JPEG',
    'image/png': 'PNG',
    'image/webp': 'WEBP',
}

CLOSED_TICKET_MESSAGE = 'Обращение закрыто. Ответ возможен после повторного открытия администратором'
REPORT_BANNED_MESSAGE = (
    'Создание новых обращений в поддержку ограничено. '
    'Вы по-прежнему можете просматривать историю и отвечать в открытых обращениях.'
)

_REV_RE = re.compile(r'^(0|[1-9][0-9]{0,17})$')
_USERNAME_RE = re.compile(r'^[A-Za-z][A-Za-z0-9_]{4,31}$')

_TICKET_STATUS_LATERAL = """
    LEFT JOIN LATERAL (
        SELECT e.status, e.revision, e.created_at, e.actor_id
        FROM support_ticket_status_events e
        WHERE e.ticket_id = t.id
        ORDER BY e.revision DESC
        LIMIT 1
    ) ev ON true
"""

_TICKET_STATUS_COLS = """
    COALESCE(ev.status, 'open') AS status,
    COALESCE(ev.revision, 0) AS status_revision,
    CASE WHEN ev.status = 'closed' THEN ev.created_at ELSE NULL END AS closed_at,
    CASE WHEN ev.status = 'closed' THEN ev.actor_id ELSE NULL END AS closed_by,
    COALESCE(ev.created_at, t.created_at) AS updated_at
"""


class SupportError(Rejected):
    def __init__(
        self,
        code,
        message=None,
        status=400,
        *,
        retry_after_seconds=None,
        current_revision=None,
        field_errors=None,
    ):
        super().__init__(message or code)
        self.code = code
        self.message = message or code
        self.status = status
        self.retry_after_seconds = retry_after_seconds
        self.remaining_seconds = retry_after_seconds
        self.current_revision = current_revision
        self.field_errors = list(field_errors or [])


def _json(value):
    return json.dumps(value, sort_keys=True, separators=(',', ':'), ensure_ascii=True, default=str)


def _decode(value):
    if value is None:
        return None
    return json.loads(value) if isinstance(value, str) else value


def _parse_uuid(value, *, code='INVALID_INPUT', status=422, message='Некорректный идентификатор.'):
    if isinstance(value, UUID):
        return value
    try:
        parsed = UUID(str(value))
        return parsed
    except (ValueError, TypeError, AttributeError):
        raise SupportError(code, message, status) from None


def _parse_revision(value):
    if type(value) is int and 0 <= value < 2**63:
        return value
    if isinstance(value, str) and _REV_RE.fullmatch(value):
        parsed = int(value)
        if parsed < 2**63:
            return parsed
    raise SupportError('INVALID_INPUT', 'Некорректная ревизия.', 422)


def _parse_reason(reason, *, required=True, default='Support admin update'):
    if reason is None or (isinstance(reason, str) and not reason.strip() and not required):
        if required:
            raise SupportError('INVALID_INPUT', 'Укажите причину изменения (1–200 символов).', 422)
        return default
    if not isinstance(reason, str) or '\x00' in reason or any(0xD800 <= ord(c) <= 0xDFFF for c in reason):
        raise SupportError('INVALID_INPUT', 'Некорректная причина изменения.', 422)
    trimmed = reason.strip()
    if not 1 <= len(trimmed) <= 200:
        raise SupportError('INVALID_INPUT', 'Причина изменения должна содержать от 1 до 200 символов.', 422)
    return trimmed


def _validate_paging(limit, offset):
    if type(limit) is not int or not 1 <= limit <= 50:
        raise SupportError('INVALID_INPUT', 'Недопустимый размер страницы (1–50).', 422)
    if type(offset) is not int or not 0 <= offset <= 5000:
        raise SupportError('INVALID_INPUT', 'Недопустимое смещение страницы.', 422)
    return limit, offset


def _validate_text(text, *, allow_empty=False):
    if text is None:
        text = ''
    if not isinstance(text, str):
        raise SupportError('INVALID_INPUT', 'Текст сообщения должен быть строкой.', 422)
    if any((ord(c) < 32 and c not in ('\n', '\t')) or 0xD800 <= ord(c) <= 0xDFFF for c in text):
        raise SupportError('INVALID_INPUT', 'Текст содержит недопустимые управляющие символы.', 422)
    trimmed = text.strip()
    if not trimmed:
        if allow_empty:
            return ''
        raise SupportError('INVALID_INPUT', 'Введите текст обращения (1–2000 символов) или прикрепите изображение.', 422)
    if len(trimmed) > MAX_TEXT_CHARS or len(trimmed.encode('utf-8')) > MAX_TEXT_BYTES:
        raise SupportError('INVALID_INPUT', 'Текст обращения превышает допустимый размер (2000 символов / 8000 байт).', 422)
    return trimmed


def _sanitize_filename(filename, mime_type, attachment_id=None):
    ext = _MIME_TO_EXT.get(mime_type, 'bin')
    if not isinstance(filename, str) or not filename.strip():
        stem = f'support-{str(attachment_id)[:8]}' if attachment_id else 'support-image'
        return f'{stem}.{ext}'
    base = os.path.basename(filename.replace('\\', '/')).strip()
    clean = ''.join(ch for ch in base if ord(ch) >= 32 and ch not in '<>:"/\\|?*')
    clean = clean[:120].strip(' .')
    if not clean:
        stem = f'support-{str(attachment_id)[:8]}' if attachment_id else 'support-image'
        return f'{stem}.{ext}'
    return clean


def _sniff_image_mime(raw):
    if raw.startswith(b'\xff\xd8\xff'):
        return 'image/jpeg'
    if raw.startswith(b'\x89PNG\r\n\x1a\n'):
        return 'image/png'
    if len(raw) >= 12 and raw[:4] == b'RIFF' and raw[8:12] == b'WEBP':
        return 'image/webp'
    return None


def _validate_and_strip_image(raw_bytes, claimed_mime=''):
    """Validate static JPEG/PNG/WebP via magic bytes + Pillow decode and strip EXIF/metadata."""
    if not isinstance(raw_bytes, (bytes, bytearray, memoryview)):
        raise SupportError('INVALID_INPUT', 'Ожидались двоичные данные изображения.', 422)
    raw = bytes(raw_bytes)
    if len(raw) == 0:
        raise SupportError('INVALID_INPUT', 'Файл изображения пуст.', 422)
    if len(raw) > MAX_ATTACHMENT_BYTES:
        raise SupportError('UPLOAD_TOO_LARGE', 'Размер файла превышает 5 МиБ.', 413)

    sniffed = _sniff_image_mime(raw)
    if sniffed is None:
        raise SupportError(
            'UNSUPPORTED_MEDIA_TYPE',
            'Поддерживаются только статичные изображения JPEG, PNG или WebP.',
            415,
        )

    from PIL import Image, ImageOps

    old_max = Image.MAX_IMAGE_PIXELS
    Image.MAX_IMAGE_PIXELS = MAX_IMAGE_PIXELS + 1
    try:
        try:
            with Image.open(io.BytesIO(raw)) as img:
                expected_fmt = _MIME_TO_PIL_FORMAT[sniffed]
                if img.format != expected_fmt:
                    raise SupportError(
                        'UNSUPPORTED_MEDIA_TYPE',
                        'Формат файла не соответствует поддерживаемому изображению.',
                        415,
                    )
                if getattr(img, 'is_animated', False) or getattr(img, 'n_frames', 1) > 1:
                    raise SupportError(
                        'UNSUPPORTED_MEDIA_TYPE',
                        'Анимированные изображения не поддерживаются.',
                        415,
                    )
                width, height = img.size
                if width <= 0 or height <= 0 or (width * height) > MAX_IMAGE_PIXELS:
                    raise SupportError(
                        'INVALID_INPUT',
                        'Разрешение изображения превышает лимит 20 млн пикселей.',
                        422,
                    )
                img.load()
                transposed = ImageOps.exif_transpose(img)
                width, height = transposed.size
                if width <= 0 or height <= 0 or (width * height) > MAX_IMAGE_PIXELS:
                    raise SupportError(
                        'INVALID_INPUT',
                        'Разрешение изображения превышает лимит 20 млн пикселей.',
                        422,
                    )

                out = io.BytesIO()
                if sniffed == 'image/jpeg':
                    clean = transposed.convert('RGB') if transposed.mode not in ('RGB', 'L') else transposed
                    clean.save(out, format='JPEG', quality=90, optimize=True)
                elif sniffed == 'image/png':
                    if transposed.mode not in ('RGB', 'RGBA', 'L', 'LA'):
                        clean = transposed.convert('RGBA' if 'A' in transposed.mode else 'RGB')
                    else:
                        clean = transposed
                    clean.save(out, format='PNG', optimize=True)
                else:
                    if transposed.mode not in ('RGB', 'RGBA'):
                        clean = transposed.convert('RGBA' if 'A' in transposed.mode else 'RGB')
                    else:
                        clean = transposed
                    clean.save(out, format='WEBP', quality=90, method=4)
                derived = out.getvalue()
        except SupportError:
            raise
        except Image.DecompressionBombError:
            raise SupportError(
                'INVALID_INPUT',
                'Разрешение изображения превышает лимит 20 млн пикселей.',
                422,
            ) from None
        except Exception:
            raise SupportError(
                'UNSUPPORTED_MEDIA_TYPE',
                'Не удалось декодировать изображение. Загрузите корректный JPEG, PNG или WebP.',
                415,
            ) from None
    finally:
        Image.MAX_IMAGE_PIXELS = old_max

    if not 1 <= len(derived) <= MAX_ATTACHMENT_BYTES:
        raise SupportError('UPLOAD_TOO_LARGE', 'Размер обработанного изображения превышает 5 МиБ.', 413)

    sha256 = hashlib.sha256(derived).hexdigest()
    return derived, sniffed, int(width), int(height), sha256


async def _lock_ticket(conn, ticket_uid):
    """Acquire shared advisory lock matching DB triggers on support_messages/replies/status_events."""
    await conn.execute(
        "SELECT pg_advisory_xact_lock(hashtextextended('r122-ticket:' || $1::text, 1223))",
        str(ticket_uid),
    )


async def _require_admin(conn, actor_id, *, lock=True):
    actor_uid = _parse_uuid(actor_id, code='ADMIN_REQUIRED', status=403, message='Требуются права оператора поддержки.')
    from .admin_authority import current_capabilities, has_capability
    caps = await current_capabilities(conn, actor_uid, lock=lock)
    if not has_capability(caps, 'support.operate'):
        raise SupportError('ADMIN_REQUIRED', 'Требуются права оператора поддержки.', 403)
    return actor_uid


async def _require_active_user(conn, owner_id, *, lock=False):
    owner_uid = _parse_uuid(owner_id, code='FORBIDDEN', status=403, message='Пользователь недоступен.')
    sql = 'SELECT id, blocked FROM users WHERE id=$1' + (' FOR SHARE' if lock else '')
    row = await conn.fetchrow(sql, owner_uid)
    if row is None or row['blocked']:
        raise SupportError('FORBIDDEN', 'Доступ временно ограничен.', 403)
    return owner_uid


async def _admin_operation(conn, actor_uid, operation_id, command):
    op = _parse_uuid(operation_id, code='INVALID_INPUT', status=422, message='Некорректный Idempotency-Key.')
    digest = hashlib.sha256(_json(command).encode('utf-8')).hexdigest()
    await conn.execute('SELECT pg_advisory_xact_lock(hashtextextended($1, 1220))', f'{actor_uid}:{op}')
    old = await conn.fetchrow(
        'SELECT request_hash, result FROM support_admin_operations WHERE actor_id=$1 AND operation_id=$2',
        actor_uid, op,
    )
    if old is not None:
        if old['request_hash'] != digest:
            raise SupportError(
                'IDEMPOTENCY_CONFLICT',
                'Ключ идемпотентности уже использован для другой команды.',
                409,
            )
        return op, digest, _decode(old['result'])
    return op, digest, None


async def _save_admin_receipt(conn, actor_uid, op, digest, result):
    await conn.execute(
        'INSERT INTO support_admin_operations(actor_id, operation_id, request_hash, result) VALUES($1,$2,$3,$4::jsonb)',
        actor_uid, op, digest, _json(result),
    )
    return result


def _attachment_meta_dto(row):
    att_id = row['upload_id'] if 'upload_id' in row else row['id']
    mime_val = row['mime'] if 'mime' in row else row['mime_type']
    size_val = int(row['size'] if 'size' in row else row['byte_size'])
    return {
        'id': str(att_id),
        'upload_id': str(att_id),
        'mime': mime_val,
        'mime_type': mime_val,
        'size': size_val,
        'byte_size': size_val,
        'width': int(row['width']),
        'height': int(row['height']),
        'ordinal': int(row['ordinal']) if row['ordinal'] is not None else None,
        'sha256': row['sha256'],
        'state': row['state'],
        'download_path': f'/api/v1/support/attachments/{att_id}',
    }


async def _fetch_policy_row(conn, *, for_update=False):
    if for_update:
        await conn.execute("SELECT pg_advisory_xact_lock(hashtextextended('r122-policy:global', 0))")
        await conn.execute("SELECT policy_key FROM support_policy_heads WHERE policy_key='global' FOR UPDATE")
    row = await conn.fetchrow(
        """SELECT h.policy_key, h.revision, h.published_id, h.updated_at,
                  v.cooldown_seconds, v.allowed_mime, v.max_images,
                  v.max_image_bytes, v.max_request_bytes, v.max_pixels,
                  v.actor_id, v.reason, v.created_at
           FROM support_policy_heads h
           JOIN support_policy_versions v ON v.id = h.published_id
           WHERE h.policy_key = 'global'"""
    )
    if row is None:
        raise SupportError('AUTHORITY_UNAVAILABLE', 'Политика поддержки не инициализирована.', 503)
    return row


def _policy_dto(row):
    secs = int(row['cooldown_seconds'])
    return {
        'cooldown_minutes': secs // 60,
        'cooldown_seconds': secs,
        'revision': str(row['revision']),
        'updated_at': row['updated_at'].isoformat(),
        'default_minutes': DEFAULT_COOLDOWN_MINUTES,
        'min_minutes': MIN_COOLDOWN_MINUTES,
        'max_minutes': MAX_COOLDOWN_MINUTES,
    }


async def _fetch_ticket_attachments_map(conn, ticket_id):
    rows = await conn.fetch(
        """SELECT a.upload_id, a.owner_message_id, a.operator_reply_id, a.ordinal,
                  ou.mime, ou.size, ou.width, ou.height, ou.sha256, ou.state
           FROM support_attachments a
           JOIN owned_uploads ou ON ou.id = a.upload_id
           WHERE a.ticket_id = $1
           ORDER BY a.ordinal ASC, a.upload_id ASC""",
        ticket_id,
    )
    owner_map = {}
    op_map = {}
    for r in rows:
        dto = _attachment_meta_dto(r)
        if r['owner_message_id'] is not None:
            owner_map.setdefault(r['owner_message_id'], []).append(dto)
        elif r['operator_reply_id'] is not None:
            op_map.setdefault(r['operator_reply_id'], []).append(dto)
    return owner_map, op_map


async def _fetch_ticket_messages(conn, ticket_id, *, limit=50, offset=0):
    limit, offset = _validate_paging(limit, offset)
    owner_att_map, op_att_map = await _fetch_ticket_attachments_map(conn, ticket_id)
    rows = await conn.fetch(
        """SELECT * FROM (
               SELECT id, ticket_id, body, created_at, 'owner' AS author, NULL::uuid AS actor_id
               FROM support_messages
               WHERE ticket_id=$1
               UNION ALL
               SELECT id, ticket_id, body, created_at, 'operator' AS author, actor_id
               FROM support_operator_replies
               WHERE ticket_id=$1
           ) timeline
           ORDER BY created_at ASC, id ASC
           LIMIT $2 OFFSET $3""",
        ticket_id, limit + 1, offset,
    )
    items = [{
        'id': str(r['id']),
        'ticket_id': str(r['ticket_id']),
        'author': r['author'],
        'actor_id': str(r['actor_id']) if r['actor_id'] is not None else None,
        'body': r['body'],
        'attachments': (
            owner_att_map.get(r['id'], [])
            if r['author'] == 'owner'
            else op_att_map.get(r['id'], [])
        ),
        'created_at': r['created_at'].isoformat(),
    } for r in rows[:limit]]
    return items, len(rows) > limit


def _ticket_summary_dto(row):
    return {
        'id': str(row['id']),
        'owner_id': str(row['owner_id']),
        'status': row['status'],
        'answered': bool(row['answered']),
        'revision': str(row['status_revision']),
        'status_revision': str(row['status_revision']),
        'closed_at': row['closed_at'].isoformat() if row['closed_at'] is not None else None,
        'closed_by': str(row['closed_by']) if row['closed_by'] is not None else None,
        'created_at': row['created_at'].isoformat(),
        'updated_at': row['updated_at'].isoformat(),
    }


def _parse_attachment_ids(attachment_ids):
    if attachment_ids is None:
        return ()
    if not isinstance(attachment_ids, (list, tuple)):
        raise SupportError('INVALID_INPUT', 'Список вложений должен быть массивом UUID.', 422)
    if len(attachment_ids) > MAX_ATTACHMENTS_PER_MESSAGE:
        raise SupportError(
            'INVALID_INPUT',
            f'Максимум {MAX_ATTACHMENTS_PER_MESSAGE} изображения на одно сообщение.',
            422,
        )
    parsed = []
    seen = set()
    for raw in attachment_ids:
        aid = _parse_uuid(raw, code='INVALID_INPUT', status=422, message='Некорректный идентификатор вложения.')
        if aid in seen:
            raise SupportError('INVALID_INPUT', 'Повторяющийся идентификатор вложения в запросе.', 422)
        seen.add(aid)
        parsed.append(aid)
    return tuple(parsed)


async def _validate_staged_attachments(conn, owner_uid, att_ids):
    if not att_ids:
        return []
    now_dt = await conn.fetchval('SELECT now()')
    rows = []
    total_bytes = 0
    for aid in att_ids:
        row = await conn.fetchrow(
            """SELECT id, owner_id, purpose, mime, size, width, height, sha256, state, expires_at
               FROM owned_uploads
               WHERE id=$1
               FOR UPDATE""",
            aid,
        )
        if row is None or row['owner_id'] != owner_uid or row['purpose'] != 'support':
            raise SupportError('NOT_FOUND', 'Вложение не найдено.', 404)
        if row['state'] == 'attached':
            raise SupportError('INVALID_STATE', 'Вложение уже прикреплено к обращению.', 409)
        if row['state'] == 'expired' or row['expires_at'] <= now_dt:
            raise SupportError('MEDIA_EXPIRED', 'Срок хранения вложения истёк. Загрузите файл заново.', 410)
        total_bytes += int(row['size'])
        rows.append(row)
    if total_bytes > MAX_REQUEST_ATTACHMENT_BYTES:
        raise SupportError('UPLOAD_TOO_LARGE', 'Суммарный размер вложений превышает 15 МиБ.', 413)
    return rows


# ---------------------------------------------------------------------------
# Policy APIs (API107, API108)
# ---------------------------------------------------------------------------

async def get_report_policy(conn):
    row = await _fetch_policy_row(conn, for_update=False)
    return _policy_dto(row)


async def update_report_policy(conn, actor_id, cooldown_minutes, expected_revision, operation_id=None, reason=''):
    actor_uid = await _require_admin(conn, actor_id, lock=True)
    if type(cooldown_minutes) is not int or not MIN_COOLDOWN_MINUTES <= cooldown_minutes <= MAX_COOLDOWN_MINUTES:
        raise SupportError(
            'INVALID_INPUT',
            f'Кулдаун должен быть целым числом от {MIN_COOLDOWN_MINUTES} до {MAX_COOLDOWN_MINUTES} минут.',
            422,
        )
    expected = _parse_revision(expected_revision)
    clean_reason = _parse_reason(reason, required=False, default='Report policy updated')

    if operation_id is not None:
        op, digest, replay = await _admin_operation(conn, actor_uid, operation_id, {
            'action': 'support.policy.update',
            'cooldown_minutes': cooldown_minutes,
            'expected_revision': expected,
            'reason': clean_reason,
        })
        if replay is not None:
            return replay
    else:
        op = digest = None

    row = await _fetch_policy_row(conn, for_update=True)
    if row['revision'] != expected:
        raise SupportError(
            'STALE_REVISION',
            'Ревизия политики обращений изменилась.',
            409,
            current_revision=str(row['revision']),
        )

    new_rev = expected + 1
    new_id = uuid4()
    cooldown_seconds = cooldown_minutes * 60
    await conn.execute(
        "UPDATE support_policy_versions SET state='superseded' WHERE id=$1 AND state='published'",
        row['published_id'],
    )
    await conn.execute(
        """INSERT INTO support_policy_versions(
               id, policy_key, revision, state, cooldown_seconds, actor_id, reason)
           VALUES($1, 'global', $2, 'published', $3, $4, $5)""",
        new_id, new_rev, cooldown_seconds, actor_uid, clean_reason,
    )
    await conn.execute(
        """UPDATE support_policy_heads
           SET revision=$1, published_id=$2, updated_at=now()
           WHERE policy_key='global'""",
        new_rev, new_id,
    )
    updated = await _fetch_policy_row(conn, for_update=False)
    result = _policy_dto(updated)
    if op is not None:
        return await _save_admin_receipt(conn, actor_uid, op, digest, result)
    return result


# ---------------------------------------------------------------------------
# Report-only Ban & Lookup APIs (API109, API110, API119)
# ---------------------------------------------------------------------------

async def _observed_inbox_profiles(conn):
    rows = await conn.fetch(
        """SELECT update_id, created_at,
                  COALESCE(
                      payload#>'{message,from_user}',
                      payload#>'{message,from}',
                      payload#>'{callback_query,from_user}',
                      payload#>'{callback_query,from}',
                      payload#>'{pre_checkout_query,from_user}',
                      payload#>'{pre_checkout_query,from}'
                  ) AS sender
           FROM (SELECT update_id, created_at, payload FROM inbox ORDER BY update_id DESC LIMIT 5000) recent
           ORDER BY update_id DESC"""
    )
    profiles = {}
    for row in rows:
        sender = _decode(row['sender'])
        if not isinstance(sender, dict):
            continue
        external = sender.get('id')
        if type(external) is not int or not 0 < external < 2**52 or external in profiles:
            continue
        username = sender.get('username')
        if not isinstance(username, str) or _USERNAME_RE.fullmatch(username) is None:
            username = None
        profiles[external] = {
            'telegram_id': str(external),
            'username': username,
            'observed_at': row['created_at'].isoformat(),
        }
    return profiles


async def list_report_bans(conn, actor_id, *, query=None, active_only=True, limit=20, offset=0):
    await _require_admin(conn, actor_id, lock=False)
    limit, offset = _validate_paging(limit, offset)
    tg_filter = None
    uid_filter = None
    if query is not None and str(query).strip():
        q = str(query).strip()
        if re.fullmatch(r'[1-9][0-9]{0,17}', q):
            tg_filter = int(q)
            if not 0 < tg_filter < 2**52:
                raise SupportError('INVALID_INPUT', 'Некорректный Telegram ID.', 422)
        else:
            uid_filter = _parse_uuid(q, code='INVALID_INPUT', status=422, message='Укажите числовой Telegram ID или UUID пользователя.')

    rows = await conn.fetch(
        """SELECT b.user_id, i.external_id, b.banned, b.scope, b.revision, b.actor_id, b.reason, b.changed_at
           FROM support_report_bans b
           LEFT JOIN identities i ON i.user_id = b.user_id AND i.platform = 'telegram'
           WHERE ($1::boolean IS FALSE OR b.banned)
             AND ($2::bigint IS NULL OR i.external_id = $2)
             AND ($3::uuid IS NULL OR b.user_id = $3)
           ORDER BY b.changed_at DESC, b.user_id ASC
           LIMIT $4 OFFSET $5""",
        bool(active_only), tg_filter, uid_filter, limit + 1, offset,
    )
    items = [{
        'user_id': str(r['user_id']),
        'telegram_id': str(r['external_id']) if r['external_id'] is not None else None,
        'banned': bool(r['banned']),
        'active': bool(r['banned']),
        'scope': r['scope'],
        'revision': str(r['revision']),
        'actor_id': str(r['actor_id']) if r['actor_id'] is not None else None,
        'reason': r['reason'],
        'changed_at': r['changed_at'].isoformat(),
    } for r in rows[:limit]]
    return {
        'items': items,
        'has_more': len(rows) > limit,
        'limit': limit,
        'offset': offset,
    }


async def lookup_target_user(conn, actor_id, *, target_user_id=None, telegram_id=None, username=None):
    await _require_admin(conn, actor_id, lock=False)
    provided = sum(1 for v in (target_user_id, telegram_id, username) if v is not None and str(v).strip() != '')
    if provided != 1:
        raise SupportError('INVALID_INPUT', 'Укажите ровно один идентификатор: target_user_id, telegram_id или username.', 422)

    observed_username = None
    if target_user_id is not None and str(target_user_id).strip() != '':
        uid = _parse_uuid(target_user_id, code='INVALID_INPUT', status=422)
        row = await conn.fetchrow(
            """SELECT u.id AS user_id, u.blocked, i.external_id
               FROM users u
               LEFT JOIN identities i ON i.user_id = u.id AND i.platform = 'telegram'
               WHERE u.id = $1""",
            uid,
        )
        if row is None:
            raise SupportError('TARGET_NOT_FOUND', 'Пользователь не найден.', 404)
    elif telegram_id is not None and str(telegram_id).strip() != '':
        raw_tg = str(telegram_id).strip()
        if not re.fullmatch(r'[1-9][0-9]{0,17}', raw_tg):
            raise SupportError('INVALID_INPUT', 'Некорректный числовой Telegram ID.', 422)
        tg = int(raw_tg)
        if not 0 < tg < 2**52:
            raise SupportError('INVALID_INPUT', 'Некорректный числовой Telegram ID.', 422)
        row = await conn.fetchrow(
            """SELECT u.id AS user_id, u.blocked, i.external_id
               FROM identities i
               JOIN users u ON u.id = i.user_id
               WHERE i.platform = 'telegram' AND i.external_id = $1""",
            tg,
        )
        if row is None:
            raise SupportError('TARGET_NOT_FOUND', 'Пользователь не найден.', 404)
    else:
        uname = str(username).strip().removeprefix('@')
        if _USERNAME_RE.fullmatch(uname) is None:
            raise SupportError('INVALID_INPUT', 'Некорректный username Telegram.', 422)
        profiles = await _observed_inbox_profiles(conn)
        candidates = [
            ext for ext, prof in profiles.items()
            if prof['username'] and prof['username'].casefold() == uname.casefold()
        ]
        if not candidates:
            raise SupportError('TARGET_NOT_FOUND', 'Пользователь с таким username не найден.', 404)
        known = await conn.fetch(
            """SELECT u.id AS user_id, u.blocked, i.external_id
               FROM identities i
               JOIN users u ON u.id = i.user_id
               WHERE i.platform = 'telegram' AND i.external_id = ANY($1::bigint[])""",
            candidates,
        )
        if len(known) == 0:
            raise SupportError('TARGET_NOT_FOUND', 'Пользователь с таким username не найден.', 404)
        if len(known) > 1:
            raise SupportError(
                'TARGET_AMBIGUOUS',
                'Найдено несколько пользователей с таким username. Укажите числовой Telegram ID или user_id.',
                409,
            )
        row = known[0]
        observed_username = profiles.get(row['external_id'], {}).get('username')

    ban = await conn.fetchrow('SELECT * FROM support_report_bans WHERE user_id=$1', row['user_id'])
    return {
        'user_id': str(row['user_id']),
        'telegram_id': str(row['external_id']) if row['external_id'] is not None else None,
        'username': observed_username,
        'blocked': bool(row['blocked']),
        'report_ban': {
            'banned': bool(ban['banned']) if ban is not None else False,
            'active': bool(ban['banned']) if ban is not None else False,
            'scope': 'report_create',
            'revision': str(ban['revision']) if ban is not None else '0',
            'reason': ban['reason'] if ban is not None else '',
            'changed_at': ban['changed_at'].isoformat() if ban is not None else None,
        },
    }


async def _set_user_report_ban(
    conn,
    actor_id,
    target_user_id,
    *,
    target_banned,
    expected_revision,
    reason,
    operation_id,
):
    actor_uid = await _require_admin(conn, actor_id, lock=True)
    target_uid = _parse_uuid(target_user_id, code='INVALID_INPUT', status=422)
    clean_reason = _parse_reason(reason, required=True)
    exp_rev = _parse_revision(expected_revision) if expected_revision is not None else None

    if operation_id is not None:
        op, digest, replay = await _admin_operation(conn, actor_uid, operation_id, {
            'action': 'support.report_ban.ban' if target_banned else 'support.report_ban.unban',
            'target_user_id': str(target_uid),
            'expected_revision': exp_rev,
            'reason': clean_reason,
        })
        if replay is not None:
            return replay
    else:
        op = digest = None

    user_row = await conn.fetchrow(
        """SELECT u.id, i.external_id
           FROM users u
           LEFT JOIN identities i ON i.user_id = u.id AND i.platform = 'telegram'
           WHERE u.id = $1""",
        target_uid,
    )
    if user_row is None:
        raise SupportError('TARGET_NOT_FOUND', 'Пользователь не найден.', 404)

    await conn.execute('SELECT pg_advisory_xact_lock(hashtextextended($1, 1222))', str(target_uid))
    existing = await conn.fetchrow('SELECT * FROM support_report_bans WHERE user_id=$1 FOR UPDATE', target_uid)
    cur_rev = int(existing['revision']) if existing is not None else 0
    cur_banned = bool(existing['banned']) if existing is not None else False

    if exp_rev is not None and cur_rev != exp_rev:
        raise SupportError(
            'STALE_REVISION',
            'Ревизия ограничения обращений изменилась.',
            409,
            current_revision=str(cur_rev),
        )

    if cur_banned == target_banned:
        result = {
            'user_id': str(target_uid),
            'telegram_id': str(user_row['external_id']) if user_row['external_id'] is not None else None,
            'banned': cur_banned,
            'active': cur_banned,
            'scope': 'report_create',
            'revision': str(cur_rev),
            'reason': existing['reason'] if existing is not None else clean_reason,
            'changed': False,
            'changed_at': existing['changed_at'].isoformat() if existing is not None else datetime.now(timezone.utc).isoformat(),
        }
        if op is not None:
            return await _save_admin_receipt(conn, actor_uid, op, digest, result)
        return result

    new_rev = cur_rev + 1
    saved = await conn.fetchrow(
        """INSERT INTO support_report_bans(user_id, banned, scope, revision, actor_id, reason, changed_at)
           VALUES($1, $2, 'report_create', $3, $4, $5, now())
           ON CONFLICT (user_id) DO UPDATE
           SET banned = EXCLUDED.banned,
               revision = EXCLUDED.revision,
               actor_id = EXCLUDED.actor_id,
               reason = EXCLUDED.reason,
               changed_at = EXCLUDED.changed_at
           RETURNING *""",
        target_uid, target_banned, new_rev, actor_uid, clean_reason,
    )
    await conn.execute(
        """INSERT INTO support_report_ban_audit(
               id, user_id, revision, before_banned, after_banned, scope, actor_id, reason, operation_id)
           VALUES($1, $2, $3, $4, $5, 'report_create', $6, $7, $8)""",
        uuid4(), target_uid, new_rev, cur_banned, target_banned, actor_uid, clean_reason, op,
    )

    result = {
        'user_id': str(target_uid),
        'telegram_id': str(user_row['external_id']) if user_row['external_id'] is not None else None,
        'banned': bool(saved['banned']),
        'active': bool(saved['banned']),
        'scope': 'report_create',
        'revision': str(saved['revision']),
        'reason': saved['reason'],
        'changed': True,
        'changed_at': saved['changed_at'].isoformat(),
    }
    if op is not None:
        return await _save_admin_receipt(conn, actor_uid, op, digest, result)
    return result


async def ban_user_reports(conn, actor_id, target_user_id, *, expected_revision=None, reason, operation_id=None):
    return await _set_user_report_ban(
        conn, actor_id, target_user_id,
        target_banned=True, expected_revision=expected_revision, reason=reason, operation_id=operation_id,
    )


async def unban_user_reports(conn, actor_id, target_user_id, *, expected_revision=None, reason, operation_id=None):
    return await _set_user_report_ban(
        conn, actor_id, target_user_id,
        target_banned=False, expected_revision=expected_revision, reason=reason, operation_id=operation_id,
    )


# ---------------------------------------------------------------------------
# Attachment Upload & Download APIs over unified owned_uploads (API117, API118)
# ---------------------------------------------------------------------------

async def upload_support_attachment(conn, owner_id, *, raw_bytes, filename='', claimed_mime=''):
    owner_uid = await _require_active_user(conn, owner_id, lock=False)
    derived, sniffed_mime, width, height, sha256 = _validate_and_strip_image(raw_bytes, claimed_mime)
    att_id = uuid4()
    ext = _MIME_TO_EXT[sniffed_mime]
    storage_key = f'support/{owner_uid}/{att_id}.{ext}'
    safe_name = _sanitize_filename(filename, sniffed_mime, att_id)
    row = await conn.fetchrow(
        """INSERT INTO owned_uploads(
               id, owner_id, purpose, storage_key, mime, size, sha256, width, height, filename, payload, state)
           VALUES($1, $2, 'support', $3, $4, $5, $6, $7, $8, $9, $10, 'staged')
           RETURNING id, owner_id, purpose, storage_key, mime, size, sha256, width, height, filename, state, created_at, expires_at""",
        att_id, owner_uid, storage_key, sniffed_mime, len(derived), sha256, width, height, safe_name, derived,
    )
    return {
        'id': str(row['id']),
        'upload_id': str(row['id']),
        'owner_id': str(row['owner_id']),
        'purpose': row['purpose'],
        'storage_key': row['storage_key'],
        'mime': row['mime'],
        'mime_type': row['mime'],
        'size': int(row['size']),
        'byte_size': int(row['size']),
        'width': int(row['width']),
        'height': int(row['height']),
        'sha256': row['sha256'],
        'filename': row['filename'],
        'state': row['state'],
        'download_path': f"/api/v1/support/attachments/{row['id']}",
        'created_at': row['created_at'].isoformat(),
        'expires_at': row['expires_at'].isoformat(),
    }


async def download_support_attachment(conn, *, actor_id, is_admin=False, attachment_id):
    if is_admin:
        actor_uid = await _require_admin(conn, actor_id, lock=False)
    else:
        actor_uid = await _require_active_user(conn, actor_id, lock=False)

    try:
        att_uid = UUID(str(attachment_id))
    except (ValueError, TypeError, AttributeError):
        raise SupportError('NOT_FOUND', 'Вложение не найдено.', 404) from None

    row = await conn.fetchrow(
        """SELECT ou.id, ou.owner_id, ou.purpose, ou.mime, ou.size, ou.width, ou.height,
                  ou.sha256, ou.filename, ou.payload, ou.state, ou.expires_at,
                  a.ticket_id
           FROM owned_uploads ou
           LEFT JOIN support_attachments a ON a.upload_id = ou.id
           WHERE ou.id = $1 AND ou.purpose = 'support'""",
        att_uid,
    )
    if row is None:
        raise SupportError('NOT_FOUND', 'Вложение не найдено.', 404)

    if is_admin:
        if (row['state'] != 'attached' or row['ticket_id'] is None) and row['owner_id'] != actor_uid:
            raise SupportError('NOT_FOUND', 'Вложение не найдено.', 404)
    else:
        if row['owner_id'] != actor_uid:
            raise SupportError('NOT_FOUND', 'Вложение не найдено.', 404)
        if row['ticket_id'] is not None:
            owns_ticket = await conn.fetchval(
                'SELECT EXISTS(SELECT 1 FROM support_tickets WHERE id=$1 AND owner_id=$2)',
                row['ticket_id'], actor_uid,
            )
            if not owns_ticket:
                raise SupportError('NOT_FOUND', 'Вложение не найдено.', 404)

    # Historical attached support images remain downloadable permanently without auto-deletion.
    if row['state'] != 'attached':
        now_dt = await conn.fetchval('SELECT now()')
        if row['state'] == 'expired' or (row['state'] == 'staged' and row['expires_at'] <= now_dt):
            raise SupportError('MEDIA_EXPIRED', 'Срок хранения вложения истёк.', 410)

    return {
        'id': str(row['id']),
        'mime_type': row['mime'],
        'mime': row['mime'],
        'byte_size': int(row['size']),
        'size': int(row['size']),
        'width': int(row['width']),
        'height': int(row['height']),
        'sha256': row['sha256'],
        'filename': _sanitize_filename(row['filename'], row['mime'], row['id']),
        'payload': bytes(row['payload']),
    }


# ---------------------------------------------------------------------------
# User Support Ticket APIs (API99, API100, API101, API102 + shared status helper)
# ---------------------------------------------------------------------------

async def get_user_support_status(conn, owner_id):
    """Read-only user support status: scoped report-ban state and remaining cooldown seconds."""
    owner_uid = await _require_active_user(conn, owner_id, lock=False)
    policy = await _fetch_policy_row(conn, for_update=False)
    ban = await conn.fetchrow('SELECT * FROM support_report_bans WHERE user_id=$1', owner_uid)
    state = await conn.fetchrow('SELECT last_create_at FROM support_user_report_state WHERE user_id=$1', owner_uid)

    cooldown_seconds = int(policy['cooldown_seconds'])
    remaining_seconds = 0
    next_allowed_at = None
    if cooldown_seconds > 0 and state is not None:
        calc = await conn.fetchrow(
            """SELECT
                   GREATEST(0, ceil(EXTRACT(EPOCH FROM ($1::timestamptz + make_interval(secs => $2::int) - now())))::bigint) AS rem,
                   ($1::timestamptz + make_interval(secs => $2::int)) AS next_at""",
            state['last_create_at'], cooldown_seconds,
        )
        remaining_seconds = int(calc['rem'])
        if remaining_seconds > 0:
            next_allowed_at = calc['next_at'].isoformat()

    banned = bool(ban['banned']) if ban is not None else False
    return {
        'report_ban': {
            'banned': banned,
            'active': banned,
            'scope': 'report_create',
            'revision': str(ban['revision']) if ban is not None else '0',
            'reason': ban['reason'] if ban is not None else '',
            'message': REPORT_BANNED_MESSAGE if banned else None,
        },
        'cooldown': {
            'cooldown_minutes': cooldown_seconds // 60,
            'cooldown_seconds': cooldown_seconds,
            'remaining_seconds': remaining_seconds,
            'next_allowed_at': next_allowed_at,
            'policy_revision': str(policy['revision']),
        },
    }


async def create_support_ticket(conn, owner_id, *, request_id, text='', attachment_ids=()):
    owner_uid = await _require_active_user(conn, owner_id, lock=True)
    req_uid = _parse_uuid(request_id, code='INVALID_INPUT', status=422, message='Некорректный request_id.')
    att_ids = _parse_attachment_ids(attachment_ids)
    clean_text = _validate_text(text, allow_empty=(len(att_ids) > 0))

    # Serialize cross-transport (Telegram + Mini App) creation and idempotent replay per user.
    await conn.execute('SELECT pg_advisory_xact_lock(hashtextextended($1, 1221))', str(owner_uid))

    # 1. Idempotent replay check ALWAYS precedes report-ban and cooldown checks.
    existing_ticket = await conn.fetchrow(
        f"""SELECT t.id, t.owner_id, t.created_at,
                   {_TICKET_STATUS_COLS},
                   EXISTS(SELECT 1 FROM support_operator_replies r WHERE r.ticket_id = t.id) AS answered
            FROM support_tickets t
            {_TICKET_STATUS_LATERAL}
            WHERE t.owner_id=$1 AND t.request_id=$2""",
        owner_uid, req_uid,
    )
    if existing_ticket is not None:
        existing_msg = await conn.fetchrow(
            'SELECT id, body, created_at FROM support_messages WHERE ticket_id=$1 AND request_id=$2',
            existing_ticket['id'], req_uid,
        )
        if existing_msg is None or existing_msg['body'] != clean_text:
            raise SupportError('IDEMPOTENCY_CONFLICT', 'Этот request_id уже использован с другим сообщением.', 409)
        existing_atts = await conn.fetch(
            """SELECT upload_id FROM support_attachments
               WHERE owner_message_id=$1
               ORDER BY ordinal ASC""",
            existing_msg['id'],
        )
        if tuple(r['upload_id'] for r in existing_atts) != att_ids:
            raise SupportError('IDEMPOTENCY_CONFLICT', 'Этот request_id уже использован с другими вложениями.', 409)
        messages, has_more = await _fetch_ticket_messages(conn, existing_ticket['id'])
        return {
            **_ticket_summary_dto(existing_ticket),
            'messages': messages,
            'has_more': has_more,
            'replay': True,
        }

    # 2. Scoped report-only ban blocks NEW ticket creation (never touches users.blocked).
    ban = await conn.fetchrow('SELECT banned FROM support_report_bans WHERE user_id=$1', owner_uid)
    if ban is not None and ban['banned']:
        raise SupportError('REPORT_BANNED', REPORT_BANNED_MESSAGE, 403)

    # 3. Atomic cross-transport cooldown check.
    policy = await _fetch_policy_row(conn, for_update=False)
    cooldown_seconds = int(policy['cooldown_seconds'])
    if cooldown_seconds > 0:
        state = await conn.fetchrow(
            'SELECT last_create_at FROM support_user_report_state WHERE user_id=$1 FOR UPDATE',
            owner_uid,
        )
        if state is not None:
            rem = await conn.fetchval(
                'SELECT ceil(EXTRACT(EPOCH FROM ($1::timestamptz + make_interval(secs => $2::int) - now())))::bigint',
                state['last_create_at'], cooldown_seconds,
            )
            if rem is not None and int(rem) > 0:
                raise SupportError(
                    'REPORT_COOLDOWN',
                    f'Повторное обращение пока недоступно. Попробуйте через {int(rem)} сек.',
                    429,
                    retry_after_seconds=int(rem),
                    current_revision=str(policy['revision']),
                )

    # 4. Validate & lock staged attachments in owned_uploads BEFORE creating ticket or consuming cooldown.
    await _validate_staged_attachments(conn, owner_uid, att_ids)

    # 5. Atomic insert immutable ticket + initial message + bind owned_uploads + immutable support_attachments + cooldown.
    ticket = await conn.fetchrow(
        """INSERT INTO support_tickets(owner_id, request_id)
           VALUES($1, $2)
           RETURNING id, owner_id, created_at""",
        owner_uid, req_uid,
    )
    msg = await conn.fetchrow(
        """INSERT INTO support_messages(ticket_id, request_id, body)
           VALUES($1, $2, $3)
           RETURNING id, ticket_id, body, created_at""",
        ticket['id'], req_uid, clean_text,
    )
    for ordinal, aid in enumerate(att_ids):
        await conn.execute(
            "UPDATE owned_uploads SET state='attached' WHERE id=$1 AND state='staged'",
            aid,
        )
        await conn.execute(
            """INSERT INTO support_attachments(upload_id, ticket_id, owner_message_id, ordinal)
               VALUES($1, $2, $3, $4)""",
            aid, ticket['id'], msg['id'], ordinal,
        )
    await conn.execute(
        """INSERT INTO support_user_report_state(user_id, last_create_at, last_ticket_id, updated_at)
           VALUES($1, now(), $2, now())
           ON CONFLICT (user_id) DO UPDATE
           SET last_create_at = EXCLUDED.last_create_at,
               last_ticket_id = EXCLUDED.last_ticket_id,
               updated_at = EXCLUDED.updated_at""",
        owner_uid, ticket['id'],
    )
    from . import r123_notifications as r123
    await r123.try_record_domain_event(
        conn,
        event_type='support.ticket_created',
        aggregate_type='support_ticket',
        aggregate_id=str(ticket['id']),
        source_key=f"support-ticket:{ticket['id']}",
        user_id=owner_uid,
        request_id=req_uid,
        raw_payload={'ticket_id': str(ticket['id']), 'has_attachments': bool(att_ids), 'attachment_count': len(att_ids)},
    )

    messages, has_more = await _fetch_ticket_messages(conn, ticket['id'])
    return {
        **_ticket_summary_dto({
            'id': ticket['id'],
            'owner_id': ticket['owner_id'],
            'status': 'open',
            'status_revision': 0,
            'closed_at': None,
            'closed_by': None,
            'created_at': ticket['created_at'],
            'updated_at': ticket['created_at'],
            'answered': False,
        }),
        'messages': messages,
        'has_more': has_more,
        'replay': False,
    }


async def append_support_message(conn, owner_id, ticket_id, *, request_id, text='', attachment_ids=()):
    """Append an owner message to an owned OPEN ticket.

    Allowed during report-ban and NEVER subject to new-report cooldown.
    Rejected with 409 TICKET_CLOSED if canonical ticket status from support_ticket_status_events is 'closed'.
    """
    owner_uid = await _require_active_user(conn, owner_id, lock=True)
    try:
        t_uid = UUID(str(ticket_id))
    except (ValueError, TypeError, AttributeError):
        raise SupportError('NOT_FOUND', 'Обращение не найдено.', 404) from None
    req_uid = _parse_uuid(request_id, code='INVALID_INPUT', status=422, message='Некорректный request_id.')
    att_ids = _parse_attachment_ids(attachment_ids)
    clean_text = _validate_text(text, allow_empty=(len(att_ids) > 0))

    await _lock_ticket(conn, t_uid)
    ticket = await conn.fetchrow(
        f"""SELECT t.id, t.owner_id, t.created_at, {_TICKET_STATUS_COLS}
            FROM support_tickets t
            {_TICKET_STATUS_LATERAL}
            WHERE t.id=$1 AND t.owner_id=$2""",
        t_uid, owner_uid,
    )
    if ticket is None:
        raise SupportError('NOT_FOUND', 'Обращение не найдено.', 404)

    existing_msg = await conn.fetchrow(
        'SELECT id, ticket_id, body, created_at FROM support_messages WHERE ticket_id=$1 AND request_id=$2',
        t_uid, req_uid,
    )
    if existing_msg is not None:
        if existing_msg['body'] != clean_text:
            raise SupportError('IDEMPOTENCY_CONFLICT', 'Этот request_id уже использован с другим сообщением.', 409)
        existing_atts = await conn.fetch(
            """SELECT a.upload_id, a.ordinal, ou.mime, ou.size, ou.width, ou.height, ou.sha256, ou.state
               FROM support_attachments a
               JOIN owned_uploads ou ON ou.id = a.upload_id
               WHERE a.owner_message_id=$1
               ORDER BY a.ordinal ASC""",
            existing_msg['id'],
        )
        if tuple(r['upload_id'] for r in existing_atts) != att_ids:
            raise SupportError('IDEMPOTENCY_CONFLICT', 'Этот request_id уже использован с другими вложениями.', 409)
        return {
            'id': str(existing_msg['id']),
            'ticket_id': str(existing_msg['ticket_id']),
            'author': 'owner',
            'actor_id': None,
            'body': existing_msg['body'],
            'attachments': [_attachment_meta_dto(r) for r in existing_atts],
            'created_at': existing_msg['created_at'].isoformat(),
            'replay': True,
        }

    if ticket['status'] == 'closed':
        raise SupportError(
            'TICKET_CLOSED',
            CLOSED_TICKET_MESSAGE,
            409,
            current_revision=str(ticket['status_revision']),
        )

    await _validate_staged_attachments(conn, owner_uid, att_ids)

    msg = await conn.fetchrow(
        """INSERT INTO support_messages(ticket_id, request_id, body)
           VALUES($1, $2, $3)
           RETURNING id, ticket_id, body, created_at""",
        t_uid, req_uid, clean_text,
    )
    bound_atts = []
    for ordinal, aid in enumerate(att_ids):
        ou_row = await conn.fetchrow(
            """UPDATE owned_uploads
               SET state='attached'
               WHERE id=$1 AND state='staged'
               RETURNING id AS upload_id, mime, size, width, height, sha256, state""",
            aid,
        )
        await conn.execute(
            """INSERT INTO support_attachments(upload_id, ticket_id, owner_message_id, ordinal)
               VALUES($1, $2, $3, $4)""",
            aid, t_uid, msg['id'], ordinal,
        )
        bound_atts.append(_attachment_meta_dto({**dict(ou_row), 'ordinal': ordinal}))

    return {
        'id': str(msg['id']),
        'ticket_id': str(msg['ticket_id']),
        'author': 'owner',
        'actor_id': None,
        'body': msg['body'],
        'attachments': bound_atts,
        'created_at': msg['created_at'].isoformat(),
        'replay': False,
    }


async def list_user_tickets(conn, owner_id, *, limit=20, offset=0):
    owner_uid = await _require_active_user(conn, owner_id, lock=False)
    limit, offset = _validate_paging(limit, offset)
    rows = await conn.fetch(
        f"""SELECT t.id, t.owner_id, t.created_at,
                   {_TICKET_STATUS_COLS},
                   EXISTS(SELECT 1 FROM support_operator_replies r WHERE r.ticket_id = t.id) AS answered,
                   (SELECT count(*) FROM support_messages m WHERE m.ticket_id = t.id)
                   + (SELECT count(*) FROM support_operator_replies r WHERE r.ticket_id = t.id) AS message_count
            FROM support_tickets t
            {_TICKET_STATUS_LATERAL}
            WHERE t.owner_id = $1
            ORDER BY t.created_at DESC, t.id DESC
            LIMIT $2 OFFSET $3""",
        owner_uid, limit + 1, offset,
    )
    items = [{
        **_ticket_summary_dto(r),
        'message_count': int(r['message_count']),
    } for r in rows[:limit]]
    return {
        'items': items,
        'tickets': items,
        'has_more': len(rows) > limit,
        'limit': limit,
        'offset': offset,
    }


async def get_user_ticket(conn, owner_id, ticket_id, *, limit=50, offset=0):
    owner_uid = await _require_active_user(conn, owner_id, lock=False)
    try:
        t_uid = UUID(str(ticket_id))
    except (ValueError, TypeError, AttributeError):
        raise SupportError('NOT_FOUND', 'Обращение не найдено.', 404) from None

    row = await conn.fetchrow(
        f"""SELECT t.id, t.owner_id, t.created_at,
                   {_TICKET_STATUS_COLS},
                   EXISTS(SELECT 1 FROM support_operator_replies r WHERE r.ticket_id = t.id) AS answered
            FROM support_tickets t
            {_TICKET_STATUS_LATERAL}
            WHERE t.id = $1 AND t.owner_id = $2""",
        t_uid, owner_uid,
    )
    if row is None:
        raise SupportError('NOT_FOUND', 'Обращение не найдено.', 404)

    messages, has_more = await _fetch_ticket_messages(conn, t_uid, limit=limit, offset=offset)
    return {
        **_ticket_summary_dto(row),
        'messages': messages,
        'has_more': has_more,
    }


# ---------------------------------------------------------------------------
# Operator / Admin Support APIs (API103, API104, API132, API133)
# ---------------------------------------------------------------------------

async def list_operator_inbox(conn, actor_id, *, status_filter=None, query=None, limit=20, offset=0):
    await _require_admin(conn, actor_id, lock=False)
    limit, offset = _validate_paging(limit, offset)
    if status_filter is not None and status_filter not in ('open', 'closed'):
        raise SupportError('INVALID_INPUT', 'Допустимый фильтр статуса: open или closed.', 422)

    tg_filter = None
    uid_filter = None
    if query is not None and str(query).strip():
        q = str(query).strip()
        if re.fullmatch(r'[1-9][0-9]{0,17}', q):
            tg_filter = int(q)
            if not 0 < tg_filter < 2**52:
                raise SupportError('INVALID_INPUT', 'Некорректный Telegram ID.', 422)
        else:
            uid_filter = _parse_uuid(q, code='INVALID_INPUT', status=422, message='Укажите числовой Telegram ID или UUID.')

    rows = await conn.fetch(
        f"""SELECT t.id, t.owner_id, t.created_at,
                   {_TICKET_STATUS_COLS},
                   i.external_id AS owner_telegram_id,
                   EXISTS(SELECT 1 FROM support_operator_replies r WHERE r.ticket_id = t.id) AS answered,
                   (SELECT count(*) FROM support_messages m WHERE m.ticket_id = t.id)
                   + (SELECT count(*) FROM support_operator_replies r WHERE r.ticket_id = t.id) AS message_count
            FROM support_tickets t
            {_TICKET_STATUS_LATERAL}
            LEFT JOIN identities i ON i.user_id = t.owner_id AND i.platform = 'telegram'
            WHERE ($1::text IS NULL OR COALESCE(ev.status, 'open') = $1)
              AND ($2::bigint IS NULL OR i.external_id = $2)
              AND ($3::uuid IS NULL OR t.id = $3 OR t.owner_id = $3)
            ORDER BY t.created_at DESC, t.id DESC
            LIMIT $4 OFFSET $5""",
        status_filter, tg_filter, uid_filter, limit + 1, offset,
    )
    items = [{
        **_ticket_summary_dto(r),
        'owner_telegram_id': str(r['owner_telegram_id']) if r['owner_telegram_id'] is not None else None,
        'message_count': int(r['message_count']),
    } for r in rows[:limit]]
    return {
        'items': items,
        'tickets': items,
        'has_more': len(rows) > limit,
        'limit': limit,
        'offset': offset,
    }


async def get_operator_ticket(conn, actor_id, ticket_id, *, limit=50, offset=0):
    await _require_admin(conn, actor_id, lock=False)
    try:
        t_uid = UUID(str(ticket_id))
    except (ValueError, TypeError, AttributeError):
        raise SupportError('NOT_FOUND', 'Обращение не найдено.', 404) from None

    row = await conn.fetchrow(
        f"""SELECT t.id, t.owner_id, t.created_at,
                   {_TICKET_STATUS_COLS},
                   i.external_id AS owner_telegram_id,
                   EXISTS(SELECT 1 FROM support_operator_replies r WHERE r.ticket_id = t.id) AS answered
            FROM support_tickets t
            {_TICKET_STATUS_LATERAL}
            LEFT JOIN identities i ON i.user_id = t.owner_id AND i.platform = 'telegram'
            WHERE t.id = $1""",
        t_uid,
    )
    if row is None:
        raise SupportError('NOT_FOUND', 'Обращение не найдено.', 404)

    messages, has_more = await _fetch_ticket_messages(conn, t_uid, limit=limit, offset=offset)
    events = await conn.fetch(
        """SELECT id, revision, status, actor_id, reason, created_at
           FROM support_ticket_status_events
           WHERE ticket_id=$1
           ORDER BY revision DESC
           LIMIT 20""",
        t_uid,
    )
    ban = await conn.fetchrow('SELECT banned, revision, reason FROM support_report_bans WHERE user_id=$1', row['owner_id'])
    return {
        **_ticket_summary_dto(row),
        'owner_telegram_id': str(row['owner_telegram_id']) if row['owner_telegram_id'] is not None else None,
        'owner_report_banned': bool(ban['banned']) if ban is not None else False,
        'owner_report_ban_revision': str(ban['revision']) if ban is not None else '0',
        'messages': messages,
        'has_more': has_more,
        'status_events': [{
            'id': str(e['id']),
            'revision': str(e['revision']),
            'status': e['status'],
            'actor_id': str(e['actor_id']),
            'reason': e['reason'],
            'created_at': e['created_at'].isoformat(),
        } for e in events],
    }


async def create_operator_reply(conn, actor_id, ticket_id, *, request_id, text):
    """Record a durable operator reply on an OPEN ticket inside caller's DB transaction.

    Performs ZERO external I/O. Use record_and_deliver_operator_reply() for post-commit notification.
    """
    actor_uid = await _require_admin(conn, actor_id, lock=True)
    try:
        t_uid = UUID(str(ticket_id))
    except (ValueError, TypeError, AttributeError):
        raise SupportError('NOT_FOUND', 'Обращение не найдено.', 404) from None
    req_uid = _parse_uuid(request_id, code='INVALID_INPUT', status=422, message='Некорректный request_id.')
    clean_text = _validate_text(text, allow_empty=False)

    await _lock_ticket(conn, t_uid)
    ticket = await conn.fetchrow(
        f"""SELECT t.id, t.owner_id, t.created_at,
                   {_TICKET_STATUS_COLS},
                   i.external_id AS owner_telegram_id
            FROM support_tickets t
            {_TICKET_STATUS_LATERAL}
            LEFT JOIN identities i ON i.user_id = t.owner_id AND i.platform = 'telegram'
            WHERE t.id = $1""",
        t_uid,
    )
    if ticket is None:
        raise SupportError('NOT_FOUND', 'Обращение не найдено.', 404)

    existing = await conn.fetchrow(
        'SELECT id, ticket_id, actor_id, body, created_at FROM support_operator_replies WHERE ticket_id=$1 AND request_id=$2',
        t_uid, req_uid,
    )
    if existing is not None:
        if (existing['actor_id'], existing['body']) != (actor_uid, clean_text):
            raise SupportError('IDEMPOTENCY_CONFLICT', 'Конфликт повторного ответа оператора.', 409)
        return {
            'id': str(existing['id']),
            'ticket_id': str(existing['ticket_id']),
            'author': 'operator',
            'actor_id': str(existing['actor_id']),
            'owner_id': str(ticket['owner_id']),
            'owner_telegram_id': str(ticket['owner_telegram_id']) if ticket['owner_telegram_id'] is not None else None,
            'body': existing['body'],
            'attachments': [],
            'created_at': existing['created_at'].isoformat(),
            'replay': True,
        }

    if ticket['status'] == 'closed':
        raise SupportError(
            'TICKET_CLOSED',
            CLOSED_TICKET_MESSAGE,
            409,
            current_revision=str(ticket['status_revision']),
        )

    saved = await conn.fetchrow(
        """INSERT INTO support_operator_replies(ticket_id, actor_id, request_id, body)
           VALUES($1, $2, $3, $4)
           RETURNING id, ticket_id, actor_id, body, created_at""",
        t_uid, actor_uid, req_uid, clean_text,
    )
    from . import r123_notifications as r123
    await r123.try_record_domain_event(
        conn,
        event_type='support.reply_recorded',
        aggregate_type='support_reply',
        aggregate_id=str(saved['id']),
        source_key=f"support-reply:{saved['id']}",
        user_id=ticket['owner_id'],
        actor_id=actor_uid,
        request_id=req_uid,
        delivery_purpose='user_direct',
        target_chat_id=int(ticket['owner_telegram_id']) if ticket['owner_telegram_id'] is not None else None,
        raw_payload={'ticket_id': str(ticket['id']), 'reply_id': str(saved['id'])},
    )
    return {
        'id': str(saved['id']),
        'ticket_id': str(saved['ticket_id']),
        'author': 'operator',
        'actor_id': str(saved['actor_id']),
        'owner_id': str(ticket['owner_id']),
        'owner_telegram_id': str(ticket['owner_telegram_id']) if ticket['owner_telegram_id'] is not None else None,
        'body': saved['body'],
        'attachments': [],
        'created_at': saved['created_at'].isoformat(),
        'replay': False,
    }


async def record_and_deliver_operator_reply(pool, actor_id, ticket_id, *, request_id, text, delivery_cb=None):
    """Commit durable operator reply FIRST, then invoke optional post-commit notification on non-replay."""
    async with pool.acquire() as conn, conn.transaction():
        reply = await create_operator_reply(
            conn, actor_id, ticket_id, request_id=request_id, text=text,
        )
    result = dict(reply)
    result['delivery_ok'] = None
    result['delivery_error'] = None
    if not result.get('replay', False) and delivery_cb is not None:
        try:
            outcome = delivery_cb(result)
            if inspect.isawaitable(outcome):
                await outcome
            result['delivery_ok'] = True
        except Exception as exc:
            # Durable reply is already committed; notification delivery errors are isolated.
            result['delivery_ok'] = False
            result['delivery_error'] = type(exc).__name__
    return result


async def set_ticket_status(conn, actor_id, ticket_id, *, target_status, expected_revision, reason, operation_id=None):
    """Explicit ADMIN close/reopen command with CAS and append-only status event (never updates support_tickets)."""
    actor_uid = await _require_admin(conn, actor_id, lock=True)
    if target_status not in ('open', 'closed'):
        raise SupportError('INVALID_INPUT', 'Допустимый целевой статус: open или closed.', 422)
    expected = _parse_revision(expected_revision)
    clean_reason = _parse_reason(reason, required=True)
    try:
        t_uid = UUID(str(ticket_id))
    except (ValueError, TypeError, AttributeError):
        raise SupportError('NOT_FOUND', 'Обращение не найдено.', 404) from None

    if operation_id is not None:
        op, digest, replay = await _admin_operation(conn, actor_uid, operation_id, {
            'action': 'support.ticket.status',
            'ticket_id': str(t_uid),
            'target_status': target_status,
            'expected_revision': expected,
            'reason': clean_reason,
        })
        if replay is not None:
            return replay
    else:
        op = digest = None

    await _lock_ticket(conn, t_uid)
    ticket = await conn.fetchrow(
        f"""SELECT t.id, t.owner_id, t.created_at,
                   {_TICKET_STATUS_COLS},
                   EXISTS(SELECT 1 FROM support_operator_replies r WHERE r.ticket_id = t.id) AS answered
            FROM support_tickets t
            {_TICKET_STATUS_LATERAL}
            WHERE t.id = $1""",
        t_uid,
    )
    if ticket is None:
        raise SupportError('NOT_FOUND', 'Обращение не найдено.', 404)

    if int(ticket['status_revision']) != expected:
        raise SupportError(
            'STALE_REVISION',
            'Ревизия статуса обращения изменилась.',
            409,
            current_revision=str(ticket['status_revision']),
        )

    if ticket['status'] == target_status:
        result = {
            **_ticket_summary_dto(ticket),
            'changed': False,
        }
        if op is not None:
            return await _save_admin_receipt(conn, actor_uid, op, digest, result)
        return result

    new_rev = expected + 1
    ev_row = await conn.fetchrow(
        """INSERT INTO support_ticket_status_events(
               id, ticket_id, revision, status, actor_id, reason, operation_id)
           VALUES($1, $2, $3, $4, $5, $6, $7)
           RETURNING revision, status, actor_id, created_at""",
        uuid4(), t_uid, new_rev, target_status, actor_uid, clean_reason, op,
    )
    result = {
        **_ticket_summary_dto({
            'id': ticket['id'],
            'owner_id': ticket['owner_id'],
            'status': ev_row['status'],
            'status_revision': ev_row['revision'],
            'closed_at': ev_row['created_at'] if ev_row['status'] == 'closed' else None,
            'closed_by': ev_row['actor_id'] if ev_row['status'] == 'closed' else None,
            'created_at': ticket['created_at'],
            'updated_at': ev_row['created_at'],
            'answered': ticket['answered'],
        }),
        'changed': True,
    }
    if op is not None:
        return await _save_admin_receipt(conn, actor_uid, op, digest, result)
    return result
