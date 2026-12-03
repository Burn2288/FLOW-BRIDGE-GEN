> **Historical d4ed430 WAVE03 submission, CONTRACT_REVIEW_CORRECTION_REQUIRED.**
> The text below records that earlier submission, not the current recommendation
> or readiness. See [current partial correction](correction-r1/CORRECTED_CONTRACT.md)
> and [source index](correction-r1/SOURCE_INDEX.md). EC03/EC06 remain open.

# S2 — Trusted-device enrollment authentication contract, candidate v1

`[Burn2288 #8 | MASTER #25 | AD-02] — WAVE03 — FUNCTIONAL_TEST`.

**DESIGN_ONLY / READY_FOR_ENROLLMENT_CONTRACT_AUDIT, subject to independent review.**
This is an unapproved application protocol using standard primitives, not an
implemented or independently verified standard protocol. No endpoint below exists
because of this document. No production crypto, storage, migration or bot handler
is added. Acceptance remains code22/25, strict10/25, native0/12.

Chief integration: the single [integrated contract](ENROLLMENT_CONTRACT.md) supplies
the additional explicit signed-cancel wire operation and retained cleanup/status
rules in section5. Those rules complete the cancellation lifecycle here and take
precedence for cleanup after pending expiry/epoch loss; they never permit new
activation or protected access. This is a proposed integration clarification,
not an implementation or independent approval.

## 1. Decision, evidence and exact boundary

Recommend origin-specific persistent P-256 device keys, enrolled by a deliberate
code transfer from the personally opened product panel into the real private bot
chat. Require both fresh Telegram HMAC proof AND possession of that enrolled key
for every new session. Bind subsequent protected requests to the same key. No
per-login bot approval, bearer/identity in URLs, or unsigned launch fallback.

Owner WAVE03 decision permits an additional initial/new-device confirmation and
recovery, while preserving daily one reply tap for both user and admin. This
proposal interprets that as one enrollment ceremony per origin/storage partition;
the ceremony includes copying a code and sending it to the bot. It is not a promise
of one physical gesture for enrollment. Each origin has a separate ceremony.
Independent audit must explicitly accept that interpretation before implementation.

Source BASE, fetched and checked: `66c1e91e0a3860c8b246e82f656d82e511a79283`,
TREE `47dcf380e53a07ba0748bff35202fd1a1d9c8dde`.
Separate branch `work/burn2288/r1-wave03-s2`; WAVE02 branches preserved.
Read AGENTS/CONTRIBUTING, common ROADMAP, frozen PR118 at
`71098478c252841f37e304ebec866be21c4eb4df` (LAUNCH_EXPERIMENT, API01–03,
BC01/scope boundary), WAVE02 S2 report and OWNER_DECISION_REQUIRED.
Runtime `eafb0a6` / TREE prefix `61e2288` remains separate evidence, not this design.
[WAVE02 decision](../wave02/OWNER_DECISION_REQUIRED.md) documents why Telegram's
Launch prompt and unique proof consumption do not prove independent ownership.

Daily launch depends on S1's qualified reply-to-signed-target path. The initial
reply bootstrap may have empty initData; it never enrolls/authenticates. Only the
final same-origin product WebView with fresh verified initData may proceed. Empty,
expired or wrong-bot proof fails closed even when a local key exists. No fallback
to device-only authentication is proposed. An unsupported client stays blocked;
one-click is still NOT_PROVEN for each unqualified client/storage configuration.

## 2. Trust, enrollment intention and first-presenter attack

Trust roots: current server/DB authority, the bound bot token, TLS to exact origins
and Bot API, Telegram's authenticated private incoming message sender, and clean
application code/storage in the intended client. Device key ownership is initially
untrusted. HMAC authenticates Telegram data, not the HTTP presenter.

A bot update proves that a Telegram account sent that exact confirmation text to
this bot. It does NOT prove physical device, browser origin, hardware identity,
human understanding, ownership of a key, or that the user was not deceived. The
key and origin binding comes from the immutable server transaction selected by
the entered code, plus key possession at prepare/finalize, not from message text
claiming an identity. The user establishes intention by selecting the code from
their own locally generated-key panel, not by approving an unsolicited request.

Concrete attack: D copies C's unused valid initData, submits key KD, receives
transaction TD and code CD. This yields no identity, session, enrollment or
notification/approval button. D cannot send a private message as C. A message from
D using CD fails actor comparison. C opens their genuine panel; it generates KC,
transaction TC, code CC and checks returned transcript against KC locally. C sends
CC, not CD. Only TC can be confirmed. D cannot finalize TC without KC. TD expires.
An existing C key also prevents D from logging in directly with copied initData.
Do not reserve/consume the Telegram proof on begin/prepare/confirmation; an attacker
must not invalidate C's proof simply by racing a pending enrollment request.

