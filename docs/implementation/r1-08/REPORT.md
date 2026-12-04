# R1-08 — FUNCTIONAL_TEST

Owner order: [OWNER_ORDER](OWNER_ORDER.md). Permanent [behavior contract](../../engineering/FUNCTIONAL_LEVEL_BEHAVIOR_CONTRACT.md).

All five child implementations and the Desktop demonstration are complete. Final exact-result CI and READY/PARTIAL disposition are recorded in the R1-08 PR119 receipt. Achieved level remains null: two independent audits and authorized merge are separate. No R1-09/STD/HIGH or financial/provider operation is authorized.

BASE_HEAD `bcfe0c02e66ac2f506595fbc985b2d7b4c78a778`; BASE_TREE `d6cda1b23cc6b48f4f6c3986cd91d22793479b31`.
Exact final RESULT_HEAD/TREE and CI are published in the R1-08 receipt on existing PR119, avoiding a self-referential commit.

| Child | Implementation | Evidence scope |
| --- | --- | --- |
| R1-08.01 | Bot: admitted private human input accepted for processing; app: successful fresh native session. No health/status/polling/session restore/payment notification activity. UTC default, IANA grouping, aware half-open [from,to). | Definition/unit and real disposable-PG fixtures |
| R1-08.02 | Three finite event types in existing PostgreSQL; unique source receipt and per-user/channel first/last/count projection in the existing action transaction. Same user in two channels is one union identity. No credentials/payloads in events. | Duplicate receipt, channel union and projection assertions |
| R1-08.03 | Current identity audience/consent, new profiles, unique activity, DAU, channels/events; 24h/7d/30d/all. Previous equal interval, calendar-day DAU; zero previous base gives null delta. Incomplete history gives null full-period value and explicit observed portion. | Primary SQL fixture cardinalities, exact boundary, empty/unknown/zero comparison |
| R1-08.04 | Read-only payment/ledger/order lineage; real/manual/demo/referral/unknown separate. Currency minor units and internal wallet units separate, never FX/summed revenue. Real requires persisted live Platega credit lineage; legacy Stars real/test provenance unknown. | S3 four PASS tests and integration regression; financial rowsets unchanged |
| R1-08.05 | ADMIN dashboard cards, simple three-channel chart, exact-value detail, definitions and job/financial breakdowns; period selector, fresh load, truthful empty/error/unknown, stale data cleared on denial. Current scoped ADMIN operations.read required. | Synthetic browser rendering/360–1280px/error/revoke and PostgreSQL HTTP tests; Desktop ADMIN MiniApp evidence below |

## Sources and limits

Migration069 adds only coverage/event/projection tables, never backfills technical traffic or changes existing financial records. Recording begins at migration time; historical activity remains unknown. Observed counts cannot be described as complete 7/30-day totals. First/last projection supports all-time unique/count without scanning all events; chart explicitly covers at most last90 days. Bounded raw activity source limit200000, groups200, SQL statement timeout5s; overflow/unavailable fails visibly rather than returning partial totals.

Audience/consent are current-state snapshots; historical consent is not reconstructed. DAU is the selected calendar day up to report end. Daily/hourly chart users are distinct per bucket and cannot be summed as unique users for the full period. Job records are actual dispatch/legacy records, not quotes alone; absent modern wallet mode is unknown. Provider reachability is not inferred from a job status. Financial cohort uses first credit (else invoice creation); refunds are cumulative confirmed returns for that cohort, not refund cash flow during the interval. Disputed/unknown refund/net remains null. Group credited-user counts are not a real payer union.

## Preserved scope

R1-06 first audit PASS_FOR_R1_06_FUNCTIONAL_TEST_SCOPE is preserved; its second audit/merge remains separate. R1-03.05/R1-07.05 are not automatically accepted. LX07, applicable EC03/EC06 and independent ordinary-user pair remain OPEN; no renewed architectural research, mobile/account/proof request, bootstrap or research expiry extension. Main and frozen PR118 remain untouched; PR119 remains Draft, no merge.

S3 delivered isolated financial module HEAD `fb39911f517f8d76656e32bc64aeacdfd4581c10`, TREE `35ebaf74c1d298334e0a9d0e2bedb1840a9dd06a`; root integrated by cherry-pick and owns all transport/UI/migration work. S1/S2/S4 Cloud previously unavailable, not retried; S5 not activated. Active streams0/5, subagents0, DeepSeek IDLE.


## Verification and deployed Desktop evidence

