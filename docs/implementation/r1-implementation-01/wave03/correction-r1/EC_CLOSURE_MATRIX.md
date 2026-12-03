# EC01–EC07 closure matrix — proposed correction, FUNCTIONAL_TEST

`[Burn2288 #8 | MASTER #25 | AD-02] — WAVE03 CONTRACT CORRECTION R1 / S5 EC07`.

**PENDING_INTEGRATION. Protocol unapproved; implementation unauthorized.**
Target after chief integration: READY_FOR_ENROLLMENT_CONTRACT_REAUDIT only.
Source BASE d4ed4302fe9f65b7670a94cac15c6461fe2d7a8e /
TREE bc2255afc41415c7eac0ba4668c5d16063d60e3d.
[Machine-readable matrix](ec-closure-matrix.json) carries exact source paths/SHA256,
remark provenance, dependencies and preserved qualification records.

EC summaries below are supplied by the owner's correction order in this chat.
They are **not verbatim quotations** from an unavailable longer audit. The order
reports CONTRACT_REVIEW_CORRECTION_REQUIRED; BASE's NOT_REVIEWED/old READY wording
is a historical submission checkpoint, not the current audit disposition.

## Single-recommendation reconciliation rule

Chief alone chooses and integrates one minimally complex recommended correction
from S1/S2/S3/S4. This S5 matrix is the consistency contract for that integration,
not a competing protocol. No alternative is silently marked closed. Seven source
entries start PENDING_INTEGRATION with empty canonical_correction_refs and
integration_evidence. Actual BASE findings have hashed source evidence, not proof
that any corrected mechanism works. Every final entry requires one canonical
correction reference, actual evidence, limits and a precise future verification.

Keep these distinctions explicit: initial onboarding versus daily one tap; unified
ADMIN journey versus independent credentials at two origins; standard primitives
versus a reviewed standard protocol; cancel versus mere WebView close; session
logout versus selected-device replacement versus explicit all-device reset;
per-binding revision versus actor/scope reset epoch; trusted bot ingress sender
versus untrusted web_app_data payload; challenge deadlines versus research expiry;
actual client qualification versus assumptions. Daily user AND admin entry stays
one reply tap with no per-login approval. Never renew the WAVE02 research window.

## EC01 — Упростить первичный onboarding и число действий.

Status: **PENDING_INTEGRATION**. Dependency owner: **S1**.

**Actual BASE finding:** BASE selects PANEL→PRIVATE BOT; S1 minimum is 7+T+F+P+L for initial and 8+T+F+P+L for recovery, not one extra physical approval. UX-SCOPE-01 remains an audit question. The S5 narrow one-time wording does not resolve that budget. BOT→APP is already DISCARDED, NON-NORMATIVE, not a live alternative.

**Required recommended reconciliation:** Use the single simplified S1 correction ceremony chosen by chief, with one common start/end and every user gesture/prompt explicitly counted. Remove superseded 7/8-action normative budgets only after replacement refs exist. Initial/recovery never becomes daily approval; enrolled user/admin remain exactly one reply tap.

**Affected contracts:** Frozen SPEC SR03/N2; R1-D02; U01/U02; A01; TG02/section7; AC02/AT-AUTH; R1-02.01/.02/.04.

**Exact BASE clauses:**

- `docs/implementation/r1-implementation-01/wave03/ENROLLMENT_CONTRACT.md` — §2. Device and origin boundaries (BASE d4ed430).
- `docs/implementation/r1-implementation-01/wave03/S1_TELEGRAM_UX_CONTRACT.md` — §UX-04. Число действий и legal (BASE d4ed430).

**Future verification, not executed:**

- Recalculate initial, new-context, recovery and daily budgets from the same corrected steps; count clipboard, switch, typing/send, return and platform/legal prompts separately.
- Future observed fresh Desktop/Android/iOS-if-available trials; record unsupported variants BLOCKED, never assume prompt counts.

**Current evidence:** SOURCE_INSPECTION only for this entry; exact file hashes are in JSON actual_evidence. No new native, PG, crypto or auditor result.

**Remaining limits:** No revised S1 ceremony or measured correction action budget exists in this source branch; historical A/Desktop research daily trial is not enrollment.

## EC02 — Единый понятный ADMIN onboarding при независимых two-origin contexts.

