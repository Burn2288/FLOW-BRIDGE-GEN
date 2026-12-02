# FTL1-MANUAL-ACCEPTANCE-R1 — карта последующих изменений

**Статус:** проект реализации после review плана; текущий PR меняет только документацию. База кода — `2f57ef221f765a61ee13f725582d05451b282b1a`. Перечень ниже не утверждает наличие новых endpoints, таблиц, env-параметров или работающего VDS. Реальные тесты и deployment в этой фазе не выполняются. Исторический canonical register81/81 и sealed-аудиты не изменять.

Навигация: [SPEC](SPEC.md), [GAP_MATRIX](GAP_MATRIX.md), [TASKLIST](TASKLIST.md), [DECISIONS](DECISIONS.md), [ACCEPTANCE](ACCEPTANCE.md).

## Источники истины и границы

- Исходные требования: `docs/reference/METHOD_CORE_RU.md` и новая директива владельца02.12.2026 с оригинальным ТЗ. Этот пакет — план корректировки, не второй canonical список MASTER и не переписанная история приёмки. Новые задачи имеют namespace R1.
- Авторизация: текущие `miniapp/backend/web.py`, `src/elevenbot/admin_authority.py`, `admin_access.py`, `admission.py`, `admission_store.py`; будущий Global_admin/bootstrap и единая роль должны пройти одну DB authority в HTTP и Telegram, сохранив раздельность admin role и pilot admission.
- Деньги: действующие wallet/task-wallet/quote/ledger и общая PostgreSQL. Не создавать второй кошелёк/пользователя/каталог для новой панели. Offline checker81 не доказывает runtime или внешние факты.
- Каталог/провайдер: существующие manifest/lifecycle/model-policy/capabilities и adapter registry. Новые API templates расширяют их через утверждённые версии; несовместимый провайдер не становится совместимым от одной заполненной формы.
- Правила D-02/D-03/D-04/D-07 и C-011 сохраняются в истории; переход и параметры — [DECISIONS](DECISIONS.md). Новая ссылка «superseded by R1-Dxx» добавляется при принятии решения, а не до него.
- В документационной фазе приложенный визуальный референс — оригинальный материал владельца. Он не является UI-asset для runtime; демонстрационные цифры/username/опечатки не переносятся в продукт.

## Подтверждённая поверхность HTTP на базе

Регистрация маршрутов в `miniapp/backend/web.py` (строки538–565 на указанном SHA) показывает существующие, а не предлагаемые endpoints:

| Текущий контракт | Источник/необходимая корректировка |
|---|---|
| `POST /api/v1/session`, `DELETE /api/v1/session` | Signed Telegram identity и текущие сессии; R1-02 добавляет доказанную launch-схему и admin-origin/session isolation. Не принимать user ID URL или initDataUnsafe за login. |
| `GET /api/v1/catalogue`, `/wallet`, `/profile`, `GET/PUT /api/v1/settings` | Общие источники user data; расширить UI/политику допуска и типизированные настройки без второго состояния. |
| `GET /api/v1/admin/capabilities` | Текущие роли/права; проект перехода R1-03 к равным рабочим правам и защите Global_admin. |
| `GET /api/v1/admin/model-visibility`, `POST .../{preview\|confirm}` | Использовать существующие version/audit/CAS patterns для R1-14; не выдавать slice видимости за управление всеми capability. |
| `GET /api/v1/admin/flux-tariff`, `POST .../{preview\|confirm}` | Узкий D-02 disposable FLUX; широкие model/markup/currency операции ещё не разрешены этим endpoint. R1-15 требует нового согласованного контракта. |
| `GET /api/v1/admin/operations`, `/admin/objects/{section}` | Текущие read DTO/агрегаты; R1-08/13 расширяют definitions, фильтры, freshness/balance semantics. |
| `GET/POST /api/v1/support`, `GET /api/v1/admin/support`, `POST /api/v1/admin/support/reply` | Сохранить owner isolation и operator workflow; добавить общий cooldown/report-ban и настройки только после R1-22. |
| `GET /api/v1/referral`, `/referral/finances` | Существующая attribution и spend-reward history; версия top-up policy и новая projection R1-18. |
| `GET /api/v1/works`, `/works/{kind}/{id}`, `/works/{kind}/{id}/timeline` | Shared library ownership/result; R1-06 расширяет exact-price/funding, pagination/card/repeat по контракту. |