**No blind approval:** do not send a generic Yes/Allow button, push approval, code
or attacker-selected device description to C when a web request arrives. Never
ask C to read a code from another person's message, link, QR or support agent.
The genuine product pane must refuse to display a receipt whose key thumbprint,
origin, scope or transcript differs from its locally prepared request.
The pane never imports a key, enrollment code, actor or transaction from a URL,
start parameter, external QR, incoming postMessage or clipboard auto-read. Even a
public link to the genuine origin cannot choose its enrollment key or code.

**Auditor choice A, recommended:** accept deliberate transfer from the authentic
panel as an intention assumption against copied-proof attacks, while treating
active social engineering, XSS and compromised Telegram accounts as outside this
guarantee. **Choice B:** if LX07 must also resist C intentionally entering an
attacker-supplied code despite the warning, reject this ceremony. Bot sender
identity alone cannot distinguish that consent from legitimate enrollment.
Require a separately approved phishing-resistant authenticator/ceremony and UX
review; do not implement blind approval or claim the stronger property. This
choice is explicit; chief must not invent a missing trust mechanism.

## 3. Keys, origins and persistence

- Generate a fresh ECDSA P-256 private CryptoKey with `extractable=false`, usages
  sign; public key verify/export allowed. Use WebCrypto ECDSA SHA-256 and the
  RFC9421 `ecdsa-p256-sha256` signature encoding (fixed64-byte r||s, not DER).
  Import/validate public JWK using a reviewed crypto library: exactly kty=EC,
  crv=P-256, x/y32-byte canonical base64url coordinates on the curve; reject d,
  unknown/duplicate fields, other curves/algorithms and invalid points.
- Identify the public key by RFC7638 SHA-256 JWK thumbprint over canonical public
  members crv,kty,x,y. Server enrollment handle is a random opaque128-bit ID;
  neither handle nor thumbprint is a secret or an identity assertion.
- Persist private CryptoKey with IndexedDB structured clone at the exact final
  product origin. Never export private JWK, store raw private bytes/localStorage,
  send keys to Telegram CloudStorage/DeviceStorage, or share via postMessage.
- User: https://flowgen.jcmir.ru, scope=user. Admin:
  https://admin.flowgen.jcmir.ru, scope=admin. Separate keys/enrollments, session
  hashes and challenges. No shared Domain cookie, same-site trust shortcut,
  wildcard CORS, sibling-origin enrollment or cross-origin signing service.
- This is browser-profile/partition binding, NOT strong physical/hardware binding.
  Nonextractable restricts API export; it does not attest hardware or prevent XSS
  invoking sign(), malware, profile copying/cloning or browser sync/backup behavior.
  No device uniqueness or non-clonability guarantee. Labels/UA/SDK are untrusted.
- Qualify save/reload/sign after actual WebView close, process restart, account
  switch and each native launch transition on Desktop/Android/iOS. A storage
  partition mismatch/missing key, private browsing/eviction or unsupported crypto
  requires explicit enrollment/recovery; never silently export or replace a key.
  Do not attempt automatic enroll on every reload. Retain enrolled keys at most
  until explicit revoke; proposed maximum5 active keys per actor per origin,
  no automatic oldest-key eviction. Limits are audit proposals, not active policy.
- Account switching: fresh signed actor must equal enrollment actor. A key for A
  cannot be reused as B even in the same browser profile. Separate local index
  entries; clear in-memory sessions on mismatch; no automatic identity rebinding.

## 4. States and immutable records (future storage proposal)

Per enrollment transaction:
`ISSUED -> WAIT_CONFIRM -> CONFIRMED -> ACTIVE`; terminal
`EXPIRED / CANCELLED / DENIED`. No terminal state can revive.
ISSUED accepts no confirmation. WAIT_CONFIRM requires valid candidate-key PoP.
CONFIRMED alone grants no session and is not ACTIVE until final key PoP succeeds.

Immutable tuple: version, transaction_id, bot_binding, signed actor (internal
server identity reference, never client actor), exact origin/scope, public JWK/jkt,
client request UUID, code_commitment=SHA-256(C), explicit terms_version,
purpose=enroll or recover, captured actor/scope
credential epoch, created_at/expires_at, transcript digest. Mutable fields only
state/CAS revision, authenticated bot update receipt and finalization receipt.
Changing any tuple member requires a new transaction/code. Server uses SHA-256
of strict canonical RFC8785 JSON for the tuple (code hash, not raw code; actor
included server-side); response contains that canonical tuple for client checks
except private server internals. A server transcript digest by itself is not PoP.

