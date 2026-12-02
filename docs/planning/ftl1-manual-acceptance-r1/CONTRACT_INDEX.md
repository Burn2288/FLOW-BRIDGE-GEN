# R1 — единая карта детальных инженерных контрактов

**DOC-OWNER-CLOSURE-04 / READY_FOR_DOCUMENTATION_FREEZE_AUDIT.** OWNER_PRODUCT_DECISIONS_APPROVED=9/9; TECHNICAL_DECISIONS_DELEGATED_TO_CHIEF_AUDITOR=YES. DOCUMENTATION_ACCEPTED=NO; ROADMAP_ACCEPTED=NO; ROADMAP_STRUCTURAL_CHECK=PASS. IMPLEMENTATION_AUTHORIZED=NO; MERGE_AUTHORIZED=NO; VDS_MODIFICATION_AUTHORIZED=NO; LAUNCH_EXPERIMENT_AUTHORIZED=NO; STANDARD_AUTHORIZED=NO; HIGH_PRODUCTION_AUTHORIZED=NO. LAUNCH_EXPERIMENT=PREPARED_NOT_RUN. Freeze объявляет главный аудитор после проверки; writers и координатор не выполняют независимую приёмку своей документации.

## Источники истины и порядок применения

1. Неизменные входы владельца и главного аудитора в `sources/` определяют обязательный scope. Оригинальный визуальный WebP — стиль, не реальные числа и не готовый интерактивный UI. Историческая приёмка81/81 и sealed отчёты сохранены.
2. [SPEC](SPEC.md) задаёт22 направления и границы. [GAP_MATRIX](GAP_MATRIX.md) сохраняет исходные64 строки без повторной полной инвентаризации. [DECISIONS](DECISIONS.md) — **единственный реестр девяти групп R1-D01–D09**, 9/9 OWNER_APPROVED_PRODUCT по [исходному распоряжению §4](sources/DOC_OWNER_CLOSURE_04.md). [182 записи](DECISION_PARAMETERS.json) отдельно классифицируют technical approval, AS_IS и внешние составляющие; ни одно согласование не заменяет факт/секрет/эксперимент/разрешение операции.
3. [TASKLIST](TASKLIST.md) владеет26 основными задачами: целью, scope, приоритетом и историческими связями. [ROADMAP](ROADMAP.md) владеет только их подзадачами и исполнительным DAG; он не второй независимый список основных задач/статусов. [TRACEABILITY](TRACEABILITY.md) связывает64 требования с контрактами, parent/child и приёмкой.
4. [API_CONTRACTS](API_CONTRACTS.md) владеет точными **предлагаемыми** HTTP methods/routes/DTO/errors; [DATA_MODEL](DATA_MODEL.md) — предлагаемыми persisted entities, типами, PK/FK/constraints/indexes и сопоставлением с существующей схемой; [BACKEND_CONTRACTS](BACKEND_CONTRACTS.md) — сервисными границами/операциями/транзакциями. Краткая таблица N10 SPEC — прежний обзор, не конкурирующее полное API. Никакой новый маршрут или таблица не объявляется существующим.
5. Предметные документы уточняют инварианты и последовательности, UX — экранные действия/сообщения. Они ссылаются на API/data authority вместо независимых кошельков, users, jobs или каталогов. При найденном противоречии writer исправляет согласованную спецификацию до передачи, а не выбирает удобную альтернативу в коде.
6. [ACCEPTANCE](ACCEPTANCE.md), сценарии новых контрактов и traceability определяют проверяемый выход; всё новое execution evidence сейчас NOT_RUN. Документационные схемы и синтетические числовые примеры не являются runtime-доказательствами.

## S1–S5 текущего owner closure и единая навигация

| Направление | Единственный writer | Область текущей дельты |
|---|---|---|
| S1 | `/root/c4_s1` | [DECISIONS](DECISIONS.md),9 закреплённых карточек |
| S2 | `/root/c4_s2` | [DECISION_PARAMETERS](DECISION_PARAMETERS.json) и parameter arrays четырёх производных maps |
| S3 | `/root/c4_s3` |11 существующих Telegram/User/Admin/Design/Backend/API/Data/Finance/Provider/Communication/Operations MD; только вызванные решениями изменения |
| S4 | `/root/c4_s4` | [CHANGE_MAP](CHANGE_MAP.md), внешние условия с этапом/ответственным/доказательством/безопасной передачей |
| S5 | `/root/c4_s5` | [ROADMAP](ROADMAP.md), [FIRST_IMPLEMENTATION_BATCH](FIRST_IMPLEMENTATION_BATCH.md), [TRACEABILITY](TRACEABILITY.md), [ACCEPTANCE](ACCEPTANCE.md) |

