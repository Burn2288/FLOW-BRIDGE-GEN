# [Burn2288 #8 | MASTER #25 | AD-02] — WAVE02 S3 access management — FUNCTIONAL_TEST

## Result and scope

Four new isolated functional cases PASS; targeted group **28 PASS, 0 FAIL,
0 ERROR, 0 SKIP**, 22.55 seconds. No product defect was observed, so no domain,
HTTP, frontend, migration or contract change is proposed. This is real loopback
HTTP/PostgreSQL plus synthetic signed proof and a fake Telegram transport; it is
not browser interaction or native acceptance. Code22/25, strict10/25,
native0/12 remain unchanged.

Remote `dev/r1-implementation-01` was checked before work and after tests:
BASE `98a2f243959851557d2b1b209da95f21baae2415`, TREE
`f7570af4dff9334ca4fef32a29e52357ff03160b`. AGENTS.md, CONTRIBUTING.md and
CONTEXT_RECOVERY_20261203.md were read. Chief owns integration and VDS.
No subagents, other chats, real accounts or VDS resources were used.

An existing local branch named `work` prevents a `work/...` ref in the original
repository. A separate repository `/workspace/r1-wave02-s3` was therefore
initialized from the exact BASE, with branch `work/burn2288/r1-wave02-s3`.
The original checkout and its branches were preserved. Only this report and
`tests/test_wave02_access_management.py` are deliverables. The commit SHA/TREE
and factual publication outcome are supplied in the accompanying chat handoff
to avoid a self-referencing commit hash in this file.

## Gaps selected before implementation

Existing test_r1_api139.py already checks pending revoke, UUID/numeric
normalization, cross-route immutable replay, owner403, stale revision,
fingerprint conflict, revoked actor, race, ACL and pre067 upgrade.
Existing test_r1_correction_telegram.py covers invalidation of old admin
sessions/callbacks for both routes and non-resurrection on restart/import.
These cases were retained and run rather than duplicated.

The added cases exercise these independent transitions:

| Case | Setup and action | Expected boundary verified |
|---|---|---|
| Admin revoke, no pilot | B has open admin and user sessions; A revokes B via API06 | Both sessions deny; pending admin form cannot grant a pilot; no new membership/audit |
| Admin revoke, separate pilot | Same, but B also has explicit pilot membership | Admin session and stale form deny; old user session survives and reports admin=false; A stays protected |
| Pilot revoke while ADMIN | A revokes B pilot, then revokes ADMIN | ADMIN first preserves both sessions and a working Telegram tariff callback; removal of last admission source denies HTTP and stale callback |
| Pilot promoted to ADMIN | C opens user session, receives ADMIN, then loses ADMIN | Current actor reflects role changes; existing user session never gains admin scope, including Host/Origin change; fresh admin session denies after revoke; independent user admission survives |

Commands use the same paths/body/revision/key shape as admin UI forms and the
real server adapter. The suite does not claim that a DOM click was tested.
The global feature-test stub for legacy admin login is explicitly disabled in
this module; authority is read from PostgreSQL. No guard is mocked.

## Environment and reproducible validation

Dependencies: Python3.12.14, repository `uv.lock`, `uv sync --group dev` with
the cache in `/workspace/.cache/uv`. Default cache was read-only; using a
workspace cache resolved that local setup issue without changing project files.
PostgreSQL: dedicated local container `r1-wave02-s3-pg`, image
`postgres:16.15-bookworm`, loopback port55432, database `elevenbot_test`.
No production forwarding or external database is involved.

The standard repository `github-service` disposable profile and explicit
confirmation are required by conftest before connection; every case creates
and drops a unique test schema. The PostgreSQL password is the public fixture
value defined by scripts/disposable_test_db.py and the existing CI profile.

```sh
TEST_DATABASE_URL=postgresql://postgres:fixture-only-disposable@127.0.0.1:55432/elevenbot_test \
DISPOSABLE_POSTGRES_PROFILE=github-service DISPOSABLE_POSTGRES_CONFIRM=YES \
.venv/bin/python -m pytest -q -ra -p no:cacheprovider \
  tests/test_wave02_access_management.py \
  tests/test_r1_api139.py tests/test_r1_correction_telegram.py
```

Result: **28 passed, 2 warnings in22.55s**. Both warnings are existing aiohttp
NotAppKeyWarning sites in r1_access.py/web.py. An initial new-only run had
3 PASS/1 FAIL because the test expected an admin denial message after both
admission sources were revoked. The actual earlier admission gate correctly
denied it; the expected message was corrected and positive callback assertions
were strengthened. This was a test expectation defect, not a product fix.

`git diff --check` passed. All changes are additive within the assigned files;
065–067, accepted API06/API139, frozen PR118 directory and runtime sources
are unchanged. New PRs and shared branch updates are not part of this stream.

## Integration and remaining gates

Chief should integrate the isolated commit and include
tests/test_wave02_access_management.py in the applicable integrated CI command.
The current R1 workflow enumerates files explicitly, so it will not automatically
include the new file; workflow changes are outside S3 ownership.

Native B/C/D accounts, actual reply one-click launch, client matrix, LX01–LX12,
independent audit and overall package acceptance remain with chief. There is
no new native evidence and no acceptance increase. S3 execution is complete
when the commit/publication handoff is delivered; status of the other four
streams is not independently observable here, and subagents remain0.
