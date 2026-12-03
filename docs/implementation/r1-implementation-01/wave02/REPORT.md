# SWARM EXECUTION WAVE 02 — integrated engineering checkpoint

`[Burn2288 #8 | MASTER #25 | AD-02] — R1 native closure — FUNCTIONAL_TEST`.

## 1. Status and authority

WAVE02 delivered concrete application/test changes from all five existing cloud
streams, each on an isolated branch with verified publication. Subagents0, new
chats0. [Owner order](../sources/OWNER_SWARM_WAVE02_ORDER.md) follows the accepted
context-recovery checkpoint98a2f24; acceptance of recovery is not product acceptance.

This file is the integration/pre-CI snapshot. The single
[final checkpoint receipt](https://github.com/Burn2288/FLOW-BRIDGE-GEN/pull/119#issuecomment-7377185094)
records the resulting exact candidate/runtime/evidence SHA/TREE, final CI and any
subsequent test-VDS operations. Pending operations below are not claimed as done.
Current product state remains PARTIAL_WITH_NATIVE_LAUNCH_GATE;
code22/25, strict isolated10/25, native0/12. Final-audit readiness is not assigned.

## 2. Implemented scope

- Reject duplicate session JSON keys/non-JSON constants and preserve empty proof
  fields during canonical signature validation. Six malformed-input cases that
  previously returned201 now fail without consuming the valid proof.
- Persistent reply keyboard, one-time revision2→3 refresh, existing current-role
  labels and honest LAUNCH_GATE retained. No signed reply launch is claimed.
- Admin SDK Back cancels an open review and restores focus without a command;
  in-flight mutations remain guarded. Footer respects dynamic side safe areas.
- Default-disabled expiring named-app transition helper and a one-attempt SDK page.
  It never authenticates, reads/forwards proof, creates a session or assigns rights.
  Chief wired registration; default configuration adds zero routes. No live flags
  or assumed named links are supplied.
- Added real-loopback HTTP/disposable-PG session/admin transition tests, browser
  regressions, safe read-only bot configuration preflight, qualification plan and
  a standalone evidence linter. The linter checks structure, never grants acceptance.

## 3. Five cloud streams and publication

All changes started at HEAD98a2f243959851557d2b1b209da95f21baae2415,
TREEf7570af4dff9334ca4fef32a29e52357ff03160b. Source commits were fetched locally,
reviewed for ownership boundaries and cherry-picked; no PR/main merge performed.

| Stream / isolated branch | Published source HEAD | Source TREE | Concrete result |
|---|---|---|---|
| S1 work/burn2288/r1-wave02-s1 | 0ab9fcd64c18a1d47bf0a1057fa2f9ae7c52d491 | 30d9a08c5e746ac06881fb66a407e9f4ab928d82 | Launch decision19fd473 plus default-disabled helper/tests |
| S2 work/burn2288/r1-wave02-s2 | 2649eb8c86e26a04c70905dd0798d21073c38bee | 4e8864085d533b3bdcc3c99fd4338734f0236d72 | Session validation fixes and25 functional cases |
| S3 work/burn2288/r1-wave02-s3 | 46aca2cbe413f9b4ef6aa7e550a564a68377224f | c2b701ae8d1023cb699659e1782b7851433d8be1 | Four ADMIN/pilot/session transition cases |
| S4 work/burn2288/r1-wave02-s4 | 3c48a426acd9b8b2ce5e31f9223267eae3fb29e9 | cbbdcc5c58eb7fb7c5189d5962cc1a1e6da54a0e | Persistence, safe areas, admin Back, browser tests |
| S5 work/burn2288/r1-wave02-s5 | f37883d9531a4f744c6fd098bcdd4b20f4455eea | ff1f7d9f4b0eda164e7b0652bad8dc787c4308ca |25-task/LX12 plan and evidence checker/tests |

Each cloud stream completed100% of its assigned implementation/preparation scope.
This does not mean100% of its product requirements. Active cloud assignments0/5
at integration; all5 remain available. Native/account/VDS actions were chief-only.
Ordinary cloud git push worked; read-only capability was not misreported as development.
The app's follow-up tool rejects messages while a destination turn is active with
`turn already active`; initial dispatch, read/wait and follow-up to idle S1 worked.
The two rejected live clarifications were not claimed as delivered.

## 4. Requirement boundaries

| Requirement | Delivered evidence | Still open |
|---|---|---|
| R1-02 sessions | Ambiguous-input fixes; same-proof concurrency, onboarding/consent rollback, expiry/logout | Signed product reply launch, independent first-presenter binding/LX07, real C/D |
| R1-03/04 authority | Accepted API06/API139 retained; independent ADMIN/pilot transition tests | Real B revoke, C exclusion, stale native controls/outage and data preservation |
| R1-05 Telegram UX | Persistent keyboard and revision refresh; current authority/gate regressions | Full native actor/client coverage and signed one-click entry |
| R1-07 shells | Review Back/focus and dynamic footer safe areas; both shells at five widths | Actual native review/client/safe-area coverage after qualified launch |
| Launch preparation | Decision matrix, exact operator parameters and disabled bounded helper | Native validation of supplied named links, prompts/action count, target signed session and LX07 |
| Evidence |25-task/LX12 plan, redacted result schema and promotion rejection tests | Independently reviewed runtime/native artifacts and package acceptance |

## 5. All25 child tasks

Original task records, criteria, dependencies and status counts are unchanged.
The table below is copied from the authoritative execution register at integration.
PASS means the previously established isolated scope, not a new native/auditor verdict.

| Task | Code | Strict isolated |
|---|---|---|

| R1-02.01 | IMPLEMENTED_PENDING_TEST | BLOCKED |
| R1-02.02 | BLOCKED | BLOCKED |
| R1-02.03 | PASS | BLOCKED |
| R1-02.04 | PASS | BLOCKED |
| R1-02.05 | IMPLEMENTED_PENDING_TEST | BLOCKED |
| R1-03.01 | PASS | PASS |
| R1-03.02 | PASS | PASS |
| R1-03.03 | PASS | PASS |
| R1-03.04 | PASS | PASS |
| R1-03.05 | PASS | PASS |
| R1-04.01 | PASS | PASS |
| R1-04.02 | PASS | PASS |
| R1-04.03 | PASS | PASS |
| R1-04.04 | PASS | PASS |
| R1-04.05 | PASS | PASS |
| R1-05.01 | PASS | BLOCKED |
| R1-05.02 | PASS | BLOCKED |
| R1-05.03 | PASS | BLOCKED |
| R1-05.04 | PASS | BLOCKED |
| R1-05.05 | PASS | BLOCKED |
| R1-07.01 | PASS | BLOCKED |
| R1-07.02 | PASS | BLOCKED |
| R1-07.03 | PASS | BLOCKED |
| R1-07.04 | PASS | BLOCKED |
| R1-07.05 | PASS | BLOCKED |

## 6. Revisions

Reviewed baseline98a2f24/f7570af is the previous accepted recovery revision.
Local integration uses work/burn2288/r1-vds-local; remote target remains existing
dev/r1-implementation-01 / Draft PR119. The final receipt above records exact
resulting Git HEAD/TREE without a self-referencing hash inside this file.
Frozen PR1187109847/feff76b and historical main2f57ef2/022df97 remain unchanged.
Local maina889d83 is deliberately not advanced under the owner's no-main-change rule.

## 7. Deployed runtime at this snapshot

Before any WAVE02 cutover, the existing runtime remains
HEAD271fbfbc6fb312fac245b3fd4c859096b86cd0c2,
TREE8fd82be40a9de7651467cc097ddaebb1f2ad0270. WAVE02 is not yet deployed at this
pre-CI snapshot. Any later deployment must be separately recorded in the final
receipt with image/source attestation, preservation and health results.
Do not treat the five source branches or this documentation as runtime evidence.

## 8. Evidence revision

Tracked WAVE02 artifacts belong to this report's Git revision. Source test reports
identify their separate source commits above; chief's integrated checks are below.
The final receipt provides exact evidence HEAD/TREE and separately labels subsequent
live observations. No private UI screenshots, proofs, identities, tokens or config
are committed. Existing untracked owner diagnostic is preserved and excluded.

## 9. CI and integrated local verification

Historical98a2f24 CI102/102 is not transferred to the new candidate. Shared R1
workflow now explicitly includes all new session/admin/helper/evidence/preflight
Python tests and both new JavaScript suites. Chief integrated browser reruns:92 WAVE02 checks and153 existing shell assertions
PASS on local Chrome with synthetic intercepted requests; artifacts stay outside Git.
The first existing-shell attempt stopped before launch because its default Linux
output path was not writable on Windows; the supported artifact-directory option
resolved it. No test/permission guard was bypassed. Final exact-head CI is pending here;
The first integrated3133692 CI exposed older PG/navigation expectations that still
required non-persistent keyboards. Those assertions are corrected to require the
approved persistence for owner/tester and preserve all gate/no-bearer checks;
no runtime guard is weakened. Failed3133692 runs remain historical failures.
its completed result is recorded in the linked final receipt.

Chief integration checks:102 Python tests +24 subtests PASS over transition,
Telegram navigation, observer, preflight and evidence modules; Node VM24 PASS;
two additional actual-app transition integration cases PASS; separate integrated
session/OpenAPI inventory11 PASS with two existing AppKey
warnings. These are synthetic/loopback checks, not native or CI results.

Source-stream checks (overlapping suites, do not add them into a single total):

| Stream | Exact targeted result | Classification / limitation |
|---|---|---|
| S1 |58 helper;77 helper+observer/session PASS;24 Node PASS | Synthetic loopback/VM, no PG/native |
| S2 |76 PASS,0 skipped | Real disposable PG/HTTP with synthetic signatures |
| S3 |28 PASS,0 skipped | Disposable PG/HTTP/fake Telegram |
| S4 |22 Python;92 new browser;153 existing browser PASS | Synthetic SDK/transport/browser; broader PG attempt had15 setup errors, not PASS |
| S5 |11 unittest PASS | Pure structural evidence tests, no acceptance authority |
| Chief preflight |11 PASS; actual read-only getMe/getChatMenuButton | Safe-output tests plus current configuration categories, no account changes |

## 10. Native and launch configuration

The [safe local preflight](local-config-preflight.json) confirms bot binding,
Main=false, default menu=commands and approved user destination. Named apps cannot
be enumerated with getMe. No BotFather action has been performed by chief/streams. The owner subsequently
reported creation of two Mini Apps; the actual links were then supplied: GEN for user, ADMIN for admin.
The [operator receipt](named-app-registration.json) records them. Native validation
is still required; no acceptance follows from registration.
Existing actual inline A sessions for both panels remain a control result from
[recovery evidence](../vds/evidence/native-closure/native-controls-20261203.json).
They do not close reply one-click or multi-user LX cases.

[LAUNCH_DECISION](LAUNCH_DECISION.md) recommends testing two named destinations.
[TRANSITION_EXPERIMENT](TRANSITION_EXPERIMENT.md) is now wired by chief but remains
disabled. Its source report's NOT_INTEGRATED describes the source handoff; current
integration does not enable it. At this integration snapshot live flags are absent. The exact deployed candidate
may subsequently be enabled for a bounded owner-only research trial; the final
receipt records the actual config/expiry and observations.
No live transition, new protocol, device enrollment or independent holder binding
is claimed. Per-login approval/device-key options in S2 require separate trust/UX
decisions; plain cookies/nonces do not close LX07.

## 11. Regression and data preservation

Local canonical Git cat-file validation:114/114 protected baseline SHA256 match;
protected working paths and all25 task records/dependencies/statuses unchanged.
Windows archive EOL conversion was not mistaken for canonical Git blob content.

API06 UUID transport, accepted API139 semantics, current server authority,
protected Global_admin, migrations065–067, frozen requirements and historical81/81
remain intact. No migration or destructive data change is introduced. CI and
targeted tests cover session, API inventory, API139 and authority regressions.
Any cutover uses the existing backup/fenced-writer/preservation/ACL procedure;
never repeat owner bootstrap. Real grants, payments and paid generation are off.
S2 tests specifically verify transaction rollback/data snapshots, one onboarding
and no duplicate session/financial effects in disposable schemas; not live VDS proof.

## 12. Owner action and remaining external dependencies

One compact request was sent through Codex for BotFather action: create two named
apps on the existing test bot, proposed flowuser→user origin and flowadmin→admin
origin, then return the actual public links. The owner reports both apps created; a
short follow-up obtained the actual public GEN/ADMIN links, without renewed permission.
The original one-click contract is
preserved; automatic transition, consent/action count and LX07 remain unproven.
If the owner chooses a different UX, that requires an explicit product decision;
this wave does not alter frozen contracts. No elapsed time or missing answer is
treated as confirmation. The actual links and operator confirmation have now been supplied. Live activation
and the native experiment are subsequent chief-only operations, separately recorded
in the final receipt.

Further requirements: actual client versions/actors B/C/D/E when needed; full
revoke/outage/isolation/native UI evidence; all mandatory LX criteria and independent
audit. These are not hidden by successful synthetic tests or cloud publication.

## 13. LX01–LX12 and acceptance

All12 official cases remain NOT_RUN/unaccepted. Research reply probes and inline
A controls are observations, not full case executions. The executable
[qualification plan](QUALIFICATION_PLAN.md) details actors, prerequisites, steps,
negative expectations and safe evidence schema. The linter never promotes status.
Code22/25, strict10/25, native0/12 and ready_for_final_audit=false are preserved.

## 14. Handoff

One integrated final receipt in existing PR119 supersedes this pre-CI snapshot
for completed CI/runtime observations; the five source reports remain supporting
evidence, not five separate acceptance submissions. The chief owns integration,
test-VDS serialization and owner coordination. No main/merge, new package,
STANDARD/HIGH_PRODUCTION, real financial/paid/mass operations or additional
AI chats/subagents occurred. Self-tests are not independent auditor acceptance.
