# Финансовый контракт R1

## DOC-OWNER-CLOSURE-04 — действующая дельта, 02.12.2026

Текущий статус: **READY_FOR_DOCUMENTATION_FREEZE_AUDIT**, только `FUNCTIONAL_TEST`; это подготовка к независимому аудиту, не окончательный freeze. [Распоряжение владельца](sources/DOC_OWNER_CLOSURE_04.md) утверждает продуктовые R1-D01–R1-D09 (9/9); рекомендованные технические параметры согласованы главным аудитором только в делегированных пределах. Точная классификация каждой записи, включая AS_IS и составные условия, — [DECISION_PARAMETERS.json](DECISION_PARAMETERS.json); основания — [DECISIONS](DECISIONS.md). Утверждение продуктовой группы не означает закрытия всех её технических условий.

Исторические `PROPOSED`, `RECOMMENDED_PENDING_OWNER_APPROVAL`, «не утверждено», «до решения» и списки открытых рекомендаций в сохранённом тексте DOC-DEEPENING-02 / DOC-FINALIZATION-03 ниже описывают статус **до** этого распоряжения. Они сохранены для истории и не являются текущими воротами повторного утверждения уже согласованных решений. Неизменённые предметные контракты сохраняют силу как критерии будущей реализации; текущие исключения и уточнения указаны в этой дельте и реестре параметров.

Внешние факты не подтверждены: точный Telegram ID Global_admin, приватные roster/тестовые group/topic IDs, реальные FX/тарифы и секреты, фактическое размещение/восстановление ключей, VDS/DNS/HTTPS и native launch. Архитектура двух доменов утверждена, безопасный однокликовый вход не доказан: `LAUNCH_EXPERIMENT=PREPARED_NOT_RUN`. Новые коммерческие/юридические решения, отсутствующие в распоряжении, не согласуются под видом технических параметров. Реализация, merge, VDS и внешние операции отдельно не разрешены: `IMPLEMENTATION_AUTHORIZED=NO`, `MERGE_AUTHORIZED=NO`, `VDS_MODIFICATION_AUTHORIZED=NO`, `LAUNCH_EXPERIMENT_AUTHORIZED=NO`. Исторические 81/81 не изменены; runtime PASS не заявляется.

D04 утверждает integer tokens, percent/fixed markup, ceil и quote binding10мин; неизвестная себестоимость блокирует заказ. D05 утверждает начальную ставку5%, изменение через админ-панель, учёт возвратов, исключение повторных начислений и manual top-ups. D07 утверждает максимум100000 за одну ручную операцию и отсутствие referral reward от manual credits. Approval не выбирает реальные FX/коммерческие тарифы, live presets, фактический durable T0 или неизвестный XTR mapping; спорные коммерческие последствия basis/debt/refund/zero-cost требуют точной классификации реестра, а не молчаливого нового default.

## Сохранённый контракт и история DOC-FINALIZATION-03

BATCH=DOC-DEEPENING-02 / S4 — FUNCTIONAL_TEST. Родительские R1 и исторические связи определены в [TASKLIST](TASKLIST.md).

Статус: **PROPOSED_FOR_DETAILED_DOCUMENTATION_AUDIT**. Только инженерное ТЗ. IMPLEMENTATION_AUTHORIZED=NO, VDS_CHANGES_AUTHORIZED=NO, MERGE_AUTHORIZED=NO. Ниже «должен» задаёт критерий будущей реализации, а не утверждает её наличие. Коммерческие суммы, курсы, live gateways и реальные начисления этим документом не разрешены.

