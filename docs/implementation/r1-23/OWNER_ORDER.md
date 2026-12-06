# FLOW-BRIDGE-GEN — R1-23 (GROUP B of DUAL-WAVE-04)

TASK_ID: `DUAL-WAVE-04` / `R1-23`
AUTHORIZATION: `AUTHORIZED_FOR_EXECUTION` (`DUAL-WAVE-04`, base `95d5bf1dabc5e6156415fba06111484819985546`, tree `e224b0141ee14ae6c9c8645db231335560b2d13b`)
TARGET_LEVEL: `FUNCTIONAL_TEST`
SCOPE: `R1-23.01`–`R1-23.05` / `AC23` / `BC17`, `BC18` / `R1-D08` / `OS-04` / `A83`–`A84` / `API111`–`API114`, `API125`
SWARM: `V3.0` (`MAX_LEVEL1_WORKERS=10`, Group B `S6`–`S10`, `DEEPSEEK=IDLE`)

## 1. Разрешение владельца и исходная контрольная точка

Исполнение `R1-23` (Группа B волны `DUAL-WAVE-04`, параллельно с `R1-20` в Группе A) выполняется исключительно на уровне `FUNCTIONAL_TEST` поверх `PREDEPLOY_HEAD=95d5bf1dabc5e6156415fba06111484819985546` (`TREE=e224b0141ee14ae6c9c8645db231335560b2d13b`). Реальная отправка уведомлений в рабочие группы Telegram, живое развёртывание на Test VDS и автозаполнение разрешённых тестовых целей не выполняются.

## 2. Пять критериев R1-23 (`FUNCTIONAL_TEST`, строго по frozen `ROADMAP.md`)

- **`R1-23.01` (`deps: R1-03.05,R1-19.05,R1-22.05`, 20%):** DB default/override/disable routes шести типов событий; критерий: default/override/disable определены для top-up, четырёх studios и report.
- **`R1-23.02` (dep `R1-23.01`, 20%):** Transactional outbox из committed top-up/job/report событий; критерий: rollback business txn не публикует event; committed event имеет unique dedup key.
- **`R1-23.03` (dep `R1-23.02`, 20%):** Разрешённый group/topic test-send и проверка прав; критерий: invalid group/thread/missing rights дают явную ошибку, чужой test target запрещён.
- **`R1-23.04` (dep `R1-23.03`, 20%):** Delivery status/retry/dedup/unknown после restart; критерий: restart не повторяет known success; unknown outcome не скрывается как delivered.
- **`R1-23.05` (`deps: R1-23.04,R1-16.05,R1-17.05`, 20%):** Safe payload без secrets/private URL/prompt и независимость business commit; критерий: нет secret/private URL/prompt; send error не откатывает ledger/job/report.

## 3. Запреты и границы

- `FUNCTIONAL_TEST` исключительно; живая внешняя квалификация уведомлений (`external notification qualification`), подстановка реальных production/test group IDs в миграцию, `STANDARD`, `HIGH_PRODUCTION`, `main`, frozen PR #118, `merge` и развёртывание `R1-23` на Test VDS без отдельного разрешения запрещены.
- Сохранены формальные зависимости `R1-03.05`/`R1-16.05`/`R1-17.05`/`R1-19.05`/`R1-22.05`, `R1-D08` и открытые внешние ворота.
