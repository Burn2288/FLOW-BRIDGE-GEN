# Предметный контракт провайдеров и декларативных шаблонов

## DOC-OWNER-CLOSURE-04 — действующая дельта, 02.12.2026

Текущий статус: **READY_FOR_DOCUMENTATION_FREEZE_AUDIT**, только `FUNCTIONAL_TEST`; это подготовка к независимому аудиту, не окончательный freeze. [Распоряжение владельца](sources/DOC_OWNER_CLOSURE_04.md) утверждает продуктовые R1-D01–R1-D09 (9/9); рекомендованные технические параметры согласованы главным аудитором только в делегированных пределах. Точная классификация каждой записи, включая AS_IS и составные условия, — [DECISION_PARAMETERS.json](DECISION_PARAMETERS.json); основания — [DECISIONS](DECISIONS.md). Утверждение продуктовой группы не означает закрытия всех её технических условий.

Исторические `PROPOSED`, `RECOMMENDED_PENDING_OWNER_APPROVAL`, «не утверждено», «до решения» и списки открытых рекомендаций в сохранённом тексте DOC-DEEPENING-02 / DOC-FINALIZATION-03 ниже описывают статус **до** этого распоряжения. Они сохранены для истории и не являются текущими воротами повторного утверждения уже согласованных решений. Неизменённые предметные контракты сохраняют силу как критерии будущей реализации; текущие исключения и уточнения указаны в этой дельте и реестре параметров.

Внешние факты не подтверждены: точный Telegram ID Global_admin, приватные roster/тестовые group/topic IDs, реальные FX/тарифы и секреты, фактическое размещение/восстановление ключей, VDS/DNS/HTTPS и native launch. Архитектура двух доменов утверждена, безопасный однокликовый вход не доказан: `LAUNCH_EXPERIMENT=PREPARED_NOT_RUN`. Новые коммерческие/юридические решения, отсутствующие в распоряжении, не согласуются под видом технических параметров. Реализация, merge, VDS и внешние операции отдельно не разрешены: `IMPLEMENTATION_AUTHORIZED=NO`, `MERGE_AUTHORIZED=NO`, `VDS_MODIFICATION_AUTHORIZED=NO`, `LAUNCH_EXPERIMENT_AUTHORIZED=NO`. Исторические 81/81 не изменены; runtime PASS не заявляется.

D09 утверждает Sync JSON, Async JSON и Multipart, защищённое хранение ключей, проверку адресов/запросов и отдельные adapters для особых API. Рекомендованные технические ограничения согласованы в делегированных пределах по реестру; фактические keys, host/provider facts, размещение master key и recovery в целевой среде остаются внешними входами/проверками. Fixture/publish не означает live_verified и не разрешает запрос провайдеру.

## Сохранённый контракт и история DOC-FINALIZATION-03

BATCH=DOC-DEEPENING-02 / S4 — FUNCTIONAL_TEST. Родительские R1-задачи и исторические владельцы определяются только [TASKLIST](TASKLIST.md); новых исторических номеров этот контракт не назначает.

Статус: **PROPOSED_FOR_OWNER_REVIEW**. Только документация; IMPLEMENTATION_AUTHORIZED=NO. Все R1-D01–D09 остаются RECOMMENDED_PENDING_OWNER_APPROVAL; LAUNCH_EXPERIMENT=NOT_RUN. Примеры ниже — синтетические fixtures, не доказательства поддержки реального API. Никаких запросов к провайдерам в этой фазе не выполнялось.

Нормативная связь: [SPEC N6–N7](SPEC.md), [DECISIONS](DECISIONS.md), [BACKEND_CONTRACTS](BACKEND_CONTRACTS.md) BC04/BC05/BC18, [API_CONTRACTS](API_CONTRACTS.md), [DATA_MODEL](DATA_MODEL.md), [FINANCE_CONTRACT](FINANCE_CONTRACT.md). Реализация R1-12/13/14/15/16 расширяет providers.py, provider_manifest.py, provider_lifecycle.py, provider_execution.py, model_capabilities.py, model_policy.py. Текущий manifest schema_version=1 — metadata-only с фиксированными семействами и NEEDS_ADAPTER для неизвестного семейства; предлагаемый DSL не объявляется существующей возможностью. Исторические adapters и их ограничения сохраняются до явного cutover.