Источники: [SPEC N7–N8](SPEC.md#n7-тарифы-и-общая-денежная-граница), [DECISIONS](DECISIONS.md), [AC15/18/19/20 и AT-MONEY](ACCEPTANCE.md), действующий [C-011 v1](../../contracts/C-011-V1-FUNCTIONAL-TEST.md). R1-D04/D05/D07 и все числовые рекомендации ниже имеют статус **RECOMMENDED_PENDING_OWNER_APPROVAL**. Они не закрывают прежний открытый D-03. Требование top-up trigger уже задано владельцем; новая ставка и cutoff ещё не утверждены.

## 1. Граница с существующей системой

| Существующая authority | Что сохраняется | Проект R1 |
|---|---|---|
| `users.id uuid`, `identities.external_id bigint` | Telegram ID не становится user PK. Поиск username не создаёт аккаунт | Все команды используют существующий user UUID; signed Telegram identity разрешается сервером |
| `wallets(user_id,mode)`, `available/reserved bigint`, `ledger` | Один кошелёк на пару user/mode, `demo` и `live` изолированы. Append-only ledger и deferred wallet consistency | Расширение допустимых проводок и guards, без второго кошелька и прямого UPDATE баланса из сервиса |
| `quotes/jobs` и `task_price_quotes/task_dispatch`, provider jobs | Два существующих семейства контрактов сохраняют свои IDs и guards | Общий фасад читает и направляет команду в исходное семейство, не переносит резерв на чужой job ID |
| `wallet_funding_lots`, `wallet_funding_allocations`, `referral_policy_snapshots`, rewards/reversals/repayments | Provenance, debt и immutable attribution не теряются | Дополнительные policy/credit lineage snapshots по DATA_MODEL; новые V2 obligations не вставляются в V1-only schema как будто это capture |
| `payments`, `topup_orders`, `topup_adjustments`, `wallet_debts` | Payment debt и referral debt различны | Gateway/preset revisions и V2 credit reward связаны с исходным payment/credit |

Проверенные исходники: `src/elevenbot/pricing.py`, `task_wallet.py`, `topups.py`, `referral_rewards.py`, `referral_reward_policy.py`; migrations 001/002/026/034/042/048–056. Это чтение исходников, не runtime-проверка.

Фактические особенности, обязательные для совместимости:

- `apply_movement` проверяет owner/mode и сумму legacy job; guards task движений проверяют quote total и наличие резерва. `task_reserve/task_capture/task_release/task_refund` допустимы только в `live`, без `job_id/payment_id`, через `task_quote_id`. Нельзя объявить универсальный `mode=demo` task path уже существующим.
- `wallets` имеет PK `(user_id,mode)` и nonnegative guards. Ledger event key уникален; отдельные индексы допускают один reserve и один capture **или** release на исходный job/quote. Сервис не должен обходить эти guards через generic movement.
- `task_wallet.settle_task_tokens` списывает выполненную работу даже при неудаче Telegram delivery. `completed`, успешное video или ready/delivered image дают capture; interrupted/rejected дают release; uncertain сохраняет hold. Не всякое provider failed означает доказанный возврат.
- Migration 042 разрешает `task_refund` только после matching полного capture и receipt `full_refund`, один раз. Partial provider receipt идёт на reconciliation. Новое правило partial **платёжного** refund не разрешает partial **генерационный** refund.
- Текущий pricing пересчитывает цену при confirm и может вернуть replacement quote; старое содержимое quote не переписывает. R1 предлагает описанную ниже binding policy; это изменение поведения, а не утверждение текущей реализации.
- C-011 v1: reward от proven PAID capture, isolated FUNCTIONAL_TEST gate, snapshot 500 bps при reserve; funding order PROMOTIONAL → REFERRAL → PAID → UNKNOWN_LEGACY. Новые V2 top-up rewards ещё не действуют.

## 2. Типы и денежные единицы

Общие DTO и физические поля определяются [DATA_MODEL](DATA_MODEL.md), транспорт — [API_CONTRACTS](API_CONTRACTS.md). Этот документ владеет формулами и экономическим смыслом; BC06/07/12/13/14/18 в [BACKEND_CONTRACTS](BACKEND_CONTRACTS.md) используют их без второй реализации правил.

| Тип | Точный контракт |
|---|---|
| `UserId`, `QuoteId`, `PaymentId`, `LedgerId` | UUID соответствующей существующей сущности |
| `TelegramId` | signed int64 БД; положительный для личной identity; wire decimal string |
| `Units` | Целое 0…9223372036854775807; wire canonical decimal string без exponent, пробелов, знака `+`; для команд credit/reserve строго >0 |
| `SignedUnits` | bigint delta, wire decimal string; сумма проверяется до cast, MIN bigint не принимается как amount для abs |
| `ExternalMoney` | `{currency:RUB\|XTR, minor_amount:Units}`; RUB — копейки, XTR — целые Stars, precision=0 |
| `ProviderCost` | `{amount:decimal-string, unit:string, provider_id:string, source_ref:string, estimate:boolean, observed_at:UTC, cost_revision:string}`; конечное неотрицательное число, до 12 десятичных знаков |
| `Rate` | `{revision:string, source_amount:positive decimal-string, target_units:positive decimal-string, source_unit:string, provider_id:string, effective_at:UTC}`; точное отношение |
| `OperationContext` | server-resolved actor UUID, current authority, request/correlation ID, idempotency key, UTC time; клиент не задаёт actor/target authority |
| `Receipt` | `{operation_id:UUID, state:string, ledger_ids:UUID[], replay:boolean, event_ids:UUID[], balances:{mode,available:Units,reserved:Units}}` |

Внутренняя единица — существующий `darkflow_token`, отображение «токенов DarkFlow | Gen». Это не RUB, не XTR и не токен модели. Float/JS Number для денег запрещён. UI форматирует строки, сервер считает integer/rational/decimal exact. Ledger хранит целые единицы; provider cost остаётся в исходной единице. Финансовая статистика не складывает RUB+XTR и не называет estimate фактической себестоимостью. При неизвестной цене/FX UI выводит «Цена недоступна. Запуск закрыт.», не 0.

## 3. Цены, FX, наценка и quote

Нормализация: `base = provider_amount × rate.target_units / rate.source_amount`. Для internal-token source отношение 1:1. Percent markup: `retail = ceil(base × (10000 + markup_bps) / 10000)`. Fixed markup совместимости: `retail = ceil(base + fixed_internal_units)`. Не применять оба вида одновременно; не округлять base до markup. `ceil(n/d)=(n+d−1) div d` для неотрицательных целых n,d после приведения rational. Decimal display не используется для обратного расчёта.

Существующий приоритет rules сохраняется: model-specific manual → provider general → global; mode `general` отключает model override. В quote записываются выбранные scope/kind/revision, а не только итог. Наценка из старого percent поля конвертируется точно: 5%=500 bps; неподдерживаемая дробность не округляется молча, а блокирует публикацию до решения.

Конкретные рекомендации R1-D04 (**RECOMMENDED_PENDING_OWNER_APPROVAL**): percent 0…100000 bps (0…1000%), отрицательная наценка запрещена; fixed 0…1000000 внутренних единиц; максимальный retail quote 1000000; TTL 10 минут; FX revision без срока/подтверждённого источника не публикуется, default максимальный возраст provider cost observation 15 минут. Это тестовые технические границы для защиты от ошибок ввода, не коммерческий курс или бюджет. Владелец должен утвердить сами FX пары/значения и live limits отдельно. Для подтверждённого фиксированного договорного тарифа можно задать явный valid_until вместо 15 минут; источник и expiry сохраняются. Нулевая подтверждённая себестоимость допустима как отдельный free route только после явного выбора политики; по умолчанию paid quote с retail=0 закрыт, unknown≠free.

`QuoteSnapshot` содержит quote ID/owner/mode, исходный request hash и schema revision, provider/model/binding/route revision, provider cost, точный FX ratio/revision, markup revision/kind/scope, rounding=`CEILING`, total Units, funding policy revision, created/expires timestamps и estimate flag. Prompt/media references остаются в существующем request/job контракте, деньги не доверяются клиенту.

Рекомендуемая R1 binding policy: до expiry действуют сохранённые стоимость и маршрут. Изменение тарифов создаёт новые quotes, не переоценивает старый. При отключении route, отзыве допуска, несовместимости capability или отсутствии funds confirm отклоняется до reserve. Истёкший quote получает replacement с новым ID и требует нового явного подтверждения, автоматического согласия на новую цену нет. Accepted quote не истекает задним числом; изменение параметров всегда новый quote. Publish/rollback тарифа сами проводок не создают.

## 4. Транзакции, блокировки, idempotency

Все денежные команды имеют атомарную границу: проверка current authority/ownership → locks → проверка предикатов → append-only postings/provenance/obligations → domain state → audit и durable events → commit. HTTP/Telegram delivery и внешний provider/gateway call выполняются вне БД-транзакции. При timeout внешнего create исход сохраняется unknown; повтор платного create не делается вслепую.

Проект общего lock order для всех новых writers: (1) текущая authority/admission и policy revision fence; (2) общий referral settlement advisory fence, если операция затрагивает referral; (3) все затронутые `(user UUID, mode)` wallet rows в лексикографическом порядке; (4) quote/job/payment rows по stable ID; (5) funding lots по id; (6) obligations/debt/idempotency receipt. Для quote-only publish достаточно policy lock и revision CAS. Нельзя брать referral fence после wallet lock: текущий task settlement уже берёт referral fence первым; существующий top-up sync берёт wallet раньше payment и требует согласованного расширения при добавлении referral. Старые writers и triggers должны быть включены в cutover, иначе новый порядок сам по себе deadlock не устраняет. Внешний remote-id lock topups берётся до короткой транзакции; не держать её во время HTTP. Это обязательный seam BC07/12/14, не доказанное свойство текущего кода.

Ключ команды scoped по operation+actor+key; тот же key и тот же canonical payload hash возвращает сохранённый receipt. Тот же key с другим payload → `IDEMPOTENCY_CONFLICT`, ноль новых проводок. Economic uniqueness дополнительно: один reserve и settlement на job/quote, один credit на payment canonical transaction, одна reward obligation на source credit/policy, cumulative reversal не выше original reward. Delivery ID webhook не является economic key. Deadlock/serialization retry ограничен 3 попытками с jitter, только для всей DB-транзакции с тем же key, без повтора external create. Число попыток — инженерная рекомендация, не денежное разрешение.

Durable event envelope: `{event_id:UUID,type:string,aggregate_type:string,aggregate_id:string,version:int,occurred_at:UTC,correlation_id:string,causation_id:string,payload:object}`. Суммы в payload — decimal strings. Consumer dedup по event_id; notification fail не откатывает денежный commit. Секреты, полный prompt, payment token и приватные media URL в события не входят.

## 5. Реестр финансовых команд

Общие ошибки: `AUTH_REQUIRED`, `FORBIDDEN`, `ADMISSION_REVOKED`, `NOT_FOUND` (также чужой ID), `VALIDATION_ERROR`, `IDEMPOTENCY_CONFLICT`, `REVISION_CONFLICT`, `FINANCE_UNAVAILABLE`. При любой ошибке до commit balances/ledger fingerprints неизменны. В каждой строке ниже `ctx` — OperationContext, выход — Receipt либо указанный DTO; эти команды внутренние и не создают дополнительные HTTP routes независимо от API_CONTRACTS.

| ID / связь | Вход → выход | Предусловия и атомарная последовательность | Состояния, события и специальные ошибки |
|---|---|---|---|
| FC01 / BC06 CalculateQuote | ctx, owner UserId, existing request/schema/binding refs → QuoteSnapshot | Owner/admission; capability validate до cost probe; получить bounded read-only cost; под policy lock проверить revision, нормализовать и сохранить immutable snapshot; денег не двигает | pending; `finance.quote.created`; `COST_UNKNOWN`, `FX_MISSING`, `RATE_STALE`, `PRICE_OVERFLOW`, `ROUTE_DISABLED` |
| FC02 / BC06/07 ConfirmReserve | ctx, quote UUID → receipt + existing job reference | Только owner, pending/unexpired и разрешённый route; lock wallet; payment debt/review guard; available≥total; snapshot funding allocations; existing dispatch/job и reserve в одной транзакции | pending→accepted, job queued; `finance.reserved`; `QUOTE_EXPIRED`, `QUOTE_CHANGED`, `INSUFFICIENT_FUNDS`, `PAYMENT_REVIEW`, `ALREADY_ACCEPTED` с owned receipt |
| FC03 / BC06 CancelQuote | ctx, quote UUID → receipt без ledger | Owner; pending→cancelled CAS; accepted job cancel через BC07, а не удаление резерва | `finance.quote.cancelled`; accepted → `CANCEL_NOT_ALLOWED` |
| FC04 / BC07 Capture | worker ctx, job reference, durable result evidence → receipt | Проверить fence и исходное family, reserve snapshot; успех и durable result; append `(da=0,dr=−total)`; V1 reward только из V1 allocation | reserved→captured; `finance.captured`; `RESERVE_MISSING`, `SETTLEMENT_CONFLICT`, `OUTCOME_UNPROVEN` |
| FC05 / BC07 Release | worker ctx, job reference, unbilled/cancel evidence → receipt | Отказ до оплаченного выполнения/доказанная отмена; `(da=+total,dr=−total)`; восстановить те же lots; repay restored referral debt в той же транзакции по действующему addendum | reserved→released; `finance.released`; unknown→`RECONCILIATION_REQUIRED`, capture→`SETTLEMENT_CONFLICT` |
| FC06 / BC07 GenerationRefund | authorized reconciliation ctx, captured reference, provider receipt ID → receipt | Только существующее разрешённое основание full refund и matching full capture; `(da=+total,dr=0)`; исходный состав funding; V1 reward reversal/debt и restored referral repay атомарно | captured→refunded; `finance.generation.refunded`; partial→`RECONCILIATION_REQUIRED`, `REFUND_EXCEEDS_CAPTURE`, `RECEIPT_MISMATCH` |
| FC07 / BC06/18 PreviewPublishPricing | admin ctx, scope, cost/rate/markup revision proposal, expected_revision, preview hash → preview DTO или published revision | Current ADMIN; preview без денег; validate формулы/limits; confirm повторяет authority и CAS; audit и новая revision; rollback тоже новая revision | draft→published/superseded; `finance.pricing.published`; `PREVIEW_STALE`, `REVISION_CONFLICT`, `APPROVAL_REQUIRED` для live policy |
| FC08 / BC13 PreviewManualCredit | admin ctx, target UUID либо username selector, amount Units, reason → signed/bound preview ID, resolved target, mode, before/projected after, expiry | Только существующий однозначный пользователь; current username resolution; reason 5…500 символов; amount 1…100000; funding PROMOTIONAL с source_kind MANUAL; никакой payment строки | preview, TTL 5 минут; `TARGET_UNKNOWN`, `TARGET_AMBIGUOUS`, `AMOUNT_LIMIT`, `MANUAL_DISABLED` |
| FC09 / BC13 ConfirmManualCredit | admin ctx, preview UUID, idempotency key → receipt | Recheck actor/target/preview, lock wallet, проверить actual before и preview revision; при изменении баланса вернуть новый preview; одна ledger credit+PROMOTIONAL lot+audit+event. Если транспорт повторяет target/amount/reason, они должны точно совпасть с preview; API не позволяет переопределить их при confirm | preview→committed; `finance.manual.credited`; `PREVIEW_STALE`, `TARGET_CHANGED`, `FORBIDDEN`; replay возвращает тот же receipt |
| FC10 / BC12 CreateTopup | owner ctx, gateway ID, preset UUID XOR custom amount_minor Units, currency, expected config revision, key → server quote и existing payment/order DTO | Server берёт amount/currency из active preset либо проверяет custom amount по server allow_custom, min/max, currency/unit и gateway policy; selector preset_id XOR custom amount_minor обязателен. Оба пути получают server quote; gates deployment+payment+gateway+owner; snapshot rate и credits; создать order DB, затем claimed external create; сохранять unknown без повторного invoice | new→creating→pending/unknown/error; `finance.topup.created`; `TOPUPS_DISABLED`, `PRESET_STALE`, `CUSTOM_AMOUNT_DISABLED`, `AMOUNT_OUT_OF_RANGE`, `AMOUNT_SELECTOR_CONFLICT`, `CURRENCY_UNSUPPORTED`, `GATEWAY_UNAVAILABLE` |
| FC11 / BC12/14 ConfirmPaidCredit | gateway worker ctx, canonical provider transaction/payment ID, authenticated evidence → receipt | Не доверять клиентскому success; сверить merchant/order/amount/currency; policy boundary lock; wallet(s); payment; один confirmed credit, payment-debt repayment отдельно, V2 eligible obligation/rate snapshot; event и state в одном commit | pending/unknown→paid; `finance.topup.credited`, `finance.referral.recognized`; `PAYMENT_MISMATCH`, `UNVERIFIED_PAYMENT`, `PAYMENT_REVIEW` |
| FC12 / BC12/14 PaymentRefundOrChargeback | reconciliation ctx, payment ID, canonical cumulative refunded minor, evidence → receipt/review case | Сумма monotonic≤original; external→internal cumulative conversion только утверждённым gateway snapshot; delta reversal existing payment semantics, отдельный payment debt при недостатке; V2 reward reversal по original rate, referral funds/debt отдельно | paid→partially_refunded/refunded/review; `finance.topup.reversed`, `finance.referral.reversed`; `REFUND_MAPPING_UNAPPROVED`, `REFUND_REGRESSION`, `RECONCILIATION_REQUIRED` |
| FC13 / BC14 PublishReferralPolicy | admin ctx, expected revision, rate_bps integer, approved boundary reference → revision | Current ADMIN; rate 0…10000, 0 отключает только будущие awards; approval evidence для initial cutover; policy fence и CAS; не пересчитывать existing credits/reservations/debt | `finance.referral.policy.published`; `CUTOFF_NOT_APPROVED`, `REVISION_CONFLICT` |
| FC14 / BC12/18 PublishGatewaysPresets | admin ctx, expected revision, gateway enabled/order, presets[] → config revision | Validate currency/positive minor/min≤preset≤max/unique gateway+currency+amount/order; preview diff; current authority+CAS+audit; секреты не в DTO; disable касается новых счетов | `finance.gateways.published`; `PRESET_DUPLICATE`, `INVALID_LIMITS`, `LIVE_GATE_CLOSED` |

FC08 reason bounds и TTL, FC09 требование нового preview при изменении before — рекомендации **RECOMMENDED_PENDING_OWNER_APPROVAL**: уменьшают вероятность подтверждения не того пользователя/итогового баланса. Не требуют неизменности username как identity: preview связывается с UUID; если первоначальный selector больше не соответствует показанному пользователю, нужен повторный preview. Ручные дебиты, bulk credits, cashout и transfer не входят в эти команды.

## 6. Reserve, settlement и инварианты

| ID | Проверяемый инвариант |
|---|---|
| FI01 | Для каждой пары user/mode available=sum(da), reserved=sum(dr), оба ≥0; другие modes не участвуют |
| FI02 | Reserve переносит ровно total из available в reserved, не меняет available+reserved |
| FI03 | Один reserve завершается ровно capture либо release; unknown не эквивалентен release |
| FI04 | Capture списывает только существующий reserve, delivery retry не списывает снова |
| FI05 | Full generation refund не выше matching capture и только по guarded receipt; partial не маскируется как full |
| FI06 | Sum allocations равна debit; все lots принадлежат тому же user/mode; restore возвращает исходный состав |
| FI07 | Quote не меняется задним числом; stale confirm не создаёт автоматически согласованную новую цену |
| FI08 | Idempotency replay не меняет деньги; economic uniqueness сохраняется при новых webhook delivery IDs |
| FI09 | Test/manual/promo/referral/unknown не превращаются в proven paid и не дают V2 reward |
| FI10 | Для source purchased units CAPTURE_V1 и TOPUP_V2 взаимно исключаются, в том числе mixed reserve и rollback |
| FI11 | Reward/reversal использует original rate/version; cumulative reversal ≤ original reward |
| FI12 | Referral debt не погашается произвольным bought balance; payment debt имеет отдельную действующую защиту расходов |
| FI13 | Ledger/audit/attribution/history immutable; исправление — новая компенсирующая проводка/revision |
| FI14 | Неуспех уведомления/аналитики не откатывает credit/settlement и не создаёт повторный reward |
| FI15 | Current authority и business gates проверяются на confirm, не только при открытии формы |
| FI16 | FX и amount имеют единицу и provenance; overflow/NaN/unknown отвергаются до любой проводки |

## 7. Точная линия перехода CAPTURE_V1 → TOPUP_V2

Ниже полностью сохраняется рекомендуемая схема DECISIONS R1-D05, **RECOMMENDED_PENDING_OWNER_APPROVAL**. Тестовая ставка 5%=500 bps не становится боевой ставкой по факту наличия текста.

1. Durable T0 — revision/идентификатор транзакции переключения в БД, не timestamp процесса. Policy lock сериализует boundary с confirmed credit. До T0 действует CAPTURE_V1; новые атомарно confirmed eligible paid credits с T0 получают TOPUP_V2. Rate snapshot берётся при durable credit.
2. Существующие доказанные PAID lots и их reservations до T0 получают CAPTURE_V1; сохраняют прежние snapshot obligations. UNKNOWN_LEGACY остаётся неизвестным. Нет достоверной цепочки credit→lot→allocation — reconciliation case, а не придуманная eligibility. Исторические rewards/debts/attribution не пересчитываются.
3. Invoice создан до T0, confirmed credit после T0 → TOPUP_V2. Owner отдельно подтверждает это pending invoice правило. Уникальный payment-credit key и policy lock исключают split policy при concurrent webhook/cutover.
4. Каждый V2 lot хранит source credit LedgerId, исходный PaymentId, marker TOPUP_V2, policy revision, rate revision/bps, eligible basis и attribution reference. Proven PAID без policy marker недостаточно. Reward obligation уникальна по source credit, даже если webhook имеет новый delivery ID. V1 capture награждает только V1 часть proven PAID; V2 часть не награждается при capture никогда.
5. Mixed reserve сохраняет lot IDs, количества, V1/V2 marker и соответствующие snapshots; settlement не читает текущую ставку. Порядок категорий прежний. Рекомендуется внутри PAID сохранить existing lot-id order без предпочтения V1/V2, чтобы cutoff не менял экономику расходования.
6. `reward=floor(basis_units×rate_bps/10000)`. Basis — подтверждённые купленные внутренние единицы credit, без manual/promo/test/referral и без внешних fees. Если подтверждённая сумма не соответствует invoice, credit не создаётся. Если payment debt repayment уменьшил spendable balance, basis остаётся исходным confirmed purchased credit: изменение этой рекомендации требует отдельного owner решения. Это явное уточнение, не утверждённая новая льгота.
7. Для cumulative refunded internal basis R: `permitted=floor((basis−R)×original_rate_bps/10000)`; desired cumulative reversal=original reward−permitted, delta=desired−already reversed. Верхняя граница original reward. При отсутствии утверждённого external partial→internal mapping outcome идёт на reconciliation, без fake success. Generation refund V2 lot восстанавливает его V2 происхождение и не отменяет top-up reward, пока сам payment не возвращён.
8. Reversal использует доступные REFERRAL funds, shortfall — отдельный referral debt; купленный баланс произвольно не списывается. Новые rewards repay-first с ссылкой на долг/event. Release/authorized generation refund восстанавливают исходные категории; restored REFERRAL в той же транзакции погашает debt по C-011 ADDENDUM-01. Payment debt остаётся самостоятельным, не смешивается с referral debt.
9. Rollback — новая policy revision для будущих credits; V2 lots не становятся capture-eligible. Нельзя активировать старый writer, который видит только PAID и начисляет V1 на V2. Cutover должен fence всех writers/readers. До будущего включения нужны disposable lineage dry-run, mixed reserve, boundary race, pending invoice, replay, rate change, refund, debt и rollback probes. Здесь они NOT_RUN.

Data seam: lineage расширяет существующие `wallet_funding_lots/allocations` и policy snapshots; V2 obligation с source-credit key не должна нарушать V1 `referral_rewards.capture_id` FK/guards. Конкретное дополнительное представление obligations определяется DATA_MODEL, без новой независимой wallet authority. Старые source families (включая legacy capture) сохраняют исходные ограничения: этот текст не делает их автоматически eligible для реализации V2.

## 8. Платёжные шлюзы и пресеты

Действующий Platega path в `topups.py`: amount в копейках, RUB; rate snapshot в topup_orders; `credits=floor(minor×rate_tokens/(100×rate_rubles))`, 1…10^12; gate зависит от topup mode, payments enabled, backend, merchant/secret и adapter enabled. Canonical status подтверждается server-to-server, проверяются merchant, remote ID, order, amount/currency. Unknown create не повторяется, canonical recovery ищет прежний order. Partial/chargeback сейчас используют cumulative `ceil(original_credits×returned_minor/original_minor)` и payment debt, а не referral алгоритм. Это описание существующей ветви, не разрешение live Platega и не автоматическое утверждение нового общего коммерческого курса.

XTR legacy payments сохраняют отдельный currency/charge identity и собственный подтверждённый credit snapshot. XTR не RUB и не выводится через RUB display rate. До owner approval отдельной XTR→internal conversion, возвратов и gateway limits новые R1 XTR presets не публикуются. Новая gateway abstraction не даёт разрешения обойти Telegram/platform payment requirements.

Рекомендация для R1 refund mapping (**RECOMMENDED_PENDING_OWNER_APPROVAL**): сохранить Platega cumulative ceil, закрепив его как gateway policy revision; для ещё не утверждённого XTR mapping ничего не вычислять автоматически. Например 3 купленных единицы за 100 копеек, returned 1 копейка → ceil(3/100)=1; returned 2 копейки → по-прежнему 1, delta=0; full→3. Это консервативно для recovery payment debt, но может дать непропорциональное раннее уменьшение small balance; именно поэтому требуется явное одобрение. V2 reward reversal получает resulting cumulative returned internal units с той же immutable revision. Возврат денег у gateway — отдельно разрешённая внешняя операция; FC12 обрабатывает подтверждённый факт и не запускает real refund API в этой фазе.

Preset DTO: `{id:UUID,gateway_id:string,currency:RUB|XTR,minor_amount:Units,order:int,active:boolean,config_revision:string}`. Gateway DTO: `{id:string,enabled:boolean,supported_currencies:string[],minimum_minor:Units,maximum_minor:Units,order:int,revision:string,availability:ready|disabled|unconfigured|unavailable}`. Рекомендуются максимум 12 active presets на gateway/currency, order 0…9999, unique amount в пределах gateway/currency; при равном order tie-breaker UUID. Числа имеют статус **RECOMMENDED_PENDING_OWNER_APPROVAL**, чтобы ограничить форму и длину меню; конкретные суммы пресетов оставлены owner-supplied, демонстрационные 10000/50000 копеек не включаются в настройки автоматически.

Существующий custom amount из `topup_ui.py` сохраняется: новый контракт не ограничивает пополнение пресетами. Серверный gateway config содержит `allow_custom:boolean`, положительные `minimum_minor/maximum_minor`, currency/unit и conversion policy. Request задаёт ровно один selector: `preset_id` либо `custom amount_minor`; оба или ни одного → `AMOUNT_SELECTOR_CONFLICT`. Custom допускается только при allow_custom и в пределах min/max, при supported currency; клиентский credits/FX/total не принимается. Значения финансовых лимитов и allow_custom defaults — **RECOMMENDED_PENDING_OWNER_APPROVAL** в R1-D04, а не новый десятый реестр решений. До утверждения новых параметров действующие ограничения не объявляются отменёнными.

Invoice фиксирует gateway/config IDs/revisions, selector kind preset/custom, preset ID/revision только для preset, merchant reference, external amount/currency, credits и conversion policy, owner/mode и expiry. При изменении preset старый invoice сохраняется. Disable запрещает новые invoices обоим клиентам и прямому API, но сохраняет canonical status/webhook/reconciliation/refund старых. При всех выключенных gateways точный текст: «На данный момент пополнения не принимаются». Gateway unavailable отличается от disabled; неизвестная сумма не показывается как 0. Ни один UI toggle не включает production transport без deployment/payment approval gates.

## 9. Числовые примеры и отрицательные сценарии

Все данные ниже **синтетические**, не тариф, не actual user balance и не утверждение проведённой операции.

| ID | Вход | Ожидаемый результат |
|---|---|---|
| FE01 | cost 0.125 USD, synthetic rate 80 units/USD, markup 500 bps | base=10; gross=10.5; quote=11, один финальный ceil |
| FE02 | cost 0.03 provider units, ratio 10/3, markup 0 | base=0.1; quote=1, а не 0 |
| FE03 | base=2, fixed markup=1 | quote=3; historical D-02 2→3→2 остаётся своим узким fixture, этот пример не разрешает общий live tariff |
| FE04 | wallet A=100,R=0, quote=11 | reserve A=89,R=11; capture A=89,R=0; delivery retry unchanged; альтернативный release A=100,R=0 |
| FE05 | captured 11, verified full provider refund | task_refund +11 available; повтор receipt unchanged; partial receipt 5 не создаёт wallet credit |
| FE06 | manual preview A=30, amount=100000 | proposed after=100030, PROMOTIONAL/MANUAL, no payment/no reward; 100001,0,−1 отвергаются |
| FE07 | V2 confirmed purchased credit=1001, rate=500 | reward=floor(50.05)=50; изменение rate до 1000 после credit не меняет 50 |
| FE08 | FE07 cumulative returned units=201 | permitted=floor(800×500/10000)=40; cumulative reversal=10; повтор без delta; full refund даёт cumulative reversal=50 |
| FE09 | reversal 10, available referral=4, purchased available=200 | referral debit=4, referral debt=6, purchased остаётся 200; future reward 9 гасит 6, net referral credit=3 |
| FE10 | mixed reserve PAID V1=60,V2=40, обе test rates=500 | V2 credit уже дал 2 при top-up; capture reward только floor(60×500/10000)=3, V2 повторно 0 |
| FE11 | invoice до T0, credit 200 после T0, snapshot500 | marker V2; top-up reward10; последующий capture reward0; без утверждённого pending-rule переключение закрыто |
| FE12 | synthetic RUB preset10000 коп., rate1000 units/100 RUB | credits1000; invoice snapshot не меняется после нового display rate; это не утверждённый курс |
| FE13 | credit3 за100 коп., cumulative refunds1/2/100 коп. | returned units1/1/3, deltas1/0/2 по предлагаемому gateway ceil; new V2 mapping до approval не активируется |
| FE14 | restored REFERRAL=7, outstanding referral debt=5 | restore+7 и отдельный linked repay−5 в одном commit; net+2; PROMOTIONAL/PAID части restore не используются |

| ID | Отрицательный случай | Обязательный исход/проверка |
|---|---|---|
| FN01 | forged total, price, target owner, mode, quote/job family | schema/ownership reject; ledger и обе mode balances unchanged |
| FN02 | unknown cost, missing FX, stale source, NaN, infinity, bigint overflow | fail closed до reserve; корректная единица в error, не «бесплатно» |
| FN03 | concurrent confirms из bot и Mini App | один reserve/job; replay receipt либо owned already accepted; без повторного provider create |
| FN04 | capture и release конкурентно, worker stale fence | ровно один settlement; loser conflict; reserve не становится отрицательным |
| FN05 | provider timeout после create или uncertain terminal | hold сохранён, reconciliation; нет платного fallback/повторного create |
| FN06 | webhook signature верна, но merchant/order/amount/currency неверны | credit/reward отсутствуют, review evidence безопасно сохранено |
| FN07 | один payment с новым webhook delivery ID и replay после restart | один credit/reward; dedup по economic source, не delivery ID |
| FN08 | manual/promo/demo/referral credit, self referral либо no attribution | V2 reward=0; immutable attribution не дописывается задним числом ради награды |
| FN09 | stale admin session/роль отозвана между preview и confirm | FORBIDDEN, ноль проводок/config publish |
| FN10 | username поменял владельца либо before balance изменился | новый target/balance preview, старый confirm закрыт |
| FN11 | stale preset после disable, custom при allow_custom=false/вне min/max, оба selector, direct invoice API при zero gateways | deny; старые webhooks продолжают безопасно сверяться |
| FN12 | boundary race/rollback/старый worker видит V2 как PAID | fencing deny; нельзя двойной V1+V2 reward; reconciliation вместо выдуманного lineage |
| FN13 | cumulative refund уменьшился/выше original, partial mapping отсутствует | reject/review без отрицательного reversal и fake success |
| FN14 | notification недоступна после commit | деньги committed; retry event delivery по idempotency; ledger не повторяется |

Критерии будущей проверки: FC01–14, FI01–16, FE01–14 и FN01–14 должны быть связаны с AC15/18/19/20, AT-MONEY/AT-RECOVERY и R1-15/18/19/20. Проверки конкурентных денег выполняются после разрешения реализации на disposable PostgreSQL с текущими guards, двумя клиентами и сравнениями ledger/provenance/debt totals до/после. Документ не утверждает ни одного runtime PASS.

## 10. Что остаётся закрыто до решения владельца

R1-D04: коммерческие FX значения/источники, markup/quote bounds, fixed compatibility, quote binding и zero-cost policy. R1-D05: 500 bps test rate, durable T0, pending invoices, proven legacy lineage, basis до/после payment debt repayment, refund mapping, debt и rollback. R1-D07: 100000 limit, PROMOTIONAL/MANUAL category, reason/preview TTL. Gateway activation, actual presets/min/max, Platega policy revision и XTR conversion остаются отдельными pending параметрами. Технические DTO/locks/IDs — проект инженерного контракта; отсутствие owner approval денежных параметров не подменяется утверждением о готовности.

## DOC-FINALIZATION-03 — адресная проверка S4

[DOMAIN_LIFECYCLES.json](DOMAIN_LIFECYCLES.json) фиксирует адресные BC/API/DM/AC связи всех46 функций, состояния, guards, инициатора, побочный эффект и recovery. Пустой API список означает внутреннюю команду с объяснением, а не новый HTTP route. Реестр parameters собирает конкретные числовые и операционные рекомендации этих четырёх контрактов под существующие R1-D04–D09; все имеют статус RECOMMENDED_PENDING_OWNER_APPROVAL. Синтетические fixtures и действующие legacy guards не становятся рекомендуемыми коммерческими настройками.

Все14 FE примеров независимо пересчитаны exact Fraction/integer arithmetic; входы, формулы, нормализованные результаты и сравнение сохранены в [FINANCE_EXAMPLE_CHECKS.json](FINANCE_EXAMPLE_CHECKS.json). Совпадение арифметики не доказывает runtime, конкурентную безопасность или утверждение policy. Реальных платежей, генераций и внешних запросов не было.
