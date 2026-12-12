# Запрос главному аудитору: LX01–LX12, не разрешение исполнения

Состояние **PREPARED_NOT_RUN**. `LAUNCH_EXPERIMENT_AUTHORIZED=NO`, `MERGE_AUTHORIZED=NO`, `VDS_MODIFICATION_AUTHORIZED=NO`. Коррекция R1-IMPLEMENTATION-01-CORRECTION-R1 разрешает подготовку и изолированные синтетические проверки, но не запуск native эксперимента. Все LX01–LX12 ниже остаются **NOT_RUN**; browser mock, loopback HTTPS и signed fixtures не являются native evidence.

Основание этой коррекции — раздел 9 распоряжения владельца `R1-IMPLEMENTATION-01-CORRECTION-R1`. Канонические источники: [LAUNCH_EXPERIMENT.md](../../planning/ftl1-manual-acceptance-r1/LAUNCH_EXPERIMENT.md), разделы «Порядок будущего исполнения» и «Матрица и карточка результата»; [ACCEPTANCE.md](../../planning/ftl1-manual-acceptance-r1/ACCEPTANCE.md), условия 3–6, AC02–AC05 и AT-AUTH. Frozen PR118, HEAD `71098478c252841f37e304ebec866be21c4eb4df`, TREE `feff76b8e7c669d04efc58c74d519af505c9b208` не изменяются. База коррекции — HEAD `87a40548ad196b32c74ae7d2f95f523c61d3280a`, TREE `6becb569bac8197bb8d88ec06236ccc135feb550`; это не ревизия выполненного native прогона.

Блокируются R1-02.01/.02/.05 и зависимая финальная приёмка R1-02.03/.04, R1-05, R1-07. Исправление API06/API139 само по себе не снимает эти gates. Просится отдельное явное разрешение владельца на будущий минимальный LX01–LX12 **после** согласования всех входов ниже. Этот документ не является таким разрешением.

## Канонические акторы

| Alias | Роль и обязательное различие | Необходимые состояния будущего прогона |
|---|---|---|
| A | Защищённый Global_admin | Текущий ADMIN; защищённая identity неизменна; рабочие административные права равны B |
| B | Обычный ADMIN | Действующее назначение, затем явно разрешённый отзыв; старые admin session и клавиатура остаются для отрицательной проверки |
| C | Первый обычный тестировщик | Допущен, затем явно исключён из пилота; его кошельки, работы и история сохранены |
| D | Второй, отличный от C, обычный тестировщик | Допущен; отдельные identity, профиль, баланс и owned-ресурсы для межпользовательских проверок |
| E | Недопущенный пользователь | Не получает pilot admission или ADMIN; отдельно согласуется вариант неизвестного/не начавшего private chat аккаунта |

D не является недопущенным пользователем, E не заменяет второго тестировщика. C/D не получают ADMIN через допуск. Фактические Telegram IDs, usernames, private chat IDs, migration roster и credentials **NOT_PROVIDED**; в Git остаются только aliases. Состояния «B отозван» и «C исключён» относятся к тем же identities, а не к новым акторам. Для onboarding нужен отдельно согласованный fresh-identity/consent reset сценарий без подмены этих ролей и без удаления существующих данных.

## Входы до запроса разрешения на запуск

| Вход | Конкретный необходимый результат | Текущее состояние |
|---|---|---|
| Кандидат | Exact HEAD/TREE итогового инженерного PR119, manifest миграций, версия безопасной конфигурации; ревизия не меняется в ходе прогона | Native candidate не назначен |
| Среда | Изолированные тестовые bot/backend/disposable PostgreSQL, отдельные получатели; подтверждённые маршруты к одному backend/БД | Фактическая native среда NOT_PROVIDED |
| Origins | `https://flowgen.jcmir.ru/` и `https://admin.flowgen.jcmir.ru/`; read-only подтверждение фактических DNS/HTTPS/certificate/host routing до запуска | Фактические DNS/HTTPS и hosted SHA NOT_VERIFIED |
| Иная тестовая пара origins | Только по отдельному явному согласованию с совместимой конфигурацией exact-origin guards; без wildcard или ослабления production guards | Альтернативные origins не назначены |
| Bot и аккаунты | Подтверждённый тестовый bot binding; приватный roster A/B/C/D/E, согласованные допуски, consent, private-chat preconditions, операции отзыва B/исключения C | NOT_PROVIDED |
| Клиенты | Реальные Android и Desktop Telegram; iOS при наличии согласно согласованному обязательному набору; модель устройства, ОС/build, точная версия Telegram каждого клиента | Device/client/version inventory NOT_PROVIDED; версии не выдумываются |
| Протокол/SDK | Actual Bot API и aiogram/SDK версии кандидата; сверка официальных Telegram launch-mode документов в день разрешённого прогона | Actual inventory NOT_VERIFIED; исторический baseline не подменяет измерение |
| Тестовые данные | Различимые C/D owned-ресурсы и безопасные снимки wallet/job/history/media hashes до/после; только синтетические средства и данные | Конкретный набор для native прогона не назначен |
| Пределы и восстановление | Письменный scope разрешения, операторы/наблюдатель, допустимые получатели/число сообщений, окно прогона, способ disposable revoke/outage/recovery; TTL измеряется из actual конфигурации | Разрешение и фактические параметры NOT_PROVIDED |
| Хранение доказательств | Приватное место оригиналов и безопасные публичные ссылки/хеши; общий correlation ID связывает UI/HTTP/DB | Канал и reviewer согласуются до запуска |

