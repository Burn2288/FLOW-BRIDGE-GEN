# S5 — WAVE04 minimal qualification and accounting proposal

`[Burn2288 #8 | MASTER #25 | AD-02] — R1-FUNCTIONAL-CLOSURE-WAVE04 — FUNCTIONAL_TEST`.

**ALL_FOUR_SOURCE_RECEIPTS_INSPECTED / INTEGRATED_AND_RUNTIME_RECEIPTS_PENDING.** This document is the
only S5-owned file initially. Chief owns integration, shared tests and register.
BASE `e8251403cce7d377638a00a2b7d739ae0cda052b`, TREE
`04472b41f9cb26eeb30ba3f0639dd13b98863576`; remote dev matched before work.
Branch `work/burn2288/r1-wave04-s5`, isolated worktree; previous branches preserved.

## Authority, sources and exact starting boundary

The latest owner WAVE04 instruction accepts PASS_FOR_FUNCTIONAL_SCOPE_REALIGNMENT
and authorizes concrete functional development: S1 roster backend/admin UI,
S3 Telegram home animation, S4 Mini App unavailable/empty states and subtitle;
S2 owns the launch product decision. This corrects the earlier S5 ownership labels.
It supersedes the old analytical stop, not the ban on new auth protocol/enrollment,
frozen changes or product promotion. Latest owner authority permits chief to qualify
and deploy, serialized by chief; S5 has no live runtime task. This plan grants no
implementation permission for the unresolved launch protocol.

Read current [AGENTS](../../../../AGENTS.md),
[MINIMAL_REMAINING_WORK](../scope-realignment/MINIMAL_REMAINING_WORK.md),
[TASKLIST](../scope-realignment/TASKLIST.md),
[FUNCTIONAL_TEST_SCOPE_MATRIX](../scope-realignment/FUNCTIONAL_TEST_SCOPE_MATRIX.json),
frozen [OWNER_REQUIREMENTS](../../../planning/ftl1-manual-acceptance-r1/sources/OWNER_REQUIREMENTS.md)
§1/2/3/4.0/4.1/5 and
[ACCEPTANCE](../../../planning/ftl1-manual-acceptance-r1/ACCEPTANCE.md)
AC02/03/04/05/07 and AT-AUTH/ROLE/UI/RECOVERY.

Baseline:25 task IDs/27 edges, code22/25, strict isolated10/25, native0/12,
achieved_level=null for all new tasks. EC documentary5/7 and auditor-closed0/7
stay separate. Two independent same-candidate global audits and authorized actual
main merge remain prerequisites for achieved_level. Historical81/81 is untouched.

## Source receipt gate — corrected actual assignments

| Stream | Actual assignment | Source HEAD/TREE | S5 qualification state |
|---|---|---|---|
| S1 | Roster backend/admin UI: search/profile/added-by/date/history | HEADcd403ec25724133d3d8369080a9ed9a345e3d96b / TREEa4e298496b01dc58058fadf053ea79a86be757cb | SOURCE_DIFF_AND_36_PYTHON_21_BROWSER_RECEIPT_INSPECTED |
| S2 | Launch product decision; no new protocol implementation | HEADae92bf43d3ac79815f8799980549bbe7d7522f46 / TREE2b2895eedd84b85ae49cbfb03031fa2af6710634 | SOURCE_DECISION_INSPECTED; owner choice not recorded |
| S3 | Telegram home animation and its fallback/navigation | HEAD16eb1e05cb3830aa65e6bb81316d22ce6e676c31 / TREE140558a09a9b34ea41474093838d7d21bfc1378c | SOURCE_DIFF_AND_51_PASS_RECEIPT_INSPECTED |
| S4 | Mini App unavailable versus empty, current states and subtitle handoff | HEAD1a7602f1e8db5fd6ce283979a667ddc913fe98d9 / TREEef15b4f9729bcf6b97d9e8c7262293acd00eaba8 | SOURCE_DIFF_AND_RECEIPT_INSPECTED; no S5 rerun |

