# R1 — единая карта детальных инженерных контрактов

**DOC-FINALIZATION-03 / READY_FOR_FINAL_DOCUMENTATION_AUDIT.** IMPLEMENTATION_AUTHORIZED=NO, VDS_CHANGES_AUTHORIZED=NO, MERGE_AUTHORIZED=NO. PLAN-CLOSURE-01 принят как основа; его открытые рекомендации не стали owner approval. Ответственный за общую согласованность и итоговое сведение этого документационного пакета — координатор `/root`; writers направлений готовят отдельные документы, не независимые глобальные аудиты.

## Источники истины и порядок применения

1. Неизменные входы владельца и главного аудитора в `sources/` определяют обязательный scope. Оригинальный визуальный WebP — стиль, не реальные числа и не готовый интерактивный UI. Историческая приёмка81/81 и sealed отчёты сохранены.
2. [SPEC](SPEC.md) задаёт22 направления и границы. [GAP_MATRIX](GAP_MATRIX.md) сохраняет исходные64 строки без повторной полной инвентаризации. [DECISIONS](DECISIONS.md) — **единственный реестр девяти групп R1-D01–D09**, все RECOMMENDED_PENDING_OWNER_APPROVAL. Частные рекомендуемые значения в новых контрактах относятся к соответствующей группе, не создают новую владельческую политику.
3. [TASKLIST](TASKLIST.md) владеет26 основными задачами: целью, scope, приоритетом и историческими связями. [ROADMAP](ROADMAP.md) владеет только их подзадачами и исполнительным DAG; он не второй независимый список основных задач/статусов. [TRACEABILITY](TRACEABILITY.md) связывает64 требования с контрактами, parent/child и приёмкой.
4. [API_CONTRACTS](API_CONTRACTS.md) владеет точными **предлагаемыми** HTTP methods/routes/DTO/errors; [DATA_MODEL](DATA_MODEL.md) — предлагаемыми persisted entities, типами, PK/FK/constraints/indexes и сопоставлением с существующей схемой; [BACKEND_CONTRACTS](BACKEND_CONTRACTS.md) — сервисными границами/операциями/транзакциями. Краткая таблица N10 SPEC — прежний обзор, не конкурирующее полное API. Никакой новый маршрут или таблица не объявляется существующим.
5. Предметные документы уточняют инварианты и последовательности, UX — экранные действия/сообщения. Они ссылаются на API/data authority вместо независимых кошельков, users, jobs или каталогов. При найденном противоречии writer исправляет согласованную спецификацию до передачи, а не выбирает удобную альтернативу в коде.
6. [ACCEPTANCE](ACCEPTANCE.md), сценарии новых контрактов и traceability определяют проверяемый выход; всё новое execution evidence сейчас NOT_RUN. Документационные схемы и синтетические числовые примеры не являются runtime-доказательствами.

## S1–S5 и единая навигация

| Направление | Детальные документы | Ответственный writer / интеграция |
|---|---|---|
| S1 Telegram UX | [TELEGRAM_UX_CONTRACT](TELEGRAM_UX_CONTRACT.md) | `/root/f3_s1`; общий transport контракт согласует координатор |
| S2 оба Mini App | [USER_MINIAPP_UX_CONTRACT](USER_MINIAPP_UX_CONTRACT.md), [ADMIN_MINIAPP_UX_CONTRACT](ADMIN_MINIAPP_UX_CONTRACT.md), [DESIGN_SYSTEM](DESIGN_SYSTEM.md) | `/root/f3_s2`; shared design и доступ сверяются с S1/S3 |
| S3 backend/API/data | [BACKEND_CONTRACTS](BACKEND_CONTRACTS.md), [API_CONTRACTS](API_CONTRACTS.md), [DATA_MODEL](DATA_MODEL.md) | `/root/f3_s3`; canonical имена/типы/операции для остальных writers |
| S4 предметные | [FINANCE_CONTRACT](FINANCE_CONTRACT.md), [PROVIDER_TEMPLATE_CONTRACT](PROVIDER_TEMPLATE_CONTRACT.md), [COMMUNICATION_CONTRACT](COMMUNICATION_CONTRACT.md), [OPERATIONS_SETTINGS_CONTRACT](OPERATIONS_SETTINGS_CONTRACT.md) | `/root/f3_s4`; один общий финансовый контракт и общие API/data seams |
| S5 исполнение | [ROADMAP](ROADMAP.md), [TRACEABILITY](TRACEABILITY.md) | `/root/f3_s5`; coordinator проверяет DAG/64 строки/26 parents |

