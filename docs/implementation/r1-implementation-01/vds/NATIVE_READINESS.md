> Актуализация Windows Local, 2026-12-02: SSH/infra/upgrade/ACL/owner-only bootstrap и запуск bot/worker/backend реально выполнены; d392 CI45/45 push runs и102/102 checks PASS. Ниже сохранён подготовительный runbook/исторический срез8c677; его NOT_RUN относится к моменту подготовки. Текущие факты — в [едином отчёте](VDS_QUALIFICATION_REPORT.md). Native LX01–LX12 и multi-user acceptance остаются NOT_RUN/BLOCKED.

# [Burn2288 #8 | MASTER #25 | AD-02] — S3: Telegram и native readiness — FUNCTIONAL_TEST

Статус: **PREPARATION_COMPLETE_WITH_EXPLICIT_BLOCKERS**, не native PASS. Основание — распоряжение `R1-IMPLEMENTATION-01-VDS-QUALIFICATION`, разделы 3, 4, 13 и 15. `NATIVE_EXPERIMENT_PREPARATION_AUTHORIZED=YES`; `NATIVE_LAUNCH_EXPERIMENT_AUTHORIZED=NO_PENDING_EXPLICIT_SCOPE`. Разрешение администрировать выделенный тестовый VDS не означает разрешение LX01–LX12. Merge, реальные платежи, платные генерации и массовые рассылки не разрешены.

Проверенная исходная ревизия: HEAD `c04968956aa3e42665e9ed957be6b53bc53b91ba`, TREE `71fefacd9bd0f4c47ef1194c0465c69239ee868a`. Это идентичность **репозитория**, не deployed/native identity. Если исправление меняет кандидат, будущий scope и evidence получают новый exact HEAD/TREE до начала исполнения. Frozen HEAD `71098478c252841f37e304ebec866be21c4eb4df`, TREE `feff76b8e7c669d04efc58c74d519af505c9b208` не менялись этим срезом.

Канонические источники: [принятый запрос native-проверки](../NATIVE_LAUNCH_REQUEST.md), frozen [LAUNCH_EXPERIMENT](../../../planning/ftl1-manual-acceptance-r1/LAUNCH_EXPERIMENT.md) и [ACCEPTANCE](../../../planning/ftl1-manual-acceptance-r1/ACCEPTANCE.md). Историческое `VDS_MODIFICATION_AUTHORIZED=NO` в предыдущем запросе относится к предыдущему этапу; новое распоряжение разрешает операции только в выделенной VDS-песочнице. Его запрет native без отдельного scope сохраняется.

## Что проверено без внешних операций

Вид доказательства этого раздела: **LOCAL_FIXTURE — read-only repository inspection**, не VDS_RUNTIME и не NATIVE_TELEGRAM. Не читались `.env`, production credentials, SSH-ключи, аккаунты Telegram или raw proofs. Не вызывались Telegram API, BotFather, реальные клиенты или VDS. DNS/TLS этой записью не проверялись; наблюдения S4 должны иметь отдельные VDS_REAL_HTTP evidence.

| Предмет | Факт кандидата в репозитории | Граница доказательства |
|---|---|---|
| Reply-клавиатура | `menu()` в [telegram.py](../../../../src/elevenbot/telegram.py) выдаёт одну строку: `Приложение`; для актуального ADMIN — `Приложение` / `Админ панель`. `resize_keyboard=True`, `one_time_keyboard=False`, `is_persistent=False` | Фактический вид, сохранение/восстановление клавиатуры и число taps в клиентах NOT_RUN; флаг не доказывает постоянную видимость |
| Проверка роли | `reply_menu()` запрашивает текущий `is_admin_telegram`; ошибка authority скрывает admin entry. Контекст обработчика относится к текущему Telegram actor, защищённые предметные операции проверяют БД | Настоящие роли/отзыв на VDS NOT_RUN; конфигурационные списки не назначают ADMIN |
| Реальный launch в текущем коде | Обе reply-кнопки — обычные `KeyboardButton`, без `web_app` и URL. Нажатие и `/miniapp` возвращают `Безопасный вход в приложение пока недоступен. Проверка запуска Telegram ещё не завершена.` | Это честный fail-closed gate, **не реализованный однокликовый вход**. Положительный native launch этой сборки не доказан; изменение BotFather само по себе не добавляет reply Web App launch |
| Bot menu | `register_command_menu()` отправляет `MenuButtonCommands`; `configure_telegram_menu()` выполняется при старте poller. В private mode есть `set_my_commands` с default/chat scopes | Фактическая настройка бота NOT_RUN. `ADMIN_TELEGRAM_IDS` влияет на видимость legacy command scopes, а не на PostgreSQL authority. Старые видимые команды не дают прав |
| Token/binding | `Config.env()` читает `TELEGRAM_BOT_TOKEN` и необязательный `TELEGRAM_BOT_USERNAME`; `TELEGRAM_API_BASE` допускает loopback stub только в явно разрешённом unpaid mock mode | Значения не читались. Принадлежность token тестовому боту, username, bot ID и отсутствие второго poller NOT_VERIFIED. DEV stub — не настоящий test bot и не native proof |
| Origins | [session_security.py](../../../../miniapp/backend/session_security.py): user `https://flowgen.jcmir.ru`, admin `https://admin.flowgen.jcmir.ru`; отдельные scope hashes и exact Host/Origin guards | Наличие DNS-записей сообщено владельцем; доступность HTTPS, сертификаты, reverse proxy и размещённый SHA этим срезом не подтверждены |
| URL-конфигурация | `MINIAPP_URL` валидируется как HTTPS, но параметр `miniapp_url` в текущем `menu()` не превращает reply-кнопку в launch. Отдельного `ADMIN_MINIAPP_URL` в текущем Config нет | Заполнение env или BotFather не объявляется исправлением отсутствующего reply launch. Origins backend не являются bearer/identity |
| Session bounds | [web.py](../../../../miniapp/backend/web.py): `INIT_MAX_AGE=300`, `SESSION_SECONDS=600` секунд | Это константы исходников. Actual deployed bounds/clock и поведение реального клиента нужно записать в будущем preflight |
| SDK | `pyproject.toml`, `uv.lock` и requirements pin: `aiogram==3.31.0` | Установленный пакет на VDS и actual Bot API/client support matrix NOT_VERIFIED; официальную документацию launch modes сверить в день разрешённого прогона |

