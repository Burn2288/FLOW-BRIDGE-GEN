# FLOW-BRIDGE-GEN — R1-13

TASK_ID: ANTIGRAVITY_ACTIVATION_AND_R1_13 (`R1-13-FUNCTIONAL-IMPLEMENTATION`)

TARGET_LEVEL: FUNCTIONAL_TEST

STATUS: AUTHORIZED_IN_PROGRESS

PREVIOUS_AUDIT: PASS_FOR_R1_12_IMPLEMENTED_SCOPE

EXECUTOR: ANTIGRAVITY CHIEF ENGINEER (ORCHESTRATOR)

SWARM_MODE: ENABLED (ANTIGRAVITY SWARM V2.0)

MAX_LEVEL1_WORKERS: 5 (`s1`–`s5`)

SUBAGENTS: FORBIDDEN (LEVEL-2 RECURSION FORBIDDEN)

DEEPSEEK: IDLE

## 1. Цель и разрешение владельца

Распоряжением `ANTIGRAVITY_ACTIVATION_AND_R1_13` владелец:

1. Активировал операционный контракт [ANTIGRAVITY_SWARM_CONTRACT.md](../../engineering/ANTIGRAVITY_SWARM_CONTRACT.md) (РОЙ V2.0) с переиспользованием существующих слотов, запретом рекурсии уровня 2 и сохранением `DeepSeek IDLE`.
2. Разрешил реализацию всех пяти дочерних задач `R1-13.01`–`R1-13.05` («Подключённые агрегаторы и их read-only балансы») на уровне `FUNCTIONAL_TEST` поверх реализованного `R1-12` без переписывания `R1-12`, без второго реестра провайдеров и без новых маршрутов OpenAPI.
3. Поручил оформить политику ротации Test VDS и фактический снимок диска в [TEST_VDS_RELEASE_ROTATION.md](../../engineering/TEST_VDS_RELEASE_ROTATION.md) в статусе `PROPOSED_PENDING_OWNER_APPROVAL` без самостоятельного обхода дискового guard.

## 2. Контракт FUNCTIONAL_TEST

Обязательно исполнять [FUNCTIONAL_LEVEL_BEHAVIOR_CONTRACT.md](../../engineering/FUNCTIONAL_LEVEL_BEHAVIOR_CONTRACT.md):

- Сначала рабочий продукт (`FUNCTIONAL_TEST`), затем только по отдельному разрешению `STANDARD`, затем `HIGH_PRODUCTION`.
- Сохранять критические гарантии авторизации, изоляции, целостности данных и защиты секретов.
- Не создавать универсальные фреймворки, вторую очередь, второй реестр провайдеров или новые маршруты сверх контракта.
- `R1-12` first-auditor `PASS_FOR_R1_12_IMPLEMENTED_SCOPE` сохранён; второй независимый аудит и merge в `main` выполняются отдельно (`achieved_level=null`).

## 3. Контрольная точка

- `REPOSITORY`: `https://github.com/Burn2288/FLOW-BRIDGE-GEN`
- `PR119`: `https://github.com/Burn2288/FLOW-BRIDGE-GEN/pull/119`
- `BASE_HEAD`: `a03ea6f76401f64d7b7b03828350e0eba3155d00`
- `BASE_TREE`: `47170223f2a5554888f760b4c4f0405e7218effa`
- `RUNTIME_HEAD`: `0fb59346cb2e997fdcd3f9bc25faac5995f3d3be`
- `RUNTIME_TREE`: `32869f84f481a8cb1590b83bc896b3d2d0f6ca67`
- `FROZEN_HEAD`: `71098478c252841f37e304ebec866be21c4eb4df`

Связанные источники:

- [ROADMAP.md](../../planning/ftl1-manual-acceptance-r1/ROADMAP.md) (`R1-13`, BC05 / AC13 / R1-D09)
- [R1-12 REPORT.md](../r1-12/REPORT.md)
- [R1-13 CONTRACT_DELTA.md](CONTRACT_DELTA.md)

