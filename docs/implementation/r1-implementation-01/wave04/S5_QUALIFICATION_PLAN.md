# S5 — WAVE04 minimal qualification and accounting proposal

`[Burn2288 #8 | MASTER #25 | AD-02] — R1-FUNCTIONAL-CLOSURE-WAVE04 — FUNCTIONAL_TEST`.

**PLAN_CORRECTED / S4_SOURCE_INSPECTED / CROSS_SOURCE_VALIDATION_PENDING.** This document is the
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
| S1 | Roster backend/admin UI: search/profile/added-by/date/history | NOT_AVAILABLE; chief reports work in progress | WAITING_SOURCE_COMMIT |
| S2 | Launch product decision; no new protocol implementation | NOT_AVAILABLE to S5 | DECISION_DEPENDENCY, no fabricated code test |
| S3 | Telegram home animation and its fallback/navigation | NOT_AVAILABLE; chief reports publication imminent | WAITING_SOURCE_COMMIT |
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

For remaining commits, inspect exact source HEAD/TREE, parent/ancestry, files/diff,
new focused tests and receipts. Check interacting behavior on chief's exact
integration HEAD/TREE only when it exists. Record source, tested integration and
runtime separately. Do not cherry-pick foreign changes into this S5 report-only
branch or edit shared tests without another file assignment. Publication absence
or a pending receipt does not imply an independent stream has stopped.

## Minimal acceptance checks for the changed behavior

| Stream / task mapping | Changed behavior and immediate invariant | Evidence limits / remaining gap |
|---|---|---|
| S1 / R1-03.04, R1-04.02/.04 | Current-DB username resolution, known profile and numeric-ID confirmation, added-by/date/history; unknown/ambiguous/stale lookup must not mutate; preserve API06/API139/CAS/current authority/protected A/pilot separation | Source still pending. Numeric-only lookup and DB audit do not prove UI sufficiency; no synthetic/native acceptance inferred. |
| S2 / R1-02.01–05 | Review ordinary launch product decision separately from research and preserve required signed identity/scope/current authority; no new auth protocol | Product decision is not executable launch proof or LX PASS. Do not repeat blocked architecture work. |
| S3 / R1-05.01/.02/.05 | Agreed existing home animation/asset identity, transport failure fallback with keyboard/Back and current-role labels preserved | Source pending. Existing aggregator animation assertion is not home-animation proof; no asset substitution or native/deployed appearance assumed. |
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

**S2 launch decision:** source/requirement review only until an executable changed
seam is explicitly supplied. No auth protocol or routine reply-gate suite is assigned
to S1 under the mistaken ownership. If S3 animation changes role/keyboard handling,
these existing pure selectors are conditional immediate-invariant checks for **S3**:

```sh
python -m pytest -q \
  tests/test_r1_telegram_navigation.py::test_reply_authority_is_fresh_and_fail_closed \
  tests/test_r1_telegram_navigation.py::test_persistent_reply_buttons_keep_launch_gate
```

They preserve denial/current authority, not a new working launch. Do not run live
bot registration/config preflight for a local presentation change.

**S1: existing one roster HTTP/PG selector**, only if the new search/enrichment seam
interacts with its filters/revisions; add S1 source-reported new tests for the actual
lookup/display/history behavior. Existing selector alone is insufficient for username UI:

```sh
python -m pytest -q \
  tests/test_wave03_access_management.py::test_roster_exact_filter_and_domain_revision_bound_pagination
```

Use the existing cloud disposable profile and
[scripts/disposable_test_db.py](../../../../scripts/disposable_test_db.py)
`require_disposable_dsn` before connection: exact allowlisted profile/endpoint,
DISPOSABLE_POSTGRES_CONFIRM=YES and TEST_DATABASE_URL, with no live DATABASE_URL/
DATABASE_MIGRATION_URL or PG override variables. Do not print DSNs or create an
alternative profile. Fixtures isolate/clean schemas; a missing guarded service is
BLOCKED. Never repeat accepted source PG/upgrade/bootstrap just to obtain a new total.
If no transport/DB behavior changes, source-only/pure display tests may suffice;
chief confirms that decision from the actual diff.

**S3: existing pure welcome/fallback selectors**, plus S3 source's new home-animation
assertions; these fake-transport selectors do not use the PG `env` fixture:

```sh
python -m pytest -q \
  tests/test_ui.py::test_welcome_consent_start_and_menu \
  tests/test_ui.py::test_welcome_fallback_retains_user_keyboard
```

**S4:** reuse the inspected source receipt first. The exact focused command used
by S4, available in its checkout (not this report-only BASE), is:

```sh
node miniapp/frontend/tests/wave04-miniapp.spec.cjs
```

Do not repeat S4's reported516/153/92 source checks merely to reproduce the total.
Run the focused516 suite on chief integration only if changed dependent user files,
a concrete cross-source seam or required integration checks justify it. It proves
current shell presentation with fixtures, not real API/generation/native support.

After S1 admin integration and chief's serialized subtitle replacement, inspect/run
S1's new roster DOM assertions plus the smallest relevant existing browser coverage.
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
No S5 behavior tests, PG/browser/native studies or CI runs executed. S4's516/153/92
are inspected source-stream receipts, not S5 executions; the remaining listed
commands are prospective and conditional on the actual changed seam. Validation here is source consistency,
local links and single-file diff only. No real actor/ID/secret is requested.

Next dependencies: remaining S1/S3 source commits, S2 product decision and chief's
actual integration receipt before additional cross-source validation. S4 source is
already inspected; its subtitle remains a serialized handoff. Current plan delivery is complete; functional
qualification remains PARTIAL_SOURCE_RECEIPTS / PENDING_INTEGRATION, not100% or PASS. No external
launch gate prevents independent authorized S1 roster, S3 animation or S4 shell work.
Chief's authorized qualification/deploy is serialized by chief, not prohibited by
this stream's no-runtime-change boundary. No new chats/subagents,
DeepSeek, research renewal, real financial/paid/mass operation or next package.
