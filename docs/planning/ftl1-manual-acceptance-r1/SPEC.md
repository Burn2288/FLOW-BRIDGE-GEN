# FTL1-MANUAL-ACCEPTANCE-R1 — уточнённое техническое задание

Статус: **READY_FOR_DOCUMENTATION_FREEZE_AUDIT / DOCUMENTATION_ONLY**. ACTIVE_COMPLETION_LEVEL=FUNCTIONAL_TEST, CURRENT_PHASE=MANUAL_ACCEPTANCE_CORRECTION. Разработка R1 не разрешена этим PR; ни один описанный ниже новый endpoint, экран или миграция не объявляется существующим.

## Текущее основание DOC-OWNER-CLOSURE-04

[Исходное распоряжение и оригинальные решения владельца §4](sources/DOC_OWNER_CLOSURE_04.md) утверждают9/9 продуктовых групп. Рекомендованные technical параметры согласованы главным аудитором в делегированных пределах; classification каждого из182 records в DECISION_PARAMETERS, owner cards в DECISIONS, внешние входы/проверки в CHANGE_MAP. Это актуальный authority поверх сохранённых ниже исторических рекомендаций/pending формулировок предыдущих этапов. Неизвестные commercial/input values не выбираются инженером. Закрытое обращение не принимает сообщения до отдельного явного reopen; отправка не открывает автоматически. Реализация/merge/VDS/launch experiment не разрешены. DOCUMENTATION_ACCEPTED=NO;ROADMAP_ACCEPTED=NO;freeze только после независимого аудита главного аудитора.

## Authority и исходное состояние

Приоритет имеет [директива владельца 02.12.2026](sources/OWNER_DIRECTIVE.md). Полный исходный текст [OWNER_REQUIREMENTS](sources/OWNER_REQUIREMENTS.md) сохранён побайтно, включая все ограничения, точные формулировки и 26 предварительных задач. Это неизменяемый вход, не второй поддерживаемый контракт. Этот SPEC — уточнённая спецификация пакета; при противоречии действует явное требование владельца, спорное уточнение возвращается в [DECISIONS](DECISIONS.md), а не реализуется молча. Все детали исходных разделов 1–8 остаются обязательными даже там, где ниже дано краткое представление.

Baseline сверки: удалённая main `2f57ef221f765a61ee13f725582d05451b282b1a`, TREE `022df97bd738a50597f156d227d815de3ee617fc`, прочитана 02.12.2026. Принятые PR116/117, предыдущие 81/81 и immutable доказательства сохраняются. R1 имеет отдельный учёт и не меняет исторические completed_level, MASTER, владельцев или оценки A79/2 и B77/4. Текущий VDS SHA/реальные настройки не предоставлены: **NOT_VERIFIED**, локальный checkout не выдаётся за VDS. Наблюдения владельца — основание задачи, не наши runtime-измерения.

Существующий код сверяется в [GAP_MATRIX](GAP_MATRIX.md), реализация планируется в [TASKLIST](TASKLIST.md), сценарии — в [ACCEPTANCE](ACCEPTANCE.md), обновления действующих источников истины — в [CHANGE_MAP](CHANGE_MAP.md). Пакет не заменяет весь METHOD_CORE: исходная архитектура изучена, но STANDARD/HIGH_PRODUCTION, новые commercial release gates и новые функции за пределами директивы здесь не открываются.

## Текущее уточнение PLAN-CLOSURE-01

План получил PASS_PLAN_WITH_OPEN_DECISIONS. Реализация не разрешена. Девять конкретных рекомендаций, включая тестовые5% referral и manual credit≤100000 tokens, периоды24ч/7дней/30дней/всё время, текст+изображения обращений и три API templates, имеют только RECOMMENDED_PENDING_OWNER_APPROVAL в [DECISIONS](DECISIONS.md). Не считать их введёнными настройками. Протокол [LAUNCH_EXPERIMENT](LAUNCH_EXPERIMENT.md) подготовлен, но не выполнен; [первый batch](FIRST_IMPLEMENTATION_BATCH.md) содержит R1-02/03/04/05/07 и не сокращает26 задач.

