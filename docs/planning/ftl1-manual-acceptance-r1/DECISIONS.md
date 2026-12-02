# R1 — решения владельца и переход контрактов

Статус **PROPOSED_FOR_OWNER_REVIEW**. Разработка и merge не разрешены этим документом. Явные требования владельца от02.12.2026 отделены от предлагаемых параметров. «Утверждено требование» не означает «утверждена схема реализации». До отдельной команды действует baseline main2f57ef221f765a61ee13f725582d05451b282b1a и прежние рабочие контракты. Старые решения и доказательства не удалять.

## Что уже задано владельцем

- Только FUNCTIONAL_TEST, исправление качества текущего уровня; документация сейчас, реализация после отдельного утверждения.
- Точное верхнее inline-дерево; reply «Приложение» и для админа «Админ панель»; успешный вход одним кликом без /miniapp.
- Ключ **Global_admin**, защищённый первый администратор; одинаковые рабочие права всех админов; управление тестировщиками без правок env при каждой смене состава.
- Четыре типа библиотеки, пять работ на странице, начало prompt и исходная цена; полноценные user/admin поверхности в стиле оригинального изображения.
- Административные сценарии статистики, опросов, рассылок, API/моделей/маршрутов/цен, пополнений, юридических документов, репортов и уведомлений.
- Реферальная награда за **пополнение рефералом**, а не за generation capture. Ставка/база/миграционный cutoff не заданы автоматически.
- Общие данные и сервисы; критические финансовые и авторизационные гарантии сохраняются. VDS, секреты, реальные платежи/генерации и рассылки сейчас не менять/не запускать.

## Сопоставление прежних решений с R1

