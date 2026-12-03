# [Burn2288 #8 | MASTER #25 | AD-02] — EC04: client/storage UX — FUNCTIONAL_TEST

**PROPOSED_FOR_ENROLLMENT_CONTRACT_REAUDIT, NOT_APPROVED.** Design specification
only. The longer original audit is unavailable; EC01–EC07 here refer to the owner's
supplied summaries, not invented verbatim auditor findings. This file recommends
one client path; it does not implement/authenticate/qualify it. Chief must integrate
it with corrected S1/S2, resolving incompatible old common text before re-audit.

BASE `d4ed4302fe9f65b7670a94cac15c6461fe2d7a8e`, TREE
`bc2255afc41415c7eac0ba4668c5d16063d60e3d`, fetched remote matched.
Branch `work/burn2288/r1-wave03-ec-s4`; previous WAVE02/WAVE03 branches preserved.
AGENTS/CONTRIBUTING/ROADMAP, WAVE03 ENROLLMENT_CONTRACT/REPORT/S1/S2/S4 and frozen
PR118 launch/design requirements were read. Frozen source remains
`71098478c252841f37e304ebec866be21c4eb4df`; this is a proposed separate delta.
No common docs, prepared component, production shells or auth wiring are changed.
Exact frozen references: [launch experiment/LX](https://github.com/Burn2288/FLOW-BRIDGE-GEN/blob/71098478c252841f37e304ebec866be21c4eb4df/docs/planning/ftl1-manual-acceptance-r1/LAUNCH_EXPERIMENT.md),
[Telegram reply/scope UX](https://github.com/Burn2288/FLOW-BRIDGE-GEN/blob/71098478c252841f37e304ebec866be21c4eb4df/docs/planning/ftl1-manual-acceptance-r1/TELEGRAM_UX_CONTRACT.md),
[design tokens/focus](https://github.com/Burn2288/FLOW-BRIDGE-GEN/blob/71098478c252841f37e304ebec866be21c4eb4df/docs/planning/ftl1-manual-acceptance-r1/DESIGN_SYSTEM.md).

## 1. One recommendation and the blocking assumption

Recommend **initial keyboard WebView creates an origin-specific key → explicit
Connect/sendData → keyboard closes → bot supplies the correct named return →
named context proves possession of the exact original key**. S1 owns the precise
Telegram interaction and action accounting; S2 owns the committed payload, trusted
bot-update binding, PoP and server lifecycle. No wire schema is invented here.

A successful same-origin load does **not** prove the keyboard and named WebViews
share an IndexedDB partition or retrieve the same CryptoKey. API presence, a browser
compatibility table, SDK version and one Desktop launch are insufficient. Until
cross-launch continuity is actually qualified on each required client, support
for this enrollment path is UNKNOWN. Failure to retrieve/use the original key
means **unsupported for this path**, not a silently generated replacement key.
There is no second manual protocol offered as fallback in this recommendation.

User and ADMIN use the same understandable sequence and messages, with explicit
scope titles. Each exact origin needs its **own** key/confirmation/continuity test.
One physical device is not one shared user/admin credential. A common bot welcome
may explain both steps, but cannot enroll the second origin automatically or grant
ADMIN. No cross-origin key clone/postMessage bridge, parent-domain cookie, exported
private key, URL secret or silent storage migration is proposed.

## 2. What is observed versus UNKNOWN

| Family | Actual historical baseline | New enrollment/crypto/storage/transition support |
|---|---|---|
| Desktop | A, Telegram Desktop **7.4.7.0**, Windows **10.0.19045.0**. WAVE02 eafb0a6 observed user/admin reply and reopen, one reply tap each, no new Launch prompt **after prior consent**, correct named panels, source closed | **UNKNOWN / NOT_RUN** for new key creation/persistence, initial sendData binding and keyboard→named same-key continuity; no hardware binding claim |
| Android | No observed version/build/native run supplied | **UNKNOWN / NOT_RUN**, required qualification; no inferred Chromium/WebView support |
| iOS | No observed version/build/native run supplied | **UNKNOWN / NOT_RUN**, remains in matrix even if unavailable; no inferred WKWebView persistence |

Evidence: [actual WAVE02 trial](../../wave02/evidence/native-trial-eafb0a6.json),
classification NATIVE_DESKTOP_UI_OBSERVED_PLUS_WHITELIST_SERVER_EVENTS_PARTIAL_OWNER_ONLY.
Earlier direct first named launches required Telegram Launch consent separately
for user/admin. That consent is not key enrollment. Historical sessions contain
no evidence of the proposed device key; full native LX acceptance remains **0/12**.
Runtime eafb0a6/TREE61e2288 is unchanged. WAVE02 research expires at
**2026-12-04T12:34:57Z**; no automatic renewal, deployment or new native trial here.

Later evidence must record actual installed Telegram package/version/build,
OS/build, WebView engine/version when exposed (UNKNOWN if not), account/profile
alias, origin, launch type, app name, SDK-reported version/platform labelled
untrusted, fresh/consented/enrolled state and actual prompts/actions. Reconfirm
versions after update; the historical Desktop version is not a minimum-support
promise. No raw initData, bearer, key material, identifiers or private screenshot
belongs in public evidence.

## 3. Official mechanisms and exact capability gates

These are requirements for a later reviewed implementation, **not probes run now**.

| Capability / source | Required later detection and check | Fail-closed UX |
|---|---|---|
| Keyboard `sendData`, Telegram [Mini Apps](https://core.telegram.org/bots/webapps#keyboard-button-mini-apps) | Correct keyboard launch established by reviewed launch context; callable SDK method alone is insufficient. Payload within documented 4096-byte bound; one explicit Connect, no automatic dispatch | Missing/wrong launch mode: unsupported, no send/fallback |
| Named/direct launch, same Telegram reference | `sendData` is keyboard-only; named target must not attempt it. A trusted bot service update, not SDK return/closure, establishes receipt. Named proof is separately validated by server | Wrong context/proof: deny, no session |
| WebCrypto, [W3C Recommendation](https://www.w3.org/TR/2017/REC-WebCryptoAPI-20170126/) | Secure context + `crypto.subtle`/CSPRNG; real P-256 generate/sign/verify; private key `extractable=false`, sign usage; forbidden private export fails. Actual request-signature conformance belongs to S2 | Missing/throwing crypto or unusable key: unsupported; no software/exportable-key fallback |
| IndexedDB, [Indexed Database API](https://www.w3.org/TR/IndexedDB-3/) | Open/write transaction commits; structured-clone CryptoKey; close connection, read original key, sign fresh challenge and verify with original public key. Both presence and a successful same-page write are insufficient | Denial/quota/clone/read/sign failure: unsupported; preserve unknown outcome, no overwrite |
| Storage model, [WHATWG Storage](https://storage.spec.whatwg.org/) | Origin separation is necessary; client WebView/profile/launch partitions and actual retention must also be qualified. `navigator.storage.persisted()`/quota estimates, if present, are diagnostic only | Missing partition continuity: unsupported; no inferred migration or device recovery loop |
| Eviction/lifecycle, [MDN storage guidance](https://developer.mozilla.org/en-US/docs/Web/API/Storage_API/Storage_quotas_and_eviction_criteria) | Clear, eviction, temporary/private contexts can lose state. No assumption of durable retention from successful writes | Explain missing local connection; explicit targeted recovery only |

Telegram documents keyboard service-message delivery/closure and keyboard-only
availability. Named mode does not acquire that channel by having the same JS SDK.
Private-key nonextractability restricts export; it is **not** hardware attestation,
unique physical-device identity, XSS resistance or a guarantee against cloning a
CryptoKey through allowed platform mechanisms. Contract policy forbids sharing keys.
If another bot serves the same origin, browser origin controls alone do not
promise separate stores: wrong-bot proof must still fail at the server. Shared
same-origin execution is not cured by a nonextractable key; no isolation against
malicious same-origin script or compromised Telegram account is claimed.
No Telegram CloudStorage/DeviceStorage/SecureStorage or biometric mechanism is
selected as an alternate key store; their existence does not establish exact-origin
key isolation, clone support or prompt-free daily signing for this candidate.

A later qualified continuity test creates the key in the actual initial keyboard
context, closes via sendData, opens the exact named target and uses that stored
key against a fresh server challenge. It must not pass a private key, bearer or
key reference as a transferable credential through the link. A second key with the
same label is a FAIL. Mere marker equality is not a cryptographic continuity test.
No ephemeral local marker, HTTP prepare response or client telemetry proves a
trusted bot update or final server binding.

## 4. Initial actions versus daily actions (EC01/EC02 dependencies)

| Flow | Explicit action inventory from already-open bot chat | Qualification rule |
|---|---|---|
| Old WAVE03 manual proposal | Open surface, copy 26-character code, close/change to chat, focus composer, paste, send, open return; selection/paste menus or typing add actions | Illustrative **7-operation** baseline using this inventory, not measured native tap counts; manual entry keystrokes separately counted. Historical old proposal remains unapproved |
| Recommended initial single scope | (1) tap initial keyboard entry, (2) Connect once to send the committed initial request, (3) tap the bot's scope-specific named return | **3 minimum application gestures** in this stated start context, plus actual Telegram prompts/consent/legal/navigation actions. No copy/paste/code entry. No claim measured or always exactly3 |
| ADMIN using both origins | Same three-step explanation twice, labelled personal/admin; separate contexts | **6 minimum application gestures** for both, plus measured prompts/actions; no one-confirmation-for-two-origins claim |
| Already-enrolled daily user or admin | One reply tap; reviewed transition/PoP/current-server checks automatic | Exactly **1 reply tap**, **0 extra prompts/confirmations/code entry/unlock gestures** in each recorded run; otherwise daily UX is not PASS |

The keyboard initial page has no trusted signed identity simply because it is
visible. It creates a candidate key, not an account/session/role. The trusted bot
update binds the reviewed S2 tuple; the subsequent named return still needs original
key PoP, current authority/admission/consent and a server-confirmed result. There
is no named-page sendData, automatic approval after HTTP prepare, guessed Telegram
actor, or silent re-enrollment on each daily login. If automatic daily transition
cannot preserve the enrolled context, stop with an unsupported/storage-loss state.

## 5. Lifecycle: preserve unrelated access (EC05/EC06 interfaces)

| Event | Required local/UX behavior | Server/trust boundary |
|---|---|---|
| WebView close/background/return | Preserve original key when qualified; reconcile pending outcome before any action | Close is not cancellation/receipt; no auto-finalize stopped intent |
| Telegram process restart | Read same key; normal daily entry without repeated enrollment | Recheck current server status; cached role is not authority |
| OS restart | Same expectation and explicit loss handling | No generation/rotation merely due to restart |
| Client/OS/WebView update | Record before/after versions; detect loss or unreadable key | No silent migration, export or replacement; new version requires qualification |
| Account/profile switch | Hide prior data/session immediately; never select A's binding for B; return to A reconciles its context | Fresh verified actor and exact key binding required even if WebView store is shared; no key alone decides actor |
| Explicit clear | Show local connection missing; warn before user-initiated clearing when app controls it | Clearing one local store does not authorize identity reassignment or remote deletion |
| Eviction/quota/storage disabled | Error/unsupported with no success; no automatic retry/mass cleanup | Do not erase unrelated keys or remote registrations |
| Private/temporary profile | Cannot promise retention; if continuity cannot be established show unsupported | Never convert into per-login approval fallback |
| User/admin or other-bot context | Independent origins/keys; bot context isolation must be tested, not inferred from hostname | Reject cross-scope or other-bot requests; no shared credentials |
| Ordinary session expiry / API03 logout | Clear scoped session; retain enrolled key; next daily launch remains one tap | Preserve revocation-only API03 cleanup; session loss is not device loss |
| Device removal / targeted recovery | Identify affected context explicitly; state other device/origin remains connected | Recommend replace/revoke **only selected context** under corrected S2/S3; no automatic actor-wide epoch reset. Old common actor/origin-wide recovery text must be superseded, not implemented here |
| ADMIN revoke / pilot exclusion | Denied state, no admin data; retained key never recreates role | Scope/global policy consequences owned by S2/S3; API06/API139 command/receipt semantics unchanged; this UI cannot narrow an intentional security revocation |

New-device enrollment must **add** a context without dropping an existing one.
If a lost key makes precise old-context selection impossible, do not guess a
hardware ID or silently revoke every context: show unavailable targeted recovery
until the audited identification rule is satisfied. An explicit emergency revoke
all, if later specified/approved, must be separately named and describe its scope.

## 6. Presentation states, receipts and accessibility

Reuse prepared enrollment-view classes/tokens (card/notice/actions/primary,
cyan focus, dark/light text) and its intent-only model; **no controller wired here**.
Some corrected copy/states below need later presentation extension after audit;
the existing module is not falsely described as already implementing all of them.

| Proposed state / copy | Allowed next action and transition authority |
|---|---|
| Connect — «Подключить это устройство к личному приложению / административной панели» | One explicit Connect; explain only one's own request, separate origin, no ADMIN grant |
| Wait — «Подготовка подключения. Дождитесь результата» | Back/cancel available; no duplicate sendData/prepare |
| Service-message sent, not yet bound — «Запрос отправлен. Подключение ещё не подтверждено» | SDK return/closure alone cannot display confirmed; bot receipt distinguishes processed from unknown |
| Return — «Вернитесь в личное приложение / административную панель» | Scope-matched named return in bot; link carries no bearer/key/identity. Opening link is not final binding |
| Confirmed — «Подключение этого устройства подтверждено» | Only authoritative server result for original tuple/key/actor/context; panel session and current rights remain separate |
| Cancel outcome unknown — «Ожидание остановлено. Отмена на сервере не подтверждена» | No auto-send/finalize on reopening; reconcile reviewed receipt/expiry; do not claim device revoked |
| Expired/denied/unsupported | Explain cause safely, Back; no automatic protocol/key fallback |
| Targeted recovery — «Восстановить выбранное подключение. Остальные устройства не отключаются» | Only if corrected S2 targeting/authority rules can enforce that exact promise; otherwise unavailable, not misleading confirm |

Focus moves to heading on changed state; busy region must not disable safe exit.
Status is text plus polite atomic live announcement, not color-only success. Native
Back and Escape stop local progression/cancel intent, never claim remote effects.
Repeated buttons and retired callbacks do not repeat a mutation. Closing/crashing
may prevent cancellation delivery: preserve unknown, reconcile server outcome,
never label a sent service message as bound. Long translated text and keyboard
must retain readable controls/safe areas on 320/360/390/430/1280 and both themes.
Do not ask users to paste initData, bearer, keys or another person's code.

## 7. Minimal later qualification and measurable records

[client-matrix.json](client-matrix.json) has **12 case families ×3 clients ×2 scopes
=72 scenario cells**, all NOT_RUN. Cases with listed variants need each variant,
not one aggregate PASS. No scenario is removed if a device/version is unavailable.

C01 capability/key committed-clone/read/sign; C02 actual initial keyboard→named
same-key completion; C03 three consecutive daily runs; C04 WebView close/reopen;
C05 Telegram restart; C06 OS restart; C07 actual update; C08 account switch A→other→A;
C09 clear/eviction-or-storage-unavailability/private variants; C10 user/admin and
other-bot isolation; C11 cancel-before-send/closure-without-update/lost-receipt;
C12 targeted recovery preserving a second existing device and other origin.

Per recorded variant capture implementation HEAD/TREE (not this design SHA), actual
version inputs from §2, source/target launch/origin, observed original-key continuity
as verified outcome (no private key dump), server receipt classification, actions,
prompts, first-ready/receipt/final-bind elapsed milliseconds, restart/update boundary,
local/remote cancellation outcome and effect on unrelated context. Three daily runs
must each have one reply tap and zero extra approval. Initial runs report measured
`3 + platform prompts + legal/navigation actions`, with all deviations enumerated;
there is no invented fixed latency SLA or measured platform support.

Run controlled bounded cases only after independent contract acceptance, explicit
implementation authorization and suitable real actor/client inputs. Simulated
eviction is labelled fault injection, never proof of actual OS eviction behavior.
Missing hardware/version/context or unobservable lifecycle event is BLOCKED/
NOT_PROVEN with reason, not synthetic PASS. C/D user and A/B current-admin positives
require legitimate actors; no identities are fabricated. Full LX/25 gates remain.

## 8. Correction closure, validation and handoff

EC04 deliverable is complete as a **proposal**, not closed native support. S1 must
fix initial entry/return/action counts and trusted keyboard channel; S2 must settle
immutable sendData tuple/original-key binding and targeted recovery; S3 owns current
roles/lifecycle and API03/06/139 cutover; chief/S5 resolve common consistency and
full correction matrix. A conflicting old manual ceremony or actor-wide default
recovery must not remain a second active recommendation after integration.

Only this document, client-matrix.json and optional structural tests are changed.
Structural validation checks declared UNKNOWN/NOT_RUN boundaries, baseline provenance,
all three families/two origins/case inventory, action counts and unchanged research
expiry. Such checks validate documentation, not API/crypto/storage/native support.
Executed from this exact branch worktree:

```sh
/workspace/FLOW-BRIDGE-GEN/.venv/bin/python -m unittest discover -s tests -p test_wave03_ec_clients.py -v
git diff --check
```

**6/6 structural documentation tests PASS**, 0 skipped; diff whitespace PASS.
Classification **DOCUMENT_STRUCTURE_AND_PROVENANCE_ONLY**. No platform, browser,
cryptographic, model, PG or native test was run or claimed for this design correction.
No dependencies/new infrastructure/native tests added; no expiry extension. Final
source SHA/TREE, executed test results and remote publication proof are recorded in
this existing chat after commit. Chief alone decides aggregate
READY_FOR_ENROLLMENT_CONTRACT_REAUDIT after cross-stream consistency review.
Code22/25, strict10/25, native0/12 unchanged; no main/merge/VDS/new PR/subagents.
