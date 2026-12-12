# FLOW-BRIDGE-GEN — R1-18 (GROUP B of DUAL-WAVE-03)

TASK_ID: `DUAL-WAVE-03` / `R1-18`
AUTHORIZATION: `AUTHORIZED_FOR_EXECUTION` (`2026-12-06T05:54:02Z`)
TARGET_LEVEL: `FUNCTIONAL_TEST`
SCOPE: `R1-18.01`–`R1-18.05` / `AC18` / `BC14`, `BC12`, `BC18` / `R1-D05` / `FC11`–`FC13`, `FI09`–`FI12`, `FE07`–`FE14` / `A60`–`A62`, `U27`–`U30`, `TG60`–`TG64`, `API89`–`API93`, `API129`
SWARM: `V3.0` (`MAX_LEVEL1_WORKERS=10`, Group B `S6`–`S10`, `DEEPSEEK=IDLE`)

## 1. Разрешение владельца и исходная контрольная точка

Владелец `2026-12-06T05:54:02Z` разрешил параллельную разработку `R1-18` в полном предусмотренном Roadmap объёме исключительно на уровне `FUNCTIONAL_TEST` поверх принятого состояния `DUAL-WAVE-02-CORRECTION-R1` (`BASE_HEAD=da2e104eadcc638d85cc02de2ff01f31a5235203`, `BASE_TREE=9266e772277af7d70e7fd13dd5c3b3b2d6eb531b`), параллельно с `R1-17` (Группа A) и после развёртывания принятых `R1-16`/`R1-22` на Test VDS (`da2e104eadcc638d85cc02de2ff01f31a5235203` / `082`–`083`, `163` таблицы, `previous_rollback=215defa833103872b50c7f172b8480e2dda1d422`). **Активация `TOPUP_V2` в production/runtime не выполняется** (`084` засевает `rev-0` в режиме `CAPTURE_V1`).

## 2. Пять критериев R1-18 (`FUNCTIONAL_TEST`, строго по frozen `ROADMAP.md`)

- **`R1-18.01` (`deps: R1-01.05,R1-03.05,R1-19.05`, 20%):** Policy T0 и lineage CAPTURE_V1/TOPUP_V2/UNKNOWN_LEGACY; критерий: unknown legacy не становится eligible PAID; pre-T0 lineage и debt сохранены.
- **`R1-18.02` (dep `R1-18.01`, 20%):** Атомарный eligible confirmed credit reward с rate/basis snapshot; критерий: repeated webhook даёт одну reward по original basis/rate snapshot.
- **`R1-18.03` (dep `R1-18.02`, 20%):** Запрет capture reward для TOPUP_V2 и mixed-source settlement; критерий: TOPUP_V2 capture не награждается снова; V1 часть сохраняет прежнюю policy.
- **`R1-18.04` (dep `R1-18.03`, 20%):** Full/partial refund reversal, rounding и debt без снятия bought funds; критерий: cumulative partial reversal не превышает original reward; bought funds не снимаются произвольно.
- **`R1-18.05` (dep `R1-18.04`, 20%):** Cutoff/pending invoice/replay/rollback и клиентские условия/история; критерий: pending invoice учитывает durable credit boundary; rollback не делает V2 capture-eligible.

## 3. Запреты и границы

- `FUNCTIONAL_TEST` исключительно; живая активация `TOPUP_V2` cutover T0 на Test VDS, изменение исторических миграций `001`–`083`, добавление новых XTR курсов при refund, переписывание исторических V1 начислений/долгов/аттрибуции, `R1-20`, `R1-23`–`R1-26`, `STANDARD`, `HIGH_PRODUCTION`, `main`, frozen PR #118, `merge` и реальные выплаты/генерации запрещены.
- Сохранены формальные зависимости `R1-01.05`/`R1-03.05`/`R1-19.05` и прежние открытые внешние условия квалификации.
