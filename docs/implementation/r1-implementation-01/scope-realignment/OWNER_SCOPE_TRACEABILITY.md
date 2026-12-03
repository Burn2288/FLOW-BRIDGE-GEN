# Исходный FUNCTIONAL_TEST scope — трассируемость первого пакета

`[Burn2288 #8 | MASTER #25 | AD-02] — R1-FUNCTIONAL-SCOPE-REALIGNMENT-01 / S1 — FUNCTIONAL_TEST`.

**ANALYTICAL_TRACEABILITY_ONLY.** BASE HEAD
`26b476c2b255717410e4f220e7d977764878ed46`, TREE
`be0de1a511c7e1dc9b0ede03aa7b10afaf880b91`; remote сверён 03.12.2026.
Последующее прямое поручение владельца разрешает эту аналитическую realignment,
не новую реализацию или повтор correction-wave. Единственный изменяемый файл —
этот документ. Старые ветки, frozen PR118, runtime и register сохраняются.

## 1. Вывод и правила границы

Все **25 children пяти parents R1-02/03/04/05/07 обязательны для первого пакета
FUNCTIONAL_TEST**. Ни один из них источниками не отнесён к STANDARD. При этом
полный R1 содержит 26 parents: первый пакет не означает реализацию всех остальных
функций, а поздняя очерёдность внутри R1 не означает более высокий completion level.
Критические auth/isolation/finance/data-preservation гарантии действуют уже сейчас.

