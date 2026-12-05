# FLOW-BRIDGE-GEN — R1-15 (GROUP A of DUAL-WAVE-01)

TASK_ID: `DUAL-WAVE-01` / `R1-15`
AUTHORIZATION: `AUTHORIZED_FOR_EXECUTION` (`2026-12-05T17:28:14Z`)
TARGET_LEVEL: `FUNCTIONAL_TEST`
SCOPE: `R1-15.01`–`R1-15.05` / `AC15` / `BC06` / `BC18` / `A57`–`A59` / `API47`–`51`, `API59`–`61`
SWARM: `V3.0` (`MAX_LEVEL1_WORKERS=10`, Group A `S1`–`S5`, `DEEPSEEK=IDLE`)

## 1. Разрешение владельца и исходная контрольная точка

Владелец `2026-12-05T17:28:14Z` разрешил параллельную разработку `R1-15` в полном предусмотренном Roadmap объёме исключительно на уровне `FUNCTIONAL_TEST` поверх принятого `R1-14` (`BASE_HEAD=1497c2b534bb59f180b79d4aaab0886366b1863b`, `BASE_TREE=7f062ba26553e9c33ab07a49a41c049b3b88b793`).

Зафиксированы сохранённые вердикты предыдущего этапа:
- `PASS_FOR_R1_14_CORRECTED_FUNCTIONAL_SCOPE`
- `SWARM_V3_NORMATIVE_SCOPE = PASS`
- `PASS_FOR_R1_13_FINAL_DISPOSITION_SCOPE` (`PASS_FOR_R1_13_IMPLEMENTED_SCOPE`, `PASS_FOR_R1_13_DEPLOY_IMPLEMENTED_SCOPE`, `PASS_FOR_SWARM_V2_NORMATIVE_SCOPE`)

## 2. Пять критериев R1-15 (`FUNCTIONAL_TEST`)

- **`R1-15.01` (20%, dep `R1-14.05`):** Точная серверная integer/rational/`Decimal` арифметика поверх `darkflow_token` (отказ от float/JS `Number` как финансовой authority), нормализация `base = provider_amount × rate.target_units / rate.source_amount` (1:1 для внутренней единицы), XOR percent (`0..100000` bps) / fixed (`0..1000000` `darkflow_token`) без округления `base`, единый финальный `ceil`, `MAX_RETAIL_UNITS=1000000`, quote TTL `10` мин, cost freshness `15` мин / `valid_until`, FX provenance/expiry, max `12` десятичных знаков `ProviderCost`, запрет `retail=0` без отдельного утверждённого free route и отображение неизвестной цены как `«Цена недоступна. Запуск закрыт.»`.
- **`R1-15.02` (20%, dep `R1-15.01`):** Версионируемый редактор тарифов (`pricing_policy_versions` по `approved_models.binding_id`, совместимая проекция в `task_price_rules` / `task_markup_modes`) с `draft -> preview -> publish -> history -> rollback` новой ревизией, CAS, повторной проверкой ADMIN authority и нулевыми мутациями ledger.
- **`R1-15.03` (20%, dep `R1-15.02`):** Неизменяемый серверный snapshot в существующей `task_price_quotes` (аддитивные столбцы без backfill legacy), совместимый с `R1-14` pinned execution, отбрасывание клиентского `total`/цены, отсутствие silent repricing для действующих неистёкших quote при публикации `N+1`/`N+2`, блокировка выключенного маршрута/допуска до reserve и возврат replacement quote только по истечении TTL.
- **`R1-15.04` (20%, dep `R1-15.03`):** Атомарный идемпотентный контур `confirm -> reserve -> capture / release / refund` через единые `task_wallet` и `ledger`, сохранение `UnknownOutcome -> uncertain` с удержанием резерва и запретом повторного платного POST / платного fallback, отсутствие внешних вызовов внутри финансовой БД-транзакции и полная сохранность баланса.
- **`R1-15.05` (20%, dep `R1-15.04`):** Историческая целостность quote и библиотеки `r106_library` across `Tariff N -> Quote A -> Publish N+1 -> Quote B -> Confirm A -> Rollback N+2` (Quote A остаётся `N`, Quote B — `N+1`, откат создаёт `N+2`, историческая стоимость и provenance неизменны).

## 3. Запреты и границы

- `FUNCTIONAL_TEST` исключительно; `R1-16`/`R1-17`/`R1-18`/`R1-20`/`R1-22`, `STANDARD`, `HIGH_PRODUCTION`, `main`, frozen PR #118, `merge`, реальные платежи/генерации, коммерческие FX/тарифы без данных владельца и самовольный deploy `R1-15` на Test VDS запрещены.
- Сохранены формальная зависимость `R1-14.05` и прежние открытые внешние условия квалификации.
