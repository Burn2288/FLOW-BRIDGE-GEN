# R1-19 Implementation & Contract Delta (BC12 / BC18 / AC19 / A63–A68)

Адресная дельта реализации поверх замороженных контрактов PR #118 (без изменения самой замороженной точки PR #118) и принятого `R1-14`.

## 1. `DATA_MODEL` (`migrations/080_r119_payment_gateways.sql` & `src/elevenbot/r1_runtime_acl.py`)

- **Новые таблицы:** `r119_gateway_heads`, `payment_gateway_versions` (`UNIQUE(gateway_id, revision)`, partial `UNIQUE(gateway_id) WHERE state='published'`, trigger `r119_payment_gateway_versions_guard()`), а также immutable-таблицы с trigger `immutable_row()`: `r119_preset_versions`, `r119_gateway_previews`, `r119_gateway_audit`, `r119_admin_operations`.
- **Начальная инициализация:** только реальные существующие адаптеры `platega` (`RUB`, из `topup_settings`, `enabled=false`) и `telegram_stars` (`XTR`, `enabled=false`, `deployment_capability='deployment_prohibited'`); без фиктивных шлюзов и коммерческих пресетов.
- **Аддитивное расширение existing таблиц:**
  - `topup_presets`: `gateway_id`, `currency`, `revision`, `archived`, `changed_by`, `changed_at`, нормализация `position` + constraint `0..9999`, partial `UNIQUE(gateway_id, currency, amount) WHERE enabled AND NOT archived`;
  - `topup_orders`: nullable snapshot-столбцы `gateway_id`, `gateway_version_id`, `preset_id`, `preset_revision`, `selector_kind` + trigger `topup_orders_r119_snapshot_immutable` (запрет перезаписи после установки).
- **ACL:** least-privilege права для `elevenbot_app` в `080` и синхронный `apply_runtime_acl()` в [r1_runtime_acl.py](../../../src/elevenbot/r1_runtime_acl.py).

## 2. `FINANCE_CONTRACT` & `BACKEND_CONTRACTS` (`BC12`, `BC18`, `FC10`–`FC12`, `FC14`)

- Единый модуль [r119_gateways.py](../../../src/elevenbot/r119_gateways.py):
  - Runtime evaluation `evaluate_gateway_availability`: состояния `ready`, `disabled`, `unconfigured`, `unavailable`, `deployment_prohibited`; masked metadata секретов без раскрытия plaintext значений; запрет обхода deployment/payments gate; запрет новых активных `XTR`-пресетов без политики владельца (`XTR_POLICY_UNAPPROVED`).
  - Admin CAS workflow (`list_admin_gateways`, `get_admin_gateway`, `preview_gateway_update`, `update_admin_gateway` с one-way совместимой проекцией в `topup_settings` для `platega`, `list_admin_presets`, `upsert_admin_preset` с архивацией вместо DELETE при наличии ссылок, `preview_topup_menu` для `A68`).
  - Общая пользовательская authority `get_user_payment_gateways` и `validate_topup_request` (`preset_id XOR amount_minor`, отбрасывание клиентских credits/FX).
- Интеграция в [topups.py](../../../src/elevenbot/topups.py) и [topup_ui.py](../../../src/elevenbot/topup_ui.py):
  - `Topups.quote()` сохраняет обратную совместимость для существующих вызовов (`tests/test_topups.py`) и при `enforce_r119_gate=True` проверяет R1-19 до записи строк/checkout; `Topups.sync()`/`callback()`/`check()`/`tick()` продолжают сверку и synthetic refund reconciliation ранее созданных pending/unknown заказов после disable шлюза.
  - **Совместимость `TopupUI` с `tests/test_navigation.py` & `tests/test_topups.py`:** когда `r119_gateway_heads` не изменялся (`MAX(revision) == 0`), Telegram `TopupUI.panel()` сохраняет legacy поведение; как только конфигурация шлюзов управлялась через R1-19 (`revision > 0`), Telegram `TopupUI` и Mini App используют единую строгую R1-19 authority (точный текст `«На данный момент пополнения не принимаются»` при 0 доступных шлюзов и отказ stale-кнопок). Mini App `API83`/`API84` всегда применяет R1-19 с ревизии `0`.

## 3. `API_CONTRACTS`, `ADMIN_MINIAPP_UX_CONTRACT` (`A63`–`A68`, `AC19`) & Parity

- [miniapp/backend/r119_gateways.py](../../../miniapp/backend/r119_gateways.py) + [miniapp/backend/web.py](../../../miniapp/backend/web.py) (`origin_guard` exemption исключительно для authenticated server-to-server `POST /api/v1/payments/{gateway_id}/callbacks`) + [miniapp/openapi.json](../../../miniapp/openapi.json):
  - Admin: `API123`, `API79`, `API80`, gateway preview, `API81`, `API82`, `POST /api/v1/admin/topup-preview` (`A68`).
  - User: `API83`, `API84` (`202`), `API85` (owner-only `404`).
  - Callback: `API106` `POST /api/v1/payments/{gateway_id}/callbacks` (сохраняет прежние webhook endpoints, проверяет аутентификацию провайдера и работает после disable шлюза).
- Frontend [miniapp/frontend/r119-gateways.js](../../../miniapp/frontend/r119-gateways.js) (строго `scope == 'admin'`), [miniapp/frontend/app.js](../../../miniapp/frontend/app.js) (`#balance` parity + сохранение `#stars-*`), [admin.html](../../../miniapp/frontend/admin.html) (`A63` с явно отключённой карточкой `R1-20`) и [admin.js](../../../miniapp/frontend/admin.js).
