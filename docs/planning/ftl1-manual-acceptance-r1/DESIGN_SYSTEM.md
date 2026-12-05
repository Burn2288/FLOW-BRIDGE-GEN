# Дизайн-система обоих Mini App — S2

## DOC-OWNER-CLOSURE-04 — действующая дельта, 02.12.2026

Текущий статус: **READY_FOR_DOCUMENTATION_FREEZE_AUDIT**, только `FUNCTIONAL_TEST`; это подготовка к независимому аудиту, не окончательный freeze. [Распоряжение владельца](sources/DOC_OWNER_CLOSURE_04.md) утверждает продуктовые R1-D01–R1-D09 (9/9); рекомендованные технические параметры согласованы главным аудитором только в делегированных пределах. Точная классификация каждой записи, включая AS_IS и составные условия, — [DECISION_PARAMETERS.json](DECISION_PARAMETERS.json); основания — [DECISIONS](DECISIONS.md). Утверждение продуктовой группы не означает закрытия всех её технических условий.

Исторические `PROPOSED`, `RECOMMENDED_PENDING_OWNER_APPROVAL`, «не утверждено», «до решения» и списки открытых рекомендаций в сохранённом тексте DOC-DEEPENING-02 / DOC-FINALIZATION-03 ниже описывают статус **до** этого распоряжения. Они сохранены для истории и не являются текущими воротами повторного утверждения уже согласованных решений. Неизменённые предметные контракты сохраняют силу как критерии будущей реализации; текущие исключения и уточнения указаны в этой дельте и реестре параметров.

Внешние факты не подтверждены: точный Telegram ID Global_admin, приватные roster/тестовые group/topic IDs, реальные FX/тарифы и секреты, фактическое размещение/восстановление ключей, VDS/DNS/HTTPS и native launch. Архитектура двух доменов утверждена, безопасный однокликовый вход не доказан: `LAUNCH_EXPERIMENT=PREPARED_NOT_RUN`. Новые коммерческие/юридические решения, отсутствующие в распоряжении, не согласуются под видом технических параметров. Реализация, merge, VDS и внешние операции отдельно не разрешены: `IMPLEMENTATION_AUTHORIZED=NO`, `MERGE_AUTHORIZED=NO`, `VDS_MODIFICATION_AUTHORIZED=NO`, `LAUNCH_EXPERIMENT_AUTHORIZED=NO`. Исторические 81/81 не изменены; runtime PASS не заявляется.

D03 утверждает предложенную дизайн-систему, превью32 Unicode графемы, дополнительные подменю и пять работ на странице. Конкретные технические tokens/layout/adapter параметры имеют адресную классификацию в UI_ACTION_MAP.json.parameters; недоказанная поддержка native styles сохраняет fallback и не получает runtime PASS.

## Сохранённый контракт и история DOC-FINALIZATION-03

Статус **PROPOSED_FOR_OWNER_REVIEW**, только FUNCTIONAL_TEST. Точные значения ниже — конкретная рекомендация R1-D03 с обоснованием, **не утверждённые владельцем tokens** и не реализация. Все девять решений [DECISIONS](DECISIONS.md) остаются RECOMMENDED_PENDING_OWNER_APPROVAL. **LAUNCH_EXPERIMENT = PREPARED_NOT_RUN**. Код, CSS, assets, runtime макеты и технические эксперименты не создавались.

Источник: оригинальный [ADMIN_PANEL_REFERENCE.webp](ADMIN_PANEL_REFERENCE.webp), просмотренный как изображение, и [требования 4.0/5](sources/OWNER_REQUIREMENTS.md). Референс задаёт тёмно-синюю основу, светлый текст, тонкую cyan/violet обводку, мягкое свечение, скруглённые панели и выделенную статистику. HEX ниже подобраны как инженерная палитра по визуальному направлению, а не объявлены точной пиксельной выборкой. Изображение не используется как фон приложения. Чужие имя, цифры и опечатки не копируются. Схемы — **ДЕМОНСТРАЦИЯ**, placeholder `{server.field}` не фактические данные.

