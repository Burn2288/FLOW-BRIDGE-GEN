# [Burn2288 #8 | MASTER #25 | AD-02] — Inline test compatibility — FUNCTIONAL_TEST

Narrow test-only correction from integrated BASE HEAD
`361cb7ba02a996457ef1d8bc043e04e1636c0462`, TREE
`1c5eda973f3ffb9fb705fe0de9ff7c5bf678ef89` (remote/fetch verified).
Branch `work/burn2288/r1-inline-s4-compat`. Owner assigns stale surface expectations,
not production changes. S1 owns production/recovery and test_topups.py; none edited.

## Changes and retained guarantees

- `tests/test_wave02_access_management.py`: replace removed reply_labels import
  with existing launch_labels. While current ADMIN survives independent pilot
  removal, assert reply removal plus inline7 and both panel labels. After actual
  admin revoke, assert inline6/user-only and removal. Existing real DB role,
  separate admission, user/admin session denial, stale mutation/audit preservation,
  protected owner and legacy callback assertions remain intact.
- `verification/op01/miniapp_journey.py`: replace ReplyKeyboardRemove.keyboard
  inspection with explicit removal and current-authority inline6/7 checks, exact
  canonical user/admin URLs and no callback_data on web_app buttons. `/miniapp`
  recovery and initial-consent journey now assert actual inline entries rather
  than obsolete LAUNCH_GATE text. Browser missing-proof check expects the new
  inline-entry guidance and still requires no saved session. Browser uses the
  actual inline entry URL, with no manufactured query credential.
- An additional stale assumption surfaced during real HTTPS execution: first
  interaction of the music-transport instance also publishes the ordinary main
  menu, so the final message is not necessarily the work panel. Check the expected
  music-work callback only in **new responses from this exact interaction**, not
  arbitrary historical messages; retain repeated MP3 byte delivery, job/ledger
  counts and all existing finance/ownership assertions. Add removal/admin7 checks.

No assertions/cases were dropped to obtain PASS. Tests continue to exercise fresh
DB authority/revoke/denial; HTTPS proxy headers, exact origins, TLS pinning, body
limit, foreign-work isolation, no CORS/cookie/token leakage, consent and schema/
Unix-socket cleanup remain in the unchanged parent harness. No production bug is
hidden by changing a server expectation, accepting an HTTP error or skipping a case.

## Actual executed checks

Used a dedicated PostgreSQL **16.15** container exposed only on local55432 with
fresh disposable fixture databases; github-service guard and OP01 local guard
were enabled. No VDS/private DSN or real Telegram account. Temporary Caddy2.10.2
binary, existing Chromium and Playwright1.56.0 (the workflow's pinned version)
ran the original HTTPS harness. Dependencies were installed locally only; no
requirements/lock/workflow files changed. The default uv cache was read-only;
using a task-local /tmp cache resolved setup without changing sandbox permissions.

Commands below use the repository's guarded test environment described in
scripts/disposable_test_db.py and verification/op01/test_https.py. Fixture DSNs and
local tool PATH were provided at invocation; no credentials are published here.

```sh
python -m pytest -q -p no:cacheprovider tests/test_wave02_access_management.py tests/test_r1_correction_telegram.py
python -m pytest -q -p no:cacheprovider tests/test_navigation.py tests/test_ui.py tests/test_chat_isolation.py tests/test_aggregator_menu.py tests/test_r1_telegram_navigation.py tests/test_native_launch_probe.py
python -m pytest -q -p no:cacheprovider verification/op01/test_https.py
git diff --check
```

Results on this branch source:

- Access/correction: **10 PASS**, 2 existing aiohttp RequestKey warnings.
- Navigation/UI/isolation/menu/observer: **65 PASS**, 0 skips.
- OP01: **3 PASS**, 2 existing aiohttp RequestKey warnings, including actual
  Caddy/HTTPS/browser/shared PostgreSQL flow. Initial run exposed the fresh-response
  selection defect described above; final run passed in37.45s with it corrected.
- Full AST scan of tests/verification Python imports: **no reply_labels imports**.
  Source search found no remaining old keyboard.keyboard/LAUNCH_GATE expectations
  in the assigned Python test scope. Legitimate browser page.keyboard use and
  explicit ReplyKeyboardRemove checks are retained. Historical embedded docs are
  not execution assertions. Reserved test_topups.py was not edited.
- Diff whitespace PASS. Production/frontend/backend/frozen source unchanged.
- Both disposable databases had zero remaining test/op01 schemas after the tests;
  the task-created database container and its own anonymous volume were removed.

Classification: **REAL_DISPOSABLE_PG_PLUS_LOOPBACK_HTTPS_BROWSER_SYNTHETIC_TELEGRAM**.
No native client/session/inline platform acceptance or real financial/provider
operation is inferred. Existing fixtures simulate Telegram and external providers;
all actual network service access stays within the controlled local harness.

Only two test/helper files plus this report changed. Final commit SHA/TREE and
remote publication proof follow in this existing chat after commit. Chief should
integrate the commit, serialize S1's separate recovery/topups changes and run
applicable exact-head CI. No shared/main/runtime push, new PR, auth/protocol,
research renewal, registers/counts/EC/native/strict promotion or new AI sessions.
Subagents0. This test compatibility work does not close unrelated product gates.
