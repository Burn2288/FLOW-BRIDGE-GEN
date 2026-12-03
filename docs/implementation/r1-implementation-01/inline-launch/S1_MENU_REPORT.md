# [Burn2288 #8 | MASTER #25 | AD-02] — S1 inline main menu — FUNCTIONAL_TEST

Task `R1-WAVE04-INLINE-LAUNCH-CLOSURE`; direct owner decision `OPTION_B_APPROVED`, following `PASS_FOR_WAVE04_IMPLEMENTED_SCOPE`. Source BASE `c0c81e3e5e0c31b9837792dda6d34264506b2639`, TREE `c86ac421121513c21661813c7beb48331f47bbf9`; branch `work/burn2288/r1-inline-s1`. This stream owns Telegram transport/navigation, focused Telegram tests and this report. Chief owns integration and qualification.

## Explicit requirement delta

The direct owner task supersedes the reply location/persistence requirement in frozen [OWNER_REQUIREMENTS](../../../planning/ftl1-manual-acceptance-r1/sources/OWNER_REQUIREMENTS.md) and [ACCEPTANCE](../../../planning/ftl1-manual-acceptance-r1/ACCEPTANCE.md) for this implementation: use the conventional inline web_app option B from [S2 product decision](../wave04/S2_LAUNCH_PRODUCT_DECISION.md), with one main menu. Frozen documents remain unchanged. The five domain functions precede the two panel entrypoints; launch entries are not additional domain sections. Old reply-specific test expectations are replaced because of this explicit decision, not treated as proof of the old criterion.

The main menu flattens to exactly `Открыть студию`, `Личный кабинет`, `Рефералы`, `Поддержка`, `Информация`, `Приложение`, and, for a current DB ADMIN only, last `Админ панель`. Ordinary users have six buttons; administrators have seven. USER URL is exactly `https://flowgen.jcmir.ru/`; ADMIN URL is exactly `https://admin.flowgen.jcmir.ru/`. Neither URL contains an identity, credential, token, research path or query parameter. Arbitrary configured miniapp URLs do not change these origins.

## Implementation

- `telegram_navigation.py`: home appends inline web_app entrypoints after the five existing callback functions; child screens, owned opaque handles, Back/cursor behavior, expiry and style fallback remain. Render metadata records the current page and displayed admin visibility, without account data or credentials.
- `telegram.py`: main renders use a fresh `is_admin_telegram` DB check; exceptions and missing DB authority hide ADMIN. The next private interaction refreshes an already displayed main menu when the role changes. Role refresh edits only the existing R1 reply markup, retaining its callback handles and leaving all navigation state, captions and media untouched. After restart, when the old R1 page/handles are unknown, its controls are retired in place; a fresh menu is published only on explicit navigation. A missing/uneditable message never triggers a replacement send. Hidden/stale buttons grant no authority; the existing immediate backend guard is unchanged.
- Reply menu builders now return `ReplyKeyboardRemove`. Revision 4 sends removal once to existing private chats on their next message/callback, including denial/intercept paths. Legacy text shortcuts and `/miniapp` lead to the same main menu. Welcome/fallback and legacy menu carriers cannot install a second reply menu. Research-owner environment flags cannot restore their previous special reply web_app buttons. Already installed keyboards cannot disappear remotely until a Telegram interaction/removal delivery occurs.
- Original MP4 bytes and filename remain unchanged. The single main inline menu belongs to the R1 media slot; legacy chooser/cards keep separate ownership. No backend/frontend/auth protocol/spec/migration changes.

## Validation

Initial delivery validation (before integration CI): **93 PASS** (92 in the combined run plus the one environment-blocked backup/restore test passed separately after supplying the PostgreSQL 16.15 client binaries from the existing test image). Two existing aiohttp NotAppKeyWarning warnings remain. No test expectation was skipped for the missing client. Protected baseline: **114/114 hashes PASS**. Markdown links: **144 files PASS**; staged whitespace: **PASS**. All generated test schemas were removed before deleting the task-owned disposable container. Tests use synthetic Telegram transport and a loopback disposable PostgreSQL 16 container with tmpfs data. No external Telegram request, native client trial, runtime deploy, paid generation or financial action occurs. Existing HTTP host/scope/signature/session/revoke negative assertions remain; only obsolete reply UI expectations change.

Combined command (prefix with the disposable test environment):

```sh
python -m pytest -q tests/test_ui.py tests/test_navigation.py tests/test_r1_correction_telegram.py tests/test_r1_telegram_navigation.py tests/test_native_launch_probe.py tests/test_wave04_telegram_home.py tests/test_chat_isolation.py tests/test_aggregator_menu.py tests/test_admin_access.py tests/test_telegram_consent.py tests/test_telegram_model_visibility.py tests/test_admission_privilege_boundary.py miniapp/tests/test_miniapp.py::test_telegram_menu_button
```

Separate restored check: `tests/test_admission_privilege_boundary.py::test_populated_backup_restore_requires_acl_reapplication`. The initial combined run reported missing `pg_dump`; the unchanged test passed with real `pg_dump`/`pg_restore` 16.15 binaries copied from the disposable image into a temporary local tool directory. No dependency or runner changes are committed.

