# Работа над Flow-Bridge-Gen в Codex

## Текущее разрешение — Antigravity Swarm (РОЙ V2.0) и R1-13

[Распоряжение R1-13](docs/implementation/r1-13/OWNER_ORDER.md) (`ANTIGRAVITY_ACTIVATION_AND_R1_13`), [эксплуатационное закрытие R1-13](docs/implementation/r1-13/DEPLOY_CLOSURE_ORDER.md) (`R1-13-DEPLOY-CLOSURE-01`, одобрено владельцем `2026-12-05T12:44:52Z`), [дельта контракта R1-13](docs/implementation/r1-13/CONTRACT_DELTA.md) и [Antigravity Swarm V2.0](docs/engineering/ANTIGRAVITY_SWARM_CONTRACT.md) закрепляют реализацию `R1-13.01`–`R1-13.05` (`FUNCTIONAL_TEST`) и развёртывание `a31b406eb5fd699f6782b4947bf55d6c718a7f91` / `077_r113_provider_catalog.sql` на Test VDS с сохранением `0fb59346cb2e` как `previous_rollback`. Первый аудит R1-12 `PASS_FOR_R1_12_IMPLEMENTED_SCOPE` и первый аудит R1-13 `PASS_FOR_R1_13_IMPLEMENTED_SCOPE` зафиксированы в реестре; формальные зависимости `R1-07.05`/`R1-12.05` и прежние blockers учитываются отдельно; `achieved_level=null` до двух независимых аудитов и разрешённого merge. РОЙ V2.0: 1 координатор + максимум 5 одноуровневых исполнителей `s1`–`s5`; `workspace: "inherit"` строго read-only; пишущие воркеры работают только в чистых изолированных копиях без утечки untracked-файлов (`workspace: "share"` запрещён при наличии приватных untracked-файлов, `s1`/`s4` `share`-копии запаркованы до очистки); запрет рекурсивных субагентов/помощников/`swarm add` исполнителями и авто-`monitor`/`verifier`; `Turbo` без расширения scope/изоляции; `DeepSeek IDLE`. Не читать/не трогать owner untracked `scripts/test-vds/native-copied-proof-check.ps1`. `main`/frozen PR118/merge/`R1-14`/`STANDARD`/`HIGH_PRODUCTION`/реальные платежи/платные генерации/массовые отправки запрещены. Операции Test VDS подчиняются [TEST_VDS_RELEASE_ROTATION](docs/engineering/TEST_VDS_RELEASE_ROTATION.md) (ограниченная standing rotation policy `APPROVED`, порог `>= 4 GiB` + бюджет backup/сборки не обходить, data/volumes/backups/current/mandatory rollback не удалять). Итог через Draft PR119 и stop до аудитора.


## Предыдущее разрешение — R1-12

[Распоряжение R1-12](docs/implementation/r1-12/OWNER_ORDER.md) и отдельное «разрешаю» владельца разрешают пять частей API-агрегаторов FUNCTIONAL_TEST от be9af23/5919e15. Три декларативных шаблона, server secret references, общий HTTPS/DNS/SSRF/redirect guard, versioned draft/validate/preview/offline fixture, existing provider registry publish/disable/enable/rollback/history и bounded catalogue/balance/result. Без универсального языка, live secrets/test calls, paid jobs/финансов/массовых отправок. R1-11 first-auditor PASS_FOR_R1_11_IMPLEMENTED_SCOPE сохранён; frozen R1-01.05/R1-03.05 и прежние blockers отдельно. Только необходимые существующие S1–S5, без новых AI/субагентов/DeepSeek. Не читать owner untracked native-copied-proof-check.ps1. Main/frozen118/merge/R1-13/STD/HIGH запрещены. Перед build минимум4GiB и достаточность backup; не обходить guard/не удалять data/volumes/backups/current/необходимые rollback. Только образ56562263a2ab получил новое отдельное разрешение удаления. Итог через PR119 и stop до аудитора.


## Предыдущее разрешение — R1-11

