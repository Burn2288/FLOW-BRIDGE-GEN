> **Historical d4ed430 WAVE03 submission, CONTRACT_REVIEW_CORRECTION_REQUIRED.**
> The text below records that earlier submission, not the current recommendation
> or readiness. See [current partial correction](correction-r1/CORRECTED_CONTRACT.md)
> and [source index](correction-r1/SOURCE_INDEX.md). EC03/EC06 remain open.

# S2 — Enrollment threat matrix and verification record

`[Burn2288 #8 | MASTER #25 | AD-02] — WAVE03 — FUNCTIONAL_TEST`.

DESIGN_ONLY; companion to [normative candidate](S2_AUTH_CONTRACT.md). No protocol
has been approved or installed. Target: READY_FOR_ENROLLMENT_CONTRACT_AUDIT,
not product readiness. Code22/25, strict10/25, native0/12 unchanged.

## Attacker and assumptions

D may know C's fresh, valid, unused Telegram initData; initiate arbitrary HTTP
requests with correct Origin/Host; generate arbitrary keys; race/replay exchanges;
open both public URLs; send commands from D's real Telegram account; copy a bound
session token or the complete login request. D cannot sign with C's locally
retained key, send a new private bot message as C, modify genuine panel code,
read C's local enrollment code/key, or break TLS/crypto under the positive model.
No assumption that Origin/Host, labels, user-agent or knowledge of initData makes
D a trusted presenter. C may have no existing key: initial trust cannot depend
on an already-enrolled credential.

The ceremony requires C to copy only the code generated in C's genuine local-key
pane. Blind approvals do not exist. Socially engineered C entering D's code is an
explicit counterexample, not silently treated as an attack this protocol stops.
Same-origin XSS, Telegram/account/bot-token compromise and malware defeat trust
roots; software nonextractable keys do not claim hardware isolation.

## Mandatory invariants and attack outcomes

