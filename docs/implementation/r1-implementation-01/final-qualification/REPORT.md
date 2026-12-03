# Final functional qualification — unified engineering handoff

`[Burn2288 #8 | MASTER #25 | AD-02] — R1-FUNCTIONAL-FINAL-QUALIFICATION-01 — FUNCTIONAL_TEST`.

**PARTIAL_WITH_EXPLICIT_FUNCTIONAL_BLOCKERS. Engineering estimate75%; no achieved FUNCTIONAL_TEST or artificial final-audit readiness.** Previous PASS_FOR_INLINE_DESKTOP_IMPLEMENTED_SCOPE is preserved. The new UI defect is fixed and qualified; retained LX/independent-actor guarantees below remain open.

Authority: [final owner order](../sources/OWNER_FUNCTIONAL_FINAL_QUALIFICATION_01.md), [subsequent Desktop-only/A-X/proof-transfer decisions](../sources/OWNER_DESKTOP_ONLY_QUALIFICATION.md). Accepted custom-device-only exclusions are SUPERSEDED_BY_OPTION_B, not whole EC PASS. No new enrollment/device/recovery/auth protocol or blocked-review rerouting.

## Exact checkpoint and publication

BASE HEAD `ec90cd044df95fc070eb64ffe8eab1f484a1ba7b`, TREE `20d0b7064531d8bfc5afbbab1299cbe9e1831a81`; accepted BASE CI102/102 checks and90/90 runs were not manually rerun.

Runtime HEAD `72d9a388cdfe3433d1f0b0d2bada3d9dd7465857`, TREE `71a5335dc26395545dcb7c6b85bd8191b9b2563b`, image `sha256:6b7ea58927469da74998b7d788e49719812484dd6cd9269d9df048513aff672c`, attested2026-12-03T20:47:24Z. Archive SHA256 `270c7a12a2699dde2af9e17dba096a5a1240382914fc5bf9aeb3752325de03c2`.

Necessary release cutover retained private backup and identical85 table rowsets under stopped writers; configuration bytes preserved, no migration/bootstrap/research-expiry change. Bot/worker/miniapp Running/restarts0/source hashes PASS; unprivileged import PASS. This is release qualification, not a repeated infrastructure study.