HTTP quote/job команды дополнительно подключаются из `miniapp/backend/image_commands.py`; их текущую image-границу не объявлять готовым динамическим API всех четырёх студий. При R1-16/17 отдельно документировать matrix операций и подтверждённые общие transport-neutral services.

## Компоненты, данные и документация по задачам

Все перечисленные ниже новые записи/сущности — **предложения миграций**, имена таблиц и endpoint paths фиксируются отдельным contract diff до реализации. Использовать текущие entities/ID и существующий migration runner. Номера миграций сейчас не резервируются; перед code-wave снять фактический manifest (есть исторически повторяющиеся цифровые префиксы), назначить одному schema-writer уникальные новые имена и проверить upgrade из текущей main.

| R1 | Реальные файловые seams для будущей работы | Предлагаемые данные / поведение | Документы и контрактный результат |
|---|---|---|---|
| 01 | `docs/reference/METHOD_CORE_RU.md`, `docs/planning/`, `docs/audit/` | Baseline, requirements mapping, отдельные R1 ID; canonical81 без изменения | Этот пакет; после согласования ссылка из `docs/README.md`, `docs/product/PRODUCT_SCOPE.md`; прежний scope как история |
| 02 | `miniapp/backend/web.py`, `src/elevenbot/telegram.py`, `config.py`, session migration037, `miniapp/frontend/app.js` | Безопасный поддерживаемый native launch, origin-bound admin session, expiry/replay/logout/revoke | `miniapp/README.md`, `miniapp/openapi.json`, `docs/operations/OP01_HTTPS_PREFLIGHT.md`: отвергнутый владельцем `/miniapp` fallback перестаёт критерием успеха, платформа/варианты документированы |
| 03 | `admin_authority.py`, `admin_access.py`, `config.py`, `scripts/bootstrap_http_admin.py`, migrations058/059/062 | Идемпотентный защищённый Global_admin, unified admin authority, migration allowlisted identities, append audit; env не resurrection | `docs/planning/MEGA02_D04_DECISION.md`, `docs/contracts/README.md`, `docs/TA-01-telegram-admin.md`, `.env.example` и runbooks после принятия R1-D01 |
| 04 | `admission.py`, `admission_store.py`, migration040, HTTP/Telegram admin transport | DB pilot membership CRUD, separate admission/roles, immediate revoke, version/CAS/audit | `docs/testing/ADMISSION_REVOCATION_ADR.md`, `PRIVATE_PILOT_MULTIPROCESS.md`, `ADMISSION_POSTGRES_CANDIDATE.md`: выбранный cutover, rollback/fencing; не предполагать включение shadow authority |
| 05 | `telegram.py`, `telegram_operations.py`, menu assets, migrations028/035/036/042 | Exact inline tree/styles/back-state; reply1/2; short opaque callbacks, preserved GIF | `docs/TA-01-telegram-admin.md`, `miniapp/README.md`, acceptance UX tree; asset identity из GAP, без переименования по вкусу |
| 06 | `library.py`, `wallet_history.py`, `telegram.py`, `miniapp/backend/web.py`, frontend, library migration011 | Shared4-kind projection, original quote/settlement amount/funding, stable5-page, repeat with new quote | `miniapp/openapi.json`, `miniapp/README.md`, library/data contracts в `docs/contracts/README.md`, media runbook; provenance unknown остаётся явным |
| 07 | `miniapp/frontend/index.html`, `style.css`, `app.js`, asset routing in `web.py` | Общие design tokens и state contracts, две поверхности с backend authority; не статические фиктивные карточки | UI/spec/accessibility contract, `miniapp/README.md`; reference хранится как design source |
| 08 | `operations_read_model.py`, `operations_objects.py`, `telegram.py`, web/frontend | Meaningful activity events, versioned metric definitions, bounded daily aggregates/period queries, no historical fabrication | `docs/architecture/SYSTEM_OVERVIEW.md`, API DTO schemas, definitions в contracts и UI help; privacy/retention minimal |
| 09 | `broadcasts.py`, `telegram.py`, migrations029, consent/admission services | Shared segment predicates ANY/ALL, campaign snapshot, recipient-stage dedup, reachability/suppression, bounded durable sending | `docs/TA-01-telegram-admin.md`, campaign/event/data contracts; permission/rate/retry/unknown-outcome rules |
| 10 | `broadcasts.py`, Telegram update handling, HTTP/frontend | Poll campaign/question/options/messages/poll IDs and latest answers; неанонимные updates, segment replay | Bot API compatibility table, campaign API, analytics definitions, poll history and opt-in instructions |
| 11 | `broadcasts.py`, Telegram transport, web/frontend | Versioned payload/buttons/media, album companion stage, click tokens/redirect allowlist; tracking limitations | Broadcasting contract, test-send/stop, permissions and observable analytics, safe media retention |
| 12 | `providers.py`, `provider_manifest.py`, `provider_lifecycle.py`, `provider_execution.py`, adapters | Versioned declarative template, server secret reference, HTTPS/egress/result validation; extend, not duplicate registry | `docs/contracts/README.md`, provider/template schemas, `docs/architecture/FT014_BOUNDARIES.md`, provider pilot runbooks |
| 13 | Same provider seams, `operations_read_model.py`, web/frontend | Read-only catalogue/balance observations, unit/freshness/unsupported states, lifecycle/archive, mask credentials | Adapter capability/support table and balance API contract; no free paid-check assumption |
| 14 | `model_policy.py`, `model_capabilities.py`, `model_visibility.py`, provider registry, quote/job services | Model binding and route/capability snapshots, category toggles, publish/CAS/rollback/audit | Catalogue/route contract, `miniapp/openapi.json`, studio docs and diagrams; historical job references preserved |
| 15 | `pricing.py`, `clodex_pricing.py`, `anymodel_pricing.py`, `tariff_admin.py`, `fixture_tariff.py`, quote/task wallet services | Approved integer currency/unit/FX normalization, base/markup versions, immutable quote audit | D-02/D-03 addendum, `docs/VANKHU21-PC01.md`, API/errors/schema, tariff admin help; old FLUX fixture remains evidence history |
| 16 | `telegram.py`, `telegram_operations.py`, shared model/quote/job services and adapters | Dynamic4-studio input validation and common lifecycle; no unknown-result retry | `docs/TA-01-telegram-admin.md`, each provider pilot/runbook, operation matrix and backend input schema |
| 17 | `miniapp/backend/web.py`, `image_commands.py`, frontend, shared services | Typed parity for4 kinds, upload contracts, result/status/cancel, same user data | `miniapp/openapi.json`, `miniapp/README.md`, UX/form/error contract, `docs/acceptance/TEST_MATRIX.md` |
| 18 | `referral_rewards.py`, `referral_reward_policy.py`, `referrals.py`, `topups.py`, `platega.py`, funding/reward migrations048–056 | New policy discriminator/cutoff and paid-credit trigger, reward idempotency, rate snapshot, proportional reversal/debt; old records immutable | `docs/contracts/C-011-V1-FUNCTIONAL-TEST.md` preserved + new version; `RF02_FTL1_RECONCILIATION.md`, owner R1-D05, finance/openapi/UI terms |
| 19 | `topups.py`, `topup_ui.py`, `platega.py`, `platega_web.py`, `miniapp/backend/stars.py`, config | Gateway/preset config versions; disable new invoices but preserve pending callback/reconcile | `docs/operations/PLATEGA_TOPUPS.md`, `.env.example`, payment contracts, Stars help, openapi validation/error states |
| 20 | `task_wallet.py`, wallet/ledger services, user resolution, admin transports | Atomic typed manual credit with idempotency and reason; no raw balance updates, no paid/referral classification | Ledger/funding/operations contract, audit and response schema; approved manual amount limits |
| 21 | `consent.py`, `legal/terms.md`, `legal/privacy.md`, web/frontend and Telegram legal render | Draft/published legal versions authority with hashes, safe import/export, current consent; rollback new version | Legal source-of-truth/import policy, `miniapp/README.md`, contract/current version; not two independently editable document copies |
| 22 | `support_tickets.py`, `telegram_operations.py`, web/frontend, support migrations057/060 | Shared atomic cooldown and report-only ban/unban audit; retain old replies and ownership | `docs/testing/SL02_OWNER_SUPPORT_SLICE.md`, API retry-after/errors, support guide, privacy-safe moderation |
| 23 | Telegram notification transport, durable event producers in payment/job/support services | Event-type default/override/disable target group/topic, delivery state/dedup, safe error/retry | Event/outbox contract and operator runbook, safe payload fields, test-send authorization |
| 24 | Existing Telegram/user frontend, `wallet_history.py`, referrals/support/consent | Unified navigation/profile/history/terms without new account/wallet storage | User guide, `miniapp/README.md`, route tree, history/deferred notes; no orphan placeholder routes |
| 25 | `.env.example`, `compose.yaml`, `compose.miniapp.yaml`, `deploy/`, snapshot/backup scripts | Exact-SHA reproducible VDS upgrade and config preflight; resource profile; compatible rollback/restore | `README_UBUNTU_RU.md`, `SERVICE_RUNBOOK_RU.md`, `docs/operations/DEPLOYMENT.md`, HTTPS/media/provider runbooks; consistent project name and commands |
| 26 | `verification/`, `tests/`, `miniapp/tests/`, current CI definitions | Tests for actual seams, native evidence, VDS recovery, independent acceptance on same tree | `docs/acceptance/TEST_MATRIX.md`, `EVIDENCE.md`, `KNOWN_LIMITATIONS.md`, this ACCEPTANCE and private global register append; new R1 accounting only after actual approval/merge |