| ID | Trigger | Required outcome/mechanism | Evidence and limit |
|---|---|---|---|
| E01 | D presents C's copied proof before C | Unknown KD cannot receive a usable session; begin can create only ephemeral TD | Abstract first-presenter test; implementation/native NOT_RUN |
| E02 | D submits enrollment with KD and C's proof | No push/Yes button, no enrollment from web input alone; code TD must arrive from C in trusted private bot update, then KD PoP | Protocol sections2/5; no account changes |
| E03 | C confirms local TC while TD exists | Only TC immutable KC/origin/scope/purpose tuple confirms; D cannot finalize TC | Model first-presenter case |
| E04 | D sends TD code as D, changes scope/purpose, forwards/edits/group-sends command | Sender/actor, scope, purpose and trusted new-private-message checks reject without burning legitimate code | Parameterized abstract confirmation cases; Telegram transport parsing not modeled |
| E05 | Generic callback “approve latest device” | Not a permitted message or state transition | No blind approval surface in candidate |
| E06 | Candidate has no private key, swaps KC after confirmation or finalizes as another actor | Prepare/finalize PoP or immutable tuple/HMAC actor check rejects | Model key-possession cases; crypto verifier not implemented |
| E07 | Repeat authenticated Bot API update | Receipt keyed bot/update/tuple, no second activation or changed binding | Model update idempotency/rebinding test |
| E08 | Same proof exchanged concurrently by two enrolled keys/scopes | At most one session commit; failed attempt changes no nonce/proof/session state | Model serialized permutations; WAVE02 real PG is separate historical evidence |
| E09 | Wrong origin/scope/key/actor/body or stale nonce/proof | Deny before atomic consumption/effects | Parameterized model failed-exchange tests; actual canonicalization not modeled |
| E10 | Stolen bound bearer or relayed complete login request | No protected data/authority access without enrolled-key signature; API03 cleanup alone permits revocation denial of service, no data/session issuance | Model wrong-key/resource and cleanup cases; full HTTP transcript relay not implemented |
| E11 | Duplicate prepare/finalize/result lost | Completed finalize receipt checks original K and current activated NEW epoch before pending old-epoch/TTL checks; no second increment/activation. Lost login response requires new launch, no cached raw bearer | Model ordinary/recovery receipt retry and invalidation tests; actual HTTP receipts/nonces pending implementation |
| E12 | Session read/poll, cleanup after role/admission/device loss, elapsed600s | Data reads enforce fixed expiry/PoP. API03 hash-only cleanup remains repeat204 for well-formed unknown/expired/revoked/deleted tokens with exact origin/scope; no nonce/key requirement | Model parameterized cleanup, grammar/origin oracle, cross-scope and expiry cases; native behavior NOT_RUN |
| E13 | Confirmation before PoP or at deadline | No activation/session; exact transaction expiry300s, nonce60s | Model preparation/expiry cases |
| E14 | Admin revoke/admission exclusion races auth | Serialized current-policy/epoch recheck; earlier login denied on next resource access; regrant never revives old key | Model admin revoke/regrant and recovery epochs; real PG locking design needs audit |
| E15 | Two recoveries confirmed under same old epoch | One finalization wins; other fails epoch; old scoped keys/sessions invalid | Model recovery-order permutations |
| E16 | User-origin request/key used for admin; admin scope returns to user | Separate key/origin/session registration; no cross-origin signing proxy or automatic authority | Model login scope/origin cases; S3 review dependency |
| E17 | New actor/pending ADMIN and changed consent | Explicit consent intent, authoritative preassigned membership; atomic materialization/check/receipt, no grant from enrollment itself | Proposal only; actual S3/consent integration future tests |
| E18 | Key lost, IDB evicted/partition differs, client lacks persistence/signing | Explicit new-device/recovery ceremony or unsupported-client deny; no unsigned fallback or private key export | Contract/storage native gate NOT_RUN |
| E19 | Account switch A -> B in retained browser profile | Fresh signed actor must match enrolled actor; no local cache rebind | Model actor mismatch; real client case NOT_RUN |
| E20 | Attacker fills begin/pending quotas | Bounded state, no unsolicited bot messages/identity; existing enrolled daily auth unaffected; authenticated cancellation available | Limits proposed; load/abuse tests NOT_RUN |
| E21 | Forged forwarded Host/raw URI, query ambiguity, body rewrite | Exact ingress target and digest; unsupported ingress blocked | RFC9421/9530 profile, no parser/conformance implementation yet |
| E22 | Old legacy proof-only route survives cutover | Deployment rejected; revoke unbound sessions and fence every auth writer/origin together | Cutover audit gate; no runtime modification |
| E23 | C deliberately enters attacker code after deception | **Can authorize attacker key**; sender identity cannot infer human intention | Executable explicit counterexample; audit choice A/B required |
| E24 | XSS at either privileged origin | Can invoke its software signing key; affected origin trust lost | Nonextractable is not XSS protection; prevent script injection, contain/revoke, do not claim LX07 coverage |
| E25 | Stolen complete signed resource request relayed before first use | Exact original operation may execute once and return its response to relay client | Signature is not TLS channel binding/response encryption; outside copied-initData-only guarantee |

## Canonicalization and parser checklist for future implementation

Independent audit must check reviewed RFC9421 implementation, fixed64-byte ECDSA
encoding, strict algorithm/JWK allowlist and curve validation, duplicate JSON/
header rejection, full signed component list, content digest over exact bytes,
query/path encoding agreement at trusted ingress, nonce epoch/body/actor binding
and structured signature parameter parsing. JCS applies only to immutable server
transcript, never opportunistic JSON reserialization for HTTP signatures. Include
standards vectors and negative cross-library tests before a runtime implementation
is accepted. The state model has no crypto and proves none of these parser facts.

## Model scope and results

[Abstract model](../../../../verification/wave03_enrollment_model.py) has no runtime,
network, database, Telegram SDK or crypto imports. Its possession/verified-sender
inputs are explicit symbolic oracles. Its transitions serialize as the proposed
DB commit point; permutations are not real concurrency or a formal exhaustive
proof. It models completed finalization receipt replay/invalidation and cleanup
as symbolic transitions, but omits HTTP parsers, rate limits, actual signed nonce
consumption for finalization, consent writes, persistence and UI. Those omissions are implementation/native gates,
not security behavior to be invented later; behavior is specified in the contract.