Status: **PENDING_INTEGRATION**. Dependency owner: **S1+S2**.

**Actual BASE finding:** BASE requires separate ceremony per origin and explicitly leaves UX-SCOPE-01 unresolved for audit. Key/session separation is concrete, but understandable combined ADMIN setup is not specified. Eligible admin B for copied-proof tests is already required in section9.

**Required recommended reconciliation:** Present one understandable ADMIN setup journey describing both contexts, with separately bound user/admin credentials and explicit current eligibility. Chief must state the exact confirmations and completion rule of that one journey; no cross-origin key/Bearer transfer or implicit ADMIN from user trust. Preserve eligible B-victim/E-attacker trials.

**Affected contracts:** U01/U02/A01/A02; UIA0001–0003/UIA0268–0270; BC01/BC02/BC03; DM05; LX01/LX02/LX07/LX08/LX12; R1-07.02.

**Exact BASE clauses:**

- `docs/implementation/r1-implementation-01/wave03/ENROLLMENT_CONTRACT.md` — §2. Device and origin boundaries (BASE d4ed430).
- `docs/implementation/r1-implementation-01/wave03/ENROLLMENT_CONTRACT.md` — §9. Qualification and evidence boundaries (BASE d4ed430).

**Future verification, not executed:**

- Validate eligible A/B positive and C/D/E admin denial independently from B copied-proof attacks.
- Future keyboard label↔GEN/ADMIN named target↔exact origin↔scope↔actor/key partition tests, initial and daily.

**Current evidence:** SOURCE_INSPECTION only for this entry; exact file hashes are in JSON actual_evidence. No new native, PG, crypto or auditor result.

**Remaining limits:** A unified presentation is not one shared security context. No new actor/client trial or two-origin storage measurement was performed.

## EC03 — Границы доверия/гарантий и использование стандартных механизмов.

Status: **PENDING_INTEGRATION**. Dependency owner: **S2**.

**Actual BASE finding:** BASE admits own-panel intent/social-engineering assumptions and signed-request first relay. It uses standard crypto/signature primitives in a custom application protocol, not an accepted enrollment standard or proof of ownership from key possession alone.

**Required recommended reconciliation:** Use S2 single minimal recommended standard-mechanism profile with explicit residual-risk statement. Match trusted Telegram update sender only through authenticated ingress; web_app_data fields/body, callback identities, forwarded data, SDK fields and HTTP submitted actor/key remain untrusted. Bind the exact reviewed intent/key/origin/scope; state that induced entry of attacker code and compromised Telegram/origin/key store are not solved.

**Affected contracts:** BC01/DM05; API01/02; frozen LAUNCH_EXPERIMENT launch modes; AT-AUTH; LX05/LX06/LX07/LX11; EN03/04/05/06/07.

**Exact BASE clauses:**

- `docs/implementation/r1-implementation-01/wave03/ENROLLMENT_CONTRACT.md` — §3. Selected ceremony and independent trust (BASE d4ed430).
- `docs/implementation/r1-implementation-01/wave03/S2_AUTH_CONTRACT.md` — §1. Decision, evidence and exact boundary (BASE d4ed430).

**Future verification, not executed:**

- Source/model counterexamples for first presenter, attacker-key enrollment, altered tuple and full signed-request relay; do not report model as actual exploit.
- After authorization: crypto conformance vectors, parser rejection, real isolated atomicity and fresh native channel/actor tests.

**Current evidence:** SOURCE_INSPECTION only for this entry; exact file hashes are in JSON actual_evidence. No new native, PG, crypto or auditor result.

**Remaining limits:** No standard-protocol compliance, channel binding, hardware uniqueness or anti-phishing guarantee follows from RFC names or non-extractable CryptoKey.

## EC04 — Desktop/Android/iOS storage и UX совместимость.

Status: **PENDING_INTEGRATION**. Dependency owner: **S1+S2+S4**.

**Actual BASE finding:** BASE proposes P-256 CryptoKey structured clone in IndexedDB but explicitly has no enrollment storage qualification. Historical A/Desktop named-app one-tap is not evidence that proposed keys persist, nor Android/iOS support.

