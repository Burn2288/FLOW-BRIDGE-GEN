# WAVE04 — функциональные исправления первого пакета

[Burn2288 #8 | MASTER #25 | AD-02] — FUNCTIONAL_TEST.

**PARTIAL_WITH_LAUNCH_BLOCKER.** Независимые roster/Telegram/Mini App изменения реализованы; обычный product-safe reply launch не реализован. Продуктовый вариант S2 подготовлен, но не принят владельцем. EC03/EC06 OPEN. После итоговой передачи остановиться до решения Главного аудитора.

BASE_HEAD `e8251403cce7d377638a00a2b7d739ae0cda052b`, BASE_TREE `04472b41f9cb26eeb30ba3f0639dd13b98863576`. Перед работой проверены исходные CI:102/102 checks и90/90 workflow runs SUCCESS; последний shared-postgres job задержался на apt, затем прошёл. Успешные workflows не перезапускались вручную.

Первый runtime-кандидат source HEAD `a42846abf770ad8ebc035fe34ebd193c47f9c3a4`, TREE `326d5f1c756e247df2b65eb342a44d558f325189`. RESULT_HEAD/TREE итоговой публикации, новый exact-head CI и фактический runtime outcome фиксируются единым receipt в [PR119](https://github.com/Burn2288/FLOW-BRIDGE-GEN/pull/119). Код runtime и поздняя документальная интеграция учитываются отдельно.

## Реализовано

- **S1 roster:** два additive read-only endpoints `/api/v1/admin/roster/lookup` и `/api/v1/admin/roster/member`, username из текущих сохранённых DB наблюдений, найденный ID и отдельный явный выбор до обычного review/confirm, известный профиль, дата/actor назначения, пагинируемая история со source namespace/id. Старые numeric API04/API07 закрытые DTO, CRUD/CAS/API139 и current authority сохранены. Нет новых identities/миграций/фиктивной истории. Профиль ограничен последними5000 удерживаемыми inbox updates; очистка/отсутствие наблюдений дают unknown. Это не постоянный профильный каталог и не live Telegram lookup.
- **S3 Telegram:** R1 home отправляет исходный согласованный MP4 с frozen SHA256 `a46188231431e988b3b568c3798f9e2c8b66060a1c849c98b4e323f1233c0162`; дочерние экраны текстовые, Back возвращает home animation. Style rejection повторяет ту же анимацию с unstyled markup; unknown network outcome не повторяется. Полноценные студии не реализуются этим изменением.
- **S4 Mini App:** unavailable notice остаётся видимым при выборе любой studio-category, вместо ложного empty; genuine rows по-прежнему фильтруются. Проверена обязательная навигационная достижимость четырёх категорий/библиотеки/Back и реальные states. Chief после S1 исправил точный subtitle на «Управление и аналитика». Будущие статистика/генерации/рассылки не включены.
- **S2:** [продуктовое решение](S2_LAUNCH_PRODUCT_DECISION.md), а не реализованный launch. Минимальный предложенный exception: две штатные inline web_app кнопки USER/ADMIN вместо reply, с отдельным учётом first-use consent. Нельзя молча менять frozen entry surface/дерево меню; требуется явное решение владельца. Сохранение точного reply требования оставляет BLOCKED_PLATFORM_CONSTRAINT текущей недоказанной комбинации. Все auth/current role/admission/origin/revoke гарантии сохраняются. EC03/EC06 review не повторялся.

## Источники РОЯ

| Stream | Source HEAD / TREE | Реальный результат |
|---|---|---|
| S1 | cd403ec25724133d3d8369080a9ed9a345e3d96b / a4e298496b01dc58058fadf053ea79a86be757cb | [Roster report](S1_ROSTER_REPORT.md), implementation source complete |
| S2 | ae92bf43d3ac79815f8799980549bbe7d7522f46 / 2b2895eedd84b85ae49cbfb03031fa2af6710634 | Decision document complete; ordinary launch implementation0%, blocked |
| S3 | 16eb1e05cb3830aa65e6bb81316d22ce6e676c31 / 140558a09a9b34ea41474093838d7d21bfc1378c | [Telegram report](S3_TELEGRAM_REPORT.md), implementation source complete |
| S4 | 1a7602f1e8db5fd6ce283979a667ddc913fe98d9 / ef15b4f9729bcf6b97d9e8c7262293acd00eaba8 | [Mini App report](S4_MINIAPP_REPORT.md), implementation source complete |
| S5 | 58c8364f2208f224e511c31b727390add1ee607c / 8e6882acd9919d44fa9741954c038542cb5c8561 | [Qualification plan/source cross-check](S5_QUALIFICATION_PLAN.md); actual integrated/runtime evidence below and in receipt |

Только пять существующих потоков; old1 read-only, дополнительных чатов/субагентов0, DeepSeek IDLE. Chief исправил первоначально ошибочные S5 role labels и отметил корректное происхождение OpenAPI scope clarification: ответ дал chief в рамках owner-разрешения, не новое отдельное решение человека. Все окончательные source документы рассмотрены и интегрированы.

## Проверки и пределы доказательств

S1 source36 HTTP/disposable-PG/contract tests PASS,21 synthetic browser assertions PASS,153 existing shell assertions PASS. S3 source51 focused PASS без skips. S4 source516 новых synthetic assertions PASS,153 shell и92 WAVE02 checks PASS; дефект предварительно воспроизведён на BASE. Группы пересекаются и не суммируются.

Chief на интегрированных исходниках повторил минимальные связанные проверки:4 home tests PASS,21 roster browser assertions PASS,516 current-shell assertions PASS,4 OpenAPI tests PASS, точный owner subtitle PASS. Source проверки и runtime/CI считаются раздельно. Два новых Python и два JS suites включены в обязательный R1 workflow; auth/model доказательствами UI-тесты не являются. Native0/12 и strict10/25 не повышаются.

## Runtime qualification — результат в receipt

До квалификации read-only attestation подтвердил eafb0a6 / TREE61e228844622dd5a187281b998bb3a7fbcc620f6 на трёх сервисах. Архив содержит только tracked source; .env копируется на VDS byte-identical без вывода секретов/продления expiry. Миграций/bootstrap нет. Перед cutover private backup и fencing writers;85 таблиц сохранены.

Первая активация не прошла аттестацию и автоматически откатилась к eafb0a6. Изолированная проверка без сети выявила PermissionError импорта UID10001: tarfile data-filter при umask077 создал source directories0700. Исправление возвращает только публичным tracked directories0755; cached COPY потребовал no-cache rebuild. Private config/данные не меняются. Повторный deploy допускается только после unprivileged import PASS; окончательное наблюдение и runtime HEAD записываются ниже/в receipt. Ни неудачная попытка, ни synthetic tests не выдаются за deployment/native PASS.

## Учёт и остаток

Все25 IDs/27dependencies и критерии сохраняются. Target FUNCTIONAL_TEST, achieved_level=null до двух независимых аудитов и разрешённого main merge. Code22/25; strict10/25; native0/12; ECdocumentary5/7; ECclosed0/7; historical81/81 неизменны. Frozen/main/финансовые/платные/массовые операции/следующий пакет не затронуты. Expiry2026-12-04T12:34:57Z не продлён.

Остаток: явное продуктовое решение по ordinary launch и допустимая квалификация принятого варианта, открытые EC03/EC06, реальные ordinary ADMIN/USER actor/client acceptance. S1/S3/S4 source readiness не закрывает full parent/native acceptance. Взвешенное функциональное выполнение независимых работ — до80% (S1=25%,S3=20%,S4=15%,integration=20%);20% launch остаются заблокированными. Документальное решение S2 готово отдельно и не превращается в100% реализации blocked scope.

## Фактическое развёртывание

Повторная активация завершилась успешно2026-12-03T17:53:09Z: runtime HEADa42846abf770ad8ebc035fe34ebd193c47f9c3a4, TREE326d5f1c756e247df2b65eb342a44d558f325189, image sha256:6b6c8713e5379c6a11ff428e1f642164555e064f38f601327814873bf49c5856. Все три сервиса Running/restarts0 и source hashes PASS;85 таблиц сохранены. .env byte-identical; нет миграции, bootstrap или expiry renewal. Минимальный live HTTPS GET smoke: USER/ADMIN200, owner subtitle и catalogue fix присутствуют, anonymous roster lookup401. Это реальная runtime/anonymous квалификация, не auth/native management acceptance. Private backup/logs не публикуются.

## Узкая native UX проверка

На A / Telegram Desktop7.4.7.0 / Windows10.0.19045.0 после deploy: команда /menu показала загруженный исходный6-секундный MP4/GIF и пять home inline пунктов; «Открыть студию» показало текстовый studio экран, «Назад» вернул загруженную home-анимацию. [Обезличенная запись](native-owner-ux.json) отделяет это наблюдение от ordinary launch/LX/mobile/multi-actor приёмки. Native0/12 остаётся; приватные screenshots не публикуются.

Owner-only native Admin smoke: существующий named ADMIN entry потребовал явный Telegram Launch consent; после него появилась административная сессия. Проверены owner subtitle, navigation admin/pilot, фактический профиль A из inbox, дата/actor назначения и disabled revoke protected A. Никаких grants/revokes/финансовых действий. Обычная reply кнопка после /menu открыла прежний diagnostic probe с MISSING_SIGNED_INIT_DATA/no session; он закрыт, результат не считается launch PASS. Inline/named consent нельзя выдавать за один reply tap. Accessibility click по истории ошибочно использовал document-relative offscreen bounds; визуальная прокрутка позволила открыть history section, это ограничение CUA, не новая native приёмка.

## CI обнаружил и устранил legacy transport regression

Первый RESULT3c58171 выявил один функциональный дефект: R1 animated home наследовал legacy main slot и удалял карточку модели при /menu→aggregators. Несколько full-suite wrappers упали на одном tests/test_aggregator_menu.py:66, при1008 других PASS. Assertion сохранности card/welcome не ослаблялся. S3 воспроизвёл exact failure и разделил ownership: отдельный r1 slot и обязательная новая панель при переходе из chooser, даже когда media path одинаков. Source fix HEAD55079b99448502efe88d78db527cd372c9aa8502 / TREE389d4ea57dea284ab501c8011c62b6c25463ab80;53 focused aggregator/home/navigation/UI PASS,0skips. Chief интегрировал и добавил исходный regression selector в явный R1 workflow. Первый CI не представлен как green; новый итоговый SHA требует своих checks. Последующие deployment/CI receipts учитывают эту дельту отдельно от прежнего a428 runtime/native smoke.

## Текущий runtime после regression fix

Фактический current runtime2026-12-03T18:16:16Z: HEAD595b19c2ffcb8441e1e1c4cd2f222089f13708f0 / TREEfd94a23cd1a9ea7ec8581b8fcdd6c5599e3bbbe3; image sha256:1298ec530004770993124311e8cc6e45ac510fe940a7b9b0e32e24cb1931b959. Три сервиса аттестованы source hashes/running/restarts0;85 таблиц сохранены, .env byte-identical, migrations/bootstrap/auth-protocol/expiry изменений нет. Source53 focused PASS и chief5 updated home tests PASS. Native наблюдения выше относятся именно к предыдущему a428 runtime и не переименованы в новые исполнения на595. Final HEAD после этого содержит только отчёт/реестр; exact CI отслеживается на нём отдельно. Первый failed3c58171 остаётся в истории; успешные workflow не перезапускались вручную.
