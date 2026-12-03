# WAVE04 S1 — roster lookup, профиль и история

`[Burn2288 #8 | MASTER #25 | AD-02] — Roster functional closure — FUNCTIONAL_TEST`.

## Scope и исходная ревизия

BASE HEAD `e8251403cce7d377638a00a2b7d739ae0cda052b`, TREE
`04472b41f9cb26eeb30ba3f0639dd13b98863576`, проверены через remote перед работой.
Ветка `work/burn2288/r1-wave04-s1` в отдельном checkout; старые ветки сохранены.
Прочитаны AGENTS/CONTRIBUTING, [scope matrix](../scope-realignment/FUNCTIONAL_TEST_SCOPE_MATRIX.json),
[актуальный TASKLIST](../scope-realignment/TASKLIST.md),
[MINIMAL_REMAINING_WORK](../scope-realignment/MINIMAL_REMAINING_WORK.md), frozen
[OWNER_REQUIREMENTS §3/4.1](../../../planning/ftl1-manual-acceptance-r1/sources/OWNER_REQUIREMENTS.md),
[AC03/AC04](../../../planning/ftl1-manual-acceptance-r1/ACCEPTANCE.md),
[API04/API07](../../../planning/ftl1-manual-acceptance-r1/API_CONTRACTS.md),
[A04/A07/A09/A13](../../../planning/ftl1-manual-acceptance-r1/ADMIN_MINIAPP_UX_CONTRACT.md).
Позднее прямое распоряжение WAVE04 разрешило этот functional diff; прежний
аналитический stop не является текущим запретом данной реализации.

Дополнение file ownership: chief уточнил **минимальное обновление
OpenAPI для новых roster endpoints** в рамках уже разрешённого владельцем WAVE04 scope.
Ответ в интерфейсе S1 передал chief; это не отдельное новое решение владельца. Другие общие
файлы/registry/workflows не меняются. Chief сериализует интеграцию/deploy.

## Реализованный diff

- `miniapp/backend/r1_access.py`: два additive read-only endpoints с current
  account/admin/origin/scope guards, R1 error envelope и закрытыми query params.
  Нет новой authority, identity creation, миграций или auth-протокола.
- `miniapp/frontend/admin.html` / `admin.js`: отдельный DB lookup; найденный
  профиль и числовой ID; обязательная кнопка подтверждения **выбора ID**, затем
  прежний review/reason/финальный confirm команды. Lookup сам не grants/revokes.
  Numeric roster filter остаётся отдельным. В списке появляются профиль,
  дата/actor назначения; история с пагинацией, exact source refs и неизвестными
  значениями вместо выдуманных данных. Вывод только textContent; устаревшие lookup/
  history results не переносятся на другой roster/context. Revoke очищает данные.
- `miniapp/openapi.json`: только две новые path записи со схемами ответов и ошибок;
  существующие API04/API07 и mutation DTO не меняются, новые frozen API IDs не
  присваиваются. `web.py` менять не потребовалось: existing registration уже есть.
- `tests/test_wave04_roster.py`: focused реальные loopback HTTP/disposable PG cases.
- `miniapp/frontend/tests/wave04-roster.spec.cjs`: synthetic browser checks.
- Этот отчёт. Никаких иных runtime файлов или dependencies.

## API и достоверность источников

| Endpoint | Контракт / отказ |
|---|---|
| GET `/api/v1/admin/roster/lookup` | Ровно один `username` (с optional @) или canonical `telegram_id`; только existing identities. Username case-insensitive exact, не global Telegram search. Если несколько известных actors в observed window имеют имя —409 AMBIGUOUS_USERNAME, без произвольного выбора. Нет наблюдения — profile=null; numeric known identity без имени отображает null fields |
| GET `/api/v1/admin/roster/member` | `domain=admins/testers`, numeric `telegram_id`; `limit`1–50, `before_revision` для descending history. `history_source=membership` по умолчанию; `legacy` только admins. Unknown member404; неверный domain/input422; authority/origin/scope deny401/403; DB failure503 через existing middleware |

API04/API07 `search?:Int64` и их **закрытые Member/Membership DTO сохранены**.
Username — только discovery hint; команда после review адресует подтверждённый
numeric ID существующими API05/08, отзыв API06/API139/09 прежний. Не используется
username как authority, новая role или замена target в уже подтверждённой команде.

Профиль читается из **последних5000 удерживаемых inbox updates**: только top-level
sender `message/callback_query/pre_checkout_query`, обе существующие сериализации
`from/from_user`, latest observation по update_id на actor; не forwarded sender и
не произвольный message text. В response только allowlisted name/username/ID/time,
не raw payload, prompt, proof, secret или token. Username removal/rename учитываются
последним observation. Результат сопоставляется с существующей identities table;
неизвестный отправитель не создаёт пользователя/кошелёк и не становится lookup match.