## Предлагаемая API/данные форма до code-wave

Это **контрактные зоны, а не существующие маршруты**. В соответствующей задаче обязателен diff `miniapp/openapi.json`/данных с конкретными method/path, request/response, validation/error codes и auth; имя endpoint нельзя выводить из текста кнопки.

| Новая зона | Операции / поля и ошибки, которые нужно зафиксировать |
|---|---|
| Admin/pilot membership | List/search/page; add/remove preview+confirm; actor/target Telegram ID, version/idempotency/reason; protected global invariant, unknown target/duplicate/revoked/authority unavailable |
| Settings/catalogue/routes | Read versions, create draft/preview/publish/rollback; model binding, operation schema, revision/CAS, current authority; validation/conflict/unsupported/cost unknown |
| Campaigns/polls/analytics | Draft→audience estimate→test preview→confirm→queue→stop→history; predicate ANY/ALL and version, snapshot/count, test allowlist, delivery-stage IDs, answer/click updates; platform limits and unknown outcomes |
| Provider templates/balances | Template draft schema, secret reference write-only, validation/probe/fixture/publish/disable/archive; catalogue/balance observation with unit/time/state; SSRF/redirect/DNS/oversize/timeout rejection |
| Finance/referral/gateways | Current policy/version, approved rate/basis/cutoff, integer units; gateway/preset draft+confirm; manual preview+confirm with idempotency/reason. Creation blocked if disabled but callback/reconciliation authenticates and continues |
| Legal/support/notifications | Versioned draft/publish/hash/current-consent; report cooldown/retry-after and ban scope; event-type chat/topic targets and last delivery status. Tokens/content minimization and concurrency behavior mandatory |

