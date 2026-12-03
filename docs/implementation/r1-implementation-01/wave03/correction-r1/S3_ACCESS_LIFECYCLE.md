# [Burn2288 #8 | MASTER #25 | AD-02] — EC05 access lifecycle — FUNCTIONAL_TEST

Status: **PROPOSED_FOR_REAUDIT / NOT_APPROVED / NOT_IMPLEMENTED**.
Target of the integrated correction is READY_FOR_ENROLLMENT_CONTRACT_REAUDIT.
This document proposes lifecycle effects, not enrollment protocol implementation
or evidence of secure real-device storage. Code22/25, strict10/25, native0/12.

BASE `d4ed4302fe9f65b7670a94cac15c6461fe2d7a8e`, TREE
`bc2255afc41415c7eac0ba4668c5d16063d60e3d`, fetched and matched to remote.
Read AGENTS/CONTRIBUTING/ROADMAP, WAVE03 ENROLLMENT_CONTRACT and REPORT,
frozen API01–11/BC02–03, accepted API139 correction and prior S3 evidence.
EC01–07 descriptions supplied by chief are summaries of the correction order;
no unavailable longer audit text is quoted or attributed.

## 1. One recommended rule

**Add a new device without revoking another device. Replace or remove only the
explicitly selected credential in one origin.** Ordinary logout removes one
session, not device trust. Role/admission loss is a separate authorization event.
Never hide a global reset in onboarding, add, logout or ordinary recovery.

Supersede the old proposed ENROLLMENT_CONTRACT §6 paragraph beginning
“Recovery atomically increments only the selected actor/origin epoch” and S2
AUTH_CONTRACT §8 scope-wide recovery behavior. Those paragraphs are not an
approved runtime behavior; existing common docs are left intact for chief to
supersede in one integrated correction. Do not retain both competing rules.

Device means a browser application security context with an origin-specific
credential, not necessarily a physical handset. User/admin origins have separate
credential inventories; labels are hints, not identity or hardware attestation.
No linked cross-origin credential, sync, physical-device identity or storage
persistence is assumed. The enrollment root and platform compatibility remain
S1/S2/S4 audit dependencies. The ceremony must never trust the lost key alone.

## 2. State and generation rules (proposed)

Use `(actor, origin, credential_slot_id, generation)` for a credential version.
A new slot begins at generation1. A slot never moves between actors/origins.
Removing or replacing a slot increments **only that slot's** generation using
CAS. Old key versions are permanently revoked; their identifiers/generations and
revocation tombstones are never reused, decremented or deleted by cleanup.
Replacement activates a new public-key commitment at the new generation; it
cannot overwrite the old key or mutate its historical receipt. Ordinary ADD
creates a fresh slot and does not touch existing slot generations.

Separately, `authorization_epoch(actor, origin)` fences device trust when access
to that scope is actually lost. ADMIN revoke advances the admin epoch. If that
also removes the last effective admission source, advance the user epoch too.
Pilot removal with continued ADMIN/public/other independently valid admission
does not advance either epoch. Actual total admission loss advances both epochs.
These are logical proposed fields, not new runtime tables or implemented API.

Every protected request checks current role/admission/account/consent guards,
active slot generation and captured current authorization epoch, plus the
audited session/key proof. Cached capabilities or a valid signature never
substitute for live authority. A session binds to exactly one credential version
and origin. Lost authority cannot be repaired by ADD, recovery, old receipts,
environment import or bootstrap. Regrant/readmission requires a fresh reviewed
trust ceremony for affected revoked versions; old keys/sessions/pending intents
never become active again just because access returns. Healthy scopes retain
their existing trust and daily one-reply-tap entry.

No account-wide enrollment epoch is incremented by normal device management.
Do not use the roster revision as a device generation. Read/list ETags may change
without invalidating independent credentials. Per-target CAS permits different
devices to be replaced concurrently while authorization stays valid.

## 3. Exact operations and visible effects

All UI strings below are proposed control copy. Bracketed labels are safe display
values from an authenticated inventory, never raw IDs/secrets in URLs. A unified
ADMIN onboarding presentation must still obtain independently authorized user
and admin origin contexts; selecting one never silently changes the other.