## PT-01. Типы и общие гарантии функций

ID существующего пользователя — UUID; Telegram ID — int64 в БД, десятичная строка в HTTP. Provider/model IDs используют существующий registry; локальный model ID и provider model ID различаются. Version ID — UUID ссылки на immutable config row; revision — положительный int, времена — UTC RFC3339, деньги — целое значение и явные unit/currency/scale, без float. OwnedMediaRef — ссылка на проверенное принадлежащее пользователю вложение, не произвольный URL.

Для всех PT-операций mutation envelope: actor из проверенной server session, request_id UUID, expected_revision int, idempotency_key UUID для user/admin команд по API; отдельный internal dispatch key — opaque string(1..128), payload fingerprint. Текущая ADMIN authority проверяется внутри транзакции изменения; worker использует только service identity и закреплённый job. Повтор того же ключа/содержимого возвращает прежний результат, другого содержимого — IDEMPOTENCY_CONFLICT. Audit + версия + domain event фиксируются одной транзакцией; сеть никогда не удерживает эту транзакцию. Ошибки имеют code, retryable, safe_message, correlation_id, без ответного raw body/секретов. HTTP bindings и физические поля определяет S3, этот документ задаёт предметные инварианты.

## PT-02. DSL и разрешённые преобразования

Предлагаемый TemplateV2: schema_version=2; provider_id; adapter_type enum(sync_json,async_json,multipart); adapter_version; base_url HTTPS; secret_ref; auth{scheme,header,prefix}; operations{generate,optional catalog,optional balance}; input_schema; result_schema; parameter_mapping; cost_mapping; limits; published_revision. Допускаются только перечисленные поля; неизвестные ключи отклоняются. operation содержит method GET/POST, относительный path, статические safe headers, request mapping, success HTTP codes, response field mapping. Ни URL, ни header name, ни метод не берутся из prompt.

MappingValue — ровно одно из constant scalar, input field reference, provider-model reference, secret reference в auth либо bounded response field path. Path — массив имён ключей и целых индексов, без recursive descent, regex, filters или выражений. Разрешены только enum-map, decimal scale conversion с заданным округлением, bounded list projection. Нет shell, Python, JS, eval, SQL, arbitrary templates, файловых путей и доступа к env. Недостающий required path — INVALID_RESPONSE; null не превращается в 0. Request schema определяет required/type/min/max/enum/MIME/count и reject unknown properties. Согласованный model capability — более узкое пересечение schema и adapter support, а не произвольные поля JSON из клиента.

Результат NormalizedResult: provider_request_id string|null; state enum(pending,running,succeeded,failed,uncertain); outputs[]{kind,text?|owned_media_ref?,mime?,size_bytes?}; usage{quantity decimal-string,unit}|null; actual_cost{amount decimal-string,currency,unit}|null; safe_error_code|null. succeeded требует хотя бы одного валидного output разрешённого типа; URL сам по себе ещё не owned_media_ref. Content-Type, сигнатура, размер и ownership проверяются до публикации библиотеке. Обнаруженные недопустимые результаты не означают, что провайдер не списал деньги. `uncertain` — локальный нормализованный исход, когда результат/биллинг не доказан, а не утверждение ответа провайдера; HTTP success с невалидным body после возможного выполнения также не превращается автоматически в unbilled failed. Финансовый hold сохраняется до доказательств reconciliation.

## PT-03. Три типа выполнения

| Тип | Вход/последовательность | Выход и состояния | Неизвестный исход |
|---|---|---|---|
| sync_json | POST с JSON, durable dispatch identity до сети, provider idempotency header только если подтверждён контрактом | HTTP success → проверить JSON/schema/media → succeeded; явный отказ → failed | timeout/reset после возможной отправки → uncertain, без второго платного POST |
| async_json | POST create → извлечь provider_request_id → durable запись; GET poll по безопасному escaped ID из ответа | create accepted → pending; poll maps queued/running/done/error в нормализованные состояния | неизвестный create → uncertain, не новый create; известный ID → bounded read-only polls |
| multipart | Статические текстовые поля и OwnedMediaRef, server читает проверенный объект, задаёт MIME и безопасное имя | sync JSON result либо явно объявленный async create/poll; схема одинаково валидирует результат | повтор upload/create не считается безопасным только потому, что файл тот же |

