# R1-IMPLEMENTATION-01-VDS-QUALIFICATION — единый отчёт Windows Local

`[Burn2288 #8 | MASTER #25 | AD-02] — VDS qualification — FUNCTIONAL_TEST`.

**PARTIAL_WITH_EXPLICIT_BLOCKER.** SSH и инфраструктурная квалификация реально выполнены из Windows Local 2026-12-02. Backend кандидата развёрнут и проверен на обоих HTTPS origins. Initial c049/71fef был развёрнут первым; затем исправлена ложная подсказка входа и развёрнут exact d808/85cd6. Bootstrap единственного Global_admin ожидает заполнения приватного owner JSON. Дополнительные ADMIN и пилоты не требуются для первичного bootstrap; многопользовательские испытания остаются отдельным обязательным этапом. Bot/worker остановлены, платежи/платные генерации выключены. Полная готовность VDS и R1 не объявляется.

## Ревизии и границы доказательства

| Поле | Факт |
|---|---|
| Initial runtime, действительно развёрнут и проверен | c04968956aa3e42665e9ed957be6b53bc53b91ba / 71fefacd9bd0f4c47ef1194c0465c69239ee868a |
| Текущий deployed backend HEAD | `d808a29a73016dd926a8f45e0ecf274822fc3bd6` |
| Текущий deployed backend TREE | `85cd6cae12e7391d620758c7d1eddc3ebcea1c7f` |
| Текущий работающий image | `sha256:6a317f7bda86f39d3033a8c6ad6b1413ef1f44fd9e32d2a9209ac894b11d3296` |
| Attestation | Архив exact Git HEAD/TREE проверен SHA256 после SCP; все 173 скопированных source/asset/dependency файла совпали внутри работающего image; module paths соответствуют /app/src и /app/miniapp; code bind mounts отсутствуют |
| Исходный серверный checkout | main 2f57ef2 / 022df97, clean; это не доказательство ревизии старых образов |
| Tooling/report HEAD | Коммит доказательств после d808; не выдаётся за deployed revision |
| main / freeze / historical | main2f57ef2, freeze7109847, исторические81/81 и protected Git blobs сохранены; merge не выполнялся |
| Критерии первого пакета | Code22/25; strict isolated10/25; без повышения |

