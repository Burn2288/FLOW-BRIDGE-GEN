# R1 native closure — active investigation

Authorization: [owner order](../sources/OWNER_NATIVE_CLOSURE_ORDER.md).
One actual executor performs S1–S5 without subagents. Percentages describe work progress,
not acceptance. Previous code 22/25 and strict isolated 10/25 remain unchanged.

## S1 — official platform facts

Telegram documents empty WebAppInitData for keyboard-button Mini Apps. The native
client uses requestSimpleWebView; sendData closes that Mini App. Inline-button
launches supply signed user data. These are platform facts, not yet observations
of this bot/client combination:

- [WebAppInitData](https://core.telegram.org/bots/webapps#webappinitdata)
- [Keyboard-button Mini Apps](https://core.telegram.org/api/bots/webapps#keyboard-button-mini-apps)
- [Inline-button Mini Apps](https://core.telegram.org/bots/webapps#inline-keyboard-button-mini-apps)
- [openTelegramLink event](https://core.telegram.org/api/web-events#web-app-open-tg-link)

Research candidate: an automatic transition from the simple WebView to a signed
direct/Main Mini App. Configuration, client behavior, extra consent and actual
one-click compliance are unqualified. No workaround is accepted yet.

## S2–S4 — expiring observer candidate

The observer is disabled by default, expires at an explicit deadline, requires private
mode with payments/generation off, enforces both approved origins and scope, and uses
the existing signature verifier. It never creates sessions/accounts or changes roles.
Only signed approved A can produce owner/authority diagnostics; empty proof is marked
untrusted. A separate aggregate event records successful A logins through the unchanged
standard signature/replay path. No proof, ID, token or username is logged.

Temporary owner-only reply controls point to the observer; inline proof and existing
panel controls provide comparisons. These research controls do not establish product
one-click compliance. Browser telemetry alone never establishes native success.

## S5 — current evidence and outstanding acceptance

Local security/session fixture run: 18 passed, 2 aiohttp AppKey warnings. This is
LOCAL_FIXTURE with synthetic signatures, not native evidence or real PostgreSQL proof.
No new schema/migration is introduced. Deployment/evidence attestation and current CI
must be recorded after the exact candidate is committed and deployed.

LX01–LX12: NOT_RUN in this investigation. Earlier isolated checks remain in the
qualification report and execution register, without promotion to native PASS.
The [25-task execution register](../EXECUTION_REGISTER.json) remains authoritative;
no child task is newly accepted by deploying a diagnostic tool.

Target READY_FOR_R1_IMPLEMENTATION_01_FINAL_AUDIT has NOT been assigned.