Auth только server-side: bearer/header-api-key либо установленный trusted adapter для иного протокола. В браузер/Telegram не выдаются secret value или provider headers. OAuth/signing/custom protocol без поддержанного адаптера → NEEDS_ADAPTER, не произвольный код в DSL. Provider auth failure отличается от отсутствия прав пользователя.

## PT-04. Каталог, баланс и себестоимость

CatalogObservation{provider_id,config_version,observed_at,state,models[],next_cursor?}; state supported_fresh/stale/unsupported/unavailable. ProviderModel{external_model_id,display_name,operations[],declared_parameters,pricing_observation?}. Discovery не публикует модель, capability или цену автоматически. Совпадающие имена разных провайдеров не объединяются. Пагинация имеет конечный page/request budget, сохраняется частичный/stale результат с признаком неполноты.

BalanceObservation{amount decimal-string|null,currency|null,unit|null,observed_at,state,error_code?}; unsupported/unavailable — amount=null, никогда 0. Нулевой баланс допустим только после валидного ответа. Баланс провайдера не является пользовательским кошельком и не меняет ledger. Предлагаемая freshness — 60 секунд для UI и 5 минут для stale warning: R1-D09, не одобрено; точный provider limit приоритетнее.

CostMapping{source fixed|catalog|usage_formula,quantity_field,unit_price_decimal,currency,unit,scale,rounding,price_version}. Формула только из allowlisted quantity × price; неизвестный currency/unit либо отсутствующее значение блокируют quote. Например fixture: 2 изображения × 0.015 USD/image = 0.030 USD, после чего FINANCE_CONTRACT нормализует валюту/наценку и округление. Это не тариф реального провайдера. Client-supplied price/total отклоняются закрытой входной схемой до любых финансовых side effects и не используются в расчёте. Для тарифа по duration quote требует upper bound/утверждённую политику settlement; нельзя принять безлимитную неизвестную финальную цену. Pricing observation и FX version закрепляются в quote; поздний refresh не переписывает его.

## PT-05. Синтетические конфигурации (не исполняемый код)

| Fixture | Конфигурация и request mapping | Result mapping и цена |
|---|---|---|
| FX-SYNC | provider fixture_sync; base https://sync.example.invalid; sync_json; POST /v2/images; auth bearer secret_ref=provider/fixture-sync/key/v1; JSON model←binding.external_model_id, prompt←input.prompt, count←input.count (1..2) | outputs←response.images[].url; provider_request_id←response.id; succeeded только при валидном images; fixed 0.015 USD/image |
| FX-ASYNC | provider fixture_async; base https://async.example.invalid; async_json; POST /jobs, JSON prompt←input.prompt,duration←input.duration (1..10); create ID←response.job_id; GET /jobs/{escaped provider_request_id}; auth header X-Api-Key secret_ref=provider/fixture-async/key/v1 | status map waiting→pending,processing→running,done→succeeded,error→failed; outputs←response.result.files[].url; 0.02 USD/second, quote по известной duration |
| FX-MULTI | provider fixture_multi; base https://multipart.example.invalid; multipart; POST /speech; parts text←input.text (1..2000), voice←enum-map(input.voice), reference←owned attachment (audio/wav,≤5 MiB,1); bearer secret_ref=provider/fixture-multi/key/v1 | JSON audio_url→validated owned audio; request_id←response.id; fixed 0.01 USD/request; отсутствие audio_url при HTTP200 → INVALID_RESPONSE |

Catalog fixture: GET /models, response.items[].id/name, максимум 100/page, next_cursor непрозрачный. Balance fixture: GET /balance, response.available decimal-string и response.currency enum USD. Нет catalog/balance operation — unsupported. Эти три записи не публикуются и не выполняются; даже .invalid URL проходит только schema/fixture preview, live check не подразумевается.

## PT-06. Маршрут, версии, disable

