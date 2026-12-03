> **Historical d4ed430 WAVE03 submission, CONTRACT_REVIEW_CORRECTION_REQUIRED.**
> The text below records that earlier submission, not the current recommendation
> or readiness. See [current partial correction](correction-r1/CORRECTED_CONTRACT.md)
> and [source index](correction-r1/SOURCE_INDEX.md). EC03/EC06 remain open.

# [Burn2288 #8 | MASTER #25 | AD-02] — WAVE03 S4 presentation — FUNCTIONAL_TEST

Status: **S4_PRESENTATION_READY_FOR_ENROLLMENT_CONTRACT_AUDIT**. This is a UI
contract candidate and a reusable, unwired presentation component. It does not
approve the aggregate enrollment/auth contract or implement its protocol.

BASE HEAD `66c1e91e0a3860c8b246e82f656d82e511a79283`, TREE
`47dcf380e53a07ba0748bff35202fd1a1d9c8dde`; fetched remote matched exactly.
Isolated branch `work/burn2288/r1-wave03-s4`, checkout `/workspace/s4-wave02`.
WAVE02 branches preserved. AGENTS, CONTRIBUTING, ROADMAP, frozen design/user/admin
requirements and WAVE02 REPORT/OWNER_DECISION_REQUIRED were read. The new owner's
WAVE03 decision supersedes that document's former pending product-decision gate;
independent design audit before protocol implementation remains required.
Runtime eafb0a6/TREE61e2288 is separate and was not requalified or changed.

## Presentation contract proposed for review

One-time extra confirmation is allowed for first/new-device enrollment and defined
recovery. Daily entry on an enrolled device remains one reply tap for **both**
user and admin. No routine per-login approval is proposed. A Telegram Launch
prompt is not device-holder binding; this UI does not resolve LX07.

Each state below is a **presentation input**, not a security decision. Unknown
state maps to unsupported; invalid scope throws before mounting. There are no
names, IDs, secrets, challenge codes, links, timestamps or device keys in the API.
Fixed Russian copy is rendered with textContent, not HTML interpolation.

| State | Meaning shown / available intent | Boundary |
|---|---|---|
| first-device | New-device confirmation explanation; confirm / cancel / Back | Continue expresses intent only; requires a separately reviewed trust flow |
| loading | Preparing/checking; busy indicator; cancel / Back | No automatic transition, timer, polling or retry |
| waiting | Awaiting independently confirmed request; busy indicator; cancel / Back | Waiting is not access; approve only one's own request |
| verified-return | Return guidance; return / Back | Does not say authenticated; target panel checks session/current rights separately |
| expired | Confirmation expired; Back | No reuse, automatic restart or resubmission |
| cancelled | Local connection stopped; Back | Explicitly does not prove server cancellation or revoke existing access |
| denied | Connection unavailable; Back | No escalation, simplified login or assumed reason/authority |
| unsupported | Cannot safely continue in this client; Back | No fallback/confirmation control |
| lost-device | Lost/unavailable device guidance; recover / Back | Recovery must not automatically restore access to the lost device |
| recovery | Separate recovery confirmation explanation; confirm-recovery / cancel / Back | No recovery protocol, credential reset or role grant implemented |
| error | Result unknown; Back | Never maps network/error/timeout to successful enrollment |

Scope copy distinguishes personal application from administrative panel. Admin
copy explicitly says enrolling a device does not assign ADMIN; current authority
remains a server concern. Both include the daily one-reply-tap requirement.
No green/authenticated status, fabricated user data or enrollment success is shown.

## Reusable interface and lifecycle

`enrollment-view.js` exports `enrollmentStates` and
`createEnrollmentView({container, scope: 'user'|'admin', onIntent})`.
The returned object provides `render(state)`, `back()`, and `destroy()`.

- No mounting occurs on import; only the caller's explicit construction/render
  displays anything. Neither production shell imports this module.
- The optional callback is **synchronous**, receives frozen `{intent,state,scope}`
  and returns no interpreted result. Intents are confirm, confirm-recovery, recover,
  return, cancel, back. They are not commands, permissions or authenticated receipts.