[Test cases](../../../../tests/test_wave03_enrollment_model.py) include the negative
social-engineering counterexample as a PASS for documenting the limitation. That
PASS is not evidence that the modeled attack was prevented.

Command run on2026-12-03, Python3.12.14 with existing pinned acceptance venv:

```sh
/tmp/s2-wave02-venv/bin/python -m pytest -q -p no:cacheprovider \
  tests/test_wave03_enrollment_model.py --tb=short
```

Initial model verification:22 PASS in0.06s,0 skipped; further final results are
25 PASS in0.08s after added nonce/expiry/scope/revoke cases,0 skipped. Exact final
commit/tree is recorded in the originating chat. Classification:
**ABSTRACT_MODEL_ONLY**. No PostgreSQL/native/security acceptance is claimed.
No live VDS/bot operations, actual identities, proofs, keys, grants or finances.
Documentation link check and owned-file/frozen-baseline checks precede publication.

## Supplemental chief-review corrections

Ordinary integration review, not independent auditor acceptance. Published
`5c6e5fd98e3500b27b19a3dced70ebe1e41f252c` is preserved as parent; the supplemental
commit remains on the same S2 branch and changes only the four owned files.

- API03 cleanup is an explicit revocation-only exception to key-bound data access.
  No current-key/nonce/admission/role dependency or new bearer-only data path.
  The cleanup model uses scope/origin/grammar oracles; it does not implement a
  real HTTP token parser. Stolen-token cleanup can only deny service by revoking.
- Recovery completed receipt retains old immutable intent and activated new epoch;
  replay returns that same safe receipt under current original-K trust, not another
  epoch increment. Tests cover retry after pending TTL, ordinary enrollment retry,
  wrong key/actor, revoked credential, epoch/authority loss and changed intent.
  Later revocation never restores the old key. Lost-response retrieval uses the
  known transaction locator mapped through the committed receipt, not a guessed
  activated handle or resurrection of expired pending state.
- Begin explicitly lists optional terms_version; narrative prepare tag and active
  Signature-Input keyid prefix match the signing profile.
- Model suite after corrections: **42 PASS,0 skipped**; exact supplemental
  tested SHA/TREE and publication confirmation are in the originating chat.
- Chief qualification includes eligible ADMIN B as copied-proof victim and E as
  attacker, in addition to user C/D; role-denial probes alone do not establish
  admin first-presenter protection. No actual B/E actions were run here.
  The symbolic first-presenter test now covers both C/D user and eligible B/E
  admin pairs; this is an abstract state test, not native role-denial evidence.

S1 agrees PANEL-to-BOT direction. UX-SCOPE-01 remains explicit: each origin has an
initial multi-gesture ceremony; independent audit must approve this interpretation
and intention assumption. S1/S5 files, runtime and acceptance counts are unchanged.

## Independent-auditor decisions and dependencies

1. Accept or reject the deliberate own-pane code-transfer intention assumption
   (contract section2 choice A/B); require stronger mechanism/UX approval if B.
2. Accept one initial ceremony per origin/storage partition, including explicit
   code transfer and return to panel; daily path still one reply tap, no code.
3. Approve the proposed signing/security transport and all-writer cutover plan;
   legacy bearer-only login/data acceptance cannot coexist as a fallback;
   API03 revocation-only cleanup remains explicitly available.
4. Verify S1 can supply fresh HMAC and persistent final-origin key on each required
   client; S3's current authority/pending membership/epoch revocation locks align.
5. Only after independent review approve implementation scope, concrete schema
   privileges, conformance tests and future native C/D/LX07 qualification.

S2 contract/model task completion does not measure S1/S3/S4/S5 completion. Other
stream activity cannot be verified from this workspace; this stream uses one
executor, subagents0, no cross-chat messages. Chief owns shared integration,
workflows, registry and runtime. No global acceptance promotion is made.