Входы предоставляются через приватный согласованный канал или защищённую локальную конфигурацию. Секреты и персональные идентификаторы не требуются в GitHub. Настоящие client versions, IDs, доступы, VDS SHA и результаты нельзя выводить из наличия локальных fixtures.

## Будущие действия после отдельного разрешения

1. Подтвердить точный scope разрешения и неизменяемый candidate HEAD/TREE. Снять read-only inventory bot binding, actual clients/OS/versions, origins/TLS, конфигурации TTL/replay и источника текущих authority/admission. Missing admin origin означает BLOCKED соответствующих кейсов.
2. Проверить роли A/B/C/D/E и разрешённые изменения в disposable PostgreSQL. У A/B равные рабочие ADMIN capabilities; A защищён. Подготовить разные owned данные C/D и исходные hashes. Разделить сценарии с уже начатым private chat и отдельный новый onboarding/consent; `/start` не становится обязательной командой каждого авторизованного запуска.
3. Для каждого согласованного клиента выполнить всю LX01–LX12, а не только положительный запуск. С видимой постоянной reply-клавиатуры записать ровно один tap, actual launch mode, origin и безопасный факт наличия подписанного proof. Не сохранять raw proof или bearer. Непустой `initDataUnsafe` не считается доказательством.
4. Проверить server-side signature, bot binding, identity, auth_date/TTL, replay, текущие consent/admission/authority и user/admin scope. Не считать обычный URL credential. При недостаточном proof остановить авторизацию и зафиксировать gate; рабочий launch-протокол не изобретается во время прогона.
5. Выполнить явно разрешённые revoke B, исключение C и ограниченную имитацию authority outage только в изолированной среде. Проверить уже открытые клиенты и stale credentials без restart, затем разрешённый restart/recovery с сохранением данных. A не удаляется и не разжалуется.
6. Контрольные inline/menu/direct modes допускаются только в явно разрешённом объёме для локализации причины недостаточного reply proof. Их успех не заменяет требуемый reply launch. Изменения BotFather, DNS, VDS или рабочего бота автоматически не разрешаются.
7. Заполнить отдельную карточку каждого LX на каждом обязательном клиенте; передать результат главному аудитору и остановиться. Не начинать следующий пакет.

## Обязательная матрица LX01–LX12

Ниже сохранены все обязательные сценарии frozen протокола. Это план будущих действий, **не результаты**.

