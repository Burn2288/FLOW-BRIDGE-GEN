# [Burn2288 #8 | MASTER #25 | AD-02] — Inline launch S4 UX — FUNCTIONAL_TEST

Owner's direct R1-WAVE04-INLINE-LAUNCH-CLOSURE instruction approves Option B and
supersedes the former reply-button location. Required product surface is ordinary
inline web_app launch; reply keyboard is removed, not retained as a second-step
launcher. Frozen docs remain historical bytes; this delta does not implement a
new auth/enrollment protocol or change server authority. No routine approval asked.

BASE `c0c81e3e5e0c31b9837792dda6d34264506b2639`, TREE
`c86ac421121513c21661813c7beb48331f47bbf9`; fetched remote matched exactly.
Branch `work/burn2288/r1-inline-s4`. Read AGENTS, frozen OWNER_REQUIREMENTS §§1–2,
4.0/5 and ACCEPTANCE AC05/AC07/AT-UI, WAVE04 REPORT and
S2_LAUNCH_PRODUCT_DECISION. Prior analytical/partial stop and proposed status of
Option B are superseded by the latest explicit owner instruction in this chat.

## Owned deliverable and actual tests

New `miniapp/frontend/tests/inline-launch-ux.spec.cjs` runs a real headless Chromium
against intercepted local source assets and synthetic SDK/HTTP responses. Optional
`S4_FRONTEND_ROOT` selects an actual incoming source snapshot, without cherry-picking
or modifying another stream's files. No product file/CSS fix was necessary from
these tests. Existing WAVE04 navigation test now accepts the new inline instruction
in place of its obsolete exact research-gate literal, still asserting no false
connected state and a disabled catalogue without SDK. It also supports the same
explicit source-root override. No product behavior is changed by that test update. S1 owns Telegram; S2 owns app.js/admin.js; none edited by S4.

It checks both user/admin at 320/360/390/430/1280 CSS pixels with ready, absent SDK,
empty proof and server-rejected proof variants: five retained shell entry cards,
no horizontal overflow, exact corrected admin subtitle, four future admin sections
disabled, honest unavailable statistics, no fake connected/readiness on missing or
rejected launch data, no protected data calls after401, no automatic exchange retry,
no saved rejected session, nested library/parent Back, admin access/heading focus
and Back-to-home. Unsafe SDK user objects/sendData/research transition access throw
in the fixture. The suite performs no non-session API mutations.

This test's mock session responses do **not** validate Telegram signatures, current
server authority, inline launch support, actual consent prompts, replay binding,
real backend behavior or native device compatibility. It does not emit/store raw
proofs/credentials or private identities. SDK input is a non-authenticating fixture
marker; API replies are synthetic. Session server guarantees belong to S3.

## Source revisions and results

| Source actually loaded | Source HEAD / TREE | Executed result |
|---|---|---|
| Own BASE frontend | c0c81e3e5e0c31b9837792dda6d34264506b2639 / c86ac421121513c21661813c7beb48331f47bbf9 | New UX suite231 assertions PASS; existing WAVE04 navigation516 assertions PASS |
| Published S2 frontend | 8985594f5250103e7bfa75416659c5b9b9d9d59a / 0e326e50b70d4e299096a7525f63e74f1339f88b | New UX suite231 assertions PASS; updated WAVE04 navigation517 assertions PASS; S2 standard-inline suite7 synthetic cases PASS |

S2 source was fetched from its published branch and extracted unchanged to a local
source archive. Its actual changes supply user scope/origin in the existing
session exchange and inline-button instructions when proof is absent. S4 checked
this real commit, not imagined future S2 behavior. No merged/cross-stream runtime
claim follows from testing a source archive.

Commands (from S4 branch):

```sh
node miniapp/frontend/tests/inline-launch-ux.spec.cjs
S4_FRONTEND_ROOT=/tmp/s4-inline-s2-source/miniapp/frontend node miniapp/frontend/tests/inline-launch-ux.spec.cjs
node /tmp/s4-inline-s2-source/miniapp/frontend/tests/standard-inline-launch.spec.cjs
node miniapp/frontend/tests/wave04-miniapp.spec.cjs
S4_FRONTEND_ROOT=/tmp/s4-inline-s2-source/miniapp/frontend node miniapp/frontend/tests/wave04-miniapp.spec.cjs
/workspace/FLOW-BRIDGE-GEN/.venv/bin/python -m pytest -q -p no:cacheprovider tests/test_wave04_telegram_home.py
git diff --check
```

BASE's existing Telegram MP4/home suite: **5 PASS**, synthetic memory transport.
It verifies the original MP4 SHA256, home→text child→home, original page/cursor Back,
style rejection and no repeat on unknown send outcome. Its original five-button
expectation is BASE evidence, not proof of the new six/seven-button contract.

## Telegram product mapping and incoming integration boundary

Expected ordinary menu is five retained function actions (studio, account, referral,
support, information) plus user inline web_app entry = **six** for user; current
ADMIN additionally gets admin inline web_app entry = **seven**. This is Telegram
menu count, not the Mini App's five home cards. Retained callback tree/Back and
original MP4/design must remain intact. Inline launch URLs contain only approved
scope origins, no bearer/identity/proof parameters. Current authority still gates
ADMIN and protected operations; stale buttons do not confer rights.

**Pending source dependency, not PASS:** repeated exact remote branch lookups found
no published `work/burn2288/r1-inline-s1` at this handoff. BASE still implements the
old five-function menu and reply controls. Therefore S4 has not tested S1's new
six/seven button markup, current-role visibility, full reply removal or MP4/Back
with that changed markup. The five BASE animation checks cannot be promoted to
these new criteria. Chief should load the actual S1 commit once published, run its
focused transport tests, inspect six/seven ordinary markup and keyboard removal,
and then verify the integrated exact SHA natively. This pending direction does not
block the independently tested S2 frontend or publication of these UX regressions.
No hypothetical S1 implementation or test results are included.

## Visual findings and limits

On the actually tested sources no additional CSS/required-screen reachability
regression was demonstrated. Both shell sources show the corrected admin subtitle
“Управление и аналитика”; future statistics/studios are not implemented by these
checks. Existing WAVE04 unavailable-versus-empty filter behavior remains in scope.
A browser rendering fixture is not a screenshot of native Telegram menu/MP4.

Real Telegram first-use consent must remain visible and be counted. Any recurring
claim is **one inline tap after prior consent**, not one reply tap. Native menu
geometry, actual source/target launch, ordinary users/admins, Android/Desktop/iOS,
current-role/revoke and actual signed sessions remain chief's native qualification
work on the integrated exact SHA. No research transition is relabelled ordinary,
no WAVE02 expiry renewal, no EC/native/strict promotion, no new protocol.

Only this report, the new focused browser test and the small WAVE04 test
compatibility update are S4-owned changes. Final own
HEAD/TREE and remote proof follow after commit in this chat. Chief serializes
shared workflow/register/integration/deploy; new suite wiring is not added here.
Code22/25 strict10/25 native0/12, EC documentary5/7 closed0/7 and achieved_level
remain unchanged. Subagents/new chats/AI sessions/DeepSeek/main/merge/paid/mass ops0.
