# R1-IMPLEMENTATION-01-CORRECTION-R1 — инженерный отчёт

**READY_FOR_CORRECTION_AUDIT_WITH_NATIVE_GATE.** I01-D09 исправлен в изолированном кандидате: pending-admin отзывается через API139 до регистрации. Инженерно подтверждены **10/25 строгих подзадач (40%)** и **22/25 кодовых критериев (88%)**. Это самопроверка исполнителей, не независимое аудиторское заключение и не приёмка всего первого пакета. Native gate остаётся открытым. Результат окончательно передаётся только после наблюдения применимых exact-head CI; актуальные результаты и HEAD/TREE находятся в [Draft PR119](https://github.com/Burn2288/FLOW-BRIDGE-GEN/pull/119).

Основание — [полное распоряжение](../sources/OWNER_CORRECTION_R1_ORDER.txt), SHA-256 `50f855cbabc6588a4a81f0ae971c16fdd55b5c6debd28d61a21f6872b42f7311`. Главный аудитор отдельно утвердил API139; это закрытие существующего R1-D01/I01-D09, не новое продуктовое требование.

## Ревизии и сохранность

Baseline HEAD `87a40548ad196b32c74ae7d2f95f523c61d3280a`, TREE `6becb569bac8197bb8d88ec06236ccc135feb550`. Коррекция продолжается в dev/r1-implementation-01 / Draft119. Main при старте и подготовке: `2f57ef221f765a61ee13f725582d05451b282b1a`, TREE `022df97bd738a50597f156d227d815de3ee617fc`. Frozen Draft118: HEAD `71098478c252841f37e304ebec866be21c4eb4df`, TREE `feff76b8e7c669d04efc58c74d519af505c9b208`; frozen directory не изменён.

[114 baseline SHA-256](CORRECTION_BASELINE_SHA256SUMS) проверены: исходные112 immutable files и принятые065/066. Исторические001–064, checksum,81/81 и completed_level не переписаны. Структура26 основных задач/130 подзадач и DAG сохранены. HEAD/TREE итоговой публикации фиксируются в PR metadata, чтобы не создавать самоссылочный Git SHA.

## Координация S1–S5

| Поток | Единственный writer / состав | Итог |
|---|---|---|
| S1 Auth | i1_auth: NATIVE_LAUNCH_REQUEST.md вROOT | A/B/C/D/E исправлены; все LX01–LX12 NOT_RUN;13 synthetic session/HTTP checks PASS. Кодовые2/5,строгие0/5 |
| S2 Authority/admission | i1_authority: отдельный worktree r1-correction-authority; backend/domain/ACL/067/new tests | API06/API139,исторически точный Member/Membership,current guards,race,upgrade. Собственные19 новых tests PASS; расширенная PG группа73 PASS. Кодовые10/10,строгие10/10 |
| S3 Telegram | i1_telegram: новый test_r1_correction_telegram.py вROOT |5 integration cases вошли в единый успешный прогон: pending first login,revoke старых callbacks/session,restart/import,outage,сохранность непустой истории. Кодовые5/5,строгие0/5 из-за native dependency |
| S4 Frontend | i1_frontend: worktree r1-correction-frontend,затем ограниченная доработка трёх файлов вROOT |153 mock browser assertions и29 real HTTP/PG assertions PASS. Кодовые5/5,строгие0/5 из-за native dependency |
| S5 Integration | root: OpenAPI,контрактная дельта,CI,старый upgrade fixture,реестр/отчёт/evidence | Один кандидат;140 интегрированных tests PASS,14 register checks,114 hashes; exact-head CI и окончательные ссылки вPR119. Это горизонтальная проверка,не шестая родительская задача |

Общий исходный SHA87a4054; shared files имели одного writer. Зарезервирована только `067_r1_authority_member_receipts.sql`. Две существующие R1 migrations и frozen документы не изменялись. Все потоки завершены; их результаты собраны root,а не выданы за независимый аудит.

## Контракт и поведение

[API139 v1.0 / BC02 / DM06 / DM07 / A04,A07,A08 / acceptance](API139_V1.md). API06 UUID route сохранён; pending без user UUID использует выделенный API139 с canonical Telegram ID. Оба transport routes нормализуют target в одну Telegram identity и вызывают mutate_admin. Нет второй authority,phantom identities или кошельков. API01–API138 не перенумерованы.

Новая additive067 сохраняет исходный Member для команды. Fingerprint включает actor,target,enabled,expected_revision и trimmed reason. Current ADMIN проверяется до replay; authority lock удерживается до commit. Cross-route replay возвращает исходный Member без второго изменения/audit,даже после first login/materialization/regrant/изменения roster. У старого снимка user_id=null не заменяется сегодняшним UUID. Revoked actor не получает результат старого receipt. Валидация,owner403,unknown404,CAS409,outage503 и обе последовательности first login/revoke проверены.

В зависимом BC03 воспроизведён тот же дефект API08/09: grant→revoke→replay grant раньше возвращал active=false из текущей строки. Он исправлен отдельным private Membership receipt той же минимальной067-дельты. Допуск,policy,DTO и маршруты не менялись. Runtime получает только EXECUTE wrappers; прямые DML/SELECT/TRUNCATE private receipts и revision-only helper EXECUTE закрыты. Проверены фактический динамический runtime principal,закреплённый search_path и попытка pg_temp shadowing.

Административная оболочка различает pending/active/revoked/protected. Pending направляется в API139,materialized — в API06. Сохраняются review/reason/revision/key,conflict/error/unknown outcome reconciliation. Успех не показывается до backend confirmation. При визуальной проверке убран stale success предыдущей операции: новое review явно показывает «команда ещё не отправлена». Protected owner недоступен для отзыва.

## Проверки и evidence

| Проверка | Наблюдавшийся результат / scope |
|---|---|
| Единый targeted integration |140 PASS,0 FAIL/ERROR/SKIP,60.85s: authority,HTTP,API139,Telegram,session isolation,admission,financial regression,runtime role,provision,OpenAPI. Python/schema HEAD `1a635fe7fc3a91c5e0fdc736aaee4939a30ec486`,TREE `694ce9325d68815b52c15fbbee81bada2d10afbb`; далее менялись review status/его browser assertions и evidence/docs |
| S2 exact correction suite |19 PASS после усиления upgrade fixture для обоих доменов; broad73 PASS включает прежние authority/admission/privilege/trusted lock,финансовые music и backup cases. Группы пересекаются и не суммируются |
| Synthetic browser |153 PASS: прежние semantic assertions сохранены,pending disabled expectation заменён утверждённым API139; дополнены review/confirm/delayed success/conflict/unknown/retry/protected и очистка старого success |
| Real loopback HTTP + disposable PG browser |29 PASS на финальных frontend files; только Telegram SDK/fixture identity синтетические,backend/routes/CAS/revoke/receipts настоящие. [Редактированный результат](evidence/http-browser-result.json) содержит только методы/пути/status,без proof/bearer |
| Documentation |81 Markdown files,81 historical task records структурно проверены,14 register unit tests PASS;114 baseline SHA-256 совпадают |
| Exact-head CI | Все применимые profiles повторяются на публикуемом HEAD; run URLs,итоговые счётчики и artifact digest фиксируются вPR119 после наблюдения. Failures/cancellations не считаются PASS и не исключаются из истории |

[Pending revoke: review до отправки](evidence/pending-revoke-review.png) и [подтверждённый revoked](evidence/pending-revoked.png) получены через real HTTP/PG и просмотрены. Все IDs100/101/103 и значения синтетические. Это не native Telegram evidence. Финальный CI повторяет браузерные проверки и публикует screenshots/results на exact HEAD.

Воспроизведение: существующий disposable DSN guard,`python -m pytest` с новым API139/Telegram и сохранёнными регрессиями; `node miniapp/frontend/tests/shell.spec.cjs`; fresh `python verification/r1_http_fixture.py` и `node miniapp/frontend/tests/http-pg.spec.cjs`. CI устанавливает обязательные ffmpeg/PG client без optional recommends; тесты не удалялись и security guards не ослаблялись.

### Надёжный запуск exact-head CI

На первых опубликованных SHA76b0834 и4d8139a наблюдался только push-run Documentation; PR profiles не появились после push,reopen Draft и одного пустого synchronize-коммита. Эти промежуточные коммиты и события сохранены,их неполные checks не объявляются полным PASS. В44 существующих workflow добавлен fallback push только для dev/r1-implementation-01. Прежние pull_request/workflow_dispatch и отдельные branch filters сохранены; jobs,permissions и шаги идентичны,кроме явного SHA fallback `pull_request.head.sha || github.sha` для checkout/artifact names. Это проверено сравнением44 job bodies. Настройки репозитория не менялись.

Для этой main-target ветки применимы45 разных workflow:42 исходных PR-only,AU02,FT006 иDocumentation. Специальный IN19 workflow ограничен другой base-веткой и не изменён; seeded IN19 regression по-прежнему входит вTQ01. Предыдущие46 запусков включали два Documentation (push+PR); push fallback проверяет тот же набор без обязательного дублирования Documentation. Все фактические новые run/check counts приводятся вPR119; отсутствие/FAIL/SKIP не исключаются из принятого набора.25 подзадач и12 native cases сохраняют собственные знаменатели.

## Приёмка всех25 подзадач

| Подзадача | Код | Строгий статус | Основание / gate |
|---|---|---|---|
| R1-02.01 | IMPLEMENTED_PENDING_TEST | BLOCKED | NATIVE_LX01_LX12 |
| R1-02.02 | BLOCKED | BLOCKED | NATIVE_LX01_LX12 |
| R1-02.03 | PASS | BLOCKED | NATIVE_LX01_LX12 |
| R1-02.04 | PASS | BLOCKED | NATIVE_LX01_LX12 |
| R1-02.05 | IMPLEMENTED_PENDING_TEST | BLOCKED | NATIVE_LX01_LX12 |
| R1-03.01 | PASS | PASS | API139/domain/upgrade/owner proof |
| R1-03.02 | PASS | PASS | API139/domain/upgrade/owner proof |
| R1-03.03 | PASS | PASS | API139/domain/upgrade/owner proof |
| R1-03.04 | PASS | PASS | API139/domain/upgrade/owner proof |
| R1-03.05 | PASS | PASS | API139/domain/upgrade/owner proof |
| R1-04.01 | PASS | PASS | Admission/current guards/UI/cross-client proof |
| R1-04.02 | PASS | PASS | Admission/current guards/UI/cross-client proof |
| R1-04.03 | PASS | PASS | Admission/current guards/UI/cross-client proof |
| R1-04.04 | PASS | PASS | Admission/current guards/UI/cross-client proof |
| R1-04.05 | PASS | PASS | Admission/current guards/UI/cross-client proof |
| R1-05.01 | PASS | BLOCKED | R1-02.05 mandatory predecessor |
| R1-05.02 | PASS | BLOCKED | R1-02.05 mandatory predecessor |
| R1-05.03 | PASS | BLOCKED | R1-02.05 mandatory predecessor |
| R1-05.04 | PASS | BLOCKED | R1-02.05 mandatory predecessor |
| R1-05.05 | PASS | BLOCKED | R1-02.05 mandatory predecessor |
| R1-07.01 | PASS | BLOCKED | R1-02.05 mandatory predecessor |
| R1-07.02 | PASS | BLOCKED | R1-02.05 mandatory predecessor |
| R1-07.03 | PASS | BLOCKED | R1-02.05 mandatory predecessor |
| R1-07.04 | PASS | BLOCKED | R1-02.05 mandatory predecessor |
| R1-07.05 | PASS | BLOCKED | R1-02.05 mandatory predecessor |

[Execution register](../EXECUTION_REGISTER.json) сохраняет все критерии и зависимости. R1-03:5/5(100%);R1-04:5/5(100%);R1-02:0/5;R1-05:0/5;R1-07:0/5. Итого10/25(40%),код22/25(88%). Ни blocked native cases,ни mandatory predecessors не исключены из знаменателя. Это изолированная инженерная проверка,не main merge/новая глобальная приёмка.

## Ограничения upgrade и внешние условия

Старые pre067 receipts не содержат исходный DTO/expected_revision. Они сохраняются без backfill; такой key fail-closed503 AUTHORITY_UNAVAILABLE без новой мутации. Это явная граница будущего upgrade/reconciliation,не успешный исторический replay. Историю нельзя восстановить из сегодняшнего roster. Реального R1 cutover наVDS здесь не было; наличие таких ключей в будущей целевой БД проверяется до cutover. Неизвестный исход не разрешает слепой повтор side effect с новым key.

067 намеренно заменяет старые runtime helper grants. HTTP API06 clients совместимы; старый backend binary до067 после fence не является допустимым writer. Будущий оператор останавливает старые writers и применяет owner-only ACL к реальному runtime principal. Откат — только к совместимому067 reader/writer,без удаления receipts/audit и без возврата broad grants. НаVDS это не выполнялось.

Все F04-EXT-01–12 сохранены. Immediate gate EXT08/EXT10 иR1-02.01/.02/.05: отдельное явное разрешение LX01–LX12,согласованная среда/HTTPS origins,приватные accounts A–E и actual client versions. [Исправленный запрос](../NATIVE_LAUNCH_REQUEST.md) использует A Global_admin,B ordinary ADMIN,C/D два тестировщика,E недопущенный; фактические ID/версии/доступы не выдуманы. Все LX01–LX12 NOT_RUN. Локальный HTTP/browser fixture не подтверждает native launch.

Actual owner/approved roster,FX/test targets,ключи/placement+recovery,VDS/DNS/HTTPS/cutover lineage остаются обязательными на соответствующих этапах. Секреты не запрашиваются все заранее: безопасная передача — согласованный приватный канал или непосредственная защищённая конфигурация; вGitHub только aliases/redacted evidence. Независимая от этих входов коррекция API139 и регрессия завершены.

MERGE_AUTHORIZED=NO;VDS_MODIFICATION_AUTHORIZED=NO;LAUNCH_EXPERIMENT_AUTHORIZED=NO;STANDARD_AUTHORIZED=NO;HIGH_PRODUCTION_AUTHORIZED=NO. Historical81/81,completed_level и main сохранены. R1-06/R1-08/следующие пакеты не начинались. После передачи остановиться.

## Изменённые файлы

- `.github/workflows/admission-postgres-candidate.yml`
- `.github/workflows/admission-privilege-fixture.yml`
- `.github/workflows/admission-revocation-model.yml`
- `.github/workflows/admission-trusted-lock.yml`
- `.github/workflows/au01-handoff-candidate.yml`
- `.github/workflows/au02-handoff.yml`
- `.github/workflows/delivery-ambiguity.yml`
- `.github/workflows/ft006-integrated-smoke.yml`
- `.github/workflows/ft009-active-images.yml`
- `.github/workflows/ft011-combined-smoke.yml`
- `.github/workflows/ft012-bounded-queue.yml`
- `.github/workflows/ft012-queue-capacity.yml`
- `.github/workflows/ft013-worker-process.yml`
- `.github/workflows/ft014-boundaries.yml`
- `.github/workflows/ft015-transport.yml`
- `.github/workflows/ft016-provider-manifest.yml`
- `.github/workflows/ft017-combined.yml`
- `.github/workflows/ft018-provider-lifecycle.yml`
- `.github/workflows/ft019-capabilities.yml`
- `.github/workflows/ft020-http-image.yml`
- `.github/workflows/ft021-speech.yml`
- `.github/workflows/ft022-referrals.yml`
- `.github/workflows/ft023-combined.yml`
- `.github/workflows/ft024-backup.yml`
- `.github/workflows/ft025-music.yml`
- `.github/workflows/ft028-payment.yml`
- `.github/workflows/ft029-reconciliation.yml`
- `.github/workflows/ft030-library-integrity.yml`
- `.github/workflows/ft031-tg01-integration.yml`
- `.github/workflows/jo-functional-smoke.yml`
- `.github/workflows/jo03-projection.yml`
- `.github/workflows/ml-functional-library.yml`
- `.github/workflows/ml01-image-recovery.yml`
- `.github/workflows/ob01-timeline.yml`
- `.github/workflows/ob02-core-read-model.yml`
- `.github/workflows/op01-https-preflight.yml`
- `.github/workflows/owner-im01-ml03.yml`
- `.github/workflows/pilot-multiprocess.yml`
- `.github/workflows/private-pilot-s2.yml`
- `.github/workflows/r1-implementation-01.yml`
- `.github/workflows/rf02-policy.yml`
- `.github/workflows/sl01-consent.yml`
- `.github/workflows/test.yml`
- `.github/workflows/tq01-composite.yml`
- `docs/implementation/r1-implementation-01/EXECUTION_REGISTER.json`
- `docs/implementation/r1-implementation-01/NATIVE_LAUNCH_REQUEST.md`
- `docs/implementation/r1-implementation-01/REPORT.md`
- `docs/implementation/r1-implementation-01/corrections/API139_V1.md`
- `docs/implementation/r1-implementation-01/corrections/CORRECTION_BASELINE_SHA256SUMS`
- `docs/implementation/r1-implementation-01/corrections/CORRECTION_R1_REPORT.md`
- `docs/implementation/r1-implementation-01/corrections/evidence/http-browser-result.json`
- `docs/implementation/r1-implementation-01/corrections/evidence/pending-revoke-review.png`
- `docs/implementation/r1-implementation-01/corrections/evidence/pending-revoked.png`
- `docs/implementation/r1-implementation-01/evidence/README.md`
- `docs/implementation/r1-implementation-01/sources/OWNER_CORRECTION_R1_ORDER.txt`
- `migrations/067_r1_authority_member_receipts.sql`
- `miniapp/backend/r1_access.py`
- `miniapp/frontend/admin.js`
- `miniapp/frontend/tests/http-pg.spec.cjs`
- `miniapp/frontend/tests/shell.spec.cjs`
- `miniapp/openapi.json`
- `src/elevenbot/admin_authority.py`
- `src/elevenbot/admission_store.py`
- `src/elevenbot/r1_runtime_acl.py`
- `tests/test_openapi_viewer.py`
- `tests/test_r1_api139.py`
- `tests/test_r1_authority.py`
- `tests/test_r1_correction_telegram.py`
