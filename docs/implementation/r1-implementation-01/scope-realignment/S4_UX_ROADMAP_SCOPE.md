# [Burn2288 #8 | MASTER #25 | AD-02] — UX/Roadmap scope realignment — FUNCTIONAL_TEST

**Аналитическая сверка, без реализации и повышения приёмки.** BASE HEAD
`26b476c2b255717410e4f220e7d977764878ed46`, TREE
`be0de1a511c7e1dc9b0ede03aa7b10afaf880b91`; remote/fetch совпали.
Ветка `work/burn2288/r1-scope-s4`. Прямое новое распоряжение владельца разрешает
эту сверку вместо повторения correction wave; протокол/enrollment не реализуется.

## Основание и правило границы

Все frozen refs ниже относятся к PR118 HEAD
`71098478c252841f37e304ebec866be21c4eb4df`; ссылки ведут на сохранённые локальные
файлы, их неизменность относительно frozen проверена. Code refs — к BASE выше.

- [OWNER_REQUIREMENTS](../../../planning/ftl1-manual-acceptance-r1/sources/OWNER_REQUIREMENTS.md), §§1–2,4.0–4.6,5: конечные требования владельца ко всему R1.
- [FIRST_IMPLEMENTATION_BATCH](../../../planning/ftl1-manual-acceptance-r1/FIRST_IMPLEMENTATION_BATCH.md), «Последовательность и файловые области» F3a/F3b/F4, «Критерии промежуточного выхода» пп.1,4, «Контроль первого пакета — DOC-FINALIZATION-03»: первый пакет = R1-02/03/04/05/07, **25 children/27 dependencies**; R1-06 отдельно, R1-08..24 не подключаются автоматически. Незавершённые предметные карточки допускаются явно недоступными; shell — промежуточный результат.
- [ROADMAP](../../../planning/ftl1-manual-acceptance-r1/ROADMAP.md), разделы R1-05/R1-07 и соответствующие будущие parents; [TASKLIST](../../../planning/ftl1-manual-acceptance-r1/TASKLIST.md), карточки тех же ID: конкретные критерии и DAG.
- [ADMIN_MINIAPP_UX_CONTRACT](../../../planning/ftl1-manual-acceptance-r1/ADMIN_MINIAPP_UX_CONTRACT.md), реестр A02–A17 и предметных экранов; [USER_MINIAPP_UX_CONTRACT](../../../planning/ftl1-manual-acceptance-r1/USER_MINIAPP_UX_CONTRACT.md), реестр пользовательских поверхностей; [TELEGRAM_UX_CONTRACT](../../../planning/ftl1-manual-acceptance-r1/TELEGRAM_UX_CONTRACT.md), дерево и reply; [DESIGN_SYSTEM](../../../planning/ftl1-manual-acceptance-r1/DESIGN_SYSTEM.md), tokens/состояния/адаптивность.

**Вывод:** четыре disabled карточки и unavailable statistics объясняются границей
первого пакета, но не закрывают полный R1. Требование владельца §4.0 «не набор
пустых декоративных карточек» остаётся критерием конечного продукта. Shell не
принимает предметную функцию по наличию кнопки; первый пакет также не позволяет
отложить собственные auth/current-role/menu/Back/asset/responsive критерии.

## R1-05/R1-07: все десять children, без изменения ID/deps/status

В [EXECUTION_REGISTER](../EXECUTION_REGISTER.json) все перечисленные code=PASS,
acceptance=BLOCKED. Это сохранённый статус, не новое заключение данной сверки.

