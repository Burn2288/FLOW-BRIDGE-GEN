> Актуальная WAVE04 поставка: [functional closure REPORT](wave04/REPORT.md). PARTIAL_WITH_LAUNCH_BLOCKER; новые roster/Telegram/Mini App изменения отделены от непринятого launch.

> Актуальное аналитическое задание: [scope realignment REPORT](scope-realignment/REPORT.md) и [инженерный TASKLIST](scope-realignment/TASKLIST.md). READY_FOR_FUNCTIONAL_SCOPE_REALIGNMENT_AUDIT означает только готовность scope к аудиту. Прежние product/EC статусы и доказательства ниже сохраняются.

# R1-IMPLEMENTATION-01 — единый инженерный отчёт

Current correction: [WAVE03 CONTRACT CORRECTION R1](wave03/correction-r1/REPORT.md).
Partial5/7 documentary corrections, EC03/EC06 platform-blocked review remains open.
NOT_READY_FOR_ENROLLMENT_CONTRACT_REAUDIT; no new protocol implementation/deploy,
runtime eafb0a6 and expiry unchanged. Earlier sections below are historical.


Current wave: [WAVE03 integrated report](wave03/REPORT.md) and
[enrollment contract proposal](wave03/ENROLLMENT_CONTRACT.md), prepared for
independent contract audit. Protocol implementation remains unauthorized;
code22/25, strict10/25, native0/12 unchanged. Deployed eafb0a6 remains separate
from the final WAVE03 candidate recorded in its PR119 receipt. The earlier WAVE02
summary and subsequent sections below are historical accepted checkpoints.


Актуальный этап: [SWARM EXECUTION WAVE02](wave02/REPORT.md). Пять потоков
интегрированы; test VDS работает на eafb0a6/TREE61e2288. Реальные research
reply-переходы user/admin у A/Desktop после прежнего согласия работают одним
кликом; промежуточное окно закрывается. First-use/LX07/другие акторы и клиенты
не приняты: code22/25, strict10/25, native0/12, PARTIAL_WITH_NATIVE_LAUNCH_GATE.
Точный evidence HEAD/TREE и итоговый CI — в едином receipt из WAVE02 отчёта.
Ниже сохранены исторические checkpoint; их прежние runtime, ограничения и числа
не подменяют текущий execution register и WAVE02 результаты.


Текущий этап: [VDS qualification](vds/VDS_QUALIFICATION_REPORT.md), VDS_READY_WITH_NATIVE_GATE — Windows-local SSH/backup/restore/upgrade/ACL/HTTPS, owner-only bootstrap и запуск всех сервисов выполнены; exact deployed d392 CI45/45 push runs и102/102 checks PASS. Полная R1/native приёмка не объявлена;22/25 code,10/25 isolated сохранены.

Актуальная точечная коррекция: [R1-IMPLEMENTATION-01-CORRECTION-R1](corrections/CORRECTION_R1_REPORT.md). Ниже сохранён исходный инженерный отчёт кандидата87a4054; его3/25 и21/25 относятся к baseline. Текущие состояния25подзадач — в [execution register](EXECUTION_REGISTER.json); exact HEAD/TREE/CI — вPR119.