[Runtime evidence](evidence/windows-local/runtime-checks.json), [HTTP/TLS/browser evidence](evidence/windows-local/public-checks.json), [точные операторские команды](../../../../scripts/test-vds/qualification-20261202/README.md). Старый cloud-отчёт остаётся доступен [на immutable8c677](https://github.com/Burn2288/FLOW-BRIDGE-GEN/blob/8c6776f2e0574a9c63138ebac6ea20d1f5e78593/docs/implementation/r1-implementation-01/vds/VDS_QUALIFICATION_REPORT.md); его NOT_RUN описывают прежний executor.

## S1 — доступ, sandbox binding и deployment

Windows10.0.19045. Незакоммиченные изменения существующего source checkout сохранены на месте; работа идёт в отдельном worktree. Offline preflight PASS. Первый `whoami; hostname` вернул root и vps45293.virterion.net при совпавшем independently verified ED25519 fingerprint. Исходная проверка exact short-name корректно остановила продолжение. Владелец отдельно подтвердил этот exact FQDN; script допускает только short-name и подтверждённое полное имя. Повторный gate TARGET=CONFIRMED. Host-key/TLS validation и запреты forwarding/password fallback сохранены; ключ не читался/не переносился.

Read-only inventory: Ubuntu24.04, kernel6.8.0-139-generic,1CPU,983544KiB RAM,2097148KiB swap; initial свободно11075780KiB на root. Docker29.10.1, Compose5.8.1, Caddy2.11.9. Подтверждены project path и labels flowbridge-vds-test, volumes pgdata/audio/catalogue, фактическое совпадение DB endpoint/имени/runtime credentials у трёх клиентов. PostgreSQL16.15 только внутри Docker; backend только127.0.0.1:8091; public22/80/443. На хосте нет pg tools; dump/restore выполнялись инструментами DB container. Другие проекты и DNS не изменялись.

Применены существующие Compose-файлы с небольшим image override; новый framework не создавался. Один image собран последовательно. Работает miniapp/backend; db сохранён. Bot/worker остаются остановленными, без restart loops. Старые pre-065 writers не запускать против новой authority schema.

## S2 — backup, isolated restore, migration и ACL

Все bot/worker/miniapp writers остановлены перед backup. Проверено отсутствие других DB client connections; project systemd writers/root cron не обнаружены. Приватно сохранены DB custom dump, media/catalogue, .env, Compose и Caddy config. Каталог0700, секретные файлы0600. Ни один dump/credential/roster не включён в Git.

Отдельная isolated restore DB восстановлена без перезаписи источника. Совпали отпечатки всех75 baseline таблиц; dump/media archives прошли SHA256 verification. Media реально извлечены в отдельный private путь: совпали SHA256 обоих catalogue files; audio files0. Empty audio означает отсутствие media-файлов для этого набора, не проверку воспроизведения.

Manifest до upgrade67 файлов: все names/checksums совпали с кандидатом, неизвестных migrations нет. Additive065/066/067 сначала применены к restored DB, затем к source sandbox, итог70. Все74 старые таблицы данных побайтно эквивалентны по bounded aggregate rowset fingerprint; schema_migrations отдельно изменился ожидаемым добавлением3 строк. Upgraded source равен upgraded restore. После анонимных HTTP проверок совпали все таблицы. Это upgrade существующей populated DB, не пересоздание пустой среды. MD5 rowset fingerprints — equality diagnostic; целостность backup отдельно проверена SHA256.

Runtime principal установлен из фактической конфигурации, не является superuser/owner и не наследует migration owner; CREATE schema отсутствует. Effective ACL запрещает private receipts SELECT/DML, direct authority/admission/history writes, audit TRUNCATE и старые mutation helpers; текущие helpers EXECUTE разрешены. На isolated upgraded copy5 реальных denied SQL probes отклонены InsufficientPrivilege и полностью откатаны; lock helpers исполняются. На source выполнены effective-privilege checks без probe-записей. **Pre067 receipts0**: реальный replay/503/reconciliation не применим к имеющимся данным, не заявлен как исполненный сценарий. Никаких snapshots/receipts не выдумано.

Существующий `reconciliation.read_report` выполнен под фактическим runtime principal в repeatable-read READ ONLY транзакции: wallet_mismatches0, funding_mismatches0, referral_obligation_mismatches0, referral_payment_reviews0. Ни raw rows, ни user IDs не выводились.

## S3 — owner bootstrap и Telegram/native

Владелец утвердил bootstrap только своего Global_admin, остальные ADMIN/pilot списки пусты. На Windows создан приватный JSON вне всех Git checkouts и открыт Блокнот; требуется числовой owner ID, подтверждение уже настроенного test bot и ready flag. На последней проверке файл не был заполнен. Права не назначались, legacy ADMIN не импортировались автоматически. [Owner-only helper](../../../../scripts/test-vds/bootstrap-approved-owner.py) использует договорный bootstrap/import, требует существующую незаблокированную verified identity, не создаёт users/identities/wallets и не выводит ID.

После валидного private input координатор проверяет owner identity, выполняет repeat-safe bootstrap единственного owner и private pilot policy с пустым roster, recreates необходимые containers с конфигурацией. Отсутствие остальных аккаунтов не блокирует это. Если owner identity отсутствует, фиксируется конкретный prerequisite; phantom account запрещён. До подтверждения test bot он не запускался и Telegram API не вызывался.

Actual client versions/accounts и native scope отсутствуют. LX01–LX12 **все NOT_RUN**, native execution отдельно не разрешён. Текущий reply launch остаётся fail-closed кодовым gate; исправление текста не реализует однокликовый вход и не заменяет native evidence. Signed/synthetic login bypass на VDS не использовался. Multi-user revoke, outage, API06/API139 authenticated scenarios BLOCKED до реальных участников/согласованного scope.

## S4 — real DNS, HTTPS и практический anonymous UI

Из Windows оба DNS A=103.65.231.24. В существующий единственный Caddy site добавлен только exact admin origin; config validation PASS, reload PASS. Оба origins направлены к одному backend/БД. Direct TLS без proxy/исключений доверяет Let’s Encrypt YE2: user certificate до2027-02-27, admin до2027-03-02. Оба root и health200; GET session401. Wallet/profile без credentials401; user→admin capabilities403, admin anonymous capabilities401; user admin.js404, admin admin.js200; foreign Origin403. Нет вывода account/admin data.

Реальный local Chrome, strict TLS, без SDK injection/route mock/login bypass: обе поверхности320/360/390/430/1280,10 screenshots, pageerrors0, failed requests0, horizontal overflow0. Проверены доступные anonymous navigation user home→studio→catalogue и admin home→access→roster; закрытые действия остаются disabled. Визуально просмотрены minimum-width screenshots. Этот результат не подтверждает authenticated loading/empty/data/revoke/outage states, Telegram safe areas/BackButton или полный design/native acceptance.

| Width | User screenshot | Admin screenshot |
|---|---|---|
|320|[user-320](evidence/windows-local/user-320.png)|[admin-320](evidence/windows-local/admin-320.png)|
|360|[user-360](evidence/windows-local/user-360.png)|[admin-360](evidence/windows-local/admin-360.png)|
|390|[user-390](evidence/windows-local/user-390.png)|[admin-390](evidence/windows-local/admin-390.png)|
|430|[user-430](evidence/windows-local/user-430.png)|[admin-430](evidence/windows-local/admin-430.png)|
|1280|[user-1280](evidence/windows-local/user-1280.png)|[admin-1280](evidence/windows-local/admin-1280.png)|

## S5 — дефекты, ретесты и ограничения CI

1. SSH hostname guard не учитывал реальный FQDN. Сначала остановлен; после явного owner confirmation допускает два exact имени. Offline/identity Windows execution и AST PASS.
2. Windows stdin добавлял trailing CR; последующий нормализующий wrapper добавляет explicit exit. Ошибка зафиксирована, первый inventory не переименован в полностью успешный exit.
3. Compose run consumed operator stdin после первой scratch migration. Fixed закрытием stdin; safe повторный scratch no-op и source execution завершены с preservation checks.
4. Публичный user UI предлагал несуществующую «Открыть каталог». Исправлено только сообщение согласно текущему fail-closed gate, [commit d808](https://github.com/Burn2288/FLOW-BRIDGE-GEN/commit/d808a29a73016dd926a8f45e0ecf274822fc3bd6);4 existing JS UI tests PASS; новая exact revision реально redeployed/173 source hashes verified/10-width-origin retest PASS.

Первоначальная выдача exact deployed d808 показывала check-runs0/workflow-runs0 при enabled Actions; позднее появились запуски. Два запуска d808 завершились FAIL: [FT031 DOM UI](https://github.com/Burn2288/FLOW-BRIDGE-GEN/actions/runs/46950160803) и [R1 synthetic browser](https://github.com/Burn2288/FLOW-BRIDGE-GEN/actions/runs/46950160774). Python/PostgreSQL regression steps этих запусков прошли; отказы относятся к преждевременной проверке UI:100 setImmediate turns не гарантировали завершение WebCrypto, а фиксированные50ms не гарантировали обновление пагинации DOM. Ожидания исправлены на ограниченное wall-clock ожидание условия и появление конкретной строки/empty-state; утверждения о поведении сохранены. Ретест Windows Local:4 DOM tests PASS и153 synthetic browser assertions PASS. Это LOCAL_FIXTURE, не native/VDS proof. Файлы приложения не менялись, backend остаётся exact d808/85cd6. Новый test/tooling HEAD и его CI отдельно фиксируются в Draft119; **старый failed exact-head CI не объявляется PASS**. Самопроверка не является независимым аудитом.

Локальные проверки checkpoint:4 JS UI tests PASS; PowerShell AST PASS; новые Python helpers compile PASS;88 Markdown files checked;81 historical tasks/DAG/evidence register valid; все114 protected Git blobs совпали с hash manifest. Existing source worktree не переключался и его незакоммиченные изменения не затронуты. Remote main получен штатным fetch; локальная main ref не перемещалась согласно прямому запрету владельца.

## Все25 статусов — без повышения приёмки

| Task | Code | Strict isolated | VDS/native boundary |
|---|---|---|---|
| R1-02.01 | IMPLEMENTED_PENDING_TEST | BLOCKED | Infrastructure/anonymous evidence only; full scenario BLOCKED |
| R1-02.02 | BLOCKED | BLOCKED | Infrastructure/anonymous evidence only; full scenario BLOCKED |
| R1-02.03 | PASS | BLOCKED | Infrastructure/anonymous evidence only; full scenario BLOCKED |
| R1-02.04 | PASS | BLOCKED | Infrastructure/anonymous evidence only; full scenario BLOCKED |
| R1-02.05 | IMPLEMENTED_PENDING_TEST | BLOCKED | Infrastructure/anonymous evidence only; full scenario BLOCKED |
| R1-03.01 | PASS | PASS | Infrastructure/anonymous evidence only; full scenario BLOCKED |
| R1-03.02 | PASS | PASS | Infrastructure/anonymous evidence only; full scenario BLOCKED |
| R1-03.03 | PASS | PASS | Infrastructure/anonymous evidence only; full scenario BLOCKED |
| R1-03.04 | PASS | PASS | Infrastructure/anonymous evidence only; full scenario BLOCKED |
| R1-03.05 | PASS | PASS | Infrastructure/anonymous evidence only; full scenario BLOCKED |
| R1-04.01 | PASS | PASS | Infrastructure/anonymous evidence only; full scenario BLOCKED |
| R1-04.02 | PASS | PASS | Infrastructure/anonymous evidence only; full scenario BLOCKED |
| R1-04.03 | PASS | PASS | Infrastructure/anonymous evidence only; full scenario BLOCKED |
| R1-04.04 | PASS | PASS | Infrastructure/anonymous evidence only; full scenario BLOCKED |
| R1-04.05 | PASS | PASS | Infrastructure/anonymous evidence only; full scenario BLOCKED |
| R1-05.01 | PASS | BLOCKED | Infrastructure/anonymous evidence only; full scenario BLOCKED |
| R1-05.02 | PASS | BLOCKED | Infrastructure/anonymous evidence only; full scenario BLOCKED |
| R1-05.03 | PASS | BLOCKED | Infrastructure/anonymous evidence only; full scenario BLOCKED |
| R1-05.04 | PASS | BLOCKED | Infrastructure/anonymous evidence only; full scenario BLOCKED |
| R1-05.05 | PASS | BLOCKED | Infrastructure/anonymous evidence only; full scenario BLOCKED |
| R1-07.01 | PASS | BLOCKED | Infrastructure/anonymous evidence only; full scenario BLOCKED |
| R1-07.02 | PASS | BLOCKED | Infrastructure/anonymous evidence only; full scenario BLOCKED |
| R1-07.03 | PASS | BLOCKED | Infrastructure/anonymous evidence only; full scenario BLOCKED |
| R1-07.04 | PASS | BLOCKED | Infrastructure/anonymous evidence only; full scenario BLOCKED |
| R1-07.05 | PASS | BLOCKED | Infrastructure/anonymous evidence only; full scenario BLOCKED |

Denominator25, code22/25, strict isolated10/25 сохранены. R1-03/04 isolated PASS не переименованы в полную VDS/native приёмку. Все12 external conditions сохраняются. Следующий пакет/R1-06/R1-08 не начат; merge, production, реальные платежи/платные генерации/массовые рассылки, STANDARD/HIGH_PRODUCTION не выполнялись.

Оставшиеся входы: заполненный private owner JSON; затем реальные test actors/client versions и отдельно согласованный native scope. Дополнительно необходимы exact-head CI checks и независимый аудит. Сейчас **PARTIAL_WITH_EXPLICIT_BLOCKER**, не READY_FOR_VDS_QUALIFICATION_AUDIT и не VDS_READY_WITH_NATIVE_GATE.

## Постоянное распоряжение об автономности — 02.12.2026

[Распоряжение владельца](../sources/OWNER_AUTONOMOUS_ENGINEERING_ORDER.md) сохранено в текущих AGENTS.md/CONTRIBUTING.md без изменения frozen contracts. Обычные операции тестового VDS, исправления, испытания, применимые CI и публикация в Draft119 выполняются без повторных owner confirmations; необходимые отсутствующие реальные данные не выдумываются. Отдельные разрешения на продуктовые изменения, merge, финансовые/платные/массовые операции, иные среды и несогласованные внешние эксперименты сохраняются. Режим не является приёмкой и не разрешает LX01–LX12 автоматически.
