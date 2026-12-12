# Test VDS Release Rotation Policy and Disk Guard

Дата: `2026-12-05`. Контекст: `ANTIGRAVITY_ACTIVATION_AND_R1_13`.

Связанные документы: [FUNCTIONAL_LEVEL_BEHAVIOR_CONTRACT.md](FUNCTIONAL_LEVEL_BEHAVIOR_CONTRACT.md), [ANTIGRAVITY_SWARM_CONTRACT.md](ANTIGRAVITY_SWARM_CONTRACT.md), [AGENTS.md](../../AGENTS.md).

## 1. Ограничения выделенного Test VDS

- Диск Test VDS ограничен объёмом `20 GiB` без возможности расширения.
- Остаток оплаченного периода хостинга на `2026-12-05` составляет `15` дней.
- Активный инженерный приоритет — `FUNCTIONAL_TEST`: быстрая, воспроизводимая и безопасная доставка рабочего функционала без избыточных пересборок и без потери данных/возможности отката.

## 2. Обязательные инварианты (неизменные)

1. Обязательный дисковый порог `>= 4 GiB` (`4 294 967 296` байт) плюс достаточный запас под резервную копию БД (`pg_dump`) и накладные расходы сборки образа **никогда не обходить и не отключать**.
2. **Никогда не удалять автоматически**:
   - данные PostgreSQL и Docker volumes;
   - резервные копии (`backups`);
   - текущий запущенный runtime-образ и релиз (`current`);
   - обязательный предыдущий rollback-образ и релиз (`previous_rollback`).
3. **Запрещён массовый (blanket) prune**: запрещены `docker system prune -a`, `docker volume prune`, `docker compose down -v` и принудительное `--force` удаление неидентифицированных образов.
4. Исторические одноразовые разрешения владельца на удаление конкретных Docker-образов (например, `56562263a2ab` в R1-12) **не являются постоянными** и не переносятся автоматически на последующие задачи.

## 3. Предложение по ограниченной постоянной политике ротации

**Статус политики: `APPROVED`** (утверждена владельцем `2026-12-05T12:44:52Z` в рамках `R1-13-DEPLOY-CLOSURE-01` с сохранением всех обязательных инвариантов раздела 2).

Политика распространяется **исключительно на воспроизводимые сборочные/релизные артефакты**:

- **(a)** неиспользуемый BuildKit-кеш старше 24 часов (`until=24h`);
- **(b)** исторические образы `flowbridge-vds-test:<sha>`, строго более старые, чем **и** `current`, **и** `previous_rollback`, при одновременном соблюдении `CONTAINERS=0` и подтверждённого точного SHA в истории GitHub;
- **(c)** распакованные каталоги `/root/apps/releases/<sha>` и исходные архивы `/root/flowbridge-<sha>.tar.gz`, строго более старые, чем **и** `current`, **и** `previous_rollback`.

БД PostgreSQL, Docker volumes, резервные копии, `.env`/конфигурация, `current` и `previous_rollback` в область ротации **не входят ни при каких условиях**.

## 4. Десятишаговая процедура pre-build ротации (Section 4 of `ANTIGRAVITY_ACTIVATION_AND_R1_13`)

