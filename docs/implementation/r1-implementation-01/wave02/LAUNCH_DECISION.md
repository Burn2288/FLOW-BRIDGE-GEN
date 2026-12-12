# S1 WAVE02 — решение о Telegram launch

`[Burn2288 #8 | MASTER #25 | AD-02] — Telegram launch decision — FUNCTIONAL_TEST`.

Статус: **DECISION_READY / IMPLEMENTATION_NOT_INCLUDED**. Это инженерный документ
для выбора эксперимента, не реализация авторизации и не изменение frozen UX.
BASE: `98a2f243959851557d2b1b209da95f21baae2415`, TREE
`f7570af4dff9334ca4fef32a29e52357ff03160b`; remote проверен 03.12.2026.
Владелец файла — существующий Stream 1; интеграция и внешние действия — chief.
Code22/25, strict isolated10/25, native0/12 сохраняются.

## 1. Что изменилось относительно первого исследования

[Recovery report](../CONTEXT_RECOVERY_20261203.md) и
[native-controls-20261203.json](../vds/evidence/native-closure/native-controls-20261203.json)
содержат реальные наблюдения Telegram Desktop 7.4.7.0 / SDK 9.6, связанные с
runtime `271fbfbc6fb312fac245b3fd4c859096b86cd0c2`, TREE
`8fd82be40a9de7651467cc097ddaebb1f2ad0270`:

| Контроль | Серверное evidence, UTC | Вывод для решения |
|---|---|---|
| Reply user | 11:01:17.540327; MISSING_SIGNED_INIT_DATA; session_created=false | Прямой reply observer не даёт proof на этом клиенте |
| Reply admin | 11:02:02.385811; MISSING_SIGNED_INIT_DATA; session_created=false | Второй origin не устраняет ограничение reply mode |
| Inline standard user A | 11:02:27.615858; session_created=true; standard_signature_and_replay_checks=true | Штатная user оболочка и session exchange работают с настоящим proof A |
| Inline standard admin A | 11:02:48.842413; session_created=true; current_admin/protected_owner=true | Штатная admin оболочка работает с отдельным scope/current authority |

Это опубликованное evidence chief, не новый native прогон Stream 1. Только A;
нет доказательства C/D isolation, B revoke, LX07 или reply one-click. Main app
по последнему read-only getMe не настроен (`has_main_web_app=false`); named apps
не исследованы. Предыдущий main-window tool gate снят в recovery session.

## 2. Сравнение вариантов

| Launch | Proof / состояние | Одно действие от видимой persistent reply-кнопки | Consent / дополнительные действия | Два origins / prerequisite |
|---|---|---|---|---|
| Reply KeyboardButton.web_app | WebAppInitData пуст по [T1]; фактически подтверждено обоими probes | Открывает simple WebView; текущую signed session не устанавливает | Prompt самого клиента учитывать в fresh run; sendData закрывает окно [T2] | Можно задать два HTTPS URL; это не добавляет identity |
| InlineKeyboardButton.web_app | Настоящие standard sessions A user/admin уже подтверждены; proof проверяет backend | Один tap по inline-кнопке, но это другая поверхность; frozen reply UX не выполнен | Первый запуск/продуктовые условия считать отдельно | Два прямых URL уже работают; Main/named регистрация для этого mode не нужна |
| Main Mini App | Signed mode — кандидат; qualified proof/session этого бота ещё не получены | Сам Main link не reply-кнопка; automatic reply→Main transition не проверен | Отсутствие prompt не обещается; отдельно проверить first/reopen | Один настроенный Main URL; Main user не даёт самостоятельный admin-origin entry [T3,T4] |
| Named direct Mini App | Отдельные app short_name и URLs; mode требует native квалификации | Сам direct link не reply; automatic переход — кандидат | inactive/hidden-link open confirmation; возможен write-access checkbox [T5] | Два named app одного существующего бота могут иметь разные destinations; нужны зарегистрированные short_name [T4,T5] |

`is_persistent` — запрос отображения клавиатуры, не механизм подписи [T6].
`openTelegramLink` открывает t.me deep link; современный клиент не обязан закрывать
исходный Mini App [T7]. Поэтому нельзя считать два окна одним seamless launch.
Официальная спецификация не доказывает, что автоматический переход без нового
жеста будет выполнен без prompt на каждом целевом клиенте.