[Распоряжение R1-11](docs/implementation/r1-11/OWNER_ORDER.md) и отдельное «разрешаю» владельца разрешают пять частей broadcast-прототипа FUNCTIONAL_TEST от5af49ec/46de739. Versioned message editor, safe Telegram formatting, owned media/library refs и media groups, inline buttons, snapshot preview/explicit confirmation, staged album/companion без повторения принятого album, opaque clicks/counters/history/stop/retry. Переиспользовать R1-09/R1-10/R1-21, без второй очереди/сегментатора/CMS. Только изолированная доставка, без реальных сообщений/денег/paidgen. R1-10 first-auditor PASS_FOR_R1_10_IMPLEMENTED_SCOPE сохранён; R1-07.05/R1-09.05 и прежние функциональные blockers не закрывать автоматически. Только необходимые существующие S1–S5, без новых AI/субагентов/DeepSeek. Не читать owner untracked native-copied-proof-check.ps1. Main/frozen118/merge/R1-12/STD/HIGH запрещены. Перед build минимум4GiB и достаточность backup; не обходить guard/не удалять data/volumes/backups/current/необходимые rollback. Исторические разрешения очистки не постоянные. Итог через PR119 и stop до аудитора.


## Предыдущее разрешение — R1-10

[Распоряжение R1-10](docs/implementation/r1-10/OWNER_ORDER.md) и отдельное «Разрешаю начинай» разрешают пять частей Telegram-опросов FUNCTIONAL_TEST от 2c04838/9611139. Конструктор nonanonymous poll, immutable options, preview и изолированная доставка через существующие R1-09 сегментатор и очередь, verified Telegram answers/current projection, история/графики и ALL/ANY по реальным ответам. Реальная тестовая отправка только после отдельного allowlist; сейчас его нет. R1-21 PASS первого аудитора сохранён, полная R1-09 и зависимости R1-07.05/R1-09.05 не закрыты автоматически. Только необходимые существующие S1–S5; без новых AI/субагентов/DeepSeek. Не читать owner untracked native-copied-proof-check.ps1. Main/frozen118/merge/R1-11/STD/HIGH/реальные деньги/paidgen/массовые отправки запрещены. Перед build минимум 4 GiB и достаточность backup; не удалять data/volumes/backups/необходимые rollback. Предыдущее разрешение на два образа не является разрешением новых удалений. Итог через PR119, затем stop до аудитора.


## Предыдущее разрешение — R1-21

[Распоряжение R1-21](docs/implementation/r1-21/OWNER_ORDER.md) и отдельное «Даю разрешение» владельца разрешают пять legal/consent критериев FUNCTIONAL_TEST от82e0cbb/4d972bc. PostgreSQL published authority из неизменённых package MD, safe draft/preview/diff, явный publish/rollback новой версией, exact hash consent обоих клиентов, история/export/upgrade и узкая интеграция R1-09. Не публиковать изменённые реальные юридические тексты; тесты на synthetic docs. R1-09 независимый scope получил PASS первого аудитора; poll sources остаются R1-10, полного принятия R1-09 не объявлять. Только необходимые существующие S1–S5, без новыхAI/субагентов/DeepSeek. Не читать owner untracked native-copied-proof-check.ps1. Main/frozen118/merge/R1-10/STD/HIGH/реальные деньги/paidgen/broadcast запрещены. Перед build минимум4GiB и достаточность backup, не удалять data/volumes/backups/необходимые rollback. Итог через PR119, затем stop до аудитора.


## Предыдущее разрешение — R1-09

[Распоряжение R1-09](docs/implementation/r1-09/OWNER_ORDER.md) разрешает независимые пять частей коммуникаций FUNCTIONAL_TEST от83a1696/bf9223f. Сохранять R1-06/R1-08 PASS первого аудитора и достигнутый уровень null. R1-03.05/R1-04.05/R1-21.05 не закрыты автоматически; existing consent version не объявлять published legal hash. Сегменты ALL/ANY, уникальный preview/snapshot, существующая durable очередь, fencing/RetryAfter/stop/unknown, честные счётчики и минимальный ADMIN UI. Только синтетическая/изолированная доставка, никакой реальной аудитории, полного R1-10/11/21, массовой рассылки, денег/paidgen. Root интегратор; только нужные существующие S1–S5, без новыхAI/субагентов/DeepSeek. Не читать/редактировать owner untracked native-copied-proof-check.ps1. Main/frozen118/merge/R1-10/STD/HIGH запрещены. Перед build минимум4GiB с backup, не удалять продуктовые volumes/data/backups/необходимые rollback. Итог через PR119, затем stop.


