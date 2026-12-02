# Telegram UX: инженерный контракт R1

## DOC-OWNER-CLOSURE-04 — действующая дельта, 02.12.2026

Текущий статус: **READY_FOR_DOCUMENTATION_FREEZE_AUDIT**, только `FUNCTIONAL_TEST`; это подготовка к независимому аудиту, не окончательный freeze. [Распоряжение владельца](sources/DOC_OWNER_CLOSURE_04.md) утверждает продуктовые R1-D01–R1-D09 (9/9); рекомендованные технические параметры согласованы главным аудитором только в делегированных пределах. Точная классификация каждой записи, включая AS_IS и составные условия, — [DECISION_PARAMETERS.json](DECISION_PARAMETERS.json); основания — [DECISIONS](DECISIONS.md). Утверждение продуктовой группы не означает закрытия всех её технических условий.

Исторические `PROPOSED`, `RECOMMENDED_PENDING_OWNER_APPROVAL`, «не утверждено», «до решения» и списки открытых рекомендаций в сохранённом тексте DOC-DEEPENING-02 / DOC-FINALIZATION-03 ниже описывают статус **до** этого распоряжения. Они сохранены для истории и не являются текущими воротами повторного утверждения уже согласованных решений. Неизменённые предметные контракты сохраняют силу как критерии будущей реализации; текущие исключения и уточнения указаны в этой дельте и реестре параметров.

Внешние факты не подтверждены: точный Telegram ID Global_admin, приватные roster/тестовые group/topic IDs, реальные FX/тарифы и секреты, фактическое размещение/восстановление ключей, VDS/DNS/HTTPS и native launch. Архитектура двух доменов утверждена, безопасный однокликовый вход не доказан: `LAUNCH_EXPERIMENT=PREPARED_NOT_RUN`. Новые коммерческие/юридические решения, отсутствующие в распоряжении, не согласуются под видом технических параметров. Реализация, merge, VDS и внешние операции отдельно не разрешены: `IMPLEMENTATION_AUTHORIZED=NO`, `MERGE_AUTHORIZED=NO`, `VDS_MODIFICATION_AUTHORIZED=NO`, `LAUNCH_EXPERIMENT_AUTHORIZED=NO`. Исторические 81/81 не изменены; runtime PASS не заявляется.

Утверждены дизайн, превью32 графемы, дополнительные подменю и пять работ на странице (D03), начальная ставка5% (D05), manual limit100000 (D07), cooldown5мин и до3 изображений по5МиБ (D08). Значения остальных UI/transport bounds наследуют точный статус реестра. TG69–TG71: при closed кнопка ответа недоступна с причиной «Обращение закрыто. Ответ возможен после повторного открытия администратором»; stale callback/message также отклоняется, отправка не переоткрывает ticket.