**Required recommended reconciliation:** Publish one support/qualification table with actual version inputs and UNSUPPORTED/NOT_RUN states. Test exact-origin key save/reload/sign, named-app close/reopen, restart/update, profile switch and initial/background-return. Storage loss is explicit new context, never daily approval fallback. Retain fixed WAVE02 research expiry; no automatic renewal.

**Affected contracts:** U01/A01; R1-07.05; AT-UI; LX03/LX04/LX12; EN01/02/08/12/15.

**Exact BASE clauses:**

- `docs/implementation/r1-implementation-01/wave03/ENROLLMENT_CONTRACT.md` — §8. Presentation and client qualification (BASE d4ed430).
- `docs/implementation/r1-implementation-01/wave03/REAL_ACTOR_CLIENT_PLAN.md` — §Client/version inputs and acceptance coverage (BASE d4ed430).

**Future verification, not executed:**

- Fresh native test on recorded Desktop and Android, iOS if available; missing variants remain BLOCKED.
- Future structural/model tests cannot establish actual client persistence; no repeat of completed infrastructure/native studies in this correction.

**Current evidence:** SOURCE_INSPECTION only for this entry; exact file hashes are in JSON actual_evidence. No new native, PG, crypto or auditor result.

**Remaining limits:** No new storage experiment or platform measurement here. Research expiry2026-12-04T12:34:57Z is historical fixed scope, not a renewable support mechanism.

## EC05 — Различия lifecycle, без непреднамеренной потери доступа других устройств.

Status: **PENDING_INTEGRATION**. Dependency owner: **S2+S1**.

**Actual BASE finding:** BASE recovery increments actor/origin epoch and revokes ALL scoped devices. EN11 still says semantics chosen by S2. S1 permits continuing the same context after close; integrated cancellation marks stopped/reconciles. Old addendum conflates cancel/Back/close/timeout. These cannot all be normative unchanged.

**Required recommended reconciliation:** Ordinary selected-device replacement/recovery invalidates only the selected binding lineage, sessions, pending work and nonces; preserve other healthy devices and opposite origin. Actor/global reset is a separately named explicitly confirmed exceptional operation, not default recovery. Define credential-specific revision versus actor/scope reset epoch. Explicit cancel and terminal expiry forbid activation; mere close/crash does not guarantee cancel delivery and needs status-only reconciliation with no silent finalization.

**Affected contracts:** BC01/DM05; API03; AT-RECOVERY; LX03/LX04/LX06/LX09/LX10; EN06/08/09/10/11/15/16.

**Exact BASE clauses:**

- `docs/implementation/r1-implementation-01/wave03/ENROLLMENT_CONTRACT.md` — §6. Recovery, revocation and data preservation (BASE d4ed430).
- `docs/implementation/r1-implementation-01/wave03/S2_AUTH_CONTRACT.md` — §8. Lifecycle, revocation and recovery (BASE d4ed430).
- `docs/implementation/r1-implementation-01/wave03/S1_TELEGRAM_UX_CONTRACT.md` — §UX-05. Возврат, отмена и отказ (BASE d4ed430).

**Future verification, not executed:**

- Model then guarded PG race: replacement vs session/login/revoke, two replacements, unknown finalization receipt and late cancel. Preserve healthy second device and opposite-origin device.
- Fresh native lost-device/recovery/cancel/close trials after authorization; keep no role/admission resurrection and wallets/history intact.

**Current evidence:** SOURCE_INSPECTION only for this entry; exact file hashes are in JSON actual_evidence. No new native, PG, crypto or auditor result.

**Remaining limits:** Selected-device policy changes BASE proposed global scoped reset; S2 must publish consistent transcript/revision/receipt semantics. A stale actor-epoch model cannot prove that new policy.

## EC06 — Session cutover и API03/API06/API139.

Status: **PENDING_INTEGRATION**. Dependency owner: **S3+S2**.

**Actual BASE finding:** BASE already explicitly exempts API03 hash-only repeat204 cleanup after key/role/admission loss. Other protected requests require key binding. API06/API139 semantics are preserved, but later cutover still needs one explicit inventory/fence and no unsafe rollback.

