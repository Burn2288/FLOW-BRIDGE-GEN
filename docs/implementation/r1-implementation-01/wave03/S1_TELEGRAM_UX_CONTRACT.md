> **Historical d4ed430 WAVE03 submission, CONTRACT_REVIEW_CORRECTION_REQUIRED.**
> The text below records that earlier submission, not the current recommendation
> or readiness. See [current partial correction](correction-r1/CORRECTED_CONTRACT.md)
> and [source index](correction-r1/SOURCE_INDEX.md). EC03/EC06 remain open.

# S1 WAVE03 — Telegram и enrollment UX contract

`[Burn2288 #8 | MASTER #25 | AD-02] — Enrollment UX — FUNCTIONAL_TEST`.

**PROPOSED_FOR_ENROLLMENT_CONTRACT_AUDIT / DESIGN_ONLY.** Это конкретная UX-дельта
для независимого chief-аудитора; не разрешение реализации auth protocol, не
authorization acceptance и не глобальный READY. BASE
`66c1e91e0a3860c8b246e82f656d82e511a79283`, TREE
`47dcf380e53a07ba0748bff35202fd1a1d9c8dde`; remote проверен 03.12.2026.
Источник разрешения design — поручение владельца WAVE03 в существующем чате S1:
допускается одноразовое дополнительное подтверждение initial/new-device enrollment
и определённого recovery; ежедневный вход уже подключённого user **и** admin —
один reply tap без per-login approval. Прежний
[OWNER_DECISION_REQUIRED](../wave02/OWNER_DECISION_REQUIRED.md) — история предложения,
не утверждённый протокол. Frozen PR118 `71098478c252841f37e304ebec866be21c4eb4df`
не редактируется. Code22/25, strict10/25, native0/12 сохраняются.

## UX-01. Наблюдения и пределы знания

[WAVE02 report §10](../wave02/REPORT.md) и
[named controls](../wave02/evidence/named-controls-271fbfb.json): первый direct
GEN и ADMIN у A на Telegram Desktop7.4.7.0 потребовал tap ссылки + Telegram Launch
confirmation (2 действия на поверхность). Это не enrollment proof-holder binding.
[Final research trial](../wave02/evidence/native-trial-eafb0a6.json): после этих
consents четыре user/admin/reopen запуска A выполнялись одним reply tap без нового
prompt; target оставался connected, bootstrap закрывался. Runtime
`eafb0a60a17519a0b8867d1734a0b4fd34d057f7`, TREE
`61e228844622dd5a187281b998bb3a7fbcc620f6`; это отдельная историческая ревизия,
не source BASE и не новый прогон S1. User C/D, admin B, новые устройства, Android,
iOS, потеря ключа и pre-consumption copied-proof атака не квалифицированы.

Официальные ограничения (проверены 03.12.2026):

