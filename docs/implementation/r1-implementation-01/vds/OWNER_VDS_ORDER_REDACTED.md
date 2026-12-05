# Owner VDS qualification directive — redacted source

Original attachment SHA-256: `b8dda7c22e48bda32b96d9a2300aa549ce3d0778d95d762cf653c4dca2990683`. Only the personal Windows account path was replaced with a generic USERPROFILE path; commands in this source record are not executable recipes. Use SSH_LOCAL_HANDOFF.md. The owner subsequently confirmed the same host fingerprint through the trusted hosting console and authorized Windows-local execution with the existing local key. No key contents were supplied or transferred.

# ENGINEER PROMPT
# FLOW-BRIDGE-GEN
# R1-IMPLEMENTATION-01-VDS-QUALIFICATION

## 1. Решение главного аудитора

Коррекция R1-IMPLEMENTATION-01-CORRECTION-R1 рассмотрена.

AUDIT_VERDICT = PASS_FOR_CORRECTION_SCOPE

I01-D09 = ACCEPTED

API139 = ACCEPTED

R1-03_ISOLATED_CRITERIA = 5/5

R1-04_ISOLATED_CRITERIA = 5/5

CURRENT_BATCH_CODE_CRITERIA = 22/25

CURRENT_BATCH_STRICT_ISOLATED_CRITERIA = 10/25

Полная приёмка первого пакета не объявляется.

Native launch и фактическое развёртывание ещё не подтверждены.

Повторное выполнение принятой коррекции не требуется.

Назначается этап R1-IMPLEMENTATION-01-VDS-QUALIFICATION.

## 2. Новое распоряжение владельца

Владелец организовал выделенный временный тестовый VDS, который не будет использоваться в качестве production-сервера.

Владелец разрешил главному исполнителю самостоятельно управлять этой песочницей, развёртывать и обновлять сборки, изменять конфигурацию, перезапускать сервисы, проводить испытания, исправлять обнаруженные ошибки и при необходимости пересобирать тестовое окружение.

SSH-ключ создан владельцем на локальном компьютере.

Подключение по ключу из Windows PowerShell успешно выполнено.

Созданы DNS-записи пользовательского и административного приложений.

Дополнительные разрешения на каждую обычную операцию внутри указанной песочницы не требуются.

Это распоряжение относится исключительно к указанному VDS и проекту FLOW-BRIDGE-GEN.

## 3. Полномочия

ACTIVE_COMPLETION_LEVEL = FUNCTIONAL_TEST

IMPLEMENTATION_AUTHORIZED = YES

TEST_VDS_ADMINISTRATION_AUTHORIZED = YES

TEST_VDS_DEPLOYMENT_AUTHORIZED = YES

TEST_VDS_CONFIGURATION_AUTHORIZED = YES

TEST_VDS_MIGRATION_AUTHORIZED = YES

TEST_VDS_SMOKE_AUTHORIZED = YES

TEST_VDS_REDEPLOY_AUTHORIZED = YES

NATIVE_EXPERIMENT_PREPARATION_AUTHORIZED = YES

NATIVE_LAUNCH_EXPERIMENT_AUTHORIZED = NO_PENDING_EXPLICIT_SCOPE

MERGE_AUTHORIZED = NO

REAL_PAYMENTS_AUTHORIZED = NO

PAID_GENERATION_AUTHORIZED = NO

MASS_BROADCAST_AUTHORIZED = NO

STANDARD_AUTHORIZED = NO

HIGH_PRODUCTION_AUTHORIZED = NO

Не затрагивать другие серверы, проекты, домены и платёжные интеграции.

Не использовать production credentials.

Не публиковать секреты, приватные SSH-ключи и необработанные Telegram proofs.

## 4. Параметры VDS и SSH

HOST = 103.65.231.24

PORT = 22

USER = root

HOSTNAME = vps45293

OS = Ubuntu 24.04.5 LTS

SSH_AUTH = ED25519

LOCAL_SSH_KEY_PATH = $env:USERPROFILE\.ssh\flowbridge_test

Публичный ключ уже установлен владельцем на сервере.

Владелец успешно вошёл через SSH без запроса пароля.