1. **Read-only аудит диска и Docker**: зафиксировать `df -B1`, размер PostgreSQL БД, `docker system df`, список образов `flowbridge-vds-test:*` с числом контейнеров и перечень `/root/apps/releases/*`, `/root/flowbridge-*.tar.gz`.
2. **Фиксация защищённого набора (`KEEP`)**: однозначно определить `current` (активные контейнеры) и `previous_rollback` (обязательный образ/релиз отката), а также пути PostgreSQL/volumes/backups.
3. **Проверка порога `>= 4 GiB` + бюджет backup/build**: оценить достаточность свободного пространства для свежего `pg_dump`, распаковки архива и сборки нового образа.
4. **Проверка полномочий на очистку**: если места достаточно — перейти к шагу 8; если недостаточно — проверить наличие действующего одобрения владельца (утверждённой standing rotation policy или отдельного одноразового разрешения). При отсутствии одобрения — **STOP** и публикация точного read-only списка кандидатов владельцу.
5. **Очистка неиспользуемого BuildKit-кеша (при наличии разрешения)**: удалить только неиспользуемый build cache по фильтру `until=24h` без затрагивания volumes, контейнеров и защищённых образов.
6. **Точечная ротация исторических образов (при наличии разрешения)**: для каждого кандидата `flowbridge-vds-test:<sha>` повторно проверить, что он старше `current` и `previous_rollback`, имеет `CONTAINERS=0` и подтверждённый GitHub SHA; удалить по конкретному ID/тегу без `--force` и без blanket prune.
7. **Точечная ротация исторических релизов и архивов (при наличии разрешения)**: удалить только `/root/apps/releases/<sha>` и `/root/flowbridge-<sha>.tar.gz` для ревизий строго старше `current` и `previous_rollback`.
8. **Повторная проверка полного guard после переноса исходников (`wave04-stage.sh`)**: после доставки нового релизного архива повторно подтвердить полный сборочный и резервный бюджет `free >= max(4 294 967 296, 3*image_size + 2*db_size + 2*archive_size + 536 870 912)` байт. При провале guard извлечение и сборка запрещены.
9. **Stage-сборка без изменения БД и обязательный проверенный backup строго перед миграциями и cutover**: собрать образ точного SHA (`wave04-stage.sh`, `SCHEMA_APPLIED=NONE_AT_BUILD`), сохраняя БД нетронутой и прежний `current` runtime работающим; затем на этапе cutover (`r113-cutover.sh`) повторно проверить дисковый guard резервной копии (`free >= 2*db_size + 536 870 912`), остановить пишущие сервисы (`bot`, `worker`, `miniapp`), снять приватный `pg_dump -Fc`, проверить его ненулевой размер и пригодность оглавления архива (`pg_restore -l`, при наличии допустимого изолированного ресурса — также фиксировать статус полного пробного восстановления) **строго до применения любых миграций БД и переключения runtime**.
10. **Миграции, cutover и пост-фиксация**: применить additive-миграции, проверить сохранность прежних таблиц/строк и добавленных объектов схемы, выполнить cutover, закрепить бывший `current` как новый `previous_rollback` и зафиксировать итоговые `df -B1`, состояние сервисов, точный расчёт build/backup budget и статус проверки резервной копии.

## 5. Фактический read-only снимок аудита (`2026-12-05`)

Ни один артефакт в ходе данного аудита не удалялся; текущая сборка заблокирована обязательным guard (`3.36 GiB < 4.00 GiB`) до отдельного решения владельца по standing rotation policy или конкретным кандидатам.

| Метрика / Артефакт | Фактическое значение (`2026-12-05`) | Статус |
| --- | --- | --- |
| Свободное место на диске | `3607658496` bytes (`3.36 GiB`) | Ниже порога `4 GiB` (`4294967296` bytes) |
| Размер БД PostgreSQL | `14842903` bytes (`14.8 MB`) | `KEEP` (неприкасаемо) |
| Docker Build cache | `4.566 GB` | Кандидат (a) (`until=24h`), **NOT deleted** |
| Текущий runtime-образ `0fb59346cb2e` | `885.3 MB` unique, `3` containers | **`KEEP` (`current`)** |
| Обязательный rollback-образ `b7059023113c` | `885.1 MB` unique, `0` containers | **`KEEP` (`previous_rollback`)** |
| Исторический образ `2eb8a6165799` | `884.9 MB` unique, `0` containers | Осмотренный кандидат (b), **NOT deleted** |
| Исторический образ `baaad8aa5b32` | `884.7 MB` unique, `0` containers | Осмотренный кандидат (b), **NOT deleted** |
| Исторический образ `eafb0a60a175` | `182.2 MB` unique, `0` containers | Осмотренный кандидат (b), **NOT deleted** |