Общий набор применяется к [38 пользовательским экранам](USER_MINIAPP_UX_CONTRACT.md) и [84 административным экранам](ADMIN_MINIAPP_UX_CONTRACT.md). Разные origins, меню и scopes не заменяются единой вкладкой с локальным флагом роли. Identity/session, данные и состояния операций принадлежат [BACKEND](BACKEND_CONTRACTS.md), [API](API_CONTRACTS.md), [DATA](DATA_MODEL.md), связи authority — [CONTRACT_INDEX](CONTRACT_INDEX.md).

## Палитра и семантика

| Token | Рекомендуемое точное значение | Назначение и обоснование |
|---|---|---|
| color.bg.canvas | `#070F2B` | Основной тёмно-синий фон как направление оригинала |
| color.bg.surface | `#111D3D` | Карточка поверх canvas, отделяется без сильного свечения |
| color.bg.raised | `#1B2A50` | Inputs, popup, активный вложенный блок |
| color.bg.overlay | `#030816CC` | Scrim: 80% opacity; не единственная граница dialog |
| color.text.primary | `#F7F9FF` | Основной текст на тёмных поверхностях |
| color.text.secondary | `#C2CEE6` | Подзаголовки и подписи; достаточно светлый для чтения |
| color.text.muted | `#9EAFD0` | Время/metadata; не низкоконтрастный placeholder |
| color.accent.cyan | `#65D7FF` | Focus, links, выбранный nav, основная кнопка |
| color.accent.violet | `#C18AFF` | Вторая часть градиента и графика |
| color.accent.magenta | `#E17AEF` | Только декоративный акцент/третья серия, не мелкий текст |
| color.positive | `#54E7A2` | Положительное действие и подтверждённое состояние |
| color.danger | `#FF8D9A` | Ошибка, отозвать/удалить; обязательно текст/иконка |
| color.warning | `#FFD078` | Unknown, stale, pending; не green success |
| color.info | `#8FB9FF` | Информационное сообщение |
| color.border.default | `#536F9D` | Читаемая тонкая граница активных controls |
| color.border.decorative | `#34466F` | Неинтерактивный divider; не focus indication |
| color.action.ink | `#071126` | Текст на залитых cyan/green/danger кнопках |
| color.focus | `#A4E8FF` | Отдельный focus ring, не только glow |
| color.disabled.bg | `#25314B` | Disabled control без обещания интерактивности |
| color.disabled.text | `#ADB9D0` | Подпись disabled с видимой причиной рядом |

Текстовые links cyan с underline при hover/focus; danger action на светлой заливке использует action.ink. Статус имеет подпись («Подключено», «Недоступно», «Неизвестно»), не только цвет точки. Success определяется сервером: skeleton, timeout, empty и unknown не отображаются зелёными.

Для сохранения существующего выбора темы предлагается light mapping: canvas `#F2F5FC`, surface `#FFFFFF`, raised `#E7EDF8`, primary `#122042`, secondary `#34476A`, muted `#536482`, cyan/link `#075D87`, violet `#6941AA`, positive `#12663F`, danger `#A82039`, warning `#795000`, border `#71819C`, focus `#006A94`. Не инвертировать картинки/видео. Dark — основной режим; сохранённое предпочтение пользователя сохраняется через текущий profile service. Светлая тема подлежит той же будущей проверке контраста; не объявляется готовой.

## Типографика, размеры и интервалы

Шрифт: системный стек `Inter, system-ui, -apple-system, Segoe UI, sans-serif`, без обязательной внешней загрузки и без нового сетевого ресурса на малом VDS. Inter используется лишь при доступном лицензированном локальном ресурсе в будущей реализации. Русский текст, ID и длинные единицы не обрезаются до потери смысла.

| Стиль | Mobile font / line / weight | Desktop | Использование |
|---|---|---|---|
| Display | 28 / 34 px / 700 | 40 / 48 px / 700 | Заголовок главной; на 320 px до 26/32 |
| H1 | 24 / 30 px / 700 | 32 / 40 px / 700 | Заголовок раздела |
| H2 | 20 / 26 px / 650 | 24 / 32 px / 650 | Карточка/подраздел |
| Body | 16 / 24 px / 400 | 16 / 24 px / 400 | Основной текст, form values |
| Label | 14 / 20 px / 600 | 14 / 20 px / 600 | Названия полей/кнопок |
| Caption | 13 / 18 px / 400 | 13 / 18 px / 400 | Metadata, время; не основной текст |
| Metric | 28 / 34 px / 700 | 36 / 44 px / 700 | Только реальные агрегаты с единицами |
| Code/ID | 14 / 20 px / 400, monospace | то же | UUID/Telegram ID, перенос в длинном контейнере |

