"""Telegram Support UI (TG65-TG71) backed by shared R1-22 support authority."""
from datetime import datetime, timezone
import io
from uuid import UUID, uuid4

from .core import Rejected

SUPPORT_UI_ROUTES = frozenset({
    'supmenu',
    'supnew',
    'supprev',
    'supsend',
    'supcancel',
    'suplist',
    'supopen',
    'supthread',
    'supreply',
    'supreplysend',
})

DRAFT_CONTEXT_KEY = 'r122_support_draft'
TICKET_PAGE_SIZE = 5
THREAD_PAGE_SIZE = 5
MAX_ATTACHMENTS = 3
MAX_ATTACHMENT_BYTES = 5 * 1024 * 1024

ATTACHMENT_INSTRUCTIONS = (
    'Можно прикрепить до 3 изображений (JPEG, PNG, WebP, до 5 МБ каждое).'
)
CLOSED_TICKET_TEXT = (
    'Обращение закрыто. Ответ возможен после повторного открытия администратором'
)


def _core():
    from . import r122_support as support_core
    return support_core


def format_remaining(seconds):
    total = max(1, int(seconds))
    mins, secs = divmod(total, 60)
    hours, mins = divmod(mins, 60)
    parts = []
    if hours:
        parts.append(f'{hours} ч')
    if mins:
        parts.append(f'{mins} мин')
    if secs or not parts:
        parts.append(f'{secs} сек')
    return ' '.join(parts)


def _public_ref(ticket_id):
    return f'#{str(ticket_id)[:8]}'


def _ticket_state_label(ticket):
    status = ticket.get('status', 'open')
    if status == 'closed':
        return 'Закрыто'
    if ticket.get('answered'):
        return 'Открыто · Есть ответ'
    return 'Открыто'


def _format_utc(value):
    if value is None:
        return '—'
    if isinstance(value, str):
        try:
            dt = datetime.fromisoformat(value.replace('Z', '+00:00'))
        except ValueError:
            return value
    elif isinstance(value, datetime):
        dt = value
    else:
        return str(value)
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=timezone.utc)
    dt = dt.astimezone(timezone.utc)
    return dt.strftime('%d.%m.%Y %H:%M')


def _clip(text, limit=300):
    raw = (text or '').strip()
    if len(raw) <= limit:
        return raw
    return raw[:limit - 1] + '…'


def _parse_uuid(raw):
    try:
        return UUID(str(raw).strip())
    except (ValueError, TypeError, AttributeError):
        raise Rejected('Недопустимый идентификатор обращения.') from None


def _parse_page(raw):
    try:
        page = int(raw or 0)
    except (ValueError, TypeError):
        raise Rejected('Недопустимая страница.') from None
    if not 0 <= page <= 1000:
        raise Rejected('Недопустимая страница.')
    return page


