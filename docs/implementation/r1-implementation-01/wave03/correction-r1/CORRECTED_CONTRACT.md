# Corrected enrollment proposal — partial contract correction R1

`[Burn2288 #8 | MASTER #25 | AD-02] — CONTRACT CORRECTION R1 — FUNCTIONAL_TEST`.

## 1. Status and authority

**PARTIAL_EC03_EC06_PLATFORM_BLOCKED. NOT_READY_FOR_ENROLLMENT_CONTRACT_REAUDIT.**
Five EC items have concrete documentary corrections prepared for review; EC03
and EC06 still lack the requested architecture conclusion. Neither protocol
approval, implementation nor deployment is authorized. Product acceptance stays
code22/25, strict10/25, native0/12. The owner's
[correction order](../../sources/OWNER_WAVE03_CONTRACT_CORRECTION_R1.md) supersedes
the previous contract-audit submission, which received
CONTRACT_REVIEW_CORRECTION_REQUIRED rather than protocol approval.

This is the single current integration of the available correction results.
It selects one onboarding candidate and one lifecycle recommendation. It does
not invent the missing S2 review or silently treat it as completed. See
[execution limits](EXECUTION_LIMITS.md) and the [seven-item matrix](EC_CLOSURE_MATRIX.md).

## 2. EC01 and EC02: one simpler onboarding recommendation

Select **initial keyboard WebView → explicit Connect/sendData → actual private
Telegram sender update → named target with fresh HMAC and the original local
key**. This is a qualification-gated proposal, not an implemented or measured
end-to-end flow. [S1 comparison and traces](S1_ONBOARDING_COMPARISON.md) assess
manual code transfer, keyboard transport, named/inline/write permission, current
Telegram OIDC/PKCE, WebAuthn and cross-origin sharing alternatives.

| Scenario | Proposed baseline, not a native measurement |
|---|---|
| One panel from the intended keyboard entry | 3 actions: open keyboard view, Connect/sendData, open named continuation |
| Direct named link first | 5 actions plus applicable prompts/navigation |
| Both panels for a new ADMIN context | One guided checklist;8 actions baseline, two separate registrations |
| ADMIN only / user context already connected |4 actions from the wizard, no repeated user registration |
| Ordinary already connected user/admin | Exactly one reply tap; additional approval/prompt prevents its one-tap PASS |

Add every actual Telegram/OS/legal/focus/input interaction. The former manual
PANEL→PRIVATE BOT trace required at least7 actions with one paste; it is retained
for comparison only, not a second selected fallback. A unified ADMIN checklist
organizes steps and progress; it shares no key, secret cookie, credential or
automatic grant between origins. One confirmation does not provision both panels.

The supported SDK transport closes the keyboard view. It does not prove receipt,
binding, storage continuity or login. No automatic named-opening race after close
is assumed. If the original key is unavailable in the named context, this path is
unsupported for that client configuration; it must not silently create a replacement.

## 3. EC03: documented field boundaries, missing architecture conclusion

S1's official-source research establishes that `sendData` is keyboard-only and
`web_app_data.data`/`button_text` may be arbitrary. The actual incoming message
sender through the bound bot's trusted ingestion is distinct from the payload's
claims. SDK return, a label, a requested scope or a delivery notification is not
an authenticated session or permission. Current authority/admission/consent and
the final named surface's signature/key requirements remain separate.

These are source-backed requirements and limitations, **not the absent S2
architecture conclusion**. The requested evaluation of the new candidate's trust
composition and its alignment with functional acceptance remains open. No new
wire protocol, cryptographic mechanism or executable security model is supplied
as a substitute for the platform-blocked task. This gap prevents global reaudit
readiness even though the other documentary corrections are available.

## 4. EC05: non-destructive access lifecycle

Adopt the exact [S3 lifecycle](S3_ACCESS_LIFECYCLE.md) and its10-case
[matrix](lifecycle-matrix.json):