Координатор `/root` владеет README/SPEC/CONTRACT_INDEX/FINALIZATION_FINDINGS/sources и общей публикацией; runtime и миграции writers не открывают. Тематические направления подготовки F03 сохранены в Git; текущая узкая S1–S5 дельта распределена по §5–9 F04, новых направлений нет. Markdown и соответствующие JSON не конкурируют: contract MD — semantics, JSON — точные идентификаторы/параметры/переходы.

## Общая терминология и типы

| Термин | Значение и граница |
|---|---|
| account/user | Существующий `users.id` UUID; не создавать отдельный admin/user account store |
| Telegram ID | `identities.external_id` bigint с platform=telegram; не путать с внутренним UUID, username не authority |
| API ID/денежное значение | UUID — строка; bigint/int64 и большие целые деньги передавать decimal string там, где JS Number потеряет точность. Точный DTO задаёт API_CONTRACTS |
| current authority | Проверяемые текущие DB-права на каждом защищённом действии; отдельный pilot admission; нельзя принимать роль из URL/браузера |
| Global_admin | Точное имя конфигурационного ключа и защищённая identity после idempotent bootstrap; не молчаливый перенос из изменённого env |
| quote | Неизменяемый расчёт с единицей/версией/provider binding и сроком, один денежный контур; изменение input требует нового расчёта |
| PAID/manual/referral/promo | Категории происхождения средств различаются; manual не внешний платёж и не referral basis; V1/V2 reward policy lineage отделён от одной лишь funding category |
| publish/rollback | Новая версия с expected revision, current authority и audit; rollback не удаляет историю/проводки и не оживляет revoke |
| delivery accepted | Telegram API принял отправку; не read receipt. Unknown не ноль и не разрешение слепого повторного платного/массового действия |
| proposed | TARGET контракт будущей реализации; прежний pending proposal в истории не отменяет новый approved статус параметра. Наличие схемы не означает реализованный endpoint |
| demonstration / synthetic | Только поясняющие числа, макеты и конфигурации; не реальные метрики, балансы или доказательства внешней интеграции |

## Проверка согласованности перед передачей

Сверить уникальность TG/U/A/BC/API/DM/подзадачных IDs, существование ссылок, соответствие всех64 G-ID, неизменность26 parent IDs и истории81/81, точные9 статусов решений. API/data/subject writers согласуют совместные сущности и ошибки; локальная проверка Markdown не доказывает семантику сама по себе. У каждого S1–S5 отдельный счётчик завершённости документационных выходов; итог100% относится только к подготовке запрошенных документов и проверок.

[LAUNCH_EXPERIMENT](LAUNCH_EXPERIMENT.md) остаётся PREPARED_NOT_RUN; [FIRST_IMPLEMENTATION_BATCH](FIRST_IMPLEMENTATION_BATCH.md) — план R1-02/03/04/05/07, без новых прав на программирование. После передачи подробной документации остановиться. Разработка и merge требуют отдельной явной команды владельца.

## Реестр документальной готовности DOC-OWNER-CLOSURE-04

Критерии фиксированы здесь:15/15 должны иметь документальное подтверждение для передачи. Это критерии полноты/согласованности спецификации, **не runtime acceptance**; EXTERNAL_INPUT_REQUIRED и EXTERNAL_TECHNICAL_GATE допустимы только явно перечисленными остатками; дополнительные продуктовые расширения не утверждаются делегированным technical approval. Финальная независимая аудиторская приёмка этим реестром не объявляется.

