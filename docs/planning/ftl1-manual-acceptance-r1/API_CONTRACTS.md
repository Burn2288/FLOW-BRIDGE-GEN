# R1 — HTTP API: точный проект

BATCH DOC-DEEPENING-02 / S3 — FUNCTIONAL_TEST. Область R1-01–R1-26; исторические TASK_ID/MASTER не переопределяются.

**PROPOSED / DOCUMENTATION_ONLY, IMPLEMENTATION_AUTHORIZED=NO.** HEAD уточнения `151a02bfc7b13a456e3f4ee0487de4702ae488f8`. Девять R1-D решений не утверждены, launch experiment **NOT_RUN**. Реальная поверхность находится в `miniapp/backend/web.py`, `image_commands.py`, `topups.py`, `stars.py` и единственном `miniapp/openapi.json`. Таблицы ниже — будущая спецификация для обновления этого OpenAPI после разрешения реализации, не второй исполняемый OpenAPI.

[BACKEND_CONTRACTS](BACKEND_CONTRACTS.md) задаёт права, транзакции, idempotency, events и критерии по BC; [DATA_MODEL](DATA_MODEL.md) — хранение; предметные схемы дополняются [FINANCE](FINANCE_CONTRACT.md), [PROVIDER](PROVIDER_TEMPLATE_CONTRACT.md), [COMMUNICATION](COMMUNICATION_CONTRACT.md), [OPERATIONS](OPERATIONS_SETTINGS_CONTRACT.md). Для каждой строки API применяется соответствующий BC целиком, включая ошибки/порядок/acceptance; строки уточняют именно HTTP DTO.

## Формат, права, совместимость

Content-Type application/json, UTF-8. Время RFC3339 UTC; периоды half-open `[from,to)`. UUID — canonical string. **Int64** — десятичная строка без экспоненты/дроби; Telegram ID положительный int64, group_id отрицательный; **Revision** — неотрицательная Int64. В PostgreSQL это bigint, не text. Поля counts, amount_minor, available/reserved, retail_units, ledger deltas в HTTP тоже Int64. int32 разрешён для limit, option index, thread_id, bps. Decimal — строка десятичного рационального значения без NaN/Infinity; конкретная валюта и source_unit обязательны. user_id всегда UUID. binding_id — opaque stable string существующего provider/model/operation. work_id — **opaque string**, включая legacy `image-job:<update_id>`; path percent-encoded один раз, не приводится к UUID. job_ref — `{namespace:legacy_job|task_quote|image_update|video_job|speech_work|music_job,id:string}`. Object ID сам по себе не даёт ownership.

U/G/A/S соответствуют BC. Bearer с hashed server session для HTTP; admin origin и admin scope разрешены отдельно. Service callbacks используют provider-specific proof, не user/admin bearer. CORS только согласованные origins, admin bearer не принимается на user scope для повышения; origin не замена подписи/роли. Ни query user_id, ни request target ID не определяют actor. Чужой owned resource →404.

Каждая mutation с правами U/G/A требует `Idempotency-Key: UUID`, `X-Request-ID: UUID`; response возвращает X-Request-ID. Settings mutation несёт expected_revision; domain preview возвращает preview_id UUID, fingerprint sha256, expires_at UTC. Confirm/publish предъявляет preview_id и fingerprint, revision; exact replay возвращает тот же результат с replay=true и прежним status, без второй проводки/отправки. RevokeSession идемпотентен с204. Different canonical payload с тем же actor+operation+key →409. Preview — POST read-only вычисление, не публикация; request ID обязателен, idempotency key позволяет вернуть тот же preview до expiry. Server-generated revision strings, не инкремент клиента.

List: cursor nullable opaque string, limit int32 default20 max100 с domain override max50 для campaign/support/notification histories; works default/max5. Ответ `Page<T>={items:T[],next_cursor:string|null,as_of:Timestamp}`. Нет page<=5: пять — размер страницы, не число страниц. Cursor связан с filters и sort, malformed/несовместимый cursor→422. Большие истории bounded; limit вне range→422, не неограниченный scan.

Стандартный успех мутации `Mutation<T>={data:T,request_id:UUID,replay:boolean,audit_id:Int64|null,event_ids:UUID[]}`. Read ответ `{data:T,request_id:UUID}`. Все поля схем закрыты: неизвестные property→422, кроме versioned `inputs` и декларативных config с собственной schema. Неуказанные optional поля отсутствуют; явно допускаемый null указан ниже. Пароли/keys/raw initData/secret values никогда не возвращаются.

Ошибки `{error:{code:string,message:string,retryable:boolean,field_errors:[{path:string,code:string}],remaining_seconds:int32|null,current_revision:Revision|null},request_id:UUID}`. 400 malformed JSON/encoding;401 AUTH_REQUIRED/SESSION_EXPIRED/INVALID_LAUNCH_PROOF;403 ADMIN_REQUIRED/ADMISSION_DENIED/CONSENT_REQUIRED/SCOPE_DENIED/PROTECTED_OWNER/REPORT_BANNED/EGRESS_DENIED;404 NOT_FOUND/TARGET_NOT_FOUND;409 STALE_REVISION/IDEMPOTENCY_CONFLICT/INVALID_STATE/PREVIEW_STALE/QUOTE_EXPIRED/CANNOT_CANCEL/TARGET_AMBIGUOUS;410 MEDIA_EXPIRED;413 UPLOAD_TOO_LARGE;415 UNSUPPORTED_MEDIA_TYPE;422 INVALID_INPUT/INVALID_SCHEMA/UNSUPPORTED_INPUT/UNIT_MISMATCH/UNKNOWN_TIMEZONE;429 RATE_LIMITED/REPORT_COOLDOWN (+Retry-After seconds);503 AUTHORITY_UNAVAILABLE/PROVIDER_UNAVAILABLE/SECRET_UNAVAILABLE/TOPUPS_DISABLED. UNKNOWN_COST→409 (известный запрет quote), неизвестный external outcome→202 existing uncertain object или409 запрет повторного dispatch, не автоматический500/retry. Provider callback signature invalid→401; authenticated mismatch→409 review. 500 только непредвиденная внутренняя ошибка с request_id.