- Caller supplies each different state explicitly. A same-state rerender preserves
  action latches and does not steal focus. No transition is inferred from click,
  callback completion, SDK return or elapsed time.
- Continuation can be emitted once per state. Back/cancel remain available after
  continuation; the first exit latches all actions. A thrown callback leaves honest
  unknown-result copy, no raw error details or automatic retry. Controller must
  separately reconcile any real command outcome after a future approved integration.
- Back emits navigation intent. Escape requests cancel on first-device/loading/
  waiting/recovery, otherwise Back. These never claim server revocation/cancellation.
  `back()` is an external adapter hook; this module neither binds nor reads SDK.
- Each changed state focuses its H2 (`tabindex=-1`); native buttons support keyboard
  activation, status is polite/atomic, busy is separate from usable exit controls.
  Retired screen handlers cannot emit. Destroy is idempotent, removes the owned
  section and restores opener focus only if focus was inside that section.
- Existing card/eyebrow/muted/notice/actions/primary classes reuse the real shared
  CSS, focus rings, light/dark tokens and responsive layout; no new design system.

## Integration gates and dependencies

The preview exists **only inside the synthetic test harness**. Production HTML,
app.js/admin.js/shell.js/style.css remain byte-identical to BASE; no independent
existing defect requiring their modification was demonstrated. No new routes,
backend endpoints, storage, migrations, device credentials, SDK proof access,
auto-enrollment, auth claim, redirect, network or persistence is implemented.

Before any production wiring, chief and the independent auditor must finalize:
trusted enrollment channel/holder binding and first-presenter resistance; recovery
eligibility and lost-device revocation; current server authority and user/admin
scope separation; expiry/cancel/outage semantics; receipts/reconciliation and which
verified controller outcome may select each state. These are dependencies on the
S1–S3 contract, not assumptions encoded by this UI. Enrollment UI must not run in
the daily already-enrolled path or add per-login approval. Test synthetic states
must never substitute for real server-authorized decisions or native evidence.

## Executed validation

```sh
node miniapp/frontend/tests/wave03-enrollment.spec.cjs
node miniapp/frontend/tests/wave02.spec.cjs
node miniapp/frontend/tests/shell.spec.cjs
git diff --check
```

- New suite: **829 assertions PASS**, actual headless Chromium, synthetic fixtures.
  All 11 states × both scopes × 320/360/390/430/1280 CSS widths; loading/error,
  overflow, live/busy attributes, focus, keyboard Enter/Escape, cancellation after
  continuation, external Back, duplicate intent latches/same-state rerender,
  retired events, unknown state, invalid scope, safe text, large text, light/dark
  real CSS tokens, destroy/focus restoration and callback throw.
- Harness traps fetch/XMLHttpRequest/WebSocket/EventSource, Telegram SDK and
  localStorage/sessionStorage/indexedDB: touching any raises an error. Only fixture
  document/module/CSS assets are requested. Five production entry files are checked
  for absence of enrollment-view imports. No API call or mutation is made.
- Existing WAVE02 browser regressions: **92 PASS** for both shells, navigation,
  admin review Back/focus/cancellation and responsive safe-area adapters.
- Existing full shell suite: **153 assertions PASS**, including API139 pending
  revoke and unknown/conflict outcomes in synthetic fixtures.
- Diff whitespace check PASS. No PG tests necessary for this pure presentation
  change; none skipped/blocked or claimed. No native/SDK/client qualification.

Classification: **SYNTHETIC_PRESENTATION_ONLY_NO_AUTH_NO_NATIVE**. Results apply to
this branch's committed source; final source SHA/TREE and remote publication proof
are supplied in the existing chat after commit (no self-referential source SHA).
Shared workflow wiring belongs to chief; this suite is not auto-added to CI here.

Three changed paths only: this report, enrollment-view.js and its dedicated test.
S4 WAVE03 implementation/testing/report complete; aggregate READY_FOR_ENROLLMENT_
CONTRACT_AUDIT remains chief's decision after cross-stream integration/review.
Other streams' progress/activity is not observable here; no totals inferred.
Subagents/new chats/delegation/VDS operations: 0. Code22/25, strict10/25, native0/12
and frozen contracts/registers remain unchanged. No main/merge or new PR.
