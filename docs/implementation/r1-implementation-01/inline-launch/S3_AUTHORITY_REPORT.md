# [Burn2288 #8 | MASTER #25 | AD-02] — Inline launch S3 authority — FUNCTIONAL_TEST

## Result and owner decision

**PASS_FOR_ISOLATED_BACKEND_SCOPE.** Existing ordinary session establishment
accepts signed inline-shaped Telegram launch data for an eligible USER and a
nonprotected ADMIN. No owner-only/research endpoint or special owner condition
is needed. No concrete backend integration defect was found, so web.py and
r1_access.py are unchanged. Three focused regression cases are added.

The direct R1-WAVE04-INLINE-LAUNCH-CLOSURE order selects OPTION_B and supersedes
the previous reply-button product requirement/analytical stop. S1 removes reply
keyboard and owns Telegram inline launch; S2 owns frontend. This report does not
claim either foreign stream's changes are implemented on this isolated branch.
Frozen sources remain unchanged; the direct owner decision is the current
engineering supplement, not an edit to historical requirements.

Remote BASE confirmed:
HEAD `c0c81e3e5e0c31b9837792dda6d34264506b2639`, TREE
`c86ac421121513c21661813c7beb48331f47bbf9`.
Branch `work/burn2288/r1-inline-s3`. Final source HEAD/TREE and remote publication
proof are delivered in the existing chat. Read AGENTS, frozen OWNER_REQUIREMENTS
§2/ACCEPTANCE AC02–04 and WAVE04 REPORT/S2_LAUNCH_PRODUCT_DECISION. Prior product
options are superseded only by the explicit OPTION_B owner selection.

## Current supported backend seam

- `miniapp/backend/web.py:verified_identity` validates Telegram HMAC, bot binding,
  auth_date and canonical numeric actor; optional launch fields are not an
  owner/research capability. Tests use auth_date/query_id/user/hash, without
  start_param, device setup or owner-only probe data.
- `login` accepts R1 launch_proof/requested_scope/origin; current admission,
  consent and ADMIN are checked server-side before session commit. Both origins
  retain exact guards and separate scoped token hashes. S2 should send the raw
  Telegram SDK initData as the existing launch_proof field; initDataUnsafe is
  not an authority input. No URL bearer, alternate identity or new endpoint.
- `account` and protected access routes reread current role/admission.
  `logout` revokes the presented scoped hash and remains repeat204 after
  role/admission loss. API06 UUID and API139 numeric target semantics are intact.
- `r1_access.py` continues to guard current actor before CAS/mutations/receipt
  replay. Owner protection and pilot-vs-ADMIN distinction are not launch modes.

## Concrete verification

New file `tests/test_inline_launch_authority.py` uses real loopback aiohttp and
the standard guarded disposable PG fixture. Synthetic HMAC proofs are created
locally; no real Telegram IDs/proofs/tokens or external Telegram requests.
The legacy AdminAccess.active feature-test stub is disabled in this module.

| Case | Verified outcome |
|---|---|
| Eligible ordinary USER | Signed launch201, correct non-admin/non-owner Actor, scoped GET200, consumed proof409, logout204 twice, old session401, fresh signed launch201 |
| Eligible ordinary ADMIN | Same ordinary flow for nonprotected ADMIN, with correct current admin Actor and admin scope; no owner-only path |
| ADMIN revoke with separate pilot membership | API139 revoke200; old admin session403; fresh signed admin entry403; existing user session200/admin=false; user session cannot read admin roster; logout of revoked admin session204; protected A still has access |

Existing tests are reused rather than duplicated for invalid signatures/origins,
scope mismatch, expiry, consent rollback, concurrent same-proof use, API06/API139
CAS/immutable cross-route receipts, owner negatives, ACL and upgrade.

Command with public repository fixture credentials:

```sh
TEST_DATABASE_URL=postgresql://postgres:fixture-only-disposable@127.0.0.1:55432/elevenbot_test \
DISPOSABLE_POSTGRES_PROFILE=github-service DISPOSABLE_POSTGRES_CONFIRM=YES \
python -m pytest -q -ra -p no:cacheprovider \
  tests/test_inline_launch_authority.py \
  miniapp/tests/test_wave02_session_contract.py tests/test_r1_api139.py
```

**47 PASS,0 FAIL/ERROR/SKIP,32.47s**, first attempt. Two existing aiohttp
NotAppKeyWarning sites: r1_access.py:56 and web.py:113. Python3.12 with existing
locked dependencies; no packages or runtime manifests changed. Dedicated local
postgres:16.15-bookworm container `r1-inline-s3-pg`, loopback55432, unique schemas
created/dropped by fixtures. Cleanup includes checking0 remaining test schemas
and removing the dedicated container/volume before final handoff.

Tested source revision is BASE plus the new test file; only this report is added
after the run. `git diff --check` and114 baseline hashes are checked before
publication. Only the test and this report change. No full CI run is claimed.

## Integration and limits

Chief should integrate the isolated source commit and add the new test file to
the explicitly enumerated R1 CI command. Ordinary inline UI/SDK transport on
Desktop/Android/iOS and actual actors remain native evidence work; synthetic
proof acceptance alone cannot establish client delivery or holder binding.
No protocol/enrollment/device framework, EC03/EC06 review or new defenses are
introduced. There is no research-expiry renewal or deployment.

S3 backend assignment complete; current engineering evidence is separate from
native/independent acceptance. Code22/25, strict10/25, native0/12,
EC documentary5/7 and ECclosed0/7 remain unchanged. Other streams' activity is
not observed here. Subagents0, new chats0, no cross-chat messages or new PR.
