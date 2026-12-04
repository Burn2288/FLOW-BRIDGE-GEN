"""Concrete R1-06 Telegram library screens using the shared Service projection."""
from copy import deepcopy
from dataclasses import replace
import json
import secrets

from aiogram.types import BufferedInputFile

from .core import Rejected
from .telegram_navigation import Page


CATEGORIES = {'library-photo': 'image', 'library-video': 'video',
              'library-speech': 'audio', 'library-music': 'music'}
TITLES = {'image': 'Фото', 'video': 'Видео', 'audio': 'Озвучка текста', 'music': 'Музыка'}


class TelegramLibrary:
    def __init__(self, app):
        self.app = app
        # One browsed category snapshot and one set of new drafts per actor.
        self.pages = {}
        self.drafts = {}

    def category(self, page):
        screen = next(screen for screen, kind in CATEGORIES.items() if kind == page.kind)
        return replace(page, screen=screen, work_id=None, draft_id=None)

    def action(self, page, screen, **fields):
        return replace(page, screen=screen, **fields)

    async def prompt_file(self, ext, prompt):
        await self.app.bot.send_document(ext, BufferedInputFile(prompt.encode('utf-8'), filename='prompt.txt'))

    async def media(self, user, ext, page, work):
        if work.get('media', {}).get('state') not in ('available', 'ready'):
            raise Rejected('Файл недоступен. История работы сохранена.')
        resolver = getattr(self.app.svc, 'library_media', None)
        if resolver is None:
            raise Rejected('Скачивание пока недоступно. История работы сохранена.')
        # Resolver must perform a fresh ownership/expiry check, including source
        # namespaces such as image-job. Never fetch the DTO download_path as URL.
        media = await resolver(user, page.kind, page.work_id)
        data = media.get('data', media.get(page.kind))
        if not isinstance(data, bytes):
            raise Rejected('Файл недоступен. История работы сохранена.')
        file = BufferedInputFile(data, filename=media['filename'])
        if page.screen == 'library-download':
            await self.app.bot.send_document(ext, file)
        elif page.kind == 'image':
            from .image_delivery import send_saved_image
            await send_saved_image(self.app.bot, ext, data, media['filename'])
        else:
            method = {'video': 'send_video', 'audio': 'send_audio', 'music': 'send_audio'}[page.kind]
            await getattr(self.app.bot, method)(ext, file)

    async def screen(self, user, ext, page):
        from .library import work_label, price_label
        svc = self.app.svc
        if page.screen in CATEGORIES:
            kind = CATEGORIES[page.screen]
            if not page.snapshot:
                page = replace(page, kind=kind, snapshot=secrets.token_urlsafe(12))
                self.pages[ext] = (page.snapshot, {})
                self.drafts.pop(ext, None)
            snapshot, pages = self.pages.get(ext, (None, {}))
            if snapshot != page.snapshot:
                raise Rejected('Страница устарела. Откройте категорию заново.')
            if page.cursor not in pages:
                pages[page.cursor] = await svc.library_page(user, kind, cursor=page.cursor, limit=5)
            result = pages[page.cursor]
            items = result['items'][:5]
            rows = [[(work_label(work), self.action(page, 'library-work', work_id=str(work['id'])), None)] for work in items]
            paging = []
            if page.history:
                paging.append(('Предыдущая', replace(page, page=page.page-1, cursor=page.history[-1], history=page.history[:-1]), None))
            if result.get('next_cursor'):
                paging.append(('Следующая', replace(page, page=page.page+1, cursor=result['next_cursor'], history=(*page.history, page.cursor)), None))
            if paging:
                rows.append(paging)
            text = f"Моя библиотека · {TITLES[kind]}\nСтраница {page.page+1}"
            if not items:
                text += '\nРабот пока нет.'
            return page, (text, Page('library'), rows)

        if page.kind not in TITLES or not page.work_id:
            raise Rejected('Работа не найдена.')
        work = await svc.library_work(user, page.kind, page.work_id)
        parent = self.category(page)
        card = self.action(page, 'library-work', draft_id=None)
        if page.screen == 'library-prompt':
            await self.prompt_file(ext, work.get('prompt') or '')
            return card, ('Полный промпт отправлен файлом.', card, [])
        if page.screen in ('library-view', 'library-download'):
            await self.media(user, ext, page, work)
            return card, ('Файл отправлен. Работа сохранена в библиотеке.', card, [])
        if page.screen == 'library-repeat':
            repeated = await svc.library_repeat(user, page.kind, page.work_id)
            draft_id = secrets.token_urlsafe(12)
            drafts = self.drafts.setdefault(ext, {})
            drafts.clear()
            drafts[draft_id] = deepcopy(repeated)
            page = self.action(page, 'library-draft', draft_id=draft_id)
        if page.screen in ('library-draft', 'library-reestimate'):
            repeated = self.drafts.get(ext, {}).get(page.draft_id)
            if repeated is None:
                raise Rejected('Черновик устарел. Повторите работу из карточки.')
            notice = ''
            if page.screen == 'library-reestimate':
                requote = getattr(svc, 'library_requote', None)
                if requote is None:
                    notice = '\nНовый расчёт пока недоступен. Черновик сохранён; запуск не выполнен.'
                else:
                    # The shared backend seam must route through existing fresh
                    # Pricing.quote/capability guards. It must not confirm/dispatch.
                    quote = await requote(user, deepcopy(repeated['draft']))
                    await self.app.show_price(ext, quote)
                    return None, None  # Keep the existing quote confirmation UI visible.
            draft_page = self.action(page, 'library-draft')
            body = json.dumps(repeated['draft'], ensure_ascii=False, indent=2)
            warnings = '\n'.join(str(w) for w in repeated.get('warnings', []))
            text = 'Новый черновик\nЗапуск и списание не выполнены. Нужен новый расчёт.\n' + body
            if warnings:
                text += '\nПредупреждения:\n' + warnings
            text += notice
            if len(text.encode('utf-16-le')) // 2 > 3900:
                await self.app.bot.send_document(ext, BufferedInputFile(body.encode(), filename='new-draft.json'))
                text = 'Новый черновик отправлен файлом полностью.\nЗапуск и списание не выполнены. Нужен новый расчёт.'
                if warnings:
                    await self.app.bot.send_document(ext, BufferedInputFile(warnings.encode(), filename='draft-warnings.txt'))
                    text += '\nПредупреждения отправлены отдельным файлом.'
                text += notice
            return draft_page, (text, card, [[('Пересчитать', self.action(draft_page, 'library-reestimate'), 'primary')]])

        prompt = work.get('prompt') or ''
        details = ['Работа · ' + TITLES[page.kind], 'Дата: ' + str(work.get('date', work.get('created_at', 'неизвестна'))),
                   'Модель: ' + str(work.get('modelidentity', work.get('model_identity', work.get('model', 'неизвестна')))),
                   'Статус: ' + str(work.get('status', 'неизвестен')),
                   'Историческая цена: ' + price_label(work['price'])]
        rows = []
        params = json.dumps(work.get('inputs', {}), ensure_ascii=False, indent=2)
        text = '\n'.join(details) + '\nПараметры:\n' + params + '\nПромпт:\n' + prompt
        if len(text.encode('utf-16-le')) // 2 > 3900:
            # Do not silently truncate the source prompt/parameters.
            text = '\n'.join(details)[:2800] + '\nПолный промпт и параметры доступны файлами.'
            rows.append([('Полный промпт', self.action(page, 'library-prompt'), None)])
            if len(params) > 500:
                rows.append([('Параметры', self.action(page, 'library-params'), None)])
            else:
                text += '\nПараметры:\n' + params
        if page.screen == 'library-params':
            await self.app.bot.send_document(ext, BufferedInputFile(params.encode(), filename='parameters.json'))
        if work.get('media', {}).get('state') in ('available', 'ready'):
            rows.append([('Открыть', self.action(page, 'library-view'), None), ('Скачать', self.action(page, 'library-download'), None)])
        else:
            text += '\nФайл недоступен; история сохранена.'
        rows.append([('Повторить', self.action(page, 'library-repeat'), 'success')])
        return card, (text, parent, rows)