| Operation / confirmation | Target before → after | Other healthy contexts | Result copy |
|---|---|---|---|
| Ordinary logout: «Выйти из этой сессии» | Presented scoped session active→revoked; credential stays active | Same-origin sessions/keys, other origin and actors unchanged | «Эта сессия завершена. Подключение устройства сохранено.» |
| Add: «Подключить это устройство» | New independently confirmed origin key absent→active fresh slot; no old target | All existing credentials/sessions unchanged | «Устройство подключено для [панель]. Другие подключения сохранены.» |
| Remove ONE: «Отключить [подключение] для [панель]» | Selected active slot g→revoked g+1; all sessions/nonces/pending operations bound to that version deny | Other slots same origin, other origin, other actors unchanged | «Выбранное подключение отключено. Остальные подключения сохранены.» |
| Known lost target: «Заменить [потерянное подключение] для [панель]» | Atomically selected old version revoked; new independently confirmed key active at g+1 | Every unselected slot and other origin/actor unchanged | «Выбранное потерянное подключение заменено. Остальные подключения сохранены.» |
| Lost target not identifiable: «Подключить новое без отключения старых» | Add fresh slot only; no claimed lost-target revocation | All old slots/sessions remain unchanged | «Новое подключение добавлено. Потерянное подключение не определено и НЕ отключено. Проверьте список подключений.» |
| Revoke ADMIN via API06/API139 | Current ADMIN→revoked; all actor admin trust becomes permanently unusable; user trust survives only while independently admitted | Other actors unchanged; see conditional cases below | «Права администратора отозваны. [Пользовательский доступ сохранён / Доступ к пилоту также отсутствует].» |
| Remove pilot membership via API09 | Membership active→revoked; evaluate actual effective admission | ADMIN and any independent admission are not removed | «Допуск по этому назначению отозван. [Доступ сохранён по другому основанию / Доступ закрыт].» |

Before removing/replacing one credential show panel, safe credential fingerprint,
creation/last-use time and «Это отключит только выбранное подключение и все его
сессии. Другие подключения останутся активны.» Last-use/labels cannot prove which
physical device was lost. Selection requires immutable server handle+generation
review; never choose by IP/user agent alone. Missing/ambiguous target does not
default to “all”. A new key must prove possession before activation, without
authorizing effects from a guessed target or copied proof alone.

If the actor cannot identify the lost credential, recommend only explicit ADD
after the independently confirmed ceremony, then authenticated credential
inventory management. The loss of the Telegram account/root has **no automatic
recovery path** here: fail closed, do not reassign identity or bootstrap A.
An all-device emergency reset, if desired later, is a distinct product-scope
decision with explicit origin/impact inventory, warning and confirmation. It is
not included as an enabled operation or fallback in this recommendation.

## 4. Conditional authority boundaries

The machine-readable [matrix](lifecycle-matrix.json) makes before/after effects
explicit for each origin, other healthy devices and other actors.

- ADMIN revoked while independently admitted pilot (or public admission): admin
  trust denied permanently, user trust/sessions unchanged. No pilot removal.
- ADMIN revoked with no remaining effective admission: admin and user access
  deny; both authorization epochs fence old credentials. No membership deletion
  is invented to obtain this result; it follows from current R1 admission.
- Pilot membership removed while current ADMIN or another admission remains:
  both origins keep their previous eligibility. Removing a pilot never revokes
  ADMIN. The actor is not actually excluded from all access by that one command.
- Final effective admission lost: all affected credentials on both origins deny
  immediately; preserve data and role history. If a valid current ADMIN still
  confers admission, this case's precondition is false. Do not create a new
  “exclude user despite ADMIN” operation under API09.
- Protected Global_admin cannot lose ADMIN, be blocked/deleted/reassigned or
  lose its effective admission through these lifecycle operations. Attempts use
  existing PROTECTED_OWNER behavior and leave credentials/epochs/data unchanged.
  A may log out or explicitly remove its own selected credential; protection of
  role is not a permanent-device exemption. Losing the last A device does not
  authorize a bootstrap/password bypass or silent new key grant.

All mutations preserve other actors, account/identity, wallet, ledger, owned
works/jobs/media and audit history. Access denial does not delete assets, cancel
trusted settlement, refund or stop already-authorized background reconciliation.
No financial operation, user creation or account merge is part of recovery.

## 5. CAS, ordering, receipts and races

For proposed ADD/remove/replacement commands, canonical intent binds actor,
operation kind, exact origin, target slot+expected generation (or explicit null
for ADD), new key thumbprint when applicable, captured authorization epoch,
reason and operation UUID. Confirm the whole immutable intent; no widening or
substituting targets after confirmation. Domain authority mutations retain their
existing revision/Idempotency-Key/body/API06 UUID/API139 target semantics.

