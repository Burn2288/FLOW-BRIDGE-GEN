# S5 — readiness levels and minimal remaining plan

`[Burn2288 #8 | MASTER #25 | AD-02] — R1-FUNCTIONAL-SCOPE-REALIGNMENT-01 — FUNCTIONAL_TEST`.

**PROPOSAL_ONLY.** Owner's latest assignment authorizes analytical realignment,
not another full correction wave, protocol implementation or product acceptance.
BASE `26b476c2b255717410e4f220e7d977764878ed46`, TREE
`be0de1a511c7e1dc9b0ede03aa7b10afaf880b91`. Chief owns register/tasklist/integration;
this document changes none of them. Historical81/81 is preserved in its original
scope/revisions; it neither becomes acceptance of these25 new children nor is reset.

## Sources and actual accounting

- [COMPLETION_LEVELS](../../../planning/COMPLETION_LEVELS.md), level table,
  §Выполнение и интеграция and §Реестр и промты: three levels, exact-candidate
  independent audits, owner-authorized main merge, implementation versus completed level.
- [AGENTS](../../../../AGENTS.md), current correction/native and26.11 rules;
  [CONTRIBUTING](../../../../CONTRIBUTING.md) §Действующий облачный порядок:
  FUNCTIONAL_TEST scope and two global audits; latest analytical task is narrower.
- Frozen [ROADMAP](../../../planning/ftl1-manual-acceptance-r1/ROADMAP.md),
  R1-02/03/04/05/07 children; [FIRST_IMPLEMENTATION_BATCH](../../../planning/ftl1-manual-acceptance-r1/FIRST_IMPLEMENTATION_BATCH.md)
  §Критерии промежуточного выхода / §Контроль первого пакета:25 children,27 edges.
- Frozen [ACCEPTANCE](../../../planning/ftl1-manual-acceptance-r1/ACCEPTANCE.md)
  AC02/03/04/05/07, AT-AUTH/ROLE/UI/RECOVERY and
  [LAUNCH_EXPERIMENT](../../../planning/ftl1-manual-acceptance-r1/LAUNCH_EXPERIMENT.md)
  LX01–LX12: full mandatory criteria stay; this proposal does not weaken them.
- [EXECUTION_REGISTER](../EXECUTION_REGISTER.json), tasks/counts/native_closure;
  [WAVE02 report](../wave02/REPORT.md) §10/13: partial A/Desktop research evidence,
  ordinary product launch gate and native0/12. Accepted API139 correction remains.
- [Correction report](../wave03/correction-r1/REPORT.md) §1/6 and
  [EC matrix](../wave03/correction-r1/ec-closure-matrix.json): documentary5/7
  (EC01/02/04/05/07), auditor-closed0/7; EC03/06 remain unresolved/platform-blocked.
  Intermediate contract/model/CI successes are not functional level acceptance.

At BASE: **code22/25; strict isolated10/25; native0/12;
EC documentary5/7; EC closed0/7**. All12 LX and16 EN scenarios remain NOT_RUN.
A correction's old PASS_FOR_CORRECTION_SCOPE concerns that accepted API139 slice,
not seven EC closure decisions, two new R1 global audits or final product acceptance.
No live CI/auditor/merge lookup is performed by this source-only analysis.

## Three-level mapping proposal

| target_level | Required result | Current new-package evidence / achieved_level |
|---|---|---|
| FUNCTIONAL_TEST | Runnable demo with minimum meaningful functional checks; required frozen scenarios, current auth/authority, isolation, finances and preservation; record limitations | Partial engineering evidence above. New25 achieved_level=null until actual criteria + two independent global audits + required checks + separately authorized main merge. |
| STANDARD | Accepted FUNCTIONAL_TEST plus small-operation readiness, ordinary failure handling, basic recovery/security and bounded user validation | NOT_ASSESSED for this new scope; not authorized by this assignment. Achieved only after its own satisfied criteria, two independent same-candidate audits and main merge. No automatic promotion from FT. |
| HIGH_PRODUCTION | Accepted STANDARD plus justified deeper concurrency/security/resilience/performance/operational work | NOT_ASSESSED / out of active scope. Same formal evidence/approval gate recommended; not selected or implied by this analysis. |

An existing historical achieved level remains attached to its accepted task/scope;
new proposals and descendants cannot erase it or inherit it without evidence.
The current target is FUNCTIONAL_TEST only. Do not silently downgrade frozen
obligations to STANDARD, or demand every speculative HIGH_PRODUCTION test for FT.
An immediate critical risk is always an FT blocker, whatever its document label.

## Seven readiness fields — proposed semantics, no new registry

Use existing task identifiers; chief can attach one assessment per task/level in
its existing register. No parallel completion service or audit framework is needed.

