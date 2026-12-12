# DUAL-WAVE-06 — Итоговый отчёт волны (`FUNCTIONAL_TEST_STAND_COMPLETION`)

Связанные документы: [Руководство владельца по ручной проверке тестового стенда](../../operations/TEST_STAND_OWNER_GUIDE.md), [Deployment runbook](../../operations/DEPLOYMENT.md), [Отчёт R1-25](../r1-25/REPORT.md), [Отчёт R1-24](../r1-24/REPORT.md), [Отчёт R1-09](../r1-09/REPORT.md), [Контракт уровня FUNCTIONAL_TEST](../../engineering/FUNCTIONAL_LEVEL_BEHAVIOR_CONTRACT.md), [Antigravity Swarm Contract V3.0](../../engineering/ANTIGRAVITY_SWARM_CONTRACT.md), [ROADMAP](../../planning/ftl1-manual-acceptance-r1/ROADMAP.md).

**STATUS: READY_FOR_DUAL_WAVE_06_AUDIT** (`audit_1=NOT_RUN`, `audit_2=NOT_RUN`, `achieved_level=null`, `merge_status=NOT_MERGED`).

## 1. Состав работ DUAL-WAVE-06

| Трек / Группа | Область работ | Ключевые результаты |
| --- | --- | --- |
| **Track 0** | Совместимое развёртывание принятого `R1-24` на Test VDS | Пользовательские разделы и parity доступны на стенде (`bfacd321`, `0` новых миграций поверх `086`, `PRESERVED_TABLES=183`): Telegram Bot `/menu` (5 верхнеуровневых разделов + вложенный `Моя библиотека` внутри `Студия`, без обязательного `/miniapp` шага), USER Mini App `https://flowgen.jcmir.ru/`, ADMIN Mini App `https://admin.flowgen.jcmir.ru/`. `ACCESS_MODE=private`, `PAYMENTS_ENABLED=false`, `TOPUP_MODE=off`, `TOPUP_V2` не активирован (`CAPTURE_V1 rev=0`), `127.0.0.1:8091`, закрытый внешний `5432`, Caddy HTTPS `80`/`443`. |
| **Group A** | Закрытие реальных функциональных остатков `R1-02`, `R1-04`, `R1-09` и doc-синхронизация | В [`tests/test_dual_wave_06_stand_completion.py`](../../../tests/test_dual_wave_06_stand_completion.py) подтверждены связка `R1-09 + R1-10 (campaign_polls / poll_current_answers) + R1-21 (r121_consent_current)`, живой lifecycle доступов `R1-04`, auth/session scope & replay `R1-02`, все 6 метрик `read_report == 0`; исправлены 2 ссылки в `r1-24/REPORT.md`. Для `R1-02` предложена ограниченная `FUNCTIONAL_TEST`-диспозиция стенда (существующие synthetic/desktop + короткий чеклист ручного теста владельца; Android исключён владельцем; iOS/`LX07` cross-actor отложены в `DEFERRED_TO_STANDARD`). |
| **Group B** | Завершение готовности стенда `R1-25` и руководство владельца | Создано краткое руководство владельца [`TEST_STAND_OWNER_GUIDE.md`](../../operations/TEST_STAND_OWNER_GUIDE.md), добавлен негативный тест защиты действующей VDS DB в `tests/test_dual_wave_06_stand_completion.py`, проведена проверка стендового preflight, `pg_dump -Fc` + `pg_restore -l`, штатного рестарта и сохранности данных ([`r1-25/REPORT.md`](../r1-25/REPORT.md)). |

## 2. Выверенная арифметика Roadmap (`130` инженерных / `125` программных) без двойного учёта `R1-01`

- **База на конец `DUAL-WAVE-05`:**
  - `Engineering`: **`110 / 130` (`84.6154%`)** = `5` (`R1-01.01..05` док-freeze, включены в 130 и исключены из 125) + `105` программных критериев (`21` пакет: `R1-03..R1-08`, `R1-10..R1-24`).
  - `Software`: **`105 / 125` (`84.0000%`)** = те же `21 × 5 = 105` программных критериев.
  - **Идентичные `20` открытых критериев в обоих знаменателях на конец `DUAL-WAVE-05`:** `R1-02` (`5`, native), `R1-09` (`5`, числился `PARTIAL`), `R1-25` (`5`, `PREP_ONLY_0_OF_5`), `R1-26` (`5`, финальная приёмка, Audit 1, Audit 2, merge). (`110 + 20 = 130`; `105 + 20 = 125`.)
- **Прирост в `DUAL-WAVE-06` (ожидает аудита и утверждения владельцем ограниченной `R1-02` диспозиции):**
  - `+15` критериев (`R1-09` [`5`] + `R1-02` [`5`, ограниченная стендовая диспозиция `FUNCTIONAL_TEST`] + `R1-25` [`5`, стендовая готовность с `DEFERRED_*`]).
  - `R1-04` (`5`) подтверждён в интеграционном контуре дополнительно без повторного засчёта в прогресс (уже в `105`).
  - `R1-26` (`5`) **сохраняется `0/5` (`NOT_RUN`)** до ручной приёмки владельца, Audit 1, Audit 2 и отдельного разрешения на `merge`.
- **Итоговый прогресс после `DUAL-WAVE-06` (pending audit):**
  - `Engineering`: **`125 / 130` (`96.1538%`)**
  - `Software`: **`120 / 125` (`96.0000%`)**
  - Замороженный [`ROADMAP.md`](../../planning/ftl1-manual-acceptance-r1/ROADMAP.md) и `completion-level-register.json` не изменялись.

## 3. Явные границы `DEFERRED_TO_STANDARD` и `DEFERRED_TO_HIGH_PRODUCTION`

| Граница | Статус отложения | Пояснение для приёмки `FUNCTIONAL_TEST` |
| --- | --- | --- |
| Живые PSP-платежи (`platega`), активация `TOPUP_V2`, платные вызовы AI-провайдеров | `DEFERRED_TO_STANDARD` | На Test VDS действуют `PAYMENTS_ENABLED=false`, `TOPUP_MODE=off`, `CAPTURE_V1 rev=0`, генерации — без коммерческих платных вызовов и без фиктивного финансового успеха. |
| Разрушающий полный wipe/restore тест непосредственно на живой БД Test VDS | `DEFERRED_TO_STANDARD` | Заменён на обязательный `pg_dump -Fc` + `pg_restore -l` на VDS, штатный рестарт и полный изолированный `synthetic_restore_drill` в одноразовом PostgreSQL. |
| Кроссплатформенная матрица реальных мобильных клиентов (Android исключён владельцем, iOS, `LX07` cross-actor first-presenter) | `DEFERRED_TO_STANDARD` | В `FUNCTIONAL_TEST` подтверждается работа стендовых точек входа (`/menu`, `https://flowgen.jcmir.ru/`, `https://admin.flowgen.jcmir.ru/`) в автотестах и коротком ручном проходе владельца. |
| High-Availability (multi-node Postgres/app), нагрузочная квалификация 100+ RPS, глубокий security hardening | `DEFERRED_TO_HIGH_PRODUCTION` | Текущий стенд работает на одном Test VDS (`20 GiB`) исключительно для ручной проверки и аудита `FUNCTIONAL_TEST`. |

## 4. Формальный статус приёмки

- `audit_1=NOT_RUN` · `audit_2=NOT_RUN` · `achieved_level=null` · `merge_status=NOT_MERGED`
- Изменения в `main`, frozen PR #118, `ROADMAP.md` и `completion-level-register.json` не вносились.
