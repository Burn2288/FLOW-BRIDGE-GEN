"""Scoped HTTP adapter for R1-22 Support System, Attachments, Cooldown Policy, and Report Bans.

Implements API99-104, API107-110, API117-119, API132-133 with backward-compatible
legacy support handling when X-Contract-Version != 'r1' on the 4 pre-existing routes.
"""
import hashlib
import io
import json
import os
import re
from uuid import UUID, uuid4

import asyncpg
from aiohttp import web

from elevenbot.core import Rejected
from .session_security import bearer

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

_MAX_SINGLE_ATTACHMENT_BYTES = 5 * 1024 * 1024
_MAX_MULTIPART_ENVELOPE_BYTES = 6 * 1024 * 1024
_MAX_GENERATION_UPLOAD_BYTES = 10 * 1024 * 1024
_MAX_GENERATION_ENVELOPE_BYTES = 11 * 1024 * 1024
_MAX_GENERATION_IMAGE_PIXELS = 20_000_000
_ALLOWED_PURPOSES = frozenset({'support', 'generation', 'campaign'})
_SAFE_IMAGE_MIMES = frozenset({'image/jpeg', 'image/png', 'image/webp'})
_MIME_TO_EXT = {
    'image/jpeg': 'jpg',
    'image/png': 'png',
    'image/webp': 'webp',
}
_GENERATION_MIME_TO_EXT = {
    'image/jpeg': 'jpg',
    'image/png': 'png',
    'image/webp': 'webp',
    'audio/wav': 'wav',
    'audio/mpeg': 'mp3',
    'audio/ogg': 'ogg',
    'video/mp4': 'mp4',
    'video/webm': 'webm',
}
_GENERATION_ALLOWED_EXTS = {
    'image/jpeg': frozenset({'.jpg', '.jpeg'}),
    'image/png': frozenset({'.png'}),
    'image/webp': frozenset({'.webp'}),
    'audio/wav': frozenset({'.wav'}),
    'audio/mpeg': frozenset({'.mp3'}),
    'audio/ogg': frozenset({'.ogg', '.oga'}),
    'video/mp4': frozenset({'.mp4', '.m4v'}),
    'video/webm': frozenset({'.webm'}),
}
_GENERATION_MIME_ALIASES = {
    'image/jpg': 'image/jpeg',
    'audio/x-wav': 'audio/wav',
    'audio/wave': 'audio/wav',
    'audio/mp3': 'audio/mpeg',
    'application/ogg': 'audio/ogg',
}
_GENERATION_PIL_FORMAT = {
    'image/jpeg': 'JPEG',
    'image/png': 'PNG',
    'image/webp': 'WEBP',
}
_DANGEROUS_PREFIX_RE = re.compile(rb'^\s*(?:<\?xml|<!doctype\s+html|<html\b|<svg\b|<script\b)', re.IGNORECASE)


def _sniff_generation_mime(raw: bytes):
    if _DANGEROUS_PREFIX_RE.search(raw[:1024]):
        return None
    if raw.startswith(b'\xff\xd8\xff'):
        return 'image/jpeg'
    if raw.startswith(b'\x89PNG\r\n\x1a\n'):
        return 'image/png'
    if len(raw) >= 12 and raw[:4] == b'RIFF' and raw[8:12] == b'WEBP':
        return 'image/webp'
    if len(raw) >= 12 and raw[:4] == b'RIFF' and raw[8:12] == b'WAVE':
        return 'audio/wav'
    if raw.startswith(b'ID3') or (len(raw) >= 2 and raw[0] == 0xFF and (raw[1] & 0xE0) == 0xE0):
        return 'audio/mpeg'
    if raw.startswith(b'OggS'):
        return 'audio/ogg'
    if len(raw) >= 12 and raw[4:8] == b'ftyp':
        return 'video/mp4'
    if raw.startswith(b'\x1a\x45\xdf\xa3'):
        return 'video/webm'
    return None


def _sanitize_generation_filename(filename: str, mime_type: str, upload_id: UUID) -> str:
    ext = _GENERATION_MIME_TO_EXT.get(mime_type, 'bin')
    if not isinstance(filename, str) or not filename.strip():
        return f'gen-{str(upload_id)[:8]}.{ext}'
    base = os.path.basename(filename.replace('\\', '/')).strip()
    clean = ''.join(ch for ch in base if ord(ch) >= 32 and ch not in '<>:"/\\|?*')
    clean = clean[:120].strip(' .')
    if not clean:
        return f'gen-{str(upload_id)[:8]}.{ext}'
    return clean


