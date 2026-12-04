"""R1 read-only menu tree. Handles carry no identity or launch credentials."""
from dataclasses import dataclass
import secrets
import time

from aiogram.types import InlineKeyboardButton, InlineKeyboardMarkup, WebAppInfo

STALE = 'Экран недоступен. Откройте меню заново.'
UNAVAILABLE = 'Раздел временно недоступен.'
LAUNCH_GATE = 'Безопасный вход в приложение пока недоступен. Проверка запуска Telegram ещё не завершена.'

# Labels include the approved library pictograms; styles never alter text.
SCREENS = {
    'home': ('Добро пожаловать!\nВыберите раздел.', None, [
        [('Открыть студию','studio','success'), ('Личный кабинет','account','primary')],
        [('Рефералы','referral',None)], [('Поддержка','support',None)],
        [('Информация','information',None)]]),
    'studio': ('Студия\nВыберите действие.', 'home', [
        [('Моя библиотека','library','success')], [('Фото студия','photo',None)],
        [('Видео студия','video',None)], [('Озвучка текста','speech',None)],
        [('Создание песен','music',None)]]),
    'library': ('Моя библиотека\nВыберите тип работ.', 'studio', [
        [('🖼 Фото','library-photo',None),('📹 Видео','library-video',None)],
        [('🗣 Озвучка текста','library-speech',None)], [('🎧 Музыка','library-music',None)]]),
    'account': ('Личный кабинет\nДоступный баланс: Нет подтверждённых данных.\nВ резерве: Нет подтверждённых данных.', 'home', [
        [('Пополнить баланс','topup','success')], [('История операций','ledger',None)], [('Профиль / настройки','profile',None)]]),
    'referral': ('Реферальная система\nВыберите раздел.', 'home', [
        [('Моя ссылка','referral-link',None)], [('Статистика / начисления','referral-stats',None)], [('Условия программы','referral-terms',None)]]),
    'support': ('Тех. поддержка\nВыберите действие.', 'home', [
        [('Создать обращение','ticket-new',None)], [('Мои обращения','tickets',None)]]),
    'information': ('Информация\nВыберите раздел.', 'home', [
        [('Пользовательское соглашение','terms',None)], [('Политика конфиденциальности','privacy',None)], [('Помощь / правила теста','help',None)]]),
}
for parent, children in [('studio',('photo','video','speech','music')), ('library',('library-photo','library-video','library-speech','library-music')), ('account',('topup','ledger','profile')), ('referral',('referral-link','referral-stats','referral-terms')), ('support',('ticket-new','tickets')), ('information',('terms','privacy','help'))]:
    for child in children:
        SCREENS[child] = (UNAVAILABLE, parent, [])

@dataclass(frozen=True)
class Page:
    screen: str
    page: int = 0
    cursor: str | None = None
    kind: str | None = None
    work_id: str | None = None
    history: tuple = ()
    snapshot: str | None = None
    draft_id: str | None = None

class ReadNavigation:
    """Process-local handles fail closed after restart; bounded per chat, 24h TTL.

    Replay of a live handle repeats a read only. Every transport request must
    independently authorize the current Telegram identity before resolving it.
    """
    def __init__(self, *, clock=time.monotonic):
        self.clock = clock
        self.handles = {}
        self.origins = {}
        self.pages = {}
        self.admin = {}
        self.markups = {}
        self.retired = set()

    def resolve(self, token, owner):
        value = self.handles.get(owner, {}).get(token)
        if value is None or value[0] <= self.clock():
            return None
        return value[1]

    def render(self, owner, page, *, styles=True, error=False, admin=False, content=None):
        text, parent, rows = content if content is not None else SCREENS.get(page.screen, (UNAVAILABLE, 'library', []))
        if error:
            text = 'Не удалось загрузить данные. Попробуйте ещё раз.'
            rows = [[('Повторить', page, None)]]
            parent = parent or 'home'
        entries = self.handles.setdefault(owner, {})
        origins = self.origins.setdefault(owner, {})
        if page.screen == 'home' and not error:
            origins.clear()
        # Retire the previous screen atomically: old callbacks cannot regain it.
        entries.clear()
        def button(label, target, style):
            token = 'r1:' + secrets.token_urlsafe(24)
            if isinstance(target, Page):
                destination = target
            elif target == parent:
                destination = origins.get(page.screen, Page(target))
            else:
                destination = Page(target)
                if SCREENS[target][1] == page.screen:
                    origins[target] = page
            entries[token] = (self.clock()+86400, destination)
            fields = dict(text=label, callback_data=token)
            if styles and style:
                fields['style'] = style
            return InlineKeyboardButton(**fields)
        keyboard = [[button(*item) for item in row] for row in rows]
        if page.screen == 'home' and not error:
            self.admin[owner] = admin
        self.pages[owner] = page
        if parent:
            keyboard.append([button('Назад', parent, 'danger')])
        markup = InlineKeyboardMarkup(inline_keyboard=keyboard)
        if page.screen == 'home' and not error:
            markup = launch_entries(markup, admin=admin)
        self.markups[owner] = markup
        self.retired.discard(owner)
        return text, markup


def launch_entries(markup, *, admin):
    """Change home launch visibility without replacing its owned callbacks."""
    rows = [row for row in markup.inline_keyboard if not any(b.web_app for b in row)]
    rows.append([InlineKeyboardButton(text='Приложение',
        web_app=WebAppInfo(url='https://flowgen.jcmir.ru/'))])
    if admin:
        rows.append([InlineKeyboardButton(text='Админ панель',
            web_app=WebAppInfo(url='https://admin.flowgen.jcmir.ru/'))])
    return markup.model_copy(update={'inline_keyboard': rows})


def unstyled(markup):
    """Copy markup without style; preserve callback ownership and exact layout."""
    return markup.model_copy(update={'inline_keyboard': [
        [button.model_copy(update={'style': None}) for button in row]
        for row in markup.inline_keyboard]})


def style_unsupported(error):
    reason = str(error).lower()
    return any(fragment in reason for fragment in (
        'button style is not supported', 'button style is unsupported',
        'unsupported button style', 'unknown field \"style\"',
        "unknown field 'style'"))
