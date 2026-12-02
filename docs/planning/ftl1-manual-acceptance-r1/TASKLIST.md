# TASKLIST — FTL1-MANUAL-ACCEPTANCE-R1

Уровень **FUNCTIONAL_TEST**, фаза **MANUAL_ACCEPTANCE_CORRECTION**. Это итоговая предлагаемая декомпозиция документационного задания владельца от 02.12.2026; выполнение функциональных изменений не разрешено этим PR. Следующий шаг — ревью плана владельцем. Ни merge этого PR, ни реализация R1 автоматически не запускаются.

Baseline предметной сверки: `2f57ef221f765a61ee13f725582d05451b282b1a`. Предыдущие 81 задачи и приёмка PR116/117 сохраняются; новые R1-ID не получают MASTER-номеров и не меняют исторические completed_level. Старые связи ниже извлечены из canonical `docs/planning/completion-level-register.json`, это трассировка затрагиваемых функций, не повторное назначение старых задач.

## Уточнение PLAN-CLOSURE-01

Главный аудитор принял основу: PASS_PLAN_WITH_OPEN_DECISIONS; IMPLEMENTATION_AUTHORIZED=NO. Актуальные девять рекомендаций — [DECISIONS](DECISIONS.md). Подготовлен [launch-протокол](LAUNCH_EXPERIMENT.md), но не исполнен. [Первый batch](FIRST_IMPLEMENTATION_BATCH.md): R1-02/03/04/05/07; остальные задачи сохраняют зависимости и scope. Тестовые5% reward и100000 tokens manual limit,24ч/7дней/30дней/всё время, текст+изображения и три API templates — рекомендации до подтверждения владельцем, не runtime defaults.

## Как читать карточки и учитывать прогресс

Владельцы writer — **предлагаемые инженерные роли**, не заявление о реально работающих исполнителях или новых независимых аудиторах. Интегратор назначает конкретных исполнителей после утверждения плана. Оценка — диапазон инженерных дней одного исполнителя для реализации/профильной проверки при доступных решениях и окружении; не срок обещанной поставки, не оправдание сокращения требований. Интеграционные ожидания, owner response и native-device доступ в оценку не входят.

R1-01: **DOCUMENTATION_PREPARED_PENDING_OWNER_REVIEW** в рамках представленного пакета; утверждение решений и freeze будущей реализации ещё впереди. R1-02..R1-26: **NOT_STARTED** в этом пакете. Найденная реализация старого функционала отражена в [GAP_MATRIX](GAP_MATRIX.md), а не выдаётся за выполнение новых критериев. Ни один будущий тест в карточках не объявляется исполненным.

Документационный прогресс считают отдельно по поставленным артефактам/проверкам в общей точке навигации. Инженерный прогресс R1 после разрешения = сумма подтверждённых acceptance-критериев / число согласованных критериев ×100%; статус каждого критерия хранит exact HEAD/TREE и доказательство. Ручной прогресс = выполненные обязательные manual-сценарии / все обязательные manual-сценарии ×100%, дополнительно показывают PASS/FAIL/BLOCKED/NOT_RUN. Формальная приёмка — отдельный булев результат R1-26, не вывод из процента. Исторические81/81 не включают в знаменатель R1.

Все P1 обязательны для согласованного R1 FUNCTIONAL_TEST; P0 означает блокирующую зависимость/критическую гарантию, а не разрешение перенести P1 на STANDARD. Разрешение будущего live-теста/рассылки/платежа указывается отдельно с точным пределом. Пока этих разрешений нет, используют изолированный проверяемый fixture; его результат маркируется fixture, а native Telegram и работа VDS остаются отдельными проверками.

## Последовательность и безопасный параллелизм

| Пакет/волна | Что допускается параллельно после выполнения зависимостей | Условие перехода |
|---|---|---|
| W0 — план | R1-01: сверка и Draft PR | Явное утверждение владельцем плана и нужных owner decisions; точный future baseline |
| W1 — foundation | R1-02 auth experiment; R1-03 authority; R1-06 library; проект контрактов R1-12 | Подтверждённая launch-схема либо честный platform blocker; единый authority contract |
| W2 — доступ/оболочка | R1-04, R1-05, R1-07, R1-12 по их персональным зависимостям | Не одновременная запись общих transport-файлов; backend guards раньше UI |
| W3 — общие сервисы | R1-08 analytics; R1-13 aggregators; R1-14 catalogue; R1-19 gateways; R1-21 legal; R1-22 support | Event/DTO/authority seams и migration reservations согласованы |
| W4 — развитие | R1-09 после current consent; R1-15 pricing; R1-18 referrals; R1-20 manual credit; R1-23 notifications | Финансовые defaults/cutoff и message delivery semantics утверждены |
| W5 — клиенты | R1-10 polls, R1-11 broadcasts; R1-16 Telegram studios; R1-17 MiniApp studios | Стабильные общие схемы, реальные ответы сервисов; native/device gates |
| W6 — целостная поставка | R1-24 user walkthrough; R1-25 deployment preparation/разрешённый smoke | Все используемые сервисы готовы и документация сверена |
| W7 — приёмка | R1-26: регрессия, ручная приёмка, два независимых глобальных аудита | Отдельное разрешение общего merge; проверенные actual main/deploy |

Таблица волн ориентировочная; **жёсткие зависимости указаны в каждой карточке** и образуют DAG. Каждая задача начинается после своих зависимостей, не после абстрактного окончания всей волны. W3–W5 могут перекрываться по независимым seams. У R1-11 нет искусственной жёсткой зависимости от готового poll UI R1-10: общий контракт past-poll predicates фиксируется R1-09 совместно с R1-10, editor/queue идут параллельно. Для финальной проверки targeting по реальному сохранённому ответу требуется интеграционный результат R1-10; до него этот критерий R1-11 не PASS.

Общие файлы и writer locks:

| Общая область | Единственный writer на интеграционную волну | Кто передаёт изменения через согласованный patch/контракт |
|---|---|---|
| `src/elevenbot/telegram.py`, `navigation.py` | Telegram-интегратор | auth/authority/library/studios/communications/support владельцы |
| `miniapp/backend/web.py`, `miniapp/openapi.json` | HTTP/API-интегратор | domain-сервисы отдают DTO/методы/errors; routes не редактируются параллельно |
| `miniapp/frontend/app.js`, `style.css`, `index.html` | frontend-интегратор | отраслевые UI-задачи передают screen/controller patches после UI tokens |
| `core.py`, authority/admission/config | foundation-интегратор | роли/допуск/bootstrap оформляются до применения transport guards |
| pricing/Wallet/Ledger/referrals/topups | финансовый writer | R1-15/18/19/20 интегрируются последовательно по event/unit contracts |
| `broadcasts.py` и campaign schemas | communications writer | R1-09/10/11 используют один сегментатор и очередь |
| `migrations/*`, `database_setup.py` | schema-интегратор | номер и таблицы резервируются до реализации каждого domain patch |
| contracts/docs/runbooks/личные планы | docs-интегратор | все отраслевые задачи отдают обязательные документные изменения |

В исходном дереве 67 migration-файлов, последний числовой prefix 064. Это **не** означает, что будущая миграция получает номер 068 или что 065 уже зарезервирован: перед каждой будущей schema-волной сверяются актуальные файлы и резервируются уникальные номера/общие таблицы в журнале интегратора. В этом документационном PR миграции не создаются и номера не резервируются. Запрет destructive rewrite и сохранение старых checksums обязательны; baseline backup/upgrade/restore проверяют на будущей интегрированной ревизии.

## Карточки R1-01 — R1-26

### R1-01 — Зафиксировать предметную сверку и согласовать пакет

**Приоритет:** P0. **Статус:** DOCUMENTATION_PREPARED_PENDING_OWNER_REVIEW. **Зависимости:** нет. **Предлагаемый writer:** интегратор документации. **Оценка:** 2–4 инженерных дней.

**Цель, точный объём и изменения:** Сопоставить весь исходный пакет владельца с кодом; отделить наблюдения владельца на VDS от статического факта и непроверенного. Сохранить исходные материалы/референс, baseline, решения и измеримый план. Не объявлять синтетическую приёмку 27.11 доказательством нового UX.