## 22 обязательных направления и поведение

Каждый SR-ID привязан к действию пользователя, состояниям, серверному результату, данным, будущему API и критерию. Контракты API ниже — **предложения для реализации**, не описание работающих маршрутов; сверка текущих находится отдельно. Нет второго кошелька, каталога, БД пользователей или независимого backend админки. Telegram и обе веб-поверхности вызывают один предметный сервис.

| SR | Функция и действия | Состояния, сервер и данные | Контракт и критерий / R1 |
|---|---|---|---|
| SR01 | Открыть студию, кабинет, рефералы, поддержку, информацию и вернуться | Одна активная панель; stale callback безопасен; категория/страница восстановимы; анимация сохранена | N1: точные ряды, текст и Back; R1-05 |
| SR02 | Reply «Приложение», для админа ещё «Админ панель» | Других reply-команд нет; клавиатура обновляется после смены роли, серверный отзыв немедленен | N2: ровно1/2 кнопки, старая клавиатура не выдаёт права; R1-02/05 |
| SR03 | Одним кликом открыть авторизованный нужный origin без /miniapp | Проверенные подпись, auth_date, bot/user/session, expiry/replay; отсутствие личности не создаёт профиль | N2: реальный Telegram эксперимент либо доказанный BLOCKED_PLATFORM_CONSTRAINT; R1-02 |
| SR04 | Равные админы добавляют/удаляют обычных; Global_admin защищён | Идемпотентный bootstrap точного ключа; БД authority; .env после bootstrap не переносит владельца | N3: равные права, конкурентный revoke, запрет снятия Global_admin любым путём; R1-03 |
| SR05 | Искать/добавить/исключить тестировщика по ID без redeploy | Отдельный допуск пилота, private/public, не admin role; деньги и работы сохранены | N3: дубликат, неверный ID, отзыв и restart; R1-04 |
| SR06 | Выбрать тип, страницу, работу, скачать, повторить | Максимум5 строк; newest-first+ID; prompt и исходная settlement price/единица; unknown≠0, grant≠paid | N4:0/1/5/6/10/11 работ, cross-user404, повтор с новым quote; R1-06 |
| SR07 | Выбрать период/канал статистики и график | Реальные SQL aggregates, meaningful events, union bot/app без дублей; timezone/last updated, paid отдельно от manual/test | N5: сверка цифр, пустая база и нулевая база сравнения; R1-08 |
| SR08 | Создать native poll, сегмент, посмотреть историю/ответы | Draft→preview→confirm→queue→result; неанонимность для персонализации; poll_answer, смена/отзыв ответа | N5: ANY/ALL, обязательные consent/reachability, unique recipient; R1-09/10 |
| SR09 | Собрать рассылку text/media/buttons, preview себе, stop, историю/клики | Общие сегменты/очередь, bounded retry; альбом с отдельным keyboard message; delivered означает API-accepted | N5:2 тестовых получателя, partial album, restart, total/unique clicks без read receipt; R1-09/11 |
| SR10 | Добавить API через шаблон, validate/test/publish | HTTPS allowlist, secret reference, schema/mapping, sync или async create/poll; нет исполнения кода, SSRF/DNS/redirect ограничения | N6: fixture и существующие адаптеры; несовместимый протокол требует адаптер; R1-12 |
| SR11 | Проверить подключённый API, баланс/каталог, disable/archive | Active/disabled/draft/error; last check; unsupported/stale/unavailable≠0; masked secret; исторические bindings сохранены | N6: read-only check не платный тест; R1-13 |
| SR12 | По категории выбрать provider/model/priority, выключить студию | Stable binding и route version; snapshot; unknown dispatch не failover; запрет до reserve, старые jobs/library сохранены | N6/N7:4 категории, оба клиента, direct API deny; R1-14/16 |
| SR13 | Редактировать capability/inputs/markup, preview/publish/rollback | Серверная schema форм, MIME/size/count/ratio/voice и bounds; base currency/unit; immutable quote, integer arithmetic | N7: неизвестная себестоимость блокирует оплату, подмена цены отвергается; R1-14/15 |
| SR14 | Награда за пополнение рефералом, ставка/условия/история | Новый versioned top-up trigger вместо capture; immutable attribution; eligible источники, cutoff/rate/refund/debt требуют решения | N8: replay/refund/переход без двойной награды; R1-18 |
| SR15 | Включить/выключить шлюз, изменить пресеты и preview | Все off → точный ответ владельца; invoice snapshot сохранён; webhook/reconcile продолжаются | N8:0/1/несколько шлюзов, stale кнопки и pending после disable; R1-19 |
| SR16 | Ручное начисление по текущему @username/ID с reason и confirm | Однозначный DB user, только ledger command, idempotency; manual отдельно от real paid/referral | N8: повтор/конкуренция даёт одну проводку; неизвестный/неоднозначный получатель отклонён; R1-20 |
| SR17 | Редактор соглашения/политики: draft/preview/publish/rollback | Одна authority опубликованных версий, первоначальный импорт MD, history/hash/consents; rollback новой версией | N9: stale version/reconsent в обоих клиентах, без произвольного file write; R1-21 |
| SR18 | Репорт, история/ответ, cooldown, report-ban/unban | Общий атомарный cooldown только новых tickets, оставшееся время; ban не блокирует средства/историю | N9: одновременные bot/app запросы, старые tickets, значения диапазона после решения; R1-22 |
| SR19 | Настроить group/topic по событию, override/disable и test-send | Подтверждённое событие, durable outbox/dedup; group ID отрицательный, thread ID положительный; delivery error не откатывает деньги | N9: отсутствующая тема, отказ Telegram, restart и duplicate; R1-23 |
| SR20 | Полный пользовательский Mini App в стиле референса | Реальные backend данные и общие сервисы; loading/empty/ready/error/disabled/retry, Telegram BackButton, форма без повторной оплаты | N1/N2/N4/N7/N8/N9:320/360/390/430+Desktop и native clients; R1-07/17/24 |
| SR21 | Запустить/обновить тестовый VDS из точного SHA | Ubuntu24.04,1vCPU≈960MiB,20GB SSD,2GB swap, flowbridge-vds-test, Caddy→8091, bounded ресурсы, backup DB/media | CHANGE_MAP: preflight→backup→migrate→recreate→smoke→rollback; здесь NOT_RUN; R1-25 |
| SR22 | Ручная и глобальная приёмка | Весь R1 scope, нет P0, критическая регрессия, два аудита одного SHA/TREE, приёмка и отдельное merge approval владельца | ACCEPTANCE: DOC_PROGRESS отдельно от engineering/manual; R1-26 |