Credential: enrollment ID, actor, scope/origin, jkt/public key, ACTIVE/REVOKED,
created/confirmed/revoked times, reason, actor credential epoch. Unique active
(actor,origin,jkt). Never grants ADMIN or admission. Session additionally stores
enrollment ID, scope, actor epoch and jkt; existing fixed600s TTL remains. No
refresh token or sliding expiry. Recovery increments actor/scope epoch and revokes
old keys/sessions atomically. ADMIN removal invalidates admin credentials; later
regrant never resurrects them. Admission exclusion invalidates both origins.
Historical identity/consent/wallets/works/ledger are preserved.

## 5. Initial enrollment: exact protocol and messages

All proposed routes are POST JSON bodies, HTTPS exact Host/Origin, no query string,
no credentials/IDs/codes in URLs. Prefix `/api/v1/device-contract/` below is a
**reserved documentation name only**, no API number assigned or route registered.
Unknown/duplicate fields, nonfinite values, malformed UTF-8 and noncanonical
identifiers reject; body12KiB max, proof8192 bytes max, headers bounded.

1. Genuine final panel verifies persistent key round trip, generates local key K,
   UUID request_id and random128-bit code C using CSPRNG. Display code only after
   prepare success. Format uppercase RFC4648 base32 without padding,26 characters;
   accept grouping hyphens/spaces at bot input only, validate canonical trailing
   bits. No short numeric code. Raw code stays in panel memory, server receives
   it only over TLS in begin; logs/analytics/URLs/referrers exclude it.
2. `POST .../begin` body
   `{version:1,launch_proof,scope,origin,public_jwk,request_id,verification_code,purpose,terms_version?}`.
   HMAC/bot/auth_date verification and current admission/consent/ADMIN run first.
   Consent428 returns product documents without creating an enrollment, identity
   or session. New actors: consent explicitly selected as a transaction intent,
   defer identity/consent writes to finalization; require server CURRENT_VERSION.
   Optional `terms_version` is that explicit selection, never implicit acceptance.
   Existing blocked actor403; enrollment never creates/grants ADMIN. An already
   server-assigned pending ADMIN may begin using current authoritative membership
   by verified Telegram ID; at finalization identity materialization must bind that
   existing assignment and current capabilities must pass before commit. Otherwise
   deny403 and roll back. Neither environment roster nor client role is authority.
   Prepare with valid proof can create only a bounded ephemeral transaction.
3. Server response201
   `{transaction_id,state:"ISSUED",jkt,origin,scope,transcript,transcript_digest,
   nonce,expires_at}`. HMAC-hash the verification code with a server secret; store
   no plaintext code. TTL300s absolute from begin; nonce TTL60s. Validate a fresh
   HMAC again at any subsequent HTTP step needing signed identity. Client compares
   every client-known transcript member including code hash representation,
   request_id and key before display. Code hash can be returned as plain SHA-256(C)
   commitment in transcript; private lookup uses HMAC(server_secret,C). Neither
   hash substitutes for the128-bit code or key possession.
   The opaque digest commits the complete server tuple including private actor
   binding; the client compares all returned client-known members over TLS and
   signs that server commitment, without pretending it can recompute hidden fields.
4. `POST .../prepare` body `{transaction_id,transcript_digest}` signed by K using
   section7 and issued nonce. Server verifies exact tuple, key, current authority,
   epoch and expiry, CAS ISSUED -> WAIT_CONFIRM. Return200 with state/expiry.
   No identity/session/consent/materialization, financial write or bot message.
   Before showing the code, persist candidate key plus transaction ID, tuple
   digest/deadline and origin/scope in IndexedDB; no raw code. Reopening this
   partition can resume the exact candidate through K-signed status/finalize.
   If persistence fails, cancel the attempt and show unsupported storage; do not
   ask for bot confirmation of a key the client cannot retain. Lost unconfirmed
   code may be replaced only by a new explicit transaction, never by rebinding.
5. Panel displays:
   «Подтвердите только это окно: Приложение / flowgen.jcmir.ru / ключ …7F2A.
   Скопируйте команду ниже в личный чат настоящего бота. Не отправляйте код,
   полученный от человека, ссылки или другого окна. Если вы не начинали
   подключение, закройте окно. Код действует5минут».
   Admin wording explicitly says «Админ панель / admin.flowgen.jcmir.ru».
   Command: `/device_user <C>` or `/device_admin <C>`; recovery uses distinct
   `/recover_user <C>` / `/recover_admin <C>` and a warning about revoking old keys.
   No URL auto-submission, clipboard auto-read, yes/no callback or auto sendData.
