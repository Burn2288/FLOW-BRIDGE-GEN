# EC01/EC02 — упрощение onboarding и две панели ADMIN

`[Burn2288 #8 | MASTER #25 | AD-02] — CONTRACT CORRECTION R1 — FUNCTIONAL_TEST`.

**PROPOSAL / QUALIFICATION_GATED / NOT_IMPLEMENTED.** Source BASE
`d4ed4302fe9f65b7670a94cac15c6461fe2d7a8e`, TREE
`bc2255afc41415c7eac0ba4668c5d16063d60e3d`; remote проверен 03.12.2026.
Предыдущая WAVE03 engineering/CI приёмка не означает принятия auth-протокола.
Текущий внешний verdict: CONTRACT_REVIEW_CORRECTION_REQUIRED; цель коррекции —
READY_FOR_ENROLLMENT_CONTRACT_REAUDIT, не реализация/authorization acceptance.
EC01–EC07 ниже — supplied summaries распоряжения, не цитаты недоступного полного
аудита. Code22/25, strict10/25, native0/12 сохраняются.

Прочитаны AGENTS/CONTRIBUTING/ROADMAP, [контракт WAVE03](../ENROLLMENT_CONTRACT.md)
§§2–8, [report](../REPORT.md), [S1 UX](../S1_TELEGRAM_UX_CONTRACT.md) и frozen
[SPEC N2](../../../../planning/ftl1-manual-acceptance-r1/SPEC.md),
[Telegram §7/TGA008–009](../../../../planning/ftl1-manual-acceptance-r1/TELEGRAM_UX_CONTRACT.md),
[BC01](../../../../planning/ftl1-manual-acceptance-r1/BACKEND_CONTRACTS.md).
Существующие общие документы не переписываются: chief решает supersession.

## 1. Одна рекомендация

Выбрать **keyboard-origin self-prepared candidate → explicit Connect/sendData →
настоящий private Telegram sender update → named target с fresh HMAC + original-key
PoP**. Для ADMIN — один понятный bot-guided checklist с двумя последовательными,
независимыми origin registrations. Это наименее сложный *предлагаемый* путь из
рассмотренных к меньшему числу действий без ручного переноса кода. Он использует
поддерживаемый Telegram transport; полный flow **не измерен и не квалифицирован**.

Критический gate: keyboard и named WebViews одного exact origin должны реально
давать доступ к **тому же исходному локальному ключу и pending context** после
`sendData` close, смены окна, restart и повторного входа. Одно совпадение URL origin
этого не доказывает. Если gate не проходит, результат BLOCKED для данной версии,
не auto-fallback на новый key/переданный по URL ref/обычный bearer. Ручной WAVE03
flow сохраняется только как сравнительная history, не второй выбранный протокол.
Отсутствие измерения не доказывает невозможность более простого пути.

Не обновлять/продлевать WAVE02 research facility: его expiry
`2026-12-04T12:34:57Z` сохраняется. Runtime eafb0a6/TREE
`61e228844622dd5a187281b998bb3a7fbcc620f6` не меняется. Никакой новый protocol
endpoint/storage/bot handler/UI wiring в этой работе не реализуется.

## 2. Первичные источники: capability против guarantee

Официальные страницы проверены 03.12.2026, без live account/API операций.

