# FLOW-BRIDGE-GEN — R1-13-DEPLOY-CLOSURE-01

TASK_ID: `R1-13-DEPLOY-CLOSURE-01`
TARGET_LEVEL: `FUNCTIONAL_TEST`
PREVIOUS_AUDIT: `PASS_FOR_R1_13_IMPLEMENTED_SCOPE`
STATUS: `AUTHORIZED_FOR_EXECUTION` (`2026-12-05T12:44:52Z`)

## 1. Разрешение владельца и Главному инженеру

Владелец проекта `2026-12-05T12:44:52Z` явно и полностью утвердил выполнение `R1-13-DEPLOY-CLOSURE-01`:

1. Зафиксировать `PASS_FOR_R1_13_IMPLEMENTED_SCOPE` в `docs/implementation/r1-implementation-01/EXECUTION_REGISTER.json` с сохранением `achieved_level = null` и сохранённого вердикта `R1-12` (`PASS_FOR_R1_12_IMPLEMENTED_SCOPE`).
2. Устранить нормативные противоречия РОЙ V2.0 в [ANTIGRAVITY_SWARM_CONTRACT.md](../../engineering/ANTIGRAVITY_SWARM_CONTRACT.md) (строго read-only `workspace: "inherit"`, запрет `workspace: "share"` при наличии приватных untracked-файлов, парковка старых `share`-копий `s1`/`s4` от новых пишущих задач).
3. Перевести ограниченную постоянную политику ротации [TEST_VDS_RELEASE_ROTATION.md](../../engineering/TEST_VDS_RELEASE_ROTATION.md) в статус `APPROVED` с полным сохранением всех инвариантов (порог `>= 4 GiB` + бюджет backup/сборки, неприкосновенность PostgreSQL, Docker volumes, резервных копий, `.env`, `current` и `previous_rollback`, запрет blanket prune и `--force`).
4. Выполнить минимальную ротацию воспроизводимых артефактов на Test VDS, пройти штатный disk guard без обхода, упаковать точный релиз `a31b406eb5fd699f6782b4947bf55d6c718a7f91` / `d25697eaa94d357f5ee918e3a729ba2e59f56e28`, снять и проверить свежий приватный `pg_dump`, выполнить `wave04-stage.sh` и `r113-cutover.sh` (миграция `077_r113_provider_catalog.sql`), проверить сохранность 129 таблиц/rowsets + добавление `provider_catalog_models` и `provider_registry_heads.catalog_revision`, runtime identity, `/healthz`, сервисы и read-only ADMIN-поверхность агрегаторов.
5. Пересчитать сводку Roadmap с раздельным учётом реализации и формальной приёмки и опубликовать единый отчёт через Draft PR #119, после чего остановиться до решения Главного аудитора.

## 2. Контрольные точки

- `BASE_HEAD`: `a31b406eb5fd699f6782b4947bf55d6c718a7f91`
- `BASE_TREE`: `d25697eaa94d357f5ee918e3a729ba2e59f56e28`
- `PREVIOUS_RUNTIME_HEAD` (`previous_rollback`): `0fb59346cb2e997fdcd3f9bc25faac5995f3d3be`
- `PREVIOUS_RUNTIME_TREE`: `32869f84f481a8cb1590b83bc896b3d2d0f6ca67`
- Запреты сохраняются без исключений: `FUNCTIONAL_TEST` исключительно, без `R1-14`/`STANDARD`/`HIGH_PRODUCTION`/`main`/frozen PR118/merge/реальных финансов/платных генераций/массовых рассылок; `DeepSeek IDLE`; не читать/не трогать `scripts/test-vds/native-copied-proof-check.ps1`.