## N1. Точная навигация и визуальный контракт

Ниже — обязательные верхние уровни. Ряды и текст не заменять меню «агрегаторов». Цвета — `success/primary/danger`, neutral/default только где нет акцента; установленный aiogram3.31.0 и реальные клиенты должны отдельно доказать сериализацию и rendering. Fallback — текст и работоспособный Back, а не картинка кнопки.

```text
Главное меню — существующая анимация
[success] Открыть студию | [primary] Личный кабинет
Реферальная система
Тех. поддержка
Информация

Открыть студию
[success] Моя библиотека
Фото студия
Видео студия
Озвучка текста
Создание песен
[danger] Назад → Главное меню

Моя библиотека
🖼 Фото | 📹 Видео
🗣 Озвучка текста
🎧 Музыка
[danger] Назад → Открыть студию

Категория библиотеки
Начало промта | цена генерации — одна кнопка на работу, ≤5 строк
◀ Предыдущая | Следующая ▶ — лишь при наличии страницы
[danger] Назад → Моя библиотека
```

Дополнительные подменю — предложения на утверждение R1-D03: кабинет (пополнить/история/профиль), рефералы (ссылка/начисления/условия), поддержка (создать/мои), информация (соглашение/политика/правила). Они не разрешают добавлять верхние уровни. Back восстанавливает непосредственный родитель и страницу; /start,/menu — escape, не обязательная навигация. Просмотр/повтор callback не содержит полного prompt, доверенной суммы или секрета.