## Предыдущее разрешение — R1-08

[Распоряжение R1-08](docs/implementation/r1-08/OWNER_ORDER.md) разрешает пять дочерних задач статистики FUNCTIONAL_TEST от bcfe0c0/d6cda1b. R1-06 первый аудит PASS_FOR_R1_06_FUNCTIONAL_TEST_SCOPE сохранён; второй аудит/merge отдельно. R1-03.05/R1-07.05 и LX07/EC03/EC06/независимая обычная пара не закрываются новым кодом. Только реальные доступные агрегаты PostgreSQL, meaningful bot/app activity без polling, read-only finance real/manual/test/referral по отдельным валютам и административный dashboard. Нет fake истории/демонстрационных показателей как реальных. Использовать постоянный контракт уровней. Только необходимые существующие S1–S5, без новыхAI/субагентов/DeepSeek. Main/frozen118/merge/R1-09/STD/HIGH/реальные платежи/paidgen/broadcast запрещены. Перед build минимум4GiB и достаточность backup; не отключать guard/не удалять data/volumes/backups/необходимые rollback. После отчёта через PR119 stop до аудитора.


## Обязательный контракт уровней V1.0 — действует для всех новых заданий

Исполнять [FUNCTIONAL_LEVEL_BEHAVIOR_CONTRACT](docs/engineering/FUNCTIONAL_LEVEL_BEHAVIOR_CONTRACT.md): сначала рабочий продукт FUNCTIONAL_TEST, затем только по разрешению STANDARD, затем HIGH_PRODUCTION. Использовать существующие реализации и минимально достаточные функциональные проверки, не создавать будущие frameworks/чрезмерные матрицы/повторные волны. Критические гарантии доступа/финансов/целостности/секретов и принятые критерии сохранять; два независимых аудита и разрешённый merge нужны для achieved_level. Эти правила включать в каждое новое задание существующим S1–S5. Субагенты/новые AI-сессии запрещены; DeepSeek IDLE. Перед разрешёнными build/deploy проверить свободное место для backup и сборки. Действующая организация роя закреплена в [ANTIGRAVITY_SWARM_CONTRACT](docs/engineering/ANTIGRAVITY_SWARM_CONTRACT.md) (РОЙ V2.0: 1 координатор + максимум 5 одноуровневых `s1`–`s5`, переиспользование `s1`/`s2`, без рекурсивных субагентов/helpers/`swarm add` исполнителями и авто-`monitor`/`verifier`, `Turbo` без расширения scope/изоляции, `DeepSeek IDLE`); правила диска и ротации релизов Test VDS — в [TEST_VDS_RELEASE_ROTATION](docs/engineering/TEST_VDS_RELEASE_ROTATION.md).

Предыдущее разрешение: [R1-06-FUNCTIONAL-IMPLEMENTATION](docs/implementation/r1-06/OWNER_ORDER.md), все пять R1-06.01–.05. Общая библиотека image/video/audio/music из существующих records/media store,≤5 newest-first с ID tie-breaker,32 графемы prompt, точная historical price/funding/unknown, owned карточка/скачивание/новый draft повтора без запуска/оплаты. R1-16/17 parity целиком не переносить. Предыдущий checkpoint6755d91 сохраняется; LX07/EC03/06/независимая обычная пара остаются открытыми и не блокируют разрешённую независимую R1-06. Main/frozen118/merge/следующая задача/STD/HIGH/реальные платежи/платные генерации запрещены. Публикация через существующийPR119 и stop до аудитора.


## R1-FUNCTIONAL-FINAL-QUALIFICATION-02 — текущий минимальный остаток