async def _upload_generation_media(conn, owner_id, *, raw_bytes: bytes, filename: str = '', claimed_mime: str = ''):
    support_core = _core()
    if not raw_bytes:
        raise support_core.SupportError('VALIDATION_ERROR', 'Файл не передан или пуст.', 422)
    if len(raw_bytes) > _MAX_GENERATION_UPLOAD_BYTES:
        raise support_core.SupportError('PAYLOAD_TOO_LARGE', 'Размер файла превышает 10 МБ (10485760 байт).', 413)

    sniffed = _sniff_generation_mime(raw_bytes)
    if sniffed is None:
        raise support_core.SupportError(
            'UNSUPPORTED_MEDIA_TYPE',
            'Неподдерживаемый формат файла. Разрешены JPEG, PNG, WebP, WAV, MP3, OGG, MP4, WebM.',
            415,
        )

    claimed = (claimed_mime or '').split(';', 1)[0].strip().lower()
    claimed = _GENERATION_MIME_ALIASES.get(claimed, claimed)
    if claimed and claimed != 'application/octet-stream' and claimed != sniffed:
        raise support_core.SupportError(
            'UNSUPPORTED_MEDIA_TYPE',
            'Заявленный MIME-тип не соответствует фактическому содержимому файла.',
            415,
        )

    if isinstance(filename, str) and filename.strip():
        base_name = os.path.basename(filename.replace('\\', '/')).strip()
        _, raw_ext = os.path.splitext(base_name)
        ext_lower = raw_ext.lower()
        if ext_lower and ext_lower not in _GENERATION_ALLOWED_EXTS[sniffed]:
            raise support_core.SupportError(
                'UNSUPPORTED_MEDIA_TYPE',
                'Расширение файла не соответствует фактическому формату.',
                415,
            )

    width = None
    height = None
    if sniffed in _GENERATION_PIL_FORMAT:
        from PIL import Image
        old_max = Image.MAX_IMAGE_PIXELS
        Image.MAX_IMAGE_PIXELS = _MAX_GENERATION_IMAGE_PIXELS + 1
        try:
            with Image.open(io.BytesIO(raw_bytes)) as img:
                if img.format != _GENERATION_PIL_FORMAT[sniffed]:
                    raise support_core.SupportError(
                        'UNSUPPORTED_MEDIA_TYPE',
                        'Формат изображения не соответствует содержимому файла.',
                        415,
                    )
                w, h = img.size
                if w <= 0 or h <= 0 or (w * h) > _MAX_GENERATION_IMAGE_PIXELS:
                    raise support_core.SupportError(
                        'VALIDATION_ERROR',
                        'Разрешение изображения превышает допустимый лимит.',
                        422,
                    )
                img.verify()
                width, height = int(w), int(h)
        except support_core.SupportError:
            raise
        except Image.DecompressionBombError:
            raise support_core.SupportError(
                'VALIDATION_ERROR',
                'Разрешение изображения превышает допустимый лимит.',
                422,
            ) from None
        except Exception:
            raise support_core.SupportError(
                'UNSUPPORTED_MEDIA_TYPE',
                'Не удалось проверить изображение.',
                415,
            ) from None
        finally:
            Image.MAX_IMAGE_PIXELS = old_max

    upload_id = uuid4()
    ext = _GENERATION_MIME_TO_EXT[sniffed]
    storage_key = f'generation/{owner_id}/{upload_id}.{ext}'
    safe_name = _sanitize_generation_filename(filename, sniffed, upload_id)
    digest = hashlib.sha256(raw_bytes).hexdigest()
    row = await conn.fetchrow(
        """INSERT INTO owned_uploads(
               id, owner_id, purpose, storage_key, mime, size, sha256,
               width, height, filename, payload, state, expires_at)
           VALUES($1, $2, 'generation', $3, $4, $5, $6, $7, $8, $9, $10, 'staged', now() + interval '1 hour')
           RETURNING id, owner_id, purpose, storage_key, mime, size, sha256,
                     width, height, filename, state, created_at, expires_at""",
        upload_id, owner_id, storage_key, sniffed, len(raw_bytes), digest,
        width, height, safe_name, raw_bytes,
    )
    return {
        'id': str(row['id']),
        'upload_id': str(row['id']),
        'media_ref': f"owned_upload:{row['id']}",
        'owner_id': str(row['owner_id']),
        'purpose': row['purpose'],
        'storage_key': row['storage_key'],
        'mime': row['mime'],
        'mime_type': row['mime'],
        'size': int(row['size']),
        'byte_size': int(row['size']),
        'width': int(row['width']) if row['width'] is not None else None,
        'height': int(row['height']) if row['height'] is not None else None,
        'sha256': row['sha256'],
        'filename': row['filename'],
        'state': row['state'],
        'created_at': row['created_at'].isoformat(),
        'expires_at': row['expires_at'].isoformat(),
    }


def _core():
    from elevenbot import r122_support as support_core
    return support_core


def _is_r1(request):
    return request.headers.get('X-Contract-Version', '').strip().lower() == 'r1'


def _parse_uuid(value, *, code='VALIDATION_ERROR', status=422, message='Некорректный UUID.'):
    if isinstance(value, UUID):
        return value
    if not isinstance(value, str):
        raise _core().SupportError(code, message, status)
    try:
        parsed = UUID(value.strip())
    except (ValueError, TypeError, AttributeError):
        raise _core().SupportError(code, message, status) from None
    return parsed


def _parse_int(value, *, name='value', minimum=None, maximum=None):
    if type(value) is not int:
        raise _core().SupportError('VALIDATION_ERROR', f'Поле {name} должно быть целым числом.', 422)
    if minimum is not None and value < minimum:
        raise _core().SupportError('VALIDATION_ERROR', f'Поле {name} меньше допустимого минимума ({minimum}).', 422)
    if maximum is not None and value > maximum:
        raise _core().SupportError('VALIDATION_ERROR', f'Поле {name} превышает допустимый максимум ({maximum}).', 422)
    return value


def _parse_revision(value):
    if type(value) is int and 0 <= value < 2**63:
        return value
    if isinstance(value, str) and re.fullmatch(r'(0|[1-9][0-9]{0,17})', value.strip()):
        parsed = int(value.strip())
        if parsed < 2**63:
            return parsed
    raise _core().SupportError('VALIDATION_ERROR', 'Некорректная ревизия.', 422)


def _parse_paging(request, *, default_limit=20, max_limit=50):
    raw_limit = request.query.get('limit')
    if raw_limit is None:
        limit = default_limit
    else:
        try:
            limit = int(raw_limit)
        except ValueError:
            raise _core().SupportError('VALIDATION_ERROR', 'Некорректный параметр limit.', 422) from None
        if not 1 <= limit <= max_limit:
            raise _core().SupportError('VALIDATION_ERROR', f'Параметр limit должен быть от 1 до {max_limit}.', 422)

    raw_cursor = request.query.get('cursor')
    raw_offset = request.query.get('offset')
    if raw_cursor is not None and raw_offset is not None:
        raise _core().SupportError('VALIDATION_ERROR', 'Укажите либо cursor, либо offset.', 422)
    offset_token = raw_cursor if raw_cursor is not None else raw_offset
    if offset_token is None or offset_token == '':
        offset = 0
    else:
        if not re.fullmatch(r'(0|[1-9][0-9]{0,6})', offset_token):
            raise _core().SupportError('VALIDATION_ERROR', 'Некорректный cursor.', 422)
        offset = int(offset_token)
        if offset > 5000:
            raise _core().SupportError('VALIDATION_ERROR', 'Смещение cursor превышает допустимый предел.', 422)
    return limit, offset