- Local targeted server set: **39 PASS** in626.30s (`test_r108_statistics`, `test_r108_finance`, `test_openapi_viewer`, `test_ui`). Real disposable PostgreSQL16.15 over a private tunnel; synthetic actors/financial facts. S3 four tests overlap the integrated financial tests and are not added into a fictitious total. Final source adds an additional same-snapshot session/consent recheck and direct HTTP-to-primary-SQL assertions; final CI is authoritative for that exact source.
- Browser: new R1-08 coverage/card/chart/360–1280px/no-poll/error/revoke suite PASS; existing roster21, access-state39 and inline-launch7 synthetic cases PASS. Missing-proof startup was corrected by initializing the statistics sequence before session startup. Synthetic HTTP/SDK evidence is not native evidence. Existing real HTTP/PG browser fixture now compares dashboard audience/consent3 and one observed launch with its SQL-provisioned profiles; final CI runs it.
- Markdown167 files and existing completion-register81-task structure checks PASS. Existing task lists and frozen roadmap denominator are unchanged. Only the R1-08 five-child namespace is added; R1-06 first audit is updated from the owner's disposition.

Runtime HEAD `e321472075c6ebaac4a764b324e4ee22715469e8`; TREE `6e9cd87946d80db7ead9df69f530c26f766ef487`; image `sha256:31de69439c190e8c2353f9bdc437a00462fc0cc7f31bf22aecad26f55e69a9da`. Attested2026-12-04T16:09:05Z: exact packaged source hashes in all three services, no application source mounts, Running/restarts0. Bot/worker and both public HTTPS health checks healthy at16:09:39Z. Build guard required4294967296 bytes and observed4626575360 bytes. Only unused intermediate34c19a7 image was removed after confirming no container references; prior runtime30d0665 and original rollbackd97f50b retained. Private backup made before migration; all84 existing non-migration rowsets identical, existing85 tables retained, only migration069 and its three new tables added. Existing environment bytes preserved. Task-owned disposable test container/volume/tunnel removed before build; no product volume/data/backup removed.

Coverage starts `2026-12-04T16:09:01.985525+00:00`. Native Telegram Desktop A at approximately16:11–16:14Z: existing inline ADMIN button → connected administrative session → Statistics. Observed audience3, current consent3, new profiles3, real payers0 for7d; activity/DAU full-period values н/д, observed union1/bot1/app1/events2. These are stored test-base profiles, not three available independent native accounts. One admitted human click on an old bot navigation button received its normal stale-screen refusal; it is an interaction accepted for processing, not a successful business operation. Fresh MiniApp login supplied the second event. No generation/payment was performed.

Native cards, channel chart, exact-value disclosure (current partial day1/1/1; prior unknown days н/д), all four period selections24h/7d/30d/all and Back→home observed. Narrow native panel used its existing vertical scroll and bounded horizontal table scroll; synthetic browser also checked responsive page width. Read-only SQL at `2026-12-04T16:14:18.270896+00:00` independently confirmed union1/bot1/app1/events2, audience3/consent3 and real payers0. Repeated dashboard reads/period changes left event count2. The initial empty post-deploy activity snapshot at16:09:38 had observed0 but unknown full-period activity, correctly distinct from a fake historical zero. Native images are visible in the task conversation; no Telegram account identifiers, signed URLs or proof material is published.

No new blocking defect was found in the five implemented child criteria. Preserved dependency/auth/acceptance obligations above remain explicit; unknown historical activity/provenance and unproven provider reachability are product data limitations, not invented evidence. Final audits/authorized merge remain separate; no achieved FUNCTIONAL_TEST level is asserted. All streams are IDLE, active0/5, subagents0, DeepSeek IDLE. Stop after the final PR119 receipt.

Final regression integration: the pre067 upgrade fixture now expects additive069 alongside067/068. Receipt/history equality, legacy migration checksums, runtime privilege denial and replay assertions remain unchanged. This test/documentation correction does not change deployed application sources.

CI also exposed the obsolete session-only positive-login rowset expectation and the no-DB HTTP double lacking the new event seam. Fixtures now require exactly one app receipt/projection for the sole concurrent proof winner and no further change on GET/cross-scope denial; all other table snapshots, real two-backend overlap, 201/409, authority/replay and rollback assertions remain. The fake HTTP seam mocks only event recording; durable behavior stays in real PostgreSQL tests. Runtime application source is unchanged.

The later browser regression still asserted the old unavailable statistics placeholder. It now checks the implemented entry and no invented/preloaded home metrics; all unauthenticated, responsive, Back and no-mutation checks remain. This is a frontend test update only, with no deployed application change.
