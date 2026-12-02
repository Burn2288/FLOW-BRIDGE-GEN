# R1 shell checks — FUNCTIONAL_TEST

Run `node miniapp/frontend/tests/shell.spec.cjs` with Playwright installed and Chromium at `/usr/bin/chromium` (override `CHROMIUM_PATH`). Screenshots go to `/tmp/r1-frontend-screenshots`; override `R1_SCREENSHOTS`.

All browser auth, identity, lists and server responses are **synthetic fixtures**. The script intercepts every request: no actual Telegram, external API, provider, payment or delivery is called. Screenshots are browser evidence only. Native Telegram Android/iOS/Desktop launch, one-click login, WebView safe areas and native BackButton remain **NOT_RUN / BLOCKED by native gate**.

Coverage: user/admin separate entry points; 320/360/390/430/1280 CSS widths; no horizontal overflow; single visible H1; max safe-inset adapter; nested parent navigation; BackButton adapter; empty catalogue/library; disabled future subject sections; real transport shapes in mocked admin CAS add; review without mutation; cancel/Escape/focus restoration; server success, empty, unavailable, conflict and unknown outcomes; no automatic mutation retry. The test is self-verification, not an independent audit or full acceptance of 122 contract screens.

Admin transport follows API04–11: `/api/v1/admin/admins`, `/testers`, `/admission-policy`; decimal string revisions, int64 string IDs, UUID idempotency and request headers. Pending admin assignments with null user UUID cannot be revoked by API06 and explicitly show that limitation. Successful server responses are required before any success message. Unconfirmed mutation outcomes disable confirmation until a new read/review.
