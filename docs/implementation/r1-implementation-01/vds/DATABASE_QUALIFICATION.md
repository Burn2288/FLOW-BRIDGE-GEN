> Актуализация Windows Local, 2026-12-02: SSH/infra/upgrade/ACL/owner-only bootstrap и запуск bot/worker/backend реально выполнены; d392 CI45/45 push runs и102/102 checks PASS. Ниже сохранён подготовительный runbook/исторический срез8c677; его NOT_RUN относится к моменту подготовки. Текущие факты — в [едином отчёте](VDS_QUALIFICATION_REPORT.md). Native LX01–LX12 и multi-user acceptance остаются NOT_RUN/BLOCKED.

# S2 — sandbox PostgreSQL qualification

[Burn2288 #8 | MASTER #25 | AD-02] — R1 VDS database qualification — FUNCTIONAL_TEST.

This is an operator procedure, **not a record of execution**. The accepted candidate is HEAD `c04968956aa3e42665e9ed957be6b53bc53b91ba`, TREE `71fefacd9bd0f4c47ef1194c0465c69239ee868a`. Accepted isolated criteria remain **10/25**, code criteria **22/25**. No migration, SSH connection, backup, restore or VDS database observation was performed while preparing this file.

| Observation | Evidence status | Current result |
| --- | --- | --- |
| Independently confirmed SSH host key and local coordinator access | BLOCKED | Owner independently confirmed the hosting-console fingerprint match. Local Windows execution is still unavailable to this cloud agent. |
| Sandbox-only DB/volume/project binding | BLOCKED | Reported host/project names do not establish database ownership. |
| Actual migration manifest / runtime principal / privileges | NOT_RUN | Commands below are prepared from source. |
| Backup, isolated restore, before/after preservation | BLOCKED | Requires verified sandbox access and sufficient disk/RAM. |
| Approved Global_admin / migration roster / verified identity | BLOCKED | No actual assignments were supplied to this agent. |
| Pending revoke, original receipts, immediate revoke on VDS | NOT_RUN | Accepted isolated evidence does not establish VDS_RUNTIME results. |

## 1. Gate before connecting to a database

The owner has independently verified the server ED25519 fingerprint through the trusted hosting console. The local coordinator must compare that confirmed value with existing known_hosts on connection. Keep strict SSH host-key checking; do not copy the Windows private key to this cloud workspace or to the VDS. All VDS operations are serialized by that coordinator.

After verified SSH inventory, privately establish that the exact PostgreSQL database, storage volumes, backup destination and application services belong **only** to this temporary FLOW-BRIDGE test sandbox. Match Compose labels, database configuration, volume mounts, actual application connections and exact deployed source identity. Stop if another project, production credentials, an ambiguous DB binding, an unexpected database name/endpoint, or an unknown migration history is present. A database name containing “test” and a local connection alone are insufficient proof. Do not print `docker compose config`, raw `docker inspect` environment data, `.env` contents or connection URLs into evidence.

Record only redacted metadata: server version, storage capacity, migration counts/checksum comparison, runtime privilege booleans and backup outcome. Actual database/principal names can stay in the coordinator's private inventory; no names or identifiers are needed in the public aggregate evidence.

The following shell variables are **operator-filled paths**, not discovered values or verified VDS observations:

```sh
QUAL_PROJECT='<inventory-confirmed candidate checkout>'
QUAL_PY='<verified candidate Python executable>'
QUAL_MIGRATION_ENV='<private migration/backup-principal env file>'
QUAL_RUNTIME_ENV='<private runtime env file>'
QUAL_BACKUP_ENV='<private explicit backup env file>'
QUAL_BACKUP='<new private backup directory>'
QUAL_PRIVATE='<new private qualification evidence directory>'
QUAL_SCHEMA='<inventory-confirmed application schema>'
cd "$QUAL_PROJECT"
git rev-parse HEAD HEAD^{tree}
umask 077
install -d -m 700 "$QUAL_PRIVATE"
```

Verify the exact candidate, or an explicitly reviewed replacement HEAD/TREE, before using its code. Resolve all placeholders locally. The migration and runtime configuration must be checked privately against the verified target; exported environment values must not silently select a different database. Avoid shell `source`/`eval` on configuration files. For container PostgreSQL, establish a local, private database execution context first. Do not expose PostgreSQL or a backend port publicly.

## 2. Quiesce every writer, then preserve the current sandbox

Before backup and throughout migration/ACL/bootstrap validation, stop **all** project writers: Telegram gateway/poller, worker, HTTP backend and webhook/reconciliation processes, scheduled jobs, developer shells and old containers. Use the exact service identities from inventory. Verify that no old process can restart automatically or continue writing through a published endpoint. Stopping only a worker or changing `settings.halted` is insufficient; the isolated music pilot has a deliberate legacy halt exception.

Do not blindly run the historical [Ubuntu backup wrapper](../../../../deploy/ubuntu/backup.sh): it addresses specific systemd services and passes `runtime.env`, whereas the actual sandbox may be Compose based and runtime cannot read private receipt tables. Preserve its useful stop/backup sequencing, but use the verified service manager and explicit backup principal below.

Create a private backup configuration whose `DATABASE_URL` belongs to the **verified migration/backup principal**, with the correct `AUDIO_STORAGE_DIR` and optional `CATALOGUE_PATH`. Use absolute media paths, or account for resolution relative to this configuration file. Do not infer adjacent credential files. Runtime-only full backup is expected to fail closed after receipt ACL restrictions; do not grant runtime access to private receipts just to make `pg_dump` pass.

```sh
"$QUAL_PY" -m elevenbot.snapshot backup --config "$QUAL_BACKUP_ENV" --output "$QUAL_BACKUP"
```

The existing [snapshot implementation](../../../../src/elevenbot/snapshot.py) uses native `pg_dump`, verifies referenced live MP3 hashes, copies external MP3/catalogue files and writes an integrity manifest. It accepts only loopback PostgreSQL URLs for dump/restore tooling. If actual inventory uses a Compose service hostname, this is an execution-context prerequisite: arrange an explicitly verified local-only connection or execute beside the DB, **not** an Internet binding or an undocumented credential/target substitution. Ensure matching PostgreSQL 16 client tools exist in that context.

Snapshot does **not** include runtime configuration, database credentials or arbitrary deployment files. Separately copy only the verified project's required runtime/migration/backup configuration, private roster/approval inputs and deployment configuration into a private directory (directory mode 0700, secret files 0600). Never include the Windows SSH private key. Keep config copies and database/media archives off Git and CI artifacts. Preserve before/after aggregate reports there too; publish only the redacted summary.

Check free disk before retaining the source DB, backup and temporary restored copy. With approximately 1 GB RAM, do not combine this work with browser suites, builds or a second application stack. A failed/partial dump is not a backup; retain it privately for diagnosis and do not migrate until a usable backup exists.

## 3. Verify restoration without touching the source database

Use the supported isolated drill:

```sh
"$QUAL_PY" -m elevenbot.snapshot restore-drill \
  --backup "$QUAL_BACKUP" --migration-config "$QUAL_MIGRATION_ENV" --user '<verified local DB administrator>'
```

The administrator password is entered through the existing hidden prompt, never through argv, Git or evidence. The helper requires the existing local provisioning naming convention (`darkflow_…` owner/database identifiers), local PostgreSQL and create/drop-database authority. If the observed deployment differs, mark this drill **BLOCKED** until a coordinator-reviewed isolated restore command is prepared; do not rename/rebuild the live database to satisfy the helper.

The source database is never selected as the restore destination. The helper creates a unique `darkflow_restore_…` database, restores there as the migration owner, runs the candidate migrator, checks ledger reconciliation/media hashes and removes that scratch database. It deliberately halts the restored copy, changes queued/dispatching jobs to review states and marks pending payments/deliveries for review. Therefore a full job/status digest after those safety transitions is **not** expected to equal the source. Ledger/wallet/media preservation and the manifest hash checks remain required. The helper does not activate a restored bot, worker, payment transport or generation provider.

A fresh empty sandbox is a separate clean-install test; it does not demonstrate populated upgrade preservation. Rebuilding the source sandbox cannot replace this upgrade/restore evidence.

## 4. Read-only baseline and manifest verification

After writers stop, run [read-only-db-summary.sql](../../../../scripts/test-vds/read-only-db-summary.sql) through a private, already verified PostgreSQL service configuration as the migration/backup principal. `PGSERVICE` below is a local service alias whose credentials remain in private libpq configuration; it is not a connection URL:

```sh
PGSERVICE='<verified sandbox backup service alias>' \
  psql -X -v ON_ERROR_STOP=1 -f scripts/test-vds/read-only-db-summary.sql \
  > "$QUAL_PRIVATE/before-migration.txt" 2>&1
```

Its connection must select the verified application schema (`search_path` configured privately). The script performs only read-only statements, returns counts/presence/aggregate rowset fingerprints, and does not return personal IDs, raw receipts, financial rows, media content or credential values. Missing relations are explicit; a timeout/error or partial report is **INCOMPLETE**, not PASS. The rowset MD5 is a deterministic equality diagnostic, not a cryptographic authentication mechanism; native backup files have SHA-256 integrity checks.

Before invoking migration, compare all already-applied `schema_migrations` names/checksums with the candidate's SQL files privately. Reject changed checksums and unexpected/future versions. The normal migrator validates existing checksums, but does not independently reject database versions absent from the checkout. Record aggregate matched/applied/extra counts, not a claim based only on the largest numeric prefix (historical filenames include shared numeric prefixes).

Expected additive files are `065_r1_admin_authority.sql`, `066_r1_pilot_admission.sql`, `067_r1_authority_member_receipts.sql`; historical migrations/checksums stay intact. Inventory their actual applied state rather than assuming an empty or current schema.

## 5. Apply candidate migrations and actual runtime ACL, with writers stopped

Use the candidate domain migrator and ACL helper under the migration owner. This explicit snippet reads only the operator-selected private files; it does not rely on exported `DATABASE_URL` or print credentials. Run it in the verified database network context. The supplied schema must be the actual application schema, never an attacker-writable schema.

```sh
"$QUAL_PY" - "$QUAL_MIGRATION_ENV" "$QUAL_RUNTIME_ENV" "$QUAL_SCHEMA" <<'PY'
import asyncio, hashlib, sys
from pathlib import Path
from urllib.parse import unquote, urlsplit
import asyncpg
from elevenbot import db
from elevenbot.runtime_config import parse_env_file
from elevenbot.r1_runtime_acl import apply_runtime_acl

async def main():
    owner_values=parse_env_file(sys.argv[1]); runtime_values=parse_env_file(sys.argv[2])
    runtime=unquote(urlsplit(runtime_values['DATABASE_URL']).username or '')
    if not runtime:
        raise ValueError('Verified runtime principal required')
    files=sorted((Path(db.__file__).resolve().parents[2]/'migrations').glob('*.sql'))
    expected={p.name:hashlib.sha256(p.read_text(encoding='utf-8').encode()).hexdigest() for p in files}
    pool=await asyncpg.create_pool(owner_values['DATABASE_URL'],min_size=1,max_size=2,
        server_settings={'search_path':sys.argv[3]})
    try:
        async with pool.acquire() as conn:
            applied={} if not await conn.fetchval("SELECT to_regclass('schema_migrations')") else {
                r['version']:r['sha256'] for r in await conn.fetch('SELECT version,sha256 FROM schema_migrations')}
            if set(applied)-set(expected) or any(expected[k]!=v for k,v in applied.items()):
                raise ValueError('MANIFEST_DIVERGENCE; no migration attempted')
        await db.migrate(pool)
        async with pool.acquire() as conn:
            await apply_runtime_acl(conn,runtime)
        print('candidate manifest applied; actual runtime ACL applied; writers remain stopped')
    finally:
        await pool.close()
asyncio.run(main())
PY
```

[db.migrate](../../../../src/elevenbot/db.py) applies/checks the ordered manifest transactionally. The plain `migrate` CLI does **not** call [apply_runtime_acl](../../../../src/elevenbot/r1_runtime_acl.py) for an existing deployment; fresh [database_setup.provision](../../../../src/elevenbot/database_setup.py) does. The explicit ACL step is consequently required for the actual principal from inventory. Do not replace it with a cross-database role membership or blanket grants.

Privately inspect effective privileges as the actual runtime connection: current helpers execute; direct writes to ADMIN history, authority/admission state, private mutation/Member/Membership receipts and audit truncation fail; old `r1_mutate_authority`/`r1_mutate_pilot` EXECUTE is denied. Runtime must not own the application schema/tables or inherit migration-owner/superuser powers. Effective permissions, including inherited roles, matter more than one ACL listing. Run mutation-negative probes inside a rolled-back transaction in a separate isolated restored database; do not write arbitrary probe rows into the source sandbox's audit history. Record only booleans and outcome counts.

## 6. Bootstrap/import only approved real sandbox assignments

The exact case-sensitive configuration key is `Global_admin`. No startup/env synchronization restores ADMIN or pilot membership. A legacy `OWNER_ADMIN` label is not approval. Do not use synthetic fixture IDs on the public VDS.

The coordinator needs one private owner input: the exact A Global_admin Telegram ID, an explicit approved ordinary-ADMIN migration roster (B and any other approved entries), pilot roster C/D, and an approval reference. E remains unadmitted. Use the canonical actor labels, not inferred UUIDs or guessed IDs. Keep the roster out of Git/evidence.

[bootstrap_authority](../../../../src/elevenbot/admin_authority.py) requires an existing, unblocked, verified Telegram identity for every bootstrap-roster entry. If those identities are absent, **BLOCKED**: do not insert phantom users/identities/wallets or manufacture a launch proof. Obtain the legitimate verified-identity prerequisite through the separately agreed Telegram/native scope. Approved numeric pending assignments after bootstrap are a different supported operation; they do not solve the initial owner-identity prerequisite.

Do not run [bootstrap_http_admin.py](../../../../scripts/bootstrap_http_admin.py) on the VDS: it is deliberately guarded for exact disposable test endpoints. Do not spoof its disposable profile to make it accept a VDS connection.

After private approval and verified existing identities, an owner-only local invocation may call the existing domain functions directly:

```sh
"$QUAL_PY" - "$QUAL_MIGRATION_ENV" "$QUAL_RUNTIME_ENV" '<private approved-roster.json>' "$QUAL_SCHEMA" <<'PY'
import asyncio, json, sys
from pathlib import Path
import asyncpg
from elevenbot.runtime_config import parse_env_file
from elevenbot.admin_authority import bootstrap_authority
from elevenbot.admission_store import import_pilots

async def main():
    owner=parse_env_file(sys.argv[1]); config=parse_env_file(sys.argv[2])
    roster=json.loads(Path(sys.argv[3]).read_text(encoding='utf-8'))
    global_admin=int(config['Global_admin'])
    conn=await asyncpg.connect(owner['DATABASE_URL'],server_settings={'search_path':sys.argv[4]})
    try:
        async with conn.transaction():
            await bootstrap_authority(conn,global_admin,roster['admins'],roster['approval'])
            actor=await conn.fetchval("SELECT user_id FROM identities WHERE platform='telegram' AND external_id=$1",global_admin)
            await import_pilots(conn,actor=actor,telegram_ids=roster['pilots'],
                approval=roster['approval'],mode='private')
        print('approved bootstrap/import validated; no identities printed')
    finally:
        await conn.close()
asyncio.run(main())
PY
```

The private JSON contains only approved `admins`/`pilots` numeric-ID arrays and an `approval` string. There are deliberately no example Telegram IDs. Repeat invocation must use the same approved bootstrap/import rosters; it validates provenance without resurrecting subsequently revoked members or resetting policy. Do not “repair” a changed-roster conflict by deleting state/history.

## 7. Preservation, pre-067 receipts and release gates

Run the same aggregate script after migration/ACL and **before** permitted application writes. Existing identities, wallets, ledger, jobs, quotes, payment rows and media fingerprints must match the quiesced baseline exactly. Newly added schema/migration records are expected; bootstrap adds approved role history/state, not user accounts or wallets. Keep a separate checkpoint for later authorized first logins, which legitimately create an account and its wallets. Compare immutable pre-existing history/receipt prefixes rather than declaring an authorized append a loss.

For each old `r1_mutation_receipts` authority/pilot operation lacking its corresponding new snapshot receipt, preserve the row unchanged. The summary reports only the missing-snapshot count. Do not delete it or invent a Member/Membership from today's roster. If any exist, use their privately retained operation context only after the required real test-identity/session scope is available, or in a separately isolated harness. Expected replay is **503 AUTHORITY_UNAVAILABLE**, with no new audit/authority change, no fabricated backfill and a list/refetch reconciliation path. Do not automatically submit a fresh key to force an unknown-outcome operation. This behavior is documented in the accepted [API139 correction](../corrections/API139_V1.md); an aggregate count alone is not evidence that the HTTP reconciliation path ran.

Before resuming any writer, qualify the actual runtime ACL and verify protected A / equal A-B ADMIN capability sets, one-time import/no env resurrection, pending revoke before registration, API06/API139 compatibility, original snapshot replay, immediate revoke in both clients and retained wallet/job/media history. Real account actions require the approved private test actors; no unsigned-identity bypass or screenshot-only mock on the public VDS. Native launch remains separately gated. Payments and paid generation remain disabled; the isolated music-pilot halt exception is not permission to spend.

Rollback means a compatible application revision with these schema/authority fences and receipts retained. Do not run down migrations, restore over the source sandbox as an experiment, delete ledger/audit/receipt history, or restart a pre-cutover authority writer. A pre-067 application expects EXECUTE on fenced revision-only helpers and is not a compatible rollback. If compatible rollback cannot be demonstrated, keep writers stopped, preserve evidence/backups and escalate that specific blocker.

Public evidence may state VDS_RUNTIME/VDS_REAL_HTTP PASS only after actual observations, with deployed HEAD/TREE and redacted counts. Until then this document is preparation: **PARTIAL_WITH_EXPLICIT_BLOCKER**, with host verification/local SSH coordination, DB ownership, backups and real roster prerequisites still open.

Resource limit: the supplied summary refuses aggregate row hashing for relations larger than64MiB and reports NOT_RUN_RESOURCE_BUDGET. Resolve those preservation checks using an appropriately resourced private isolated restore/streaming verification; do not call them PASS from metadata alone.
