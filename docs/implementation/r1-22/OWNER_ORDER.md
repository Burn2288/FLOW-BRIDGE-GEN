# FLOW-BRIDGE-GEN — R1-22 (GROUP B of DUAL-WAVE-02)

TASK_ID: `DUAL-WAVE-02` / `R1-22`
AUTHORIZATION: `AUTHORIZED_FOR_EXECUTION` (`2026-12-05T20:31:25Z`)
TARGET_LEVEL: `FUNCTIONAL_TEST`
SCOPE: `R1-22.01`–`R1-22.05` / `AC22` / `BC16`, `BC18` / `TG65`–`TG71` / `U31`–`U34` / `A73`, `A78`–`A82` / `API99`–`104`, `API107`–`110`, `API117`–`119`, `API132`–`133`
SWARM: `V3.0` (`MAX_LEVEL1_WORKERS=10`, Group B `S6`–`S10`, `DEEPSEEK=IDLE`)

## 1. Разрешение владельца и исходная контрольная точка

Владелец `2026-12-05T20:31:25Z` разрешил параллельную разработку `R1-22` в полном предусмотренном Roadmap объёме исключительно на уровне `FUNCTIONAL_TEST` поверх принятого состояния `DUAL-WAVE-01-CORRECTION-R1` (`BASE_HEAD=633c56076fb49195a5d42baeb9921068ce782a8a`, `BASE_TREE=4eb0c2d583527176342daccccb335e6b53c8bd22`), параллельно с `R1-16` (Группа A) и после закрытия `LEGACY-01` + deploy `R1-15`/`R1-19` (`215defa833103872b50c7f172b8480e2dda1d422` / `079`–`081`).

## 2. Пять критериев R1-22 (`FUNCTIONAL_TEST`, строго по frozen `ROADMAP.md`)

- **`R1-22.01` (`deps: R1-03.05,R1-07.05`, 20%):** Общий atomic cooldown new report и retry-after двух клиентов; критерий: bot и Mini App create одновременно дают один новый ticket и retry-after.
- **`R1-22.02` (dep `R1-22.01`, 20%):** Report-only ban/unban с actor/reason/audit; критерий: report-ban блокирует лишь new create, unban/audit доступны текущему admin.
- **`R1-22.03` (dep `R1-22.02`, 20%):** Owned text/image storage по утверждённым MIME/size/count; критерий: утверждённые MIME/size/count соблюдены; чужой owned URL denied.
- **`R1-22.04` (dep `R1-22.03`, 20%):** Operator inbox/reply/history в обоих клиентах во время report-ban; критерий: забаненный на reports читает историю и ответ оператора в обоих клиентах.
- **`R1-22.05` (`deps: R1-22.04,R1-21.05`, 20%):** Concurrent create/replay/IDOR и сохранение денег/генераций при бане; критерий: duplicate request не создаёт второй ticket; ban не меняет wallet/jobs.

## 3. Запреты и границы

- `FUNCTIONAL_TEST` исключительно; `R1-17`, `R1-18`, `R1-20`, `R1-23`, `STANDARD`, `HIGH_PRODUCTION`, `main`, frozen PR #118, `merge`, реальные пользовательские обращения на Test VDS и развёртывание `R1-22` на Test VDS без отдельного разрешения запрещены.
- Сохранены формальные зависимости `R1-03.05`/`R1-07.05`/`R1-21.05` и прежние открытые внешние условия квалификации.