- [Распоряжение](docs/implementation/r1-implementation-01/sources/OWNER_FUNCTIONAL_FINAL_QUALIFICATION_02.md): предыдущий implemented scope принят. Только штатный logout/relogin USER/ADMIN на доступных A/X/Desktop и индивидуальная квалификация существующих25 задач/12LX. Не извлекать/передавать дополнительные proofs/tokens/credentials. Android/iOS NOT_RUN; дополнительные аккаунты/устройства не запрашивать.
- Existing isolated/HTTP/PG evidence оценивать по каждому критерию с обоснованием достаточности для FUNCTIONAL_TEST; предложения не являются окончательным PASS/изменением методики. LX07 и применимые EC03/06 остаются открытыми без достаточных доказательств, без framework/review/reroute. Исторические snapshots и зависимости сохранять.
- Только нужные существующие S1–S5, без новых чатов/субагентов/DeepSeek. Не расширять scope/уровень, не повторять принятые испытания без причины; chief сериализует runtime. Публикация через существующийPR119; main/frozen118/merge/следующийпакет запрещены. После единого компактного отчёта остановиться до решения аудитора.

## R1-FUNCTIONAL-FINAL-QUALIFICATION-01 — действующее распоряжение

- [Последующее уточнение владельца](docs/implementation/r1-implementation-01/sources/OWNER_DESKTOP_ONLY_QUALIFICATION.md): текущий прогон ограничен имеющимся ПК/Desktop. Android существует, но владелец отказал в доступе и велел тестировать текущее устройство. Не запрашивать доступ снова и не ставить его условием Desktop-работ. Android NOT_RUN_BY_OWNER_DECISION, не PASS/не вывод идентичности по URL; исходный frozen client clause сохранён для аудита явной дельты.

- [Финальная FUNCTIONAL_TEST квалификация](docs/implementation/r1-implementation-01/sources/OWNER_FUNCTIONAL_FINAL_QUALIFICATION_01.md): Desktop inline implemented scope принят; только исключительно оставленные custom-device положения EC получают SUPERSEDED_BY_OPTION_B, не целые EC PASS. Исправить stale connected при подтверждённом сервером denial USER/ADMIN без нового session-monitoring/enrollment framework.
- Переиспользовать действительные A/X evidence, не выдумывать независимых акторов; Android обязателен, iOS при доступности. Недостаточные LX, особенно LX07, остаются OPEN/BLOCKED с конкретным функциональным ограничением; blocked review не перенаправлять. Только необходимые существующие S1–S5, без новых чатов/субагентов/DeepSeek. Chief owns register/workflows/VDS/native/publication.
- Поставка final-qualification/REPORT.md, FINAL_ACCEPTANCE_MATRIX.json, LX_EVIDENCE_MATRIX.json, REMAINING_BLOCKERS.md, актуальный register.25 IDs/27dependencies и achieved_level=null сохраняются. Main/frozen118/merge/следующийпакет/STD/HIGH/платные/финансовые/массовые операции запрещены; expiryWAVE02 не продлевать. При изменении source актуальный обязательный CI новогоHEAD; принятые infrastructure/наблюдения не повторять. После единого отчёта READY_FOR_R1_IMPLEMENTATION_01_FINAL_AUDIT либо PARTIAL_WITH_EXPLICIT_FUNCTIONAL_BLOCKERS остановиться до решения аудитора.

## R1-WAVE04-INLINE-LAUNCH-CLOSURE — действующее решение владельца

- [OPTION_B_APPROVED](docs/implementation/r1-implementation-01/sources/OWNER_INLINE_LAUNCH_CLOSURE.md): отказаться от всей пользовательской reply-клавиатуры; удалить остатки у существующих пользователей. Главное inline меню: Открыть студию, Личный кабинет, Рефералы, Поддержка, Информация, Приложение; для текущего ADMIN добавить Админ панель. Обычный6/admin7, последние2 — launch entrypoints. Это явная дельта к прежнему frozen reply-контракту, frozen не переписывать.
- Реализовать штатный Telegram inline web_app launch на существующих USER/ADMIN origins/session APIs. Сохранить подпись, текущие права/admission/consent,scope/origin,replay/expiry/logout/revoke, MP4/Back/legacycard ownership. Не создавать enrollment/device framework; не повторять блокированное архитектурное review. EC exclusively abandoned option можно предложить SUPERSEDED с обоснованием, не PASS; применимые гарантии/LX сохраняются.
- Только существующие S1–S5, без новыхAI/субагентов/DeepSeek. Chief владеет register/workflows/deploy/native evidence. Разрешены необходимые test-VDS qualification/deploy; expiryWAVE02 не продлевать. Main/frozen/merge/следующийпакет/реальныефинансы/платные/массовыеоперации запрещены.
- Сохранить25 IDs/27dependencies и achieved_level=null до двух независимых аудитов иmain merge. Итог READY_FOR_INLINE_LAUNCH_CLOSURE_AUDIT только с фактическими доказательствами, затем stop до аудиторского решения.

