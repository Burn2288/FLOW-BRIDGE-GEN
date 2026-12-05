# R1-15 Implementation & Contract Delta (BC06 / BC18 / AC15 / A57–A59)

Адресная дельта реализации поверх замороженных контрактов PR #118 (без изменения самой замороженной точки PR #118) и принятого `R1-14`.

## 1. `DATA_MODEL` (`migrations/079_r115_pricing_tariffs.sql` & `src/elevenbot/r1_runtime_acl.py`)

- **Новые таблицы версионирования тарифов:**
  - `r115_tariff_heads` (`binding_id uuid PK -> approved_models(binding_id)`, `revision`, `published_id`, `draft_id`, `updated_at`),
  - `pricing_policy_versions` (`UNIQUE(binding_id, revision)`, partial `UNIQUE(binding_id) WHERE state='published'`, XOR CHECK на `percent` `0..100000` bps vs `fixed` `0..1000000`, `retail_unit='darkflow_token'`, `rounding='CEILING'`, trigger `r115_pricing_policy_versions_guard()`),
  - immutable-таблицы с trigger `immutable_row()`: `r115_tariff_previews`, `r115_tariff_audit`, `r115_admin_operations`.
- **Аддитивное расширение `task_price_quotes` (без backfill legacy строк):**
  - добавлены `created_at`, `binding_id`, `provider_version_id`, `route_version_id`, `capability_version`, `tariff_version_id`, `input_hash`, `retail_units`, `unit`, `source_cost`, `source_currency`, `source_unit`, `snapshot_schema_version` и индекс `task_price_quotes_user_created_idx`.
- **ACL:** least-privilege права для `elevenbot_app` в `079` и синхронный `apply_runtime_acl()` в [r1_runtime_acl.py](../../../src/elevenbot/r1_runtime_acl.py).

## 2. `FINANCE_CONTRACT` & `BACKEND_CONTRACTS` (`BC06`, `BC18`, `FC01`–`FC07`)

- Единый модуль [r115_pricing.py](../../../src/elevenbot/r115_pricing.py):
  - Точный расчёт `calculate_retail` через `Decimal` + `Fraction` (0..12 десятичных знаков, запрет `bool`/`float`/`NaN`/`Inf`/`<0`, проверка `fx_source`/`fx_expires_at`, 15-мин freshness / `cost_valid_until`, single final ceiling, `MAX_RETAIL_UNITS=1000000`, `ZERO_RETAIL_FORBIDDEN`, точный текст `UNKNOWN_PRICE_TEXT = 'Цена недоступна. Запуск закрыт.'`).
  - Версионированный workflow `list_tariffs`, `get_tariff`, `save_tariff_draft`, `preview_tariff`, `publish_tariff` (с синхронизацией совместимой проекции `task_price_rules` + `task_markup_modes` без создания второго тарифного движка и без мутации `ledger`), `rollback_tariff`, `list_tariff_versions`, `get_quote_dto`, `cancel_quote`.
- Совместимая интеграция в [pricing.py](../../../src/elevenbot/pricing.py):
  - `Pricing.quote()` / `Pricing.insert()` при наличии опубликованного `pricing_policy_versions` записывают `snapshot_schema_version=1`, TTL `10` мин и полный immutable snapshot в `task_price_quotes`;
  - `Pricing.confirm_once()` для действующих неистёкших `snapshot_schema_version=1` quote **запрещает молчаливый repricing** при последующей смене тарифа (`N -> N+1 -> N+2`), одновременно перепроверяя `enforce_launch_allowed`, admission и баланс до `reserve_task_tokens`; при истечении TTL (`expired=true`) возвращает replacement quote с `ok=False`. Legacy quotes (`snapshot_schema_version IS NULL`) сохраняют исходную семантику совместимости без backfill.

## 3. `API_CONTRACTS` & `ADMIN_MINIAPP_UX_CONTRACT` (`A57`–`A59`, `AC15`)

- [miniapp/backend/r115_tariffs.py](../../../miniapp/backend/r115_tariffs.py) + [miniapp/backend/web.py](../../../miniapp/backend/web.py) + [miniapp/openapi.json](../../../miniapp/openapi.json):
  - User: `GET /api/v1/quotes/{id}` (`API48`, owner-only `404`), `POST /api/v1/quotes/{id}/cancel` (`API49`, pending -> cancelled без ledger, accepted -> `409`).
  - Admin (`current_capabilities`): `GET /api/v1/admin/tariffs` (`A57`), `GET /api/v1/admin/tariffs/{id}` (`API50`), `POST .../draft` (`A58`), `POST .../preview` (`API51`), `POST .../publish` (`API59`), `POST .../rollback` (`API60`), `GET .../versions` (`API61`).
- Frontend [miniapp/frontend/r115-tariffs.js](../../../miniapp/frontend/r115-tariffs.js) (отдаётся строго при `scope == 'admin'`) + [admin.html](../../../miniapp/frontend/admin.html) + [admin.js](../../../miniapp/frontend/admin.js): экраны `A57`–`A59` без JS `Number` расчётов цены, отображение `«Цена недоступна. Запуск закрыт.»` вместо нулевой заглушки.
- Параллельные пользовательские студии `R1-16`/`R1-17` и новая реферальная политика `R1-18` не добавлялись.