At commit, check current authorized actor, target ownership, captured epoch and
target generation under one transaction before activating/revoking trust. Use a
consistent short authority→epoch→slot lock order. This does not hold a DB lock
during human confirmation. Independent trust confirmation is necessary but does
not bypass current guards, CAS or role/admission loss.

| Race/retry | Required outcome |
|---|---|
| Two different replacement intents, same target g | Exactly one activation at g+1; loser STALE_CREDENTIAL conflict, no activation/revocation of winner; rereview/reconfirmation required |
| Replacements of different targets, same origin | Both may commit if each target CAS and authority remain valid; no shared generation bump that invalidates the other |
| Replace vs remove same g | One winner; losing replace must not reactivate removed key; losing remove must not revoke newly installed g+1 implicitly |
| Authority loss vs device completion | Serialized with authority decision: completion after loss denies; completion before loss is fenced by that loss; no post-revoke live key |
| Exact duplicate successful replacement | Return original safe metadata receipt only; no second slot increment/activation/session grant; evaluate new active version as described below |
| Same UUID, changed target/key/origin/reason/generation/actor | IDEMPOTENCY_CONFLICT; no side effects |

Successful replacement receipt stores immutable original old intent **and** new
credential slot/generation/thumbprint/epoch. Completion retry presents fresh PoP
of the same new key for a receipt-specific nonce and current authorization;
evaluate the stored new active generation, not the captured old generation of
the already completed intent. No bearer/key material is returned from a receipt.
If new key is later revoked/replaced or authority epoch changes, the receipt is
historical only and cannot reacquire trust. Lost new key cannot resolve a receipt
as a new key. Request with unknown outcome first reconciles the original intent;
it must not create another replacement/new operation blindly.

Revocation-only remove receipts can return the same safe terminal metadata to a
currently authorized caller without requiring possession of the removed key;
they do not authorize a new key or session. API03 remains its separate exception:
hash-only scoped token revoke and repeat204, including stale/unknown token or
lost role/device, with existing Host/Origin and Bearer grammar; no key/nonce or
current role may prevent this cleanup. It returns no actor/profile/trust. It
revokes only the presented session, never its credential, other session or scope.
API06/API139 retain current actor-before-replay and immutable Member receipts;
do not retrofit the proposed device-receipt rules onto those existing routes.

Pending intent/nonce binds affected slot generation and epoch. Replacement or
remove invalidates old-version pending/nonces; ADD leaves independent pending
intents alone. Role/admission epoch change invalidates all pending/nonces for
the affected actor/origin. Regrant does not resurrect them. Cleanup cannot erase
fencing tombstones. “Cancel pending” is not “remove active device”.

## 6. Evidence, validation and integration

Actual current R1 functional evidence: source WAVE03 S3 commit
`f508ba2a82d1c6bd8e9454309b68af26e2594135`, TREE
`4848271a12c912ac87a3e71ac8bee88a3bc152e7`, report
[S3_ACCESS_REPORT](../S3_ACCESS_REPORT.md):3 new loopback HTTP/PG cases,
42 targeted PASS, no skips. Source WAVE02 tests prove independent pilot/ADMIN
access transitions. These prove current implemented role semantics, not device
generations, storage, encryption, cryptographic holder binding or proposed races.

The optional structural tests validate this matrix's lifecycle blast radius,
mutual exclusivity of admission conditions and concurrency specification. They
are specification checks only, not a simulator or runtime/native evidence.
No redundant PostgreSQL replay is needed; no DB/container is used this correction.

Actual correction validation: existing locked WAVE03 Python environment,
`python -m pytest -q -ra -p no:cacheprovider tests/test_wave03_ec_lifecycle.py`
gave **11 PASS, 0 FAIL/ERROR/SKIP, no warnings**, 0.05s. No dependency was added.
The tested revision is BASE plus the two proposed documents and structural test;
this result paragraph was added after the run. `git diff --check` passes. These
are structural consistency results only. Publication HEAD/TREE is reported in
the existing chat; no self-referential commit hash is embedded here.

Chief must supersede contradictory scope-wide recovery/blanket pilot-exclusion
wording in the integrated common contract, align S2 generation/receipt rules and
S1/S4 control copy, then send one proposal for independent re-audit. EC06 cutover,
crypto/channel trust, platform persistence and authorization roots remain other
contract dependencies. No new endpoints, dependencies, migrations, runtime edits,
shared-doc edits or research expiry renewal are included. WAVE02 expiry remains
2026-12-04T12:34:57Z. Target re-audit readiness is not protocol approval.
