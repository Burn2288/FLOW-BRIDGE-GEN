# Актуальный инженерный TASKLIST первого пакета

Текущая разрешённая дельта: [OPTION_B_APPROVED / inline launch](../inline-launch/REQUIREMENTS_ADDENDUM.md). Для затронутых R1-02/R1-05 применяются `effective_criterion` реестра; поле `criterion` сохраняет frozen историческую формулировку. Остальные требования,25 IDs/27 dependencies и статусы приёмки сохранены. LX12 теперь проверяет полное удаление reply и актуальное inline-меню6/7; остальные гарантии LX01–LX12 не снимаются.

[Burn2288 #8 | MASTER #25 | AD-02] — FUNCTIONAL_TEST. Frozen TASKLIST сохранён; этот документ добавляет актуальный учёт, не заменяет критерии.

Для всех25 target_level=FUNCTIONAL_TEST, achieved_level=null; audit_1/audit_2 не подтверждены для финального продуктового уровня, merge_status=NOT_MERGED. Исторические81/81 не изменяются. PASS ниже относится только к engineering/isolated evidence.

[Трассировка](OWNER_SCOPE_TRACEABILITY.md) · [Машинная матрица](FUNCTIONAL_TEST_SCOPE_MATRIX.json) · [Минимальный план](MINIMAL_REMAINING_WORK.md) · [Три уровня](S5_READINESS_LEVELS.md) · [Реестр](../EXECUTION_REGISTER.json).

| Task | Dependencies | Implementation | Strict verification |
|---|---|---|---|
| R1-02.01 | R1-01.05 | IMPLEMENTED_PENDING_TEST | BLOCKED |
| R1-02.02 | R1-02.01 | BLOCKED | BLOCKED |
| R1-02.03 | R1-02.02 | PASS | BLOCKED |
| R1-02.04 | R1-02.03 | PASS | BLOCKED |
| R1-02.05 | R1-02.04 | IMPLEMENTED_PENDING_TEST | BLOCKED |
| R1-03.01 | R1-01.05 | PASS | PASS |
| R1-03.02 | R1-03.01 | PASS | PASS |
| R1-03.03 | R1-03.02 | PASS | PASS |
| R1-03.04 | R1-03.03 | PASS | PASS |
| R1-03.05 | R1-03.04 | PASS | PASS |
| R1-04.01 | R1-03.05 | PASS | PASS |
| R1-04.02 | R1-04.01 | PASS | PASS |
| R1-04.03 | R1-04.02 | PASS | PASS |
| R1-04.04 | R1-04.03 | PASS | PASS |
| R1-04.05 | R1-04.04 | PASS | PASS |
| R1-05.01 | R1-02.05, R1-03.05 | PASS | BLOCKED |
| R1-05.02 | R1-05.01 | PASS | BLOCKED |
| R1-05.03 | R1-05.02 | PASS | BLOCKED |
| R1-05.04 | R1-05.03 | PASS | BLOCKED |
| R1-05.05 | R1-05.04 | PASS | BLOCKED |
| R1-07.01 | R1-02.05, R1-03.05 | PASS | BLOCKED |
| R1-07.02 | R1-07.01 | PASS | BLOCKED |
| R1-07.03 | R1-07.02 | PASS | BLOCKED |
| R1-07.04 | R1-07.03 | PASS | BLOCKED |
| R1-07.05 | R1-07.04 | PASS | BLOCKED |

FUNCTIONAL_TEST: рабочий прототип/согласованные визуальные качества и минимум необходимых проверок. STANDARD: базовая эксплуатация, обычные ошибки и поверхностные недостатки. HIGH_PRODUCTION: максимально полная производственная готовность и углублённая квалификация. FUNCTIONAL_TEST и STANDARD достигаются только после двух независимых аудитов и merge в main. Сейчас ни один новый уровень не присваивается.