## 3. Рекомендуемое решение и точные параметры

Рекомендация: **сохранить frozen UX; сначала проверить automatic reply→named
переход на двух отдельных named destinations одного существующего test bot**.
Это симметричный путь к двум origins без передачи proof между ними. Main user +
named admin — резервный сравнительный вариант, если Main покажет лучшую механику;
Main alone не решает два независимых входа. Inline оставить положительным
контролем. Не заменять reply на inline/menu/profile/direct link как принятый UX.

| Параметр | User | Admin |
|---|---|---|
| bot | Существующий bound test bot; BOT_USERNAME подтверждает chief локально | Тот же bot/token binding |
| Предлагаемый named short_name | `flowuser` | `flowadmin` |
| Название при регистрации | `Flow Bridge User` | `Flow Bridge Admin` |
| Destination URL | `https://flowgen.jcmir.ru/` | `https://admin.flowgen.jcmir.ru/` |
| Public deep link после подтверждения short_name | `https://t.me/BOT_USERNAME/flowuser` | `https://t.me/BOT_USERNAME/flowadmin` |
| Requested scope | `user` | `admin` |
| Session origin | `https://flowgen.jcmir.ru` | `https://admin.flowgen.jcmir.ru` |

Short names — предложения, не факт доступности/регистрации. Использовать только
реальные ссылки, возвращённые BotFather. Для минимального запуска `startapp` и
`mode` не нужны; если клиент требует startapp-marker, допустим публичный
`?startapp=wave02`, одинаковый для всех, без auth-смысла. Это не identity/nonce/token.
Никакого signed proof, user ID, bearer, cookie или секретного значения в URL.

Будущий bootstrap открывается своим reply web_app URL и ровно один раз автоматически
вызывает SDK `openTelegramLink` с allowlisted соответствующим named link. Не
вызывать sendData и не добавлять кнопку «продолжить». Не предполагать успех по
возврату SDK: только наблюдение целевого окна и серверная сессия. На целевом origin
новый Telegram proof проходит существующий verifier/login. Никаких relay proof,
междоменных login redirects, user→admin bearer upgrades или postMessage с токеном.
Дополнительно [T10] описывает запрет Mini App методов после перехода на другой
origin с автоматическим включением защиты 20.07.2026. Bootstrap вызывает SDK на
своём исходном origin, а named app открывает отдельный зарегистрированный URL;
проверить оба SDK-контекста на актуальном клиенте. Защиту через BotFather не
отключать; старый control SDK 9.6 не доказывает поведение новых клиентов.

## 4. Минимальные действия BotFather для оператора

**В этом commit они не выполняются.** Нужен владелец существующего test bot;
передавать account session/token/Telegram ID облачному потоку не требуется.
Chief сохраняет до изменения публичные URLs/short_name и признак Main для отката.
Новый бот, account или grant не создаются.

1. В официальном @BotFather открыть `/mybots`, выбрать ровно bound test bot.
   В текущем списке команд `/` проверить наличие `/newapp`; если команда доступна,
   запустить её и выбрать тот же bot. При иной текущей UI-схеме использовать
   эквивалентное управление Mini Apps. Не подменять это разделом Menu Button.
2. Создать named app с user title/URL/short_name из таблицы. Заполнить только
   обязательные description/photo (и demo, если реально запрошен): использовать
   утверждённые материалы текущего пакета. Сохранить возвращённую ссылку; проверить,
   что short_name и HTTPS destination совпали. При занятости имени зафиксировать
   фактически выданный short_name и обновить план перед bootstrap, не угадывать URL.
3. Повторить для admin title/URL/short_name. Публичная доступность app-ссылки не
   выдаёт ADMIN: сервер должен отказать неавторизованному actor.
4. Не запрашивать write access для эксперимента, если настройка предлагается;
   если Telegram всё равно показывает prompt, записать его и число действий.
   Не искать whitelist exemption и не подавлять consent.

