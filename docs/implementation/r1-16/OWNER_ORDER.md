# FLOW-BRIDGE-GEN — R1-16 (GROUP A of DUAL-WAVE-02)

TASK_ID: `DUAL-WAVE-02` / `R1-16`
AUTHORIZATION: `AUTHORIZED_FOR_EXECUTION` (`2026-12-05T20:31:25Z`)
TARGET_LEVEL: `FUNCTIONAL_TEST`
SCOPE: `R1-16.01`–`R1-16.05` / `AC16` / `BC07` / `TG04`, `TG10`–`TG45`, `TG81`, `TG90`–`TG91`
SWARM: `V3.0` (`MAX_LEVEL1_WORKERS=10`, Group A `S1`–`S5`, `DEEPSEEK=IDLE`)

## 1. Разрешение владельца и исходная контрольная точка

Владелец `2026-12-05T20:31:25Z` разрешил параллельную разработку `R1-16` в полном предусмотренном Roadmap объёме исключительно на уровне `FUNCTIONAL_TEST` поверх принятого состояния `DUAL-WAVE-01-CORRECTION-R1` (`BASE_HEAD=633c56076fb49195a5d42baeb9921068ce782a8a`, `BASE_TREE=4eb0c2d583527176342daccccb335e6b53c8bd22`), параллельно с `R1-22` (Группа B) и после закрытия pre-deploy gate `LEGACY-01` + штатного deploy `R1-15`/`R1-19` (`215defa833103872b50c7f172b8480e2dda1d422` / `079`–`081`).

## 2. Пять критериев R1-16 (`FUNCTIONAL_TEST`, строго по frozen `ROADMAP.md`)

- **`R1-16.01` (`deps: R1-05.05,R1-14.05,R1-15.05`, 20%):** Четыре `category→model` Telegram студии без обязательного агрегатора; критерий: каждая из четырёх категорий открывает модели без обязательного aggregator step.
- **`R1-16.02` (dep `R1-16.01`, 20%):** Динамические inputs и upload по общей server schema; критерий: required file/voice/ratio/duration validated сервером; unsupported combination denied.
- **`R1-16.03` (dep `R1-16.02`, 20%):** Server quote, цена/баланс и confirm/cancel до оплаты; критерий: до confirm видны model/unit/price/balance; cancel не резервирует деньги.
- **`R1-16.04` (dep `R1-16.03`, 20%):** Job status/result/download с safe failure/unknown; критерий: provider unknown не показывается success, result download требует ownership.
- **`R1-16.05` (dep `R1-16.04`, 20%):** Четыре полных прохода, duplicate submit и библиотека без лишнего списания; критерий: image/video/speech/music дают одну работу и одно списание при duplicate callback.

## 3. Запреты и границы

- `FUNCTIONAL_TEST` исключительно; `R1-17` (Mini App студии), `R1-18`, `R1-20`, `R1-23`, `STANDARD`, `HIGH_PRODUCTION`, `main`, frozen PR #118, `merge`, реальные платные генерации, реальные платежи и развёртывание `R1-16` на Test VDS без отдельного разрешения запрещены.
- Сохранены формальные зависимости `R1-05.05`/`R1-14.05`/`R1-15.05` и прежние открытые внешние условия квалификации.
