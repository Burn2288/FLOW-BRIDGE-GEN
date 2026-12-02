# Первый инженерный пакет R1 — план, не разрешение

Статус **PLANNED_PENDING_OWNER_AUTHORIZATION**. Состав: **R1-02, R1-03, R1-04, R1-05, R1-07**. Документационная база PR118 сохраняется; инженерный baseline будет зафиксирован после решения владельца и актуальной сверки main. IMPLEMENTATION_AUTHORIZED=NO; программирование, миграции, эксперимент и VDS сейчас не запускались.

[26 карточек TASKLIST](TASKLIST.md) остаются полным scope R1. Первый пакет не уменьшает обязательства остальных задач и не получает новых MASTER-номеров. R1-06 и другие направления подключаются по готовности зависимостей, не объявляются завершёнными через shell или меню.

## Входные ворота

- Отдельное разрешение владельца на реализацию конкретного пакета и на выполнение R1-02 эксперимента. Утверждение продуктовых решений 9/9 не является таким разрешением.
- R1-D01/D02/D03 утверждены владельцем; применимые технические параметры согласованы главным аудитором в делегированных пределах по DECISION_PARAMETERS.json. Отдельно требуется безопасный приватный roster: Global_admin ID, обычные админы и pilot membership. Не включать эти ID/секреты в публичный Git.
- Зафиксировать актуальные HEAD/TREE, кодовые/схемные seams, одного writer общих файлов и новые migration reservations. Сверка исходной main не требует заново всей GAP-инвентаризации, только delta с принятой документационной базой.
- Native test bot/аккаунты/origins/устройства отдельно согласованы. Тестовый VDS и реальные DNS/BotFather не менять без отдельного разрешения соответствующего действия.

## Общие контракты до параллельной записи

| Контракт | Владелец единственной записи | Что фиксируется |
|---|---|---|
| Identity/session/origins | Auth writer + HTTP-интегратор | Проверяемый launch proof, TTL/replay/logout/revoke, user/admin scope, CORS/CSRF по выбранной схеме; не доверять URL user ID |
| Current authority | Authority writer | Единая ADMIN, protected Global_admin, current PostgreSQL read, fail-closed, audit/CAS и немедленный revoke на всех старых/новых routes |
| Pilot membership | Admission writer, согласует authority writer | Отдельный допуск private/public, CRUD ID, one-time import, отсутствие env resurrection, сохранение денег/работ |
| Navigation | Telegram-интегратор | Точное inline дерево, parent/page state, stale callbacks, animation identity и reply1/2; payload без секретов |
| UI shell/API errors | Frontend + HTTP-интегратор | Общие tokens, два origins/меню, loading/empty/error/disabled/retry,401/403/409/503, никакой фиктивной статистики |
| Schema/events/config | Schema-интегратор | Имена таблиц/полей/constraints/import marker и audit revision; точный Global_admin key; совместимость readers при cutover |

Один backend и БД, существующие account/session/role/admission services расширяются. Не внедрять второй каталог или кошелёк. Утверждённая политика ещё не меняет действующую D-04 authority до согласованного cutover.

## Последовательность и файловые области

| Шаг / задача | Фактические seams для будущего diff | Промежуточный результат и gate |
|---|---|---|
| F0 — контрактный freeze | docs R1, существующие auth/admin/admission DTO, miniapp/openapi.json как будущий writer | Письменные решения/назначения/точные refs. Нет программирования до разрешения |
| F1a — R1-02 experiment | [LAUNCH_EXPERIMENT](LAUNCH_EXPERIMENT.md); src/elevenbot/telegram.py, miniapp/backend/web.py и frontend/app.js — только после разрешения | Доказан безопасный reply launch либо документирован platform blocker; контрольный inline не подменяет требование |
| F1b — R1-03 authority | src/elevenbot/admin_authority.py, admin_access.py, telegram_operations.py, config.py, setup_service.py; scripts/bootstrap_http_admin.py; будущие migrations | Idempotent Global_admin, равные обычные админы, текущие DB права, audit и защита всех путей снятия/эскалации |
| F2 — R1-04 admission/admin lists | admission.py, admission_store.py, core.py, config.py; domain CRUD; будущие HTTP handlers/DTO | Подтверждённый import, tester CRUD без redeploy, отдельность от admin role, current revoke и отсутствие env resurrection |
| F3a — R1-05 Telegram | telegram.py, navigation.py, текущие welcome.png/MP4/fallback reference, tests navigation/UI | После R1-02/03: точное меню и Back,1/2 reply, проверка styles/fallback, сохранённый согласованный asset |
| F3b — R1-07 UI shell | miniapp/frontend/index.html, style.css, app.js, web.py static/origin routing | После R1-02/03: две поверхности, общие tokens и реальные auth/data states. Нет декоративного PASS отраслевых функций |
| F4 — объединение | HTTP/OpenAPI и Telegram интеграторы, общие regression suites | Один кандидат с reviewed delta и checks, актуальной документацией и честно помеченными ещё недоступными R1 разделами |

