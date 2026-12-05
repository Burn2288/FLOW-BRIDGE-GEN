# FLOW-BRIDGE-GEN — R1-19 (GROUP B of DUAL-WAVE-01)

TASK_ID: `DUAL-WAVE-01` / `R1-19`
AUTHORIZATION: `AUTHORIZED_FOR_EXECUTION` (`2026-12-05T17:28:14Z`)
TARGET_LEVEL: `FUNCTIONAL_TEST`
SCOPE: `R1-19.01`–`R1-19.05` / `AC19` / `BC12` / `BC18` / `A63`–`A68` / `API79`–`85`, `API106`, `API123`
SWARM: `V3.0` (`MAX_LEVEL1_WORKERS=10`, Group B `S6`–`S10`, `DEEPSEEK=IDLE`)

## 1. Разрешение владельца и исходная контрольная точка

Владелец `2026-12-05T17:28:14Z` разрешил параллельную разработку `R1-19` в полном предусмотренном Roadmap объёме исключительно на уровне `FUNCTIONAL_TEST` поверх принятого `R1-14` (`BASE_HEAD=1497c2b534bb59f180b79d4aaab0886366b1863b`, `BASE_TREE=7f062ba26553e9c33ab07a49a41c049b3b88b793`).

## 2. Пять критериев R1-19 (`FUNCTIONAL_TEST`)

- **`R1-19.01` (20%):** Единая версионируемая authority платёжных шлюзов и пресетов (`payment_gateway_versions`, `topup_presets`, `topup_orders`, `payments`, `r119_*`): максимум `12` активных пресетов на `(gateway_id, currency)`, порядок `0..9999` + UUID tie-break, уникальность активного `(gateway_id, currency, amount)`, положительный integer `minor_amount`, `preset_id XOR custom amount_minor`, строгий запрет смешения `RUB`/`XTR`/`darkflow_token`, блокировка новых активных `XTR`-пресетов до отдельной политики владельца, CAS preview/confirm/history без удаления пресетов с активными/историческими заказами.
- **`R1-19.02` (20%, dep `R1-19.01`):** Управление доступностью шлюзов с различением `ready`, `disabled`, `unconfigured`, `unavailable`, `deployment_prohibited`; UI-включение не обходит deployment/payments gates; только masked metadata секретов, отказ до внешнего создания invoice.
- **`R1-19.03` (20%, dep `R1-19.02`):** Zero gateways — точный пользовательский текст `«На данный момент пополнения не принимаются»` в Telegram (`TopupUI`, после явной публикации конфигурации R1-19 `revision > 0`) и Mini App (`GET /api/v1/payment-gateways`), прямые `POST /api/v1/topups` отклоняются до создания заказов/внешних запросов; при 1/нескольких шлюзах отображаются реально доступные варианты без hardcoded fallback.
- **`R1-19.04` (20%, dep `R1-19.03`):** Безопасная сверка ранее созданных pending/unknown invoices после disable шлюза (`API106` + `Topups.sync`/`callback`/`check`/`tick`): отключение блокирует только новые invoices, не прерывает authenticated callbacks и synthetic refund/reconciliation; ровно одно зачисление, идемпотентный replay, отказ при mismatch amount/currency/merchant/order, сохранение `unknown` без повторного checkout.
- **`R1-19.05` (20%, dep `R1-19.04`):** Parity Telegram и Mini App через единую серверную authority (`r119_gateways`), `preset_id XOR custom amount_minor`, отказ stale-кнопок после disable, неизменяемый snapshot pending invoice при изменении пресета и отключении шлюза (`Invoice A -> edit preset -> Invoice B -> disable -> stale button denied -> callback A settles once`).

## 3. Запреты и границы

- `FUNCTIONAL_TEST` исключительно; `R1-18`, `R1-20` (ручное начисление явно недоступно в `A63`), `STANDARD`, `HIGH_PRODUCTION`, `main`, frozen PR #118, `merge`, реальные платежи, реальные возвраты, самовольные коммерческие пресеты/`XTR` conversion и самовольный deploy `R1-19` на Test VDS запрещены.
- Сохранены формальные зависимости `R1-03.05`/`R1-07.05` и прежние открытые внешние условия.
