# Minimal functional qualification — unified handoff

`[Burn2288 #8 | MASTER #25 | AD-02] — R1-FUNCTIONAL-FINAL-QUALIFICATION-02 — FUNCTIONAL_TEST`.

**PARTIAL_WITH_EXPLICIT_FUNCTIONAL_BLOCKERS for the product; minimal assigned execution completed, subject to final CI receipt and Chief Auditor decisions.** Previous PASS_FOR_FINAL_QUALIFICATION_IMPLEMENTED_SCOPE is preserved. No final PASS, achieved level or merge is assigned by this report.

Authority: [current order](../sources/OWNER_FUNCTIONAL_FINAL_QUALIFICATION_02.md). BASE HEAD `f2aa0ef87230f6fb97de48b2af43f82bfa43b50b`, TREE `71ac897d1bdba0a03619fb9b1aecc7198b7c8131`; accepted102/102 checks and90/90 runs were reused, not manually rerun. [Previous report](https://github.com/Burn2288/FLOW-BRIDGE-GEN/blob/f2aa0ef87230f6fb97de48b2af43f82bfa43b50b/docs/implementation/r1-implementation-01/final-qualification/REPORT.md) and [accepted receipt](https://github.com/Burn2288/FLOW-BRIDGE-GEN/pull/119#issuecomment-7391746945) retain prior scope/provenance.

## Only new product change and execution

Source inventory found existing API03 DELETE-session logout204 but no user-facing logout controls. S1 added only USER/ADMIN Выйти using that API, confirmed204 cleanup, own-scope clearing, duplicate-click/late-response guards and a local consumed-launch logout marker. Same-window retry/reload cannot silently exchange that launch; fresh ordinary Telegram entry remains supported. No backend/schema/CSS/auth protocol change, session monitor or enrollment/device framework.

S1 source HEAD `07462696827a9714d8e8625700f28c80f3c7ac85`, TREE `44472e5aede12f68c7f0f9b6c9ce6a8d8e52362b`; chief integrated it as `d97f50bc55983cc4a0b9b550b085974f2a1c5cba`. **39 focused browser cases PASS**, previous25 retained plus14 logout cases; chief repeated39 on Windows. Legacy admin/referral VM tests lacked standard sessionStorage.removeItem; only those fixture methods were completed, no assertions removed. All4 legacy Node fixtures PASS. Existing workflow already runs the focused file; no new CI framework.

[New native evidence](NATIVE_LOGOUT_EVIDENCE.json): current Telegram Desktop7.4.7 x64, Windows10.0.19045.0, existing protected A used in its distinct USER/ADMIN scopes. Each connected shell loaded private profile/roster data; ordinary Выйти produced Вы вышли, removed connected/private visible identity and disabled protected controls. Native menu Обновить страницу in the same window stayed signed out. Close and one ordinary inline Приложение/Админ панель tap restored connected. Eight actual observations are recorded, not eight independent users. No role/admission changes, additional proof/token/credential extraction or transfer. X observations are reused from the accepted preceding run; A is not relabelled ordinary D.

Native HTTP status was not separately sniffed: attested source only displays logout success after actual204; real HTTP/PG evidence separately proves repeat204, old-token401 and fresh signed exchange201. No new native old-bearer replay, natural600-second wait, cross-actor proof or opposite-scope old-session continuity claim is made.

## Individual decisions proposed to the auditor

[25-row acceptance matrix](FINAL_ACCEPTANCE_MATRIX.json) contains qualification_02 per row: actual behavior, exact pinned evidence/test nodes, class, sufficiency, proposed individual status, reason and concrete remainder. [12-row LX matrix](LX_EVIDENCE_MATRIX.json) has the same individualized qualification02. Existing historical snapshots and original/effective criteria remain; original25 IDs/27 dependency edges are unchanged. Intrinsic behavior evidence is separated from predecessor and mandatory native/audit gates, which are neither removed nor silently rewritten.

| Group | Proposed evidence sufficiency, not final PASS |
|---|---|
|22 children: R1-02.01/.03/.04; all R1-03.01–.05; R1-04.01–.04; all R1-05.01–.05 and R1-07.01–.05 | Sufficient for the individual intrinsic FUNCTIONAL_TEST behavior, with explicit per-row evidence classes/limits. Real HTTP/PG is proposed sufficient for deterministic authority/CAS/bootstrap/import/scope invariants; real browser layout/click tests for presentation/Back criteria. Required dependency/methodology decisions remain with auditor. This is a new proposal set, not historical code22/25 acceptance promotion. |
|3 partial children: R1-02.02/.05, R1-04.05 | Actual signed inline launch and specific negatives are confirmed; copied-proof first-presenter guarantee and independent ordinary C/D isolation remain missing. |
|8 supported Desktop LX proposals: LX01/02/03/04/05/09/11/12 | Existing native/Desktop observations directly cover listed behavior; LX04 now combines native ordinary logout/relogin with existing real HTTP/PG stale-token semantics. LX01 A/X-only evidence does not invent an independent C/D pair. |
|3 partially supported LX: LX06/08/10 | Existing consumed native replay/current-scope/exclusion results plus real PG concurrency, USER-token403 and populated preservation/outage tests support separate intrinsic guarantees. Exact native-only race/bearer/outage variants are NOT_RUN; auditor decides sufficiency, without another research wave. |
|LX07 | OPEN. Valid unused copied-proof first-presenter/cross-actor outcome is not established by HMAC/TTL/current-role or consumed409. No new defense or architecture verdict is claimed. |

Only three residual decisions remain, detailed in [blockers](REMAINING_BLOCKERS.md): LX07 and surviving EC03/EC06 authorization obligations; unavailable independent ordinary pair; explicit auditor disposition of existing HTTP/PG evidence versus retained native-only method clauses. No new accounts/mobile devices, protocols or forced shared-VDS outage are requested. Seven exclusively abandoned custom-device clauses remain SUPERSEDED_BY_OPTION_B, not whole EC PASS. EC01/02/04/05/07 documentary corrections remain preserved; EC03/06 remain OPEN where applicable.

Android/iOS are NOT_RUN in this selected Desktop run, never support PASS. Historical code22/25, strict10/25, full native acceptance0/12, EC documentary5/7, closed0/7 and achieved_level=null are preserved pending proper independent decisions.

## Runtime, incident and final exact revision

Runtime HEAD `d97f50bc55983cc4a0b9b550b085974f2a1c5cba`, TREE `7a2bc815b300912f579b441f1b4b0dbbd55ba162`, image `sha256:07ce5019aa8fac7e6ad3492ae49ed13dfff521418e3a6aee45e3c46d30727954`, attested2026-12-03T21:54:14Z. Tracked archive SHA256 `3c4f54de976286eda61bc9dbc385ac62d76e8889ece27ae2934733ad6e0205e4`. Final publication adds evidence/docs and two Node fixtures only; production source equals runtime.

First cutover stopped at backup because accumulated Docker images/cache plus this build exhausted the20GB host disk; PostgreSQL checkpoint entered a recovery loop. After stopping writers, chief removed recreatable build cache and exactly three unused older source-image tags, retaining all DB/volumes/backups/current/rollback images. PostgreSQL completed WAL recovery;5.4GB free. No resetwal/restore/schema/bootstrap/env/research-expiry change. Second cutover made a new private backup and confirmed85 table rowsets identical immediately before/after under stopped writers; all3 services Running/restarts0/source hashes PASS. This does not invent a pre-incident logical snapshot comparison. Incident details are in the new native evidence; failure is not counted PASS.

Final HEAD/TREE and actual exact-head CI are recorded in [one new PR119 receipt](https://github.com/Burn2288/FLOW-BRIDGE-GEN/pull/119#issuecomment-7393385254), avoiding self-referential commit hashes. Mandatory CI runs for this changed-source final revision; no failed/pending check is credited. Prior receipt remains unchanged.

## Progress and stop

Task-specific weighting:30% ordinary UX +40% individualized qualification +20% exact blockers +10% final report/publication. Minimal execution is100% only after final publication/CI, independent of overall product readiness. Remaining guarantees above prevent an artificial full-product READY declaration.

S1=100% assigned logout source; S2=100% assigned LX inventory; S3/S4/S5 not activated for this small remainder. Chief completed25-row review, native/VDS/integration/publication. All streams idle, active0/5, subagents0, new AI sessions0, DeepSeek IDLE; old1 read-only. No repeat architecture operation, main/frozen PR118 change, merge, next package, STANDARD/HIGH_PRODUCTION, real financial/paid-generation/mass operation. Stop after this handoff for Chief Auditor decision.
