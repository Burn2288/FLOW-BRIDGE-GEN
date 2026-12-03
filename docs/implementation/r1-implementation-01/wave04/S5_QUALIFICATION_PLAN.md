# S5 — WAVE04 minimal qualification and accounting proposal

`[Burn2288 #8 | MASTER #25 | AD-02] — R1-FUNCTIONAL-CLOSURE-WAVE04 — FUNCTIONAL_TEST`.

**PLAN_READY / CROSS_SOURCE_VALIDATION_AWAITING_COMMITS.** This document is the
only S5-owned file initially. Chief owns integration, shared tests and register.
BASE `e8251403cce7d377638a00a2b7d739ae0cda052b`, TREE
`04472b41f9cb26eeb30ba3f0639dd13b98863576`; remote dev matched before work.
Branch `work/burn2288/r1-wave04-s5`, isolated worktree; previous branches preserved.

## Authority, sources and exact starting boundary

The latest owner WAVE04 instruction accepts PASS_FOR_FUNCTIONAL_SCOPE_REALIGNMENT
and authorizes concrete independent S1/S3/S4 functional development. It supersedes
the old analytical stop for that work, not the ban on new auth protocol/enrollment,
runtime/frozen changes or product promotion. This plan is not implementation permission
for the unresolved launch design. Chief serializes any later integration/deploy.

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

## Source receipt gate — no invented validation

| Stream | Planned changed seam to inspect | Source HEAD/TREE | Cross-source validation |
|---|---|---|---|
| S1 | Ordinary launch/reply UX and honest gate/presentation within authorized scope; no new protocol | NOT_AVAILABLE | WAITING_SOURCE_COMMIT |
| S3 | Current-DB roster search/profile/added-by/date/history gaps while preserving numeric commands/authority | NOT_AVAILABLE | WAITING_SOURCE_COMMIT |
| S4 | Existing welcome/animation presentation and admin subtitle/required shell states | NOT_AVAILABLE | WAITING_SOURCE_COMMIT |

At plan preparation, no source commits were supplied; a read-only lookup of named
`work/burn2288/r1-wave04-s1`, `...-s3`, `...-s4` remote refs returned no published refs.
This says nothing about their local progress. Do not claim a blocked implementation
100% complete or attribute tests to unpublished revisions. Independent streams continue.

Once chief supplies each actual commit: verify parent BASE or documented ancestry,
source TREE, changed files and diff; inspect the stream's focused test additions and
receipt. Test source before integration only if needed; test interacting changes on
chief's exact integrated HEAD/TREE after it exists. Record source, tested integration
and runtime separately. Do not cherry-pick foreign changes into this report-only S5
branch or modify shared tests without a further file assignment.

## Minimal acceptance checks for the changed behavior

| Stream / task mapping | Check only changed behavior plus immediate invariant | Evidence limits / gap |
|---|---|---|
| S1 / R1-02.01–05, R1-05.04 | Current-role1/2 persistent labels, honest missing-proof/gate text, no /miniapp/bearer/identity URL bypass, no automatic research renewal; old callback/current authority denial if seam changes | Pure fake Telegram/SDK assertions are synthetic. Better copy/help/transition dispatch cannot close ordinary one-click launch, LX07 or any native LX case. |
| S3 / R1-03.04, R1-04.02/.04 | Exact current-DB username resolution if implemented; known profile plus explicit numeric-ID confirmation, added_by/date/history; unknown/ambiguous/stale/revision conflict cannot mutate; no success before server confirmation | Existing numeric-only lookup and DB audit do not prove UI sufficiency. Test the new seam; preserve API06 UUID/API139 pending routes, CAS/idempotency/current authority/protected A and separate pilot membership. |
| S4 / R1-05.01/.02/.05, R1-07.01/.03/.05 | Correct agreed animation source/identity, successful and failed-media fallback with keyboard/Back preserved, subtitle «Управление и аналитика», real loading/error/disabled states and focus/safe areas if changed | Existing aggregator animation test is not home-animation proof. Local asset bytes and synthetic screenshot do not establish deployed/native appearance. Do not add later statistics/studios/broadcast services. |