Минимальный размер ввода 16 px предотвращает нежелательный mobile zoom. Денежные значения используют tabular numerals, единицы всегда рядом; единицы не превращаются в валюту молча. Шкала spacing: **4, 8, 12, 16, 20, 24, 32, 40, 48, 64 px**. Между label и input 8 px, между полями 16 px, между секциями 24 px, padding карточки 20 px (16 на mobile), gap grid 16 px (24 Desktop). Radius: input/button 12 px; badge 999 px; card 24 px; dialog 24 px; small preview 16 px. Border 1 px, selected/focus outline 2 px; при масштабировании border остаётся видимым.

Контроль минимум 44×44 CSS px, primary button min-height 48 px; icon button 44×44 с icon 24 px. Multiline input min-height 120 px. На узкой ширине кнопки submit/cancel располагаются вертикально, primary после review; порядок DOM совпадает с чтением. Размеры — рекомендации: дают место русским названиям и безопасному касанию.

## Градиенты, глубина и движение

Декоративная обводка: линейный градиент **125deg, `#65D7FF` 0%, `#7E9BFF` 48%, `#C18AFF` 100%**, толщина 1 px, не единственная граница активного поля. Акцентная иконка использует тот же градиент на нейтральной подложке raised. Поверхность карточки: **145deg, `#16284C` 0%, `#121B39` 60%, `#1B1840` 100%**. Primary button — однотонный cyan с тёмным текстом для предсказуемого контраста, градиент не проходит под мелким текстом.

Мягкий card glow: `0 0 24px #65D7FF1F`, дополнительный violet `0 0 32px #C18AFF14`; обычная карточка без постоянного тяжёлого glow. Shadow dialog: `0 16px 48px #00000066`. Выделяется одна главная статистическая карточка, остальные проще; не превращать референс в яркий neon по всей странице. Motion: hover/focus 120 ms, disclosure 180 ms, page transition максимум 160 ms; при reduced-motion 0 ms и без shimmer/pulsing. Никаких бесконечных пульсаций финансового success или индикатора «онлайн». Spinner сопровождается текстом и `aria-busy`, не блокирует Back без причины.

## Реестр компонентов — 22 компонента C01–C22

| ID | Компонент | Анатомия и поведение / состояния |
|---|---|---|
| C01 | AppShell | Header, main landmark, safe areas, route title, реальная навигация; отдельный user/admin scope; loading/offline/revoked |
| C02 | BrandHeader | FLOW BRIDGE, фактический status label+dot, профиль либо «Администратор», настройки только с действием; длинное имя переносится |
| C03 | SectionCard | Icon, title, description, chevron; целая область доступна клавиатуре; default/hover/focus/disabled с причиной; без вложенных конфликтных links |
| C04 | MetricCard | Значение+unit, definition tooltip, период/timezone/updated; loading/empty/unknown/error; zero не unknown, нулевая база → н/д |
| C05 | WorkCard | Safe thumbnail/player type, prompt preview, historical price/unit/funding, status; owned link; unavailable media не trigger generation |
| C06 | PrimaryButton | Cyan fill/action.ink; default, hover raised brightness без opacity текста, pressed, focus ring, busy text+spinner, disabled reason; идемпотентность серверная |
| C07 | SecondaryBackButton | Outline border+primary text; «Назад», «Отмена», менее сильное действие; родитель восстанавливается без повторной мутации |
| C08 | PositiveDangerButton | Positive fill «Подтвердить», danger fill «Отозвать»; смысл словами, confirm review перед эффектом; protected Global_admin не предлагает revoke |
| C09 | InputTextarea | Label, hint, input, field error; 16 px; required явно; normal/focus/invalid/disabled/read-only; errors связаны с control |
| C10 | SelectDynamicField | Schema-driven enum/число/voice/ratio, required/bounds/default; unsupported не показывается; сервер валидирует; enum title не authority value |
| C11 | UploadField | MIME/count/size hint, owned upload handles, progress, remove, retry; unsupported/error/pending/ready; без arbitrary URL и auto-play |
| C12 | ToggleCheckboxRadio | Доступная label и status; role switch/checkbox/radio по смыслу; keyboard Space/arrows; изменение server policy сначала draft/preview/confirm |
| C13 | StatusBadgeAlert | Текст+icon+семантический цвет; pending/unknown/success/error/disabled/empty, safe correlation code; не stacktrace/secret |
| C14 | SearchFilterPagination | Search label/debounce; enum filters и cursor; Next/Previous только по серверу; библиотека max 5; reset cursor при изменении фильтра |
| C15 | DataListTable | Desktop table с headers, mobile labeled cards; stable keys; empty/skeleton/error; bounded pagination; no horizontal scroll |
| C16 | SegmentBuilder | ALL/ANY явно, mandatory gates locked, selected polls/options; unique count+exclusions+revision; оценка устарела → пересчитать |
| C17 | LineBarChart | Период/legend/units/timezone, отдельная серия/валюта; accessible table; empty/error/stale; нулевая база без процента |
| C18 | ModalDrawerConfirm | Heading, review object/version/diff/amount/unit, cancel+confirm; focus trap, Escape до запроса, restore focus; pending/unknown outcome не fake success |
| C19 | PreviewDiff | Safe rendered content + revision fingerprint и field diff; preview не отправляет/публикует; stale требует нового просмотра |
| C20 | TimelineReceipt | Append-only events/time/actor/status; immutable operation ID; суммы/единицы; no data ≠ no events; компенсация отдельной записью |
| C21 | NavigationBar | Только работающие routes, selected label и icon, Back к parent, Telegram BackButton; safe-area bottom; disabled link не притворяется маршрутом |
| C22 | MediaLegalViewer | Safe image/audio/video либо Markdown legal; controls/captions, без autoplay и raw HTML/JS; owned media access; version/hash legal |