**PARTIAL_WITH_EXTERNAL_GATES.** Реализована и проверяется доступная независимая часть первого пакета; весь пакет не PASS. Native launch experiment не разрешён и не запускался. Ветка `dev/r1-implementation-01`, [инженерный Draft PR119](https://github.com/Burn2288/FLOW-BRIDGE-GEN/pull/119). Merge/VDS/DNS/Cloudflare/BotFather/реальные платежи/платные генерации/внешние рассылки не выполнялись. Следующий пакет не начат.

База: продуктовая main2f57ef221f765a61ee13f725582d05451b282b1a/TREE022df97bd738a50597f156d227d815de3ee617fc; frozen documentation71098478c252841f37e304ebec866be21c4eb4df/TREEfeff76b8e7c669d04efc58c74d519af505c9b208. Frozen HEAD — предок инженерной ветки. PR118 и все frozen документы побайтно сохранены. [Оригинальное распоряжение](sources/OWNER_IMPLEMENTATION_ORDER.txt) разрешает именно эту реализацию и изолированные проверки. R1-01.05 закрыт отдельно как документальный предшественник, вне знаменателя25.

## Прогресс и строгий знаменатель

[EXECUTION_REGISTER](EXECUTION_REGISTER.json) содержит все25 TASK_ID/deps/criterion/status/evidence/blockers; основной status не подменяется готовностью кода. Подтверждённые индивидуальные изолированные критерии3/25=12%; независимый код с локальными проверками21/25=84%. Остальные записи не исключены из знаменателя. Это не R1 завершённость и не обновление historical completed_level. Финальные CI результаты отдельно фиксируются в PR на точном HEAD; если обязательный check неуспешен, общий пакет остаётся заблокированным.

| Направление | Подтверждённые подзадачи | Строгая доля | Доступная кодовая часть |
|---|---|---|---|
| S1 R1-02 |0/5 |0% |Scoped session, signed legacy proof adapter, consent onboarding без/start, expiry/logout/replay/current revoke; LX01–12 не исполнены |
| S2 R1-03 |3/5 |60% |Единая ADMIN, protected owner, explicit bootstrap, legacy nonpromotion, audit/CAS/ACL; pending HTTP revoke contract gap остаётся |
| S2 R1-04 |0/5 |0% |DB pilots/import/CRUD/policy/revoke/UI проверены отдельно; обязательный R1-03.05 ещё не закрыт |
| S3 R1-05 |0/5 |0% |Точные меню/reply/styles/fallback, owned callbacks/stale/retry/Back+parent cursor, текущая DB authority; final native/deps не закрыты |
| S4 R1-07 |0/5 |0% |Две оболочки, общие tokens, реальные API04–11, states/responsive/safe areas/focus/BackButton; final native/deps не закрыты |
| Всего |3/25 |12% |Кодовая готовность не означает выполнение всех acceptance criteria |

| Подзадача | Код / изолированные проверки | Основной статус | Блокер / граница |
|---|---|---|---|
| R1-02.01 | IMPLEMENTED_PENDING_TEST | BLOCKED | NATIVE_LX01_LX12 |
| R1-02.02 | BLOCKED | BLOCKED | NATIVE_LX01_LX12 |
| R1-02.03 | PASS | BLOCKED | NATIVE_LX01_LX12 |
| R1-02.04 | PASS | BLOCKED | NATIVE_LX01_LX12 |
| R1-02.05 | IMPLEMENTED_PENDING_TEST | BLOCKED | NATIVE_LX01_LX12 |
| R1-03.01 | PASS | PASS | Изолированный критерий подтверждён |
| R1-03.02 | PASS | PASS | Изолированный критерий подтверждён |
| R1-03.03 | PASS | PASS | Изолированный критерий подтверждён |
| R1-03.04 | IMPLEMENTED_PENDING_TEST | BLOCKED | API06_PENDING_REVOKE_CONTRACT |
| R1-03.05 | PASS | BLOCKED | API06_PENDING_REVOKE_CONTRACT |
| R1-04.01 | PASS | BLOCKED | R1-03.05 mandatory predecessor |
| R1-04.02 | PASS | BLOCKED | R1-03.05 mandatory predecessor |
| R1-04.03 | PASS | BLOCKED | R1-03.05 mandatory predecessor |
| R1-04.04 | PASS | BLOCKED | R1-03.05 mandatory predecessor |
| R1-04.05 | PASS | BLOCKED | R1-03.05 mandatory predecessor |
| R1-05.01 | PASS | BLOCKED | R1-02.05 mandatory predecessor; R1-03.05 mandatory predecessor |
| R1-05.02 | PASS | BLOCKED | R1-02.05 mandatory predecessor; R1-03.05 mandatory predecessor |
| R1-05.03 | PASS | BLOCKED | R1-02.05 mandatory predecessor; R1-03.05 mandatory predecessor |
| R1-05.04 | PASS | BLOCKED | R1-02.05 mandatory predecessor; R1-03.05 mandatory predecessor |
| R1-05.05 | PASS | BLOCKED | R1-02.05 mandatory predecessor; R1-03.05 mandatory predecessor |
| R1-07.01 | PASS | BLOCKED | R1-02.05 mandatory predecessor; R1-03.05 mandatory predecessor |
| R1-07.02 | PASS | BLOCKED | R1-02.05 mandatory predecessor; R1-03.05 mandatory predecessor |
| R1-07.03 | PASS | BLOCKED | R1-02.05 mandatory predecessor; R1-03.05 mandatory predecessor |
| R1-07.04 | PASS | BLOCKED | R1-02.05 mandatory predecessor; R1-03.05 mandatory predecessor |
| R1-07.05 | PASS | BLOCKED | R1-02.05 mandatory predecessor; R1-03.05 mandatory predecessor |

## Реализованные функции и интеграция

- Auth: exactHost/Origin двух утверждённых доменов, отдельные salted user/admin token hashes в существующей miniapp_sessions, current DB authority/admission на каждом защищённом запросе, signed HMAC initData/expiry/proof replay, повторный logout204. Новый R1DTO opt-in и Actor; signed unknown identity создаётся транзакционно после DB admission и текущего consent, без обязательного/start. Это существующий проверяемый signed-proof adapter, **не доказанная reply launch схема**; initDataUnsafe/URL ID/bearer в URL не используются.
- Authority: одна роль ADMIN с равными capabilities; роль материализуется в существующей http_admin_role_events, pending assignments не создают phantom users/wallets. Protected Global_admin нельзя снять через UI/service/runtime SQL/identity rebind/block. Однократный явный bootstrap/import не вызывается startup/env и не восстанавливает revoke. CAS/immutable audit/receipts, current guards и revoke across processes.
- Admission: отдельный DB roster и private/public policy, numeric ID, pending enrollment, idempotent import, review/confirm/revoke без env/redeploy. Tester не получает ADMIN. Инициализированная DB policy выигрывает у env. Wallet/jobs/media hashes не меняются от revoke.
- Telegram: ровно пять верхних пунктов, студия/библиотека, user/admin reply1/2. Старые provider функции сохранены через /aggregators; новая структура не выдаётся за полностью реализованные R1-06/16/17. Оpaque owned handles, 24ч TTL, stale/restart безопасный отказ; Back хранит server-owned page/cursor. Style-unsupported fallback сохраняет labels/order/handles; нет автоматического повтора мутаций. Исходные welcome bytes не заменены; фактический asset VDS не доказан.
- Frontend: общие design tokens и два entry points/origin/session storage, честные unavailable future sections, без fake метрик. Реальные admin/pilot CRUD/policy с review/CAS/Idempotency-Key и последующим server receipt; 401/403/409/network unknown не превращаются в success. Responsive320/360/390/430/1280, safe areas/focus/dialog/BackButton. Это оболочки, не приёмка122 экранов.

Единственный backend/БД/users/wallet остался общим. Изменены seams web.py/OpenAPI, scope helper, DB authority/admission/core/config/setup/provision ACL, Telegram/navigation/tariff guards и frontend. Точный перечень файлов — Git compare/PR119; frozen источники истины не переписываются. Legacy тестовые клиенты теперь явно задают canonical origins и синтетические DB роли; исходные финансовые/ownership/replay проверки сохраняются.

## Миграции и эксплуатационные ограничения

Новые additive `065_r1_admin_authority.sql` и `066_r1_pilot_admission.sql`. Все67 исторических SQL/checksums001–064 неизменны. Новые таблицы — shared authority assignment/state/audit, pilot state/membership/audit и receipts, не отдельный account/admin database. Protected-owner triggers имеют закреплённый installation search_path, pg_temp last. Privileged helper functions закрыты PUBLIC и закреплены schema; фактический сгенерированный runtime principal получает только нужные EXECUTE/SELECT, а не роль migration owner.

Новая DB provision применяет `r1_runtime_acl.apply_runtime_acl` после миграций к конкретному runtime role. Для будущего upgrade существующего окружения оператор отдельно выполняет этот owner-only шаг для фактического role; это не startup-команда runtime и здесь на VDS не выполнялось. Перед cutover должны быть остановлены старые bot/worker/HTTP writers, отозваны старые доступы/соединения и проверены actual ACL/role mapping. Наличие нового кода не доказывает fencing неизвестного старого бинарника на VDS. Откат только к совместимому R1 reader/writer; не разворачивать старый env/password authority поверх новой схемы, не удалять audit/revoke/history.

При trusted финансовом review protected-owner ADMIN не отзывается: сохраняются payment review/global halt и неизменяемый sticky economic marker пользователя. Только этот marker заменяет прежний users.blocked у защищённого владельца; unrelated review и допустимый isolated music при legacy worker halt не получают новой политики. Новые экономические действия проверяют marker, даже если поздний CONFIRMED изменил payment.status; возвраты/settlement/reconciliation продолжаются. Автоматического снятия hold нет; дальнейшее восстановление требует отдельно проверенного операторского решения без удаления audit. Дополнительная колонка/миграция067 не создавалась.

Полный backup использует отдельно явно предоставленный приватный backup/migration principal. RuntimeURL не получает SELECT private receipts/sequence права ради pg_dump. Для локального backup config отдельно задаются owner DATABASE_URL и те же AUDIO_STORAGE_DIR/CATALOGUE_PATH; credentials не копируются в public report/worker env. Проверены negative runtime backup и positive explicit backup/restore в disposablePG. Реальные backup/upgrade/restore/VDS операции не разрешены этим пакетом.

## Проверки и доказательства

Локально выполняются unit/HTTP/PG/schema upgrade/bootstrap/idempotency/owner-negative/CAS/revoke/concurrency/session-origin/navigation/financial regressions; точные итоговые счётчики и CI run/HEAD/TREE — в PR119 после фиксации кандидата. Старые фикстуры env/password заменены явными синтетическими назначениями, а не ослаблением runtime guards. Read-only агрегаты сохранены; авторизационные чтения, требующие row locks, используют repeatable-read transaction без readonly flag и без data mutation.

Browser:85 assertions на синтетических ответах и15 проверок через **настоящие loopbackHTTP + disposablePG**. Во втором случае подменён только Telegram SDK/подписанный fixture actor; auth/list/add/revoke/policy/CAS409 идут в реальный backend. Все сетевые запросы перехвачены и направлены только на127.0.0.1, внешние Telegram/API не вызываются. [Результат HTTP browser](evidence/http-browser-result.json), [скриншоты](evidence/README.md). Ни browser fixture, ни настоящий локальный HTTP не являются native Telegram evidence.

112 frozen/historical/source/asset файлов сверяются по [BASELINE_SHA256SUMS](BASELINE_SHA256SUMS); historical81/81 и product main/completed_level не меняются. Итоговый HEAD/TREE и CI фиксируются в метаданных PR, чтобы не создавать самоссылочный Git SHA.

Изолированный профиль кандидата `162627680fdbf766ae7dc7f082adf391eefb2282` / TREE `4945e2a8ac45bd2a5973c4a97d4b0bf9de03a2ad`: **97 PASS**, browser **85 PASS**, real loopback HTTP/PG browser **15 PASS**. Documentation:79 Markdown,81 структурных записей,14 проверок реестра PASS;112 SHA-256 совпадают. Это инженерная самопроверка, не независимое аудиторское заключение. Итоговые проверки опубликованной ревизии и их результаты фиксируются в PR119; промежуточные неуспешные CI сохранены в истории.

Полный локальный pytest на HEAD `6280fea35373529933064c33277f77e741c3d34d`, TREE `b9dedcb61b527bfff4595a9f555b3c235b0e9bdd`: **764 PASS, 6 subtests PASS, 0 FAIL, 0 SKIP** (389.50s). После этого проверяется отдельный OP01 HTTPS harness; итоговый exact-head CI остаётся авторитетным в PR119. Адресная проверка deadlock/runtime ACL —11 PASS; legacy DOM —4 PASS. Исправлена гонка теста deadlock: проверяются оба bounded результата, требуется ровно один DeadlockDetectedError; финансовый/policy snapshot после rollback сохраняется.

CI на том же HEAD6280fea: [Private pilot S2](https://github.com/Burn2288/FLOW-BRIDGE-GEN/actions/runs/46917647543) — **770 случаев,0 FAIL/ERROR/SKIP**; [FT024](https://github.com/Burn2288/FLOW-BRIDGE-GEN/actions/runs/46917647729) —15 PASS и успешный DEV Compose start/restart,69 migrations; [FT031](https://github.com/Burn2288/FLOW-BRIDGE-GEN/actions/runs/46917647758) —PASS,включая4 DOM regression. [R1 isolated/browser profile](https://github.com/Burn2288/FLOW-BRIDGE-GEN/actions/runs/46917647343) —97 PASS+85 browser+15 HTTP/PG assertions; [CI screenshot artifact](https://github.com/Burn2288/FLOW-BRIDGE-GEN/actions/runs/46917647343/artifacts/15625592350). OP01 HTTPS harness после адаптации локально3/3 PASS(30.63s), включая финальные reply labels/no-web_app assertions; старый неуспешный CI run сохранён, не считается PASS. Финальные результаты всех exact-head CI —в PR119.

## Найденные проблемы

| ID | Проблема | Решение / доказательство | Статус |
|---|---|---|---|
| I01-D01 | Retired password session скрывала UI от действующего DB ADMIN | Per-update ContextVar из текущей DB role, очистка finally, DB checks внутри мутаций; owner/ordinary/revoke/concurrency tests | FIXED |
| I01-D02 | Поддержка оставалась на synchronous env admission | async currentDB guard, owned support/revoke HTTP regressions | FIXED |
| I01-D03 | Новые row locks в readonly transactions ломали referral/support/operator reads | Сохранён repeatable snapshot; readonly flag снят только у авторизованных read paths | FIXED |
| I01-D04 | Protected-owner trigger использовал caller search_path | Закреплён installation schema; actual restricted principal temp-shadow negative test | FIXED |
| I01-D05 | Динамический runtime role provision получал старые broad grants и не мог вызвать R1 helpers | Owner-only apply_runtime_acl для фактического role; positive runtime identity/quote и negative direct authority DML/receipts | FIXED |
| I01-D06 | Env parser отвергал точный Global_admin | Разрешён только этот mixed-case ключ поверх прежней uppercase grammar; setup/reload tests | FIXED |
| I01-D07 | Lock upgrade новых first logins и лишний global writer при identity reads | New identity writer before admission share; existing identity read не берёт writer; concurrent firstlogin и financial overlap tests | FIXED |
| I01-D08 | Старое успешное receipt могло остаться при новой/неподтверждённой UI mutation | Очистка receipt/new review, explicit unconfirmed error summary;85+15 browser checks | FIXED |
| I01-D09 | API06 принимает user UUID, которого нет у pending assignment | Domain numeric revoke проверен; frontend честно disabled; frozen route не подменяется новым API. Нужен согласованный transport адрес pending revoke | CONTRACT_GATE |
| I01-D10 | Protected-owner auth block откатывал trusted financial review | Для owner сохранены review/audit/global halt без снятия ADMIN; sticky economic marker запрещает новые owner-заказы даже после последующего provider status; исходное исключение isolated music при legacy worker halt сохранено; callbacks/settlement не отключены | FIXED |
| I01-D11 | localhost static preview попадал под production Host guard | Отдельный database-free static preview, все API503; production origin checks не ослаблены | FIXED |
| I01-D12 | Старый тарифный UI guard зависел от retired password session | Private mode плюс current DB pricing.admin, повторная проверка внутри мутаций сохранена | FIXED |
| I01-D13 | Legacy broadcast mutation могла опираться только на UI request context | Transactional freshDB guard до draft/confirm/update/cancel/stop; revoked actor не меняет draft/queue | FIXED |
| I01-D14 | DEV Compose seed использовал private identity до bootstrap и retired OWNER_ADMIN | Явный synthetic DB bootstrap/import в isolated DEV fixture, без production bootstrap/startup/env resurrection | FIXED |
| I01-D15 | Legacy DOM harness обращался к удалённой admin tab и старым номерам library pages | Обновлён только DOM fixture/вызов legacy renderer, сохранены outage/403/race assertions;4/4 PASS | FIXED |
| I01-D16 | Background CI shell наследовал ignored SIGINT и зависал при cleanup HTTP fixture | Явные loop signal handlers SIGINT/SIGTERM и finally удаления только своего schema; background shutdown проверен | FIXED |
| I01-D17 | OP01 fixture использовал env authority/localhostOrigin и старую UI navigation | Explicit synthetic DB bootstrap, actual canonical HTTPS user/admin origins через loopback-only DNS/443, SPKI test CA, строгие runtime guards;3/3 local PASS. Legacy admin finance/ownership/replay теперь проверяются через реальные retained APIs с admin scope, UI —только implemented sections/disabled placeholders | FIXED |

## Оставшиеся внешние условия и передача

Все F04-EXT-01–12 остаются обязательными на соответствующих этапах. Только часть EXT10 про этот код/изолированные тесты разрешена. Actual Global_admin/roster/FX/test targets/keys/key placement+recovery/VDS/DNS/HTTPS/cutover lineage не предоставлены или не проверялись; synthetic fixtures этого не заменяют. Не запрашиваются все секреты заранее.

Непосредственный blocker: EXT08/EXT10 + R1-02.02/.05 — отдельно разрешить подготовленный [LX01–12 эксперимент](NATIVE_LAUNCH_REQUEST.md) на точной ревизии, согласованных тестовых accounts/devices/origins. До разрешения никакого native запуска. Второй blocker — I01-D09: главный аудитор должен согласовать конкретный pending revoke transport, не менять frozen документы задним числом. Непройденные/пропущенные обязательные checks не исключаются из знаменателя и не называются PASS.

После доступной инженерной работы и передачи остановиться. R1-06/R1-08 и последующие пакеты не начинались. MERGE_AUTHORIZED=NO;VDS_MODIFICATION_AUTHORIZED=NO;LAUNCH_EXPERIMENT_AUTHORIZED=NO;STANDARD_AUTHORIZED=NO;HIGH_PRODUCTION_AUTHORIZED=NO.