| Operation | Exact affected trust | Other healthy contexts |
|---|---|---|
| Ordinary logout | Presented scoped session only; API03 repeat204 | Device key, other sessions/devices/origin unchanged |
| ADD device | Fresh independently confirmed slot | No old credential/session revoked |
| Remove one device | Selected slot/version and its sessions/nonces | Other slots/origin/actors unchanged |
| Replace identified lost device | Selected old version revoked; new key in the next slot generation | Unselected healthy contexts unchanged |
| Lost device cannot be identified | Explicit ADD; state that the lost device has NOT been revoked | No hidden global reset |
| Revoke ADMIN | Admin trust denied; user access survives only with independent admission | Other actors unchanged; no pilot removal invented |
| Remove pilot membership | Re-evaluate effective admission | Does not revoke ADMIN or independent admission |
| Actual effective admission loss | Affected actor's access denied on both origins | Other actors/data/history preserved |

Per-credential generation handles selected removal/replacement; authorization epoch
handles actual loss of the relevant access right. Ordinary device management never
increments an account-wide enrollment epoch. CAS, immutable receipts and exact
target selection preserve independent replacements. Old versions never revive
after regrant/retry. Global_admin role protection, account data, wallets, work and
audit history remain intact. Emergency all-device reset is a separate product
decision, not an enabled operation or recovery default in this recommendation.

## 5. EC04: clients, storage and observable UX

[S4 client/storage matrix](S4_CLIENT_STORAGE_UX.md) distinguishes actual historical
A/Desktop7.4.7.0/Windows10.0.19045.0 research launch observations from all new
enrollment properties, which remain UNKNOWN/NOT_RUN on Desktop, Android and iOS.
It specifies72 future scenario cells across launch/close/restart/account/eviction
and origin transitions. Equal origin alone does not establish equal WebView
storage partition or access to the same retained CryptoKey.

Use the existing design system and explicit prepare/Connect/dispatched/return/
waiting/confirmed/cancel-unknown/unsupported/recovery states. No prepared interface
is wired to authorization. Sent/closed is not connected; close is not durable
cancel. A server-confirmed outcome is required before displaying completion.
There is no key export, URL-imported context or automatic registration fallback.

## 6. EC06: existing compatibility requirements, review still open

Existing API03 hash-only scoped revocation and repeat204, including loss of role,
admission or device, must remain available. It grants no data, key, session or
identity. API06 UUID transport and API139 immutable receipts/CAS/current-authority
semantics remain unchanged. Current source/runtime and data are not modified.

The previous submission documented legacy-session handling and coordinated
transition requirements. Their applicability to the corrected onboarding/lifecycle
requires the requested S2 architecture conclusion, which was not obtained. This
document records the compatibility constraints; it does not claim that missing
transition review was completed. No deployment/cutover/rollback is performed.

## 7. EC07: one active proposal and honest provenance

The previous WAVE03 contract/source reports, matrices and abstract models are
historical d4ed430 submission evidence, not the current recommendation. Headers
and the [source index](SOURCE_INDEX.md) identify that boundary. Original25 task
records,27 edges,LX01–LX12 and16 enrollment scenarios/statuses are preserved;
the correction matrix separately lists refinements and current limits.

Current structural tests verify document integrity and scope, not a real protocol.
Historical model tests do not establish this correction's behavior. Public baseline
text snapshots make the evidence reproducible in test-containers that deliberately
exclude `.git`; they add no runtime dependency or private repository metadata.

## 8. Runtime, expiry and next dependency

Runtime remains eafb0a60a17519a0b8867d1734a0b4fd34d057f7 / TREE
61e228844622dd5a187281b998bb3a7fbcc620f6. No new bootstrap, native study,
infrastructure qualification, protocol implementation, deployment or financial
operation is performed. WAVE02 research expiry remains2026-12-04T12:34:57Z with
no automatic renewal; it is not a permanent product mechanism.

The missing EC03/EC06 conclusion must be obtained through an allowed review
process before closing all seven and declaring READY_FOR_ENROLLMENT_CONTRACT_REAUDIT.
The new S2 replaces the owner's retired read-only chat for context/inventory; that
successful inventory is not evidence that the earlier blocked task was completed.