## 6. Фактическая ротация и развёртывание R1-13 (`2026-12-05`)

- **Запрос BuildKit-кэша `until=24h`**: `docker builder prune --filter "until=24h" -f` освободил `0 B` (последняя сборка `0fb59346cb2e` выполнялась менее 24 часов назад).
- **Свободное место до ротации (`2026-12-05T12:48Z`)**: `3 596 578 816` байт (`3.35 GiB` < обязательного порога `4 294 967 296` байт).
- **Минимально достаточная ротация по утверждённой политике (без `--force` и без blanket prune)**:
  - удалён исторический образ `flowbridge-vds-test:2eb8a6165799` (`CONTAINERS=0`, SHA `2eb8a616579993104570b62c3a2e31b4f2b894d8` подтверждён в GitHub `2026-12-04T20:58:59Z`) → свободно `4 248 498 176` байт (`+651 919 360` байт, всё ещё ниже `4 GiB`);
  - удалён исторический образ `flowbridge-vds-test:baaad8aa5b32` (`CONTAINERS=0`, SHA `baaad8aa5b3238da9fb49db8993c87300a0ea073` подтверждён в GitHub `2026-12-04T17:49:35Z`) → свободно `5 133 250 560` байт (`4.78 GiB`, суммарно освобождено `1 536 671 744` байт = `1.43 GiB`).
- **Не тронуты (`KEEP`)**: БД PostgreSQL (`14 842 903` байт), Docker volumes, `.env`, все каталоги `/root/apps/releases/*` и архивы `/root/flowbridge-*.tar.gz`, исторический образ `eafb0a60a175`, бывший `current` `0fb59346cb2e` (стал новым `previous_rollback`), прежний `b7059023113c` и резервные копии.
- **Прохождение полного build/backup budget guard на этапе `wave04-stage.sh` (после доставки архива `a31b406eb5fd699f6782b4947bf55d6c718a7f91`)**:
  - измеренные компоненты: `image_size = 1 070 552 599` Б, `db_size = 14 842 903` Б, `archive_size = 8 595 457` Б;
  - расчётный бюджет сборки и бэкапа (`3*image_size + 2*db_size + 2*archive_size + 512 MiB`): `3*1 070 552 599 + 2*14 842 903 + 2*8 595 457 + 536 870 912 = 3 211 657 797 + 29 685 806 + 17 190 914 + 536 870 912 = 3 795 405 429` байт;
  - эффективный порог stage guard `max(4 GiB, 3 795 405 429) = 4 294 967 296` байт; фактическое свободное место `RELEASE_SPACE_FREE_BYTES = 5 124 624 384 >= 4 294 967 296` (`WAVE04_BUILD=PASS`, `UNPRIVILEGED_IMAGE_IMPORT=PASS`, `CONFIG_BYTES_PRESERVED=PASS`, `SCHEMA_APPLIED=NONE_AT_BUILD`).
- **Результат `r113-cutover.sh` (`2026-12-05T12:50:24Z`) и проверка `pg_dump`**:
  - backup guard при cutover (`2*db_size + 512 MiB`): `29 685 806 + 536 870 912 = 566 556 718` байт (`free` перед cutover ~`4.0 GiB`, запас кратно соблюдён);
  - приватный `pg_dump -Fc` (`/root/flowbridge-qualification/r113-pre-a31b406eb5fd-20261205T125006Z/database.dump`, снят строго до миграции `077`): размер `483 023` байт (`test -s` до миграции), SHA-256 `20e6621b1883cce2bd65a21150a80e00c087d11c9a89f690082abfa23fefc756`, read-only проверка оглавления `pg_restore -l` завершилась с кодом `0` (`1049` записей TOC, в т.ч. `TABLE DATA public provider_registry_heads`, `schema_migrations`, `users`). Ограничение: полное пробное восстановление (`trial_restore_drill`) **не выполнялось** (`NOT_RUN`), чтобы не затрагивать рабочую БД и ограниченный диск VDS;
  - подтверждена сохранность всех `129` прежних таблиц (`128` неизменных rowsets + `schema_migrations`), добавлена таблица `provider_catalog_models` (`0` строк, итого `130` таблиц) и столбец `provider_registry_heads.catalog_revision`; запущены `bot`, `worker`, `miniapp` из `sha256:2fab4bb86a6a0b63928120110eadca3c998ac5b1272bf7de97a63da8123da039` (`RestartCount=0`, `SOURCE_HASHES=PASS`); свободное место после деплоя `3 557 511 168` байт (`3.31 GiB`).