Приватный ключ находится на локальном Windows-компьютере, где установлен Codex.

Не читать и не выводить содержимое приватного ключа.

Не копировать приватный ключ на VDS.

Не переносить ключ в GitHub, CI artifacts, облачные агентские окружения или отчёты.

Первое подключение выполнить непосредственно из доступного локального terminal окружения Codex:

ssh -i "$env:USERPROFILE\.ssh\flowbridge_test" -o BatchMode=yes -o IdentitiesOnly=yes -o ConnectTimeout=15 root@103.65.231.24 "whoami; hostname"

Проверить фактическую доступность файла ключа и SSH-клиента.

Если sandbox блокирует сеть или чтение локального ключа, использовать штатный механизм запроса необходимых разрешений Codex.

Не обходить ограничения безопасности приложения.

Если агент выполняется в облаке, а ключ находится в Windows, не запрашивать его копирование в облачную среду. Передать SSH-операции локальному координатору.

Владелец наблюдал ED25519 fingerprint сервера:

SHA256:ahdszJScAbC+8UxZ859mdDXnT+0MWmFov8moUKRsC+0

Он был принят Windows SSH при первом подключении, но отдельно через доверенную консоль хостинга ещё не подтверждался.

Перед первым изменением сервера сверить этот fingerprint через независимый доверенный канал. Если для этого потребуется участие владельца, сформировать один конкретный запрос.

Не отключать StrictHostKeyChecking.

Не принимать изменившийся fingerprint автоматически.

## 5. GitHub baseline

Repository:
https://github.com/Burn2288/FLOW-BRIDGE-GEN

Engineering Draft PR:
https://github.com/Burn2288/FLOW-BRIDGE-GEN/pull/119

Engineering branch:
dev/r1-implementation-01

CANDIDATE_HEAD:
c04968956aa3e42665e9ed957be6b53bc53b91ba

CANDIDATE_TREE:
71fefacd9bd0f4c47ef1194c0465c69239ee868a

PRODUCT_MAIN:
2f57ef221f765a61ee13f725582d05451b282b1a

FROZEN_DOCUMENTATION_HEAD:
71098478c252841f37e304ebec866be21c4eb4df

FROZEN_DOCUMENTATION_TREE:
feff76b8e7c669d04efc58c74d519af505c9b208

Documentation Draft PR:
https://github.com/Burn2288/FLOW-BRIDGE-GEN/pull/118

Correction report:
https://github.com/Burn2288/FLOW-BRIDGE-GEN/blob/c04968956aa3e42665e9ed957be6b53bc53b91ba/docs/implementation/r1-implementation-01/corrections/CORRECTION_R1_REPORT.md

API139 contract:
https://github.com/Burn2288/FLOW-BRIDGE-GEN/blob/c04968956aa3e42665e9ed957be6b53bc53b91ba/docs/implementation/r1-implementation-01/corrections/API139_V1.md

Native request:
https://github.com/Burn2288/FLOW-BRIDGE-GEN/blob/c04968956aa3e42665e9ed957be6b53bc53b91ba/docs/implementation/r1-implementation-01/NATIVE_LAUNCH_REQUEST.md

Frozen contract index:
https://github.com/Burn2288/FLOW-BRIDGE-GEN/blob/71098478c252841f37e304ebec866be21c4eb4df/docs/planning/ftl1-manual-acceptance-r1/CONTRACT_INDEX.md

Frozen Roadmap:
https://github.com/Burn2288/FLOW-BRIDGE-GEN/blob/71098478c252841f37e304ebec866be21c4eb4df/docs/planning/ftl1-manual-acceptance-r1/ROADMAP.md

Frozen native experiment:
https://github.com/Burn2288/FLOW-BRIDGE-GEN/blob/71098478c252841f37e304ebec866be21c4eb4df/docs/planning/ftl1-manual-acceptance-r1/LAUNCH_EXPERIMENT.md

Перед исполнением повторно сверить актуальные refs.

Не изменять frozen PR118.

Не изменять main.

Все инженерные изменения публиковать через существующий Draft PR119.

## 6. Организация работ

Сохранить пять тематических направлений и единого координатора.

S1 — SSH, VDS, Docker, deployment tooling.