Команда `/newapp` — практический entry point, требующий проверки в текущем
BotFather; она не подтверждена выполнением в этой среде. Официальный [T8]
называет живой список BotFather актуальным источником команд. Порядок полей и
названия кнопок могут меняться; mandatory assets нельзя выдумывать.

Резервный Main user: `/mybots` → bound bot → Bot Settings → Configure Mini App →
Enable Mini App; задать URL `https://flowgen.jcmir.ru/`, затем проверить итоговый
Main URL и `has_main_web_app=true`. Этот путь приведён в [T9]; [T3] подтверждает
конфигурацию Main через BotFather. Link: `https://t.me/BOT_USERNAME?startapp`.
Admin остаётся named. `/setmenubutton` не создаёт вторую Main app. При расхождении
live UI оператор фиксирует фактический путь до действия; за несуществующий шаг
не выдаётся успех. Никакие эти настройки не разрешают изменять frozen contracts.

## 5. Обязательные серверные и продуктовые границы

Текущие точки интеграции на BASE: [telegram.py](../../../../src/elevenbot/telegram.py)
114–119 (обычное text menu), 195–221 (owner-only expiring observer), 710–719
(launch gate); [native-probe.js](../../../../miniapp/frontend/native-probe.js)
1–25 (наблюдение без login). Automatic перехода в них нет.
[web.py](../../../../miniapp/backend/web.py) 29–52 проверяет HMAC/bot binding,
auth_date до 300s с допуском будущего 30s; 105–176 — login, admission, consent,
current authority, unique init_hash и session на 600s; 187–209 — повторные проверки.
[session_security.py](../../../../miniapp/backend/session_security.py) 18–45
связывает origin/scope и token hash. [admin.js](../../../../miniapp/frontend/admin.js)
214–239 использует отдельную admin session; user bearer не повышается.

User frontend сейчас использует legacy `initData` exchange, admin — R1
`launch_proof/requested_scope/origin`; менять их контракт в этом документе нельзя.
Новый signed mode должен пройти настоящий verifier с фактическим набором полей,
а не synthetic SDK injection. Один consumed proof не использовать для двух scopes.

Есть два разных consent: Telegram open/write permission и принятие продуктовых
условий. Backend 428 не создаёт identity/session и не consumes proof; user UI
показывает документы и кнопку принятия. У admin UI отдельного 428-consent сценария
сейчас нет. Для A с актуальным consent это не мешает control; новый actor требует
отдельной проверки, а не молчаливого принятия. Fresh first-login и repeat-login
измерять раздельно. Frozen UX не позволяет просто исключить prompts из числа
действий или автоматически принять условия.

[Frozen N2](../../../planning/ftl1-manual-acceptance-r1/SPEC.md) и
[launch acceptance](../../../planning/ftl1-manual-acceptance-r1/ACCEPTANCE.md)
остаются обязательными. [API139](../corrections/API139_V1.md) — revoke transport,
не login и не новая authority. Named/Main registration не закрывает LX07: первый
предъявитель скопированного валидного proof до consumption остаётся отдельной
ownership-binding проблемой Stream 2. Нельзя объявлять auth PASS лишь по подписи.

## 6. Минимальный native experiment для chief

Prerequisites: реальные зарегистрированные links/URLs; существующий A с current
authority/consent; exact deployed candidate SHA/TREE; test private/unpaid mode;
guarded expiring owner-only bootstrap, согласованный с владельцем его code files.
Этот документационный commit bootstrap не добавляет и deploy не выполняет.

