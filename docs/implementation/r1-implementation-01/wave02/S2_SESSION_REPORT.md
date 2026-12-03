# WAVE02 S2 — session contract

`[Burn2288 #8 | MASTER #25 | AD-02] — Пользовательские session tests — FUNCTIONAL_TEST`.

## Capability, base and scope

Remote PR119 branch was fetched and confirmed at
`98a2f243959851557d2b1b209da95f21baae2415`, TREE
`f7570af4dff9334ca4fef32a29e52357ff03160b` before implementation.
AGENTS.md, CONTRIBUTING.md and CONTEXT_RECOVERY_20261203.md were read.
Separate checkout: `/workspace/r1-wave02-s2`, branch
`work/burn2288/r1-wave02-s2`. The source checkout's local `work` ref prevented
a nested worktree branch, so a separate local clone was initialized from exact
BASE without changing that ref or the source working tree.

Python 3.12.14, pinned acceptance requirements and managed rootless Docker are
available. PostgreSQL uses `postgres:16.15-bookworm`, task-specific container
`s2-wave02-postgres`, disposable tmpfs, loopback port55432 and the repository's
exact `github-service` guard with explicit confirmation. No Windows/VDS secrets,
real bot, production database or external actor is used.

S2 implementation/test work is complete; publication/commit identity is recorded
in the originating chat after this report is committed. S1/S3/S4/S5 progress and
global active count are not independently observable here. This stream has one
executor, subagents0; no new chats, delegation or messages to other chats.
Code22/25, strict isolated10/25 and native0/12 remain unchanged.

## Implemented diff

Only three owned files change:

- `miniapp/backend/web.py`: retain empty query values when validating Telegram
  proof, so blank duplicates cannot disappear and unsigned blank fields cannot
  be silently excluded from the signed message. Correctly signed empty fields
  remain valid. Reject duplicate JSON request keys and non-JSON NaN/Infinity
  constants, normalize JSON nesting failure into the existing401 path.
- `miniapp/tests/test_wave02_session_contract.py`:25 functional cases over actual
  HTTP adapters and PostgreSQL migrations, with synthetic HMACs and roster data.
- This report. `session_security.py` requires no change; no migration, route,
  new authentication protocol, API139 or authority change is introduced.

Baseline reproduction before the backend fix:11 passed,7 failed. Six failures
were malformed inputs incorrectly returning201 (duplicate JSON proof/scope,
NaN, blank duplicate user/hash, unsigned blank field). The seventh was an initial
test assumption about demo funding: private pilot consent correctly uses the
live balance surface and does not add a demo grant. That test was corrected to
assert ledger preservation; no product behavior was changed for it.

## Meaningful coverage and results

Final targeted run on2026-12-03: **76 passed,0 failed,0 skipped**,39.40seconds.
Two existing aiohttp NotAppKeyWarning warnings remain. Classification:
`LOCAL_FIXTURE_REAL_HTTP_POSTGRES_SYNTHETIC_SIGNATURE`, never native acceptance.

```sh
TEST_DATABASE_URL=postgresql://postgres:fixture-only-disposable@127.0.0.1:55432/elevenbot_test \
DISPOSABLE_POSTGRES_PROFILE=github-service DISPOSABLE_POSTGRES_CONFIRM=YES \
/tmp/s2-wave02-venv/bin/python -m pytest -q -p no:cacheprovider \
  miniapp/tests/test_wave02_session_contract.py \
  miniapp/tests/test_session_security.py tests/test_r1_http_access.py \
  miniapp/tests/test_miniapp.py tests/test_native_launch_probe.py \
  tests/test_openapi_viewer.py tests/test_r1_api139.py --tb=short
```

The new tests establish:

- The same proof in overlapping transactions on two distinct PostgreSQL backend
  PIDs, on user/user, user/admin and admin/admin surfaces: exactly one201 and
  one409 SESSION_REPLAY; only the session table changes. Winning bearer is
  unusable on the opposite scope.
- Concurrent first onboarding with the same proof creates one identity/consent,
  one user, two wallets, one conversation and one session. Further replay leaves
  every application table unchanged and does not grant funds.