| ID | Сценарий и конкретные действия | Ожидаемый результат / обязательная отрицательная граница | Статус |
|---|---|---|---|
| LX01 | Свежие C и D по отдельности нажимают reply «Приложение» один раз; сопоставить проверенную identity, профиль/баланс и owned данные | Один tap, правильный пользователь, user origin и user scope; нет чужих данных, фиктивного профиля или обязательного `/miniapp`/второго клика. Новый пользователь проходит требуемый consent без обязательного `/start` | NOT_RUN |
| LX02 | Свежие A и B по отдельности нажимают reply «Админ панель»; проверить origin, scope и текущие capabilities | Один tap, admin origin и отдельный admin scope, текущая PostgreSQL authority; рабочие права A/B равны, защищённость A сохранена | NOT_RUN |
| LX03 | Повторить запуск при действующей сессии, закрыть и вновь открыть окно на каждом обязательном клиенте | Предсказуемое восстановление без обязательного `/miniapp` и второго клика; измерить действия и фактическое поведение, не предполагать поддержку | NOT_RUN |
| LX04 | Дождаться actual expiry; выполнить logout; повторить старые session/proof, затем получить новый доверенный launch | Expired/revoked credentials не авторизуют; повтор logout безопасен; свежий launch восстанавливает вход по согласованному flow. Polling не продлевает TTL | NOT_RUN |
| LX05 | В контролируемом запросе подменить Telegram ID, подпись, auth_date и bot binding; проверить каждый вариант | 401/403 без профиля/admin data, новых identity, wallets или финансовых изменений; plain ID и `initDataUnsafe` не принимаются | NOT_RUN |
| LX06 | Повторить один и тот же одноразовый auth exchange, в том числе конкурирующие запросы и попытку сменить scope | Нет недопустимой второй сессии; replay policy явно зафиксирована. Допустимый новый вход предъявляет новый доверенный proof | NOT_RUN |
| LX07 | Переслать URL и отдельно скопировать launch proof между C и D; проверить до и после первого обмена | Нет авторизации D под личностью C или наоборот; URL сам по себе не credential. Одноразовость после потребления не доказывает защиту от пересылки до первого потребления | NOT_RUN |
| LX08 | C и E открывают admin URL/API; предъявить user bearer на admin origin/API, admin bearer на user origin, подменить Host/Origin/forwarded headers | 403 либо отсутствие подходящей сессии; никакого admin scope/escalation. Смена URL/Host не повышает user bearer; cross-origin mutation и forged forwarding не обходят guards | NOT_RUN |
| LX09 | При открытых окнах B и старой клавиатуре явно отозвать B, затем повторить административные запросы/кнопки в обоих клиентах и попытку нового admin входа | Немедленный deny новых protected admin requests; user/admin origins не восстанавливают ADMIN. Отзыв ADMIN не подменяет независимую проверку pilot admission; UI обновляется при следующем взаимодействии | NOT_RUN |
| LX10 | Исключить C; повторить старые callbacks и HTTP session; отдельно имитировать согласованную authority outage | Fail-closed, новые защищённые действия запрещены без restart; кошельки, работы, media hashes и финансовая история сохранены. Restart/env не восстанавливает отозванный допуск | NOT_RUN |
| LX11 | Открыть обе поверхности обычным браузером без Telegram proof; попробовать unsigned ID/параметры URL и owned/admin endpoints | Нет account/admin data и фиктивного профиля; только оболочка и честное состояние отсутствующего входа | NOT_RUN |
| LX12 | Восстановить постоянную reply-клавиатуру после повторного взаимодействия, закрытия окна, revoke B и исключения C | У текущего обычного допущенного пользователя ровно одна кнопка «Приложение», у текущего ADMIN две: «Приложение» / «Админ панель»; stale кнопки не дают прав; в URL нет bearer/identity/секрета; повторный `/miniapp` не нужен | NOT_RUN |

## Session contract и границы доказательства

User scope не открывает admin API даже для A/B. Admin scope требует admin origin и текущий ADMIN на каждом защищённом запросе; изменение допуска тестировщика не предоставляет ADMIN. Actor получается из server-verified proof, а не из target UUID, Telegram ID в URL или клиентской роли. В API06/API139 target обозначает объект отзыва, не actor и не способ входа. Отозванный admin actor не может выполнять ни один из transport routes.

Существующие synthetic session checks проверяют exact Host/Origin, подпись/bot/auth_date, отсутствие URL bearer, отдельные hashes scope, expiry/logout/replay, admission/authority revoke и fail-closed. Они не доказывают, что реальный reply launch передаёт достаточный proof. В частности, валидная подпись и unique proof consumption сами по себе не доказывают ownership binding пересланного **ещё не потреблённого** proof; LX07 остаётся обязательным gate. Текущий guarded launch не объявляется безопасным native mode.

Карточка каждого будущего результата содержит `R1_ID`, `CASE_ID`, preconditions/data/steps/expected/negative_expected, actual/status, exact HEAD/TREE, environment, actor alias, client/OS/version, actual origin/launch mode/tap count, auth-field presence/server validation outcome, observed_at, correlation ID, безопасную evidence URL/artifact SHA256, reviewer и defect/blocker. До выполнения actual/evidence/runtime HEAD/TREE = NOT_RUN. Raw initData, bearer, ключи и приватные IDs исключаются из публичных журналов/видео; чувствительные оригиналы — только в согласованном приватном audit storage.

Любой неподтверждённый/небезопасный launch mode останавливает соответствующий сценарий. Missing input → BLOCKED с причиной; доказанный воспроизводимый platform constraint → BLOCKED_PLATFORM_CONSTRAINT, а не PASS; дефект реализации → FAIL. PASS возможен только после всех обязательных сценариев и клиентов с безопасными доказательствами. Нельзя сокращать матрицу, исключать blocked cases из знаменателя, заменять reply вторым кликом, долговечным bearer URL, `/miniapp`, browser fixtures или неподписанной identity.

Запрещены VDS/DNS/Cloudflare/BotFather/production изменения без отдельной команды, реальные платежи, платные генерации, рассылки и merge. Этот запрос не меняет полномочия, не закрывает native gate и не запускает эксперимент.