## R1-FUNCTIONAL-CLOSURE-WAVE04 — действующая разработка

- [Распоряжение](docs/implementation/r1-implementation-01/sources/OWNER_FUNCTIONAL_CLOSURE_WAVE04.md): предыдущий scope audit PASS; возобновить только конкретные roster UI, Telegram animation и Mini App UX исправления FUNCTIONAL_TEST. Предыдущий аналитический stop снят этим решением.
- S2 готовит штатные Telegram launch варианты/минимальное продуктовое решение, не новый enrollment и не повтор блокированного EC03/EC06 review. Блокер одного потока не останавливает остальные. S1 owns roster backend/admin UI; chief сериализует subtitle и register. Не более пяти существующих потоков; old1 read-only, подагенты/новые AI sessions/DeepSeek запрещены.
- Разрешена необходимая квалификация изменений на выделенном test VDS по постоянным полномочиям. Непринятый auth protocol не развёртывать; frozen/main/merge/следующий пакет/платные/финансовые/массовые операции запрещены. Исследовательский expiry не продлевать, принятые инфраструктурные работы не повторять.
- Сохранить25 IDs/27dependencies и achieved_level=null до двух независимых аудитов и main merge. Native/strict не повышать без evidence. Публикация через существующий PR119; итог READY_FOR_WAVE04_FUNCTIONAL_AUDIT либо PARTIAL_WITH_LAUNCH_BLOCKER, затем stop до решения аудитора.

## R1-FUNCTIONAL-SCOPE-REALIGNMENT-01 — действующее аналитическое задание

- [Распоряжение Главного аудитора](docs/implementation/r1-implementation-01/sources/OWNER_FUNCTIONAL_SCOPE_REALIGNMENT_01.md): сверить все25 дочерних задач и27 зависимостей с исходными frozen требованиями; определить минимальный FUNCTIONAL_TEST scope и остаточный план без снижения обязательных критериев.
- Работают пять существующих потоков; old1 только для чтения, новые чаты/субагенты/DeepSeek запрещены. Не повторять блокированное архитектурное рассмотрение EC03/EC06. Текущая работа — scope analysis, не реализация enrollment.
- Только действующий инженерный контур: frozen/main/runtime не менять, merge/следующий пакет запрещены. Исследовательский expiry не продлевать. Историческая приёмка81/81 сохраняется.
- FUNCTIONAL_TEST и STANDARD достигнуты только после двух независимых аудитов и merge в main. Инженерное выполнение учитывать отдельно; текущая цель FUNCTIONAL_TEST. После единого отчёта READY_FOR_FUNCTIONAL_SCOPE_REALIGNMENT_AUDIT остановиться до решения аудитора.

## WAVE03 CONTRACT CORRECTION R1 — действующее распоряжение