S4 source was fetched from its published branch and verified to have exact parent
BASEe8251403. Source changes only `miniapp/frontend/app.js`,
`miniapp/frontend/tests/wave04-miniapp.spec.cjs` and
`docs/implementation/r1-implementation-01/wave04/S4_MINIAPP_REPORT.md`.
[Exact S4 receipt](https://github.com/Burn2288/FLOW-BRIDGE-GEN/blob/1a7602f1e8db5fd6ce283979a667ddc913fe98d9/docs/implementation/r1-implementation-01/wave04/S4_MINIAPP_REPORT.md)
reports **516 assertions PASS** in the new focused browser suite,153 existing shell
assertions and92 existing WAVE02 checks. These are source-stream results, inspected
but not rerun or independently attested by S5; totals overlap and are not added.
Classification: SYNTHETIC_BROWSER_CURRENT_SHELL_NOT_NATIVE_NOT_BACKEND_PROOF.

Actual S4 fix: `renderCatalogue` marks provider-unavailable notices with
`unavailable:true`; `filterStudios` retains them under specific studio filters
instead of falsely reporting empty. Genuine operation rows still filter, true
empty remains empty. The new suite intercepts all requests/SDK/data, sweeps
320/360/390/430/1280, four operation filters, current routes, loading503/401/no-SDK,
Back/focus and zero non-session mutations. Receipt records the targeted assertion
failing against BASE before fix. S5 reviewed source/receipt, not a live reproduction.

S4 did **not** change admin.html/admin.js/backend: S1 owns those files. Subtitle
«Управление и доступ»→«Управление и аналитика» is an exact one-occurrence handoff
for chief to serialize after S1 integration. It is not already implemented by S4
and does not claim analytics exists. S3 alone owns Telegram home animation.

## Final S1 source cross-check

S1 `cd403ec25724133d3d8369080a9ed9a345e3d96b` /
TREE `a4e298496b01dc58058fadf053ea79a86be757cb` was fetched and verified to have
parent exact BASEe8251403. Seven changed files: `miniapp/backend/r1_access.py`,
`miniapp/frontend/admin.html`, `miniapp/frontend/admin.js`, `miniapp/openapi.json`,
`tests/test_wave04_roster.py`, `miniapp/frontend/tests/wave04-roster.spec.cjs` and
[S1_ROSTER_REPORT.md](https://github.com/Burn2288/FLOW-BRIDGE-GEN/blob/cd403ec25724133d3d8369080a9ed9a345e3d96b/docs/implementation/r1-implementation-01/wave04/S1_ROSTER_REPORT.md).

Source inspection confirms two additive read-only endpoints:
`GET /api/v1/admin/roster/lookup` and `GET /api/v1/admin/roster/member`, with
existing account/current-admin guards, exact/closed input validation and R1 envelope
prefix. The old backend `mutate` function AST is identical to BASE. Parsed OpenAPI
adds exactly those two paths; all old paths and the remainder of the document are
semantically identical. Existing API04/API07 numeric/closed DTO and API06/API139
mutation semantics are not replaced by username lookup.

Lookup uses latest top-level sender observations from the last5000 **retained**
inbox updates, matched to existing identities; it is not live/global Telegram
search or a durable profile directory. Missing/renamed/removed observations and
ambiguity are explicit; unknown identity does not get created. Names/added-by/date
can be null rather than reconstructed. Membership/legacy history namespaces remain
separate, previous state precedes pagination. Six new Python test definitions
cover these boundaries; their execution is attributed to S1, not S5.

Admin UI shows a discovered profile and explicit numeric-ID selection before the
existing review/reason/final confirmation. Stale lookup/history/context changes
are guarded; rendering uses textContent, revoke clears data. Known retained-profile
coverage is a material limitation for full A04/A07/A09/A13 acceptance, not hidden
by a search button. Chief owns any remaining sufficiency assessment.

S1 final source receipt: **36 Python PASS**,0 failures/skips,2 existing AppKey
warnings; **21 new browser assertions PASS**,**153 existing shell assertions PASS**.
Python classification: REAL_LOOPBACK_HTTP_DISPOSABLE_PG_SYNTHETIC_ACTORS. Browser:
SYNTHETIC_BROWSER_SDK_TRANSPORT. Earlier overlapping34/9 results are not added.
S5 inspected receipt/source/contracts only; no repeated PG/browser/full tests.
Chief has reviewed and is integrating S1; independently run integrated browser/
contract checks, serialized subtitle and necessary test-VDS qualification remain
**PENDING_ACTUAL_RECEIPTS** here. No integration/runtime success or SHA is invented.

Source boundaries are disjoint: S1 owns roster backend/admin UI; S3 owns Telegram
home; S4 owns user catalogue availability; S2 is documentation-only product options.
S1 leaves old admin subtitle in source, so chief's one-occurrence substitution after
S1 must preserve its new roster DOM. Inspect the final assembled admin contract/UI,
subtitle and applicable shared navigation guards on the actual integration receipt.
This completes source cross-check, not integrated/native/final product qualification.

## S2/S3 source inspection and chief-reported integration checks

Both source Git objects were fetched/inspected with exact parent BASEe8251403;
neither source was checked out or executed by S5.

**S2** changes only
[S2_LAUNCH_PRODUCT_DECISION.md](https://github.com/Burn2288/FLOW-BRIDGE-GEN/blob/ae92bf43d3ac79815f8799980549bbe7d7522f46/docs/implementation/r1-implementation-01/wave04/S2_LAUNCH_PRODUCT_DECISION.md).
It keeps ordinary reply launch blocked/unproven and recommends, for explicit owner
choice only, two inline web_app product entries as the smallest conventional entry
exception. Inline is not reply; first-use prompts count; role/origin/scope/revoke
requirements remain. No recorded owner approval, implementation, EC03/EC06 retry
or device protocol follows. Its BLOCKED_PLATFORM_CONSTRAINT framing concerns the
current unproven ordinary combination, not proof that every mechanism is impossible.
Classification: SOURCE_PRODUCT_OPTIONS / documented platform comparison, not native.

**S3** changes `src/elevenbot/telegram.py`, `tests/test_ui.py`,
`tests/test_wave04_telegram_home.py` and
[S3_TELEGRAM_REPORT.md](https://github.com/Burn2288/FLOW-BRIDGE-GEN/blob/16eb1e05cb3830aa65e6bb81316d22ce6e676c31/docs/implementation/r1-implementation-01/wave04/S3_TELEGRAM_REPORT.md).
Home now passes the existing AGGREGATORS_ANIMATION MP4; child screens remain text,
Back restores animation, repeat home edits the caption rather than uploading again.
Explicit unsupported-style rejection reaches the existing same-handle unstyled
retry with the same media; missing/rejected media stays readable, unknown network
outcome is not retried. Asset bytes/path, menu tree, auth and config are unchanged.
The existing animation-count expectation changes3→4 because /start now renders home;
source review found existing fallback/tree assertions retained.

The original packaged MP4 hash is
`a46188231431e988b3b568c3798f9e2c8b66060a1c849c98b4e323f1233c0162`.
S5 verified the source blob matches that value and BASE; this is asset provenance,
not native playback. Source receipt reports **51 PASS,0 fail/error/skip** across
new home tests and existing UI/navigation coverage using fake Telegram transport
and a guarded disposable PG service for env cases. Earlier failed/setup attempts
remain in the receipt; they are not labelled successful. No source run repeated here.

| Provenance | Actual reported result | Classification / exact revision limit |
|---|---|---|
| S3 source receipt |51 PASS including4 new home tests | Source16eb1e05/TREE140558a; synthetic transport/asset checks plus real isolated PG for env cases; not native |
| S4 source receipt |516 new assertions PASS;153 shell/92 WAVE02 checks separately | Source1a7602f1/TREEef15b4f; intercepted browser/SDK fixtures; not backend/native |
| Chief independent integrated rerun, supplied in this chat |4 new home tests PASS and S4new516 assertions PASS | Chief-executed integrated results, not S5 reruns; home synthetic transport/assets, browser synthetic. Exact tested integration HEAD/TREE not supplied in that message; attach chief's final receipt before exact-candidate signoff |
| S5 | Source/diff/receipt/asset inspection only | No behavior/PG/browser/native/full-CI execution; no count added |

Do not sum overlapping source and chief reruns or transfer source51 to a different
integration SHA. Chief reports S2/S3 integrated and final S1 reviewed/integrating.
All four source receipts are now inspected. Complete integrated cross-source review
after chief provides the exact assembled tested revision and actual receipts. Missing integration identity is an evidence-field dependency, not a
request to repeat successful focused tests. Chief owns register/workflow/subtitle/deploy.

For remaining commits, inspect exact source HEAD/TREE, parent/ancestry, files/diff,
new focused tests and receipts. Check interacting behavior on chief's exact
integration HEAD/TREE only when it exists. Record source, tested integration and
runtime separately. Do not cherry-pick foreign changes into this S5 report-only
branch or edit shared tests without another file assignment. Publication absence
or a pending receipt does not imply an independent stream has stopped.

## Minimal acceptance checks for the changed behavior

| Stream / task mapping | Changed behavior and immediate invariant | Evidence limits / remaining gap |
|---|---|---|
| S1 / R1-03.04, R1-04.02/.04 | Additive guarded lookup/member details, retained observed profile, explicit numeric-ID choice, added-by/date/history and stale-result guards | Source36 Python/21 browser/153 shell receipt inspected; old mutate AST and existing OpenAPI paths unchanged. Retained5000-update profile window and final integrated/native sufficiency remain explicit limits. |
| S2 / R1-02.01–05 | Source decision recommends inline product option only with explicit owner exception; ordinary reply launch remains blocked; preserve signed identity/scope/current authority | Reviewed source is not owner approval, executable launch proof or LX PASS. No blocked architecture repeat. |
| S3 / R1-05.01/.02/.05 | Existing original home MP4 restored, text children/Back, caption edit, same-handle unstyled media retry and unknown-send no-retry | Source51 receipt and chief4-test result recorded separately; new4 tests now cover home. No native/deployed playback inferred. |
| S4 / R1-07.01/.03/.04/.05 | Unavailable notice remains under studio filter; true empty, loading/error/401/no-SDK stay distinct; current routes/focus/Back/widths; subtitle after serialized chief edit | Source516 suite receipt inspected. Synthetic SDK/browser is neither actual backend/native nor full studios/analytics. Subtitle handoff is not an implemented S4 change. |

S1 lookup/enrichment tests must deny unauthorized/non-admin requests and avoid
exposing another actor's private profile/history. Username is display/search data,
not authority. Failed read-only lookup must create no identity/membership/wallet.
Select tests from its actual diff; reuse accepted migration/bootstrap/PG authority
receipts instead of rerunning them for a fresh count.

## Existing useful tests and minimal commands after source arrival

Commands run from the **tested source or chief integration checkout**, not this
report's BASE. Use already installed project dependencies; missing tools/profile
are reported BLOCKED rather than weakening guards or installing a new stack here.
No commands below were executed by S5 during plan preparation.

**S2 launch decision:** source/requirement review completed for ae92bf43; no executable
launch seam or protocol change exists in that source. No auth protocol or routine reply-gate suite is assigned
to S1 under the mistaken ownership. If S3 animation changes role/keyboard handling,
these existing pure selectors are conditional immediate-invariant checks for **S3**:

```sh
python -m pytest -q \
  tests/test_r1_telegram_navigation.py::test_reply_authority_is_fresh_and_fail_closed \
  tests/test_r1_telegram_navigation.py::test_persistent_reply_buttons_keep_launch_gate
```

They preserve denial/current authority, not a new working launch. Do not run live
bot registration/config preflight for a local presentation change.

**S1:** use the published source receipt, not another36-case PG run. The new
focused source files and existing contract file identify the seams for chief's
already planned independent integrated checks:

```sh
python -m pytest -q tests/test_wave04_roster.py tests/test_openapi_viewer.py
node miniapp/frontend/tests/wave04-roster.spec.cjs
```

These are reproducible selectors, not additional S5 executions or instructions
to duplicate completed source checks. Chief chooses only necessary integrated
browser/contract checks for the actual assembled revision. For any necessary PG
execution, retain existing `scripts/disposable_test_db.py` exact cloud profile/
DSN guard and isolated schema cleanup; missing profile is BLOCKED, never a reason
to connect to VDS or weaken guards. Do not repeat accepted bootstrap/migrations.

**S3:** the new focused source module now exists in source16eb1e05 and was already
run independently by chief on its integrated checkout:

```sh
python -m pytest -q tests/test_wave04_telegram_home.py
```

Its4 tests cover asset identity, home/text/Back/no duplicate upload, explicit style
fallback and missing-media/unknown-send behavior. Do not duplicate this completed
chief rerun or source51. Existing welcome/fallback selectors inspected during the
initial plan remain available only if a later concrete change affects onboarding;
S3 leaves welcome photo separate. New source does not need a repeat PG study.

**S4:** reuse the inspected source receipt first. The exact focused command used
by S4, available in its checkout (not this report-only BASE), is:

```sh
node miniapp/frontend/tests/wave04-miniapp.spec.cjs
```

Do not repeat S4's reported516/153/92 source checks merely to reproduce the total.
Chief already reports a successful integrated516 rerun. Run again only if later
changed dependent user files or a concrete failure justify it. It proves
current shell presentation with fixtures, not real API/generation/native support.

After S1 admin integration and chief's serialized subtitle replacement, inspect/run
S1's new `wave04-roster.spec.cjs` assertions plus the smallest relevant existing browser coverage.
If full shell coverage is required for a changed shared DOM/adapter, its command is:

```sh
R1_SCREENSHOTS=/tmp/r1-wave04-s5-screenshots node miniapp/frontend/tests/shell.spec.cjs
```

Do not automatically run overlapping shell and WAVE02 suites. S4 already reports
153/92 for its source; they do not include S1's later admin changes or the subtitle
edit. A focused DOM subtitle assertion may suffice for that one text substitution.
Use installed Playwright and supported CHROMIUM_PATH; report missing tools honestly.

No stale model/enrollment suite or full regression run is added to qualify these
independent UI/roster deltas. Chief runs required CI on the final integrated candidate;
old102 checks are not transferred, and this plan launches no full CI rerun.

## Cross-source check only after receipts

1. Inspect actual new node IDs and coverage, run each changed seam once with its
   immediate invariant. Keep count/status/classification per command; report
   collection/setup failures and skips separately. Overlapping totals are not added.
2. On one integrated candidate, check S1 response enrichment and S1 roster rendering
   agree about field names, null/unknown profiles, added-by/date/history, numeric
   confirmation, pending/materialized targets, loading/403/409/error and no fake success.
3. Check S3 animation/menu transitions retain labels,
   Back/current authority and no duplicate media/control spam. Do not invent a signed
   product launch from a rendered button, existing A/Desktop research or SDK fixture.
4. Expand testing only for a concrete changed shared seam/failure. Missing source or
   cross-source mismatch blocks that qualification, not other independent development.

## Proposed accounting delta for chief — not applied

- Preserve original25 IDs, full criteria and all27 edges. R1-05.01 and R1-07.01
  still require both R1-02.05 and R1-03.05; presentation work cannot remove launch gate.
- Attach source HEAD/TREE, exact changed paths, focused command results, tested
  HEAD/TREE, classification and limitations to affected rows' existing evidence.
  Implementation PASS remains code/engineering only; missing UI criteria stay open
  until actually verified. This plan supplies no new code/native PASS.
- Record verification_status by evidence class: SYNTHETIC_TRANSPORT/BROWSER,
  REAL_ISOLATED_HTTP_PG when actually run, CI only on its own exact SHA, FRESH_NATIVE
  only after permitted real observations. Source inspection is not those tests.
- Keep native0/12, strict10/25 and code22/25 as BASE counts in this handoff. Any later
  proposed count change needs chief's criterion-specific actual evidence; no count
  is raised for a plan, a cosmetic fix or repeated accepted isolated tests.
- Keep target_level=FUNCTIONAL_TEST, achieved_level=null, audit_1/audit_2 and main
  merge unfulfilled for final level. ECdocumentary5/7 and ECclosed0/7 unchanged.
  PASS_FOR_FUNCTIONAL_SCOPE_REALIGNMENT accepts scope analysis, not product closure.

## Actual S5 actions and remaining limitations

Prepared this one report after source/fixture/guard inspection. No product code,
shared tests/register, frozen/main/runtime/auth protocol or dependency was changed.
No S5 behavior tests, PG/browser/native studies or CI runs executed. S1source36
Python/21 browser/153 shell, S3source51, S4source516/153/92 and chief's integrated4/516
are recorded with separate provenance, not S5 executions. Remaining commands are conditional on a genuinely changed seam. Validation here is source consistency,
local links and single-file diff only. No real actor/ID/secret is requested.

Next dependencies: chief's exact final tested integration receipt and actual
serialized subtitle/test-VDS qualification receipts. All S1/S2/S3/S4 sources are
inspected; S2 product choice remains external and unapproved in these sources.
The report does not pre-empt integrated/runtime results or product acceptance. Current plan delivery is complete; functional
qualification remains SOURCE_INSPECTION_COMPLETE / INTEGRATED_RUNTIME_PENDING, not100% or PASS. No external
launch gate prevents independent authorized S1 roster, S3 animation or S4 shell work.
Chief's authorized qualification/deploy is serialized by chief, not prohibited by
this stream's no-runtime-change boundary. No new chats/subagents,
DeepSeek, research renewal, real financial/paid/mass operation or next package.
