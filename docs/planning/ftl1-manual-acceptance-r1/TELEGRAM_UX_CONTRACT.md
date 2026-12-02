# Telegram UX: инженерный контракт R1

**BATCH=DOC-DEEPENING-02/S1 · FUNCTIONAL_TEST.** Связанные задачи R1-05, R1-06, R1-16 и R1-24 определены в [TASKLIST](TASKLIST.md); их канонические названия и исторические связи не переопределяются этим контрактом.

Статус: **DESIGN_PROPOSAL**, документация, не описание уже работающего продукта. Основание: [требования владельца](sources/OWNER_REQUIREMENTS.md), [SPEC](SPEC.md), [решения](DECISIONS.md). Исходная ревизия: `151a02bfc7b13a456e3f4ee0487de4702ae488f8`. Разработка, миграции, реальные генерации, платежи, рассылки и изменения VDS не разрешены. `LAUNCH_EXPERIMENT=NOT_RUN`; безопасная однокликовая авторизация не доказана. Историческая приёмка 81/81 не изменяется.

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
| TG56 / TG55 | «Операция {publicOperationRef}\nТип: {operationType}.\nСумма: {signedAmount}.\nДата: {date} ({timezone}).\nСтатус: {operationState}.\nОснование: {safeReason}.» | Назад → TG55 с тем же cursor | ledger.operation.read; только owned; не раскрывать provider secrets/чужого actor; исправление ledger не доступно |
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
Reply Приложение → user launch; Reply Админ панель → admin launch (proof NOT_RUN)
```

Каждое ребро Назад задано в реестре; коллекции и dynamic enum имеют self-edge pagination. Подтверждение/отмена не скрытые команды: TG14/24/34/44 confirm создаёт job; их Cancel возвращает input и инвалидирует только quote; TG91 cancel отдельная мутация durable job. TG53 Cancel не отменяет уже подтверждённый банковский платёж. Назад из TG54 лишь навигация, pending invoice продолжает reconciliation. Разрешение поддержки без допуска не расширяет protected backend scope.

## 9. Callback-контракт

Предлагаемый формат `r1:<handle>`: ASCII prefix и криптографически случайный base64url opaque handle из 24 байт (32 символа), всего 35 UTF-8 bytes, строго меньше Telegram 64 bytes. Это проект формата, не новая authority. Хранилище handle содержит current userId, telegramUserId, chatId, messageId/active message binding, screenId, action enum, owned resource reference, pagination snapshot/cursor, draft revision, quote reference, capability/version, expiry, consumed/result reference, server idempotency key. Эти значения не помещаются целиком в callback. Серверный generated handle не равен Telegram ID, work ID или цене.

Рекомендация TTL: навигация 24 часа, мутации 15 минут; quote expiry отдельно по FINANCE, никогда не продлевается callback TTL. Значения TTL — инженерные рекомендации до согласования в реализации. Для handle проверяются случайность, exact lookup, expiry, actor/chat ownership, текущая authority, expected revision и ownership всех ресурсов. Read handles допускают повтор; mutation handles повторяют сохранённый результат. Handle mutation не может менять payload после preview. Не передавать полный prompt, секреты, произвольный URL/route/SQL, счётчик цены, balance или raw identity. Даже подписанный launch proof лишь основание серверной верификации; ни callback, ни клиентский ID/price не заменяют trusted authority и серверный расчёт.

| Action enum (значение хранится сервером) | Источник → цель | Вход из доверенного server state | Серверная операция / повтор / отказ |
|---|---|---|---|
| NAV_OPEN / NAV_BACK | все строки реестра → разрешённый target/origin | screen, origin, parent stack | read only; reauthorize; invalid → TG01/TG02/TG03 |
| PAGE_NEXT / PAGE_PREVIOUS | TG06–09, models, TG55/63/68/70/73–75/80/90 → self | signed server cursor/snapshot/filter | list/read; cursor отсутствует — не рисовать; не число страницы от клиента |
| MODEL_SELECT | TG11/21/31/41 → input | model binding, capability revision, category | draft.selectModel; availability check; старый quote invalid |
| INPUT_CLEAR / INPUT_SAVE | input → input | active owned draft и attachment refs | draft.update; reject stale revision; message input связывается с active draft, не с текстовым ID |
| PARAM_OPEN / PARAM_SET / PARAM_RESET | params ↔ TG90 | descriptor key/value из capability, revision | validate+patch; нет произвольного JSON path; defaults только capability |
| QUOTE_CREATE | input → TG14/24/34/44 | validated immutable draft fingerprint | quote.create; никакого reserve; provider unknown → block |
| QUOTE_CANCEL | quote → input | own quote ref | quote.invalidate; идемпотентно; не отмена job |
| JOB_CONFIRM | quote → status | own valid quote, server idempotency key | атомарный reserve+job/outbox; replay same job; changed payload conflict; dispatch вне транзакции |
| JOB_REFRESH | status → self/result | owned job | job.read; не платный retry |
| JOB_CANCEL_PREVIEW / JOB_CANCEL_CONFIRM | status ↔ TG91 | job revision/cancelAllowed | job.cancel; гонка completion решается durable state; неизвестный outcome reconcile |
| WORK_OPEN / RESULT_OPEN / DOWNLOAD | library/card/status → TG80/81/82 | owned kind/work/media ref | ownership на каждом read/delivery; чужой → generic not_found |
| WORK_REPEAT | TG83 → input/models | owned work, fresh draft identity | clone only inputs; fresh capability and quote, старый charge не копируется |
| PAYMENT_GATEWAY / PAYMENT_PRESET | TG51 → TG52 → TG53 | active gateway/preset revision | preview only; отключение проверяется заново |
| INVOICE_CREATE / INVOICE_REFRESH | TG53 → TG54 → self | immutable preview/key/own invoice | invoice.create/read/reconcile; redirect не credit, webhook не callback пользователя |
| LEDGER_OPEN / REFERRAL_OPEN | TG55/63/60–64 → detail | owned event/policy/link | read only; manual не real payment, referral attribution immutable |
| TICKET_DRAFT / TICKET_PREVIEW / TICKET_CREATE | TG66 → TG67 → TG69 | own draft, approved media, key | atomic policy/cooldown/create/outbox; UI success после durable create |
| TICKET_OPEN / REPLY_CREATE | TG68/69/70/71 → detail | own ticket, reply draft/revision/key | scoped ownership и current ticket state; cooldown не reply limit |
| LEGAL_READ / CONSENT_ACCEPT | TG02/58/72 → legal/корень | exact published legal hashes/version, actor | current version check; accept race → reread; отказ не grant |
| CAMPAIGN_CLICK / POLL_ANSWER | сообщение кампании → approved destination / остаётся poll | delivery/button handle; native poll ID mapping | [COMMUNICATION_CONTRACT](COMMUNICATION_CONTRACT.md): verify reachable/owned mapping, dedupe clicks/answers; не отдельное главное меню; callback-answer «Ответ сохранён.» только после durable update |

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
- D02: admin origin, разрешённые аккаунты/клиенты для launch proof; `NOT_RUN`, отсутствие доказательства не объявляется доказанным platform blocker.
- D03: 32 графемы, точная identity прежнего GIF при расхождении assets/VDS, предложенные подменю кабинета/рефералов/поддержки/информации; layout двух admin reply-кнопок и дополнительные paging defaults.
- D04: единица/FX/markup bounds/rounding, routing policy, quote TTL и limit inputs по каждой модели; неизвестное блокирует запуск, не имеет фиктивного default price.
- D05: 500 bps как предложенная тестовая ставка; basis, snapshot, cutoff, pending invoices, refund/chargeback/debt; условия в TG64 должны следовать опубликованной policy.
- D06: timezone, meaningful activity и attribution clicks; Telegram API acceptance не «прочитано».
- D07: manual funding category и тестовый лимит 100000 внутренних токенов; показ в истории отдельно от платежа.
- D08: cooldown 5 минут/диапазон/0-off; MIME/размер/число изображений, storage, публикация legal/reconsent и тестовые groups/topics; текущий текстовый support не объявляется поддерживающим изображения.
- D09: approved provider hosts, secret storage, три template вида и capability limits; это серверные ограничения, не свободный пользовательский URL.

Любой численный engineering default сверх исходных требований — предложение, а не обход владельца. Программный код, SQL, runtime и внешние системы этим документом не изменяются.

Учёт S1: **64 уникальных экранов/меню**, определённых строками TG01–TG91 с пропусками нумерации; 24 экрана четырёх студий включены в это число. Динамические модели, параметры, страницы, error/empty варианты и две reply-кнопки не считаются дополнительными уникальными экранами. Все 64 строки наследуют A/E/N/P и имеют уточнения в своей строке.
