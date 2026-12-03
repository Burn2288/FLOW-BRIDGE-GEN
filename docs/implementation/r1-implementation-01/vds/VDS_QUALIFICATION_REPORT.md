# R1-IMPLEMENTATION-01-VDS-QUALIFICATION — единый отчёт Windows Local

> Исторический checkpoint d392/e3ee ниже сохранён. После нового распоряжения владельца
> native scope разрешён; актуальный runtime 7051041 и последующие исправления/CI
> описаны в [NATIVE_CLOSURE_REPORT.md](NATIVE_CLOSURE_REPORT.md). Ранее записанное
> отсутствие разрешения на native больше не является блокировкой. Статусы приёмки
> 22/25 code и 10/25 strict isolated не повышены.

`[Burn2288 #8 | MASTER #25 | AD-02] — VDS qualification — FUNCTIONAL_TEST`.

**VDS_READY_WITH_NATIVE_GATE.** Тестовый полигон квалифицирован в доступном инфраструктурном scope: owner-only bootstrap выполнен, все сервисы работают, backup/restore/upgrade/ACL/HTTPS и anonymous UI проверены. Первым развёрнут согласованный c049/71fef, затем d808 с исправленной подсказкой; текущая exact revision d392/2abb1 включает исправления UI-тестов и OP01. CI текущего runtime:45/45 push runs и102/102 checks PASS. Это готовность тестового VDS с явным native gate, не приёмка всего R1: signed reply launch остаётся fail-closed кодовым пробелом, authenticated multi-user и LX01–LX12 не выполнены. Code22/25 и strict isolated10/25 не повышены; независимый аудит впереди.

## Ревизии и границы доказательства

| Поле | Факт |
|---|---|
| Initial runtime, действительно развёрнут и проверен | c04968956aa3e42665e9ed957be6b53bc53b91ba / 71fefacd9bd0f4c47ef1194c0465c69239ee868a |
| Текущий deployed bot/worker/backend HEAD | `d392088e62dd5225c26ef1e40093acca4a069c45` |
| Текущий deployed bot/worker/backend TREE | `2abb129eaa4a29a9bd2a520e729e81bf256040b1` |
| Текущий работающий image | `sha256:44f518cf543e02ac1847bf304a126d84317f289fb0e3d469acdf893fb27886f3` |
| Attestation | Архив exact Git HEAD/TREE проверен SHA256 после SCP; все173 source/asset/dependency файла совпали внутри каждого из3 работающих app containers; module paths соответствуют /app/src и /app/miniapp; code bind mounts отсутствуют |
| Исходный серверный checkout | main 2f57ef2 / 022df97, clean; это не доказательство ревизии старых образов |
| Tooling/report HEAD | Коммит доказательств после d392; не выдаётся за deployed revision |
| main / freeze / historical | main2f57ef2, freeze7109847, исторические81/81 и protected Git blobs сохранены; merge не выполнялся |
| Критерии первого пакета | Code22/25; strict isolated10/25; без повышения |

