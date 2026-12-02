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

## Решения R1-D01 — R1-D09 и вопросы владельцу

| ID | Утверждено как требование | Предложение, **не утверждено** | Что требуется до соответствующей реализации / ответственный |
|---|---|---|---|
| R1-D01 | Равные админы и защищённый Global_admin, DB testers | Единая роль ADMIN + protected flag, одноразовый импорт, current-authority на обеих поверхностях | Владелец подтверждает конкретные ID/статусы миграции по защищённому каналу и правила аварийного восстановления. Backend-writer согласует cutover без stale readers; R1-03/04 |
| R1-D02 | Reply один клик, без /miniapp и ручных токенов | admin.flowgen.jcmir.ru, ADMIN_MINIAPP_URL, отдельная session scope на том же backend | Реальные launch modes и Telegram identity исследовать до обещания схемы. DNS/TLS/домен и безопасный поддерживаемый flow утвердить. При доказанном ограничении платформы — альтернативы владельцу, не скрытый второй клик; R1-02/25 |
| R1-D03 | Точное дерево и оригинальный стиль, реальная библиотека |32 Unicode-графемы prompt; подменю кабинета/реферала/информации; tokens, footer, сохранение темы | Утвердить границу excerpt, подменю/подвал, токены UI; уточнить какой asset владелец видит как GIF (код содержит PNG/MP4/fallbackGIF). Без согласования не менять asset; R1-05/06/07 |
| R1-D04 | Полная модель возможностей, маршрутов и наценок | Integer ceil(normalized_cost×(10000+markup_bps)/10000), запрет отрицательного markup; выбранный provider либо deterministic priority | Владелец: FX source/version, wallet unit, округление, min/max/markup bounds, неизвестная себестоимость и цена, route selection и судьба accepted jobs при disable. Все платные пределы отдельно; R1-12/14/15 |
| R1-D05 | Награда за eligible top-up вместо capture | Одна линия, globalbps,0off, basis=зачисленные купленные единицы; snapshot в durable credit; исключить test/manual/promo/referral | Подтвердить ставку (старые500bps не переносить автоматически), базу, момент snapshot, cutoff/inflight invoices, partial refund/chargeback rounding, old debt. Владелец + financial writer; R1-18 |
| R1-D06 | Метрики, сегменты, история опросов/рассылок и клики | meaningful events;7/30дней; timezone; ANY/ALL; attribution windows24ч/7дней, total/unique policy | Подтвердить определения, окно и consent на коммуникации; Telegram API принял ≠ прочитал, block-after ≠ доказанная причинность. Communications writer; R1-08/09/10/11 |
| R1-D07 | Все админы делают подтверждённые ручные начисления с audit | Тип manual/promotional, notpaid, no referral default, единица integer tokens | Владелец: максимальная сумма/лимиты и точная funding category, разрешённые причины; никаких новых debit-команд. Financial writer; R1-20 |
| R1-D08 | Редактор/версии/consent, report restrictions, group/topic routing | DB authority опубликованных legal versions; cooldown5мин, диапазон и0off; text-only report до контракта вложений | Подтвердить публикационную юридическую процедуру, cooldown bounds/0, типы вложений, event payloads и test group/topic. Нужна separate owner approval реальных текстов/отправки; R1-21/22/23 |
| R1-D09 | Конструктор API и подключённые агрегаторы | Safe declarative templates, server-side secret refs, HTTPS egress allowlist, SSRF/DNS/redirect policy | Выбрать минимальные supported templates и secret storage/rotation writer; только read-only/fixture tests без бюджета. Новые реальные API требуют контракта и отдельного ограниченного разрешения; R1-12/13 |

Часть R1-Dxx — требования, уже заданные владельцем, и их не нужно спрашивать повторно. Нерешёнными являются только перечисленные параметры и доказательство возможности launch. Этот документ выносит вопросы на review целого плана; не приостанавливает независимую документационную работу и не делает вид, что ответы уже получены.

## Переход финансового события: проект алгоритма до отдельного решения

1. Сохранить старые attribution, rewards/reversals/debt и journal; выгрузить контрольные totals из disposable snapshot, не править VDS.
2. Развести идентификаторы старых generation-capture событий и новых confirmed-credit payment events; unique key включает policy/version/source-event, а запрет двойной награды контролирует также происхождение одних и тех же оплаченных единиц, а не только разные строки key.
3. До включения согласовать treatment уже созданных invoice/reserve/quote и доступных PAID балансов. Варианты: явный event cutoff с запретом capture-награды из top-up-rewarded funds; либо завершение старых snapshot obligations с отсрочкой нового top-up trigger для этих источников. Выбор **OPEN**, ни один не включён по умолчанию.
4. Refund нового top-up должен ссылаться на payment credit/reward и кумулятивный уже возвращённый объём. Сначала формула partial refund и округление, затем compensating ledger/reversal/debt; нельзя механически применить генерационный D07 refund как уже подтверждённую политику top-up.
5. Проверить replay webhook, confirmed-credit race, out-of-order refund, смену ставки/cutoff, старый debt и отсутствие reward на manual/test. Нулевые/неизвестные сведения не выдавать за платёж/вознаграждение.
6. Откат — новая policyversion с сохранением journal; не UPDATE/DELETE прошлых денег и не автоматическое включение обеих схем.

## P0 gates последующей реализации

- **B01:** безопасный поддерживаемый однокликовый launch ещё не доказан на real Telegram. В этой фазе эксперимент не запускался; это research gate, не доказанный BLOCKED_PLATFORM_CONSTRAINT.
- **B02:** roster и cutover старых рангов → равные админы; Global_admin и отзыв должны быть защищены на всех старых/новых routes.
- **B03:** валюта/единица/FX/rounding/markup и route snapshot; без решения generic pricing нельзя принимать как определённый финансовый контракт.
- **B04:** top-up reward basis/rate/cutoff/refund/debt и отсутствие двойного вознаграждения требуют решения.
- **B05:** secret storage/egress/SSRF для API-конструктора; нельзя подменять безопасную конфигурацию произвольным выполнением шаблона.
- **B06:** для будущего VDS rollout нужны owner-supplied actual SHA/config inventory и измерения ресурсного baseline; текущий VDS не проверялся и не менялся. Это блокирует deploy, а не данный документационный Draft.

P0/P1 приоритеты нового scope не являются переносом обязательного функционала на STANDARD. Исходная историческая приёмка81/81 остаётся действительной для своего synthetic scope; готовность R1 отдельно NOT_ACCEPTED до новой процедуры.