The real PostgreSQL scenario covers active ordinary ADMIN, revoke, next-interaction refresh, restart, regrant, authority lookup failure, preserved independent legacy card, and unchanged wallet/ledger/job/media fixtures. Existing HTTP-revoke tests retain rejection of previously valid ADMIN sessions and old privileged callbacks. Research observer signature/host/scope/expiry tests remain separate from the removed keyboard exception.

## Limits and handoff

This delivers source menu behavior only. An inline button is not native evidence of successful ordinary USER/ADMIN login, absence of Telegram consent, mobile support, or compliance with the former reply-tap criterion. Native/client/auth acceptance remains with chief and the existing auditor workflow. The [WAVE04 report](../wave04/REPORT.md) remains the previous qualification record.

No change to 25 task IDs / 27 dependencies, code22/25, strict10/25, native0/12, EC documentary5/7, EC closed0/7, historical81/81 or achieved_level=null. No frozen/main/shared-branch mutation, new PR, enrollment/device protocol, expiry renewal, deployment, merge or next package. Publish only this source branch; stop for chief integration/audit.


## Integration CI correction — BASE 361cb7b

Chief reported regressions on exact BASE `361cb7ba02a996457ef1d8bc043e04e1636c0462`, TREE `1c5eda973f3ffb9fb705fe0de9ff7c5bf678ef89`. This correction is a separate commit on the same S1 branch, based directly on that revision; the original local tip is preserved in `archive/r1-inline-s1-before-ci-fix`. It changes only the two Telegram source files, focused Telegram tests and this report. No chief/shared branch, runtime, financial/media source or protocol changes.

The previous `refresh_main_menu` called `r1_screen` and restored the active legacy ID afterward. That repaired persisted focus but could not undo a newly sent home message becoming the latest visible message. Integration CI correctly caught this for funded USER history (600 credits) and reopening saved images after send-photo failure/restart. Those two test files and all their financial/media/recovery assertions remain byte-identical to BASE.

The correction uses `edit_message_reply_markup` against the existing R1 message ID. A cached known home changes only its launch-entry visibility; all five callback handles, TTLs and callback registration remain unchanged. No send, caption/media edit, deletion or navigation-state write occurs. Deleted/uneditable messages and unknown network outcomes return without replacement; role visibility is not marked refreshed, so a later interaction can retry. Explicit unsupported-style rejection alone permits the existing unstyled fallback, with identical callbacks. Backend current-role checks remain immediate and unchanged.

After restart the previous screen type/markup and opaque handles are unavailable. The safe fallback removes that R1 message's controls once, in place, rather than inventing a home or replacing a child screen's Back controls with an unrelated root menu. Normal `/menu`, `/start` and explicit menu navigation can publish the fresh authorized menu. Failed retirement never sends a fallback message. Legacy history/card/recovery stays the last visible screen and retains its exact state.

`test_topup_audit_denied_without_privileges` now accepts exactly one text `Главное меню` carrying `ReplyKeyboardRemove(remove_keyboard=True)`, with neither old keyboard nor inline controls. It still requires the exact denial and byte-equivalent payments query result; no privileged content or financial mutation is accepted. This is solely the already authorized residual-keyboard cleanup exception.

Additional focused tests check no new visible home behind a legacy history card, unchanged navigation state/media/callbacks, one-time restart retirement, and no replacement after missing-message/network errors. Existing role tests now exercise a non-navigation private interaction (`/unknown`); `/cancel` explicitly opens home and therefore did not isolate the background role-refresh behavior.

Targeted disposable PostgreSQL run: **25 PASS**, including both funded-user variants, saved-image recovery, both denied-audit actors, role/revoke tests and three added refresh regression tests. **Final combined validation: 101 PASS in 58.95s**, comprising the previous 93-test suite, all five reported parametrized CI regression cases, and three added tests. Two pre-existing aiohttp NotAppKeyWarning warnings remain. PostgreSQL dump/restore runs with real 16.15 clients; no skipped test. Protected baseline: **114/114 hashes PASS**. Markdown links: **151 files PASS**; staged whitespace: **PASS**. Status: `READY_S1_INLINE_MENU_CI_FIX_FOR_INTEGRATION`. Native/strict/EC counters and achieved level remain unchanged; this corrects source behavior only.


To reproduce the combined 101-test run, use the earlier combined suite command above and add these selectors with the same disposable PostgreSQL profile and `pg_dump`/`pg_restore` on PATH:

```sh
tests/test_public_image_topup.py::test_funded_regular_user_with_one_config
tests/test_image_recovery.py::test_saved_image_reopens_after_send_photo_failure_and_restart
tests/test_topups.py::test_topup_audit_denied_without_privileges
```

The navigation restart assertion explicitly checks retired unknown controls are absent; when home markup is known it still requires seven owner buttons and the exact ADMIN origin. No weaker role/signature/financial/media/recovery criterion is introduced. Test schemas are cleaned by fixtures and the task-owned disposable container is removed. No native/deploy claim or change to chief's candidate is made by this source correction.