## 7. Фактическая ротация и развёртывание R1-16 + R1-22 (`2026-12-06`, `DUAL-WAVE-03`)

- **Разрешённый точный кандидат**: `da2e104eadcc638d85cc02de2ff01f31a5235203` (`tree 9266e772277af7d70e7fd13dd5c3b3b2d6eb531b`), архив `flowbridge-da2e104eadcc638d85cc02de2ff01f31a5235203.tar.gz` (SHA-256 `40e31f0bb2cc4f7d2396e0b19d5f321dd3b4dbe7b263b933761babcf7c67bef5`). Код `R1-17`/`R1-18` и миграция `084` не включены.
- **Свободное место до ротации (`2026-12-06T06:21Z`)**: `2 962 792 448` байт (`~2.76 GiB` < `4 294 967 296` байт), БД `16 006 167` байт (`149` таблиц, последняя миграция `081_r119_legacy01_hardening.sql`).
- **Минимально достаточная standing rotation (без `--force` и без blanket prune)**:
  - `(a)` `docker builder prune --filter "until=24h" -f` освободил `1.79 GB` → `4 753 014 784` байт;
  - `(b)` удалены строго более старые исторические образы (`CONTAINERS=0`, SHA подтверждены в GitHub): `flowbridge-vds-test:a31b406eb5fd` (`sha256:2fab4bb86a6a0b63928120110eadca3c998ac5b1272bf7de97a63da8123da039`) и `flowbridge-vds-test:0fb59346cb2e` (`sha256:e47f63a30c3f6b918b2d533bafb265ec9c64a85a514570cb7b641433b886ed19`) → свободно `6 057 521 152` байт (`~5.64 GiB`).
- **Не тронуты (`KEEP`)**: БД PostgreSQL и Docker volumes, резервные копии, `.env`, действовавший перед cutover `215defa833103872b50c7f172b8480e2dda1d422` (`sha256:70652c7a2a9a2f285e6e41493064c3c68d14c5c6778778573246d5c21e555946`, закреплён как `previous_rollback`) и прежний `1497c2b534bb59f180b79d4aaab0886366b1863b`.
- **Stage guard (`wave04-stage.sh`) и backup guard**:
  - после переноса архива `RELEASE_SPACE_FREE_BYTES=6 048 591 872 >= REQUIRED_BYTES=4 294 967 296` (`WAVE04_BUILD=PASS`, `UNPRIVILEGED_IMAGE_IMPORT=PASS`, `CONFIG_BYTES_PRESERVED=PASS`, `SCHEMA_APPLIED=NONE_AT_BUILD`);
  - перед cutover `CUTOVER_FREE_BYTES=4 476 665 856 >= REQUIRED_BACKUP_BYTES=568 883 246` (`2*db_size + 512 MiB`).