F1a и F1b могут идти независимо после freeze; отсутствие доказанного launch не оправдывает небезопасную auth-реализацию. Authority/domain работу можно готовить отдельно, но итоговый launch/UI gate нельзя принять без native proof или нового решения владельца. F2 зависит от R1-03. F3a/F3b параллельны по логике, но общий HTTP/Telegram/frontend файл меняет один интегратор. Shell принимается только как промежуточный результат, не как завершение R1-08..24.

## Миграционный порядок — проект до выбора имён и номеров

В исходном baseline67 файлов миграций, последний prefix064; новый номер сейчас не назначается. Перед реализацией перечитать manifest, зарезервировать уникальные имена и сохранить старые checksums.

1. Additive authority: protected-owner invariant, единая роль/действия, current revision и неизменяемый audit; схема должна защищать от прямого снятия роли runtime principal, не только кнопкой.
2. Одноразовый Global_admin bootstrap и утверждённый role mapping. Не выводить полный ADMIN автоматически из старых READ_ONLY_ADMIN/SUPPORT_OPERATOR/SETTINGS_OPERATOR. Повтор bootstrap/import ничего не восстанавливает после revoke; изменение .env не переносит владельца.
3. Отдельная additive pilot membership/import marker и admin CRUD, сохранение users/wallet/jobs/media. Допуск не выдаёт admin authority. Сравнить before/after списки и права в disposable upgrade.
4. Session/admin-scope дополнения только после вывода R1-02 о поддерживаемом identity proof. Никакого schema commit, рассчитанного на неподтверждённый bearer URL workaround.
5. Согласованный cutover всех readers: old Telegram AdminAccess и HTTP также используют новый guard. До подтверждения запрета stale readers не принимать immediate revoke. При authority outage — deny. Feature/config gates и compatibility strategy документируются до включения.
6. Rollback только к совместимой ревизии без удаления audit и без оживления отозванных ролей/пилота. Если обратная совместимость не доказана — удержать writes и использовать согласованный restore. Backup/restore проверяется отдельно; на VDS сейчас ничего не выполнять.

Номера и фактическое количество SQL-файлов определит schema writer по минимальному согласованному diff, а не этот план. Каждая миграция имеет upgrade test из принятой main, seed legacy roles/membership и restart/replay проверку.

## Фактический параллелизм после разрешения

- Auth/native lead: исследование R1-02 и session contract, без обещания отсутствующих платформенных возможностей.
- Authority/admission lead: R1-03→04, schema writer один; DB guards входят до интерфейсов.
- Telegram lead: R1-05 после auth/authority контрактов, получает domain patches через общего transport writer.
- Frontend lead: R1-07, получает согласованные DTO/errors и интегрирует screens; не записывает параллельно чужой app.js.
- Интегратор: единолично управляет общими web.py/OpenAPI/config/schema файлами, ревизией кандидата, merge и финальными refs. Число ролей — план, не заявление о числе запущенных исполнителей.

R1-06 может начинаться по своей зависимости R1-01 после отдельного разрешения и согласованной library DTO; его UI patch включается frontend/Telegram writers последовательно. Остальные26 задач сохраняют DAG TASKLIST. Подключение R1-08..24 не происходит автоматически из разрешения только первого пакета.

## Критерии промежуточного выхода

