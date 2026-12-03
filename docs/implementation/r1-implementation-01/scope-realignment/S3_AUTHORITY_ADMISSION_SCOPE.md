# [Burn2288 #8 | MASTER #25 | AD-02] — R1-03/R1-04 functional scope — FUNCTIONAL_TEST

**Аналитический результат:** серверное ядро authority/admission функционально
реализовано и имеет сохранённые isolated доказательства. Повторять принятые PG
прогоны или развивать enrollment для подтверждения этого факта не требуется.
Полная frozen-приёмка UI и реальных двух клиентов остаётся неподтверждённой;
в частности, numeric-only roster не доказывает все frozen требования к профилю,
username и истории. Новая реализация этим документом не разрешается.

## Основание и неизменяемые границы

R1-FUNCTIONAL-SCOPE-REALIGNMENT-01 заменяет повтор полной correction wave в
данном задании. BASE remote проверен: HEAD
`26b476c2b255717410e4f220e7d977764878ed46`, TREE
`be0de1a511c7e1dc9b0ede03aa7b10afaf880b91`. Отдельная ветка
`work/burn2288/r1-scope-s3`; единственный изменяемый файл — этот документ.

Нормативные источники: frozen PR118 HEAD
`71098478c252841f37e304ebec866be21c4eb4df`:

- [TASKLIST](../../../planning/ftl1-manual-acceptance-r1/TASKLIST.md), §R1-03/04;
  [ROADMAP](../../../planning/ftl1-manual-acceptance-r1/ROADMAP.md), десять child rows;
- [BACKEND_CONTRACTS](../../../planning/ftl1-manual-acceptance-r1/BACKEND_CONTRACTS.md),
  BC02/BC03; [API_CONTRACTS](../../../planning/ftl1-manual-acceptance-r1/API_CONTRACTS.md),
  API02–11, отдельно принятое [API139 v1](../corrections/API139_V1.md);
- [ACCEPTANCE](../../../planning/ftl1-manual-acceptance-r1/ACCEPTANCE.md), AC03/AC04;
  [ADMIN_MINIAPP_UX_CONTRACT](../../../planning/ftl1-manual-acceptance-r1/ADMIN_MINIAPP_UX_CONTRACT.md),
  A03–A13; [CHANGE_MAP](../../../planning/ftl1-manual-acceptance-r1/CHANGE_MAP.md),
  F04-EXT-02 и другие внешние условия.

[EXECUTION_REGISTER](../EXECUTION_REGISTER.json) сохраняет25 task IDs,
27 dependency references и isolated PASS у всех десяти строк ниже. Это не
объявление полной target/native приёмки. Не меняются code22/25, strict10/25,
native0/12, EC documentary5/7, EC closed0/7. Исторический NOT_STARTED в frozen
плане не переписывается по результатам реализации.

## Достаточность каждого child

В колонке проверки указан остающийся объём AC03/AC04 на целевом запуске,
а не требование повторить уже принятый isolated тест. «Расширение» не добавляет
зависимость в существующий DAG и не отменяет обязательный auth/native gate.

