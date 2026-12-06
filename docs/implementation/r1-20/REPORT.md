# R1-20 — FUNCTIONAL_TEST (`DUAL-WAVE-04`, Group A)

[Owner order](OWNER_ORDER.md); [contract delta](CONTRACT_DELTA.md); [Antigravity Swarm Contract V3.0](../../engineering/ANTIGRAVITY_SWARM_CONTRACT.md); [Functional Level Behavior Contract](../../engineering/FUNCTIONAL_LEVEL_BEHAVIOR_CONTRACT.md).

**STATUS: IMPLEMENTED_PENDING_INTEGRATION_AND_AUDIT** (`DUAL-WAVE-04` Group A slice against `PREDEPLOY_HEAD=95d5bf1dabc5e6156415fba06111484819985546`, `TREE=e224b0141ee14ae6c9c8645db231335560b2d13b`). `audit_1=NOT_RUN`; `audit_2=NOT_RUN`; `achieved_level=null`; `merge_status=NOT_MERGED`. **На Test VDS R1-20 НЕ развёрнут.**

## Five Criteria Aligned Strictly to Frozen `ROADMAP.md` (`R1-20.01`–`R1-20.05`, `AC20`)

| Criterion | Weight | Implemented and verified | Status |
| --- | ---: | --- | --- |
| `R1-20.01` | 20% | Поиск существующего аккаунта по Telegram ID или наблюдаемому `@username` (`API86`, [`r120_manual_credit.py`](../../../src/elevenbot/r120_manual_credit.py)): отказ при невалидных/отрицательных/групповых ID (`422`), `404 TARGET_NOT_FOUND` без создания фиктивных аккаунтов, `409 TARGET_AMBIGUOUS` без выбора произвольной записи; UX выбора подтверждённого числового ID (`A69`) в [`r120-manual-credit.js`](../../../miniapp/frontend/r120-manual-credit.js). | `IMPLEMENTED` |
| `R1-20.02` | 20% | Серверный preview (`API87`, `manual_credit_previews`): целое `1..100000`, единица `darkflow_token`, режимы `live`/`demo`, причина `5..500` символов, отказ на `0`/отрицательных/дробных/`>100000`, вычисление `before`/`after` и `fingerprint` на сервере без движения баланса; UX формы и preview (`A70`). | `IMPLEMENTED` |
| `R1-20.03` | 20% | Атомарная проводка `kind='manual_credit'` с парными `DEFERRABLE` триггерами `ledger` ↔ `manual_credit_receipts` ([086_r120_manual_credit.sql](../../../migrations/086_r120_manual_credit.sql)), запрет переопределения параметров на `API88`, строгий CAS + `Idempotency-Key` без прямого `UPDATE balance`; UX подтверждения и ретрая с сохранением ключа (`A71`). | `IMPLEMENTED` |
| `R1-20.04` | 20% | Маркировка `PROMOTIONAL` / `MANUAL` / `referral_eligibility='INELIGIBLE'` в `wallet_funding_lots` (без `payments` и без V1/V2 реферальных вознаграждений), каноническое событие `finance.manual.credited` и отдельное `user_direct` уведомление (ошибка доставки не откатывает кредит), аудит `API129 domain=manual_credit` (`A72`). | `IMPLEMENTED` |
| `R1-20.05` | 20% | Блокировка при отзыве ADMIN между preview и confirm, защита от гонок и повторной проводки, очистка UI при `401`/`403`, покрытие тестами [`tests/test_r120_manual_credit.py`](../../../tests/test_r120_manual_credit.py) и [`r120-manual-credit.spec.cjs`](../../../miniapp/frontend/tests/r120-manual-credit.spec.cjs). | `IMPLEMENTED` |

## Verification & Scope Boundaries

- **Worktree & Swarm V3.0 execution:** Группа A (`s1` `dw04-wt-s1`, `s4` `dw04-wt-s4`, `s5` `dw04-wt-s5`) реализовала миграцию `086`, доменную/HTTP-логику, Admin UX (`A69`–`A72` + Playwright spec) и PG/HTTP тесты; общие точки входа интегрируются координатором после сдачи всех слотов; `0` рекурсивных субагентов/`monitor`/`verifier`, `DeepSeek IDLE`.
- **Preserved open gates & prohibitions:** Живые платежи, реальные генерации, списания (debit), массовые начисления, изменение миграций `001`–`084`, `ROADMAP.md`, `main`, frozen PR #118, `merge` и деплой на Test VDS запрещены; зависимости `R1-03.05`/`R1-19.05`, внешние gate-ограничения и два независимых аудита (`audit_1=NOT_RUN`, `audit_2=NOT_RUN`) сохраняются открытыми до финальной интеграции и CI.