Новые schema changes выполнять expand→backfill по надёжным источникам→validate→explicit cutover→observe. Не backfill неизвестную историческую цену нулём или выдуманные activity/poll events. Legacy admin role mapping и pilot migration — две разные процедуры. У одного денежного event ровно один применимый referral policy trigger; граница старого D-07 фиксируется до включения нового. Нельзя без restore откатить код, который не понимает новые committed finance/policy записи: совместимость проверяется заранее, старый путь ограждается feature/cutover policy, история append-only.

## VDS: план, а не выполненная операция

Входные сведения владельца: Ubuntu24.04,1vCPU/~960MiB RAM,20GB SSD,2GiB swap, Compose `flowbridge-vds-test`, `https://flowgen.jcmir.ru/`, Caddy→loopback127.0.0.1:8091. **Фактические VDS SHA/контейнеры/env/DNS/ресурсы не прочитаны в этой задаче.** `https://admin.flowgen.jcmir.ru/` и `ADMIN_MINIAPP_URL` пока предложения решения, не созданные DNS/config. Реальный Global_admin ID вводится только владельцем в локальном `.env`, ключ регистрозависимый; будущая конфигурация не должна использовать скрытый alias.

Текущие runbooks содержат разные режимы: `docs/operations/DEPLOYMENT.md` — DEV fixture Compose; `miniapp/README.md` — local/live-smoke project; `README_UBUNTU_RU.md` и `SERVICE_RUNBOOK_RU.md` — native/systemd и Compose. Их команды не копировать слепо на рабочий VDS. В R1-25 согласовать один VDS Compose stack и same project/files для всех операций. Текущий `compose.dev.yaml` запускает test transport и не является готовым live VDS шаблоном. Нативный systemd restart env и Docker env recreation — разные процессы.