**Файловая область:** Сейчас только docs/planning/ftl1-manual-acceptance-r1/*; исторический docs/planning/completion-level-register.json читается, не меняется. Новые структуры здесь являются предложениями для последующей реализации; не утверждается, что соответствующие routes/таблицы уже существуют.

**Проверяемый выход:** Шесть обязательных документов связаны общей навигацией, каждое направление владельца имеет gap/задачу/критерий; 26 ID без циклов; оригинальный референс доступен; Draft PR точного SHA/TREE. Выход этой фазы — готовность плана к ревью, не утверждение решений или готовность продукта.

**Необходимые тесты:** Проверки Markdown/ссылок; точные исторические номера из canonical register; сравнение changed paths, хешей исходного изображения и неизменности 81 исторических строк; проверка dependency DAG.

**Изменения документации:** SPEC.md, GAP_MATRIX.md, TASKLIST.md, DECISIONS.md, ACCEPTANCE.md, CHANGE_MAP.md и точка навигации пакета.

**Возможные блокеры/решения:** Отдельное утверждение владельцем перед реализацией; конкретные финансовые defaults и метод launch остаются OPEN, это не препятствие выпуску честного документационного плана. Актуальный статус решений — в [DECISIONS](DECISIONS.md); сценарии и доказательства — в [ACCEPTANCE](ACCEPTANCE.md).

**Связь с историческими задачами:**

- [Burn2288 #1 | MASTER #1 | IN-01] — Утвердить порядок интеграции и freeze SHA — FUNCTIONAL_TEST
- [Burn2288 #3 | MASTER #13 | IN-18] — Согласовать фундамент и план как отдельные docs PR — FUNCTIONAL_TEST
- [Burn2288 #33 | MASTER #72 | DC-01] — Устранить расхождения фундаментальных контрактов — FUNCTIONAL_TEST
- [Burn2288 #40 | MASTER #80 | AU-01] — Согласовать audit-artifacts lifecycle и schema gate — FUNCTIONAL_TEST

### R1-02 — Доказать безопасный однокликовый запуск двух приложений

**Приоритет:** P0. **Статус:** NOT_STARTED. **Зависимости:** R1-01. **Предлагаемый writer:** auth/backend. **Оценка:** 3–5 инженерных дней.

**Цель, точный объём и изменения:** Вначале минимальный эксперимент на разрешённых тестовых Telegram-клиентах: reply Приложение/Админ панель → подтверждённая личность без /miniapp/токена/второго клика. Зафиксировать поддерживаемый launch mode; затем общие серверные sessions с разными admin/user origins и revoke. Не выдавать простую замену web_app за доказанное решение.

**Файловая область:** src/elevenbot/telegram.py, config.py; miniapp/backend/web.py; miniapp/frontend/app.js; .env.example; compose.miniapp.yaml. Предлагаемые новые session/launch structures после выбора R1-D02. Новые структуры здесь являются предложениями для последующей реализации; не утверждается, что соответствующие routes/таблицы уже существуют.

**Проверяемый выход:** Два тестировщика и админ входят с новой и повторной сессией в один шаг; подпись/expiry/bot-user binding проверены backend; чужой URL и revoked admin не дают данные. Если Telegram не поддерживает требование — BLOCKED_PLATFORM_CONSTRAINT с воспроизведением и вариантами владельцу, не скрытый fallback.

**Необходимые тесты:** Android/Desktop, iOS при наличии: fresh/relaunch/copyURL; forged/expired initData, replay, origin/session confusion, browser без Telegram. Контрактные HTTP тесты дополняют native результат, не заменяют его.

**Изменения документации:** miniapp/README.md, miniapp/openapi.json, docs/operations/OP01_HTTPS_PREFLIGHT.md, DECISIONS.md: R1-D02.

**Возможные блокеры/решения:** R1-D02; реальные тестовые устройства/бот и допустимые HTTPS origins; admin.flowgen.jcmir.ru и ADMIN_MINIAPP_URL пока предложение. Никаких изменений BotFather/DNS в документационной фазе. Актуальный статус решений — в [DECISIONS](DECISIONS.md); сценарии и доказательства — в [ACCEPTANCE](ACCEPTANCE.md).

**Связь с историческими задачами:**

- [vankhu21 #14 | MASTER #20 | MA-01] — Принять существующую Mini App в Telegram по HTTPS — FUNCTIONAL_TEST
- [Burn2288 #37 | MASTER #77 | AP-01] — Описать существующий API OpenAPI 3.1 и auth errors — FUNCTIONAL_TEST
- [Burn2288 #28 | MASTER #66 | OP-01] — Подготовить закрытый HTTPS test endpoint Mini App — FUNCTIONAL_TEST

### R1-03 — Единая authority администраторов и защищённый Global_admin

**Приоритет:** P0. **Статус:** NOT_STARTED. **Зависимости:** R1-01. **Предлагаемый writer:** authority/backend. **Оценка:** 3–5 инженерных дней.

**Цель, точный объём и изменения:** Проект и реализация после утверждения: ключ Global_admin точного регистра, идемпотентный bootstrap в БД, равные рабочие права обычных админов, неизменность Global_admin; общий guard Telegram/HTTP. Старые D-04 ранги переводить по подтверждённому списку, не повышать ограниченные роли автоматически.

**Файловая область:** src/elevenbot/admin_authority.py, admin_access.py, telegram_operations.py, config.py, setup_service.py; miniapp/backend/web.py; .env.example; migrations/* — будущая additive миграция роли/аудита по резерву интегратора. Новые структуры здесь являются предложениями для последующей реализации; не утверждается, что соответствующие routes/таблицы уже существуют.

**Проверяемый выход:** Два обычных админа выполняют одинаковые операции; никто не снимает/удаляет Global_admin через UI/API/гонку; env смена после bootstrap не переносит его право. Revoke немедленен на обеих поверхностях; аудит actor/target/before/after неизменяем.

**Необходимые тесты:** Миграция всех 4 D-04 ролей; безмолвное повышение запрещено; concurrent delete/self-delete, revoked session, повтор bootstrap, invalid positive ID; restricted application-role PostgreSQL ACL.

**Изменения документации:** docs/planning/MEGA02_D04_DECISION.md и docs/contracts/README.md сохраняют историю с новым решением; admin runbook, OpenAPI; DECISIONS.md: R1-D01.

**Возможные блокеры/решения:** R1-D01 и подтверждённый migration roster; политика ADMIN_TELEGRAM_IDS, bootstrap/fail-safe и явной смены владельца. Смена владельца не входит в пакет. Актуальный статус решений — в [DECISIONS](DECISIONS.md); сценарии и доказательства — в [ACCEPTANCE](ACCEPTANCE.md).

**Связь с историческими задачами:**

- [Burn2288 #7 | MASTER #24 | AD-01] — Серверные admin roles, chooser и read-only обзор — FUNCTIONAL_TEST
- [vankhu21 #19 | MASTER #27 | TA-01] — Зафиксировать compatibility inventory Admin Edition — FUNCTIONAL_TEST
- [vankhu21 #20 | MASTER #28 | TA-02] — Сохранить Telegram admin при общих admin services — FUNCTIONAL_TEST
- [vankhu21 #37 | MASTER #63 | SE-03] — Независимая regression security двух клиентов — FUNCTIONAL_TEST

### R1-04 — Администраторы и тестировщики управляются без env-restart

**Приоритет:** P0. **Статус:** NOT_STARTED. **Зависимости:** R1-03. **Предлагаемый writer:** authority/backend. **Оценка:** 2–4 инженерных дней.

**Цель, точный объём и изменения:** Списки, поиск, пагинация и подтверждённое добавление/удаление по Telegram ID; username — только поиск текущей БД с показом ID. Допуск private/public отдельный от admin authority, migration PILOT_TELEGRAM_USER_IDS с аудитом и без повторного оживления удалённого допуска из env.

**Файловая область:** src/elevenbot/admission.py, admission_store.py, admin_authority.py, core.py, config.py; miniapp/backend/web.py, miniapp/frontend/app.js; будущие admission schema/API. Новые структуры здесь являются предложениями для последующей реализации; не утверждается, что соответствующие routes/таблицы уже существуют.

**Проверяемый выход:** Админ добавляет/удаляет тестировщика из UI без пересоздания контейнеров; исключённый теряет новые защищённые операции сразу, данные/кошелёк сохраняются; тестировщик не получает admin. Предварительное добавление ID не обещает доставку до /start.

**Необходимые тесты:** Дубликат/неверный ID, две одновременные операции, revoke HTTP+Telegram+old keyboard, restart, отсутствие восстановления из legacy env; поиск без username/по изменённому username.

**Изменения документации:** Admission/API/data contract, miniapp/README.md и deployment env transition; DECISIONS.md: R1-D01.

**Возможные блокеры/решения:** R1-D01, подтверждённые списки миграции и правило сохранения данных исключённого пользователя; UI shell подключается после R1-07, backend может идти раньше. Актуальный статус решений — в [DECISIONS](DECISIONS.md); сценарии и доказательства — в [ACCEPTANCE](ACCEPTANCE.md).

**Связь с историческими задачами:**

- [Burn2288 #7 | MASTER #24 | AD-01] — Серверные admin roles, chooser и read-only обзор — FUNCTIONAL_TEST
- [vankhu21 #11 | MASTER #17 | TG-01] — Перевести главное меню и Back без потери старых маршрутов — FUNCTIONAL_TEST
- [Burn2288 #4 | MASTER #14 | IN-19] — Синхронизировать и запустить целую принятую сборку — FUNCTIONAL_TEST

### R1-05 — Точное inline-дерево Telegram, GIF и reply-клавиатуры

**Приоритет:** P0. **Статус:** NOT_STARTED. **Зависимости:** R1-02, R1-03. **Предлагаемый writer:** Telegram UI. **Оценка:** 3–5 инженерных дней.

**Цель, точный объём и изменения:** Реализовать только утверждённые верхние разделы и ряды; библиотека внутри студии, Back к непосредственному родителю с состоянием. Сохранить существующий animation asset после подтверждения владельцем при расхождении названия GIF/MP4/PNG; native success/primary/danger с честным fallback. Reply: 1 кнопка пользователю, 2 админу.

**Файловая область:** src/elevenbot/telegram.py, navigation.py, interaction.py, task_launch.py; существующие welcome.png и darkflow-energy-strip-1200x80-2x.mp4 читаются/сохраняются; tests/test_navigation.py, test_ui.py. Новые структуры здесь являются предложениями для последующей реализации; не утверждается, что соответствующие routes/таблицы уже существуют.

**Проверяемый выход:** Дерево/порядок/цвета совпадают SPEC; обычный пользователь видит лишь Приложение, админ дополнительно Админ панель; stale callbacks не обходят authority. /start и /menu возвращают домой, но команды не нужны для переходов. Чат не засоряется при смене media/text.

**Необходимые тесты:** Сериализация aiogram3.31.0, native цвет/fallback Android/Desktop/iOS при наличии; все Back, повторный callback, media edit failure, revoke старой клавиатуры, restore страницы.

**Изменения документации:** Navigation contract, Telegram UX runbook и tests map; miniapp/README.md для новых launch инструкций; DECISIONS.md: R1-D02/R1-D03.

**Возможные блокеры/решения:** R1-D02, уточнение текущего главного asset и предлагаемых дополнительных подменю R1-D03. Цвет не обещается всем версиям Telegram без проверки. Актуальный статус решений — в [DECISIONS](DECISIONS.md); сценарии и доказательства — в [ACCEPTANCE](ACCEPTANCE.md).

**Связь с историческими задачами:**

- [vankhu21 #11 | MASTER #17 | TG-01] — Перевести главное меню и Back без потери старых маршрутов — FUNCTIONAL_TEST
- [vankhu21 #12 | MASTER #18 | TG-02] — Подключить документы и текущий consent к Telegram UX — FUNCTIONAL_TEST
- [vankhu21 #14 | MASTER #20 | MA-01] — Принять существующую Mini App в Telegram по HTTPS — FUNCTIONAL_TEST

### R1-06 — Библиотека четырёх типов с исходной ценой и повтором

**Приоритет:** P0. **Статус:** NOT_STARTED. **Зависимости:** R1-01. **Предлагаемый writer:** library/shared services. **Оценка:** 3–5 инженерных дней.

**Цель, точный объём и изменения:** Общий projection существующих image/video/speech/music records; категоризация, максимум 5 работ на страницу, prompt+историческая цена/тип финансирования. Полная карточка, просмотр/скачивание и повтор как новый draft с новым quote, не скрытая генерация.

**Файловая область:** src/elevenbot/library.py, media_delivery.py, core.py, telegram.py; miniapp/backend/web.py, miniapp/frontend/app.js; tests/test_ml03_pages.py, test_library_projection.py; возможное additive settlement snapshot поле по проверке legacy источников. Новые структуры здесь являются предложениями для последующей реализации; не утверждается, что соответствующие routes/таблицы уже существуют.

**Проверяемый выход:** 0/1/5/6/10/11 работ каждого типа имеют стабильный newest-first ID tie-breaker, Back возвращает страницу; quote/settlement дают исходную цену. Free=0/Бесплатно, grant=Грант, unknown=Цена неизвестна; прошлое не пересчитывается сегодняшним тарифом. Чужой ID закрыт.

**Необходимые тесты:** Два аккаунта, 5/6 boundary, grapheme truncation по принятому лимиту, emojis, unknown legacy, paid/grant/free, media unavailable, view без dispatch, repeat с новым quote и restart downloads.

**Изменения документации:** Library DTO/owned-media OpenAPI, data lineage settlement, Telegram/MiniApp guide; DECISIONS.md: R1-D03.

**Возможные блокеры/решения:** R1-D03 для 32 графем; надёжные источники исторических цен. Нет оснований восстанавливать отсутствующие суммы нулём. Актуальный статус решений — в [DECISIONS](DECISIONS.md); сценарии и доказательства — в [ACCEPTANCE](ACCEPTANCE.md).

**Связь с историческими задачами:**

- [Burn2288 #18 | MASTER #47 | ML-01] — Доказать сохранность image и восстановление доставки — FUNCTIONAL_TEST
- [Burn2288 #19 | MASTER #48 | ML-02] — Общий LibraryItem для всех сохранённых типов — FUNCTIONAL_TEST
- [vankhu21 #30 | MASTER #49 | ML-03] — Пять строк Telegram и карточки Mini App — FUNCTIONAL_TEST
- [Burn2288 #39 | MASTER #79 | AP-03] — Owned job status, list и cancel API — FUNCTIONAL_TEST

### R1-07 — Единый UI kit и отдельные user/admin поверхности

**Приоритет:** P0. **Статус:** NOT_STARTED. **Зависимости:** R1-02, R1-03. **Предлагаемый writer:** frontend shell. **Оценка:** 3–5 инженерных дней.

**Цель, точный объём и изменения:** Перенести визуальные свойства оригинального референса в design tokens и работающую responsive оболочку; admin dashboard/разделы по SPEC, user home со своими 5 разделами. Разные origins/routes/session scopes с общей серверной моделью. Не переносить демонстрационные цифры/чужой branding.

**Файловая область:** miniapp/frontend/index.html, style.css, app.js, assets/*; miniapp/backend/web.py static route/origin handling; miniapp/tests/admin_ui.test.cjs. Предлагаемый shared shell модуль без нового backend/DB. Новые структуры здесь являются предложениями для последующей реализации; не утверждается, что соответствующие routes/таблицы уже существуют.

**Проверяемый выход:** 320/360/390/430px и Desktop без горизонтального скролла; safe areas, контраст/focus; loading/empty/error/disabled/retry для всех skeleton routes; каждый активный раздел связан с реальным API или явно ещё недоступен. Отзыв роли закрывает admin данные.

**Необходимые тесты:** Viewport sweep, Telegram theme/backbutton, keyboard navigation, network errors/401/403/empty; visual comparison к исходному WebP, настоящее native launch отдельно R1-02.

**Изменения документации:** Design tokens/экранная карта в SPEC; miniapp/README.md; accessibility/visual acceptance; DECISIONS.md: R1-D03.

**Возможные блокеры/решения:** R1-D02 и R1-D03: admin origin, footer, дополнительные подменю/theme. Экранные stub не являются завершением отраслевых задач 08–24. Актуальный статус решений — в [DECISIONS](DECISIONS.md); сценарии и доказательства — в [ACCEPTANCE](ACCEPTANCE.md).

**Связь с историческими задачами:**

- [vankhu21 #17 | MASTER #23 | MA-04] — Довести пользовательский parity и доступность — FUNCTIONAL_TEST
- [vankhu21 #18 | MASTER #26 | AD-03] — Графические admin экраны по общему API — FUNCTIONAL_TEST

### R1-08 — Статистика аудитории и событий из реальных данных

**Приоритет:** P1. **Статус:** NOT_STARTED. **Зависимости:** R1-03, R1-07. **Предлагаемый writer:** analytics/backend. **Оценка:** 3–5 инженерных дней.

**Цель, точный объём и изменения:** Общий meaningful-event contract, дедуп bot/MiniApp identity; bounded SQL для аудитории/consent/new/active/paying, DAU и генераций/платежей по каналам. График, период/timezone/as-of, comparable previous period; test/manual отделены от real.

**Файловая область:** src/elevenbot/operations_read_model.py, job_timeline.py, aggregate.py; miniapp/backend/web.py, miniapp/frontend/app.js; новые additive event/aggregate storage только после инвентаризации. Новые структуры здесь являются предложениями для последующей реализации; не утверждается, что соответствующие routes/таблицы уже существуют.

**Проверяемый выход:** Контролируемый набор исходных записей даёт пересчитываемые цифры 7/30 дней; polling не создаёт активность; один человек в двух клиентах считается один. Нулевая база даёт н/д, пустая/ошибочная БД не демонстрационные числа. Запросы ограничены для VDS.

**Необходимые тесты:** Timezone/day boundary, unique union, no events/zero previous, reversed/test/manual topups, status counts, bounded query plans; SQL expected totals по известным fixtures.

**Изменения документации:** Event definitions/data/API contract, metric glossary и dashboard runbook; DECISIONS.md: R1-D06.

**Возможные блокеры/решения:** R1-D06: meaningful events/timezone/windows. Не выдумывать исторические события; появление новых метрик может начать отсчёт после cutover. Актуальный статус решений — в [DECISIONS](DECISIONS.md); сценарии и доказательства — в [ACCEPTANCE](ACCEPTANCE.md).

**Связь с историческими задачами:**

- [Burn2288 #31 | MASTER #69 | OB-01] — Единая safe timeline job и provider request — FUNCTIONAL_TEST
- [Burn2288 #32 | MASTER #70 | OB-02] — Операционный и финансовый read API — FUNCTIONAL_TEST
- [vankhu21 #39 | MASTER #71 | OB-03] — Dashboard отчётов и управляемые incident alerts — FUNCTIONAL_TEST

### R1-09 — Общий сегментатор и долговечная очередь коммуникаций

**Приоритет:** P0. **Статус:** NOT_STARTED. **Зависимости:** R1-03, R1-04, R1-21. **Предлагаемый writer:** communications/backend. **Оценка:** 3–5 инженерных дней.

**Цель, точный объём и изменения:** Расширить существующий Broadcasts, не дублировать очередь: predicates consent/current admission/reachability, paid-topup и past-poll answers с явными ANY/ALL. Аудитория preview/count/frozen snapshot и повторная проверка exclusions перед send. Безопасный retry/rate limit/stop/outcome unknown.

**Файловая область:** src/elevenbot/broadcasts.py, consent.py, admission.py, telegram.py; miniapp/backend/web.py; будущие campaign recipient/segment/poll-answer schemas; tests/test_broadcasts.py. Новые структуры здесь являются предложениями для последующей реализации; не утверждается, что соответствующие routes/таблицы уже существуют.

**Проверяемый выход:** Каждый recipient/этап не дублируется; blocked/unstarted/revoked/obsolete-consent исключены. RetryAfter соблюдается; unknown API outcome не превращается в повторную массовую отправку; restart/stop корректны. Общие правила доступны polls и broadcasts.

**Необходимые тесты:** ANY/ALL truth table, dedup overlap, consent change после snapshot, role revoke, blocked bot, retry safe/unknown, concurrent workers, crash/restart и stop; не более разрешённых test recipients.

**Изменения документации:** Campaign/segment/reachability contract, queue lifecycle/операционные лимиты, OpenAPI; DECISIONS.md: R1-D06/R1-D08.

**Возможные блокеры/решения:** R1-D06/R1-D08 и согласие communication policy. R1-21 — жёсткая зависимость current consent; schema полей опросов согласуется заранее с R1-10, без ожидания готового poll UI. Актуальный статус решений — в [DECISIONS](DECISIONS.md); сценарии и доказательства — в [ACCEPTANCE](ACCEPTANCE.md).

**Связь с историческими задачами:**

- [vankhu21 #19 | MASTER #27 | TA-01] — Зафиксировать compatibility inventory Admin Edition — FUNCTIONAL_TEST
- [vankhu21 #20 | MASTER #28 | TA-02] — Сохранить Telegram admin при общих admin services — FUNCTIONAL_TEST
- [Burn2288 #23 | MASTER #58 | SL-01] — Общее versioned consent и юридические MD — FUNCTIONAL_TEST
- [Burn2288 #14 | MASTER #37 | JO-02] — Bounded queue, fairness, cancellation и shutdown — FUNCTIONAL_TEST

### R1-10 — Нативные опросы, ответы и сегменты по прошлым ответам

**Приоритет:** P1. **Статус:** NOT_STARTED. **Зависимости:** R1-07, R1-09. **Предлагаемый writer:** communications polls. **Оценка:** 3–5 инженерных дней.

**Цель, точный объём и изменения:** Конструктор draft→filter→count→self-preview→confirm→queue→history; nonanonymous ordinary poll для персонального targeting, supported single/multiple answer. Собственные poll_answer updates сохраняют latest answers/retractions/closure, mapping options и message/poll IDs.

**Файловая область:** src/elevenbot/telegram.py, broadcasts.py; miniapp/backend/web.py, miniapp/frontend/app.js; предлагаемый poll service/storage; tests/test_broadcasts.py плюс новые poll tests. Новые структуры здесь являются предложениями для последующей реализации; не утверждается, что соответствующие routes/таблицы уже существуют.

**Проверяемый выход:** Из старого опроса выбирается конкретный ответ для новой аудитории; история показывает delivered/voters/participation и option shares, multi totals>100% объяснены. Анонимные ответы не используются как персональные. Copy создаёт новый draft, не повтор send.

**Необходимые тесты:** Два тестовых получателя, re-vote/retract/multi answers, duplicate update, unknown poll, option mapping, restart, vote после close; native Telegram poll, не картинка опроса.

**Изменения документации:** Poll API/event schema, Telegram limits/version, segment contract и user privacy notice; DECISIONS.md: R1-D06.

**Возможные блокеры/решения:** Поддержка Bot API в используемой библиотеке, разрешённые тестовые получатели и R1-D06. Расписание/экспорт не обязательны, рабочая история обязательна. Актуальный статус решений — в [DECISIONS](DECISIONS.md); сценарии и доказательства — в [ACCEPTANCE](ACCEPTANCE.md).

**Связь с историческими задачами:**

- [vankhu21 #19 | MASTER #27 | TA-01] — Зафиксировать compatibility inventory Admin Edition — FUNCTIONAL_TEST
- [vankhu21 #39 | MASTER #71 | OB-03] — Dashboard отчётов и управляемые incident alerts — FUNCTIONAL_TEST

### R1-11 — Рассылки: media/buttons preview, история и измеримые клики

**Приоритет:** P1. **Статус:** NOT_STARTED. **Зависимости:** R1-07, R1-09. **Предлагаемый writer:** communications broadcasts. **Оценка:** 3–5 инженерных дней.

**Цель, точный объём и изменения:** UI конструктора текста/безопасного форматирования, фото/видео/альбома, captions и buttons со style; расширить текущую одиночную медиа- доставку. Альбом и клавиатура — явно показанное в preview сопроводительное сообщение. Сохранить drafts, аудит send и click attribution без open redirect.

**Файловая область:** src/elevenbot/broadcasts.py, telegram.py; miniapp/backend/web.py, miniapp/frontend/app.js; новые click/step events при необходимости; tests/test_broadcasts.py. Новые структуры здесь являются предложениями для последующей реализации; не утверждается, что соответствующие routes/таблицы уже существуют.

**Проверяемый выход:** Preview отправляется себе; история сохраняет точную версию контента/аудитории и API-accepted доставки, не read receipts. Poll answer filters используют общую схему; total/unique clicks и CTR показывают определённую измеримость, block events лишь корреляцию за окно. Stop и partial album failure видимы.

**Необходимые тесты:** Два test recipients, malformed URL/entities/media limits, caption/album companion partialfail, safe redirect, replay click uniqueness, unknown delivery без retry storm, pause/restart. Для выбора фактического старого poll answer интеграционная проверка требует R1-10.

**Изменения документации:** Campaign DTO/button contract, отслеживание кликов и приватность, UI guide, operator runbook; DECISIONS.md: R1-D06/R1-D08.

**Возможные блокеры/решения:** R1-D06/R1-D08; массовая отправка запрещена без отдельного разрешения. R1-10 не блокирует реализацию generic editor/queue, но блокирует финальную проверку функции past-poll targeting. Актуальный статус решений — в [DECISIONS](DECISIONS.md); сценарии и доказательства — в [ACCEPTANCE](ACCEPTANCE.md).

**Связь с историческими задачами:**

- [vankhu21 #19 | MASTER #27 | TA-01] — Зафиксировать compatibility inventory Admin Edition — FUNCTIONAL_TEST
- [vankhu21 #20 | MASTER #28 | TA-02] — Сохранить Telegram admin при общих admin services — FUNCTIONAL_TEST
- [vankhu21 #39 | MASTER #71 | OB-03] — Dashboard отчётов и управляемые incident alerts — FUNCTIONAL_TEST

### R1-12 — Безопасный декларативный конструктор API и registry lifecycle

**Приоритет:** P0. **Статус:** NOT_STARTED. **Зависимости:** R1-01, R1-03. **Предлагаемый writer:** provider/backend. **Оценка:** 5–8 инженерных дней.

**Цель, точный объём и изменения:** Инвентаризировать existing CLODEX/AnyModel/fal adapter seams; добавить versioned declarative template с auth secret-ref, catalogue/balance maps, sync/async create/poll и ошибками. Validate→read-only preview→fixture→publish/disable/rollback. Несовместимый API=NEEDS_ADAPTER, не произвольный код.

**Файловая область:** src/elevenbot/provider_manifest.py, provider_lifecycle.py, providers.py, discovery.py, provider_execution.py, anymodel.py, fal.py; будущие durable registry/template records, egress guard и secret reference service. Новые структуры здесь являются предложениями для последующей реализации; не утверждается, что соответствующие routes/таблицы уже существуют.

**Проверяемый выход:** Один типовой шаблон проходит fixture create/poll/result и version rollback; штатные adapters сохранены. SSRF запрещает localhost/private/linklocal/metadata/DNS rebind/unsafe redirects/file URLs; секрет не возвращается клиенту. Lifecycle durable и влияет на новые dispatch, не только process-local metadata.

**Необходимые тесты:** JSON/multipart mapping, schema limits, unknown outcome, timeout/body bounds, injection, redirects/DNS variants, masked secrets/logs, без платных вызовов для read-only check, migration/restart.

**Изменения документации:** Provider manifest/execution/credential contract, SSRF policy, API schema, README adapters и runbook; DECISIONS.md: R1-D09.

**Возможные блокеры/решения:** R1-D09: минимальный согласованный шаблон, credential-store/egress policy. Не обещать универсальное подключение любого API без adapter. Актуальный статус решений — в [DECISIONS](DECISIONS.md); сценарии и доказательства — в [ACCEPTANCE](ACCEPTANCE.md).

**Связь с историческими задачами:**

- [Burn2288 #9 | MASTER #29 | PR-01] — Расширить existing registry нормализованным manifest — FUNCTIONAL_TEST
- [Burn2288 #10 | MASTER #30 | PR-02] — Версии, health, staging и rollback провайдера — FUNCTIONAL_TEST
- [Burn2288 #11 | MASTER #31 | PR-03] — Сверить live capability каждого включаемого адаптера — FUNCTIONAL_TEST

### R1-13 — Подключённые агрегаторы и их read-only балансы

**Приоритет:** P1. **Статус:** NOT_STARTED. **Зависимости:** R1-07, R1-12. **Предлагаемый writer:** provider/frontend. **Оценка:** 2–4 инженерных дней.

**Цель, точный объём и изменения:** Список икарточка агрегатора: enabled/draft/error/disabled, модели/операции, timestamps и masked credential. Actions проверить read-only, catalogue refresh, draft edit/publish, disable/archive/history. Единица и timestamp баланс-показателя обязательны.

**Файловая область:** src/elevenbot/discovery.py, provider_lifecycle.py, operations_read_model.py; miniapp/backend/web.py, miniapp/frontend/app.js; существующие adapters +capability balance. Новые структуры здесь являются предложениями для последующей реализации; не утверждается, что соответствующие routes/таблицы уже существуют.

**Проверяемый выход:** unsupported/stale/unavailable/0 различимы; отключение не удаляет ссылки из старых jobs/media. Проверка не создаёт платных генераций; UI permissions в backend, одновременнаяправка конфликтует по version.

**Необходимые тесты:** Нет endpoint баланса, stale cache, auth fail without secret, disable при active job, history remains, read-only request fixtures и SSRFrejection.

**Изменения документации:** Aggregator read DTO/OpenAPI, balance freshness/capabilities иоперационная инструкция; DECISIONS.md: R1-D09.

**Возможные блокеры/решения:** Реальные balance/catalogue endpoints различаются по provider; неподдерживаемый balance честно unsupported, не ноль. Актуальный статус решений — в [DECISIONS](DECISIONS.md); сценарии и доказательства — в [ACCEPTANCE](ACCEPTANCE.md).

**Связь с историческими задачами:**

- [Burn2288 #10 | MASTER #30 | PR-02] — Версии, health, staging и rollback провайдера — FUNCTIONAL_TEST
- [Burn2288 #32 | MASTER #70 | OB-02] — Операционный и финансовый read API — FUNCTIONAL_TEST

### R1-14 — Versioned category/model/provider routing и capabilities

**Приоритет:** P0. **Статус:** NOT_STARTED. **Зависимости:** R1-12. **Предлагаемый writer:** catalogue/backend. **Оценка:** 4–6 инженерных дней.

**Цель, точный объём и изменения:** Один каталог со стабильным ID модели и привязкой к поставщику: активность, порядок, переключатели четырёх категорий, режимы входов/выходов и серверные схемы параметров. Preview, публикация, откат, аудит и контроль версии. В задании сохраняется версия маршрута и возможностей модели; другой маршрут допустим только до достоверной отправки исходного запроса.

**Файловая область:** `src/elevenbot/model_capabilities.py`, `speech_capabilities.py`, `model_policy.py`, `model_visibility.py`, `providers.py`, `provider_execution.py`, `submission.py`, `task_launch.py`; `miniapp/backend/web.py`. Новые версии маршрутов и их миграции — предложение для последующей реализации.

**Проверяемый выход:** Одинаковые отображаемые названия разных поставщиков не сливаются в одну модель. UI строит только подтверждённые контрактом поля. Выключение студии или модели отвергает новый запуск до резервирования средств в обоих клиентах. Старые работы доступны, активные задания сохраняют исходные условия. Неизвестный результат отправки не вызывает повторную платную генерацию у другого поставщика.

**Необходимые тесты:** Конфликт версий и откат; неверные диапазоны, MIME, число файлов и сочетания входов; подмена параметров; совпадающие имена моделей; выключение одновременно с подтверждением; безопасный fallback до отправки и запрет после неизвестного результата.

**Изменения документации:** Контракты каталога, возможностей модели и снимка маршрута; OpenAPI; инструкция админки; DECISIONS.md: R1-D04/R1-D09.

**Возможные блокеры/решения:** Подтверждённые контракты возможностей провайдера, а не произвольное пожелание в UI. Выбор пользователем или приоритет маршрутов и политика активных заданий определяются R1-D04. Актуальный статус решений — в [DECISIONS](DECISIONS.md); сценарии и доказательства — в [ACCEPTANCE](ACCEPTANCE.md).

**Связь с историческими задачами:**

- [Burn2288 #12 | MASTER #32 | MC-01] — Версионировать модель и capabilities без второго каталога — FUNCTIONAL_TEST
- [vankhu21 #21 | MASTER #33 | MC-02] — Общие карточки и schema-driven параметры каталога — FUNCTIONAL_TEST
- [Burn2288 #13 | MASTER #36 | JO-01] — Доказать topology и закрыть missing lease/fencing — FUNCTIONAL_TEST
- [Burn2288 #8 | MASTER #25 | AD-02] — Одна typed settings-мутация с аудитом и rollback — FUNCTIONAL_TEST

### R1-15 — Versioned наценки, единицы и immutable quote

**Приоритет:** P0. **Статус:** NOT_STARTED. **Зависимости:** R1-14. **Предлагаемый writer:** finance/pricing. **Оценка:** 4–6 инженерных дней.

**Цель, точный объём и изменения:** Расширить узкий срез FLUX D-02 в согласованную тарификацию модели/операции: себестоимость и её единица/валюта → нормализация → наценка в basis points → розничная цена в целой единице кошелька. Preview, публикация и откат новой версией, контроль конкурентных правок и аудит. Старые quote и расчёты неизменны. D-03 не считать разрешением новых компенсаций.

**Файловая область:** `src/elevenbot/pricing.py`, `tariff_admin.py`, `fixture_tariff.py`, `clodex_pricing.py`, `anymodel_pricing.py`, `task_wallet.py`; `miniapp/backend/web.py`; `tests/test_fixture_tariff_roundtrip.py`. Будущие миграции версий цен резервируются отдельно.

**Проверяемый выход:** Показаны базовая цена, единица, наценка, розничная цена и версия. Неизвестная себестоимость блокирует платный quote, а не становится нулём. Оба клиента используют один серверный расчёт. Публикация влияет только на новые quote; повтор запроса не удваивает reserve/capture. Откат создаёт новую версию, не переписывает старую.

**Необходимые тесты:** Целочисленное округление и переполнение, валютная конверсия и границы, старый quote, подмена цены, нехватка баланса, конкурентная публикация/отзыв роли, регрессия2→3→2, неизменность старых invoice, refund и release.

**Изменения документации:** C-015/Wallet, таблица единиц и округления, OpenAPI и инструкция аудита цен; DECISIONS.md: R1-D04.

**Возможные блокеры/решения:** R1-D04: источник курса, преобразование единиц, пределы наценки и допустимость отрицательной, правило округления. Реальные цены и платные тесты требуют отдельного бюджета и разрешения. Актуальный статус решений — в [DECISIONS](DECISIONS.md); сценарии и доказательства — в [ACCEPTANCE](ACCEPTANCE.md).

**Связь с историческими задачами:**

- [vankhu21 #22 | MASTER #34 | PC-01] — Уточнить токены, XTR, RUB и immutable quote — FUNCTIONAL_TEST
- [vankhu21 #23 | MASTER #35 | PC-02] — Preview и publish versioned тарифов — FUNCTIONAL_TEST
- [vankhu21 #31 | MASTER #50 | WL-01] — Проверить атомарный reserve/capture/release/refund — FUNCTIONAL_TEST

### R1-16 — Четыре Telegram-студии по общей серверной схеме

**Приоритет:** P0. **Статус:** NOT_STARTED. **Зависимости:** R1-05, R1-14, R1-15. **Предлагаемый writer:** Telegram studios. **Оценка:** 4–7 инженерных дней.

**Цель, точный объём и изменения:** Фото, видео, озвучка и музыка проходят общий путь: категория → карточка модели → prompt/файлы/параметры → серверная проверка → quote → подтверждение/отмена → статус → результат и библиотека. Входы формы выводятся из схемы возможностей; нельзя навязывать всем категориям одного поставщика. Используются общий жизненный цикл и кошелёк.

**Файловая область:** `src/elevenbot/telegram.py`, `task_launch.py`, `submission.py`, `task_receipts.py`, `media_delivery.py`, `anymodel_image_jobs.py`, `video.py`, `anymodel_speech.py`, `clodex_music.py`; `tests/test_process_e2e.py`.

**Проверяемый выход:** Во всех четырёх студиях до подтверждения видны модель, единица тарификации, стоимость и баланс. Изменение формы делает старый quote неприменимым. Повтор подтверждения не создаёт вторую отправку или списание. Ошибка, отмена и неизвестный ответ понятны пользователю. Выключенный маршрут не списывает деньги; результат можно открыть и скачать.

**Необходимые тесты:** Положительные и отрицательные входы четырёх студий; MIME, размер и количество файлов; повтор callback; гонка отмены; недостаточный баланс; неизвестный ответ провайдера; сохранность после рестарта; доступ к своему медиа. Только разрешённые fixtures и гранты, без платных внешних вызовов.

**Изменения документации:** Сценарии Telegram-студий, общие контракты заданий/отмены/расчётов, инструкции провайдеров; ACCEPTANCE.md: матрица восьми маршрутов.

**Возможные блокеры/решения:** R1-D04/R1-D09, подтверждённые возможности моделей и R1-15. Live-тесты разрешаются отдельно; музыкальный грантовый пилот не выдаётся за платный пользовательский сценарий. Актуальный статус решений — в [DECISIONS](DECISIONS.md); сценарии и доказательства — в [ACCEPTANCE](ACCEPTANCE.md).

**Связь с историческими задачами:**

- [vankhu21 #24 | MASTER #39 | IM-01] — Повторить штатный image путь с ordinary user — FUNCTIONAL_TEST
- [vankhu21 #25 | MASTER #40 | IM-02] — Три live изображения и временный отказ — FUNCTIONAL_TEST
- [vankhu21 #26 | MASTER #41 | VI-01] — Согласовать video create/poll и финальный расчёт — FUNCTIONAL_TEST
- [vankhu21 #27 | MASTER #42 | VI-02] — Video формы двух клиентов и разрешённая приёмка — FUNCTIONAL_TEST
- [Burn2288 #16 | MASTER #43 | VO-01] — Нормализовать существующие TTS голоса и units — FUNCTIONAL_TEST
- [vankhu21 #28 | MASTER #44 | VO-02] — Voice UI и E2E двух клиентов — FUNCTIONAL_TEST
- [Burn2288 #17 | MASTER #45 | MU-01] — Свести CLODEX/Fal music в общий lifecycle — FUNCTIONAL_TEST
- [vankhu21 #29 | MASTER #46 | MU-02] — Music UI, library и разрешённый live proof — FUNCTIONAL_TEST
- [Burn2288 #15 | MASTER #38 | JO-03] — Единый job projection и состояния четырёх типов — FUNCTIONAL_TEST

### R1-17 — Пользовательские Mini App студии и библиотека с parity

**Приоритет:** P0. **Статус:** NOT_STARTED. **Зависимости:** R1-02, R1-06, R1-07, R1-14, R1-15. **Предлагаемый writer:** MiniApp studios. **Оценка:** 4–7 инженерных дней.

**Цель, точный объём и изменения:** Полноценные карточки моделей, динамические формы, загрузка допустимых файлов, quote, статус, отмена, результат и библиотека четырёх типов на общем backend. Данные и правила маршрутов/цен совпадают с Telegram. При истечении сессии нет утечки данных; Back восстанавливает черновик без повторной оплаты.

**Файловая область:** `miniapp/frontend/app.js`, `style.css`, `index.html`; `miniapp/backend/web.py`, `image_commands.py`; `miniapp/openapi.json`; `miniapp/tests/works_ui.test.cjs` и HTTP-тесты.

**Проверяемый выход:** Все четыре студии дают конечный сценарий quote/confirm → job → сохранённый результат → авторизованное скачивание. Проверены loading, empty, ready, error, disabled и retry. При ошибке API нет фиктивного профиля или баланса. На 320–430 CSS px и Desktop нет горизонтального скролла; native Back безопасен.

**Необходимые тесты:** Матрица4×2 совместно с R1-16; два аккаунта и чужой ID; схема файлов; подмена цены; отмена и повтор; истёкшая сессия; изменение роли/допуска; адаптивность, Telegram-переходы и сохранность после рестарта.

**Изменения документации:** `miniapp/README.md`, OpenAPI и общие контракты каталога, заданий и библиотеки; ACCEPTANCE.md: перечень экранов.

**Возможные блокеры/решения:** R1-D02 и подтверждённые возможности моделей. Готовность доказывает серверный результат, не наличие HTML-карточки. Native-вход Telegram не заменяется fixture-прогоном Chromium. Актуальный статус решений — в [DECISIONS](DECISIONS.md); сценарии и доказательства — в [ACCEPTANCE](ACCEPTANCE.md).

**Связь с историческими задачами:**

- [vankhu21 #15 | MASTER #21 | MA-02] — Форма image quote и явное подтверждение — FUNCTIONAL_TEST
- [vankhu21 #16 | MASTER #22 | MA-03] — Карточка job и безопасная отмена — FUNCTIONAL_TEST
- [vankhu21 #17 | MASTER #23 | MA-04] — Довести пользовательский parity и доступность — FUNCTIONAL_TEST
- [Burn2288 #38 | MASTER #78 | AP-02] — Transport-neutral quote и image job command — FUNCTIONAL_TEST
- [Burn2288 #39 | MASTER #79 | AP-03] — Owned job status, list и cancel API — FUNCTIONAL_TEST
- [vankhu21 #38 | MASTER #65 | TQ-02] — Сквозная parity/regression matrix четырёх студий — FUNCTIONAL_TEST

### R1-18 — Реферальные начисления по eligible top-up

**Приоритет:** P0. **Статус:** NOT_STARTED. **Зависимости:** R1-01, R1-03, R1-19. **Предлагаемый writer:** finance/referrals. **Оценка:** 4–7 инженерных дней.

**Цель, точный объём и изменения:** Версионированный переход D-07/C-011 от eligible PAID capture к подтверждённому пополнению. Сохранить неизменяемую атрибуцию, историю и долг. Зафиксировать источник, версию, ставку, момент перехода и исключения тестовых/ручных/промо/реферальных кредитов. Одно событие создаёт одну награду; возврат вызывает согласованное сторно.

**Файловая область:** `src/elevenbot/referrals.py`, `referral_reward_policy.py`, `referral_rewards.py`, `topups.py`, `reconciliation.py`, `task_wallet.py`; `tests/test_rf02_policy.py`, `test_ft022_referrals.py`. Будущая additive миграция хранит версию политики и происхождение события.

**Проверяемый выход:** Один подтверждённый eligible credit создаёт одну награду по принятой базе и ставке. Исторические capture-награды не пересчитываются. Одно экономическое событие не награждается повторно старым и новым обработчиком. Смена ставки перспективна; долг и сторно не отнимают купленные средства произвольно. Источник и статус понятны в обоих клиентах.

**Необходимые тесты:** Повтор webhook/credit, переход через cutoff, самореферал, исключение ручного/тестового начисления, нулевая/новая ставка, частичный и полный refund с округлением, старый долг, гонка зачисления/возврата, миграция и рестарт.

**Изменения документации:** Новая версия C-011 рядом с исторической v1; контракты событий и ledger; условия в клиентах; DECISIONS.md: R1-D05.

**Возможные блокеры/решения:** R1-D05: ставка, база, момент снимка, cutoff, частичный возврат и долг. Ни5% от capture, ни 5% от пополнения не становятся default молча. Актуальный статус решений — в [DECISIONS](DECISIONS.md); сценарии и доказательства — в [ACCEPTANCE](ACCEPTANCE.md).

**Связь с историческими задачами:**

- [Burn2288 #21 | MASTER #55 | RF-01] — Адаптировать immutable attribution из донора — FUNCTIONAL_TEST
- [Burn2288 #22 | MASTER #56 | RF-02] — Rewards на capture и reversal/debt — FUNCTIONAL_TEST
- [vankhu21 #35 | MASTER #57 | RF-03] — Реферальные экраны и API обоих клиентов — FUNCTIONAL_TEST
- [vankhu21 #31 | MASTER #50 | WL-01] — Проверить атомарный reserve/capture/release/refund — FUNCTIONAL_TEST
- [Burn2288 #20 | MASTER #51 | WL-02] — Сверка ledger и контролируемые корректировки — FUNCTIONAL_TEST

### R1-19 — Шлюзы и пресеты пополнения с безопасной сверкой

**Приоритет:** P0. **Статус:** NOT_STARTED. **Зависимости:** R1-03, R1-07. **Предлагаемый writer:** finance/payments. **Оценка:** 3–5 инженерных дней.

**Цель, точный объём и изменения:** Управление положительными целочисленными пресетами по шлюзу/валюте: порядок, min/max, preview и версия. Переключение доступности шлюзов через общую серверную конфигурацию. Stars и Platega сохраняются; выключение запрещает новые счета, но не мешает webhook, возвратам и сверке старых платежей.

**Файловая область:** `src/elevenbot/topups.py`, `topup_ui.py`, `platega.py`, `platega_web.py`, `runtime_config.py`; `miniapp/backend/stars.py`, `web.py`, `frontend/app.js`. Будущая миграция настроек шлюзов определяется после сверки.

**Проверяемый выход:** При нуле активных шлюзов оба клиента показывают «На данный момент пополнения не принимаются», backend не создаёт invoice. Один или несколько шлюзов работают по разрешённому тестовому контракту. Изменение пресета не переписывает старый счёт; UI-переключатель не обходит deployment gate реальных платежей.

**Необходимые тесты:** Ноль/один/несколько шлюзов; устаревшие кнопки; дубликат, отрицательная или дробная сумма; pending payment после выключения; повтор webhook, гонка и refund; разные валюты и сохранность настроек после рестарта.

**Изменения документации:** Контракт payments/presets, `docs/operations/PLATEGA_TOPUPS.md`, `miniapp/README.md`, deployment gates; DECISIONS.md: R1-D04.

**Возможные блокеры/решения:** Утверждённые валюты, минимумы, максимумы и конверсия. Реальные реквизиты/деньги разрешаются отдельно; наличие адаптера не доказывает активный live-режим. Актуальный статус решений — в [DECISIONS](DECISIONS.md); сценарии и доказательства — в [ACCEPTANCE](ACCEPTANCE.md).

**Связь с историческими задачами:**

- [vankhu21 #32 | MASTER #52 | PY-01] — Проверить existing Stars checkout на одном конфиге — FUNCTIONAL_TEST
- [vankhu21 #33 | MASTER #53 | PY-02] — Проверить Platega callback/reconcile без Telegram checkout — FUNCTIONAL_TEST
- [vankhu21 #34 | MASTER #54 | PY-03] — Mini App Stars и payment history — FUNCTIONAL_TEST
- [vankhu21 #22 | MASTER #34 | PC-01] — Уточнить токены, XTR, RUB и immutable quote — FUNCTIONAL_TEST

### R1-20 — Подтверждённое ручное начисление через ledger

**Приоритет:** P0. **Статус:** NOT_STARTED. **Зависимости:** R1-03, R1-19. **Предлагаемый writer:** finance/ledger. **Оценка:** 2–4 инженерных дней.

**Цель, точный объём и изменения:** Поиск по текущему username или Telegram ID только в БД. Показ однозначного получателя и баланса; сумма, единица, причина → preview → подтверждение → квитанция. Атомарное событие manual/promotional в ledger, идемпотентность и append-only аудит; прямой UPDATE balance запрещён.

**Файловая область:** `src/elevenbot/task_wallet.py`, `reconciliation.py`, `operations_objects.py`; `miniapp/backend/web.py`, `frontend/app.js`. Новые команда ручного зачисления и аудит/миграция — предложения для последующей реализации.

**Проверяемый выход:** Все администраторы новой модели имеют одинаковую разрешённую операцию. Неоднозначный или отсутствующий получатель отклонён. Повтор подтверждения/API не дублирует кредит. Ручное начисление не считается внешней оплатой, платящим пользователем или основанием реферальной награды. Сохранены actor/target/reason/before/after.

**Необходимые тесты:** Изменённый/повторно занятый username, отсутствующий ID, повтор ключа и конкурентный клик, отзыв роли после preview, неверная сумма/единица/предел, откат транзакции при ошибке; отказы не меняют деньги.

**Изменения документации:** Контракт Wallet/manual credit, OpenAPI, инструкция администратора и классификация метрик; DECISIONS.md: R1-D07.

**Возможные блокеры/решения:** R1-D07: классификация, пределы, обязательная причина и уведомления. Дебет и массовые корректировки не входят в этот пункт. Актуальный статус решений — в [DECISIONS](DECISIONS.md); сценарии и доказательства — в [ACCEPTANCE](ACCEPTANCE.md).

**Связь с историческими задачами:**

- [vankhu21 #31 | MASTER #50 | WL-01] — Проверить атомарный reserve/capture/release/refund — FUNCTIONAL_TEST
- [Burn2288 #20 | MASTER #51 | WL-02] — Сверка ledger и контролируемые корректировки — FUNCTIONAL_TEST
- [Burn2288 #8 | MASTER #25 | AD-02] — Одна typed settings-мутация с аудитом и rollback — FUNCTIONAL_TEST

### R1-21 — Редактор юридических документов и версионированное согласие

**Приоритет:** P0. **Статус:** NOT_STARTED. **Зависимости:** R1-03, R1-07. **Предлагаемый writer:** legal/shared services. **Оценка:** 3–5 инженерных дней.

**Цель, точный объём и изменения:** Общие соглашение и политика: безопасный черновик, preview, публикация версии с датой/хешем, откат новой версией и аудит. Предложенная DB authority после импорта текущих Markdown и экспорт без второй независимой версии. Current consent связан с опубликованными версиями.

**Файловая область:** `src/elevenbot/consent.py`, `legal/terms.md`, `legal/privacy.md`, `telegram.py`; `miniapp/backend/web.py`, `frontend/app.js`. Будущие хранилище версий и миграция документов определяются отдельным решением.

**Проверяемый выход:** Смена действующей версии требует повторного согласия до защищённых действий в обоих клиентах; старые согласия и хеши сохраняются. Preview безопасен от XSS/неразрешённого HTML; конкурентная публикация конфликтует по версии. Откат — новая запись. Контейнер не пишет произвольные файлы.

**Необходимые тесты:** Первичный импорт и хеши, устаревшее/повторное согласие, подмена версии, отзыв роли и CAS, рестарт, экспорт/импорт, защищённый вызов после публикации, инъекции и ограничения вложений.

**Изменения документации:** Контракты consent, публикации документов, данных и OpenAPI; процесс утверждения юридических текстов и runbook; DECISIONS.md: R1-D08.

**Возможные блокеры/решения:** R1-D08: источник опубликованных версий и правила публикации. Боевые юридические тексты отдельно утверждает владелец; редактор не означает юридического принятия содержания. Актуальный статус решений — в [DECISIONS](DECISIONS.md); сценарии и доказательства — в [ACCEPTANCE](ACCEPTANCE.md).

**Связь с историческими задачами:**

- [Burn2288 #23 | MASTER #58 | SL-01] — Общее versioned consent и юридические MD — FUNCTIONAL_TEST
- [vankhu21 #12 | MASTER #18 | TG-02] — Подключить документы и текущий consent к Telegram UX — FUNCTIONAL_TEST
- [vankhu21 #36 | MASTER #60 | SL-03] — Support/legal/profile в двух клиентах — FUNCTIONAL_TEST

### R1-22 — Репорты: cooldown, report-ban и ответы в двух клиентах

**Приоритет:** P1. **Статус:** NOT_STARTED. **Зависимости:** R1-03, R1-07. **Предлагаемый writer:** support/backend. **Оценка:** 2–4 инженерных дней.

**Цель, точный объём и изменения:** Расширить существующие тикеты атомарным cooldown новых обращений и ограниченным report-ban/unban с причиной и аудитом. Операторская очередь, просмотр, ответ и история. История и ответы остаются доступны при запрете создания. Вложения явно поддерживаются либо отклоняются.

**Файловая область:** `src/elevenbot/support_tickets.py`, `telegram_operations.py`, `core.py`; `miniapp/backend/web.py`, `frontend/app.js`; `tests/test_sl02_support_tickets.py`. Будущая схема лимитов/банов резервируется отдельно.

**Проверяемый выход:** Bot и Mini App используют один таймер; конкурентные создания не обходят ограничение. Report-ban блокирует лишь создание репортов, а не кошелёк, генерации или историю. Оставшееся время и причина отказа понятны. Пользователь видит ответ оператора в обоих клиентах.

**Необходимые тесты:** Гонка двух клиентов на границе cooldown; значение 0, если утверждено; повтор создания/ответа; чужой ID; ban/unban, отзыв роли и рестарт; чтение истории во время бана; ограничения текста/вложений.

**Изменения документации:** Support API/DTO, контракт report-ban/cooldown и инструкция оператора; DECISIONS.md: R1-D08.

**Возможные блокеры/решения:** R1-D08: default 5 минут, диапазон и смысл0, область бана и политика вложений ещё требуют фиксации. Актуальный статус решений — в [DECISIONS](DECISIONS.md); сценарии и доказательства — в [ACCEPTANCE](ACCEPTANCE.md).

**Связь с историческими задачами:**

- [Burn2288 #24 | MASTER #59 | SL-02] — Общий support ticket и operator workflow — FUNCTIONAL_TEST
- [vankhu21 #36 | MASTER #60 | SL-03] — Support/legal/profile в двух клиентах — FUNCTIONAL_TEST
- [vankhu21 #18 | MASTER #26 | AD-03] — Графические admin экраны по общему API — FUNCTIONAL_TEST

### R1-23 — Маршрутизация уведомлений по группам и темам

**Приоритет:** P1. **Статус:** NOT_STARTED. **Зависимости:** R1-03, R1-19, R1-22. **Предлагаемый writer:** notifications/backend. **Оценка:** 2–4 инженерных дней.

**Цель, точный объём и изменения:** Настраиваемые Telegram group/topic targets: default и override/disable по пополнению, четырём генерациям и репорту. Outbox из подтверждённых событий, дедупликация, статус и безопасный retry. Тест только в указанную владельцем группу; содержание минимально и безопасно.

**Файловая область:** `src/elevenbot/telegram.py`, `task_receipts.py`, `support_tickets.py`, `topups.py`, `job_timeline.py`; `miniapp/backend/web.py`, `frontend/app.js`. Модуль маршрутизации уведомлений/outbox и его schema — будущие предложения.

**Проверяемый выход:** Отрицательный group ID допустим, положительный thread ID валидируется; отсутствующая тема или права показаны явной ошибкой. Отказ доставки не откатывает деньги, задание или репорт. Рестарт не повторяет известную успешную отправку. Нет prompt, приватных медиа и секретов в публичной группе; источник истины — БД.

**Необходимые тесты:** Override/default/disable, неверная или закрытая тема, права бота, повтор события и рестарт, неизвестный результат send, запрещённый test-send, независимость денежной транзакции/репорта. Fixture покрывает все четыре типа генераций.

**Изменения документации:** Контракт событий/outbox/безопасного payload и проверки группы; операционная инструкция; DECISIONS.md: R1-D08.

**Возможные блокеры/решения:** R1-D08 и разрешённые group/topic для теста. Нельзя отправлять в случайную группу. Контракт событий согласуется с R1-16/17; их файлы не редактируются параллельно без writer lock. Актуальный статус решений — в [DECISIONS](DECISIONS.md); сценарии и доказательства — в [ACCEPTANCE](ACCEPTANCE.md).

**Связь с историческими задачами:**

- [Burn2288 #31 | MASTER #69 | OB-01] — Единая safe timeline job и provider request — FUNCTIONAL_TEST
- [vankhu21 #39 | MASTER #71 | OB-03] — Dashboard отчётов и управляемые incident alerts — FUNCTIONAL_TEST
- [Burn2288 #24 | MASTER #59 | SL-02] — Общий support ticket и operator workflow — FUNCTIONAL_TEST

### R1-24 — Целостные пользовательские разделы и parity

**Приоритет:** P0. **Статус:** NOT_STARTED. **Зависимости:** R1-05, R1-07, R1-18, R1-19, R1-20, R1-21, R1-22. **Предлагаемый writer:** user experience integration. **Оценка:** 3–5 инженерных дней.

**Цель, точный объём и изменения:** Личный кабинет, пополнение, история и профиль; реферальные ссылка/условия/история; поддержка и обращения; информация, документы и помощь доступны в обоих клиентах по точному дереву. Общие сервисы и один кошелёк; пользовательское приложение не случайно доступная административная вкладка.

**Файловая область:** `src/elevenbot/telegram.py`, `wallet_history.py`, `referrals.py`, `support_tickets.py`; `miniapp/frontend/app.js`, `backend/web.py`; `tests/test_chat_isolation.py`, `miniapp/tests/referral_ui.test.cjs`, `stars_ui.test.cjs`.

**Проверяемый выход:** На главном меню ровно пять разделов, библиотека внутри студии. Баланс, история, статусы рефералов и ответы поддержки реальны. Back и восстановление черновика не теряют контекст. Новый consent/onboarding проходит в UI без команд. Выключенный шлюз/модель объяснены, фиктивных балансов нет.

**Необходимые тесты:** Два обычных аккаунта и администратор; общая identity/Wallet; старые кнопки после настроек; история только на чтение; ноль шлюзов; новая версия consent; отвеченные тикеты; истёкшая сессия и cross-user изоляция.

**Изменения документации:** Руководство навигации/профиля/рефералов/поддержки, `miniapp/README.md`, OpenAPI; ACCEPTANCE.md: полный пользовательский проход.

**Возможные блокеры/решения:** R1-D03 для предлагаемых подменю, R1-D05/R1-D07/R1-D08 для финансовых и юридических условий. Завершение требует связанных сервисов, не пустых кнопок. Актуальный статус решений — в [DECISIONS](DECISIONS.md); сценарии и доказательства — в [ACCEPTANCE](ACCEPTANCE.md).

**Связь с историческими задачами:**

- [vankhu21 #13 | MASTER #19 | TG-03] — Личный кабинет и история общего кошелька — FUNCTIONAL_TEST
- [vankhu21 #17 | MASTER #23 | MA-04] — Довести пользовательский parity и доступность — FUNCTIONAL_TEST
- [vankhu21 #35 | MASTER #57 | RF-03] — Реферальные экраны и API обоих клиентов — FUNCTIONAL_TEST
- [vankhu21 #36 | MASTER #60 | SL-03] — Support/legal/profile в двух клиентах — FUNCTIONAL_TEST

### R1-25 — VDS preflight, upgrade/backup/rollback и сверенные документы

**Приоритет:** P0. **Статус:** NOT_STARTED. **Зависимости:** R1-02, R1-03, R1-12, R1-17, R1-24. **Предлагаемый writer:** operations/integrator. **Оценка:** 3–5 инженерных дней.

**Цель, точный объём и изменения:** После отдельного разрешения — запуск точного SHA на Ubuntu 24.04, 1 vCPU / ~960 MiB / 20 GB SSD и 2 GiB swap, Compose flowbridge-vds-test, Caddy и двух origins. Переиспользовать DB/backend. Preflight конфигурации, ошибки без секретов, backup БД и медиа после остановки записи, upgrade/smoke/rollback либо restore. Сейчас только документация, не операции VDS.

**Файловая область:** `compose.yaml`, `compose.miniapp.yaml`, `compose.dev.yaml`, `Dockerfile`, `.env.example`, фактическая конфигурация Caddy; `docs/operations/DEPLOYMENT.md`. Новая топология уточняется после инвентаризации, не считается уже установленной.

**Проверяемый выход:** Проверяемые запуск/обновление из exact SHA в изолированной среде и отдельно разрешённый owner VDS smoke с фактическими наблюдениями. SHA контейнеров известен. Измерены RAM/swap/disk baseline и 1–2 последовательных пользователя. PostgreSQL и внутренние порты закрыты снаружи; down -v запрещён.

**Необходимые тесты:** Неверная env и preflight внутри контейнера; backup/restore БД и медиа с хешами; совместимый upgrade/restart; границы rollback после новых записей; лог/диск; HTTPS, origins и роли. Chromium на VDS не запускается.

**Изменения документации:** DEPLOYMENT, OP01, README и miniapp/README, env reference, backup/restore/runbooks; CHANGE_MAP.md сверяется после интеграции всех seams.

**Возможные блокеры/решения:** Фактические VDS SHA, доступ и замеры в документационной фазе не предоставлены. DNS/сертификат admin origin и deploy требуют отдельного разрешения. Backend 127.0.0.1:8091 — данные владельца, не самостоятельно измеренный remote-факт. Актуальный статус решений — в [DECISIONS](DECISIONS.md); сценарии и доказательства — в [ACCEPTANCE](ACCEPTANCE.md).

**Связь с историческими задачами:**

- [Burn2288 #4 | MASTER #14 | IN-19] — Синхронизировать и запустить целую принятую сборку — FUNCTIONAL_TEST
- [Burn2288 #28 | MASTER #66 | OP-01] — Подготовить закрытый HTTPS test endpoint Mini App — FUNCTIONAL_TEST
- [Burn2288 #29 | MASTER #67 | OP-02] — Проверить миграции и полный backup/restore — FUNCTIONAL_TEST
- [Burn2288 #30 | MASTER #68 | OP-03] — Принять Ubuntu release candidate и shutdown — FUNCTIONAL_TEST
- [Burn2288 #34 | MASTER #73 | DC-02] — Сверить финальные runbooks с реализацией — FUNCTIONAL_TEST

### R1-26 — Полная регрессия, ручная приёмка и общее решение о выпуске

**Приоритет:** P0. **Статус:** NOT_STARTED. **Зависимости:** R1-01, R1-02, R1-03, R1-04, R1-05, R1-06, R1-07, R1-08, R1-09, R1-10, R1-11, R1-12, R1-13, R1-14, R1-15, R1-16, R1-17, R1-18, R1-19, R1-20, R1-21, R1-22, R1-23, R1-24, R1-25. **Предлагаемый writer:** final integrator + independent audit leads. **Оценка:** 4–7 инженерных дней.

**Цель, точный объём и изменения:** Свести R1-01..25 в общий кандидат: финансовые гарантии, authority, изоляция и сохранность, восемь маршрутов, весь admin UI, native launch и VDS regression. Два самостоятельных глобальных аудитора одного SHA/TREE, ручная приёмка владельца и отдельно разрешённый merge. После операции проверить actual main и deploy.

**Файловая область:** `tests/*`, `miniapp/tests/*`, `verification/*`, `docs/acceptance/TEST_MATRIX.md` и пакет R1. Исторический canonical register не перенумеровывать. Отдельный журнал R1 использует существующий audit lifecycle, не конкурирующий MASTER.

**Проверяемый выход:** Все согласованные требования имеют PASS с exact refs и доказательствами, открытых блокирующих дефектов нет. Native-проверки не подменены fixtures; неподтверждённое имеет BLOCKED. Обязательные checks, два независимых глобальных заключения, ручная приёмка и owner merge подтверждены фактами. Без них новая готовность не объявляется.

**Необходимые тесты:** Вся ACCEPTANCE.md: A Global_admin, B админ, C/D тестировщики, E без допуска; revoke/cross-origin/replay; конкурентные денежные операции; кампании для двух разрешённых тестовых получателей по согласованному пределу; API безопасность; рестарт БД/медиа и legacy data; ресурсный baseline. CI точного HEAD и post-merge проверки.

**Изменения документации:** Все действующие API/data/UX/runbooks по CHANGE_MAP; append-only приватный GLOBAL_PR_REGISTER и R1 evidence; публичные ссылки на решения/план без секретов. Исходные оценки A 79/2, B 77/4 и историческая приёмка 81 задач сохраняются.

**Возможные блокеры/решения:** Отдельное разрешение реализации, затем merge; необходимые R1-D решения, независимые аудиторы, реальные тестовые Telegram-клиенты и owner VDS smoke. Будущие платные вызовы и массовая отправка этим планом не разрешены. Актуальный статус решений — в [DECISIONS](DECISIONS.md); сценарии и доказательства — в [ACCEPTANCE](ACCEPTANCE.md).

**Связь с историческими задачами:**

- [Burn2288 #25 | MASTER #61 | SE-01] — Threat model и security boundary suite — FUNCTIONAL_TEST
- [Burn2288 #26 | MASTER #62 | SE-02] — Безопасные экспорт, логи и retention — FUNCTIONAL_TEST
- [vankhu21 #37 | MASTER #63 | SE-03] — Независимая regression security двух клиентов — FUNCTIONAL_TEST
- [Burn2288 #27 | MASTER #64 | TQ-01] — Закрепить CI profile и fixtures для интегрированной базы — FUNCTIONAL_TEST
- [vankhu21 #38 | MASTER #65 | TQ-02] — Сквозная parity/regression matrix четырёх студий — FUNCTIONAL_TEST
- [Burn2288 #36 | MASTER #76 | RL-03] — Release decision и синхронизация двух полных сборок — FUNCTIONAL_TEST
- [vankhu21 #41 | MASTER #81 | AU-02] — Доказать передачу и повторный аудит без потери истории — FUNCTIONAL_TEST

## Gate передачи в реализацию

Результат документационной фазы — **READY_FOR_FTL1_R1_PLAN_REVIEW** только после наличия всего пакета и успешных проверок документации в общем Draft PR. Это не APPROVED_IMPLEMENTATION и не новый PROJECT_FUNCTIONAL_TEST_DONE. Перед реализацией владелец подтверждает план и явно перечисленные спорные параметры; технический эксперимент R1-02 не запускается в рамках этого документационного задания. При действительном ограничении Telegram требование не упрощается молча: сохраняется BLOCKED_PLATFORM_CONSTRAINT с доказательством и вариантами решения.

Далее фиксируются общий исходный SHA/TREE, назначения writer, migration reservations, бюджет и тестовые recipients/аккаунты. Выполнение задач не требует ожидания недоступного второго разработчика; независимые финальные аудиты и отдельный owner merge остаются обязательными. После передачи этого документационного пакета исполнитель останавливается и ждёт отдельного утверждения владельца.

## Детализация без второго списка задач

В DOC-DEEPENING-02 [ROADMAP](ROADMAP.md) добавляет вложенные R1-xx.yy, порядок, writers, тесты и checkpoints, но не меняет этот перечень26 основных задач, исторические связи и scope. Child не получает MASTER-номер. [TRACEABILITY](TRACEABILITY.md) связывает64 исходных требования с конкретными children и приёмкой. Общая карта контрактов — [CONTRACT_INDEX](CONTRACT_INDEX.md). Статус разработки остаётся NOT_STARTED до отдельного разрешения, ранее подготовленные документы не становятся выполненным runtime-критерием.
