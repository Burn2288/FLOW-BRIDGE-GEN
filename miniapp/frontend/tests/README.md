# R1 shell checks — FUNCTIONAL_TEST

Run `node miniapp/frontend/tests/shell.spec.cjs` with Playwright installed and Chromium at `/usr/bin/chromium` (override `CHROMIUM_PATH`). Screenshots go to `/tmp/r1-frontend-screenshots`; override `R1_SCREENSHOTS`.

All browser auth, identity, lists and server responses are **synthetic fixtures**. The script intercepts every request: no actual Telegram, external API, provider, payment or delivery is called. Screenshots are browser evidence only. Native Telegram Android/iOS/Desktop launch, one-click login, WebView safe areas and native BackButton remain **NOT_RUN / BLOCKED by native gate**.

Coverage: user/admin separate entry points; 320/360/390/430/1280 CSS widths; no horizontal overflow; single visible H1; max safe-inset adapter; nested parent navigation; BackButton adapter; empty catalogue/library; disabled future subject sections; real transport shapes in mocked admin CAS add; review without mutation; cancel/Escape/focus restoration; server success, empty, unavailable, conflict and unknown outcomes; no automatic mutation retry. The test is self-verification, not an independent audit or full acceptance of 122 contract screens.

Admin transport follows API04–11: `/api/v1/admin/admins`, `/testers`, `/admission-policy`; decimal string revisions, int64 string IDs, UUID idempotency and request headers. Materialized administrators use API06 UUID targets; pending assignments with null user UUID use the accepted API139 `/api/v1/admin/admins/by-telegram-id/{telegram_id}/revoke` route, with revision review and an idempotency key. Successful server responses are required before any success message. Unconfirmed mutation outcomes disable confirmation until a new read/review.

## Real local HTTP and disposable PostgreSQL

`node miniapp/frontend/tests/http-pg.spec.cjs` requires the integrator's disposable backend running on `127.0.0.1:39119`, with bot token exactly `fixture`, protected admin Telegram100, materialized active admin101, tester102, and current consents. It adds pending admin103, revokes101, changes the admission policy and creates an intentionally stale pilot-add review. Recreate the disposable database before each run.

Optional `R1_HTTP_PROTOCOL` is a local JSON file `{ "port": 39119, "bot_token": "fixture", "admin_telegram_id": 100 }`. `R1_HTTP_SCREENSHOTS` changes `/tmp/r1-frontend-http-pg-screenshots`. Every browser request is intercepted: real canonical admin assets/API requests are forwarded by Node HTTP exclusively to loopback, retaining Host and Origin. Only the Telegram SDK is replaced by a synthetic adapter and locally HMAC-signed fixture identity. There are no mocked backend data responses. Result traffic records omit credentials and bodies.

This is browser→HTTP→disposable-PG evidence, **not** an actual Telegram launch or native WebView acceptance. Run status must be reported separately from the synthetic mocked-response suite.

## WAVE02 navigation and safe areas

Run `node miniapp/frontend/tests/wave02.spec.cjs` with the same Playwright/Chromium setup. It intercepts all network requests and uses synthetic identities only. Both shells are checked at 320/360/390/430/1280 CSS pixels, including dynamic SDK safe insets, nested Back/focus, and admin native Back cancellation of a review without mutation. It does not qualify native Telegram launch, real WebView insets, or current server authority.
