# [Burn2288 #8 | MASTER #25 | AD-02] — S4 bootstrap cleanup — FUNCTIONAL_TEST

BASE: `75c037217a3b52bfd0a2f091e1cf5b80806f9b4a`, TREE
`cd0f100cfecc40aaf3808b2b1ee206312afde737`, fetched remote matched exactly.
Branch: `work/burn2288/r1-wave02-s4-cleanup` in isolated `/workspace/s4-wave02`.
Previous published S4 commit/branch preserved. AGENTS/CONTRIBUTING and current
recovery context apply. No subagents, new chats, cross-chat messages or VDS actions.

## Observed problem and implementation

Chief reported readable/authenticated target panels but an orphan bootstrap window
and black text in its dark WebView. Those native observations are supplied context;
this cloud change does not independently verify native behavior.

- Research HTML loads the existing approved `/assets/style.css`.
- Helper CSP adds only `style-src 'self'`. No inline CSS, unsafe-inline, unsafe-eval
  or other policy relaxation; helper configuration/registration/expiry/profile
  guards and response schema are unchanged.
- Following one successful synchronous `openTelegramLink` dispatch, supported
  `sdk.close()` is attempted once on the source SDK receiver after 250 ms. This
  lets the dispatch event leave before requesting source cleanup; it is not an
  acknowledgement of target opening or authentication.
- Timer callback checks remaining monotonic validity again. Invalid location,
  missing open SDK, failed fetch, invalid/stale config or throwing dispatch never
  schedule cleanup. Missing close support schedules no timer. A throwing close is
  contained with honest status; no retry/fallback/authentication follows.
- No target handle is obtained or closed. There is no new gesture, interval,
  repeated timeout, proof/identity parsing, fragment access or storage access.

## Validation

Commands from this branch:

```sh
node --test miniapp/frontend/tests/launch-transition.spec.cjs
/workspace/FLOW-BRIDGE-GEN/.venv/bin/python -m pytest -q -p no:cacheprovider tests/test_wave02_launch_transition.py
git diff --check
```

- Node: **37 PASS, 0 FAIL, 0 skipped**. All existing 24 VM cases retained;
  12 new VM cleanup cases plus one actual headless synthetic browser test.
  Cleanup coverage: single delayed close/source receiver, duplicate script,
  unsupported/throwing close, missing SDK/open method, dispatch throw, fetch
  failure, HTTP failure, stale/invalid config, invalid address and expiry before
  timer. VM traps still prohibit initData/initDataUnsafe/sendData/fragment access.
- Chromium/Playwright browser test reads the CSP from the real helper source,
  loads only intercepted local assets under it, confirms CSS loading and computed
  light text `rgb(247, 249, 255)` / dark background `rgb(7, 15, 43)`, no console
  errors and no horizontal overflow at 320/360/390/430/1280 CSS pixels.
  SDK intentionally absent in this browser test: no actual transition or native
  window close is represented by these checks.
- Python helper guards: **60 PASS**, no PostgreSQL, identities, sessions or real
  Telegram requests. Default-disabled routes and existing config/profile/expiry
  guards remain tested. Diff whitespace check PASS.

## Delivery and limits

Exactly five assigned files changed: HTML, transition JS, its Node/browser tests,
helper CSP line and this report. No web.py/config.py/telegram.py/style.css,
workflows/registry/migrations, frozen contracts or runtime settings changed.
Final commit SHA/TREE and actual remote publication result are recorded in the
existing chat after commit, avoiding self-referential source SHA text.

Chief must qualify actual source-window closure and target-panel continuity after
integration/deploy on the real native clients, including first-use consent and
repeat launch. The bounded timer cannot establish that Telegram opened the target;
clients may ignore/decline source close or order events differently. No general
native safety/success claim or protocol change is made by this cleanup.

Code22/25, strict isolated10/25, full native LX0/12 remain unchanged. Self-verification
is not independent acceptance. S4 supplemental implementation/tests/report complete;
other streams' live activity is not observable here and is not inferred.