Пять тематических writers и один координатор — фактический доступный параллелизм подготовки документов, а не семь независимых заключений или разрешение реализации. Общие README/SPEC/DECISIONS/ACCEPTANCE/CHANGE_MAP и публикацию редактирует координатор. Кодовые writer locks будущей реализации сохраняются в TASKLIST/FIRST_IMPLEMENTATION_BATCH.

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
| proposed | Конкретное инженерное предложение на review; не существующая реализация и не approved параметр |
| demonstration / synthetic | Только поясняющие числа, макеты и конфигурации; не реальные метрики, балансы или доказательства внешней интеграции |

## Проверка согласованности перед передачей

Сверить уникальность TG/U/A/BC/API/DM/подзадачных IDs, существование ссылок, соответствие всех64 G-ID, неизменность26 parent IDs и истории81/81, точные9 статусов решений. API/data/subject writers согласуют совместные сущности и ошибки; локальная проверка Markdown не доказывает семантику сама по себе. У каждого S1–S5 отдельный счётчик завершённости документационных выходов; итог100% относится только к подготовке запрошенных документов и проверок.

[LAUNCH_EXPERIMENT](LAUNCH_EXPERIMENT.md) остаётся PREPARED_NOT_RUN; [FIRST_IMPLEMENTATION_BATCH](FIRST_IMPLEMENTATION_BATCH.md) — план R1-02/03/04/05/07, без новых прав на программирование. После передачи подробной документации остановиться. Разработка и merge требуют отдельной явной команды владельца.

## Реестр документальной готовности DOC-FINALIZATION-03

Критерии фиксированы здесь:15/15 должны иметь документальное подтверждение для передачи. Это критерии полноты/согласованности спецификации, **не runtime acceptance**; OWNER_DECISION_PENDING и EXTERNAL_TECHNICAL_GATE допустимы только явно перечисленными остатками. Финальная независимая аудиторская приёмка этим реестром не объявляется.