S3 tests must also ensure profile/history enrichment cannot expose another actor's
private data to unauthorized/non-admin requests, confuse ADMIN with pilot or
turn a display username into authority. Read-only failed lookup must not create
identity/membership/wallet. If source changes only read transport, avoid rerunning
all accepted migration/bootstrap/role-race suites. Reuse their exact receipts.

## Existing useful tests and minimal commands after source arrival

Commands run from the **tested source or chief integration checkout**, not this
report's BASE. Use already installed project dependencies; missing tools/profile
are reported BLOCKED rather than weakening guards or installing a new stack here.
No commands below were executed by S5 during plan preparation.

**S1: existing pure navigation/role gate selectors**, plus only newly reported source
node IDs covering its actual diff:

```sh
python -m pytest -q \
  tests/test_r1_telegram_navigation.py::test_reply_authority_is_fresh_and_fail_closed \
  tests/test_r1_telegram_navigation.py::test_persistent_reply_buttons_keep_launch_gate
```

Do not run a bot registration/config live preflight for text/keyboard-only changes.
If source changes the expected gate message, review the new expected behavior
against frozen auth requirements; never preserve a false PASS by weakening denial.

**S3: existing one roster HTTP/PG selector**, only if the new search/enrichment seam
interacts with its filters/revisions; add the source-reported new tests for the actual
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

**S4: existing pure welcome/fallback selectors**, plus the source's new home-animation
assertions; these fake-transport selectors do not use the PG `env` fixture:

```sh
python -m pytest -q \
  tests/test_ui.py::test_welcome_consent_start_and_menu \
  tests/test_ui.py::test_welcome_fallback_retains_user_keyboard
```

For a changed admin shell/subtitle/viewport seam, use one existing browser suite
with local intercepted API/SDK fixtures, or a smaller new focused source test that
covers the same changed behavior. Do not automatically run both overlapping suites:

```sh
R1_SCREENSHOTS=/tmp/r1-wave04-s5-screenshots node miniapp/frontend/tests/shell.spec.cjs
```

Existing `miniapp/frontend/tests/wave02.spec.cjs` is an alternative only when its
Back/safe-area scenario is the relevant changed seam. Check supported CHROMIUM_PATH
and installed Playwright; these suites intercept all API calls and are
SYNTHETIC_BROWSER, never native/API integration proof. For pure subtitle changes,
a focused DOM assertion can replace a full browser sweep if supplied by S4.

No stale model/enrollment suite or full regression run is added to qualify these
independent UI/roster deltas. Chief runs required CI on the final integrated candidate;
old102 checks are not transferred, and this plan launches no full CI rerun.

## Cross-source check only after receipts

1. Inspect actual new node IDs and coverage, run each changed seam once with its
   immediate invariant. Keep count/status/classification per command; report
   collection/setup failures and skips separately. Overlapping totals are not added.
2. On one integrated candidate, check S3 response enrichment and S4 roster rendering
   agree about field names, null/unknown profiles, added-by/date/history, numeric
   confirmation, pending/materialized targets, loading/403/409/error and no fake success.
3. Check S1 keyboard/gate updates and S4 animation/menu transitions retain labels,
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
No source behavior tests, PG/browser/native studies or CI runs executed; all listed
commands are prospective pending source receipts. Validation here is source consistency,
local links and single-file diff only. No real actor/ID/secret is requested.

Next dependency: chief supplies S1/S3/S4 source commits and actual integration receipt
before additional cross-source validation. Current plan delivery is complete; functional
qualification remains WAITING_SOURCE_COMMIT, not100% or PASS. No stopped external
launch gate prevents independent authorized S1/S3/S4 work. No new chats/subagents,
DeepSeek, research renewal, real financial/paid/mass operation or next package.