| Field | Proposed value / evidence rule |
|---|---|
| target_level | FUNCTIONAL_TEST now; STANDARD/HIGH_PRODUCTION only with their separately authorized scope. A target is not an achievement. |
| achieved_level | Highest formally accepted level for that exact task/scope; null for these new25 with cited incomplete gates. Map to existing completed_level; never set from code PASS, CI, documentary readiness or an individual correction audit. |
| implementation_status | Existing PASS maps to IMPLEMENTED_CODE_VERIFIED; IMPLEMENTED_PENDING_TEST and BLOCKED retain their meaning. Keep original status as provenance; do not convert it into accepted/DONE. |
| verification_status | Scoped evidence object: code, isolated, native, CI, each with status, tested HEAD/TREE and evidence refs. Preserve original strict acceptance_status as isolated-only; missing/native NOT_RUN remains explicit. Different revision/class results never collapse into one PASS. |
| audit_1 | Independent global audit receipt: status, level, scope, audited HEAD/TREE, reference and independence. For this assessment NOT_PROVEN until a matching receipt is available; no invented auditor identity or imported slice verdict. |
| audit_2 | A second independent global receipt on the same candidate HEAD/TREE/level/scope; NOT_PROVEN until evidenced. Another stream's self-test or the first auditor rerun is not independence. |
| merge_status | For this source-only assessment SOURCE_REPORTED_NOT_MERGED_FOR_R1; live main/PR state NOT_VERIFIED_HERE. Later require authorized main merge receipt/SHA and inclusion/tree verification. PR119/source-branch integration alone is not main merge. |

For FT and STANDARD, promote achieved_level only when all required criteria and
predecessors are proven, both independent global audits PASS the same final
HEAD/TREE for that level/scope, mandatory checks pass, owner separately authorizes
merge and actual main merge is verified. Record merge commit versus audited source
commit separately; a changed final tree requires reconciliation/re-audit, not ancestry
alone. Later changes retain historical receipts, but do not inherit their PASS.
Unknown audit/merge data means NOT_PROVEN/NOT_VERIFIED, not a claim that no receipt
could exist elsewhere. This assignment supplies no current global audit receipts.

## All25 tasks /27 incoming edges — mapping and minimal gap

Every row target_level=FUNCTIONAL_TEST and proposed new-scope achieved_level=null.
Code/isolated below are verbatim BASE snapshots. Audit1/2 and merge are package
receipts shared only when their actual coverage includes the row; currently not
proven here. No row or predecessor is removed to improve a percentage.

| Child | Mandatory predecessors | Code snapshot | Strict isolated snapshot | Minimal remaining evidence/action |
|---|---|---|---|---|
| R1-02.01 | R1-01.05 | IMPLEMENTED_PENDING_TEST | BLOCKED | Approved minimal launch protocol/client inputs; preserve LX12 plan, do not repeat completed research. |
| R1-02.02 | R1-02.01 | BLOCKED | BLOCKED | Qualified signed one-tap user/admin product launch and copied-proof/first-presenter boundary; research control is not acceptance. |
| R1-02.03 | R1-02.02 | PASS | BLOCKED | Native scoped expiry/logout/revoke coverage; preserve API03 cleanup and existing isolated proof. |
| R1-02.04 | R1-02.03 | PASS | BLOCKED | Real trusted onboarding/admission/consent without mandatory command or invented identity. |
| R1-02.05 | R1-02.04 | IMPLEMENTED_PENDING_TEST | BLOCKED | Native negative LX05–11 and honest launch verdict; no acceptance before mandatory predecessors. |
| R1-03.01 | R1-01.05 | PASS | PASS | Retain roster/additive isolated evidence; final scoped runtime/native/global receipt only where still missing. |
| R1-03.02 | R1-03.01 | PASS | PASS | Retain protected-owner/bootstrap evidence; no bootstrap rerun for accounting. |
| R1-03.03 | R1-03.02 | PASS | PASS | Retain current-authority/fail-closed evidence; real remaining outage/legacy-path gaps on final candidate. |
| R1-03.04 | R1-03.03 | PASS | PASS | Real B revoke/stale-session controls and current authority; API06/API139 correction preserved. |
| R1-03.05 | R1-03.04 | PASS | PASS | Reuse upgrade/restart/owner concurrency evidence with its SHA; final candidate delta only. |
| R1-04.01 | R1-03.05 | PASS | PASS | Reuse approved import separation/idempotency; no repeat import or fictitious pilot. |
| R1-04.02 | R1-04.01 | PASS | PASS | Real approved pilot CRUD/admission trial if missing; preserve actor/audit and isolated checks. |
| R1-04.03 | R1-04.02 | PASS | PASS | Keep no-env-resurrection proof; only actual remaining final-candidate reader/restart delta. |
| R1-04.04 | R1-04.03 | PASS | PASS | Real authorized list/search/error interaction; do not turn prepared shell into live evidence. |
| R1-04.05 | R1-04.04 | PASS | PASS | Actual C exclusion/two-client stale denial with data preservation and D isolation. |
| R1-05.01 | R1-02.05,R1-03.05 | PASS | BLOCKED | Native exact menu/Back smoke after launch and authority predecessors. |
| R1-05.02 | R1-05.01 | PASS | BLOCKED | Reuse approved asset identity; verify actual screen only if current evidence missing. |
| R1-05.03 | R1-05.02 | PASS | BLOCKED | Required supported styles/text fallback on approved client coverage; no speculative client expansion. |
| R1-05.04 | R1-05.03 | PASS | BLOCKED | Persistent1/2 labels/current revoke plus qualified product reply launch; keep research separate. |
| R1-05.05 | R1-05.04 | PASS | BLOCKED | Required parent/page/GIF-text/stale-control native transitions, no duplicate full research wave. |
| R1-07.01 | R1-02.05,R1-03.05 | PASS | BLOCKED | Reuse shared tokens/component evidence; final actual required states only. |
| R1-07.02 | R1-07.01 | PASS | BLOCKED | Real correct user/admin origins/scopes/own identity; no user→admin trust shortcut. |
| R1-07.03 | R1-07.02 | PASS | BLOCKED | Authenticated admin home/real states; no fake metrics; authority denial remains. |
| R1-07.04 | R1-07.03 | PASS | BLOCKED | Authenticated user routes/four studios/nested library reachability, within this shell scope. |
| R1-07.05 | R1-07.04 | PASS | BLOCKED | Required320/360/390/430/Desktop, focus/Back/safe-area gaps; reuse valid prior anonymous evidence only for its actual scope. |