6. User deliberately sends the command to the bot. Accept only new Message text
   from bound-bot polling over verified TLS or authenticated existing webhook;
   `chat.type=private`, `from.is_bot=false`, sender ID equals private chat ID,
   sender matches transaction signed actor, command scope/purpose matches tuple.
   Reject edited, forwarded, business/guest/channel/group/anonymous updates;
   forwarded flags rejection is supplementary, not proof of human intention.
   Never trust web_app_data.user_id, callback payload identity or forwarded sender.
   Check message date within transaction lifetime and30s future skew; actual
   processing must precede deadline. Store `(bot_binding,update_id)` unique.
7. In one DB transaction recheck current admission/ADMIN, epoch and code hash;
   CAS WAIT_CONFIRM -> CONFIRMED and persist receipt bound to exact tuple.
   Duplicate update for the same tuple returns the same receipt/no repeated side
   effects. A code for another actor fails without consuming it. Wrong/expired
   code yields generic «Код не подтверждён. Откройте своё окно и проверьте срок».
   Success: «Подтверждено ваше окно Приложение, flowgen.jcmir.ru, ключ …7F2A.
   Права не изменены. Вернитесь в это окно. Если это были не вы, отзовите устройства».
   No key-specific message is sent merely because an attacker called begin.
8. Waiting panel polls `POST .../status` with K-signed `{transaction_id}` and fresh
   nonce; no public status oracle/credential data. CONFIRMED supplies a one-time
   finalization nonce. `POST .../finalize` body `{transaction_id,transcript_digest,
   launch_proof,terms_version?}` signed by K. Check fresh HMAC actor equality,
   current authority/epoch, code receipt and current explicit consent version.
   Atomically create allowed identity/consent if needed, activate credential,
   record receipt, transition ACTIVE. Do not create session here or consume the
   login proof; response201 is a key-bound enrollment receipt, no bearer.
   An expired proof requires fresh signed launch, retaining unexpired enrollment
   state; no proof fallback. A consent version change requires explicit new
   acceptance/reconfirmation transaction, not automatic materialization.
9. Same panel automatically performs section6 login; no extra approval. If first
   enrollment closed its WebView, reopening is part of the permitted initial
   ceremony. Daily entry has no code transfer or reopening step.

Rate limits: begin5/actor/origin/hour,20/source-IP/hour, max3 pending tuples per
actor/origin; abuse never deletes/replaces another pending transaction. Code
confirmation5 failed attempts per actor/minute, successful update idempotent.
Nonce10/key/minute and max10 outstanding. Return429 with bounded retry interval;
admission/authority outage503. A copied proof can cause bounded denial of service
against begin limits; it cannot produce a key/session. Do not auto-send recovery
messages or lock all enrolled daily logins due to attacker-created pending states.
An authenticated private `/cancel_pending_user` or `/cancel_pending_admin` command
may cancel all the sender's pending transactions in that scope without touching
active credentials. It never enrolls anything or relaxes limits.

## 6. Daily login, resource access, logout

After one reply tap, S1's qualified transition opens the final product origin with
fresh signed initData. Load that origin's enrolled key locally. Automatic requests:
nonce -> signed API01 -> protected data. No bot prompt or per-login approval.

`POST .../challenge` body `{enrollment_id,purpose:"login",request_id,
request_digest,scope,method:"POST",target_uri:"https://<same-origin>/api/v1/session"}`
returns200 `{nonce,expires_at}` only; no actor/profile.
Purpose and exact API01 body digest bind nonce to one exchange. For
prepare/status/finalize/cancel, use the same
challenge schema with `transaction_id` instead of `enrollment_id` (exactly one
subject); key comes only from that tuple. Allowed purposes are prepare, status,
finalize, cancel, login, resource. Method/target must match the purpose/subject
and same-origin route allowlist. Nonces cannot cross purposes or subjects.
Resource requests use enrollment_id and bind the scoped session token hash as an
additional required `session_binding` body member; it is SHA-256 of the existing
bearer, not a raw token. Candidate challenges require no unbound bearer and grant
no auth effect. The public challenge operation is rate-limited and reveals no
credential/actor status; unknown handles return generic401. HMAC actor in
API01 must equal enrollment actor; key, scope/origin, epoch, current admission,
consent and admin authority must all match. Invalid key proof does not consume
HMAC or nonce. Atomic compare-and-consume nonce and canonical HMAC replay record,
create one600s session bound to enrollment, return existing R1 Session shape201
or existing legacy shape200. Same-proof concurrent scope/device attempts have
one winner at most; permitted failure rolls back all state. No refresh token.