S2 — PostgreSQL, authority/admission, migration и финансовая сохранность.

S3 — Telegram, native readiness и bot integration.

S4 — Mini App, Caddy, HTTPS, практические браузерные проверки.

S5 — интеграция, регрессии, сбор доказательств и execution register.

Один ответственный writer для каждого общего файла.

Операции на общем VDS сериализует один координатор.

Не выполнять параллельные deploy, restore, schema migrations или изменение одного Caddyfile несколькими потоками.

Главный исполнитель собирает единый итоговый отчёт.

## 7. S1 — Инвентаризация тестового VDS

После успешной проверки SSH и fingerprint выполнить read-only inventory.

Проверить:

- OS/kernel.
- CPU/RAM/SWAP/SSD.
- Docker/Compose.
- Caddy и действующую конфигурацию.
- Running containers.
- Compose projects.
- Project path.
- Фактический Git SHA/TREE.
- Состояние PostgreSQL.
- Миграционный manifest.
- Runtime principals.
- Существующие deployment scripts.
- Network bindings.
- Публичные порты.
- Фактический bot binding.
- Наличие резервных копий.

Ранее сообщались:

PROJECT_PATH = /root/apps/FLOW-BRIDGE-GEN

COMPOSE_PROJECT = flowbridge-vds-test

Эти значения необходимо подтвердить, а не считать гарантированными.

Сервер имеет ограниченные ресурсы: около1GB RAM, SSD около20GB и swap.

Не запускать одновременно тяжёлые browser suites, сборку и несколько копий всей системы на VDS.

Браузерные инструменты по возможности использовать на локальном компьютере.

Не выводить env dumps, ключи, пароли, raw initData или персональные идентификаторы.

## 8. S1 — Постоянные инструменты развёртывания

Изучить существующие deploy scripts.

Переиспользовать их, если они соответствуют задаче.

При необходимости создать минимальный инженерный набор для:

- Preflight.
- Deploy exact SHA.
- Update/recreate.
- Healthcheck.
- Backup.
- Restore.
- Rollback.
- Safe log collection.
- Evidence collection.

Не создавать дублирующий инфраструктурный фреймворк.

Скрипты должны работать повторно и явно указывать target environment.

Не использовать текущий branch HEAD как нефиксированную цель deployment.

Каждое развёртывание имеет exact SHA/TREE и проверяемую связь с GitHub.

Для загрузки приватного репозитория использовать уже авторизованный локальный checkout и безопасную передачу проверенного артефакта либо отдельный read-only GitHub deploy access.

Не переносить пользовательские GitHub credentials на VDS.

Временные deployment credentials не публиковать.

Зафиксировать воспроизводимый способ повторного подключения Codex без root-пароля.

## 9. S2 — Подготовка и миграция PostgreSQL

Перед изменением существующей базы определить, что она принадлежит только выделенной тестовой песочнице FLOW-BRIDGE-GEN.

Выполнить резервное копирование БД, необходимых media и конфигурации.

Проверить возможность восстановления.

Не удалять исторические данные без необходимости.

Владелец разрешил пересборку тестовой среды, но она не должна подменять доказательство корректного upgrade.

Проверить additive migrations:

065_r1_admin_authority.sql

066_r1_pilot_admission.sql

067_r1_authority_member_receipts.sql

Установить актуальный migration manifest.

Остановить несовместимых старых writers перед cutover.

Не допустить одновременной работы старого и нового authority.

Применить owner-only runtime ACL к фактическому PostgreSQL runtime principal.

Проверить:

- Protected Global_admin invariant.
- Equal ADMIN capabilities.
- One-time bootstrap/import.
- Отсутствие legacy-role promotion.
- Отсутствие env resurrection.
- Pending revoke.
- API06/API139 compatibility.
- Original Member/Membership receipts.
- Immediate revoke.
- Сохранность wallets/jobs/media.
- Наличие pre-067 receipts.

Старые pre-067 receipts не удалять и не заполнять выдуманным историческим снимком.

Если такие записи есть, проверить безопасный 503/reconciliation path.

Rollback выполнять только к совместимой ревизии без разрушения ledger/audit/receipt history.