- Reply keyboard Mini App имеет пустой WebAppInitData; нельзя объявить этот режим
  подписанным лишь по web_app типу. [Telegram WebAppInitData](https://core.telegram.org/bots/webapps#webappinitdata).
- Named app допускает несколько short_name одного бота; inactive/hidden-link
  launch может требовать подтверждения, отдельно возможен write-access checkbox.
  [Client protocol и consent](https://core.telegram.org/api/bots/webapps#direct-link-mini-apps).
- `openTelegramLink` передаёт deep link клиенту, само событие не доказывает открытие
  target/успех session. [Web event](https://core.telegram.org/api/web-events#web-app-open-tg-link).

Из этих фактов не следует обещание одинаковых prompts, storage или one-tap на
другой версии/ОС. Telegram Launch consent, продуктовый legal consent и наше
enrollment — три разных события; одно не засчитывается за другое.

## UX-02. Термины, поверхности и инварианты

«Устройство» в UI — конкретное локальное хранилище ключа данного Telegram
WebView/origin, а не доказанная физическая машина. Переустановка, очистка storage,
другой Telegram account/profile или другой origin могут означать новую привязку.
S2 определяет реальную изоляцию, ключ и доказательство владения. Название устройства
и client version — подсказки, не trusted identity. Никакого auto-enrollment по
cookie, Telegram proof, user-agent, совпадению имени или старому session token.

| Поверхность | Постоянный reply label | Origin | Named target из WAVE02 | Контекст подключения |
|---|---|---|---|---|
| user | `Приложение` | `https://flowgen.jcmir.ru` | `https://t.me/FLOW_BRIDGE_GEN_BOT/GEN` | Только user, свой существующий actor/admission/consent |
| admin | `Админ панель` | `https://admin.flowgen.jcmir.ru` | `https://t.me/FLOW_BRIDGE_GEN_BOT/ADMIN` | Отдельная привязка и session, только текущий ADMIN |

User enrollment не создаёт admin binding/role; admin enrollment не создаёт user
binding и не переносит bearer. Даже A проходит отдельную процедуру каждого origin.
Допуск, роль, ban и protected-owner проверяет текущий сервер; наличие ключа их не
заменяет. Revoke не удаляет аккаунт, кошелёк, работы или legal history.

Рекомендуемый production route chain после отдельного review/implementation:
reply → публичный scope-matched bootstrap → registered named target → проверка
fresh Telegram proof **и** независимого local-key possession → scoped session.
Bootstrap ничего не авторизует/не читает proof. В URL только публичные маршруты;
не передавать bearer, identity, pairing secret, key proof или initData через URL,
fragment, startapp, redirects или другой origin. Telegram-owned SDK transport
не является разрешением нашему коду пересылать его содержимое.

WAVE02 `/_native/transition/*` — expiring owner-only-controls research facility,
не production routing. Обычный product path сохраняет gate до qualification;
включать research глобально, продлевать expiry ради daily входа либо выдавать
старый signature-only API01 за новый holder-bound login запрещено этим дизайном.

## UX-03. Единственная рекомендуемая ceremony: PANEL → PRIVATE BOT

Chief выбрал направление **PANEL → PRIVATE BOT** для интеграции с активной
архитектурой S2. Предыдущее предложение BOT → APP в source commit
`c35b1c890b25c44e6a227b84ea4cd53dd9f5a8cb` **DISCARDED, NON-NORMATIVE**;
его code issuance/actions и числовые bounds не переносятся в текущий контракт.
История и исходные документальные checks сохранены, реализация не выполнялась.

Одноразовый code показывает только лично открытая правильная панель. Пользователь
переносит его в свой private bot chat; authenticated Telegram update подтверждает
**точно тот immutable tuple**, который существовал до показа кода: local key,
actor, origin, scope и enrollment transaction (для recovery также соответствующий
операционный контекст по S2). Никакой замены ключа/actor/scope после подтверждения.
Финальный key-PoP обязателен **до любой session**, включая временную защищённую.

Нельзя рассылать unsolicited «Одобрить устройство» при HTTP-заявке или proof.
Знание initData позволяет атакующему попытаться создать собственный pending
context; оно само по себе не даёт подтверждающий private Telegram update victim
и не должно активировать attacker key. **Code visibility не равно holder binding**:
атакующий может видеть код своего pending context, но без независимого действия
того же actor и final PoP получить binding/session не должен. Протокол/аргументы
обязаны быть проверены S2 и независимым аудитором.

Социальная инженерия, при которой человек сам переносит чужой panel code в свой
bot chat, **не объявляется решённой** этим механизмом. Mitigations: перенос только
из лично открытого официального origin, явная user/admin цель и предупреждение,
никаких кодов из сообщений людей/support/неизвестного enrollment requester,
никакого blind approval списка pending requests. Trusted Telegram account,
официальный origin и local key store — явные trust assumptions, не гарантии UX.

Одна ceremony включает несколько физических действий, а не «один дополнительный
клик». Вопрос **UX-SCOPE-01** для owner/chief-аудитора: распространяется ли разрешение
на одну процедуру **на каждый origin/security context** с action budget UX-04?
Если формулировка означает одно физическое действие либо одно подтверждение сразу
для user+admin, это расхождение scope, требующее решения до реализации. Здесь
не объявляется уже разрешённой дополнительная UX-дельта. S2 определяет endpoints,
формат/entropy кода, TTL, попытки, криптографию, storage и exact state transitions;
S1 не назначает конкурирующие значения.

| Шаг | Точный текст / controls | Результат и граница |
|---|---|---|
| E1 — первый reply | User `Приложение` / admin `Админ панель`; до проверки «Подключение…» | Публичная оболочка; все Telegram Launch prompts учитываются отдельно |
| E2 — нет binding | «Это устройство ещё не подключено к {surfaceDative}. Подключение нужно один раз для этой поверхности. После него вход будет по одной кнопке в боте.» `Подключить это устройство`, `Отмена` | `{surfaceDative}` = «приложению» / «админ-панели»; `{surfaceLabel}` = «Приложение» / «Админ панель». Daily — target, не принятый факт |
| E3 — панель показывает code | «Подключение: {surfaceLabel}. Адрес: {exactOrigin}. Код: {pairingCode}. Действует: {remaining}. Скопируйте код только из этого лично открытого окна и отправьте в свой личный чат с FLOW BRIDGE. Не отправляйте коды из чужих сообщений. Это не код входа в аккаунт Telegram.» `Скопировать код`, `Отмена` | До показа зафиксированы key/actor/origin/scope/transaction; pending не session. Code не помещается в URL, deep link, share или auto-filled bot message |
| E4 — пользователь переходит в свой bot | В панели остаётся «Ожидаем подтверждение кода в вашем личном чате с FLOW BRIDGE.» | Явный возврат к bot, без автоматической рассылки approval/кодовых заявок. Это не новый постоянный reply label/верхний раздел |
| E5 — ввод и отправка в bot | Пользователь сам вставляет/набирает panel code и нажимает Telegram `Отправить`. В onboarding/service help: «Отправляйте код только из панели, которую вы открыли сами на {exactOrigin}. Не используйте код другого человека.» | Отдельно считаются ввод и send. Authenticated update sender обязан совпасть с immutable actor, private chat и context; пересылка/чужой sender не подтверждают |
| E6 — bot result | «Код принят для «{surfaceLabel}» на {exactOrigin}. Вернитесь в ту же панель. Подключение ещё не завершено.» | Только подтверждение exact tuple, не произвольной ближайшей pending заявки; не выдавать session, не подменять key, не рисовать final success |
| E7 — возврат/reopen и final PoP | Пользователь возвращается в исходную панель либо нажимает тот же reply; «Проверяем подключение этого устройства…» | Тот же local key/transaction, final PoP; новое окно не получает иной context по copied code/proof. Дополнительный app confirm не вводится здесь без S2/UX review |
| E8 — durable completion | «Это устройство подключено к {surfaceDative}.» Затем verified U03 / A02 | Только подтверждённые exact tuple + final key-PoP + current gates и durable result. Unknown не success |

Полный origin и user/admin label видны до переноса кода и в safe bot receipt.
Имя устройства/сокращённый fingerprint — подсказки, не основание подтверждения.
User/admin имеют разные origin-scoped credentials даже на одном физическом
устройстве; одна ceremony не выдаёт обе привязки. Telegram SMS/2FA/password inputs
не запрашиваются. Потеря локального pending context требует явного нового начала;
нельзя переназначить уже подтверждённый transaction новому ключу.

## UX-04. Число действий и legal

Для daily начало измерения — видимая постоянная reply-клавиатура в private chat;
для first use — первый публичный onboarding экран, включая путь к private bot и
legal до появления reply-клавиатуры. Конец — полностью проверенная поверхность.
Не вычитать смену окон, prompts,
клавиатуру/clipboard, повтор/ошибку. Метрика: `reply_taps`, `telegram_prompts`,
`ceremony_controls`, `window_switches`, `input_actions`, `legal_actions`,
`os_prompts`; хранить sequence и total, а не только рекламное «1».

| Сценарий | Минимальный плановый action sequence | Бюджет / verdict |
|---|---|---|
| Первый entry на одном origin | reply(1), Telegram confirmations(T), E2 start(1), panel copy(1), возврат в bot(1), paste/type(I), Telegram send(1), возврат/reopen исходной панели(1), automatic final PoP(0) | **6 + I + T + F + P + L**: I — реальные действия ввода (одна paste = 1), F — дополнительный focus/switch, P — OS/clipboard prompts, L — legal. При I=1 минимум 7+T+F+P+L; не first-use one-click |
| Уже enrolled, текущий consent, допустимая authority | reply(1), automatic route/proof+key check | **Ровно 1**; Telegram prompt, biometric/OS approval, unlock или bot approval в этом run означает daily criterion FAIL для этого клиента |
| Session TTL/logout, key сохранён | новый reply(1), новый trusted proof+key check; старый session не оживает | **Ровно 1** для нового daily entry; logout tap предыдущего run учитывается отдельно |
| Новый origin / новое storage / новый device | отдельная E1–E8 ceremony | **6 + I + T + F + P + L**; user→admin не сокращает до bearer upgrade |
| Recovery утраченного key | reply(1), E2 recovery intent(1), panel recovery warning confirm(1), panel copy(1), возврат в bot(1), paste/type(I), Telegram send(1), возврат/reopen панели(1), final PoP(0) | **7 + I + T + F + P + L**; при I=1 минимум 8+T+F+P+L. Recovery intent заменяет обычный E2 start, warning добавляет один confirm |

Здесь T ≥ 0, не hardcoded 0/1: у A/Desktop было по одному Telegram prompt на первый
named control, но другие клиенты не измерены. I ≥ 1: при ручном наборе фиксируются реальные keystrokes/ввод, а не условная одна paste. Возврат через reply в first ceremony
должен восстановить тот же локальный pending key context, а не новое устройство.
Если WebView storage этого не позволяет, ceremony BLOCKED до переработки/review;
нельзя исключить дополнительный ввод из счёта или сбросить trusted-key gate.

Legal U02/TG02 остаётся отдельным: две актуальные версии, обязательные отметки
ознакомления и явное `Принять`, `Отказаться` → никакого protected entry. Предлагаемый
текст «Прочитайте соглашение и политику. Подключение устройства не заменяет согласие
с документами.» Code/enrollment не принимает условия автоматически. Для свежего
consent L фиксируется по реальным открытиям/Back/отметкам/confirm, без выдуманного
общего числа. Для ежедневного one-tap prerequisite — current consent; новая legal
version вызывает установленный reconsent, а не per-login security approval.
Это отдельное основание interaction, отражаемое в evidence, не скрытый one-tap PASS.
Admin без current consent использует existing bot TG02 legal ceremony перед
завершением admin enrollment, затем получает fresh launch; не user bearer upgrade.
Доступность отправки panel code в ещё не начатый private bot chat — внешний UX gate:
Telegram Start/разрешение общения и навигация считаются отдельными first-use
действиями. Не требовать ручной команды `/start` и не утверждать сохранённым
R1-02.04, если доступный клиент фактически без неё не даёт независимый bot channel;
такой случай выносится аудитору как BLOCKED assumption, не скрытое исключение.

## UX-05. Возврат, отмена и отказ

| Состояние | Точный message / controls | Обязательное поведение |
|---|---|---|
| Daily loading | «Подключение…» | Не показывать прошлый профиль/roster до проверки; не предлагать approval |
| Local key отсутствует/не читается | «Ключ этого устройства недоступен. Подключите устройство заново или восстановите доступ.» `Подключить устройство`, `Восстановить доступ`, `Отмена` | Не silent downgrade на Telegram proof/cookie; это new-device/recovery path |
| Code неверен / не тот scope | «Не удалось подтвердить этот код. Используйте код из своей открытой панели.» `Повторить ввод`, `Отмена` | Не раскрывать чужого actor/ключ; неверный code не grants, не consumes чужой fresh proof |
| Code expired/лимит | «Код больше не действует. Начните подключение заново в своей панели.» `Отмена` | Нет автоперевыпуска/approval; новый code только из нового явно начатого panel context по S2 |
| Pending отменён | «Подключение отменено. Доступ не предоставлен.» | Invalidate code/pending context в рамках S2; старый callback/completion не активирует его |
| Back/закрытие до подтверждения E5–E7 | «Завершить подключение позже?» не добавляется автоматически | Закрытие не consent/success; pending bounded до expiry, можно продолжить тот же context или явно отменить |
| Commit in flight | «Проверяем результат подключения…» | Busy, повтор запрещён; Back не изображает успешную отмену уже commit операции |
| Unknown outcome | «Результат подключения пока не подтверждён. Проверяем состояние.» `Проверить состояние`, `Закрыть` | Сверка только своего transaction/key context; не новый code/новый grant при retry |
| Authority unavailable | «Вход временно недоступен. Повторите открытие позже.» | Fail-closed, никаких cached admin прав или phantom account |
| Admin revoked | «Доступ к админ-панели отозван или недоступен.» | Очистить admin cache/session; stale key/controls не grant. User — только по своим актуальным gates |
| Admission/ban denied | «Доступ к приложению ограничен.» | Только своё safe состояние; enrollment не восстанавливает допуск |
| Proof expired/invalid/replay | «Не удалось подтвердить вход. Вернитесь в бот и повторите открытие.» | Fresh reply; не предложение одобрить новую привязку. Длительная ceremony требует fresh proof без ослабления TTL |
| Client unsupported | «На этой версии Telegram безопасное подключение устройства не подтверждено. Используйте проверенный клиент или обратитесь в поддержку.» | Не обещать mobile support; никаких ручных bearer/ID login inputs |

Закрытие окна не равно logout; logout session не равно удалению enrollment key.
Для явного удаления предусмотрено `Забыть это устройство` с текстом «Следующий
вход потребует подключения заново. Данные аккаунта сохранятся.» и `Забыть` / `Отмена`.
Binding revoke должен стать серверным, не только localStorage delete; точный API
и подтверждаемый receipt определяет S2. Это предлагаемые вложенные состояния
U01/U26 или A01/settings, не новый главный раздел.

## UX-06. Новое устройство и recovery

Новое устройство, когда старое доступно: та же E1–E8 independently authenticated
ceremony на новом origin/store; старое не одобряет присланную HTTP pending заявку.
Старый binding остаётся, если пользователь явно не выбрал recovery/забывание.
Обновление приложения само по себе не обязано терять key; если storage потерян,
так и сообщить, не называть routine re-enrollment ежедневным входом.

Утрата старого key, старое устройство недоступно: в лично открытой правильной
панели actor выбирает `Восстановить доступ` вместо E2 start. Панель показывает
«Восстановление отключит прежние устройства и сессии для «{surfaceLabel}» после
успешного завершения. Данные аккаунта сохранятся. Продолжить?» `Восстановить`,
`Отмена`. Это дополнительный явный recovery warning confirm, не daily approval.

Только панель после этого показывает свой recovery code с immutable exact
key/actor/origin/scope/transaction и operation intent. Пользователь сам переносит
его в private bot, вводит и отправляет; authenticated update подтверждает именно
тот tuple. Bot отвечает «Код восстановления принят для «{surfaceLabel}» на
{exactOrigin}. Вернитесь в ту же панель. Восстановление ещё не завершено.»
Затем возврат/reopen и обязательный final key-PoP до session. Recovery code не
выдаётся ботом и не позволяет выбрать произвольный pending key после подтверждения.

Предлагаемый UX-эффект: после durable recovery прежние credentials/sessions данного
actor/scope больше не действуют, данные сохраняются. Точные epoch/revoke/commit
правила и races определяет S2; S1 не назначает endpoints/параметры. Нажатие panel
button, показ/перенос code, expiry, cancel или unknown до final completion не
выдаются за завершённый revoke/новый доступ. Один HTTP proof не должен позволять
удалённый DoS или recovery с заменой attacker key. User recovery не выдаёт admin
credentials/role; предполагаемый scope-local эффект и сохранение второго origin
явно подлежат согласованию с S2/S3 и независимому аудиту. При фактическом account
compromise нужен отдельно согласованный incident scope: этот UX не обещает
исцелить чужую Telegram session.

Recovery не обходит текущий ADMIN/admission/consent. Нет доступа к своему private
bot/нельзя доказать независимое действие — **RECOVERY_BLOCKED**, текст «Не удалось
подтвердить восстановление. Обратитесь в поддержку.» Никаких approval другим
админом, ручного ID/password/token или публичного чата как автоматического обхода.
Support не grants и не просит pairing/Telegram login secrets. Процесс ручного
account recovery за пределами этого UX не проектируется под видом готового входа.

## UX-07. Проверяемые примеры и negative acceptance

Все примеры — критерии будущей проверки, **NOT_RUN**. Одного A недостаточно.

| ID | Пример | Требуемый результат |
|---|---|---|
| UX-A01 | Новый C, свой panel code и local key, GEN | E1–E8 с полным action count; только C/user данные; до commit нет session |
| UX-A02 | C и B уже enrolled, current consent/role; fresh expired session | Каждый GEN/ADMIN daily run ровно один reply tap без per-login approval |
| UX-A03 | C enrolled user, пытается ADMIN | Отказ; ни user key/token, ни C consent не дают ADMIN |
| UX-A04 | B independently enrolls admin, затем роль revoked | Старая admin session/key и reply control denied на сервере; recovery не regrant |
| UX-A05 | D первым отправил украденный fresh proof C и собственный public key | Ни session, ни binding, ни victim approval request; код attacker pending не даёт подтверждения от C; без самостоятельного authenticated Telegram update C и final PoP binding/session нет |
| UX-A06 | D прислал C «одобрите моё устройство»/fingerprint/код своего окна | В UX нет кнопки blind approval; C переносит только code из лично открытой своей панели. Phishing/relay не объявляется невозможным: S2 обязан разобрать атаку и trusted-origin assumption |
| UX-A07 | Copy code/challenge, wrong origin/scope/actor/key, expiry, replay/race | Нет чужого binding/session; pending не заменяет ключ, exact atomic rules проверяет S2 |
| UX-A08 | Cancel/Back/network unknown после E5–E7 | Не fake success, не duplicate enrollment; безопасная сверка своего outcome |
| UX-A09 | Recovery completed для user C; старый user key; admin keys | Старый user denied, новый own user работает; admin не изменён; wallet/jobs/media preserved |
| UX-A10 | Public launch URL/ordinary browser без enrolled key или подтверждения exact tuple независимым Telegram update | Только shell/error, без actor data, без prompt одобрить атакующую заявку |
| UX-A11 | Telegram prompt снова каждый день, OS biometric на каждый login, утрата key после каждого close | Для данной версии daily target FAIL/BLOCKED, не enrollment exception на каждый run |
| UX-A12 | Нет current legal/admission или DB outage в ceremony/complete/daily | Нет защищённой session/data; legal согласие versioned, не принимается копированием secret |

## UX-08. Client qualification и зависимости S2/S3/S4/S5

Для каждой пары client/version/OS и scope нужна отдельная evidence строка:
first Telegram consent, fresh enrollment/new store, same-device close/reopen,
session expiry/logout при сохранённом key, restart приложения/клиента, recovery,
copied-proof-first, scope confusion, revocation/outage; sequence действий и safe
server result на exact source/deployed SHA/TREE. Desktop A WAVE02 — только research
transition evidence; Android required, iOS при наличии — **NOT_PROVEN**, как и
production holder binding на Desktop. DeviceStorage/SecureStorage/IndexedDB/
WebCrypto persistence и key clone resistance не предполагаются по названию API.
Одна физическая машина с другим профилем тестируется как отдельный key store.

Блокирующие вопросы контракта (их нельзя «решить UI»):

- **S2-D1:** independent authenticated bot update против copied initData; panel code
  verifier, immutable key/actor/origin/scope/transaction до confirmation,
  first-presenter race/anti-relay и complete atomicity. Подпись Telegram сама
  по себе недостаточна. Proof consumption/races не должны обходить holder check
  или позволять copied-proof-only удалённый DoS; exact порядок задаёт S2.
- **S2-D2:** local key/PoP, требуемая неэкспортируемость/clone resistance по S2
  и хранение без каждого-login prompt;
  сохранность pending context после возврата в bot; usable fresh proof после
  длительной ceremony; запрет alternative legacy login bypass и stolen bearer
  downgrade. Не устанавливать API01 новые optional fields молча.
- **S2-D3:** endpoints/DTO/state machine/expiry/error codes/cancel/reconcile,
  session TTL versus enrollment lifetime, logout versus forget/recovery epoch,
  replay/counters, restart/cleanup/retention и защита от code brute-force/DoS.
  В этом документе **нет** новых backend routes/storage/migration.
- **S3:** current authority, protected owner, admission/revoke/CAS и pending
  materialization, без новой роли, env resurrection и без изменения API139.
- **S4:** panel-to-bot help, тексты/focus/Back/safe areas и настоящие action
  counts; не добавлять постоянный верхний раздел/новые reply labels.
- **S5/chief:** свести предложенные delta IDs, проверить threat model, определить
  qualified clients и evidence matrix; получить независимый аудит полного
  контракта. S1 самостоятельно не присваивает READY_FOR_ENROLLMENT_CONTRACT_AUDIT.

Согласовать с S2 финальные параметры и action budget 6+I / 7+I плюс
платформенные/legal действия, UX-SCOPE-01 и scope-local recovery semantics. Если независимого bot channel/надёжного local key/прямого
проверенного origin нет, сохраняется gate; реализовывать слабый fallback нельзя.

## UX-09. Карта frozen требований и предлагаемая дельта

Все ссылки ниже — точные файлы frozen package, section/IDs указаны явно;
[машиночитаемая карта](S1_REQUIREMENT_MAP.json) содержит те же delta IDs.
«Предлагается» не заменяет frozen текст до интегрированного review/решения.

| Delta ID | Frozen file / section / IDs | Только предлагаемая дельта; что сохраняется |
|---|---|---|
| UX-D01 | [SPEC](../../../planning/ftl1-manual-acceptance-r1/SPEC.md), §N2 | Разделить одноразовую enrollment/new-device/recovery ceremony и one-reply daily. Подпись/bot binding/expiry/replay/два origins/no identity URL/fail-closed сохраняются |
| UX-D02 | [TELEGRAM_UX_CONTRACT](../../../planning/ftl1-manual-acceptance-r1/TELEGRAM_UX_CONTRACT.md), §7, TGA008/TGA009 | Первичная panel-to-private-bot code ceremony только по явному действию; постоянные labels/ряд 1/2 кнопок и отсутствие ежедневного второго клика неизменны; /miniapp не обязателен |
| UX-D03 | [USER_MINIAPP_UX_CONTRACT](../../../planning/ftl1-manual-acceptance-r1/USER_MINIAPP_UX_CONTRACT.md), Общие правила/U01/U02/U26/U35 | Вложенные public U01 enrollment/recovery states и forget в settings; U02 exact legal version/hash/отказ и пять пунктов U03 не меняются |
| UX-D04 | [ADMIN_MINIAPP_UX_CONTRACT](../../../planning/ftl1-manual-acceptance-r1/ADMIN_MINIAPP_UX_CONTRACT.md), Общие правила/A01/A02 | Отдельный admin enrollment gate в A01; A02–A84 требуют current ADMIN, не user bearer; не новые ranks/главные разделы |
| UX-D05 | [BACKEND_CONTRACTS](../../../planning/ftl1-manual-acceptance-r1/BACKEND_CONTRACTS.md), BC01 | Уточнить establishSession независимым holder binding/enrollment prerequisite; криптография/API — S2, текущие signature/replay/expiry/authority сохраняются |
| UX-D06 | [API_CONTRACTS](../../../planning/ftl1-manual-acceptance-r1/API_CONTRACTS.md), API01/API02/API03 | S2 должен явно спроектировать новую versioned enrollment/session boundary; не присваивать endpoints/IDs в UX. API02 read current state и API03 session revoke не становятся key deletion |
| UX-D07 | [DATA_MODEL](../../../planning/ftl1-manual-acceptance-r1/DATA_MODEL.md), DM01/DM02/DM05 | Key/enrollment lifecycle — отдельная design dependency, не новые users/wallet. Session lifetime не enrollment lifetime; current authority не cached key claim |
| UX-D08 | [ACCEPTANCE](../../../planning/ftl1-manual-acceptance-r1/ACCEPTANCE.md), AC02/AT-AUTH/AC05/AC07 | Добавить first/enrolled/recovery и action counts, copied-proof-before-consumption negatives; ежедневный второй шаг остаётся FAIL; no native PASS сейчас |
| UX-D09 | [TASKLIST](../../../planning/ftl1-manual-acceptance-r1/TASKLIST.md), R1-02/R1-05/R1-07 | Уточнить fresh first use versus enrolled session, не менять deps/status и scope уровней |
| UX-D10 | [ROADMAP](../../../planning/ftl1-manual-acceptance-r1/ROADMAP.md), R1-02.01–.05, R1-05.04/.05, R1-07.02/.05 | Новые lifecycle cases для программы проверки; signed onboarding без обязательного /start и исходные критерии isolation/revoke/persistence/Back остаются |
| UX-D11 | [LAUNCH_EXPERIMENT](../../../planning/ftl1-manual-acceptance-r1/LAUNCH_EXPERIMENT.md), «Порядок будущего исполнения», «Матрица и карточка результата», LX01–LX12 | Нужны новые отдельные enrollment/recovery cards; не переименовать historical research control в full LX PASS |

Никаких иных delta: финансы, юридические тексты, top-level меню, анимация, API139,
current server authority и frozen historical completion не меняются. Общий
интегрированный контракт имеет цель READY_FOR_ENROLLMENT_CONTRACT_AUDIT только
после сведения S1/S2/S3/S4/S5; реализация потребует следующего явного scope.

## UX-10. Проверка артефакта

Документационный diff: только этот Markdown и S1_REQUIREMENT_MAP.json. Проверки:
`python3 .github/check_docs.py`, `git diff --cached --check`, JSON parse,
совпадение delta IDs/источников/точных frozen section tokens, наличие всех
UX-A01–UX-A12 и чистый diff frozen/runtime/registry относительно BASE.
Classification: DOCUMENT_CONSISTENCY_ONLY. Runtime/PG/native/crypto tests NOT_RUN.
Самопроверка S1 не независимый аудит; публикация документа не authorization PASS.

Фактический результат документальных checks: 105 Markdown files PASS; 11 delta
rows и 12 negative/acceptance примеров согласованы с JSON; section tokens найдены;
все 11 ссылочных source files байт-в-байт равны frozen PR118. Daily invariant
1 tap/no per-login approval проверялся на c35b1c8; его прежние bot→app
budgets 8/9 больше не нормативны (DISCARDED). Supplemental checks проверяют panel→bot
budgets 6+I / 7+I плюс T/F/P/L, immutable tuple и final PoP.
Diff содержит только два разрешённых документа; runtime/frozen/registry не менялись.

Supplemental alignment: единственное нормативное направление PANEL → PRIVATE BOT;
code только в лично открытой панели, exact immutable tuple до Telegram confirmation,
final key-PoP до session, без unsolicited approval. Параметры кода/DTO/crypto —
финальный S2; UX-SCOPE-01 оставлен точным вопросом границ разрешённой ceremony.
