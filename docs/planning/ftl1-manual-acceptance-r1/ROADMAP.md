# ROADMAP — дочерний план исполнения R1

Уровень **FUNCTIONAL_TEST**, текущая фаза **DOC-OWNER-CLOSURE-04**. `IMPLEMENTATION_AUTHORIZED=NO`, `VDS_MODIFICATION_AUTHORIZED=NO`, `MERGE_AUTHORIZED=NO`, `LAUNCH_EXPERIMENT_AUTHORIZED=NO`. [LAUNCH_EXPERIMENT](LAUNCH_EXPERIMENT.md) остаётся **PREPARED_NOT_RUN**. Все результаты, тесты, роли и файловые записи ниже — будущий план, а не свидетельство выполнения.

## Авторитетность и правила чтения

[TASKLIST](TASKLIST.md) — единственный источник состава, названий, статусов, приоритетов и зависимостей 26 основных задач. Здесь только их исполнимая детализация: 130 дочерних узлов, по пять на родителя. Родитель закрывается лишь после всех его критериев TASKLIST/ACCEPTANCE и всех пяти дочерних выходов; деталь не отменяет более широкий родительский критерий. Новый реестр parent scope/status не создаётся. R1-01 сохраняет DOCUMENTATION_PREPARED_PENDING_OWNER_REVIEW, R1-02–26 сохраняют NOT_STARTED. Историческая приёмка 81/81 и canonical register не меняются.

Каждая строка имеет точный результат, критерий и проверку; общие для пяти строк контракты, filesystem scope, writer, документальные изменения и решения явно заданы перед таблицей и применяются **к каждой строке**, а не только к последней. Приоритет наследуется без понижения P1. Сложность S/M/L — относительная инженерная трудоёмкость (1/2/3), не календарное обещание. Ответственные роли назначаются после разрешения, сейчас не являются запущенными исполнителями.

`id` и `deps` — машиночитаемые колонки DAG: идентификатор `R1-NN.NN`, зависимости через запятую, `-` = нет. Вход .01 каждого родителя требует .05 всех его зависимостей TASKLIST; следующие узлы зависят от предыдущего. Это консервативные обязательные ворота; подготовка независимых черновиков допустима, принятие результата до deps запрещено. Внешние owner/native/deploy gates не превращаются в фиктивные дочерние PASS.

Все девять продуктовых решений R1-D01–R1-D09 утверждены владельцем 02.12.2026 (9/9), основание — [DECISIONS](DECISIONS.md). Рекомендованные технические параметры согласованы главным аудитором только в делегированных пределах и без изменения продуктовой политики; точная классификация — [DECISION_PARAMETERS.json](DECISION_PARAMETERS.json). AS_IS, отсутствующие внешние входы, native technical proof и разрешения операций остаются отдельными категориями. Упоминания групп у строк ниже задают применимую authority, а не повторное ожидание продуктового решения и не утверждение полной технической готовности группы. Для реализации любой строки требуется отдельное явное разрешение владельца; финансовые операции, test-send и VDS имеют также свои отдельные ограничения.

## R1-01 — Зафиксировать предметную сверку и согласовать пакет

**Для каждой строки:** приоритет P0; writer: интегратор документации; технический контракт: [SPEC.md](SPEC.md). UX/API/data: [USER_MINIAPP_UX_CONTRACT.md](USER_MINIAPP_UX_CONTRACT.md), [API_CONTRACTS.md](API_CONTRACTS.md), [DATA_MODEL.md](DATA_MODEL.md).