Keep Authorization Bearer syntax/DTO and hashed tokens for compatibility, but
require key-bound HTTP signature on every protected data/authority API request,
including reads and mutations. API03 revocation-only cleanup is the sole exception
defined below. Bearer alone must not become an alternate unbound entry. This is a
proposed security transport extension requiring audit, not an invisible change
to frozen API01–03. Per-operation server nonce binds method, target, content digest,
session/enrollment and epoch; API139 Idempotency-Key/request ID stay unchanged
and are signed. No generic signing proxy or cross-origin redirect following.

**API03 cleanup exception:** `DELETE /api/v1/session` retains exact Host/Origin
and scoped Bearer grammar checks, hashes the supplied token in that scope and
only revokes/deletes that session hash. Return empty204 for unknown, expired,
revoked or already-deleted well-formed tokens, including after admission/role loss,
device revocation, lost key or epoch change. No device signature, nonce, current
authority, enrollment lookup or successful account authorization is required.
This endpoint grants no data/profile access, session issuance, nonce, credential,
role, admission or consent effect. It never revokes a different scope or device.
Malformed/missing Bearer remains401, wrong Host/Origin403 and DB failure503;
do not claim204 before revocation persistence succeeds. Optional signature headers
are not a prerequisite, authority signal or shortcut into another handler.
There is no logout challenge/purpose. A stolen token can at most cause revocation
denial of service through cleanup; it cannot obtain access. Repeat cleanup stays
204 without revealing whether the token existed. Device removal is separate.
Reopen may obtain a new session with fresh trusted launch plus enrolled-key PoP.

For protected data/authority requests, expired/revoked bearer401, scope/current
authority403, unavailable DB503; polling never extends TTL. Reject before access
to data. Identity/role from client body,
target UUID or URL never overrides server actor. Economic/action idempotency is
unchanged; signing retry cannot repeat a paid operation with unknown outcome.

## 7. Signing profile, canonicalization and replay

Use reviewed RFC9421 HTTP Message Signatures + RFC9530 SHA-256 Content-Digest,
not hand-built string concatenation, custom JWS or a claim of full OAuth DPoP.
DPoP's RFC9449 is a comparison source for key-bound tokens/XSS limits only.

Required components, fixed order: `"@method" "@target-uri" "content-digest"
"x-fbg-scope" "x-request-id"`, then `"content-type"` when body exists,
`"authorization"` when bearer exists, and `"idempotency-key"` for operations that
already require it. Verify the exact prescribed list; missing/duplicate header,
component, signature label or extra signature label fails. One label `fbg`.
Parameters: `created`, `expires`, `nonce`, `keyid`, `alg="ecdsa-p256-sha256"`,
`tag="fbg-device-v1:<purpose>"`; all covered by standard @signature-params.
Before activation keyid is `pending:<transaction_id>` and resolves only that
stored candidate key; normal active requests use `device:<enrollment_id>`. Subject
in body must equal keyid's subject. The narrow completed-receipt retry exception
below retains the original transaction locator only for finalize/status receipt
retrieval; it can never authorize login/data access. Never resolve a key from a caller-provided URL,
fresh arbitrary JWK header or a different actor's credential.
Use RFC9421 standard64-byte signature encoded as its Structured Field byte
sequence. Do not recalculate/compare ECDSA signatures; verify them.

Hash exact UTF-8 body bytes, including empty body for GET, before JSON parsing;
reject digest mismatch, compressed request bodies and ambiguous JSON. No JSON
reserialization for request signatures. For immutable enrollment transcript only,
use RFC8785 JCS, SHA-256 and versioned field set; no floats, duplicate keys or
unbounded integers. Cryptographic/library conformance vectors are mandatory in
future implementation and are not supplied by the abstract model.

Canonical target is exact allowlisted HTTPS origin plus actual encoded path/query
as verified at trusted ingress. Do not reconstruct origin from arbitrary forwarded
headers, normalize path/query differently on client and verifier, allow port443
aliases/wildcards, rewrite ambiguous escapes, or follow redirect with signature.
Reject query on all proposed auth routes. Protected existing query routes sign the
full exact query. Ingress must preserve target or pass authenticated raw target;
if unavailable, block that deployment rather than guess canonicalization.

