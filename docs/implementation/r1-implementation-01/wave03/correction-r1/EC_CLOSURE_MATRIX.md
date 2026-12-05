# EC01-EC07 correction matrix: partial platform-blocked submission

Overall proposal coverage: **5/7 (71.4%)**. EC03/EC06 remain open. No protocol
approval, implementation or READY_FOR_ENROLLMENT_CONTRACT_REAUDIT is claimed.
See [single partial contract](CORRECTED_CONTRACT.md) and [execution limits](EXECUTION_LIMITS.md).

## EC01 — Упростить первичный onboarding и число действий.

Status: **PROPOSED_FOR_REAUDIT**. Supplied summary, not an unavailable verbatim audit quote.

**BASE finding:** BASE selects PANEL→PRIVATE BOT; S1 minimum is 7+T+F+P+L for initial and 8+T+F+P+L for recovery, not one extra physical approval. UX-SCOPE-01 remains an audit question. The S5 narrow one-time wording does not resolve that budget. BOT→APP is already DISCARDED, NON-NORMATIVE, not a live alternative.

**Proposed reconciliation:** Use the single simplified S1 correction ceremony chosen by chief, with one common start/end and every user gesture/prompt explicitly counted. Remove superseded 7/8-action normative budgets only after replacement refs exist. Initial/recovery never becomes daily approval; enrolled user/admin remain exactly one reply tap.

**Remaining limits:** No revised S1 ceremony or measured correction action budget exists in this source branch; historical A/Desktop research daily trial is not enrollment.

Canonical correction: [section EC01](CORRECTED_CONTRACT.md).

Affected contracts and exact baseline source refs/hashes, future checks, available evidence
and refinements remain fully enumerated in [ec-closure-matrix.json](ec-closure-matrix.json).

## EC02 — Единый понятный ADMIN onboarding при независимых two-origin contexts.

Status: **PROPOSED_FOR_REAUDIT**. Supplied summary, not an unavailable verbatim audit quote.

**BASE finding:** BASE requires separate ceremony per origin and explicitly leaves UX-SCOPE-01 unresolved for audit. Key/session separation is concrete, but understandable combined ADMIN setup is not specified. Eligible admin B for copied-proof tests is already required in section9.

**Proposed reconciliation:** Present one understandable ADMIN setup journey describing both contexts, with separately bound user/admin credentials and explicit current eligibility. Chief must state the exact confirmations and completion rule of that one journey; no cross-origin key/Bearer transfer or implicit ADMIN from user trust. Preserve eligible B-victim/E-attacker trials.

**Remaining limits:** A unified presentation is not one shared security context. No new actor/client trial or two-origin storage measurement was performed.

Canonical correction: [section EC02](CORRECTED_CONTRACT.md).

Affected contracts and exact baseline source refs/hashes, future checks, available evidence
and refinements remain fully enumerated in [ec-closure-matrix.json](ec-closure-matrix.json).

## EC03 — Границы доверия/гарантий и использование стандартных механизмов.

Status: **PENDING_INTEGRATION**. Supplied summary, not an unavailable verbatim audit quote.

**BASE finding:** BASE admits own-panel intent/social-engineering assumptions and signed-request first relay. It uses standard crypto/signature primitives in a custom application protocol, not an accepted enrollment standard or proof of ownership from key possession alone.

**Proposed reconciliation:** Use S2 single minimal recommended standard-mechanism profile with explicit residual-risk statement. Match trusted Telegram update sender only through authenticated ingress; web_app_data fields/body, callback identities, forwarded data, SDK fields and HTTP submitted actor/key remain untrusted. Bind the exact reviewed intent/key/origin/scope; state that induced entry of attacker code and compromised Telegram/origin/key store are not solved.

**Remaining limits:** No standard-protocol compliance, channel binding, hardware uniqueness or anti-phishing guarantee follows from RFC names or non-extractable CryptoKey.

Canonical correction: [section EC03](CORRECTED_CONTRACT.md).

**Open blocker:** Requested S2 architecture conclusion not obtained; both old-stream attempts platform-blocked. Replacement supplied inventory only; no substitute conclusion claimed.

Affected contracts and exact baseline source refs/hashes, future checks, available evidence
and refinements remain fully enumerated in [ec-closure-matrix.json](ec-closure-matrix.json).

## EC04 — Desktop/Android/iOS storage и UX совместимость.

Status: **PROPOSED_FOR_REAUDIT**. Supplied summary, not an unavailable verbatim audit quote.

**BASE finding:** BASE proposes P-256 CryptoKey structured clone in IndexedDB but explicitly has no enrollment storage qualification. Historical A/Desktop named-app one-tap is not evidence that proposed keys persist, nor Android/iOS support.