RouteSnapshot{route_id,route_version,model_id,provider_id,provider_config_version,capability_version,price_version,selection_reason}. Предлагается детерминированный priority, затем stable binding ID; пользователь видит выбранную модель и цену до confirm. Это рекомендация R1-D09, не утверждённая политика скрытого fallback. Одинаковый input при неизменных published versions даёт тот же route. Ручной provider choice разрешён только если показан и capability совместим.

Persisted V.state: draft→validated→published→superseded/disabled→archived. Previewed/fixture-tested — evidence milestones для immutable fingerprint, не дополнительные значения V.state. Publish не значит live_verified. Publish проверяет revision, author authority, fixture evidence и ссылки на secret_ref; rollback создаёт новую версию с прежним содержимым. Provider_config_versions/provider_status_observations/generation_route_versions — канонические предложения S3; approved_models/model_capability_versions расширяются, новый каталог не создаётся. Старые jobs/results всегда читают исторический snapshot. Disable запрещает новые quote/job до reserve; принятые async jobs продолжают read-only poll с закреплённым secret version и разрешённым egress. При компрометации ключа — отдельный stop/reconciliation, а не автоматический повтор на другом provider. Fallback после возможной отправки запрещён, кроме доказанной безопасной идемпотентности исходного запроса и утверждённой политики.

## PT-07. Безопасность сети и секретов

R1-D09: рекомендуются server encrypted secret store с master key вне БД и Git, versioned reference и аудит ротации; UI возвращает маску, reference, last_updated, никогда plaintext. Старый key version сохраняется лишь пока нужен принятым jobs, затем отзывается по отдельной процедуре. Не сохранять Authorization, signed URLs или raw prompts в audit.

Каждый initial request, poll, catalog, balance и скачивание результата проходит единый egress guard: HTTPS; allowlist host+port(443 по умолчанию); отсутствие userinfo/fragment; canonical hostname и запрет IP literals, localhost, private/link-local/loopback/multicast/unspecified/metadata IPv4/IPv6. Проверить все A/AAAA, CNAME и фактический peer; зафиксировать разрешённый адрес для соединения против DNS rebinding. Повторная резолюция перепроверяется. Рекомендуется redirects=0; если необходимы — максимум 2, полная повторная проверка каждого hop, без переноса auth на другой origin. Полученный media URL не наследует доверие create endpoint. Разрешённые provider CIDR/hosts требуют документированного review, а не обхода SSRF.

Предлагаемые бюджеты R1-D09: connect 5с/read 30с/total sync 60с; JSON≤2MiB, outputs≤10; media≤50MiB на объект и≤100MiB/job; poll interval≥2с,≤60 polls/10мин, затем pending reconciliation; catalog≤10 страниц×100, balance один запрос; максимум 3 read-only retries с backoff 1/3/10с+jitter и Retry-After в пределах общего deadline. Декомпрессированный body также ограничен. Платный create по умолчанию 1 attempt. Обоснование — конечная память/время и отсутствие повторной платы; конкретный provider может требовать меньший лимит. Истечение poll budget не означает failed с автоматическим release: исход остаётся неизвестным до financial reconciliation.

## PT-08. Реестр предметных функций

Все строки наследуют PT-01. Номера — функциональные IDs, не дополнительные HTTP routes.