Текущие legacy routes/clients не получают молчаливой замены400 на422. В будущей реализации новый DTO opt-in `X-Contract-Version: r1` на расширяемых routes; отсутствие заголовка сохраняет старую схему/коды до явного обновления обоих клиентов. Новые routes сразу R1. Legacy `/catalogue`, `/wallet`, `/profile`, settings, support, works binary, image commands, narrow flux-tariff/model-visibility сохраняются и получают те же server guards. Их listing в GAP не дублируется. Новый envelope у существующего binary download не навязывается: metadata вынесена в отдельный `/metadata`. Удаление старых routes вне данного плана.

## Переиспользуемые DTO

| Схема | Поля и validation |
|---|---|
| Actor | user_id:UUID; telegram_id:Int64; admin:boolean; protected_owner:boolean; admitted:boolean; consent_current:boolean; scope:user/admin |
| Session | token:string (только establish); actor:Actor; expires_at:Timestamp; scope:user/admin |
| ReasonRevision | expected_revision:Revision; reason:string1..200 |
| Member | user_id:UUID\|null; telegram_id:Int64; state:pending/active/revoked; active:boolean; protected_owner:boolean; revision:Revision; updated_at:Timestamp |
| Membership | telegram_id:Int64; user_id:UUID\|null; active:boolean; revision:Revision; updated_at:Timestamp |
| Policy | mode:private/public; revision:Revision; updated_at:Timestamp |
| DraftChange | expected_revision:Revision; payload:typed domain object; reason:string1..200 |
| Preview | preview_id:UUID; fingerprint:sha256hex; expires_at:Timestamp; revision:Revision; diff:typed old/new; warnings:string[]; valid:boolean |
| Publish | expected_revision:Revision; preview_id:UUID; fingerprint:sha256hex; reason:string1..200 (кроме manual confirm, где reason отсутствует и берётся immutable из preview) |
| Rollback | expected_revision:Revision; source_version:UUID; preview_id:UUID; fingerprint:sha256hex; reason:string1..200 |
| Version | id:UUID; revision:Revision; state:draft/validated/published/disabled/archived/superseded; updated_at:Timestamp; hash:sha256hex |
| Model | binding_id:string; provider:string; model_id:string; operation:string; category:image/video/audio/music; title:string; enabled:boolean; capability_version:UUID; input_schema:object |
| CapabilityDraft | expected_revision:Revision; schema:{schema_version:int32,fields:FieldSpec[],limits:object}; reason:string |
| FieldSpec | name:string allowlisted; type:string/integer/decimal/boolean/enum/file; required:boolean; default:typed\|null; min/max:Decimal\|null; options:string[]; file:{mime:string[],max_bytes:Int64,max_count:int32}\|null; unknown fields forbidden |
| ProviderDraft | expected_revision:Revision; provider_key:string1..64 stable; title:string1..100; template:sync_json/async_json/multipart; config:versioned declarative schema по PROVIDER_TEMPLATE_CONTRACT; secret_ref:string\|null; reason:string |
| Provider | provider_key:string; title:string; version:Version; masked_secret:string\|null; status:active/disabled/draft/error; last_check:Timestamp\|null; executable:boolean |
| Observation | state:known/stale/unsupported/unavailable; amount:Decimal\|null; currency:string\|null; unit:string\|null; observed_at:Timestamp\|null; error_code:string\|null |
| RouteDraft | expected_revision:Revision; category:image/video/audio/music; enabled:boolean; strategy:priority/user_choice; binding_ids:string[] unique nonempty when enabled; reason:string |
| TariffDraft | expected_revision:Revision; binding_id:string; base_cost:Decimal; source_currency:string; source_unit:string; conversion_revision:Revision; markup_bps:int32; basis:request/second/character/utf16; reason:string; bounds only approved D04 |
| QuoteCreate | binding_id:string; category:image/video/audio/music; inputs:object validated exact capability; upload_ids:UUID[]; mode:live for generic task quote; demo legacy only otherwise409 MODE_UNSUPPORTED; no client price/user_id |
| Quote | id:UUID; state:pending/accepted/superseded/cancelled; expires_at:Timestamp; retail_units:Int64; unit:string; source_cost:Decimal; source_currency:string; source_unit:string; tariff_revision:Revision; capability_version:UUID; route_version:UUID; provider_version:UUID; input_hash:sha256hex |
| Job | job_ref:JobRef; quote_id:UUID; status:queued/dispatching/uncertain/succeeded/failed/cancelled; settlement:capture/release\|null; error_code:string\|null; created_at:Timestamp; completed_at:Timestamp\|null |
| Work | id:string opaque; kind:image/video/audio/music; prompt:string; excerpt:string; created_at:Timestamp; model:Model identity; status:string; inputs:object; price:{amount:Int64\|null,unit:string\|null,funding:paid/grant/free/mixed/unknown,source:quote/ledger/legacy_unknown}; media:{state:available/expired/missing,download_path:string\|null} |
| StatisticsQuery | from/to:Timestamp; timezone:IANA string; channel:all/bot/app; bucket:hour/day; period:24h/7d/30d/all optional matching bounded aggregate query |
| Statistics | as_of:Timestamp; timezone:string; coverage_start:Timestamp\|null; definitions:object; values:{metric:string,value:Int64\|null,unit:string,previous:Int64\|null,delta_percent:Decimal\|null}[]; series:{at:Timestamp,values:object}[] |
| SegmentDraft | name:string1..100; expected_revision:Revision; predicate:{combine:ALL/ANY,clauses:Predicate[]}; leaf types registered_between,active_between,paid_topup,poll_answer; typed interval UTC or poll_id:string/option_ids:int32[]; no arbitrary SQL |
| AudiencePreview | preview_id:UUID; fingerprint:string; expires_at:Timestamp; revision:Revision; unique_count:Int64; exclusions:{reason:string,count:Int64}[]; as_of:Timestamp |
| CampaignDraft | expected_revision:Revision; kind:poll/broadcast; title:string1..100; segment_id:UUID; segment_revision:Revision; content:PollContent/BroadcastContent; reason:string |
| PollContent | question:string1..200; options:{id:UUID,text:string1..100}[] count2..10 recommendation bounded by actual supported Bot API; multiple_answers:boolean; anonymous:boolean; close_at:Timestamp\|null; personalized filters require anonymous=false |
| BroadcastContent | text:string; parse_entities:typed Telegram entity[]; media:{upload_id:UUID,type:photo/video}[]; buttons:{id:UUID,label:string,url:string HTTPS,style:default/primary/success/danger}[][]; actual text/caption/media bounds from COMMUNICATION; album+companion explicit |
| Campaign | id:UUID; kind:poll/broadcast; state:draft/validated/test-sent/confirmed/queued/sending/completed/partial/stopped; revision:Revision; content_hash:string; segment_revision:Revision; created_at:Timestamp; counters:object |
| CampaignResults | delivered:Int64; unavailable:Int64; errors:Int64; unknown:Int64; pending:Int64; poll:{voters:Int64,option_counts:{option_id:UUID,count:Int64,share:Decimal\|null}[],participation:Decimal\|null}\|null; clicks:{total:Int64,unique:Int64,ctr:Decimal\|null,definition:string}\|null |
| Gateway | id:string; enabled:boolean; deployment_available:boolean; currency:string; minimum_minor:Int64; maximum_minor:Int64; custom_enabled:boolean; revision:Revision |
| Preset | id:UUID; gateway_id:string; amount_minor:Int64>0; currency:string; enabled:boolean; position:int32; revision:Revision |
| TopupCreate | gateway_id:string; preset_id:UUID\|null; amount_minor:Int64\|null; currency:string; expected_revision:Revision; exactly preset or custom amount; mode:demo/live |
| Topup | payment_id:UUID; state:new/creating/unknown/pending/paid/cancelled/expired/error/review/refunded; amount_minor:Int64; currency:string; credit_units:Int64; unit:string; checkout_url:string HTTPS\|null; expires_at:Timestamp |
| CreditPreview | target_user_id:UUID; amount:Int64; unit:string; mode:demo/live; reason:string5..500; expected_revision:Revision; returns Preview plus before/after:{available:Int64,reserved:Int64} |
| Receipt | operation_id:UUID; state:string; ledger_ids:UUID[]; event_ids:UUID[]; replay:boolean; balances:{mode:demo/live,available:Int64,reserved:Int64,unit:string}; source_payment_id:UUID\|null |
| ReferralPolicyDraft | expected_revision:Revision; trigger:TOPUP_V2; rate_bps:int32 0..10000 recommendation; basis:confirmed_purchased_units; cutoff_boundary:Revision; exclude_sources:string[] fixed mandatory exclusions; reason:string |
| ReferralInfo | code:string; invite_url:string; attribution immutable\|null; policy:{version:string,trigger:string,rate_bps:int32,basis:string}; totals:{reward_units:Int64,debt_units:Int64,unit:string}; conditions:string |
| LegalDraft | markdown:string1..200000 recommendation; expected_revision:Revision; reason:string; kind only terms/privacy from path |
| LegalDocument | id:UUID; kind:terms/privacy; revision:Revision; hash:sha256hex; markdown:string; sanitized_html:string; state:draft/published/superseded; effective_at:Timestamp\|null |
| ConsentAccept | documents:{kind:terms/privacy,version_id:UUID,hash:sha256hex}[] exactly current required kinds |
| SupportCreate | body:string1..2000 and UTF8<=8000 bytes; attachment_ids:UUID[]; request_id:UUID |
| SupportMessage | id:UUID; ticket_id:UUID; author:owner/operator; body:string; attachments:{id:UUID,mime:string,size:Int64,download_path:string}[]; created_at:Timestamp |
| Ticket | id:UUID; owner_id:UUID; status:open; created_at:Timestamp; messages:SupportMessage[] bounded through cursor |
| ReportPolicy | cooldown_minutes:int32 0..1440 recommendation pending D08; revision:Revision; updated_at:Timestamp |
| NotificationRoute | event_family:string finite allowlist; kind:image/video/audio/music\|null; enabled:boolean; group_id:Int64 negative; thread_id:int32 positive\|null; revision:Revision; updated_at:Timestamp |
| Upload | id:UUID; owner_id:UUID; mime:string; size:Int64; sha256:string; state:staged/attached/expired; expires_at:Timestamp |