| Child / критерий | Реализовано: конкретный источник | Остаётся / обязательная проверка | Позднее предложенное расширение |
|---|---|---|---|
| R1-03.01 — approved roster, единый ADMIN без повышения legacy | `admin_authority.py:bootstrap_authority`, explicit roster/digest;065/066; `test_r1_authority.py:test_legacy_roles_not_promoted_and_revoke_keeps_user_history` и upgrade-from064 | Реальный approved migration roster/mapping не выводится из fixtures. Сверить обезличенный outcome согласованного roster, не запрашивать приватные IDs и не повторять bootstrap | Device enrollment не определяет migration roster и не заменяет его |
| R1-03.02 — protected Global_admin, повтор bootstrap | `bootstrap_authority` запрещает иной owner/digest и не оживляет revoke;065 защищает owner/member/user/identity/role | Исторические owner-only bootstrap/health есть; они не доказывают equal-rights A/B. Сохранить A и проверить отрицательные пути на согласованном target без смены владельца | Recovery A не даёт нового bootstrap/password bypass |
| R1-03.03 — current PostgreSQL authority, fail-closed | `current_capabilities`, `is_admin_telegram`, `require_admin`; `admin_access.py:active` не выдаёт права; `web.py:account`; Telegram current-authority gate | Уже открытые реальные B HTTP/Telegram и stale controls после revoke; согласованный outage/recovery в правильном scope. Signed proof/current role нельзя снять ради демонстрации | Новые device generations/PoP/epochs не являются отсутствующей реализацией current ADMIN guard |
| R1-03.04 — admin CRUD/CAS/audit/revoke | `r1_access.py:listing/mutate`; API05, API06 UUID и API139 pending target;066/067 receipts; `admin.js` review/confirm/server result | Native UI B назначение/отзыв, stale revision и немедленный deny; дополнительно разобрать frozen UI расхождения ниже | Управление устройствами не требуется для numeric admin CRUD |
| R1-03.05 — restart/upgrade/owner race/ACL |065–067, `r1_runtime_acl.py`; `test_r1_authority.py`, `test_r1_api139.py` проверяют SQL guards, races, pre067 receipts, immutable replay и fencing | Не выдавать disposable ACL/upgrade за актуальную проверку конкретного runtime principal. Использовать уже записанную qualification; закрыть оставшиеся target multi-user шаги при их фактической доступности | Криптографическая модель enrollment не заменяет concurrency/ACL evidence |
| R1-04.01 — pilot import отдельно от ADMIN | `admission_store.py:import_pilots`, отдельный digest/state; повтор import только сверяет исходный roster | Подтверждённый фактический import outcome, если реально нужен approved pilot roster; fixtures не доказывают наличие C/D. Не повторять import для оживления доступа | Подключение устройства не предоставляет pilot/ADMIN |
| R1-04.02 — pilot CRUD/audit/current actor | `mutate_pilot`, API07–09,066/067; guards и CAS; pending ID не создаёт users/wallet; duplicate/no-op receipts сохранены | B добавляет/исключает реального C через UI без redeploy, invalid/duplicate outcomes; actor берётся с сервера | Дополнительные auth ceremonies не являются частью membership CRUD |
| R1-04.03 — DB readers, отсутствие env resurrection | `admission.py:is_admitted`, `admission_store.py:current_admission`; Telegram/HTTP читают актуальное решение; env membership не выдаёт private admission | Сопоставить согласованный restart/stale keyboard target evidence; не начинать новый infrastructure study. Private/public и ADMIN как основание admission должны трактоваться раздельно | Device recovery не может восстанавливать role/membership из env |
| R1-04.04 — UI roster/search/confirmation/errors | `admin.html`, `admin.js:loadRoster/review/send`; pending/materialized/protected/revoked, numeric search, cursor, reason/CAS/key; success только после server receipt | Frozen A04/A07/A09/A13 и username/profile/history sufficiency не полностью доказаны: см. следующий раздел. Native errors/conflict/unknown outcome остаются отдельной проверкой | UI устройств, auto-detection физических устройств и enrollment wizard не закрывают эти roster поля |
| R1-04.05 — revoke двух клиентов, сохранность данных | HTTP/Telegram regression и WAVE02 независимые ADMIN/pilot transitions; snapshot wallet/jobs/media/history; revoke не удаляет assets | Реальные B/C stale session/callback и D isolation, safe before/after hashes без финансовых операций. Потеря ADMIN при отдельном pilot сохраняет user access; pilot revoke при действующем ADMIN не равен исключению | Предложенная device invalidation не считается выполненным target revoke |

Пути исходников в таблице: `src/elevenbot/`, `miniapp/backend/`,
`miniapp/frontend/`, `migrations/`, `tests/` соответственно. Domain-helper
`list_admins` не является зарегистрированным HTTP adapter; достаточность списка
оценивается по `r1_access.py`, не по наличию неиспользуемого helper.

## Конкретные оставшиеся расхождения интерфейса