1. Exact SHA/TREE, законченность только пяти заявленных задач и соблюдение их критериев TASKLIST/ACCEPTANCE. Если R1-02 BLOCKED, полный first-batch PASS не выдаётся; независимые части фиксируются отдельно.
2. A/B (Global/обычный admin) равны по рабочим правам; A защищён через UI/API/runtime ACL и concurrency; C/D обычные testers, E denied. Revoke действует в двух приложениях без restart; данные/деньги сохранены.
3. Native reply launch, fresh/repeated/expired/revoked cases и negative tests из LX01–LX12 с client versions и безопасными evidence. Неподписанный ID/пересланный URL не авторизует.
4. Exact menu/Back/animation, reply1/2,320/360/390/430+Desktop, safe areas/focus/error/empty states и общая визуальная система. Неготовые отраслевые карточки явно недоступны, не демонстрируют fake backend.
5. Unit/HTTP/PostgreSQL migration/revocation/isolation tests и текущие применимые CI; критические финансовые regression guards сохранены. Схемы/config/OpenAPI/guide обновлены тем же diff, сырой initData/секреты не опубликованы.
6. Отдельный отчёт о промежуточном результате и дефектах, без нового общего R1 DONE. Общая ручная приёмка, два независимых глобальных аудита и отдельное merge approval остаются R1-26. Этот план сам по себе не разрешает merge.

Сейчас все execution outcomes **NOT_RUN**. Продуктовые решения утверждены 9/9; дальнейшее исполнение требует отдельного явного разрешения первого инженерного пакета/эксперимента и применимых внешних входов.

## Детальные основания первого batch

Подзадачи пяти parents конкретизированы в [ROADMAP](ROADMAP.md), формы/DTO/данные — через [CONTRACT_INDEX](CONTRACT_INDEX.md). Его children не расширяют разрешение: оно по-прежнему отсутствует. Полный scope26 задач сохранён, эксперимент LAUNCH_EXPERIMENT остаётся PREPARED_NOT_RUN. При детальной проверке сначала согласовать общие API/data/UX seams, затем фиксировать точные engineering refs и migration reservations, а не создавать SQL в документационном PR.

## Контроль первого пакета — DOC-FINALIZATION-03

Замкнутый набор первого пакета — 25 children родителей R1-02/03/04/05/07 и внешний документальный предшественник R1-01.05. Для этих25 узлов27 входящих рёбер:20 последовательных внутри родителей,5 межродительских внутри пакета и2 от внешнего документального предшественника R1-01.05. Все зависимости находятся внутри первого пакета либо в R1-01.05; циклов нет. R1-06 не становится частью пакета через возможность независимой подготовки.

F1a/F1b означают подготовку независимых patches после freeze. Приёмка R1-05.01 и R1-07.01 требует R1-02.05 и R1-03.05; подготовленный интерфейс не снимает native gate. R1-04.01 требует R1-03.05. Число действий авторизации — один reply tap; неопределённый платформенный результат остаётся EXTERNAL_TECHNICAL_GATE, исполнение LX01–LX12 — NOT_RUN. Все девять продуктовых решений утверждены; технические параметры согласованы только в делегированных пределах. Отсутствующие внешние значения, native proof и разрешения операций остаются gates соответствующих будущих контрактов.

Документальная проверка первого пакета подтверждает состав, разрешаемость рёбер, порядок и writer locks. Она не подтверждает launch, миграцию, право реализации, готовность среды, технический PASS или owner approval. Подробный миграционный cutover/fencing/rollback определяется единой матрицей API_CONTRACTS и DATA_MODEL, а не новым несовместимым сценарием в этом плане.

## DOC-OWNER-CLOSURE-04

Применяются [DECISIONS](DECISIONS.md) и точные статусы [DECISION_PARAMETERS.json](DECISION_PARAMETERS.json). AS_IS не становится новым решением; private IDs/roster/секреты и actual VDS/DNS/HTTPS не считаются предоставленными. Native proof остаётся внешним техническим gate: два утверждённых домена не доказывают безопасный однокликовый вход. IMPLEMENTATION_AUTHORIZED=NO; MERGE_AUTHORIZED=NO; VDS_MODIFICATION_AUTHORIZED=NO; LAUNCH_EXPERIMENT_AUTHORIZED=NO. Состав 25 children/27 входящих рёбер и пять parents сохранён; первый пакет не начат.

Основание утверждения: [исходное распоряжение владельца от 02.12.2026](sources/DOC_OWNER_CLOSURE_04.md). Документальная готовность READY_FOR_DOCUMENTATION_FREEZE_AUDIT; freeze не объявлен, Roadmap не принят до независимого аудита главного аудитора.

Остаточные внешние условия, ответственные, блокируемые задачи, этапы и безопасная передача: [реестр S4](CHANGE_MAP.md#doc-owner-closure-04--s4--реестр-остаточных-внешних-условий).