### Сохранённые assets

Проверены bytes/SHA256 working tree и Git blobs кандидата и frozen HEAD. Все значения ниже совпали между тремя источниками; assets не изменялись.

| Путь | Bytes | SHA256 |
|---|---:|---|
| `src/elevenbot/welcome.png` | 1842496 | `62fead129fd260dc8e513b12aa47062d81744378b567fdd435819a2f0f7ffc89` |
| `src/elevenbot/darkflow-energy-strip-1200x80-2x.mp4` | 132567 | `a46188231431e988b3b568c3798f9e2c8b66060a1c849c98b4e323f1233c0162` |

`update_home()` использует существующий PNG; `show_providers()` — существующий MP4. В навигации есть ссылка на legacy `darkflow-energy-strip.gif`, но такого tracked файла в кандидате не установлено. Это не разрешение заменить анимацию. **Фактический используемый VDS asset, его mount/path/hash и изображение в настоящем Telegram — NOT_RUN/BLOCKED** до доступа к серверу и разрешённого клиентского наблюдения. Совпадение локальных файлов не устанавливает identity ранее показывавшегося в Telegram GIF.

## Блокеры и доступные действия Codex

| ID | Состояние | Что нужно для снятия |
|---|---|---|
| S3-SSH | BLOCKED для VDS inventory/binding/assets | Локальный Windows-координатор использует уже имеющийся ключ; приватный ключ не переносится в cloud. До изменения сервера S1 получает независимое подтверждение fingerprint через доверенную консоль хостинга |
| S3-DEPLOY | NOT_RUN для actual bot config/deployed assets | S1/S2/S4 публикуют redacted exact deployed HEAD/TREE, runtime manifest/health, DB authority/admission и HTTPS evidence. Предполагаемые пути/Compose project требуют подтверждения |
| S3-BOT | BLOCKED: test bot и владелец не назначены | Приватно подтвердить выделенный test bot и его владельца; токен устанавливает уполномоченный локальный координатор через защищённую конфигурацию, без вывода в журнал или передачи в cloud-чат |
| S3-CLIENT | BLOCKED: client/account inventory отсутствует | Подтверждённые Android и Desktop, iOS при наличии; точные версии, операторы и доступные устройства. Существование аккаунта/сессии не предполагается |
| S3-SCOPE | BLOCKED: native NO_PENDING_EXPLICIT_SCOPE | Одно явное разрешение с exact candidate, test bot, аккаунтами, версиями, получателями/действиями, изменениями прав и окном проверки |
| S3-LAUNCH | Кодовый gate, не доказанный platform constraint | Текущие reply-кнопки не запускают Web App. До положительной проверки согласовать исследуемый mode/изолированный harness и совместимую реализацию в отдельном scope; не изобретать auth из URL/unsigned ID и не менять продуктовое требование |

В этом cloud-срезе доступны чтение репозитория и локальный CLI Linux. Не установлен факт наличия подключённого авторизованного Telegram Desktop, Android/iOS устройства или доступа к Windows desktop. Нельзя считать обычный cloud browser реальным Telegram-клиентом, предполагать существующую account session или самостоятельно выполнять действия от её имени.