- **Резервная копия `pg_dump -Fc` и миграции `082`–`083`**:
  - приватный `pg_dump -Fc`: `/root/flowbridge-qualification/dw03-pre-da2e104eadcc-20261206T062321Z/database.dump` (`590 900` байт, SHA-256 `62f78c6ebf263a44975dc8b8333f60276b3a9875a7cb658ac12154ebe593c87f`);
  - `pg_restore -l`: код `0`, `1 269` записей TOC (`schema_migrations`, `users`, `wallets`, `support_tickets`); `trial_restore_drill=NOT_RUN`;
  - применены исключительно `082_r116_telegram_studios.sql` (+6 таблиц) и `083_r122_support_system.sql` (+8 таблиц), итого `163` базовые таблицы; все `148/148` исторических rowsets (кроме `schema_migrations`) сохранены побитово;
  - `bot`, `worker`, `miniapp` переключены на `flowbridge-vds-test:da2e104eadcc` (`sha256:32b0d38bb29a4bae47c14a41262703b37ff6a3347e9dc89d71b211ef5a08bac8`, `RestartCount=0`, `SOURCE_HASHES=PASS`), `/healthz -> 200`, защищённые API возвращают `401`, свободно после деплоя `4 474 896 384` байт (`~4.17 GiB`). Receipt: Draft PR #119 `issuecomment-7452968940`.

## 8. Фактическая ротация и развёртывание R1-17 + R1-18 (`2026-12-06`, `DUAL-WAVE-04`)

- **Разрешённый pre-deploy кандидат (strictly without `R1-20`/`R1-23`)**: `9da2663b1293a3620e9b8f7dd781f1ed482d1790` (`tree d6b1b6b3c40f7ee5769e713b4360af0ad65a0d60`), архив `flowbridge-9da2663b1293a3620e9b8f7dd781f1ed482d1790.tar.gz` (`archive_size = 9 058 671` байт, `sha256:7ac0e20f12420a51d33b5c00f8d1e8f463535c59b79fdc113f7c4770b3832a80`), `90/90` CI (`MAX_ATTEMPT=1`) и `T0-SCOPE-01` + `REFERRAL-LOCK-ORDER-01` подтверждены (`581 passed`).
- **Свободное место до ротации (`2026-12-06T15:14Z`)**: `4 446 846 976` байт (`78%` used), БД `db_size = 16 808 983` байт (`163` базовых таблицы, последняя миграция `083_r122_support_system.sql`).
- **Минимально достаточная standing rotation (без `--force` и без blanket prune)**:
  - `(a)` `docker builder prune --filter "until=24h" -f` освободил `1.778 GB`;
  - `(b)` удалён строго более старый исторический образ `flowbridge-vds-test:1497c2b534bb` (`sha256:f99281d778ae...`, `CONTAINERS=0`, `1.07GB`) → свободно `6 868 234 240` байт.
- **Не тронуты (`KEEP`)**: БД PostgreSQL и Docker volumes, резервные копии, `.env`, действовавший `da2e104eadcc638d85cc02de2ff01f31a5235203` (`sha256:32b0d38bb29a4bae47c14a41262703b37ff6a3347e9dc89d71b211ef5a08bac8`, закреплён как новый `previous_rollback`) и `215defa833103872b50c7f172b8480e2dda1d422`.
- **Полный расчёт build/backup budget guard на момент развёртывания (`2026-12-06T15:14Z`–`15:19Z`)**:
  - измеренные компоненты на этапе `wave04-stage.sh`:
    - `image_size = 1 071 990 368` байт (размер активного базового образа `flowbridge-vds-test:da2e104eadcc` / `sha256:32b0d38bb29a...`, измеренный `wave04-stage.sh` на активном контейнере `flowbridge-vds-test-bot-1`; собранный далее `flowbridge-vds-test:9da2663b1293` / `sha256:c3ab7ece8600...` — `1 072 529 841` байт);
    - `db_size = 16 808 983` байт (`SELECT pg_database_size(current_database())`);
    - `archive_size = 9 058 671` байт (`flowbridge-9da2663b1293a3620e9b8f7dd781f1ed482d1790.tar.gz`);
  - рассчитанный полный бюджет `3*image_size + 2*db_size + 2*archive_size + 512 MiB`: `3*1 071 990 368 + 2*16 808 983 + 2*9 058 671 + 536 870 912 = 3 215 971 104 + 33 617 966 + 18 117 342 + 536 870 912 = 3 804 577 324` байт;
  - эффективный порог stage guard `max(4 294 967 296, 3 804 577 324) = 4 294 967 296` байт; фактические свободные байты на этапе stage `RELEASE_SPACE_FREE_BYTES = 6 868 234 240 >= 4 294 967 296` (запас `+2 573 266 944` байт; stdout `wave04-stage.sh` зафиксировал агрегат `RELEASE_SPACE_FREE_BYTES=6868234240; REQUIRED_BYTES=4294967296`, исходные значения компонентов сняты в той же сессии развёртывания `2026-12-06T14:10Z–15:20Z`), итого `WAVE04_BUILD=PASS`, `UNPRIVILEGED_IMAGE_IMPORT=PASS`, `CONFIG_BYTES_PRESERVED=PASS`, `SCHEMA_APPLIED=NONE_AT_BUILD`;
  - backup guard перед cutover (`2026-12-06T15:18:23Z`): `REQ_BACKUP = 2*16 808 983 + 536 870 912 = 570 488 878` байт; фактические свободные байты `FREE_BYTES = 5 294 075 904 >= 570 488 878` (запас `+4 723 587 026` байт).