## Реестр HTTP операций

Ниже ровно одна пара method/path на API-ID. `{id}` у admin сущности UUID, если не оговорено binding/provider/gateway key. Для GET request — query; для mutation — JSON body. `∅` — body отсутствует. `Page` применяет общие cursor/limit. Все A/G/U ошибки и ошибки соответствующего BC действуют для каждой строки; столбец «Особое» фиксирует дополнительные ограничения, а не исчерпывает общие гарантии.

| ID | Method и exact route | Доступ / BC | Request | Успех / response | Особое |
|---|---|---|---|---|---|
| API01 | `POST /api/v1/session` | public / BC01 | {launch_proof:string,requested_scope:user/admin,origin:string} | 201 Session | 401 proof;403 origin/scope;409 replay; launch NOT_RUN |
| API02 | `GET /api/v1/session` | U / BC01 | ∅ | 200 Actor | Fresh DB authority; no session extension activity |
| API03 | `DELETE /api/v1/session` | U / BC01 | ∅ | 204 ∅ | Revoke hash; repeat204 |
| API04 | `GET /api/v1/admin/admins` | A / BC02 | cursor,limit,search?:Int64 | 200 Page<Member> | DB roster, not env |
| API05 | `POST /api/v1/admin/admins` | A / BC02 | {telegram_id:Int64}+ReasonRevision | 201 Member | Unknown numeric ID→pending assignment, no user/wallet; equal ADMIN; username unknown reject |
| API06 | `POST /api/v1/admin/admins/{id}/revoke` | A / BC02 | ReasonRevision | 200 Member | 403 PROTECTED_OWNER; id=user UUID |
| API07 | `GET /api/v1/admin/testers` | A / BC03 | cursor,limit,search?:Int64 | 200 Page<Membership> | Exact numeric ID lookup |
| API08 | `POST /api/v1/admin/testers` | A / BC03 | {telegram_id:Int64}+ReasonRevision | 201 Membership | May pre-enroll without creating user |
| API09 | `POST /api/v1/admin/testers/{telegram_id}/revoke` | A / BC03 | ReasonRevision | 200 Membership | Path int64 string, preserves assets |
| API10 | `GET /api/v1/admin/admission-policy` | A / BC03 | ∅ | 200 Policy | 503 uninitialized |
| API11 | `PUT /api/v1/admin/admission-policy` | A / BC03 | {mode:private/public}+ReasonRevision | 200 Policy | CAS shared membership revision |
| API12 | `GET /api/v1/catalogue` | G / BC04 | category?:image/video/audio/music | 200 {categories:object[],models:Model[]} | Existing route extended, no duplicate catalog |
| API13 | `GET /api/v1/models/{id}/capabilities` | G / BC04 | ∅ | 200 Model | id=opaque binding_id; disabled403 |
| API14 | `GET /api/v1/admin/models` | A / BC04 | cursor,limit,category? | 200 Page<Model> | Includes hidden/disabled |
| API15 | `PUT /api/v1/admin/models/{id}/capabilities/draft` | A / BC04 | CapabilityDraft | 200 Version | Exact mapping to existing tuple |
| API16 | `POST /api/v1/admin/models/{id}/capabilities/preview` | A / BC04 | {draft_version:UUID,expected_revision:Revision} | 200 Preview | 422 unsupported mapping |
| API17 | `POST /api/v1/admin/models/{id}/capabilities/publish` | A / BC04 | Publish | 200 Version | New immutable schema version |
| API18 | `GET /api/v1/admin/providers` | A / BC05 | cursor,limit | 200 Page<Provider> | Masked secrets only |
| API19 | `POST /api/v1/admin/providers` | A / BC05 | ProviderDraft | 201 Provider | Unique provider_key; draft not executable |
| API20 | `PUT /api/v1/admin/providers/{id}/draft` | A / BC05 | ProviderDraft | 200 Version | id=stable provider_key; version CAS |
| API21 | `POST /api/v1/admin/providers/{id}/validate` | A / BC05 | {draft_version:UUID,expected_revision:Revision} | 200 {valid:boolean,findings:object[]} | Offline validation; no paid call |
| API22 | `POST /api/v1/admin/providers/{id}/preview` | A / BC05 | {draft_version:UUID,expected_revision:Revision} | 200 Preview | No provider generation |
| API23 | `POST /api/v1/admin/providers/{id}/test` | A / BC05 | {draft_version:UUID,fixture_id:string,expected_revision:Revision} | 200 {status:passed/failed,findings:object[]} | Offline fixture only; no arbitrary live-test switch |
| API24 | `POST /api/v1/admin/providers/{id}/publish` | A / BC05 | Publish | 200 Provider | Requires valid tested fingerprint |
| API25 | `POST /api/v1/admin/providers/{id}/disable` | A / BC05 | ReasonRevision | 200 Provider | Accepted jobs remain pinned |
| API26 | `POST /api/v1/admin/providers/{id}/archive` | A / BC05 | ReasonRevision | 200 Provider | No delete referenced history |
| API27 | `POST /api/v1/admin/providers/{id}/rollback` | A / BC05 | Rollback | 200 Provider | Copies version, does not mutate prior jobs |
| API28 | `GET /api/v1/admin/providers/{id}/status` | A / BC05 | ∅ | 200 {provider:Provider,last_observation:Observation} | Cached observed status, not paid probe |
| API29 | `GET /api/v1/admin/providers/{id}/balance` | A / BC05 | ∅ | 200 Observation | Unsupported/stale/unavailable explicit, null≠0 |
| API30 | `POST /api/v1/admin/providers/{id}/balance/refresh` | A / BC05 | {expected_revision:Revision} | 202 {observation_id:UUID,state:pending} | Read-only bounded probe via worker |
| API31 | `POST /api/v1/admin/providers/{id}/catalogue/refresh` | A / BC05 | {expected_revision:Revision} | 202 {observation_id:UUID,state:pending} | Discovery does not autoapprove models |
| API32 | `GET /api/v1/admin/routes` | A / BC05 | category?,cursor,limit | 200 Page<Version> | Published route payload included |
| API33 | `POST /api/v1/admin/routes` | A / BC05 | RouteDraft | 201 Version | One stable route key per category |
| API34 | `PUT /api/v1/admin/routes/{id}/draft` | A / BC05 | RouteDraft | 200 Version | id=category route key |
| API35 | `POST /api/v1/admin/routes/{id}/preview` | A / BC05 | {draft_version:UUID,expected_revision:Revision} | 200 Preview | All bindings existing executable |
| API36 | `POST /api/v1/admin/routes/{id}/publish` | A / BC05 | Publish | 200 Version | Studio switch before reserve |
| API37 | `POST /api/v1/admin/routes/{id}/rollback` | A / BC05 | Rollback | 200 Version | No unknown dispatch failover |
| API38 | `GET /api/v1/admin/routes/{id}` | A / BC05 | ∅ | 200 {version:Version,payload:RouteDraft} | Current plus historical version query optional |
| API39 | `GET /api/v1/admin/providers/{id}/versions` | A / BC05 | cursor,limit | 200 Page<Version> | Masked immutable configuration history |
| API40 | `GET /api/v1/admin/models/{id}/capabilities/versions` | A / BC04 | cursor,limit | 200 Page<Version> | Existing capability versions |
| API41 | `GET /api/v1/admin/routes/{id}/versions` | A / BC05 | cursor,limit | 200 Page<Version> | Route rollback sources |
| API42 | `POST /api/v1/admin/models/{id}/capabilities/rollback` | A / BC04 | Rollback | 200 Version | New version copied from source |
| API43 | `GET /api/v1/admin/models/{id}` | A / BC04 | ∅ | 200 Model | Exact binding, not model-name lookup |
| API44 | `POST /api/v1/admin/models/{id}/visibility/preview` | A / BC04 | {visible:boolean}+ReasonRevision | 200 Preview | Preserve existing model-visibility authority |
| API45 | `POST /api/v1/admin/models/{id}/visibility/confirm` | A / BC04 | Publish | 200 Model | Reuse current guarded visibility service |
| API46 | `GET /api/v1/admin/models/{id}/capabilities` | A / BC04 | ∅ | 200 Model | Admin sees draft metadata without enabling it |
| API47 | `POST /api/v1/quotes` | G / BC06 | QuoteCreate | 201 Quote | No reserve; unknown cost409; owned uploads |
| API48 | `GET /api/v1/quotes/{id}` | U / BC06 | ∅ | 200 Quote | Owned quote only404 |
| API49 | `POST /api/v1/quotes/{id}/cancel` | G / BC06 | {reason?:string1..200} | 200 Quote | Only pending; no accepted job release |
| API50 | `GET /api/v1/admin/tariffs/{id}` | A / BC06 | ∅ | 200 {version:Version,payload:TariffDraft} | id=binding_id |
| API51 | `POST /api/v1/admin/tariffs/{id}/preview` | A / BC06 | TariffDraft | 200 Preview | Shows integer sample retail and unit |
| API52 | `POST /api/v1/jobs` | G / BC07 | {quote_id:UUID} | 202 Job | One reserve/dispatch; replay same Job |
| API53 | `GET /api/v1/jobs/{id}` | U / BC07 | namespace:JobRef.namespace | 200 Job | id opaque; explicit namespace required for ambiguous legacy refs |
| API54 | `GET /api/v1/jobs` | U / BC07 | cursor,limit,status?:Job.status | 200 Page<Job> | No global user list |
| API55 | `POST /api/v1/jobs/{id}/cancel` | G / BC07 | {namespace:JobRef.namespace} | 200 Job | 409 dispatching/uncertain; only safe queued release |
| API56 | `GET /api/v1/works/{kind}/{id}/timeline` | U / BC07 | cursor,limit | 200 Page<{state:string,occurred_at:Timestamp,error_code:string\|null}> | Existing timeline, owned no secrets |
| API57 | `GET /api/v1/works` | U / BC08 | kind:image/video/audio/music,cursor,limit1..5 | 200 Page<Work> | Existing listing; legacy ID namespaces preserved |
| API58 | `GET /api/v1/works/{kind}/{id}` | U / BC08 | ∅ | 200 binary; Content-Type actual owned MIME | Existing binary route;410 expired;404 foreign |
| API59 | `POST /api/v1/admin/tariffs/{id}/publish` | A / BC06 | Publish | 200 Version | No quote repricing |
| API60 | `POST /api/v1/admin/tariffs/{id}/rollback` | A / BC06 | Rollback | 200 Version | New prospective tariff revision |
| API61 | `GET /api/v1/admin/tariffs/{id}/versions` | A / BC06 | cursor,limit | 200 Page<Version> | Historical pricing snapshots |
| API62 | `GET /api/v1/works/{kind}/{id}/metadata` | U / BC08 | ∅ | 200 Work | New route preserves existing binary contract |
| API63 | `POST /api/v1/works/{kind}/{id}/repeat` | G / BC08 | ∅ | 200 {draft:QuoteCreate,warnings:string[]} | No generation/no reserve; incompatible input warning |
| API64 | `GET /api/v1/admin/statistics` | A / BC09 | StatisticsQuery | 200 Statistics | Bounded aggregate; no demo numbers |
| API65 | `GET /api/v1/admin/segments` | A / BC10 | cursor,limit | 200 Page<{id:UUID,payload:SegmentDraft}> | Saved reusable predicates |
| API66 | `POST /api/v1/admin/segments` | A / BC10 | SegmentDraft | 201 {id:UUID,revision:Revision} | Mandatory exclusions cannot be removed |
| API67 | `POST /api/v1/admin/segments/preview` | A / BC10 | SegmentDraft | 200 AudiencePreview | No recipient sending |
| API68 | `GET /api/v1/admin/campaigns` | A / BC11 | cursor,limit,kind?,state? | 200 Page<Campaign> | History paged |
| API69 | `POST /api/v1/admin/campaigns` | A / BC11 | CampaignDraft | 201 Campaign | Draft only, never automatic send |
| API70 | `PUT /api/v1/admin/campaigns/{id}/draft` | A / BC11 | CampaignDraft | 200 Campaign | 409 if not draft/editable |
| API71 | `POST /api/v1/admin/campaigns/{id}/preview` | A / BC11 | {expected_revision:Revision} | 200 {preview:Preview,audience:AudiencePreview,rendered:object} | Album+companion explicit |
| API72 | `POST /api/v1/admin/campaigns/{id}/test-send` | A / BC11 | {preview_id:UUID,fingerprint:string,target_user_id:UUID}+ReasonRevision | 202 {delivery_id:UUID,state:pending} | Only self/approved test roster; no broad send now |
| API73 | `POST /api/v1/admin/campaigns/{id}/confirm` | A / BC11 | Publish | 202 Campaign | Freeze unique recipients + queue atomically |
| API74 | `POST /api/v1/admin/campaigns/{id}/stop` | A / BC11 | ReasonRevision | 200 Campaign | Stops future stages, in-flight outcome retained |
| API75 | `GET /api/v1/admin/campaigns/{id}` | A / BC11 | ∅ | 200 Campaign | Exact saved content/version |
| API76 | `GET /api/v1/admin/campaigns/{id}/results` | A / BC11 | ∅ | 200 CampaignResults | Delivered≠read; multi share sum may exceed100% |
| API77 | `GET /api/v1/admin/campaigns/{id}/deliveries` | A / BC11 | cursor,limit,status? | 200 Page<{user_id:UUID,stage:string,status:string,message_ids:Int64[]}> | No raw click bearer exposed |
| API78 | `POST /api/v1/admin/campaigns/{id}/copy` | A / BC11 | {title:string1..100}+ReasonRevision | 201 Campaign | New draft, no old delivery reuse |
| API79 | `GET /api/v1/admin/payment-gateways/{id}` | A / BC12 | ∅ | 200 Gateway | id stable gateway key |
| API80 | `PUT /api/v1/admin/payment-gateways/{id}` | A / BC12 | {enabled:boolean,minimum_minor:Int64,maximum_minor:Int64,custom_enabled:boolean}+ReasonRevision | 200 Gateway | Cannot bypass deployment gate; pending processing stays on |
| API81 | `GET /api/v1/admin/presets` | A / BC12 | gateway_id?,cursor,limit | 200 Page<Preset> | Explicit gateway/currency |
| API82 | `POST /api/v1/admin/presets` | A / BC12 | {preset:Preset}+ReasonRevision | 201 Preset | Existing ID update CAS; amount>0; duplicate rejected |
| API83 | `GET /api/v1/payment-gateways` | G / BC12 | ∅ | 200 {gateways:Gateway[],presets:Preset[],message:string\|null} | All off exact Russian message |
| API84 | `POST /api/v1/topups` | G / BC12 | TopupCreate | 202 Topup | Preset XOR custom; server quote; no client credits |
| API85 | `GET /api/v1/topups/{id}` | U / BC12 | ∅ | 200 Topup | id=payment UUID; owned; no forced remote create |
| API86 | `POST /api/v1/admin/manual-credit-targets/resolve` | A / BC13 | {kind:telegram_id/username,value:string} | 200 {target_user_id:UUID,telegram_id:Int64,username:string\|null} | 404 notfound;409 ambiguous; DB current |
| API87 | `POST /api/v1/admin/manual-credits/preview` | A / BC13 | CreditPreview | 200 {preview:Preview,target_user_id:UUID,before:object,after:object,amount:Int64,unit:string} | Limit pending D07; no balance write |
| API88 | `POST /api/v1/admin/manual-credits/confirm` | A / BC13 | {expected_revision:Revision,preview_id:UUID,fingerprint:sha256hex} | 200 Receipt | Bound preview owns target/amount/reason; cannot override |
| API89 | `GET /api/v1/referral` | U / BC14 | ∅ | 200 ReferralInfo | Existing route expanded with trigger/version |
| API90 | `GET /api/v1/referral/finances` | U / BC14 | cursor,limit | 200 Page<{source_id:string,kind:string,amount:Int64,unit:string,policy_version:string,created_at:Timestamp}> | Owned legacy+V2 history, no rewrite |
| API91 | `GET /api/v1/admin/referral-policy` | A / BC14 | ∅ | 200 {version:Version,payload:ReferralPolicyDraft} | Pending recommendations are not active defaults |
| API92 | `POST /api/v1/admin/referral-policy/preview` | A / BC14 | ReferralPolicyDraft | 200 Preview | Shows cutoff consequences and exclusions |
| API93 | `POST /api/v1/admin/referral-policy/publish` | A / BC14 | Publish | 200 Version | Prospective policy; economic source uniqueness |
| API94 | `GET /api/v1/legal/{kind}` | public / BC15 | ∅ | 200 LegalDocument | terms/privacy published only; safe render |
| API95 | `POST /api/v1/admin/legal/{kind}/draft` | A / BC15 | LegalDraft | 200 LegalDocument | Draft not current authority |
| API96 | `POST /api/v1/admin/legal/{kind}/preview` | A / BC15 | {draft_version:UUID,expected_revision:Revision} | 200 {preview:Preview,document:LegalDocument} | Sanitize; no arbitrary file write |
| API97 | `POST /api/v1/admin/legal/{kind}/publish` | A / BC15 | Publish | 200 LegalDocument | Approval prerequisite; new consent version |
| API98 | `POST /api/v1/admin/legal/{kind}/rollback` | A / BC15 | Rollback | 200 LegalDocument | Creates new document version/hash history |
| API99 | `GET /api/v1/support` | U / BC16 | cursor,limit | 200 Page<Ticket> | Existing owner history; report-ban does not hide it |
| API100 | `POST /api/v1/support` | G / BC16 | SupportCreate | 201 Ticket | Atomic shared cooldown;429 remaining seconds; same request replay |
| API101 | `GET /api/v1/support/{id}` | U / BC16 | cursor,limit | 200 Ticket | 404 foreign; paged messages |
| API102 | `POST /api/v1/support/{id}/messages` | U / BC16 | SupportCreate | 201 SupportMessage | Owned old ticket reply; no new-ticket cooldown |
| API103 | `GET /api/v1/admin/support` | A / BC16 | cursor,limit | 200 Page<Ticket> | Existing inbox, DB authority |
| API104 | `POST /api/v1/admin/support/reply` | A / BC16 | {ticket_id:UUID,body:string1..2000,request_id:UUID} | 201 SupportMessage | Existing operator route; message immutable |
| API105 | `GET /api/v1/campaign-clicks/{token}` | public / BC11 | ∅ | 302 Location approved saved HTTPS URL | Opaque token; invalid404; no open redirect; counted under explicit measurability policy |
| API106 | `POST /api/v1/payments/{gateway_id}/callbacks` | S / BC12 | ProviderCallback versioned authenticated schema | 200 {accepted:boolean,payment_id:UUID,state:string} | Provider signature, merchant/currency/amount/event dedup; adapter preserves current callback URL |
| API107 | `GET /api/v1/admin/report-policy` | A / BC16 | ∅ | 200 ReportPolicy | 0 means off only once approved |
| API108 | `PUT /api/v1/admin/report-policy` | A / BC16 | {cooldown_minutes:int32}+ReasonRevision | 200 ReportPolicy | Recommendation0..1440; no silent runtime default |
| API109 | `POST /api/v1/admin/report-bans/{id}/ban` | A / BC16 | ReasonRevision | 200 {user_id:UUID,active:true,revision:Revision} | Only new support tickets blocked |
| API110 | `POST /api/v1/admin/report-bans/{id}/unban` | A / BC16 | ReasonRevision | 200 {user_id:UUID,active:false,revision:Revision} | History remains |
| API111 | `GET /api/v1/admin/notification-routes` | A / BC17 | cursor,limit | 200 Page<NotificationRoute> | Finite selector allowlist (event_family,kind) |
| API112 | `PUT /api/v1/admin/notification-routes` | A / BC17 | {routes:NotificationRoute[]}+ReasonRevision | 200 {routes:NotificationRoute[],revision:Revision} | Group/topic and four-studio selector validation, one CAS batch |
| API113 | `POST /api/v1/admin/notification-routes/test` | A / BC17 | {event_family:string,kind:image/video/audio/music\|null,target_revision:Revision} | 202 {delivery_id:UUID,state:pending} | Approved target; test carries no private financial content |
| API114 | `GET /api/v1/admin/notification-deliveries` | A / BC17 | cursor,limit,event_id?:UUID,status? | 200 Page<{id:UUID,state:string,attempts:int32,next_at:Timestamp\|null,error_code:string\|null}> | No secret/body leakage |