1. TASKLIST §R1-04 требует username как поиск только текущей БД с показом ID и
   сценарии отсутствующего/изменённого username. API04/API07 задают numeric
   `search?:Int64`; `r1_access.py:listing` вызывает `identity(query)`, а
   `admin.html` прямо показывает «Поиск по Telegram ID». Реализован exact-ID
   поиск, не username resolution. Это обнаруженное несоответствие между более
   широким frozen текстом и точным transport/UI. Chief должен явно сопоставить
   нормативный объём и остаток; нельзя ни объявить username готовым, ни молча
   перевести frozen требование в позднее необязательное расширение.
2. A04/A07/A09 предусматривают известный профиль/имя/username, added_by/date;
   A13 — доступ к истории. `admin.js:loadRoster` выводит ID/state и revoke control;
   закрытый `r1_access.py:member` возвращает ID/user_id/active/revision/updated_at,
   для ADMIN также state/protected_owner, но не имя или actor добавления.
   Immutable DB audit существует, однако это не доказательство экранов
   карточки/истории. Не приписывать всему A03–A13 полноту по CRUD-тестам.

Это source findings, не новое изменение acceptance_status: существующие10/10
isolated PASS и общий знаменатель сохраняются. Оценка FUNCTIONAL_TEST должна
явно различать работающий CRUD и недоказанное полное frozen представление.

## Уже имеющиеся доказательства и их предел

- [Correction report](../corrections/CORRECTION_R1_REPORT.md):140 integrated PASS
  на Python/schema HEAD `1a635fe7fc3a91c5e0fdc736aaee4939a30ec486`,153 synthetic
  browser assertions и29 real loopback HTTP/PG browser assertions. Группы
  пересекаются; их нельзя суммировать или выдавать за native Telegram.
- [WAVE03 S3 report](../wave03/S3_ACCESS_REPORT.md): source
  `f508ba2a82d1c6bd8e9454309b68af26e2594135`, TREE
  `4848271a12c912ac87a3e71ac8bee88a3bc152e7`;3 новые HTTP/PG сценария и42 targeted
  PASS без skips. Проверены exact numeric filter/pagination, независимость
  roster revisions, peer ADMIN appointment/revoke/self-revoke и защита A.
- [WAVE02 S3 report](../wave02/S3_ACCESS_REPORT.md): source
  `46aca2cbe413f9b4ef6aa7e550a564a68377224f`,4 новых случая и28 targeted PASS:
  independent pilot admission после admin revoke, pilot revoke при ADMIN,
  отсутствие повышения существующей user session до admin scope.
- Source comparison с WAVE03 S3 до данного BASE не показывает изменений в
  admin_authority/admin_access/admission/admission_store, r1_access,065–067
  и test_wave03_access_management.py. Это подтверждает применимость чтения
  сохранённых тестов к этим исходникам, но не является новым test run на BASE.
- [VDS/native report](../vds/NATIVE_CLOSURE_REPORT.md) и
  [WAVE03 report](../wave03/REPORT.md) отделяют owner/runtime observations от
  полного multi-user/client verdict. Наличие A/здорового сервера не доказывает
  реальные B/C/D, их current access и сохранность после revoke.

## Что не требуется повторять или расширять сейчас

Не повторять accepted PG/CI, bootstrap, backup/restore/ACL qualification или
нативное исследование без нового технического основания. Не добавлять enrollment,
device storage/epochs/protocol endpoints, миграции, threat framework или новые
criteria для числового CRUD. EC05 lifecycle остаётся неутверждённым предложением;
EC03/EC06 platform-blocked review не обходится этой аналитикой. Documentary5/7
не означает ECclosed5/7: закрытых0/7. Недоказанные signed entry/holder binding и
существующие native gates сохраняются; аналитика не объявляет их необязательными.

Следующий минимальный шаг chief: внести это разделение в общий scope result,
явно разобрать два UI расхождения и оставить только необходимые уже заданные
AC03/AC04 target-проверки. Секреты/IDs/частный roster в облачный чат не нужны.

Проверки этого изменения — только source consistency, ссылки, неизменность
25 IDs/27 dependencies и frozen bytes; новых PG/CI/native прогонов нет.
Новые чаты/субагенты0; runtime и срок WAVE02 research не меняются.