| Child | Обязательство именно первого пакета | Что есть в исходниках BASE / что ещё нельзя объявить доказанным |
|---|---|---|
| R1-05.01 | Ровно пять главных inline пунктов; студия и вложенная библиотека | `src/elevenbot/telegram_navigation.py:SCREENS` задаёт нужное дерево. Наличие UNAVAILABLE leaves не отменяет точность labels/order/parent |
| R1-05.02 | Сохранённая согласованная GIF/animation identity | `telegram.py:WELCOME_BANNER/AGGREGATORS_ANIMATION/update_home/show_providers`: home отправляет welcome.png, MP4 используется в отдельном aggregator пути. Сохранённые bytes сами по себе не доказывают требуемую анимацию на R1 home; это unresolved first-package evidence, не будущая задача |
| R1-05.03 | success/primary/danger и понятный fallback | `ReadNavigation.render/unstyled`, `telegram.py:r1_screen`: styles и повтор только после явного style rejection. Реальная клиентская поддержка не выводится из сериализации |
| R1-05.04 | Постоянные reply «Приложение» / «Админ панель», 1/2 по текущей роли, revoke | `telegram.py:menu/reply_menu/refresh_balance_keyboard`, revision3, persistent; DB role и fail-closed lookup. Product text gate и отдельные research controls различаются; owner/Desktop evidence не закрывает полный native набор |
| R1-05.05 | Parent/page/cursor Back, stale callbacks, GIF↔text | Owned handles/TTL, superseded-message guards, error/retry и parent page есть. Native всеобъемлющая проверка и медиапереходы не доказаны этой source-сверкой |
| R1-07.01 | Общие tokens/components и честные состояния | `style.css`, `shell.js`: общая визуальная система. Демонстрационные числа референса не показаны как реальные данные |
| R1-07.02 | Две отдельные поверхности/origins при одном backend/identity, без user→admin scope | `index.html/app.js` и `admin.html/admin.js`, отдельные session keys. Полная authority/native приёмка остаётся зависимостью R1-02.05/R1-03.05 |
| R1-07.03 | FLOW BRIDGE, пять admin разделов, нет чужого бренда/fake metrics | `admin.html:#home`: пять карточек, одна рабочая, четыре disabled; отдельный statistics placeholder. Полный dashboard и предметные разделы не критерий готовности этого shell |
| R1-07.04 | Пять user разделов, четыре студии и вложенная библиотека **достижимы навигационно** | `index.html:#home/#studio/#catalogue/#library`: home5, studio→каталог/мои работы; `#studio-select` содержит image/video/speech/music, `app.js:renderCatalogue/filterStudios` включает selector после загрузки. Полная генерация — позже; достижимость четырёх категорий/Back не переносится туда и требует отдельного доказательства |
| R1-07.05 | 320/360/390/430/Desktop, safe areas/focus/BackButton | `style.css`, `shell.js`, app/admin navigation; существующие synthetic suites. Source-код и сохранённые fixtures не native PASS |

## Admin: почему статистика и четыре раздела недоступны

Статистика — **отдельная большая карточка**, не шестой пункт меню и не одна из
пяти section cards. В `admin.html:#home` сейчас текст «Агрегаты этого этапа
недоступны. Фактические показатели не загружены», без выдуманного нуля/графика.

| Поверхность | Frozen owner / UX ref | Первый пакет | Полная предметная реализация по frozen Roadmap |
|---|---|---|---|
| Статистика | §4.2; A14–A16; §4.0 место на главной | Правильное место и честное unavailable, без fake metrics | **R1-08.01–.05**: definitions/events/агрегаты/paid-vs-manual и dashboard; R1-08.05 прямо требует unavailable/empty и сверку первичных данных |
| Администраторы — активна | §§3,4.1; A03–A13 | **R1-03/04**, current authority, protected A, admin/pilot CRUD, CAS/revoke/receipts; не разрешается отключить как «будущее» | Предметный объём уже первого пакета; доступность формы не равна полной приёмке всех полей/аудита/негативных сценариев |
| Рассылки и опросы — disabled | §§4.3а/4.3б; A17–A36 | Карточка с понятным disabled, без ложного запуска | **R1-09** сегменты/очередь, **R1-10** polls, **R1-11** broadcasts; действующие отдельные legacy функции не доказывают готовность нового конструктора |
| Настройки ИИ и API — disabled | §§4.4.1/4.4.2; A37 и вложенные экраны | Точка будущего входа, не фиктивный editor | **R1-12** безопасный registry/API builder; **R1-13** агрегаторы/балансы; **R1-14** routing/capabilities; **R1-15** цены. Связанные referral/legal настройки — **R1-18/21** |
| Пополнение баланса — disabled | §4.5 | Честное состояние карточки; не имитация шлюза/зачисления | **R1-19** gateway/presets/reconcile; **R1-20** ручное подтверждённое ledger credit |
| Общие настройки — disabled | §4.6, документы также §4.4.2 | Точка будущего входа, без fake mutation | **R1-21** legal/versioned consent; **R1-22** reports/cooldown/ban/ответы; **R1-23** уведомления/группы/topics |