- [Коррекция EC-01–EC-07](docs/implementation/r1-implementation-01/sources/OWNER_WAVE03_CONTRACT_CORRECTION_R1.md): WAVE03 инженерная подготовка принята, решение по протоколу `CONTRACT_REVIEW_CORRECTION_REQUIRED`. Его реализация, deploy и изменение действующей авторизации до повторного аудита не разрешены.
- Подготовить одно согласованное минимально сложное предложение для `READY_FOR_ENROLLMENT_CONTRACT_REAUDIT`: сравнение onboarding, точные trust/client/storage/lifecycle/cutover границы и матрица семи замечаний. Подключение/замена одного устройства не должны непредусмотренно отключать остальные.
- Работают те же пять облачных потоков с отдельными ветками; субагенты и новые чаты запрещены. Локальный Главный инженер интегрирует и публикует результат через существующий PR119; ограничения shared-branch push в заданиях потоков относятся только к этим потокам, не отменяют owner-разрешение chief на fast-forward инженерной ветки PR119. Main/merge запрещены.
- Runtime eafb0a6, действующие панели, protected Global_admin, данные/финансовые инварианты сохраняются. Завершённые исследования не повторять; исследовательский expiry WAVE02 не продлевать автоматически. Code22/25, strict10/25, native0/12 и frozen PR118 не повышать/не переписывать.
- Владелец заменил S2: `FLOW-BRIDGE-GEN_Stream 2 old1` доступен только для чтения; активный слот — новый `FLOW-BRIDGE-GEN_Stream 2`. Старое архитектурное задание дважды отклонено платформенным cybersecurity-флагом. Не повторять/не переносить его для обхода ограничения. Новый S2 выполнил только проверку контекста и публичного source inventory; это не заключение EC03/EC06. Текущий частичный результат и блокировка — [correction-r1/REPORT](docs/implementation/r1-implementation-01/wave03/correction-r1/REPORT.md).

## WAVE03 — решение владельца 03.12.2026

- [Распоряжение WAVE03](docs/implementation/r1-implementation-01/sources/OWNER_SWARM_WAVE03_ORDER.md) принимает WAVE02 только как промежуточный инженерный результат и разрешает проектирование однократного подтверждения нового устройства/восстановления. Повседневный вход в обе панели после подключения остаётся одним reply tap, без обязательного подтверждения каждого входа.
- Подготовить конкретный enrollment/recovery/auth/UX-контракт для независимого аудита **до реализации нового протокола**. Действующие frozen документы не переписывать: дельту оформить отдельным предложением. Цель волны `READY_FOR_ENROLLMENT_CONTRACT_AUDIT`, не готовность всего R1 к финальной приёмке.
- Продолжать независимые ADMIN/pilot/UI исправления и проверки в пяти существующих потоках с изолированными ветками и границами файлов. Главный инженер интегрирует результат в PR119. Субагенты и новые чаты запрещены; инфраструктурную квалификацию без технической необходимости не повторять.
- Сохранить runtime eafb0a6, protected Global_admin, данные/финансовые инварианты и раздельный учёт исследовательской и штатной функциональности. Bootstrap не повторять. Code22/25, strict10/25, native0/12 не повышаются этим решением; main/merge/следующий пакет/платные/финансовые/массовые операции запрещены.

## РОЙ — действующее распоряжение владельца 03.12.2026

- [SWARM ENGINEERING SYSTEM V1.0](docs/implementation/r1-implementation-01/sources/OWNER_SWARM_ORDER.md) заменяет прежнюю организацию single executor: один локальный Главный инженер и ровно пять существующих облачных чатов `FLOW-BRIDGE-GEN_Stream 1`–`FLOW-BRIDGE-GEN_Stream 5`. Новые чаты и субагенты запрещены. Не использовать потоки других проектов.
- Главный инженер декомпозирует задачи, назначает непересекающиеся области, проверяет фактическую отправку/ответы/прогресс и интегрирует один результат. Каждый поток получает точный BASE, OBJECTIVE, SCOPE, FILES, CONTRACTS, DELIVERABLES, ACCEPTANCE, TESTS, RESTRICTIONS, SUBAGENTS=FORBIDDEN и REPORT; не делегирует и не запускает дополнительные AI-сессии.
- Текущий пакет — `R1-IMPLEMENTATION-01-NATIVE-CLOSURE`, существующий Draft PR119, remote `dev/r1-implementation-01`. Упоминания PR115 и одного исполнителя ниже относятся к прежним checkpoint. Замороженный PR118 не переписывать.
- Локальный chief сериализует изменения общего VDS/бота/БД и общих файлов. Приватные ключи, identities, proofs и конфигурацию не передавать в облачные чаты. При ограничении одного потока продолжать независимую работу; не имитировать исполнителей.
- Каждый SWARM STATUS содержит фактический прогресс задачи/S1–S5, число активных облачных агентов из пяти, субагентов 0, завершённое, ограничения, следующие действия и ссылки. Code22/25, strict isolated10/25 и native0/12 — отдельные показатели; они не повышаются организационным восстановлением.
- Автономность test VDS и native scope сохраняется. Main/merge, изменение продуктовых контрактов, следующий пакет, STANDARD/HIGH_PRODUCTION, реальные финансовые операции, платные генерации и массовые рассылки по-прежнему запрещены. Самопроверка не заменяет независимую приёмку.