Graph unchanged: R1-01.05→R1-02.01 and R1-03.01; each parent .01→.02→.03→.04→.05;
R1-03.05→R1-04.01; both R1-02.05 and R1-03.05→R1-05.01 and R1-07.01.
Thus20 sequential edges +5 inter-parent edges +2 external document edges =27.
R1-03 isolated PASS does not wait on launch; R1-05/07 acceptance still does.
Other R1 parents/next package are not added through this analytical assignment.

## Minimal remaining plan, without full-wave repetition

1. Chief adopts the accounting proposal and reconciles the actual FT obligations
   against frozen AC02/03/04/05/07 and critical risk. EC documentary5/7 is a
   preparation metric, not5 accepted features. EC closed remains0/7.
2. Record EC03/06 unresolved/platform-blocked and identify the precise missing
   current-auth/session/cutover judgment relevant to FT. Do not resend or route the
   blocked architecture task through another chat/service/DeepSeek. This analysis
   neither designs it nor grants implementation. Already prepared EC01/02/04/05/07
   need no full repeat. A new review/owner scope decision must precede dependent work.
3. Keep independent implemented authority/admission/navigation/shell evidence and
   its SHA. After appropriate authorization, resolve only genuine FT blockers and
   verify changed seams/actual missing scenarios. Critical signed identity,
   first-presenter/forwarding, scope/isolation, current revoke, finance/data retention
   cannot be deferred simply to avoid a blocked row. Design complexity beyond those
   guarantees is not automatically a new FT requirement.
4. On an authorized reviewed implementation candidate, execute only missing required
   actor/client/LX/UI scenarios and affected regressions, with honest BLOCKED results
   for absent inputs. Existing A/Desktop controls, PG, anonymous UI, CI and historical
   qualification remain reusable only within their proven scope/revision. Do not
   automatically turn every proposed72-cell or production-hardening study into a new
   FT gate; equally do not discard frozen Desktop/Android/iOS-if-available obligations.
5. Assemble one final candidate, apply mandatory checks, obtain two independent
   global audits and separate owner main-merge authorization; verify actual merge.
   Only then fill achieved_level/completed_level. STANDARD/HIGH_PRODUCTION retain
   explicit deferred items and criteria; neither level is executed or declared now.

## Evidence, unknowns and validation of this document

Known: exact BASE snapshots and source-backed gaps above; historical81/81 retained;
current code/strict/native/EC metrics unchanged. Unknown/not proven here: complete
new R1 global audit1/2 receipts, live main-merge state, accepted EC03/06 resolution,
new authorized protocol and actual missing actor/client executions. Empty fields do
not mean absent implementation; engineering scope acceptance does not fill them.

Source consistency only: compare25 IDs/deps/statuses to EXECUTION_REGISTER, count27
edges and EC5 documentary/0 closed, check local links and owned single-file diff.
No tests/code, full CI, infrastructure/native/PG study or qualification rerun is
introduced. Protocol, frozen files, shared register, runtime eafb0a6 and research
expiry remain unchanged; no automatic renewal. Final source HEAD/TREE and publication
proof are recorded in this chat after commit, not embedded self-referentially here.
