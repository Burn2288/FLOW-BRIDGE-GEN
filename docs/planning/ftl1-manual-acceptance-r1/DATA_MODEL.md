# R1 — модель данных и совместимый переход

## DOC-OWNER-CLOSURE-04 — действующая дельта, 02.12.2026

Текущий статус: **READY_FOR_DOCUMENTATION_FREEZE_AUDIT**, только `FUNCTIONAL_TEST`; это подготовка к независимому аудиту, не окончательный freeze. [Распоряжение владельца](sources/DOC_OWNER_CLOSURE_04.md) утверждает продуктовые R1-D01–R1-D09 (9/9); рекомендованные технические параметры согласованы главным аудитором только в делегированных пределах. Точная классификация каждой записи, включая AS_IS и составные условия, — [DECISION_PARAMETERS.json](DECISION_PARAMETERS.json); основания — [DECISIONS](DECISIONS.md). Утверждение продуктовой группы не означает закрытия всех её технических условий.

Исторические `PROPOSED`, `RECOMMENDED_PENDING_OWNER_APPROVAL`, «не утверждено», «до решения» и списки открытых рекомендаций в сохранённом тексте DOC-DEEPENING-02 / DOC-FINALIZATION-03 ниже описывают статус **до** этого распоряжения. Они сохранены для истории и не являются текущими воротами повторного утверждения уже согласованных решений. Неизменённые предметные контракты сохраняют силу как критерии будущей реализации; текущие исключения и уточнения указаны в этой дельте и реестре параметров.

Внешние факты не подтверждены: точный Telegram ID Global_admin, приватные roster/тестовые group/topic IDs, реальные FX/тарифы и секреты, фактическое размещение/восстановление ключей, VDS/DNS/HTTPS и native launch. Архитектура двух доменов утверждена, безопасный однокликовый вход не доказан: `LAUNCH_EXPERIMENT=PREPARED_NOT_RUN`. Новые коммерческие/юридические решения, отсутствующие в распоряжении, не согласуются под видом технических параметров. Реализация, merge, VDS и внешние операции отдельно не разрешены: `IMPLEMENTATION_AUTHORIZED=NO`, `MERGE_AUTHORIZED=NO`, `VDS_MODIFICATION_AUTHORIZED=NO`, `LAUNCH_EXPERIMENT_AUTHORIZED=NO`. Исторические 81/81 не изменены; runtime PASS не заявляется.

F03-S3-007: DM35 current status вычисляется из immutable support_ticket_status_events (fallback existing open/revision0). Любой append support message/operator reply проверяет status=open под общим ticket/authority lock; closed →409 TICKET_CLOSED и ноль новых message/outbox/status rows. Только отдельная ADMIN-команда API132 append status=open является reopen; API133 читает projection. Старые support_tickets/messages immutable guards и43 логические сущности сохраняются.