**Required recommended reconciliation:** Preserve API03 sole revocation-only exception with exact Host/Origin/Bearer grammar, no key/nonce/current-role prerequisite, empty204 for unknown/expired/revoked tokens. Return no data, device grant or auth success. Canonical cutover fences every legacy/unbound login/resource path, invalidates incompatible sessions and preserves API06 UUID/API139 receipt/CAS/idempotency and protected owner.

**Affected contracts:** Frozen API01/02/03/06; accepted corrections/API139_V1.md; BC01/BC02/BC03; DM05/06/07; LX04/08/09/10/11; EN13/15/16.

**Exact BASE clauses:**

- `docs/implementation/r1-implementation-01/wave03/ENROLLMENT_CONTRACT.md` — §API03 revocation-only exception (BASE d4ed430).
- `docs/implementation/r1-implementation-01/wave03/ENROLLMENT_CONTRACT.md` — §7. Existing API compatibility and rollout gate (BASE d4ed430).

**Future verification, not executed:**

- After authorized implementation: real isolated HTTP/PG API03 lost-key/repeat204 and exact-origin denial; all old login/data bypass probes denied.
- Cross-route API06/API139 replay/receipt, revoked actor, pending/materialized, concurrent login/revoke, unknown outcome and data fingerprints.

**Current evidence:** SOURCE_INSPECTION only for this entry; exact file hashes are in JSON actual_evidence. No new native, PG, crypto or auditor result.

**Remaining limits:** API03 is already corrected in BASE; do not claim new runtime fix. Existing real-PG authority tests do not test unimplemented key-bound cutover.

## EC07 — Взаимная согласованность и closure matrix.

Status: **PENDING_INTEGRATION**. Dependency owner: **chief+S5**.

**Actual BASE finding:** BASE report still says NOT_REVIEWED and READY_FOR_ENROLLMENT_CONTRACT_AUDIT; correction order supplies CONTRACT_REVIEW_CORRECTION_REQUIRED. Some lower-level wording differs from integrated cancel/recovery rules despite one selected architecture. Prior contract/102-check acceptance does not accept proposed protocol.

**Required recommended reconciliation:** Chief integrates one canonical correction, explicitly supersedes stale source clauses/budgets/maps/model assertions and records exact refs for all EC01–07. Move source PENDING_INTEGRATION to PROPOSED_FOR_REAUDIT only after refs plus actual evidence and limits are filled. Preserve25 tasks/27 edges/LX12/EN16 and all NOT_RUN counts; no policy-as-PASS.

**Affected contracts:** All WAVE03 contract/UX/threat/matrix/report/model/presentation references; Frozen25-task criteria/deps; LX01–12; EN01–16; API139.

**Exact BASE clauses:**

- `docs/implementation/r1-implementation-01/wave03/REPORT.md` — §1. Result and status (BASE d4ed430).
- `docs/implementation/r1-implementation-01/wave03/ENROLLMENT_CONTRACT.md` — §10. Audit submission and later implementation gates (BASE d4ed430).

**Future verification, not executed:**

- Structural closure test must accept a complete proposed matrix, reject missing refs/evidence, stale hashes, duplicate EC, premature promotion and deleted/changed coverage.
- Chief semantic reconciliation and independent contract re-audit on one exact integrated SHA/TREE; CI separate from design approval.

**Current evidence:** SOURCE_INSPECTION only for this entry; exact file hashes are in JSON actual_evidence. No new native, PG, crypto or auditor result.

**Remaining limits:** S5 cannot declare other streams integrated, claim unavailable auditor wording, or approve protocol. Reaudit target is documentary readiness only.

## Qualification preservation and necessary refinements

All25 child records (criteria/status/deps), all27 incoming edges, LX01–LX12 and
EN01–EN16 from BASE are preserved verbatim in JSON preserved_qualification.
All12 LX and all16 EN remain NOT_RUN; LX acceptance UNACCEPTED. Code22/25,
strict10/25, native0/12. No ID is replaced/deleted by a refinement below. Full
frozen parent/child criteria still apply in addition to mapped scenarios.