**Proposed reconciliation:** Publish one support/qualification table with actual version inputs and UNSUPPORTED/NOT_RUN states. Test exact-origin key save/reload/sign, named-app close/reopen, restart/update, profile switch and initial/background-return. Storage loss is explicit new context, never daily approval fallback. Retain fixed WAVE02 research expiry; no automatic renewal.

**Remaining limits:** No new storage experiment or platform measurement here. Research expiry2026-12-04T12:34:57Z is historical fixed scope, not a renewable support mechanism.

Canonical correction: [section EC04](CORRECTED_CONTRACT.md).

Affected contracts and exact baseline source refs/hashes, future checks, available evidence
and refinements remain fully enumerated in [ec-closure-matrix.json](ec-closure-matrix.json).

## EC05 — Различия lifecycle, без непреднамеренной потери доступа других устройств.

Status: **PROPOSED_FOR_REAUDIT**. Supplied summary, not an unavailable verbatim audit quote.

**BASE finding:** BASE recovery increments actor/origin epoch and revokes ALL scoped devices. EN11 still says semantics chosen by S2. S1 permits continuing the same context after close; integrated cancellation marks stopped/reconciles. Old addendum conflates cancel/Back/close/timeout. These cannot all be normative unchanged.

**Proposed reconciliation:** Ordinary selected-device replacement/recovery invalidates only the selected binding lineage, sessions, pending work and nonces; preserve other healthy devices and opposite origin. Actor/global reset is a separately named explicitly confirmed exceptional operation, not default recovery. Define credential-specific revision versus actor/scope reset epoch. Explicit cancel and terminal expiry forbid activation; mere close/crash does not guarantee cancel delivery and needs status-only reconciliation with no silent finalization.

**Remaining limits:** Selected-device policy changes BASE proposed global scoped reset; S2 must publish consistent transcript/revision/receipt semantics. A stale actor-epoch model cannot prove that new policy.

Canonical correction: [section EC05](CORRECTED_CONTRACT.md).

Affected contracts and exact baseline source refs/hashes, future checks, available evidence
and refinements remain fully enumerated in [ec-closure-matrix.json](ec-closure-matrix.json).

## EC06 — Session cutover и API03/API06/API139.

Status: **PENDING_INTEGRATION**. Supplied summary, not an unavailable verbatim audit quote.

**BASE finding:** BASE already explicitly exempts API03 hash-only repeat204 cleanup after key/role/admission loss. Other protected requests require key binding. API06/API139 semantics are preserved, but later cutover still needs one explicit inventory/fence and no unsafe rollback.

**Proposed reconciliation:** Preserve API03 sole revocation-only exception with exact Host/Origin/Bearer grammar, no key/nonce/current-role prerequisite, empty204 for unknown/expired/revoked tokens. Return no data, device grant or auth success. Canonical cutover fences every legacy/unbound login/resource path, invalidates incompatible sessions and preserves API06 UUID/API139 receipt/CAS/idempotency and protected owner.

**Remaining limits:** API03 is already corrected in BASE; do not claim new runtime fix. Existing real-PG authority tests do not test unimplemented key-bound cutover.

Canonical correction: [section EC06](CORRECTED_CONTRACT.md).

**Open blocker:** Requested S2 architecture conclusion not obtained; both old-stream attempts platform-blocked. Replacement supplied inventory only; no substitute conclusion claimed.

Affected contracts and exact baseline source refs/hashes, future checks, available evidence
and refinements remain fully enumerated in [ec-closure-matrix.json](ec-closure-matrix.json).

## EC07 — Взаимная согласованность и closure matrix.

Status: **PROPOSED_FOR_REAUDIT**. Supplied summary, not an unavailable verbatim audit quote.

**BASE finding:** BASE report still says NOT_REVIEWED and READY_FOR_ENROLLMENT_CONTRACT_AUDIT; correction order supplies CONTRACT_REVIEW_CORRECTION_REQUIRED. Some lower-level wording differs from integrated cancel/recovery rules despite one selected architecture. Prior contract/102-check acceptance does not accept proposed protocol.

**Proposed reconciliation:** Chief integrates one canonical correction, explicitly supersedes stale source clauses/budgets/maps/model assertions and records exact refs for all EC01–07. Move source PENDING_INTEGRATION to PROPOSED_FOR_REAUDIT only after refs plus actual evidence and limits are filled. Preserve25 tasks/27 edges/LX12/EN16 and all NOT_RUN counts; no policy-as-PASS.

**Remaining limits:** S5 cannot declare other streams integrated, claim unavailable auditor wording, or approve protocol. Reaudit target is documentary readiness only.

Canonical correction: [section EC07](CORRECTED_CONTRACT.md).

Affected contracts and exact baseline source refs/hashes, future checks, available evidence
and refinements remain fully enumerated in [ec-closure-matrix.json](ec-closure-matrix.json).