| ID / назначение | Typed input → output | Предусловие, state и транзакция | Ошибки / event / критерий |
|---|---|---|---|
| PT-F01 saveDraft | provider_id:string,TemplateV2,revision → config_version:UUID,state=draft,masked_config | ADMIN; CAS draft; audit атомарно; без сети | INVALID_TEMPLATE,REVISION_CONFLICT; provider.draft_saved; неизвестный key и secret plaintext отвергнуты |
| PT-F02 validatePreview | config_version:UUID,fixture_set:string → validation{errors[],mapped_request_redacted,result_schema,budget} | ADMIN read; immutable fixture-only; сеть/деньги отсутствуют; одинаковая версия → одинаковый preview | NEEDS_ADAPTER,UNSAFE_ENDPOINT; provider.validation_completed; три fixture positive/negative, mapping path bounds |
| PT-F03 publishRollbackDisable | provider_id,action enum,expected_revision,target_version? → active_version,state | ADMIN текущий; version+audit+event одной tx; rollback создаёт новую revision | STALE_PREVIEW,SECRET_REF_MISSING; provider.published/disabled; конкурентный publish/revoke не оставляет частичную версию |
| PT-F04 observeCatalog | provider_id,config_version,cursor? → CatalogObservation | service/admin; опубликованный read-only endpoint; короткая tx observation после сети; key(config,observation_request) | UNSUPPORTED,AUTH_ERROR,UNAVAILABLE; provider.catalog_observed; ошибочный refresh не стирает last known |
| PT-F05 observeBalance | provider_id,config_version → BalanceObservation | как F04; без wallet mutation; bounded cache | INVALID_RESPONSE,UNSUPPORTED; provider.balance_observed; null и zero различаются |
| PT-F06 resolveAndCost | model_id,input object,capability_version → RouteSnapshot,normalized_input,base_cost | user consent/admission; read snapshot; disabled check до reserve; quote фиксируется общей finance tx | UNSUPPORTED_PARAMETER,COST_UNKNOWN,NO_ROUTE; route.selected; изменение route не меняет старый quote |
| PT-F07 dispatch | job_id:existing ID,dispatch_key:string → provider_request_id?,normalized_state | service; committed reserve/dispatch identity; mark dispatching tx → сеть → outcome tx; create не дублируется | REJECTED,AUTH_ERROR,UNKNOWN,INVALID_RESPONSE; provider.dispatch_recorded; crash после send → uncertain |
| PT-F08 pollAndMaterialize | job_id,provider_request_id,attempt:int → NormalizedResult | service; historical versions; poll вне tx, terminal transition CAS и event в tx; owned media staged до ссылки | EGRESS_DENIED,POLL_BUDGET_EXHAUSTED; provider.result_observed; дубль poll не удваивает capture/library item |
| PT-F09 writeRotateCredential | provider_key:string, secret_value:write-only string, expected_revision, idempotency UUID → versioned secret_ref, mask, key_id, lifecycle | ADMIN + BC05/API126; server encrypts staging, затем short DB tx привязывает reference только к draft; explicit publish отдельно. Master key вне БД/Git, raw value не попадает в receipts/audit/previews/events/logs | SECRET_INVALID,SECRET_UNAVAILABLE,REVISION_CONFLICT; provider.credential_staged; повтор payload различается keyed HMAC, не слабым хешем, GET plaintext отсутствует |


Credential write API126 не является полем ProviderDraft.config: сохранение конфигурации с plaintext key по-прежнему запрещено. Staged encrypted secret, DB metadata и cleanup неатомарной внешней границы описаны BC05/DM10; orphan cleanup удаляет только неподвязанные staging versions, не referenced/pinned credentials принятых jobs. Публикация/ротация и master-key recovery остаются R1-D09 рекомендациями до owner approval.

## PT-09. Проверка и открытые параметры

Документационные критерии: каждая операция имеет вход/выход/authority/state/tx/idempotency/error/event; fixtures покрывают missing field, unexpected type, oversized/decompression, redirect/DNS rebinding, unknown create, disabled route, stale secret, zero vs unsupported balance. Будущая проверка выполняется offline fixtures сначала; live calls требуют отдельного разрешения и не являются частью этой работы. Launch по-прежнему NOT_RUN.

Открыто в R1-D09: storage/master-key recovery, точные allowlist/redirect exceptions, budgets и retention секретных версий, adapter schema version/cutover, route priority и разрешённый provider choice; в R1-D04 — cost units/FX/rounding/variable settlement. Конкретные рекомендации выше не утверждены и не активируют эти возможности.

## DOC-FINALIZATION-03 — адресная проверка S4

[DOMAIN_LIFECYCLES.json](DOMAIN_LIFECYCLES.json) фиксирует адресные BC/API/DM/AC связи всех46 функций, состояния, guards, инициатора, побочный эффект и recovery. Пустой API список означает внутреннюю команду с объяснением, а не новый HTTP route. Реестр parameters собирает конкретные числовые и операционные рекомендации этих четырёх контрактов под существующие R1-D04–D09; все имеют статус RECOMMENDED_PENDING_OWNER_APPROVAL. Синтетические fixtures и действующие legacy guards не становятся рекомендуемыми коммерческими настройками.
