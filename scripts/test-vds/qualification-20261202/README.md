# Windows-local execution record, 2026-12-02

`[Burn2288 #8 | MASTER #25 | AD-02] — VDS qualification — FUNCTIONAL_TEST`.

These are the reviewed, one-time operator commands used for the sole authorized
`root@103.65.231.24` sandbox. They are an execution record, not another deployment
framework. Existing `compose.yaml` and `compose.miniapp.yaml` manage the services.
Only the local coordinator runs mutations. Private configuration, DB dumps,
media, rosters and build logs stay under `/root/flowbridge-qualification` or the
private release directory, outside Git.

Execution sequence: fixed-target `Connect-Qualification.ps1` offline/identity
gate; existing read-only inventory; `binding.sh`; `private-check.sh`;
`backup.sh`; exact archive transfer; `stage.sh`; `migrate.sh`;
`web-deploy.sh`; exact correction archive transfer; `stage-d808.sh`;
`web-d808.sh`; `final-check.sh`; `financial-readonly.sh`. The first inventory printed all results but
returned 1 on a trailing CR injected by Windows PowerShell stdin. The operator
wrapper now normalizes line endings and appends an explicit successful exit.
The first isolated-migration invocation completed that one operation but Docker
consumed the remaining stdin. The recorded migration script closes container
stdin and was rerun: isolated upgrade was a no-op, then preservation validation
and source upgrade completed successfully.

`backup.sh` and staging scripts intentionally refuse an existing destination.
Do not treat their failure on an already-executed run as a fresh qualification.
The owner subsequently supplied the private JSON and explicitly confirmed the
dedicated test bot. `owner-bootstrap.sh` preserved a new private pre-bootstrap
dump, initialized only the existing verified owner, validated the four expected
table changes and recreated the backend. `bot-readiness.sh` verified runtime
authority, empty background queues and real read-only getMe/getWebhookInfo
binding. The first readiness attempt used READ ONLY around an authority row
lock and failed without changing state; the helper now separates that lock
transaction from the read-only queue scan. `start-approved-runtime.sh` started
the exact d808 bot/worker/backend with paid/background provider paths disabled.
`post-bootstrap-health.sh` verifies health, actual runtime authority and financial
diagnostics. `isolated-owner-protection.sh` ran six rolled-back denial probes
only in the isolated restored database. No identities/accounts were fabricated.
Additional ADMIN/pilot accounts remain prerequisites for multi-user scenarios,
not for this owner-only bootstrap.

`stage-d392.sh` prepares the exact test-corrected revision and deliberately copies
the already-approved private d808 configuration, rather than reverting to the
old checkout environment. `cutover-d392.sh` creates another private backup,
fences all three writers, validates idempotent migrations/ACL and equality of all
table fingerprints, then recreates and attests all three services to d392.

The final active application Compose invocation is:

```sh
cd /root/apps/releases/d392088e62dd5225c26ef1e40093acca4a069c45
docker compose -p flowbridge-vds-test -f compose.yaml -f compose.miniapp.yaml \
  -f compose.qualification.yaml up -d --no-deps --no-build bot worker miniapp
```

Do not restart the old pre-065 writers against the upgraded authority schema.
Rollback requires a compatible candidate retaining migrations/receipts/ACL;
the original dump is a recovery artifact, not permission to overwrite the live
source as a drill.

`public-browser.cjs` uses real HTTPS and an ordinary local Chrome without
fixtures, Telegram proof, TLS exceptions or account actions. Set
`QUAL_PLAYWRIGHT_MODULE` to the installed Playwright module path,
`QUAL_CHROME_PATH` to the local Chrome executable, and optionally
`QUAL_EVIDENCE_DIR` to the output directory. It captures both origins at five
widths and bounded anonymous GET requests. It does not execute LX01–LX12.

The initial source package was exactly c049/71fef. The later app correction
changes only the misleading anonymous login hint: d808/85cd6. Tooling/report
commits may follow without changing the deployed application revision. Final
runtime d392/2abb1 adds test corrections, with no further application/migration
change. Its exact CI is 45/45 push workflows and 102/102 latest checks PASS.
The ML01 first attempt stalled between setup and package installation for over
12 minutes; only that run was cancelled and rerun on the same SHA. Attempt2
succeeded. The cancelled attempt remains history, not a passed execution.
