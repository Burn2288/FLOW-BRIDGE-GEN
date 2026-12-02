# Административный Mini App — экранный контракт S2

## DOC-OWNER-CLOSURE-04 — действующая дельта, 02.12.2026

Текущий статус: **READY_FOR_DOCUMENTATION_FREEZE_AUDIT**, только `FUNCTIONAL_TEST`; это подготовка к независимому аудиту, не окончательный freeze. [Распоряжение владельца](sources/DOC_OWNER_CLOSURE_04.md) утверждает продуктовые R1-D01–R1-D09 (9/9); рекомендованные технические параметры согласованы главным аудитором только в делегированных пределах. Точная классификация каждой записи, включая AS_IS и составные условия, — [DECISION_PARAMETERS.json](DECISION_PARAMETERS.json); основания — [DECISIONS](DECISIONS.md). Утверждение продуктовой группы не означает закрытия всех её технических условий.

Исторические `PROPOSED`, `RECOMMENDED_PENDING_OWNER_APPROVAL`, «не утверждено», «до решения» и списки открытых рекомендаций в сохранённом тексте DOC-DEEPENING-02 / DOC-FINALIZATION-03 ниже описывают статус **до** этого распоряжения. Они сохранены для истории и не являются текущими воротами повторного утверждения уже согласованных решений. Неизменённые предметные контракты сохраняют силу как критерии будущей реализации; текущие исключения и уточнения указаны в этой дельте и реестре параметров.

Внешние факты не подтверждены: точный Telegram ID Global_admin, приватные roster/тестовые group/topic IDs, реальные FX/тарифы и секреты, фактическое размещение/восстановление ключей, VDS/DNS/HTTPS и native launch. Архитектура двух доменов утверждена, безопасный однокликовый вход не доказан: `LAUNCH_EXPERIMENT=PREPARED_NOT_RUN`. Новые коммерческие/юридические решения, отсутствующие в распоряжении, не согласуются под видом технических параметров. Реализация, merge, VDS и внешние операции отдельно не разрешены: `IMPLEMENTATION_AUTHORIZED=NO`, `MERGE_AUTHORIZED=NO`, `VDS_MODIFICATION_AUTHORIZED=NO`, `LAUNCH_EXPERIMENT_AUTHORIZED=NO`. Исторические 81/81 не изменены; runtime PASS не заявляется.

Начальная ставка5%, максимум100000 для одной ручной операции, cooldown5мин и вложения до3×5МиБ утверждены владельцем; UI наследует согласованные технические границы реестра. A79 читает current status через API133; при closed отправка нового сообщения (API104) недоступна. Отдельная подтверждённая команда «Повторно открыть» вызывает API132 status=open с текущими authority/revision/reason; только после durable success и обновления карточки можно отправить ответ. Ответ не совмещается с reopen и не выполняет его автоматически.