После утверждения реализации и отдельного VDS разрешения runbook должен предусмотреть:

1. Read-only preflight: exact code SHA, Compose project/files, image identities, migration list/checksums, running writers, `PAYMENTS_ENABLED`, mock/live gates, certificate/origin/порт, свободные RAM/swap/disk. Не печатать `docker compose config` с раскрытыми секретами в публичный лог. Проверить конфигурацию внутри контейнера безопасным doctor/preflight, без traceback с secret values.
2. Сохранить `.env` вне Git с ограниченными правами; обновлять только документированную схему из `.env.example`. `TELEGRAM_BOT_TOKEN` — credential бота, `TELEGRAM_API_BASE` — endpoint транспорта; их путать нельзя. Изменение env Docker требует пересоздания нужных контейнеров, один `restart` переменные не обновляет. Изменение DB списка тестировщиков в новой модели не требует ни restart, ни recreate.
3. Перед upgrade остановить все пишущие компоненты (bot/worker/miniapp и отдельные writers), сохранить согласованный backup PostgreSQL+медиа+catalogue и manifest hashes, приватную конфигурацию отдельно. Проверить список дампа и изолированный restore drill; отсутствие каталога отметить. Текущие `scripts/backup.sh`, `restore.sh`, `src/elevenbot/snapshot.py` — исходная основа, их фактический режим/compatibility сверить в R1-25. Не выполнять `down -v` и не удалять volumes.
4. Обновить до проверенного SHA, build заранее при допустимом диске; выполнить migration oneshot с корректным principal один раз, stop-on-error. Проверить upgrade legacy roles/consent/funding/library/campaign records. Только после успеха запустить/recreate serving components, дождаться health/readiness, сверить фактический SHA и DB schema.
5. Внешний HTTPS smoke обеих поверхностей и native Telegram на согласованных аккаунтах; Caddy проксирует только нужный app origin. Не публиковать PostgreSQL/internal ports. Backend общий: не создавать второй PostgreSQL/worker ради отдельной админ-панели. Во время приёмки не запускать Chromium на VDS.
6. Замерить baseline и1–2 последовательных пользователя: RSS/CPU, swap usage/pressure, disk free, DB connections/queue depth, log/media growth и длительность сценариев. Числовые рабочие лимиты выбирать по фактическим замерам; эта документация не обещает, что960MiB достаточно. Ограничить concurrency/queries/pagination/log rotation/media retention, не маскировать OOM добавлением бесконечного retry. На 20GB планировать запас для образов+backup до сборки; exact резерв утверждается перед upgrade.
7. При несовместимой ошибке удержать новые writes, выбрать заранее проверенный совместимый код либо restore DB+media+catalogue из одного snapshot в закрытом режиме. Не исполнять destructive down migration/удаление данных ради зелёного smoke. Сверить wallets/ledger/jobs/quotes/media/admin/admission/referral policy и only then открыть разрешённый приёмочный режим.
8. Документировать actual migration/deploy/start/restart/rollback outcome с безопасными логами и exactSHA. Отсутствие доступа/внешнего Telegram клиента пометить BLOCKED, не считать локальный fixture успешной VDS проверкой.

