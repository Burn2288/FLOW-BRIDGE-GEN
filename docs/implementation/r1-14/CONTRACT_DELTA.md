# R1-14 Implementation & Contract Delta (BC04 / BC05 / AC14 / A48–A56)

Зафиксированная адресная дельта реализации поверх замороженных контрактов PR #118 (без изменения самой замороженной точки PR #118).

## 1. `DATA_MODEL` (`migrations/078_r114_routing_capabilities.sql` & `src/elevenbot/r1_runtime_acl.py`)

- **Расширение `approved_models` (все новые столбцы с `DEFAULT` для совместимости с существующим `model_policy.py`):**
  - `binding_id uuid NOT NULL UNIQUE`, `category text NOT NULL CHECK (category IN ('image','video','audio','music','chat'))` (детерминированный backfill и trigger `r114_approved_models_defaults()`), `provider_config_version uuid REFERENCES provider_config_versions(id)`, `capability_revision bigint NOT NULL DEFAULT 0`, `capability_draft_id uuid`.
- **Расширение `model_capability_versions` (единый маркер публикации `published boolean` и `model_capability_one_published` сохранены):**
  - `revision`, `state IN ('draft','published','superseded','discarded')`, `actor_id`, `reason`, `source_version`, `schema_hash`, trigger `r114_model_capability_versions_guard()`.
- **Новые таблицы:**
  - `r114_capability_previews`, `r114_capability_audit`, `r114_studio_route_heads` (4 canonical категории `image`, `video`, `audio`, `music`), `generation_route_versions` (`allow_paid_fallback_after_unknown boolean NOT NULL DEFAULT false CHECK (allow_paid_fallback_after_unknown = false)`, unique `(category) WHERE state='published'`), `r114_route_previews`, `r114_route_audit`, `r114_admin_operations`, `r114_job_snapshots` (`quote_id PK`, immutable trigger).
- **ACL:** least-privilege права для `elevenbot_app` в `078` и синхронный `apply_runtime_acl()` в [r1_runtime_acl.py](../../../src/elevenbot/r1_runtime_acl.py).

## 2. `PROVIDER_TEMPLATE_CONTRACT` & `BACKEND_CONTRACTS` (`PT-06`, `BC04`, `BC05`)

- Единый [model_capabilities.py](../../../src/elevenbot/model_capabilities.py): сохранена совместимость legacy integer `validate_schema`/`validate_params` (`tests/test_ft019_model_capabilities.py`), добавлены конечный `validate_r14_schema` (`string`, `enum`, `integer`, `number`, `boolean`, `files`, `default`, `incompatible_with`, `adapter_modes`), `normalize_inputs`, `build_form_preview` и общий `validate_submission_inputs` (проверка владельца upload и реальных magic bytes через `elevenbot.r106_library.media_type`, без второго upload store).
- Единый [r114_routing.py](../../../src/elevenbot/r114_routing.py): `resolve_route` с детерминированным `(priority ASC, binding_id ASC)`, `enforce_launch_allowed` в [pricing.py](../../../src/elevenbot/pricing.py), [task_launch.py](../../../src/elevenbot/task_launch.py) и [image_commands.py](../../../miniapp/backend/image_commands.py) строго до `reserve_task_tokens`; pinned snapshots `pin_job_snapshot`/`get_job_snapshot` и `load_pinned_execution_context` для фактического потребления закреплённого snapshot + исторической `provider_config_versions` внутри `TaskLaunch.dispatch()` (`R114-01`, без второго execution engine); в [provider_execution.py](../../../src/elevenbot/provider_execution.py) и [task_launch.py](../../../src/elevenbot/task_launch.py) `UnknownOutcome` переводится в `uncertain` без повторного платного POST и без платного fallback (`R114-03`).

## 3. `API_CONTRACTS` & `ADMIN_MINIAPP_UX_CONTRACT` (`A48`–`A56`, `AC14`)

- Добавлены в [miniapp/backend/r114_routing.py](../../../miniapp/backend/r114_routing.py) и зафиксированы в [miniapp/openapi.json](../../../miniapp/openapi.json):
  - `GET /api/v1/catalogue` (`API12`, аддитивное расширение `categories`, `binding_id`, `category`, `capability_version`, `input_schema` без ломки прежних ключей) и `GET /api/v1/models/{id}/capabilities` (`API13`).
  - `POST /api/v1/quotes` ([image_commands.py](../../../miniapp/backend/image_commands.py) + [openapi.json](../../../miniapp/openapi.json)): аддитивно поддержан опциональный объект `params` для сквозной серверной проверки `validate_submission_inputs` в реальной Mini App точке входа (`R114-02`, при сохранении запрета лишних полей и без переноса будущих студийных форм `R1-16`/`R1-17`).
  - `GET /api/v1/admin/models` (`API14`), `GET /api/v1/admin/models/{id}` (`API43`), `GET /api/v1/admin/models/{id}/capabilities` (`API46`), `PUT`/`DELETE /api/v1/admin/models/{id}/capabilities/draft` (`API15`/`API136`), `POST .../preview|publish|rollback` (`API16`/`API17`/`API42`), `GET .../versions` (`API40`), `POST .../visibility/preview|confirm` (`API44`/`API45`, делегирование в `model_visibility`).
  - `GET/POST /api/v1/admin/routes` (`API32`/`API33`), `GET /api/v1/admin/routes/{id}` (`API38`), `PUT/DELETE .../draft` (`API34`/`API137`), `POST .../preview|publish|rollback` (`API35`/`API36`/`API37`), `GET .../versions` (`API41`).
- ADMIN UI [admin.html](../../../miniapp/frontend/admin.html) + [r114-routing.js](../../../miniapp/frontend/r114-routing.js) (отдаётся через [web.py](../../../miniapp/backend/web.py) строго при `scope == 'admin'`) реализуют `A48`–`A56` поверх существующего дизайна.
- **Change Map:** модифицированы `migrations/078_r114_routing_capabilities.sql`, `src/elevenbot/{r1_runtime_acl,model_capabilities,r114_routing,pricing,task_launch,provider_execution}.py`, `miniapp/backend/{r114_routing,image_commands,web}.py`, `miniapp/openapi.json`, `miniapp/frontend/{admin.html,admin.js,r114-routing.js,style.css}`, `tests/test_r114_routing_capabilities.py`, `miniapp/frontend/tests/{r114-routing.spec.cjs,http-pg.spec.cjs}`, `.github/workflows/r1-implementation-01.yml`.