- Failure after actual identity, consent and session writes rolls back every
  application table: domain rejection403, dependency outage503 and actual
  PostgreSQL division-by-zero503. The identical proof succeeds after recovery.
- Missing/outdated consent returns428 without materialization/consumption;
  denied admin scope rolls back the new pilot identity/wallets. Subsequent
  permitted user exchange succeeds with the same proof.
- Reads do not extend expiry; logout is repeatable; revoked/expired bearer is
  denied. Replay also rolls back expired-row cleanup. Reordered proof fields
  cannot bypass canonical replay tracking. Old proof fails at the verifier
  clock consistent with600-second session expiry; a fresh proof succeeds.
- Invalid request cases have no table side effects and cannot burn valid proof:
  duplicate keys, NaN, nested/non-object/unknown-field bodies, empty duplicate
  signed fields, missing/mismatched scope/origin, wrong bot and old auth_date.
- Legacy200 exchange, R1 replay409, and correctly signed empty values remain
  supported. Existing HMAC/current-authority, observer and API139 regressions pass.

Snapshots cover every table in the random test schema, including identities,
consent columns, sessions, wallets, ledger and authority. Nontransactional sequence
increments are deliberately excluded. Random schemas are dropped in fixture
cleanup; post-run residual `wave02_s2_%` schema count was0.

Checked source SHA256 values tie the successful run to the final code bytes:

| File | SHA256 |
|---|---|
| miniapp/backend/web.py | ea45457ef253fa66f9c844db62e6170324b2e144993f0128db2bcf4dc459b3ef |
| miniapp/backend/session_security.py, unchanged | d1e8e303b6c67f8e908174e6da623cc7652e7e235026d03c2acbe3afa5c51373 |
| miniapp/tests/test_wave02_session_contract.py | 7e8d88f45d2a25f97d01abb0fa0595904e2b126813ee7fa483ddf50dce651600 |

`git diff --check` passed. The existing R1 workflow enumerates test files and does
not name this new file. Chief should include it in that targeted job during
integration; normal full pytest discovery already includes it. No workflow file
was edited outside ownership.

## LX07 ownership binding: alternatives and prerequisites

Unique consumption prevents a second exchange; it does not authenticate the
first presenter independently of a copied signed proof. A holder of C's unused
proof can still win the first exchange as C. None of these tests claims otherwise.
HMAC authenticity, Origin/Host, query_id, an ordinary cookie or a newly issued
nonce alone do not resolve that distinction. Signed direct/Main launch alone
also does not establish holder binding.

| Candidate | Independent trust requirement | UX/practical gate |
|---|---|---|
| Correlate exchange with a bot update from the actual actor | Server must obtain actor from Telegram's authenticated update, compare it with signed proof and bind a single exchange challenge; client-provided actor is insufficient | Keyboard WebApp sendData closes the app. Reopening/confirmation may add an action. S1/chief must prove actual one-click behavior before selecting a protocol; no implementation here |
| Previously enrolled device key, with proof of possession at exchange | Initial enrollment must already have independent trusted actor verification; proof must bind the exchange to the enrolled key and possession must be verified | Could retain one-click on an enrolled device, but first use/new device/recovery needs a trusted flow and key-storage threat model; enrolling solely from the copied initData repeats the defect |
| Platform-supplied holder-bound attestation | Verifiable Telegram attestation must bind actor to a request/device public key and fresh exchange, with server-verifiable possession | No available platform capability established in this work; cannot invent one or claim compatibility. Requires documented support and real client reproduction |

Per-login bot approval is a possible trustworthy fallback only if it identifies
the actor independently and binds that exact exchange. It can require another
action and therefore is not an accepted replacement for frozen one-click UX.
No new endpoint, cookie/nonce protocol, holder key or fallback is implemented.

## Integration and remaining gates

Chief can cherry-pick the single published branch commit onto the agreed
integration candidate, add the new test path to its targeted CI list and run
mandatory exact-candidate checks. Select an ownership protocol only after the
trust/UX prerequisites above are established. Native C/D before/after-consumption
copy tests, real client versions, one-click reply launch and all LX gates remain
unaccepted; no native case was run here. Self-tests are not independent audit.
No main/shared dev branch, frozen contract, shared report/registry, VDS, bot,
account, real grant, financial operation or paid generation was changed.