## Вспомогательные обязательные HTTP операции

Следующие операции вынесены из основного диапазона, чтобы ID API01–API114 оставались стабильными; они входят в общий итоговый счёт API, а не теряются за словом «вспомогательные».

| ID | Method и exact route | Доступ / BC | Request | Успех / response | Особое |
|---|---|---|---|---|---|
| API115 | `POST /api/v1/consents` | U / BC15 | ConsentAccept | 200 {current:boolean,accepted_at:Timestamp,documents:object[]} |409 stale current hash; no arbitrary version acceptance |
| API116 | `GET /api/v1/admin/legal/{kind}/versions` | A / BC15 | cursor,limit |200 Page<LegalDocument> |History with publication actor/hash |
| API117 | `POST /api/v1/uploads` | G / BC04/16 |multipart/form-data purpose=generation/support/campaign, file binary |201 Upload |Owned staging; sniff MIME/hash/size;413/415; campaign purpose requires A |
| API118 | `GET /api/v1/support/attachments/{id}` | U or A / BC16 |∅ |200 binary owned MIME |Owner through attached ticket or current operator;410 expired; no public object URL |
| API119 | `GET /api/v1/admin/report-bans` | A / BC16 |cursor,limit,search?:Int64 |200 Page<{user_id:UUID,telegram_id:Int64,active:boolean,revision:Revision,reason:string}> |Search existing identity, no global service ban |
| API120 | `GET /api/v1/wallet` | U / BC07/12/13/14 |mode?:demo/live |200 {mode:string,available:Int64,reserved:Int64,unit:string} |Existing route; reads not writes |
| API121 | `GET /api/v1/wallet/history` | U / BC07/12/13/14 |cursor,limit,mode?:demo/live |200 Page<{ledger_id:UUID,kind:string,da:Int64,dr:Int64,unit:string,source_ref:string,created_at:Timestamp}> |Immutable own movements, manual distinct from payment |
| API122 | `GET /api/v1/profile` | U / BC01/03/15 |∅ |200 Actor |Existing profile expanded; no actor from query |
| API123 | `GET /api/v1/admin/payment-gateways` | A / BC12 |cursor,limit |200 Page<Gateway> |Complete gateway settings index |
| API124 | `POST /api/v1/admin/campaigns/{id}/polls/close` | A / BC11 | {expected_revision:Revision,reason:string1..200} |202 {campaign_id:UUID,closure_state:pending/partial/closed,closed_polls:Int64,unknown_polls:Int64} |Poll campaign only; queue stop distinct; close each native poll safely |
| API125 | `POST /api/v1/admin/notification-deliveries/{id}/reconcile` | A / BC17 | {expected_revision:Revision,evidence_ref:string,confirmed_outcome:sent/not_sent,reason:string1..200} |200 {id:UUID,state:sent/retry_wait/failed} |Unknown→retry_wait only durable evidence not_sent; no blind force-send; dedup and audit |
| API126 | `POST /api/v1/admin/providers/{id}/credentials` | A / BC05 | {expected_revision:Revision,action:create/rotate,credential_kind:api_key/bearer,secret_value:string write-only,reason:string1..200} |201 {secret_ref:string,secret_version:UUID,mask:string,state:staged,provider_draft_revision:Revision} |Never echo plaintext; keyed HMAC payload dedup; rotate binds draft only, publish separately; no GET plaintext |

