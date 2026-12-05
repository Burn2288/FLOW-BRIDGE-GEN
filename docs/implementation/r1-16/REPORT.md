# R1-16 — FUNCTIONAL_TEST (`DUAL-WAVE-02`, Group A)

[Owner order](OWNER_ORDER.md); [contract delta](CONTRACT_DELTA.md); [Antigravity Swarm Contract V3.0](../../engineering/ANTIGRAVITY_SWARM_CONTRACT.md); [Functional Level Behavior Contract](../../engineering/FUNCTIONAL_LEVEL_BEHAVIOR_CONTRACT.md).

**READY_FOR_R1_16_FUNCTIONAL_TEST_AUDIT** (в составе единого **READY_FOR_DUAL_WAVE_02_AUDIT**), с итоговым подтверждением CI на точном `RESULT_HEAD` в [PR119 delivery receipt](https://github.com/Burn2288/FLOW-BRIDGE-GEN/pull/119). Реализация `5/5` (`100%` scope `R1-16`); `PRODUCT_STATUS=PARTIAL_WITH_EXPLICIT_FUNCTIONAL_BLOCKERS`; `audit_1=NOT_RUN`; `audit_2=NOT_RUN`; `achieved_level=null`; `merge_status=NOT_MERGED`. **R1-16 НЕ развёрнут на Test VDS** (runtime Test VDS зафиксирован на принятых и развёрнутых `R1-15`/`R1-19` `215defa833103872b50c7f172b8480e2dda1d422`).

## Five Criteria Aligned Strictly to Frozen `ROADMAP.md` (`R1-16.01`–`R1-16.05`, `AC16`)

| Criterion | Weight | Implemented and functionally verified | Status |
| --- | ---: | --- | --- |
| `R1-16.01` | 20% | Четыре Telegram-студии (`photo`/`image`, `video`, `speech`/`audio`, `music`) в [`src/elevenbot/r116_studios.py`](../../../src/elevenbot/r116_studios.py) и [`src/elevenbot/telegram.py`](../../../src/elevenbot/telegram.py): прямой поток `category -> model` поверх `R1-14` без шага агрегатора, отключённые студии/модели, пагинация по 5, stale handle guard via `r116_callback_handles`. | `IMPLEMENTED` (`audit_1=NOT_RUN`) |
| `R1-16.02` | 20% | Динамическая форма параметров (`ratio`, `duration`, `voice`, `style`, и др.) и bounded owned uploads (`r116_studio_uploads`) с проверкой общей server `R1-14` schema (`validate_submission_inputs`), magic bytes и owner upload resolver (`kind == 'r116'` в [`src/elevenbot/model_capabilities.py`](../../../src/elevenbot/model_capabilities.py)). | `IMPLEMENTED` (`audit_1=NOT_RUN`) |
| `R1-16.03` | 20% | Отображение server quote с моделью, единицей тарификации, ценой в `darkflow_token` (`R1-15`) и балансом `task_wallet`; отмена до подтверждения не создаёт `task_reserve`; недостаточность средств / `UNKNOWN_PRICE_TEXT` / просроченная котировка отклоняются fail-closed. | `IMPLEMENTED` (`audit_1=NOT_RUN`) |
| `R1-16.04` | 20% | Локализованные статусы заданий (`LOCALIZED_STATES` / `STATE_EXPLANATIONS`), запрет маскировки `UnknownOutcome -> uncertain` под `succeeded`, безопасная отмена (`r116_job_cancellations`) и строгая проверка ownership при открытии и скачивании результата. | `IMPLEMENTED` (`audit_1=NOT_RUN`) |
| `R1-16.05` | 20% | Полные проходы всех 4 студий до библиотеки `R1-06` (с точной ценой, ownership и скачиванием) и защита `r116_confirm_receipts` от duplicate callback без повторного списания (`test_r116_05_ac16_four_studios_full_e2e_to_library`, [`tests/test_dual_wave_02_integration.py`](../../../tests/test_dual_wave_02_integration.py)). | `IMPLEMENTED` (`audit_1=NOT_RUN`) |

## Verification & Scope Boundaries

- **Worktree & Swarm V3.0 execution:** Схема и core `082_r116_telegram_studios.sql` + `r116_studios.py` выполнены `@s3` (`dw02-wt-s3`), comprehensive suite `tests/test_r116_telegram_studios.py` выполнен `@s5` (`dw02-wt-s5`); `0` рекурсивных субагентов/`monitor`/`verifier`, `DeepSeek IDLE`.
- **Verification suites:** [`tests/test_r116_telegram_studios.py`](../../../tests/test_r116_telegram_studios.py), [`tests/test_dual_wave_02_integration.py`](../../../tests/test_dual_wave_02_integration.py), [`tests/test_r1_telegram_navigation.py`](../../../tests/test_r1_telegram_navigation.py), [`tests/test_wave04_telegram_home.py`](../../../tests/test_wave04_telegram_home.py), [`tests/test_r1_api139.py`](../../../tests/test_r1_api139.py). Итоговые 90/90 workflow runs на точном `RESULT_HEAD` фиксируются в PR #119.
- **Preserved open gates & prohibitions:** Live paid API calls, Mini App `R1-17` студии, native mobile/desktop UI, `merge`, `main`, frozen PR #118 и deploy `R1-16` на Test VDS запрещены; зависимости `R1-05.05`, `R1-14.05`, `R1-15.05` и прежние внешние условия квалификации сохранены.