В текущем исходнике `WELCOME_BANNER` указывает на `src/elevenbot/welcome.png`, а `AGGREGATORS_ANIMATION` — на `src/elevenbot/darkflow-energy-strip-1200x80-2x.mp4`; предусмотрен GIF fallback `darkflow-energy-strip.gif`. Требование владельца «сохранить существующий GIF» сохраняется дословно. Фактический используемый на VDS файл/экран нужно установить в R1-05; не переименовывать MP4 в GIF и не заменять asset без решения. Сохранить оба известных assets, медиа↔текст и stale callbacks проверить.

[Оригинальный референс](ADMIN_PANEL_REFERENCE.webp) просмотрен: тёмно-синий фон, тонкие голубо-фиолетовые обводки, мягкое свечение, белая типографика, градиентные иконки, скруглённые панели. Главная админки: FLOW BRIDGE, фактический индикатор статуса, бейдж «Администратор», настройки, «Админ-панель Flow»/«Управление и аналитика», большая статистика, затем «Администраторы», «Рассылки и опросы», «Настройки ИИ и API», «Пополнение баланса», «Общие настройки». Внутри реальный серверный сценарий, не декоративная карточка. Не переносить 128450/18210/3402,+4.2%,@ITHRONIC и опечатки. Подвал — только утверждённые реальные маршруты.

UI tokens: dark-primary, cyan/violet-border, positive, primary, danger, focus, muted — семантические имена, не согласованные hex/пиксели. Точные значения/пределы glow/focus/contrast утвердить в R1-07 через R1-D03. Обязательны320–430 CSS px и Desktop, безопасные области Telegram, читаемые подписи, keyboard focus и отсутствие горизонтального скролла. Изображения не подменяют интерактивность. Обе поверхности используют единую визуальную систему с разной навигацией и правами.

## N2. Авторизация и два origins — P0 research gate

`https://flowgen.jcmir.ru/` — заданный user URL; `https://admin.flowgen.jcmir.ru/` и `ADMIN_MINIAPP_URL` — предложения. Бот и БД общие; origins и области административных сессий разделены. Проверка Host или скрытая кнопка не заменяет authority. Для выбранной схемы cookies определить CSRF/origin policy. При недоступной БД защищённые операции запрещены.

Однокликовый reply launch остаётся обязательным результатом. Выбранный тип кнопки и библиотека не доказывают, что Telegram передаст подписанный initData. В R1-02 нужен разрешённый эксперимент в реальных Android/Desktop и iOS при наличии: версии клиентов, отправленный button payload без секретов, наличие подписанных полей, серверная проверка, свежий и повторный вход. Сейчас эксперимент **NOT_RUN**, состояние **OPEN_RESEARCH**, а не доказанная невозможность. Raw initData и launch bearer в публичные доказательства не включать.

Для signed initData сервер проверяет подпись Telegram, auth_date/TTL, bot/user binding, replay и срок сессии. Альтернативный бот-привязанный механизм должен доказать владение, expiration, защиту от перехвата/пересылки URL и восстановление постоянной клавиатуры. Неподписанный ID, initDataUnsafe и долгоживущий bearer в клавиатуре не принимаются. При отсутствии безопасного поддерживаемого варианта — BLOCKED_PLATFORM_CONSTRAINT с доказательством и вариантами владельцу; дополнительный клик или /miniapp не считаются выполнением. Обычный браузер без авторизации получает только оболочку/ошибку, не профиль.

