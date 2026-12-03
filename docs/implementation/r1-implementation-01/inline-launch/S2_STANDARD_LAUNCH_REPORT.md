# [Burn2288 #8 | MASTER #25 | AD-02] — S2 standard inline frontend — FUNCTIONAL_TEST

R1-WAVE04-INLINE-LAUNCH-CLOSURE. Source BASE `c0c81e3e5e0c31b9837792dda6d34264506b2639`, TREE `c86ac421121513c21661813c7beb48331f47bbf9`; verified exact checkout. Branch `work/burn2288/r1-inline-s2`. Latest direct owner order approves Option B and supersedes reply/analytical stop. Frozen requirements/ACCEPTANCE and wave04 REPORT/S2 decision were read as historical criteria, supplemented by this owner decision; frozen files remain unchanged.

## Result and integration boundary

Existing frontend already exchanges Telegram SDK initData with session APIs. USER retains legacy POST `/api/v1/session` with `initData` and `terms_version`; it now explicitly supplies `requested_scope: user` and `location.origin`, fields already accepted by backend. ADMIN retains R1 POST with `launch_proof` containing SDK initData, requested_scope admin and current origin, followed by session identity/scope validation. No new API or protocol is introduced. Both missing-initData messages now direct users to the appropriate inline button in the bot message rather than the obsolete research/generic launch wording.

Read-only backend verification: `miniapp/backend/web.py`, login handler chooses `initData` versus `launch_proof` by contract version, checks requested scope/origin, calls existing verified_identity and handles current consent. No backend changes are needed for these frontend edits. S3 retains backend ownership and must qualify server signature/replay/expiry/logout/current-authority behavior independently. This report does not equate transport of a string with cryptographic validation.

Changed source files: `miniapp/frontend/app.js`, `miniapp/frontend/admin.js`; focused test `miniapp/frontend/tests/standard-inline-launch.spec.cjs`; this report only. Removing Telegram reply keyboards and rendering bot inline buttons belongs to the Telegram stream, outside these files; this frontend result does not claim that cross-stream integration is complete. Owner-only named research is not used as ordinary login evidence.

## Primary source

Checked official [Telegram Mini Apps — Inline Button](https://core.telegram.org/bots/webapps#inline-button-mini-apps) on 2026-12-03: inline web_app launch supplies user information; it differs from keyboard launch. Existing server verification remains authoritative. No SDK unsafe-user object, URL identity or URL bearer is used by this change. Telegram's own consent prompts are not suppressed or counted as app consent.

## Focused verification

- `node miniapp/frontend/tests/standard-inline-launch.spec.cjs`: PASS, 7 synthetic browser cases. USER/ADMIN successful POST payload contract, distinct scope/origin/session storage, reload resumption without second exchange, missing initData without exchange, server401 denial without saved session; USER428 consent stays unsigned-in until explicit acceptance and sends the presented terms version. Query/fragment fixture values are ignored for authentication. Test inputs contain no signed proof or real identity; they deliberately use a non-authenticating synthetic SDK marker and mocked responses. Failure reporting suppresses request payload details.
- `node miniapp/frontend/tests/shell.spec.cjs`: PASS, 153 synthetic assertions; browser artifacts remain under `/tmp/r1-frontend-screenshots`, not committed.
- `node --check` for both edited frontend scripts and `git diff --check`: PASS.

No raw initData, real identity, signature or token is printed/committed. No real Telegram client/account or server authentication was exercised. Android/Desktop/iOS native compatibility, installed client versions, initial/recurring Telegram prompts, real signed-session exchange and cross-stream inline integration remain NOT_RUN/UNKNOWN here. Existing replay/logout/expiry handling is not changed, waived or claimed newly verified by mocked browser tests. No research renewal, new enrollment/device framework, EC03/EC06 review or automatic EC/native/strict promotion. Preserve25 task IDs/27dependencies, code22/25 strict10/25 native0/12 ECdocumentary5/7 ECclosed0/7; achieved_level remains null. Main/runtime/frozen/auth protocol/shared register unchanged. No subagents/new sessions/DeepSeek, deploy, paid/financial/mass operations or new package. Chief owns integration and native evidence.
