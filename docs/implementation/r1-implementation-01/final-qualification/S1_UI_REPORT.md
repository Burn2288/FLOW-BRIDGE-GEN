# [Burn2288 #8 | MASTER #25 | AD-02] — S1 final access state — FUNCTIONAL_TEST

Task `R1-FUNCTIONAL-FINAL-QUALIFICATION-01`, following `PASS_FOR_INLINE_DESKTOP_IMPLEMENTED_SCOPE`. Exact BASE `ec90cd044df95fc070eb64ffe8eab1f484a1ba7b`, TREE `20d0b7064531d8bfc5afbbab1299cbe9e1831a81`; isolated branch `work/burn2288/r1-final-s1`. Status: `READY_S1_ACCESS_STATE_FIX_FOR_INTEGRATION`. Chief owns PR119 integration and further qualification.

## Defect and source correction

The [existing Desktop observation](../inline-launch/native-desktop.json), case `X_temporary_access_cleanup`, records a real USER profile request denied after pilot revoke while the static header retained «Подключено». This report references that earlier observation; S1 performed no new native trial.

In BASE `app.js`, 403 only threw a local error and left both the USER bearer and `miniapp.user.session` intact. Even 401 removed storage without invalidating the global connected label or other cached sections. `showProfile` catches locally, so the header was never updated. The new focused browser script reproduces this on untouched BASE assets: its first 401 case fails because `#status` still contains «Подключено».

`app.js` now invalidates USER access on a confirmed 401 or account-level 403. It clears only USER credentials, invalidates pending UI reads, removes cached profile/documents, works/jobs/catalogue, wallet/payment/referral/support/admin views and pending drafts, closes/revokes the open preview, disables protected actions and replaces the connected label immediately. The unavailable wallet is «—», not zero. Static shell navigation, theme and layout remain. No automatic proof replay, polling, session monitor or device/recovery framework is added; a denied session follows the existing reopen-from-Telegram instruction.

Only current-scope requests are affected. A USER-shell ADMIN-only 403 clears its administrative view without revoking independent USER access. Explicit account denial codes (`AUTH_REQUIRED`, `SESSION_EXPIRED`, `ADMISSION_DENIED`, `ADMISSION_REVOKED`, `CONSENT_REQUIRED`) still invalidate the account even when returned by an admin endpoint. 403 `REPORT_BANNED` / `PROTECTED_OWNER` are operation restrictions, including their plain-text forms, and never globally revoke the session. Network failures, 503, 422 and local validation do not establish a revoke. Existing loads may clear their own stale view while reporting an error; this does not discard the account credential.

The request-local UI revision check also guards decoded JSON/blob bodies already received before another request denied access. Existing works/balance/card/support/admin request revisions and ownership checks remain; late profile/referral/job/startup results cannot restore cleared data or «Подключено».

## Proven analogous ADMIN defects

ADMIN changes are limited to defects verified in BASE source and focused browser cases:

- `sessionFailure` removed roster nodes and the selected-profile object but retained profile presentation, selected ID/reason, confirmation text and pending/unknown command metadata. It now clears these fields and disables lookup/review/confirmation controls as well as clearing only `miniapp.admin.session`. An in-flight denied confirmation cannot retain an unknown command or private review summary.
- `startAdmin` previously called `sessionFailure` for every error, including a 503/network failure while resuming a valid tab credential. These failures now report an unavailable check and retain that credential for an explicit retry. Confirmed denial still clears it; an invalid server-confirmed scope/token shape remains fail-closed. USER scope is untouched.
- An ADMIN request revision prevents a late successful lookup/read from repopulating cleared data after another request confirms denial. Existing lookup/list/navigation sequencing and CAS/idempotency rules remain.

No backend/session API, origin/scope/signature validation, role/admission authority, financial/media operation, CSS, HTML or visual asset changed.

## Verification

New command: `node miniapp/frontend/tests/final-access-state.spec.cjs` — **25 browser cases PASS**. Native browser `fetch` requests receive intercepted HTTP statuses and synthetic payloads; no direct call to the cleanup function substitutes for denial. All SDK/identity/token/data fixtures are synthetic and all traffic is intercepted. This proves frontend response behavior, not a real backend authorization decision or native launch.

Coverage includes USER 401 (JSON/plain), 403 admission/generic protected-profile denial, global status and cached-data cleanup, disabled controls and no subsequent bearer reuse; ADMIN current denial with a selected profile and open confirmation; preservation of the opposite scope's storage; network/503/422/operation-only denials; ADMIN resume 503; explicit admission versus ADMIN-only denial; late USER body decoding and late ADMIN lookup; local validation without a request. No page errors were observed. The new test also fails on the untouched BASE as described above.

Existing regression commands passed:

- `standard-inline-launch.spec.cjs`: 7 USER/ADMIN launch cases.
- `wave04-miniapp.spec.cjs`: 517 assertions.
- `wave04-roster.spec.cjs`: 21 assertions.
- `shell.spec.cjs`: 153 assertions.
- `wave02.spec.cjs`: 92 checks.
- `inline-launch-ux.spec.cjs`: 231 assertions.

JavaScript syntax and whitespace checks pass. Protected baseline: **114/114 hashes PASS**. Markdown links: **155 files PASS** (including this staged report). Playwright uses the installed headless Chromium; this work creates no live user preview or native evidence.

## Handoff and limits

Only `miniapp/frontend/app.js`, the proven analogous defects in `admin.js`, the new focused test and this report are changed. No shared branch, runtime, matrix, register, workflow, frozen source or owner instruction is written. No new PR, merge, deploy, financial/provider operation, enrollment/device framework, blocked architecture review, subagent, new chat or DeepSeek use.

Chief must integrate and qualify the fixed source in the existing workflow. No remaining client/LX/EC acceptance is claimed; SUPERSEDED_BY_OPTION_B clauses are not promoted to whole-EC PASS. All acceptance counters and achieved_level remain unchanged. The fix reacts to a received authoritative denial; it makes no claim to detect revocation before the next server request.
