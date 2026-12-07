# R1-25 — Завершение готовности тестового стенда (`DUAL-WAVE-06`, Group B, `FUNCTIONAL_TEST`)

[Руководство владельца по ручной проверке тестового стенда](../../operations/TEST_STAND_OWNER_GUIDE.md); [Deployment runbook](../../operations/DEPLOYMENT.md#завершение-готовности-стенда-r1-25-и-руководство-владельца-dual-wave-06); [Политика ротации Test VDS](../../engineering/TEST_VDS_RELEASE_ROTATION.md); [Antigravity Swarm Contract V3.0](../../engineering/ANTIGRAVITY_SWARM_CONTRACT.md); [Functional Level Behavior Contract](../../engineering/FUNCTIONAL_LEVEL_BEHAVIOR_CONTRACT.md); [ROADMAP R1-25](../../planning/ftl1-manual-acceptance-r1/ROADMAP.md#r1-25--vds-preflight-upgradebackuprollback-и-сверенные-документы); [Предварительный отчёт R1-25 (DUAL-WAVE-05)](PREP_REPORT.md).

**STATUS: READY_FOR_DUAL_WAVE_06_AUDIT** (`FUNCTIONAL_TEST` stand-level completion after `R1-24` deployment; `audit_1=NOT_RUN`, `audit_2=NOT_RUN`, `achieved_level=null`, `merge_status=NOT_MERGED`).

## 1. Назначение и границы завершения уровня стенда (`FUNCTIONAL_TEST`)

В рамках `DUAL-WAVE-06` выполнена завершающая подготовка тестового стенда Test VDS (`R1-25`) на уровне `FUNCTIONAL_TEST`:
- переиспользованы существующие инструменты и тесты [`src/elevenbot/r125_vds_prep.py`](../../../src/elevenbot/r125_vds_prep.py), [`scripts/test-vds/r125-preflight.py`](../../../scripts/test-vds/r125-preflight.py), [`scripts/test-vds/r125-restore-drill.py`](../../../scripts/test-vds/r125-restore-drill.py) и [`tests/test_r125_vds_prep.py`](../../../tests/test_r125_vds_prep.py);
- учтены неразрушающие эксплуатационные проверки на Test VDS в рамках разрешённых ротаций/развёртываний (снятие `pg_dump -Fc` + проверка оглавления `pg_restore -l`, сохранение таблиц и строк, проверка `/healthz` и штатного перезапуска `bot`/`worker`/`miniapp`, loopback-изоляция `127.0.0.1:8091`, закрытый внешний порт `5432` и TLS Caddy `80`/`443`);
- подготовлено краткое русскоязычное руководство владельца для самостоятельной ручной проверки стенда: [`docs/operations/TEST_STAND_OWNER_GUIDE.md`](../../operations/TEST_STAND_OWNER_GUIDE.md).

При этом сохраняется строгое разграничение контуров из `DW05-PRE03` и [`PREP_REPORT.md`](PREP_REPORT.md):
- `synthetic_restore_drill`: изолированная проверка полного восстановления `pg_dump`/`pg_restore` на одноразовом PostgreSQL (`tests/test_r125_vds_prep.py` / `r125-restore-drill.py`);
- `live_vds_nondestructive_backup_checks`: снятие `pg_dump -Fc` и проверка оглавления `pg_restore -l` перед штатными cutover-обновлениями + штатный рестарт и проверка сохранности данных;
- `destructive_live_vds_wipe_restore_drill`: **не выполнялся** на живом Test VDS во избежание риска для данных и ограниченного диска `20 GiB` и перенесён в `DEFERRED_TO_STANDARD`.

## 2. Покрытие критериев `R1-25.01`–`R1-25.05` на уровне стенда (`FUNCTIONAL_TEST`)

| Критерий | Deps | Реализация и доказательная база уровня стенда | Статус (`FUNCTIONAL_TEST`) |
| --- | --- | --- | --- |
| `R1-25.01` | `R1-02.05`, `R1-03.05`, `R1-12.05`, `R1-17.05`, `R1-24.05` | `validate_release_shas`, `validate_vds_preflight`, `scrub_secrets`, disk guard (`>= 4 GiB`, stage/backup budget) и read-only CLI [`r125-preflight.py`](../../../scripts/test-vds/r125-preflight.py). | `STAND_COMPLETED_PENDING_AUDIT` |
| `R1-25.02` | `R1-25.01` | На живом стенде — обязательный `pg_dump -Fc` + `pg_restore -l` перед миграциями; полный цикл восстановления подтверждён в изолированном одноразовом PostgreSQL через `run_synthetic_restore_drill`, `verify_backup_manifest` и [`r125-restore-drill.py`](../../../scripts/test-vds/r125-restore-drill.py) (включая негативный `CHECKSUM_MISMATCH`). | `STAND_COMPLETED_PENDING_AUDIT` |
| `R1-25.03` | `R1-25.02` | Порядок миграций (`084`, `085 -> 086`), обязательный `recreate` при изменении `.env`, loopback `127.0.0.1:8091`, закрытый внешний `5432` и Caddy HTTPS `80`/`443`. | `STAND_COMPLETED_PENDING_AUDIT` |
| `R1-25.04` | `R1-25.03` | Штатный неразрушающий перезапуск `flowbridge-vds-test-{bot,worker,miniapp}-1`, проверка `/healthz` и сохранности данных, zero Chromium on VDS (`chromium_on_vds=FORBIDDEN`), пошаговый сценарий владельца в [`TEST_STAND_OWNER_GUIDE.md`](../../operations/TEST_STAND_OWNER_GUIDE.md). | `STAND_COMPLETED_PENDING_AUDIT` |
| `R1-25.05` | `R1-25.04` | `rollback_compatibility_decision` (`STOP_AND_RESTORE_FROM_BACKUP`), жёсткий запрет `docker compose down -v` / `docker system prune -a` / `docker volume prune` в [`TEST_STAND_OWNER_GUIDE.md`](../../operations/TEST_STAND_OWNER_GUIDE.md) и [`DEPLOYMENT.md`](../../operations/DEPLOYMENT.md). | `STAND_COMPLETED_PENDING_AUDIT` |

## 3. Явное разграничение отложенных требований (`DEFERRED_TO_STANDARD` / `DEFERRED_TO_HIGH_PRODUCTION`)

| Область / требование | Классификация | Причина и граница `FUNCTIONAL_TEST` |
| --- | --- | --- |
| Разрушающий drill с полным wipe/restore живой БД Test VDS | `DEFERRED_TO_STANDARD` | На Test VDS (`20 GiB`) применяются только неразрушающий `pg_dump -Fc` + `pg_restore -l`, а полный cycle wipe/restore проверяется изолированно (`synthetic_restore_drill`). |
| Кросс-платформенная / кросс-устройственная матрица реальных мобильных клиентов (iOS/Android/WebView farm) | `DEFERRED_TO_STANDARD` | На уровне `FUNCTIONAL_TEST` проверяются Telegram Bot `/menu`, USER `https://flowgen.jcmir.ru/` и ADMIN `https://admin.flowgen.jcmir.ru/` в контуре владельца и автотестов. |
| Реальные PSP-платежи, живой cutover `TOPUP_V2` и коммерческие вызовы платных AI-провайдеров | `DEFERRED_TO_STANDARD` | На Test VDS сохранены `PAYMENTS_ENABLED=false`, `TOPUP_MODE=off`, `CAPTURE_V1 rev=0`, demo/mock-контур для платных провайдеров. |
| Отказоустойчивый кластер (HA), multi-node Postgres replication, нагрузочное/стресс-тестирование 100+ RPS, автоматический внешний alerting/SLO | `DEFERRED_TO_HIGH_PRODUCTION` | Single-node Test VDS (`flowbridge-vds-test-{bot,worker,miniapp,db}-1`) предназначен исключительно для функциональной приёмки владельца. |

## 4. Правовые и эксплуатационные ограничения

- `ROADMAP.md`, `completion-level-register.json`, `main` и frozen PR #118 не изменялись.
- `chromium_on_vds=FORBIDDEN`; `docker compose down -v` / blanket prune запрещены.
- `audit_1=NOT_RUN`; `audit_2=NOT_RUN`; `achieved_level=null`; `merge_status=NOT_MERGED`.