После отдельного scope cloud Codex может подготовить redacted evidence templates, проверить серверные результаты/статусы и сопоставить разрешённые локальные harness results. Он **не может сейчас самостоятельно** подтвердить версии реальных устройств, выполнить taps в Android/iOS, войти по QR/телефону/2FA, управлять владельческим BotFather, принять consent за участников, переслать proof между их аккаунтами или получить native evidence. Для этого нужен назначенный оператор реального клиента/локальный координатор. Если впоследствии предоставлен допустимый подключённый Desktop UI, его возможности и account access сначала проверяются; это не текущий установленный факт.

## Минимальные приватные входы для будущего scope

Не запрашиваются production tokens, телефонные номера, 2FA/пароли аккаунтов, SSH private key или необработанные Telegram proofs. В публичном Git остаются только aliases и redacted факты. Roster/оригиналы хранятся в согласованном приватном канале локального координатора; бот-token — только в защищённом хранилище/конфигурации тестовой среды.

| Вход | Минимум, который должен быть явно назначен |
|---|---|
| Exact candidate/environment | HEAD/TREE проверяемой сборки; идентичность только выделенного test VDS/project; manifest/config version; оба HTTPS origins и подтверждённый маршрут к одному backend/БД |
| Test bot | Какой выделенный бот используется и кто им владеет; приватное соответствие token ↔ bot identity; кто вправе менять его настройки. Не использовать production bot/token. Никто не запускает второй `getUpdates` consumer для проверки binding |
| A | Реальный канонический числовой Telegram ID защищённого Global_admin, подтверждённый владельцем, и оператор аккаунта; действующие consent/ADMIN и private chat. Не назначать A из username/env/старой роли и никогда не отзывать/переносить A |
| B | ID другого обычного ADMIN и оператор; отдельное разрешение на отзыв именно B и последующее восстановление только по согласованному порядку; сохранить открытые окна, старую admin session и старую клавиатуру для LX09 |
| C | ID первого обычного тестировщика и оператор; отдельное разрешение исключить именно C из pilot admission и восстановить по согласованному порядку; не выдавать ADMIN |
| D | ID второго, отличного от C, допущенного тестировщика и оператор; отдельные owned данные/профиль. D не является недопущенным актором |
| E | ID недопущенного аккаунта и оператор; ADMIN/pilot admission не выдаются. Указать, существовала ли identity/начатый private chat; неизвестный аккаунт и уже существующий запрещённый аккаунт не считать одним состоянием |
| Client inventory | Для каждого обязательного Android/Desktop и доступного iOS: alias устройства, ОС/build, точная версия Telegram, оператор, какие A/B/C/D/E на нём доступны. Реальные значения пока NOT_PROVIDED |
| Recipient/action bounds | Только private chats A/B/C/D/E; точный разрешённый набор menu/consent/launch/reopen/logout/deny действий, лимит тестовых сообщений и окно. Нет групп/topics/каналов, незаявленных получателей, массовой доставки, платежей и генераций |
| Контрольные изменения | Именные операции revoke B / исключить C, допустимый способ краткого authority outage, оператор, recovery/restart и условия возврата. Не менять A и не удалять кошельки/jobs/media/ledger ради reset |
| Данные/consent | Различимые безопасные C/D owned fixtures и снимки до/после; старые quotes не подтверждать. Отдельно определить fresh onboarding/consent, не удаляя существующую историю и не делая `/start` обязательным при каждом входе |
| Evidence | Приватное место оригиналов, reviewer, alias→identity mapping, correlation ID; безопасные публичные hashes/скриншоты без токенов/proofs/ID. Для LX07 обработка копируемого proof — только согласованным приватным локальным harness, не через GitHub/cloud-чат |

Это один пакет входов/scope, а не просьба повторно разрешать обычные уже разрешённые VDS-операции. Остальная независимая VDS-квалификация продолжается без ожидания native.

## LX01–LX12: конкретная подготовка, исполнения нет

Все сценарии сохранены; ни один не исключён из знаменателя. Подробные steps/negative_expected наследуются из [NATIVE_LAUNCH_REQUEST](../NATIVE_LAUNCH_REQUEST.md). Следующие входы необходимы **дополнительно к общему preflight**, а не заменяют его.

