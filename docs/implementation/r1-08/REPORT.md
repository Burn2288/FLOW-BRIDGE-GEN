# R1-08 — FUNCTIONAL_TEST

Owner order: [OWNER_ORDER](OWNER_ORDER.md). Permanent [behavior contract](../../engineering/FUNCTIONAL_LEVEL_BEHAVIOR_CONTRACT.md).

Implementation candidate; final verification/native/runtime/CI disposition is pending. Achieved level remains null: two independent audits and authorized merge are separate. No R1-09/STD/HIGH or financial/provider operation is authorized.

BASE_HEAD `bcfe0c02e66ac2f506595fbc985b2d7b4c78a778`; BASE_TREE `d6cda1b23cc6b48f4f6c3986cd91d22793479b31`.
Exact final RESULT_HEAD/TREE and CI are published in the R1-08 receipt on existing PR119, avoiding a self-referential commit.

| Child | Implementation | Evidence scope |
| --- | --- | --- |
| R1-08.01 | Bot: admitted private human input accepted for processing; app: successful fresh native session. No health/status/polling/session restore/payment notification activity. UTC default, IANA grouping, aware half-open [from,to). | Definition/unit and real disposable-PG fixtures |
| R1-08.02 | Three finite event types in existing PostgreSQL; unique source receipt and per-user/channel first/last/count projection in the existing action transaction. Same user in two channels is one union identity. No credentials/payloads in events. | Duplicate receipt, channel union and projection assertions |
| R1-08.03 | Current identity audience/consent, new profiles, unique activity, DAU, channels/events; 24h/7d/30d/all. Previous equal interval, calendar-day DAU; zero previous base gives null delta. Incomplete history gives null full-period value and explicit observed portion. | Primary SQL fixture cardinalities, exact boundary, empty/unknown/zero comparison |
| R1-08.04 | Read-only payment/ledger/order lineage; real/manual/demo/referral/unknown separate. Currency minor units and internal wallet units separate, never FX/summed revenue. Real requires persisted live Platega credit lineage; legacy Stars real/test provenance unknown. | S3 four PASS tests and integration regression; financial rowsets unchanged |
| R1-08.05 | ADMIN dashboard cards, simple three-channel chart, exact-value detail, definitions and job/financial breakdowns; period selector, fresh load, truthful empty/error/unknown, stale data cleared on denial. Current scoped ADMIN operations.read required. | Synthetic browser rendering/360–1280px/error/revoke and PostgreSQL HTTP tests; Desktop native evidence pending |

## Sources and limits

Migration069 adds only coverage/event/projection tables, never backfills technical traffic or changes existing financial records. Recording begins at migration time; historical activity remains unknown. Observed counts cannot be described as complete 7/30-day totals. First/last projection supports all-time unique/count without scanning all events; chart explicitly covers at most last90 days. Bounded raw activity source limit200000, groups200, SQL statement timeout5s; overflow/unavailable fails visibly rather than returning partial totals.

Audience/consent are current-state snapshots; historical consent is not reconstructed. DAU is the selected calendar day up to report end. Daily/hourly chart users are distinct per bucket and cannot be summed as unique users for the full period. Job records are actual dispatch/legacy records, not quotes alone; absent modern wallet mode is unknown. Provider reachability is not inferred from a job status. Financial cohort uses first credit (else invoice creation); refunds are cumulative confirmed returns for that cohort, not refund cash flow during the interval. Disputed/unknown refund/net remains null. Group credited-user counts are not a real payer union.

## Preserved scope

R1-06 first audit PASS_FOR_R1_06_FUNCTIONAL_TEST_SCOPE is preserved; its second audit/merge remains separate. R1-03.05/R1-07.05 are not automatically accepted. LX07, applicable EC03/EC06 and independent ordinary-user pair remain OPEN; no renewed architectural research, mobile/account/proof request, bootstrap or research expiry extension. Main and frozen PR118 remain untouched; PR119 remains Draft, no merge.

S3 delivered isolated financial module HEAD `fb39911f517f8d76656e32bc64aeacdfd4581c10`, TREE `35ebaf74c1d298334e0a9d0e2bedb1840a9dd06a`; root integrated by cherry-pick and owns all transport/UI/migration work. S1/S2/S4 Cloud previously unavailable, not retried; S5 not activated. Active streams0/5, subagents0, DeepSeek IDLE.