[OWNER_REQUIREMENTS §0](../../../planning/ftl1-manual-acceptance-r1/sources/OWNER_REQUIREMENTS.md#L7)
требует минимально работающих сценариев, общих сервисов и реального backend вместо
декораций; запрещает откладывать критические гарантии и production hardening ради
него самого. [COMPLETION_LEVELS, таблица уровней](../../../planning/COMPLETION_LEVELS.md#L5)
различает минимально запускаемый/проверенный FUNCTIONAL_TEST и последующие уровни.
Это не основание исключать явный критерий владельца как «слишком строгий».

[FIRST_IMPLEMENTATION_BATCH, начало](../../../planning/ftl1-manual-acceptance-r1/FIRST_IMPLEMENTATION_BATCH.md#L3)
фиксирует ровно пять parents; §§«Критерии промежуточного выхода» и «Контроль первого
пакета» сохраняют 25 children/27 incoming edges и внешний R1-01.05. [ROADMAP §Авторитетность](../../../planning/ftl1-manual-acceptance-r1/ROADMAP.md#L5):
child не отменяет более широкий parent criterion TASKLIST/ACCEPTANCE. Поэтому даже
пять выполненных children не автоматически закрывают весь parent/ручную приёмку.

Исторические frozen `NOT_STARTED`, `IMPLEMENTATION_AUTHORIZED=NO`, `NOT_RUN`
описывают документационную фазу. [Исходное разрешение первого пакета](../sources/OWNER_IMPLEMENTATION_ORDER.txt)
и поздние owner orders/реестр учитываются отдельно; старые флаги нельзя переносить
на сегодня или трактовать как новое разрешение. Текущее задание S1 — только анализ.

## 2. Словарь точных источников для каждой строки

Каждая строка таблицы §3 ссылается на один exact ROADMAP child/line; обозначения
O/T/AC/B ниже дополняют его полным owner/parent/acceptance контекстом.

| Ref | Точный source path/section | Значение для first batch |
|---|---|---|
| O0 | [sources/OWNER_REQUIREMENTS.md §0](../../../planning/ftl1-manual-acceptance-r1/sources/OWNER_REQUIREMENTS.md#L7) | Общие минимальные работающие функции и обязательные критические гарантии |
| O1 | [OWNER_REQUIREMENTS §1.1](../../../planning/ftl1-manual-acceptance-r1/sources/OWNER_REQUIREMENTS.md#L24) | Exact menu/GIF/styles/fallback/Back/stale callbacks |
| O2 | [OWNER_REQUIREMENTS §2](../../../planning/ftl1-manual-acceptance-r1/sources/OWNER_REQUIREMENTS.md#L92) | Reply1/2, два origins, безопасный вход, signature/expiry/bot-user binding, отказ чужим URL |
| O3 | [OWNER_REQUIREMENTS §3](../../../planning/ftl1-manual-acceptance-r1/sources/OWNER_REQUIREMENTS.md#L102) | Global_admin, единая ADMIN, текущая authority, отдельный pilot/legacy import |
| O40 | [OWNER_REQUIREMENTS §4.0](../../../planning/ftl1-manual-acceptance-r1/sources/OWNER_REQUIREMENTS.md#L112) | Admin shell/reference/responsive/честные данные |
| O41 | [OWNER_REQUIREMENTS §4.1](../../../planning/ftl1-manual-acceptance-r1/sources/OWNER_REQUIREMENTS.md#L116) | Рабочие admin/pilot списки, поиск/ID/подтверждение/revoke/data preservation |
| O5 | [OWNER_REQUIREMENTS §5](../../../planning/ftl1-manual-acceptance-r1/sources/OWNER_REQUIREMENTS.md#L172) | User shell, shared services, consent, пять разделов, состояния/Back |
| O6/O8 | [OWNER_REQUIREMENTS §6](../../../planning/ftl1-manual-acceptance-r1/sources/OWNER_REQUIREMENTS.md#L178), [§8](../../../planning/ftl1-manual-acceptance-r1/sources/OWNER_REQUIREMENTS.md#L219) | Lifecycle/диагностика/целостность и evidence с actor/client/SHA/TREE; synthetic не live |
| T02/AC02 | [TASKLIST R1-02](../../../planning/ftl1-manual-acceptance-r1/TASKLIST.md#L76), [ACCEPTANCE AC02](../../../planning/ftl1-manual-acceptance-r1/ACCEPTANCE.md#L23) | Safe one-click launch и session/native negatives |
| T03/AC03 | [TASKLIST R1-03](../../../planning/ftl1-manual-acceptance-r1/TASKLIST.md#L98), [ACCEPTANCE AC03](../../../planning/ftl1-manual-acceptance-r1/ACCEPTANCE.md#L24) | Protected owner/current ADMIN/migration/revoke |
| T04/AC04 | [TASKLIST R1-04](../../../planning/ftl1-manual-acceptance-r1/TASKLIST.md#L121), [ACCEPTANCE AC04](../../../planning/ftl1-manual-acceptance-r1/ACCEPTANCE.md#L25) | DB pilot/admin controls без env restart |
| T05/AC05 | [TASKLIST R1-05](../../../planning/ftl1-manual-acceptance-r1/TASKLIST.md#L143), [ACCEPTANCE AC05](../../../planning/ftl1-manual-acceptance-r1/ACCEPTANCE.md#L26) | Exact Telegram tree/reply1/2/navigation |
| T07/AC07 | [TASKLIST R1-07](../../../planning/ftl1-manual-acceptance-r1/TASKLIST.md#L188), [ACCEPTANCE AC07](../../../planning/ftl1-manual-acceptance-r1/ACCEPTANCE.md#L28) | Две оболочки/визуальная система/реальные состояния |
| B1a/B1b/B2/B3a/B3b | [FIRST_IMPLEMENTATION_BATCH §Последовательность](../../../planning/ftl1-manual-acceptance-r1/FIRST_IMPLEMENTATION_BATCH.md#L27), [§Критерии промежуточного выхода](../../../planning/ftl1-manual-acceptance-r1/FIRST_IMPLEMENTATION_BATCH.md#L64) | Соответственно R1-02/03/04/05/07, промежуточный результат, не весь R1 |

## 3. Все 25 children: обязательность, точные refs, статус доказательств

**FT-BATCH** означает обязательный first-batch результат/проверку, не разрешение
его исполнить сейчас. Во всех строках также применяются O0/O6/O8 и общие section
contracts соответствующего parent в ROADMAP. Критерий ниже извлечён из current
register и совпадает с frozen ROADMAP; не новая редакция требований.

Статусы `C/S` — `implementation_status / acceptance_status` из
[EXECUTION_REGISTER](../EXECUTION_REGISTER.json) на BASE. `P=PASS`,
`IP=IMPLEMENTED_PENDING_TEST`, `B=BLOCKED`. Это **code/strict isolated**, не native
или независимый final audit. Evidence aliases E0–E4 и limits раскрыты в §4.
Колонка критерия выделяет контрольный результат; полная строка ROADMAP (включая
результат/проверку) и более широкий parent TASKLIST/AC сохраняют обязательность.

| Child / exact ROADMAP line | Все incoming deps (без изменения) | Owner → parent/AC → batch; класс | Обязательный критерий FUNCTIONAL_TEST | C/S; evidence / остаётся |
|---|---|---|---|---|---|
| [R1-02.01](../../../planning/ftl1-manual-acceptance-r1/ROADMAP.md#L41) | R1-01.05 | O2 → T02/AC02 → B1a; FT-BATCH | LX01–LX12 имеют реальные client/version и negative expected, исполнения сейчас нет | IP/B; E0/E2; safe product native/holder proof ещё не квалифицирован |
| [R1-02.02](../../../planning/ftl1-manual-acceptance-r1/ROADMAP.md#L42) | R1-02.01 | O2 → T02/AC02 → B1a; FT-BATCH | Ровно один reply tap авторизует signed user; forwarded URL не авторизует | B/B; E0/E2; safe product native/holder proof ещё не квалифицирован |
| [R1-02.03](../../../planning/ftl1-manual-acceptance-r1/ROADMAP.md#L43) | R1-02.02 | O2 → T02/AC02 → B1a; FT-BATCH | User scope не открывает admin API; expired/revoked session даёт отказ | P/B; E0/E2; safe product native/holder proof ещё не квалифицирован |
| [R1-02.04](../../../planning/ftl1-manual-acceptance-r1/ROADMAP.md#L44) | R1-02.03 | O2 → T02/AC02 → B1a; FT-BATCH | Новый signed user создаётся без /start, unsigned user ID отвергается | P/B; E0/E2; safe product native/holder proof ещё не квалифицирован |
| [R1-02.05](../../../planning/ftl1-manual-acceptance-r1/ROADMAP.md#L45) | R1-02.04 | O2 → T02/AC02 → B1a; FT-BATCH | Replay/cross-origin отказ; недоступный безопасный mode даёт BLOCKED, не PASS | IP/B; E0/E2; safe product native/holder proof ещё не квалифицирован |
| [R1-03.01](../../../planning/ftl1-manual-acceptance-r1/ROADMAP.md#L57) | R1-01.05 | O3/O41 → T03/AC03 → B1b; FT-BATCH | Ограниченные legacy роли не получают ADMIN вне утверждённого roster | P/P; E1/E3; полный реальный A/B revoke/client сценарий не принят |
| [R1-03.02](../../../planning/ftl1-manual-acceptance-r1/ROADMAP.md#L58) | R1-03.01 | O3/O41 → T03/AC03 → B1b; FT-BATCH | Второй запуск не меняет protected owner; изменение env не переносит его | P/P; E1/E3; полный реальный A/B revoke/client сценарий не принят |
| [R1-03.03](../../../planning/ftl1-manual-acceptance-r1/ROADMAP.md#L59) | R1-03.02 | O3/O41 → T03/AC03 → B1b; FT-BATCH | DB outage и старый парольный route не дают admin actions | P/P; E1/E3; полный реальный A/B revoke/client сценарий не принят |
| [R1-03.04](../../../planning/ftl1-manual-acceptance-r1/ROADMAP.md#L60) | R1-03.03 | O3/O41 → T03/AC03 → B1b; FT-BATCH | Stale expected revision отвергается; отозванный admin теряет доступ сразу | P/P; E1/E3; полный реальный A/B revoke/client сценарий не принят |
| [R1-03.05](../../../planning/ftl1-manual-acceptance-r1/ROADMAP.md#L61) | R1-03.04 | O3/O41 → T03/AC03 → B1b; FT-BATCH | SQL/UI/API и две гоняющиеся операции не снимают Global_admin | P/P; E1/E3; полный реальный A/B revoke/client сценарий не принят |
| [R1-04.01](../../../planning/ftl1-manual-acceptance-r1/ROADMAP.md#L73) | R1-03.05 | O3/O41 → T04/AC04 → B2; FT-BATCH | Pilot membership не создаёт admin role; повтор import не воскрешает удалённого | P/P; E1/E3; реальный C/D exclusion/isolation/outage не принят |
| [R1-04.02](../../../planning/ftl1-manual-acceptance-r1/ROADMAP.md#L74) | R1-04.01 | O3/O41 → T04/AC04 → B2; FT-BATCH | Invalid/duplicate numeric ID не создаёт вторую membership; audit actor сохранён | P/P; E1/E3; реальный C/D exclusion/isolation/outage не принят |
| [R1-04.03](../../../planning/ftl1-manual-acceptance-r1/ROADMAP.md#L75) | R1-04.02 | O3/O41 → T04/AC04 → B2; FT-BATCH | Удалённый из DB tester не возвращается из прежней env allowlist | P/P; E1/E3; реальный C/D exclusion/isolation/outage не принят |
| [R1-04.04](../../../planning/ftl1-manual-acceptance-r1/ROADMAP.md#L76) | R1-04.03 | O3/O41 → T04/AC04 → B2; FT-BATCH | Поиск показывает подтверждаемый numeric ID; ошибка не рисует успешное добавление | P/P; E1/E3; реальный C/D exclusion/isolation/outage не принят |
| [R1-04.05](../../../planning/ftl1-manual-acceptance-r1/ROADMAP.md#L77) | R1-04.04 | O3/O41 → T04/AC04 → B2; FT-BATCH | Старый callback и HTTP session denied, wallet/jobs/media hashes сохранены | P/P; E1/E3; реальный C/D exclusion/isolation/outage не принят |
| [R1-05.01](../../../planning/ftl1-manual-acceptance-r1/ROADMAP.md#L89) | R1-02.05, R1-03.05 | O1/O2 → T05/AC05 → B3a; FT-BATCH | Ровно пять top-level пунктов, библиотека только внутри студии | P/B; E0/E2/E3; native actors/styles/Back и зависимый launch gate открыты |
| [R1-05.02](../../../planning/ftl1-manual-acceptance-r1/ROADMAP.md#L90) | R1-05.01 | O1/O2 → T05/AC05 → B3a; FT-BATCH | Согласованный hash/identity анимации сохранён; новый случайный GIF не принят | P/B; E0/E2/E3; native actors/styles/Back и зависимый launch gate открыты |
| [R1-05.03](../../../planning/ftl1-manual-acceptance-r1/ROADMAP.md#L91) | R1-05.02 | O1/O2 → T05/AC05 → B3a; FT-BATCH | Supported style сериализуется; unsupported client видит понятный text fallback | P/B; E0/E2/E3; native actors/styles/Back и зависимый launch gate открыты |
| [R1-05.04](../../../planning/ftl1-manual-acceptance-r1/ROADMAP.md#L92) | R1-05.03 | O1/O2 → T05/AC05 → B3a; FT-BATCH | C видит одну reply кнопку, A/B две; revoke удаляет admin entry | P/B; E0/E2/E3; native actors/styles/Back и зависимый launch gate открыты |
| [R1-05.05](../../../planning/ftl1-manual-acceptance-r1/ROADMAP.md#L93) | R1-05.04 | O1/O2 → T05/AC05 → B3a; FT-BATCH | Back возвращает category/page, stale message не выполняет действие с прежними правами | P/B; E0/E2/E3; native actors/styles/Back и зависимый launch gate открыты |
| [R1-07.01](../../../planning/ftl1-manual-acceptance-r1/ROADMAP.md#L121) | R1-02.05, R1-03.05 | O40/O5/O2 → T07/AC07 → B3b; FT-BATCH | Palette/type/spacing/components едины; числа макета помечены демонстрационными | P/B; E0/E2/E3; authenticated/native full client/actor UI не принято |
| [R1-07.02](../../../planning/ftl1-manual-acceptance-r1/ROADMAP.md#L122) | R1-07.01 | O40/O5/O2 → T07/AC07 → B3b; FT-BATCH | User entry не предоставляет admin scope, оба клиента используют общую DB identity | P/B; E0/E2/E3; authenticated/native full client/actor UI не принято |
| [R1-07.03](../../../planning/ftl1-manual-acceptance-r1/ROADMAP.md#L123) | R1-07.02 | O40/O5/O2 → T07/AC07 → B3b; FT-BATCH | FLOW BRIDGE и пять разделов, нет @ITHRONIC и reference fake metrics | P/B; E0/E2/E3; authenticated/native full client/actor UI не принято |
| [R1-07.04](../../../planning/ftl1-manual-acceptance-r1/ROADMAP.md#L124) | R1-07.03 | O40/O5/O2 → T07/AC07 → B3b; FT-BATCH | Пять главных пунктов, четыре студии и вложенная библиотека reachable | P/B; E0/E2/E3; authenticated/native full client/actor UI не принято |
| [R1-07.05](../../../planning/ftl1-manual-acceptance-r1/ROADMAP.md#L125) | R1-07.04 | O40/O5/O2 → T07/AC07 → B3b; FT-BATCH | На 320/360/390/430/Desktop нет horizontal scroll; focus/Back/safe-area работают | P/B; E0/E2/E3; authenticated/native full client/actor UI не принято |

## 4. Что фактически подтверждает evidence и чего не подтверждает

| Ref | Существующий артефакт на BASE | Доказанная область / предел |
|---|---|---|
| E0 | [Первый implementation REPORT](../REPORT.md), [register](../EXECUTION_REGISTER.json) | Изолированный код/fixtures и exact task evidence; не реальные actors, не full native acceptance |
| E1 | [CORRECTION_R1_REPORT](../corrections/CORRECTION_R1_REPORT.md), [API139 v1](../corrections/API139_V1.md) | Принятая correction scope, R1-03/04 strict по5/5, API06/API139/CAS/receipt/current authority; не повышать native по этим тестам |
| E2 | [WAVE02 REPORT §§7–10](../wave02/REPORT.md), [native trial eafb0a6](../wave02/evidence/native-trial-eafb0a6.json) | Existing A/Desktop после named consent: research user/admin/reopen в один tap, правильные signed sessions/cleanup. Runtime eafb0a6/TREE61e2288; не first-use/mobile/multi-user/LX07 PASS |
| E3 | [WAVE03 REPORT §§5–8](../wave03/REPORT.md) | Дополнительные ADMIN/pilot disposable HTTP/PG и UI/browser engineering, presentation не auth implementation; abstract model не реальная криптография/нативная аттестация |
| E4 | [correction-r1 REPORT](../wave03/correction-r1/REPORT.md), [EC closure JSON](../wave03/correction-r1/ec-closure-matrix.json) | Предложения по EC01/02/04/05/07 — documentary5/7; EC03/06 открыты, protocol не принят; ни один EC не closed/accepted |

Указатели каждой task.evidence в register не являются автоматическим доказательством
всех parent acceptance steps. Точная lineage/классификация содержится в самих
артефактах; старые CI PASS не переносятся на новый SHA. Здесь проверены **источники
и согласованность**, а не повторена их runtime валидность. Полный текст private
evidence отсутствует в облачном scope и не запрашивался; не восполнять неизвестное
предположениями о Windows/VDS/аккаунтах.

Снимок без переоценки: **code22/25; strict10/25; native0/12;
ECdocumentary5/7; ECclosed0/7**. У всех25 сохраняются task IDs/criteria/deps;
10 strict PASS не означают принятый весь первый batch. E4 позволяет подсчитать
предложенные поправки, но не закрыть ошибки аудита или продуктовую авторизацию.

## 5. Проверка 27 зависимостей: ничего не перенесено/не удалено

Из register и ROADMAP совпадают все27 incoming edges:

- 20 последовательных рёбер: у каждого из пяти parents `.02←.01`, `.03←.02`,
  `.04←.03`, `.05←.04`;
- 5 межродительских: `R1-04.01←R1-03.05`,
  `R1-05.01←R1-02.05,R1-03.05`, `R1-07.01←R1-02.05,R1-03.05`;
- 2 внешних: `R1-02.01←R1-01.05`, `R1-03.01←R1-01.05`.

R1-01.05 — документальный предшественник, не26-й child в denominator. Отдельная
подготовка authority/UI не отменяет deps при приёмке. Нового dependency register
этот документ не создаёт; chief сохраняет единственный authoritative register.

## 6. Последующие Roadmap задачи: отложенная очередь R1, не STANDARD

| Граница | Исходное owner основание / точные parent refs | Вывод для текущих25 |
|---|---|---|
| R1-06: полная библиотека | OWNER_REQUIREMENTS §1.3; [TASKLIST R1-06](../../../planning/ftl1-manual-acceptance-r1/TASKLIST.md#L165), AC06 | Полные исторические цены/пагинация/owned media/repeat — отдельный parent, не автоматически завершены кнопкой «Библиотека». Сохранность/изоляция имеющихся данных обязательна уже в текущем scope |
| R1-08–R1-11 | OWNER §§4.2/4.3а/4.3б; [TASKLIST R1-08–11](../../../planning/ftl1-manual-acceptance-r1/TASKLIST.md#L209), AC08–11 | Статистика/сегментатор/опросы/рассылки — позже в этом FUNCTIONAL_TEST Roadmap; shell не их реализация. Сейчас запрет fake metrics/неразрешённых sends сохраняется |
| R1-12–R1-17 | OWNER §§1.2/4.4.1/4.4.2/5; [TASKLIST R1-12–17](../../../planning/ftl1-manual-acceptance-r1/TASKLIST.md#L297), AC12–17 | Конструктор/агрегаторы/routing/pricing/полный studio parity не входят целиком в первый batch. Нельзя ломать текущий каталог/финансы или объявлять заглушку рабочим CRUD |
| R1-18–R1-24 | OWNER §§4.4.2/4.5/4.6/5; [TASKLIST R1-18–24](../../../planning/ftl1-manual-acceptance-r1/TASKLIST.md#L438), AC18–24 | Реферальные/шлюзы/manual credit/legal editor/reports/notifications/full user parity сохраняются в полном R1. Нынешние consent/admission/ledger/secret guards не становятся необязательными |
| R1-25 | OWNER §6; [TASKLIST R1-25](../../../planning/ftl1-manual-acceptance-r1/TASKLIST.md#L596), AC25 | Полный deployment/backup/upgrade/rollback parent отдельный; выполненная инфраструктура сохраняется как evidence, не повторяется без причины и не даёт auth PASS |
| R1-26 | OWNER §8; [TASKLIST R1-26](../../../planning/ftl1-manual-acceptance-r1/TASKLIST.md#L620), AC26 | Общая ручная приёмка/два независимых аудита/same candidate/checks/отдельный merge — поздний выход полного R1, не автоматический итог первого batch |

Это20 остальных parents, плюс R1-01 documentation и пять выбранных parents =26.
Поздняя очередь **не исключена из owner requirements** и не перенумерована.
Для R1-07 действует точная оговорка [TASKLIST R1-07](../../../planning/ftl1-manual-acceptance-r1/TASKLIST.md#L188):
активный раздел связан с API **либо честно недоступен**; shell не завершает08–24.
Но уже включённые admin/pilot controls первого batch должны быть рабочими и
server-authorized. Произвольные декоративные active карточки не допустимы.

## 7. Что обязательно, а что не является установленным исходным способом

- **Обязательные результаты:** O2 safe user/admin identity/session, current
  authority, запрет чужого URL/данных, повтор/revoke/expiry; O3 protected owner/
  отдельный pilot/неизменность истории; O1/O40/O5 exact меню/оболочки/состояния;
  first-batch native и отрицательные критерии, когда заявляется их приёмка.
- **Способ не предписан исходным owner §2:** конкретные device-key алгоритмы,
  новый enrollment endpoint/storage, OIDC/passkey, ручной code ceremony или
  sendData. Такие design proposals нельзя объявить ни уже реализованным исходным
  требованием, ни оправданием пропустить его обязательный security результат.
  Позднее owner-разрешение на design первичного подтверждения не приняло протокол.
- **Критическое ownership/copyURL условие остаётся:** оно прямо есть в O2/AC02 и
  не сводится к запрету повторного использования после consumption. Без доказанного
  безопасного режима нельзя дать PASS, но для аналитического scope не требуется
  заново проектировать/реализовывать весь недопрошедший protocol correction.
- **Исходные A/B/C/D/E/client cases:** O8 и AC02–07/first-batch exit задают actors
  и target проверку; наличие только A research не уменьшает эти критерии.
  Отсутствие actors/клиента фиксируется как unknown/blocker, не замена synthetic PASS.
- **Не обязательный объём текущей аналитики:** новый auth protocol, полный
  enrollment/recovery framework, повтор infrastructure/native studies, все later
  R1 функции, full CI повтор, STANDARD/HIGH_PRODUCTION hardening. Ни один из этих
  пунктов не разрешён/не запускается этой трассировкой; существующие guarantees
  и обязательные checks будущей реализации сохраняются.

## 8. Неизвестное и конкретный handoff chief

1. Не доказано выполнение полного product-safe launch, native12 и multi-actor
   cases. Эта таблица их не отменяет и не выбирает новый механизм входа.
2. EC03/EC06 review conclusions отсутствуют в текущем partial correction result;
   запрещено трактовать documentary5/7 как protocol acceptance или переносить
   неисполненное заключение в «later» ради PASS. Повтор обходного задания не делался.
3. Родительский full scope остаётся шире кратких child criteria; для нового
   functional release chief должен назвать принимаемый batch/точный SHA, отличить
   промежуточный engineering result от полного R1 и сохранить residual gates.
4. Если владелец хочет иной functional release boundary/UX-исключение, оформить
   отдельное явное решение и его trace к исходным требованиям. Этот S1-файл
   не меняет frozen text, acceptance, tasklist, denominator или зависимости.
5. Следующий разрешённый шаг chief — свести эту source trace с другими scope
   результатами в один reviewable realignment. Это не указание запускать
   implementation, enrolling, bot/VDS mutations, новый аудит или full CI сейчас.

## 9. Проверка документа

Classification: **SOURCE_CONSISTENCY_ONLY**. Сверить exact BASE/TREE, 25 уникальных
строк/task IDs,27 dependency edges с frozen ROADMAP и current register, C/S counts,
11 protected source files/источники frozen и allowlist единственного документа;
Markdown relative links и `git diff --cached --check`. Никаких новых runtime/PG/
native/model tests/исследований, нового протокола или внешнего сервиса.

Фактические source checks: PASS — 25 child rows, exact criteria/refs/statuses и
27 deps (20+5+2); code22/strict10 и EC5 proposed/0 accepted; 11 frozen source blobs
неизменны. `python3 .github/check_docs.py`: 127 Markdown files PASS;
`git diff --cached --check`: PASS. Только один разрешённый документ; общие файлы,
register, runtime и прежние correction proposals не изменялись. Full CI не запускался.