| ID | Фиксированный критерий | Документальное доказательство | Итог |
|---|---|---|---|
| DR01 | Не потеряны22 SR/64 G/26 parents и исходные требования | [SPEC](SPEC.md), [GAP_MATRIX](GAP_MATRIX.md), [TASKLIST](TASKLIST.md), [sources hash manifest](sources/SOURCE_SHA256SUMS) | PASS_DOCUMENTATION |
| DR02 | Все64 TG имеют адресные переходы/Back/callback/access/error/repeat | [Telegram MD](TELEGRAM_UX_CONTRACT.md), [371 TGA](TELEGRAM_ACTION_MAP.json) | PASS_DOCUMENTATION |
| DR03 | Все38U/84A действия имеют серверный сценарий либо local N/A | [996 UIA](UI_ACTION_MAP.json), [USER](USER_MINIAPP_UX_CONTRACT.md), [ADMIN](ADMIN_MINIAPP_UX_CONTRACT.md) | PASS_DOCUMENTATION |
| DR04 |22 компонента согласованы с неизменным оригиналом; tokens не approved | [DESIGN_SYSTEM](DESIGN_SYSTEM.md), [reference](ADMIN_PANEL_REFERENCE.webp), [D03](DECISIONS.md) | PASS_DOCUMENTATION |
| DR05 |138 unique method/path связаны BC/DTO/DM/auth/errors/AC; исходные126 сохранены | [API MD](API_CONTRACTS.md), [API_LINK_MAP](API_LINK_MAP.json) | PASS_DOCUMENTATION |
| DR06 |60 DTO имеют явные required/nullable;43 logical DM и18 BC не конкурируют | [API_LINK_MAP](API_LINK_MAP.json), [DATA](DATA_MODEL.md), [BACKEND](BACKEND_CONTRACTS.md) | PASS_DOCUMENTATION |
| DR07 | AS_IS→TARGET/old-new clients/cutover/fencing/rollback определены | [API compatibility](API_CONTRACTS.md), [DATA migration](DATA_MODEL.md), [DECISIONS](DECISIONS.md) | PASS_DOCUMENTATION |
| DR08 |46 функций связаны контрактами;15 lifecycles имеют state/guard/initiator/effect/recovery | [DOMAIN_LIFECYCLES](DOMAIN_LIFECYCLES.json), четыре предметных MD выше | PASS_DOCUMENTATION |
| DR09 |14/14 финансовых примеров независимо пересчитаны без float | [FINANCE](FINANCE_CONTRACT.md), [FINANCE_EXAMPLE_CHECKS](FINANCE_EXAMPLE_CHECKS.json) | PASS_DOCUMENTATION |
| DR10 | Все рекомендованные параметры адресованы девяти pending карточкам | [DECISIONS](DECISIONS.md), [182 records](DECISION_PARAMETERS.json) | PASS_DOCUMENTATION |
| DR11 |64 G имеют точные ID либо обоснованные N/A; inverse покрывает фактические множества | [TRACEABILITY.md](TRACEABILITY.md), [TRACEABILITY.json](TRACEABILITY.json) | PASS_DOCUMENTATION |
| DR12 |130 nodes/191 edges ацикличны;26 parent deps сохранены;first batch25/27 | [ROADMAP](ROADMAP.md), [FIRST_IMPLEMENTATION_BATCH](FIRST_IMPLEMENTATION_BATCH.md), [TRACEABILITY.json](TRACEABILITY.json) | PASS_DOCUMENTATION |
| DR13 | Реальные несоответствия имеют все8 полей и не скрывают gates | [FINALIZATION_FINDINGS](FINALIZATION_FINDINGS.md) | PASS_DOCUMENTATION |
| DR14 |81/81 historical/register/workplans/image/source bytes сохранены;diff толькоR1 docs | [CHANGE_MAP](CHANGE_MAP.md), Git diff относительно648f1833, [hash manifest](sources/SOURCE_SHA256SUMS) | PASS_DOCUMENTATION |
| DR15 | Стандартные documentation checks успешны на опубликованной ревизии | [Documentation workflow](../../../.github/workflows/docs.yml); точный run/HEAD/TREE — метаданные PR118 | PASS_DOCUMENTATION после успешного CI указанного HEAD |

Общая готовность **15/15 DOCUMENTATION**, после успешного Documentation CI опубликованной ревизии; до него DR15 ожидает CI. Результат передачи READY_FOR_FINAL_DOCUMENTATION_AUDIT. Будущие AC01–26 по новой реализации остаются NOT_RUN; native launch PREPARED_NOT_RUN. Счётчики относятся к документам и не повышают completed_level.

## Запись интеграционной верификации координатора

Проверено02.12.2026 перед публикацией документационного коммита: Markdown structural/link checker —74 файла; completion checker —81 tasks/owners/positions/DAG valid (80 evidence-bearing records structurally valid, remote evidence not checked); unittest completion register —14/14. Команды: `python .github/check_docs.py`, `python .github/check_completion_register.py`, `python -m unittest discover -s .github/tests -p 'test_completion_register.py'`.

Дополнительно временным read-only verifier вне Git: парсинг всех7 JSON maps/catalogues; уникальность/разрешение64TG/38U/84A/22C/18BC/138API/43DM/46function/26parent/130child/26AC; точное сохранение method/path исходных126API; local N/A против nonlocal API/BC/DTO; обязательность/nullable всех60 именованных DTO; transitions15 lifecycle;64 exact G trace и inverse2002ID; DFS DAG130/191 без циклов;182 параметра с source/unit/rationale/status без null defaults;9 pending cards;6 SHA256 записей manifest.14 FE пересчитаны координатором из inputs с Fraction/integer, отдельно от writer recomputed fields,14/14 совпали. Исторический completion JSON,81tasks,workplans,GAP,TASKLIST,reference и исходные snapshots побайтно не изменены относительно648f1833. Авторский diff-check чист; сохранённые source hard breaks не нормализуются. Таблицы Markdown и JSON illustrations проверены. Это проверка содержания спецификации, не всех будущих runtime негативных тестов и не внешний аудит.

Точная опубликованная ревизия HEAD/TREE и run CI фиксируются в PR118 после push: самоссылочный commit SHA внутрь того же Git-коммита не подставляется. Документационный diff ограничен30 путями в R1; merge не выполняется.