- **Резервная копия `pg_dump -Fc` и миграция `084` (`TOPUP_V2` НЕАКТИВЕН)**:
  - приватный `pg_dump -Fc`: `/root/flowbridge-backups/20261206T151823Z-9da2663b1293/database.dump` (`658 998` байт, `sha256:33456000117bd75b96e79147db4e6aba69d6e156c3dee536bc7cb13863f57d37`, `pg_restore -l`: `1 429` записей TOC, `trial_restore_drill=NOT_RUN`);
  - применена исключительно `084_r118_referral_topup_v2.sql` (`86 -> 87` миграций, `163 -> 171` базовых таблиц, `ROWSET_PREEXISTING_COUNT=167`, `ROWSET_DIFF_LINES=0`, `ledger: 0 -> 0`);
  - подтверждено неактивное состояние `TOPUP_V2`: `referral_policy_heads` (`revision=0`, `trigger_mode='CAPTURE_V1'`, `cutoff_activated_at=null`, `cutoff_approved_by=null`), `referral_v2_owner_authorizations=0`, `r118_is_isolated_synthetic_db()=false`;
  - `bot`, `worker`, `miniapp` переключены на `flowbridge-vds-test:9da2663b1293` (`sha256:c3ab7ece860003bd79f99d42332348247c92633c02c671cb191f1f5ccb7cee9c`, `RestartCount=0`, `SOURCE_HASHES=PASS` `263` файлов), `/healthz -> 200`, защищённые API возвращают `403 ORIGIN_DENIED`, свободно после деплоя `5 292 544 000` байт (`74%`). Receipt: Draft PR #119 `issuecomment-7459767329`.

## 9. Фактическая ротация и развёртывание R1-20 + R1-23 (`2026-12-07`, `DUAL-WAVE-05`)

- **Разрешённый точный кандидат (strictly accepted `DUAL-WAVE-04`, без `R1-24`/`R1-25`)**: `905e5f21bda880e73e11f9e61fb098eedb6a6eac` (`tree 8caaf9b694df1c6251307dd9d6dcf001346f5d26`), архив `flowbridge-905e5f21bda880e73e11f9e61fb098eedb6a6eac.tar.gz` (`archive_size = 9 177 041` байт, `archive_sha256=08ab762dfa57a4b1bf98ad6801d4bdaaa47f468d6c9accef579da6ad0bb163d9`). Pre-deploy gates `DW05-LOCK-ORDER-01` и `085 -> 086` fail-closed/ACL (`tests/test_dw05_predeploy_gates.py`) подтверждены на `b0afc17e2dc90960629237424c3294d82efe2c4d` в CI `R1 first implementation package` (`47730932291` push и `47730935605` PR, `597 passed, 51 subtests passed`).
- **Базовый снимок и свободное место до ротации (`2026-12-07T01:45Z`)**: `df -B1 /` = `5 258 022 912` байт (`74%` used), БД `db_size = 17 341 463` байт (`171` базовая таблица, `87` миграций, последняя `084_r118_referral_topup_v2.sql`).
- **Минимально достаточная standing rotation (без `--force` и без blanket prune)**:
  - `(a)` `docker builder prune --filter "until=24h" -f` освободил `900.5MB`;
  - `(b)` удалён строго более старый неиспользуемый образ `flowbridge-vds-test:215defa83310` (`sha256:70652c7a2a9a2f285e6e41493064c3c68d14c5c6778778573246d5c21e555946`, `CONTAINERS=0`) → свободно `6 811 656 192` байт.