class TelegramSupportUI:
    """Implements TG65-TG71 over shared R1-22 core (cooldown, report-ban, attachments, open/closed)."""

    def __init__(self, app, keyboard):
        self.app = app
        self.keyboard = keyboard

    async def _screen(self, chat, text, rows, *, panel='support'):
        await self.app.catalogue_screen(chat, text, self.keyboard(rows), panel=panel)

    async def _clear_draft(self, user):
        await self.app.svc.conversation(user, 'home')

    async def _get_draft(self, user):
        ctx = await self.app.svc.aggregate_context(user) or {}
        draft = ctx.get(DRAFT_CONTEXT_KEY)
        return dict(draft) if isinstance(draft, dict) else None

    async def _save_draft(self, user, draft):
        await self.app.svc.aggregate_context(user, {DRAFT_CONTEXT_KEY: draft})

    async def _user_report_restrictions(self, conn, user):
        """Read current report-ban and cooldown state via shared R1-22 authority without consuming cooldown."""
        support_core = _core()
        info = await support_core.get_user_support_status(conn, user)
        rb = info.get('report_ban') or {}
        cd = info.get('cooldown') or {}
        banned = bool(rb.get('banned') or rb.get('active'))
        ban_reason = (rb.get('reason') or '').strip()
        remaining = int(cd.get('remaining_seconds') or cd.get('retry_after_seconds') or 0)
        return {
            'banned': banned,
            'ban_reason': ban_reason,
            'remaining_seconds': max(0, remaining),
            'cooldown_minutes': int(cd.get('cooldown_minutes') or 0),
        }

    # ------------------------------------------------------------------
    # TG65: Support Hub
    # ------------------------------------------------------------------

    async def show_menu(self, user, chat, *, notice=None):
        await self._clear_draft(user)
        lines = ['Тех. поддержка', 'Выберите действие.']
        async with self.app.pool.acquire() as conn:
            status = await self._user_report_restrictions(conn, user)
        if notice:
            lines.append('')
            lines.append(notice)
        elif status['banned']:
            reason = status['ban_reason'] or 'ограничение на создание новых обращений.'
            lines.append('')
            lines.append(f'Создание обращений ограничено. {reason}')
            lines.append('История обращений и ответы в уже открытых обращениях остаются доступны.')
        elif status['remaining_seconds'] > 0:
            lines.append('')
            lines.append(
                f"Новое обращение можно создать через {format_remaining(status['remaining_seconds'])}."
            )
            lines.append('Чтение и ответы в уже открытых обращениях доступны без ограничений.')

        rows = [
            [('Создать обращение', 'supnew')],
            [('Мои обращения', 'suplist:0')],
            [('Назад', 'home')],
        ]
        await self._screen(chat, '\n'.join(lines), rows)

    # ------------------------------------------------------------------
    # TG66: New Report Draft
    # ------------------------------------------------------------------

    async def open_new_draft(self, user, chat, *, preserve=True, notice=None):
        async with self.app.pool.acquire() as conn:
            status = await self._user_report_restrictions(conn, user)
        if status['banned']:
            await self._clear_draft(user)
            reason = status['ban_reason'] or 'ограничение на создание новых обращений.'
            text = (
                f'Создание обращений ограничено. {reason}\n'
                'История обращений и ответы в уже открытых обращениях остаются доступны.'
            )
            rows = [
                [('Мои обращения', 'suplist:0')],
                [('Назад', 'supmenu')],
            ]
            await self._screen(chat, text, rows)
            return

        if status['remaining_seconds'] > 0:
            await self._clear_draft(user)
            text = (
                f"Новое обращение можно создать через {format_remaining(status['remaining_seconds'])}.\n"
                'История обращений и ответы в уже открытых обращениях остаются доступны.'
            )
            rows = [
                [('Мои обращения', 'suplist:0')],
                [('Назад', 'supmenu')],
            ]
            await self._screen(chat, text, rows)
            return

        existing = await self._get_draft(user) if preserve else None
        if existing and existing.get('mode') == 'create':
            draft = existing
        else:
            draft = {
                'mode': 'create',
                'request_id': str(uuid4()),
                'text': '',
                'attachment_ids': [],
            }
        await self._save_draft(user, draft)
        await self._render_new_draft(chat, draft, notice=notice)

    async def _render_new_draft(self, chat, draft, *, notice=None):
        lines = [
            'Новое обращение',
            'Опишите проблему. Не отправляйте пароли, токены и платёжные реквизиты.',
            ATTACHMENT_INSTRUCTIONS,
        ]
        if draft.get('text'):
            lines.append('')
            lines.append(f"Текст черновика: {_clip(draft['text'], 300)}")
        att_count = len(draft.get('attachment_ids') or [])
        if att_count:
            lines.append(f'Прикреплено изображений: {att_count} из {MAX_ATTACHMENTS}.')
        if notice:
            lines.append('')
            lines.append(notice)
        rows = [
            [('Проверить обращение', 'supprev')],
            [('Отменить', 'supcancel')],
            [('Назад', 'supmenu')],
        ]
        await self._screen(chat, '\n'.join(lines), rows)

    # ------------------------------------------------------------------
    # TG67: Preview & Confirm Create
    # ------------------------------------------------------------------

    async def preview_new_draft(self, user, chat):
        draft = await self._get_draft(user)
        if not draft or draft.get('mode') != 'create':
            raise Rejected('Черновик обращения устарел. Откройте создание заново.')
        text_val = (draft.get('text') or '').strip()
        att_ids = draft.get('attachment_ids') or []
        if not text_val and not att_ids:
            await self._render_new_draft(
                chat,
                draft,
                notice='Введите текст обращения или прикрепите изображение перед проверкой.',
            )
            return
        preview_body = _clip(text_val, 800) if text_val else '(без текста — только вложения)'
        text = (
            'Проверьте обращение\n'
            f'{preview_body}\n'
            f'Вложения: {len(att_ids)}.'
        )
        rows = [
            [('Отправить обращение', 'supsend')],
            [('Изменить', 'supnew')],
            [('Отменить', 'supcancel')],
            [('Назад', 'supnew')],
        ]
        await self._screen(chat, text, rows)

    async def submit_new_draft(self, user, chat):
        support_core = _core()
        draft = await self._get_draft(user)
        if not draft or draft.get('mode') != 'create':
            raise Rejected('Черновик обращения устарел. Откройте создание заново.')
        req_id = _parse_uuid(draft.get('request_id'))
        text_val = (draft.get('text') or '').strip()
        att_ids = tuple(_parse_uuid(a) for a in (draft.get('attachment_ids') or []))
        try:
            async with self.app.pool.acquire() as conn, conn.transaction():
                ticket = await support_core.create_support_ticket(
                    conn,
                    user,
                    request_id=req_id,
                    text=text_val,
                    attachment_ids=att_ids,
                )
        except support_core.SupportError as err:
            if err.status == 429:
                retry_sec = getattr(err, 'retry_after_seconds', None)
                if retry_sec is None and isinstance(getattr(err, 'details', None), dict):
                    retry_sec = err.details.get('retry_after_seconds')
                rem = format_remaining(retry_sec or 60)
                await self._clear_draft(user)
                await self._screen(
                    chat,
                    f'Новое обращение можно создать через {rem}.\n'
                    'История обращений и ответы в уже открытых обращениях остаются доступны.',
                    [[('Мои обращения', 'suplist:0')], [('Назад', 'supmenu')]],
                )
                return
            if err.status == 403:
                await self._clear_draft(user)
                await self._screen(
                    chat,
                    f'Создание обращений ограничено. {err.message}\n'
                    'История обращений и ответы в уже открытых обращениях остаются доступны.',
                    [[('Мои обращения', 'suplist:0')], [('Назад', 'supmenu')]],
                )
                return
            raise Rejected(err.message) from None

        await self._clear_draft(user)
        await self.show_ticket(user, chat, _parse_uuid(ticket['id']), notice='Обращение отправлено.')

    # ------------------------------------------------------------------
    # TG68: User Ticket History
    # ------------------------------------------------------------------

    async def show_ticket_list(self, user, chat, page=0):
        await self._clear_draft(user)
        support_core = _core()
        offset = page * TICKET_PAGE_SIZE
        async with self.app.pool.acquire() as conn:
            result = await support_core.list_user_tickets(
                conn, user, limit=TICKET_PAGE_SIZE, offset=offset,
            )
        items = result.get('items', result.get('tickets', []))
        has_more = bool(result.get('has_more') or result.get('next_cursor'))
        lines = [f'Мои обращения\nСтраница {page + 1}.']
        if not items:
            lines.append('Обращений пока нет.')
        rows = []
        for item in items:
            tid = item['id']
            label = f"{_public_ref(tid)} · {_ticket_state_label(item)}"
            rows.append([(label, f'supopen:{tid}')])
        nav = []
        if page > 0:
            nav.append(('◀ Предыдущая', f'suplist:{page - 1}'))
        if has_more:
            nav.append(('Следующая ▶', f'suplist:{page + 1}'))
        if nav:
            rows.append(nav)
        rows.append([('Назад', 'supmenu')])
        await self._screen(chat, '\n'.join(lines), rows)

    # ------------------------------------------------------------------
    # TG69: Ticket Detail
    # ------------------------------------------------------------------

    async def show_ticket(self, user, chat, ticket_id, *, notice=None):
        await self._clear_draft(user)
        support_core = _core()
        try:
            async with self.app.pool.acquire() as conn:
                ticket = await support_core.get_user_ticket(conn, user, ticket_id, limit=50, offset=0)
        except support_core.SupportError as err:
            raise Rejected(err.message) from None

        messages = ticket.get('messages') or []
        first_owner = next((m for m in messages if m.get('author') == 'owner'), messages[0] if messages else None)
        last_op = next((m for m in reversed(messages) if m.get('author') == 'operator'), None)
        first_text = _clip(first_owner.get('body') if first_owner else '', 400) or '(вложения)'
        last_reply_text = _clip(last_op.get('body'), 400) if last_op else 'Ответов пока нет.'

        lines = [
            f"Обращение {_public_ref(ticket['id'])}",
            f"Статус: {_ticket_state_label(ticket)}.",
            f"Создано: {_format_utc(ticket.get('created_at'))} (UTC).",
            first_text,
            f'Последний ответ: {last_reply_text}',
        ]
        if ticket.get('status') == 'closed':
            lines.append('')
            lines.append(CLOSED_TICKET_TEXT)
        if notice:
            lines.append('')
            lines.append(notice)

        rows = [[('История переписки', f"supthread:{ticket['id']}:0")]]
        if ticket.get('status') == 'open':
            rows.append([('Ответить', f"supreply:{ticket['id']}")])
        rows.append([('Назад', 'suplist:0')])
        await self._screen(chat, '\n'.join(lines), rows)

    # ------------------------------------------------------------------
    # TG70: Ticket Thread
    # ------------------------------------------------------------------

    async def show_thread(self, user, chat, ticket_id, page=0):
        await self._clear_draft(user)
        support_core = _core()
        offset = page * THREAD_PAGE_SIZE
        try:
            async with self.app.pool.acquire() as conn:
                ticket = await support_core.get_user_ticket(
                    conn, user, ticket_id, limit=THREAD_PAGE_SIZE, offset=offset,
                )
        except support_core.SupportError as err:
            raise Rejected(err.message) from None

        messages = ticket.get('messages') or []
        has_more = bool(ticket.get('has_more') or ticket.get('next_cursor'))
        lines = [f"Переписка {_public_ref(ticket['id'])} · стр. {page + 1}"]
        if not messages:
            lines.append('Ответов пока нет.')
        else:
            for msg in messages:
                author = 'Оператор' if msg.get('author') == 'operator' else 'Вы'
                stamp = _format_utc(msg.get('created_at'))
                body = _clip(msg.get('body') or '', 450)
                atts = msg.get('attachments') or []
                att_note = f' [вложений: {len(atts)}]' if atts else ''
                lines.append(f'\n{author} ({stamp} UTC){att_note}:\n{body or "(вложение)"}')
        if ticket.get('status') == 'closed':
            lines.append('')
            lines.append(CLOSED_TICKET_TEXT)

        rows = []
        nav = []
        if page > 0:
            nav.append(('◀ Предыдущая', f"supthread:{ticket['id']}:{page - 1}"))
        if has_more:
            nav.append(('Следующая ▶', f"supthread:{ticket['id']}:{page + 1}"))
        if nav:
            rows.append(nav)
        if ticket.get('status') == 'open':
            rows.append([('Ответить', f"supreply:{ticket['id']}")])
        rows.append([('Назад', f"supopen:{ticket['id']}")])
        await self._screen(chat, '\n'.join(lines), rows)

    # ------------------------------------------------------------------
    # TG71: Reply to Open Ticket
    # ------------------------------------------------------------------

    async def open_reply_draft(self, user, chat, ticket_id, *, preserve=False, notice=None):
        support_core = _core()
        try:
            async with self.app.pool.acquire() as conn:
                ticket = await support_core.get_user_ticket(conn, user, ticket_id, limit=5, offset=0)
        except support_core.SupportError as err:
            raise Rejected(err.message) from None

        if ticket.get('status') == 'closed':
            await self.show_ticket(user, chat, ticket_id)
            return

        existing = await self._get_draft(user) if preserve else None
        if existing and existing.get('mode') == 'reply' and existing.get('ticket_id') == str(ticket_id):
            draft = existing
        else:
            draft = {
                'mode': 'reply',
                'ticket_id': str(ticket_id),
                'request_id': str(uuid4()),
                'text': '',
                'attachment_ids': [],
            }
        await self._save_draft(user, draft)
        await self._render_reply_draft(chat, draft, notice=notice)

    async def _render_reply_draft(self, chat, draft, *, notice=None):
        tid = draft['ticket_id']
        lines = [
            f'Ответ на обращение {_public_ref(tid)}',
            'Отправьте текст ответа.',
            ATTACHMENT_INSTRUCTIONS,
        ]
        if draft.get('text'):
            lines.append('')
            lines.append(f"Принятый текст: {_clip(draft['text'], 400)}")
        att_count = len(draft.get('attachment_ids') or [])
        if att_count:
            lines.append(f'Прикреплено изображений: {att_count} из {MAX_ATTACHMENTS}.')
        if notice:
            lines.append('')
            lines.append(notice)

        rows = [
            [('Отправить ответ', 'supreplysend')],
            [('Отменить', f'supopen:{tid}')],
            [('Назад', f'supopen:{tid}')],
        ]
        await self._screen(chat, '\n'.join(lines), rows)

    async def submit_reply_draft(self, user, chat):
        support_core = _core()
        draft = await self._get_draft(user)
        if not draft or draft.get('mode') != 'reply':
            raise Rejected('Черновик ответа устарел. Откройте обращение заново.')
        ticket_id = _parse_uuid(draft.get('ticket_id'))
        req_id = _parse_uuid(draft.get('request_id'))
        text_val = (draft.get('text') or '').strip()
        att_ids = tuple(_parse_uuid(a) for a in (draft.get('attachment_ids') or []))
        if not text_val and not att_ids:
            await self._render_reply_draft(chat, draft, notice='Введите текст ответа.')
            return
        try:
            async with self.app.pool.acquire() as conn, conn.transaction():
                await support_core.append_support_message(
                    conn,
                    user,
                    ticket_id,
                    request_id=req_id,
                    text=text_val,
                    attachment_ids=att_ids,
                )
        except support_core.SupportError as err:
            if err.code == 'TICKET_CLOSED' or err.status == 409:
                await self._clear_draft(user)
                await self.show_ticket(user, chat, ticket_id)
                return
            raise Rejected(err.message) from None

        await self._clear_draft(user)
        await self.show_ticket(user, chat, ticket_id, notice='Ответ отправлен.')

    # ------------------------------------------------------------------
    # Callback & Message Entrypoints (wired from TelegramApp)
    # ------------------------------------------------------------------

    async def callback(self, user, chat, route, arg):
        if route == 'supmenu':
            await self.show_menu(user, chat)
            return
        if route == 'supcancel':
            await self.show_menu(user, chat, notice='Создание обращения отменено.')
            return
        if route == 'supnew':
            await self.open_new_draft(user, chat, preserve=True)
            return
        if route == 'supprev':
            await self.preview_new_draft(user, chat)
            return
        if route == 'supsend':
            await self.submit_new_draft(user, chat)
            return
        if route == 'suplist':
            await self.show_ticket_list(user, chat, _parse_page(arg))
            return
        if route == 'supopen':
            await self.show_ticket(user, chat, _parse_uuid(arg))
            return
        if route == 'supthread':
            tid_raw, _, page_raw = (arg or '').partition(':')
            await self.show_thread(user, chat, _parse_uuid(tid_raw), _parse_page(page_raw))
            return
        if route == 'supreply':
            await self.open_reply_draft(user, chat, _parse_uuid(arg), preserve=False)
            return
        if route == 'supreplysend':
            await self.submit_reply_draft(user, chat)
            return
        raise Rejected('Неизвестное действие поддержки.')

    async def _download_telegram_file(self, file_id):
        bot = self.app.bot
        tg_file = await bot.get_file(file_id)
        file_size = getattr(tg_file, 'file_size', None)
        if file_size is not None and int(file_size) > MAX_ATTACHMENT_BYTES:
            raise Rejected('Размер изображения превышает 5 МБ.')
        buf = io.BytesIO()
        await bot.download_file(tg_file.file_path, destination=buf)
        raw = buf.getvalue()
        if len(raw) > MAX_ATTACHMENT_BYTES:
            raise Rejected('Размер изображения превышает 5 МБ.')
        return raw

    async def handle_message(self, user, chat, message, context):
        """Handle ordinary text, photo, or image document input while a support draft is active."""
        draft = context.get(DRAFT_CONTEXT_KEY) if isinstance(context, dict) else None
        if not isinstance(draft, dict) or draft.get('mode') not in ('create', 'reply'):
            raise Rejected('Откройте раздел поддержки заново.')
        draft = dict(draft)
        att_ids = list(draft.get('attachment_ids') or [])
        support_core = _core()
        notice = None

        text_part = (getattr(message, 'text', None) or getattr(message, 'caption', None) or '').strip()
        if text_part:
            if len(text_part) > 2000 or len(text_part.encode('utf-8')) > 8000:
                notice = 'Текст не должен превышать 2000 символов (8000 байт UTF-8).'
            else:
                draft['text'] = text_part

        photo_list = getattr(message, 'photo', None)
        doc = getattr(message, 'document', None)
        media_notice = None
        if photo_list or doc:
            if len(att_ids) >= MAX_ATTACHMENTS:
                media_notice = f'Можно прикрепить не более {MAX_ATTACHMENTS} изображений.'
            else:
                file_id = None
                filename = ''
                claimed_mime = ''
                if photo_list:
                    largest = photo_list[-1]
                    file_id = largest.file_id
                    filename = 'telegram-photo.jpg'
                    claimed_mime = 'image/jpeg'
                elif doc is not None:
                    doc_size = getattr(doc, 'file_size', None)
                    if doc_size is not None and int(doc_size) > MAX_ATTACHMENT_BYTES:
                        media_notice = 'Размер файла превышает 5 МБ.'
                    else:
                        file_id = doc.file_id
                        filename = getattr(doc, 'file_name', None) or 'attachment'
                        claimed_mime = getattr(doc, 'mime_type', None) or ''
                if file_id and media_notice is None:
                    try:
                        raw_bytes = await self._download_telegram_file(file_id)
                        async with self.app.pool.acquire() as conn, conn.transaction():
                            uploaded = await support_core.upload_support_attachment(
                                conn,
                                user,
                                raw_bytes=raw_bytes,
                                filename=filename,
                                claimed_mime=claimed_mime,
                            )
                        att_ids.append(str(uploaded['id']))
                        draft['attachment_ids'] = att_ids
                    except support_core.SupportError as err:
                        media_notice = err.message
                    except Rejected as err:
                        media_notice = str(err)
        elif not text_part:
            media_notice = 'Отправьте текст или изображение (JPEG, PNG, WebP до 5 МБ).'

        if media_notice:
            notice = f'{notice}\n{media_notice}' if notice else media_notice

        await self._save_draft(user, draft)
        if draft['mode'] == 'create':
            await self._render_new_draft(chat, draft, notice=notice)
        else:
            await self._render_reply_draft(chat, draft, notice=notice)