Формальные frozen-зависимости `R1-07.05` и `R1-12.05`, а также ранее открытые функциональные блокеры сохраняются и учитываются отдельно (автоматически не закрываются).

## 4. Пять критериев R1-13 (`FUNCTIONAL_TEST`)

- **`R1-13.01` — Список и карточка provider binding со статусами и реальными timestamps**: два подключения с одинаковым `display_name` имеют различимые `binding_id` и реальные timestamps (`created_at`, `updated_at`, `observed_at`) в списке и карточке.
- **`R1-13.02` — Read-only баланс с единицами измерения и честными состояниями**: четыре различимых состояния `known` (включая честный `'0.00'` с `unit`), `stale`, `unsupported` и `unavailable` (с сохранением `last_known`), без преобразования `unsupported`/`unavailable`/`null` в числовой `0`.
- **`R1-13.03` — Обновление каталога с устойчивыми `stable_model_id` и `catalog_revision`**: успешное обновление каталога увеличивает `catalog_revision`, сохраняет неизменный `stable_model_id` при смене `display_name`, исчезновении (`present_in_latest=false`) и повторном появлении, различает `stable_model_id` между разными провайдерами с одинаковым `external_model_id`, не удаляет историю и не автоодобряет модели/цены (`auto_approved=false`).
- **`R1-13.04` — `disable` и явное подтверждённое `archive` без потери исторических ссылок и работ**: отключённый или архивированный провайдер не принимает новые задания (`configured_binding`), при этом `historical_binding`, версии, наблюдения и ранее созданные пользовательские работы (`image_works` / `/api/v1/works`) остаются доступными для чтения.
- **`R1-13.05` — Административные состояния ошибок, маскированные секреты и сохранение read-model после рестарта**: безопасная обработка ошибок (`409`/`503`/`403`) без поломки карточки, маскированный статус секрета без возврата значения в JSON/UI/ошибках и восстановление состояния реестра/наблюдений из PostgreSQL после перезапуска приложения.

## 5. Организация РОЙ V2.0 и запреты

- Работа ведётся в рамках [ANTIGRAVITY_SWARM_CONTRACT.md](../../engineering/ANTIGRAVITY_SWARM_CONTRACT.md): 1 координатор и только необходимые одноуровневые исполнители (`s1` — backend/миграция `077`/ACL/Python тесты, `s2` — нормативная и контрактная документация, `s4` — frontend UX и Playwright тесты).
- Рекурсивные субагенты, дочерние помощники, `swarm add` исполнителями, авто-`monitor`/`verifier` и `DeepSeek` запрещены.
- Запрещено читать/редактировать/индексировать/удалять/выполнять owner untracked `scripts/test-vds/native-copied-proof-check.ps1`.
- Запрещены: `main`, frozen PR118, merge, `R1-14`, `STANDARD`, `HIGH_PRODUCTION`, реальные платежи, платные генерации и массовые отправки.

## 6. Test VDS и итоговая поставка

- Все операции с диском, бэкапами, сборкой и ротацией на выделенном Test VDS подчиняются [TEST_VDS_RELEASE_ROTATION.md](../../engineering/TEST_VDS_RELEASE_ROTATION.md); обязательный порог `>= 4 GiB` + backup/build budget не обходится; standing rotation policy остаётся в статусе `PROPOSED_PENDING_OWNER_APPROVAL` до отдельного решения владельца.
- Итоговая поставка публикуется Главным инженером через существующий Draft PR #119 с обновлением `EXECUTION_REGISTER.json` и `docs/implementation/r1-13/REPORT.md`.
- Целевой статус: `READY_FOR_R1_13_FUNCTIONAL_TEST_AUDIT` (при незакрытых ограничениях — `PARTIAL_WITH_EXPLICIT_BLOCKERS`), после чего обязательная остановка до решения Главного аудитора.