## N3. Доступ и миграция прав

Global_admin — точный регистр ключа, один положительный Telegram ID в локальном .env, без настоящего ID в Git. Bootstrap идемпотентно создаёт защищённую запись в БД; изменение .env после bootstrap не переносит владельца. Все обычные администраторы имеют одинаковые рабочие права и могут добавлять/снимать обычных админов. Global_admin нельзя удалить, снять или заблокировать косвенной командой в обход защиты. Явная передача владельца вне scope.

Для миграции D-04 нужен утверждённый roster: четыре старые роли не превращаются автоматически в полных админов. Удалённый админ не восстанавливается из ADMIN_TELEGRAM_IDS. Pilot membership отдельно от роли; PILOT_TELEGRAM_USER_IDS — лишь согласованный одноразовый импорт. Исключение не удаляет аккаунт, кошелёк и работы. Все admin-команды и старые callbacks используют актуальную DB authority на каждом действии. Нужны fail-closed, append-only audit actor/target/time/before/after, expected revision и конкурентный revoke.

## N4. Общая библиотека и студии

Категория → модели → карточка → разрешённые inputs → серверная проверка → immutable quote → confirm/cancel → status → result/library. Изменение модели или inputs требует нового расчёта. Статусы сохраняют queued/dispatching/uncertain/succeeded/failed/cancelled; неизвестный исход не запускается платно повторно. UI не обещает вложения, не поддержанные capability/provider contract.

Library item содержит stable kind/ID, owner, полный prompt и excerpt, дату, модель/provider, исходную цену quote/settlement с единицей и типом финансирования, параметры, статус и owned media reference. Новые работы без точной цены/типа финансирования не принимаются. Исторический пропуск восстанавливается только по достоверным quote/ledger; иначе «Цена неизвестна». Бесплатно/0 и «Грант» различаются. Предлагаемые 32 графемы требуют R1-D03. Пагинация максимум 5, newest-first с tie-breaker ID, безопасная пустая страница. Просмотр не вызывает генерацию; повтор требует нового quote/confirm. Owner checks обязательны на list/read/download/repeat/cancel в обоих клиентах.

## N5. Кампании, опросы и метрики

Meaningful event имеет ID/user/time/channel/type; health и polling не увеличивают DAU. Период и запросы ограничены, timezone явная. Рекомендованы24ч/7дней/30дней/всё время; последний режим требует bounded агрегатов/пагинации, а не неограниченного чтения истории. Registered, consented, active и paying различаются, manual/test не считаются реальным пополнением. Исторические неизвестные события не выдумываются.

Сегменты всегда применяют current consent, admission и reachability/chat-started. ANY/ALL относится к дополнительным фильтрам аудитории, подтверждённым пополнениям и ответам старых опросов. Снимок получателей дедуплицируется; исключения повторно проверяются перед отправкой. Preview count и revision фиксируются; изменения требуют повторного подтверждения либо заранее согласованной snapshot policy.

Персональный poll — неанонимный. Сохраняются poll/message/campaign/user IDs, соответствие options, последние ответы и withdrawal; poll_answer должен реально обрабатываться. Для нескольких ответов сумма долей может быть выше 100%. Анонимные ответы не используются для персонального сегмента. Restart восстанавливает очередь.

Состояния кампании: draft → validated → test-sent → confirmed → queued → sending → completed/partial/stopped. Неизвестный результат отправки требует сверки, не бесконечного retry. Recipient stage хранит idempotency key и известный результат; RetryAfter и rate limits ограничены. Stop останавливает будущие отправки. Альбом и отдельное сообщение с кнопками показаны в preview и учитываются по этапам, включая частичный отказ. URL проверяются; callback/redirect имеет непрозрачный ID, без open redirect и raw user ID.

