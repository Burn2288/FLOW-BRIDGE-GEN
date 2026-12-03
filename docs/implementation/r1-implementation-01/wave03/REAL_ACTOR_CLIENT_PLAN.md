> **Historical d4ed430 WAVE03 submission, CONTRACT_REVIEW_CORRECTION_REQUIRED.**
> The text below records that earlier submission, not the current recommendation
> or readiness. See [current partial correction](correction-r1/CORRECTED_CONTRACT.md)
> and [source index](correction-r1/SOURCE_INDEX.md). EC03/EC06 remain open.

# S5 — real actor and client plan — proposed, FUNCTIONAL_TEST

`[Burn2288 #8 | MASTER #25 | AD-02] — WAVE03 qualification preparation`.
No actors are created, enrolled, granted, revoked or contacted in WAVE03 S5. No IDs,
proofs, keys, private screenshots or credentials are requested now. Chief owns all
later private eligibility verification and serialized native/VDS actions after the
reviewed contract and explicit implementation authorization.

## Actor roles and actual availability

| Alias | Required real role / eligibility | Actual evidence at BASE | Later prerequisite, not performed |
|---|---|---|---|
| A | Existing protected Global_admin, confirmed test-bot private-chat actor | Historical real A/Desktop standard sessions and research transitions; protected5 capabilities in WAVE02 | Reconfirm current authority and consent privately; test initial/recurring/admin recovery without changing protected-owner invariant. |
| B | Ordinary ADMIN, approved real account; equal working rights to A except protected-owner safeguard | No B native or enrollment evidence; WAVE02 reported active admins1 | Chief provisions only after real account/roster approval and appropriate scope; test both pending API139 and materialized API06 targets, then revoke/stale sessions. |
| C | Approved admitted pilot, ordinary user without ADMIN; eligible current legal consent | No C real native evidence; WAVE02 reported pilots0 | Verify actual account privately; initial/new-device, own data, exclusion and recovery; no privileged role implied by key enrollment. |
| D | Second distinct approved admitted pilot, no ADMIN | No D real native evidence | Must differ from C; independent client context/key for copied-proof and own-data isolation; control remains admitted while C excluded. |
| E | Real non-admitted, non-ADMIN actor in explicitly approved negative test scope | No E real native evidence | Verify denied status; refusal checks only. Never grant a role to manufacture the negative result. |

A is not a substitute for B/C/D/E. Reusing A in separate tabs is not multi-user
isolation. An invented Telegram identity is not a real actor. Current DB authority,
admission, legal consent and trusted-device enrollment are four separate facts;
a trusted key never changes a role or creates a wallet/second identity.

## Client/version inputs and acceptance coverage

| Client family | What exists | Input chief records at actual test time | Coverage gate |
|---|---|---|---|
| Desktop | Historical A Telegram Desktop7.4.7.0, Windows10.0.19045.0; SDK9.6 in earlier controls | Exact installed version/OS/build, SDK-reported version labelled untrusted, fresh vs enrolled state, named app/user/admin origin, actual prompts/taps | Desktop required; current version must be reconfirmed after implementation, not inferred from historical binary. |
| Android | No actual actor/device/version supplied to this stream | Official Telegram package/client version and Android build, OS/WebView if relevant, SDK report, storage/key support, first-use/returning behavior | Required under frozen native protocol; absence is BLOCKED, never synthetic PASS. |
| iOS | Availability/version not supplied | If available, exact Telegram/iOS versions, SDK report, storage/key/launch support and prompts | Explicit availability and approved support decision required. If unavailable mark BLOCKED/not executed with reason; do not silently remove from matrix or claim iOS support. |

For every supported family, qualify both user and admin origins, initial enrollment,
new-device/lost-trust recovery and daily one-tap entry. Current role determines which
positive surface an actor can open: A/B may test authorized admin; C/D may only test
admin denial. A/B user entry still uses a separate user scope and applicable admission.
One-device consent does not establish another device's consent/enrollment. S1/S2 must
define what counts as a device and whether the two origins need separate enrollment;
no shared key/cookie trust or second admin setup is assumed by this plan.

## Bounded later execution — unpaid dedicated test scope only

1. Chief verifies exact implementation/runtime HEAD/TREE and reviewed protocol/client
   support, existing private test-bot binding and disabled payments/generation. No new
   infrastructure qualification is repeated merely to fill this matrix.
2. Confirm only necessary actor aliases privately as the scenario becomes executable;
   use existing app controls after current-authority checks. This document does not
   authorize live enrollment, grants or role mutations in this wave.
3. Per actor/origin/client/state variant, plan one positive trial and its applicable
   negative trial. At most one retry after a documented defect/fix. Race tests use
   exactly two controlled contenders per trial, no load test. Keep at most two live
   test sessions per actor/origin/client and close trial windows afterward.
4. Do not invoke generation, invoice, top-up, financial mutation or broadcast paths.
   No unsolicited messages; any later test control goes only to chief-approved actor.
   Stop on unexpected privilege, identity or paid operation; retain safe failure evidence.
5. Simulate lost/revoked device only via approved test state; do not destroy anyone's
   real keys or use their lost key as sole recovery proof. Negative copied-proof/key
   artifacts remain private to chief and are never passed to cloud chats or committed.
6. Chief serializes B revoke, C exclusion, outage and device recovery with prior-state
   snapshots and approved restoration. Preserve wallet/jobs/media/history and protected A.

Trial budgets are proposed caps, not execution authorization. LX/EN overlap reuses
one appropriately attested trial instead of adding test totals or creating duplicate
accounts. A blocked actor/client variant blocks its coverage claim, not independent
documentation or isolated work. No repeated ID request is needed to review this design.

## Safe result receipt for independent review

Record candidate/runtime HEAD/TREE separately, actor alias, origin/scope, client/OS
versions, phase (initial/recurring/recovery/negative), actual tap/prompt counts, server
validation/authority outcome, challenge lifecycle outcome, status and sanitized artifact
SHA256. Store actual secret proofs, IDs, device keys and private UI outside public Git.
Public receipt contains no identifying URL/query, bearer, raw proof or secret key.
For initial/new-device/recovery, record Telegram Launch, legal consent and independent
enrollment confirmations as separate actions. For enrolled daily user/admin launch,
any additional prompt or confirmation prevents the one-tap success claim.

Classify evidence independently: historical native partial observations; synthetic
structural/model checks; disposable isolated tests; exact-head CI; fresh native runs;
independent audit verdict. A policy table or structural test is never native evidence.
Current baseline remains code22/25, strict10/25, native0/12.