def _parse_attachment_ids(raw):
    if raw is None:
        return ()
    if not isinstance(raw, list):
        raise _core().SupportError('VALIDATION_ERROR', 'Поле attachment_ids должно быть списком UUID.', 422)
    if len(raw) > 3:
        raise _core().SupportError('VALIDATION_ERROR', 'Допускается не более 3 вложений на сообщение.', 422)
    seen = set()
    parsed = []
    for item in raw:
        uid_val = _parse_uuid(item, message='Некорректный идентификатор вложения.')
        if uid_val in seen:
            raise _core().SupportError('VALIDATION_ERROR', 'Обнаружены дублирующиеся идентификаторы вложений.', 422)
        seen.add(uid_val)
        parsed.append(uid_val)
    return tuple(parsed)


def _parse_reason(body, *, required=True, default=''):
    raw = body.get('reason')
    if raw is None:
        if required:
            raise _core().SupportError('VALIDATION_ERROR', 'Необходимо указать причину (reason).', 422)
        return default
    if not isinstance(raw, str):
        raise _core().SupportError('VALIDATION_ERROR', 'Поле reason должно быть строкой.', 422)
    cleaned = raw.strip()
    if required and not cleaned:
        raise _core().SupportError('VALIDATION_ERROR', 'Необходимо указать непустую причину (reason).', 422)
    if len(cleaned) > 500:
        raise _core().SupportError('VALIDATION_ERROR', 'Причина не должна превышать 500 символов.', 422)
    return cleaned


def _extract_text(body):
    has_body = 'body' in body and body['body'] is not None
    has_text = 'text' in body and body['text'] is not None
    if has_body and has_text and body['body'] != body['text']:
        raise _core().SupportError('VALIDATION_ERROR', 'Поля body и text не совпадают.', 422)
    raw = body.get('body') if has_body else body.get('text', '')
    if raw is None:
        return ''
    if not isinstance(raw, str):
        raise _core().SupportError('VALIDATION_ERROR', 'Текст сообщения должен быть строкой.', 422)
    return raw


def _legacy_ticket_shape(ticket):
    status = ticket.get('status', 'open')
    if status == 'open' and ticket.get('answered'):
        legacy_status = 'answered'
    else:
        legacy_status = status
    out = dict(ticket)
    out['status'] = legacy_status
    return out


def _with_page_cursor(result, limit, offset):
    if not isinstance(result, dict):
        return result
    out = dict(result)
    if 'next_cursor' not in out:
        has_more = bool(out.get('has_more'))
        out['next_cursor'] = str(offset + limit) if has_more else None
    if 'items' not in out and 'tickets' in out:
        out['items'] = out['tickets']
    return out


