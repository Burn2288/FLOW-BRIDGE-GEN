# R1-23 — FUNCTIONAL_TEST (`DUAL-WAVE-04`, Group B)

[Owner order](OWNER_ORDER.md); [contract delta](CONTRACT_DELTA.md); [Antigravity Swarm Contract V3.0](../../engineering/ANTIGRAVITY_SWARM_CONTRACT.md); [Functional Level Behavior Contract](../../engineering/FUNCTIONAL_LEVEL_BEHAVIOR_CONTRACT.md).

**IN_PROGRESS_COORDINATOR_INTEGRATION / FUNCTIONAL_TEST SLICE** (`DUAL-WAVE-04`, Group B, `R1-23` параллельно с `R1-20` в Group A). `PRODUCT_STATUS=PARTIAL_WITH_EXPLICIT_FUNCTIONAL_BLOCKERS`; `audit_1=NOT_RUN`; `audit_2=NOT_RUN`; `achieved_level=null`; `merge_status=NOT_MERGED`. **Живая внешняя квалификация Telegram-доставки (`external notification qualification`) и развёртывание `R1-23` на Test VDS НЕ выполнены и запрещены без отдельного решения владельца.**

## Five Criteria Aligned Strictly to Frozen `ROADMAP.md` (`R1-23.01`–`R1-23.05`, `AC23`)

| Criterion | Weight | Planned / implemented scope | Status |
| --- | ---: | --- | --- |
| `R1-23.01` | 20% | [085_r123_domain_events_notifications.sql](../../../migrations/085_r123_domain_events_notifications.sql), [`r123_notifications.py`](../../../src/elevenbot/r123_notifications.py) и UI `A83` в [`r123-notifications.js`](../../../miniapp/frontend/r123-notifications.js): маршруты `default` / override / explicit disable (без fallback к `default`) для Top-up, 4 студий генерации (`image`, `video`, `audio`, `music` × `succeeded`/`failed`/`uncertain`) и Report; безопасный decimal string int64 `group_id` + optional `thread_id`. | `SLICE_IMPLEMENTED_PENDING_INTEGRATION` |
| `R1-23.02` | 20% | Immutable `domain_events` и транзакционный `notification_outbox` с уникальным `delivery_key`, pinned `route_version_id`/`route_revision`, нормализацией `payment.credited -> finance.topup.credited` и строгим `kind` для `generation.*` (`085` + `r123_notifications.py`). | `SLICE_IMPLEMENTED_PENDING_INTEGRATION` |
| `R1-23.03` | 20% | Пустая таблица `notification_approved_test_targets`, явный test-send `API113` (`202 pending`) с проверкой `target_revision`, ADMIN authority и одобренной цели (`TEST_TARGET_DENIED` при отсутствии) в backend и UI `A83` ([`r123-notifications.js`](../../../miniapp/frontend/r123-notifications.js)). | `SLICE_IMPLEMENTED_PENDING_INTEGRATION` |
| `R1-23.04` | 20% | Fenced claim/lease outbox (`max 5` попыток, `24h` deadline, `10/60/300/1800s` + `RetryAfter`), non-recursive `operations.delivery_failed`, `unknown` при timeout/истечении lease (`0` автоповторов), история `A84` и доказательная сверка `API125` (`sent`/`not_sent` + CAS + `evidence_ref`) без слепого retry в [`r123-notifications.js`](../../../miniapp/frontend/r123-notifications.js). | `SLICE_IMPLEMENTED_PENDING_INTEGRATION` |
| `R1-23.05` | 20% | Allowlisted `safe_payload` без секретов/`initData`/launch URL/сырых webhook/полного prompt/приватных URL, изоляция бизнес-коммита от ошибок доставки и синтетический Playwright UI-сценарий [`r123-notifications.spec.cjs`](../../../miniapp/frontend/tests/r123-notifications.spec.cjs) (`390x844` & `1280x800`). | `SLICE_IMPLEMENTED_PENDING_INTEGRATION` |

## Verification & Open Gates

- **S9 Frontend & Docs checks executed:** синтаксическая проверка `node -c` для [`miniapp/frontend/r123-notifications.js`](../../../miniapp/frontend/r123-notifications.js) и [`miniapp/frontend/tests/r123-notifications.spec.cjs`](../../../miniapp/frontend/tests/r123-notifications.spec.cjs). Тяжёлый локальный запуск Playwright и pytest в слоте `s9` не запускался (выполняется координатором после сборки общих seams и интеграции).
- **Open external & acceptance gates preserved:**
  - `external notification qualification`: `NOT_RUN` (реальные группы/топики Telegram и права бота в боевых чатах не проверялись; `notification_approved_test_targets` пуста по умолчанию).
  - `audit_1`: `NOT_RUN`, `audit_2`: `NOT_RUN`, `achieved_level`: `null`.
  - Формальные зависимости `R1-03.05`, `R1-16.05`, `R1-17.05`, `R1-19.05`, `R1-22.05` и параметры `R1-D08` сохранены.
  - Запреты сохранены: `main`, frozen PR #118, `merge`, Test VDS deploy `R1-23`, `STANDARD` и `HIGH_PRODUCTION`.
