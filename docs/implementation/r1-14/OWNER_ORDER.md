# FLOW-BRIDGE-GEN — R1-14-FUNCTIONAL-IMPLEMENTATION

TASK_ID: `R1-14-FUNCTIONAL-IMPLEMENTATION`
AUTHORIZATION: `AUTHORIZED_BY_OWNER` (`2026-12-05T13:59:31Z`)
TARGET_LEVEL: `FUNCTIONAL_TEST`
SCOPE: `R1-14.01`–`R1-14.05` / `AC14` / `A48`–`A56` / `BC04`–`BC05`
SWARM: `V2.0` (`MAX_LEVEL1_WORKERS=5`, `DEEPSEEK=IDLE`)

## 1. Разрешение владельца и контрольная точка

Владелец `2026-12-05T13:59:31Z` разрешил реализацию `R1-14` в полном предусмотренном Roadmap объёме исключительно на уровне `FUNCTIONAL_TEST` поверх принятого `R1-13` (`BASE_HEAD=a5526048929938f146fe53ef3d1731fd46e1da51`, `BASE_TREE=d362c4fa778a440a53a9a473759623db87f91314`, `RUNTIME_HEAD=a31b406eb5fd699f6782b4947bf55d6c718a7f91`).

Зафиксированы сохранённые вердикты предыдущего этапа без отдельного промежуточного коммита:

- `PASS_FOR_R1_13_IMPLEMENTED_SCOPE`
- `PASS_FOR_R1_13_DEPLOY_IMPLEMENTED_SCOPE`
- `PASS_FOR_SWARM_V2_NORMATIVE_SCOPE`
- `PASS_FOR_R1_13_FINAL_DISPOSITION_SCOPE`

## 2. Пять критериев R1-14 (`FUNCTIONAL_TEST`)

- **`R1-14.01` (20%, dep `R1-12.05`):** Versioned category/model/provider binding для четырёх canonical категорий (`image`, `video`, `audio`, `music`), устойчивый `binding_id` при одинаковых `display_name`, детерминированный порядок маршрутов с tie-break и отсев отключённых/архивированных/несовместимых bindings без автоутверждения каталога.
- **`R1-14.02` (20%, dep `R1-14.01`):** Единая серверная FieldSpec-схема (`string`, `enum`, `integer`, `number`, `boolean`, `files`, `default`, `incompatible_with`, `adapter_modes`) с серверной проверкой фактических magic bytes, размера, количества и принадлежности upload в обоих клиентах.
- **`R1-14.03` (20%, dep `R1-14.02`):** Studio switches (`image`/`video`/`audio`/`music`), переключатели моделей и маршрутов, проверяемые на сервере до `reserve_task_tokens` на всех entry seams, без мутации ledger при отказе и с сохранением активных заданий и библиотеки.
- **`R1-14.04` (20%, dep `R1-14.03`):** Guarded `draft -> validate/preview -> publish -> history -> rollback/discard` с CAS, server authorization, immutable payload/version/hash и новыми ревизиями для rollback по `API12`–`API17`, `API32`–`API38`, `API40`–`API46`, `API136`–`API137` и `A48`–`A56`.
- **`R1-14.05` (20%, dep `R1-14.04`):** Immutable `r114_job_snapshots` на принятых заданиях при публикациях `N+1` / `N+2` (без подмены legacy) и строгий запрет повторного платного вызова и платного fallback после `UnknownOutcome`.

## 3. Ограничения и запреты

- `FUNCTIONAL_TEST` исключительно; `R1-15`, `R1-16`/`R1-17`, `STANDARD`, `HIGH_PRODUCTION`, `main`, frozen PR #118, `merge`, реальные платежи, платные генерации и массовые рассылки запрещены.
- Запрещено читать/изменять/индексировать/выполнять owner untracked `scripts/test-vds/native-copied-proof-check.ps1`; `workspace: "share"` при его наличии и `workspace: "inherit"` для записи запрещены; пишущие воркеры работают только в чистых `git worktree add` копиях.
- Развёртывание на Test VDS не выполняется без отдельного разрешения владельца на cutover (допустима только read-only проверка VDS и локальная сборка архива-кандидата).