**Материальное ограничение:** BASE не имеет persistent username/name columns;
worker удаляет done inbox старше суток. Поэтому это *known retained DB observation*,
не полный или гарантированно актуальный Telegram directory. UI/API явно называют
ограничение; после очистки либо за пределами5000 последних updates профиль может
быть неизвестен. Постоянный каталог профилей потребует отдельно согласованного
profile-ingestion/schema scope; здесь он не создаётся и не выдаётся за готовый.
Только username, реально наблюдаемый в выбранном DB window, находится этим lookup.

Назначение: последний реальный enabled event из `r1_authority_audit` или
`r1_pilot_audit`; иначе исходная member.created_at. Bootstrap admin actor берётся из последнего реального ADMIN role event, если
нет enabled R1 event; member actor — только при отсутствии противоречащих
audit events. После self-revoke исходное назначение не подменяется revoker.
Если исходное значение недоказуемо, null. Pilot import не содержит actor: UI показывает
«неизвестно», не подставляет текущего admin. Это известные записи, не реконструкция
приватного отсутствующего профиля/истории.

История сохраняет отдельные namespaces `r1_authority_audit`, `r1_pilot_audit`,
`http_admin_role_events` (включая существующий bootstrap). UI позволяет выбрать
источник. Immutable source rows не меняются/не объединяются в выдуманные события;
role history может содержать те же действия в другом namespace, это явно видно.
Previous membership/role вычисляется по реальной предшествующей записи **до**
фильтра страницы; если её нет — unknown/null, не выдуманный false/ранг. Это additive
roster history read DTO, не ложное заявление о полной реализации API129 всех доменов.

## Проверки и классификация

Dedicated PostgreSQL16.15 container: task-owned, loopback55432, disposable tmpfs;
точный repository `github-service` DSN guard и explicit confirmation. Только
synthetic actors/updates/roles, без VDS/private Windows/реальных grants.

```sh
TEST_DATABASE_URL=postgresql://postgres:fixture-only-disposable@127.0.0.1:55432/elevenbot_test \
DISPOSABLE_POSTGRES_PROFILE=github-service DISPOSABLE_POSTGRES_CONFIRM=YES \
/tmp/wave02-s1-venv/bin/python -m pytest -q \
 tests/test_wave04_roster.py tests/test_r1_http_access.py \
 tests/test_r1_api139.py tests/test_openapi_viewer.py
node miniapp/frontend/tests/wave04-roster.spec.cjs
R1_SCREENSHOTS=/tmp/wave04-s1-browser node miniapp/frontend/tests/shell.spec.cjs
```

Первый targeted HTTP/PG/contract run: **34 PASS**, после дополнительного regression
case и R1-prefix correction — helper+OpenAPI **9 PASS**; результаты пересекаются,
не суммируются. Два existing aiohttp NotAppKeyWarning. Новый browser suite:
**21 assertions PASS**; existing shell suite **153 PASS**, synthetic SDK/transport,
не native. Protected baseline **114/114 SHA256 PASS**. Parse/compile и diff checks
PASS. Итоговый полный focused run после всех backend/UI правок и дополнительного self-revoke metadata case: **36 PASS**,
2 existing warnings,0 failures/skips. Новый OpenAPI inventory test PASS; существующие
operations/components семантически идентичны BASE, добавлены ровно две path записи.

Проверены latest/renamed/removed/ambiguous username, unknown identity/no creation,
no body leakage, API04/API07 numeric/closed DTO, appointed-by/date, unproven import
actor, source history before-state/pagination/bootstrap namespace, current-role
revoke, wrong scope/origin, duplicate/invalid input, pending target без ghost user;
в браузере explicit ID выбор и отдельный review, no automatic mutation, XSS text
escaping, stale lookup, Back cancel, revoke clearing и widths320/390/1280.

Classification: **REAL_LOOPBACK_HTTP_DISPOSABLE_PG_SYNTHETIC_ACTORS** и
**SYNTHETIC_BROWSER_SDK_TRANSPORT**. Не production/native/auth acceptance.
Существующие CRUD/CAS/API139 regressions не заменяются UI assertions.

## Осталось / интеграция

Chief: интегрировать source commit в PR119 и добавить новые focused Python/JS
файлы в явный workflow test list; workflows принадлежат chief и не редактировались.
Самостоятельные pytest discovery включают Python файл. Ветка S1 публикуется без
нового PR/shared push. Source SHA/TREE — в originating report/commit, не deployed
runtime. Финальные обязательные checks — на интегрированном SHA.

Предел source engineering: roster функциональность из сохранённых данных добавлена;
долговечный профильный каталог не реализован. Полные A04/A07/A09/A13 native flows,
ordinary launch, C/D/B реальные actors и итоговая приёмка остаются за существующими
gates. Не заявляется100% всего R1 или закрытие parent по этим checks.
Code22/25, strict10/25, native0/12, ECdocumentary5/7, ECclosed0/7 без повышения.
Runtime/frozen/main/registry/auth protocol/research expiry не изменены;
bootstrap на VDS/платные/финансовые/массовые операции не выполнялись. Subagents0.