**Файловая область / lock:** Сейчас только docs/planning/ftl1-manual-acceptance-r1/*; исторический docs/planning/completion-level-register.json читается, не меняется. Новые структуры здесь являются предложениями для последующей реализации; не утверждается, что соответствующие routes/таблицы уже существуют. Общие файлы записываются только назначенным интегратором соответствующего seam.

**Документационные изменения каждой строки:** актуализировать соответствующий раздел [SPEC.md](SPEC.md), [USER_MINIAPP_UX_CONTRACT.md](USER_MINIAPP_UX_CONTRACT.md), [API_CONTRACTS.md](API_CONTRACTS.md), [DATA_MODEL.md](DATA_MODEL.md), добавить evidence для AC01 в [ACCEPTANCE.md](ACCEPTANCE.md) и согласованный CHANGE_MAP. **Применимые утверждённые продуктовые решения / остаточные gates каждой строки:** R1-D01–R1-D09.

| id | deps | Точный результат и критерий реализации | Тесты / проверка результата | Сложность |
|---|---|---|---|---|
| R1-01.01 | - | Проверка принятого сопоставления 64 требований и 22 направлений без повторной GAP-инвентаризации; критерий: множество G-ID равно G01–G64, направления 1–22 не потеряны. | Документальная проверка: множество G-ID равно G01–G64, направления 1–22 не потеряны. DOCUMENTATION_PRESENT; проверка этой версии ожидает интеграции. | M |
| R1-01.02 | R1-01.01 | Согласование UX, API, событий и единой модели сущностей; критерий: нет второго кошелька/identity; все shared DTO имеют одного владельца. | Сверка контрактов: нет второго кошелька/identity; все shared DTO имеют одного владельца. DOCUMENTATION_PRESENT; проверка этой версии ожидает интеграции. | M |
| R1-01.03 | R1-01.02 | Фиксация девяти утверждённых продуктовых решений и оставшихся внешних входов; критерий: ровно девять owner-approved групп, каждый параметр классифицирован, нет скрытого неутверждённого default. | Проверка DECISIONS/DECISION_PARAMETERS: девять owner-approved групп, техническое согласование в пределах делегирования, внешние входы и разрешения выделены отдельно. DOCUMENTATION_PRESENT; проверка этой версии ожидает интеграции. | L |
| R1-01.04 | R1-01.03 | Проверка ссылок, 130 дочерних узлов и ацикличности графа; критерий: 130 уникальных ID, deps существуют, обратного ребра нет. | Markdown/DAG проверка: 130 уникальных ID, deps существуют, обратного ребра нет. DOCUMENTATION_PRESENT; проверка этой версии ожидает интеграции. | M |
| R1-01.05 | R1-01.04 | Передача полного пакета для документационного аудита с exact HEAD/TREE; критерий: exact HEAD/TREE и все документы переданы; приёмка полного Roadmap/freeze и разрешение реализации отдельно, NOT_GRANTED. | Аудит пакета: exact HEAD/TREE и все документы переданы; приёмка полного Roadmap/freeze и разрешение реализации отдельно, NOT_GRANTED. OWNER_APPROVAL_NOT_GRANTED. | L |

## R1-02 — Доказать безопасный однокликовый запуск двух приложений

**Для каждой строки:** приоритет P0; writer: auth/backend; технический контракт: [BACKEND_CONTRACTS.md](BACKEND_CONTRACTS.md) (семейство BC01; точные операции определены там). UX/API/data: [USER_MINIAPP_UX_CONTRACT.md](USER_MINIAPP_UX_CONTRACT.md), [API_CONTRACTS.md](API_CONTRACTS.md), [DATA_MODEL.md](DATA_MODEL.md).

**Файловая область / lock:** src/elevenbot/telegram.py, config.py; miniapp/backend/web.py; miniapp/frontend/app.js; .env.example; compose.miniapp.yaml. Предлагаемые новые session/launch structures по утверждённой архитектуре R1-D02, после native proof и отдельного разрешения. Новые структуры здесь являются предложениями для последующей реализации; не утверждается, что соответствующие routes/таблицы уже существуют. Общие файлы записываются только назначенным интегратором соответствующего seam.

**Документационные изменения каждой строки:** актуализировать соответствующий раздел [BACKEND_CONTRACTS.md](BACKEND_CONTRACTS.md), [USER_MINIAPP_UX_CONTRACT.md](USER_MINIAPP_UX_CONTRACT.md), [API_CONTRACTS.md](API_CONTRACTS.md), [DATA_MODEL.md](DATA_MODEL.md), добавить evidence для AC02 в [ACCEPTANCE.md](ACCEPTANCE.md) и согласованный CHANGE_MAP. **Применимые утверждённые продуктовые решения / остаточные gates каждой строки:** R1-D02.

| id | deps | Точный результат и критерий реализации | Тесты / проверка результата | Сложность |
|---|---|---|---|---|
| R1-02.01 | R1-01.05 | Протокол LX01–LX12 и согласованные native клиенты без выполнения сейчас; критерий: LX01–LX12 имеют реальные client/version и negative expected, исполнения сейчас нет. | Review протокола: LX01–LX12 имеют реальные client/version и negative expected, исполнения сейчас нет. Фактическое исполнение NOT_RUN. | M |
| R1-02.02 | R1-02.01 | Доказательство signed identity реального reply launch обоих приложений; критерий: ровно один reply tap авторизует signed user; forwarded URL не авторизует. | Native test: ровно один reply tap авторизует signed user; forwarded URL не авторизует. Фактическое исполнение NOT_RUN. | M |
| R1-02.03 | R1-02.02 | Раздельный user/admin session scope, expiry, logout и revoke; критерий: user scope не открывает admin API; expired/revoked session даёт отказ. | HTTP test: user scope не открывает admin API; expired/revoked session даёт отказ. Фактическое исполнение NOT_RUN. | L |
| R1-02.04 | R1-02.03 | Trusted onboarding без обязательной команды /start; критерий: новый signed user создаётся без /start, unsigned user ID отвергается. | Onboarding test: новый signed user создаётся без /start, unsigned user ID отвергается. Фактическое исполнение NOT_RUN. | M |
| R1-02.05 | R1-02.04 | Native replay/forward/cross-origin отказ и честный итог launch gate; критерий: replay/cross-origin отказ; недоступный безопасный mode даёт BLOCKED, не PASS. | Native regression: replay/cross-origin отказ; недоступный безопасный mode даёт BLOCKED, не PASS. Фактическое исполнение NOT_RUN. | L |

## R1-03 — Единая authority администраторов и защищённый Global_admin

**Для каждой строки:** приоритет P0; writer: authority/backend; технический контракт: [BACKEND_CONTRACTS.md](BACKEND_CONTRACTS.md) (семейство BC02; точные операции определены там). UX/API/data: [ADMIN_MINIAPP_UX_CONTRACT.md](ADMIN_MINIAPP_UX_CONTRACT.md), [API_CONTRACTS.md](API_CONTRACTS.md), [DATA_MODEL.md](DATA_MODEL.md).

**Файловая область / lock:** src/elevenbot/admin_authority.py, admin_access.py, telegram_operations.py, config.py, setup_service.py; miniapp/backend/web.py; .env.example; migrations/* — будущая additive миграция роли/аудита по резерву интегратора. Новые структуры здесь являются предложениями для последующей реализации; не утверждается, что соответствующие routes/таблицы уже существуют. Общие файлы записываются только назначенным интегратором соответствующего seam.

**Документационные изменения каждой строки:** актуализировать соответствующий раздел [BACKEND_CONTRACTS.md](BACKEND_CONTRACTS.md), [ADMIN_MINIAPP_UX_CONTRACT.md](ADMIN_MINIAPP_UX_CONTRACT.md), [API_CONTRACTS.md](API_CONTRACTS.md), [DATA_MODEL.md](DATA_MODEL.md), добавить evidence для AC03 в [ACCEPTANCE.md](ACCEPTANCE.md) и согласованный CHANGE_MAP. **Применимые утверждённые продуктовые решения / остаточные gates каждой строки:** R1-D01.

| id | deps | Точный результат и критерий реализации | Тесты / проверка результата | Сложность |
|---|---|---|---|---|
| R1-03.01 | R1-01.05 | Подтверждённый migration roster и additive схема единой ADMIN; критерий: ограниченные legacy роли не получают ADMIN вне утверждённого roster. | Upgrade test: ограниченные legacy роли не получают ADMIN вне утверждённого roster. Фактическое исполнение NOT_RUN. | M |
| R1-03.02 | R1-03.01 | Идемпотентный bootstrap защищённого Global_admin; критерий: второй запуск не меняет protected owner; изменение env не переносит его. | Bootstrap test: второй запуск не меняет protected owner; изменение env не переносит его. Фактическое исполнение NOT_RUN. | M |
| R1-03.03 | R1-03.02 | Текущая PostgreSQL authority и fail-closed на всех старых и новых путях; критерий: DB outage и старый парольный route не дают admin actions. | Guard test: DB outage и старый парольный route не дают admin actions. Фактическое исполнение NOT_RUN. | L |
| R1-03.04 | R1-03.03 | CRUD администраторов с CAS, аудитом и немедленным revoke; критерий: stale expected revision отвергается; отозванный admin теряет доступ сразу. | Concurrency test: stale expected revision отвергается; отозванный admin теряет доступ сразу. Фактическое исполнение NOT_RUN. | M |
| R1-03.05 | R1-03.04 | Upgrade/restart и конкурентная защита владельца без env resurrection; критерий: SQL/UI/API и две гоняющиеся операции не снимают Global_admin. | Runtime ACL test: SQL/UI/API и две гоняющиеся операции не снимают Global_admin. Фактическое исполнение NOT_RUN. | L |

## R1-04 — Администраторы и тестировщики управляются без env-restart

**Для каждой строки:** приоритет P0; writer: authority/backend; технический контракт: [BACKEND_CONTRACTS.md](BACKEND_CONTRACTS.md) (семейство BC03; точные операции определены там). UX/API/data: [ADMIN_MINIAPP_UX_CONTRACT.md](ADMIN_MINIAPP_UX_CONTRACT.md), [API_CONTRACTS.md](API_CONTRACTS.md), [DATA_MODEL.md](DATA_MODEL.md).

**Файловая область / lock:** src/elevenbot/admission.py, admission_store.py, admin_authority.py, core.py, config.py; miniapp/backend/web.py, miniapp/frontend/app.js; будущие admission schema/API. Новые структуры здесь являются предложениями для последующей реализации; не утверждается, что соответствующие routes/таблицы уже существуют. Общие файлы записываются только назначенным интегратором соответствующего seam.

**Документационные изменения каждой строки:** актуализировать соответствующий раздел [BACKEND_CONTRACTS.md](BACKEND_CONTRACTS.md), [ADMIN_MINIAPP_UX_CONTRACT.md](ADMIN_MINIAPP_UX_CONTRACT.md), [API_CONTRACTS.md](API_CONTRACTS.md), [DATA_MODEL.md](DATA_MODEL.md), добавить evidence для AC04 в [ACCEPTANCE.md](ACCEPTANCE.md) и согласованный CHANGE_MAP. **Применимые утверждённые продуктовые решения / остаточные gates каждой строки:** R1-D01.

| id | deps | Точный результат и критерий реализации | Тесты / проверка результата | Сложность |
|---|---|---|---|---|
| R1-04.01 | R1-03.05 | Однократный импорт pilot membership отдельно от admin role; критерий: pilot membership не создаёт admin role; повтор import не воскрешает удалённого. | Import test: pilot membership не создаёт admin role; повтор import не воскрешает удалённого. Фактическое исполнение NOT_RUN. | M |
| R1-04.02 | R1-04.01 | DB CRUD тестировщиков с current authority и аудитом; критерий: invalid/duplicate numeric ID не создаёт вторую membership; audit actor сохранён. | CRUD test: invalid/duplicate numeric ID не создаёт вторую membership; audit actor сохранён. Фактическое исполнение NOT_RUN. | M |
| R1-04.03 | R1-04.02 | Переключение всех admission readers без env resurrection; критерий: удалённый из DB tester не возвращается из прежней env allowlist. | Restart test: удалённый из DB tester не возвращается из прежней env allowlist. Фактическое исполнение NOT_RUN. | L |
| R1-04.04 | R1-04.03 | Admin UI списков, поиска, подтверждения ID и ошибок; критерий: поиск показывает подтверждаемый numeric ID; ошибка не рисует успешное добавление. | UI test: поиск показывает подтверждаемый numeric ID; ошибка не рисует успешное добавление. Фактическое исполнение NOT_RUN. | M |
| R1-04.05 | R1-04.04 | Revoke в двух клиентах без удаления кошельков, работ и истории; критерий: старый callback и HTTP session denied, wallet/jobs/media hashes сохранены. | Revoke test: старый callback и HTTP session denied, wallet/jobs/media hashes сохранены. Фактическое исполнение NOT_RUN. | L |

## R1-05 — Точное inline-дерево Telegram, GIF и reply-клавиатуры

**Для каждой строки:** приоритет P0; writer: Telegram UI; технический контракт: [TELEGRAM_UX_CONTRACT.md](TELEGRAM_UX_CONTRACT.md). UX/API/data: [USER_MINIAPP_UX_CONTRACT.md](USER_MINIAPP_UX_CONTRACT.md), [API_CONTRACTS.md](API_CONTRACTS.md), [DATA_MODEL.md](DATA_MODEL.md).

**Файловая область / lock:** src/elevenbot/telegram.py, navigation.py, interaction.py, task_launch.py; существующие welcome.png и darkflow-energy-strip-1200x80-2x.mp4 читаются/сохраняются; tests/test_navigation.py, test_ui.py. Новые структуры здесь являются предложениями для последующей реализации; не утверждается, что соответствующие routes/таблицы уже существуют. Общие файлы записываются только назначенным интегратором соответствующего seam.

**Документационные изменения каждой строки:** актуализировать соответствующий раздел [TELEGRAM_UX_CONTRACT.md](TELEGRAM_UX_CONTRACT.md), [USER_MINIAPP_UX_CONTRACT.md](USER_MINIAPP_UX_CONTRACT.md), [API_CONTRACTS.md](API_CONTRACTS.md), [DATA_MODEL.md](DATA_MODEL.md), добавить evidence для AC05 в [ACCEPTANCE.md](ACCEPTANCE.md) и согласованный CHANGE_MAP. **Применимые утверждённые продуктовые решения / остаточные gates каждой строки:** R1-D02, R1-D03.

| id | deps | Точный результат и критерий реализации | Тесты / проверка результата | Сложность |
|---|---|---|---|---|
| R1-05.01 | R1-02.05,R1-03.05 | Пять главных inline разделов и вложенные студия/библиотека; критерий: ровно пять top-level пунктов, библиотека только внутри студии. | Navigation snapshot: ровно пять top-level пунктов, библиотека только внутри студии. Фактическое исполнение NOT_RUN. | M |
| R1-05.02 | R1-05.01 | Сохранение согласованной анимации и brand asset identity; критерий: согласованный hash/identity анимации сохранён; новый случайный GIF не принят. | Asset test: согласованный hash/identity анимации сохранён; новый случайный GIF не принят. Фактическое исполнение NOT_RUN. | M |
| R1-05.03 | R1-05.02 | Кнопки success/primary/danger с текстовым fallback; критерий: supported style сериализуется; unsupported client видит понятный text fallback. | Serialization test: supported style сериализуется; unsupported client видит понятный text fallback. Фактическое исполнение NOT_RUN. | L |
| R1-05.04 | R1-05.03 | Reply клавиатура Приложение и Админ панель по текущей роли; критерий: C видит одну reply кнопку, A/B две; revoke удаляет admin entry. | Role test: C видит одну reply кнопку, A/B две; revoke удаляет admin entry. Фактическое исполнение NOT_RUN. | M |
| R1-05.05 | R1-05.04 | Все parent/page Back, stale callbacks и GIF↔текст переходы; критерий: Back возвращает category/page, stale message не выполняет действие с прежними правами. | Transition test: Back возвращает category/page, stale message не выполняет действие с прежними правами. Фактическое исполнение NOT_RUN. | L |

## R1-06 — Библиотека четырёх типов с исходной ценой и повтором

**Для каждой строки:** приоритет P0; writer: library/shared services; технический контракт: [BACKEND_CONTRACTS.md](BACKEND_CONTRACTS.md) (семейство BC08; точные операции определены там). UX/API/data: [USER_MINIAPP_UX_CONTRACT.md](USER_MINIAPP_UX_CONTRACT.md), [API_CONTRACTS.md](API_CONTRACTS.md), [DATA_MODEL.md](DATA_MODEL.md), [TELEGRAM_UX_CONTRACT.md](TELEGRAM_UX_CONTRACT.md).

**Файловая область / lock:** src/elevenbot/library.py, media_delivery.py, core.py, telegram.py; miniapp/backend/web.py, miniapp/frontend/app.js; tests/test_ml03_pages.py, test_library_projection.py; возможное additive settlement snapshot поле по проверке legacy источников. Новые структуры здесь являются предложениями для последующей реализации; не утверждается, что соответствующие routes/таблицы уже существуют. Общие файлы записываются только назначенным интегратором соответствующего seam.

**Документационные изменения каждой строки:** актуализировать соответствующий раздел [BACKEND_CONTRACTS.md](BACKEND_CONTRACTS.md), [USER_MINIAPP_UX_CONTRACT.md](USER_MINIAPP_UX_CONTRACT.md), [API_CONTRACTS.md](API_CONTRACTS.md), [DATA_MODEL.md](DATA_MODEL.md), [TELEGRAM_UX_CONTRACT.md](TELEGRAM_UX_CONTRACT.md), добавить evidence для AC06 в [ACCEPTANCE.md](ACCEPTANCE.md) и согласованный CHANGE_MAP. **Применимые утверждённые продуктовые решения / остаточные gates каждой строки:** R1-D03.

| id | deps | Точный результат и критерий реализации | Тесты / проверка результата | Сложность |
|---|---|---|---|---|
| R1-06.01 | R1-01.05 | Единая projection четырёх категорий без нового media store; критерий: image/video/audio/music раздельны, исходные media IDs не меняются. | Projection test: image/video/audio/music раздельны, исходные media IDs не меняются. Фактическое исполнение NOT_RUN. | M |
| R1-06.02 | R1-06.01 | Pagination 5 newest-first с устойчивым ID и возвратом страницы; критерий: 0/1/5/6/10/11, максимум 5, tie-break ID стабилен и Back сохраняет страницу. | Pagination test: 0/1/5/6/10/11, максимум 5, tie-break ID стабилен и Back сохраняет страницу. Фактическое исполнение NOT_RUN. | M |
| R1-06.03 | R1-06.02 | Label из prompt и исторической цены с Unicode-графемами; критерий: excerpt не разрывает графему; missing price показывает Цена неизвестна, не 0. | Unicode test: excerpt не разрывает графему; missing price показывает Цена неизвестна, не 0. Фактическое исполнение NOT_RUN. | L |
| R1-06.04 | R1-06.03 | Полная карточка, owned download и repeat через новую quote; критерий: чужой download denied, просмотр не создаёт job; repeat требует новую quote. | Owned-card test: чужой download denied, просмотр не создаёт job; repeat требует новую quote. Фактическое исполнение NOT_RUN. | M |
| R1-06.05 | R1-06.04 | Settlement/funding новых работ и честная неизвестная цена legacy; критерий: новая работа хранит settled price/funding, старый unknown не заполняется выдуманной ценой. | Legacy test: новая работа хранит settled price/funding, старый unknown не заполняется выдуманной ценой. Фактическое исполнение NOT_RUN. | L |

## R1-07 — Единый UI kit и отдельные user/admin поверхности

**Для каждой строки:** приоритет P0; writer: frontend shell; технический контракт: [DESIGN_SYSTEM.md](DESIGN_SYSTEM.md). UX/API/data: [USER_MINIAPP_UX_CONTRACT.md](USER_MINIAPP_UX_CONTRACT.md), [API_CONTRACTS.md](API_CONTRACTS.md), [DATA_MODEL.md](DATA_MODEL.md).

**Файловая область / lock:** miniapp/frontend/index.html, style.css, app.js, assets/*; miniapp/backend/web.py static route/origin handling; miniapp/tests/admin_ui.test.cjs. Предлагаемый shared shell модуль без нового backend/DB. Новые структуры здесь являются предложениями для последующей реализации; не утверждается, что соответствующие routes/таблицы уже существуют. Общие файлы записываются только назначенным интегратором соответствующего seam.

**Документационные изменения каждой строки:** актуализировать соответствующий раздел [DESIGN_SYSTEM.md](DESIGN_SYSTEM.md), [USER_MINIAPP_UX_CONTRACT.md](USER_MINIAPP_UX_CONTRACT.md), [API_CONTRACTS.md](API_CONTRACTS.md), [DATA_MODEL.md](DATA_MODEL.md), добавить evidence для AC07 в [ACCEPTANCE.md](ACCEPTANCE.md) и согласованный CHANGE_MAP. **Применимые утверждённые продуктовые решения / остаточные gates каждой строки:** R1-D02, R1-D03.

| id | deps | Точный результат и критерий реализации | Тесты / проверка результата | Сложность |
|---|---|---|---|---|
| R1-07.01 | R1-02.05,R1-03.05 | Общие design tokens, компоненты и состояния из референса; критерий: palette/type/spacing/components едины; числа макета помечены демонстрационными. | Visual-token review: palette/type/spacing/components едины; числа макета помечены демонстрационными. Фактическое исполнение NOT_RUN. | M |
| R1-07.02 | R1-07.01 | Отдельные user/admin origins и shell при одном backend; критерий: user entry не предоставляет admin scope, оба клиента используют общую DB identity. | Origin test: user entry не предоставляет admin scope, оба клиента используют общую DB identity. Фактическое исполнение NOT_RUN. | M |
| R1-07.03 | R1-07.02 | Admin главная FLOW BRIDGE и пять разделов без demo-метрик; критерий: FLOW BRIDGE и пять разделов, нет @ITHRONIC и reference fake metrics. | Admin screenshot test: FLOW BRIDGE и пять разделов, нет @ITHRONIC и reference fake metrics. Фактическое исполнение NOT_RUN. | L |
| R1-07.04 | R1-07.03 | User главная с пятью разделами и вложенной библиотекой; критерий: пять главных пунктов, четыре студии и вложенная библиотека reachable. | User route test: пять главных пунктов, четыре студии и вложенная библиотека reachable. Фактическое исполнение NOT_RUN. | M |
| R1-07.05 | R1-07.04 | Responsive 320/360/390/430/Desktop, safe areas, focus и BackButton; критерий: на 320/360/390/430/Desktop нет horizontal scroll; focus/Back/safe-area работают. | Responsive test: на 320/360/390/430/Desktop нет horizontal scroll; focus/Back/safe-area работают. Фактическое исполнение NOT_RUN. | L |

## R1-08 — Статистика аудитории и событий из реальных данных

**Для каждой строки:** приоритет P1; writer: analytics/backend; технический контракт: [BACKEND_CONTRACTS.md](BACKEND_CONTRACTS.md) (семейство BC09; точные операции определены там). UX/API/data: [ADMIN_MINIAPP_UX_CONTRACT.md](ADMIN_MINIAPP_UX_CONTRACT.md), [API_CONTRACTS.md](API_CONTRACTS.md), [DATA_MODEL.md](DATA_MODEL.md).

**Файловая область / lock:** src/elevenbot/operations_read_model.py, job_timeline.py, aggregate.py; miniapp/backend/web.py, miniapp/frontend/app.js; новые additive event/aggregate storage только после инвентаризации. Новые структуры здесь являются предложениями для последующей реализации; не утверждается, что соответствующие routes/таблицы уже существуют. Общие файлы записываются только назначенным интегратором соответствующего seam.

**Документационные изменения каждой строки:** актуализировать соответствующий раздел [BACKEND_CONTRACTS.md](BACKEND_CONTRACTS.md), [ADMIN_MINIAPP_UX_CONTRACT.md](ADMIN_MINIAPP_UX_CONTRACT.md), [API_CONTRACTS.md](API_CONTRACTS.md), [DATA_MODEL.md](DATA_MODEL.md), добавить evidence для AC08 в [ACCEPTANCE.md](ACCEPTANCE.md) и согласованный CHANGE_MAP. **Применимые утверждённые продуктовые решения / остаточные gates каждой строки:** R1-D06.

| id | deps | Точный результат и критерий реализации | Тесты / проверка результата | Сложность |
|---|---|---|---|---|
| R1-08.01 | R1-03.05,R1-07.05 | Определения meaningful events, timezone и границ периодов; критерий: health/polling не meaningful activity; timezone и интервалы заданы явно. | Definition test: health/polling не meaningful activity; timezone и интервалы заданы явно. Фактическое исполнение NOT_RUN. | M |
| R1-08.02 | R1-08.01 | Durable activity events с дедупликацией по identity/channel; критерий: duplicate event не увеличивает union DAU; channel breakdown не удваивает пользователя. | Event test: duplicate event не увеличивает union DAU; channel breakdown не удваивает пользователя. Фактическое исполнение NOT_RUN. | M |
| R1-08.03 | R1-08.02 | Bounded audience, DAU и сопоставимые агрегаты без выдуманной истории; критерий: граничный timestamp попадает ровно в один interval; нулевая база даёт н/д. | Aggregate test: граничный timestamp попадает ровно в один interval; нулевая база даёт н/д. Фактическое исполнение NOT_RUN. | L |
| R1-08.04 | R1-08.03 | Раздельные финансовые paid/manual/demo/referral показатели; критерий: manual/synthetic не real payer; разные валюты не складываются. | Finance test: manual/synthetic не real payer; разные валюты не складываются. Фактическое исполнение NOT_RUN. | M |
| R1-08.05 | R1-08.04 | Dashboard с unavailable/empty состояниями и сверкой первичных данных; критерий: значения совпадают с fixture SQL, unavailable отображается без fake zero. | Dashboard test: значения совпадают с fixture SQL, unavailable отображается без fake zero. Фактическое исполнение NOT_RUN. | L |

## R1-09 — Общий сегментатор и долговечная очередь коммуникаций

**Для каждой строки:** приоритет P0; writer: communications/backend; технический контракт: [COMMUNICATION_CONTRACT.md](COMMUNICATION_CONTRACT.md) (семейство BC10; точные операции определены там). UX/API/data: [ADMIN_MINIAPP_UX_CONTRACT.md](ADMIN_MINIAPP_UX_CONTRACT.md), [API_CONTRACTS.md](API_CONTRACTS.md), [DATA_MODEL.md](DATA_MODEL.md).

**Файловая область / lock:** src/elevenbot/broadcasts.py, consent.py, admission.py, telegram.py; miniapp/backend/web.py; будущие campaign recipient/segment/poll-answer schemas; tests/test_broadcasts.py. Новые структуры здесь являются предложениями для последующей реализации; не утверждается, что соответствующие routes/таблицы уже существуют. Общие файлы записываются только назначенным интегратором соответствующего seam.

**Документационные изменения каждой строки:** актуализировать соответствующий раздел [COMMUNICATION_CONTRACT.md](COMMUNICATION_CONTRACT.md), [ADMIN_MINIAPP_UX_CONTRACT.md](ADMIN_MINIAPP_UX_CONTRACT.md), [API_CONTRACTS.md](API_CONTRACTS.md), [DATA_MODEL.md](DATA_MODEL.md), добавить evidence для AC09 в [ACCEPTANCE.md](ACCEPTANCE.md) и согласованный CHANGE_MAP. **Применимые утверждённые продуктовые решения / остаточные gates каждой строки:** R1-D06, R1-D08.

| id | deps | Точный результат и критерий реализации | Тесты / проверка результата | Сложность |
|---|---|---|---|---|
| R1-09.01 | R1-03.05,R1-04.05,R1-21.05 | Typed ALL/ANY сегменты по consent, admission, top-up и ответам; критерий: ALL/ANY дают ожидаемые множества без дублей; нет consent — исключение. | Predicate test: ALL/ANY дают ожидаемые множества без дублей; нет consent — исключение. Фактическое исполнение NOT_RUN. | M |
| R1-09.02 | R1-09.01 | Preview count без дублей и versioned audience snapshot; критерий: preview count равен unique recipients зафиксированной revision. | Snapshot test: preview count равен unique recipients зафиксированной revision. Фактическое исполнение NOT_RUN. | M |
| R1-09.03 | R1-09.02 | Durable очередь с обязательными exclusions перед доставкой; критерий: revoke consent после preview исключает адресата перед send. | Delivery-race test: revoke consent после preview исключает адресата перед send. Фактическое исполнение NOT_RUN. | L |
| R1-09.04 | R1-09.03 | RetryAfter, stop, fencing и unknown delivery без слепого повтора; критерий: restart/RetryAfter не дублирует принятую стадию; unknown имеет bounded retry. | Worker test: restart/RetryAfter не дублирует принятую стадию; unknown имеет bounded retry. Фактическое исполнение NOT_RUN. | M |
| R1-09.05 | R1-09.04 | Общие delivery/click counters и API accepted без read-receipt утверждений; критерий: API accepted не называется read; повтор события не удваивает unique recipient. | Counter test: API accepted не называется read; повтор события не удваивает unique recipient. Фактическое исполнение NOT_RUN. | L |

## R1-10 — Нативные опросы, ответы и сегменты по прошлым ответам

**Для каждой строки:** приоритет P1; writer: communications polls; технический контракт: [COMMUNICATION_CONTRACT.md](COMMUNICATION_CONTRACT.md) (семейство BC10/BC11; точные операции определены там). UX/API/data: [ADMIN_MINIAPP_UX_CONTRACT.md](ADMIN_MINIAPP_UX_CONTRACT.md), [API_CONTRACTS.md](API_CONTRACTS.md), [DATA_MODEL.md](DATA_MODEL.md).

**Файловая область / lock:** src/elevenbot/telegram.py, broadcasts.py; miniapp/backend/web.py, miniapp/frontend/app.js; предлагаемый poll service/storage; tests/test_broadcasts.py плюс новые poll tests. Новые структуры здесь являются предложениями для последующей реализации; не утверждается, что соответствующие routes/таблицы уже существуют. Общие файлы записываются только назначенным интегратором соответствующего seam.

**Документационные изменения каждой строки:** актуализировать соответствующий раздел [COMMUNICATION_CONTRACT.md](COMMUNICATION_CONTRACT.md), [ADMIN_MINIAPP_UX_CONTRACT.md](ADMIN_MINIAPP_UX_CONTRACT.md), [API_CONTRACTS.md](API_CONTRACTS.md), [DATA_MODEL.md](DATA_MODEL.md), добавить evidence для AC10 в [ACCEPTANCE.md](ACCEPTANCE.md) и согласованный CHANGE_MAP. **Применимые утверждённые продуктовые решения / остаточные gates каждой строки:** R1-D06.

| id | deps | Точный результат и критерий реализации | Тесты / проверка результата | Сложность |
|---|---|---|---|---|
| R1-10.01 | R1-07.05,R1-09.05 | Constructor неанонимного poll с disclosure и versioned options; критерий: anonymous poll не допускается для персональных сегментов; option mapping versioned. | Constructor test: anonymous poll не допускается для персональных сегментов; option mapping versioned. Фактическое исполнение NOT_RUN. | M |
| R1-10.02 | R1-10.01 | Preview, test-send и подтверждённая доставка только allowlist; критерий: test-send вне allowlist запрещён, без confirm массовый старт невозможен. | Delivery test: test-send вне allowlist запрещён, без confirm массовый старт невозможен. Фактическое исполнение NOT_RUN. | M |
| R1-10.03 | R1-10.02 | Persistence poll_answer, change/retract/multi и дедуп update; критерий: change/retract/multi и duplicate update дают единственное актуальное состояние. | Answer test: change/retract/multi и duplicate update дают единственное актуальное состояние. Фактическое исполнение NOT_RUN. | L |
| R1-10.04 | R1-10.03 | История результатов, графики и owned/admin reads; критерий: chart totals совпадают с stored answers, чужие private reads denied. | History test: chart totals совпадают с stored answers, чужие private reads denied. Фактическое исполнение NOT_RUN. | M |
| R1-10.05 | R1-10.04 | Сегменты прошлых ответов ALL/ANY и restart проверка; критерий: прошлый изменённый ответ меняет ALL/ANY membership, restart не возвращает старый. | Segment test: прошлый изменённый ответ меняет ALL/ANY membership, restart не возвращает старый. Фактическое исполнение NOT_RUN. | L |

## R1-11 — Рассылки: media/buttons preview, история и измеримые клики

**Для каждой строки:** приоритет P1; writer: communications broadcasts; технический контракт: [COMMUNICATION_CONTRACT.md](COMMUNICATION_CONTRACT.md) (семейство BC11; точные операции определены там). UX/API/data: [ADMIN_MINIAPP_UX_CONTRACT.md](ADMIN_MINIAPP_UX_CONTRACT.md), [API_CONTRACTS.md](API_CONTRACTS.md), [DATA_MODEL.md](DATA_MODEL.md).

**Файловая область / lock:** src/elevenbot/broadcasts.py, telegram.py; miniapp/backend/web.py, miniapp/frontend/app.js; новые click/step events при необходимости; tests/test_broadcasts.py. Новые структуры здесь являются предложениями для последующей реализации; не утверждается, что соответствующие routes/таблицы уже существуют. Общие файлы записываются только назначенным интегратором соответствующего seam.

**Документационные изменения каждой строки:** актуализировать соответствующий раздел [COMMUNICATION_CONTRACT.md](COMMUNICATION_CONTRACT.md), [ADMIN_MINIAPP_UX_CONTRACT.md](ADMIN_MINIAPP_UX_CONTRACT.md), [API_CONTRACTS.md](API_CONTRACTS.md), [DATA_MODEL.md](DATA_MODEL.md), добавить evidence для AC11 в [ACCEPTANCE.md](ACCEPTANCE.md) и согласованный CHANGE_MAP. **Применимые утверждённые продуктовые решения / остаточные gates каждой строки:** R1-D06, R1-D08.

| id | deps | Точный результат и критерий реализации | Тесты / проверка результата | Сложность |
|---|---|---|---|---|
| R1-11.01 | R1-07.05,R1-09.05 | Versioned draft editor текста, entities, media и кнопок; критерий: versioned text/entities/button payload сохраняется без unsafe HTML/URL. | Draft test: versioned text/entities/button payload сохраняется без unsafe HTML/URL. Фактическое исполнение NOT_RUN. | M |
| R1-11.02 | R1-11.01 | Безопасный preview и явное подтверждение snapshot аудитории; критерий: изменившийся draft требует нового preview/confirm и не запускает старую аудиторию. | Preview test: изменившийся draft требует нового preview/confirm и не запускает старую аудиторию. Фактическое исполнение NOT_RUN. | M |
| R1-11.03 | R1-11.02 | Album sendMediaGroup и отдельное сообщение с клавиатурой; критерий: keyboard идёт отдельным message; partial failure не повторяет уже принятый album. | Album test: keyboard идёт отдельным message; partial failure не повторяет уже принятый album. Фактическое исполнение NOT_RUN. | L |
| R1-11.04 | R1-11.03 | Opaque tracked clicks, total/unique и CTR от API accepted; критерий: opaque ID не открывает произвольный redirect; repeated click меняет total, не unique. | Click test: opaque ID не открывает произвольный redirect; repeated click меняет total, не unique. Фактическое исполнение NOT_RUN. | M |
| R1-11.05 | R1-11.04 | История стадий, stop/retry и partial-send recovery без дублей; критерий: stop прекращает будущие стадии; restart не повторяет известную успешную отправку. | Recovery test: stop прекращает будущие стадии; restart не повторяет известную успешную отправку. Фактическое исполнение NOT_RUN. | L |

## R1-12 — Безопасный декларативный конструктор API и registry lifecycle

**Для каждой строки:** приоритет P0; writer: provider/backend; технический контракт: [PROVIDER_TEMPLATE_CONTRACT.md](PROVIDER_TEMPLATE_CONTRACT.md) (семейство BC05; точные операции определены там). UX/API/data: [ADMIN_MINIAPP_UX_CONTRACT.md](ADMIN_MINIAPP_UX_CONTRACT.md), [API_CONTRACTS.md](API_CONTRACTS.md), [DATA_MODEL.md](DATA_MODEL.md).

**Файловая область / lock:** src/elevenbot/provider_manifest.py, provider_lifecycle.py, providers.py, discovery.py, provider_execution.py, anymodel.py, fal.py; будущие durable registry/template records, egress guard и secret reference service. Новые структуры здесь являются предложениями для последующей реализации; не утверждается, что соответствующие routes/таблицы уже существуют. Общие файлы записываются только назначенным интегратором соответствующего seam.

**Документационные изменения каждой строки:** актуализировать соответствующий раздел [PROVIDER_TEMPLATE_CONTRACT.md](PROVIDER_TEMPLATE_CONTRACT.md), [ADMIN_MINIAPP_UX_CONTRACT.md](ADMIN_MINIAPP_UX_CONTRACT.md), [API_CONTRACTS.md](API_CONTRACTS.md), [DATA_MODEL.md](DATA_MODEL.md), добавить evidence для AC12 в [ACCEPTANCE.md](ACCEPTANCE.md) и согласованный CHANGE_MAP. **Применимые утверждённые продуктовые решения / остаточные gates каждой строки:** R1-D09.

| id | deps | Точный результат и критерий реализации | Тесты / проверка результата | Сложность |
|---|---|---|---|---|
| R1-12.01 | R1-01.05,R1-03.05 | Декларативные sync JSON, async create/poll и multipart схемы; критерий: sync/async/multipart валидируются отдельно; executable code отвергается. | Schema fixtures: sync/async/multipart валидируются отдельно; executable code отвергается. Фактическое исполнение NOT_RUN. | M |
| R1-12.02 | R1-12.01 | Server secret references и HTTPS egress/SSRF guard; критерий: private/link-local/metadata и DNS rebinding blocked, secret отсутствует в UI/logs. | SSRF suite: private/link-local/metadata и DNS rebinding blocked, secret отсутствует в UI/logs. Фактическое исполнение NOT_RUN. | M |
| R1-12.03 | R1-12.02 | Persist draft/validate/read-only preview/fixture test версии; критерий: read-only preview не создаёт paid job; fixture result привязан к версии. | Lifecycle test: read-only preview не создаёт paid job; fixture result привязан к версии. Фактическое исполнение NOT_RUN. | L |
| R1-12.04 | R1-12.03 | Publish/disable/rollback registry с audit и runtime binding; критерий: stale CAS denied, rollback сохраняет предыдущие версии и actor audit. | Publish test: stale CAS denied, rollback сохраняет предыдущие версии и actor audit. Фактическое исполнение NOT_RUN. | M |
| R1-12.05 | R1-12.04 | Bounded catalogue/balance/result download и отрицательные security fixtures; критерий: redirect/result URL проходит тот же guard; timeout/oversized body прерывает bounded request. | Egress test: redirect/result URL проходит тот же guard; timeout/oversized body прерывает bounded request. Фактическое исполнение NOT_RUN. | L |

## R1-13 — Подключённые агрегаторы и их read-only балансы

**Для каждой строки:** приоритет P1; writer: provider/frontend; технический контракт: [PROVIDER_TEMPLATE_CONTRACT.md](PROVIDER_TEMPLATE_CONTRACT.md) (семейство BC05; точные операции определены там). UX/API/data: [ADMIN_MINIAPP_UX_CONTRACT.md](ADMIN_MINIAPP_UX_CONTRACT.md), [API_CONTRACTS.md](API_CONTRACTS.md), [DATA_MODEL.md](DATA_MODEL.md).

**Файловая область / lock:** src/elevenbot/discovery.py, provider_lifecycle.py, operations_read_model.py; miniapp/backend/web.py, miniapp/frontend/app.js; существующие adapters +capability balance. Новые структуры здесь являются предложениями для последующей реализации; не утверждается, что соответствующие routes/таблицы уже существуют. Общие файлы записываются только назначенным интегратором соответствующего seam.

**Документационные изменения каждой строки:** актуализировать соответствующий раздел [PROVIDER_TEMPLATE_CONTRACT.md](PROVIDER_TEMPLATE_CONTRACT.md), [ADMIN_MINIAPP_UX_CONTRACT.md](ADMIN_MINIAPP_UX_CONTRACT.md), [API_CONTRACTS.md](API_CONTRACTS.md), [DATA_MODEL.md](DATA_MODEL.md), добавить evidence для AC13 в [ACCEPTANCE.md](ACCEPTANCE.md) и согласованный CHANGE_MAP. **Применимые утверждённые продуктовые решения / остаточные gates каждой строки:** R1-D09.

| id | deps | Точный результат и критерий реализации | Тесты / проверка результата | Сложность |
|---|---|---|---|---|
| R1-13.01 | R1-07.05,R1-12.05 | Список и карточка provider binding со статусами и timestamp; критерий: два одинаковых display names имеют разные binding IDs и реальные timestamps. | Read-model test: два одинаковых display names имеют разные binding IDs и реальные timestamps. Фактическое исполнение NOT_RUN. | M |
| R1-13.02 | R1-13.01 | Read-only balance с units и unsupported/stale/unavailable вместо нуля; критерий: unsupported/stale/unavailable различны и не преобразуются в numeric zero. | Balance test: unsupported/stale/unavailable различны и не преобразуются в numeric zero. Фактическое исполнение NOT_RUN. | M |
| R1-13.03 | R1-13.02 | Catalogue refresh с устойчивыми model IDs и revision; критерий: catalogue revision меняется без пересоздания stable model ID. | Refresh test: catalogue revision меняется без пересоздания stable model ID. Фактическое исполнение NOT_RUN. | L |
| R1-13.04 | R1-13.03 | Disable/archive без удаления references старых работ; критерий: disabled provider не принимает новые jobs, старая работа по binding открывается. | Archive test: disabled provider не принимает новые jobs, старая работа по binding открывается. Фактическое исполнение NOT_RUN. | M |
| R1-13.05 | R1-13.04 | Admin состояния ошибок, masked secrets и restart read-model; критерий: masked credential не возвращается JSON; restart сохраняет registry status. | UI/security test: masked credential не возвращается JSON; restart сохраняет registry status. Фактическое исполнение NOT_RUN. | L |

## R1-14 — Versioned category/model/provider routing и capabilities

**Для каждой строки:** приоритет P0; writer: catalogue/backend; технический контракт: [PROVIDER_TEMPLATE_CONTRACT.md](PROVIDER_TEMPLATE_CONTRACT.md) (семейство BC04/BC05; точные операции определены там). UX/API/data: [ADMIN_MINIAPP_UX_CONTRACT.md](ADMIN_MINIAPP_UX_CONTRACT.md), [API_CONTRACTS.md](API_CONTRACTS.md), [DATA_MODEL.md](DATA_MODEL.md).

**Файловая область / lock:** `src/elevenbot/model_capabilities.py`, `speech_capabilities.py`, `model_policy.py`, `model_visibility.py`, `providers.py`, `provider_execution.py`, `submission.py`, `task_launch.py`; `miniapp/backend/web.py`. Новые версии маршрутов и их миграции — предложение для последующей реализации. Общие файлы записываются только назначенным интегратором соответствующего seam.

**Документационные изменения каждой строки:** актуализировать соответствующий раздел [PROVIDER_TEMPLATE_CONTRACT.md](PROVIDER_TEMPLATE_CONTRACT.md), [ADMIN_MINIAPP_UX_CONTRACT.md](ADMIN_MINIAPP_UX_CONTRACT.md), [API_CONTRACTS.md](API_CONTRACTS.md), [DATA_MODEL.md](DATA_MODEL.md), добавить evidence для AC14 в [ACCEPTANCE.md](ACCEPTANCE.md) и согласованный CHANGE_MAP. **Применимые утверждённые продуктовые решения / остаточные gates каждой строки:** R1-D04, R1-D09.

| id | deps | Точный результат и критерий реализации | Тесты / проверка результата | Сложность |
|---|---|---|---|---|
| R1-14.01 | R1-12.05 | Versioned category/model/provider binding и порядок маршрутов; критерий: одинаковые display names не объединяют bindings; порядок детерминирован. | Routing test: одинаковые display names не объединяют bindings; порядок детерминирован. Фактическое исполнение NOT_RUN. | M |
| R1-14.02 | R1-14.01 | Общая schema strings/enums/files/MIME/size/count/required; критерий: invalid enum/MIME/size/count/missing required file denied одинаково в двух клиентах. | Schema test: invalid enum/MIME/size/count/missing required file denied одинаково в двух клиентах. Фактическое исполнение NOT_RUN. | M |
| R1-14.03 | R1-14.02 | Studio switches до reserve с сохранением active jobs; критерий: studio off блокирует direct API до reserve; active job и библиотека доступны. | Toggle test: studio off блокирует direct API до reserve; active job и библиотека доступны. Фактическое исполнение NOT_RUN. | L |
| R1-14.04 | R1-14.03 | Preview/publish/CAS/audit/rollback capability и visibility; критерий: stale publish denied; rollback новая revision и сохраняет audit. | Revision test: stale publish denied; rollback новая revision и сохраняет audit. Фактическое исполнение NOT_RUN. | M |
| R1-14.05 | R1-14.04 | Pinned snapshots и отсутствие paid fallback после unknown результата; критерий: active job pinned к старой revision; unknown paid POST не запускает fallback. | Execution test: active job pinned к старой revision; unknown paid POST не запускает fallback. Фактическое исполнение NOT_RUN. | L |

## R1-15 — Versioned наценки, единицы и immutable quote

**Для каждой строки:** приоритет P0; writer: finance/pricing; технический контракт: [FINANCE_CONTRACT.md](FINANCE_CONTRACT.md) (семейство BC06; точные операции определены там). UX/API/data: [ADMIN_MINIAPP_UX_CONTRACT.md](ADMIN_MINIAPP_UX_CONTRACT.md), [API_CONTRACTS.md](API_CONTRACTS.md), [DATA_MODEL.md](DATA_MODEL.md).

**Файловая область / lock:** `src/elevenbot/pricing.py`, `tariff_admin.py`, `fixture_tariff.py`, `clodex_pricing.py`, `anymodel_pricing.py`, `task_wallet.py`; `miniapp/backend/web.py`; `tests/test_fixture_tariff_roundtrip.py`. Будущие миграции версий цен резервируются отдельно. Общие файлы записываются только назначенным интегратором соответствующего seam.

**Документационные изменения каждой строки:** актуализировать соответствующий раздел [FINANCE_CONTRACT.md](FINANCE_CONTRACT.md), [ADMIN_MINIAPP_UX_CONTRACT.md](ADMIN_MINIAPP_UX_CONTRACT.md), [API_CONTRACTS.md](API_CONTRACTS.md), [DATA_MODEL.md](DATA_MODEL.md), добавить evidence для AC15 в [ACCEPTANCE.md](ACCEPTANCE.md) и согласованный CHANGE_MAP. **Применимые утверждённые продуктовые решения / остаточные gates каждой строки:** R1-D04.

| id | deps | Точный результат и критерий реализации | Тесты / проверка результата | Сложность |
|---|---|---|---|---|
| R1-15.01 | R1-14.05 | Целочисленные unit/currency/FX/markup/rounding правила; критерий: unit/currency/FX и ceil дают утверждённые integer примеры без float. | Math test: unit/currency/FX и ceil дают утверждённые integer примеры без float. Фактическое исполнение NOT_RUN. | M |
| R1-15.02 | R1-15.01 | Versioned editor per-model base cost и markup bounds; критерий: unknown cost, overflow и markup вне bounds denied до publish. | Editor test: unknown cost, overflow и markup вне bounds denied до publish. Фактическое исполнение NOT_RUN. | M |
| R1-15.03 | R1-15.02 | Server quote с immutable route/input/price snapshot; критерий: tampered client total игнорируется; immutable route/input/price version сохранены. | Quote test: tampered client total игнорируется; immutable route/input/price version сохранены. Фактическое исполнение NOT_RUN. | L |
| R1-15.04 | R1-15.03 | Confirm reserve/capture/release/refund с idempotency; критерий: duplicate confirm создаёт один reserve/capture; failure release/refund не удваивается. | Money race test: duplicate confirm создаёт один reserve/capture; failure release/refund не удваивается. Фактическое исполнение NOT_RUN. | M |
| R1-15.05 | R1-15.04 | Legacy quote и library price неизменны после publish/rollback; критерий: old unexpired quote и library settled price прежние после нового тарифа/rollback. | History test: old unexpired quote и library settled price прежние после нового тарифа/rollback. Фактическое исполнение NOT_RUN. | L |

## R1-16 — Четыре Telegram-студии по общей серверной схеме

**Для каждой строки:** приоритет P0; writer: Telegram studios; технический контракт: [TELEGRAM_UX_CONTRACT.md](TELEGRAM_UX_CONTRACT.md) (семейство BC07; точные операции определены там). UX/API/data: [USER_MINIAPP_UX_CONTRACT.md](USER_MINIAPP_UX_CONTRACT.md), [API_CONTRACTS.md](API_CONTRACTS.md), [DATA_MODEL.md](DATA_MODEL.md).

**Файловая область / lock:** `src/elevenbot/telegram.py`, `task_launch.py`, `submission.py`, `task_receipts.py`, `media_delivery.py`, `anymodel_image_jobs.py`, `video.py`, `anymodel_speech.py`, `clodex_music.py`; `tests/test_process_e2e.py`. Общие файлы записываются только назначенным интегратором соответствующего seam.

**Документационные изменения каждой строки:** актуализировать соответствующий раздел [TELEGRAM_UX_CONTRACT.md](TELEGRAM_UX_CONTRACT.md), [USER_MINIAPP_UX_CONTRACT.md](USER_MINIAPP_UX_CONTRACT.md), [API_CONTRACTS.md](API_CONTRACTS.md), [DATA_MODEL.md](DATA_MODEL.md), добавить evidence для AC16 в [ACCEPTANCE.md](ACCEPTANCE.md) и согласованный CHANGE_MAP. **Применимые утверждённые продуктовые решения / остаточные gates каждой строки:** R1-D04, R1-D09.

| id | deps | Точный результат и критерий реализации | Тесты / проверка результата | Сложность |
|---|---|---|---|---|
| R1-16.01 | R1-05.05,R1-14.05,R1-15.05 | Четыре category→model Telegram студии без обязательного агрегатора; критерий: каждая из четырёх категорий открывает модели без обязательного aggregator step. | Navigation test: каждая из четырёх категорий открывает модели без обязательного aggregator step. Фактическое исполнение NOT_RUN. | M |
| R1-16.02 | R1-16.01 | Динамические inputs и upload по общей server schema; критерий: required file/voice/ratio/duration validated сервером; unsupported combination denied. | Input test: required file/voice/ratio/duration validated сервером; unsupported combination denied. Фактическое исполнение NOT_RUN. | M |
| R1-16.03 | R1-16.02 | Server quote, цена/баланс и confirm/cancel до оплаты; критерий: до confirm видны model/unit/price/balance; cancel не резервирует деньги. | Quote test: до confirm видны model/unit/price/balance; cancel не резервирует деньги. Фактическое исполнение NOT_RUN. | L |
| R1-16.04 | R1-16.03 | Job status/result/download с safe failure/unknown; критерий: provider unknown не показывается success, result download требует ownership. | Status test: provider unknown не показывается success, result download требует ownership. Фактическое исполнение NOT_RUN. | M |
| R1-16.05 | R1-16.04 | Четыре полных прохода, duplicate submit и библиотека без лишнего списания; критерий: image/video/speech/music дают одну работу и одно списание при duplicate callback. | Four-flow test: image/video/speech/music дают одну работу и одно списание при duplicate callback. Фактическое исполнение NOT_RUN. | L |

## R1-17 — Пользовательские Mini App студии и библиотека с parity

**Для каждой строки:** приоритет P0; writer: MiniApp studios; технический контракт: [USER_MINIAPP_UX_CONTRACT.md](USER_MINIAPP_UX_CONTRACT.md) (семейство BC07/BC08; точные операции определены там). UX/API/data: [API_CONTRACTS.md](API_CONTRACTS.md), [DATA_MODEL.md](DATA_MODEL.md).

**Файловая область / lock:** `miniapp/frontend/app.js`, `style.css`, `index.html`; `miniapp/backend/web.py`, `image_commands.py`; `miniapp/openapi.json`; `miniapp/tests/works_ui.test.cjs` и HTTP-тесты. Общие файлы записываются только назначенным интегратором соответствующего seam.

**Документационные изменения каждой строки:** актуализировать соответствующий раздел [USER_MINIAPP_UX_CONTRACT.md](USER_MINIAPP_UX_CONTRACT.md), [API_CONTRACTS.md](API_CONTRACTS.md), [DATA_MODEL.md](DATA_MODEL.md), добавить evidence для AC17 в [ACCEPTANCE.md](ACCEPTANCE.md) и согласованный CHANGE_MAP. **Применимые утверждённые продуктовые решения / остаточные gates каждой строки:** R1-D02.

| id | deps | Точный результат и критерий реализации | Тесты / проверка результата | Сложность |
|---|---|---|---|---|
| R1-17.01 | R1-02.05,R1-06.05,R1-07.05,R1-14.05,R1-15.05 | User Mini App четыре студии и parity capability renderer; критерий: четыре формы используют server schema, а не отдельные frontend price rules. | Renderer test: четыре формы используют server schema, а не отдельные frontend price rules. Фактическое исполнение NOT_RUN. | M |
| R1-17.02 | R1-17.01 | Owned upload/form/back/retry с сохранением контекста; критерий: Back/retry сохраняет допустимый draft, invalid upload не отправляется. | Form test: Back/retry сохраняет допустимый draft, invalid upload не отправляется. Фактическое исполнение NOT_RUN. | M |
| R1-17.03 | R1-17.02 | Общие server quote/confirm и обработка expired session; критерий: expiry не подтверждает старую форму; tampered quote/user ID denied. | Session test: expiry не подтверждает старую форму; tampered quote/user ID denied. Фактическое исполнение NOT_RUN. | L |
| R1-17.04 | R1-17.03 | Status/result/download и библиотека с pagination 5; критерий: максимум пять, owned result/download; чужой media ID denied. | Library test: максимум пять, owned result/download; чужой media ID denied. Фактическое исполнение NOT_RUN. | M |
| R1-17.05 | R1-17.04, R1-16.05 | Четыре parity прохода и tampered user/quote/job/media отказ; критерий: те же inputs дают ту же цену и общий job; API outage не рисует fake balance. | Parity test: те же inputs дают ту же цену и общий job; API outage не рисует fake balance. Фактическое исполнение NOT_RUN. | L |

## R1-18 — Реферальные начисления по eligible top-up

**Для каждой строки:** приоритет P0; writer: finance/referrals; технический контракт: [FINANCE_CONTRACT.md](FINANCE_CONTRACT.md) (семейство BC14; точные операции определены там). UX/API/data: [ADMIN_MINIAPP_UX_CONTRACT.md](ADMIN_MINIAPP_UX_CONTRACT.md), [API_CONTRACTS.md](API_CONTRACTS.md), [DATA_MODEL.md](DATA_MODEL.md).

**Файловая область / lock:** `src/elevenbot/referrals.py`, `referral_reward_policy.py`, `referral_rewards.py`, `topups.py`, `reconciliation.py`, `task_wallet.py`; `tests/test_rf02_policy.py`, `test_ft022_referrals.py`. Будущая additive миграция хранит версию политики и происхождение события. Общие файлы записываются только назначенным интегратором соответствующего seam.

**Документационные изменения каждой строки:** актуализировать соответствующий раздел [FINANCE_CONTRACT.md](FINANCE_CONTRACT.md), [ADMIN_MINIAPP_UX_CONTRACT.md](ADMIN_MINIAPP_UX_CONTRACT.md), [API_CONTRACTS.md](API_CONTRACTS.md), [DATA_MODEL.md](DATA_MODEL.md), добавить evidence для AC18 в [ACCEPTANCE.md](ACCEPTANCE.md) и согласованный CHANGE_MAP. **Применимые утверждённые продуктовые решения / остаточные gates каждой строки:** R1-D05.

| id | deps | Точный результат и критерий реализации | Тесты / проверка результата | Сложность |
|---|---|---|---|---|
| R1-18.01 | R1-01.05,R1-03.05,R1-19.05 | Policy T0 и lineage CAPTURE_V1/TOPUP_V2/UNKNOWN_LEGACY; критерий: unknown legacy не становится eligible PAID; pre-T0 lineage и debt сохранены. | Migration test: unknown legacy не становится eligible PAID; pre-T0 lineage и debt сохранены. Фактическое исполнение NOT_RUN. | M |
| R1-18.02 | R1-18.01 | Атомарный eligible confirmed credit reward с rate/basis snapshot; критерий: repeated webhook даёт одну reward по original basis/rate snapshot. | Credit race test: repeated webhook даёт одну reward по original basis/rate snapshot. Фактическое исполнение NOT_RUN. | M |
| R1-18.03 | R1-18.02 | Запрет capture reward для TOPUP_V2 и mixed-source settlement; критерий: TOPUP_V2 capture не награждается снова; V1 часть сохраняет прежнюю policy. | Mixed-lot test: TOPUP_V2 capture не награждается снова; V1 часть сохраняет прежнюю policy. Фактическое исполнение NOT_RUN. | L |
| R1-18.04 | R1-18.03 | Full/partial refund reversal, rounding и debt без снятия bought funds; критерий: cumulative partial reversal не превышает original reward; bought funds не снимаются произвольно. | Refund test: cumulative partial reversal не превышает original reward; bought funds не снимаются произвольно. Фактическое исполнение NOT_RUN. | M |
| R1-18.05 | R1-18.04 | Cutoff/pending invoice/replay/rollback и клиентские условия/история; критерий: pending invoice учитывает durable credit boundary; rollback не делает V2 capture-eligible. | Cutoff test: pending invoice учитывает durable credit boundary; rollback не делает V2 capture-eligible. Фактическое исполнение NOT_RUN. | L |

## R1-19 — Шлюзы и пресеты пополнения с безопасной сверкой

**Для каждой строки:** приоритет P0; writer: finance/payments; технический контракт: [FINANCE_CONTRACT.md](FINANCE_CONTRACT.md) (семейство BC12; точные операции определены там). UX/API/data: [ADMIN_MINIAPP_UX_CONTRACT.md](ADMIN_MINIAPP_UX_CONTRACT.md), [API_CONTRACTS.md](API_CONTRACTS.md), [DATA_MODEL.md](DATA_MODEL.md).

**Файловая область / lock:** `src/elevenbot/topups.py`, `topup_ui.py`, `platega.py`, `platega_web.py`, `runtime_config.py`; `miniapp/backend/stars.py`, `web.py`, `frontend/app.js`. Будущая миграция настроек шлюзов определяется после сверки. Общие файлы записываются только назначенным интегратором соответствующего seam.

**Документационные изменения каждой строки:** актуализировать соответствующий раздел [FINANCE_CONTRACT.md](FINANCE_CONTRACT.md), [ADMIN_MINIAPP_UX_CONTRACT.md](ADMIN_MINIAPP_UX_CONTRACT.md), [API_CONTRACTS.md](API_CONTRACTS.md), [DATA_MODEL.md](DATA_MODEL.md), добавить evidence для AC19 в [ACCEPTANCE.md](ACCEPTANCE.md) и согласованный CHANGE_MAP. **Применимые утверждённые продуктовые решения / остаточные gates каждой строки:** R1-D04.

| id | deps | Точный результат и критерий реализации | Тесты / проверка результата | Сложность |
|---|---|---|---|---|
| R1-19.01 | R1-03.05,R1-07.05 | Versioned gateway/currency presets с preview и audit; критерий: positive minor units, no duplicates, gateway/currency scope и order сохранены. | Preset test: positive minor units, no duplicates, gateway/currency scope и order сохранены. Фактическое исполнение NOT_RUN. | M |
| R1-19.02 | R1-19.01 | Enable/disable с deployment gates и masked credentials; критерий: UI enable не обходит deployment gate; secret только masked. | Gateway test: UI enable не обходит deployment gate; secret только masked. Фактическое исполнение NOT_RUN. | M |
| R1-19.03 | R1-19.02 | Ноль gateways: точный текст отказа и backend deny new invoice; критерий: точный текст На данный момент пополнения не принимаются и API deny new invoice. | Zero-gateway test: точный текст На данный момент пополнения не принимаются и API deny new invoice. Фактическое исполнение NOT_RUN. | L |
| R1-19.04 | R1-19.03 | Reconciliation прежних invoices после disable и webhook replay; критерий: старый pending после disable подтверждается один раз, refund/webhook продолжаются. | Reconcile test: старый pending после disable подтверждается один раз, refund/webhook продолжаются. Фактическое исполнение NOT_RUN. | M |
| R1-19.05 | R1-19.04 | Parity двух клиентов, stale buttons и immutable pending invoice; критерий: stale button не создаёт invoice по выключенному gateway; старый snapshot неизменен. | Client test: stale button не создаёт invoice по выключенному gateway; старый snapshot неизменен. Фактическое исполнение NOT_RUN. | L |

## R1-20 — Подтверждённое ручное начисление через ledger

**Для каждой строки:** приоритет P0; writer: finance/ledger; технический контракт: [FINANCE_CONTRACT.md](FINANCE_CONTRACT.md) (семейство BC13; точные операции определены там). UX/API/data: [ADMIN_MINIAPP_UX_CONTRACT.md](ADMIN_MINIAPP_UX_CONTRACT.md), [API_CONTRACTS.md](API_CONTRACTS.md), [DATA_MODEL.md](DATA_MODEL.md).

**Файловая область / lock:** `src/elevenbot/task_wallet.py`, `reconciliation.py`, `operations_objects.py`; `miniapp/backend/web.py`, `frontend/app.js`. Новые команда ручного зачисления и аудит/миграция — предложения для последующей реализации. Общие файлы записываются только назначенным интегратором соответствующего seam.

**Документационные изменения каждой строки:** актуализировать соответствующий раздел [FINANCE_CONTRACT.md](FINANCE_CONTRACT.md), [ADMIN_MINIAPP_UX_CONTRACT.md](ADMIN_MINIAPP_UX_CONTRACT.md), [API_CONTRACTS.md](API_CONTRACTS.md), [DATA_MODEL.md](DATA_MODEL.md), добавить evidence для AC20 в [ACCEPTANCE.md](ACCEPTANCE.md) и согласованный CHANGE_MAP. **Применимые утверждённые продуктовые решения / остаточные gates каждой строки:** R1-D07.

| id | deps | Точный результат и критерий реализации | Тесты / проверка результата | Сложность |
|---|---|---|---|---|
| R1-20.01 | R1-03.05,R1-19.05 | Поиск существующего account по ID/username с подтверждением ID; критерий: unknown/ambiguous username не выбирает произвольный account; confirm numeric ID обязателен. | Lookup test: unknown/ambiguous username не выбирает произвольный account; confirm numeric ID обязателен. Фактическое исполнение NOT_RUN. | M |
| R1-20.02 | R1-20.01 | Preview amount/unit/reason и before/after с утверждённым лимитом; критерий: 0/negative/limit+1 denied; preview before/after вычислен сервером. | Bound test: 0/negative/limit+1 denied; preview before/after вычислен сервером. Фактическое исполнение NOT_RUN. | M |
| R1-20.03 | R1-20.02 | Атомарный idempotent manual/promotional ledger posting; критерий: replay key создаёт одну manual/promotional ledger запись без UPDATE balance. | Posting race test: replay key создаёт одну manual/promotional ledger запись без UPDATE balance. Фактическое исполнение NOT_RUN. | L |
| R1-20.04 | R1-20.03 | Receipt/notification/audit без PAID и referral eligibility; критерий: manual credit не PAID/referral basis; receipt содержит actor/target/reason. | Funding test: manual credit не PAID/referral basis; receipt содержит actor/target/reason. Фактическое исполнение NOT_RUN. | M |
| R1-20.05 | R1-20.04 | Replay/concurrent revoke/unknown account и границы 0/negative/limit+1; критерий: роль отозвана между preview/confirm — отказ без проводки; restart/replay не удваивает. | Revocation test: роль отозвана между preview/confirm — отказ без проводки; restart/replay не удваивает. Фактическое исполнение NOT_RUN. | L |

## R1-21 — Редактор юридических документов и версионированное согласие

**Для каждой строки:** приоритет P0; writer: legal/shared services; технический контракт: [OPERATIONS_SETTINGS_CONTRACT.md](OPERATIONS_SETTINGS_CONTRACT.md) (семейство BC15; точные операции определены там). UX/API/data: [ADMIN_MINIAPP_UX_CONTRACT.md](ADMIN_MINIAPP_UX_CONTRACT.md), [API_CONTRACTS.md](API_CONTRACTS.md), [DATA_MODEL.md](DATA_MODEL.md).

**Файловая область / lock:** `src/elevenbot/consent.py`, `legal/terms.md`, `legal/privacy.md`, `telegram.py`; `miniapp/backend/web.py`, `frontend/app.js`. Будущие хранилище версий и миграция документов определяются отдельным решением. Общие файлы записываются только назначенным интегратором соответствующего seam.

**Документационные изменения каждой строки:** актуализировать соответствующий раздел [OPERATIONS_SETTINGS_CONTRACT.md](OPERATIONS_SETTINGS_CONTRACT.md), [ADMIN_MINIAPP_UX_CONTRACT.md](ADMIN_MINIAPP_UX_CONTRACT.md), [API_CONTRACTS.md](API_CONTRACTS.md), [DATA_MODEL.md](DATA_MODEL.md), добавить evidence для AC21 в [ACCEPTANCE.md](ACCEPTANCE.md) и согласованный CHANGE_MAP. **Применимые утверждённые продуктовые решения / остаточные gates каждой строки:** R1-D08.

| id | deps | Точный результат и критерий реализации | Тесты / проверка результата | Сложность |
|---|---|---|---|---|
| R1-21.01 | R1-03.05,R1-07.05 | Initial import legal Markdown в единую published authority; критерий: initial version/hash совпадают с MD; MD не остаётся вторым live writer. | Import test: initial version/hash совпадают с MD; MD не остаётся вторым live writer. Фактическое исполнение NOT_RUN. | M |
| R1-21.02 | R1-21.01 | Draft editor и safe Markdown preview без container writes; критерий: unsafe HTML/path write denied; read-only container не требует записи package MD. | Preview test: unsafe HTML/path write denied; read-only container не требует записи package MD. Фактическое исполнение NOT_RUN. | M |
| R1-21.03 | R1-21.02 | Explicit publish version/hash/audit и rollback новой версией; критерий: explicit confirm, audit и monotonic version; rollback не удаляет старую. | Publish test: explicit confirm, audit и monotonic version; rollback не удаляет старую. Фактическое исполнение NOT_RUN. | L |
| R1-21.04 | R1-21.03 | Current consent в обоих клиентах и communication eligibility; критерий: оба клиента и сегментатор требуют одну current version; stale consent denied. | Consent test: оба клиента и сегментатор требуют одну current version; stale consent denied. Фактическое исполнение NOT_RUN. | M |
| R1-21.05 | R1-21.04 | Upgrade/history/export и unsafe HTML/stale consent отказ; критерий: restart/upgrade сохраняет prior consents/hash/history; export воспроизводим. | Recovery test: restart/upgrade сохраняет prior consents/hash/history; export воспроизводим. Фактическое исполнение NOT_RUN. | L |

## R1-22 — Репорты: cooldown, report-ban и ответы в двух клиентах

**Для каждой строки:** приоритет P1; writer: support/backend; технический контракт: [OPERATIONS_SETTINGS_CONTRACT.md](OPERATIONS_SETTINGS_CONTRACT.md) (семейство BC16; точные операции определены там). UX/API/data: [ADMIN_MINIAPP_UX_CONTRACT.md](ADMIN_MINIAPP_UX_CONTRACT.md), [API_CONTRACTS.md](API_CONTRACTS.md), [DATA_MODEL.md](DATA_MODEL.md).

**Файловая область / lock:** `src/elevenbot/support_tickets.py`, `telegram_operations.py`, `core.py`; `miniapp/backend/web.py`, `frontend/app.js`; `tests/test_sl02_support_tickets.py`. Будущая схема лимитов/банов резервируется отдельно. Общие файлы записываются только назначенным интегратором соответствующего seam.

**Документационные изменения каждой строки:** актуализировать соответствующий раздел [OPERATIONS_SETTINGS_CONTRACT.md](OPERATIONS_SETTINGS_CONTRACT.md), [ADMIN_MINIAPP_UX_CONTRACT.md](ADMIN_MINIAPP_UX_CONTRACT.md), [API_CONTRACTS.md](API_CONTRACTS.md), [DATA_MODEL.md](DATA_MODEL.md), добавить evidence для AC22 в [ACCEPTANCE.md](ACCEPTANCE.md) и согласованный CHANGE_MAP. **Применимые утверждённые продуктовые решения / остаточные gates каждой строки:** R1-D08.

| id | deps | Точный результат и критерий реализации | Тесты / проверка результата | Сложность |
|---|---|---|---|---|
| R1-22.01 | R1-03.05,R1-07.05 | Общий atomic cooldown new report и retry-after двух клиентов; критерий: bot и Mini App create одновременно дают один новый ticket и retry-after. | Cooldown race test: bot и Mini App create одновременно дают один новый ticket и retry-after. Фактическое исполнение NOT_RUN. | M |
| R1-22.02 | R1-22.01 | Report-only ban/unban с actor/reason/audit; критерий: report-ban блокирует лишь new create, unban/audit доступны текущему admin. | Ban test: report-ban блокирует лишь new create, unban/audit доступны текущему admin. Фактическое исполнение NOT_RUN. | M |
| R1-22.03 | R1-22.02 | Owned text/image storage по утверждённым MIME/size/count; критерий: утверждённые MIME/size/count соблюдены; чужой owned URL denied. | Attachment test: утверждённые MIME/size/count соблюдены; чужой owned URL denied. Фактическое исполнение NOT_RUN. | L |
| R1-22.04 | R1-22.03 | Operator inbox/reply/history в обоих клиентах во время report-ban; критерий: забаненный на reports читает историю и ответ оператора в обоих клиентах. | Reply test: забаненный на reports читает историю и ответ оператора в обоих клиентах. Фактическое исполнение NOT_RUN. | M |
| R1-22.05 | R1-22.04, R1-21.05 | Concurrent create/replay/IDOR и сохранение денег/генераций при бане; критерий: duplicate request не создаёт второй ticket; ban не меняет wallet/jobs. | Isolation test: duplicate request не создаёт второй ticket; ban не меняет wallet/jobs. Фактическое исполнение NOT_RUN. | L |

## R1-23 — Маршрутизация уведомлений по группам и темам

**Для каждой строки:** приоритет P1; writer: notifications/backend; технический контракт: [OPERATIONS_SETTINGS_CONTRACT.md](OPERATIONS_SETTINGS_CONTRACT.md) (семейство BC17; точные операции определены там). UX/API/data: [ADMIN_MINIAPP_UX_CONTRACT.md](ADMIN_MINIAPP_UX_CONTRACT.md), [API_CONTRACTS.md](API_CONTRACTS.md), [DATA_MODEL.md](DATA_MODEL.md).

**Файловая область / lock:** `src/elevenbot/telegram.py`, `task_receipts.py`, `support_tickets.py`, `topups.py`, `job_timeline.py`; `miniapp/backend/web.py`, `frontend/app.js`. Модуль маршрутизации уведомлений/outbox и его schema — будущие предложения. Общие файлы записываются только назначенным интегратором соответствующего seam.

**Документационные изменения каждой строки:** актуализировать соответствующий раздел [OPERATIONS_SETTINGS_CONTRACT.md](OPERATIONS_SETTINGS_CONTRACT.md), [ADMIN_MINIAPP_UX_CONTRACT.md](ADMIN_MINIAPP_UX_CONTRACT.md), [API_CONTRACTS.md](API_CONTRACTS.md), [DATA_MODEL.md](DATA_MODEL.md), добавить evidence для AC23 в [ACCEPTANCE.md](ACCEPTANCE.md) и согласованный CHANGE_MAP. **Применимые утверждённые продуктовые решения / остаточные gates каждой строки:** R1-D08.

| id | deps | Точный результат и критерий реализации | Тесты / проверка результата | Сложность |
|---|---|---|---|---|
| R1-23.01 | R1-03.05,R1-19.05,R1-22.05 | DB default/override/disable routes шести типов событий; критерий: default/override/disable определены для top-up, четырёх studios и report. | Route test: default/override/disable определены для top-up, четырёх studios и report. Фактическое исполнение NOT_RUN. | M |
| R1-23.02 | R1-23.01 | Transactional outbox из committed top-up/job/report событий; критерий: rollback business txn не публикует event; committed event имеет unique dedup key. | Outbox test: rollback business txn не публикует event; committed event имеет unique dedup key. Фактическое исполнение NOT_RUN. | M |
| R1-23.03 | R1-23.02 | Разрешённый group/topic test-send и проверка прав; критерий: invalid group/thread/missing rights дают явную ошибку, чужой test target запрещён. | Target test: invalid group/thread/missing rights дают явную ошибку, чужой test target запрещён. Фактическое исполнение NOT_RUN. | L |
| R1-23.04 | R1-23.03 | Delivery status/retry/dedup/unknown после restart; критерий: restart не повторяет known success; unknown outcome не скрывается как delivered. | Retry test: restart не повторяет known success; unknown outcome не скрывается как delivered. Фактическое исполнение NOT_RUN. | M |
| R1-23.05 | R1-23.04, R1-16.05, R1-17.05 | Safe payload без secrets/private URL/prompt и независимость business commit; критерий: нет secret/private URL/prompt; send error не откатывает ledger/job/report. | Payload test: нет secret/private URL/prompt; send error не откатывает ledger/job/report. Фактическое исполнение NOT_RUN. | L |

## R1-24 — Целостные пользовательские разделы и parity

**Для каждой строки:** приоритет P0; writer: user experience integration; технический контракт: [USER_MINIAPP_UX_CONTRACT.md](USER_MINIAPP_UX_CONTRACT.md) (семейство BC08/BC12/BC14/BC15/BC16; точные операции определены там). UX/API/data: [API_CONTRACTS.md](API_CONTRACTS.md), [DATA_MODEL.md](DATA_MODEL.md), [TELEGRAM_UX_CONTRACT.md](TELEGRAM_UX_CONTRACT.md).

**Файловая область / lock:** `src/elevenbot/telegram.py`, `wallet_history.py`, `referrals.py`, `support_tickets.py`; `miniapp/frontend/app.js`, `backend/web.py`; `tests/test_chat_isolation.py`, `miniapp/tests/referral_ui.test.cjs`, `stars_ui.test.cjs`. Общие файлы записываются только назначенным интегратором соответствующего seam.

**Документационные изменения каждой строки:** актуализировать соответствующий раздел [USER_MINIAPP_UX_CONTRACT.md](USER_MINIAPP_UX_CONTRACT.md), [API_CONTRACTS.md](API_CONTRACTS.md), [DATA_MODEL.md](DATA_MODEL.md), [TELEGRAM_UX_CONTRACT.md](TELEGRAM_UX_CONTRACT.md), добавить evidence для AC24 в [ACCEPTANCE.md](ACCEPTANCE.md) и согласованный CHANGE_MAP. **Применимые утверждённые продуктовые решения / остаточные gates каждой строки:** R1-D03, R1-D05, R1-D07, R1-D08.

| id | deps | Точный результат и критерий реализации | Тесты / проверка результата | Сложность |
|---|---|---|---|---|
| R1-24.01 | R1-05.05,R1-07.05,R1-18.05,R1-19.05,R1-20.05,R1-21.05,R1-22.05, R1-06.05 | Личный кабинет, общий баланс и owned ledger history двух клиентов; критерий: C/D видят свой общий balance/ledger, чужой history ID denied. | Cabinet test: C/D видят свой общий balance/ledger, чужой history ID denied. Фактическое исполнение NOT_RUN. | M |
| R1-24.02 | R1-24.01 | Top-up и referral link/условия/history по текущим версиям; критерий: версия условий совпадает, ноль gateways не предлагает создать invoice., R1-06.05 | Referral/top-up test: версия условий совпадает, ноль gateways не предлагает создать invoice. Фактическое исполнение NOT_RUN. | M |
| R1-24.03 | R1-24.02 | Support replies и legal/info/help по точному дереву; критерий: ответ читается обоими клиентами и current legal доступен без команды. | Support/legal test: ответ читается обоими клиентами и current legal доступен без команды. Фактическое исполнение NOT_RUN. | L |
| R1-24.04 | R1-24.03 | Все Back/draft recovery/empty/error/revoke состояния; критерий: все Back/empty/error/revoke ветки reachable, draft не создаёт повторную оплату. | Navigation test: все Back/empty/error/revoke ветки reachable, draft не создаёт повторную оплату. Фактическое исполнение NOT_RUN. | M |
| R1-24.05 | R1-24.04 | Полный parity проход C/D/admin без fake data и /miniapp обхода; критерий: C/D/admin получают реальные данные, UI не требует /miniapp второго шага. | End-to-end test: C/D/admin получают реальные данные, UI не требует /miniapp второго шага. Фактическое исполнение NOT_RUN. | L |

## R1-25 — VDS preflight, upgrade/backup/rollback и сверенные документы

**Для каждой строки:** приоритет P0; writer: operations/integrator; технический контракт: [FIRST_IMPLEMENTATION_BATCH.md](FIRST_IMPLEMENTATION_BATCH.md) (семейство BC18; точные операции определены там). UX/API/data: [USER_MINIAPP_UX_CONTRACT.md](USER_MINIAPP_UX_CONTRACT.md), [API_CONTRACTS.md](API_CONTRACTS.md), [DATA_MODEL.md](DATA_MODEL.md).

**Файловая область / lock:** `compose.yaml`, `compose.miniapp.yaml`, `compose.dev.yaml`, `Dockerfile`, `.env.example`, фактическая конфигурация Caddy; `docs/operations/DEPLOYMENT.md`. Новая топология уточняется после инвентаризации, не считается уже установленной. Общие файлы записываются только назначенным интегратором соответствующего seam.

**Документационные изменения каждой строки:** актуализировать соответствующий раздел [FIRST_IMPLEMENTATION_BATCH.md](FIRST_IMPLEMENTATION_BATCH.md), [USER_MINIAPP_UX_CONTRACT.md](USER_MINIAPP_UX_CONTRACT.md), [API_CONTRACTS.md](API_CONTRACTS.md), [DATA_MODEL.md](DATA_MODEL.md), добавить evidence для AC25 в [ACCEPTANCE.md](ACCEPTANCE.md) и согласованный CHANGE_MAP. **Применимые утверждённые продуктовые решения / остаточные gates каждой строки:** нет дополнительной R1-D группы; остаются разрешения и gates родителя.

| id | deps | Точный результат и критерий реализации | Тесты / проверка результата | Сложность |
|---|---|---|---|---|
| R1-25.01 | R1-02.05,R1-03.05,R1-12.05,R1-17.05,R1-24.05 | Preflight actual SHA/config/origins/secrets/resource inventory; критерий: missing env/secret/cert/DNS/schema gate останавливает запуск без secret в логах. | Preflight test: missing env/secret/cert/DNS/schema gate останавливает запуск без secret в логах. Фактическое исполнение NOT_RUN. | M |
| R1-25.02 | R1-25.01 | Quiesce backup DB+media+catalogue и изолированный restore drill; критерий: DB+media+catalogue hashes после isolated restore совпадают с backup. | Restore drill: DB+media+catalogue hashes после isolated restore совпадают с backup. Фактическое исполнение NOT_RUN. | M |
| R1-25.03 | R1-25.02 | Upgrade exact SHA с совместимыми миграциями и закрытыми портами; критерий: exact image SHA и additive schema; DB/internal ports не доступны снаружи. | Upgrade test: exact image SHA и additive schema; DB/internal ports не доступны снаружи. Фактическое исполнение NOT_RUN. | L |
| R1-25.04 | R1-25.03 | Разрешённый VDS smoke 1–2 последовательных пользователей и restart; критерий: 1–2 последовательных users, restart сохраняет ledger/media, RAM/swap/disk записаны. | Smoke test: 1–2 последовательных users, restart сохраняет ledger/media, RAM/swap/disk записаны. Фактическое исполнение NOT_RUN. | M |
| R1-25.05 | R1-25.04 | Совместимый rollback либо restore с hashes и обновлённым runbook; критерий: несовместимые writes требуют stop/restore; down -v отсутствует, runbook сверён. | Rollback test: несовместимые writes требуют stop/restore; down -v отсутствует, runbook сверён. Фактическое исполнение NOT_RUN. | L |

## R1-26 — Полная регрессия, ручная приёмка и общее решение о выпуске

**Для каждой строки:** приоритет P0; writer: final integrator + independent audit leads; технический контракт: [ACCEPTANCE.md](ACCEPTANCE.md) (семейство BC01–BC18; точные операции определены там). UX/API/data: [USER_MINIAPP_UX_CONTRACT.md](USER_MINIAPP_UX_CONTRACT.md), [API_CONTRACTS.md](API_CONTRACTS.md), [DATA_MODEL.md](DATA_MODEL.md).

**Файловая область / lock:** `tests/*`, `miniapp/tests/*`, `verification/*`, `docs/acceptance/TEST_MATRIX.md` и пакет R1. Исторический canonical register не перенумеровывать. Отдельный журнал R1 использует существующий audit lifecycle, не конкурирующий MASTER. Общие файлы записываются только назначенным интегратором соответствующего seam.

**Документационные изменения каждой строки:** актуализировать соответствующий раздел [ACCEPTANCE.md](ACCEPTANCE.md), [USER_MINIAPP_UX_CONTRACT.md](USER_MINIAPP_UX_CONTRACT.md), [API_CONTRACTS.md](API_CONTRACTS.md), [DATA_MODEL.md](DATA_MODEL.md), добавить evidence для AC26 в [ACCEPTANCE.md](ACCEPTANCE.md) и согласованный CHANGE_MAP. **Применимые утверждённые продуктовые решения / остаточные gates каждой строки:** нет дополнительной R1-D группы; остаются разрешения и gates родителя.

| id | deps | Точный результат и критерий реализации | Тесты / проверка результата | Сложность |
|---|---|---|---|---|
| R1-26.01 | R1-01.05,R1-02.05,R1-03.05,R1-04.05,R1-05.05,R1-06.05,R1-07.05,R1-08.05,R1-09.05,R1-10.05,R1-11.05,R1-12.05,R1-13.05,R1-14.05,R1-15.05,R1-16.05,R1-17.05,R1-18.05,R1-19.05,R1-20.05,R1-21.05,R1-22.05,R1-23.05,R1-24.05,R1-25.05 | Единый candidate HEAD/TREE и полная regression evidence matrix; критерий: все AC/AT имеют evidence одного HEAD/TREE, NOT_RUN/BLOCKED не PASS. | Candidate check: все AC/AT имеют evidence одного HEAD/TREE, NOT_RUN/BLOCKED не PASS. Фактическое исполнение NOT_RUN. | M |
| R1-26.02 | R1-26.01 | Ручная приёмка владельца A/B/C/D/E и native/VDS доказательства; критерий: A/B/C/D/E и native/VDS observations связаны с exact candidate. | Owner manual test: A/B/C/D/E и native/VDS observations связаны с exact candidate. Фактическое исполнение NOT_RUN. | M |
| R1-26.03 | R1-26.02 | Первый независимый глобальный аудит всего scope того же HEAD/TREE; критерий: отдельный автор самостоятельно проверил весь scope, финансовые и security гарантии. | Audit 1 check: отдельный автор самостоятельно проверил весь scope, финансовые и security гарантии. Фактическое исполнение NOT_RUN. | L |
| R1-26.04 | R1-26.03 | Второй независимый глобальный аудит всего scope того же HEAD/TREE; критерий: другой независимый автор проверил весь scope того же HEAD/TREE, не copied conclusions. | Audit 2 check: другой независимый автор проверил весь scope того же HEAD/TREE, не copied conclusions. Фактическое исполнение NOT_RUN. | M |
| R1-26.05 | R1-26.04 | Сводный gate CI/решений/дефектов и отдельное merge permission, затем main/deploy proof; критерий: два PASS+manual+CI+zero blockers; без отдельного owner merge approval merge запрещён. | Final gate check: два PASS+manual+CI+zero blockers; без отдельного owner merge approval merge запрещён. Фактическое исполнение NOT_RUN. | L |

## Волны, независимые пакеты и writer locks

Порядок определяется deps, а не номером задачи: R1-21 выполняется до R1-09. После документационного freeze и отдельного разрешения первый пакет остаётся ровно R1-02/03/04/05/07 по [FIRST_IMPLEMENTATION_BATCH](FIRST_IMPLEMENTATION_BATCH.md). R1-01.01–04 проверяют уже представленный документационный материал; их наличие не считается новой выполненной реализацией. R1-01.05 ожидает аудита/решения владельца. Текущие родительские статусы берутся только из TASKLIST.

| Волна | Независимые пакеты при готовых deps | Контрольная точка / промежуточная проверка |
|---|---|---|
| W0 | R1-01 | Полные контракты, 64 строки trace, 130 уникальных узлов, 9/9 продуктовых решений закреплены; технические параметры классифицированы; внешние gates открыты, отдельное разрешение |
| W1 | R1-02 и R1-03; отдельно разрешённая R1-06 | Auth native gate и authority DB invariant; библиотека не зависит от UI shell |
| W2 | R1-04, R1-05, R1-07, R1-12 | Первый пакет: native launch, revoke, admission, exact menus, две поверхности; provider security проверяется отдельно |
| W3 | R1-08, R1-13, R1-14, R1-20, R1-21, R1-22 — только после deps своего родителя | Unit/HTTP/DB upgrade из legacy, current authority, IDOR, bounded queries, safe preview; shell не закрывает отраслевые задачи |
| W4 | R1-09, R1-15, R1-18, R1-19, R1-23 — только после deps | Финансовые fingerprints, policy T0, queue restart, consent и event contracts; нельзя смешивать незавершённые writes |
| W5 | R1-10, R1-11, R1-16; затем R1-17 и R1-24 по DAG | Четыре типа в обоих клиентах, polls/segments/campaigns, ownership и restart; targeting прошлых опросов проверяется после R1-10 |
| W6 | R1-25; затем R1-26 | Изолированный restore → отдельно разрешённый VDS smoke → ручная приёмка → два независимых глобальных аудита |

Таблица волн обозначает доступный параллелизм, но не ослабляет deps таблиц. Перед запуском волны интегратор строит ready set из строк с принятыми зависимостями. Пакеты с пересекающимися файлами принимаются последовательно через одного writer.

| Lock / единственный writer | Общая область | Правило передачи |
|---|---|---|
| HTTP-интегратор | miniapp/backend/web.py, miniapp/openapi.json, static/origin routing | Domain writer передаёт DTO/handler patch; HTTP writer применяет одну ревизию, проверяет 401/403/409/503 и соответствие API |
| Telegram-интегратор | src/elevenbot/telegram.py, navigation.py, callback namespace | Согласованные operation contracts и parent/page transitions; никакой одновременной записи studio/campaign/support writers |
| Frontend-интегратор | miniapp/frontend/app.js, index.html, style.css, shared assets | Последовательная сборка экранов из domain patches, общий design kit и regression всех уже подключённых routes |
| Schema-интегратор | migrations/*, persistence DTO, import markers и constraints | Перед реализацией прочитать актуальный manifest и резервировать уникальные номера; сейчас миграции не создаются; один additive upgrade/compatibility план |
| Finance writer | pricing/task_wallet/topups/referral ledger seams | Проверка snapshot/lineage и idempotency до включения UI; синхронизация payment и reward events без второго кошелька |
| Foundation-интегратор | core.py, authority/admission/config, bootstrap | Общие guards и current-authority DTO согласуются до transport/UI patches; старые readers не обходят новый gate |
| Communications writer | broadcasts.py и campaign schemas | R1-09/10/11 используют общий сегментатор и очередь; poll-answer schema согласуется заранее, файл записывается последовательно |
| Docs-интегратор | contracts/docs/runbooks/личные планы | Контракт и CHANGE_MAP обновляются вместе с затронутой реализацией |
| Config/operations-интегратор | config.py, .env.example, compose*, runbooks | Secret-safe delta, реальные deployment gates, recreate при env change; никакого текущего remote write |

Файловый lock освобождается после reviewed patch и промежуточных проверок на точном candidate SHA; логическая независимость не разрешает конкурирующую запись. Интегратор фиксирует контракты и migration reservations до параллельной реализации. Указанные роли — будущие назначения, не дополнительные текущие задания.

## Интеграционные ворота и тестовый порядок

1. До кода — разрешение, актуальная delta с baseline, утверждённые решения применимого пакета, UX/API/data freeze, assignments и locks. В документационной фазе выполняется только проверка документов.
2. После каждой дочерней операции — её профильный unit/contract negative сценарий; после persistence изменения — upgrade legacy fixtures, constraints, replay, restart и совместимость rollback в disposable среде. Не выдавать наличие тестового файла за PASS.
3. После parent — соответствующий AC и дополнительные AT из [ACCEPTANCE](ACCEPTANCE.md), ownership A/B/C/D/E и failure states. Каждая финансовая ветка сравнивает ledger before/after; rejected operation не меняет деньги. Совместные HTTP/Telegram/frontend seams проходят регрессию уже принятых parent.
4. После волны — один интегрированный HEAD/TREE, OpenAPI/DTO/schema/UX consistency, применимый CI, проверка bounded ресурсов и сохранности legacy. Повторять тесты после значимого изменения затронутого seam, не переносить PASS с другого дерева.
5. До VDS — полная изолированная регрессия, backup/restore DB+media+catalogue и exact hashes. Native proof остаётся отдельным обязательным доказательством; fixtures его не заменяют. Недоступное устройство = BLOCKED с причиной.

## Будущий VDS порядок: сейчас не выполнять

Отдельное разрешение на smoke и owner-provided доступ/актуальный SHA обязательны. Сначала read-only inventory фактических container SHA, origins/DNS/cert/config и RAM/CPU/swap/disk; исходные 1 vCPU/~960 MiB/20 GB/2 GiB swap являются данными владельца, не измерением. Stop при missing secret/cert/DNS, неизвестной schema compatibility или недостатке ресурсов.

Далее maintenance/quiesce writers → backup БД, media, catalogue/runtime config с hashes → изолированный restore drill → preflight exact image SHA/env/schema → additive upgrade и совместимый recreate → health/HTTPS/закрытые DB и internal ports → 1–2 последовательных разрешённых пользователей → restart и проверка hashes/денег/истории → фиксация фактических замеров. Chromium на VDS не запускать, `down -v` не применять. При несовместимом rollback после новых writes — остановить запись и выполнить согласованный restore, а не удалять историю. Порядок и фактические команды уточняются в deployment runbook до выполнения.

## Итоговая ручная приёмка и два независимых аудита

Сначала единый release candidate HEAD/TREE и актуальный CI; затем владелец проходит AC01–26 и обязательные AT: A Global_admin, B обычный admin, C/D testers, E без допуска, real native launch, восемь studio-client проходов, деньги/рефералы, опросы/рассылки только allowlist, legal/support/notifications и отдельно разрешённый VDS restart/restore. Каждый CASE имеет PASS/FAIL/BLOCKED/NOT_RUN, expected/observed и безопасное evidence. Непройденное не исключается из знаменателя, 81/81 не подменяет R1.

Аудитор №1 и аудитор №2 независимо проверяют **весь** scope и финансовые/authority/egress/recovery гарантии одного exact HEAD/TREE, а не делят разделы. R1-26.03 и .04 разделены для записи заключений; .04 не должна копировать вывод .03. Независимость требует отдельного собственного исследования и evidence. Если исправление меняет TREE, оба заключения и CI повторно подтверждаются для новой общей ревизии; совпадение только branch name недостаточно.

Лишь после двух глобальных PASS, ручного принятия, применимых CI и отсутствия blockers запрашивается отдельное merge permission владельца. Текущий `MERGE_AUTHORIZED=NO`; этот roadmap не разрешает merge или rollout. После фактически разрешённого merge отдельно сверяются remote main SHA/TREE и deployment proof; до наблюдения этих фактов финальный R1 DONE не объявляется. Завершение документационного задания не запускает эту последовательность автоматически.

Связь всех 64 требований с конкретными дочерними результатами и критериями: [TRACEABILITY](TRACEABILITY.md). Общая иерархия документов: [CONTRACT_INDEX](CONTRACT_INDEX.md).

## Адресный аудит DAG — DOC-FINALIZATION-03

Состав сохранён: 26 родителей и 130 уникальных дочерних узлов. Исходные 186 рёбер дополнены пятью техническими зависимостями, всего 191 ребро. Родительские зависимости TASKLIST не заменены; дополнительные ворота относятся к приёмке дочернего результата.

| Дочерний результат | Дополнительное обязательное основание | Причина |
|---|---|---|
| `R1-17.05` | R1-16.05 | Parity Mini App проверяется против завершённого Telegram-прохода четырёх студий |
| `R1-23.05` | R1-16.05, R1-17.05 | Проверка уведомлений четырёх типов требует подтверждённых generation events обоих клиентов |
| `R1-24.01` | R1-06.05 | Полный пользовательский кабинет использует принятую библиотечную проекцию и provenance |
| `R1-22.05` | R1-21.05 | Support create и отказ по устаревшему consent проверяются против единой опубликованной legal authority |

Замкнутый граф содержит все 191 разрешаемое ребро, циклов нет. Это проверка документального плана; принятие технических ворот, native launch и runtime-сценариев остаётся NOT_RUN. Первые .01 всех родителей сохраняют .05 каждой зависимости TASKLIST. Рёбра внутри родителя и перечисленные межпакетные ворота обязательны независимо от таблицы волн.

## DOC-OWNER-CLOSURE-04: границы входных ворот

Продуктовое утверждение 9/9 и согласование технических параметров не предоставляют фактический Global_admin ID, приватный roster, коммерческие FX/условия провайдеров, test group/topic IDs, API-ключи и секреты, доказательство размещения/восстановления ключей или фактическое состояние VDS/DNS/HTTPS. Эти входы требуются по зависимым задачам до соответствующего bootstrap, финансового расчёта, test-send, provider probe или deploy; безопасный канал и критерии закрытия определяются отдельным реестром внешних условий. На документационной стадии значения не выдумываются и секреты в GitHub не требуются.

Утверждение двух доменов не доказывает безопасный one-click native launch: R1-02/LX01–LX12 остаются PREPARED_NOT_RUN/NOT_RUN. IMPLEMENTATION_AUTHORIZED=NO; MERGE_AUTHORIZED=NO; VDS_MODIFICATION_AUTHORIZED=NO; LAUNCH_EXPERIMENT_AUTHORIZED=NO. READY_FOR_DOCUMENTATION_FREEZE_AUDIT — готовность к независимому аудиту документации после интеграционных проверок; freeze объявляет главный аудитор отдельно. FIRST_IMPLEMENTATION_BATCH и инженерные статусы автоматически не запускаются и не закрываются.

Основание утверждения: [исходное распоряжение владельца от 02.12.2026](sources/DOC_OWNER_CLOSURE_04.md). Документальная готовность READY_FOR_DOCUMENTATION_FREEZE_AUDIT; freeze не объявлен, Roadmap не принят до независимого аудита главного аудитора.

Остаточные внешние условия, ответственные, блокируемые задачи, этапы и безопасная передача: [реестр S4](CHANGE_MAP.md#doc-owner-closure-04--s4--реестр-остаточных-внешних-условий).
