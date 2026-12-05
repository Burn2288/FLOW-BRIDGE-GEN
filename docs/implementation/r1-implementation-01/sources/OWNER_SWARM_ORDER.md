# SWARM ENGINEERING SYSTEM V1.0 — распоряжение 03.12.2026

Источник: переданный владельцем в новую локальную Codex-сессию документ
MASTER ENGINEERING CONTEXT TRANSFER, контрольная точка 03.12.2026.
Это операционная фиксация распоряжения, не изменение frozen требований или приёмка.

SWARM_MODE=ENABLED; LOCAL_CHIEF_ENGINEER=1; CLOUD_STREAM_AGENTS=5;
SUBAGENTS=0; PARALLEL_EXECUTION=ENABLED; AUTONOMOUS_ENGINEERING=ENABLED.

Использовать исключительно существующие облачные чаты:

1. FLOW-BRIDGE-GEN_Stream 1.
2. FLOW-BRIDGE-GEN_Stream 2.
3. FLOW-BRIDGE-GEN_Stream 3.
4. FLOW-BRIDGE-GEN_Stream 4.
5. FLOW-BRIDGE-GEN_Stream 5.

Не создавать дополнительные чаты. Потокам запрещено создавать субагентов,
запускать AI-сессии, формировать дочерние потоки или делегировать задания.
Chief включает этот запрет в каждое поручение. Декомпозиция, согласование
общих файлов, интеграция, управление test VDS и единый отчёт принадлежат chief.
Не заявлять об отправке/исполнении без фактического подтверждения инструментом.
При блокировке продолжать независимую разрешённую работу и фиксировать ограничение.

Каждое задание содержит PROJECT, STAGE, STREAM, точный BASE, OBJECTIVE, SCOPE,
FILES, CONTRACTS, DELIVERABLES, ACCEPTANCE, TESTS, RESTRICTIONS,
SUBAGENTS=FORBIDDEN и REPORT. Приватные Windows/VDS данные не передавать потокам.

Текущий пакет — R1-IMPLEMENTATION-01-NATIVE-CLOSURE в Draft PR119,
ветка dev/r1-implementation-01, уровень FUNCTIONAL_TEST. Сохраняются
распоряжения об автономности и native scope, API06/API139, миграции065–067,
историческая приёмка81/81 и отдельная матрица текущих25 задач.
Инженерный прогресс не равен строгой или независимой приёмке.

Главный аудитор принимает один интегрированный результат. Самопроверка его
приёмку не заменяет. READY_FOR_R1_IMPLEMENTATION_01_FINAL_AUDIT присваивается
только после фактического закрытия обязательных критериев.

Без отдельного разрешения запрещены main/merge, изменение frozen контрактов,
следующий пакет, STANDARD/HIGH_PRODUCTION, реальные финансовые операции,
платные генерации, массовые рассылки и посторонние проекты.