Итого **126 API-контрактов =126 уникальные пары method/path** в этом документе. Wildcard `{id}` означает параметр маршрута, не несколько операций. BC18 вызывается через typed domain endpoints, catch-all SQL/settings publish route не проектируется. Native poll_answer принимается существующим доверенным Telegram inbox/poller, не новым публичным HTTP endpoint; его typed event задан в COMMUNICATION_CONTRACT. CLI/bootstrap/migration также не HTTP.

## Примеры payload (синтетические, не реальные операции)

QuoteCreate: `{"binding_id":"clodex:flux-schnell:images.generate","category":"image","inputs":{"prompt":"Тестовый пейзаж"},"upload_ids":[],"mode":"live"}`. Это изолированный fixture с live-wallet режимом учёта и mock provider, не реальная генерация. Generic task_reserve baseline live-only; произвольный demo нельзя обещать. Серверный Quote содержит `retail_units:"3",unit:"darkflow_token"`; число3 иллюстративно, не активный общий тариф. POST jobs принимает только quote_id и не доверяет подложенной цене.

Manual confirm: `{"expected_revision":"12","preview_id":"00000000-0000-4000-8000-000000000001","fingerprint":"<64 hex>"}` плюс Idempotency-Key UUID. Target/amount/unit/reason исходного preview связаны fingerprint; confirm не принимает reason; original reason5..500 читается только из immutable preview. Повтор key с другим preview409. Предлагаемые100000 и5% не утверждены.

