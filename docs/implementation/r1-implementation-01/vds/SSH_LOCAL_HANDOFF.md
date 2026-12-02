> Актуализация Windows Local, 2026-12-02: SSH/infra/upgrade/ACL/owner-only bootstrap и запуск bot/worker/backend реально выполнены; d392 CI45/45 push runs и102/102 checks PASS. Ниже сохранён подготовительный runbook/исторический срез8c677; его NOT_RUN относится к моменту подготовки. Текущие факты — в [едином отчёте](VDS_QUALIFICATION_REPORT.md). Native LX01–LX12 и multi-user acceptance остаются NOT_RUN/BLOCKED.

# Windows-local SSH handoff — VDS qualification

`[Burn2288 #8 | MASTER #25 | AD-02] — SSH qualification handoff — FUNCTIONAL_TEST`.

**Current status: TRUST_CONFIRMED / WINDOWS_EXECUTION_NOT_RUN / SSH BLOCKED.** The owner independently confirmed through the hosting console that the ED25519 fingerprint below matches and explicitly authorized use of the existing key from the Windows-local terminal. This closes the independent host-trust gate; no repeated permission request is needed. The executor is still Linux Cloud, the private key is unavailable here, and no Windows-local execution API/terminal session is available to this thread. No SSH connection, host enrollment, VDS inventory/modification or native experiment has been performed by this handoff. A terminal handoff was queued through the UI, but no attached local terminal was observed; queuing is not execution. Do not transfer the key to unblock Cloud.

Basis: owner directive `R1-IMPLEMENTATION-01-VDS-QUALIFICATION`, sections 3–5. Candidate baseline HEAD `c04968956aa3e42665e9ed957be6b53bc53b91ba`, TREE `71fefacd9bd0f4c47ef1194c0465c69239ee868a`. Before later deployment, the coordinator must recheck the agreed exact candidate refs. This handoff changes neither main nor frozen PR118.

## Fixed target and trust gate

| Field | Required value |
|---|---|
| Address / port / user | `103.65.231.24` / `22` / `root` |
| Expected first identity | `whoami` = `root`; `hostname` = `vps45293` |
| Owner-local private-key path | `Join-Path $env:USERPROFILE '.ssh\flowbridge_test'` |
| Host key type | ED25519 |
| Expected fingerprint | `SHA256:ahdszJScAbC+8UxZ859mdDXnT+0MWmFov8moUKRsC+0` |
| Existing host trust file | Windows-local `%USERPROFILE%\.ssh\known_hosts` |

The fingerprint was first observed during the owner's initial connection and has now been independently confirmed through the trusted hosting console. **TRUST_CONFIRMATION=CLOSED** on the owner's explicit matching-fingerprint response. The coordinator should retain the redacted approval reference/time supplied by root; the original message containing the personal Windows path is not a public artifact. The expected value must still match the existing local ED25519 known_hosts entry on every run.

A matching known_hosts entry alone is not independent confirmation, and this script cannot verify the origin of an attestation. The trusted-console public-host-key check used for that independent confirmation is:

```sh
ssh-keygen -l -E sha256 -f /etc/ssh/ssh_host_ed25519_key.pub
```

If the local entry or a later independently observed fingerprint differs, stop and report the mismatch; do not remove/replace known_hosts entries, run ssh-keyscan as a trust substitute, or accept a changed key. No private key is needed for the console public-key check.

## Minimal Windows-local sequence

Use an already authorized local checkout in the owner's Windows Codex terminal. Keep SSH and all subsequent VDS operations under one local coordinator; no competing deploy, restore, migration or Caddy writers. Do not copy the private key into this checkout, Linux Cloud, VDS, GitHub or artifacts; do not use `Get-Content` or print/read its bytes. Do not create a new key as a workaround.

1. Review the fixed-target [script](../../../../scripts/test-vds/Connect-Qualification.ps1). From the local checkout, run the offline preflight:

   ```powershell
   .\scripts\test-vds\Connect-Qualification.ps1
   ```

   This checks Windows, `ssh.exe` / `ssh-keygen.exe`, key existence with `Test-Path`, and the fingerprint of the existing exact-target ED25519 known_hosts entry. It does not open the private key or connect. Expected: `LOCAL_PREFLIGHT=PASS`, `SSH=NOT_RUN`. A missing file/client/entry or any inconsistent ED25519 entry stops the script. Do not add trust automatically.

