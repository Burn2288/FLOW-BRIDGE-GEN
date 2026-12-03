# [Burn2288 #8 | MASTER #25 | AD-02] — S1 inline main menu — FUNCTIONAL_TEST

Task `R1-WAVE04-INLINE-LAUNCH-CLOSURE`; direct owner decision `OPTION_B_APPROVED`, following `PASS_FOR_WAVE04_IMPLEMENTED_SCOPE`. Source BASE `c0c81e3e5e0c31b9837792dda6d34264506b2639`, TREE `c86ac421121513c21661813c7beb48331f47bbf9`; branch `work/burn2288/r1-inline-s1`. This stream owns Telegram transport/navigation, focused Telegram tests and this report. Chief owns integration and qualification.

## Explicit requirement delta

The direct owner task supersedes the reply location/persistence requirement in frozen [OWNER_REQUIREMENTS](../../../planning/ftl1-manual-acceptance-r1/sources/OWNER_REQUIREMENTS.md) and [ACCEPTANCE](../../../planning/ftl1-manual-acceptance-r1/ACCEPTANCE.md) for this implementation: use the conventional inline web_app option B from [S2 product decision](../wave04/S2_LAUNCH_PRODUCT_DECISION.md), with one main menu. Frozen documents remain unchanged. The five domain functions precede the two panel entrypoints; launch entries are not additional domain sections. Old reply-specific test expectations are replaced because of this explicit decision, not treated as proof of the old criterion.

The main menu flattens to exactly `Открыть студию`, `Личный кабинет`, `Рефералы`, `Поддержка`, `Информация`, `Приложение`, and, for a current DB ADMIN only, last `Админ панель`. Ordinary users have six buttons; administrators have seven. USER URL is exactly `https://flowgen.jcmir.ru/`; ADMIN URL is exactly `https://admin.flowgen.jcmir.ru/`. Neither URL contains an identity, credential, token, research path or query parameter. Arbitrary configured miniapp URLs do not change these origins.

## Implementation

- `telegram_navigation.py`: home appends inline web_app entrypoints after the five existing callback functions; child screens, owned opaque handles, Back/cursor behavior, expiry and style fallback remain. Render metadata records the current page and displayed admin visibility, without account data or credentials.
- `telegram.py`: main renders use a fresh `is_admin_telegram` DB check; exceptions and missing DB authority hide ADMIN. The next private interaction refreshes an already displayed main menu when the role changes. After restart the R1 slot can be rebuilt with current authority; an independent active legacy card/quote retains its active slot and media state. Hidden/stale buttons grant no authority; the existing immediate backend guard is unchanged.
- Reply menu builders now return `ReplyKeyboardRemove`. Revision 4 sends removal once to existing private chats on their next message/callback, including denial/intercept paths. Legacy text shortcuts and `/miniapp` lead to the same main menu. Welcome/fallback and legacy menu carriers cannot install a second reply menu. Research-owner environment flags cannot restore their previous special reply web_app buttons. Already installed keyboards cannot disappear remotely until a Telegram interaction/removal delivery occurs.
- Original MP4 bytes and filename remain unchanged. The single main inline menu belongs to the R1 media slot; legacy chooser/cards keep separate ownership. No backend/frontend/auth protocol/spec/migration changes.

## Validation

Status: `READY_S1_INLINE_MENU_FOR_INTEGRATION`. Focused checks: **93 PASS** (92 in the combined run plus the one environment-blocked backup/restore test passed separately after supplying the PostgreSQL 16.15 client binaries from the existing test image). Two existing aiohttp NotAppKeyWarning warnings remain. No test expectation was skipped for the missing client. Protected baseline: **114/114 hashes PASS**. Markdown links: **144 files PASS**; staged whitespace: **PASS**. All generated test schemas were removed before deleting the task-owned disposable container. Tests use synthetic Telegram transport and a loopback disposable PostgreSQL 16 container with tmpfs data. No external Telegram request, native client trial, runtime deploy, paid generation or financial action occurs. Existing HTTP host/scope/signature/session/revoke negative assertions remain; only obsolete reply UI expectations change.

Combined command (prefix with the disposable test environment):

```sh
python -m pytest -q tests/test_ui.py tests/test_navigation.py tests/test_r1_correction_telegram.py tests/test_r1_telegram_navigation.py tests/test_native_launch_probe.py tests/test_wave04_telegram_home.py tests/test_chat_isolation.py tests/test_aggregator_menu.py tests/test_admin_access.py tests/test_telegram_consent.py tests/test_telegram_model_visibility.py tests/test_admission_privilege_boundary.py miniapp/tests/test_miniapp.py::test_telegram_menu_button
```

Separate restored check: `tests/test_admission_privilege_boundary.py::test_populated_backup_restore_requires_acl_reapplication`. The initial combined run reported missing `pg_dump`; the unchanged test passed with real `pg_dump`/`pg_restore` 16.15 binaries copied from the disposable image into a temporary local tool directory. No dependency or runner changes are committed.

The real PostgreSQL scenario covers active ordinary ADMIN, revoke, next-interaction refresh, restart, regrant, authority lookup failure, preserved independent legacy card, and unchanged wallet/ledger/job/media fixtures. Existing HTTP-revoke tests retain rejection of previously valid ADMIN sessions and old privileged callbacks. Research observer signature/host/scope/expiry tests remain separate from the removed keyboard exception.

## Limits and handoff

This delivers source menu behavior only. An inline button is not native evidence of successful ordinary USER/ADMIN login, absence of Telegram consent, mobile support, or compliance with the former reply-tap criterion. Native/client/auth acceptance remains with chief and the existing auditor workflow. The [WAVE04 report](../wave04/REPORT.md) remains the previous qualification record.

No change to 25 task IDs / 27 dependencies, code22/25, strict10/25, native0/12, EC documentary5/7, EC closed0/7, historical81/81 or achieved_level=null. No frozen/main/shared-branch mutation, new PR, enrollment/device protocol, expiry renewal, deployment, merge or next package. Publish only this source branch; stop for chief integration/audit.