| Existing EN | LX coverage | Required proposed refinement (NOT_RUN) |
|---|---|---|
| EN03 | LX05,LX07 | For user victim C/D, for admin currently eligible B; E separate attacker key/context. Do not substitute ineligible-user admin denial for holder-binding test. |
| EN05 | LX07 | Stolen victim proof + attacker-generated key and valid self-PoP still cannot enroll victim; trusted Telegram sender distinct from untrusted web_app_data/HTTP actor/key fields. |
| EN06 | LX06,LX07,LX09 | Selected binding replacement vs login/revoke/finalize; healthy peer and opposite-origin session remain valid; global epoch reset only distinct confirmed purpose. |
| EN07 | LX02,LX08,LX12 | Приложение→GEN→user origin/scope/key; Админ панель→ADMIN→admin origin/scope/key. Wrong named target/origin/actor/key denied; public routing not auth. |
| EN08 | LX04,LX09 | Invalidate lost/revoked selected binding and its descendants; do not revoke healthy other devices by default or restore removed role. |
| EN09 | LX04,LX05 | Explicit absolute challenge deadline and non-extending retry; retain fixed research expiry separately; code/nonce expiry is not platform support evidence. |
| EN10 | LX03,LX10 | Explicit server cancel/expiry terminal; close/crash delivery not assumed. Reopen stopped/unknown intent reconciles status only; if activation won report active and use explicit device revoke. |
| EN11 | LX04,LX07 | Have victim selected device lost, healthy same-origin second device and healthy opposite-origin context. Replacement denies old selected key/sessions but preserves both healthy contexts; explicit all-device reset tested separately. |
| EN12 | LX03,LX12 | Desktop/Android/iOS version-specific save/reopen/sign/profile tests NOT_RUN; unsupported fail closed, no per-login approval fallback or automatic research renewal. |
| EN15 | LX04 | Ordinary logout revokes only session; lost-key/role/admission cleanup repeat204 without signature/nonce, no data/session grant. Binding loss is separate recovery. |
| EN16 | LX09,LX10 | Admin/pilot revoke remains immediate and does not resurrect on device recovery. Distinguish actor/scope security reset epochs from selected binding revocation revisions. |

BASE already names current ADMIN B as eligible copied-proof victim. Keep it;
C/D denied on admin origin is not that test. Use E in a separate attacker context.
Keyboard/named target/origin/key partition and web_app_data trust must appear in
canonical UX, auth, threat model and scenario text, not just this matrix.

## Promotion to documentary re-audit readiness

Chief may set matrix stage and all seven entries to PROPOSED_FOR_REAUDIT only when:

1. Each EC has concrete canonical correction path/section and hashed integration
   evidence from the actual integrated source, with exact source HEAD recorded.
2. The canonical recommended ceremony, action counts, two-origin journey, trust
   limits, support table, lifecycle and cutover are mutually consistent. Reconcile
   all named BASE source clauses; a section saying superseded must identify its
   replacement, not leave conflicting normative text or alternatives live.
3. Source/model/structural, real isolated PG, historical native, fresh native,
   exact-head CI and independent auditor evidence remain separately labelled.
   Structural/model success is sufficient only for its own documentary claim.
4. Selected-device recovery preserves another healthy same-origin device and the
   opposite origin; actor/global reset is separate and explicit. API03 exception
   never leaks data/grants, API06/API139 semantics remain unchanged.
5. All preserved coverage/counts, frozen and historical records remain unchanged;
   meaningful consistency tests pass. No protocol approval/implementation flag set.

PROPOSED_FOR_REAUDIT means reviewable correction documentation, not auditor PASS,
native completion, current runtime deployment or permission to implement. Owner
and independent review gates remain separate. Chief fills the actual integration
refs; S5 does not invent paths/files/results from other streams.

## Evidence and expiry boundaries

Historical runtime eafb0a6 / TREE61e2288 is unchanged. WAVE02 research expiry remains
**2026-12-04T12:34:57Z**, with automatic_renewal_allowed=false. Do not copy its
successful research trials into enrollment storage/client or ownership guarantees.
No infrastructure/native study is repeated here. No IDs/keys/proofs are requested.

Run the pure structural tests (no runtime/network/DB/Telegram access):

```sh
python -m unittest discover -s tests -p test_wave03_ec_contract.py -v
```

The tests admit a fully referenced PROPOSED_FOR_REAUDIT matrix as well as an honest
pending source handoff. They reject missing refs/evidence, stale evidence hashes,
coverage loss and protocol/acceptance promotion. Semantic correctness and actual
artifact provenance still require chief review and independent contract re-audit.