C06/C07/C08 делят общую геометрию, но различаются семантикой; это три компонента, а не новые операции. Dialog/drawer — адаптивные формы C18, не два независимых backend механизма. U/A экран может использовать несколько компонентов; число компонентов не равно числу новых features.

## Навигация, графики и modal

Предлагаемый footer ограничен «Главная» и контекстным «Назад», чтобы не создавать конкурирующие пять top-level вкладок. На главной «Назад» отсутствует. Это рекомендация D03; до подтверждения не переносить декоративные пять значков/чужой handle из изображения. Desktop может иметь левую вертикальную навигацию с теми же существующими разделами; пользовательская библиотека остаётся внутри студии. UI routing не даёт прав, админское приложение не открывается обычному пользователю.

Иконки: единый outline набор с русской подписью, viewbox 24×24, stroke 1.75–2 px, декоративные aria-hidden. Встроенные SVG будущей реализации не исполняют scripts; не требовать неизвестный CDN. Значения: chart — статистика, users — админы/пилот, megaphone — коммуникации, chip — модели/API, wallet — пополнение, shield/settings — общие настройки; user studios используют image/video/mic/music. Не использовать emoji как единственный статус или действие. Icon-only controls имеют доступное имя и tooltip.

График C17: line для daily activity, bar для option votes/delivery; никаких 3D или осей без unit. Палитра серий cyan/violet/positive/warning, различать также dash/marker/legend. Tooltip содержит дату+timezone+значение+unit, доступен клавиатурой; при нуле честный ноль, при неизвестном gap и подпись. Градиентная area допустима с opacity до 12%, не скрывает grid. Рядом доступная таблица данных; метрики не сравниваются в одной оси при разных валютах. Multi-answer poll имеет пояснение суммы >100%; нулевая база не приводит к Infinity.

C18: начальный focus на заголовке review либо безопасном cancel; destructive confirm не default Enter без осмысленного review. Tab остаётся в dialog, Esc закрывает до мутации, close возвращает focus к trigger. Во время durable операции можно уйти к статусу, но не терять её ID и не посылать новую команду. Если сервер отвечает unknown, сохраняется ссылка на сверку; «Готово» не рисуется. Publish подтверждает версию и эффект на новые операции; история не переписывается.

## Mobile, Desktop и безопасные области