Nonce:32 CSPRNG bytes, base64url, server-side hashed record; TTL60s, one operation,
one actor/key/origin/scope/epoch/body digest. `created` within30s of server time,
`expires>=created`, lifetime<=60s and not later than nonce deadline; server current
time must precede both. Nonce consumption, replay insert and effect are one atomic
transaction. Unique nonce makes alternative ECDSA encodings no replay bypass.
Discard expired nonce records only after replay horizon; never reactivate old ones.
Proposed retention: nonce records until deadline+60s; ephemeral code lookup/tuple
until transaction deadline+60s, then erase code material. Successful activation
keeps the minimal credential/tuple digest and authenticated-update audit receipt,
without raw code/proof. Bot dedup receipts retain30days; after that, message-date
and transaction-expiry checks still forbid old-update reuse. Cleanup cannot
remove an active credential's revocation/epoch tombstone or reset an epoch.

HTTP duplicate retry: no automatic reuse of signed request. Obtain fresh nonce
and sign exact same request UUID/body with same idempotency key. Server operation
receipt stores actor/key/epoch/intent digest and result metadata; identical intent
returns original status/receipt, changed intent409. Nonce replay always409. Login
receipts do NOT return a second or cached raw bearer: committed exchange with lost
response returns409 `SESSION_RESULT_LOST`; client gets a fresh signed Telegram
launch to obtain a new session. Unseen old session expires at600s or is revoked.
No unbound recovery of a lost bearer.

**Completed finalization receipt lookup precedes pending-state checks.** A committed
receipt immutably records transaction ID and original intent digest (including
captured OLD epoch), actor/key/jkt/origin/scope/purpose, activated credential ID,
and activated NEW epoch. First successful finalization atomically records it with
activation and any recovery epoch increment. A duplicate finalized intent follows
this separate branch: compare immutable original intent/digest, require fresh
original-K PoP using a new nonce, fresh valid same-actor Telegram HMAC and current
admission/ADMIN/consent, then check that the receipt's activated credential is still
ACTIVE at the current NEW epoch for that actor/scope. Return200 with the same safe
receipt, no bearer. Do NOT run pending captured-old-epoch or expired-pending-TTL
checks against this committed receipt and do NOT increment, reactivate, materialize
identity/consent or restore old credentials again. Receipt lookup/validation and
nonce consumption serialize with revocation. Changed intent409; wrong key/actor
401/403; later credential revocation403 DEVICE_REVOKED or later epoch409 STALE_EPOCH
denies even if the original captured epoch happens to match another stale record.
After pending TTL, a completed receipt is retrievable only by the still-active
original key/current authority; never by code possession or old initData alone.
If the finalization response was lost, the client still knows transaction ID and
K but may not know the activated credential handle. For this receipt-only retry,
challenge uses `transaction_id` and keyid `pending:<transaction_id>`. Resolve that
locator from the committed receipt directly to its original K and current activated
credential/new epoch, not the expired pending record. Allow this resolution only
for finalize/status returning the safe receipt, never login/resource or new
activation. Nonce is bound to receipt intent plus current activated epoch. The
finalize body keeps the original transaction/intent and fresh same-actor HMAC.
After retrieval, ordinary active requests use `device:<activated-enrollment-id>`.
This avoids needing the lost handle without reviving pending state. A supplied
different key/credential cannot replace the receipt's immutable mapping.
The same completed-receipt rule applies to ordinary enrollment without increment.
Begin idempotency indexes `(verified actor,origin,request_id)`. Identical intent
(key/code commitment,scope,purpose,terms version) returns the same tuple/deadline;
fresh HMAC with the same verified actor may be supplied without changing intent.
Changed intent409; retries do not count as new pending transactions. Expired tuple
cannot restart under its old UUID. New nonces never extend the transaction deadline.

Request signatures are not TLS channel binding or response encryption. A stolen
complete signed resource request may be relayed first for that exact authorized
operation; nonce uniqueness only prevents a second execution. Copying a complete
login request can return a bound token but does not make it usable without K.
LX07's copied Telegram-proof guarantee does not imply confidentiality against
exfiltration of future signed resource requests by XSS/malware. A requirement to
defeat that stronger attacker needs a separately reviewed mechanism, not a claim
that ordinary HTTP signatures already provide it.

## 8. Lifecycle, revocation and recovery

- Revoke a key from a signed enrolled same-origin session, or trusted private bot
  text command `/devices_user` / `/devices_admin` listing scoped opaque handles
  with time/fingerprint, followed by explicit `/revoke_user <handle>` etc. These
  are design-only names; listing/revoke uses authenticated sender, current policy,
  no URL credentials. Revoking a key atomically revokes all its sessions/nonces
  and pending work. Idempotent retries are safe; no deletion of account data.