Адресная приёмка: [AC22 / F03-S3-007](ACCEPTANCE.md#doc-owner-closure-04-ac22--f03-s3-007), AC24 и AT-RECOVERY; машинный lifecycle ticket в [DOMAIN_LIFECYCLES.json](DOMAIN_LIFECYCLES.json). Проверяются bot/user-app/admin/API, stale composer, гонка close/send, отказ без записи/доставки, отдельный ADMIN reopen с CAS и последующий ответ. Это критерии будущего прогона, `NOT_RUN`.

## Сохранённый контракт и история DOC-FINALIZATION-03

**BATCH=DOC-FINALIZATION-03/S1 · FUNCTIONAL_TEST.** Связанные задачи R1-05, R1-06, R1-16 и R1-24 определены в [TASKLIST](TASKLIST.md); их канонические названия и исторические связи не переопределяются этим контрактом.

Статус: **DESIGN_PROPOSAL**, документация, не описание уже работающего продукта. Основание: [требования владельца](sources/OWNER_REQUIREMENTS.md), [SPEC](SPEC.md), [решения](DECISIONS.md). Исходная ревизия: `151a02bfc7b13a456e3f4ee0487de4702ae488f8`. Разработка, миграции, реальные генерации, платежи, рассылки и изменения VDS не разрешены. `LAUNCH_EXPERIMENT=PREPARED_NOT_RUN`; безопасная однокликовая авторизация не доказана. Историческая приёмка 81/81 не изменяется.

## 1. Как читать контракт

Ниже — полный реестр экранов. Каждая строка задаёт родителя, точный шаблон сообщения, клавиатуру в порядке строк, переходы и связанную **семантическую** серверную операцию. Это имена назначения, не утверждение о существовании Python-функций или HTTP routes. Их реализация и DTO согласуются с [BACKEND_CONTRACTS](BACKEND_CONTRACTS.md), [API_CONTRACTS](API_CONTRACTS.md), [DATA_MODEL](DATA_MODEL.md). Денежные правила определяет [FINANCE_CONTRACT](FINANCE_CONTRACT.md), capability — [PROVIDER_TEMPLATE_CONTRACT](PROVIDER_TEMPLATE_CONTRACT.md), обращения и legal — [OPERATIONS_SETTINGS_CONTRACT](OPERATIONS_SETTINGS_CONTRACT.md), опросы/сообщения — [COMMUNICATION_CONTRACT](COMMUNICATION_CONTRACT.md). Сервисы общие с Mini App: новый кошелёк, пользователь, каталог или очередь не создаются.

Текст в `«…»` — дословный шаблон; `{field}` — серверная безопасно экранированная подстановка; `\n` — перенос строки. В кнопках `/` разделяет строки, ` | ` — кнопки одного ряда. Подстановки не содержат HTML/Markdown-команды. Пустое значение заменяется явным «Не указано», неизвестная цена — «Цена неизвестна», а не нулём. Дата: `{date}` в явно подписанном `{timezone}`; предлагается UTC до утверждения R1-D06. Денежное `{amount}` всегда включает единицу; внутренние токены, RUB, XTR и provider units не смешиваются. `{price}` — итоговая историческая/quote сумма с единицей; `{balance}` — доступный баланс после резервов, не сумма всех ledger событий.

Все кнопки inline/callback, нейтральные, если ниже не сказано иначе. **Назад** всегда последняя отдельная строка, `style=danger`; положительное действие с `[G]` — `success`, `[B]` — `primary`. Неподдерживаемый цвет: обычная Telegram-кнопка с тем же точным label, расположением и действием. Добавлять цветные кружки в label или рисовать кнопки картинкой нельзя. `[U]` означает URL-кнопку с проверенным сервером HTTPS адресом; `[W]` — reply Web App launch, безопасный механизм пока не доказан. Обозначения `[G/B/U/W]` не входят в label.

### Общие нормативные профили для КАЖДОГО экрана

**A (доступ):** проверенное Telegram update, `from.id` и private chat; сервер сопоставляет `telegramUserId:int64` с существующим внутренним `userId:UUID`. Telegram ID не переименовывается в UUID и не считается HTTP-сессией. Текущие consent, admission и ban проверяются сервером при каждом защищённом действии. Admin проверяет текущую роль в БД, включая старые сообщения. Наличие кнопки и callback handle не дают полномочий. В группе бот отвечает «Откройте личный чат с ботом.» без раскрытия данных. Legal и помощь доступны до consent; деньги, библиотека и генерации требуют A. Report-ban ограничивает только создание обращений, не библиотеку и баланс.

**E (ошибки):** каждая операция имеет loading «Загрузка…», повторное нажатие не порождает параллельную мутацию. Невалидный/чужой handle: callback-answer «Экран недоступен. Откройте меню заново.» → TG01 либо актуальный безопасный TG02/TG03. Чужой owned object и отсутствующий объект одинаково: «Объект не найден или недоступен.» без признаков его существования. Временная ошибка чтения: «Не удалось загрузить данные. Попробуйте ещё раз.» и `[Повторить] / [Назад]`; повторяет только чтение текущего экрана. Нет допуска → TG03, нет актуального согласия → TG02. При неизвестном результате мутации сначала read/reconcile по idempotency, никогда слепой повтор. Общий код поддержки `{correlation}` допускается, стеки/секреты/URL запуска/провайдерский payload — нет. Эти состояния не создают новые меню и наследуют родителя, Back и профиль доступа экрана.

**N (навигация):** редактировать активное сообщение, если Telegram позволяет. Существующая приветственная анимация сохраняется, не заменяется: путь/format проверяются при последующей реализации; отсутствие подтверждённой asset identity — R1-D03. При несовместимом media edit создать одно новое активное сообщение и убрать клавиатуру старого. «Message is not modified» — успешный no-op. Удалённое сообщение восстанавливается безопасным новым экраном; callback отвечать всегда. `/start` и `/menu` возвращают TG01 после A; они не обязательны для обычного движения. Выход из ввода не запускает работу и не списывает средства. Сохранённый owned draft можно продолжить, но устаревший quote инвалидируется. Back восстанавливает категорию, фильтр, cursor и версию draft, не читает произвольный ID из callback.

**P (пусто):** для меню без коллекции отсутствие данных означает показ шаблона и доступных кнопок, не фиктивные данные; для обязательной конфигурации — «Раздел временно недоступен.» с Back. Нулевые подтверждённые числовые показатели показываются как 0, неизвестные — «Нет подтверждённых данных». Специальные empty/error ниже уточняют E/P, а не отменяют их.

## 2. Главная структура и вход

Верхний уровень содержит ровно пять пунктов владельца. Административные функции не добавляются в inline главное меню. Подменю кабинета, поддержки, информации и рефералов ниже — конкретное предложение R1-D03 со статусом **RECOMMENDED_PENDING_OWNER_APPROVAL**; факт их детализации не означает утверждение владельцем.

| ID / родитель | Точный текст | Клавиатура и переходы по порядку | Операции / особые состояния |
|---|---|---|---|
| TG01 / корень | «Добро пожаловать!\nВыберите раздел.» + существующий GIF | [G] Открыть студию → TG04 &#124; [B] Личный кабинет → TG50 / Реферальная система → TG60 / Тех. поддержка → TG65 / Информация → TG72 | identity/admission/consent.read; нет Back; A/E/N/P |
| TG02 / TG01 | «Для продолжения ознакомьтесь с документами и подтвердите согласие.\nВерсия: {legalVersion}.» | Пользовательское соглашение → TG73 &#124; Политика конфиденциальности → TG74 / [G] Принимаю → TG01 / Отказываюсь → TG03 | legal.current.read; consent.accept точной version/hash; revision изменилась: «Документы обновлены. Прочитайте актуальную версию.»; принять старую версию нельзя |
| TG03 / TG01 | «Доступ к защищённым функциям пока недоступен.\nПричина: {safeReason}.» | Проверить доступ → TG01 или TG03 / Информация → TG72 / Тех. поддержка → TG65 | admission.read; safeReason только о себе: нет допуска/нужно согласие/временная ошибка authority; поддержка под scoped policy, не обход closed mode |
| TG04 / TG01 | «Студия\nВыберите действие.» | [G] Моя библиотека → TG05 / Фото студия → TG10 / Видео студия → TG20 / Озвучка текста → TG30 / Создание песен → TG40 / Назад → TG01 | studio.availability.read; отключённая студия сохраняет label, её нажатие: «Студия временно отключена. Ранее созданные работы доступны в библиотеке.»; Back TG04 |
| TG05 / TG04 | «Моя библиотека\nВыберите тип работ.» | 🖼 Фото → TG06 &#124; 📹 Видео → TG07 / 🗣 Озвучка текста → TG08 / 🎧 Музыка → TG09 / Назад → TG04 | library.categories.read; A/E/N/P |
| TG06 / TG05 | «Библиотека: Фото\nСтраница {page}.» | {excerpt} &#124; {historicalPrice} → TG80 (одна кнопка на работу, максимум 5 строк) / ◀ Предыдущая → TG06 &#124; Следующая ▶ → TG06 (каждая только при существующем cursor) / Назад → TG05 | library.list(kind=image, limit≤5); empty: «В этом разделе пока нет работ.» + только Назад; стабильный newest-first, tie-break ID; cursor opaque, новая вставка не меняет snapshot страницы |
| TG07 / TG05 | «Библиотека: Видео\nСтраница {page}.» | {excerpt} &#124; {historicalPrice} → TG80 (одна кнопка на работу, максимум 5 строк) / ◀ Предыдущая → TG07 &#124; Следующая ▶ → TG07 (каждая только при существующем cursor) / Назад → TG05 | library.list(kind=video, limit≤5); empty: «В этом разделе пока нет работ.» + только Назад; стабильный newest-first, tie-break ID; cursor opaque, новая вставка не меняет snapshot страницы |
| TG08 / TG05 | «Библиотека: Озвучка текста\nСтраница {page}.» | {excerpt} &#124; {historicalPrice} → TG80 (одна кнопка на работу, максимум 5 строк) / ◀ Предыдущая → TG08 &#124; Следующая ▶ → TG08 (каждая только при существующем cursor) / Назад → TG05 | library.list(kind=audio, limit≤5); empty: «В этом разделе пока нет работ.» + только Назад; стабильный newest-first, tie-break ID; cursor opaque, новая вставка не меняет snapshot страницы |
| TG09 / TG05 | «Библиотека: Музыка\nСтраница {page}.» | {excerpt} &#124; {historicalPrice} → TG80 (одна кнопка на работу, максимум 5 строк) / ◀ Предыдущая → TG09 &#124; Следующая ▶ → TG09 (каждая только при существующем cursor) / Назад → TG05 | library.list(kind=music, limit≤5); empty: «В этом разделе пока нет работ.» + только Назад; стабильный newest-first, tie-break ID; cursor opaque, новая вставка не меняет snapshot страницы |

В label работы знак `|` — буквальный разделитель внутри **одной** кнопки: «{excerpt} | {historicalPrice}». Это исключение из обозначения двух кнопок. Предложение: excerpt 32 Unicode-графемы с «…», без разрыва эмодзи. Бесплатная работа — «Бесплатно», грант — «Грант», неизвестная историческая цена — «Цена неизвестна». Full prompt сохраняется. Кнопки работ не являются ценовым подтверждением. Страницы с 0/1/5/6/10/11 работами обязаны дать соответственно 0/1/1/2/2/3 непустых страниц. Если работа исчезла из snapshot, перечитать страницу без раскрытия чужих данных; пустой cursor вернуть к ближайшей безопасной непустой странице или пустому разделу.

Отображаемые названия не вводят новые значения API/core `kind`. Сопоставление обязательно при list/read/result/download/repeat и выборе моделей:

| Название в меню / библиотеке | Канонический kind API/core | Уточнение capability |
|---|---|---|
| Фото студия / Фото | `image` | Возможности конкретной image-модели |
| Видео студия / Видео | `video` | Возможности конкретной video-модели |
| Озвучка текста | `audio` | `audio.speech`, а не отдельный library kind `speech` |
| Создание песен / Музыка | `music` | Возможности конкретной music-модели |

`library.list` и `catalog.models.list` в таблицах — семантические имена операций, а не новые маршруты. Точный DTO и routes определяет API_CONTRACTS. Подстановка `{kindLabel}` возвращает русское отображаемое название; параметры `kind` используют только `image | video | audio | music`. Слова speech и music в пояснении ввода обозначают сценарий, а не альтернативную identity работы.

## 3. Четыре студии: полный реестр

Для каждой категории используются шесть самостоятельных экранов. Это 24 ID, а не обещание одного универсального фиксированного набора параметров. Динамические входы определяет опубликованная capability конкретной модели. Выбор модели не принуждает к одному агрегатору; binding/route snapshot фиксируется сервером. Владелец видит имя модели и способ расчёта до ввода и итог до подтверждения.

| ID / родитель | Точный текст | Клавиатура и переходы | Операции / empty / ошибки |
|---|---|---|---|
| TG10 / TG04 | «Фото студия\nВыберите модель.» | {modelName} → TG11 (каждая модель отдельной строкой) / ◀ Предыдущая → TG10 &#124; Следующая ▶ → TG10 / Назад → TG04 | catalog.models.list(kind=image); пагинация предлагается 5 моделей, только доступные переходы; empty: «Нет доступных моделей.» + Назад; A/E/N/P |
| TG11 / TG10 | «{modelName}\n{purpose}\nДопустимые входы: {inputsSummary}.\nТарификация: {pricingDescription}.» | [G] Выбрать модель → TG12 / Назад → TG10 | catalog.model.read; capability/version/availability; unknown cost: «Расчёт стоимости временно недоступен.»; выбор не резервирует; A/E/N/P |
| TG12 / TG11 | «{modelName}\nВведите запрос и разрешённые материалы.\n{fieldInstructions}\n{draftSummary}» | Параметры → TG13 / [G] Рассчитать стоимость → TG14 / Очистить ввод → TG12 / Назад → TG11 | generation.draft.save/clear; attachment.validate; quote.preview по Рассчитать; недостающий ввод оставляет экран: «Заполните поле: {fieldLabel}.»; A/E/N/P |
| TG13 / TG12 | «{modelName} — параметры\n{parameterSummary}\nВыберите параметр.» | {parameterLabel}: {value} → TG90 (каждый отдельной строкой) / Готово → TG12 / Назад → TG12 | capability.read; draft.patch; empty: «У этой модели нет дополнительных параметров.» + Готово/Назад; неизвестный параметр отвергается; A/E/N/P |
| TG14 / TG12 | «Подтверждение генерации\nМодель: {modelName}.\nПараметры: {inputSummary}.\nЕдиница тарификации: {billingUnit}.\nСтоимость: {price}.\nДоступный баланс: {balance}.\nПредложение действительно до: {expiresAt}.» | [G] Подтвердить → TG15 / Изменить параметры → TG12 / Отменить → TG12 / Назад → TG12 | quote.create/read; job.confirm атомарно reserve+job по Подтвердить; cancel инвалидирует quote без списания; insufficient: «Недостаточно средств.» + Пополнить баланс→TG51/Изменить параметры/Назад; expired: «Расчёт устарел. Рассчитайте стоимость снова.» → input; A/E/N/P |
| TG15 / TG14 | «Задание {publicJobRef}\nМодель: {modelName}.\nСтатус: {localizedState}.\n{stateExplanation}» | Обновить статус → TG15 / Отменить задание → TG91 (только если cancelAllowed) / Открыть результат → TG81 (только succeeded) / Моя библиотека → TG05 / Назад → TG04 | job.read; queued/dispatching/uncertain/succeeded/failed/cancelled; возвращение Назад не отменяет job; failed: «Генерация не завершена. {settlementExplanation}»; нет job: E; A/E/N/P |
| TG20 / TG04 | «Видео студия\nВыберите модель.» | {modelName} → TG21 (каждая модель отдельной строкой) / ◀ Предыдущая → TG20 &#124; Следующая ▶ → TG20 / Назад → TG04 | catalog.models.list(kind=video); пагинация предлагается 5 моделей, только доступные переходы; empty: «Нет доступных моделей.» + Назад; A/E/N/P |
| TG21 / TG20 | «{modelName}\n{purpose}\nДопустимые входы: {inputsSummary}.\nТарификация: {pricingDescription}.» | [G] Выбрать модель → TG22 / Назад → TG20 | catalog.model.read; capability/version/availability; unknown cost: «Расчёт стоимости временно недоступен.»; выбор не резервирует; A/E/N/P |
| TG22 / TG21 | «{modelName}\nВведите запрос и разрешённые материалы.\n{fieldInstructions}\n{draftSummary}» | Параметры → TG23 / [G] Рассчитать стоимость → TG24 / Очистить ввод → TG22 / Назад → TG21 | generation.draft.save/clear; attachment.validate; quote.preview по Рассчитать; недостающий ввод оставляет экран: «Заполните поле: {fieldLabel}.»; A/E/N/P |
| TG23 / TG22 | «{modelName} — параметры\n{parameterSummary}\nВыберите параметр.» | {parameterLabel}: {value} → TG90 (каждый отдельной строкой) / Готово → TG22 / Назад → TG22 | capability.read; draft.patch; empty: «У этой модели нет дополнительных параметров.» + Готово/Назад; неизвестный параметр отвергается; A/E/N/P |
| TG24 / TG22 | «Подтверждение генерации\nМодель: {modelName}.\nПараметры: {inputSummary}.\nЕдиница тарификации: {billingUnit}.\nСтоимость: {price}.\nДоступный баланс: {balance}.\nПредложение действительно до: {expiresAt}.» | [G] Подтвердить → TG25 / Изменить параметры → TG22 / Отменить → TG22 / Назад → TG22 | quote.create/read; job.confirm атомарно reserve+job по Подтвердить; cancel инвалидирует quote без списания; insufficient: «Недостаточно средств.» + Пополнить баланс→TG51/Изменить параметры/Назад; expired: «Расчёт устарел. Рассчитайте стоимость снова.» → input; A/E/N/P |
| TG25 / TG24 | «Задание {publicJobRef}\nМодель: {modelName}.\nСтатус: {localizedState}.\n{stateExplanation}» | Обновить статус → TG25 / Отменить задание → TG91 (только если cancelAllowed) / Открыть результат → TG81 (только succeeded) / Моя библиотека → TG05 / Назад → TG04 | job.read; queued/dispatching/uncertain/succeeded/failed/cancelled; возвращение Назад не отменяет job; failed: «Генерация не завершена. {settlementExplanation}»; нет job: E; A/E/N/P |
| TG30 / TG04 | «Озвучка текста\nВыберите модель.» | {modelName} → TG31 (каждая модель отдельной строкой) / ◀ Предыдущая → TG30 &#124; Следующая ▶ → TG30 / Назад → TG04 | catalog.models.list(kind=audio, capability=audio.speech); пагинация предлагается 5 моделей, только доступные переходы; empty: «Нет доступных моделей.» + Назад; A/E/N/P |
| TG31 / TG30 | «{modelName}\n{purpose}\nДопустимые входы: {inputsSummary}.\nТарификация: {pricingDescription}.» | [G] Выбрать модель → TG32 / Назад → TG30 | catalog.model.read; capability/version/availability; unknown cost: «Расчёт стоимости временно недоступен.»; выбор не резервирует; A/E/N/P |
| TG32 / TG31 | «{modelName}\nВведите запрос и разрешённые материалы.\n{fieldInstructions}\n{draftSummary}» | Параметры → TG33 / [G] Рассчитать стоимость → TG34 / Очистить ввод → TG32 / Назад → TG31 | generation.draft.save/clear; attachment.validate; quote.preview по Рассчитать; недостающий ввод оставляет экран: «Заполните поле: {fieldLabel}.»; A/E/N/P |
| TG33 / TG32 | «{modelName} — параметры\n{parameterSummary}\nВыберите параметр.» | {parameterLabel}: {value} → TG90 (каждый отдельной строкой) / Готово → TG32 / Назад → TG32 | capability.read; draft.patch; empty: «У этой модели нет дополнительных параметров.» + Готово/Назад; неизвестный параметр отвергается; A/E/N/P |
| TG34 / TG32 | «Подтверждение генерации\nМодель: {modelName}.\nПараметры: {inputSummary}.\nЕдиница тарификации: {billingUnit}.\nСтоимость: {price}.\nДоступный баланс: {balance}.\nПредложение действительно до: {expiresAt}.» | [G] Подтвердить → TG35 / Изменить параметры → TG32 / Отменить → TG32 / Назад → TG32 | quote.create/read; job.confirm атомарно reserve+job по Подтвердить; cancel инвалидирует quote без списания; insufficient: «Недостаточно средств.» + Пополнить баланс→TG51/Изменить параметры/Назад; expired: «Расчёт устарел. Рассчитайте стоимость снова.» → input; A/E/N/P |
| TG35 / TG34 | «Задание {publicJobRef}\nМодель: {modelName}.\nСтатус: {localizedState}.\n{stateExplanation}» | Обновить статус → TG35 / Отменить задание → TG91 (только если cancelAllowed) / Открыть результат → TG81 (только succeeded) / Моя библиотека → TG05 / Назад → TG04 | job.read; queued/dispatching/uncertain/succeeded/failed/cancelled; возвращение Назад не отменяет job; failed: «Генерация не завершена. {settlementExplanation}»; нет job: E; A/E/N/P |
| TG40 / TG04 | «Создание песен\nВыберите модель.» | {modelName} → TG41 (каждая модель отдельной строкой) / ◀ Предыдущая → TG40 &#124; Следующая ▶ → TG40 / Назад → TG04 | catalog.models.list(kind=music); пагинация предлагается 5 моделей, только доступные переходы; empty: «Нет доступных моделей.» + Назад; A/E/N/P |
| TG41 / TG40 | «{modelName}\n{purpose}\nДопустимые входы: {inputsSummary}.\nТарификация: {pricingDescription}.» | [G] Выбрать модель → TG42 / Назад → TG40 | catalog.model.read; capability/version/availability; unknown cost: «Расчёт стоимости временно недоступен.»; выбор не резервирует; A/E/N/P |
| TG42 / TG41 | «{modelName}\nВведите запрос и разрешённые материалы.\n{fieldInstructions}\n{draftSummary}» | Параметры → TG43 / [G] Рассчитать стоимость → TG44 / Очистить ввод → TG42 / Назад → TG41 | generation.draft.save/clear; attachment.validate; quote.preview по Рассчитать; недостающий ввод оставляет экран: «Заполните поле: {fieldLabel}.»; A/E/N/P |
| TG43 / TG42 | «{modelName} — параметры\n{parameterSummary}\nВыберите параметр.» | {parameterLabel}: {value} → TG90 (каждый отдельной строкой) / Готово → TG42 / Назад → TG42 | capability.read; draft.patch; empty: «У этой модели нет дополнительных параметров.» + Готово/Назад; неизвестный параметр отвергается; A/E/N/P |
| TG44 / TG42 | «Подтверждение генерации\nМодель: {modelName}.\nПараметры: {inputSummary}.\nЕдиница тарификации: {billingUnit}.\nСтоимость: {price}.\nДоступный баланс: {balance}.\nПредложение действительно до: {expiresAt}.» | [G] Подтвердить → TG45 / Изменить параметры → TG42 / Отменить → TG42 / Назад → TG42 | quote.create/read; job.confirm атомарно reserve+job по Подтвердить; cancel инвалидирует quote без списания; insufficient: «Недостаточно средств.» + Пополнить баланс→TG51/Изменить параметры/Назад; expired: «Расчёт устарел. Рассчитайте стоимость снова.» → input; A/E/N/P |
| TG45 / TG44 | «Задание {publicJobRef}\nМодель: {modelName}.\nСтатус: {localizedState}.\n{stateExplanation}» | Обновить статус → TG45 / Отменить задание → TG91 (только если cancelAllowed) / Открыть результат → TG81 (только succeeded) / Моя библиотека → TG05 / Назад → TG04 | job.read; queued/dispatching/uncertain/succeeded/failed/cancelled; возвращение Назад не отменяет job; failed: «Генерация не завершена. {settlementExplanation}»; нет job: E; A/E/N/P |

### Ввод и динамические поля

После выбора модели сервер возвращает версию capability и упорядоченные descriptors: key, русское label/description, type, required, default, min/max/step, enum values, MIME/count/size, взаимные ограничения и billing impact. У каждого editable descriptor один переход в TG90; порядок `displayOrder`, tie-break key. Не придумывать одинаковые ratio/quality/voice/duration для всех моделей.

Текстовые входы — обычные сообщения пользователя, не reply-команды. Точное приглашение prompt: «Отправьте текст запроса. Максимум: {maxCharacters} символов.»; speech: «Отправьте текст для озвучки. Максимум: {maxCharacters} символов.»; music prompt/lyrics — отдельные поля, только если поддержаны. Для file: «Отправьте {fieldLabel}. Разрешено: {mimeList}; максимум {maxFiles} файлов по {maxBytesLabel}.». Фото студия допускает text+image или image+image лишь при capability; video — исходное видео/кадры лишь при capability; speech — голос/reference audio лишь при capability; music — lyrics/reference audio лишь при capability. Отсутствие capability не трактуется как поддержка.

Валидация сервером: UTF-8/длина, тип, bounds, enum, duration, ratio, quality, голос, required, зависимости, MIME по содержимому, размер/число и ownership загрузок. Ошибка: «Не удалось принять {fieldLabel}: {safeValidationReason}.»; draft сохраняет последний валидный ввод, деньги не меняются. Пересланный документ не даёт прав на чужой stored media. Альбом Telegram собирается bounded и валидируется как единый набор; пределы и таймаут согласуются с provider contract, не бессрочное ожидание. Сообщение вне активного input: «Выберите действие в меню.» и TG01; административную команду из текста пользователя не исполнять.

Каждое изменение inputs, модели, capability/route/tariff версии инвалидирует quote. Quote содержит fingerprint inputs, versions, server integer price, expiry, user; callback не передаёт цену. Подтверждение с same idempotency key/payload возвращает тот же job; другой payload — conflict и новый расчёт. Нельзя создать job по чужому quote, истёкшему quote или выключенной модели. Неизвестная себестоимость блокирует новый платный запуск.

Локализация статусов: queued «В очереди»; dispatching «Передаётся провайдеру»; uncertain «Результат уточняется»; succeeded «Готово»; failed «Ошибка»; cancelled «Отменено». Для uncertain: «Запрос мог быть принят. Мы проверяем результат. Повторный платный запуск не выполняется.» Кнопка обновления читает durable job; polling не создаёт новую генерацию/meaningful activity. Cancel после dispatch — запрос отмены, а не обещание остановки и возврата; финансовый исход определяется settlement. На cancelled: «Задание отменено. {settlementExplanation}». Нельзя сообщать «средства возвращены» до durable release/refund.

## 4. Кабинет, пополнение и история

| ID / родитель | Точный текст | Клавиатура и переходы | Операции / особые состояния |
|---|---|---|---|
| TG50 / TG01 | «Личный кабинет\nДоступный баланс: {balance}.\nВ резерве: {reserved}.» | [G] Пополнить баланс → TG51 / История операций → TG55 / Профиль / настройки → TG57 / Назад → TG01 | account.balance.read; ledger единственный источник; недоступный баланс не ноль |
| TG51 / TG50 | «Пополнение баланса\nВыберите способ оплаты.» | {gatewayName} → TG52 (каждый отдельной строкой) / Назад → TG50 | payments.gateways.list; при всех выключенных точный текст «На данный момент пополнения не принимаются» + Назад; disabled gateway direct callback также запрещён |
| TG52 / TG51 | «{gatewayName}\nВыберите сумму пополнения.\n{currencyExplanation}» | {presetLabel} → TG53 (каждый отдельной строкой, order сервера) / Назад → TG51 | payments.presets.list; empty: «Для этого способа оплаты нет доступных сумм.»; произвольная сумма не добавляется без контракта |
| TG53 / TG52 | «Подтвердите пополнение\nСпособ: {gatewayName}.\nК оплате: {externalAmount}.\nК зачислению: {creditAmount}.\n{paymentTerms}» | [G] Перейти к оплате → TG54 / Отменить → TG52 / Назад → TG52 | payment.invoice.create; immutable currency/preset/version; idempotency; конфигурация изменилась: новый preview; invoice не credit |
| TG54 / TG53 | «Счёт {publicInvoiceRef}\nСумма: {externalAmount}.\nСтатус: {paymentState}.\n{paymentExplanation}» | [U] Оплатить → проверенный invoice URL (только payable) / Проверить оплату → TG54 / История операций → TG55 / Назад → TG50 | payment.invoice.read/reconcile; Telegram native invoice выставляется только разрешённым gateway adapter; paid подтверждает только trusted server event, не кнопка/redirect; expired/failed/cancelled показывают исход без фиктивного зачисления; pending: «Подтверждение оплаты ещё не получено.» |
| TG55 / TG50 | «История операций\nСтраница {page}.» | {dateShort} · {operationType} · {signedAmount} → TG56 (одна строка на событие) / ◀ Предыдущая → TG55 &#124; Следующая ▶ → TG55 / Назад → TG50 | ledger.history.list; предлагается 5 строк; empty: «Операций пока нет.»; PAID/manual/referral/reserve/capture/release/refund различимы, а не всё «оплата» |
| TG56 / TG55 | «Операция {publicOperationRef}\nТип: {operationType}.\nСумма: {signedAmount}.\nДата: {date} ({timezone}).\nСтатус: {operationState}.\nОснование: {safeReason}.» | Назад → origin TG55/TG63 с тем же cursor | ledger.operation.read; только owned; не раскрывать provider secrets/чужого actor; исправление ledger не доступно |
| TG57 / TG50 | «Профиль / настройки\nTelegram ID: {telegramUserId}.\nИмя: {displayName}.\nСогласие: {consentVersion}.\nЧасовой пояс: {timezone}.» | Документы и согласие → TG58 / Назад → TG50 | account.profile.read; displayName не authority; editable timezone не обещается до решения |
| TG58 / TG57 | «Документы и согласие\nПринятая версия: {acceptedVersion}.\nАктуальная версия: {currentVersion}.» | Пользовательское соглашение → TG73 &#124; Политика конфиденциальности → TG74 / Обновить согласие → TG02 (если нужно) / Назад → TG57 | consent.history/current.read; не раскрывает чужую историю |

## 5. Рефералы, поддержка, информация

| ID / родитель | Точный текст | Клавиатура и переходы | Операции / особые состояния |
|---|---|---|---|
| TG60 / TG01 | «Реферальная система\nВыберите раздел.» | Моя ссылка → TG61 / Статистика / начисления → TG62 / Условия программы → TG64 / Назад → TG01 | referral.policy.read; unknown policy: условия временно недоступны, не выдумывать ставку |
| TG61 / TG60 | «Моя реферальная ссылка\n{referralUrl}\nПередайте эту ссылку другу.» | Назад → TG60 | referral.link.read; HTTPS Telegram deep link с opaque attribution code, не userId; link не credential, её пересылка ожидаема; нельзя менять immutable inviter |
| TG62 / TG60 | «Статистика / начисления\nПриглашено: {invitedCount}.\nНачислено: {rewardAmount}.\nДолг по корректировкам: {debtAmount}.» | История начислений → TG63 / Назад → TG60 | referral.summary.read; empty: нули только подтверждённые; личности/балансы рефералов не выдаются |
| TG63 / TG62 | «Реферальные начисления\nСтраница {page}.» | {dateShort} · {rewardState} · {signedAmount} → TG56 (owned ledger event) / ◀ Предыдущая → TG63 &#124; Следующая ▶ → TG63 / Назад → TG62 | referral.history.list; 5 строк предложено; empty: «Начислений пока нет.»; TG56 возврат в TG63 по сохранённому origin |
| TG64 / TG60 | «Условия программы\n{publishedReferralTerms}\nВерсия: {policyVersion}.» | Назад → TG60 | referral.policy.read; только опубликованная policy; новая рекомендация top-up reward 500 bps не объявляется действующей до R1-D05; historical capture не переписывается |
| TG65 / TG01 | «Тех. поддержка\nВыберите действие.» | Создать обращение → TG66 / Мои обращения → TG68 / Назад → TG01 | support.policy.read; доступ без A ограничен идентифицированным собственным обращением по действующей policy; не чтение защищённых счетов |
| TG66 / TG65 | «Новое обращение\nОпишите проблему. Не отправляйте пароли, токены и платёжные реквизиты.\n{attachmentInstructions}» | Проверить обращение → TG67 / Отменить → TG65 / Назад → TG65 | support.draft.save/validate; cooldown: «Новое обращение можно создать через {remaining}.» + Назад; report-ban: «Создание обращений ограничено. {safeReason}» + Мои обращения/Назад; допустимые файлы только после capability поддержки |
| TG67 / TG66 | «Проверьте обращение\n{textPreview}\nВложения: {attachmentCount}.» | [G] Отправить обращение → TG69 / Изменить → TG66 / Отменить → TG65 / Назад → TG66 | support.ticket.create; атомарные cooldown/ban/revision/idempotency; параллельные submit не два ticket; success только durable ticket, delivery failure группы не отменяет ticket |
| TG68 / TG65 | «Мои обращения\nСтраница {page}.» | {publicTicketRef} · {ticketState} → TG69 / ◀ Предыдущая → TG68 &#124; Следующая ▶ → TG68 / Назад → TG65 | support.ticket.list; предлагается 5; empty: «Обращений пока нет.» |
| TG69 / TG68 | «Обращение {publicTicketRef}\nСтатус: {ticketState}.\nСоздано: {date} ({timezone}).\n{ticketText}\nПоследний ответ: {lastReply}.» | История переписки → TG70 / Ответить → TG71 (если разрешено) / Назад → TG68 | support.ticket.read; после TG67 создание тоже возвращается в TG68; closed ticket: reply недоступен с объяснением; cooldown не мешает чтению/ответу |
| TG70 / TG69 | «Переписка {publicTicketRef}\n{messagePage}» | ◀ Предыдущая → TG70 &#124; Следующая ▶ → TG70 / Ответить → TG71 (если разрешено) / Назад → TG69 | support.messages.list; 5 сообщений предложено, порядок по timestamp+ID; empty: «Ответов пока нет.»; только safe text/owned media |
| TG71 / TG69 | «Ответ на обращение {publicTicketRef}\nОтправьте текст ответа.\n{attachmentInstructions}» | [G] Отправить ответ → TG69 / Отменить → TG69 / Назад → TG69 | support.reply.draft/save/create; preview принятого текста до submit в том же сообщении; empty: «Введите текст ответа.»; закрыто во время ввода → TG69 без отправки |
| TG72 / TG01 | «Информация\nВыберите раздел.» | Пользовательское соглашение → TG73 / Политика конфиденциальности → TG74 / Помощь / правила теста → TG75 / Назад → TG01 | legal/help.current.read; публичный безопасный контент |
| TG73 / TG72 | «Пользовательское соглашение\nВерсия: {version}. Действует с: {effectiveAt}.\n{legalPage}» | ◀ Предыдущая → TG73 &#124; Следующая ▶ → TG73 / Назад → origin TG72/TG02/TG58 | legal.published.read(kind=terms); страницы в пределах Telegram message limit, hash/version snapshot не смешивать; empty: «Документ временно недоступен.»; consent accept блокируется без обеих версий |
| TG74 / TG72 | «Политика конфиденциальности\nВерсия: {version}. Действует с: {effectiveAt}.\n{legalPage}» | ◀ Предыдущая → TG74 &#124; Следующая ▶ → TG74 / Назад → origin TG72/TG02/TG58 | legal.published.read(kind=privacy); правила TG73 |
| TG75 / TG72 | «Помощь / правила теста\n{publishedHelpPage}» | ◀ Предыдущая → TG75 &#124; Следующая ▶ → TG75 / Назад → TG72 | help.published.read; явно FUNCTIONAL_TEST, ограничения реальных денег/провайдеров; empty: «Помощь временно недоступна.» |

## 6. Результат и служебные экраны

| ID / родитель | Точный текст | Клавиатура и переходы | Операции / особые состояния |
|---|---|---|---|
| TG80 / TG06–TG09 | «Работа {publicWorkRef}\nТип: {kindLabel}.\nДата: {date} ({timezone}).\nМодель: {modelName}.\nЦена генерации: {historicalPrice}.\nСтатус: {localizedState}.\nЗапрос: {fullPrompt}.\nПараметры: {parameterSummary}.» | Просмотр / воспроизведение → TG81 / Скачать → TG82 / Повторить → TG83 / Назад → исходная категория и cursor | library.work.read; длинный prompt разбивается на страницы текста с ◀ Предыдущая/Следующая ▶ до action строк; видимые кнопки по capabilities/status; viewing не generates |
| TG81 / TG80 или TG15/25/35/45 | «Результат {publicWorkRef}\n{resultCaption}» + owned фото/видео/audio/document | Скачать → TG82 / Повторить → TG83 / Назад → точный origin | work.result.read/deliver; несколько файлов — bounded media group и отдельное control message; предел Telegram: owned download, а не public URL; ещё нет: «Результат пока не готов.»; пропал: «Файл временно недоступен. Работа сохранена в библиотеке.» |
| TG82 / TG80 или TG81 | «Файлы работы {publicWorkRef}\nВыберите файл для скачивания.» | {fileName} → отправка owned document, остаётся TG82 (каждый отдельной строкой) / Назад → origin | work.download.authorize/deliver; signed short-lived link только если транспорт не позволяет документ, ограничен владельцем и сроком; expired повторно авторизовать; empty: «Нет доступных файлов.» |
| TG83 / TG80 или TG81 | «Повторить работу\nИсходная модель: {modelName}.\nПараметры будут скопированы. Стоимость будет рассчитана заново.» | [G] Продолжить → TG12/TG22/TG32/TG42 по kind / Отменить → origin / Назад → origin | generation.draft.cloneOwned; никаких старых quotes; недоступна модель: «Исходная модель недоступна. Выберите другую.» → соответствующий список моделей, сохранённый prompt проверяется заново |
| TG90 / TG13/TG23/TG33/TG43 | «{fieldLabel}\n{fieldDescription}\nТекущее значение: {currentValue}.\nДопустимо: {constraints}.» | {enumLabel} → parent (каждый отдельной строкой, если enum) / Сбросить → parent (только nullable/default) / Назад → parent | draft.parameter.patch; text/number/file ввод сообщения; boolean: Да / Нет / Назад; enum pages ◀ Предыдущая/Следующая ▶ если надо; invalid не сохраняется; empty enum блокирует поле и quote |
| TG91 / TG15/TG25/TG35/TG45 | «Отменить задание {publicJobRef}?\n{cancellationExplanation}» | Отменить задание → origin / Продолжить ожидание → origin / Назад → origin | job.cancel.request; danger у Отменить задание; queued safe cancel/release атомарно; late result/reconcile не теряется; повтор возвращает прежний outcome |

Для карточки и результата origin возврата хранится сервером, а не принимается как произвольный экран из callback. TG82 выдаёт только файлы текущего owner; пересылка сообщения не делегирует доступ. Текст `fullPrompt` и длинные параметры имеют bounded страницы; отправка секретов/внутреннего provider payload запрещена. Историческая работа с неизвестной ценой остаётся доступной. Точная цена новых работ берётся из immutable quote/settlement.

## 7. Reply-клавиатура и launch

| Режим | Точное расположение | Тип / действие / ограничения |
|---|---|---|
| Допущенный пользователь с актуальным consent | `Приложение` — одна строка, одна кнопка | [W], launch user origin `https://flowgen.jcmir.ru/`; текущая authority на backend, user scope |
| Текущий администратор | `Приложение` &#124; `Админ панель` — один ряд, две кнопки (расположение предлагается R1-D03) | [W], admin origin предложен `https://admin.flowgen.jcmir.ru/`; отдельный admin scope, равные полномочия ADMIN, Global_admin защищён; никакой inline копии admin меню |
| Нет допуска/неактуальный consent | убрать защищённую reply-клавиатуру; показывать TG02/TG03 | Не оставлять launch как обход; ранее выданная кнопка не даёт доступа |
| Отозванная роль | на следующем взаимодействии оставить только `Приложение`, если пользователь допущен | Старая кнопка/сессия немедленно отклоняется сервером, независимо от обновления UI |

Других текстовых reply-команд нет. Цвет нейтральный, штатная клавиатура Telegram; нельзя обещать style для ReplyKeyboardButton. Не считать текущий keyboard launch автоматически подписанным initData. Простой Telegram ID в URL, initDataUnsafe и долгоживущий bearer в клавиатуре запрещены как proof. Поддерживаемый механизм выбирается только по отдельно разрешённому [LAUNCH_EXPERIMENT](LAUNCH_EXPERIMENT.md); если safe one-click невозможен, требуется доказанный platform blocker и решение владельца, а не обязательный `/miniapp` или второй клик. Ошибка launch: «Не удалось подтвердить вход. Вернитесь в бот и повторите открытие.»; server session не создаётся по неподтверждённым данным. Сам этот документ эксперимент не запускает.

## 8. Полное дерево переходов

```text
/start, /menu → A → TG02 (consent) / TG03 (недопуск) / TG01
TG01 → TG04 / TG50 / TG60 / TG65 / TG72
TG04 → TG05 / TG10 / TG20 / TG30 / TG40
TG05 → TG06 / TG07 / TG08 / TG09 → TG80
TG10 → TG11 → TG12 ↔ TG13 ↔ TG90; TG12 → TG14 → TG15
TG20 → TG21 → TG22 ↔ TG23 ↔ TG90; TG22 → TG24 → TG25
TG30 → TG31 → TG32 ↔ TG33 ↔ TG90; TG32 → TG34 → TG35
TG40 → TG41 → TG42 ↔ TG43 ↔ TG90; TG42 → TG44 → TG45
TG15/TG25/TG35/TG45 ↔ TG91; succeeded → TG81
TG80 → TG81 / TG82 / TG83; TG81 → TG82 / TG83
TG83 → TG12/TG22/TG32/TG42 либо соответствующий models list
TG50 → TG51 → TG52 → TG53 → TG54; TG54 → TG55
TG50 → TG55 → TG56; TG50 → TG57 → TG58 → TG02/TG73/TG74
TG60 → TG61 / TG62 / TG64; TG62 → TG63 → TG56
TG65 → TG66 → TG67 → TG69; TG65 → TG68 → TG69 ↔ TG70/TG71
TG72 → TG73/TG74/TG75; TG02/TG58 → TG73/TG74 → сохранённый origin
Reply Приложение → user launch; Reply Админ панель → admin launch (proof PREPARED_NOT_RUN)
```

Каждое ребро Назад задано в реестре; коллекции и dynamic enum имеют self-edge pagination. Подтверждение/отмена не скрытые команды: TG14/24/34/44 confirm создаёт job; их Cancel возвращает input и инвалидирует только quote; TG91 cancel отдельная мутация durable job. TG53 Cancel не отменяет уже подтверждённый банковский платёж. Назад из TG54 лишь навигация, pending invoice продолжает reconciliation. Разрешение поддержки без допуска не расширяет protected backend scope.

## 9. Callback-контракт

Предлагаемый формат `r1:<handle>`: ASCII prefix и криптографически случайный base64url opaque handle из 24 байт (32 символа), всего 35 UTF-8 bytes, строго меньше Telegram 64 bytes. Это проект формата, не новая authority. Хранилище handle содержит current userId, telegramUserId, chatId, messageId/active message binding, screenId, action enum, owned resource reference, pagination snapshot/cursor, draft revision, quote reference, capability/version, expiry, consumed/result reference, server idempotency key. Эти значения не помещаются целиком в callback. Серверный generated handle не равен Telegram ID, work ID или цене.

Рекомендация TTL: навигация 24 часа, мутации 15 минут; quote expiry отдельно по FINANCE, никогда не продлевается callback TTL. Значения TTL — инженерные рекомендации до согласования в реализации. Для handle проверяются случайность, exact lookup, expiry, actor/chat ownership, текущая authority, expected revision и ownership всех ресурсов. Read handles допускают повтор; mutation handles повторяют сохранённый результат. Handle mutation не может менять payload после preview. Не передавать полный prompt, секреты, произвольный URL/route/SQL, счётчик цены, balance или raw identity. Даже подписанный launch proof лишь основание серверной верификации; ни callback, ни клиентский ID/price не заменяют trusted authority и серверный расчёт.

| Action enum (значение хранится сервером) | Источник → цель | Вход из доверенного server state | Серверная операция / повтор / отказ |
|---|---|---|---|
| CB01 — NAV_OPEN / NAV_BACK | все строки реестра → разрешённый target/origin | screen, origin, parent stack | read only; reauthorize; invalid → TG01/TG02/TG03 |
| CB02 — PAGE_NEXT / PAGE_PREVIOUS | TG06–09, models, TG55/63/68/70/73–75/80/90 → self | signed server cursor/snapshot/filter | list/read; cursor отсутствует — не рисовать; не число страницы от клиента |
| CB03 — MODEL_SELECT | TG11/21/31/41 → input | model binding, capability revision, category | draft.selectModel; availability check; старый quote invalid |
| CB04 — INPUT_CLEAR / INPUT_SAVE | input → input | active owned draft и attachment refs | draft.update; reject stale revision; message input связывается с active draft, не с текстовым ID |
| CB05 — PARAM_OPEN / PARAM_SET / PARAM_RESET | params ↔ TG90 | descriptor key/value из capability, revision | validate+patch; нет произвольного JSON path; defaults только capability |
| CB06 — QUOTE_CREATE | input → TG14/24/34/44 | validated immutable draft fingerprint | quote.create; никакого reserve; provider unknown → block |
| CB07 — QUOTE_CANCEL | quote → input | own quote ref | quote.invalidate; идемпотентно; не отмена job |
| CB08 — JOB_CONFIRM | quote → status | own valid quote, server idempotency key | атомарный reserve+job/outbox; replay same job; changed payload conflict; dispatch вне транзакции |
| CB09 — JOB_REFRESH | status → self/result | owned job | job.read; не платный retry |
| CB10 — JOB_CANCEL_PREVIEW / JOB_CANCEL_CONFIRM | status ↔ TG91 | job revision/cancelAllowed | job.cancel; гонка completion решается durable state; неизвестный outcome reconcile |
| CB11 — WORK_OPEN / RESULT_OPEN / DOWNLOAD | library/card/status → TG80/81/82 | owned kind/work/media ref | ownership на каждом read/delivery; чужой → generic not_found |
| CB12 — WORK_REPEAT | TG83 → input/models | owned work, fresh draft identity | clone only inputs; fresh capability and quote, старый charge не копируется |
| CB13 — PAYMENT_GATEWAY / PAYMENT_PRESET | TG51 → TG52 → TG53 | active gateway/preset revision | preview only; отключение проверяется заново |
| CB14 — INVOICE_CREATE / INVOICE_REFRESH | TG53 → TG54 → self | immutable preview/key/own invoice | invoice.create/read/reconcile; redirect не credit, webhook не callback пользователя |
| CB15 — LEDGER_OPEN / REFERRAL_OPEN | TG55/63/60–64 → detail | owned event/policy/link | read only; manual не real payment, referral attribution immutable |
| CB16 — TICKET_DRAFT / TICKET_PREVIEW / TICKET_CREATE | TG66 → TG67 → TG69 | own draft, approved media, key | atomic policy/cooldown/create/outbox; UI success после durable create |
| CB17 — TICKET_OPEN / REPLY_CREATE | TG68/69/70/71 → detail | own ticket, reply draft/revision/key | scoped ownership и current ticket state; cooldown не reply limit |
| CB18 — LEGAL_READ / CONSENT_ACCEPT | TG02/58/72 → legal/корень | exact published legal hashes/version, actor | current version check; accept race → reread; отказ не grant |
| CB19 — CAMPAIGN_CLICK / POLL_ANSWER | сообщение кампании → approved destination / остаётся poll | delivery/button handle; native poll ID mapping | [COMMUNICATION_CONTRACT](COMMUNICATION_CONTRACT.md): verify reachable/owned mapping, dedupe clicks/answers; не отдельное главное меню; callback-answer «Ответ сохранён.» только после durable update |

URL-кнопки оплаты, referral link и кампаний не являются callback авторизацией. Кампанийные кнопки — версия контента и утверждённые labels/order, не свободная подмена главного дерева. Poll_answer — отдельный Telegram update, обрабатывается по nonanonymous mapping и последнему ответу, не доверяется option ID без принадлежности poll. Изменение/withdrawal ответа сохраняется; нажать ссылку не значит прочитать сообщение. Административные callback старого Admin Edition требуют актуальных DB прав и не дают обхода нового admin scope.


### Сопоставление серверных операций S3

Ниже — согласованные ID разделов [BACKEND_CONTRACTS](BACKEND_CONTRACTS.md); семантические имена операций в реестре являются деталями этих контрактов, а не вторым реестром сервисов. HTTP передаёт Telegram int64 как decimal string без потери точности; внутренний UUID остаётся отдельным идентификатором.

| Контракт | Экраны и операции |
|---|---|
| BC01 session / identity | TG01–03, TG57; verified actor и launch reply |
| BC02 admins; BC03 admission / testers | текущие проверки A всех экранов, состав reply; закрытый режим и отзыв |
| BC04 catalog / capabilities; BC05 routes / providers | TG04, TG10–13, TG20–23, TG30–33, TG40–43, TG90; availability и версия inputs |
| BC06 quote; BC07 jobs / settlement | TG14–15, TG24–25, TG34–35, TG44–45, TG91; confirm/reserve/reconcile |
| BC08 works | TG05–09, TG80–83; owned library/result/download/repeat |
| BC09 statistics / events | meaningful events и счётчики TG62; не считать polling activity |
| BC10 segments; BC11 campaigns / polls / clicks | callback сообщения кампании и poll_answer; доставка не добавляет главное меню |
| BC12 gateways / top-ups | TG50–56; balance/history принадлежат существующему учётному контуру, invoice не новый кошелёк |
| BC13 manual credits | только отображение исторического ledger события TG55–56; Telegram user не получает admin credit action |
| BC14 referral | TG60–64; policy/link/rewards/debt |
| BC15 legal | TG02, TG58, TG72–75; published hash и consent |
| BC16 support / report bans | TG65–71; cooldown, scoped ban, owned tickets |
| BC17 notifications; BC18 settings / audit | durable outbox для событий, актуальные настройки и audit мутаций; нет публичного admin inline меню |

## 10. Условия последующей приёмки и незакрытые параметры

Проверки после отдельного разрешения реализации: все 5 верхних пунктов и Back; GIF identity; четыре library категории и размеры 0/1/5/6/10/11; полная цепочка 4 студий в Telegram и соответствие четырём Mini App цепочкам; два независимых аккаунта на list/read/download/repeat/cancel; устаревший callback, отозванный admin, reconsent, parallel confirm и restart; expired quote и изменённый тариф; uncertain dispatch без платного retry; disabled studio/model/gateway; all-gateways-off exact text; success только после durable settlement/credit/ticket; fallback цветов Android/iOS/Desktop при наличии; launch только с реальным подтверждённым proof. Эти проверки здесь **не выполнялись**.

Реестр решений остаётся единственным: [R1-D01–D09](DECISIONS.md), все девять — **RECOMMENDED_PENDING_OWNER_APPROVAL**. Детализация не закрывает их автоматически. Конкретный остаток S1:

- D01: защищённый Global_admin и утверждённый roster, миграция рангов и closed-mode допуск; права не выводятся из текста username.
- D02: admin origin, разрешённые аккаунты/клиенты для launch proof; `PREPARED_NOT_RUN`, отсутствие доказательства не объявляется доказанным platform blocker.
- D03: 32 графемы, точная identity прежнего GIF при расхождении assets/VDS, предложенные подменю кабинета/рефералов/поддержки/информации; layout двух admin reply-кнопок и дополнительные paging defaults.
- D04: единица/FX/markup bounds/rounding, routing policy, quote TTL и limit inputs по каждой модели; неизвестное блокирует запуск, не имеет фиктивного default price.
- D05: 500 bps как предложенная тестовая ставка; basis, snapshot, cutoff, pending invoices, refund/chargeback/debt; условия в TG64 должны следовать опубликованной policy.
- D06: timezone, meaningful activity и attribution clicks; Telegram API acceptance не «прочитано».
- D07: manual funding category и тестовый лимит 100000 внутренних токенов; показ в истории отдельно от платежа.
- D08: cooldown 5 минут/диапазон/0-off; MIME/размер/число изображений, storage, публикация legal/reconsent и тестовые groups/topics; текущий текстовый support не объявляется поддерживающим изображения.
- D09: approved provider hosts, secret storage, три template вида и capability limits; это серверные ограничения, не свободный пользовательский URL.

Любой численный engineering default сверх исходных требований — предложение, а не обход владельца. Программный код, SQL, runtime и внешние системы этим документом не изменяются.

Учёт S1: **64 уникальных экранов/меню**, определённых строками TG01–TG91 с пропусками нумерации; 24 экрана четырёх студий включены в это число. Динамические модели, параметры, страницы, error/empty варианты и две reply-кнопки не считаются дополнительными уникальными экранами. Все 64 строки наследуют A/E/N/P и имеют уточнения в своей строке.

## 11. Адресный аудит действий DOC-FINALIZATION-03

[TELEGRAM_ACTION_MAP.json](TELEGRAM_ACTION_MAP.json) — производное представление приведённых ниже действий, не новая authority, не runtime schema и не HTTP router. Имена операций остаются семантическими операциями BC01–BC18. Telegram вызывает общий BC напрямую; отсутствие API_ID объясняется этим транспортом и не добавляет HTTP-операций к 126 существующим.

CB01–CB19 — адреса строк callback-контракта §9, а не значения в wire payload. Каждый callback использует `r1:<handle>` и полный A/E/N/P. Кнопки навигации выполняют указанное авторизованное чтение; клиентского локального обхода BC нет. URL и reply Web App не callback: их N/A явно указан в таблице/JSON. Message input (prompt, permitted file, text/number parameter, support draft/reply) — Telegram update, привязанный сервером к active owned draft/revision; BC04 `generation.draft.save` / `attachment.validate` / `draft.parameter.patch`, BC16 `support.draft.save/validate` / `support.reply.draft/save`. Они не являются скрытыми кнопками или новыми экранами; повтор update дедуплицируется по update identity, сохраняется только допустимая текущая revision.

`row` — номер строки **шаблона выбранного варианта**, начиная с 1; кнопки с одним row стоят слева направо в порядке записей. Динамическая строка `{…}` разворачивается в N отдельных строк в server order, N=0 удаляет слот. Физический номер каждой следующей строки = её row + сумма (N−1) для предшествующих динамических слотов; пагинация без курсора удаляется, остальные строки сдвигаются вверх. В библиотеке N≤5. Это даёт точное расположение при любом размере коллекции без выдуманного фиксированного row для шестого элемента. Literal `/` и `|` внутри labels не разделяют кнопки. Вариант `temporary_read_error` заменяет ready-клавиатуру; на TG01 его Назад означает безопасный возврат TG01 без появления Back в ready главном меню. `insufficient_funds` и `report_ban` заменяют ready-клавиатуру согласно §3/§5. Все прочие empty/disabled варианты оставляют только разрешённые чтения и последний Back по §1, без мутаций.

TG90: enum ready — N enum строк, nullable/default reset, последняя Back; `enum_paged` вставляет pagination между enum строками и reset, сдвигая reset/Back. Boolean заменяет enum/reset тремя строками «Да», «Нет», «Назад»; text/number/file не рисует enum/boolean, принимает сообщение и показывает reset (если разрешён)/Back. TG80 pagination появляется только при длинном prompt перед строками действий. Ready TG15/25/35/45 cancel только при cancelAllowed, result только succeeded; TG69/70 reply только replyAllowed; TG54 URL только payable. Недоступные условные строки удаляются. TG04 disabled studio остаётся TG04 с точным объяснением §2 вместо перехода к новым моделям. TG83 недоступная исходная модель направляет в список моделей того же kind; цена/quote не копируются. TG56 Back использует сохранённый TG55 **или TG63**, включая snapshot/cursor. TG73/74 Back — точный источник TG02/TG58/TG72. TG90/91 и media screens используют только server-owned origin из перечисленных альтернатив.

Ошибки каждой строки: профиль E + особые состояния исходного экрана в §2–6; неизвестный результат мутации сверяется с durable idempotency outcome, повтор не создаёт второй job/invoice/ticket/reply. Навигация и delivery заново проверяют ownership; «message is not modified» — no-op. Назад/Отменить в draft/preview не отменяет durable job/payment. Quote Back/Изменить/Отменить инвалидируют quote. Все численные параметры/TTL/layout proposals остаются R1-D01–D09 pending; launch `PREPARED_NOT_RUN`, не PASS.

### Паритет с 38 пользовательскими экранами

| U-ID | Telegram / адресный смысл |
|---|---|
| U01 | Reply TG01 «Приложение»: BC01 proof exchange; отдельный web transport, gate PREPARED_NOT_RUN |
| U02 | TG02/TG58, exact current legal version/hash; refusal не grant |
| U03 | TG01, ровно пять верхних пунктов |
| U04 | TG04, тот же studio availability |
| U05/U06/U07/U08 | TG10/TG20/TG30/TG40, kind image/video/audio/music |
| U09 | TG11/TG21/TG31/TG41, model/capability/pricing |
| U10 | TG12/13/22/23/32/33/42/43/TG90 и TG83 fresh draft |
| U11 | Message attachments в TG12/22/32/42/TG90: owned approved uploads, capability bounds |
| U12 | TG14/24/34/44, immutable quote и atomic confirm |
| U13 | TG15/25/35/45/TG91, durable state/cancel/reconcile |
| U14 | TG80–83, owned result/download/repeat, без повторного dispatch |
| U15 | TG05, четыре library kind |
| U16/U17/U18/U19 | TG06/TG07/TG08/TG09, same five-item snapshot cursor |
| U20 | TG50, existing account/ledger |
| U21 | TG51, active gateways/all-off exact text |
| U22 | TG52/TG53, immutable preset/version preview |
| U23 | TG53/TG54, invoice create/read/reconcile, redirect не credit |
| U24 | TG55, owned paginated history; browser period/type controls — presentation refinement Mini App, Telegram показывает тот же ledger без отдельных filter controls |
| U25 | TG56, owned receipt; TG63 origin сохраняется. Related owned invoice/job details доступны через собственные BC read, не скрытая TG кнопка |
| U26 | TG57/TG58: profile/consent. Browser light/dark theme preference — channel-specific N/A для Telegram native UI; timezone read-only, не новая настройка бота |
| U27 | TG60, policy summary |
| U28 | TG61, тот же referral link. Copy/share — native Telegram text/link affordance, не новая inline/reply кнопка и не BC mutation |
| U29 | TG62/TG63/TG56, same owned rewards/debt/history |
| U30 | TG64, published policy only |
| U31 | TG65, same support policy/report-ban scope |
| U32 | TG66/TG67, same atomic create/cooldown/media validation |
| U33 | TG68, owned ticket cursor |
| U34 | TG69/TG70/TG71, owned thread/reply/media; сообщение с owned вложением доставляется с thread, без произвольного media ID |
| U35 | E/disabled/error variants всех TG экранов и TG03; не дополнительный 65-й экран |
| U36 | TG72, public legal/help |
| U37 | TG73/TG74, version/hash snapshot и exact origin |
| U38 | TG75, published help/test constraints |

Различия native copy/share, browser theme/filter controls и split preview/status экранов не создают новую серверную функцию или вторую authority. Общие предметные операции, запреты и ownership одинаковы; one-click launch не заменяется дополнительным действием.

### Проверенные действия

В строке операции `NAV_*` означает только авторизованное чтение/восстановление экрана; конкретный data operation задан его строкой §2–6. Каждая строка ниже наследует A/E/N/P и точные conditional правила выше. `∅` — внешняя цель или одна из перечисленных server-owned альтернатив, не произвольный route.

| Action ID | TG | Вариант | row | Точный label | Target(s) | Callback | BC | Семантическая операция |
|---|---|---|---|---|---|---|---|---|
| TGA001 | TG01 | ready | 1 | Открыть студию | TG04 | CB01 | BC04, BC05 | NAV_OPEN: studio.availability.read |
| TGA002 | TG01 | ready | 1 | Личный кабинет | TG50 | CB01 | BC12 | NAV_OPEN: account.balance.read |
| TGA003 | TG01 | ready | 2 | Реферальная система | TG60 | CB01 | BC14 | NAV_OPEN: referral.policy.read |
| TGA004 | TG01 | ready | 3 | Тех. поддержка | TG65 | CB01 | BC16 | NAV_OPEN: support.policy.read |
| TGA005 | TG01 | ready | 4 | Информация | TG72 | CB01 | BC15 | NAV_OPEN: legal/help.current.read |
| TGA006 | TG01 | temporary_read_error | 1 | Повторить | TG01 | CB01 | BC01, BC03 | read/reconcile current screen via identity/admission/consent.read; never resubmit mutation |
| TGA007 | TG01 | temporary_read_error | 2 | Назад | TG01 | CB01 | BC01, BC03 | NAV_BACK: restore server-owned origin/cursor/draft; reauthorize destination read |
| TGA008 | TG01 | reply | 1 | Приложение | user/admin origin | N/A — reply Web App; LAUNCH_EXPERIMENT gate | BC01, BC03 | SessionIdentity verified one-click launch; scope=user; PREPARED_NOT_RUN |
| TGA009 | TG01 | reply_admin | 1 | Админ панель | user/admin origin | N/A — reply Web App; LAUNCH_EXPERIMENT gate | BC01, BC03, BC02 | SessionIdentity verified one-click launch; scope=admin; PREPARED_NOT_RUN |
| TGA010 | TG02 | ready | 1 | Пользовательское соглашение | TG73 | CB18 | BC15 | legal.published.read(kind=terms) |
| TGA011 | TG02 | ready | 1 | Политика конфиденциальности | TG74 | CB18 | BC15 | legal.published.read(kind=privacy) |
| TGA012 | TG02 | ready | 2 | Принимаю | TG01 | CB18 | BC15 | consent.accept exact current version/hash |
| TGA013 | TG02 | ready | 3 | Отказываюсь | TG03 | CB01 | BC01, BC03 | NAV_OPEN: admission.read |
| TGA014 | TG02 | temporary_read_error | 1 | Повторить | TG02 | CB01 | BC15 | read/reconcile current screen via legal.current.read; never resubmit mutation |
| TGA015 | TG02 | temporary_read_error | 2 | Назад | TG01 | CB01 | BC01, BC03 | NAV_BACK: restore server-owned origin/cursor/draft; reauthorize destination read |
| TGA016 | TG03 | ready | 1 | Проверить доступ | TG01/TG02/TG03 | CB01 | BC01, BC03 | NAV_OPEN: identity/admission/consent.read |
| TGA017 | TG03 | ready | 2 | Информация | TG72 | CB01 | BC15 | NAV_OPEN: legal/help.current.read |
| TGA018 | TG03 | ready | 3 | Тех. поддержка | TG65 | CB01 | BC16 | NAV_OPEN: support.policy.read |
| TGA019 | TG03 | temporary_read_error | 1 | Повторить | TG03 | CB01 | BC01, BC03 | read/reconcile current screen via admission.read; never resubmit mutation |
| TGA020 | TG03 | temporary_read_error | 2 | Назад | TG01 | CB01 | BC01, BC03 | NAV_BACK: restore server-owned origin/cursor/draft; reauthorize destination read |
| TGA021 | TG04 | ready | 1 | Моя библиотека | TG05 | CB01 | BC08 | NAV_OPEN: library.categories.read |
| TGA022 | TG04 | ready | 2 | Фото студия | TG10 | CB01 | BC04, BC05 | NAV_OPEN: catalog.models.list(kind=image) |
| TGA023 | TG04 | ready | 3 | Видео студия | TG20 | CB01 | BC04, BC05 | NAV_OPEN: catalog.models.list(kind=video) |
| TGA024 | TG04 | ready | 4 | Озвучка текста | TG30 | CB01 | BC04, BC05 | NAV_OPEN: catalog.models.list(kind=audio, capability=audio.speech) |
| TGA025 | TG04 | ready | 5 | Создание песен | TG40 | CB01 | BC04, BC05 | NAV_OPEN: catalog.models.list(kind=music) |
| TGA026 | TG04 | ready | 6 | Назад | TG01 | CB01 | BC01, BC03 | NAV_BACK: restore server-owned origin/cursor/draft; reauthorize destination read |
| TGA027 | TG04 | temporary_read_error | 1 | Повторить | TG04 | CB01 | BC04, BC05 | read/reconcile current screen via studio.availability.read; never resubmit mutation |
| TGA028 | TG04 | temporary_read_error | 2 | Назад | TG01 | CB01 | BC01, BC03 | NAV_BACK: restore server-owned origin/cursor/draft; reauthorize destination read |
| TGA029 | TG05 | ready | 1 | 🖼 Фото | TG06 | CB01 | BC08 | NAV_OPEN: library.list(kind=image, limit≤5) |
| TGA030 | TG05 | ready | 1 | 📹 Видео | TG07 | CB01 | BC08 | NAV_OPEN: library.list(kind=video, limit≤5) |
| TGA031 | TG05 | ready | 2 | 🗣 Озвучка текста | TG08 | CB01 | BC08 | NAV_OPEN: library.list(kind=audio, limit≤5) |
| TGA032 | TG05 | ready | 3 | 🎧 Музыка | TG09 | CB01 | BC08 | NAV_OPEN: library.list(kind=music, limit≤5) |
| TGA033 | TG05 | ready | 4 | Назад | TG04 | CB01 | BC04, BC05 | NAV_BACK: restore server-owned origin/cursor/draft; reauthorize destination read |
| TGA034 | TG05 | temporary_read_error | 1 | Повторить | TG05 | CB01 | BC08 | read/reconcile current screen via library.categories.read; never resubmit mutation |
| TGA035 | TG05 | temporary_read_error | 2 | Назад | TG04 | CB01 | BC04, BC05 | NAV_BACK: restore server-owned origin/cursor/draft; reauthorize destination read |
| TGA036 | TG06 | ready | 1 | {excerpt} &#124; {historicalPrice} | TG80 | CB11 | BC08 | library.work.read |
| TGA037 | TG06 | ready | 2 | ◀ Предыдущая | TG06 | CB02 | BC08 | PAGE_PREVIOUS: library.list(kind=image, limit≤5); server snapshot/cursor read |
| TGA038 | TG06 | ready | 2 | Следующая ▶ | TG06 | CB02 | BC08 | PAGE_NEXT: library.list(kind=image, limit≤5); server snapshot/cursor read |
| TGA039 | TG06 | ready | 3 | Назад | TG05 | CB01 | BC08 | NAV_BACK: restore server-owned origin/cursor/draft; reauthorize destination read |
| TGA040 | TG06 | temporary_read_error | 1 | Повторить | TG06 | CB01 | BC08 | read/reconcile current screen via library.list(kind=image, limit≤5); never resubmit mutation |
| TGA041 | TG06 | temporary_read_error | 2 | Назад | TG05 | CB01 | BC08 | NAV_BACK: restore server-owned origin/cursor/draft; reauthorize destination read |
| TGA042 | TG07 | ready | 1 | {excerpt} &#124; {historicalPrice} | TG80 | CB11 | BC08 | library.work.read |
| TGA043 | TG07 | ready | 2 | ◀ Предыдущая | TG07 | CB02 | BC08 | PAGE_PREVIOUS: library.list(kind=video, limit≤5); server snapshot/cursor read |
| TGA044 | TG07 | ready | 2 | Следующая ▶ | TG07 | CB02 | BC08 | PAGE_NEXT: library.list(kind=video, limit≤5); server snapshot/cursor read |
| TGA045 | TG07 | ready | 3 | Назад | TG05 | CB01 | BC08 | NAV_BACK: restore server-owned origin/cursor/draft; reauthorize destination read |
| TGA046 | TG07 | temporary_read_error | 1 | Повторить | TG07 | CB01 | BC08 | read/reconcile current screen via library.list(kind=video, limit≤5); never resubmit mutation |
| TGA047 | TG07 | temporary_read_error | 2 | Назад | TG05 | CB01 | BC08 | NAV_BACK: restore server-owned origin/cursor/draft; reauthorize destination read |
| TGA048 | TG08 | ready | 1 | {excerpt} &#124; {historicalPrice} | TG80 | CB11 | BC08 | library.work.read |
| TGA049 | TG08 | ready | 2 | ◀ Предыдущая | TG08 | CB02 | BC08 | PAGE_PREVIOUS: library.list(kind=audio, limit≤5); server snapshot/cursor read |
| TGA050 | TG08 | ready | 2 | Следующая ▶ | TG08 | CB02 | BC08 | PAGE_NEXT: library.list(kind=audio, limit≤5); server snapshot/cursor read |
| TGA051 | TG08 | ready | 3 | Назад | TG05 | CB01 | BC08 | NAV_BACK: restore server-owned origin/cursor/draft; reauthorize destination read |
| TGA052 | TG08 | temporary_read_error | 1 | Повторить | TG08 | CB01 | BC08 | read/reconcile current screen via library.list(kind=audio, limit≤5); never resubmit mutation |
| TGA053 | TG08 | temporary_read_error | 2 | Назад | TG05 | CB01 | BC08 | NAV_BACK: restore server-owned origin/cursor/draft; reauthorize destination read |
| TGA054 | TG09 | ready | 1 | {excerpt} &#124; {historicalPrice} | TG80 | CB11 | BC08 | library.work.read |
| TGA055 | TG09 | ready | 2 | ◀ Предыдущая | TG09 | CB02 | BC08 | PAGE_PREVIOUS: library.list(kind=music, limit≤5); server snapshot/cursor read |
| TGA056 | TG09 | ready | 2 | Следующая ▶ | TG09 | CB02 | BC08 | PAGE_NEXT: library.list(kind=music, limit≤5); server snapshot/cursor read |
| TGA057 | TG09 | ready | 3 | Назад | TG05 | CB01 | BC08 | NAV_BACK: restore server-owned origin/cursor/draft; reauthorize destination read |
| TGA058 | TG09 | temporary_read_error | 1 | Повторить | TG09 | CB01 | BC08 | read/reconcile current screen via library.list(kind=music, limit≤5); never resubmit mutation |
| TGA059 | TG09 | temporary_read_error | 2 | Назад | TG05 | CB01 | BC08 | NAV_BACK: restore server-owned origin/cursor/draft; reauthorize destination read |
| TGA060 | TG10 | ready | 1 | {modelName} | TG11 | CB01 | BC04, BC05 | NAV_OPEN: catalog.model.read |
| TGA061 | TG10 | ready | 2 | ◀ Предыдущая | TG10 | CB02 | BC04, BC05 | PAGE_PREVIOUS: catalog.models.list(kind=image); server snapshot/cursor read |
| TGA062 | TG10 | ready | 2 | Следующая ▶ | TG10 | CB02 | BC04, BC05 | PAGE_NEXT: catalog.models.list(kind=image); server snapshot/cursor read |
| TGA063 | TG10 | ready | 3 | Назад | TG04 | CB01 | BC04, BC05 | NAV_BACK: restore server-owned origin/cursor/draft; reauthorize destination read |
| TGA064 | TG10 | temporary_read_error | 1 | Повторить | TG10 | CB01 | BC04, BC05 | read/reconcile current screen via catalog.models.list(kind=image); never resubmit mutation |
| TGA065 | TG10 | temporary_read_error | 2 | Назад | TG04 | CB01 | BC04, BC05 | NAV_BACK: restore server-owned origin/cursor/draft; reauthorize destination read |
| TGA066 | TG11 | ready | 1 | Выбрать модель | TG12 | CB03 | BC04 | draft.selectModel; invalidate old quote |
| TGA067 | TG11 | ready | 2 | Назад | TG10 | CB01 | BC04, BC05 | NAV_BACK: restore server-owned origin/cursor/draft; reauthorize destination read |
| TGA068 | TG11 | temporary_read_error | 1 | Повторить | TG11 | CB01 | BC04, BC05 | read/reconcile current screen via catalog.model.read; never resubmit mutation |
| TGA069 | TG11 | temporary_read_error | 2 | Назад | TG10 | CB01 | BC04, BC05 | NAV_BACK: restore server-owned origin/cursor/draft; reauthorize destination read |
| TGA070 | TG12 | ready | 1 | Параметры | TG13 | CB01 | BC04, BC05 | NAV_OPEN: capability.read |
| TGA071 | TG12 | ready | 2 | Рассчитать стоимость | TG14 | CB06 | BC06 | quote.create; validated immutable draft fingerprint; no reserve |
| TGA072 | TG12 | ready | 3 | Очистить ввод | TG12 | CB04 | BC04, BC06 | draft.update(clear); quote.invalidate |
| TGA073 | TG12 | ready | 4 | Назад | TG11 | CB01 | BC04, BC05 | NAV_BACK: restore server-owned origin/cursor/draft; reauthorize destination read |
| TGA074 | TG12 | temporary_read_error | 1 | Повторить | TG12 | CB01 | BC04, BC05 | read/reconcile current screen via draft.read / capability.read; never resubmit mutation |
| TGA075 | TG12 | temporary_read_error | 2 | Назад | TG11 | CB01 | BC04, BC05 | NAV_BACK: restore server-owned origin/cursor/draft; reauthorize destination read |
| TGA076 | TG13 | ready | 1 | {parameterLabel}: {value} | TG90 | CB05 | BC04, BC06 | capability.read; PARAM_OPEN |
| TGA077 | TG13 | ready | 2 | Готово | TG12 | CB01 | BC04, BC05 | NAV_OPEN: generation.draft.save/clear |
| TGA078 | TG13 | ready | 3 | Назад | TG12 | CB01 | BC04, BC05 | NAV_BACK: restore server-owned origin/cursor/draft; reauthorize destination read |
| TGA079 | TG13 | temporary_read_error | 1 | Повторить | TG13 | CB01 | BC04, BC05 | read/reconcile current screen via draft.read / capability.read; never resubmit mutation |
| TGA080 | TG13 | temporary_read_error | 2 | Назад | TG12 | CB01 | BC04, BC05 | NAV_BACK: restore server-owned origin/cursor/draft; reauthorize destination read |
| TGA081 | TG14 | ready | 1 | Подтвердить | TG15 | CB08 | BC06, BC07 | job.confirm; atomic reserve + durable job/outbox |
| TGA082 | TG14 | ready | 2 | Изменить параметры | TG12 | CB07 | BC06 | quote.invalidate; restore input; no job cancellation |
| TGA083 | TG14 | ready | 3 | Отменить | TG12 | CB07 | BC06 | quote.invalidate; restore input; no job cancellation |
| TGA084 | TG14 | ready | 4 | Назад | TG12 | CB07 | BC06 | quote.invalidate; restore input; no job cancellation |
| TGA085 | TG14 | temporary_read_error | 1 | Повторить | TG14 | CB01 | BC06, BC07 | read/reconcile current screen via quote.read; never resubmit mutation |
| TGA086 | TG14 | temporary_read_error | 2 | Назад | TG12 | CB07 | BC06 | quote.invalidate; restore input; no job cancellation |
| TGA087 | TG14 | insufficient_funds | 1 | Пополнить баланс | TG51 | CB01 | BC12 | NAV_OPEN: payments.gateways.list |
| TGA088 | TG14 | insufficient_funds | 2 | Изменить параметры | TG12 | CB07 | BC06 | quote.invalidate; restore input; no job cancellation |
| TGA089 | TG14 | insufficient_funds | 3 | Назад | TG12 | CB07 | BC06 | quote.invalidate; restore input; no job cancellation |
| TGA090 | TG15 | ready | 1 | Обновить статус | TG15 | CB09 | BC07 | job.read; no paid retry |
| TGA091 | TG15 | ready | 2 | Отменить задание | TG91 | CB10 | BC07 | job.read(cancelAllowed); JOB_CANCEL_PREVIEW |
| TGA092 | TG15 | ready | 3 | Открыть результат | TG81 | CB11 | BC08 | work.result.read/deliver |
| TGA093 | TG15 | ready | 4 | Моя библиотека | TG05 | CB01 | BC08 | NAV_OPEN: library.categories.read |
| TGA094 | TG15 | ready | 5 | Назад | TG04 | CB01 | BC04, BC05 | NAV_BACK: restore server-owned origin/cursor/draft; reauthorize destination read |
| TGA095 | TG15 | temporary_read_error | 1 | Повторить | TG15 | CB01 | BC07 | read/reconcile current screen via job.read; never resubmit mutation |
| TGA096 | TG15 | temporary_read_error | 2 | Назад | TG04 | CB01 | BC04, BC05 | NAV_BACK: restore server-owned origin/cursor/draft; reauthorize destination read |
| TGA097 | TG20 | ready | 1 | {modelName} | TG21 | CB01 | BC04, BC05 | NAV_OPEN: catalog.model.read |
| TGA098 | TG20 | ready | 2 | ◀ Предыдущая | TG20 | CB02 | BC04, BC05 | PAGE_PREVIOUS: catalog.models.list(kind=video); server snapshot/cursor read |
| TGA099 | TG20 | ready | 2 | Следующая ▶ | TG20 | CB02 | BC04, BC05 | PAGE_NEXT: catalog.models.list(kind=video); server snapshot/cursor read |
| TGA100 | TG20 | ready | 3 | Назад | TG04 | CB01 | BC04, BC05 | NAV_BACK: restore server-owned origin/cursor/draft; reauthorize destination read |
| TGA101 | TG20 | temporary_read_error | 1 | Повторить | TG20 | CB01 | BC04, BC05 | read/reconcile current screen via catalog.models.list(kind=video); never resubmit mutation |
| TGA102 | TG20 | temporary_read_error | 2 | Назад | TG04 | CB01 | BC04, BC05 | NAV_BACK: restore server-owned origin/cursor/draft; reauthorize destination read |
| TGA103 | TG21 | ready | 1 | Выбрать модель | TG22 | CB03 | BC04 | draft.selectModel; invalidate old quote |
| TGA104 | TG21 | ready | 2 | Назад | TG20 | CB01 | BC04, BC05 | NAV_BACK: restore server-owned origin/cursor/draft; reauthorize destination read |
| TGA105 | TG21 | temporary_read_error | 1 | Повторить | TG21 | CB01 | BC04, BC05 | read/reconcile current screen via catalog.model.read; never resubmit mutation |
| TGA106 | TG21 | temporary_read_error | 2 | Назад | TG20 | CB01 | BC04, BC05 | NAV_BACK: restore server-owned origin/cursor/draft; reauthorize destination read |
| TGA107 | TG22 | ready | 1 | Параметры | TG23 | CB01 | BC04, BC05 | NAV_OPEN: capability.read |
| TGA108 | TG22 | ready | 2 | Рассчитать стоимость | TG24 | CB06 | BC06 | quote.create; validated immutable draft fingerprint; no reserve |
| TGA109 | TG22 | ready | 3 | Очистить ввод | TG22 | CB04 | BC04, BC06 | draft.update(clear); quote.invalidate |
| TGA110 | TG22 | ready | 4 | Назад | TG21 | CB01 | BC04, BC05 | NAV_BACK: restore server-owned origin/cursor/draft; reauthorize destination read |
| TGA111 | TG22 | temporary_read_error | 1 | Повторить | TG22 | CB01 | BC04, BC05 | read/reconcile current screen via draft.read / capability.read; never resubmit mutation |
| TGA112 | TG22 | temporary_read_error | 2 | Назад | TG21 | CB01 | BC04, BC05 | NAV_BACK: restore server-owned origin/cursor/draft; reauthorize destination read |
| TGA113 | TG23 | ready | 1 | {parameterLabel}: {value} | TG90 | CB05 | BC04, BC06 | capability.read; PARAM_OPEN |
| TGA114 | TG23 | ready | 2 | Готово | TG22 | CB01 | BC04, BC05 | NAV_OPEN: generation.draft.save/clear |
| TGA115 | TG23 | ready | 3 | Назад | TG22 | CB01 | BC04, BC05 | NAV_BACK: restore server-owned origin/cursor/draft; reauthorize destination read |
| TGA116 | TG23 | temporary_read_error | 1 | Повторить | TG23 | CB01 | BC04, BC05 | read/reconcile current screen via draft.read / capability.read; never resubmit mutation |
| TGA117 | TG23 | temporary_read_error | 2 | Назад | TG22 | CB01 | BC04, BC05 | NAV_BACK: restore server-owned origin/cursor/draft; reauthorize destination read |
| TGA118 | TG24 | ready | 1 | Подтвердить | TG25 | CB08 | BC06, BC07 | job.confirm; atomic reserve + durable job/outbox |
| TGA119 | TG24 | ready | 2 | Изменить параметры | TG22 | CB07 | BC06 | quote.invalidate; restore input; no job cancellation |
| TGA120 | TG24 | ready | 3 | Отменить | TG22 | CB07 | BC06 | quote.invalidate; restore input; no job cancellation |
| TGA121 | TG24 | ready | 4 | Назад | TG22 | CB07 | BC06 | quote.invalidate; restore input; no job cancellation |
| TGA122 | TG24 | temporary_read_error | 1 | Повторить | TG24 | CB01 | BC06, BC07 | read/reconcile current screen via quote.read; never resubmit mutation |
| TGA123 | TG24 | temporary_read_error | 2 | Назад | TG22 | CB07 | BC06 | quote.invalidate; restore input; no job cancellation |
| TGA124 | TG24 | insufficient_funds | 1 | Пополнить баланс | TG51 | CB01 | BC12 | NAV_OPEN: payments.gateways.list |
| TGA125 | TG24 | insufficient_funds | 2 | Изменить параметры | TG22 | CB07 | BC06 | quote.invalidate; restore input; no job cancellation |
| TGA126 | TG24 | insufficient_funds | 3 | Назад | TG22 | CB07 | BC06 | quote.invalidate; restore input; no job cancellation |
| TGA127 | TG25 | ready | 1 | Обновить статус | TG25 | CB09 | BC07 | job.read; no paid retry |
| TGA128 | TG25 | ready | 2 | Отменить задание | TG91 | CB10 | BC07 | job.read(cancelAllowed); JOB_CANCEL_PREVIEW |
| TGA129 | TG25 | ready | 3 | Открыть результат | TG81 | CB11 | BC08 | work.result.read/deliver |
| TGA130 | TG25 | ready | 4 | Моя библиотека | TG05 | CB01 | BC08 | NAV_OPEN: library.categories.read |
| TGA131 | TG25 | ready | 5 | Назад | TG04 | CB01 | BC04, BC05 | NAV_BACK: restore server-owned origin/cursor/draft; reauthorize destination read |
| TGA132 | TG25 | temporary_read_error | 1 | Повторить | TG25 | CB01 | BC07 | read/reconcile current screen via job.read; never resubmit mutation |
| TGA133 | TG25 | temporary_read_error | 2 | Назад | TG04 | CB01 | BC04, BC05 | NAV_BACK: restore server-owned origin/cursor/draft; reauthorize destination read |
| TGA134 | TG30 | ready | 1 | {modelName} | TG31 | CB01 | BC04, BC05 | NAV_OPEN: catalog.model.read |
| TGA135 | TG30 | ready | 2 | ◀ Предыдущая | TG30 | CB02 | BC04, BC05 | PAGE_PREVIOUS: catalog.models.list(kind=audio, capability=audio.speech); server snapshot/cursor read |
| TGA136 | TG30 | ready | 2 | Следующая ▶ | TG30 | CB02 | BC04, BC05 | PAGE_NEXT: catalog.models.list(kind=audio, capability=audio.speech); server snapshot/cursor read |
| TGA137 | TG30 | ready | 3 | Назад | TG04 | CB01 | BC04, BC05 | NAV_BACK: restore server-owned origin/cursor/draft; reauthorize destination read |
| TGA138 | TG30 | temporary_read_error | 1 | Повторить | TG30 | CB01 | BC04, BC05 | read/reconcile current screen via catalog.models.list(kind=audio, capability=audio.speech); never resubmit mutation |
| TGA139 | TG30 | temporary_read_error | 2 | Назад | TG04 | CB01 | BC04, BC05 | NAV_BACK: restore server-owned origin/cursor/draft; reauthorize destination read |
| TGA140 | TG31 | ready | 1 | Выбрать модель | TG32 | CB03 | BC04 | draft.selectModel; invalidate old quote |
| TGA141 | TG31 | ready | 2 | Назад | TG30 | CB01 | BC04, BC05 | NAV_BACK: restore server-owned origin/cursor/draft; reauthorize destination read |
| TGA142 | TG31 | temporary_read_error | 1 | Повторить | TG31 | CB01 | BC04, BC05 | read/reconcile current screen via catalog.model.read; never resubmit mutation |
| TGA143 | TG31 | temporary_read_error | 2 | Назад | TG30 | CB01 | BC04, BC05 | NAV_BACK: restore server-owned origin/cursor/draft; reauthorize destination read |
| TGA144 | TG32 | ready | 1 | Параметры | TG33 | CB01 | BC04, BC05 | NAV_OPEN: capability.read |
| TGA145 | TG32 | ready | 2 | Рассчитать стоимость | TG34 | CB06 | BC06 | quote.create; validated immutable draft fingerprint; no reserve |
| TGA146 | TG32 | ready | 3 | Очистить ввод | TG32 | CB04 | BC04, BC06 | draft.update(clear); quote.invalidate |
| TGA147 | TG32 | ready | 4 | Назад | TG31 | CB01 | BC04, BC05 | NAV_BACK: restore server-owned origin/cursor/draft; reauthorize destination read |
| TGA148 | TG32 | temporary_read_error | 1 | Повторить | TG32 | CB01 | BC04, BC05 | read/reconcile current screen via draft.read / capability.read; never resubmit mutation |
| TGA149 | TG32 | temporary_read_error | 2 | Назад | TG31 | CB01 | BC04, BC05 | NAV_BACK: restore server-owned origin/cursor/draft; reauthorize destination read |
| TGA150 | TG33 | ready | 1 | {parameterLabel}: {value} | TG90 | CB05 | BC04, BC06 | capability.read; PARAM_OPEN |
| TGA151 | TG33 | ready | 2 | Готово | TG32 | CB01 | BC04, BC05 | NAV_OPEN: generation.draft.save/clear |
| TGA152 | TG33 | ready | 3 | Назад | TG32 | CB01 | BC04, BC05 | NAV_BACK: restore server-owned origin/cursor/draft; reauthorize destination read |
| TGA153 | TG33 | temporary_read_error | 1 | Повторить | TG33 | CB01 | BC04, BC05 | read/reconcile current screen via draft.read / capability.read; never resubmit mutation |
| TGA154 | TG33 | temporary_read_error | 2 | Назад | TG32 | CB01 | BC04, BC05 | NAV_BACK: restore server-owned origin/cursor/draft; reauthorize destination read |
| TGA155 | TG34 | ready | 1 | Подтвердить | TG35 | CB08 | BC06, BC07 | job.confirm; atomic reserve + durable job/outbox |
| TGA156 | TG34 | ready | 2 | Изменить параметры | TG32 | CB07 | BC06 | quote.invalidate; restore input; no job cancellation |
| TGA157 | TG34 | ready | 3 | Отменить | TG32 | CB07 | BC06 | quote.invalidate; restore input; no job cancellation |
| TGA158 | TG34 | ready | 4 | Назад | TG32 | CB07 | BC06 | quote.invalidate; restore input; no job cancellation |
| TGA159 | TG34 | temporary_read_error | 1 | Повторить | TG34 | CB01 | BC06, BC07 | read/reconcile current screen via quote.read; never resubmit mutation |
| TGA160 | TG34 | temporary_read_error | 2 | Назад | TG32 | CB07 | BC06 | quote.invalidate; restore input; no job cancellation |
| TGA161 | TG34 | insufficient_funds | 1 | Пополнить баланс | TG51 | CB01 | BC12 | NAV_OPEN: payments.gateways.list |
| TGA162 | TG34 | insufficient_funds | 2 | Изменить параметры | TG32 | CB07 | BC06 | quote.invalidate; restore input; no job cancellation |
| TGA163 | TG34 | insufficient_funds | 3 | Назад | TG32 | CB07 | BC06 | quote.invalidate; restore input; no job cancellation |
| TGA164 | TG35 | ready | 1 | Обновить статус | TG35 | CB09 | BC07 | job.read; no paid retry |
| TGA165 | TG35 | ready | 2 | Отменить задание | TG91 | CB10 | BC07 | job.read(cancelAllowed); JOB_CANCEL_PREVIEW |
| TGA166 | TG35 | ready | 3 | Открыть результат | TG81 | CB11 | BC08 | work.result.read/deliver |
| TGA167 | TG35 | ready | 4 | Моя библиотека | TG05 | CB01 | BC08 | NAV_OPEN: library.categories.read |
| TGA168 | TG35 | ready | 5 | Назад | TG04 | CB01 | BC04, BC05 | NAV_BACK: restore server-owned origin/cursor/draft; reauthorize destination read |
| TGA169 | TG35 | temporary_read_error | 1 | Повторить | TG35 | CB01 | BC07 | read/reconcile current screen via job.read; never resubmit mutation |
| TGA170 | TG35 | temporary_read_error | 2 | Назад | TG04 | CB01 | BC04, BC05 | NAV_BACK: restore server-owned origin/cursor/draft; reauthorize destination read |
| TGA171 | TG40 | ready | 1 | {modelName} | TG41 | CB01 | BC04, BC05 | NAV_OPEN: catalog.model.read |
| TGA172 | TG40 | ready | 2 | ◀ Предыдущая | TG40 | CB02 | BC04, BC05 | PAGE_PREVIOUS: catalog.models.list(kind=music); server snapshot/cursor read |
| TGA173 | TG40 | ready | 2 | Следующая ▶ | TG40 | CB02 | BC04, BC05 | PAGE_NEXT: catalog.models.list(kind=music); server snapshot/cursor read |
| TGA174 | TG40 | ready | 3 | Назад | TG04 | CB01 | BC04, BC05 | NAV_BACK: restore server-owned origin/cursor/draft; reauthorize destination read |
| TGA175 | TG40 | temporary_read_error | 1 | Повторить | TG40 | CB01 | BC04, BC05 | read/reconcile current screen via catalog.models.list(kind=music); never resubmit mutation |
| TGA176 | TG40 | temporary_read_error | 2 | Назад | TG04 | CB01 | BC04, BC05 | NAV_BACK: restore server-owned origin/cursor/draft; reauthorize destination read |
| TGA177 | TG41 | ready | 1 | Выбрать модель | TG42 | CB03 | BC04 | draft.selectModel; invalidate old quote |
| TGA178 | TG41 | ready | 2 | Назад | TG40 | CB01 | BC04, BC05 | NAV_BACK: restore server-owned origin/cursor/draft; reauthorize destination read |
| TGA179 | TG41 | temporary_read_error | 1 | Повторить | TG41 | CB01 | BC04, BC05 | read/reconcile current screen via catalog.model.read; never resubmit mutation |
| TGA180 | TG41 | temporary_read_error | 2 | Назад | TG40 | CB01 | BC04, BC05 | NAV_BACK: restore server-owned origin/cursor/draft; reauthorize destination read |
| TGA181 | TG42 | ready | 1 | Параметры | TG43 | CB01 | BC04, BC05 | NAV_OPEN: capability.read |
| TGA182 | TG42 | ready | 2 | Рассчитать стоимость | TG44 | CB06 | BC06 | quote.create; validated immutable draft fingerprint; no reserve |
| TGA183 | TG42 | ready | 3 | Очистить ввод | TG42 | CB04 | BC04, BC06 | draft.update(clear); quote.invalidate |
| TGA184 | TG42 | ready | 4 | Назад | TG41 | CB01 | BC04, BC05 | NAV_BACK: restore server-owned origin/cursor/draft; reauthorize destination read |
| TGA185 | TG42 | temporary_read_error | 1 | Повторить | TG42 | CB01 | BC04, BC05 | read/reconcile current screen via draft.read / capability.read; never resubmit mutation |
| TGA186 | TG42 | temporary_read_error | 2 | Назад | TG41 | CB01 | BC04, BC05 | NAV_BACK: restore server-owned origin/cursor/draft; reauthorize destination read |
| TGA187 | TG43 | ready | 1 | {parameterLabel}: {value} | TG90 | CB05 | BC04, BC06 | capability.read; PARAM_OPEN |
| TGA188 | TG43 | ready | 2 | Готово | TG42 | CB01 | BC04, BC05 | NAV_OPEN: generation.draft.save/clear |
| TGA189 | TG43 | ready | 3 | Назад | TG42 | CB01 | BC04, BC05 | NAV_BACK: restore server-owned origin/cursor/draft; reauthorize destination read |
| TGA190 | TG43 | temporary_read_error | 1 | Повторить | TG43 | CB01 | BC04, BC05 | read/reconcile current screen via draft.read / capability.read; never resubmit mutation |
| TGA191 | TG43 | temporary_read_error | 2 | Назад | TG42 | CB01 | BC04, BC05 | NAV_BACK: restore server-owned origin/cursor/draft; reauthorize destination read |
| TGA192 | TG44 | ready | 1 | Подтвердить | TG45 | CB08 | BC06, BC07 | job.confirm; atomic reserve + durable job/outbox |
| TGA193 | TG44 | ready | 2 | Изменить параметры | TG42 | CB07 | BC06 | quote.invalidate; restore input; no job cancellation |
| TGA194 | TG44 | ready | 3 | Отменить | TG42 | CB07 | BC06 | quote.invalidate; restore input; no job cancellation |
| TGA195 | TG44 | ready | 4 | Назад | TG42 | CB07 | BC06 | quote.invalidate; restore input; no job cancellation |
| TGA196 | TG44 | temporary_read_error | 1 | Повторить | TG44 | CB01 | BC06, BC07 | read/reconcile current screen via quote.read; never resubmit mutation |
| TGA197 | TG44 | temporary_read_error | 2 | Назад | TG42 | CB07 | BC06 | quote.invalidate; restore input; no job cancellation |
| TGA198 | TG44 | insufficient_funds | 1 | Пополнить баланс | TG51 | CB01 | BC12 | NAV_OPEN: payments.gateways.list |
| TGA199 | TG44 | insufficient_funds | 2 | Изменить параметры | TG42 | CB07 | BC06 | quote.invalidate; restore input; no job cancellation |
| TGA200 | TG44 | insufficient_funds | 3 | Назад | TG42 | CB07 | BC06 | quote.invalidate; restore input; no job cancellation |
| TGA201 | TG45 | ready | 1 | Обновить статус | TG45 | CB09 | BC07 | job.read; no paid retry |
| TGA202 | TG45 | ready | 2 | Отменить задание | TG91 | CB10 | BC07 | job.read(cancelAllowed); JOB_CANCEL_PREVIEW |
| TGA203 | TG45 | ready | 3 | Открыть результат | TG81 | CB11 | BC08 | work.result.read/deliver |
| TGA204 | TG45 | ready | 4 | Моя библиотека | TG05 | CB01 | BC08 | NAV_OPEN: library.categories.read |
| TGA205 | TG45 | ready | 5 | Назад | TG04 | CB01 | BC04, BC05 | NAV_BACK: restore server-owned origin/cursor/draft; reauthorize destination read |
| TGA206 | TG45 | temporary_read_error | 1 | Повторить | TG45 | CB01 | BC07 | read/reconcile current screen via job.read; never resubmit mutation |
| TGA207 | TG45 | temporary_read_error | 2 | Назад | TG04 | CB01 | BC04, BC05 | NAV_BACK: restore server-owned origin/cursor/draft; reauthorize destination read |
| TGA208 | TG50 | ready | 1 | Пополнить баланс | TG51 | CB01 | BC12 | NAV_OPEN: payments.gateways.list |
| TGA209 | TG50 | ready | 2 | История операций | TG55 | CB01 | BC12 | NAV_OPEN: ledger.history.list |
| TGA210 | TG50 | ready | 3 | Профиль / настройки | TG57 | CB01 | BC01, BC03 | NAV_OPEN: account.profile.read |
| TGA211 | TG50 | ready | 4 | Назад | TG01 | CB01 | BC01, BC03 | NAV_BACK: restore server-owned origin/cursor/draft; reauthorize destination read |
| TGA212 | TG50 | temporary_read_error | 1 | Повторить | TG50 | CB01 | BC12 | read/reconcile current screen via account.balance.read; never resubmit mutation |
| TGA213 | TG50 | temporary_read_error | 2 | Назад | TG01 | CB01 | BC01, BC03 | NAV_BACK: restore server-owned origin/cursor/draft; reauthorize destination read |
| TGA214 | TG51 | ready | 1 | {gatewayName} | TG52 | CB13 | BC12 | payments.presets.list |
| TGA215 | TG51 | ready | 2 | Назад | TG50 | CB01 | BC12 | NAV_BACK: restore server-owned origin/cursor/draft; reauthorize destination read |
| TGA216 | TG51 | temporary_read_error | 1 | Повторить | TG51 | CB01 | BC12 | read/reconcile current screen via payments.gateways.list; never resubmit mutation |
| TGA217 | TG51 | temporary_read_error | 2 | Назад | TG50 | CB01 | BC12 | NAV_BACK: restore server-owned origin/cursor/draft; reauthorize destination read |
| TGA218 | TG52 | ready | 1 | {presetLabel} | TG53 | CB13 | BC12 | payments.preset.preview; immutable preset/version |
| TGA219 | TG52 | ready | 2 | Назад | TG51 | CB01 | BC12 | NAV_BACK: restore server-owned origin/cursor/draft; reauthorize destination read |
| TGA220 | TG52 | temporary_read_error | 1 | Повторить | TG52 | CB01 | BC12 | read/reconcile current screen via payments.presets.list; never resubmit mutation |
| TGA221 | TG52 | temporary_read_error | 2 | Назад | TG51 | CB01 | BC12 | NAV_BACK: restore server-owned origin/cursor/draft; reauthorize destination read |
| TGA222 | TG53 | ready | 1 | Перейти к оплате | TG54 | CB14 | BC12 | payment.invoice.create |
| TGA223 | TG53 | ready | 2 | Отменить | TG52 | CB01 | BC12 | NAV_OPEN: payments.presets.list |
| TGA224 | TG53 | ready | 3 | Назад | TG52 | CB01 | BC12 | NAV_BACK: restore server-owned origin/cursor/draft; reauthorize destination read |
| TGA225 | TG53 | temporary_read_error | 1 | Повторить | TG53 | CB01 | BC12 | read/reconcile current screen via payment.invoice.read/reconcile; never resubmit mutation |
| TGA226 | TG53 | temporary_read_error | 2 | Назад | TG52 | CB01 | BC12 | NAV_BACK: restore server-owned origin/cursor/draft; reauthorize destination read |
| TGA227 | TG54 | ready | 1 | Оплатить | verified invoice HTTPS | N/A — HTTPS invoice URL; no callback authority | BC12 | payment.invoice.read; verified payable URL; trusted payment event alone credits |
| TGA228 | TG54 | ready | 2 | Проверить оплату | TG54 | CB14 | BC12 | payment.invoice.read/reconcile |
| TGA229 | TG54 | ready | 3 | История операций | TG55 | CB01 | BC12 | NAV_OPEN: ledger.history.list |
| TGA230 | TG54 | ready | 4 | Назад | TG50 | CB01 | BC12 | NAV_BACK: restore server-owned origin/cursor/draft; reauthorize destination read |
| TGA231 | TG54 | temporary_read_error | 1 | Повторить | TG54 | CB01 | BC12 | read/reconcile current screen via payment.invoice.read/reconcile; never resubmit mutation |
| TGA232 | TG54 | temporary_read_error | 2 | Назад | TG50 | CB01 | BC12 | NAV_BACK: restore server-owned origin/cursor/draft; reauthorize destination read |
| TGA233 | TG55 | ready | 1 | {dateShort} · {operationType} · {signedAmount} | TG56 | CB15 | BC12 | ledger.operation.read; owned event; save TG55/TG63 origin |
| TGA234 | TG55 | ready | 2 | ◀ Предыдущая | TG55 | CB02 | BC12 | PAGE_PREVIOUS: ledger.history.list; server snapshot/cursor read |
| TGA235 | TG55 | ready | 2 | Следующая ▶ | TG55 | CB02 | BC12 | PAGE_NEXT: ledger.history.list; server snapshot/cursor read |
| TGA236 | TG55 | ready | 3 | Назад | TG50 | CB01 | BC12 | NAV_BACK: restore server-owned origin/cursor/draft; reauthorize destination read |
| TGA237 | TG55 | temporary_read_error | 1 | Повторить | TG55 | CB01 | BC12 | read/reconcile current screen via ledger.history.list; never resubmit mutation |
| TGA238 | TG55 | temporary_read_error | 2 | Назад | TG50 | CB01 | BC12 | NAV_BACK: restore server-owned origin/cursor/draft; reauthorize destination read |
| TGA239 | TG56 | ready | 1 | Назад | TG55/TG63 | CB01 | BC12 | NAV_BACK: restore server-owned origin/cursor/draft; reauthorize destination read |
| TGA240 | TG56 | temporary_read_error | 1 | Повторить | TG56 | CB01 | BC12 | read/reconcile current screen via ledger.operation.read; never resubmit mutation |
| TGA241 | TG56 | temporary_read_error | 2 | Назад | TG55/TG63 | CB01 | BC12 | NAV_BACK: restore server-owned origin/cursor/draft; reauthorize destination read |
| TGA242 | TG57 | ready | 1 | Документы и согласие | TG58 | CB01 | BC15 | NAV_OPEN: consent.history/current.read |
| TGA243 | TG57 | ready | 2 | Назад | TG50 | CB01 | BC12 | NAV_BACK: restore server-owned origin/cursor/draft; reauthorize destination read |
| TGA244 | TG57 | temporary_read_error | 1 | Повторить | TG57 | CB01 | BC01, BC03 | read/reconcile current screen via account.profile.read; never resubmit mutation |
| TGA245 | TG57 | temporary_read_error | 2 | Назад | TG50 | CB01 | BC12 | NAV_BACK: restore server-owned origin/cursor/draft; reauthorize destination read |
| TGA246 | TG58 | ready | 1 | Пользовательское соглашение | TG73 | CB18 | BC15 | legal.published.read(kind=terms) |
| TGA247 | TG58 | ready | 1 | Политика конфиденциальности | TG74 | CB18 | BC15 | legal.published.read(kind=privacy) |
| TGA248 | TG58 | ready | 2 | Обновить согласие | TG02 | CB01 | BC15 | NAV_OPEN: legal.current.read |
| TGA249 | TG58 | ready | 3 | Назад | TG57 | CB01 | BC01, BC03 | NAV_BACK: restore server-owned origin/cursor/draft; reauthorize destination read |
| TGA250 | TG58 | temporary_read_error | 1 | Повторить | TG58 | CB01 | BC15 | read/reconcile current screen via consent.history/current.read; never resubmit mutation |
| TGA251 | TG58 | temporary_read_error | 2 | Назад | TG57 | CB01 | BC01, BC03 | NAV_BACK: restore server-owned origin/cursor/draft; reauthorize destination read |
| TGA252 | TG60 | ready | 1 | Моя ссылка | TG61 | CB01 | BC14 | NAV_OPEN: referral.link.read |
| TGA253 | TG60 | ready | 2 | Статистика / начисления | TG62 | CB01 | BC14 | NAV_OPEN: referral.summary.read |
| TGA254 | TG60 | ready | 3 | Условия программы | TG64 | CB01 | BC14 | NAV_OPEN: referral.policy.read |
| TGA255 | TG60 | ready | 4 | Назад | TG01 | CB01 | BC01, BC03 | NAV_BACK: restore server-owned origin/cursor/draft; reauthorize destination read |
| TGA256 | TG60 | temporary_read_error | 1 | Повторить | TG60 | CB01 | BC14 | read/reconcile current screen via referral.policy.read; never resubmit mutation |
| TGA257 | TG60 | temporary_read_error | 2 | Назад | TG01 | CB01 | BC01, BC03 | NAV_BACK: restore server-owned origin/cursor/draft; reauthorize destination read |
| TGA258 | TG61 | ready | 1 | Назад | TG60 | CB01 | BC14 | NAV_BACK: restore server-owned origin/cursor/draft; reauthorize destination read |
| TGA259 | TG61 | temporary_read_error | 1 | Повторить | TG61 | CB01 | BC14 | read/reconcile current screen via referral.link.read; never resubmit mutation |
| TGA260 | TG61 | temporary_read_error | 2 | Назад | TG60 | CB01 | BC14 | NAV_BACK: restore server-owned origin/cursor/draft; reauthorize destination read |
| TGA261 | TG62 | ready | 1 | История начислений | TG63 | CB01 | BC14 | NAV_OPEN: referral.history.list |
| TGA262 | TG62 | ready | 2 | Назад | TG60 | CB01 | BC14 | NAV_BACK: restore server-owned origin/cursor/draft; reauthorize destination read |
| TGA263 | TG62 | temporary_read_error | 1 | Повторить | TG62 | CB01 | BC14 | read/reconcile current screen via referral.summary.read; never resubmit mutation |
| TGA264 | TG62 | temporary_read_error | 2 | Назад | TG60 | CB01 | BC14 | NAV_BACK: restore server-owned origin/cursor/draft; reauthorize destination read |
| TGA265 | TG63 | ready | 1 | {dateShort} · {rewardState} · {signedAmount} | TG56 | CB15 | BC14, BC12 | ledger.operation.read; owned event; save TG55/TG63 origin |
| TGA266 | TG63 | ready | 2 | ◀ Предыдущая | TG63 | CB02 | BC14 | PAGE_PREVIOUS: referral.history.list; server snapshot/cursor read |
| TGA267 | TG63 | ready | 2 | Следующая ▶ | TG63 | CB02 | BC14 | PAGE_NEXT: referral.history.list; server snapshot/cursor read |
| TGA268 | TG63 | ready | 3 | Назад | TG62 | CB01 | BC14 | NAV_BACK: restore server-owned origin/cursor/draft; reauthorize destination read |
| TGA269 | TG63 | temporary_read_error | 1 | Повторить | TG63 | CB01 | BC14 | read/reconcile current screen via referral.history.list; never resubmit mutation |
| TGA270 | TG63 | temporary_read_error | 2 | Назад | TG62 | CB01 | BC14 | NAV_BACK: restore server-owned origin/cursor/draft; reauthorize destination read |
| TGA271 | TG64 | ready | 1 | Назад | TG60 | CB01 | BC14 | NAV_BACK: restore server-owned origin/cursor/draft; reauthorize destination read |
| TGA272 | TG64 | temporary_read_error | 1 | Повторить | TG64 | CB01 | BC14 | read/reconcile current screen via referral.policy.read; never resubmit mutation |
| TGA273 | TG64 | temporary_read_error | 2 | Назад | TG60 | CB01 | BC14 | NAV_BACK: restore server-owned origin/cursor/draft; reauthorize destination read |
| TGA274 | TG65 | ready | 1 | Создать обращение | TG66 | CB01 | BC16 | NAV_OPEN: support.draft.save/validate |
| TGA275 | TG65 | ready | 2 | Мои обращения | TG68 | CB01 | BC16 | NAV_OPEN: support.ticket.list |
| TGA276 | TG65 | ready | 3 | Назад | TG01 | CB01 | BC01, BC03 | NAV_BACK: restore server-owned origin/cursor/draft; reauthorize destination read |
| TGA277 | TG65 | temporary_read_error | 1 | Повторить | TG65 | CB01 | BC16 | read/reconcile current screen via support.policy.read; never resubmit mutation |
| TGA278 | TG65 | temporary_read_error | 2 | Назад | TG01 | CB01 | BC01, BC03 | NAV_BACK: restore server-owned origin/cursor/draft; reauthorize destination read |
| TGA279 | TG66 | ready | 1 | Проверить обращение | TG67 | CB16 | BC16 | support.draft.save/validate; TICKET_PREVIEW |
| TGA280 | TG66 | ready | 2 | Отменить | TG65 | CB01 | BC16 | NAV_OPEN: support.policy.read |
| TGA281 | TG66 | ready | 3 | Назад | TG65 | CB01 | BC16 | NAV_BACK: restore server-owned origin/cursor/draft; reauthorize destination read |
| TGA282 | TG66 | temporary_read_error | 1 | Повторить | TG66 | CB01 | BC16 | read/reconcile current screen via support.draft.read / support.ticket.read; never resubmit mutation |
| TGA283 | TG66 | temporary_read_error | 2 | Назад | TG65 | CB01 | BC16 | NAV_BACK: restore server-owned origin/cursor/draft; reauthorize destination read |
| TGA284 | TG66 | report_ban | 1 | Мои обращения | TG68 | CB01 | BC16 | NAV_OPEN: support.ticket.list |
| TGA285 | TG66 | report_ban | 2 | Назад | TG65 | CB01 | BC16 | NAV_BACK: restore server-owned origin/cursor/draft; reauthorize destination read |
| TGA286 | TG67 | ready | 1 | Отправить обращение | TG69 | CB16 | BC16, BC17 | support.ticket.create; atomic cooldown/ban/revision/key + outbox |
| TGA287 | TG67 | ready | 2 | Изменить | TG66 | CB01 | BC16 | NAV_OPEN: support.draft.save/validate |
| TGA288 | TG67 | ready | 3 | Отменить | TG65 | CB01 | BC16 | NAV_OPEN: support.policy.read |
| TGA289 | TG67 | ready | 4 | Назад | TG66 | CB01 | BC16 | NAV_BACK: restore server-owned origin/cursor/draft; reauthorize destination read |
| TGA290 | TG67 | temporary_read_error | 1 | Повторить | TG67 | CB01 | BC16 | read/reconcile current screen via support.draft.read / support.ticket.read; never resubmit mutation |
| TGA291 | TG67 | temporary_read_error | 2 | Назад | TG66 | CB01 | BC16 | NAV_BACK: restore server-owned origin/cursor/draft; reauthorize destination read |
| TGA292 | TG68 | ready | 1 | {publicTicketRef} · {ticketState} | TG69 | CB17 | BC16 | support.ticket.read / support.messages.list; verify replyAllowed |
| TGA293 | TG68 | ready | 2 | ◀ Предыдущая | TG68 | CB02 | BC16 | PAGE_PREVIOUS: support.ticket.list; server snapshot/cursor read |
| TGA294 | TG68 | ready | 2 | Следующая ▶ | TG68 | CB02 | BC16 | PAGE_NEXT: support.ticket.list; server snapshot/cursor read |
| TGA295 | TG68 | ready | 3 | Назад | TG65 | CB01 | BC16 | NAV_BACK: restore server-owned origin/cursor/draft; reauthorize destination read |
| TGA296 | TG68 | temporary_read_error | 1 | Повторить | TG68 | CB01 | BC16 | read/reconcile current screen via support.ticket.list; never resubmit mutation |
| TGA297 | TG68 | temporary_read_error | 2 | Назад | TG65 | CB01 | BC16 | NAV_BACK: restore server-owned origin/cursor/draft; reauthorize destination read |
| TGA298 | TG69 | ready | 1 | История переписки | TG70 | CB17 | BC16 | support.ticket.read / support.messages.list; verify replyAllowed |
| TGA299 | TG69 | ready | 2 | Ответить | TG71 | CB17 | BC16 | support.ticket.read / support.messages.list; verify replyAllowed |
| TGA300 | TG69 | ready | 3 | Назад | TG68 | CB01 | BC16 | NAV_BACK: restore server-owned origin/cursor/draft; reauthorize destination read |
| TGA301 | TG69 | temporary_read_error | 1 | Повторить | TG69 | CB01 | BC16 | read/reconcile current screen via support.ticket.read; never resubmit mutation |
| TGA302 | TG69 | temporary_read_error | 2 | Назад | TG68 | CB01 | BC16 | NAV_BACK: restore server-owned origin/cursor/draft; reauthorize destination read |
| TGA303 | TG70 | ready | 1 | ◀ Предыдущая | TG70 | CB02 | BC16 | PAGE_PREVIOUS: support.messages.list; server snapshot/cursor read |
| TGA304 | TG70 | ready | 1 | Следующая ▶ | TG70 | CB02 | BC16 | PAGE_NEXT: support.messages.list; server snapshot/cursor read |
| TGA305 | TG70 | ready | 2 | Ответить | TG71 | CB17 | BC16 | support.ticket.read / support.messages.list; verify replyAllowed |
| TGA306 | TG70 | ready | 3 | Назад | TG69 | CB01 | BC16 | NAV_BACK: restore server-owned origin/cursor/draft; reauthorize destination read |
| TGA307 | TG70 | temporary_read_error | 1 | Повторить | TG70 | CB01 | BC16 | read/reconcile current screen via support.messages.list; never resubmit mutation |
| TGA308 | TG70 | temporary_read_error | 2 | Назад | TG69 | CB01 | BC16 | NAV_BACK: restore server-owned origin/cursor/draft; reauthorize destination read |
| TGA309 | TG71 | ready | 1 | Отправить ответ | TG69 | CB17 | BC16, BC17 | support.reply.create; owned ticket/state/revision/key + outbox |
| TGA310 | TG71 | ready | 2 | Отменить | TG69 | CB01 | BC16 | NAV_OPEN: support.ticket.read |
| TGA311 | TG71 | ready | 3 | Назад | TG69 | CB01 | BC16 | NAV_BACK: restore server-owned origin/cursor/draft; reauthorize destination read |
| TGA312 | TG71 | temporary_read_error | 1 | Повторить | TG71 | CB01 | BC16 | read/reconcile current screen via support.draft.read / support.ticket.read; never resubmit mutation |
| TGA313 | TG71 | temporary_read_error | 2 | Назад | TG69 | CB01 | BC16 | NAV_BACK: restore server-owned origin/cursor/draft; reauthorize destination read |
| TGA314 | TG72 | ready | 1 | Пользовательское соглашение | TG73 | CB18 | BC15 | legal.published.read(kind=terms) |
| TGA315 | TG72 | ready | 2 | Политика конфиденциальности | TG74 | CB18 | BC15 | legal.published.read(kind=privacy) |
| TGA316 | TG72 | ready | 3 | Помощь / правила теста | TG75 | CB01 | BC15 | NAV_OPEN: help.published.read |
| TGA317 | TG72 | ready | 4 | Назад | TG01 | CB01 | BC01, BC03 | NAV_BACK: restore server-owned origin/cursor/draft; reauthorize destination read |
| TGA318 | TG72 | temporary_read_error | 1 | Повторить | TG72 | CB01 | BC15 | read/reconcile current screen via legal/help.current.read; never resubmit mutation |
| TGA319 | TG72 | temporary_read_error | 2 | Назад | TG01 | CB01 | BC01, BC03 | NAV_BACK: restore server-owned origin/cursor/draft; reauthorize destination read |
| TGA320 | TG73 | ready | 1 | ◀ Предыдущая | TG73 | CB02 | BC15 | PAGE_PREVIOUS: legal.published.read(kind=terms); server snapshot/cursor read |
| TGA321 | TG73 | ready | 1 | Следующая ▶ | TG73 | CB02 | BC15 | PAGE_NEXT: legal.published.read(kind=terms); server snapshot/cursor read |
| TGA322 | TG73 | ready | 2 | Назад | TG72/TG02/TG58 | CB01 | BC15 | NAV_BACK: restore server-owned origin/cursor/draft; reauthorize destination read |
| TGA323 | TG73 | temporary_read_error | 1 | Повторить | TG73 | CB01 | BC15 | read/reconcile current screen via legal.published.read(kind=terms); never resubmit mutation |
| TGA324 | TG73 | temporary_read_error | 2 | Назад | TG72/TG02/TG58 | CB01 | BC15 | NAV_BACK: restore server-owned origin/cursor/draft; reauthorize destination read |
| TGA325 | TG74 | ready | 1 | ◀ Предыдущая | TG74 | CB02 | BC15 | PAGE_PREVIOUS: legal.published.read(kind=privacy); server snapshot/cursor read |
| TGA326 | TG74 | ready | 1 | Следующая ▶ | TG74 | CB02 | BC15 | PAGE_NEXT: legal.published.read(kind=privacy); server snapshot/cursor read |
| TGA327 | TG74 | ready | 2 | Назад | TG72/TG02/TG58 | CB01 | BC15 | NAV_BACK: restore server-owned origin/cursor/draft; reauthorize destination read |
| TGA328 | TG74 | temporary_read_error | 1 | Повторить | TG74 | CB01 | BC15 | read/reconcile current screen via legal.published.read(kind=privacy); never resubmit mutation |
| TGA329 | TG74 | temporary_read_error | 2 | Назад | TG72/TG02/TG58 | CB01 | BC15 | NAV_BACK: restore server-owned origin/cursor/draft; reauthorize destination read |
| TGA330 | TG75 | ready | 1 | ◀ Предыдущая | TG75 | CB02 | BC15 | PAGE_PREVIOUS: help.published.read; server snapshot/cursor read |
| TGA331 | TG75 | ready | 1 | Следующая ▶ | TG75 | CB02 | BC15 | PAGE_NEXT: help.published.read; server snapshot/cursor read |
| TGA332 | TG75 | ready | 2 | Назад | TG72 | CB01 | BC15 | NAV_BACK: restore server-owned origin/cursor/draft; reauthorize destination read |
| TGA333 | TG75 | temporary_read_error | 1 | Повторить | TG75 | CB01 | BC15 | read/reconcile current screen via help.published.read; never resubmit mutation |
| TGA334 | TG75 | temporary_read_error | 2 | Назад | TG72 | CB01 | BC15 | NAV_BACK: restore server-owned origin/cursor/draft; reauthorize destination read |
| TGA335 | TG80 | ready | 1 | ◀ Предыдущая | TG80 | CB02 | BC08 | PAGE_PREVIOUS: library.work.read; server snapshot/cursor read |
| TGA336 | TG80 | ready | 1 | Следующая ▶ | TG80 | CB02 | BC08 | PAGE_NEXT: library.work.read; server snapshot/cursor read |
| TGA337 | TG80 | ready | 2 | Просмотр / воспроизведение | TG81 | CB11 | BC08 | work.result.read/deliver |
| TGA338 | TG80 | ready | 3 | Скачать | TG82 | CB11 | BC08 | work.download.authorize; list owned media |
| TGA339 | TG80 | ready | 4 | Повторить | TG83 | CB01 | BC08 | read/reconcile current screen via library.work.read; never resubmit mutation |
| TGA340 | TG80 | ready | 5 | Назад | TG06/TG07/TG08/TG09 | CB01 | BC08 | NAV_BACK: restore server-owned origin/cursor/draft; reauthorize destination read |
| TGA341 | TG80 | temporary_read_error | 1 | Повторить | TG80 | CB01 | BC08 | read/reconcile current screen via library.work.read; never resubmit mutation |
| TGA342 | TG80 | temporary_read_error | 2 | Назад | TG06/TG07/TG08/TG09 | CB01 | BC08 | NAV_BACK: restore server-owned origin/cursor/draft; reauthorize destination read |
| TGA343 | TG81 | ready | 1 | Скачать | TG82 | CB11 | BC08 | work.download.authorize; list owned media |
| TGA344 | TG81 | ready | 2 | Повторить | TG83 | CB01 | BC08 | read/reconcile current screen via work.result.read/deliver; never resubmit mutation |
| TGA345 | TG81 | ready | 3 | Назад | TG80/TG15/TG25/TG35/TG45 | CB01 | BC08 | NAV_BACK: restore server-owned origin/cursor/draft; reauthorize destination read |
| TGA346 | TG81 | temporary_read_error | 1 | Повторить | TG81 | CB01 | BC08 | read/reconcile current screen via work.result.read/deliver; never resubmit mutation |
| TGA347 | TG81 | temporary_read_error | 2 | Назад | TG80/TG15/TG25/TG35/TG45 | CB01 | BC08 | NAV_BACK: restore server-owned origin/cursor/draft; reauthorize destination read |
| TGA348 | TG82 | ready | 1 | {fileName} | TG82 | CB11 | BC08 | work.download.authorize/deliver |
| TGA349 | TG82 | ready | 2 | Назад | TG80/TG81 | CB01 | BC08 | NAV_BACK: restore server-owned origin/cursor/draft; reauthorize destination read |
| TGA350 | TG82 | temporary_read_error | 1 | Повторить | TG82 | CB01 | BC08 | read/reconcile current screen via work.download.authorize/deliver; never resubmit mutation |
| TGA351 | TG82 | temporary_read_error | 2 | Назад | TG80/TG81 | CB01 | BC08 | NAV_BACK: restore server-owned origin/cursor/draft; reauthorize destination read |
| TGA352 | TG83 | ready | 1 | Продолжить | TG12/TG22/TG32/TG42/TG10/TG20/TG30/TG40 | CB12 | BC08, BC04, BC06 | generation.draft.cloneOwned; fresh capability; no copied quote/charge |
| TGA353 | TG83 | ready | 2 | Отменить | TG80/TG81 | CB01 | BC08 | NAV_OPEN: library.work.read |
| TGA354 | TG83 | ready | 3 | Назад | TG80/TG81 | CB01 | BC08 | NAV_BACK: restore server-owned origin/cursor/draft; reauthorize destination read |
| TGA355 | TG83 | temporary_read_error | 1 | Повторить | TG83 | CB01 | BC08 | read/reconcile current screen via generation.draft.cloneOwned; never resubmit mutation |
| TGA356 | TG83 | temporary_read_error | 2 | Назад | TG80/TG81 | CB01 | BC08 | NAV_BACK: restore server-owned origin/cursor/draft; reauthorize destination read |
| TGA357 | TG90 | ready | 1 | {enumLabel} | TG13/TG23/TG33/TG43 | CB05 | BC04, BC06 | draft.parameter.patch; capability validation; quote.invalidate |
| TGA358 | TG90 | ready | 2 | Сбросить | TG13/TG23/TG33/TG43 | CB05 | BC04, BC06 | draft.parameter.patch; capability validation; quote.invalidate |
| TGA359 | TG90 | ready | 3 | Назад | TG13/TG23/TG33/TG43 | CB01 | BC04, BC05 | NAV_BACK: restore server-owned origin/cursor/draft; reauthorize destination read |
| TGA360 | TG90 | temporary_read_error | 1 | Повторить | TG90 | CB01 | BC04, BC05 | read/reconcile current screen via draft.read / capability.read; never resubmit mutation |
| TGA361 | TG90 | temporary_read_error | 2 | Назад | TG13/TG23/TG33/TG43 | CB01 | BC04, BC05 | NAV_BACK: restore server-owned origin/cursor/draft; reauthorize destination read |
| TGA362 | TG90 | boolean | 1 | Да | TG13/TG23/TG33/TG43 | CB05 | BC04, BC06 | draft.parameter.patch; capability validation; quote.invalidate |
| TGA363 | TG90 | boolean | 2 | Нет | TG13/TG23/TG33/TG43 | CB05 | BC04, BC06 | draft.parameter.patch; capability validation; quote.invalidate |
| TGA364 | TG90 | boolean | 3 | Назад | TG13/TG23/TG33/TG43 | CB01 | BC04, BC05 | NAV_BACK: restore server-owned origin/cursor/draft; reauthorize destination read |
| TGA365 | TG90 | enum_paged | 2 | ◀ Предыдущая | TG90 | CB02 | BC04, BC05 | PAGE_PREVIOUS: draft.parameter.patch; server snapshot/cursor read |
| TGA366 | TG90 | enum_paged | 2 | Следующая ▶ | TG90 | CB02 | BC04, BC05 | PAGE_NEXT: draft.parameter.patch; server snapshot/cursor read |
| TGA367 | TG91 | ready | 1 | Отменить задание | TG15/TG25/TG35/TG45 | CB10 | BC07 | job.cancel.request |
| TGA368 | TG91 | ready | 2 | Продолжить ожидание | TG15/TG25/TG35/TG45 | CB01 | BC07 | NAV_OPEN: job.read |
| TGA369 | TG91 | ready | 3 | Назад | TG15/TG25/TG35/TG45 | CB01 | BC07 | NAV_BACK: restore server-owned origin/cursor/draft; reauthorize destination read |
| TGA370 | TG91 | temporary_read_error | 1 | Повторить | TG91 | CB01 | BC07 | read/reconcile current screen via job.read; never resubmit mutation |
| TGA371 | TG91 | temporary_read_error | 2 | Назад | TG15/TG25/TG35/TG45 | CB01 | BC07 | NAV_BACK: restore server-owned origin/cursor/draft; reauthorize destination read |

Документационная сверка: 64 screen IDs; 371 уникальных action IDs (включая условные/error/reply шаблоны, не число одновременно видимых кнопок); 38 U-ID покрыты таблицей паритета. Проверка — статическая связность, row/label/callback/BC/authority/repeat. Runtime, native client, launch proof и внешний provider/payment не запускались.

### Каталог рекомендуемых параметров S1

RP-S1-* — производные ссылки на уже отмеченные предложения, не новые решения. Authority статуса остаётся R1-D01–D09. Обязательные пять работ на library странице, точные labels/цвета/fallback, пять главных пунктов и существующий GIF не требуют повторного утверждения и не превращаются в предлагаемые параметры. В последней строке ниже pending относится только к engineering adapter/client serialization, а не к обязательности fallback. Числа 64/38/371 и номера ID — структурный учёт, не параметры политики. Неопределённые MIME/size/count/quote TTL/FX/rounding не получают выдуманного значения; они остаются в соответствующих D04/D08/D09.

| Parameter ID | Decision | Имя | Рекомендация | Единица | Основание в контракте | Статус |
|---|---|---|---|---|---|---|
| RP-S1-001 | R1-D03 | work_excerpt_limit | 32 | Unicode graphemes | TELEGRAM_UX_CONTRACT.md#§2 | RECOMMENDED_PENDING_OWNER_APPROVAL |
| RP-S1-002 | R1-D03 | model_page_size | 5 | models/page | TELEGRAM_UX_CONTRACT.md#§3 TG10/20/30/40 | RECOMMENDED_PENDING_OWNER_APPROVAL |
| RP-S1-003 | R1-D03 | ledger_page_size | 5 | events/page | TELEGRAM_UX_CONTRACT.md#§4 TG55 | RECOMMENDED_PENDING_OWNER_APPROVAL |
| RP-S1-004 | R1-D03 | referral_history_page_size | 5 | events/page | TELEGRAM_UX_CONTRACT.md#§5 TG63 | RECOMMENDED_PENDING_OWNER_APPROVAL |
| RP-S1-005 | R1-D03 | ticket_page_size | 5 | tickets/page | TELEGRAM_UX_CONTRACT.md#§5 TG68 | RECOMMENDED_PENDING_OWNER_APPROVAL |
| RP-S1-006 | R1-D03 | thread_page_size | 5 | messages/page | TELEGRAM_UX_CONTRACT.md#§5 TG70 | RECOMMENDED_PENDING_OWNER_APPROVAL |
| RP-S1-007 | R1-D06 | display_timezone | UTC | timezone | TELEGRAM_UX_CONTRACT.md#§1 | RECOMMENDED_PENDING_OWNER_APPROVAL |
| RP-S1-008 | R1-D03 | navigation_handle_ttl | 24 | hours | TELEGRAM_UX_CONTRACT.md#§9 CB01/CB02 | RECOMMENDED_PENDING_OWNER_APPROVAL |
| RP-S1-009 | R1-D03 | mutation_handle_ttl | 15 | minutes | TELEGRAM_UX_CONTRACT.md#§9 CB03–CB18 | RECOMMENDED_PENDING_OWNER_APPROVAL |
| RP-S1-010 | R1-D03 | callback_handle_entropy | 24 | random bytes | TELEGRAM_UX_CONTRACT.md#§9 | RECOMMENDED_PENDING_OWNER_APPROVAL |
| RP-S1-011 | R1-D03 | admin_reply_layout | Приложение &#124; Админ панель | one row / two buttons | TELEGRAM_UX_CONTRACT.md#§7 | RECOMMENDED_PENDING_OWNER_APPROVAL |
| RP-S1-012 | R1-D03 | additional_submenus | account/referral/support/information submenus as TG50–75 | menu layout | TELEGRAM_UX_CONTRACT.md#§2/§4/§5 | RECOMMENDED_PENDING_OWNER_APPROVAL |
| RP-S1-013 | R1-D02 | admin_origin | https://admin.flowgen.jcmir.ru/ | HTTPS origin | TELEGRAM_UX_CONTRACT.md#§7 | RECOMMENDED_PENDING_OWNER_APPROVAL |
| RP-S1-014 | R1-D05 | topup_reward_rate | 500 | basis points | TELEGRAM_UX_CONTRACT.md#§10 D05 / TG64 | RECOMMENDED_PENDING_OWNER_APPROVAL |
| RP-S1-015 | R1-D07 | manual_credit_test_limit | 100000 | internal tokens | TELEGRAM_UX_CONTRACT.md#§10 D07 | RECOMMENDED_PENDING_OWNER_APPROVAL |
| RP-S1-016 | R1-D08 | new_report_cooldown | 5 | minutes | TELEGRAM_UX_CONTRACT.md#§10 D08 / TG66 | RECOMMENDED_PENDING_OWNER_APPROVAL |
| RP-S1-017 | R1-D03 | unsupported_style_adapter | native unstyled button preserving exact label/order/action | client fallback mapping | TELEGRAM_UX_CONTRACT.md#§1 / §10 | RECOMMENDED_PENDING_OWNER_APPROVAL |

`g_ids` в производном JSON — адресное покрытие действующих строк G01–G64 [TRACEABILITY](TRACEABILITY.md), не новые scope IDs. На action наследуются применимые screen requirements; reply launch отдельно связывается с G05–G09/G12. Это покрытие требований, не утверждение runtime PASS.