## Native closure — распоряжение владельца 02.12.2026

- Для `R1-IMPLEMENTATION-01-NATIVE-CLOSURE` разрешены необходимые native-исследования, разработка, исправления и практическая квалификация в текущем пакете на существующем test VDS/test bot; это последующее явное разрешение снимает прежний запрет исполнения native-исследования в данном scope.
- Историческая организация 02.12: S1–S5 выполнялись одним исполнителем. С 03.12 применяется РОЙ выше; запрет субагентов и раздельный учёт инженерного прогресса/приёмки сохраняются.
- Первоначальный реальный актор — уже подтверждённый Global_admin A. Дополнительные аккаунты запрашивать только при фактической необходимости, после восстановления admin entry готовить B/C/D через панель. Не создавать фиктивные identities и не выдавать браузерные fixtures за native действия.
- Сохранить one-click постоянный reply launch без /miniapp/второго клика, подпись Telegram, current server authority и запрет bearer/identity в URL. Платформенную несовместимость доказывать официальными источниками и реальным воспроизведением; продуктовые требования/frozen contracts самостоятельно не менять.
- Целевой READY_FOR_R1_IMPLEMENTATION_01_FINAL_AUDIT допустим только после выполненных обязательных условий и полного учёта LX01–LX12/всех25 задач. Main/merge/финансовые/платные/массовые операции/другие среды/следующий пакет/STANDARD/HIGH_PRODUCTION не разрешены этим scope.

## Постоянное распоряжение владельца — 02.12.2026

- `AUTONOMOUS_ENGINEERING=YES`, `TEST_VDS_FULL_ADMINISTRATION=YES`, `ROUTINE_OWNER_CONFIRMATION=NOT_REQUIRED`. [Полный текст распоряжения](docs/implementation/r1-implementation-01/sources/OWNER_AUTONOMOUS_ENGINEERING_ORDER.md) действует для текущей инженерной работы в пределах согласованного Roadmap; замороженные контракты и исторические решения не переписываются.
- Самостоятельно выполнять SSH, администрирование выделенного тестового VDS, установку пакетов, конфигурацию, deploy/redeploy, миграции, Docker/PostgreSQL, перезапуски, backup/restore, функциональные/интеграционные и браузерные проверки, исправления и применимые CI. Публиковать инженерные результаты через существующий Draft PR #119. Координатор сериализует изменения общего VDS.
- Не запрашивать повторные разрешения на эти действия и промежуточные этапы. При нескольких допустимых вариантах выбирать рекомендованный по утверждённым контрактам; ошибки анализировать, исправлять и повторно проверять самостоятельно. При отсутствии внешних данных продолжать независимую работу; действительно необходимые вопросы объединять в один компактный запрос.
- Использовать штатные разрешения Codex и подходящие ограниченные command prefixes; ограничения приложения не обходить. Sandbox escalation не заменяет и не отменяет предоставленное владельцем разрешение на scope.
- Отдельное разрешение требуется для изменения продуктовых требований, merge в main, реальных финансовых операций, платных генераций, массовых рассылок, выхода за пределы тестового VDS и ещё не согласованных внешних экспериментов. Прежние полномочия сохраняются; native LX01–LX12 не разрешены этим распоряжением автоматически.
- Не выдумывать Telegram ID, секреты и отсутствующие внешние данные. Автономность не отменяет независимую приёмку и достоверные доказательства. Продолжать зависимые этапы после получения необходимых исходных данных; отсутствие дополнительных ADMIN/пилотов не блокирует согласованный bootstrap одного Global_admin.