- **Не тронуты (`KEEP`)**: БД PostgreSQL и Docker volumes, резервные копии, `.env`, действовавший `9da2663b1293a3620e9b8f7dd781f1ed482d1790` (закреплён как новый `previous_rollback`) и `da2e104eadcc638d85cc02de2ff01f31a5235203`.
- **Полный расчёт build/backup budget guard (`2026-12-07T01:58Z`–`02:01Z`)**:
  - измеренные компоненты перед `wave04-stage.sh`:
    - `image_size = 1 072 529 841` байт (активный образ `flowbridge-vds-test:9da2663b1293`);
    - `db_size = 17 341 463` байт (`SELECT pg_database_size(current_database())`);
    - `archive_size = 9 177 041` байт (`flowbridge-905e5f21bda880e73e11f9e61fb098eedb6a6eac.tar.gz`);
  - рассчитанный бюджет `3*image_size + 2*db_size + 2*archive_size + 512 MiB = 3 217 589 523 + 34 682 926 + 18 354 082 + 536 870 912 = 3 807 497 443` байт;
  - эффективный порог `REQUIRED_BYTES = max(4 294 967 296, 3 807 497 443) = 4 294 967 296` байт; фактические свободные байты `RELEASE_SPACE_FREE_BYTES = 6 802 460 672 >= 4 294 967 296`, итог `WAVE04_BUILD=PASS`, `UNPRIVILEGED_IMAGE_IMPORT=PASS`, `CONFIG_BYTES_PRESERVED=PASS`, `SCHEMA_APPLIED=NONE_AT_BUILD`;
  - backup guard перед cutover: `REQ_BACKUP_BYTES = 2*17 341 463 + 536 870 912 = 571 553 838` байт; `FREE_BYTES = 5 225 619 456 >= 571 553 838`.
- **Резервная копия `pg_dump -Fc`, миграции `085`–`086` и `DW05-PRE04` fail-closed / ACL**:
  - приватный `pg_dump -Fc`: `/root/flowbridge-backups/20261207T020017Z-905e5f21bda8/database.dump` (`728 040` байт, `sha256:f35cfcedb264eeb8121abee72c96b4406e719a52e3ee75a3caf0ca50912da21b`), `pg_restore -l` код `0`, `1 533` записей TOC (`trial_restore_drill=NOT_RUN`);
  - применены исключительно `085_r123_domain_events_notifications.sql` и `086_r120_manual_credit.sql` (`87 -> 89` миграций, `171 -> 183` базовых таблиц, `ROWSET_PREEXISTING_COUNT=170`, `ROWSET_DIFF_LINES=0`), сохранён финансовый/row baseline (`users=3`, `ledger=0,da=0,dr=0`, `topup_orders=0`, `image_works=6`, `video_jobs=1`, `clodex_music_jobs=1`, `task_speech_works=1`, `support_tickets=1`, `owned_uploads=0`);
  - `TOPUP_V2` НЕАКТИВЕН: `referral_policy_heads` (`revision=0`, `trigger_mode='CAPTURE_V1'`, `cutoff_activated_at=null`), `referral_v2_owner_authorizations=0`;
  - `DW05-PRE04`: `notification_route_heads` (`rows=1`, `revision=0`, `reason='Initial baseline (no routes configured)'`), в остальных `11` новых таблицах `085`/`086` по `0` строк (ноль маршрутов, ноль approved test targets, ноль событий/outbox/ручных начислений), привилегий `DELETE` у `elevenbot_app` по всем `12` таблицам = `0`;
  - `bot`, `worker`, `miniapp` переключены на `flowbridge-vds-test:905e5f21bda8` (`sha256:6304a79424e6d8da61c54f43521efcc8c4154aaff9c8ddf9f89ce619bfd55718`, `RestartCount=0`, `bot`/`worker` `(healthy)`, `SOURCE_HASHES=PASS files=273`), `/healthz -> 200`, `4` новых admin-маршрута `R1-20`/`R1-23` возвращают `403 ORIGIN_DENIED` без approved Origin, свободно после деплоя `5 223 768 064` байт. Квитанция: Draft PR #119 [`issuecomment-7469434497`](https://github.com/Burn2288/FLOW-BRIDGE-GEN/pull/119#issuecomment-7469434497).