«4/5 disabled» получено из исходного HTML, не из новой runtime-квалификации.
Это не оправдание бесконечного placeholder: будущие задачи остаются в полном R1.
Мелкое несоответствие copy: текущий подзаголовок «Управление и доступ», owner §4.0
задаёт «Управление и аналитика»; это вопрос shell-сверки, не причина переносить
dashboard в первый пакет. В этой аналитической задаче текст не исправляется.

## Telegram/user: UNAVAILABLE, empty и будущие функции

`telegram_navigation.py:SCREENS` создаёт листья photo/video/speech/music, четыре
library вида, topup/ledger/profile, referral, tickets/legal/help со статическим
«Раздел временно недоступен». Это **преднамеренная shell-заглушка**, не наблюдённый
отказ провайдера/БД и не доказательство отсутствия всех старых функций проекта.
Legacy `/aggregators`, HTTP-каталог и прежние handlers сохраняют собственный scope.

| Функция конечного R1 | Owner ref | Где полный критерий после shell |
|---|---|---|
| Telegram генерация четырёх типов, input/upload/quote/confirm/status | §§1.2,1.3 | **R1-16.01–.05**, общие capability/price seams **R1-14/15** |
| Полная библиотека четырёх типов, 5 на странице, цена/owned download/repeat | §1.3 | **R1-06.01–.05**, явно вне 25-node batch; Telegram/User parity **R1-16/17**, включая R1-17.04 |
| Mini App четыре студии с формами/ценой/job/result | §5 | **R1-17.01–.05**, не просто четыре значения selector; навигационный критерий R1-07.04 сохраняется сейчас |
| Кабинет/баланс/история/рефералы/top-up/settings в двух клиентах | §§1.1,4.4.2,4.5,5 | **R1-24.01–.05** вместе с **R1-18/19/20/21/22** и библиотечной зависимостью **R1-06** |
| Legal publication/editor/новые версии consent | §§4.4.2,4.6,5 | **R1-21**; действующий consent/auth gate не откладывается и не заменяется заглушкой |
| Support limits/bans/ответы и notifications | §§4.6,5 | **R1-22/23**, сквозная user parity **R1-24** |

User `#catalogue-empty` («В этой студии пока нет доступных моделей») — состояние
результата фильтра/пустого каталога; оно отличается от статического Telegram
UNAVAILABLE. Initial `disabled` у selector/форм/theme также снимается после
загрузки/проверок: не всякая disabled-кнопка означает future scope. Реальная
доступность моделей/платежей и полнота legacy функций этим анализом не измерялись.

## Evidence, неизвестное и минимальное продолжение

Использованы исходники точного BASE, frozen критерии, сохранённые
[WAVE02 S4 report](../wave02/S4_UX_REPORT.md) / [WAVE02 report](../wave02/REPORT.md)
и [register](../EXECUTION_REGISTER.json). Старые synthetic responsive/HTTP-PG
результаты — provenance, здесь не повторялись и не переобозначались exact-head CI.
Недоказанные native launch/roles/asset/Back/клиенты остаются gates. Не выдана новая
оценка full R1 или приёмка всех 122 экранов только по двум оболочкам.

Рекомендация chief: в текущем first-package списке сохранить десять критериев выше
и явные доказательства для menu/asset/reachable4/roles/Back; не добавлять туда полный
R1-08..24 из-за disabled карточек. В полном Roadmap сохранить все будущие функции
и их существующие IDs/deps. Согласовать этот разрез с владельцем как scope, без
переписывания frozen acceptance или повышения существующих статусов.

Проверки только source consistency: состав25/27, структура admin5/disabled4,
четыре studio-selector значения, byte-сохранность frozen относительно PR118,
неизменность register/common docs/production, `git diff --check`. Никаких full CI,
новых runtime/native/crypto/model исследований; без DeepSeek/новых AI-сессий.
**code22/25, strict10/25, native0/12, EC documentary5/7, EC closed0/7 сохранены.**
Единственный изменённый файл — этот документ. SHA/TREE и фактический remote
publication proof сообщаются после commit в этом чате; общий реестр ведёт chief.