Cooldown: `{"error":{"code":"REPORT_COOLDOWN","message":"Повторное обращение пока недоступно","retryable":true,"field_errors":[],"remaining_seconds":42,"current_revision":"7"},"request_id":"00000000-0000-4000-8000-000000000002"}` и Retry-After:42. Никакой новый ticket/event notification не создаётся.

## Проверка и переход

До реализации API-интегратор обновляет существующий OpenAPI, сопоставляет каждый route с BC/DM/UX и фиксирует compatibility matrix old/R1 clients. Сначала guards и domain transaction, затем route, затем оба клиента. Приёмка каждого API: happy path, typed boundary/unknown field,401/403/owned404, stale revision, same-key replay/different payload409, concurrent revoke и безопасная ошибка зависимости. Read-only/list дополнительно cursor boundary и bounded query; financial mutations — тесты FC без повторного экономического эффекта; campaigns — не более явно разрешённых тестовых адресатов. Сейчас эти тесты и live requests **NOT_RUN**, код/OpenAPI/миграции не менялись.

Существующий `GET /api/v1/works/{kind}/{id}` сохраняет бинарный ответ, metadata API62 — явное уточнение сокращённой формулировки N10. Generic callbacks API106 — целевая normalized transport boundary: реальные Stars/Platega provider-specific callback routes остаются adapters и не перемещаются молча. Admin capability route API15 использует namespace admin, публичное read API13; сокращённые относительные пути SPEC N10 не подразумевают анонимных admin writes.

