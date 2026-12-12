# R1-25 — Independent Prep (`DUAL-WAVE-05`, Group B, PREP ONLY)

[Deployment runbook](../../operations/DEPLOYMENT.md#подготовка-выравнивания-r1-25-functional_test-prep-only); [Test VDS release rotation policy](../../engineering/TEST_VDS_RELEASE_ROTATION.md); [Antigravity Swarm Contract V3.0](../../engineering/ANTIGRAVITY_SWARM_CONTRACT.md); [Functional Level Behavior Contract](../../engineering/FUNCTIONAL_LEVEL_BEHAVIOR_CONTRACT.md); [ROADMAP R1-25](../../planning/ftl1-manual-acceptance-r1/ROADMAP.md#r1-25--vds-preflight-upgradebackuprollback-и-сверенные-документы).

**STATUS: INDEPENDENT_PREP_READY_PENDING_R1_24_CLOSURE** (`0/5` formal criteria, `DW05-PRE03`)

- **Назначение документа:** подготовительное выравнивание (`PREP ONLY`) контрактов, preflight-проверок, изолированного restore drill (`AT-RECOVERY`) и эксплуатационного runbook для будущего пакета `R1-25`.
- **Формальный статус критериев `R1-25.01`–`R1-25.05`:** **`0/5` (`PREP_ONLY_0_OF_5`)**. Зависимость [`R1-24.05`](../../planning/ftl1-manual-acceptance-r1/ROADMAP.md#r1-25--vds-preflight-upgradebackuprollback-и-сверенные-документы) не закрыта; живой VDS preflight, cutover и smoke **не выполнялись** и запрещены без отдельного разрешения владельца.
- **Разделение контуров (`DW05-PRE03`):**
  - `synthetic_restore_drill`: изолированная синтетическая проверка на одноразовом PostgreSQL ([`tests/test_r125_vds_prep.py`](../../../tests/test_r125_vds_prep.py));
  - `actual_vds_backup_restore_drill`: **`NOT_RUN`**;
  - `formal_r125_acceptance`: **`PREP_ONLY_0_OF_5`** (`0/5`).
- **Правовой и эксплуатационный статус:** `audit_1=NOT_RUN`; `audit_2=NOT_RUN`; `achieved_level=null`; `merge_status=NOT_MERGED`; `vds_smoke=NOT_RUN`; `chromium_on_vds=FORBIDDEN`.

## Область подготовки и артефакты

| Область | Артефакты и целевые проверки | Ограничения (`DW05-PRE03`) | Формальный статус |
| --- | --- | --- | --- |
| Preflight, SHA & Secret Scrubbing (`R1-25.01` prep) | `src/elevenbot/r125_vds_prep.py` (`validate_release_shas`, `validate_vds_preflight`, `scrub_secrets`); [`tests/test_r125_vds_prep.py`](../../../tests/test_r125_vds_prep.py) (40-char lowercase SHA, fail-closed missing env, non-HTTPS `MINIAPP_URL`/`ADMIN_MINIAPP_URL`, same origin, public `0.0.0.0:5432` port binding, отсутствие секретов в ошибках/JSON). | Unit-валидация и синтетический preflight only; реальный VDS inventory `NOT_RUN`. | `PREP_ONLY` (`0/5`) |
| Disk Guard, Env Recreate & Forbidden Ops (`R1-25.01`/`03`/`05` prep) | `src/elevenbot/r125_vds_prep.py` (`compute_stage_budget_bytes`, `compute_backup_budget_bytes`, `detect_forbidden_commands`, env digest recreate); [`tests/test_r125_vds_prep.py`](../../../tests/test_r125_vds_prep.py) (границы `< 4 GiB`, `3*img+2*db+2*arc+512 MiB`, `2*db+512 MiB`, запрет `docker compose down -v` / `docker system prune -a` / `docker volume prune`). | Локальная математическая/конфигурационная проверка без доступа к Test VDS. | `PREP_ONLY` (`0/5`) |
| Migration Order & Rollback Decision (`R1-25.03`/`05` prep) | Проверка порядка [`migrations/`](../../../migrations/) (`084`, `085` строго до `086`) и `rollback_compatibility_decision(schema_changed=True, new_writes_occurred=True) == 'STOP_AND_RESTORE_FROM_BACKUP'` в [`tests/test_r125_vds_prep.py`](../../../tests/test_r125_vds_prep.py). | `085`/`086` развёрнуты в рамках отдельного Track 0 (`R1-20`/`R1-23` на точном `905e5f21`, квитанция `#issuecomment-7469434497`), тогда как `R1-24` и `R1-25` **не развёрнуты** и живой rollback/restore drill для `R1-25` не выполнялся (`NOT_RUN`). | `PREP_ONLY` (`0/5`) |
| `AT-RECOVERY` Synthetic Restore Drill (`R1-25.02` prep) | `run_synthetic_restore_drill` и `verify_backup_manifest` на одноразовом PostgreSQL (`pg_dump`/`pg_restore`) с seed пользователей, кошельков, ledger, manual credit receipt (`R1-20`), legal doc (`R1-21`), support ticket (`R1-22`), медиа и `catalogue.json` + негативный тест `CHECKSUM_MISMATCH` при порче байта. | `classification='synthetic_restore_drill'`, `actual_vds_backup_restore_drill='NOT_RUN'`, `formal_r125_acceptance='PREP_ONLY_0_OF_5'`. | `PREP_ONLY` (`0/5`) |
| Runbook Alignment | Раздел `Подготовка выравнивания R1-25 (FUNCTIONAL_TEST, PREP ONLY)` в [`docs/operations/DEPLOYMENT.md`](../../operations/DEPLOYMENT.md#подготовка-выравнивания-r1-25-functional_test-prep-only) (exact SHA, secret-free preflight, env-change recreate, closed DB/internal ports, zero Chromium on VDS, zero `down -v`, `085->086`, `DW05-PRE03`). | Не закрывает [`ROADMAP.md`](../../planning/ftl1-manual-acceptance-r1/ROADMAP.md) и `completion-level-register.json`. | `PREP_ONLY` (`0/5`) |

## Таблица критериев `R1-25.01`–`R1-25.05` (строго `0/5` до закрытия `R1-24`)

| Критерий | Deps | Подготовительное покрытие | Формальный статус |
| --- | --- | --- | --- |
| `R1-25.01` | `R1-02.05`, `R1-03.05`, `R1-12.05`, `R1-17.05`, `R1-24.05` | Unit-проверки `validate_release_shas`, `validate_vds_preflight`, `scrub_secrets`, disk guard в [`tests/test_r125_vds_prep.py`](../../../tests/test_r125_vds_prep.py). | `NOT_RUN` (`PREP_ONLY`, `0/5`) |
| `R1-25.02` | `R1-25.01` | `AT-RECOVERY` (`run_synthetic_restore_drill`, `verify_backup_manifest`) в одноразовом PG в [`tests/test_r125_vds_prep.py`](../../../tests/test_r125_vds_prep.py). | `NOT_RUN` (`PREP_ONLY`, `0/5`) |
| `R1-25.03` | `R1-25.02` | Проверки migration manifest `084`/`085->086`, closed DB/internal ports и env-change recreate. | `NOT_RUN` (`PREP_ONLY`, `0/5`) |
| `R1-25.04` | `R1-25.03` | Зафиксировано требование отдельного разрешения владельца, bounded 1–2 пользователей и zero Chromium on VDS в [`DEPLOYMENT.md`](../../operations/DEPLOYMENT.md#подготовка-выравнивания-r1-25-functional_test-prep-only). | `NOT_RUN` (`PREP_ONLY`, `0/5`) |
| `R1-25.05` | `R1-25.04` | Проверки `rollback_compatibility_decision`, запрет `docker compose down -v` и сверка runbook. | `NOT_RUN` (`PREP_ONLY`, `0/5`) |

## Границы и запреты

- `ROADMAP.md`, `completion-level-register.json` и документы `docs/planning/ftl1-manual-acceptance-r1/*` не изменялись.
- Операции на Test VDS, SSH/deploy, Playwright/Chromium на VDS и `docker compose down -v` не выполнялись.
- `R1-25` остаётся **`INDEPENDENT_PREP_READY_PENDING_R1_24_CLOSURE`** (`0/5` формальных критериев).