| Прежний контракт и реальный код | Конфликт / что остаётся | Версионированный переход, не выполненный сейчас |
|---|---|---|
| D-02: узкий FLUX Schnell images.generate n=1, request, internal tokens2→3→2, OWNER_ADMIN. [Действующий текст](../../contracts/README.md#решение-d-02-для-functional_test), fixture_tariff.py и migration064 | Не является разрешением на общие тарифы/курсы/живые платные вызовы. Сохранить исходный тест и immutable quotes | R1-D04: новый общий versioned pricing поверх существующего pricing/ledger, отдельная политика валют/markup. Узкий fixture остаётся историческим положительным сценарием |
| D-03: открытое решение о широких финансовых операциях; прежняя история refunds/reconciliation не даёт нового разрешения | Директива задаёт UI наценок и ручных **начислений**, но не произвольные списания, live budgets или production activation | R1-D04/D07 утверждают только конкретные новые команды и пределы. D-03 не объявлять целиком закрытым; отдельные неподтверждённые операции остаются запрещёнными |
| D-04: PostgreSQL current authority, four roles в admin_authority.py; [ADR](../MEGA02_D04_DECISION.md), migrations ролей и append-only audit | Ранги рабочих прав противоречат равным полномочиям. Current DB checks, fail-closed, append-only audit и revoke сохраняются | R1-D01: новая единая роль ADMIN и отдельный protected-owner признак — проект имён. Миграция только по явно утверждённому roster; не повышать старые ограниченные роли автоматически. Одна authority для Telegram/HTTP |
| D-07/C-011 v1: [PAID capture reward500bps](../../contracts/C-011-V1-FUNCTIONAL-TEST.md), refund/reversal/debt; referral_rewards.py и task_wallet.py | Trigger capture меняется на top-up. Immutable attribution, точная арифметика, сохранение истории и долга обязательны | R1-D05: новая policyversion и event-boundary. Не включать top-up reward одновременно со старым capture reward на те же приобретённые единицы. Сначала миграционный dry-run, затем отдельно согласованный cutoff |
| ADMIN_TELEGRAM_IDS / PILOT_TELEGRAM_USER_IDS и legacy AdminAccess | Env admission и парольный Telegram Admin Edition не равны новой authority. Роль и допуск — разные сущности | R1-D01/D02: одноразовый импорт подтверждённого состава, marker bootstrap/import. Удалённый admin/tester не восстанавливается из env после restart. Старые Telegram callbacks тоже проверяют текущую БД |
| Legal Markdown + текущая consent version | Два документа должны редактироваться, но нельзя иметь две независимые опубликованные версии | R1-D08: мигрируемый первоначальный импорт MD, опубликованные version/hash в одной authority; MD остаётся bootstrap/export, не параллельный live writer |

## Таблица миграции полномочий

Текущие capabilities взяты из `src/elevenbot/admin_authority.py:3`; специальные fixture-тарифы добавляются OWNER_ADMIN лишь в разрешённом профиле. Это роли HTTP, а не исчерпывающая модель старого Telegram Admin Edition.

| Исходная роль | Текущие права | R1: правило переноса |
|---|---|---|
| OWNER_ADMIN | operations.read, settings.visibility, support.operate; fixture tariff при profile gate | Кандидат в ADMIN только после подтверждения owner roster; Global_admin не выводить из имени OWNER_ADMIN |
| READ_ONLY_ADMIN | operations.read | Без утверждённого повышения не выдавать ADMIN. Сохранить исторический event, оставить права по переходной политике либо revoke при согласованном cutover |
| SUPPORT_OPERATOR | support.operate | То же: не превращать оператора поддержки в полного администратора автоматически |
| SETTINGS_OPERATOR | settings.visibility | То же: новая равная роль только по подтверждённому назначению |
| Неадмин, tester, env allowlist | Admission, не полномочие HTTP admin | Только pilot membership; никаких прав администратора по факту наличия в allowlist |
| Явный Global_admin ID | Сейчас такого защищённого bootstrap нет | Один валидный положительный ID → protected запись БД; защита снятия через все команды, прямые UI/API и конкурентные операции |

Будущий порядок R1-03/04: inventory без секретов → утверждённый roster → backup → additive migration/authority compatibility → dry-run diff прав и допуска → idempotent import → тест двух процессов и stale sessions → согласованный cutover всех readers → запрет env resurrection. Нельзя оставить старый процесс с прежней неограниченной authority. Rollback не удаляет role audit и не восстанавливает отозванные полномочия автоматически; при несовместимости — maintenance/fail-closed до восстановления. Конкретная схема fencing/cutover фиксируется до реализации, не принимается существующей по этой записи.

## Актуальные рекомендации PLAN-CLOSURE-01

AUDIT_VERDICT=PASS_PLAN_WITH_OPEN_DECISIONS. План принят главным аудитором как основа; **IMPLEMENTATION_AUTHORIZED=NO**. Все девять строк имеют точный статус **RECOMMENDED_PENDING_OWNER_APPROVAL**. Это рекомендации главного аудитора, не новое распоряжение владельца и не разрешение на выполнение. Уже явно заданные владельцем требования выше сохраняют свой приоритет; уточняющие параметры ниже ещё ожидают подтверждения.

| ID | Актуальный статус | Рекомендуемое решение | Остаточный вопрос владельцу |
|---|---|---|---|
| R1-D01 | RECOMMENDED_PENDING_OWNER_APPROVAL | Единая ADMIN; Global_admin защищён от любого снятия прав. PostgreSQL — текущая authority прав и допуска. Однократный импорт подтверждённого состава, без восстановления удалённых из env | Подтвердить рекомендацию и конкретный roster админов/тестировщиков через защищённый канал; назначить Global_admin. Аварийное восстановление/смена владельца требует отдельной процедуры, не автоматической смены .env |
| R1-D02 | RECOMMENDED_PENDING_OWNER_APPROVAL | User flowgen.jcmir.ru, admin admin.flowgen.jcmir.ru; общий backend/БД, отдельный admin session scope. Один клик без /miniapp обязателен | Подтвердить admin origin и разрешить подготовленный [launch-эксперимент](LAUNCH_EXPERIMENT.md) на согласованных тестовых аккаунтах/клиентах. Безопасный proof определяется фактом эксперимента, не голосованием за небезопасный обход |
| R1-D03 | RECOMMENDED_PENDING_OWNER_APPROVAL |32 Unicode-графемы excerpt,5 работ на странице; существующая приветственная анимация сохранена; точное меню и оригинальный референс обязательны | Подтвердить32 графемы и предлагаемые подменю/подвал/UI tokens; при расхождении VDS GIF и исходных PNG/MP4 подтвердить точную identity asset, не новый дизайн |
| R1-D04 | RECOMMENDED_PENDING_OWNER_APPROVAL | Внутренние целочисленные токены, versioned pricing; ceil после наценки на нормализованную себестоимость. Unknown cost блокирует новый платный заказ. Immutable quote/provider binding | Коммерческие FX/курсы, markup bounds/допустимость отрицательного, лимиты и правила выбора маршрута остаются отдельным согласованием. Не использовать старый D-02 как разрешение общих live операций |
| R1-D05 | RECOMMENDED_PENDING_OWNER_APPROVAL | Один уровень; confirmed eligible paid top-up. Рекомендуемая **тестовая ставка5%=500bps**, изменяемая администратором перспективно. Test/manual/promo/referral funds исключены. Старые rewards/reversal/debt сохранены | Подтвердить5% и точную basis/rate snapshot/cutoff-схему ниже, treatment pending invoices/старых PAID средств, refund/chargeback и debt. Это новая рекомендация, не автоматический перенос старого D-07 |
| R1-D06 | RECOMMENDED_PENDING_OWNER_APPROVAL | Периоды24ч/7дней/30дней/всё время; AND/OR (ALL/ANY). Неанонимные polls для персональных сегментов. Total/unique clicks. Block observations24ч/7дней без причинности; только подтверждённые реальные метрики | Подтвердить timezone, meaningful event/paid определения, unique-click/attribution policy и consent коммуникаций. «Всё время» реализуется bounded агрегатами/пагинацией, не неограниченным SQL scan на VDS |
| R1-D07 | RECOMMENDED_PENDING_OWNER_APPROVAL | Manual credit только ledger с actor/target/reason/idempotency/before/after; не PAID и без referral reward. Предлагаемый тестовый предел одной операции **100000 внутренних токенов** | Подтвердить100000, точную funding category manual/promotional и основания начисления. Предел тестовый, не production policy и не разрешение реального зачисления сейчас |
| R1-D08 | RECOMMENDED_PENDING_OWNER_APPROVAL | Cooldown5 минут,0 отключает; report-ban только обращений. Versioned consent. Раздельные group/topic routes. Первые рекомендуемые форматы обращений — **текст и изображения** | Подтвердить defaults/range, MIME/размер/число изображений и owned storage contract, процедуру публикации legal versions, конкретные test groups/topics. Изображения ещё не поддержаны текущим backend от одной записи рекомендации |
| R1-D09 | RECOMMENDED_PENDING_OWNER_APPROVAL | Три начальных декларативных шаблона: synchronous JSON, asynchronous JSON create/poll, multipart. Серверные secrets, ограниченный HTTPS egress, SSRF защита, bounded requests, запрет произвольного кода | Подтвердить набор, secret-storage механизм и допустимые hosts/контракты поставщиков. Баланс/catalogue probes read-only; paid tests требуют отдельного бюджета/разрешения |

Подтверждать повторно сам факт равных админов, пяти работ на странице, top-up trigger или отсутствие /miniapp не требуется: это уже требования владельца. Подтверждение выше относится к рекомендованным уточнениям и практическим входным данным. Технические параметры реализации (CAS, таблицы/номера миграций, конкретные DTO) готовит инженерный writer для проверки, не нужно перекладывать каждое имя поля на владельца.

## Точная рекомендуемая cutoff-схема — проект, не действующая политика

Статус этого алгоритма также **RECOMMENDED_PENDING_OWNER_APPROVAL**. Это конкретная предлагаемая альтернатива прежнему открытому выбору, а не утверждённая миграция. Реализация зависит от финансового решения и находится в R1-18, вне первого инженерного пакета.

1. Зафиксировать durable policy boundary T0 как монотонную версию/идентификатор транзакции переключения в БД, не только время на часах процесса. До T0 действует CAPTURE_V1; с T0 новые подтверждённые и атомарно зачисленные eligible paid credits получают TOPUP_V2. Rate snapshot предлагается брать при durable confirmed credit. Изменение ставки действует только на будущие credits.
2. Сохранить историю и происхождение существующих PAID lots. Приобретённые до T0 средства маркировать CAPTURE_V1, включая их текущие reservations; они продолжают старые snapshot obligations. UNKNOWN_LEGACY не становится eligible PAID. Старые rewards/debts/attribution не пересчитываются. Миграция меток должна опираться на достоверный credit/funding lineage, иначе запись идёт на сверку, не в выдуманную категорию.
3. Invoice до T0, confirmed credit после T0 получает TOPUP_V2 по моменту durable credit, а не создания invoice. На границе одна транзакция блокирует policy revision и credit event; уникальный payment-credit key делает webhook replay безопасным. Владелец отдельно подтверждает именно это правило pending invoices.
4. Каждый новый TOPUP_V2 lot сохраняет source credit ID, policy/rate version и reward eligibility. Reward создаётся ровно один раз из basis зачисленных купленных единиц; test/manual/promo/referral не eligibility. CAPTURE_V1 capture считает reward только по CAPTURE_V1 части расхода. TOPUP_V2 часть **никогда** не награждается повторно на generation capture; одной funding category PAID недостаточно для различения, требуется сохранённый lineage/policy marker.
5. Mixed reserve фиксирует состав V1/V2 источников, policy и rate snapshots; settlement использует их без пересчёта текущей ставкой. Повторный credit/capture/refund и разные delivery IDs не создают новую награду по тому же экономическому основанию. Unique event key дополняется запретом двойной награды по источнику приобретённых единиц.
6. Предлагаемая награда — floor(basis_units×rate_bps/10000). Для cumulative refunded basis предлагается permitted_reward=floor((basis_units−cumulative_refunded_units)×original_rate_bps/10000); reversal — уже признанная награда минус permitted, с верхней границей исходной награды. Перевод внешнего partial refund в refunded internal units требует отдельно утверждённого currency/rounding контракта; до него partial outcome идёт на reconciliation, а не фиктивный успех.
7. Reversal оформляется компенсирующими проводками, доступными referral funds и отдельным debt при нехватке. Купленный баланс не списывается произвольно. Старый debt не исчезает; предлагается общий repay-first для новых вознаграждений с сохранением ссылок на original debt/event. Порядок и совместимость со старым D-07 addendum подтверждаются владельцем в составе R1-D05.
8. Откат — новая policy revision для будущих credits; TOPUP_V2 lots никогда не превращаются обратно в capture-eligible только из-за rollback. Исторические postings не UPDATE/DELETE. Нельзя одновременно включить V1 и V2 на одни приобретённые единицы. До cutover обязательны disposable migration, mixed-source/cutoff races, pending invoice, replay, rate change, full/partial refund и rollback probes с totals до/после.

Непроверенные финансовые данные и реальные платежи в этой фазе не меняются. Точные SQL/constraints и migration reservations появятся лишь после одобрения policy, не в документационном PR.

## P0 gates последующей реализации

- **B01:** безопасный поддерживаемый однокликовый launch ещё не доказан на real Telegram. В этой фазе эксперимент не запускался; это research gate, не доказанный BLOCKED_PLATFORM_CONSTRAINT.
- **B02:** roster и cutover старых рангов → равные админы; Global_admin и отзыв должны быть защищены на всех старых/новых routes.
- **B03:** валюта/единица/FX/rounding/markup и route snapshot; без решения generic pricing нельзя принимать как определённый финансовый контракт.
- **B04:** top-up reward basis/rate/cutoff/refund/debt и отсутствие двойного вознаграждения требуют решения.
- **B05:** secret storage/egress/SSRF для API-конструктора; нельзя подменять безопасную конфигурацию произвольным выполнением шаблона.
- **B06:** для будущего VDS rollout нужны owner-supplied actual SHA/config inventory и измерения ресурсного baseline; текущий VDS не проверялся и не менялся. Это блокирует deploy, а не данный документационный Draft.

P0/P1 приоритеты нового scope не являются переносом обязательного функционала на STANDARD. Исходная историческая приёмка81/81 остаётся действительной для своего synthetic scope; готовность R1 отдельно NOT_ACCEPTED до новой процедуры.

## Детальные рекомендуемые параметры DOC-DEEPENING-02

Девять строк выше остаются единственным реестром решений и **не получили owner approval**. Детальные рекомендации наследуют их статус: UI palette/spacing/типографика/подвал — R1-D03 в DESIGN_SYSTEM; FX/markup/bounds/quote TTL и financial-mode compatibility — R1-D04 в FINANCE_CONTRACT; V1/V2 source lineage/refund/debt — R1-D05 там же; poll caps/AND-OR/snapshot/attribution/rates/retention и определения точных метрик — R1-D06 в COMMUNICATION/BACKEND/DATA; manual reason/preview/100000 cap — R1-D07 в FINANCE; legal hashes/consent/cooldown/report MIME/retention/notification selector — R1-D08 в OPERATIONS; credentials write/rotate, encrypted store/egress/DSL/budgets — R1-D09 в PROVIDER/BACKEND/API/DATA. Это конкретные предложения для review, не предоставление права писателю выбрать другие параметры во время реализации.

[CONTRACT_INDEX](CONTRACT_INDEX.md) задаёт приоритет и терминологию; при расхождении краткого обзора и подробного DTO авторские документы должны быть согласованы до реализации. Точный roster и реальный Global_admin ID предоставляются владельцем приватно; пример/макет не подставляет настоящие ID или ключи. Безопасный native launch остаётся недоказанным до отдельно разрешённого эксперимента.
