# FLOW-BRIDGE-GEN — R1-24 (GROUP A of DUAL-WAVE-05)

TASK_ID: `DUAL-WAVE-05` / `R1-24`
TARGET_LEVEL: `FUNCTIONAL_TEST`
SCOPE: `R1-24.01`–`R1-24.05` / `AC24` / `BC08`, `BC12`, `BC14`, `BC15`, `BC16` / `R1-D03`, `R1-D05`, `R1-D07`, `R1-D08` / `U01`–`U03`, `U20`–`U38`, `TG01`–`TG05`, `TG50`–`TG75`, `API83`–`API85`, `API89`–`API90`, `API94`, `API99`–`API102`, `API115`, `API120`–`API122`, `API127`–`API128`
SWARM: `V3.0` (`MAX_LEVEL1_WORKERS=10`, Group A, `DEEPSEEK=IDLE`)

## 1. Исходная контрольная точка и рамки запуска

Разработка и кросс-клиентская проверка `R1-24` (Группа A) выполняется на уровне `FUNCTIONAL_TEST` поверх контрольной точки `BASE_HEAD=905e5f21bda880e73e11f9e61fb098eedb6a6eac` (`BASE_TREE=8caaf9b694df1c6251307dd9d6dcf001346f5d26`) и pre-deploy кандидата `PREDEPLOY_HEAD=bb4ce4d2fa751728ddcfbd2aacdc8ed89c292c2c` (`PREDEPLOY_TREE=4887a03e64ff90f1b63db1ce7b492485e353e4a4`). Реализация не выполняет живых денежных операций, не активирует `TOPUP_V2`, не добавляет новых таблиц или миграций и не развёртывает код на Test VDS без отдельного разрешения.

## 2. Пять критериев R1-24 (`FUNCTIONAL_TEST`, строго по frozen `ROADMAP.md`)

- **`R1-24.01` (`deps: R1-05.05,R1-07.05,R1-18.05,R1-19.05,R1-20.05,R1-21.05,R1-22.05,R1-06.05`, 20%):** Личный кабинет, общий баланс и owned ledger history двух клиентов; критерий: `C`/`D` видят свой общий balance/ledger, чужой history ID denied.
- **`R1-24.02` (deps `R1-24.01,R1-06.05`, 20%):** Top-up и referral link/условия/history по текущим версиям; критерий: версия условий совпадает, ноль gateways не предлагает создать invoice.
- **`R1-24.03` (dep `R1-24.02`, 20%):** Support replies и legal/info/help по точному дереву; критерий: ответ читается обоими клиентами и current legal доступен без команды.
- **`R1-24.04` (dep `R1-24.03`, 20%):** Все Back/draft recovery/empty/error/revoke состояния; критерий: все Back/empty/error/revoke ветки reachable, draft не создаёт повторную оплату.
- **`R1-24.05` (dep `R1-24.04`, 20%):** Полный parity проход `C`/`D`/admin без fake data и `/miniapp` обхода; критерий: `C`/`D`/admin получают реальные данные, UI не требует `/miniapp` второго шага.

## 3. Запреты и границы

- `FUNCTIONAL_TEST` исключительно; `R1-25`–`R1-26`, `STANDARD`, `HIGH_PRODUCTION`, живые платежи, реальные генерации, активация `TOPUP_V2`, изменение исторических миграций, `main`, frozen PR #118, `merge` и деплой на Test VDS без отдельного разрешения запрещены.
- Сохранены формальные зависимости `R1-05.05`/`R1-06.05`/`R1-07.05`/`R1-18.05`/`R1-19.05`/`R1-20.05`/`R1-21.05`/`R1-22.05`, внешние gate-ограничения (`R1-D03`, `R1-D05`, `R1-D07`, `R1-D08`) и требования двух независимых аудитов (`audit_1=NOT_RUN`, `audit_2=NOT_RUN`, `achieved_level=null`, `deployed=false`).