## Документационная согласованность и история

Все изменения actual contracts, data/event schemas, auth/config, legal source, API, UX и operations должны входить в ту же R1-задачу, которая меняет поведение. Общие writers и очередность — [TASKLIST](TASKLIST.md). До реализации только этот reviewable пакет и ссылки навигации; не менять активные C-011/D-04 правила текстом так, будто миграция уже произошла. Исторические планы и `completion-level-register.json` сохраняют прежнюю приёмку. Новый R1 прогресс и evidence регистрируются отдельно; при финальной интеграции append существующего приватного GLOBAL_PR_REGISTER, без нового конкурирующего реестра на старой ветке.

## PLAN-CLOSURE-01: уточнение контуров

[Первый batch](FIRST_IMPLEMENTATION_BATCH.md) детализирует только R1-02/03/04/05/07 и порядок schema/cutover. [Launch experiment](LAUNCH_EXPERIMENT.md) — подготовленный протокол, не выполненная операция. Девять рекомендаций DECISIONS ожидают владельца; финансовый cutoff с funding lineage остаётся будущим R1-18, не частью foundation batch. Для рекомендованных изображений обращений R1-22 дополнит MIME/size/count, owner-scoped storage/media retrieval, безопасный preview и migration contract; существующее отклонение attachments не выдаётся за реализованную поддержку.

## Подробные контракты DOC-DEEPENING-02

[CONTRACT_INDEX](CONTRACT_INDEX.md) связывает существующие seams этой карты с конкретными предлагаемыми API/DTO/сущностями и UX. DATA_MODEL сопоставляет расширения с действующей схемой, не заменяя users/wallets/ledger/catalog/jobs. Порядок schema/cutover в ROADMAP и FIRST_IMPLEMENTATION_BATCH должен сохранять upgrade/rollback ограничения этой карты. В этой фазе созданы только Markdown/ссылки; будущие таблицы и исполняемые маршруты не существуют от одного описания.

## DOC-FINALIZATION-03 — фактический документационный delta

База сравнения648f1833aa91922040bb6a685bdaf57165c8206f. Изменены только документы внутри этого R1-пакета: согласованы64TG/122MiniApp screens/22components/18BC/43DM/46functions; добавлены адресные JSON maps, lifecycle/arithmetic и сведение findings. API01–126 сохранены, добавлены127–138 по конкретным пробелам UI; это proposed target contract, кроме127/128 — ранее существующие settings. 130children сохранены, добавлены пять технических DAG edges. Исходный F03prompt сохранён побайтно с SHA256; предыдущие snapshots, reference, GAP, historical81/81, completion registers и workplans без изменений.

Подготовка не меняет src, runtime OpenAPI, SQL migrations, workflows, env, VDS/DNS/BotFather и данные. Документационные helper checks выполняются вне репозитория. Diff/HEAD/TREE и успешный Documentation CI опубликованной ревизии передаются в PR118. Запечатанные A/B отчёты и исходные оценки не затронуты. Новая реализация не принята; разрешений нет.
