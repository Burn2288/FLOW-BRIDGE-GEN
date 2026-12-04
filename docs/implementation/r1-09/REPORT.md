# R1-09 — FUNCTIONAL_TEST

Owner order: [OWNER_ORDER](OWNER_ORDER.md). Permanent [behavior contract](../../engineering/FUNCTIONAL_LEVEL_BEHAVIOR_CONTRACT.md).

Implementation candidate; combined qualification/deployment/CI pending. Required dependencies R1-03.05/R1-04.05/R1-21.05 remain OPEN. Existing versioned consent is used only for the authorized independent test scope; no current published legal-hash authority is asserted. No real audience messaging is enabled. Achieved level remains null.

BASE_HEAD `83a16969814c11803019b0bc2f805e78ac1b0b7b`; BASE_TREE `bf9223f193087752a7bfbdf5a902727bb9684b6e`. Exact final RESULT_HEAD/TREE and latest CI will be recorded in the PR119 receipt to avoid a self-referential commit.

| Child | Independent implementation | Remaining qualification |
| --- | --- | --- |
| R1-09.01 | Finite ALL/ANY clauses for current existing consent/admission, real credited top-up, registration/activity, known native poll answer options and previous delivery. Mandatory consent/admission/private reachability/opt-out are outside ALL/ANY; users deduplicated. | R1-21 current published hash absent; native poll mappings/current answers belong to future R1-10, unavailable sources return explicit unavailable, not invented answers/zero. |
| R1-09.02 | Immutable saved segment revisions and unique preview-member set/count/fingerprint,10min TTL; confirmation rechecks revision/audience and materializes once. | Combined PG/HTTP and UI checks pending. |
| R1-09.03 | Existing broadcast/delivery tables and worker; fresh recipient checks immediately before dispatch. New queues always isolated/test-only, never selected by real or previous runtime sender. | Current versioned test consent only; legal hash dependency remains open. No live send qualification claimed. |
| R1-09.04 | Claimed/fence/lease120s, outbound timeout60s, at most3 proven-not-accepted retries after initial/24h; expired sending→unknown, accepted stage never replayed, stop retains in-flight outcome. | S3 own19 PG/fake-transport tests PASS; combined source qualification pending. |
| R1-09.05 | Snapshot/delivery/suppressed/error/unknown counters; fixed authenticated information callback, event dedup/unique recipients; untracked clicks/read receipts unavailable. Minimal ADMIN selector/preview/test queue/state UI, no poll/post editor. | Combined callback/UI/primary-source checks pending. Test transport acceptance is never called Telegram acceptance. |

## Implementation boundaries

Migration070 extends existing queue/state/claim fields and restores the per-identity opt-out field removed by030; defaultfalse is not reconstructed historical consent. Migration071 stores segments/versions/previews/immutable recipients and callback evidence, not a second delivery queue. Existing records/migration checksums are retained. R109 test state `r109_queued` and reserved owner_chat0 keep both the current real worker and rollback runtime e321 from selecting/reporting these test resources. The actor is stored separately as an existing user FK. No web send endpoint or actual Bot is constructed for the isolated transport.

CM02 uses a future exact published legal hash. Existing consent.CURRENT_VERSION is the only present authority and is labeled `existing_terms_version:1`, with `OPEN_R1_21_05`. R1-21 is not implemented inside R1-09; real messaging remains disabled. Poll consumers read only a known nonanonymous campaign_polls/poll_current_answers mapping when present; no production poll table, generator, answer ingestion or fake native poll data is introduced. Component tests may install explicitly synthetic mapping fixtures only in guarded disposable PostgreSQL.

Paid filtering reuses R1-08 persisted real/live credit provenance; manual/demo/referral/unknown, invoices, fully-refunded and review/refunding states do not qualify. This definition is displayed explicitly. Unknown activity before coverage_start returns unavailable. Raw interval queries are bounded366 days, finite clauses20, audience5000 with visible overflow rather than partial count, statement timeout5s. No user/Telegram ID is returned in preview counts or click callback data.

API65/66 implement finite segment storage. API67 uses a reference adapter `{id,expected_revision}` of an explicitly saved SegmentDraft; it is not the full future campaign editor API. Additional communication-tests endpoints are explicitly isolated extensions, not renumbered frozen APIs or implemented R1-10/11 editors. Current ADMIN authority and scoped sessions are checked on all admin paths; click attribution requires a verified subject, bound snapshot and accepted test stage. URL GET does not count as a human click or read. Counts are not sums of duplicate recipients/stages.

## Preserved scope

R1-06/R1-08 first-auditor functional PASS remains. No repeated audits, legal platform, enrollment research, new accounts/mobile devices, private proof extraction, actual payment, paid generation or mass communication. LX07, applicable EC03/EC06 and independent ordinary-user pair remain OPEN. Main/frozen PR118/merge/R1-10/STANDARD/HIGH_PRODUCTION forbidden.

S3 delivered queue HEAD `ac03190faa9df5b8605b3c0d05eade31b40b452d` plus rollback-safe/opt-out correction `ec6d36832c8d175d1d9f488f338e8df7c1a2d569` (TREE `4d7d85d82cc622ed5492f05b301bd2a16d347e3b`),19 PASS. Root owns all other integration. S1/S2/S4/S5 not activated; S3 returned IDLE, active0/5, subagents0, DeepSeek IDLE. A proposed VDS disposable-PG fixture was stopped by its memory precheck before creating anything; combined tests use the available existing Cloud stream or local isolated fixtures, not the runtime database.