[Runtime evidence](evidence/windows-local/runtime-checks.json), [owner bootstrap/runtime evidence](evidence/windows-local/owner-bootstrap-runtime.json), [exact deployed CI](evidence/windows-local/deployed-ci-checks.json), [HTTP/TLS/browser evidence](evidence/windows-local/public-checks.json), [точные операторские команды](../../../../scripts/test-vds/qualification-20261202/README.md). Старый cloud-отчёт остаётся доступен [на immutable8c677](https://github.com/Burn2288/FLOW-BRIDGE-GEN/blob/8c6776f2e0574a9c63138ebac6ea20d1f5e78593/docs/implementation/r1-implementation-01/vds/VDS_QUALIFICATION_REPORT.md); его NOT_RUN описывают прежний executor.

## S1 — доступ, sandbox binding и deployment

Windows10.0.19045. Незакоммиченные изменения существующего source checkout сохранены на месте; работа идёт в отдельном worktree. Offline preflight PASS. Первый `whoami; hostname` вернул root и vps45293.virterion.net при совпавшем independently verified ED25519 fingerprint. Исходная проверка exact short-name корректно остановила продолжение. Владелец отдельно подтвердил этот exact FQDN; script допускает только short-name и подтверждённое полное имя. Повторный gate TARGET=CONFIRMED. Host-key/TLS validation и запреты forwarding/password fallback сохранены; ключ не читался/не переносился.

Read-only inventory: Ubuntu24.04, kernel6.8.0-139-generic,1CPU,983544KiB RAM,2097148KiB swap; initial свободно11075780KiB на root. Docker29.10.1, Compose5.8.1, Caddy2.11.9. Подтверждены project path и labels flowbridge-vds-test, volumes pgdata/audio/catalogue, фактическое совпадение DB endpoint/имени/runtime credentials у трёх клиентов. PostgreSQL16.15 только внутри Docker; backend только127.0.0.1:8091; public22/80/443. На хосте нет pg tools; dump/restore выполнялись инструментами DB container. Другие проекты и DNS не изменялись.

Применены существующие Compose-файлы с небольшим image override; новый framework не создавался. Images собирались последовательно. Bot/worker/backend работают на одном exact d392 image, PostgreSQL сохранён. Bot/worker/db healthy, backend HTTP health200; restart counts0, traceback/process_stopped/TelegramConflict0. Старые pre-065 writers не запускать против новой authority schema.

## S2 — backup, isolated restore, migration и ACL

Все bot/worker/miniapp writers остановлены перед backup. Проверено отсутствие других DB client connections; project systemd writers/root cron не обнаружены. Приватно сохранены DB custom dump, media/catalogue, .env, Compose и Caddy config. Каталог0700, секретные файлы0600. Ни один dump/credential/roster не включён в Git.

Отдельная isolated restore DB восстановлена без перезаписи источника. Совпали отпечатки всех75 baseline таблиц; dump/media archives прошли SHA256 verification. Media реально извлечены в отдельный private путь: совпали SHA256 обоих catalogue files; audio files0. Empty audio означает отсутствие media-файлов для этого набора, не проверку воспроизведения.

Manifest до upgrade67 файлов: все names/checksums совпали с кандидатом, неизвестных migrations нет. Additive065/066/067 сначала применены к restored DB, затем к source sandbox, итог70. Все74 старые таблицы данных побайтно эквивалентны по bounded aggregate rowset fingerprint; schema_migrations отдельно изменился ожидаемым добавлением3 строк. Upgraded source равен upgraded restore. После анонимных HTTP проверок совпали все таблицы. Это upgrade существующей populated DB, не пересоздание пустой среды. MD5 rowset fingerprints — equality diagnostic; целостность backup отдельно проверена SHA256.

Runtime principal установлен из фактической конфигурации, не является superuser/owner и не наследует migration owner; CREATE schema отсутствует. Effective ACL запрещает private receipts SELECT/DML, direct authority/admission/history writes, audit TRUNCATE и старые mutation helpers; текущие helpers EXECUTE разрешены. На isolated upgraded copy5 реальных denied SQL probes отклонены InsufficientPrivilege и полностью откатаны; lock helpers исполняются. На source выполнены effective-privilege checks без probe-записей. **Pre067 receipts0**: реальный replay/503/reconciliation не применим к имеющимся данным, не заявлен как исполненный сценарий. Никаких snapshots/receipts не выдумано.

Существующий `reconciliation.read_report` выполнен под фактическим runtime principal в repeatable-read READ ONLY транзакции: wallet_mismatches0, funding_mismatches0, referral_obligation_mismatches0, referral_payment_reviews0. Ни raw rows, ни user IDs не выводились.

## S3 — owner bootstrap и Telegram/native

Владелец передал числовой ID в private owner JSON и отдельно явно подтвердил test bot/готовность файла. Проверена существующая незаблокированная identity, затем [owner-only helper](../../../../scripts/test-vds/bootstrap-approved-owner.py) выполнил договорный bootstrap/import: active ADMIN1, pilots0, protected owner=True, capabilities5. Повторные bootstrap/import — no-op; users/identities/wallets не создавались. Приватный pre-bootstrap dump сохранён. В source изменились ровно4 ожидаемые таблицы: r1_authority_state, r1_admin_members, http_admin_role_events, r1_pilot_state; все остальные таблицы остались прежними. Global_admin записан только в private env, ACCESS_MODE=private. Дополнительные ADMIN/pilot accounts для bootstrap не потребовались.

После bootstrap успешно проверены actual runtime capabilities и сохранение authority после recreate. На отдельной restored DB с тем же утверждённым owner все6 protected-owner probes отклонены и откатаны: removal state/member, block user/delete identity, revoke-role event и штатный mutation helper. Source эти probes не затрагивали; реальный владелец не отзывался.

Read-only Telegram getMe/getWebhookInfo подтвердили configured token↔bot ID/username; публично сохранён только hash binding. Webhook отсутствует, pending updates0. Перед стартом проверены5 очередей: unsettled jobs/progress/broadcasts/deliveries/music — все0. Отключены payments/generation/topups, live music, auto catalogue refresh и provider pilots. После этого bot/worker/backend действительно запущены; health и actual owner authority проверены повторно. Никаких LX taps, signed-proof extraction, synthetic public login или owner messages координатор не выполнял.

Actual client versions/accounts и native scope отсутствуют. LX01–LX12 **все NOT_RUN**, native execution отдельно не разрешён. Текущий reply launch остаётся fail-closed кодовым gate; исправление текста не реализует однокликовый вход и не заменяет native evidence. Signed/synthetic login bypass на VDS не использовался. Multi-user revoke, outage, API06/API139 authenticated scenarios BLOCKED до реальных участников/согласованного scope.

Перед финальным d392 cutover снова остановлены3 writers, сохранены private DB/config backup, выполнены idempotent migrate/actual ACL: manifest70→70, новые migrations0, fingerprints всех таблиц совпали до/после. Затем recreated3 app containers; source hashes173/173 проверены в каждом, code bind mounts отсутствуют. Финансовая read-only диагностика после запуска: все4 mismatch/review counters0.

## S4 — real DNS, HTTPS и практический anonymous UI

Из Windows оба DNS A=103.65.231.24. В существующий единственный Caddy site добавлен только exact admin origin; config validation PASS, reload PASS. Оба origins направлены к одному backend/БД. Direct TLS без proxy/исключений доверяет Let’s Encrypt YE2: user certificate до2027-02-27, admin до2027-03-02. Оба root и health200; GET session401. Wallet/profile без credentials401; user→admin capabilities403, admin anonymous capabilities401; user admin.js404, admin admin.js200; foreign Origin403. Нет вывода account/admin data.

Реальный local Chrome, strict TLS, без SDK injection/route mock/login bypass: обе поверхности320/360/390/430/1280,10 screenshots, pageerrors0, failed requests0, horizontal overflow0. Проверены доступные anonymous navigation user home→studio→catalogue и admin home→access→roster; закрытые действия остаются disabled. Матрица повторена после owner bootstrap и final d392 cutover; визуально просмотрены minimum-width/desktop screenshots. Этот результат не подтверждает authenticated loading/empty/data/revoke/outage states, Telegram safe areas/BackButton или полный design/native acceptance.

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

История CI сохранена: d808 первоначально имел3 FAIL (два timing failures UI и OP01, ожидавший старый /miniapp recovery hint). На9c90 первые два исправлены; OP01 всё ещё44/45. В d392 обновлена существующая OP01 проверка под действующий fail-closed текст и добавлена проверка отсутствия session token без proof; условие допуска не ослаблено. Linux OP01 ретест:3 passed; R1/FT031, shared HTTP/PG и остальные применимые workflow runs прошли.

**Final exact deployed d392:45/45 push workflow runs PASS,102/102 GitHub checks PASS,0 pending/0 non-PASS** (включены pull_request и push checks, обе страницы API). [CI evidence](evidence/windows-local/deployed-ci-checks.json); [R1](https://github.com/Burn2288/FLOW-BRIDGE-GEN/actions/runs/46958347416), [OP01](https://github.com/Burn2288/FLOW-BRIDGE-GEN/actions/runs/46958347269), [S2](https://github.com/Burn2288/FLOW-BRIDGE-GEN/actions/runs/46958347479), [composite](https://github.com/Burn2288/FLOW-BRIDGE-GEN/actions/runs/46958347427). Code и миграции приложения после d808 не менялись; изменены тесты/операционные правила. Failed CI старого SHA не переименован в PASS. Self-check не является независимым аудитом. Последующий report/tooling SHA и его CI отдельно указываются в PR119.

ML01 attempt1 остановился между завершённым setup и ещё не начавшейся установкой пакетов более чем на12 минут, без активного шага. Этот единственный run отменён и повторён на том же SHA; attempt2 PASS. Успешные44 workflow заново не запускались. Исторический cancelled attempt не объявлен PASS;102/102 — текущие latest check runs после успешного retry.

Локальные проверки checkpoint:4 JS UI tests PASS; PowerShell AST PASS; новые Python helpers compile PASS;88 Markdown files checked;81 historical tasks/DAG/evidence register valid; все114 protected Git blobs совпали с hash manifest. Existing source worktree не переключался и его незакоммиченные изменения не затронуты. Remote main получен штатным fetch; локальная main ref не перемещалась согласно прямому запрету владельца.

## Все25 статусов — без повышения приёмки

| Task | Code | Strict isolated | VDS/native boundary |
|---|---|---|---|
| R1-02.01 | IMPLEMENTED_PENDING_TEST | BLOCKED | Infrastructure + owner-only runtime evidence; full multi-user/native scenario BLOCKED |
| R1-02.02 | BLOCKED | BLOCKED | Infrastructure + owner-only runtime evidence; full multi-user/native scenario BLOCKED |
| R1-02.03 | PASS | BLOCKED | Infrastructure + owner-only runtime evidence; full multi-user/native scenario BLOCKED |
| R1-02.04 | PASS | BLOCKED | Infrastructure + owner-only runtime evidence; full multi-user/native scenario BLOCKED |
| R1-02.05 | IMPLEMENTED_PENDING_TEST | BLOCKED | Infrastructure + owner-only runtime evidence; full multi-user/native scenario BLOCKED |
| R1-03.01 | PASS | PASS | Infrastructure + owner-only runtime evidence; full multi-user/native scenario BLOCKED |
| R1-03.02 | PASS | PASS | Infrastructure + owner-only runtime evidence; full multi-user/native scenario BLOCKED |
| R1-03.03 | PASS | PASS | Infrastructure + owner-only runtime evidence; full multi-user/native scenario BLOCKED |
| R1-03.04 | PASS | PASS | Infrastructure + owner-only runtime evidence; full multi-user/native scenario BLOCKED |
| R1-03.05 | PASS | PASS | Infrastructure + owner-only runtime evidence; full multi-user/native scenario BLOCKED |
| R1-04.01 | PASS | PASS | Infrastructure + owner-only runtime evidence; full multi-user/native scenario BLOCKED |
| R1-04.02 | PASS | PASS | Infrastructure + owner-only runtime evidence; full multi-user/native scenario BLOCKED |
| R1-04.03 | PASS | PASS | Infrastructure + owner-only runtime evidence; full multi-user/native scenario BLOCKED |
| R1-04.04 | PASS | PASS | Infrastructure + owner-only runtime evidence; full multi-user/native scenario BLOCKED |
| R1-04.05 | PASS | PASS | Infrastructure + owner-only runtime evidence; full multi-user/native scenario BLOCKED |
| R1-05.01 | PASS | BLOCKED | Infrastructure + owner-only runtime evidence; full multi-user/native scenario BLOCKED |
| R1-05.02 | PASS | BLOCKED | Infrastructure + owner-only runtime evidence; full multi-user/native scenario BLOCKED |
| R1-05.03 | PASS | BLOCKED | Infrastructure + owner-only runtime evidence; full multi-user/native scenario BLOCKED |
| R1-05.04 | PASS | BLOCKED | Infrastructure + owner-only runtime evidence; full multi-user/native scenario BLOCKED |
| R1-05.05 | PASS | BLOCKED | Infrastructure + owner-only runtime evidence; full multi-user/native scenario BLOCKED |
| R1-07.01 | PASS | BLOCKED | Infrastructure + owner-only runtime evidence; full multi-user/native scenario BLOCKED |
| R1-07.02 | PASS | BLOCKED | Infrastructure + owner-only runtime evidence; full multi-user/native scenario BLOCKED |
| R1-07.03 | PASS | BLOCKED | Infrastructure + owner-only runtime evidence; full multi-user/native scenario BLOCKED |
| R1-07.04 | PASS | BLOCKED | Infrastructure + owner-only runtime evidence; full multi-user/native scenario BLOCKED |
| R1-07.05 | PASS | BLOCKED | Infrastructure + owner-only runtime evidence; full multi-user/native scenario BLOCKED |

Denominator25, code22/25, strict isolated10/25 сохранены. R1-03/04 isolated PASS не переименованы в полную VDS/native приёмку. Все12 external conditions сохраняются. Следующий пакет/R1-06/R1-08 не начат; merge, production, реальные платежи/платные генерации/массовые рассылки, STANDARD/HIGH_PRODUCTION не выполнялись.

Оставшиеся входы: реальные B/C/D/E test actors и client versions для отдельно согласованного native scope. Signed reply launch остаётся известным кодовым gate; исправление требования one-click или обход авторизации не разрешены. Multi-user revoke/outage/API06/API139 и LX01–LX12 не объявлены PASS. Тестовый VDS — **VDS_READY_WITH_NATIVE_GATE**, полный R1 — PARTIAL_WITH_EXTERNAL_GATES; далее нужен независимый аудит и отдельно согласованный native scope. Owner JSON больше не является блокировкой.

## Постоянное распоряжение об автономности — 02.12.2026

[Распоряжение владельца](../sources/OWNER_AUTONOMOUS_ENGINEERING_ORDER.md) сохранено в текущих AGENTS.md/CONTRIBUTING.md без изменения frozen contracts. Обычные операции тестового VDS, исправления, испытания, применимые CI и публикация в Draft119 выполняются без повторных owner confirmations; необходимые отсутствующие реальные данные не выдумываются. Отдельные разрешения на продуктовые изменения, merge, финансовые/платные/массовые операции, иные среды и несогласованные внешние эксперименты сохраняются. Режим не является приёмкой и не разрешает LX01–LX12 автоматически.