| Case | Конкретные входы/действия будущего разрешённого прогона | Статус |
|---|---|---|
| LX01 | C и D; fresh session и отдельный onboarding/consent; видимая reply «Приложение»; записать один tap, user origin, verified identity и раздельные owned данные | NOT_RUN |
| LX02 | A и B; reply «Админ панель»; один tap, admin origin/scope, текущие равные ADMIN capabilities и защищённость A | NOT_RUN |
| LX03 | Уже вошедшие A/B/C/D; закрыть/открыть окно и повторить запуск на каждом обязательном клиенте; посчитать taps без обязательных `/miniapp`, `/start` или второго клика | NOT_RUN |
| LX04 | Actual deployed TTL/clock, logout и старые session/proof; дождаться expiry, проверить deny/repeated logout и новый доверенный launch; polling не продлевает TTL | NOT_RUN |
| LX05 | Изолированный разрешённый harness: по одному подменить ID, signature, auth_date, bot binding; проверить отказ без новых identities/wallets/финансовых изменений | NOT_RUN |
| LX06 | Один auth exchange, exact replay, конкурентные запросы и смена scope; новый вход предъявляет новый доверенный proof | NOT_RUN |
| LX07 | C/D и приватный harness; forwarded URL и скопированный proof **до и после** потребления; не допустить входа под другой identity. One-time use после обмена не доказывает защиту до него | NOT_RUN |
| LX08 | C/E; admin URL/API, user bearer на admin origin, admin bearer на user origin; forged Host/Origin/forwarded headers; никакого повышения scope | NOT_RUN |
| LX09 | Открытые окна B, его старые credentials/кнопки; разрешённый revoke B; немедленный deny обоих клиентов/нового admin входа без env/restart. Его admission проверяется отдельно | NOT_RUN |
| LX10 | Сохранённые данные C, разрешённое исключение C и ограниченный authority outage; stale Telegram/HTTP отказ, затем recovery/restart без восстановления допуска или потери wallet/job/media/ledger | NOT_RUN |
| LX11 | Обычный браузер без Telegram proof на обоих origins; unsigned URL/ID и owned/admin endpoints; нет account/admin data или фиктивного профиля | NOT_RUN |
| LX12 | Повторное взаимодействие/закрытие окна, состояния B после revoke и C после исключения; ровно 1/2 reply labels по текущим правам, без bearer/identity/секрета в URL; восстановление без повторного `/miniapp` | NOT_RUN |

Для каждого case/client фиксируются exact HEAD/TREE, environment kind, actor alias, actual client/OS/version, origin, launch mode, tap count, безопасный факт наличия подписанного proof/серверной проверки, observed_at, correlation ID, evidence SHA256 и reviewer. Сейчас эти actual поля — NOT_RUN. Browser/signed fixtures не переводятся в NATIVE_TELEGRAM.

## Короткие действия владельца в Telegram/BotFather — только если понадобятся

Сейчас ничего не менять. После назначения test bot и отдельного native scope:

1. В своём BotFather открыть `/mybots`, выбрать **именно выделенный тестовый бот** и подтвердить владельца. Передать локальному координатору приватное соответствие bot identity/token через защищённую конфигурацию; не публиковать token или скриншот с ним.
2. Если утверждённому исследуемому launch mode нужна BotFather-настройка, снять redacted текущие Main App/Menu Button/domain настройки и согласовать **конкретную** требуемую дельту. Не трогать другие боты/домены. Не применять `/setdomain` как универсальное средство исправления proof.
3. Только для согласованного mode задать требуемый exact HTTPS origin. Не создавать фиктивную «вторую admin кнопку» настройкой одного global menu: admin scope требует отдельного origin и серверной проверки роли. Кандидат при старте выставляет `MenuButtonCommands`, поэтому изменение menu в BotFather может быть переопределено startup-кодом.
4. Назначенные операторы Android/Desktop (iOS при наличии) выполняют разрешённые taps/consent/logout/отрицательные проверки и передают redacted наблюдения. Секретные account login/QR/2FA действия выполняет владелец аккаунта, без передачи этих секретов агенту.

Успех inline/menu/direct контрольного mode не заменяет required reply launch. Не изменять продуктовое требование одного tap; не принимать `initDataUnsafe`, unsigned Telegram ID, обычный URL, постоянный bearer в URL или второй обязательный клик как решение.

## Итог S3

Подготовлены source-level факты, минимальные приватные входы и неизменённая матрица 12/12. Фактическое bot binding, VDS assets/SDK/config, реальные версии клиентов и LX01–LX12 остаются NOT_RUN/BLOCKED. Доказанного platform constraint нет: установлен только явный текущий code gate и отсутствие фактического запуска.

Срез не меняет baseline `CODE_CRITERIA=22/25`, `STRICT_ISOLATED_CRITERIA=10/25`, не закрывает native gates R1-02/R1-05/R1-07 и не объявляет VDS готовым. Общий статус квалификации выбирает координатор по фактическим S1–S5 evidence; при текущем недоступном cloud SSH это **PARTIAL_WITH_EXPLICIT_BLOCKER**, а не VDS_READY_WITH_NATIVE_GATE.