| ID | Фиксированный критерий | Документальное доказательство | Итог |
|---|---|---|---|
| DR01 | Не потеряны22 SR/64 G/26 parents и исходные требования | [SPEC](SPEC.md), [GAP_MATRIX](GAP_MATRIX.md), [TASKLIST](TASKLIST.md), [sources hash manifest](sources/SOURCE_SHA256SUMS) | PASS_DOCUMENTATION |
| DR02 | Все64 TG имеют адресные переходы/Back/callback/access/error/repeat | [Telegram MD](TELEGRAM_UX_CONTRACT.md), [371 TGA](TELEGRAM_ACTION_MAP.json) | PASS_DOCUMENTATION |
| DR03 | Все38U/84A действия имеют серверный сценарий либо local N/A | [996 UIA](UI_ACTION_MAP.json), [USER](USER_MINIAPP_UX_CONTRACT.md), [ADMIN](ADMIN_MINIAPP_UX_CONTRACT.md) | PASS_DOCUMENTATION |
| DR04 |22 компонента согласованы с неизменным оригиналом; design утверждён D03 | [DESIGN_SYSTEM](DESIGN_SYSTEM.md), [reference](ADMIN_PANEL_REFERENCE.webp), [D03](DECISIONS.md) | PASS_DOCUMENTATION |
| DR05 |138 unique method/path связаны BC/DTO/DM/auth/errors/AC; исходные126 сохранены | [API MD](API_CONTRACTS.md), [API_LINK_MAP](API_LINK_MAP.json) | PASS_DOCUMENTATION |
| DR06 |60 DTO имеют явные required/nullable;43 logical DM и18 BC не конкурируют | [API_LINK_MAP](API_LINK_MAP.json), [DATA](DATA_MODEL.md), [BACKEND](BACKEND_CONTRACTS.md) | PASS_DOCUMENTATION |
| DR07 | AS_IS→TARGET/old-new clients/cutover/fencing/rollback определены | [API compatibility](API_CONTRACTS.md), [DATA migration](DATA_MODEL.md), [DECISIONS](DECISIONS.md) | PASS_DOCUMENTATION |
| DR08 |46 функций связаны контрактами;15 lifecycles имеют state/guard/initiator/effect/recovery | [DOMAIN_LIFECYCLES](DOMAIN_LIFECYCLES.json), четыре предметных MD выше | PASS_DOCUMENTATION |
| DR09 |14/14 финансовых примеров независимо пересчитаны без float | [FINANCE](FINANCE_CONTRACT.md), [FINANCE_EXAMPLE_CHECKS](FINANCE_EXAMPLE_CHECKS.json) | PASS_DOCUMENTATION |
| DR10 | 182 параметра классифицированы;9 approved product cards;technical approval не скрывает external inputs | [DECISIONS](DECISIONS.md), [182 records](DECISION_PARAMETERS.json) | PASS_DOCUMENTATION |
| DR11 |64 G имеют точные ID либо обоснованные N/A; inverse покрывает фактические множества | [TRACEABILITY.md](TRACEABILITY.md), [TRACEABILITY.json](TRACEABILITY.json) | PASS_DOCUMENTATION |
| DR12 |130 nodes/191 edges ацикличны;26 parent deps сохранены;first batch25/27 | [ROADMAP](ROADMAP.md), [FIRST_IMPLEMENTATION_BATCH](FIRST_IMPLEMENTATION_BATCH.md), [TRACEABILITY.json](TRACEABILITY.json) | PASS_DOCUMENTATION |
| DR13 | Все8 полей findings сохранены;F03-S3-007 закрыт;external gates явные | [FINALIZATION_FINDINGS](FINALIZATION_FINDINGS.md) | PASS_DOCUMENTATION |
| DR14 |81/81 historical/register/workplans/image/source bytes сохранены;diff толькоR1 docs | [CHANGE_MAP](CHANGE_MAP.md), Git diff относительно11a148e7, [hash manifest](sources/SOURCE_SHA256SUMS) | PASS_DOCUMENTATION |
| DR15 | Стандартные documentation checks успешны на опубликованной ревизии | [Documentation workflow](../../../.github/workflows/docs.yml); точный run/HEAD/TREE — метаданные PR118 | PASS_DOCUMENTATION после успешного CI указанного HEAD |

Общая готовность **15/15 DOCUMENTATION**, после успешного Documentation CI опубликованной ревизии; до него DR15 ожидает CI. Результат передачи READY_FOR_DOCUMENTATION_FREEZE_AUDIT; DOCUMENTATION_ACCEPTED=NO и ROADMAP_ACCEPTED=NO до решения главного аудитора. Будущие AC01–26 по новой реализации остаются NOT_RUN; native launch PREPARED_NOT_RUN. Счётчики относятся к документам и не повышают completed_level.

## DOC-OWNER-CLOSURE-04 — проверяемая дельта и основания

Baseline HEAD11a148e7cd9970857691997a5dbc1eff1dd5bb14/TREE806d887fe3d90700366a64fb89583980307d001a принят главным аудитором как PASS_WITH_PENDING_OWNER_DECISIONS; его полная повторная разработка не выполнялась. Новое [распоряжение](sources/DOC_OWNER_CLOSURE_04.md) утверждает9 продуктовых групп и согласование технических рекомендаций в пределах делегирования. Точный статус182 records:42OWNER_APPROVED_PRODUCT,125CHIEF_AUDITOR_APPROVED_TECHNICAL,2AS_IS_BASELINE,13APPROVED_WITH_EXTERNAL_INPUTS;для compound есть component_statuses с ответственным/этапом/criterion/безопасной передачей.5 conditional future policies отключены, не расширяют scope и не блокируют bounded R1. Значения,единицы,source,принадлежность иaliases сохранены;182 записей не равны182разным решениям.