При необходимости фактического Global_admin ID и подтверждённого roster сформировать владельцу минимальный запрос.

Не назначать владельца по предположению.

Не считать старые роли автоматически утверждёнными.

## 10. S4 — DNS, Caddy и HTTPS

Владелец создал в Cloudflare DNS-зоне jcmir.ru:

A flowgen → 103.65.231.24

A admin.flowgen → 103.65.231.24

Обе записи DNS only.

DNS-записи других проектов не изменять.

Проверить фактическое разрешение обоих адресов:

https://flowgen.jcmir.ru/

https://admin.flowgen.jcmir.ru/

Настроить Caddy для обоих origins.

Выпустить корректные публично доверенные HTTPS-сертификаты.

Проверить порты80/443 и доступность ACME challenge.

Сохранить общий backend и PostgreSQL.

Не создавать отдельную БД административного приложения.

Соблюдать exact Host/Origin guards.

Не открывать PostgreSQL или внутренние backend-порты в Интернет.

Не использовать wildcard origins или отключение TLS validation ради прохождения тестов.

При отсутствии необходимой DNS-записи либо внешней настройки запросить владельца конкретное действие.

Не менять Cloudflare-зону других сервисов.

## 11. Развёртывание инженерного кандидата

Развернуть согласованную ревизию:

c04968956aa3e42665e9ed957be6b53bc53b91ba

TREE:

71fefacd9bd0f4c47ef1194c0465c69239ee868a

Проверить фактическую deployed identity.

Поднять необходимые:

- PostgreSQL.
- Backend.
- Worker.
- Telegram gateway.
- User Mini App.
- Admin Mini App.
- Caddy.

Проверить health и startup logs.

При изменении environment пересоздавать необходимые containers, а не полагаться на простой restart.

Не включать реальные платёжные и generation operations без отдельного разрешения.

Если обнаружена ошибка deployment, самостоятельно устранить её в пределах текущего scope.

Все необходимые изменения кода, конфигурации и runbooks публиковать через PR119.

Не оставлять неизвестные ручные исправления только на VDS.

Если исправление меняет HEAD/TREE, провести применимые регрессии и развернуть новую точную ревизию.

## 12. S4 — Практическое тестирование Mini App

Использовать реальные HTTPS-адреса развёрнутого кандидата.

Проверить:

- User origin.
- Admin origin.
- Ordinary browser without Telegram proof.
- Session scope isolation.
- Действия при expired/revoked session.
- Действия при authority outage.
- Loading/empty/error/disabled.
- Навигацию.
- Mobile/Desktop responsiveness.
- Design system.
- Safe areas.
- Реальные ответы backend.

При наличии согласованных test identities дополнительно проверить:

- Добавление администратора.
- Pending administrator.
- Отзыв через API139.
- Отзыв зарегистрированного через API06.
- Защиту Global_admin.
- Добавление и исключение тестировщика.
- Current DB authority.
- Отсутствие необходимости изменения env.
- Сохранность данных.

Не использовать обход авторизации на публичном VDS для получения красивых скриншотов.

Синтетические проверки проводить отдельно с явно обозначенным isolated harness.

Браузерная проверка не заменяет native Telegram.

Сравнить интерфейсы с утверждённым референсом.

Фиксировать скриншоты на реальной ширине320/360/390/430 и Desktop.

При обнаружении несоответствий исправлять и повторять практическую проверку.

## 13. S3 — Telegram и native readiness

Проверить фактические bot configuration, существующие assets, текущую reply-клавиатуру и доступность двух HTTPS origins.

Сохранить каноническую матрицу акторов:

A — Global_admin.

B — обычный ADMIN.

C/D — два разных тестировщика.

E — недопущенный пользователь.

Не выдумывать фактические Telegram IDs.

Подготовить конкретные входы для LX01–LX12.

Проверить доступность Android/Desktop Telegram, iOS при наличии.

Установить, какие реальные клиентские действия Codex способен выполнить самостоятельно.

Не подменять native proof браузерным mock.

Не использовать неподписанный Telegram ID, initDataUnsafe или постоянный bearer URL.

Фактический native experiment остаётся отдельной операцией до фиксации согласованного scope:

- Exact candidate.
- Test bot.
- Test accounts.
- Client versions.
- Допустимые recipient actions.
- Разрешённые контрольные изменения прав и допуска.

Если необходимы действия владельца в BotFather или реальном Telegram, подготовить короткую пошаговую инструкцию.

Не останавливать остальные независимые VDS-проверки из-за отсутствия native inputs.

Если доказан платформенный blocker, представить воспроизводимые доказательства и допустимые варианты решения.

Не изменять продуктовое требование однокликового входа самостоятельно.

## 14. Автономный цикл исправлений

Исполнитель самостоятельно выполняет:

1. Развёртывание.
2. Практическую проверку.
3. Анализ ошибки.
4. Исправление.
5. Локальные regression tests.
6. GitHub publication.
7. Повторное развёртывание.
8. Повторную практическую проверку.

Повторять цикл для найденных исправимых дефектов текущего scope.

Не возвращаться к владельцу с каждой обычной инженерной ошибкой.

Запрашивать владельца только при необходимости:

- Внешних доступов.
- Приватных назначений.
- Действий в Cloudflare/BotFather.
- Действий в реальных Telegram-клиентах.
- Изменения утверждённого продуктового требования.
- Операций за пределами предоставленных полномочий.

Не расширять scope на R1-06/R1-08 и последующие пакеты.

Не обещать автоматическое прохождение будущих проверок.

## 15. S5 — Независимость доказательств

Сохранить инженерные evidence в GitHub.

Предоставить:

- Exact deployed SHA/TREE.
- Redacted server inventory.
- Migration results.
- Container health.
- DNS/TLS observations.
- Runtime ACL proof.
- HTTP test results.
- Реальные скриншоты.
- Financial preservation checks.
- Backup/restore observations.
- Перечень обнаруженных дефектов.
- Исправления и соответствующие повторные тесты.

Не публиковать секреты, приватные ключи, bearer, raw initData, действующие payment credentials и приватные roster.

Все проверки маркировать:

LOCAL_FIXTURE
LOCAL_HTTP_PG
VDS_REAL_HTTP
VDS_RUNTIME
NATIVE_TELEGRAM
NOT_RUN
BLOCKED

Нельзя подменять один вид доказательства другим.

## 16. Учёт прогресса

Сохранить знаменатель первого пакета25 подзадач.

Начальная контрольная точка:

CODE_CRITERIA = 22/25

STRICT_ISOLATED_CRITERIA = 10/25

Отдельно вести:

- Прогресс S1–S5.
- Готовность VDS.
- Готовность deployment tooling.
- Результаты практических проверок.
- Native readiness.
- LX01–LX12 execution status.
- Строгие критерии R1-02/03/04/05/07.
- Оставшиеся внешние условия.

Не повышать процент приёмки без доказательства.

Не считать 100% выполнения текущего задания автоматически равным100% первого инженерного пакета.

## 17. Итоговый отчёт

Предоставить один объединённый отчёт через Draft PR119.

В отчёте:

- Статус SSH-доступа непосредственно из Codex.
- Готовность VDS.
- Проверенные параметры среды.
- Результат миграций.
- Реальный deployed HEAD/TREE.
- Работоспособность обоих HTTPS origins.
- Результаты практического тестирования.
- Ссылки на скриншоты.
- Перечень исправленных дефектов.
- Прогресс каждого направления.
- Состояния всех25 подзадач.
- Оставшиеся необходимые действия владельца.
- Точные ссылки на GitHub evidence.
- Результаты применимых CI.
- Подтверждение сохранности frozen PR118 и исторических81/81.

Если полигон полностью настроен и доступные проверки завершены:

READY_FOR_VDS_QUALIFICATION_AUDIT

Если остаются внешние native prerequisites:

VDS_READY_WITH_NATIVE_GATE

Если Codex не может получить необходимый SSH-доступ или другой обязательный вход:

PARTIAL_WITH_EXPLICIT_BLOCKER

Не объявлять весь первый инженерный пакет завершённым без обязательных native evidence.

Не выполнять merge.

Не начинать следующий инженерный пакет.

После завершения доступного объёма передать единый результат главному аудитору.

Начать работу.