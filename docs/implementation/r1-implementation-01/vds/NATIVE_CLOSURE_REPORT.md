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

Local security/session/API-inventory fixture run: 22 passed, 2 aiohttp AppKey warnings. This is
LOCAL_FIXTURE with synthetic signatures, not native evidence or real PostgreSQL proof.
No new schema/migration is introduced. Deployment/evidence attestation and current CI
must be recorded after the exact candidate is committed and deployed.

LX01–LX12: NOT_RUN in this investigation. Earlier isolated checks remain in the
qualification report and execution register, without promotion to native PASS.
The [25-task execution register](../EXECUTION_REGISTER.json) remains authoritative;
no child task is newly accepted by deploying a diagnostic tool.

Target READY_FOR_R1_IMPLEMENTATION_01_FINAL_AUDIT has NOT been assigned.

## Runtime checkpoint — 2026-12-02T21:18:17Z

Deployed HEAD `7051041b45838bf915a8e334bcf25258957030c5`, TREE
`c15b881a96e10558c72a35cde9638b5fad66ff3a`, image
`sha256:7aabe8b7244420c1d5fc55289f2eeef26cd91354474c676d6a913f7d7f191744`.
All 176 recorded source/configuration file hashes matched inside bot, worker and
miniapp; no application code bind mounts. Private pre-cutover DB/config backup
created. All 85 public table fingerprints matched before/after idempotent migration
manifest 70→70 and actual runtime ACL verification.

At 21:18:42Z all services running, bot/worker CLI healthy, DB healthy, zero restarts,
tracebacks and Telegram poller conflicts. Both HTTPS health and observer pages
returned 200 with security headers and normal TLS verification. Protected A retains
all five capabilities; active admins 1, pilots 0. Four financial diagnostics are 0.

Exactly two control messages were sent to one approved private owner chat after
current authority/private-chat verification. Two setup attempts failed before any
Bot API call (missing container script path, then root-only input permissions).
The successful invocation uses a read-only mount and a one-time root container;
application service users/secret file permissions remain unchanged.

The observer expires 24 hours after staging. No native event had arrived at the
first telemetry collection. Owner was given one combined Desktop instruction.

## CI correction and local limitations

Initial push `7051041` exposed an API-inventory regression: disabled diagnostic
routes were still registered. OB01 run 46972658600 failed the exact route comparison.
Registration is now conditional on the explicit, unexpired observer flag; per-request
expiry guards remain. A new assertion checks that inactive diagnostics register no
routes. The 22-case local run includes the exact API-inventory check and passes.

An attempted broader Windows-local run produced 33 PASS, 28 setup errors because
the required disposable PostgreSQL profile was absent, and one failure because
Bash was unavailable. It is not accepted regression evidence. PostgreSQL/Linux
coverage uses the real CI jobs; tests were not weakened or skipped.

## LX matrix — current investigation

| Case | Actual native status | Remaining observation |
|---|---|---|
| LX01 | NOT_RUN | Fresh C/D reply-user signed launch |
| LX02 | NOT_RUN | A/B reply-admin launch with current authority |
| LX03 | NOT_RUN | Reopen with one click, without commands |
| LX04 | NOT_RUN | Expiry/logout and fresh native proof |
| LX05 | NOT_RUN | Native-derived tampering/wrong bot/expiry rejection |
| LX06 | NOT_RUN | Native proof replay and atomic session behavior |
| LX07 | NOT_RUN | Copied URL/proof before and after consumption, distinct actors |
| LX08 | NOT_RUN | Cross-scope/unauthorized actor denial |
| LX09 | NOT_RUN | B revocation and stale native controls/session |
| LX10 | NOT_RUN | Pilot exclusion/outage/stale callback and data preservation |
| LX11 | NOT_RUN | Native-context comparison with ordinary browser denial |
| LX12 | NOT_RUN | Persistent one/two labels according to current authority |

All 25 child-task statuses remain exactly the matrix in the
[VDS qualification report](VDS_QUALIFICATION_REPORT.md) and execution register.
Native authorization supersedes earlier statements requiring a separate native
order; it does not promote any acceptance result.