F03-S3-007 документально закрыт исходным D08:в closed нельзя новое сообщение;API102/104→409 TICKET_CLOSED без новых message/outbox/status rows;отдельный authorizedADMIN API132 reopen проходит CAS/current authority;отправка не auto-reopen. UI и server/service guards едины; runtimeNOT_RUN. [12 внешних условий](CHANGE_MAP.md#doc-owner-closure-04--s4--реестр-остаточных-внешних-условий) остаются явными, включая приватные identities/FX/secrets/actualinfrastructure/native/разрешения. Их наличие не означает недостающий секрет в документационном PR.

Документационная готовность DR01–15 проверяется на новой ревизии; окончательный freeze и принятие Roadmap/документации объявляет главный аудитор. Исходные22SR/64G/26parents/130children/191edges/138API/60DTO/43DM/18BC/46functions/15lifecycle и все executionNO сохранены. Исторические81/81,reference,прежниеsources и productmain не изменены.

## Проверка публикации DOC-OWNER-CLOSURE-04

Локальная проверка дельты02.12.2026:75 Markdown,81tasks/owners/positions/DAG valid,14 completion-register tests PASS. Парсинг7 JSON, сопоставление всех182 records с baseline и4 source arrays:ниодно исходное значение/единица/source/decisionID/alias не изменены;статусы42/125/2/13,каждый имеет основание,compound residuals — ответственного/этап/criterion/safetransfer.9current owner cards,7SHA256 source/image entries,12unique externalconditions,33writer findings RESOLVED_DOCUMENTATION. Новый F04source побайтно равен загруженному15999-byte тексту. F03-S3-007 проверен по двум HTTP errors409 TICKET_CLOSED,запретуclosed append и отдельномуADMINreopen в lifecycle. Приёмочные сценарии будущего исполнения NOT_RUN.

Счётчики и точные ID/targets/method-path/required-nullable DTO/DAG/inverse проверены read-only temporary verifier вне Git;130/191/0cycles,first25/27,64trace,2002inverseID/0orphans. FINANCE_EXAMPLE_CHECKS.json неизменён, прежние14/14 synthetic examples сохранены. Авторские Markdown tables/JSON illustrations/whitespace проверены; original source hard breaks сохранены без нормализации. Дельта ограничена29 путями существующего R1пакета; код/workflows/runtime/migrations/env/VDS/payment settings не затронуты. Историческийcompletion JSON,81tasks,workplans,GAP,TASKLIST,reference и все прежние sources сверены с11a148e7 без изменений.

DR15 закрывается только успешным DocumentationCI опубликованного HEAD; точные HEAD/TREE/run и проверка удалённых29/29blobs передаются в PR118 после push. До наблюдения CI не выдавать его за PASS. DOCUMENTATION_ACCEPTED=NO;ROADMAP_ACCEPTED=NO,freeze не объявлен,operation guardsNO. После публикации остановиться.

## Историческая запись интеграционной верификации DOC-FINALIZATION-03

Проверено02.12.2026 перед публикацией документационного коммита: Markdown structural/link checker —74 файла; completion checker —81 tasks/owners/positions/DAG valid (80 evidence-bearing records structurally valid, remote evidence not checked); unittest completion register —14/14. Команды: `python .github/check_docs.py`, `python .github/check_completion_register.py`, `python -m unittest discover -s .github/tests -p 'test_completion_register.py'`.

Дополнительно временным read-only verifier вне Git: парсинг всех7 JSON maps/catalogues; уникальность/разрешение64TG/38U/84A/22C/18BC/138API/43DM/46function/26parent/130child/26AC; точное сохранение method/path исходных126API; local N/A против nonlocal API/BC/DTO; обязательность/nullable всех60 именованных DTO; transitions15 lifecycle;64 exact G trace и inverse2002ID; DFS DAG130/191 без циклов;182 параметра с source/unit/rationale/status без null defaults;9 pending cards;6 SHA256 записей manifest.14 FE пересчитаны координатором из inputs с Fraction/integer, отдельно от writer recomputed fields,14/14 совпали. Исторический completion JSON,81tasks,workplans,GAP,TASKLIST,reference и исходные snapshots побайтно не изменены относительно648f1833. Авторский diff-check чист; сохранённые source hard breaks не нормализуются. Таблицы Markdown и JSON illustrations проверены. Это проверка содержания спецификации, не всех будущих runtime негативных тестов и не внешний аудит.

Точная опубликованная ревизия HEAD/TREE и run CI фиксируются в PR118 после push: самоссылочный commit SHA внутрь того же Git-коммита не подставляется. Документационный diff ограничен30 путями в R1; merge не выполняется.
