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
Existing writers remain stopped pending the private, approved Global_admin and
test-bot inputs. No account is created by the bootstrap helper. Additional
ADMIN/pilot accounts are not required for initial owner-only bootstrap; they
remain prerequisites for later multi-user qualification.

The active backend Compose invocation is:

```sh
cd /root/apps/releases/d808a29a73016dd926a8f45e0ecf274822fc3bd6
docker compose -p flowbridge-vds-test -f compose.yaml -f compose.miniapp.yaml \
  -f compose.qualification.yaml up -d --no-deps --no-build miniapp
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
commits may follow without changing the deployed application revision.