Адресная приёмка: [AC22 / F03-S3-007](ACCEPTANCE.md#doc-owner-closure-04-ac22--f03-s3-007), AC24 и AT-RECOVERY; машинный lifecycle ticket в [DOMAIN_LIFECYCLES.json](DOMAIN_LIFECYCLES.json). Проверяются bot/user-app/admin/API, stale composer, гонка close/send, отказ без записи/доставки, отдельный ADMIN reopen с CAS и последующий ответ. Это критерии будущего прогона, `NOT_RUN`.

## Сохранённый контракт и история DOC-FINALIZATION-03

Статус: **PROPOSED_FOR_OWNER_REVIEW**, только FUNCTIONAL_TEST. Это проект экранного контракта DOC-FINALIZATION-03 на baseline HEAD `648f1833aa91922040bb6a685bdaf57165c8206f`, а не описание готового приложения. Реализация, миграции, эксперимент, VDS и отправки не выполнялись. **LAUNCH_EXPERIMENT = PREPARED_NOT_RUN**; однокликовая авторизация не доказана. Девять R1-D01–R1-D09 в [DECISIONS](DECISIONS.md) сохраняют статус **RECOMMENDED_PENDING_OWNER_APPROVAL**.

Основание: [требования владельца](sources/OWNER_REQUIREMENTS.md), [SPEC](SPEC.md), [оригинальный визуальный референс](ADMIN_PANEL_REFERENCE.webp), [матрица фактов](GAP_MATRIX.md). Референс просмотрен как изображение; используются его тёмно-синяя композиция, светлая типографика, голубо-фиолетовые обводки и мягкое свечение. Чужие имя, числа, проценты и опечатки не переносятся. Любые макеты здесь — **ДЕМОНСТРАЦИЯ**, без фактических метрик и доказательств работы.

Экранные ID — стабильные ссылки документации, а не новые сущности БД или HTTP endpoints. Предлагаемые пути браузера ниже являются UI-навигацией; точные серверные методы и DTO принадлежат [API_CONTRACTS](API_CONTRACTS.md), операции — [BACKEND_CONTRACTS](BACKEND_CONTRACTS.md), поля и lifecycle — [DATA_MODEL](DATA_MODEL.md). Не создавать второй аккаунт, кошелёк, каталог или систему работ. Внутренний account ID — UUID; внешний Telegram user ID — положительный int64, передаваемый в JSON строкой без потери точности; это разные поля. Group chat ID — отдельный знаковый int64, topic ID — отдельный положительный идентификатор. Username — лишь текущая поисковая подсказка, не authority.

## Общие правила реестра

Ровно **84 экрана A01–A84**, включая именованные drawer/modal шаги подтверждения. Это детализация существующих функций 4.1–4.6, не 84 новые функции. Формы с одинаковым назначением для create/edit используют один ID и режим; confirm/receipt в A71 — один последовательный экран одной операции. Отдельных произвольных feature ID не вводится. Предлагаемый UI deep-link = `/admin/screens/Axx` с непрозрачным entity ID и режимом; это не существующий HTTP route. Origin отдельный, рекомендуемый `https://admin.flowgen.jcmir.ru/`, ещё зависит от R1-D02 и launch gate. Внутренние ссылки не содержат секретов/launch proof.

Для всех A02–A84 обязательны проверенная admin session отдельного scope, актуальная ADMIN authority из БД на каждом чтении/мутации и actor в audit. Все админы имеют одинаковые рабочие права. Global_admin отличается только защитой снятия роли; нельзя реализовать ранги в UI. A01 показывает только публичную оболочку. Stale/revoked session очищает admin cache и отправляет в A01; обычный пользователь не получает данные даже прямым URL. Защита target, audit, CAS и idempotency выполняются сервером, а не disabled кнопкой.

**На каждом экране обязательны состояния:** loading — skeleton без вымышленных результатов; empty — конкретное отсутствие записей с доступным созданием; ready — серверная revision и дата; success — только durable response; error — safe code + retry чтения; disabled — причина gate и Back. Pending mutation показывает busy и запрещает повтор. Неизвестный исход confirm проверяется тем же idempotency key. 409/stale требует обновить preview, 403 немедленно закрывает данные, 401 требует поддерживаемый вход, 503 не подставляет «успешно». Все destructive/publish/manual/send операции имеют review и явный confirm; preview никогда не равно publish/send.

**На каждом экране обязательна адаптивность:** 320–430 CSS px одна колонка, 16 px поля (12 px на 320), controls≥44 px, таблицы превращаются в карточки с подписями. Desktop до 1120 px, формы до 640 px, grid двух колонок для overview; операции подтверждения линейны. Drawer на телефоне занимает доступный viewport с sticky actions над safe area; Desktop modal до 640 px. Никакого горизонтального скролла или маленьких кнопок «только иконка». Back возвращает указанный parent/источник с фильтром/cursor; несохранённый draft требует «Сохранить / Покинуть / Остаться». [DESIGN_SYSTEM](DESIGN_SYSTEM.md) применяется ко всем строкам.

Обозначения BC — единые сервисы [BACKEND_CONTRACTS](BACKEND_CONTRACTS.md): BC01 identity/session, BC02 admins, BC03 admission, BC04 catalogue/capabilities, BC05 providers/routes, BC06 quote/pricing, BC09 statistics, BC10 segments, BC11 campaigns, BC12 gateways/topups, BC13 manual credit, BC14 referrals, BC15 legal, BC16 support/ban, BC17 notifications, BC18 settings/audit. Точные методы/схемы и типы не дублируются: [API](API_CONTRACTS.md), [данные](DATA_MODEL.md).

Для draft-редакторов A19/A28/A40/A51/A54/A58/A61/A67/A75 различаются локальные изменения, сохранённый серверный draft и immutable preview. «Отменить изменения» сбрасывает только локальную форму; «Удалить черновик» с подтверждением требует отдельного typed API и не подменяется local reset. В A58/A61/A67 используется только локальная форма и server preview с TTL; «Сохранить» означает сохранить локальные изменения, не durable серверный draft. Persisted configuration появляется лишь после существующего confirm/publish. Typed удаление сохранённых draft: API134 A19/A28; API135 A40; API136 A51; API137 A54; API138 A75. Удаление draft не удаляет published version, jobs, ledger, campaigns или audit. При отсутствии собственного draft действие недоступно; при конфликте revisions — обновление и review. Published сущности не удаляются физически: используются disable/archive либо новая версия/rollback по предметному контракту. В списке draft показываются unsaved/сохранён/time/revision, редактирование не публикует автоматически. Копирование исторической кампании создаёт новый draft и новый ID, а не изменяет историю.

## Реестр

| ID / экран | Раздел владельца / родитель | Назначение, компоновка и поля | Кнопки, действия, следующий экран | Источник | Специальные ограничения, validation и states |
|---|---|---|---|---|---|
| A01 — Оболочка и вход | 4.0; — | Проверка отдельной admin session; бренд, без закрытых данных | Повторить вход; после проверки → A02 | BC01 | Невалидный proof/не ADMIN — отказ без статистики |
| A02 — Главная | 4.0; A01 | FLOW BRIDGE, реальный статус, бейдж «Администратор», настройки; большая статистика и пять разделов | Статистика → A14; Администраторы → A03; Рассылки и опросы → A17; Настройки ИИ и API → A37; Пополнение баланса → A63; Общие настройки → A73 | BC09/18 | Статус unknown не зелёный; недоступный агрегат не 0 |
| A03 — Администраторы и тестировщики | 4.1; A02 | Две карточки состава и общий переход к аудиту | Администраторы → A04; Тестировщики → A09; История → A13 | BC02/03 | Допуск не равен роли |
| A04 — Список администраторов | 4.1; A03 | Telegram ID, имя/username, статус, дата/actor добавления; поиск/cursor | Добавить → A05; Открыть → A07; История → A13 | BC02 | Global_admin marked/protected без кнопки revoke; empty не теряет protected owner |
| A05 — Добавление администратора | 4.1; A04 | Положительный Telegram ID, обязательное основание, найденный профиль или неизвестный | Проверить → A06; Отмена → A04 | BC02 | ID int64 строкой; duplicate/invalid отказ; не начавшему чат доставка не обещается |
| A06 — Подтверждение назначения | 4.1; A05 | Target ID/UUID, действующая роль, полный равный набор прав, reason | Назначить → A07; Назад → A05 | BC02 | Актуальная authority/CAS/idempotency; нет повышения по username без подтверждения ID |
| A07 — Карточка администратора | 4.1; A04 | ID, известный профиль, added_by/date, защита Global_admin, audit | Отозвать → A08 если обычный; История → A13; Назад → A04 | BC02 | Все админы равны по рабочим правам; protected flag не редактируется |
| A08 — Подтверждение отзыва | 4.1; A07 | Target, reason, предупреждение о немедленном отзыве; для себя потеря текущей сессии | Отозвать → A04 либо A01 для себя; Отмена → A07 | BC02 | Global_admin запрещён сервером; удаление доступа не удаляет аккаунт/баланс |
| A09 — Список тестировщиков | 4.1; A03 | ID, имя/username, status, added_by/date; поиск/пагинация; private/public policy | Добавить → A10; Открыть → A11; История → A13 | BC03 | Tester не ADMIN; DB изменение без env/redeploy |
| A10 — Добавление тестировщика | 4.1; A09 | Telegram ID, reason; шаг preview однозначного target | Проверить; Подтвердить добавление → A11; Отмена → A09 | BC03 | Дубликаты/невалидный ID; unknown ID допустим как pre-admission без обещания доставки |
| A11 — Карточка тестировщика | 4.1; A09 | Target, текущий допуск, источник/дата, audit | Исключить → A12; Назад → A09 | BC03 | Удаление membership не удаляет историю работ/денег |
| A12 — Подтверждение исключения | 4.1; A11 | Target/reason и эффект на защищённые операции | Исключить → A09; Отмена → A11 | BC03 | Recheck admission на сервере; old sessions не обходят revoke |
| A13 — История ролей и допуска | 4.1; A03/A04/A09 | Пагинация actor/target/time/before/after/reason; фильтр entity | Открыть безопасный audit detail; Назад → источник | BC18 | Не редактируемый audit; история прав не выдаёт действующих полномочий |
| A14 — Статистика | 4.2; A02 | Период, timezone, last updated; аудитория, consent, active, paid; daily chart | Применить фильтр; Метрики → A15; Разрезы → A16; Назад → A02 | BC09 | Рекомендуемые 24ч/7д/30д/всё время; bounded aggregates; нулевая база → н/д |
| A15 — Определения метрик | 4.2; A14 | Точное значение unique audience/current consent/meaningful/paid, тестовые отдельно | Вернуться → A14 | BC09 | Не выдавать polling/healthchecks за active, manual за paid |
| A16 — Разрезы статистики | 4.2; A14 | Bot/miniapp/union, тип/модель/status jobs; пополнения по валютам; errors/reachability | Сменить разрез/период; Назад → A14 | BC09 | Не складывать валюты и unique по каналам; неизвестное ≠ 0 |
| A17 — Рассылки и опросы | 4.3; A02 | Две карточки кампаний и общая история | Опросы → A18; Рассылки → A27; История → A36 | BC11 | Только разрешённая тестовая аудитория до отдельного разрешения |
| A18 — Опросы: список | 4.3а; A17 | Draft/running/stopped/completed; вопрос, actor, дата, delivery summary; cursor | Создать → A19; Открыть draft → A19; Результат → A24 | BC11 | Пусто → создать; реальная отправка не следует из создания draft |
| A19 — Черновик опроса | 4.3а; A18 | Название, вопрос, ordered options, single/multiple, обычный poll, nonanonymous warning | Сохранить; Аудитория → A20; Назад → A18 | BC11 | Длины/count по текущему Telegram API; для персональных фильтров только неанонимный |
| A20 — Аудитория опроса | 4.3а; A19 | Consent/eligible paid/past polls+options; явный ALL/ANY; mandatory exclusions | Оценить; Далее → A21; Назад → A19 | BC10 | Уникальные count/exclusions/revision, без сырого полного списка и потери mandatory gates |
| A21 — Предпросмотр опроса | 4.3а; A20 | Вопрос/варианты как в Telegram, immutable draft revision и оценка аудитории | Отправить себе тест; Продолжить → A22; Изменить → A19 | BC11 | Тест себе отдельная команда; preview не означает реальную доставку аудитории |
| A22 — Подтверждение запуска опроса | 4.3а; A21 | Автор, версия, фильтр, unique count, privacy warning и границы разрешения | Запустить → A23; Отмена → A21 | BC11 | Recheck current authority + snapshot; устаревшая оценка требует пересмотра |
| A23 — Доставка опроса | 4.3а; A22 | Queued/accepted/failed/unreachable/unknown по реальным delivery; прогресс | Остановить будущие отправки с подтверждением; Результаты → A24; Назад → A18 | BC11 | Один recipient один раз; unknown не retry вслепую; stop не отзывает доставленное |
| A24 — Результаты опроса | 4.3а; A18/A23 | Вопрос, автор, фильтр, даты; unique voters, участие от delivered, option chart и динамика | Ответы/изменения → A25; Выбрать для новой кампании → A26; Копировать draft → A19 | BC11 | Multi-answer сумма долей >100% допустима; реальные poll_answer и denominator |
| A25 — История ответов опроса | 4.3а; A24 | Последний выбор, изменения/отзыв/закрытие; option mapping/version; пагинация | Фильтр по ответу; Назад → A24 | BC11 | Anonymous aggregate не становится персональным сегментом; PII минимум |
| A26 — Сегмент старого опроса | 4.3а/б; A24 | Poll IDs/options и ALL/ANY, current consent/admission/reachability; preview count | Новый опрос → A20; Новая рассылка → A30; Назад → A24 | BC10 | Не копировать старый список без новых исключений; изменение ответа учитывается по контракту snapshot |
| A27 — Рассылки: список | 4.3б; A17 | Черновики/кампании, title/date/actor/state; cursor | Создать → A28; Черновик → A28; Результат → A34 | BC11 | Нет read receipt; список не придумывает охват |
| A28 — Черновик рассылки | 4.3б; A27 | Название, безопасный текст/форматирование, фото/видео/альбом, captions | Сохранить; Кнопки → A29; Аудитория → A30; Назад → A27 | BC11 | Без HTML/JS; MIME/размер/count/длины по Telegram contract; owned media |
| A29 — Редактор кнопок рассылки | 4.3б; A28 | Ряды, текст, URL/разрешённое действие, primary/success/danger/default | Добавить/удалить/упорядочить; Preview; Готово → A28 | BC11 | URL allowlist/no open redirect; opaque click ID; альбом требует отдельного сообщения с keyboard |
| A30 — Аудитория рассылки | 4.3б; A28/A26 | Вся согласившаяся база либо прошлые polls/options; ALL/ANY, unique/exclusions | Оценить; Далее → A31; Назад → A28 | BC10 | Mandatory gates неизменны; повторный адресат дедуплицируется |
| A31 — Предпросмотр рассылки | 4.3б; A30 | Точный текст, media/captions/кнопки; альбом и companion как отдельные этапы | Отправить себе тест; Подтвердить → A32; Изменить → A28 | BC11 | Partial companion failure виден; test-send не реальная массовая кампания |
| A32 — Подтверждение рассылки | 4.3б; A31 | Версия контента, снимок аудитории, unique count, actor, предупреждение | Запустить → A33; Отмена → A31 | BC11 | До разрешения массовые отправки запрещены; двойной confirm возвращает тот же campaign |
| A33 — Доставка рассылки | 4.3б; A32 | Очередь/этапы media+companion; accepted/failed/unknown/unreachable; RetryAfter | Остановить будущие отправки с подтверждением; Аналитика → A34; Назад → A27 | BC11 | Bounded retries, restart без повторов; accepted не прочитано |
| A34 — Аналитика рассылки | 4.3б; A27/A33 | Автор/версия/фильтр/даты; delivered API-accepted, errors, CTR, total/unique clicks; blocks окно | Клики → A35; Копировать draft → A28; История → A36 | BC11 | CTR denominator delivered; 24ч/7д blocks observations без причинности; неизвестное отдельно |
| A35 — Аналитика кнопок | 4.3б; A34 | По кнопке total/unique attributed clicks, окно и ограничения измерения | Фильтр; Назад → A34 | BC11 | Нет user IDs в URL; неизвестные clicks не нули; открытия сообщения не считаются |
| A36 — Общая история кампаний | 4.3; A17/A34 | Пагинация poll/broadcast, версия, actor, state, дата и итог | Открыть → A24/A34; Копировать → A19/A28; Назад → A17 | BC11 | Сохранить исторические content/filter/answers, не переписывать копией draft |
| A37 — Настройки ИИ и API | 4.4; A02 | Подключённые, Добавить, студии, модели/маршруты, тарифы, referral, legal | API → A38/A40; Студии → A48; Модели → A49; Маршруты → A53; Наценки → A57; Рефералы → A60; Документы → A74 | BC04/05/06/14/15 | Наличие кнопки не подтверждает интеграцию |
| A38 — Подключённые API | 4.4.1; A37 | Provider name/adapter/state, last check, capabilities/models; balance+currency+timestamp | Добавить → A40; Открыть → A39 | BC05 | Unsupported/stale/unavailable balance ≠ 0; ключи только маска |
| A39 — Карточка агрегатора | 4.4.1; A38 | Stable ID, adapter/version, status, supported ops, models, balance и last check; masked secret reference | Read-only check; Обновить каталог; Draft → A40; Secret → A41; Disable/archive → A46; История → A47 | BC05 | Read-only probe не платная генерация; disable сохраняет jobs/history |
| A40 — Черновик подключения API | 4.4.1; A38/A39 | Имя, template sync JSON/async create-poll/multipart, HTTPS base URL, auth kind, secret ref | Сохранить; Secret → A41; Операции → A42; Validate → A43 | BC05 | Декларативная схема без исполняемого кода; host/SSRF/размеры/timeout проверяются сервером |
| A41 — Секрет подключения | 4.4.1; A40/A39 | Write-only secret input, auth header kind, существующая маска/reference | Сохранить или заменить с подтверждением; Отмена → источник | BC05 | После записи plaintext не возвращается; не autofill/log/URL; secret storage D09 pending |
| A42 — Маппинг операций API | 4.4.1; A40 | Каталог/баланс endpoints+ID/name/currency maps; operation method/path/input JSON или multipart; result/error/cost mapping; async status/poll limits | Добавить/изменить операцию; Сохранить → A40; Validate → A43 | BC05 | Только разрешённые methods/schema/maps; нет arbitrary template execution; unsupported endpoint явно |
| A43 — Валидация API-шаблона | 4.4.1; A40/A42 | Ошибки schema по полям, egress checks, diff версии | Исправить → A40; Безопасный preview → A44 | BC05 | Ошибка блокирует publish; неизвестный протокол требует адаптера, не обещания «любой API» |
| A44 — Read-only preview и fixture | 4.4.1; A43 | Masked request/response, catalogue/balance sample, fixture validation summary без секретов | Проверить read-only; Проверить fixture в будущей тестовой среде; Publish → A45; Назад → A40 | BC05 | В этой фазе не запускается; paid test требует отдельного бюджета; redirect/media SSRF проверяются |
| A45 — Подтверждение публикации API | 4.4.1; A44 | Version/diff, schema/fixture outcomes, capability impacts | Опубликовать → A39; Отмена → A40 | BC05 | Только validated revision; deployment gates и разрешение paid не снимаются |
| A46 — Disable/архив API | 4.4.1; A39 | Provider, reason, влияние на новые jobs и сохранение принятых | Отключить/архивировать → A39; Отмена → A39 | BC05 | Не удалять исторические bindings; активные jobs по immutable lifecycle |
| A47 — История API и rollback | 4.4.1; A39 | Пагинация версий/diff/actor/reason/check; выбранная версия | Создать rollback draft с подтверждением → A40; Назад → A39 | BC18/05 | Rollback новая версия; без раскрытия прежних секретов |
| A48 — Переключатели студий | 4.4.1; A37 | Фото/видео/озвучка/песни: current state/revision; diff и effect | Изменить; Preview; Подтвердить; Назад → A37 | BC04 | Запрет нового job до reserve в обоих клиентах; библиотека остаётся |
| A49 — Категории и модели | 4.4.2; A37 | Четыре категории, provider bindings, активность/порядок, capability version | Модель → A50; Маршрут → A53; Назад → A37 | BC04 | Stable ID+provider, не объединять по имени; нет подтверждения возможностей по названию |
| A50 — Карточка модели | 4.4.2; A49 | Назначение, активность, режимы, provider/version, поля возможностей | Редактировать → A51; Preview/publish → A52; История → A56 | BC04 | Disable только новые запуски; прошлые данные не меняются |
| A51 — Черновик возможностей | 4.4.2; A50 | Режимы text/image/video/speech/music; required/optional входы MIME/size/count; prompt/duration/ratio/quality/voice bounds/defaults | Сохранить; Preview → A52; Отмена → A50 | BC04 | Unsupported комбинации запрещены; default в bounds; no provider support → publish blocked |
| A52 — Preview/publish модели | 4.4.2; A51 | Diff, пример динамической формы без заказа, affected categories, revision | Опубликовать с подтверждением → A50; Изменить → A51 | BC04 | CAS; mutation не пересчитывает старые quotes/jobs |
| A53 — Маршруты категории | 4.4.2; A49/A37 | Категория → providers → models, active/order; explicit selection policy | Изменить → A54; История → A56; Назад → A49 | BC05 | Несколько providers допустимы; unavailable route не выбран молча |
| A54 — Черновик маршрута | 4.4.2; A53 | Provider/model/capability bindings, порядок, выбор пользователем либо детерминированный приоритет, fallback policy | Сохранить; Preview → A55; Отмена → A53 | BC05 | Fallback после unknown dispatch запрещён; нельзя незаметно перенаправить оплаченный запрос |
| A55 — Preview/publish маршрута | 4.4.2; A54 | Diff, детерминированный разбор выбранного binding, влияние только на новые quotes | Опубликовать с подтверждением → A53; Назад → A54 | BC05 | Проверка совместимости capabilities/price; D04 route policy pending |
| A56 — История моделей и маршрутов | 4.4.2; A50/A53 | Тип entity, version/diff/actor/time/reason; история immutable | Rollback выбранного как новый draft → A51/A54; Назад → источник | BC18/04/05 | Rollback с preview и новым publish; действующие jobs не rebinding |
| A57 — Наценки и тарифы | 4.4.2; A37 | Модель/операция, base cost/currency/unit, markup, retail, version/state | Изменить → A58; История → A59; Назад → A37 | BC06 | Unknown cost не 0; валюты и единицы не смешивать |
| A58 — Черновик цены и preview | 4.4.2; A57 | Точная себестоимость, FX/version, markup bps, округление; вычисленный diff розничной цены | Рассчитать preview; Опубликовать с отдельным подтверждением → A57; Отмена → A57 | BC06 | Только точная арифметика; bounds/negative markup D04; клиентская цена не authority |
| A59 — История тарифов | 4.4.2; A57 | Версии, actor, unit, FX/markup snapshots; immutable history | Rollback как новый draft → A58; Назад → A57 | BC18/06 | Исторические quote/settlement/цены библиотеки не пересчитываются |
| A60 — Реферальная политика | 4.4.2; A37 | Trigger top-up, basis/rate/version, cutoff и исключения, legacy policy/debt | Изменить → A61; История → A62; Назад → A37 | BC14 | Не применять 5% автоматически; CAPTURE_V1 и TOPUP_V2 не двойные rewards |
| A61 — Черновик/preview рефералов | 4.4.2; A60 | Rate bps, effective policy/cutoff, basis, исключения; synthetic пример с маркировкой | Preview; Опубликовать с подтверждением → A60; Отмена → A60 | BC14 | D05 approval gate; 0 отключает новые rewards; старые события не переписывать |
| A62 — История реферальной политики | 4.4.2; A60 | API129 domain=referral: immutable safe before/after policy versions/actor/boundary; reward/reversal/debt только в доступном audit payload, без выдуманной полной экономической истории | Открыть audit; Назад → A60 | BC14/18 | Откат только новая будущая policy без превращения V2 funds в V1 |
| A63 — Пополнение баланса | 4.5; A02 | Три карточки: шлюзы, пресеты, ручное начисление | Шлюзы → A64; Пресеты → A66; Начислить → A69; История → A72 | BC12/13 | Не выполнять внешних live операций одним входом в раздел |
| A64 — Платёжные шлюзы | 4.5; A63 | Фактически имеющиеся Platega/Stars и другие, availability/state, методы/валюты,last check | Открыть → A65; Назад → A63 | BC12 | Не выдумывать интеграцию по названию; all-off точный пользовательский ответ |
| A65 — Настройки шлюза | 4.5; A64 | Gateway DTO: enabled/minimum_minor/maximum_minor/custom_enabled редактируемы; currency/deployment_available readonly; diff; methods/credentials/last_check только если authority их возвращает | Preview; Сохранить с подтверждением; История → A72; Назад → A64 | BC12 | Disable не отменяет reconciliation/webhook/refund; запрещён plaintext secret readback |
| A66 — Пресеты шлюза | 4.5; A63 | Gateway/currency, ordered positive amount, active, min/max, revision | Добавить/изменить → A67; Удалить из будущего меню с подтверждением (API82 enabled=false); Preview → A68 | BC12 | Дубликаты согласно контракту; удаление будущего пресета не invoice |
| A67 — Редактор пресета | 4.5; A66 | Минимальные денежные единицы целым, currency, active/order/min/max | Сохранить локальную форму; Preview → A68; Отмена → A66 | BC12 | Positive integer, min≤amount≤max, нет float; RUB не XTR |
| A68 — Preview клиентского меню пополнения | 4.5; A66/A67 | Шлюз/пресеты как у пользователя, diff revision; all-off текст | Опубликовать с подтверждением → A66; Изменить → A67 | BC12 | Не создаёт invoice; существующие invoice snapshot сохраняются |
| A69 — Поиск получателя начисления | 4.5; A63 | Текущий @username или Telegram ID, reason; результат stable UUID/ID/profile/balance | Найти; Выбрать однозначный target → A70; Назад → A63 | BC13 | Not found/ambiguous отказ; ID группы не аккаунт; имя не authority |
| A70 — Ручное начисление: форма | 4.5; A69 | Target readonly UUID/Telegram ID, amount/unit, обязательная причина/основание | Preview → A71; Изменить получателя → A69; Отмена → A63 | BC13 | Рекомендуемый тестовый предел 100000 pending D07; only credit, не debit |
| A71 — Подтверждение и квитанция начисления | 4.5; A70 | Target, amount/unit/funding category, before/after, reason; затем durable receipt ID | Начислить один раз; Квитанция/история → A72; Отмена → A70 | BC13 | Ledger+audit атомарно/idempotency; manual не paid/не referral; unknown → lookup receipt |
| A72 — История финансовых настроек и начислений | 4.5; A63/A65/A71 | Пагинация entity/actor/time/before/after/reason, receipt; фильтры без лишних PII | Открыть receipt/diff; Назад → источник | BC18/12/13 | Append-only, нельзя править баланс или выдавать manual за внешний платёж |
| A73 — Общие настройки | 4.6; A02 | Legal, обращения, cooldown, report-ban, уведомления | Документы → A74; Очередь → A78; Cooldown → A80; Бан-лист → A81; Уведомления → A83 | BC15/16/17 | Legal также доступен из A37 — одна сущность, не копия |
| A74 — Юридические документы | 4.4.2/4.6; A73/A37 | Соглашение и политика: current published version/hash/date, draft status | Редактировать → A75; История → A77 | BC15 | Одна authority опубликованных версий; MD только bootstrap/export |
| A75 — Редактор legal draft | 4.4.2/4.6; A74 | Kind, безопасный Markdown, expected version, effective date; несохранённый draft | Сохранить; Preview → A76; Отмена → A74 | BC15 | Нет произвольного file path/HTML/JS; редактирование не юридическое утверждение |
| A76 — Legal preview и publish confirmation | 4.4.2/4.6; A75 | Безопасный rendered текст, diff/hash/version/date, эффект reconsent | Опубликовать с подтверждением → A74; Изменить → A75 | BC15 | Публикация боевых условий требует отдельного решения; consent хранит exact hash |
| A77 — История legal/rollback | 4.4.2/4.6; A74 | Kind/version/hash/actor/date, safe view и audit | Взять за новый draft → A75; Назад → A74 | BC15/18 | Rollback новая версия, прежние согласия не удалять |
| A78 — Очередь обращений | 4.6; A73 | ID/date/user/status/тема; фильтры и пагинация | Открыть → A79; Бан-лист → A81; Назад → A73 | BC16 | БД authority; отсутствие group notification не потеря ticket |
| A79 — Карточка обращения оператора | 4.6; A78 | Ticket, безопасные текст/вложения, thread/history; reply text/status | Ответить только open; отдельно «Повторно открыть»/закрыть с подтверждением API132; Report-ban → A82; Назад → A78 | BC16 | Ответ виден в обоих клиентах; MIME/owned storage D08; не раскрывать приватные links группе |
| A80 — Cooldown новых обращений | 4.6; A73 | Минуты, current revision, пояснение scope; recommended 5/0 off | Preview; Сохранить с подтверждением; Назад → A73 | BC16 | Диапазон D08 pending; только новые tickets, не чтение/обычные ответы; общий атомарный bot/app gate |
| A81 — Report-ban список | 4.6; A73 | User ID, date/actor/reason, active; поиск и пагинация | Добавить → A82; Разбанить с подтверждением → A82; Назад → A73 | BC16 | Бан только reports, не сервис/деньги; история сохраняется |
| A82 — Ban/unban подтверждение | 4.6; A81/A79 | Target UUID/Telegram ID, scope reports, reason, before/after | Забанить/разбанить → A81; Отмена → источник | BC16 | Current authority/CAS; не глобальный user ban; явный scope перед confirm |
| A83 — Группы и темы уведомлений | 4.6; A73 | Default group, per-event override/disable: top-up, photo/video/speech/music, report; group ID/topic ID | Редактировать; Проверить конфигурацию; Test-send с подтверждением; История доставки → A84; Назад → A73 | BC17 | Знаковый group int64/topic positive; owner-approved target; нет secrets/private media/launch URL |
| A84 — История доставки уведомлений | 4.6; A83 | Event/delivery key, route revision, status/retries/last safe error/time; фильтры | Просмотреть событие; Безопасный retry если разрешён; Назад → A83 | BC17 | Outbox из durable events; dedup/bounded retry; ошибка доставки не rollback денег/ticket |

## Схемы основных поверхностей

```text
ДЕМОНСТРАЦИЯ — A02, значения не подставлены
[FLOW BRIDGE]   [статус: <server>] [Администратор] [Настройки]
Админ-панель Flow
Управление и аналитика
[Статистика: <реальные агрегаты / недоступно>             >]
[Период • timezone • обновлено] [линейный график + таблица]
[Администраторы                                         >]
[Рассылки и опросы                                      >]
[Настройки ИИ и API                                     >]
[Пополнение баланса                                    >]
[Общие настройки                                       >]
[Главная] [Назад — при наличии родителя]
```

```text
ДЕМОНСТРАЦИЯ — A71, никакого реального начисления
< Назад                  Подтвердить начисление
Получатель: <UUID>, Telegram ID: <подтверждённый ID>
Категория средств: <утверждённая manual category>
Сумма: <целое значение> <единица>
До: <серверный баланс>     После: <серверный preview>
Причина: <обязательный текст>
[Отмена]                      [Начислить]
После durable response: квитанция <receipt ID>, не повтор команды
```

```mermaid
flowchart TD
  A01 --> A02
  A02 --> A03 & A14 & A17 & A37 & A63 & A73
  A03 --> A04 & A09 & A13
  A04 --> A05 --> A06 --> A07 --> A08
  A09 --> A10 --> A11 --> A12
  A14 --> A15 & A16
  A17 --> A18 & A27 & A36
  A18 --> A19 --> A20 --> A21 --> A22 --> A23 --> A24 --> A25 & A26
  A27 --> A28 --> A29
  A28 --> A30 --> A31 --> A32 --> A33 --> A34 --> A35
  A37 --> A38 --> A39 --> A40 --> A42 --> A43 --> A44 --> A45
  A40 --> A41
  A39 --> A46 & A47
  A37 --> A48 & A49 & A53 & A57 & A60 & A74
  A49 --> A50 --> A51 --> A52
  A53 --> A54 --> A55
  A50 & A53 --> A56
  A57 --> A58 & A59
  A60 --> A61 & A62
  A63 --> A64 --> A65
  A63 --> A66 --> A67 --> A68
  A63 --> A69 --> A70 --> A71 --> A72
  A73 --> A74 --> A75 --> A76
  A74 --> A77
  A73 --> A78 --> A79
  A73 --> A80 & A81 & A83
  A81 --> A82
  A83 --> A84
```

Схема показывает прямые переходы; все Back-переходы заданы parent и общими правилами. Подтверждение внутри A10/A48/A52/A55/A58/A61/A65/A68/A76/A80/A82/A83 — обязательное состояние экрана, не скрытая мутация по переключению. A08 самоотзыв обычного админа разрешён после явного review; Global_admin защищён даже от прямого HTTP и гонок. После self-revoke ответ очищает локальную сессию.

## Согласованность предметных сценариев

[COMMUNICATION_CONTRACT](COMMUNICATION_CONTRACT.md) — authority аудитории, poll answers, queue и click attribution для A17–A36. Всегда видны ALL/ANY, exclusions и версия снимка; mandatory consent/admission/reachability не отключаются оператором. «Отправлено» означает API-accepted. Не предлагать неподтверждённый «прочитано», причинную блокировку бота или гарантированное tracking внешних URL. Album preview показывает companion message и отдельные delivery этапы. Закрытие опроса/изменение ответа отображается из реального API lifecycle, не арифметической догадки.

[PROVIDER_TEMPLATE_CONTRACT](PROVIDER_TEMPLATE_CONTRACT.md) — authority A38–A56. Три рекомендуемых шаблона не обещают универсальности; существующие адаптеры переиспользуются. Secret вводится отдельным write-only шагом и никогда не приходит в публичном JSON. Read-only catalogue/balance требует egress validation, unsupported/stale/unavailable различаются. Paid test не является обычной кнопкой probe. Переключение active требует review изменений; принятые jobs сохраняют binding/quote/capability/route snapshot.

[FINANCE_CONTRACT](FINANCE_CONTRACT.md) — authority A57–A72. Целые единицы, точный FX и basis/rounding не выбираются разработчиком UI. Preview/read-only не создаёт ledger event. Unknown cost блокирует платный запуск. Реферальная ставка и cutoff D05 не утверждены, 5% только рекомендация. Manual credit использует resolve→preview→confirm, UUID target закреплён в preview, повтор не удваивает средства. При изменении баланса между preview и confirm сервер либо возвращает обновлённый preview/конфликт по контракту, либо даёт атомарный корректный before/after; клиент не рисует сохранённый stale after как квитанцию.

[OPERATIONS_SETTINGS_CONTRACT](OPERATIONS_SETTINGS_CONTRACT.md) — authority A74–A84. Legal published hash общий для бота/приложения. Rollback — новая версия; публикация вызывает reconsent. Бан только обращений не списывает средства и не удаляет tickets. Notification group/topic ID не путать с account ID; test-send только в явно разрешённую владельцем цель. Изменение маршрута не переписывает уже сформированные delivery snapshots; dedup и безопасные retry — серверная ответственность.

## Отображение канонических типов

Пользовательские подписи «Фото / Видео / Озвучка текста / Музыка» соответствуют canonical library kind `image / video / audio / music`. UI slug `photo / speech` не вводит новых API enum. Provider operations/capability categories определяются BC04/05, не по имени UI-раздела. Job states в деталях и агрегатах: `queued`, `dispatching`, `uncertain`, `succeeded`, `failed`, `cancelled`; reconciliation — отдельный признак/процесс, не enum `reconciling`. Campaign/delivery/provider lifecycle имеют собственные типы из [API](API_CONTRACTS.md), их нельзя смешивать с job state.

## Покрытие и проверка

4.1 → A03–A13; 4.2 → A14–A16; 4.3а → A18–A26; 4.3б → A27–A36; 4.4.1 → A38–A48; 4.4.2 → A49–A62 и A74–A77; 4.5 → A63–A72; 4.6 → A73–A84. Главная/оболочка/точки входа → A01–A02/A17/A37. Legal имеет две точки входа и один backend, поэтому посчитан один раз.

Будущая проверка R1-03/04/07–15/18–23: Global_admin+два равных обычных администратора, неизвестный пользователь, revoked session, IDOR, old revision, двойной confirm и параллельные мутации. Полное создание/изменение/preview/confirm/history/disable/rollback в каждой предметной ветке, пустая БД, недоступный API, unknown delivery, rate-limit, restart и audit. Ширины 320/360/390/430 и Desktop; клавиатура и screen reader. В текущей документационной фазе **все runtime проверки NOT_RUN**.

Открытые параметры: roster/bootstrap и owner recovery (D01), launch/origin (D02), footer/tokens (D03), FX/markup/routes (D04), reward/cutoff/refund/debt (D05), timezone/events/unique attribution/consent и Telegram limits (D06), manual category/100000 test cap (D07), cooldown/range/MIME/limits/legal publish/test groups (D08), storage/allowed hosts/template limits (D09). Никакая строка реестра не повышает pending recommendation до approved.

## DOC-FINALIZATION-03 — адресный контракт действий

[UI_ACTION_MAP.json](UI_ACTION_MAP.json) — производный реестр **каждого** управления: отдельные entry-load, CRUD, preview, confirm, отмена, Back, пагинация и безопасный retry чтения. Корень содержит 38 U + 84 A, ID действий уникальны во всём пакете. Строка действия содержит точные `api_ids`, `bc_ids`, request/response DTO из API authority, target, validation, security/state/error rules. DTO в этом документе заново не определяются. `local_only=true` и пустые API/BC обозначают только локальный эффект; `local_only=false` с пустым API — явно заблокированную неполноту, никогда работающую функцию. `na_reason` объясняет различие. Ссылки API-ID разрешаются по строке реестра API_CONTRACTS, не по похожему имени маршрута.

Каждый control наследует общие Mobile/Desktop, loading/empty/error/success/disabled и security выше; адресные правила добавлены в JSON. Чтение при входе и переход — разные действия: навигация сама не публикует и не отправляет. Play/Pause/Seek, локальный preview вложения, clipboard/share и выбор формы — локальны; binary download/media и upload защищены API. Кнопка оплаты открывает только серверный HTTPS checkout_url; факт возврата не доказывает paid. Back/Отмена закрывают confirm без повторения команды. Выход из несохранённого редактора явно различает «Сохранить», «Покинуть», «Остаться»; ошибка сохранения сохраняет редактор. Физическое удаление опубликованной сущности, проводок и истории не предлагается.

Если экран имеет несколько родителей, `parent_id` — стабильный основной родитель, а `target_screen_ids` Back и сохранённый origin определяют фактический возврат. Прямой deep-link без контекста использует основной parent. U09 возвращается в одну из U05/U06/U07/U08 по category; U14 — в исходную страницу U16/U17/U18/U19 либо U13; U37 — в U02/U26/U36. A56 различает capabilities и routes; пагинация не смешивает две истории.

Текущая проверка является документационной. Native WebView, visual screenshots, API-вызовы, отправки, генерации, платёж и launch-эксперимент **не выполнялись**. Девять R1-D01–R1-D09 остаются RECOMMENDED_PENDING_OWNER_APPROVAL.

### Индекс проверенных действий экрана

Каждый диапазон UIA ниже включает индивидуальные controls, а не одну суммарную кнопку; несмежные ID перечислены явно. Полный label/DTO/target/state находится в JSON; API-ID здесь — объединение именно этих действий. N/A применяется только к локальным controls.

| Экран | Action ID | Точные API-ID | Компоненты |
|---|---|---|---|
| A01 | UIA0268–UIA0270 | API01 | C01, C04, C06, C07, C13, C17, C21 |
| A02 | UIA0271–UIA0281 | API64 | C01, C02, C03, C04, C06, C07, C13, C17, C21 |
| A03 | UIA0282–UIA0286 | N/A — локальный экран/данные родителя | C01, C02, C03, C07, C13, C20, C21 |
| A04 | UIA0287–UIA0296, UIA0974 | API04 | C01, C06, C07, C08, C13, C14, C15, C20, C21 |
| A05 | UIA0297–UIA0302, UIA0975 | API04 | C01, C06, C07, C13, C21 |
| A06 | UIA0303–UIA0305 | API05 | C01, C06, C07, C13, C18, C21 |
| A07 | UIA0306–UIA0309, UIA0995 | API04 | C01, C07, C13, C20, C21 |
| A08 | UIA0310–UIA0313 | API06 | C01, C06, C07, C13, C18, C21 |
| A09 | UIA0314–UIA0327, UIA0976 | API07, API10, API11 | C01, C06, C07, C12, C13, C14, C15, C20, C21 |
| A10 | UIA0328–UIA0334, UIA0977 | API07, API08 | C01, C06, C07, C08, C13, C19, C21 |
| A11 | UIA0335–UIA0337, UIA0996 | API07 | C01, C05, C07, C13, C20, C21 |
| A12 | UIA0338–UIA0341 | API09 | C01, C06, C07, C13, C18, C21 |
| A13 | UIA0342–UIA0345, UIA0978–UIA0980 | API129 | C01, C06, C07, C13, C14, C15, C20, C21 |
| A14 | UIA0346–UIA0354 | API64 | C01, C04, C06, C07, C13, C17, C21 |
| A15 | UIA0355–UIA0356 | N/A — локальный экран/данные родителя | C01, C07, C13, C21 |
| A16 | UIA0357–UIA0361 | API64 | C01, C04, C06, C07, C13, C17, C21 |
| A17 | UIA0362–UIA0366 | N/A — локальный экран/данные родителя | C01, C02, C03, C07, C13, C20, C21 |
| A18 | UIA0367–UIA0377 | API68, API75, API76 | C01, C06, C07, C13, C14, C15, C21 |
| A19 | UIA0378–UIA0394 | API69, API70, API134 | C01, C06, C07, C08, C13, C16, C18, C19, C21 |
| A20 | UIA0395–UIA0405 | API65, API66, API67 | C01, C06, C07, C13, C16, C21 |
| A21 | UIA0406–UIA0411 | API71, API72 | C01, C06, C07, C13, C19, C21 |
| A22 | UIA0412–UIA0415 | API73 | C01, C06, C07, C13, C18, C21 |
| A23 | UIA0416–UIA0429 | API74, API75, API76, API77, API124 | C01, C06, C07, C13, C18, C19, C21 |
| A24 | UIA0430–UIA0438 | API75, API76, API78 | C01, C04, C06, C07, C13, C17, C21 |
| A25 | UIA0439–UIA0443, UIA0981–UIA0983 | API131 | C01, C06, C07, C12, C13, C14, C15, C16, C20, C21 |
| A26 | UIA0444–UIA0453 | API65, API66, API67 | C01, C06, C07, C13, C14, C15, C16, C19, C21 |
| A27 | UIA0454–UIA0464 | API68, API75, API76 | C01, C06, C07, C13, C14, C15, C20, C21 |
| A28 | UIA0465–UIA0482 | API69, API70, API117, API134 | C01, C06, C07, C08, C09, C10, C11, C13, C16, C18, C19, C21, C22 |
| A29 | UIA0483–UIA0494 | N/A — локальный экран/данные родителя | C01, C06, C07, C08, C09, C10, C13, C18, C19, C21 |
| A30 | UIA0495–UIA0505 | API65, API66, API67 | C01, C06, C07, C13, C16, C21 |
| A31 | UIA0506–UIA0511 | API71, API72 | C01, C06, C07, C08, C11, C13, C19, C21, C22 |
| A32 | UIA0512–UIA0515 | API73 | C01, C06, C07, C13, C18, C21 |
| A33 | UIA0516–UIA0528 | API74, API75, API76, API77 | C01, C06, C07, C11, C13, C18, C19, C21, C22 |
| A34 | UIA0529–UIA0537 | API75, API76, API78 | C01, C06, C07, C13, C20, C21 |
| A35 | UIA0538–UIA0542 | API76 | C01, C06, C07, C08, C13, C21 |
| A36 | UIA0543–UIA0553 | API68, API76, API78 | C01, C06, C07, C08, C13, C14, C15, C20, C21 |
| A37 | UIA0554–UIA0563 | N/A — локальный экран/данные родителя | C01, C06, C07, C08, C13, C18, C21, C22 |
| A38 | UIA0564–UIA0573 | API18, API28, API29 | C01, C06, C07, C13, C21 |
| A39 | UIA0574–UIA0585 | API28, API29, API30, API31 | C01, C06, C07, C13, C20, C21 |
| A40 | UIA0586–UIA0599, UIA0984 | API19, API20, API21, API130, API135 | C01, C06, C07, C08, C13, C18, C19, C21 |
| A41 | UIA0600–UIA0608 | API126 | C01, C06, C07, C08, C13, C18, C19, C21 |
| A42 | UIA0609–UIA0615 | API20, API21 | C01, C06, C07, C08, C13, C21 |
| A43 | UIA0616–UIA0619 | API22 | C01, C06, C07, C13, C18, C19, C21 |
| A44 | UIA0620–UIA0625 | API22, API23, API30, API31 | C01, C06, C07, C11, C13, C19, C21, C22 |
| A45 | UIA0626–UIA0629 | API24 | C01, C06, C07, C13, C18, C19, C21 |
| A46 | UIA0630–UIA0636 | API25, API26, API28 | C01, C06, C07, C13, C20, C21 |
| A47 | UIA0637–UIA0645 | API27, API39 | C01, C06, C07, C13, C14, C15, C18, C19, C20, C21 |
| A48 | UIA0646–UIA0653 | API32, API34, API35, API36 | C01, C05, C06, C07, C08, C13, C18, C19, C21 |
| A49 | UIA0654–UIA0663 | API14, API38, API43 | C01, C06, C07, C13, C18, C21 |
| A50 | UIA0664–UIA0674 | API43, API44, API45, API46 | C01, C06, C07, C13, C18, C19, C20, C21 |
| A51 | UIA0675–UIA0690 | API15, API16, API46, API136 | C01, C06, C07, C08, C13, C18, C19, C21 |
| A52 | UIA0691–UIA0695 | API16, API17 | C01, C06, C07, C13, C18, C19, C21 |
| A53 | UIA0696–UIA0705 | API32, API38 | C01, C06, C07, C12, C13, C20, C21 |
| A54 | UIA0706–UIA0723 | API33, API34, API35, API38, API137 | C01, C06, C07, C08, C12, C13, C18, C19, C21 |
| A55 | UIA0724–UIA0727 | API35, API36 | C01, C06, C07, C12, C13, C18, C19, C21 |
| A56 | UIA0728–UIA0740 | API37, API40, API41, API42 | C01, C06, C07, C13, C18, C19, C20, C21 |
| A57 | UIA0741–UIA0746, UIA0985 | API14, API50 | C01, C06, C07, C13, C20, C21 |
| A58 | UIA0747–UIA0762 | API50, API51, API59 | C01, C06, C07, C13, C18, C19, C21 |
| A59 | UIA0763–UIA0771 | API60, API61 | C01, C05, C06, C07, C13, C18, C19, C20, C21 |
| A60 | UIA0772–UIA0777 | API91 | C01, C06, C07, C12, C13, C20, C21 |
| A61 | UIA0778–UIA0793 | API91, API92, API93 | C01, C06, C07, C12, C13, C18, C19, C21 |
| A62 | UIA0794–UIA0797, UIA0986–UIA0988 | API129 | C01, C06, C07, C12, C13, C20, C21 |
| A63 | UIA0798–UIA0803 | N/A — локальный экран/данные родителя | C01, C02, C03, C07, C13, C20, C21 |
| A64 | UIA0804–UIA0811 | API79, API123 | C01, C06, C07, C13, C21 |
| A65 | UIA0812–UIA0819 | API79, API80 | C01, C06, C07, C08, C13, C18, C19, C20, C21 |
| A66 | UIA0820–UIA0831 | API81, API82 | C01, C06, C07, C13, C18, C19, C21 |
| A67 | UIA0832–UIA0843 | N/A — локальный экран/данные родителя | C01, C06, C07, C08, C09, C10, C13, C18, C19, C21 |
| A68 | UIA0844–UIA0847 | API82 | C01, C06, C07, C13, C18, C19, C21 |
| A69 | UIA0848–UIA0852 | API86 | C01, C06, C07, C13, C21 |
| A70 | UIA0853–UIA0858 | API87 | C01, C06, C07, C09, C10, C13, C18, C19, C21 |
| A71 | UIA0859–UIA0863 | API88 | C01, C06, C07, C13, C18, C20, C21 |
| A72 | UIA0864–UIA0867, UIA0989–UIA0991 | API129 | C01, C06, C07, C13, C14, C15, C19, C20, C21 |
| A73 | UIA0868–UIA0874 | N/A — локальный экран/данные родителя | C01, C07, C13, C21 |
| A74 | UIA0875–UIA0881, UIA0992 | API94, API116 | C01, C06, C07, C13, C20, C21, C22 |
| A75 | UIA0882–UIA0893 | API95, API96, API138 | C01, C06, C07, C08, C09, C10, C13, C18, C19, C21, C22 |
| A76 | UIA0894–UIA0898 | API96, API97 | C01, C06, C07, C13, C18, C19, C21 |
| A77 | UIA0899–UIA0908 | API98, API116 | C01, C06, C07, C13, C18, C19, C20, C21, C22 |
| A78 | UIA0909–UIA0917 | API103, API133 | C01, C06, C07, C13, C14, C15, C21 |
| A79 | UIA0918–UIA0926, UIA0993 | API104, API118, API132, API133 | C01, C06, C07, C11, C13, C18, C19, C21, C22 |
| A80 | UIA0927–UIA0933 | API107, API108 | C01, C06, C07, C08, C13, C18, C19, C21 |
| A81 | UIA0934–UIA0942 | API119 | C01, C06, C07, C13, C14, C15, C18, C19, C20, C21 |
| A82 | UIA0943–UIA0947 | API109, API110 | C01, C06, C07, C13, C18, C21 |
| A83 | UIA0948–UIA0960, UIA0994 | API111, API112, API113 | C01, C06, C07, C11, C13, C18, C19, C20, C21, C22 |
| A84 | UIA0961–UIA0970 | API114, API125 | C01, C06, C07, C13, C20, C21 |

Численные и операционные UI-рекомендации перечислены адресно в `UI_ACTION_MAP.json.parameters`: 25 групп RP-S2-001–RP-S2-025 с точными значениями, обоснованием и R1-D02/D03. Этот каталог не утверждает параметры. Пять верхних пунктов и размер страницы библиотеки до пяти работ — уже заданные требования владельца и не вынесены на повторное утверждение. Предметные денежные/медиа/cooldown лимиты наследуются из профильных authority, не получают конкурирующих UI defaults.