- Перед работой прочитай [правила команды](CONTRIBUTING.md), общую [дорожную карту](docs/ROADMAP.md) и критерии приёмки задачи. Установи, кто ведёт задачу, и проверь текущий клон и ветку.

## Действующий порядок — решение владельца 26.11.2026

- Активный уровень — `FUNCTIONAL_TEST`: быстро завершить запускаемый демонстрационный прототип. `STANDARD` — небольшая эксплуатация и типовые/поверхностные проблемы; `HIGH_PRODUCTION` — глубокая обоснованная проработка. Критические гарантии финансов, авторизации, изоляции пользователей и сохранности данных, а также действующие обязательные checks сохраняются. Не расширяй audit frameworks вместо завершения продукта.
- Во всех заданиях и отчётах используй `[Burn2288 #8 | MASTER #25 | AD-02] — Название задачи — FUNCTIONAL_TEST`; для BATCH перечисли все задачи в этом формате. Исторический владелец списка и номера сохраняются независимо от текущего исполнителя.
- Общий облачный инспектор координирует крупные пакеты ×6 фактического объёма и доступный параллелизм: общий исходный SHA, отдельные worktrees/checkout, назначенные владельцы общих файлов и зарезервированные номера миграций, один объединённый результат и проверенный запуск. Продолжай реализацию без ожидания второго разработчика; самопроверка исполнителя не является независимым аудитом.
- Начинай с актуального remote HEAD согласованного кандидата. Текущий объединённый Draft — PR #115; PR #109 — предыдущий глобальный кандидат, не изменять его без разрешения владельца. Сохраняй промежуточные PR и доказательства для финальной перекрёстной приёмки.
- `completed_level` остаётся `null` до двух независимых глобальных аудитов одного итогового SHA/TREE, обязательных checks и отдельно разрешённого владельцем общего merge в `main`. Это решение утверждает порядок работы, не приёмку продукта и не merge. Подробности — в [регламенте уровней](docs/planning/COMPLETION_LEVELS.md).

## Историческая процедура двух разработчиков

Ниже сохранена процедура локальных клонов. Она применяется к доступным машинам и не требует ожидания второго разработчика, индивидуального ревью или синхронизации отсутствующей машины для продолжения облачной работы; текущая приёмка определяется разделом выше.

- Сверяй личный план в `dev/burn2288` или `dev/vankhu21`. Черновая работа остаётся в ветке её автора. Для ревью используй ветку задачи и PR с проверками актуального SHA.
- После работы над задачей обнови весь локальный проект на машине автора по процедуре из `CONTRIBUTING.md`. Для принятой задачи проверь слияние, ревью второго разработчика и CI, затем подтяни общую `main` и сравни SHA. Если PR открыт, обнови локальную копию до последней принятой `main` и отметь, что задача ждёт приёмки.
- Перед переключением веток проверь рабочее дерево и сохрани незавершённые изменения в их ветке. При конфликте или расхождении истории зафиксируй препятствие и сохрани обе версии.
- Обнови личный план ссылками на PR и проверки. В итогах укажи SHA PR, SHA локальной `main` и статус синхронизации. Каждый Codex работает с клоном и GitHub-учётной записью своего разработчика.

- Для каждой отдельной задачи допускается самопроверка; обязательный глобальный аудит и решение о merge относятся к итоговому пакету. Действующие обязательные проверки GitHub не обходятся.

## История: кандидат назначения одного исполнителя (2026-11-21)

Кандидатный статус ниже относится к документу от 21.11.2026; действующий порядок утверждён владельцем 26.11.2026 выше и не ожидает повторного утверждения.

- Current executor/integrator: Burn2288 for all 81 historical TASK_ID; original historical owner metadata is immutable. vankhu21 is temporarily unavailable. Read the separate [takeover candidate](docs/planning/OWNER_TAKEOVER_FTL1_001.md) and [assignment overlay](docs/planning/owner-takeover-ftl1-001.json).
- Continue implementation and independent task preparation without waiting for vankhu21. Do not rewrite, delete, or reassign historical commits, list positions, source branches, or author fields.
- This is a documentation candidate. Do not bypass current two-auditor process, mandatory GitHub checks, branch protection, or owner merge permission. Do not claim self-review is independent review.