| Source | Подтверждённая capability / важное ограничение |
|---|---|
| [T1 — Telegram Mini Apps sendData](https://core.telegram.org/bots/webapps#keyboard-button-mini-apps) | Keyboard-mode `sendData` посылает service message и закрывает Mini App; лимит 4096 bytes; named/inline-mode не является этим транспортом |
| [T2 — client keyboard protocol](https://core.telegram.org/api/bots/webapps#keyboard-button-mini-apps) | Клиент вызывает sendWebViewData один раз и закрывает keyboard WebView. Это не гарантия общего storage с другим launch mode |
| [T3 — Bot API WebAppData](https://core.telegram.org/bots/api#webappdata) и [Message](https://core.telegram.org/bots/api#message) | `data` и `button_text` могут быть произвольными от bad client. Личность из настоящего Message.from через trusted ingestion, не из payload/подписи label |
| [T4 — named launch](https://core.telegram.org/api/bots/webapps#direct-link-mini-apps) | Named launch и consent/write-access — отдельные platform действия; permission писать пользователю не доказывает possession app key |
| [T5 — Telegram Login/OIDC](https://core.telegram.org/bots/telegram-login) | Сейчас официально поддержаны Authorization Code Flow/PKCE и проверка ID token; Allowed URLs/client credentials задаются через BotFather. JS library использует popup; поведение в наших WebViews не измерено |
| [W1 — WebAuthn](https://www.w3.org/TR/webauthn-3/) | Стандарт credential assertions, RP ID/origin и user presence; authenticator/OS interaction нельзя заранее считать нулём. Related/common RP не даёт ADMIN authority |
| [W2 — Storage keys](https://storage.spec.whatwg.org/#storage-keys) | Web storage использует storage key; стандарт не подтверждает, как конкретный Telegram client изолирует keyboard/named WebViews |

Ни `sendData`, ни signed HMAC сами по себе не аттестуют безопасный local device
или отсутствие XSS. Официальный OIDC действительно существует; утверждение
«Telegram не поддерживает стандартный login» было бы неверным. Native iOS/Android
SDK для собственного приложения не доказывает доступность того же потока в Mini App.
Изучение пустого reply initData не повторялось; WAVE02 результаты не повышаются.

## 3. Сравнение EC01: действия, удобство и стоимость

Обозначения: T — **все** Telegram launch/login/write prompts; O — OS/authenticator/
clipboard prompts; L — legal чтение/Back/отметки/accept; F — дополнительные focus,
окна, выбор клиента/ввод. Ни одна переменная заранее не равна нулю.
I — реальный ввод panel code; одна paste = 1, ручной набор считается фактически.
Числа ниже — проектные traces, не измерения. Стоимость — качественная оценка
нового UI/integration scope, не benchmark и не оценка завершённости security work. Daily target для обеих панелей —
**ровно один reply tap**, без approval/OS unlock/code/повторного consent в этом run.

| Вариант | Первое подключение одной поверхности | Удобство и platform support | Trust/qualification gap | Относительная стоимость / вывод |
|---|---|---|---|---|
| Прежний PANEL→PRIVATE BOT | `6+I+T+O+L+F`, при paste минимум 7+extras; recovery ещё explicit warning | Copy/type/send/return, риск перепутать code; channel поддержан, весь протокол не принят | Human перенос чужого кода, tuple/PoP и storage ещё требуют аудита | Уже описан, но сложен пользователю; **не рекомендация коррекции** |
| **Keyboard sendData → named + PoP** | **3+T+O+L+F**: keyboard launch, Connect, named continuation tap | Без copy/type/send; Telegram сам доставляет service message/закрывает окно [T1,T2] | Same-key cross-mode persistence; payload недоверен; trusted sender + final HMAC/PoP обязательны | Меньше UI/ручного secret-transfer; всё ещё нужен audited binding/lifecycle. **Единственный выбранный candidate, gated** |
| Direct named HMAC + write access | Named launch(1)+T+O+L+F, но это только identity entry, не полный independent enrollment | Хороший existing positive control A; write permission может облегчить сообщения | HMAC copied-proof-first и key binding этим не решены; нет sendData в named mode | Низкая стоимость identity UI, **не сопоставимый завершённый enrollment** |
| Inline web_app launch | Inline tap(1)+T+O+L+F только до identity entry | Signed standard sessions A наблюдались ранее; удобный контроль | Иная поверхность вместо постоянного reply, независимая привязка всё ещё нужна | Не менять frozen daily UX на inline. Inline `url` continuation в trace ниже — navigation, не login proof |
| Telegram standard Login/OIDC с PKCE | Login-button(1)+реальные authorize/return T+O+L+F; число в Mini App **UNKNOWN** | Стандартный reviewed ecosystem; popup/redirect и BotFather Allowed URLs [T5] | Нужен audited state/nonce/PKCE и точная связь result с original local key; ID token не automatic device binding | Новый auth adapter/config/callback/security review; не выбран как минимальная коррекция. Нельзя называть неподдерживаемым |
| WebAuthn/passkey | Register/credential selection + actual authenticator actions, T+O+L+F; **UNKNOWN** | Стандартный mechanism с RP/origin verification [W1] | User-presence/OS prompts, WebView support, sync semantics; отдельный Telegram actor binding | Полезен для другого audited scope; Дополнительное assertion approval после reply несовместимо с daily1; отсутствие такого жеста на нужном клиенте не доказано. Enrollment-only вариант потребует ещё local daily key |

OIDC authorization code callback — стандартная часть протокола, но не разрешение
помещать наш bearer/identity/enrollment key в launch URL. Его frozen-compatible
применение потребовало бы отдельного contract review, точной callback policy и
redaction; в этом предложении OIDC не настраивается. WebAuthn не объявляется
невозможным: common RP/related origins может поддерживать несколько origins, но
создаёт дополнительную relying-party trust surface и не раздаёт автоматически
независимые user/admin credentials без локальных операций.

## 4. Выбранный trace USER: три действия плюс честные extras

Preconditions для счёта: пользователь уже видит штатную reply-клавиатуру private
bot, не требуется дополнительная навигация/Start/legal. Если их нет, добавить все
фактические действия в F/L/T и начать trace с первого onboarding экрана. Нельзя
показывать baseline3 как «всего3» свежему пользователю с дополнительными prompts.

| Step | Действия | Точный proposed message / эффект |
|---|---|---|
| U1 | Reply `Приложение` — **1**; platform prompts T | Keyboard-origin page на `https://flowgen.jcmir.ru`: «Подключите это устройство к приложению. После подключения обычный вход будет по одной кнопке в боте.» До подтверждения — только public shell |
| U2 | Автоматическая локальная подготовка — **0** | Создать/сохранить собственный key и server-prepared immutable candidate: key/origin/user scope/purpose/transaction. Actor пока не доверен; он может впервые появиться из настоящего sender update. Не импортировать key/ref из URL, message, clipboard или другого origin |
| U3 | Явный `Подключить это устройство` — **1** | «Подключить это окно? Telegram отправит боту запрос от вашего имени и закроет окно. Затем откройте приложение из ответа бота.» Текст показывается на этом экране, не во втором confirm-dialog. По нажатию — ровно один sendData только с self-prepared intent/key-PoP reference, без bearer/raw proof/private key/claimed Telegram ID |
| U4 | Telegram service update и закрытие — **0 предполагаемых жестов**, extras учитывать | Trusted private Message.from связывается с подготовленным candidate; body не authority. Bot: «Запрос от вашего аккаунта получен для приложения. Подключение ещё не завершено. Откройте приложение, чтобы проверить ключ этого устройства.» Нет session/роль/ghost account от одной доставки |
| U5 | Явный named continuation `Открыть приложение` — **1**; новые prompts T | Public exact named link `https://t.me/FLOW_BRIDGE_GEN_BOT/GEN`, без transaction/token в URL. Это navigation link, не capability; не второй Connect/код |
| U6 | Fresh HMAC + **тот же** original-key PoP — **0** | Только same sender↔verified HMAC actor, exact key/origin/scope/transaction и current admission/consent допускают finalize/login. До полного server result: «Проверяем подключение…»; после: «Это устройство подключено к приложению.» |

Сумма baseline: **1+1+1=3**, плюс T/O/L/F. Возврат к bot после sendData в baseline
автоматический по [T1,T2], но если клиент требует жест закрытия/переключения —
реально добавить его в F. После U5 никакого автоматического повторного Connect.
Code typing, paste и отдельного Telegram send в выбранном trace нет; это конкретная
экономия против предыдущего I/copy/send/switch sequence, не доказанная безопасность.

Если человек впервые пришёл через direct named link (не keyboard): named tap(1),
явный возврат в bot(1), keyboard launch(1), Connect(1), named continuation(1) —
**5+T+O+L+F** минимум. Named page не пытается вызвать sendData или подставить
URL-imported candidate. Telegram Start, legal и запрос write access не скрываются.
Новый код/новый key вместо утраченного pending context не считается completion.

## 5. Coherent ADMIN wizard: единая инструкция, две регистрации

Рекомендуемый service wizard в private bot: «Настройка панелей на этом устройстве.
Приложение и админ-панель подключаются отдельно. Сначала подключите нужную панель;
для каждой понадобится её собственное подтверждение.» Checklist `Приложение — не
подключено/проверяется/подключено`, `Админ-панель — …`. Метки относятся только к
проверенному конкретному setup context, не обещают знание всех устройств по UA.
Не выдавать общий зелёный статус по одному completion или произвольному label.

| Пункт | Рекомендация / счёт |
|---|---|
| Вход в wizard | `Настроить панели` — **W=1** в service context, не новый постоянный reply label/top-level раздел |
| User context | U1–U6 = **3+extras**, если user-панель нужна и ещё не подключена |
| Переход к следующему шагу | Явный close/return в bot — **R=1** baseline, считать фактически; не предполагать незаметный automatic close |
| Admin context | Reply `Админ панель`(1), admin keyboard-origin `Подключить это устройство`(1)/sendData, public `Открыть админ-панель` named tap(1), fresh HMAC+original admin key PoP(0) = **3+extras** |
| Итог для обеих неподключённых панелей | **W+3+R+3=8+T+O+L+F**, не одна физическая ceremony выдающая оба ключа |
| Только ADMIN нужен / user уже подключён | Не навязывать повтор user enrollment: **W+3=4+T+O+L+F**; user credential этим не создаётся |

Admin exact origin `https://admin.flowgen.jcmir.ru`, named
`https://t.me/FLOW_BRIDGE_GEN_BOT/ADMIN`. Тексты U1/U3/U4/U6 заменяют «приложение»
на «админ-панель», всегда показывают свой origin. Роль current ADMIN проверяется
по sender update и при finalization; заявленный scope в payload/старой кнопке не
grant. User/admin ключи и pending state остаются в разных origin stores. Wizard
связывает только инструкции/безопасный progress, не credentials, не auth broker.

Сравнение: cross-origin shared key, общая secret-cookie-domain или credential
relay сокращали бы видимые шаги ценой новой trust surface; это не рекомендация.
Passkey с общим RP не равен двум независимым origin-local credentials и требует
отдельного review [W1]. Не обещать один confirm для обеих поверхностей. Если owner
под «однократным» понимает один общий жест, несоответствие вынести как EC02 product
decision, не скрывать внутри слова «wizard».

## 6. Trust checklist для S2, не приёмка протокола

1. **Trusted sender, untrusted payload.** Принимать только реальный private
   Message.web_app_data из штатного защищённого Bot API ingestion, не HTTP JSON
   с выдуманным sender. Проверить Message.from/chat context и update dedup.
   Не доверять `data.telegram_id`, `button_text`, client label или claimed origin.
2. **Immutable self-preparation.** Page создаёт candidate в своём local context;
   PoP/prepared reference закрепляет original key, server-allowed origin/scope,
   purpose/transaction до sendData. Нельзя взять arbitrary ref из входного URL,
   deep link, clipboard, чужого pending list или blind approve. Schemas/nonce/TTL/
   подписи/лимиты/commit detail — финальный S2, не новые endpoints в S1.
3. **Actor from independent update.** Если до sender update нет trusted actor,
   actor фиксируется один раз из sender в подтверждаемой транзакции. Уже заданный
   actor не заменяется; final named HMAC должен совпасть именно с ним. Plain
   initData copy или attacker-generated candidate не создаёт victim update.
4. **No session before final HMAC+original PoP.** Delivery/Connect/URL сами по
   себе не grant. Не обменивать ключ на bearer в bot message. Current authority,
   admission/consent проверяются сервером. Не сохранять signature-only bypass.
5. **Explicit limitation.** Telegram не аттестует происхождение WebAppData body.
   XSS/скомпрометированный официальный page/client, stolen Telegram account,
   key-store compromise и social engineering не объявляются устранёнными.
   Полный security verdict принадлежит S2 и независимому аудитору.

## 7. Клиенты, storage и lifecycle gates

| Gate | Минимальная future evidence / безопасный исход |
|---|---|
| G1 same-origin cross-mode | На exact Desktop/Android/iOS version keyboard создаёт key, sendData закрывает, named target читает тот же original key и доказывает PoP. Не сравнение UA/простого string marker |
| G2 daily persistence | Close/reopen, client restart/update, session expiry/logout: original enrolled key работает без нового approval. Каждый daily run ровно1 tap; повторный setup каждый раз — FAIL |
| G3 isolation | Разные Telegram profiles/accounts/origins не получают чужой key; arbitrary candidate ref/payload/пересылка не binds victim. Same URL без G1 не PASS |
| G4 sender/final identity | User victim C/D и current ADMIN victim B; attacker E с copied proof выигрывает race — всё равно без victim update/original key нет grant. Legit flow до/после consumption, cancel, expiry, duplicate/out-of-order updates |
| G5 platform/user actions | Все prompts/connect/return/named/OS/legal, first/direct/new-device и wizard traces на exact version; screenshots redacted, no raw keys/proofs/IDs |

Ни G1–G5, ни Android/iOS в этой работе **не выполнялись**. Нужна будущая отдельная
авторизация implementation/qualification; нельзя провести настоящий key lifecycle
без реализации и назвать documentary speculation native evidence. Стандарт
storage не обещает единый WebView partition [W2]. Telegram bot-scoped DeviceStorage/
SecureStorage не считать автоматически exact-origin private CryptoKey storage.

Добавление устройства — отдельное подтверждение **только нового** context;
оно не должно отзывать работающие устройства. Logout очищает session, не device
binding. Потеря ключа не запускает автоматически account-wide recovery/epoch reset:
предложить явное «Подключить это устройство заново», не разлогинивая другие.
`Забыть это устройство` и recovery с намеренным отключением других credentials
должны быть различимы текстом/эффектом; EC05/S2/S3 определяют final lifecycle.
Для отдельно выбранного destructive recovery необходим warning confirm (+1 жест
к применимому trace: keyboard baseline **4+T+O+L+F**, direct-named-first
**6+T+O+L+F**), с точным перечнем затрагиваемых contexts; не blanket reset
user/admin за одним обычным Connect. Cancel/expiry/unknown не изображают success.

Ошибки: «Не удалось подтвердить подключение. Доступ не предоставлен.»; при
отсутствии same key: «Ключ этого окна недоступен. Подключение не завершено. Другие
устройства не изменены.» Не auto-recreate key, не пересылать private key в bot.
Lost update/ambiguous completion — только сверка того же candidate по S2, без
повторного Connect на новый intent или слепого повторения мутации.

## 8. Scope decisions, correction closure и handoff

| Вопрос | Что конкретно предлагается / кто закрывает |
|---|---|
| EC01 first-use simplification | Выбран sendData candidate baseline3; принять обновлённую UX-дельту только после полного security/compatibility review. Ни название метода, ни число3 не approval |
| EC02 ADMIN unit | Один bot-guided wizard, две отдельные регистрации; owner/auditor принимает счёт обеих surfaces и отсутствие forced user setup при admin-only. Не выдавать одну физическую кнопку за оба credentials |
| EC03 guarantees | S2 определяет assurance/standard components; T3 payload warning, OIDC/passkey comparison и ограничения включены. «Невозможно украсть ключ/обойти» не заявляется |
| EC04 compatibility | G1–G5 и S4; точные supported versions ещё UNKNOWN, не продуктовый запрос разрешить слабый fallback |
| EC05 lifecycle | Добавить устройство без сброса других; отдельные logout/forget/destructive recovery. S2/S3 должны согласовать exact effects |
| EC06 API cutover | Эта UX-рекомендация не меняет API03/API06/API139. S2/chief закрывает cutover и отсутствие legacy bypass; текущие DTO/receipt semantics не переписаны |
| EC07 consistency | [S1_ACTION_TRACES.json](S1_ACTION_TRACES.json) фиксирует единственный selected candidate, formulas и NOT_RUN. Chief сводит common contract/closure matrix |

Только продуктовые решения, требующие owner/auditor: новая first-enrollment
ceremony/action budget вместо ручного кода; единица подтверждения на origin и
понятная двухпанельная ADMIN инструкция; явная UX-семантика destructive recovery.
Техническая проверка trusted ingestion/G1/криптографии не подменяется просьбой
разрешить ослабление гарантий. Эти proposals **не утверждены**. Если выбранный
candidate не проходит gate, он остаётся BLOCKED и chief получает конкретный
результат для нового решения, а не пять незавершённых альтернатив в реализации.

Проверки этой поставки: Markdown links, JSON parse/formula arithmetic, совпадение
traces/recommendation/gates, diff allowlist и frozen/runtime/registry preservation.
Classification **DOCUMENT_RESEARCH_CONSISTENCY_ONLY**. Native/PG/model/crypto tests
NOT_RUN; новые зависимости/пакеты не устанавливались. Предыдущие102 checks BASE и
204 WAVE02 не переносятся на новый SHA. Самопроверка не независимая приёмка.

Фактические document checks: `python3 .github/check_docs.py` — 116 Markdown files
PASS; JSON parse/арифметика шести traces/единственная рекомендация из шести
сравнений/семь первичных источников/пять NOT_RUN gates PASS; exact BASE/TREE,
allowlist двух документов и неизменность frozen/runtime/registry PASS.
`git diff --cached --check` PASS. Это не выполненные prototype/native traces.
