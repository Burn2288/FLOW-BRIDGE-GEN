# R1 — единая карта детальных инженерных контрактов

**DOC-DEEPENING-02 / DOCUMENTATION_REFINEMENT.** IMPLEMENTATION_AUTHORIZED=NO, VDS_CHANGES_AUTHORIZED=NO, MERGE_AUTHORIZED=NO. PLAN-CLOSURE-01 принят как основа; его открытые рекомендации не стали owner approval. Ответственный за общую согласованность и итоговое сведение этого документационного пакета — координатор `/root`; writers направлений готовят отдельные документы, не независимые глобальные аудиты.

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
| S1 Telegram UX | [TELEGRAM_UX_CONTRACT](TELEGRAM_UX_CONTRACT.md) | `/root/d2_s1`; общий transport контракт согласует координатор |
| S2 оба Mini App | [USER_MINIAPP_UX_CONTRACT](USER_MINIAPP_UX_CONTRACT.md), [ADMIN_MINIAPP_UX_CONTRACT](ADMIN_MINIAPP_UX_CONTRACT.md), [DESIGN_SYSTEM](DESIGN_SYSTEM.md) | `/root/d2_s2`; shared design и доступ сверяются с S1/S3 |
| S3 backend/API/data | [BACKEND_CONTRACTS](BACKEND_CONTRACTS.md), [API_CONTRACTS](API_CONTRACTS.md), [DATA_MODEL](DATA_MODEL.md) | `/root/d2_s3`; canonical имена/типы/операции для остальных writers |
| S4 предметные | [FINANCE_CONTRACT](FINANCE_CONTRACT.md), [PROVIDER_TEMPLATE_CONTRACT](PROVIDER_TEMPLATE_CONTRACT.md), [COMMUNICATION_CONTRACT](COMMUNICATION_CONTRACT.md), [OPERATIONS_SETTINGS_CONTRACT](OPERATIONS_SETTINGS_CONTRACT.md) | `/root/d2_s4_finance` и `/root/d2_s4_domains`; один общий финансовый контракт и общие API/data seams |
| S5 исполнение | [ROADMAP](ROADMAP.md), [TRACEABILITY](TRACEABILITY.md) | `/root/d2_s5`; coordinator проверяет DAG/64 строки/26 parents |

Шесть вспомогательных writers и один координатор — фактический доступный параллелизм подготовки документов, а не семь независимых заключений или разрешение реализации. Общие README/SPEC/DECISIONS/ACCEPTANCE/CHANGE_MAP и публикацию редактирует координатор. Кодовые writer locks будущей реализации сохраняются в TASKLIST/FIRST_IMPLEMENTATION_BATCH.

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