| Диапазон | Компоновка |
|---|---|
| 320–359 CSS px | 1 колонка, outer padding 12 px, gap 12 px, metrics вертикально, кнопки full width, header с переносом |
| 360–430 CSS px | 1 колонка, padding 16 px, gap 16 px; две короткие metrics лишь при отсутствии переполнения; forms без боковой панели |
| 431–767 CSS px | 1 колонка форм до 640 px, cards могут быть 2 при min-width 280 px; никаких скрытых обязательных полей |
| 768–1023 CSS px | 2 колонки overview; form одна до 640 px; nav не перекрывает контент |
| ≥1024 CSS px | Content max 1120 px, optional sidebar 224 px + gap24; forms max640, grids 2–3 только при min card280 |

Safe top/bottom = максимум между Telegram-provided content safe inset и CSS env safe-area-inset, не двойное суммирование одинакового системного inset. При отсутствии Telegram API используется CSS env, затем 0. Header top padding = safe top +16 px, footer bottom = safe bottom+12 px; main bottom padding учитывает фактическую высоту footer+16 px. Обновления viewport/safe area обрабатываются при открытии клавиатуры/orientation; fixed footer не перекрывает last input или confirm. Touch scroll не должен прокручивать фон за modal. Ни desktop-имитация mobile, ни статический screenshot не доказательство native WebView.

## Доступность и будущая проверка

Цель будущей реализации: WCAG 2.2 AA — обычный текст ≥4.5:1, крупный ≥3:1, controls/focus ≥3:1 к окружению. Рекомендуемые pairs надо измерить в собранном UI, включая gradient edges, light theme, disabled reason и opacity; здесь измерение runtime не выполнялось. Focus: 2 px color.focus + offset3 px, видим без glow. Zoom текста 200%, reflow 320 CSS px, без обрезки labels; информация никогда только цветом. Form summary перечисляет ошибки и переводит focus к первому полю; сообщения success/error читаются live region без постоянного шумного polling. Labels существуют постоянно, placeholder их не заменяет. Heading hierarchy одна H1, затем H2; DOM order совпадает с визуальным. Confirmation balance/price читается полностью, а не только через tooltip.

Проверить все компоненты keyboard-only, screen reader, reduced motion, тёмная/светлая темы, 320/360/390/430 и Desktop, большое системное начертание, длинные русские подписи, многоразрядные целые суммы и UUID, отсутствие данных, API failure/revoked/unknown. Системные dialogs Telegram, poll и payment controls не подделывать веб-картинками. Скриншоты будущих проверок маркировать по test account/SHA/состоянию; synthetic/demo данные не выдавать за фактическую эксплуатацию.

Связанные subject contracts: [FINANCE](FINANCE_CONTRACT.md) для сумм и unit, [COMMUNICATION](COMMUNICATION_CONTRACT.md) для polls/metrics/media, [OPERATIONS](OPERATIONS_SETTINGS_CONTRACT.md) для legal/support/routes, [PROVIDER](PROVIDER_TEMPLATE_CONTRACT.md) для динамических полей и masked secrets. Никакие дизайн-токены не обходят эти гарантии.

Открыто для владельца: подтверждение palette/typography/spacing/radius/glow/светлой темы/footer (D03); это один согласованный рекомендованный набор, а не выбор разработчиком в процессе. Launch/origins (D02) отдельно не доказаны. Контраст в реальном UI, Telegram client поведение и screenshot review остаются будущими критериями **NOT_RUN**, не результатом этой документации.

## DOC-FINALIZATION-03 — сверка оригинала и интерактивности

Исходный ADMIN_PANEL_REFERENCE.webp повторно просмотрен как изображение и не изменён. Сохранены композиционные требования: FLOW BRIDGE слева, status и badge ADMIN сверху, настройки справа; крупный заголовок; выделенная широкая статистика; далее пять разделов 4.1/4.3/4.4/4.5/4.6 в исходном порядке. Cyan→violet тонкие обводки, тёмно-синяя основа, белая типографика, мягкое свечение и скругления остаются исходным направлением. Числа, чужой handle, декоративные footer icons и опечатка в подписи графика не являются продуктовым требованием. Статистика 4.2 остаётся отдельной большой областью и переходом A14; пять разделов её не вытесняют. U03 сохраняет собственные пять пунктов владельца, библиотека внутри студии.