API-accepted не значит прочитано. CTR = unique attributed clicks / delivered recipients с оговоркой измеримости; total/unique определяются явно. Block-after за выбранное окно не доказывает причинность рассылки. История, версия контента и кнопок, инициатор, время, доставлено/ошибки/недоступно сохраняются. Реальные массовые отправки сейчас запрещены.

## N6. API-конструктор и маршрутизация

Provider binding включает stable ID, adapter type/version, secret reference, HTTPS base URL, operation/method/path, request schema/mapping, response/status mapping, timeouts и пределы. Жизненный цикл: draft → validated → read-only preview → fixture-tested → published → disabled/archived; rollback новой версией. Catalog/balance capability опциональны: unsupported/stale/unavailable не равны нулю. Архивация сохраняет исторические job bindings. Совпадение имени моделей не означает одинаковую модель.

Допускается только безопасный декларативный шаблон, без shell/Python/JS. Egress проверяет DNS/IP, HTTPS, redirects и полученные media URLs; localhost/private/link-local/metadata исключены. Secret storage выбирается в R1-D09, после записи возвращается только маска/reference. Read-only check не проводит генерацию; неизвестный протокол требует адаптера/подтверждения контракта, а не обещания «любой API».

Job фиксирует provider/model/capability version/route version/quote. Выбор пользователя или детерминированный приоритет утверждается отдельно. Fallback возможен лишь до доказанной отправки или при подтверждённой безопасной идемпотентности. Disabled studio/model/provider запрещает новый job до резерва. Судьба принятых jobs определяется явным контрактом, историческая библиотека остаётся доступной.

## N7. Тарифы и общая денежная граница

Единая capability-схема задаёт MIME/size/count файлов, prompt/duration/ratio/quality/voice, обязательные поля, bounds/defaults. Сервер отклоняет неподдерживаемые параметры и клиентскую цену. Quote фиксирует base cost, currency/unit, markup bps, retail integer unit, FX/rate versions и условия. Предложенная формула: ceil(normalized_cost × (10000 + markup_bps) / 10000). FX, пределы и отрицательная наценка решаются в R1-D04. Float запрещён; неизвестная себестоимость не ноль и блокирует платный запуск.

Preview не меняет деньги. Publish проверяет current authority/version и пишет audit в одной транзакции; rollback создаёт новую версию. Старые quotes и списания не пересчитываются. Internal tokens, RUB, XTR и provider units не смешиваются. Новый общий pricing не разрешён прежним D-02 FLUX2→3→2 или открытым D-03. Live операции требуют отдельного ограниченного разрешения.

## N8. Платежи, referrals, manual credit

Gateway/presets версионируются: положительные целые минимальные денежные единицы, min/max/order/active. Invoice фиксирует amount/currency/preset version. Disable не прекращает безопасную обработку подтверждённых webhook/reconciliation/refund существующих счетов. При всех выключенных шлюзах точный ответ обоих клиентов «На данный момент пополнения не принимаются», direct new invoice запрещён. UI не обходит deployment gates.

Новая награда — за confirmed credited eligible top-up, не capture. Immutable attribution сохраняется. Предложения: одна линия, global bps,0 отключает новые награды, basis — зачисленные купленные единицы, snapshot при durable credit, исключены test/promo/manual/referral. Ставка, integer rounding, cutoff/refund/debt требуют R1-D05. Legacy capture policy закрывается по согласованной границе без двойного reward на те же funds. Старые rewards/debts/events не переписываются. Partial refund и chargeback нового top-up нельзя объявлять поддержанными по прежнему generation-refund контракту.

Manual credit: username разрешается через текущую БД в однозначный ID, неизвестный/неоднозначный получатель отклоняется. Preview показывает amount/unit/reason/before/after; confirm атомарно создаёт ledger event, audit и receipt по idempotency key. Прямой UPDATE balance запрещён. Manual credit не real payment, не paying segment и не referral basis по предлагаемой политике. Funding category и лимиты — R1-D07. Новые списания/массовые корректировки вне scope.

## N9. Документы, support и notifications

