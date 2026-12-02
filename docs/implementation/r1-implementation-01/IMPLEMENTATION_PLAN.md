# R1-IMPLEMENTATION-01 — F0 и план25 подзадач

Основание: [оригинальное распоряжение владельца](sources/OWNER_IMPLEMENTATION_ORDER.txt). Frozen documentation71098478c252841f37e304ebec866be21c4eb4df/TREEfeff76b8e7c669d04efc58c74d519af505c9b208 принята; main2f57ef221f765a61ee13f725582d05451b282b1a/TREE022df97bd738a50597f156d227d815de3ee617fc неизменна. Инженерная ветка dev/r1-implementation-01 имеет frozen HEAD предком. PR118 и весь frozen пакет не меняются.

R1-01.05 закрыт PASS только как документальный предшественник в [новом реестре](EXECUTION_REGISTER.json), вне знаменателя25. IMPLEMENTATION_AUTHORIZED=YES только для этого пакета; native/merge/VDS/платежи/генерации/рассылки запрещены. Все F04-EXT-01–12 сохранены; EXT10 закрыт лишь в части кода и изолированных синтетических проверок. Наличие кода не закрывает DAG/нативные критерии. Самопроверка не независимый аудит.

## Единственные writers и seams

| Направление | Изолированный checkout | Единственная область записи |
|---|---|---|
| S1 Auth | r1-impl-auth | web.py,session/auth helpers,HTTP auth tests;Host/Origin/scope/proof не выбираются frontend |
| S2 Authority/admission/schema | r1-impl-authority | admin_authority/admin_access/admission/store/core/config/setup/telegram_operations/bootstrap;additive migrations065/066;DBtests |
| S3 Telegram | r1-impl-telegram | telegram.py/navigation.py/owned callback helpers,Telegram tests;welcome assets read-only |
| S4 Frontend | r1-impl-frontend | frontend HTML/CSS/JS,headless responsive harness/screenshots;separateuser/admin surfaces |
| S5 Координатор | r1-implementation-01 | интеграция после передачи writer lock,OpenAPI,связующие тесты,CI/evidence/execution register |

Каждый checkout от frozen HEAD; root переносит законченную серию коммитов в общий кандидат. Конкурирующая запись общих файлов запрещена. web.py остаётся у S1 до явной передачи; runtimeauthority у S2;frontend у S4;root после передачи единственный интегратор. Schema manifest использует отсортированные SQL и SHA256 db.migrate; baseline67SQL,последнийprefix064; резерв065_r1_admin_authority.sql и066_r1_pilot_admission.sql толькоS2. Исторические SQL/checksums не менять. Новая session-миграция требует отдельного согласования schemawriter.

## План реализации и проверок

Ниже критерии frozen Roadmap,не новая декомпозиция. Код компонентов разрешено готовить независимо; PASS только после всех обязательных deps и applicable tests. R1-02.02/.05 заблокированы отсутствием native permission/proof; зависимые finalacceptance не исключаются из знаменателя. Синтетические fixtures не native evidence. Фактический progress/acceptance в EXECUTION_REGISTER и итоговом REPORT.

