# S1 WAVE02 — default-disabled research transition

`[Burn2288 #8 | MASTER #25 | AD-02] — Research transition — FUNCTIONAL_TEST`.

Status: **HELPER_READY / NOT_INTEGRATED / LINKS_GATE**. Отдельный второй commit
поверх `19fd4733d6cc1073b6ed3890b777536d7cce45ec`, исходный BASE
`98a2f243959851557d2b1b209da95f21baae2415` / TREE
`f7570af4dff9334ca4fef32a29e52357ff03160b`.
Реализация ограничена публичным переходом по заранее подтверждённой ссылке;
новый auth/ownership protocol не вводится. Code22/25, strict10/25, native0/12
сохранены; native experiment **NOT_RUN**, LX07 открыт.

## Что передаётся chief

- [launch_transition.py](../../../../miniapp/backend/launch_transition.py):
  `register_launch_transition(app, cfg, *, environ=None) -> bool`.
- [launch-transition.html](../../../../miniapp/frontend/launch-transition.html) и
  [launch-transition.js](../../../../miniapp/frontend/launch-transition.js): одна
  попытка SDK-перехода на scope-matched public named link, без login/fallback.
- [Python tests](../../../../tests/test_wave02_launch_transition.py) и
  [Node tests](../../../../miniapp/frontend/tests/launch-transition.spec.cjs).

`web.py`, `config.py`, `telegram.py`, workflows, migrations, auth contracts и
acceptance register не изменены. Установка helper не включает маршруты в продукте:
его ещё никто не вызывает. Вызывающий код интегрирует только chief после S2/S4.

## Integration contract

Внутри существующего `create_app`, после создания `app` и до freeze/startup:

```python
from .launch_transition import register_launch_transition
transition_registered = register_launch_transition(app, cfg)
```

Это инструкция для будущего diff chief, не код подключения в текущем commit.
`False` означает gate/неактивную конфигурацию и **ноль новых routes**; `True` —
зарегистрирован ограниченный research surface. Не трактовать bool как факт
Telegram login или operator authorization. Helper не использует pool/token/ID,
не создаёт сессий/identities/ролей, не вызывает Bot API и не журналирует запросы.
Открыть публичную страницу может любой посетитель; доступа к данным это не даёт.
Ограничение выдачи research reply controls существующему A и current authority
остаётся обязанностью chief/S4; helper не имитирует эту проверку.

Регистрация требует одновременно:

| Вход | Точное условие |
|---|---|
| `R1_LAUNCH_TRANSITION_ENABLED` | Ровно `true`; отсутствует по умолчанию |
| `R1_LAUNCH_TRANSITION_LINKS_CONFIRMED` | Ровно `true`, только после receipt от оператора о фактических двух named apps |
| `R1_LAUNCH_TRANSITION_UNTIL` | Unix UTC seconds, будущее не более 86400s на момент регистрации |
| `R1_LAUNCH_TRANSITION_USER_LINK` | Реальная полная `https://t.me/CONFIGURED_BOT/ACTUAL_USER_SHORT_NAME` |
| `R1_LAUNCH_TRANSITION_ADMIN_LINK` | Реальная полная `https://t.me/CONFIGURED_BOT/ACTUAL_ADMIN_SHORT_NAME`; отличается от user link |
| `cfg.bot_username` | Явное имя bound bot без `@`; точное совпадение с bot segment обеих ссылок |
| Profile | `cfg.access_mode == 'private'`, `generation_enabled is False`, `payments_enabled is False` |

Шаблоны в таблице не являются рабочей конфигурацией. Default short names/links
нет; `flowuser/flowadmin` из [решения](LAUNCH_DECISION.md) не подставляются.
Подтверждения оператора ещё нет — **не задавать flags и не включать live**.
Helper способен проверить синтаксис/bot binding, но не существование app или
настройки BotFather; `LINKS_CONFIRMED` — утверждение локального chief по receipt,
а не независимая проверка платформы. Не переносить private материалы в облако.

Destination допускает только HTTPS, exact `t.me`, без port/userinfo, два path
segments (настроенный bot и буквенно-цифровой/underscore short name с первой
буквой), без завершающего slash/query/fragment/escape/whitespace. Только Main
link, `?startapp`, `?mode`, redirects и произвольные HTTP destinations отвергаются.
Одинаковые links, включая разницу только регистра, также отвергаются.

Environment snapshot фиксируется при вызове; изменение flags/links требует
пересоздания приложения, не reload сторонней страницы. Private/unpaid profile и
wall-clock/monotonic deadline проверяются снова на каждом запросе. Clock rollback
не продлевает исходное окно. Для немедленной ручной остановки chief отключает
flag и пересоздаёт приложение; истечение срока само блокирует все handler paths.

## Зарегистрированные paths и payload