Final publication includes subsequent evidence/register/owner-clarification only. Chief verifies unchanged production bytes against runtime. Final exact HEAD/TREE and actual CI result are in [one PR119 receipt](https://github.com/Burn2288/FLOW-BRIDGE-GEN/pull/119#issuecomment-7391746945), avoiding self-referential commit hashes. No failed/pending check is counted successful. Current source change receives mandatory CI on its final HEAD.

## Delivered UI correction and verification

USER confirmed401/admission denial now updates global status, clears its session/private cache and prevents late responses restoring data. ADMIN confirmed denial also clears profile/query/confirmation fields. Network/503/local validation and operation-only REPORT_BANNED/PROTECTED_OWNER restrictions are not global session revokes; opposite scope stays independent. No session monitor, protocol/schema or CSS/HTML change.

S1 source `6be22cf2048ba5b50163c0b788e8b97c4648407c`:25 focused browser cases plus six existing UI suites PASS;114 protected hashes PASS. Chief repeated25 focused cases. Integration found four old VM fetch stubs lacked standard Response methods; they now use native Fetch Response, original financial/referral/race/denial assertions retained, and USER-token preservation on ADMIN-only refusal explicitly checked. Chief Node4/4 PASS. The focused case is included in existing R1 CI.

S2 source `4a073fdf83da06c35f346aaf7d2180853ba7492e`: bounded existing LX inventory. S5 source `3b1d76a026a3174c0200f6b016d31bfd315c1266`:25 exact criterion rows/27 dependencies and accepted specific custom-device exclusions. Chief reconciled both with later direct owner client/actor facts. Source validation is not a substitute for missing functional evidence.

## Real current-runtime observations

[Native UI evidence](NATIVE_UI_STATE.json), [native-derived HTTPS negatives](NATIVE_DERIVED_NEGATIVES.json), [LX matrix](LX_EVIDENCE_MATRIX.json).

- Telegram Desktop7.4.7 X loaded its own USER profile. An operator fixture expired only its matched live session; the next profile request removed connected and own ID and showed legitimate re-entry guidance. One supported inline relaunch restored USER. This is controlled expiry, not natural TTL or logout.
- Temporary ADMIN X loaded a real own profile/query. After existing-domain CAS/audit revoke, another protected lookup removed ADMIN connected, query and profile; denial visible. USER reopened connected through its independent pilot admission.
- After actual pilot revoke, next USER profile request removed connected and own ID and showed check-access-in-bot. The original stale-connected defect is no longer reproduced. Old Telegram Studio callback also showed private-pilot access restriction.
- Temporary X ADMIN/pilot rights are both inactive again; protected A and audit/data retained. Prior accepted A/menu/first/repeat/MP4/Back observations are reused where applicable, not re-executed merely to fill a new report. X remains one physical actor.
- With explicit owner approval, exactly one own native initData payload was handled privately. Server confirmed it already had a live own session. Two post-consumption replays409/409; native-derived ID/signature/auth_date/fixture-other-bot-hash changes401; ordinary native proof to ADMIN and wrong scope/origin403. The same unchanged proof after its actual auth_date TTL gave401. No response token/profile, raw proof, private ID or screenshots published. This does not test fresh-proof race or cross-actor first presenter.
- Actual ordinary desktop browser: USER profile stayed empty with Telegram-entry guidance; ADMIN roster empty/lookup-review disabled and sign-in-again guidance. Both live origins anonymous GET session401. This is real browser observation, not a synthetic SDK or mobile-client claim.

Automatic approval review initially rejected raw proof export; the command did not execute and no workaround was used. The owner then explicitly approved the exact private destination/data/test scope; the same reviewed command succeeded. That transfer block is resolved, not listed as an unresolved functional blocker.

## Matrix, counters and remaining scope

[FINAL_ACCEPTANCE_MATRIX](FINAL_ACCEPTANCE_MATRIX.json) retains all25 IDs, exact original/effective criteria and27 dependencies. Existing evidence snapshots keep their exact BASE/runtime provenance; new evidence is attached separately. [Current inputs](CURRENT_RUN_INPUTS.json) records owner Desktop-only execution and only A/X availability.

Android NOT_RUN_BY_OWNER_DECISION; no further access request and no support PASS inferred from shared URLs. iOS unconfirmed/not tested. Current-run Desktop scope is an explicit subsequent owner instruction, not a silent edit of frozen clauses.

Historical code22/25, strict10/25, full native acceptance0/12, documentary EC5/7, closed EC0/7 and old81/81 remain separate from new engineering observations. R1-02.02's inline sub-scope is implemented/accepted, but its full forwarded-proof criterion remains incomplete, so no whole-criterion PASS is manufactured. achieved_level remains null until both independent audits and separately authorized actual merge.

[Exact remaining blockers](REMAINING_BLOCKERS.md): LX07 before-first-consumption presenter guarantee, unavailable independent ordinary C/D pair, full native logout/old-data flow, remaining native token/race/outage/isolation coverage and final independent audit gate. Real signature/replay/role checks do not substitute for first-presenter proof. No new architecture is proposed to make a document green.

## Progress and stop

Current task estimate75/100: UI15/15, retained LX10/25, real participants10/20, current owner-approved Desktop client20/20, integration20/20 conditional on final checks/publication. Unperformed cases are not credited for having a documented blocker. This is a new task's scale, not a revision of historical acceptance.

S1=100% assigned UI source plus current native denial checks; S2=100% assigned inventory (LX functionality remains partial); S3 direction=50% because ordinary pair unavailable; S4 direction=100% current Desktop scope only, not Android PASS; S5=100% artifact/reconciliation work, final CI in the live receipt. S1/S2/S5 worked in their existing chats; S3/S4 were not artificially started. All streams idle, active0/5, subagents0; Stream2 old1 read-only, DeepSeek idle.

Main/frozen PR118 unchanged; no merge/next package/STANDARD/HIGH_PRODUCTION, real financial/paid-generation/mass operation or research renewal. After this unified handoff stop for the Chief Auditor's decision. No additional device access or repeated A/X private data request is pending.