Legal entity: draft/published version/hash/effective date/actor/audit, безопасный Markdown preview, первоначальный импорт MD и одна authority опубликованных версий (предложение DB в R1-D08). Rollback — новая версия. Consent ссылается на exact published hash; новая версия требует reconsent до защищённых действий, история остаётся. Юридическое утверждение текста отдельно от технического publish.

Существующий support расширяется общим атомарным cooldown и report-only ban. Default5 минут, диапазон и 0/off — предложения. Cooldown ограничивает создание нового обращения, не чтение/ответы; сервер возвращает оставшееся время. Ban не блокирует средства или весь сервис, старые tickets сохранены. Начальные рекомендованные форматы — текст и изображения, пока RECOMMENDED_PENDING_OWNER_APPROVAL. При реализации определить MIME/size/count, owned storage и safe rendering; текущий текстовый backend не становится поддерживающим изображения от этого плана.

Notification route: event type → default group + optional override/topic/disable. Group ID отрицательный, thread ID положительный. Test target подтверждён владельцем. Outbox создаётся из durable payment/generation/ticket event с уникальным delivery key, bounded retry и last status/error. Ошибка доставки не откатывает деньги/обращение. Ни секретов, ни launch URL, ни private work links в группе; БД остаётся источником ticket queue.

## N10. Контракт будущего HTTP API

Новые пути ниже — **proposed**, их точные названия проверяются до реализации и вносятся в действующий `miniapp/openapi.json`, без отдельного конкурирующего OpenAPI. Существующие session/works/quotes/jobs расширяются, а не объявляются новыми. Текущая реальная поверхность перечислена в GAP/CHANGE_MAP. Для защищённых пользовательских/admin мутаций нужны текущая authority, применимые consent/admission, idempotency key, expected revision, server validation и audit. Аутентифицированные payment callbacks и reconciliation существующих счетов используют свой доверенный server contract и не прекращаются из-за выключенного UI-шлюза или отзыва пользовательского допуска.

Ошибки:401 — нет/истекла сессия;403 — недостаточно прав/допуска;404 — чужой или отсутствующий owned object;409 — stale revision/повтор ключа с другим payload;422 — новая схема невалидна;429 — cooldown/rate;503 — authority/provider временно недоступны. Существующий HTTP400 нельзя молча заменить на422 для старых клиентов: политика совместимости входит в R1-задачу.