Существующие HEX/шрифты/радиусы/отступы/light mapping/glow/footer сопоставлены с оригиналом как **рекомендации R1-D03**, без объявления точной пиксельной копии и без нового утверждения. Контраст/реальное поведение WebView/клавиатура/reflow остаются будущими NOT_RUN проверками; документационная сверка изображения не заменяет эти измерения. 320/360/390/430 и Desktop, безопасные области и 22 компонента сохранены. Новые assets и runtime-макеты не созданы.

[UI_ACTION_MAP.json](UI_ACTION_MAP.json) связывает каждый U/A экран с C01–C22 и по отдельности адресует интерактивность. Компонент не является API: local controls имеют явный N/A, мутация связывается с typed API/BC и server validation. C06/C08 busy блокируют повтор confirm; C07/C21 не повторяют команду; C14 хранит cursor/filter и отдельно Next/Previous; C18 отличает локальное закрытие от серверного удаления draft; C19 не публикует; C20 не изменяет историю; C22 получает binary только через owned API, legal через published version/hash. Доступность предполагает keyboard focus, readable reason/error, active label и safe state для каждого control, включая disabled.

Реестр применения компонентов (ID экранов — точные ключи JSON):

| Компонент | Применение в экранном реестре |
|---|---|
| C01 | U01, U02, U03, U04, U05, U06, U07, U08, U09, U10, U11, U12, U13, U14, U15, U16, U17, U18, U19, U20, U21, U22, U23, U24, U25, U26, U27, U28, U29, U30, U31, U32, U33, U34, U35, U36, U37, U38, A01, A02, A03, A04, A05, A06, A07, A08, A09, A10, A11, A12, A13, A14, A15, A16, A17, A18, A19, A20, A21, A22, A23, A24, A25, A26, A27, A28, A29, A30, A31, A32, A33, A34, A35, A36, A37, A38, A39, A40, A41, A42, A43, A44, A45, A46, A47, A48, A49, A50, A51, A52, A53, A54, A55, A56, A57, A58, A59, A60, A61, A62, A63, A64, A65, A66, A67, A68, A69, A70, A71, A72, A73, A74, A75, A76, A77, A78, A79, A80, A81, A82, A83, A84 |
| C02 | U03, U36, A02, A03, A17, A63 |
| C03 | U03, U36, A02, A03, A17, A63 |
| C04 | U27, A01, A02, A14, A16, A24 |
| C05 | U04, U13, U14, U15, U16, U17, U18, U19, A11, A48, A59 |
| C06 | U01, U02, U03, U04, U05, U06, U07, U08, U09, U10, U11, U12, U13, U14, U16, U17, U18, U19, U20, U21, U22, U23, U24, U25, U26, U27, U28, U29, U30, U32, U33, U34, U36, U37, A01, A02, A04, A05, A06, A08, A09, A10, A12, A13, A14, A16, A18, A19, A20, A21, A22, A23, A24, A25, A26, A27, A28, A29, A30, A31, A32, A33, A34, A35, A36, A37, A38, A39, A40, A41, A42, A43, A44, A45, A46, A47, A48, A49, A50, A51, A52, A53, A54, A55, A56, A57, A58, A59, A60, A61, A62, A64, A65, A66, A67, A68, A69, A70, A71, A72, A74, A75, A76, A77, A78, A79, A80, A81, A82, A83, A84 |
| C07 | U01, U02, U03, U04, U05, U06, U07, U08, U09, U10, U11, U12, U13, U14, U15, U16, U17, U18, U19, U20, U21, U22, U23, U24, U25, U26, U27, U28, U29, U30, U31, U32, U33, U34, U35, U36, U37, U38, A01, A02, A03, A04, A05, A06, A07, A08, A09, A10, A11, A12, A13, A14, A15, A16, A17, A18, A19, A20, A21, A22, A23, A24, A25, A26, A27, A28, A29, A30, A31, A32, A33, A34, A35, A36, A37, A38, A39, A40, A41, A42, A43, A44, A45, A46, A47, A48, A49, A50, A51, A52, A53, A54, A55, A56, A57, A58, A59, A60, A61, A62, A63, A64, A65, A66, A67, A68, A69, A70, A71, A72, A73, A74, A75, A76, A77, A78, A79, A80, A81, A82, A83, A84 |
| C08 | U12, U21, U26, A04, A10, A19, A28, A29, A31, A35, A36, A37, A40, A41, A42, A48, A51, A54, A65, A67, A75, A80 |
| C09 | U03, U12, U14, U36, U37, A28, A29, A67, A70, A75 |
| C10 | U03, U12, U14, U36, U37, A28, A29, A67, A70, A75 |
| C11 | U11, U14, U32, U34, A28, A31, A33, A44, A79, A83 |
| C12 | U04, U21, U27, U30, U31, A09, A25, A53, A54, A55, A60, A61, A62 |
| C13 | U01, U02, U03, U04, U05, U06, U07, U08, U09, U10, U11, U12, U13, U14, U15, U16, U17, U18, U19, U20, U21, U22, U23, U24, U25, U26, U27, U28, U29, U30, U31, U32, U33, U34, U35, U36, U37, U38, A01, A02, A03, A04, A05, A06, A07, A08, A09, A10, A11, A12, A13, A14, A15, A16, A17, A18, A19, A20, A21, A22, A23, A24, A25, A26, A27, A28, A29, A30, A31, A32, A33, A34, A35, A36, A37, A38, A39, A40, A41, A42, A43, A44, A45, A46, A47, A48, A49, A50, A51, A52, A53, A54, A55, A56, A57, A58, A59, A60, A61, A62, A63, A64, A65, A66, A67, A68, A69, A70, A71, A72, A73, A74, A75, A76, A77, A78, A79, A80, A81, A82, A83, A84 |
| C14 | U05, U08, U14, U16, U17, U18, U19, U29, A04, A09, A13, A18, A25, A26, A27, A36, A47, A72, A78, A81 |
| C15 | U05, U08, U14, U16, U17, U18, U19, U29, A04, A09, A13, A18, A25, A26, A27, A36, A47, A72, A78, A81 |
| C16 | A19, A20, A25, A26, A28, A30 |
| C17 | U27, A01, A02, A14, A16, A24 |
| C18 | U01, U11, U12, U26, U38, A06, A08, A12, A19, A22, A23, A28, A29, A32, A33, A37, A40, A41, A43, A45, A47, A48, A49, A50, A51, A52, A54, A55, A56, A58, A59, A61, A65, A66, A67, A68, A70, A71, A75, A76, A77, A79, A80, A81, A82, A83 |
| C19 | U11, U32, A10, A19, A21, A23, A26, A28, A29, A31, A33, A40, A41, A43, A44, A45, A47, A48, A50, A51, A52, A54, A55, A56, A58, A59, A61, A65, A66, A67, A68, A70, A72, A75, A76, A77, A79, A80, A81, A83 |
| C20 | U20, U24, U25, U27, U34, A03, A04, A07, A09, A11, A13, A17, A25, A27, A34, A36, A39, A46, A47, A50, A53, A56, A57, A59, A60, A62, A63, A65, A71, A72, A74, A77, A81, A83, A84 |
| C21 | U01, U02, U03, U04, U05, U06, U07, U08, U09, U10, U11, U12, U13, U14, U15, U16, U17, U18, U19, U20, U21, U22, U23, U24, U25, U26, U27, U28, U29, U30, U31, U32, U33, U34, U35, U36, U37, U38, A01, A02, A03, A04, A05, A06, A07, A08, A09, A10, A11, A12, A13, A14, A15, A16, A17, A18, A19, A20, A21, A22, A23, A24, A25, A26, A27, A28, A29, A30, A31, A32, A33, A34, A35, A36, A37, A38, A39, A40, A41, A42, A43, A44, A45, A46, A47, A48, A49, A50, A51, A52, A53, A54, A55, A56, A57, A58, A59, A60, A61, A62, A63, A64, A65, A66, A67, A68, A69, A70, A71, A72, A73, A74, A75, A76, A77, A78, A79, A80, A81, A82, A83, A84 |
| C22 | U02, U11, U14, U32, U34, U36, U37, A28, A31, A33, A37, A44, A74, A75, A77, A79, A83 |

Точные значения рекомендаций сгруппированы в `UI_ACTION_MAP.json.parameters` (RP-S2-001–RP-S2-025). Статус каждой группы RECOMMENDED_PENDING_OWNER_APPROVAL; существующие требования владельца не превращены в новые вопросы. Данный каталог является производной адресацией этого документа, не новым источником policy.