NotificationRoute selector — `(event_family,kind)`: generation.succeeded/failed/uncertain требует kind image/video/audio/music; finance.topup.credited и support.ticket_created требуют kind=null. Это позволяет четыре независимых маршрута студий. Legacy payment.credited adapter сохраняет исходный event_id экономического finance.topup.credited, не производит новое credit event. Generic API125 revision — версия outbox outcome (DATA DM41), не версия route.

Notification delivery state canonical: pending/claimed/sending/sent/retry_wait/unavailable/failed/unknown/suppressed (OPERATIONS_SETTINGS_CONTRACT). API125 после durable not_sent evidence переводит unknown→retry_wait, confirmed sent→sent; никакого alias dead/retry. Topup API paid — projection payments.status=succeeded + topup_orders.state=paid, а не silent ALTER существующего payments enum.

API126 передаёт secret_value только по HTTPS в write-only boundary. Secret-storage mechanism — R1-D09 RECOMMENDED_PENDING_OWNER_APPROVAL. Raw value не попадает в command_previews/receipts/audit/logs/errors, request body logging redacted до middleware. Dedup fingerprint credentials — server keyed HMAC canonical secret payload, не публичный SHA256 слабого ключа. Хранятся только safe secret_ref/version/mask и keyed fingerprint reference; master/HMAC key вне Git и БД metadata. Создание staged secret и draft binding использует recoverable staging: при ошибке DB публикации staged secret не активен, sweeper удаляет только unreferenced staged artifacts после grace period; старые referenced secrets сохраняются для pinned jobs. Replace не меняет published version молча. No GET plaintext; provider/gateway credentials существующих env не импортируются автоматически.
