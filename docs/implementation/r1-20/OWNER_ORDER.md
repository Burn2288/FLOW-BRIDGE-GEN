# FLOW-BRIDGE-GEN — R1-20 (GROUP A of DUAL-WAVE-04)

TASK_ID: `DUAL-WAVE-04` / `R1-20`
TARGET_LEVEL: `FUNCTIONAL_TEST`
SCOPE: `R1-20.01`–`R1-20.05` / `AC20` / `BC13`, `BC18` / `R1-D07` / `FE06` / `A69`–`A72`, `API86`–`API88`, `API129`
SWARM: `V3.0` (`MAX_LEVEL1_WORKERS=10`, Group A `S1`, `S4`, `S5`, `DEEPSEEK=IDLE`)

## 1. Исходная контрольная точка и рамки запуска

Параллельная разработка `R1-20` (Группа A) совместно с `R1-23` (Группа B) выполняется на уровне `FUNCTIONAL_TEST` поверх контрольной точки `PREDEPLOY_HEAD=95d5bf1dabc5e6156415fba06111484819985546` (`TREE=e224b0141ee14ae6c9c8645db231335560b2d13b`). Реализация не выполняет живых денежных операций, не создаёт платежей (`payments`) и не переписывает исторические миграции `001`–`084`.

## 2. Пять критериев R1-20 (`FUNCTIONAL_TEST`, строго по frozen `ROADMAP.md`)

- **`R1-20.01` (`deps: R1-03.05,R1-19.05`, 20%):** Поиск существующего account по ID/username с подтверждением ID; критерий: unknown/ambiguous username не выбирает произвольный account; confirm numeric ID обязателен.
- **`R1-20.02` (dep `R1-20.01`, 20%):** Preview amount/unit/reason и before/after с утверждённым лимитом; критерий: 0/negative/limit+1 denied; preview before/after вычислен сервером.
- **`R1-20.03` (dep `R1-20.02`, 20%):** Атомарный idempotent manual/promotional ledger posting; критерий: replay key создаёт одну manual/promotional ledger запись без UPDATE balance.
- **`R1-20.04` (dep `R1-20.03`, 20%):** Receipt/notification/audit без PAID и referral eligibility; критерий: manual credit не PAID/referral basis; receipt содержит actor/target/reason.
- **`R1-20.05` (dep `R1-20.04`, 20%):** Replay/concurrent revoke/unknown account и границы 0/negative/limit+1; критерий: роль отозвана между preview/confirm — отказ без проводки; restart/replay не удваивает.

## 3. Запреты и границы

- `FUNCTIONAL_TEST` исключительно; живые платежи/генерации, списания (debit), массовые (bulk) начисления, изменение исторических миграций `001`–`084`, `R1-24`–`R1-26`, `STANDARD`, `HIGH_PRODUCTION`, `main`, frozen PR #118, `merge` и деплой на Test VDS без отдельного разрешения запрещены.
- Сохранены формальные зависимости `R1-03.05`/`R1-19.05`, внешние gate-ограничения (`R1-D07` и др.) и требования независимой аудиторской проверки (`audit_1=NOT_RUN`, `audit_2=NOT_RUN`).