| Предложенная поверхность | Request / response / ограничения |
|---|---|
| POST /api/v1/session — расширение существующего | Проверенное launch proof → короткая сессия, actor, scope, expiry. Отдельная область admin session после результата R1-02 |
| GET/POST /api/v1/admin/admins; POST /admins/{id}/revoke | ID, reason, revision → current row, audit revision. Global_admin защищён; username не authority |
| GET/POST /api/v1/admin/testers; POST /testers/{id}/revoke | Search, cursor, ID, revision → membership. Pilot не admin |
| GET /api/v1/admin/statistics | Bounded from/to, timezone, channel → counts, series, definition, updated_at; неизвестные значения отдельно |
| POST /api/v1/admin/segments/preview | Filters, ANY/ALL → unique_count, exclusions, revision; consent обязателен |
| GET/POST /api/v1/admin/campaigns; POST /campaigns/{id}/{preview,confirm,stop} | Kind=poll/broadcast, revision, content, segment → state, delivery/answer/click stats; явная test-send и paged history |
| POST /api/v1/admin/providers; PUT /providers/{id}/draft; POST /providers/{id}/{validate,preview,publish,disable,rollback}; GET list/status/balance | Schema, secret_ref, expected_version → masked config/status. Платная проверка не подразумевается |
| POST /api/v1/admin/routes; PUT /routes/{id}/draft; POST /routes/{id}/{preview,publish,rollback}; GET /models/{id}/capabilities; PUT /models/{id}/capabilities/draft; POST /models/{id}/capabilities/{preview,publish,rollback} | Category, bindings, version, schema → diff/published version; unsupported input отклоняется |
| POST /api/v1/admin/tariffs/{id}/{preview,publish,rollback} | Cost, unit, currency, markup, FX version → целочисленная retail price и diff; существующие quotes неизменны |
| GET /api/v1/admin/referral-policy; POST /referral-policy/{preview,publish} | Rate, trigger, basis, cutoff, version → effective policy/audit; параметры должны быть утверждены |
| GET/PUT /api/v1/admin/payment-gateways/{id}; GET/POST /presets | Enable, state, preset в минимальных единицах, order, version → новое меню; pending reconciliation продолжается |
| POST /api/v1/admin/manual-credit-targets/resolve; POST /manual-credits/{preview,confirm} | Lookup принимает текущий username либо Telegram ID, возвращает однозначный stable account ID и безопасный preview баланса либо not_found/ambiguous. Confirm: stable target ID, amount, unit, reason, revision, idempotency → receipt/ledger ID; никаких произвольных списаний |
| POST /api/v1/admin/legal/{kind}/{draft,preview,publish,rollback} | Kind, Markdown, expected_version → published hash/history; reconsent |
| GET/PUT /api/v1/admin/report-policy; POST /report-bans/{id}/{ban,unban} | Minutes, reason, revision → remaining time/scoped ban; существующие tickets сохранены |
| GET/PUT /api/v1/admin/notification-routes; POST /notification-routes/test | Event, group, topic, revision → delivery status; test target заранее разрешён |
| GET /api/v1/works; GET /works/{kind}/{id}; POST /quotes и /jobs — расширение существующего | Четыре типа, page_size/limit≤5; cursor/page индекс по ограниченному контракту, без запрета страниц>5; owner checks; транспортно-независимый generation service, один ledger |

Ответ новой сущности: stable ID, state, revision, updated_at, безопасная audit reference. Read list ограничен cursor/limit; не загружать всю историю. Preview фиксирует fingerprint payload и текущую версию. Повтор confirm с тем же ключом и payload возвращает прежний результат, с иным payload —409. Предметные данные, audit и event/outbox записываются атомарно; provider I/O выполняется вне денежной транзакции с durable dispatch identity. Secrets и лишние персональные данные исключаются из API/UI/logs.

VDS, upgrade, backup, ресурсы и preflight описаны в [CHANGE_MAP](CHANGE_MAP.md); выполнять эти действия автоматически в данной фазе нельзя.

## Детальные инженерные контракты DOC-DEEPENING-02

[CONTRACT_INDEX](CONTRACT_INDEX.md) раскрывает этот scope в Telegram UX, пользовательские/admin экраны, design system, backend/API/data и предметные контракты. Они конкретизируют существующие требования, не уменьшают22 направления/64 GAP/26 parent задач и не разрешают runtime. Полные предлагаемые routes/DTO и data constraints теперь задаются API_CONTRACTS/DATA_MODEL, а N10 выше сохраняется как обзор предыдущего этапа. TASKLIST владеет parents, ROADMAP — только child breakdown; TRACEABILITY подтверждает каждую исходную G-строку.

## DOC-FINALIZATION-03 — согласованный срез

Текущий scope22 SR/64 G/26 R1 родителей сохранён. Источники и протокол передачи: [исходный prompt](sources/DOC_FINALIZATION_03.md), [CONTRACT_INDEX DR01–15](CONTRACT_INDEX.md), [сведение findings](FINALIZATION_FINDINGS.md). Точные проекты интерфейсов теперь включают138 API: исходные126 плюс12 адресно обоснованных в findings и API_CONTRACTS; это не реализованные новые маршруты. ROADMAP сохраняет130 children; поправлены только пять конкретных зависимостей. Рекомендации и обязательные требования различаются в девяти карточках DECISIONS и182 записях параметров. На этой стадии нет разрешения реализации, merge, эксперимента или VDS.