Адресная приёмка: [AC22 / F03-S3-007](ACCEPTANCE.md#doc-owner-closure-04-ac22--f03-s3-007), AC24 и AT-RECOVERY; машинный lifecycle ticket в [DOMAIN_LIFECYCLES.json](DOMAIN_LIFECYCLES.json). Проверяются bot/user-app/admin/API, stale composer, гонка close/send, отказ без записи/доставки, отдельный ADMIN reopen с CAS и последующий ответ. Это критерии будущего прогона, `NOT_RUN`.

## Сохранённый контракт и история DOC-FINALIZATION-03

BATCH DOC-FINALIZATION-03 / S3 — FUNCTIONAL_TEST. Область R1-01–R1-26; исторические TASK_ID/MASTER не переопределяются.

**PROPOSED / DOCUMENTATION_ONLY**. Исходный HEAD `648f1833aa91922040bb6a685bdaf57165c8206f`; IMPLEMENTATION_AUTHORIZED=NO, VDS_CHANGES_AUTHORIZED=NO. Это конкретное предложение схемы для будущих миграций, **не SQL DDL и не выполненные миграции**. Номера миграций не резервируются этой фазой. Проверены действующие migrations001–064 и seams `core.py`, `library.py`, `pricing.py`, `task_wallet.py`, `topups.py`, `referral_rewards.py`, `support_tickets.py`, `admin_authority.py`, `provider_lifecycle.py`, `miniapp/backend/web.py`. Повторная GAP-инвентаризация здесь не ведётся.

DM-ID обозначает **логическую сущность/агрегат**, не обязательно одну physical table. Для существующей семьи перечисляются конкретные retained tables; новые physical tables имеют отдельную строку fields/keys. В итогах количество DM-сущностей43 не выдаётся за количество новых таблиц. Каждое имя таблицы ниже — ровно одна authority, bot и оба Mini App читают её через [BC](BACKEND_CONTRACTS.md)/[API](API_CONTRACTS.md). Предметная семантика финансов — [FINANCE](FINANCE_CONTRACT.md), провайдеров — [PROVIDER](PROVIDER_TEMPLATE_CONTRACT.md), кампаний — [COMMUNICATION](COMMUNICATION_CONTRACT.md), ops — [OPERATIONS](OPERATIONS_SETTINGS_CONTRACT.md). Все R1-D01–D09 pending; LAUNCH_EXPERIMENT NOT_RUN.

## Типы, ссылки и жизненный цикл

PostgreSQL: UUID для users/request/event/version; bigint для Telegram IDs, денежных целых и revisions; timestamptz UTC; numeric(38,18) для внешнего decimal source amount и numeric(38,0) для числителя/знаменателя rational conversions (проверяемый approved range, не float). HTTP bigint/decimal — строки. jsonb используется для versioned declarative schema/snapshot, не для непроверяемых денежных сумм. JSON money содержит string+unit/currency; authoritative integer columns/ledger остаются проверяемыми. `?` после типа = NULL разрешён, остальные NOT NULL. `PK`/`FK`/`UQ`/`IDX` — primary/foreign/unique/index. PK не подразумевает каскадное удаление: financial/audit/version history RESTRICT. У nullable FK null означает legacy unknown/нет сущности, не ссылку на нулевой UUID.

**V-профиль новых versioned tables:** `id uuid PK; revision bigint UNIQUE >0; state text {draft,validated,published,superseded,disabled,archived}; payload_hash text sha256; created_by uuid FK users(id); created_at timestamptz; published_at timestamptz?; supersedes_id uuid? self FK; reason text1..200`. Таблица добавляет свой stable key и typed payload ниже. Частичный UQ stable_key WHERE state=published обеспечивает единственную текущую версию. Опубликованные payload/hash/revision/author immutable; допускается только атомарная смена lifecycle marker published→superseded/disabled и установка нового current, с append audit. Rollback — новый id/revision, supersedes+source link; не UPDATE старого payload. Draft CAS имеет revision, каждое сохранение создаёт следующую revision (или отдельный draft revision CAS), а не потерю конкурентного изменения. **Нельзя использовать published bool model_capability_versions и V.state независимо как две authorities**: существующий bool остаётся current marker capability family; переход profile адаптируется однозначно.

**E-профиль append events:** `id uuid PK; source_key text UNIQUE; occurred_at timestamptz; recorded_at timestamptz; request_id uuid; actor_id uuid? FK users(id); channel text {bot,user_app,admin_app,server}; schema_version integer >0`. Payload whitelist, без secrets/initData/private media URL. **Новый admin audit не подменяет старые immutable role/fixture/referral audit events**: общий envelope с reference связывает их.

**Хранение:** деньги, receipts, policy boundaries, legal consent/audit и исторические bindings не удаляются expiry worker. Срок archival/удаления персональных данных отдельно согласуется в legal policy; отсутствие утверждённого срока не разрешает каскад. Transient session/upload/lease expiry не удаляет financial history. Старые media retention сохраняются до явного принятого изменения; expiry чистит bytes/pointer, metadata работы остаётся. Projections можно rebuild, authority ledger нельзя rebuild из UI/cache.

## DM01 — учётная запись (существующая, без нового account)

| Таблица | Реальные поля / предложение | Ключи, индексы, lifecycle |
|---|---|---|
| `users` | Existing: `id uuid; blocked boolean; created_at timestamptz; miniapp_theme text dark/light` (существующий GET/PUT `/api/v1/settings`, `miniapp/backend/web.py:508–525`; это пользовательская preference, не published admin policy). Additive proposed: `last_new_report_at timestamptz?` как shared cooldown guard, `wallet_revision bigint default0` только если revision требуется preview (увеличивается при каждом ledger movement, не authority суммы) | PK id. Existing account identity сохраняется. Row lock общий для new-ticket race; IDX created_at,id для registration aggregates. Не вставлять users по непроверенному HTTP Telegram ID; не удалять при revoke tester/admin |

## DM02 — внешняя identity (существующая)

| Таблица | Поля | Ключи / переход |
|---|---|---|
| `identities` | Existing `platform text telegram/max; external_id bigint; user_id uuid; terms_version text?; accepted_at timestamptz?; telegram_private boolean`; existing welcome/panel columns сохраняются. Proposed `current_username text?; username_observed_at timestamptz?` | PK(platform,external_id), FK user_id→users. IDX(user_id,platform), nonunique IDX(lower(current_username)) WHERE current_username IS NOT NULL. Username намеренно **не UQ** и не identity/authority: ambiguous lookup отклоняется. Telegram signed observation обновляет username, не запрос admin lookup. Membership может ссылаться на telegram_id до создания identity, это допуск, не независимый аккаунт |

## DM03 — единственный кошелёк (существующий)

| Таблица | Поля | Инварианты |
|---|---|---|
| `wallets` | Existing `user_id uuid; mode text demo/live; available bigint>=0; reserved bigint>=0` | PK(user_id,mode), FK users. Unit внутренних средств задаётся однозначной approved policy и snapshot receipts; не добавлять второй RUB/USD wallet для display. Все изменения только ledger trigger; sum ledger.da/dr = balances на commit. Manual credit не прямой UPDATE; нет нового balance column в users |
| `wallet_debts` | Existing `user_id uuid; mode text; amount bigint>=0` | PK/FK(user_id,mode)→wallets. Topup/referral долги не смешивать: существующие referral debt families сохраняют источник/тип; DTO показывает раздельно |

## DM04 — immutable ledger и provenance (существующее расширение)

| Таблица | Поля и будущие additions | Ключи / индексы / lifecycle |
|---|---|---|
| `ledger` | Existing `id uuid; user_id uuid; mode text; event_key text; kind text; da bigint; dr bigint; job_id uuid?; payment_id uuid?; task_quote_id uuid?; created_at timestamptz`. Proposed new kinds только строго `manual_credit`, `referral_topup_reward`, `referral_topup_reversal`, `referral_topup_debt_repay` с guards по DM29/32, не generic arbitrary movement | PK id; UQ event_key; FK(user_id,mode) wallets; job_id→jobs; payment_id→payments; task_quote_id→task_dispatch. Existing one_reserve/one_settlement/one_task_reserve/one_task_settlement/one_topup_credit и immutability сохраняются. IDX(user_id,mode,created_at DESC,id DESC) для history. Constraint changes обязаны сохранить **все** старые branches, не заменить их permissive OR. Новые financial kinds не работают на baseline до явной миграции guards |
| `wallet_funding_lots` | Existing `id bigint; user_id uuid; mode text; origin text PROMOTIONAL/REFERRAL/PAID/UNKNOWN_LEGACY; credit_ledger_id uuid?; payment_id uuid?; available bigint>=0`. Proposed `reward_policy_marker text CAPTURE_V1/TOPUP_V2/INELIGIBLE/UNKNOWN_LEGACY; policy_version_id uuid? FK referral_policy_versions; source_credit_id uuid? FK ledger; original_units bigint?; source_rate_bps integer?` | PK id; existing credit_ledger_id UQ; FK wallet, ledger, payments retained; IDX(user_id,mode,id) WHERE available>0 retained. CHECK TOPUP_V2 requires PAID+source_credit_id+policy/rate; manual/promo/referral INELIGIBLE; UNKNOWN never fabricated eligible. Existing trigger allocation/order must be explicitly adapted and totals proved |
| `wallet_funding_allocations` | Existing `debit_ledger_id uuid; lot_id bigint; amount bigint>0`. Proposed snapshot `reward_policy_marker text?; policy_version_id uuid?; source_credit_id uuid?; rate_bps integer?` | PK(debit_ledger_id,lot_id), FK ledger/lots; immutable. Snapshot equals source lineage at reserve; restoration returns original lot, not newly eligible PAID. Backfill only evidence-based, null→unknown for unsupported historical lineage |

**Особая граница baseline:** `clodex_music_ledger` существует как legacy dedicated accounting, с user/provider/quote-specific keys (migrations032/033), immutable; **не объявлять все исторические music суммы уже проводками общего ledger**. DM17 projection показывает точную funding authority/unknown. Новые R1 платные music commands должны идти через общие task quote/ledger guards; до cutover подтвердить отсутствие двойного reserve в legacy и общем пути. Перенос старых movement rows без отдельной сверки не предлагается.

## DM05 — сессии (существующая таблица)

| Таблица | Поля / additions | Constraints / lifecycle |
|---|---|---|
| `miniapp_sessions` | Existing `token_hash bytea; init_hash bytea; user_id uuid; expires_at timestamptz; revoked boolean`. Proposed `scope text user/admin; origin text; issued_at timestamptz; proof_kind text; authority_revision bigint?` | PK token_hash; UQ init_hash; FK users existing ON DELETE CASCADE отмечается, но удаление users не user feature. IDX expires_at. Stored authority_revision лишь diagnostic, **не замена current role check**. После TTL revoke/cleanup hashes, raw proof не хранить; legacy sessions по умолчанию user-only, не admin |

## DM06 — ADMIN authority и protected owner (расширение existing history)

| Таблица | Поля / additions | Constraints / lifecycle |
|---|---|---|
| `http_admin_role_events` | Existing `revision bigint identity; subject_id uuid; actor_id uuid; role text?; reason text; recorded_at timestamptz`. Proposed допустимый new role ADMIN/null после утверждённого cutover; `request_id uuid?; protected_owner boolean defaultfalse` | PK revision; FK subject/actor users; IDX(subject_id,revision DESC); immutable trigger retained. **Не UPDATE старых four-role rows**. Current latest role projection authoritative после fence; protected-owner bootstrap event cannot be contradicted by later revoke: guard locks owner/current authority |
| `admin_authority_state` — **NEW** | `id smallint PK (=1); revision bigint>=0; protected_owner_id uuid FK users; initialized boolean; roster_hash text?; initialized_at timestamptz?` | UQ protected_owner_id; singleton. New commands lock row; roster hash audit provenance, не env sync. Обновление protected_owner_id запрещено обычными runtime commands; owner transfer отдельная будущая процедура |

**Pending admin assignment без phantom account:** дополнительная NEW `admin_pending_assignments`: `platform text telegram; external_id bigint>0; revision bigint; role text ADMIN; state text pending/active/revoked; materialized_user_id uuid? FK users; actor_id uuid FK users; reason text1..200; request_id uuid; created_at/changed_at timestamptz`. PK(platform,external_id), UQ(actor_id,request_id), IDX(state,external_id). Это assignment authority, не identity: не создавать users/identities/wallet до verified first login. Numeric ID можно назначить до начала чата, delivery не гарантируется. После verified identity разрешить exact(platform,external_id), lock authority+assignment, materialize append role event и user UUID; revoked assignment никогда не воскресает. Current role для materialized user — http_admin_role_events; assignment.active лишь ссылка на materialization, не вторая authority. Все grant/revoke pending и active используют общий authority revision/audit. Защищённый owner bootstrap требует подтверждённого identity/roster, не угадывание UUID.

## DM07 — admission authority (NEW activation surface, shadow сохраняется inert)

| Таблица | Поля | Constraints / lifecycle |
|---|---|---|
| `admission_policy` — NEW | `id smallint PK (=1); revision bigint>=0; mode text private/public; initialized boolean; changed_by uuid FK users; changed_at timestamptz` | Singleton CAS lock, initialized false fail-closed. Не использовать shadow policy version как будто migration уже включила authority |
| `admission_memberships` — NEW | `platform text telegram; telegram_id bigint >0; user_id uuid? FK users; active boolean; revision bigint; granted_by uuid FK users; changed_by uuid FK users; granted_at timestamptz; changed_at timestamptz; reason text1..200` | PK(platform,telegram_id), namespace соответствует identities(platform,external_id), optional linked user derived only from verified identities; UQ(user_id) WHERE user_id IS NOT NULL для Telegram pilot; IDX(active,telegram_id). No delete on revoke. Existing `admission_policy_shadow`, `admission_membership_shadow`, `admission_policy_audit_shadow` not read by runtime after approved fencing; import checked roster once, no dual write authority |

## DM08 — модель/operation binding (существующий каталог)

| Таблица | Поля / additions | Constraints / lifecycle |
|---|---|---|
| `approved_models` | Existing `provider text; model_id text; operation text; title text`. Proposed `binding_id text stable canonical opaque; category text image/video/audio/music; archived boolean defaultfalse` | PK(provider,model_id,operation) retained; new UQ binding_id; category derived explicitly, not from model name. New operation music added only with supported adapter/guards, not silently by changing CHECK. IDX(category,archived,title,binding_id). provider/model name alone not identity |
| `model_visibility_events` | Existing immutable versioned visibility history retained; R1 adds request/audit reference only if needed | Existing provider/model/operation semantics preserved. No new competing `models`/`catalog` table; latest approved visibility is used by quote gate and both clients |

## DM09 — capabilities (существующее versioning)

| Таблица | Поля / additions | Constraints / lifecycle |
|---|---|---|
| `model_capability_versions` | Existing `provider text; model_id text; operation text; version uuid; schema jsonb; published boolean; created_at timestamptz`. Proposed `revision bigint; schema_hash text; created_by uuid FK users; published_at timestamptz?; supersedes_version uuid?; reason text` | PK(provider,model_id,operation,version) retained; add FK tuple approved_models; add UQ(version) для unambiguous snapshots; existing one_published per tuple preserved. Schema validation before publication. IDX tuple,revision DESC. Old schemas retained; migration backfill records provenance, not changes semantics |

## DM10 — provider config versions (NEW persistence поверх existing adapters)

| Таблица | Поля | Constraints / lifecycle |
|---|---|---|
| `provider_config_versions` — NEW | V profile; `provider_key text; title text; template_kind text sync_json/async_json/multipart/native_adapter; adapter_version text; config jsonb; secret_ref text?; secret_version uuid?; secret_mask text?; secret_key_id text?; credential_state text? staged/active/retired; base_origin text; egress_policy_ref text; rollback_of uuid? self FK` | UQ(provider_key,revision); partial UQ(provider_key) published; IDX(provider_key,created_at DESC). Native adapters imported as explicit executable versions, process-local provider_lifecycle mock не источник persistent production binding. Config содержит only secret reference/version/mask/key-id/lifecycle; no plaintext key. Ciphertext в согласованном server secret-store, master key вне Git, R1-D09 pending; не plaintext PostgreSQL metadata. DB bind version→staged reference CAS и publication version выполняется транзакционно; server artifact заранее staged/inactive, recovery/sweeper удаляет только unreferenced staged после grace period, никогда pinned references. No GET plaintext; keyed HMAC dedup fingerprints вместо простой hash секрета. Referenced versions RESTRICT, archive marker only |

## DM11 — provider observations (NEW)

| Таблица | Поля | Constraints / lifecycle |
|---|---|---|
| `provider_status_observations` — NEW | `id uuid PK; provider_version_id uuid FK provider_config_versions; kind text status/balance/catalogue; state text pending/known/stale/unsupported/unavailable; amount numeric(38,18)?; currency text?; unit text?; observed_at timestamptz?; requested_at timestamptz; request_id uuid UQ; error_code text?; payload_hash text?; safe_summary jsonb` | CHECK amount only known/stale with explicit currency/unit; known zero valid. IDX(provider_version_id,kind,requested_at DESC). Catalog discovery summary not autoapprove. Retain latest observation/history bounded, stale calculated TTL from PROVIDER contract, no synthetic balance |

## DM12 — generation route (NEW config, не новая job система)

| Таблица | Поля | Constraints / lifecycle |
|---|---|---|
| `generation_route_versions` — NEW | V profile; `route_key text; category text image/video/audio/music; enabled boolean; strategy text priority/user_choice; rollback_of uuid? self FK` | UQ(route_key,revision); partial UQ(category) published; IDX(category,created_at DESC). One current route/category; disabled route remains referenced |
| `generation_route_bindings` — NEW | `route_version_id uuid FK generation_route_versions; binding_id text FK approved_models(binding_id); priority integer>=0; provider_version_id uuid FK provider_config_versions; capability_version uuid FK model_capability_versions(version)` | PK(route_version_id,binding_id); UQ(route_version_id,priority). Immutable after publish; CHECK cross binding tuple/provider+capability same semantic identity via validation+DB guard. Enabled route requires at least one valid binding; no mutable priority on accepted jobs |

## DM13 — quote (existing families, additive immutable snapshot)

| Таблица | Поля / additions | Constraints / lifecycle |
|---|---|---|
| `task_price_quotes` | Existing `id uuid; user_id uuid; provider text; model_id text; operation text; request jsonb; price jsonb; state text pending/superseded/cancelled/accepted; expires_at timestamptz; accepted_at timestamptz?; update_id bigint?`. Proposed `binding_id text? FK approved_models; provider_version_id uuid? FK DM10; route_version_id uuid? FK DM12; capability_version uuid? FK DM09; tariff_version_id uuid? FK DM14; input_hash text?; retail_units bigint?; unit text?; source_cost numeric(38,18)?; source_currency text?; source_unit text?; snapshot_schema_version integer?` | PK id; FK user; existing UNIQUE update_id; IDX(user_id,created/expiry,id) after explicit created_at additive timestamp. New R1 rows require all pricing/binding snapshots; generic task mode live only (existing task ledger guard), internal retail unit canonical darkflow_token. Demo task mode не вводится молча, только existing legacy family или future explicit compatible extension. Existing request/price immutable terms; state CAS. Null snapshot on old row = legacy, not default current tariff. Existing accepted_at index retained |
| `quotes` | Legacy speech quotes: existing id/user/mode/text_content/voice/speed/price/cost_bound/tariff/expires_at/created_at retained | Existing UUID PK, user FK, numeric speed constraints. No forced migration of legacy speech quote to task_price_quotes; service adapter supplies a namespaced reference and historical price. New generic quoted tasks use task_price_quotes, not another `generation_quotes` table |

## DM14 — тариф/FX (existing rules + NEW immutable publication)

| Таблица | Поля | Constraints / lifecycle |
|---|---|---|
| `pricing_policy_versions` — NEW | V profile; `binding_id text FK approved_models; source_cost numeric(38,18); source_currency text; source_unit text; basis text request/second/character/utf16; conversion_num numeric(38,0)>0; conversion_den numeric(38,0)>0; conversion_revision bigint; markup_bps integer; retail_unit text; rounding text ceil; rollback_of uuid? self FK` | UQ(binding_id,revision); partial UQ(binding_id) published; approved D04 bounds required. Rational arithmetic, no floating point. IDX(binding_id,revision DESC). Future current rules projection updated atomically; immutable quote points to exact version |
| Existing price tables | `task_price_rules`, `task_price_rates`, `task_price_conversions`, `task_ruble_equivalent`, `task_manual_tariffs`, `task_markup_modes`, `task_price_accounting` retain current PK/FK and numeric types (migrations019–025) | They are compatibility/current configuration and accounting surfaces, not second tariff engine. Import current supported rules into version with evidence/hash; do not infer general commercial FX from narrow fixture. Accounting quote_id remains FK task_price_quotes; confirmed refund provenance retained |

## DM15 — task / dispatch (existing, no new universal jobs table)

| Таблица | Поля / additions | Constraints / lifecycle |
|---|---|---|
| `task_dispatch` | Existing `quote_id uuid; state text; recovery_notice boolean`; actual later states retained. Proposed `request_id uuid? UQ; provider_version_id uuid? FK DM10; route_version_id uuid? FK DM12; dispatch_key uuid? UQ; fence uuid?; lease_until timestamptz?; attempt_count integer>=0; last_error text?` | PK/FK quote_id→task_price_quotes. Existing state check expanded only explicitly. Durable dispatch key before I/O, fence for claim/outcome. No duplicate job row in new registry. IDX(state,lease_until) for bounded claim |
| `jobs` | Legacy existing uuid id, quote_id UUID UNIQUE FK quotes, user_id FK users, mode, price bigint, cost_bound bigint, budget_day date FK budgets, status, settlement, fence, lease_until, error_code, created/completed timestamps | Existing active_user/queue/settlement guards retained. JobRef namespace legacy_job identifies it. Do not equate jobs.id to every task quote ID |
| `http_image_commands` | Existing command receipt/in-flight binding retained from043; future generalized adapter may extend operation namespace with CAS and idempotency receipts DM42 | Existing quote/job/command integrity must pass before replacing any image-only adapter. No second accepted job store; DM42 caches result reference only |

## DM16 — provider financial evidence (existing)

| Таблица | Поля | Constraints / lifecycle |
|---|---|---|
| `task_financial_receipts` | Existing `provider text; operation_id text; provider_job_id text; quote_id uuid; outcome text charged/full_refund/partial_refund/rejected_unbilled; amount numeric; unit text; recorded_at timestamptz` | PK(provider,operation_id), FK quote_id task_dispatch; IDX quote_id. Amount nonnegative finite, zero only rejection-unbilled. No rewrite of receipts. New currency field nullable legacy, required for new external money where unit is not currency. Old reconciliation/review tables045/046 retained, cannot equate provider timeout to free |

## DM17 — работа и owned media (read projection existing tables)

| Physical source | Реальные ключи/поля | Совместимость и R1 projection |
|---|---|---|
| `image_works` | `id uuid PK; update_id bigint UQ; user_id uuid FK; model_id text; prompt text; image bytea; filename text; created_at/expires_at timestamptz` | Price lineage joins actual quote by verified update/user; нет evidence→unknown. Existing owner/expiry indexes |
| `anymodel_image_jobs` | **`update_id bigint PK FK interaction_attempts(update_id)`**, user_id UUID FK, prompt/model/provider_id, status, next/expiry, notify_attempts | Library namespace `image-job:<update_id>` сохраняется. Это не UUID и не FK→jobs. Existing provider_id uniqueness/due index retained |
| `video_jobs` | `id uuid PK; user_id uuid FK; provider text; model_id/prompt text; cost_usd numeric; provider_id text?; idempotency_key uuid?; status text; video bytea?; created_at,quote_expires_at,next_poll_at,expires_at timestamptz?` | UQ(provider,provider_id), existing owner/due indexes. ID может соответствовать quote только там, где actual launch binds it; не выдуманный FK для старых строк |
| `task_speech_works` | `id uuid PK; user_id uuid FK; provider/model/title/input text; cost_tokens numeric; claimed boolean; audio bytea?; created_at/expires_at timestamptz` | Existing `anymodel_speech` VIEW, не новая table. Legacy speech `jobs/files` отдельно сохраняются; media source namespace отличает их |
| `clodex_music_jobs` | `id uuid PK FK task_price_quotes; user_id uuid FK; provider text по033; chat_id bigint; status; provider_id text?; next/created/expiry times; mp3 bytea?`; legacy `clodex_music_ledger` retained | Не flatten по user_id: existing provider-specific unique/settlement keys сохранить. New common-ledger path cutover явно проверяется DM04 |
| `files`, `task_media_delivery`, `deliveries` | Existing files job_id UUID PK/FK jobs, storage_key UQ, sha256,size bigint,expiry/deleted; task_media_delivery tied actual task owner; delivery keys/status/leases existing | Owned download never trusts arbitrary external result URL. Expiry removes bytes not monetary facts |

**Никакая новая `works`/`library`/`generation_jobs` таблица не предлагается.** `WorkRef={kind,namespace,id:string}` — transport/view envelope; polymorphic reference **не physical FK**. Resolver allowlist source table+typed parser+owner predicate обязательны; string table name от клиента не принимается. Сортировка newest-first с kind/namespace/ID tie-breaker, cursor содержит canonical reference. Предлагаемый nullable immutable settlement snapshot добавляется в существующий authoritative task quote (DM13) там, где lineage достоверен, не дублирует каталог/медиа. Для legacy rows цена unknown допустима; для новых R1 jobs mandatory snapshot.

## DM18 — meaningful activity (NEW, не polling log)

| Таблица | Поля | Constraints / lifecycle |
|---|---|---|
| `meaningful_events` — NEW | E profile; `user_id uuid FK users; event_type text finite allowlist; source_namespace text; source_id text; metadata jsonb whitelist` | UQ(event_type,source_namespace,source_id) дополнительно source_key; IDX(occurred_at,user_id), IDX(user_id,occurred_at DESC), IDX(channel,event_type,occurred_at). Domain action emits once in same tx; UI polling never creates rows. Historical missing activity marked coverage boundary, no fake backfill |

## DM19 — агрегаты статистики (NEW rebuildable projection)

| Таблица | Поля | Constraints / lifecycle |
|---|---|---|
| `analytics_daily` — NEW | `day date; timezone text; channel text all/bot/app; metric text; value bigint>=0; source_watermark timestamptz; updated_at timestamptz; definition_version integer` | PK(day,timezone,channel,metric,definition_version). IDX(metric,timezone,day). Только additive counts; unique active across days нельзя получать SUM daily uniques: exact period uses bounded exact user-event aggregation; approximate union/sketch не предлагается и не показывается как точное число. Исторический all-time cumulative metrics имеют watermark/coverage; snapshot consistent as_of |

Для точного all-time/period unique (не SUM daily uniques) предлагаются NEW rebuildable projections: `user_activity_days(day date,timezone text,channel text,user_id uuid FK users,first_event_at timestamptz,last_event_at timestamptz,event_count bigint>0)` PK(day,timezone,channel,user_id), IDX(timezone,day,user_id); канал all материализуется с dedup одного user независимо bot/app. `user_activity_first_seen(timezone text,channel text,user_id uuid FK users,first_event_at timestamptz,last_event_at timestamptz)` PK(timezone,channel,user_id), IDX(timezone,channel,first_event_at). Worker upsert по уникальному DM18 event с watermark. Period unique — exact COUNT DISTINCT user_id по bounded days либо exact existence в first_seen для all-time; при превышении query budget asynchronous exact report c coverage/as_of, не approximate/fake zero. Native event history неизвестна до coverage_start.

## DM20 — audience segment (NEW predicate storage)

| Таблица | Поля | Constraints / lifecycle |
|---|---|---|
| `audience_segments` — NEW | `id uuid PK; revision bigint; name text1..100; predicate jsonb; predicate_hash text; created_by uuid FK users; created_at/updated_at timestamptz; archived boolean` | UQ(id,revision) via immutable revision history in `audience_segment_versions` below; IDX(updated_at DESC,id). Mandatory consent/admission/reachability не редактируемая часть predicate |
| `audience_segment_versions` — NEW | `segment_id uuid FK audience_segments; revision bigint; predicate jsonb; predicate_hash text; actor_id uuid FK users; created_at timestamptz` | PK(segment_id,revision), immutable. Campaign references exact composite version; editing current segment doesn't change confirmed audience |

## DM21 — campaign (extend existing broadcast authority)

| Таблица | Поля / additions | Constraints / lifecycle |
|---|---|---|
| `telegram_broadcasts` | Existing `id uuid; owner_chat bigint; state text; revision integer; awaiting_post boolean; body/photo_id/entities; audience; expected_count; report_id/report_at; changed_at/created_at`. Proposed revision→bigint; `kind text broadcast/poll; created_by uuid? FK users; title text; content jsonb; content_hash text; segment_id uuid?; segment_revision bigint?; confirmed_at timestamptz?; audience_hash text?; preview_id uuid?` | PK id; FK(segment_id,segment_revision)→audience_segment_versions. Existing draft uniqueness retained/adapted explicit editor identity. New states draft/validated/test-sent/confirmed/queued/sending/completed/partial/stopped map old running/done/cancelled without silently rewriting history. Compatibility projection maps legacy state to UI, original retained. IDX(kind,created_at DESC,id); IDX(state,changed_at). Confirmed content immutable |
| `campaign_content_versions` — NEW | `campaign_id uuid FK telegram_broadcasts; revision bigint; content jsonb; content_hash text; actor_id uuid FK users; created_at timestamptz` | PK(campaign_id,revision); immutable, exact sent/preview version. Content media references owned attachments with validation, no arbitrary local path |

## DM22 — recipients и queue stages (extend existing queue)

| Таблица | Поля | Constraints / lifecycle |
|---|---|---|
| `campaign_recipients` — NEW audience snapshot | `campaign_id uuid FK telegram_broadcasts; user_id uuid FK users; telegram_id bigint; segment_revision bigint; eligibility_hash text; frozen_at timestamptz; excluded_reason text?` | PK(campaign_id,user_id), UQ(campaign_id,telegram_id); IDX(campaign_id,excluded_reason,user_id). Telegram ID verified against identities at freeze. Snapshot authority not second delivery queue |
| `telegram_broadcast_deliveries` — EXISTING extended | Existing `(broadcast_id uuid,chat_id bigint) PK; status text; message_id bigint?; retry_at timestamptz`. Proposed `user_id uuid?; stage text defaultprimary; lease_until timestamptz?; fence uuid?; attempts integer default0; message_ids bigint[]; last_error text?; content_revision bigint?` | Target PK expands to(broadcast_id,chat_id,stage), preserving old stage=primary rows exactly. FK broadcast; new composite(campaign,user) recipient where nonlegacy; FK(campaign,content_revision) content version. UQ economic delivery key campaign/user/stage; due IDX(retry_at,broadcast_id,chat_id) WHERE pending/retry. Existing throttle singleton reused. Partial album has album/companion stages; unknown никогда не reset pending; manual recovery только отдельный deliberate attempt ID с evidence/audit по CM, исторический unknown сохранён |

## DM23 — native polls (NEW mapping, не duplicate campaign)

| Таблица | Поля | Constraints / lifecycle |
|---|---|---|
| `campaign_polls` — NEW | `telegram_poll_id text PK; campaign_id uuid FK telegram_broadcasts; campaign_revision bigint; recipient_user_id uuid? FK users; chat_id bigint; message_id bigint; anonymous boolean; multiple_answers boolean; option_map jsonb; closed_at timestamptz?; sent_at timestamptz` | UQ(chat_id,message_id), FK(campaign_id,campaign_revision) campaign_content_versions; IDX(campaign_id,recipient_user_id). One campaign can send separate native polls with distinct poll_id per recipient; don't assume one poll_id=campaign. Personalized results require nonanonymous. option_map immutable native option index→stable UUID |

## DM24 — ответы и current projection (NEW)

| Таблица | Поля | Constraints / lifecycle |
|---|---|---|
| `poll_answer_events` — NEW | `update_id bigint PK; telegram_poll_id text FK campaign_polls; user_id uuid FK users; telegram_user_id bigint; option_ids integer[]; occurred_at timestamptz; recorded_at timestamptz` | CHECK distinct indices within option_map; empty array withdrawal; IDX(poll,user,update_id DESC). Append immutable; unknown poll update quarantined existing inbox, not fake mapping; signature already validated transport |
| `poll_current_answers` — NEW rebuildable projection | `telegram_poll_id text FK campaign_polls; user_id uuid FK users; latest_update_id bigint FK poll_answer_events; option_ids integer[]; changed_at timestamptz` | PK(poll,user); update only if larger update_id; IDX(poll,user), GIN option_ids for bounded predicate if query plan justifies. Late duplicate/reordered update cannot revert current answer. Segment aggregates campaign polls only within recipient mapping |

## DM25 — clicks (NEW measurement)

| Таблица | Поля | Constraints / lifecycle |
|---|---|---|
| `campaign_click_tokens` — NEW | `token_hash bytea PK; campaign_id uuid FK telegram_broadcasts; user_id uuid FK users; button_id uuid; content_revision bigint; target_url text; expires_at timestamptz?; created_at timestamptz` | FK(campaign,user) campaign_recipients; FK(campaign,revision) content_versions; UQ(campaign,user,button_id,content_revision); no raw user ID in URL; target URL validated immutable. Raw bearer token never logs |
| `campaign_click_events` — NEW | `id uuid PK; token_hash bytea FK campaign_click_tokens; request_id uuid; occurred_at timestamptz; attribution_state text attributable/unattributed; source_key text UNIQUE` | IDX(token_hash,occurred_at). Total request semantics/bot previews and measurable unique per recipient/button from COMMUNICATION; unique is computed from token binding, not UQ events (which would incorrectly drop repeated total). No IP/user-agent personal profiling required by R1 |

## DM26 — gateway policy (NEW, existing payment adapters retained)

| Таблица | Поля | Constraints / lifecycle |
|---|---|---|
| `payment_gateway_versions` — NEW | V profile; `gateway_id text; enabled boolean; currency text; minimum_minor bigint>0; maximum_minor bigint>=minimum; custom_enabled boolean; deployment_capability text; rollback_of uuid? self FK` | Partial UQ(gateway_id) published; UQ(gateway_id,revision). Deployment flag remains extra deny, no stored secret or replacement merchant credentials. Existing `topup_settings` imported as initial gateway policy after approved mapping, compatibility read projection one-way to current settings; never independent toggles |

## DM27 — topup presets (existing extension)

| Таблица | Поля / additions | Constraints / lifecycle |
|---|---|---|
| `topup_presets` | Existing `id uuid; amount bigint; enabled boolean; position bigint`. Proposed `gateway_id text; currency text; revision bigint; changed_by uuid? FK users; changed_at timestamptz`. `amount` interpreted through explicit gateway currency/minor-unit mapping, no silent RUB/token reinterpretation | PK id; UQ(gateway_id,currency,amount) WHERE enabled; IDX(gateway_id,enabled,position,id). Invoice snapshots persist original preset terms even disabled/edited. No DELETE referenced preset; add archived flag if needed |

## DM28 — invoice/payment (existing)

| Таблица | Поля / additions | Constraints / lifecycle |
|---|---|---|
| `payments` | Existing `id uuid PK; user_id uuid FK users; amount bigint>0; credits bigint>0; currency text; tariff text; charge_id text? UQ; status text; provider text; remote_id text?; created_at timestamptz` | Existing provider+remote immutability and credit uniqueness retained. Currency constraints adjusted explicitly only approved gateway, no assumption all external units XTR. IDX(user_id,created_at DESC,id) |
| `topup_orders` | Existing `payment_id uuid PK FK payments; user_id uuid FK users; chat_id bigint; request_key text; mode text; merchant_id uuid; rate_tokens numeric; rate_rubles numeric; state text; expires_at,next_check_at,created_at; returned_minor/returned_tokens bigint; notice fields,last_error`. Proposed `gateway_version_id uuid? FK payment_gateway_versions; preset_id uuid? FK topup_presets; preset_revision bigint?; selector_kind text preset/custom; source_credit_id uuid? FK ledger; credited_policy_version_id uuid? FK referral_policy_versions` | Existing UQ(user_id,request_key), immutable terms retained. Snapshot credit policy taken at durable credit, not invoice create; source_credit unique when nonnull. pending continues reconciliation after disable. Currency/amount snapshot stored payments, no duplicated second mutable amount authority |
| `payment_callback_events`, `topup_adjustments` | Existing authenticated callback evidence; immutable adjustments key(payment_id,returned_minor), returned_tokens/debited/debt/history retained | Replayed provider events don't repeat credit. Cumulative refund monotonic, unmatched outcomes review. No UPDATE payment amount to implement refund |

## DM29 — manual credit receipt (NEW, same ledger)

| Таблица | Поля | Constraints / lifecycle |
|---|---|---|
| `manual_credit_receipts` — NEW | `operation_id uuid PK; actor_id uuid FK users; target_user_id uuid FK users; mode text; amount bigint>0; unit text; reason text5..500; preview_id uuid; preview_hash text; before_available/before_reserved/after_available/after_reserved bigint; ledger_id uuid UQ FK ledger DEFERRABLE; funding_origin text PROMOTIONAL; request_id uuid; created_at timestamptz` | UQ(actor_id,request_id); FK(target,mode)wallets. Immutable. Deferred paired guard ledger manual_credit requires matching receipt amount,target,actor context, no job/payment/task_quote and da>0,dr0; receipt requires matching ledger. Funding lot INELIGIBLE; no fake payments row. Event canonical `finance.manual.credited`. Preview stored DM42, no money until confirm |

## DM30 — referral attribution (existing immutable)

| Таблица | Поля / переход | Keys / lifecycle |
|---|---|---|
| `referral_codes`, `referral_attributions` | Existing referral code→user and referred user→referrer immutable mapping retained (044); no new referral account | Existing exact PK/FKs retained. No self/cycle/re-attribution via admin publication; new policy changes trigger, not attribution. DTO uses stable UUIDs |

## DM31 — referral policy (NEW versions, old snapshots retained)

| Таблица | Поля | Constraints / lifecycle |
|---|---|---|
| `referral_policy_versions` — NEW | V profile; `policy_key text default global; trigger text CAPTURE_V1/TOPUP_V2; rate_bps integer0..10000; basis text confirmed_purchased_units; cutoff_boundary bigint; effective_at timestamptz; exclusions jsonb; rounding text floor; owner_decision_ref text; rollback_of uuid? self FK` | Partial UQ(policy_key)published; UQ(cutoff_boundary). Boundary monotonic DB fence, not wall-clock only. Global lock order policy fence first. Defaults/reversal treatment pending D05, no auto activation |
| `referral_policy_snapshots` | Existing reserve_ledger_id UUID PK FK ledger; quote_id UUID UQ FK task_price_quotes; fixed C-011-v1 rate/version/effective_at retained | Old records immutable. V1 capture snapshots **не переписывать** на TOPUP_V2 и не ослаблять старый owner_decision constraint без отдельного compatible branch |

## DM32 — topup reward source/obligation (NEW beside immutable V1)

| Таблица | Поля | Constraints / lifecycle |
|---|---|---|
| `referral_topup_obligations` — NEW | `source_credit_id uuid PK FK ledger; payment_id uuid UQ FK payments; referred_user_id uuid FK users; referrer_user_id uuid FK users; policy_version_id uuid FK referral_policy_versions; funding_lot_id bigint UQ FK wallet_funding_lots; basis_units bigint>0; rate_bps integer; reward_units bigint>=0; reward_ledger_id uuid? UQ FK ledger DEFERRABLE; cumulative_refunded_units bigint default0; permitted_reward_units bigint>=0; created_at timestamptz` | Source+lot must same credited PAID TOPUP_V2; zero rounded reward retains obligation with null ledger to stop later duplicate award. Immutable original basis/rate/reward; cumulative refund monotonic guard. IDX(referrer_user_id,created_at DESC). CHECK referrer!=referred; unique source economic credit, not provider webhook ID |
| `referral_topup_reversals` — NEW | `id uuid PK; source_credit_id uuid FK obligations; source_refund_key text; cumulative_refunded_units bigint; reversal_units bigint>=0; recovered_units bigint>=0; debt_units bigint>=0; ledger_id uuid? FK ledger; created_at timestamptz` | UQ(source_credit_id,source_refund_key), UQ(source_credit_id,cumulative_refunded_units). recovered+debt=reversal; cumulative reversal<=original reward. Append immutable; no arbitrary bought balance debit |
| Existing V1 reward/debt/restoration families | `referral_rewards.capture_id uuid PK FK ledger`, `referral_reversals`, `referral_debt_repayments`, `referral_restoration_repayments`, `referral_payment_review_cases` retained with original guards051–056 | **Нельзя записать source topup credit в V1 capture_id:** существующий FK/trigger требует capture economic source. V2 debt projection extends source namespace explicitly or adds V2 debt events below; не переиспользовать UUID без различения |
| `referral_topup_debt_events` — NEW | `id uuid PK; source_credit_id uuid FK obligations; reversal_id uuid FK reversals; beneficiary_user_id uuid FK users; kind text opened/repaid; amount bigint>0; repayment_credit_id uuid? FK ledger; ledger_id uuid? FK ledger; source_key text UQ; created_at timestamptz` | IDX(beneficiary_user_id,created_at,id); outstanding=opened−repaid>=0 guarded under beneficiary wallet lock. V1/V2 aggregate display union, sources distinct. Repay-first new reward atomic per FINANCE; legacy debts not erased |

## DM33 — legal versions (NEW published authority)

| Таблица | Поля | Constraints / lifecycle |
|---|---|---|
| `legal_document_versions` — NEW | V profile; `kind text terms/privacy; markdown text; sanitized_html text; content_hash text; effective_at timestamptz?; source_kind text package_import/admin; source_version text?; rollback_of uuid? self FK` | Partial UQ(kind)published; UQ(kind,revision); UQ(id,content_hash). IDX(kind,created_at DESC). Exact original package MD import/hash; compatibility mapping CURRENT_VERSION1 to imported documents, not all users auto-consented new text. Reconsent any published hash change per pending D08 |

## DM34 — consent history (NEW append, identities compatibility)

| Таблица | Поля | Constraints / lifecycle |
|---|---|---|
| `legal_consents` — NEW | `user_id uuid FK users; document_version_id uuid FK legal_document_versions; content_hash text; accepted_at timestamptz; channel text bot/user_app; request_id uuid; source_kind text explicit/legacy_import; source_evidence text?` | PK(user_id,document_version_id); composite FK(document_version_id,content_hash) legal_document_versions. IDX(user_id,accepted_at DESC). Immutable. Legacy import only exact provable package version; old identities.terms_version/accepted_at remain compatibility projection, not separate current authority |

## DM35 — support (existing immutable)

| Таблица | Поля | Constraints / lifecycle |
|---|---|---|
| `support_tickets` | Existing `id uuid PK; owner_id uuid FK users; request_id uuid; status text open; created_at timestamptz` | UQ(owner_id,request_id), IDX(owner_id,created_at DESC,id DESC); immutable trigger retained. No in-place status extension just because UI says history; if future closed state approved, append status events |
| `support_messages` | Existing `id uuid PK; ticket_id uuid FK tickets; request_id uuid; body text1..2000/bytes<=8000; created_at timestamptz` | UQ(ticket_id,request_id), IDX(ticket,created_at,id), immutable. User attachments via DM38, not HTML in body |
| `support_operator_replies` | Existing `id uuid PK; ticket_id uuid FK tickets; actor_id uuid FK users; request_id uuid; body text; created_at timestamptz` | UQ(ticket_id,request_id), immutable. A current operator can reply; report-only ban doesn't suppress old ticket replies |
| `support_ticket_status_events` — NEW target | `id uuid PK; ticket_id uuid FK support_tickets; revision bigint>0; status text open/closed; actor_id uuid FK users; reason text1..200; request_id uuid; created_at timestamptz` | UQ(ticket_id,revision), UQ(actor_id,request_id); append-only; latest event under ticket/authority lock is status projection; no events means existing open/revision0. API132 current A/CAS; API133 operator detail. D08 approved: closed rejects all new messages409 TICKET_CLOSED until separate ADMIN API132 reopen; no auto-reopen; baseline immutable ticket row never UPDATE |

## DM36 — report policy (NEW)

| Таблица | Поля | Constraints / lifecycle |
|---|---|---|
| `support_policy_versions` — NEW | V profile; `policy_key text global; cooldown_seconds integer0..86400; allowed_mime text[]; max_images integer; max_image_bytes bigint; max_pixels bigint; rollback_of uuid? self FK` | Partial UQ(policy_key)published; unit seconds canonical storage, API minutes int32×60 exact. Recommended default300s,0 disables, range0..86400 pending D08. Initial images jpeg/png/webp≤3×5MiB/20MP recommendations pending. Existing text-only remains until approved implementation |

## DM37 — report-only bans (NEW)

| Таблица | Поля | Constraints / lifecycle |
|---|---|---|
| `support_report_bans` — NEW | `user_id uuid PK FK users; active boolean; revision bigint; actor_id uuid FK users; reason text1..200; changed_at timestamptz` | IDX(active,changed_at DESC,user_id). Audit append DM43 before/after. Revoke sets activefalse, not delete history. Scope only new ticket creation, not users.blocked/global auth |

## DM38 — owned upload/attachment (NEW storage refs, not new works)

| Таблица | Поля | Constraints / lifecycle |
|---|---|---|
| `owned_uploads` — NEW | `id uuid PK; owner_id uuid FK users; purpose text generation/support/campaign; storage_key text UQ; mime text; size bigint>0; sha256 text; width/height integer?; state text staged/attached/expired; created_at/expires_at timestamptz; deleted_at timestamptz?` | IDX(owner_id,state,created_at DESC), IDX(expires_at) WHERE staged. Sniff MIME+pixel/decompression checks, server-chosen key, no arbitrary file path. Staging cleanup only unbound expired; support retention per OPS policy, result media remains existing DM17 |
| `support_attachments` — NEW | `upload_id uuid PK FK owned_uploads; ticket_id uuid FK support_tickets; owner_message_id uuid? FK support_messages; operator_reply_id uuid? FK support_operator_replies; ordinal integer>=0` | Exactly one message/reply FK nonnull; same ticket/owner guard, UQ(owner_message_id,ordinal), UQ(operator_reply_id,ordinal). Attach transaction binds once; foreign upload 404. Content expiry doesn't delete message metadata |

## DM39 — notification destination versions (NEW)

| Таблица | Поля | Constraints / lifecycle |
|---|---|---|
| `notification_route_versions` — NEW | V profile; `event_family text; kind text? image/video/audio/music; enabled boolean; group_id bigint<0; thread_id integer?>0; is_default boolean; rollback_of uuid? self FK` | Partial UQ(event_family,kind) WHERE published с NULLS NOT DISTINCT semantics (либо эквивалентный normalized selector key), не SQL NULL gap; CHECK generation.* requires kind and other event families require null; event_family allowlisted OPS, default route explicit stable key. Canonical finance.topup.credited source event maps selector(finance.topup.credited,null); generation.succeeded/failed/uncertain имеют четыре самостоятельных selector. Legacy payment.credited adapter сохраняет event_id, не вторую credit запись. Group/topic IDs validated before permitted test, not network-probed in doc phase. No credentials in payload |

## DM40 — durable domain event (NEW outbox source)

| Таблица | Поля | Constraints / lifecycle |
|---|---|---|
| `domain_events` — NEW | E profile; `event_type text; kind text? image/video/audio/music; aggregate_type text; aggregate_id text; aggregate_revision bigint?; user_id uuid? FK users; safe_payload jsonb; financial_ledger_id uuid? FK ledger` | UQ(aggregate_type,aggregate_id,event_type,aggregate_revision) where version defined; source_key handles multiple events/revision. IDX(event_type,recorded_at,id). Created same tx as authoritative mutation. Event `finance.manual.credited`, no second alias. Consumer progress projections not DELETE event. Financial evidence always original ledger not JSON event |

## DM41 — notification outbox и attempts (NEW, campaigns queue не дублирует)

| Таблица | Поля | Constraints / lifecycle |
|---|---|---|
| `notification_outbox` — NEW | `id uuid PK; revision bigint default0; event_id uuid FK domain_events; route_version_id uuid FK notification_route_versions; stage text; target_group_id bigint; target_thread_id integer?; state text pending/claimed/sending/sent/retry_wait/unavailable/failed/unknown/suppressed; attempts integer>=0; next_at timestamptz; fence uuid?; lease_until timestamptz?; message_ids bigint[]; last_error text?; created_at timestamptz` | UQ(event_id,route_version_id,stage), IDX(next_at,id) WHERE pending/retry_wait; historical target frozen. Forbid ordinary retry unknown; evidence-based operator reconciliation append attempt. Campaign mass deliveries remain telegram_broadcast_deliveries, outbox only operational event notifications |
| `notification_delivery_attempts` — NEW | `id uuid PK; outbox_id uuid FK notification_outbox; attempt_no integer>0; fence uuid; started_at timestamptz; finished_at timestamptz?; outcome text accepted/retryable/rejected/unknown; telegram_message_ids bigint[]; error_code text?; reconciliation_evidence text?` | UQ(outbox_id,attempt_no); append outcomes immutable after completion. Unknown crash recovery preserves uncertainty. Error can't roll back money/ticket. Body not stored unrestricted in attempts |

## DM42 — command idempotency / preview (NEW shared boundary)

| Таблица | Поля | Constraints / lifecycle |
|---|---|---|
| `command_receipts` — NEW | `actor_id uuid FK users; operation text; idempotency_key uuid; request_id uuid; payload_hash text; state text processing/committed/rejected; result_ref jsonb; http_status integer?; created_at/completed_at timestamptz?; expires_at timestamptz?` | PK(actor_id,operation,idempotency_key); IDX(created_at). Stored result_ref minimal, rechecked current permissions on replay. Receipt/economic tx commit atomic. Do not expire uniqueness for financial commands while economic source exists; archive preserving key/hash/ref. Session/public callbacks use native proof/source dedup, not fictitious actor UUID |
| `command_previews` — NEW | `id uuid PK; actor_id uuid FK users; operation text; domain_revision bigint; payload jsonb; payload_hash text; fingerprint text; expires_at timestamptz; created_at timestamptz; consumed_by uuid?` | IDX(actor_id,expires_at); immutable bound target/amount/reason; consume only matching authority/revision/hash. Preview payload excludes secrets. Credential commands never persist raw values in receipts/previews/audit/events/logs; payload_hash для них server keyed HMAC, не SHA256 с brute-force oracle. TTL общий recommendation10min; предметные overrides authoritative FINANCE: current baseline task quote5min, R1 quote10min RECOMMENDED_PENDING_OWNER_APPROVAL, manual preview5min. Это разные профили, не одновременно два TTL одного quote; expired preview requires recompute. Cleanup never removes financial receipt |

## DM43 — append-only admin audit (NEW envelope linking existing audit)

| Таблица | Поля | Constraints / lifecycle |
|---|---|---|
| `admin_command_audit` — NEW | `id bigint identity PK; request_id uuid; actor_id uuid FK users; operation text; target_type text; target_id text; before jsonb; after jsonb; reason text1..200; expected_revision bigint?; resulting_revision bigint?; domain_event_id uuid? FK domain_events; source_audit_namespace text?; source_audit_id text?; created_at timestamptz` | UQ(actor_id,operation,request_id); IDX(target_type,target_id,id DESC), IDX(actor_id,created_at DESC). Immutable trigger/role grants same principle existing audit; secrets masked. Existing `audit_events`, http_admin_role_events, fixture_tariff_events remain immutable sources, envelope reference avoids pretending historical events have new author |

## Миграционный переход — проект порядка, не выполнение

1. После отдельного разрешения зафиксировать actual implementation SHA, current migrations ledger и один schema writer по TASKLIST/ROADMAP. Никакие номера не присвоены в данном документе. Backup+disposable restore проверки относятся будущему R1-25; здесь NOT_RUN.
2. Создать additive nullable snapshot/reference columns и новые tables без изменения runtime authority. Проверить реальные constraints/triggers всех ledger kinds, provider/music/quote namespaces. Existing rows проходят прежние guards, старые routes работают. Новые FK на existing tuples вводить после обнаружения/разбора orphan rows; не «исправлять» fake IDs.
3. Import approved catalog/provider/config/legal baselines с hash/source provenance. Не импортировать process-local mock provider state как доказательство живой работоспособности. Backfill prices/paid lineage только по достоверным quote+ledger+payment joins, остальные unknown. No retroactive DAU/user events.
4. Утверждённый roster + owner bootstrap: fenced one-time transaction, DB authority initialized; old four-role/ADMIN_TELEGRAM_IDS/env/shadow writes не могут воскресить revoke. Current admin checks на всех старых/новых paths переключаются вместе. Проверить protected owner, race revoke и restart.
5. Publish legal authority import, exact legacy consent mapping, затем единый current-check обоих клиентов/segmenter. Не считать старое terms_version1 согласием на любой новый текст. Support attachments/cooldown включать после approved policy, атомарно оба транспорта.
6. Pricing/routes snapshots включать для новых tasks, не обновляя accepted quotes/jobs. Existing jobs/read/download adapters остаются для исторических namespaces. Старый music dedicated ledger и новый общий path не резервируют одну задачу дважды; сначала explicit legacy/new gate, затем new path, legacy history retained.
7. Referral cutoff: policy fence (monotonic revision)→referral fence→wallet rows в сортированном UUID/mode порядке→quote/job/payment→funding lots→obligations. Это целевой **общий** порядок по FINANCE; существующий wallet→payment topup path должен быть явно адаптирован, иначе возможен deadlock и двойная boundary policy. Перед T0 backfill lineage на доступных/reserved lots, mixed allocation snapshots; T0 и new confirmed credit serialized одной boundary. Не ослаблять V1 capture FK для V2 topup reward. New guard/trigger pairs вводятся вместе с new ledger kinds; до них ручное начисление/новый reward не выполнять.
8. Enable typed API/admin clients по R1 opt-in, затем оба UX; compare old/R1 snapshots и ledger sums. Idempotency receipts/authority/consent guards не deploy-only feature: работают до UI.
9. Rollback config = новая revision; schema rollback не DROP новых referenced tables. Откат приложения допускается только если старый binary понимает новые ledger kinds/authority fences либо mutations остановлены и выбран согласованный compatible binary. **Нельзя просто вернуть старый image**, который снова начисляет V1 reward на TOPUP_V2 или читает env authority. Financial rows не UPDATE/DELETE. Incident reconciliation/restore решение отдельно, не автоматический откат денег.

## Будущие проверки данных

Для каждой DM: keys/FK/checks/index existence, invalid boundary, null legacy vs mandatory new snapshot, no unintended cascade; для versioned — one current+CAS+rollback immutable; для owned — cross-user404 на read/download/repeat/attachment; для денег — wallet=ledger sums и nonnegative after concurrent reserve/credit/refund, one economic source once, V1/V2 mixed/cutoff/refund/debt; для campaign — distinct recipients+stage leases/reordered poll answers/unknown outcome; для legal — exact hash; для outbox — money survives delivery failure. Query plans и bounds на будущей disposable БД, не VDS experiments в документационной фазе. Текущий результат только документационный:43 DM-сущности описаны, schema/runtime migration не выполнена.

Topup API state paid — явная projection подтверждённого payments.status=succeeded и topup_orders.state=paid, не новое значение payments enum. Original states provider/payment сохраняются; authenticated mismatches/review не flatten в успех.


## Адресный аудит перехода DOC-FINALIZATION-03

Все43 DM-ID сохранены. API_LINK_MAP.dm_ids перечисляет фактические domain stores и требуемые shared receipts/audit/outbox; identity/authority read для доступа не надо интерпретировать как создание новых users на каждом запросе. Ни API129, ни API130 не требуют нового account/config/catalog store: audit envelope DM43 ссылается на existing immutable events, provider safe projection читает DM10, theme API127/128 читает existing DM01. Полный набор static/runtime схем не создаётся; производный JSON расположен только в R1.

Referential gates до cutover: каждый new required quote snapshot ссылается на существующий binding+точную capability/provider/route/tariff version; для legacy null допускается лишь documented unknown. UQ(version UUID) обязателен до FK на capability version вне composite tuple; opaque polymorphic WorkRef резолвится allowlist+owner predicate, не ложным FK. Новые ledger kinds вводятся только вместе с guards и source keys, V1 capture namespaces не принимают V2 source credit. Status events FK ticket, исходные immutable messages не меняются. Draft discard — tombstone draft state с новой audit revision; referenced published payload и secret refs сохраняются.

Cutover имеет фиксируемые доказательства, а не только deploy шаги: (a) SHA binary/schema+roster/config hashes и watermark backfill; (b) report о orphan/unknown lineage без заполнения выдуманными IDs; (c) одна write authority на domain и явный writer fence legacy/bot/HTTP/worker; (d) старые accepted jobs и pending payments проходят pinned adapter; (e) новый client protocol включается только после compatibility probes; (f) rollback candidate понимает новые ledger kinds, status event projection, current role/admission/legal authorities и V2 markers. Если любой критерий не выполнен, new mutations остаются закрыты, trusted reconciliation/read не выключаются произвольно. Эти gates относятся будущему разрешённому R1-25/AC25, здесь PREPARED_NOT_RUN.

Rollback fencing: остановить приём новых affected commands, дождаться/зафиксировать claimed leases и unknown I/O, сохранить receipts/outbox/economic keys, выбрать совместимый binary, сравнить ledger/funding/debt/obligation sums и authority revisions. Ни rollback image, ни config revision не удаляют history, не превращают V2 funds в V1 и не запускают повторно unknown send/create. Restore backup требует отдельного incident решения и сверки всех внешних outcomes после backup watermark; это не автоматическая отмена финансовых фактов.


Уточнённые рекомендуемые transient bounds (все RECOMMENDED_PENDING_OWNER_APPROVAL): DM10 staged-secret grace3600с только inactive/unreferenced (RP-S3-028/D09); DM05 fixed session TTL600с как existing web.py SESSION_SECONDS, без polling refresh (RP-S3-029/D02); DM38 unbound staging expiry3600с, attached исключён из staging cleanup (RP-S3-030/D09). DM22/DM41 claim lease120с, heartbeat30с с CAS fence, external stage deadline60с; sending lease expiry→unknown, не pending/retry. RP-S3-031 наследует campaign≤3 retry после initial за24ч (D06/CM) и notification≤5 total за24ч, backoff10/60/300/1800с (D08/OPS), unknown auto retries0. Альтернативы и причины в API_CONTRACTS RP-S3-028–031; это не скрытые implementation defaults и не перенос media/legal/financial retention в transient TTL.