- Lost/unavailable device: local new key, distinct purpose=recover, same ceremony
  code transfer, explicit bot message «Восстановление User. Все прежние User
  устройства и сессии будут отозваны». At finalization atomically increment scope
  epoch, revoke all old scoped keys/sessions/pending/nonces, activate new key.
  Concurrent recovery finalizations capture same old epoch: one winner; loser409
  must restart with explicit new confirmation. User recovery grants no admin key;
  admin recovery requires current ADMIN. To revoke both, use explicit two-scope
  bot recovery/revoke selection, never silently broaden a user operation.
- Admission exclusion and admin revoke serialize with login/enrollment/recovery:
  revoke wins before commit -> no credential/session; login wins first -> subsequent
  protected request denied. No stale authority cache or restart restores rights.
  Protected owner restrictions from existing authority remain unchanged.
- Rotation uses new-key enrollment confirmation; old key not sufficient to silently
  enroll another key. Revoke old only after successful activation of the new key,
  or choose explicit recovery for immediate global scoped reset. No key export,
  automatic sync/import or email/SMS/support override.
- If Telegram account or bot token compromised, this trust root is lost. A stolen
  Telegram account can authorize its own enrollment; this is not prevented here.
  Containment requires separately authorized account/bot recovery and revocation.
  If actor cannot use the trusted Telegram account, fail closed, no identity grant
  by claimed ID/support screenshot. Server DB/crypto compromise is outside scope.

## 9. Proposed wire schemas, errors and synthetic transcript

All field lists above are closed; required fields may not be null. UUIDs canonical
lowercase; scope exactly user/admin; origin from the fixed map; public_jwk fields
as section3. API01 existing body and response fields unchanged, signatures added
as headers. No new R1 API numbers or actual routes are assigned here.

| Situation | Proposed HTTP/status | Effect |
|---|---|---|
| begin valid / prepare / confirm-status | 201 /200 /200 | Ephemeral state only |
| finalize / completed finalize retry with fresh original-K PoP and current NEW epoch | 201 /200 same safe receipt | No second epoch increment, activation or identity/consent effect |
| invalid syntax/JWK/digest | 422 INVALID_INPUT | No mutation |
| invalid/missing/expired Telegram proof or key signature | 401 AUTH_REQUIRED | No proof consumption |
| scope/origin/actor/current policy denied | 403 SCOPE_DENIED or ACCESS_DENIED | No mutation |
| valid signature but unknown/unconfirmed/revoked key | 403 ENROLLMENT_REQUIRED or DEVICE_REVOKED | No session |
| nonce replay/expired transaction/changed intent/epoch | 409 NONCE_REPLAY / TRANSACTION_EXPIRED / IDEMPOTENCY_CONFLICT / STALE_EPOCH | No auth effect |
| API01 consumed launch proof | existing409 SESSION_REPLAY | No second session |
| current consent missing | existing428 documents | No silent consent |
| authority unavailable / quota | 503 AUTHORITY_UNAVAILABLE /429 RATE_LIMITED | Fail closed |

Proposed device routes use existing request_id/error envelope shape. Existing
API01 proof errors/statuses, API02/03, API139 and financial contracts are not
renumbered or rewritten; any transport extension needs explicit audit approval.
Bot replies are generic on invalid confirmation and never expose another actor.

Synthetic narrative, not a crypto test vector or usable credential:

```text
C -> genuine User pane: local key KC; CCode = AAEBAGBAFAYDQQCIKBMGA2DQPQ
pane -> begin: HMAC_claim(C), public(KC), user, user-origin, request UUID U1, CCode
server -> pane: transaction TC, JKT(KC), tuple digest H(TC,C,KC,user,origin,U1,...), N1
KC -> prepare: HTTP signature(tag fbg-device-v1:prepare, N1, digest of {TC,tuple_digest})
C -> real private bot: /device_user AAEBAGBAFAYDQQCIKBMGA2DQPQ
Bot API -> server: authenticated from=C, private chat=C, update_id=700001, exact text
server: CAS(TC WAIT_CONFIRM->CONFIRMED), receipt bound to immutable tuple
KC -> finalize: fresh nonce N2, fresh HMAC_claim(C), same TC+digest, signature(KC)
server: ACTIVE(KC,C,user,user-origin,epoch=E); credential receipt only
KC -> API01: nonce N3, fresh unused HMAC_claim(C), HTTP signature(KC)
server: one session bound to KC,C,user,E; existing201 Session DTO
D -> API01 first with copied HMAC_claim(C), signature(KD): ENROLLMENT_REQUIRED
D -> begin copied HMAC_claim(C)+KD: pending TD only; no bot approval push
D -> bot /device_user code(TD), from=D: reject actor mismatch; no C session/key
```

