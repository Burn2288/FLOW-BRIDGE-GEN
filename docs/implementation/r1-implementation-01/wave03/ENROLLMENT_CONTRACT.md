> **Historical d4ed430 WAVE03 submission, CONTRACT_REVIEW_CORRECTION_REQUIRED.**
> The text below records that earlier submission, not the current recommendation
> or readiness. See [current partial correction](correction-r1/CORRECTED_CONTRACT.md)
> and [source index](correction-r1/SOURCE_INDEX.md). EC03/EC06 remain open.

# WAVE03 — integrated enrollment contract proposal

`[Burn2288 #8 | MASTER #25 | AD-02] — Enrollment contract — FUNCTIONAL_TEST`.

## 1. Authority, scope and interpretation

This is the single proposed architecture submitted for independent contract
audit under the [owner's WAVE03 order](../sources/OWNER_SWARM_WAVE03_ORDER.md).
The owner permits design of exceptional initial/new-device confirmation and
defined recovery. Ordinary entry on an enrolled context remains one reply tap
for both user and admin. There is no mandatory per-login approval.

This proposal does not authorize implementation of the protocol, deployment,
device registration, authentication acceptance, frozen-file edits or merge.
WAVE02's owner-provided PASS_FOR_WAVE02_ENGINEERING_SCOPE accepts its intermediate
engineering result, not this new trust design or final R1 acceptance.

The contract comprises this integration document, the
[S2 auth specification](S2_AUTH_CONTRACT.md),
[S2 threat matrix](S2_THREAT_MATRIX.md),
[S1 UX and action counts](S1_TELEGRAM_UX_CONTRACT.md),
[proposed frozen-UX addendum](S5_PROPOSED_UX_ADDENDUM.md), and
[qualification matrix](QUALIFICATION_MATRIX.md). This document resolves integration
choices; detailed auth parameters belong to S2 and user messages/action accounting
to S1. Qualification never overrides a security condition. Source reports are
provenance, not separate accepted protocols.

## 2. Device and origin boundaries

A device binding means a local application security context holding a key for
one actor and one exact origin/scope. It is not hardware attestation or proof of
a unique physical machine. Separate Telegram profiles, cleared storage and a
different origin can require separate binding. User and admin do not share keys,
session credentials, arbitrary cross-origin storage or cached authority.

| Scope | Exact origin | Persistent reply label | Independent prerequisite |
|---|---|---|---|
| user | https://flowgen.jcmir.ru | Приложение | Current admission, legal consent, own actor |
| admin | https://admin.flowgen.jcmir.ru | Админ панель | Current ADMIN, legal consent, protected-owner rules unchanged |

**UX-SCOPE-01 — explicit audit question:** the candidate uses a one-time ceremony
per origin/security context, with several physical gestures. It does not interpret
the owner's exception as approval of one ceremony silently provisioning both
origins, or as a promise of one extra physical click. If the owner/auditor requires
one physical confirmation for both contexts, this proposal needs revision before
implementation. No cross-origin key-sharing shortcut is implied.

## 3. Selected ceremony and independent trust

The single selected direction is **personally opened PANEL → PRIVATE BOT**.
S1's original bot-to-app alternative is discarded and not an implementation option.

1. The legitimate person opens the correct official surface. Platform Launch and
   existing legal consent remain separate, counted events.
2. The local context creates its own key and proves possession. An enrollment
   transaction fixes actor, origin, scope, key, purpose and transaction identity
   before showing its one-time code. A copied Telegram proof alone creates no
   usable session, durable device trust, account/wallet or unsolicited approval.
3. The person transfers only the code shown in their own official panel into their
   existing private bot conversation. The code never travels in URL/startapp,
   fragments, redirect parameters, auto-filled messages or a shared secret link.
4. A trusted Telegram bot update establishes the confirming actor and matches the
   exact immutable transaction. The bot does not offer a blind approval list for
   HTTP-submitted requests. Knowing the code of an attacker's own pending request
   does not give the attacker a Telegram update from the victim.
5. Confirmation alone is not session issuance. The exact original local key must
   finish the transaction with fresh proof of possession; authority/admission/
   consent and lifecycle are checked again atomically before a scoped session.
6. Cancellation, expiry, mismatch or uncertain outcome never triggers silent
   enrollment, key replacement, scope upgrade or a new automatic mutation.

If the human actively enters an attacker's code, the bot can observe account
control but cannot prove the human understood the intended device. This social
engineering limitation is explicit. Messages warn against codes from people,
support or unknown requesters; the code must come from the personally opened
official surface. Compromised Telegram account, origin execution/XSS or key store
is not declared safe merely because a key is non-extractable.

## 4. Daily one-tap path

For a qualified enrolled context: one reply tap → public scope-matched transition
→ registered named target → automatic fresh Telegram proof and enrolled-key checks
→ current server authority/admission/consent → correct scoped session and own data.
Network round trips and signing are automatic; any extra bot approval, code entry,
OS unlock/biometric or Launch prompt in that run prevents its daily one-tap PASS.

The public transition authenticates nobody and reads/forwards no proof. Session
expiry or ordinary logout does not silently erase the device binding or require
confirmation every login. Missing/revoked key is explicitly setup/recovery or deny,
not an unsigned or signature-only fallback. Role revocation still denies access.

## 5. Lifecycle and API security details

The following selected values are proposals for audit, not deployed settings.
Detailed encodings and schemas are in S2 sections3–9.

| Parameter | Proposed exact value / behavior |
|---|---|
| Local key | Origin-specific non-extractable WebCrypto ECDSA P-256, SHA-256; IndexedDB structured clone |
| Request proof | RFC9421 `ecdsa-p256-sha256`, fixed64-byte r||s; RFC9530 SHA-256 Content-Digest over exact bytes; no claim of OAuth DPoP compliance |
| Transcript/key identifier | RFC8785 JCS SHA-256 commitment; RFC7638 public JWK thumbprint; immutable actor/origin/scope/key/purpose/transaction/epoch |
| Confirmation code | Client CSPRNG128 bits,26 uppercase unpadded RFC4648 base32 characters; display only after prepare; server HMAC lookup, no raw-code logs |
| Transaction | Absolute300s; ISSUED → WAIT_CONFIRM → CONFIRMED → ACTIVE; EXPIRED/CANCELLED/DENIED terminal |
| Nonce | Server CSPRNG32 bytes,60s TTL, one operation/subject/key/origin/scope/epoch/body digest; atomic consumption with effect |
| Request freshness | Created within30s; signed lifetime≤60s and not beyond nonce deadline; reject duplicates/ambiguous encodings |
| Session | Existing fixed600s, no sliding TTL/refresh token; linked to enrolled key and current epoch |
| Limits | Max5 active keys and3 pending transactions per actor/origin; begin5/actor/origin/hour and20/source-IP/hour; failed confirmation5/actor/minute; nonce10/key/minute, max10 outstanding |
| Ephemeral retention | Transaction/code lookup until deadline+60s; nonce until deadline+60s; bot dedup receipts30days; revocation/epoch tombstones never reset by cleanup |
| Request size | JSON≤12KiB, launch proof≤8192 bytes; closed fields, exact Host/Origin, no auth query/fragment/identity URLs |
| API compatibility | API01/02 data DTOs preserved with proposed key-bound signature extension; API03 cleanup exception below; API06/API139 command/receipt semantics unchanged |

New wire paths are documentation-only POST names under
`/api/v1/device-contract/`: begin, prepare, status, finalize, challenge and cancel.
They receive no frozen API numbers and are not registered. Begin accepts optional
explicit `terms_version`; prepare fixes the tuple before code display. Status is
key-proven and returns no other actor's data. Finalize activates one credential
without issuing a session or consuming the login proof; the subsequent automatic
API01 exchange alone issues the bound session. Current server authority and
consent are checked at each commit, not inferred from a key or cached role.

### Cancellation and close: explicit integration rule

Back/cancel first marks the local intent stopped durably, stops polling/finalize
and invalidates detached presentation callbacks. For an existing transaction the
client may obtain a fresh purpose=`cancel` nonce and send key-signed
`POST .../cancel` body `{transaction_id,transcript_digest}`. It uses the same
RFC9421 profile and exact original candidate key; cancellation never accepts a
replacement key or creates trust. A valid cancellation under the tuple's original
key may clean up after authority/epoch loss: it can only remove pending rights.

The server serializes cancel with confirmation/finalize. ISSUED, WAIT_CONFIRM or
CONFIRMED becomes CANCELLED; pending code, confirm eligibility and other nonces
are invalidated atomically. Retain the cancellation receipt until transaction
deadline+60s. With a fresh valid key proof, repeating that intent returns the same
safe200 receipt and no effect. If activation committed first, return409
`ALREADY_ACTIVE`; cancellation must not pretend to revoke the active credential.
Use the separately named device-revoke flow instead. After retention expiry,
expired/unknown transaction denial never authorizes or restarts anything.

The challenge operation permits purpose=`cancel` for an original transaction key
while its cleanup record is retained, including terminal/epoch-invalidated state;
this exception cannot obtain login/resource nonces. A cancel nonce created after
the300s enrollment deadline can only expire within the cleanup retention horizon,
and can never reactivate that enrollment. The equivalent `status` read may inspect
a retained cancellation/finalization receipt with original-key proof and generic
failure for unavailable records; it grants no session or new binding.

Closing/crashing the WebView does not guarantee delivery of a cancellation. A lost
response is shown as unknown/stopped locally; reopening reconciles status only,
never auto-finalizes an intent locally marked stopped. If local state itself was
lost, no background recovery/finalization is attempted. Remaining pending state
expires at the fixed deadline, or the actor can cancel pending transactions in
the private bot. Late confirmations cannot activate a server-CANCELLED intent.

### API03 revocation-only exception

Preserve `DELETE /api/v1/session` hash-only revocation and repeat204, including an
unknown/expired/revoked/deleted token and role/admission/device loss. Retain exact
Host/Origin checks and existing scoped Bearer grammar; no key/nonce/current-role
precondition may prevent this cleanup. It returns no actor/profile, credential,
device/session grant or authentication success. All data reads, protected commands
and new session issuance still require the bound key. A stolen bearer can at most
trigger revocation denial of service through API03; it cannot read data or create
trust. No other Bearer-only compatibility/data route is retained at cutover.

Abstract model results are not cryptographic proof, real DB concurrency, production
implementation or native channel qualification. Crypto/library conformance vectors,
transport parsing, receipts and actual storage require later implementation tests.

## 6. Recovery, revocation and data preservation

Recovery repeats an independently confirmed ceremony with an explicit replacement
purpose; a missing/lost key is never its own sole recovery root. The exact S2
revocation boundary must invalidate the affected old keys/sessions/pending intents
without restoring roles, admission or consent. No Global_admin password/bootstrap
bypass is introduced; possession of an enrolled key grants no ADMIN capability.
Loss of the Telegram account does not authorize support, an arbitrary admin or a
copied proof to reassign identity. Data, wallets, works and audit history remain.

Ordinary logout, forgetting/revoking a device, changing role/admission and recovery
are distinct operations. Their names and consequences must remain visible.
Recovery atomically increments only the selected actor/origin epoch, revokes all
old scoped keys/sessions/pending/nonces, then activates the new key. Two recoveries
capturing the same old epoch have at most one winner. A completed finalization
receipt records both the immutable old intent and the new active credential/epoch;
its retry checks the new active epoch with fresh original-key PoP, never increments
again or treats the captured old epoch as a fresh pending intent. Later revoke or
epoch change invalidates that receipt as a means of obtaining active trust.
Admin revoke invalidates admin credentials permanently; regrant does not resurrect
them. Admission exclusion invalidates both origins. Device-management commands in
the private bot are the specified revocation path; no unspecified web management
screen is needed to implement this candidate.

## 7. Existing API compatibility and rollout gate

No protocol route, DB table, migration, key persistence or bot command is implemented
in WAVE03. Before later implementation the audited plan must cover every existing
login path/version and protected session consumer: an old signature-only/Bearer
path cannot remain an alternative bypass of the new holder-bound requirement.
Existing sessions require an explicit invalidation/compatibility policy.
API06 UUID transport, API139 receipts, CAS/idempotency and protected A are preserved;
authentication changes do not authorize altering their mutation semantics.

## 8. Presentation and client qualification

[S4's prepared component](S4_UI_REPORT.md) exposes only presentation and intent:
11 states, two scopes, shared design system, focus/live status, Back/cancel and
duplicate-intent guards. It is not imported by production shells, calls no SDK,
network or storage, and cannot make an authentication or role decision.

Desktop/Android/iOS support is a qualification gate, not inferred from WebCrypto
availability or one Desktop version. Required checks include persistent key
storage across named-app close/reopen, restart and update; profile/origin isolation;
background/return during the code ceremony; first-use prompts; actual daily action
counts; and safe unsupported-client behavior. Storage loss is a new security
context, not an excuse for approval on every ordinary login.

## 9. Qualification and evidence boundaries

The [machine-readable matrix](qualification-matrix.json) preserves all25 original
criteria and27 dependency edges, all LX01–LX12 and16 proposed EN lifecycle/threat
variants. They remain NOT_RUN/UNACCEPTED until actual qualifying execution.
For copied-proof tests use an eligible C/D user victim and a current ADMIN B victim
for the respective origin, with E on a separate attacker context. Merely denying
non-admin C/D on admin origin cannot demonstrate holder binding.

[Real actor/client inputs](REAL_ACTOR_CLIENT_PLAN.md) are needed for later trials,
not to review this design. No IDs/accounts are fabricated or requested prematurely.
Code22/25, strict10/25 and native0/12 remain unchanged.

## 10. Audit submission and later implementation gates

The chief resolves the eight W03 architecture choices and verifies the ten
documentary entry conditions in the matrix, with precise references. The integrated
report/final PR receipt identifies exact candidate HEAD/TREE, source revisions,
tests and CI separately from deployed eafb0a6. Readiness is for contract review.

Independent audit must review first-presenter/attacker-key enrollment, recovery,
origin isolation, request/session binding, compatibility, UX-SCOPE-01 and actual
client assumptions. Findings must be resolved and implementation explicitly
authorized before protocol code, endpoints, storage, migrations or actual enrollment
trials begin. READY_FOR_R1_IMPLEMENTATION_01_FINAL_AUDIT is not assigned here.