| TASK_ID | Предшественники | Выход и критерий |
|---|---|---|
| R1-02.01 | R1-01.05 | Протокол LX01–LX12 и согласованные native клиенты без выполнения сейчас; критерий: LX01–LX12 имеют реальные client/version и negative expected, исполнения сейчас нет. |
| R1-02.02 | R1-02.01 | Доказательство signed identity реального reply launch обоих приложений; критерий: ровно один reply tap авторизует signed user; forwarded URL не авторизует. |
| R1-02.03 | R1-02.02 | Раздельный user/admin session scope, expiry, logout и revoke; критерий: user scope не открывает admin API; expired/revoked session даёт отказ. |
| R1-02.04 | R1-02.03 | Trusted onboarding без обязательной команды /start; критерий: новый signed user создаётся без /start, unsigned user ID отвергается. |
| R1-02.05 | R1-02.04 | Native replay/forward/cross-origin отказ и честный итог launch gate; критерий: replay/cross-origin отказ; недоступный безопасный mode даёт BLOCKED, не PASS. |
| R1-03.01 | R1-01.05 | Подтверждённый migration roster и additive схема единой ADMIN; критерий: ограниченные legacy роли не получают ADMIN вне утверждённого roster. |
| R1-03.02 | R1-03.01 | Идемпотентный bootstrap защищённого Global_admin; критерий: второй запуск не меняет protected owner; изменение env не переносит его. |
| R1-03.03 | R1-03.02 | Текущая PostgreSQL authority и fail-closed на всех старых и новых путях; критерий: DB outage и старый парольный route не дают admin actions. |
| R1-03.04 | R1-03.03 | CRUD администраторов с CAS, аудитом и немедленным revoke; критерий: stale expected revision отвергается; отозванный admin теряет доступ сразу. |
| R1-03.05 | R1-03.04 | Upgrade/restart и конкурентная защита владельца без env resurrection; критерий: SQL/UI/API и две гоняющиеся операции не снимают Global_admin. |
| R1-04.01 | R1-03.05 | Однократный импорт pilot membership отдельно от admin role; критерий: pilot membership не создаёт admin role; повтор import не воскрешает удалённого. |
| R1-04.02 | R1-04.01 | DB CRUD тестировщиков с current authority и аудитом; критерий: invalid/duplicate numeric ID не создаёт вторую membership; audit actor сохранён. |
| R1-04.03 | R1-04.02 | Переключение всех admission readers без env resurrection; критерий: удалённый из DB tester не возвращается из прежней env allowlist. |
| R1-04.04 | R1-04.03 | Admin UI списков, поиска, подтверждения ID и ошибок; критерий: поиск показывает подтверждаемый numeric ID; ошибка не рисует успешное добавление. |
| R1-04.05 | R1-04.04 | Revoke в двух клиентах без удаления кошельков, работ и истории; критерий: старый callback и HTTP session denied, wallet/jobs/media hashes сохранены. |
| R1-05.01 | R1-02.05, R1-03.05 | Пять главных inline разделов и вложенные студия/библиотека; критерий: ровно пять top-level пунктов, библиотека только внутри студии. |
| R1-05.02 | R1-05.01 | Сохранение согласованной анимации и brand asset identity; критерий: согласованный hash/identity анимации сохранён; новый случайный GIF не принят. |
| R1-05.03 | R1-05.02 | Кнопки success/primary/danger с текстовым fallback; критерий: supported style сериализуется; unsupported client видит понятный text fallback. |
| R1-05.04 | R1-05.03 | Reply клавиатура Приложение и Админ панель по текущей роли; критерий: C видит одну reply кнопку, A/B две; revoke удаляет admin entry. |
| R1-05.05 | R1-05.04 | Все parent/page Back, stale callbacks и GIF↔текст переходы; критерий: Back возвращает category/page, stale message не выполняет действие с прежними правами. |
| R1-07.01 | R1-02.05, R1-03.05 | Общие design tokens, компоненты и состояния из референса; критерий: palette/type/spacing/components едины; числа макета помечены демонстрационными. |
| R1-07.02 | R1-07.01 | Отдельные user/admin origins и shell при одном backend; критерий: user entry не предоставляет admin scope, оба клиента используют общую DB identity. |
| R1-07.03 | R1-07.02 | Admin главная FLOW BRIDGE и пять разделов без demo-метрик; критерий: FLOW BRIDGE и пять разделов, нет @ITHRONIC и reference fake metrics. |
| R1-07.04 | R1-07.03 | User главная с пятью разделами и вложенной библиотекой; критерий: пять главных пунктов, четыре студии и вложенная библиотека reachable. |
| R1-07.05 | R1-07.04 | Responsive 320/360/390/430/Desktop, safe areas, focus и BackButton; критерий: на 320/360/390/430/Desktop нет horizontal scroll; focus/Back/safe-area работают. |