def register_r122_support(app, pool, cfg, account, view=None):
    def rid_for(request):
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

    def error_response(rid, code, message, status, *, extra=None, headers=None):
        err_obj = {'code': code, 'message': message, 'retryable': status in (429, 503)}
        if extra:
            err_obj.update(extra)
        hdrs = {'X-Request-ID': rid}
        if headers:
            hdrs.update(headers)
        return web.json_response(
            {'error': err_obj, 'request_id': rid},
            status=status,
            headers=hdrs,
        )

    def ok_response(rid, data, status=200):
        return web.json_response(
            {'data': data, 'request_id': rid},
            status=status,
            headers={'X-Request-ID': rid},
            dumps=lambda item: json.dumps(item, default=str),
        )

    def legacy_json(data, status=200):
        return web.json_response(
            data,
            status=status,
            dumps=lambda item: json.dumps(item, default=str),
        )

    async def read_body(request, allowed, required=None, *, allow_empty=False):
        from .web import session_json
        if allow_empty:
            raw = await request.read()
            if not raw or not raw.strip():
                return {}
            try:
                data = session_json(raw.decode('utf-8'))
            except Exception:
                raise _core().SupportError('VALIDATION_ERROR', 'Некорректное тело JSON.', 422) from None
        else:
            try:
                data = await request.json(loads=session_json)
            except Exception:
                raise _core().SupportError('VALIDATION_ERROR', 'Некорректное тело JSON.', 422) from None
        if not isinstance(data, dict):
            raise _core().SupportError('VALIDATION_ERROR', 'Ожидался JSON-объект.', 422)
        if set(data) - set(allowed):
            raise _core().SupportError('VALIDATION_ERROR', 'Переданы недопустимые поля.', 422)
        req = set(required if required is not None else set())
        if not req <= data.keys():
            raise _core().SupportError('VALIDATION_ERROR', 'Отсутствуют обязательные поля.', 422)
        return data

    def idempotency_key(request, *, required=False):
        raw = request.headers.get('Idempotency-Key')
        if raw is None:
            if not required:
                return None
            raise _core().SupportError('VALIDATION_ERROR', 'Заголовок Idempotency-Key обязателен.', 422)
        return _parse_uuid(raw, message='Некорректный заголовок Idempotency-Key.')

    async def require_support_admin(conn, actor, *, lock=False):
        from elevenbot.admin_authority import current_capabilities, has_capability
        if lock:
            await conn.execute('SELECT r1_lock_authority()')
        caps = await current_capabilities(conn, actor)
        if not has_capability(caps, 'support.operate'):
            raise _core().SupportError('FORBIDDEN', 'Требуются права администратора поддержки.', 403)
        return caps

    def wrap_error(rid, exc):
        support_core = _core()
        if isinstance(exc, support_core.SupportError):
            extra = {}
            hdrs = {}
            retry_after = getattr(exc, 'retry_after_seconds', None)
            if retry_after is None and isinstance(getattr(exc, 'details', None), dict):
                retry_after = exc.details.get('retry_after_seconds')
            if retry_after is not None:
                extra['retry_after_seconds'] = int(retry_after)
                if exc.status == 429:
                    hdrs['Retry-After'] = str(max(1, int(retry_after)))
            current_rev = getattr(exc, 'current_revision', None)
            if current_rev is not None:
                extra['current_revision'] = current_rev
            field_errors = getattr(exc, 'field_errors', None)
            if field_errors is not None:
                extra['field_errors'] = field_errors
            details = getattr(exc, 'details', None)
            if isinstance(details, dict):
                for key in ('retry_after_seconds', 'next_allowed_at', 'scope', 'current_revision', 'status'):
                    if key in details and key not in extra:
                        extra[key] = details[key]
            return error_response(rid, exc.code, exc.message, exc.status, extra=extra or None, headers=hdrs or None)
        if isinstance(exc, Rejected):
            return error_response(rid, 'VALIDATION_ERROR', str(exc), 422)
        if isinstance(exc, web.HTTPException):
            raw_text = exc.text or ''
            code = (
                raw_text
                if raw_text and re.fullmatch(r'[A-Z][A-Z0-9_]*', raw_text)
                else _STATUS_CODES.get(exc.status, 'INTERNAL_ERROR')
            )
            return error_response(rid, code, raw_text or code, exc.status)
        if isinstance(exc, (asyncpg.PostgresError, OSError, TimeoutError)):
            return error_response(rid, 'SERVICE_UNAVAILABLE', 'Сервис временно недоступен.', 503)
        return error_response(rid, 'VALIDATION_ERROR', 'Некорректные входные данные.', 422)

    async def notify_user_operator_reply(ticket_owner_id, ticket_id, reply_text):
        """Best-effort post-commit notification; returns True on delivery/no-chat, False on error."""
        bot = getattr(view, 'bot', None) if view is not None else None
        if bot is None:
            return True
        try:
            chat_id = await pool.fetchval(
                "SELECT external_id FROM identities WHERE platform='telegram' AND user_id=$1",
                ticket_owner_id,
            )
            if chat_id and chat_id > 0:
                short_ref = str(ticket_id)[:8]
                snippet = reply_text[:500] + ('…' if len(reply_text) > 500 else '')
                await bot.send_message(
                    chat_id,
                    f'Ответ оператора по обращению {short_ref}:\n{snippet}',
                )
            return True
        except Exception:
            # Durable operator reply is already committed; notification delivery errors are isolated.
            return False

    # ------------------------------------------------------------------
    # USER SUPPORT ROUTES (API99, API100, API101, API102)
    # ------------------------------------------------------------------

    async def user_list_tickets(request):
        rid = rid_for(request)
        r1 = _is_r1(request)
        support_core = _core()
        try:
            bearer(request)
            if not r1 and 'ticket_id' in request.query:
                try:
                    tid = UUID(request.query['ticket_id'])
                except ValueError:
                    raise web.HTTPBadRequest() from None
                async with pool.acquire() as conn, conn.transaction(isolation='repeatable_read'):
                    await conn.execute("SET LOCAL statement_timeout='5s'")
                    user = await account(request, conn)
                    ticket = await support_core.get_user_ticket(conn, user, tid)
                return legacy_json(_legacy_ticket_shape(ticket), status=200)

            allowed_q = {'cursor', 'limit', 'offset'}
            if set(request.query) - allowed_q or any(len(request.query.getall(k)) != 1 for k in request.query):
                raise support_core.SupportError('VALIDATION_ERROR', 'Недопустимые параметры запроса.', 422)
            limit, offset = _parse_paging(request)
            async with pool.acquire() as conn, conn.transaction(isolation='repeatable_read'):
                await conn.execute("SET LOCAL statement_timeout='5s'")
                user = await account(request, conn)
                result = await support_core.list_user_tickets(conn, user, limit=limit, offset=offset)
                status_info = await support_core.get_user_support_status(conn, user) if r1 else None
            if not r1:
                tickets = [_legacy_ticket_shape(t) for t in result.get('items', result.get('tickets', []))]
                return legacy_json({'tickets': tickets, 'has_more': bool(result.get('has_more'))}, status=200)
            payload = _with_page_cursor(result, limit, offset)
            if status_info is not None and isinstance(payload, dict):
                payload['report_ban'] = status_info.get('report_ban')
                payload['cooldown'] = status_info.get('cooldown')
            return ok_response(rid, payload, status=200)
        except Exception as exc:
            if not r1 and isinstance(exc, support_core.SupportError):
                if exc.status == 404:
                    raise web.HTTPNotFound() from None
                if exc.status == 403:
                    raise web.HTTPForbidden(text=exc.message) from None
                if exc.status == 400:
                    raise web.HTTPBadRequest(text=exc.message) from None
            return wrap_error(rid, exc)

    async def user_create_ticket(request):
        rid = rid_for(request)
        r1 = _is_r1(request)
        support_core = _core()
        try:
            bearer(request)
            if request.query:
                raise support_core.SupportError('VALIDATION_ERROR', 'Параметры строки запроса не поддерживаются.', 422)
            if not r1:
                try:
                    body = await request.json()
                    if not isinstance(body, dict) or body.get('attachment') is not None:
                        raise ValueError()
                    req_id = UUID(body['request_id'])
                    text = body['text']
                    if not isinstance(text, str):
                        raise ValueError()
                    attachment_ids = _parse_attachment_ids(body.get('attachment_ids'))
                except (KeyError, TypeError, ValueError, support_core.SupportError):
                    raise web.HTTPBadRequest() from None
                async with pool.acquire() as conn, conn.transaction():
                    await conn.execute("SET LOCAL statement_timeout='5s'")
                    user = await account(request, conn)
                    ticket = await support_core.create_support_ticket(
                        conn, user, request_id=req_id, text=text, attachment_ids=attachment_ids,
                    )
                return legacy_json(ticket, status=200)

            op = idempotency_key(request, required=False)
            body = await read_body(request, {'body', 'text', 'attachment_ids', 'request_id'}, set())
            req_id_raw = body.get('request_id')
            if req_id_raw is not None:
                req_id = _parse_uuid(req_id_raw, message='Некорректный request_id.')
            elif op is not None:
                req_id = op
            else:
                req_id = uuid4()
            text = _extract_text(body)
            attachment_ids = _parse_attachment_ids(body.get('attachment_ids'))
            async with pool.acquire() as conn, conn.transaction():
                await conn.execute("SET LOCAL statement_timeout='5s'")
                user = await account(request, conn)
                ticket = await support_core.create_support_ticket(
                    conn, user, request_id=req_id, text=text, attachment_ids=attachment_ids,
                )
            return ok_response(rid, ticket, status=201)
        except Exception as exc:
            if not r1 and isinstance(exc, support_core.SupportError):
                if exc.status == 429:
                    return wrap_error(rid, exc)
                if exc.status == 403:
                    raise web.HTTPForbidden(text=exc.message) from None
                raise web.HTTPBadRequest(text=exc.message) from None
            return wrap_error(rid, exc)

    async def user_get_ticket(request):
        rid = rid_for(request)
        support_core = _core()
        try:
            bearer(request)
            allowed_q = {'cursor', 'limit', 'offset'}
            if set(request.query) - allowed_q or any(len(request.query.getall(k)) != 1 for k in request.query):
                raise support_core.SupportError('VALIDATION_ERROR', 'Недопустимые параметры запроса.', 422)
            ticket_id = _parse_uuid(request.match_info['id'], message='Некорректный идентификатор обращения.')
            limit, offset = _parse_paging(request)
            async with pool.acquire() as conn, conn.transaction(isolation='repeatable_read'):
                await conn.execute("SET LOCAL statement_timeout='5s'")
                user = await account(request, conn)
                ticket = await support_core.get_user_ticket(conn, user, ticket_id, limit=limit, offset=offset)
            return ok_response(rid, _with_page_cursor(ticket, limit, offset), status=200)
        except Exception as exc:
            return wrap_error(rid, exc)

    async def user_append_message(request):
        rid = rid_for(request)
        support_core = _core()
        try:
            bearer(request)
            if request.query:
                raise support_core.SupportError('VALIDATION_ERROR', 'Параметры строки запроса не поддерживаются.', 422)
            ticket_id = _parse_uuid(request.match_info['id'], message='Некорректный идентификатор обращения.')
            op = idempotency_key(request, required=False)
            body = await read_body(request, {'body', 'text', 'attachment_ids', 'request_id'}, set())
            req_id_raw = body.get('request_id')
            if req_id_raw is not None:
                req_id = _parse_uuid(req_id_raw, message='Некорректный request_id.')
            elif op is not None:
                req_id = op
            else:
                req_id = uuid4()
            text = _extract_text(body)
            attachment_ids = _parse_attachment_ids(body.get('attachment_ids'))
            async with pool.acquire() as conn, conn.transaction():
                await conn.execute("SET LOCAL statement_timeout='5s'")
                user = await account(request, conn)
                message = await support_core.append_support_message(
                    conn, user, ticket_id, request_id=req_id, text=text, attachment_ids=attachment_ids,
                )
            return ok_response(rid, message, status=201)
        except Exception as exc:
            return wrap_error(rid, exc)

    # ------------------------------------------------------------------
    # ATTACHMENTS & UPLOADS (API117, API118)
    # ------------------------------------------------------------------

    async def upload_media(request):
        rid = rid_for(request)
        support_core = _core()
        try:
            bearer(request)
            ctype = request.headers.get('Content-Type', '')
            if not ctype.lower().startswith('multipart/form-data'):
                raise support_core.SupportError(
                    'UNSUPPORTED_MEDIA_TYPE',
                    'Ожидается multipart/form-data.',
                    415,
                )
            reader = await request.multipart()
            purpose = request.query.get('purpose')
            filename = ''
            claimed_mime = ''
            file_bytes = None
            total_read = 0

            while True:
                part = await reader.next()
                if part is None:
                    break
                name = part.name or ''
                if name == 'purpose':
                    raw_p = await part.read(decode=True)
                    total_read += len(raw_p)
                    if total_read > _MAX_GENERATION_ENVELOPE_BYTES:
                        raise support_core.SupportError('PAYLOAD_TOO_LARGE', 'Размер запроса превышает допустимый предел.', 413)
                    purpose = raw_p.decode('utf-8', errors='strict').strip()
                elif name == 'file':
                    if file_bytes is not None:
                        raise support_core.SupportError('VALIDATION_ERROR', 'Допускается загрузка одного файла за запрос.', 422)
                    filename = part.filename or ''
                    claimed_mime = part.headers.get('Content-Type', '')
                    max_file = _MAX_SINGLE_ATTACHMENT_BYTES if purpose == 'support' else _MAX_GENERATION_UPLOAD_BYTES
                    max_env = _MAX_MULTIPART_ENVELOPE_BYTES if purpose == 'support' else _MAX_GENERATION_ENVELOPE_BYTES
                    buf = bytearray()
                    while True:
                        chunk = await part.read_chunk(65536)
                        if not chunk:
                            break
                        total_read += len(chunk)
                        if len(buf) + len(chunk) > max_file or total_read > max_env:
                            limit_msg = (
                                'Размер файла превышает 5 МБ (5242880 байт).'
                                if purpose == 'support'
                                else 'Размер файла превышает 10 МБ (10485760 байт).'
                            )
                            raise support_core.SupportError(
                                'PAYLOAD_TOO_LARGE',
                                limit_msg,
                                413,
                            )
                        buf.extend(chunk)
                    file_bytes = bytes(buf)
                else:
                    raise support_core.SupportError('VALIDATION_ERROR', 'Недопустимое поле формы.', 422)

            if purpose not in _ALLOWED_PURPOSES:
                raise support_core.SupportError(
                    'VALIDATION_ERROR',
                    'Укажите допустимое назначение purpose (support, generation или campaign).',
                    422,
                )
            if file_bytes is None or not file_bytes:
                raise support_core.SupportError('VALIDATION_ERROR', 'Файл не передан или пуст.', 422)
            if purpose == 'support' and len(file_bytes) > _MAX_SINGLE_ATTACHMENT_BYTES:
                raise support_core.SupportError(
                    'PAYLOAD_TOO_LARGE',
                    'Размер файла превышает 5 МБ (5242880 байт).',
                    413,
                )

            async with pool.acquire() as conn, conn.transaction():
                await conn.execute("SET LOCAL statement_timeout='5s'")
                user = await account(request, conn)
                if purpose == 'campaign':
                    await require_support_admin(conn, user, lock=False)
                if purpose == 'generation':
                    uploaded = await _upload_generation_media(
                        conn,
                        user,
                        raw_bytes=file_bytes,
                        filename=filename,
                        claimed_mime=claimed_mime,
                    )
                elif purpose == 'support':
                    uploaded = await support_core.upload_support_attachment(
                        conn,
                        user,
                        raw_bytes=file_bytes,
                        filename=filename,
                        claimed_mime=claimed_mime,
                    )
                else:
                    raise support_core.SupportError(
                        'VALIDATION_ERROR',
                        f'Назначение {purpose} не поддерживается этим обработчиком загрузки.',
                        422,
                    )
            return ok_response(rid, uploaded, status=201)
        except Exception as exc:
            return wrap_error(rid, exc)

    async def download_attachment(request):
        rid = rid_for(request)
        support_core = _core()
        try:
            bearer(request)
            if request.query:
                raise support_core.SupportError('VALIDATION_ERROR', 'Параметры строки запроса не поддерживаются.', 422)
            attachment_id = _parse_uuid(request.match_info['id'], code='NOT_FOUND', status=404, message='Вложение не найдено.')
            from elevenbot.admin_authority import current_capabilities, has_capability
            async with pool.acquire() as conn, conn.transaction(isolation='repeatable_read'):
                await conn.execute("SET LOCAL statement_timeout='5s'")
                user = await account(request, conn)
                is_admin = (
                    request.get('session_scope') == 'admin'
                    and has_capability(await current_capabilities(conn, user), 'support.operate')
                )
                item = await support_core.download_support_attachment(
                    conn, actor_id=user, is_admin=is_admin, attachment_id=attachment_id,
                )
            mime = item['mime_type'] if 'mime_type' in item else item['mime']
            if mime not in _SAFE_IMAGE_MIMES:
                raise support_core.SupportError('UNSUPPORTED_MEDIA_TYPE', 'Недопустимый тип вложения.', 415)
            payload = item['payload'] if 'payload' in item else item['bytes']
            ext = _MIME_TO_EXT.get(mime, 'bin')
            safe_name = f'support-{attachment_id}.{ext}'
            return web.Response(
                body=bytes(payload),
                status=200,
                headers={
                    'Content-Type': mime,
                    'X-Content-Type-Options': 'nosniff',
                    'Content-Disposition': f'attachment; filename="{safe_name}"',
                    'Cache-Control': 'no-store',
                    'X-Request-ID': rid,
                },
            )
        except Exception as exc:
            return wrap_error(rid, exc)

    # ------------------------------------------------------------------
    # ADMIN SUPPORT INBOX, DETAIL, REPLY, STATUS (API103, API104, API132, API133)
    # ------------------------------------------------------------------

    async def admin_list_support(request):
        rid = rid_for(request)
        r1 = _is_r1(request)
        support_core = _core()
        try:
            bearer(request)
            if not r1 and 'ticket_id' in request.query:
                try:
                    tid = UUID(request.query['ticket_id'])
                except ValueError:
                    raise web.HTTPBadRequest() from None
                async with pool.acquire() as conn, conn.transaction(isolation='repeatable_read'):
                    await conn.execute("SET LOCAL statement_timeout='5s'")
                    actor = await account(request, conn)
                    await require_support_admin(conn, actor, lock=False)
                    ticket = await support_core.get_operator_ticket(conn, actor, tid)
                return legacy_json(_legacy_ticket_shape(ticket), status=200)

            allowed_q = {'cursor', 'limit', 'offset', 'status', 'query'}
            if set(request.query) - allowed_q or any(len(request.query.getall(k)) != 1 for k in request.query):
                raise support_core.SupportError('VALIDATION_ERROR', 'Недопустимые параметры запроса.', 422)
            status_filter = request.query.get('status')
            if status_filter is not None and status_filter not in ('open', 'closed', ''):
                raise support_core.SupportError('VALIDATION_ERROR', 'Допустимы только статусы open или closed.', 422)
            if status_filter == '':
                status_filter = None
            query_str = request.query.get('query')
            limit, offset = _parse_paging(request)
            async with pool.acquire() as conn, conn.transaction(isolation='repeatable_read'):
                await conn.execute("SET LOCAL statement_timeout='5s'")
                actor = await account(request, conn)
                await require_support_admin(conn, actor, lock=False)
                result = await support_core.list_operator_inbox(
                    conn, actor, status_filter=status_filter, query=query_str, limit=limit, offset=offset,
                )
            if not r1:
                tickets = [_legacy_ticket_shape(t) for t in result.get('items', result.get('tickets', []))]
                return legacy_json({'tickets': tickets, 'has_more': bool(result.get('has_more'))}, status=200)
            return ok_response(rid, _with_page_cursor(result, limit, offset), status=200)
        except Exception as exc:
            if not r1 and isinstance(exc, support_core.SupportError):
                if exc.status == 403:
                    raise web.HTTPForbidden() from None
                if exc.status == 404:
                    raise web.HTTPNotFound() from None
                raise web.HTTPBadRequest(text=exc.message) from None
            return wrap_error(rid, exc)

    async def admin_get_ticket(request):
        rid = rid_for(request)
        support_core = _core()
        try:
            bearer(request)
            allowed_q = {'cursor', 'limit', 'offset'}
            if set(request.query) - allowed_q or any(len(request.query.getall(k)) != 1 for k in request.query):
                raise support_core.SupportError('VALIDATION_ERROR', 'Недопустимые параметры запроса.', 422)
            ticket_id = _parse_uuid(request.match_info['id'], message='Некорректный идентификатор обращения.')
            limit, offset = _parse_paging(request)
            async with pool.acquire() as conn, conn.transaction(isolation='repeatable_read'):
                await conn.execute("SET LOCAL statement_timeout='5s'")
                actor = await account(request, conn)
                await require_support_admin(conn, actor, lock=False)
                ticket = await support_core.get_operator_ticket(conn, actor, ticket_id, limit=limit, offset=offset)
            return ok_response(rid, _with_page_cursor(ticket, limit, offset), status=200)
        except Exception as exc:
            return wrap_error(rid, exc)

    async def admin_reply_ticket(request):
        rid = rid_for(request)
        r1 = _is_r1(request)
        support_core = _core()
        try:
            bearer(request)
            if request.query:
                raise support_core.SupportError('VALIDATION_ERROR', 'Параметры строки запроса не поддерживаются.', 422)
            if not r1:
                try:
                    body = await request.json()
                    if not isinstance(body, dict) or body.get('attachment') is not None:
                        raise ValueError()
                    ticket_id = UUID(body['ticket_id'])
                    req_id = UUID(body['request_id'])
                    text = body['text'] if 'text' in body else body['body']
                    if not isinstance(text, str):
                        raise ValueError()
                except (KeyError, TypeError, ValueError):
                    raise web.HTTPBadRequest() from None
                async with pool.acquire() as conn, conn.transaction():
                    await conn.execute("SET LOCAL statement_timeout='5s'")
                    actor = await account(request, conn)
                    await require_support_admin(conn, actor, lock=True)
                    reply = await support_core.create_operator_reply(
                        conn, actor, ticket_id, request_id=req_id, text=text,
                    )
                    owner_id = reply.get('owner_id') if isinstance(reply, dict) else None
                    if owner_id is None:
                        owner_id = await conn.fetchval('SELECT owner_id FROM support_tickets WHERE id=$1', ticket_id)
                is_replay = bool(reply.get('replay', False)) if isinstance(reply, dict) else False
                if owner_id is not None and not is_replay:
                    await notify_user_operator_reply(UUID(str(owner_id)), ticket_id, reply['body'] if isinstance(reply, dict) else text)
                reply_id = reply['id'] if isinstance(reply, dict) else reply
                return legacy_json({'reply_id': str(reply_id)}, status=200)

            op = idempotency_key(request, required=False)
            body = await read_body(request, {'ticket_id', 'body', 'text', 'request_id'}, {'ticket_id'})
            ticket_id = _parse_uuid(body['ticket_id'], message='Некорректный ticket_id.')
            req_id_raw = body.get('request_id')
            if req_id_raw is not None:
                req_id = _parse_uuid(req_id_raw, message='Некорректный request_id.')
            elif op is not None:
                req_id = op
            else:
                req_id = uuid4()
            text = _extract_text(body)
            async with pool.acquire() as conn, conn.transaction():
                await conn.execute("SET LOCAL statement_timeout='5s'")
                actor = await account(request, conn)
                await require_support_admin(conn, actor, lock=True)
                reply = await support_core.create_operator_reply(
                    conn, actor, ticket_id, request_id=req_id, text=text,
                )
                owner_id = reply.get('owner_id') if isinstance(reply, dict) else None
                if owner_id is None:
                    owner_id = await conn.fetchval('SELECT owner_id FROM support_tickets WHERE id=$1', ticket_id)
            is_replay = bool(reply.get('replay', False)) if isinstance(reply, dict) else False
            if isinstance(reply, dict):
                reply = dict(reply)
                if owner_id is not None and not is_replay:
                    reply['delivery_ok'] = await notify_user_operator_reply(UUID(str(owner_id)), ticket_id, reply['body'])
                else:
                    reply['delivery_ok'] = None
            return ok_response(rid, reply, status=201)
        except Exception as exc:
            if not r1 and isinstance(exc, support_core.SupportError):
                if exc.status == 403:
                    raise web.HTTPForbidden() from None
                if exc.status == 404:
                    raise web.HTTPNotFound() from None
                if exc.status == 409:
                    return wrap_error(rid, exc)
                raise web.HTTPBadRequest(text=exc.message) from None
            return wrap_error(rid, exc)

    async def admin_set_ticket_status(request):
        rid = rid_for(request)
        support_core = _core()
        try:
            bearer(request)
            if request.query:
                raise support_core.SupportError('VALIDATION_ERROR', 'Параметры строки запроса не поддерживаются.', 422)
            ticket_id = _parse_uuid(request.match_info['id'], message='Некорректный идентификатор обращения.')
            op = idempotency_key(request, required=False)
            body = await read_body(
                request,
                {'status', 'expected_revision', 'reason'},
                {'status', 'expected_revision', 'reason'},
            )
            target_status = body['status']
            if target_status not in ('open', 'closed'):
                raise support_core.SupportError('VALIDATION_ERROR', 'Допустимы только статусы open или closed.', 422)
            expected_rev = _parse_revision(body['expected_revision'])
            reason = _parse_reason(body, required=True)
            async with pool.acquire() as conn, conn.transaction():
                await conn.execute("SET LOCAL statement_timeout='5s'")
                actor = await account(request, conn)
                await require_support_admin(conn, actor, lock=True)
                ticket = await support_core.set_ticket_status(
                    conn,
                    actor,
                    ticket_id,
                    target_status=target_status,
                    expected_revision=expected_rev,
                    reason=reason,
                    operation_id=op,
                )
            return ok_response(rid, ticket, status=200)
        except Exception as exc:
            return wrap_error(rid, exc)

    # ------------------------------------------------------------------
    # ADMIN REPORT POLICY & REPORT BANS (API107, API108, API109, API110, API119)
    # ------------------------------------------------------------------

    async def admin_get_report_policy(request):
        rid = rid_for(request)
        support_core = _core()
        try:
            bearer(request)
            if request.query:
                raise support_core.SupportError('VALIDATION_ERROR', 'Параметры строки запроса не поддерживаются.', 422)
            async with pool.acquire() as conn, conn.transaction(isolation='repeatable_read'):
                await conn.execute("SET LOCAL statement_timeout='5s'")
                actor = await account(request, conn)
                await require_support_admin(conn, actor, lock=False)
                policy = await support_core.get_report_policy(conn)
            return ok_response(rid, policy, status=200)
        except Exception as exc:
            return wrap_error(rid, exc)

    async def admin_update_report_policy(request):
        rid = rid_for(request)
        support_core = _core()
        try:
            bearer(request)
            if request.query:
                raise support_core.SupportError('VALIDATION_ERROR', 'Параметры строки запроса не поддерживаются.', 422)
            op = idempotency_key(request, required=False)
            body = await read_body(
                request,
                {'cooldown_minutes', 'expected_revision', 'reason'},
                {'cooldown_minutes', 'expected_revision'},
            )
            minutes = _parse_int(body['cooldown_minutes'], name='cooldown_minutes', minimum=0, maximum=1440)
            expected_rev = _parse_revision(body['expected_revision'])
            reason = _parse_reason(body, required=False, default='Admin cooldown policy update')
            async with pool.acquire() as conn, conn.transaction():
                await conn.execute("SET LOCAL statement_timeout='5s'")
                actor = await account(request, conn)
                await require_support_admin(conn, actor, lock=True)
                policy = await support_core.update_report_policy(
                    conn,
                    actor,
                    minutes,
                    expected_rev,
                    operation_id=op,
                    reason=reason,
                )
            return ok_response(rid, policy, status=200)
        except Exception as exc:
            return wrap_error(rid, exc)

    async def admin_list_report_bans(request):
        rid = rid_for(request)
        support_core = _core()
        try:
            bearer(request)
            allowed_q = {'cursor', 'limit', 'offset', 'search', 'query', 'active_only', 'telegram_id', 'username'}
            if set(request.query) - allowed_q or any(len(request.query.getall(k)) != 1 for k in request.query):
                raise support_core.SupportError('VALIDATION_ERROR', 'Недопустимые параметры запроса.', 422)
            limit, offset = _parse_paging(request)
            raw_active = request.query.get('active_only', 'true').strip().lower()
            if raw_active not in ('true', 'false', '1', '0'):
                raise support_core.SupportError('VALIDATION_ERROR', 'Некорректное значение active_only.', 422)
            active_only = raw_active in ('true', '1')
            query_str = request.query.get('search') or request.query.get('query') or request.query.get('telegram_id') or request.query.get('username')
            async with pool.acquire() as conn, conn.transaction(isolation='repeatable_read'):
                await conn.execute("SET LOCAL statement_timeout='5s'")
                actor = await account(request, conn)
                await require_support_admin(conn, actor, lock=False)
                result = await support_core.list_report_bans(
                    conn,
                    actor,
                    query=query_str,
                    active_only=active_only,
                    limit=limit,
                    offset=offset,
                )
                # If an explicit search lookup was provided and not yet in the bans list, include safe target lookup.
                if query_str and isinstance(result, dict) and 'lookup' not in result:
                    lookup_kwargs = {}
                    cleaned_q = query_str.strip()
                    if re.fullmatch(r'[0-9]{1,18}', cleaned_q):
                        lookup_kwargs['telegram_id'] = int(cleaned_q)
                    else:
                        try:
                            lookup_kwargs['target_user_id'] = UUID(cleaned_q)
                        except ValueError:
                            lookup_kwargs['username'] = cleaned_q
                    try:
                        found = await support_core.lookup_target_user(conn, actor, **lookup_kwargs)
                        result = dict(result)
                        result['lookup'] = found
                    except support_core.SupportError as lookup_err:
                        if lookup_err.status != 404:
                            raise
                        result = dict(result)
                        result['lookup'] = None
            return ok_response(rid, _with_page_cursor(result, limit, offset), status=200)
        except Exception as exc:
            return wrap_error(rid, exc)

    async def admin_ban_user_reports(request):
        rid = rid_for(request)
        support_core = _core()
        try:
            bearer(request)
            if request.query:
                raise support_core.SupportError('VALIDATION_ERROR', 'Параметры строки запроса не поддерживаются.', 422)
            target_id = _parse_uuid(request.match_info['id'], message='Некорректный идентификатор пользователя.')
            op = idempotency_key(request, required=False)
            body = await read_body(request, {'expected_revision', 'reason'}, {'reason'})
            expected_rev = _parse_revision(body['expected_revision']) if body.get('expected_revision') is not None else None
            reason = _parse_reason(body, required=True)
            async with pool.acquire() as conn, conn.transaction():
                await conn.execute("SET LOCAL statement_timeout='5s'")
                actor = await account(request, conn)
                await require_support_admin(conn, actor, lock=True)
                result = await support_core.ban_user_reports(
                    conn,
                    actor,
                    target_id,
                    expected_revision=expected_rev,
                    reason=reason,
                    operation_id=op,
                )
            return ok_response(rid, result, status=200)
        except Exception as exc:
            return wrap_error(rid, exc)

    async def admin_unban_user_reports(request):
        rid = rid_for(request)
        support_core = _core()
        try:
            bearer(request)
            if request.query:
                raise support_core.SupportError('VALIDATION_ERROR', 'Параметры строки запроса не поддерживаются.', 422)
            target_id = _parse_uuid(request.match_info['id'], message='Некорректный идентификатор пользователя.')
            op = idempotency_key(request, required=False)
            body = await read_body(request, {'expected_revision', 'reason'}, {'reason'})
            expected_rev = _parse_revision(body['expected_revision']) if body.get('expected_revision') is not None else None
            reason = _parse_reason(body, required=True)
            async with pool.acquire() as conn, conn.transaction():
                await conn.execute("SET LOCAL statement_timeout='5s'")
                actor = await account(request, conn)
                await require_support_admin(conn, actor, lock=True)
                result = await support_core.unban_user_reports(
                    conn,
                    actor,
                    target_id,
                    expected_revision=expected_rev,
                    reason=reason,
                    operation_id=op,
                )
            return ok_response(rid, result, status=200)
        except Exception as exc:
            return wrap_error(rid, exc)

    # Register all 15 R1-22 routes (API99-104, API107-110, API117-119, API132-133)
    app.router.add_get('/api/v1/support', user_list_tickets)                              # API99
    app.router.add_post('/api/v1/support', user_create_ticket)                            # API100
    app.router.add_get('/api/v1/support/attachments/{id}', download_attachment)           # API118 (before {id}!)
    app.router.add_get('/api/v1/support/{id}', user_get_ticket)                           # API101
    app.router.add_post('/api/v1/support/{id}/messages', user_append_message)             # API102
    app.router.add_post('/api/v1/uploads', upload_media)                                  # API117

    app.router.add_get('/api/v1/admin/support', admin_list_support)                       # API103
    app.router.add_post('/api/v1/admin/support/reply', admin_reply_ticket)                # API104 (before {id}!)
    app.router.add_post('/api/v1/admin/support/{id}/status', admin_set_ticket_status)     # API132
    app.router.add_get('/api/v1/admin/support/{id}', admin_get_ticket)                    # API133

    app.router.add_get('/api/v1/admin/report-policy', admin_get_report_policy)            # API107
    app.router.add_put('/api/v1/admin/report-policy', admin_update_report_policy)         # API108
    app.router.add_get('/api/v1/admin/report-bans', admin_list_report_bans)               # API119
    app.router.add_post('/api/v1/admin/report-bans/{id}/ban', admin_ban_user_reports)     # API109
    app.router.add_post('/api/v1/admin/report-bans/{id}/unban', admin_unban_user_reports) # API110
