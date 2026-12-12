# [Burn2288 #8 | MASTER #25 | AD-02] — WAVE02 S4 UX — FUNCTIONAL_TEST

## Scope and base

BASE HEAD `98a2f243959851557d2b1b209da95f21baae2415`, TREE
`f7570af4dff9334ca4fef32a29e52357ff03160b`; remote branch and fetched objects matched.
Read AGENTS.md, CONTRIBUTING.md, CONTEXT_RECOVERY_20261203.md and R1 criteria.
Working branch: `work/burn2288/r1-wave02-s4`, isolated clone `/workspace/s4-wave02`.
The original clone's existing local `work` ref prevents hierarchical `work/...`
branches. It was preserved there. Only the disposable clone's copy was renamed
`preserved-cloud-checkout` before creating the requested branch from BASE.

This deliverable changes only assigned S4 files. No protocol/destination changes,
new migrations, backend/workflow/shared registry changes or VDS actions occurred.
Acceptance remains code22/25, strict isolated10/25, native0/12. Self-verification
below does not establish native acceptance or independent audit.

## Defects and changes

1. Ordinary reply markup requested `is_persistent=False`. It now requests persistent
   display, retaining the same one/two current-authority labels and text gate.
   Keyboard revision 2→3 resends the changed markup to existing chats once, even
   when labels are unchanged. No WebApp destination/credential is introduced.
   Regression covers revoked/unknown authority, unchanged LAUNCH_GATE behavior
   and one-time revision refresh without keyboard-message spam. Existing owner
   research controls and their expiry/destinations are unchanged.
2. Native admin Back silently did nothing while a review dialog was open. It now
   cancels that review, retains the roster and restores focus through the existing
   close handler. An in-flight mutation still blocks Back. No confirmation,
   retry or mutation is triggered by cancellation.
3. Footer navigation used fixed horizontal padding while main content already
   respected dynamic side safe areas. Footer now applies the same max CSS/SDK
   safe-inset tokens, protecting controls in notched/landscape contexts.
4. Browser README now describes accepted API139 pending-admin revoke and API06
   materialized UUID targets, instead of claiming pending revoke is unavailable.

## Reproducible verification

From the isolated checkout:

```sh
/workspace/FLOW-BRIDGE-GEN/.venv/bin/python -m pytest -q -p no:cacheprovider tests/test_r1_telegram_navigation.py tests/test_native_launch_probe.py
node miniapp/frontend/tests/wave02.spec.cjs
node miniapp/frontend/tests/shell.spec.cjs
git diff --check
```

- Targeted Python: **22 PASS**, no skips. Synthetic transport, authority doubles
  and observer fixture checks; no PostgreSQL or Telegram network calls.
- New WAVE02 browser suite: **92 checks PASS**, Chromium `/usr/bin/chromium`.
  Every request intercepted. Both user/admin shells at **320/360/390/430/1280**
  CSS pixels: home overflow, dynamic SDK top/bottom/side inset events, nested
  parent navigation, heading focus, Back visibility, admin dialog width and
  native Back cancellation/focus restoration with zero mutations.
- Existing shell browser suite: **153 assertions PASS**. Synthetic sessions,
  API139 pending revoke, error/conflict/unknown outcomes, responsive review,
  focus/Escape, library pagination and no automatic mutation retry.
- `git diff --check`: PASS.

Broader attempted Python command added `tests/test_navigation.py tests/test_ui.py`:
**43 PASS, 15 setup errors** before the final revision-refresh test was added.
The errors are all disposable PostgreSQL guard rejection before connection:
`Disposable PostgreSQL test configuration rejected before connection`.
No configured disposable profile or listening local PostgreSQL was available.
That broader DB result is **BLOCKED, not PASS or skipped**. No guard was disabled;
no private/VDS DSN was requested or used. Initial new gate test also failed because
its fake actor lacked explicit admission; its fixture now explicitly allows only
that synthetic test, and the targeted suite passes without altering runtime guards.

## Integration and remaining gates

Publish only this isolated branch, no new PR. Final commit SHA/TREE and observed
push result are reported in the existing chat after commit (avoids self-referential
SHA text). Chief integrates the single commit into PR119 and runs applicable
exact-head CI/disposable PG regressions. The new suite is intentionally not wired
into shared workflows here; chief should run it during integration.

R1-05/R1-07 final status remains BLOCKED by predecessor/native gates. Persistent
text buttons still return the launch gate; this is not signed one-click login.
Native Telegram `/start` persistence, multi-actor current-role/revoke/exclusion,
real WebView safe areas/keyboard/focus/Back and LX01–LX12 remain unqualified.
B/C/D/E identities must not be fabricated. No native/platform-impossibility claim.

WAVE02 S4 implementation/test/report work is complete; publication is checked
separately in chat. Other four streams' live activity is not observable here;
no global S1–S5 progress or active-agent count is inferred. Subagents: 0.