2. The required independent console confirmation and local-key permission have now been supplied. Execute the first connection locally without asking the owner to authorize it again:

   ```powershell
   .\scripts\test-vds\Connect-Qualification.ps1 -Connect `
     -ConsoleVerifiedFingerprint 'SHA256:ahdszJScAbC+8UxZ859mdDXnT+0MWmFov8moUKRsC+0'
   ```

   The parameter records the already supplied independent confirmation; it remains mandatory on each explicit connection. It is not an automated proof of the confirmation's source. The script uses the existing key solely through OpenSSH, ignores SSH config, permits the existing Windows-local agent only for the selected key under IdentitiesOnly, disables all agent/port forwarding and password prompts, and requires `StrictHostKeyChecking=yes`, `BatchMode=yes`, `IdentitiesOnly=yes` and ED25519 host verification. It never uses `accept-new` or disables host checking.

3. The sole remote command is exactly `whoami; hostname`. Proceed only when both the SSH exit status and exact identity match and `TARGET=CONFIRMED` is emitted. A timeout, sandbox denial, authentication error, host-key change, extra/unexpected output or different hostname means **BLOCKED**. Use Codex's normal permission mechanism for a genuinely denied local operation; do not bypass it, transfer the key or create an SSH tunnel for Cloud.

4. After the positive identity check, the local coordinator may run only the separately reviewed read-only inventory prepared by S2/root, using the same fixed target and strict host-verification options. Root prepared `scripts/test-vds/read-only-inventory.sh`; review its exact committed revision and safe invocation before running it. This handoff has not executed that inventory. Confirm actual project ownership/path and database boundaries before changes. `/root/apps/FLOW-BRIDGE-GEN` and Compose project `flowbridge-vds-test` remain owner-reported values to verify, not observed facts.

The script deliberately has no arbitrary remote-command argument, key-copy operation, tunnel, deployment step or credential-sharing facility. Rerunning preflight is safe; a successful first connection is not proof of deployment, DNS/TLS, database ownership or native Telegram functionality.


## Task to the Windows-local Codex coordinator

Copy this task into the Codex session attached to the owner's Windows-local terminal; no credential transfer or new permission request is needed:

> Continue R1-IMPLEMENTATION-01-VDS-QUALIFICATION for FLOW-BRIDGE-GEN only. The owner has independently confirmed the expected ED25519 hosting-console fingerprint and authorized use of the existing local SSH key. First verify your executor is the Windows-local terminal, not Linux Cloud, and open the already authorized local checkout. Do not read or print private-key contents; do not copy the key anywhere or create a new one. Review `scripts/test-vds/Connect-Qualification.ps1`, run its offline preflight once, then run it once with `-Connect -ConsoleVerifiedFingerprint 'SHA256:ahdszJScAbC+8UxZ859mdDXnT+0MWmFov8moUKRsC+0'`. It targets only `root@103.65.231.24:22` and executes only `whoami; hostname`. Continue only after `TARGET=CONFIRMED` for exactly `root` / `vps45293`. Then review root's exact-revision `scripts/test-vds/read-only-inventory.sh` and execute only that read-only inventory over the same verified connection/options, as serialized by the coordinator. Do not deploy, migrate, restore or change configuration as part of this initial handoff. Return sanitized identity/inventory results, UTC time, revision and blocker category to root; no private keys, credentials, environment dumps or Telegram proofs. A missing key/client/known_hosts entry, fingerprint mismatch, permission/network failure or wrong target is a blocker, not permission to bypass guards. Native experiment, real payments, paid generation, broadcasts and merge remain unauthorized.

Cloud's queued terminal-opening request and absent terminal-session response are recorded only as handoff state. They are not evidence that the task, preflight, connection or inventory ran. The Windows-local coordinator supplies those observations after actual execution.

For continuation beyond the initial identity/inventory gate, use the complete [LOCAL_COORDINATOR_TASK](LOCAL_COORDINATOR_TASK.md). The initial SSH check is a safety stage, not a request to stop the authorized qualification after that check.

## Evidence and limits

Return only the safe preflight/identity result, UTC time, coordinator, trust-confirmation reference and applicable failure category. Never include private keys, raw Telegram proofs, bearer tokens, environment dumps, production credentials or private rosters. Mark actual local preflight and actual VDS results separately; do not relabel source review as `VDS_RUNTIME`.

PowerShell/OpenSSH behavior has not been executed in this Linux Cloud environment: no Windows terminal or private key is available. Script execution and SSH remain **NOT_RUN** until the local coordinator performs the sequence. Independent console confirmation is complete; attachment of a Windows-local coordinator/terminal and its actual execution are the remaining blockers. Native launch still requires its separate exact scope; no native experiment is authorized here.