| Method/path | Назначение |
|---|---|
| GET/HEAD `/_native/transition/user` | User bootstrap только на user origin |
| GET/HEAD `/_native/transition/admin` | Admin bootstrap только на admin origin |
| GET/HEAD `/_native/transition/{user|admin}/config` | JSON: `scope`, `origin`, `destination`, `valid_for_ms` |
| GET/HEAD `/_native/transition.js` | Общий static script на одном из двух согласованных origins |

Host/Origin/Sec-Fetch-Site проверяет существующий `request_scope`; URL scope должен
совпасть с host-derived scope. Как у существующего transport guard, Origin на GET
может отсутствовать, но чужой Origin запрещён. Query/body на GET/HEAD — 400,
cross-origin/cross-scope — 403, закрытое окно — 404; POST не регистрируется (405).
Не передавать proof ни в body, ни в URL. Корректный config содержит только публичную
ссылку и остаток окна. Set-Cookie/Location/credentials/session payload отсутствуют.
Ответы handler имеют no-store/no-referrer/nosniff и ограниченный CSP; штатный
app middleware остаётся обязательным для всего приложения. Включённые research
routes временно расширяют inventory; точный default inventory остаётся прежним.

Script разрешён только на exact scoped page origin/path, без search; читает
конфигурацию GET со своего origin с `credentials: omit`, `redirect: error`,
`cache: no-store` и timeout 5s. Проверяет closed payload, scope/origin и срок,
вычитая полное время запроса. Затем делает одну попытку `openTelegramLink`.
Document-level guard предотвращает повтор при повторной загрузке script в том же
document. Reload — новое открытие страницы, которое следует учитывать как новое
действие; междокументное browser storage для этого эксперимента не используется.
URL fragment принадлежит Telegram SDK transport: helper его не читает,
не разбирает, не пересылает и не принимает как собственный proof/destination.
Не отклонять Telegram launch только за наличие служебного fragment.

Нет чтения `initData`/`initDataUnsafe`, sendData, токенов, cookie/sessionStorage,
нового login, клиентских redirects, кнопки «продолжить», retries или loops.
Ошибка запроса/SDK/expiry отображает остановку; успешный вызов SDK сообщает только
о попытке, не подтверждает launch/session/seamless. Исходное окно автоматически
не закрывается, чтобы не отменить запрос и не замаскировать наблюдаемую механику.

## Native qualification после снятия links gate

Использовать E0–E5 из [LAUNCH_DECISION](LAUNCH_DECISION.md). Chief включает helper
на exact deployed SHA/TREE, ограничивает existing reply controls A и направляет
User/Admin на соответствующие scoped paths. Сначала прямые named controls, затем
один reply tap, все native prompts/окна/действия и повторное открытие. Не переносить
proof между origins: целевой app сам получает новый proof и использует прежний
session verifier/current authority. Это также требует профильной работы S2/LX07.

Существующие native reply probes показали MISSING_SIGNED_INIT_DATA; successful
inline standard sessions A — положительный контроль backend, не результат этого
helper. Обычный браузер с публичной страницей не получает identity; наличие SDK
тоже не authentication. Метод может требовать нового жеста/consent или открыть
второе окно. SDK origin protection не отключается. Никакой из этих исходов не
разрешает объявить frozen one-click PASS либо заменить UX самостоятельно.

## Целевые проверки

```sh
/tmp/wave02-s1-venv/bin/python -m pytest -q tests/test_wave02_launch_transition.py
# Regression run also included tests/test_native_launch_probe.py and
# miniapp/tests/test_session_security.py with the same interpreter.
node --test miniapp/frontend/tests/launch-transition.spec.cjs
python3 .github/check_docs.py
git diff --check
```

Python использует synthetic cfg/links/clock и aiohttp loopback TestServer, без PG
и без внешнего Telegram. Node VM использует synthetic SDK/fetch; это не browser
или native evidence. Проверяются отсутствие routes по умолчанию/неверному profile,
expiry после регистрации, неверные origins/scopes, credentials/query/fragment в
destination, отсутствие proof reflection, одноразовая попытка и честные ошибки.
Runtime integration, BotFather, VDS/native и multi-actor tests здесь NOT_RUN.
Обязательные checks интегрированного SHA и независимая приёмка остаются за chief.

Локальный результат: новый helper **58 PASS**; вместе с существующими observer и
session regressions **77 PASS**, 2 существующих aiohttp NotAppKeyWarning.
Node VM **24 PASS**, skipped/cancelled/failed 0. Markdown links **95 files PASS**,
`git diff --cached --check` PASS. Эти результаты относятся к исходникам второго
commit этой ветки; SHA/TREE фиксируются Git commit и отчётом публикации, а не
выдаются за runtime/deployed SHA. PostgreSQL не использовался, PG/native tests
не запускались; никаких native PASS из этих synthetic checks не следует.