| Шаг | Действие / артефакт | Критерий продолжения или остановки |
|---|---|---|
| E0 | Записать безопасный config receipt: bot binding verified, short_names/URLs, Main flag, runtime SHA/TREE, версии клиента/SDK | Никаких raw proofs, IDs, cookies, account screenshots в публичном artifact |
| E1 | A открывает каждый полный named link как положительный контроль; сервер и наблюдаемая standard shell подтверждают свой scope/origin | Это direct control с собственным action count, не reply PASS; при отсутствии proof/ошибке verifier остановить transition trial |
| E2 | Закрыть окна; из видимой persistent reply-клавиатуры A нажимает User один раз; bootstrap автоматически открывает named User | Считать все launch/open/write prompts и жесты; no new gesture плюс правильная session — только успешный owner transition, ещё не вся LX01 |
| E3 | Повторить для Admin, затем закрыть и повторно открыть каждую поверхность | Нужны новая пригодная подпись/session, current ADMIN; no token transfer, loops или ручное «продолжить» |
| E4 | Для fresh consent state отдельно записать Telegram prompts и продуктовые 428/accept; повторить доступные Android/Desktop, iOS при наличии | Не сбрасывать account/consent A ради эксперимента; дополнительные подтверждённые actors подключает chief при необходимости |
| E5 | Обычный browser/copied public link; user token на admin origin; повтор consumed proof; дальнейшие C/D pre-consumption copy и B revoke совместно с S2/S3 | Public URL не переносит чужую identity; отсутствие текущей authority — отказ; LX07 без отдельного доказательства остаётся открыт |

На каждый запуск: case/correlation, UTC, SHA/TREE, client version, action count
(первый reply tap и все последующие подтверждения отдельно), launch mode chain,
окна/Back/закрытие, конечный origin/scope, signature_valid/session_created и
server authority result. Только whitelist telemetry и обезличенный receipt.
SDK-reported platform сам по себе не доказывает native действие.

Если autotransition требует дополнительного клика/prompt, не работает или оставляет
неуправляемый цикл окон: сохранить воспроизведение/клиент/официальное правило,
остановить этот вариант. Вывод ограничен исследованным mode/client; это не
доказательство невозможности всех one-click протоколов. Оператор возвращает
прежнюю конфигурацию/guarded controls по сохранённому receipt через chief.

## 7. Решение владельца после E1–E4

| Результат | Допустимое дальнейшее решение | Влияние на frozen UX |
|---|---|---|
| Automatic named переход без extra gesture на обоих origins | Продолжить qualification signatures/ownership/current authority и LX | Требование сохраняется; PASS только после всех его доказательств |
| Named prompt, Main user проходит без extra gesture | Проверить Main user + named admin; admin blocker остаётся | Нельзя объявить обе поверхности выполненными |
| Переход требует дополнительного жеста | Документировать конкретный platform blocker; предложить владельцу inline/menu/direct альтернативу | Альтернатива требует явного изменения требования; этот commit её не утверждает |
| Подпись есть, LX07/authority/isolation не доказаны | Продолжить профильную работу, защищённые paths остаются fail-closed | UX успех не равен auth acceptance |

## 8. Первоисточники и проверка документа

Официальные страницы прочитаны 03.12.2026; опубликованные правила и локальные
наблюдения разделены выше. Прямых цитат нет.

- [T1 — WebAppInitData](https://core.telegram.org/bots/webapps#webappinitdata).
- [T2 — Keyboard Button client protocol](https://core.telegram.org/api/bots/webapps#keyboard-button-mini-apps).
- [T3 — Main Mini Apps](https://core.telegram.org/api/bots/webapps#main-mini-apps).
- [T4 — Main/direct link syntax](https://core.telegram.org/api/links#main-mini-app-links).
- [T5 — Named app resolution/consent](https://core.telegram.org/api/bots/webapps#direct-link-mini-apps).
- [T6 — ReplyKeyboardMarkup](https://core.telegram.org/bots/api#replykeyboardmarkup).
- [T7 — openTelegramLink event](https://core.telegram.org/api/web-events#web-app-open-tg-link).
- [T8 — BotFather commands/current UI](https://core.telegram.org/bots/features#botfather).
- [T9 — Configure Mini App path, November 17 2024](https://core.telegram.org/bots/api-changelog#november-17-2024).
- [T10 — Mini App origin protection, July 14 2026](https://core.telegram.org/bots/api-changelog#july-14-2026).

Целевые проверки: `git diff --cached --check`, `python3 .github/check_docs.py`,
сопоставление четырёх control cases с исходным JSON, allowlist единственного
изменённого файла и неизменность frozen/acceptance файлов относительно BASE.
Новые runtime/PG тесты для документационного diff не нужны; native experiment
здесь NOT_RUN. Самопроверка не является независимым аудитом.