## 10. Фактическая ротация и развёртывание R1-24 (`2026-12-07`, `DUAL-WAVE-06` Track 0)

- **Разрешённый точный кандидат (`DUAL-WAVE-05`, принятый `R1-24`, `90/90` CI `MAX_ATTEMPT=1`)**: `bfacd321accfff891435a2f39f5c387596cc800b` (`tree 9be5819ffeaa0966074c638b19a389680660f075`), архив `flowbridge-bfacd321accfff891435a2f39f5c387596cc800b.tar.gz` (`9 246 569` байт, `archive_sha256=4ea47d394f2cb40d2c19b13c6d19368305e008b9e3b632c3f70df3c36e7b7e81`).
- **Standing rotation (`2026-12-07T09:16Z`)**: `BEFORE_FREE_BYTES = 5 206 102 016` → `docker builder prune --filter "until=24h" -f` (`894.3MB`) + `docker rmi flowbridge-vds-test:da2e104eadcc` (`sha256:32b0d38bb29a...`) → `AFTER_FREE_BYTES = 6 753 976 320`. Сохранены `905e5f21bda8` (новый `previous_rollback`), `9da2663b1293`, `postgres:16.15-bookworm`, `.env`, volumes, backups.
- **Stage & Cutover (`0` новых миграций поверх `086`, `PRESERVED_TABLES=183`)**:
  - `RELEASE_SPACE_FREE_BYTES = 6 744 690 688 >= REQUIRED_BYTES = 4 294 967 296`; `WAVE04_BUILD=PASS; UNPRIVILEGED_IMAGE_IMPORT=PASS; CONFIG_BYTES_PRESERVED=PASS; SCHEMA_APPLIED=NONE_AT_BUILD`.
  - Pre-cutover backup: `/root/flowbridge-qualification/wave04-pre-bfacd321accf-retry1/database.dump` (`809 793` байт, `sha256:c5a4ef8312b8fa9d26cd0214d720661920b40a366b50778f42226273c228cc81`, `pg_restore -l`: `1 667` записей TOC).
  - `TOPUP_V2` НЕАКТИВЕН (`referral_reward_policy=EMPTY_TABLE`, `referral_v2_owner_authorizations=0`).
  - `bot`/`worker` `(healthy)`, `miniapp` `Up` на `flowbridge-vds-test:bfacd321accf` (`sha256:4648a06d2a8f693dade31ae1be6f2ef13d518b070f737ec6ecf8a538af63b07b`, `RestartCount=0`, `SOURCE_HASHES=PASS`), `/healthz -> 200` (user/admin), `/assets/r124-user-sections.js -> 200`, `/assets/admin.js` на user host `-> 404`, `POST_DEPLOY_FREE_BYTES = 5 166 985 216`. Квитанция: Draft PR #119 [`issuecomment-7477504122`](https://github.com/Burn2288/FLOW-BRIDGE-GEN/pull/119#issuecomment-7477504122).