Example request signature shape; placeholders below intentionally do not verify:

```http
POST /api/v1/session HTTP/1.1
Host: flowgen.jcmir.ru
Origin: https://flowgen.jcmir.ru
X-FBG-Scope: user
X-Request-ID: 00000000-0000-4000-8000-000000000001
Content-Type: application/json
Content-Digest: sha-256=:SYNTHETIC_BODY_DIGEST_NOT_A_VECTOR=:
Signature-Input: fbg=("@method" "@target-uri" "content-digest" "x-fbg-scope" "x-request-id" "content-type");created=1000;expires=1060;nonce="SYNTHETIC_N3";keyid="device:SYNTHETIC_ENROLLMENT";alg="ecdsa-p256-sha256";tag="fbg-device-v1:login"
Signature: fbg=:SYNTHETIC_SIGNATURE_NOT_A_VECTOR=:

{"launch_proof":"SYNTHETIC_HMAC_C","requested_scope":"user","origin":"https://flowgen.jcmir.ru"}
```

## 10. Cutover and audit gates

Proposal only: additive credential/ephemeral/challenge/receipt storage and narrow
runtime functions with privileges reviewed by chief; no migration in this wave.
No existing sessions can be silently marked device-bound. At separately approved
cutover, revoke legacy/unbound sessions on both origins and reject both legacy
and R1 login/data exchanges without enrolled-key PoP. Retain their response DTO/status shapes
only for properly bound clients; old client without signing gets explicit upgrade/
enrollment-required state. **Do not leave an unbound compatibility endpoint or
old runtime on a second origin**, which would immediately restore the LX07 bypass.
Atomic configuration/version fence across all auth writers is a deployment gate;
rollback must disable auth entirely, never reopen the old proof-only path.
API03's revocation-only cleanup remains available through cutover/rollback; it
does not preserve a bearer-only login/data compatibility path.

Audit checklist: confirm code-transfer intention assumption (A/B in section2),
initial two-origin ceremony UX, crypto/library profile and vectors, bounded state
DoS, storage persistence, exact ingress target, atomic current-authority locks,
recovery races, no fallback, legacy cutover. S1 launch and S3 authority/epoch design
must conform; conflicts block implementation, not invite implicit substitution.
No runtime authorization until independent chief-auditor decision. Native LX07
requires C/D first-presenter trials before/after consumption, copied full exchange,
wrong-key/role/origin, enrolled and new-device cases at one exact deployed SHA.
Abstract model tests exercise state invariants only, not crypto/native or storage.

## 11. Primary sources checked 2026-12-03

These standards define primitives/limits; they do not approve this composition.
No source text is quoted.

- [Telegram Mini Apps validation](https://core.telegram.org/bots/webapps#validating-data-received-via-the-mini-app): current bot HMAC/auth_date; SDK data alone is insufficient.
- [Bot API Update/Message](https://core.telegram.org/bots/api#update): sender/chat and update receipt identity; existing authenticated ingestion is required.
- [RFC9421 HTTP Message Signatures](https://www.rfc-editor.org/rfc/rfc9421.html): covered components, signature parameters and algorithm profile.
- [RFC9530 Digest Fields](https://www.rfc-editor.org/rfc/rfc9530.html): digest over exact content bytes.
- [RFC7638 JWK Thumbprint](https://www.rfc-editor.org/rfc/rfc7638.html): public-key identifier, not proof of possession.
- [RFC8785 JCS](https://www.rfc-editor.org/rfc/rfc8785.html): deterministic enrollment transcript serialization.
- [RFC4648 base encodings](https://www.rfc-editor.org/rfc/rfc4648.html): canonical base32 code encoding.
- [WebCrypto Recommendation 2017](https://www.w3.org/TR/2017/REC-WebCryptoAPI-20170126/): ECDSA/CryptoKey/extractability; latest Level2 is a draft, not substituted for the Recommendation.
- [IndexedDB](https://www.w3.org/TR/IndexedDB-3/), [Storage Standard](https://storage.spec.whatwg.org/): origin storage and persistence limitations; actual Telegram partitions require measurement.
- [RFC9449 security discussion](https://www.rfc-editor.org/rfc/rfc9449.html#section-11): nonextractable keys do not defeat script execution in the client. This proposal is not an OAuth DPoP implementation.
