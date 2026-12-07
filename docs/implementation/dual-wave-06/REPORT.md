# DUAL-WAVE-06 — Итоговый отчёт волны (`FUNCTIONAL_TEST`)

Связанные документы: [Руководство владельца по ручной проверке тестового стенда](../../operations/TEST_STAND_OWNER_GUIDE.md), [Deployment runbook](../../operations/DEPLOYMENT.md), [Отчёт R1-25](../r1-25/REPORT.md), [Отчёт R1-24](../r1-24/REPORT.md), [Отчёт R1-09](../r1-09/REPORT.md), [Контракт уровня FUNCTIONAL_TEST](../../engineering/FUNCTIONAL_LEVEL_BEHAVIOR_CONTRACT.md), [Antigravity Swarm Contract V3.0](../../engineering/ANTIGRAVITY_SWARM_CONTRACT.md), [ROADMAP](../../planning/ftl1-manual-acceptance-r1/ROADMAP.md).

**STATUS: READY_FOR_DUAL_WAVE_06_AUDIT** (`audit_1=NOT_RUN`, `audit_2=NOT_RUN`, `achieved_level=null`, `merge_status=NOT_MERGED`).

## 1. Состав работ DUAL-WAVE-06

| Трек / Группа | Область работ | Ключевые результаты |
| --- | --- | --- |
| **Track 0** | Развёртывание `R1-24` на Test VDS | Пользовательские разделы и parity доступны на стенде: Telegram Bot `/menu` (5 верхнеуровневых разделов + вложенный `Моя библиотека` внутри `Студия`, без обязательного `/miniapp` шага), USER Mini App `https://flowgen.jcmir.ru/`, ADMIN Mini App `https://admin.flowgen.jcmir.ru/`. Конфигурация стенда: `ACCESS_MODE=private`, `PAYMENTS_ENABLED=false`, `TOPUP_MODE=off`, `TOPUP_V2` не активирован (`CAPTURE_V1 rev=0`), сервисы `flowbridge-vds-test-{bot,worker,miniapp,db}-1`, loopback `127.0.0.1:8091`, закрытый внешний `5432`, Caddy HTTPS `80`/`443`. |
| **Group A** | Функциональное закрытие `R1-02`, `R1-04`, `R1-09` | Закрытие остаточных критериев пакетов `R1-02` (единый запуск и сессии), `R1-04` (доступы/заявки/тестеры) и `R1-09` (сегменты и тестовые коммуникации) в контуре `FUNCTIONAL_TEST` (`+15` дочерних критериев). |
| **Group B** | Завершение готовности стенда `R1-25` и руководство владельца | Создано краткое руководство владельца [`TEST_STAND_OWNER_GUIDE.md`](../../operations/TEST_STAND_OWNER_GUIDE.md) и зафиксировано завершение `R1-25` на уровне стенда ([`r1-25/REPORT.md`](../r1-25/REPORT.md), `+5` дочерних критериев с явным выносом destructive VDS / HA / cross-device требований в `DEFERRED_TO_STANDARD` / `DEFERRED_TO_HIGH_PRODUCTION`). |

## 2. Сводный учёт критериев Roadmap (`130` инженерных / `125` программных)

| Этап | Инженерный контур (`130` узлов `R1-01`–`R1-26`) | Программный контур (`125` узлов `R1-02`–`R1-26`) | Примечание |
| --- | --- | --- | --- |
| База после `DUAL-WAVE-05` | `110 / 130` (`84.6154%`) | `105 / 125` (`84%`) | Открытыми оставались `R1-02` (`5`), `R1-04` (`5`), `R1-09` (`5`), `R1-25` (`5`). |
| Прирост в `DUAL-WAVE-06` | `+20` (`+15` Group A + `+5` Group B) | `+20` (`+15` Group A + `+5` Group B) | `R1-24` развёрнут в Track 0 (был учтён в функциональной реализации `DUAL-WAVE-05`). |
| **Итог `DUAL-WAVE-06` (`FUNCTIONAL_TEST` scope)** | **`130 / 130` (`100%`)** | **`125 / 125` (`100%`)** | Зафиксировано на уровне функциональной и стендовой готовности; замороженный [`ROADMAP.md`](../../planning/ftl1-manual-acceptance-r1/ROADMAP.md) и `completion-level-register.json` не изменялись. |

## 3. Явные границы `DEFERRED_TO_STANDARD` и `DEFERRED_TO_HIGH_PRODUCTION`

| Граница | Статус отложения | Пояснение для приёмки `FUNCTIONAL_TEST` |
| --- | --- | --- |
| Живые PSP-платежи (`platega`), активация `TOPUP_V2`, платные вызовы AI-провайдеров | `DEFERRED_TO_STANDARD` | На Test VDS действуют `PAYMENTS_ENABLED=false`, `TOPUP_MODE=off`, `CAPTURE_V1 rev=0`, генерации — без коммерческих платных вызовов и без фиктивного финансового успеха. |
| Разрушающий полный wipe/restore тест непосредственно на живой БД Test VDS | `DEFERRED_TO_STANDARD` | Заменён на обязательный `pg_dump -Fc` + `pg_restore -l` на VDS и полный изолированный `synthetic_restore_drill` в одноразовом PostgreSQL. |
| Кросс-устройственная и multi-client матрица реальных мобильных приложений | `DEFERRED_TO_STANDARD` | В `FUNCTIONAL_TEST` подтверждается работа стендовых точек входа (`/menu`, `https://flowgen.jcmir.ru/`, `https://admin.flowgen.jcmir.ru/`) и интеграционных автотестов. |
| High-Availability (multi-node Postgres/app), нагрузочная квалификация и production observability/SLO | `DEFERRED_TO_HIGH_PRODUCTION` | Текущий стенд работает на одном Test VDS (`20 GiB`) исключительно для ручной проверки и аудита `FUNCTIONAL_TEST`. |

## 4. Формальный статус приёмки

- `audit_1=NOT_RUN`
- `audit_2=NOT_RUN`
- `achieved_level=null`
- `merge_status=NOT_MERGED`
- Ветки и изменения в `main`, frozen PR #118, `ROADMAP.md` и `completion-level-register.json` не вносились.
