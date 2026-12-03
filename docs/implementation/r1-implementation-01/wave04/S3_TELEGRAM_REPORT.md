# [Burn2288 #8 | MASTER #25 | AD-02] — WAVE04 S3 Telegram home — FUNCTIONAL_TEST

## Result

The R1 inline home now sends the existing original animation with the exact
approved five-row menu underneath it. Child screens stay text; Back to home
restores the animation. Re-rendering the same home edits its caption instead of
uploading another animation. Existing welcome/onboarding photo remains separate.
No asset, authentication, config, session or navigation-tree implementation changed.
This closes the demonstrated source presentation mismatch, not native acceptance.

BASE remote verified: `e8251403cce7d377638a00a2b7d739ae0cda052b`, TREE
`04472b41f9cb26eeb30ba3f0639dd13b98863576`. Branch
`work/burn2288/r1-wave04-s3`. Source HEAD/TREE and publication proof accompany
the final chat handoff; no new PR/shared-branch push is made.

## Requirement and asset provenance

Read AGENTS, scope-realignment MINIMAL_REMAINING_WORK/TASKLIST/
FUNCTIONAL_TEST_SCOPE_MATRIX and frozen OWNER_REQUIREMENTS §1/1.1 plus
ACCEPTANCE AC05. The later direct WAVE04 instruction authorizes this functional
fix despite the preceding analytical stop; pending auth protocol stays untouched.

Existing `src/elevenbot/darkflow-energy-strip-1200x80-2x.mp4` is already used by
the legacy chooser through AGGREGATORS_ANIMATION. Its SHA256 matches the frozen
BASELINE_SHA256SUMS asset entry:
`a46188231431e988b3b568c3798f9e2c8b66060a1c849c98b4e323f1233c0162`.
`ffprobe` reports MP4 container, H.264,1200×80,6.000000s. It is Telegram animation
video, not a newly selected/generated GIF. The bytes and packaged path are unchanged.

Before: `r1_screen(Page('home'))` always called catalogue_screen without media.
After: home passes that exact existing animation; all other pages pass None.
An explicit unsupported-button-style error during animation send propagates to
the existing read-only style retry, which sends the same animation/handles with
unstyled markup. Previously the generic media fallback swallowed that error and
lost the animation. Missing/rejected media still has readable text fallback;
network/unknown outcomes are never retried. No future studio functionality added.

## Focused verification

Tested BASE plus telegram.py, the new focused test and one updated expectation
in test_ui.py. An existing locked Python3.12 environment was reused; no dependency
or manifest change. Dedicated postgres:16.15-bookworm container on loopback55432,
standard `github-service` disposable DSN guard and unique disposable schemas.

```sh
TEST_DATABASE_URL=postgresql://postgres:fixture-only-disposable@127.0.0.1:55432/elevenbot_test \
DISPOSABLE_POSTGRES_PROFILE=github-service DISPOSABLE_POSTGRES_CONFIRM=YES \
python -m pytest -q -ra -p no:cacheprovider \
  tests/test_wave04_telegram_home.py tests/test_r1_telegram_navigation.py \
  tests/test_ui.py tests/test_navigation.py
```

**51 PASS,0 FAIL/ERROR/SKIP, no warnings,14.26s.** Four new tests verify original
asset bytes, exact home tree, animation→text→Back transitions, library parent
page/cursor, no duplicate home upload, same-handle unstyled animation retry,
missing-media fallback and no retry on unknown network outcome. Existing tests
cover /start/menu, stale callbacks, readable styles, current-role navigation,
welcome/restart and active-message cleanup. Fake transport/disposable PG results
are not native Telegram client measurements.

Initial mixed run without a DSN had35 PASS,1 stale animation-count expectation
FAIL and4 PG-fixture setup errors. The expected count was updated from3 to4
because /start now includes the required home animation; all original tree,
deletion and fallback assertions remain. The final guarded run above resolves
all five failures/errors without weakening guards or skipping cases.

Cleanup:0 remaining test schemas; dedicated container and volume removed.
`git diff --check` passes. Only telegram.py, tests/test_ui.py,
tests/test_wave04_telegram_home.py and this report are changed. Frozen assets,
contracts, migrations, runtime, research expiry and acceptance register remain.

## Handoff and limits

Chief integrates this isolated commit and includes the new test in the explicit
R1 CI file list. Native Desktop/Android/iOS visual playback, style support and
multi-user AC05 remain qualification work; they are not asserted by these tests.
No deploy, bot operation or VDS access was performed. S3 assigned source fix and
focused verification are complete; other streams' activity is not observable
here. Subagents0, new chats0; code22/25, strict10/25, native0/12 and
EC documentary5/7, ECclosed0/7 are unchanged.
