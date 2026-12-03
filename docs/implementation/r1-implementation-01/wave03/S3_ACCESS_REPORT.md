> **Historical d4ed430 WAVE03 submission, CONTRACT_REVIEW_CORRECTION_REQUIRED.**
> The text below records that earlier submission, not the current recommendation
> or readiness. See [current partial correction](correction-r1/CORRECTED_CONTRACT.md)
> and [source index](correction-r1/SOURCE_INDEX.md). EC03/EC06 remain open.

# [Burn2288 #8 | MASTER #25 | AD-02] — WAVE03 S3 access management — FUNCTIONAL_TEST

## Outcome

Three new real loopback HTTP/disposable PostgreSQL scenarios PASS. The selected
new and relevant regression group is **42 PASS, 0 FAIL/ERROR/SKIP**, 24.79s.
No current-contract backend defect was demonstrated, and no runtime fix is
proposed. This stream adds only tests and this report. It does not implement
enrollment authentication, endpoints, storage or migrations, and makes no native
or independent-auditor acceptance claim. Code22/25, strict10/25, native0/12 stay.

BASE confirmed by remote before work and again after tests:
`66c1e91e0a3860c8b246e82f656d82e511a79283`, TREE
`47dcf380e53a07ba0748bff35202fd1a1d9c8dde`.
Isolated worktree `/workspace/r1-wave03-s3`, branch
`work/burn2288/r1-wave03-s3`; WAVE02 branch is preserved. Exact final source
HEAD/TREE and publication verification are in the accompanying chat handoff,
avoiding a self-referential hash in this report. Runtime eafb0a6 was not accessed
or requalified. No live VDS/bot/account action or private material was used.

## Inspection and gaps

Read AGENTS.md, CONTRIBUTING.md, ROADMAP, WAVE02 report and
OWNER_DECISION_REQUIRED.md, frozen API04–11/BC02–03 requirements and accepted
API139 correction. Reviewed current admin_access/admin_authority, admission
helpers, HTTP listing/mutations and existing authority/API139/WAVE02 tests.

Existing tests already cover pending/materialized revoke, import/bootstrap
non-resurrection, no-op operation receipts, CAS/stale revision, protected owner,
cross-route immutable replay/actor revocation, and independent user/admin scope.
These were not duplicated. The unused domain list_admins helper is not the HTTP
roster adapter; the added tests exercise the registered HTTP routes.

| New scenario | Concrete evidence |
|---|---|
| ADMIN roster pagination/filter, pending revoke | Complete ordered two-page roster; exact numeric lookup and absent partial match; cursor bound to search; another pilot-domain mutation leaves cursor/ETag valid; same-domain API139 revoke invalidates old cursor; fresh search returns revoked pending member with user_id=null; no identity created |
| Pilot roster pagination/filter, revoke | Same boundaries for API07–09; an ADMIN-domain mutation does not invalidate the pilot cursor; revoked membership remains visible with new revision, without creating a user |
| Ordinary ADMIN peer lifecycle | B appoints existing pilot C; C gets equal capabilities, revokes grantor B through API06 UUID, manages pilot admission, receives403 for A through both revoke transports, and self-revokes through API139; committed receipt succeeds once and subsequent replay by revoked C denies; separate C user session survives |

The last scenario verifies current authority at each stage, protected-owner
audit immutability on denied requests, no ADMIN escalation from a pilot grant,
and continued A access. Requests use real adapter paths/body/headers, synthetic
signed launch proofs, and the current server session actor. No browser click or
native action is inferred. The shared legacy-session feature-test stub is
disabled in the new module so PostgreSQL authority remains real.

## Reproduction and results

Python3.12.14, locked repository dependencies via `uv sync --locked --group dev`
with workspace cache. Dedicated local container `r1-wave03-s3-pg`,
`postgres:16.15-bookworm`, bound only to127.0.0.1:55432. Each fixture checks the
standard exact disposable DSN profile before connection and creates/drops its
own test schema. The password below is the repository's public fixture value.

```sh
TEST_DATABASE_URL=postgresql://postgres:fixture-only-disposable@127.0.0.1:55432/elevenbot_test \
DISPOSABLE_POSTGRES_PROFILE=github-service DISPOSABLE_POSTGRES_CONFIRM=YES \
.venv/bin/python -m pytest -q -ra -p no:cacheprovider \
  tests/test_wave03_access_management.py tests/test_r1_authority.py \
  tests/test_r1_api139.py tests/test_wave02_access_management.py \
  tests/test_admin_access.py
```

New-only run: **3 PASS**, 5.71s, first attempt. Final targeted group:
**42 PASS**, 24.79s, no skips or failures. Two existing aiohttp NotAppKeyWarning
sites: miniapp/backend/r1_access.py:56 and miniapp/backend/web.py:113.
Tested source is BASE plus the new test file, SHA256
`fce812980f602f099f8cd8238ea953215ebbccf664d32fd7c5aa688a239c6911`;
only this report was subsequently added. No protocol implementation was changed.

`git diff --check` PASS;114/114 baseline hashes PASS;065–067 byte-identical
to BASE. Test schemas remaining after the suite:0. The dedicated container and
its volume are removed before the final handoff.

## Dependencies and remaining gates

Chief integrates the isolated commit into existing PR119 and adds the new test
file to the explicitly enumerated R1 CI command. Shared workflows and registers
were not edited. No out-of-scope HTTP/UI defect was found to request a foreign
file change.

Enrollment is DESIGN-only until independent chief-auditor contract review.
Any later protocol must retain fresh server ADMIN/admission checks, separate
user/admin scopes, protected A and existing API06/API139 immutable receipts;
device enrollment must not become a cached role grant. One-time enrollment or
defined recovery confirmation does not authorize daily per-login approval.
S3's tests do not establish copied-proof holder binding or native one-tap UX.

S3 assigned implementation/testing scope is complete at commit handoff; other
streams' active counts/progress are not observable from this chat. Subagents0,
new chats0, no cross-chat messages. Target wave status remains
READY_FOR_ENROLLMENT_CONTRACT_AUDIT subject to chief integration and contract
completion, not READY_FOR_FINAL_AUDIT or product acceptance.
