# FLOW-BRIDGE-GEN — R1-17 (GROUP A of DUAL-WAVE-03)

TASK_ID: `DUAL-WAVE-03` / `R1-17`
AUTHORIZATION: `AUTHORIZED_FOR_EXECUTION` (`2026-12-06T05:54:02Z`)
TARGET_LEVEL: `FUNCTIONAL_TEST`
SCOPE: `R1-17.01`–`R1-17.05` / `AC17` / `BC07`, `BC08` / `R1-D02` / `U04`–`U19`, `API12`–`API13`, `API47`–`API49`, `API52`–`API58`, `API117`
SWARM: `V3.0` (`MAX_LEVEL1_WORKERS=10`, Group A `S1`–`S5`, `DEEPSEEK=IDLE`)

## 1. Разрешение владельца и исходная контрольная точка

Владелец `2026-12-06T05:54:02Z` разрешил параллельную разработку `R1-17` в полном предусмотренном Roadmap объёме исключительно на уровне `FUNCTIONAL_TEST` поверх принятого состояния `DUAL-WAVE-02-CORRECTION-R1` (`BASE_HEAD=da2e104eadcc638d85cc02de2ff01f31a5235203`, `BASE_TREE=9266e772277af7d70e7fd13dd5c3b3b2d6eb531b`), параллельно с `R1-18` (Группа B) и после развёртывания принятых `R1-16`/`R1-22` на Test VDS (`da2e104eadcc638d85cc02de2ff01f31a5235203` / `082`–`083`, `163` таблицы, `previous_rollback=215defa833103872b50c7f172b8480e2dda1d422`).

## 2. Пять критериев R1-17 (`FUNCTIONAL_TEST`, строго по frozen `ROADMAP.md`)

- **`R1-17.01` (`deps: R1-02.05,R1-06.05,R1-07.05,R1-14.05,R1-15.05`, 20%):** User Mini App четыре студии и parity capability renderer; критерий: четыре формы используют server schema, а не отдельные frontend price rules.
- **`R1-17.02` (dep `R1-17.01`, 20%):** Owned upload/form/back/retry с сохранением контекста; критерий: Back/retry сохраняет допустимый draft, invalid upload не отправляется.
- **`R1-17.03` (dep `R1-17.02`, 20%):** Общие server quote/confirm и обработка expired session; критерий: expiry не подтверждает старую форму; tampered quote/user ID denied.
- **`R1-17.04` (dep `R1-17.03`, 20%):** Status/result/download и библиотека с pagination 5; критерий: максимум пять, owned result/download; чужой media ID denied.
- **`R1-17.05` (deps `R1-17.04,R1-16.05`, 20%):** Четыре parity прохода и tampered user/quote/job/media отказ; критерий: те же inputs дают ту же цену и общий job; API outage не рисует fake balance.

## 3. Запреты и границы

- `FUNCTIONAL_TEST` исключительно; `R1-20`, `R1-23`–`R1-26`, `STANDARD`, `HIGH_PRODUCTION`, `main`, frozen PR #118, `merge`, реальные платные генерации, реальные платежи и развёртывание `R1-17` на Test VDS без отдельного разрешения запрещены.
- Сохранены формальные зависимости `R1-02.05`/`R1-06.05`/`R1-07.05`/`R1-14.05`/`R1-15.05`/`R1-16.05` и прежние открытые внешние условия квалификации.
