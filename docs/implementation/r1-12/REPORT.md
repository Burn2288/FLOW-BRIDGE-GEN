# R1-12 — FUNCTIONAL_TEST

[Owner order and separate authorization](OWNER_ORDER.md); permanent [behavior contract](../../engineering/FUNCTIONAL_LEVEL_BEHAVIOR_CONTRACT.md); [bounded contract/API/data/UX delta](CONTRACT_DELTA.md).

**IN_PROGRESS — PostgreSQL/HTTP/CI qualification and test-VDS cutover pending.** No achieved level, independent audit or merge claimed. Final exact HEAD/TREE/CI will be recorded in the PR119 delivery receipt without a self-referential commit hash.

BASE_HEAD `be9af231c8242388bd13dab569595e3acd59e2e6`; BASE_TREE `5919e156ecc0b968e6742819abd80a441e4d8840`. PR119 open/Draft/unmerged at baseline. R111 first auditor PASS_FOR_R1_11_IMPLEMENTED_SCOPE from owner order, preserved separately from audit2/merge. Baseline runtime `b7059023113c2c43a77b571d7a227059ab308d43` / `fd1ab6bfc25da20b38c829be1c5d99c21f3a8eda` remains active until guarded successful cutover.

| Criterion | Weight | Implementation / qualification |
| --- | --- | --- |
| R1-12.01 |20%| Three finite schemas and request mappings, sync/async/multipart, code rejected; local focused PASS. |
| R1-12.02 |20%| Server references and common HTTPS/DNS/pinned-IP/TLS/peer/redirect/time/size guard; local focused PASS, synthetic only. |
| R1-12.03 |20%| PG draft/preview/exact-version offline fixture and ADMIN editor implemented; PG/HTTP CI pending. |
| R1-12.04 |20%| Existing registry durable lifecycle with CAS/audit/idempotency/publish/disable/enable/rollback implemented; PG CI pending. |
| R1-12.05 |20%| Bounded catalogue/balance/result helpers, unknown data=null, UI implemented; integrated CI/deployment pending. |

Local qualification:54 tests PASS, one prior aiohttp NotAppKey warning (OpenAPI, egress, old provider manifest/lifecycle); synthetic provider UI PASS for three types, explicit confirm, history, disable/enable, unavailable balance,320/390/1280 and denial cleanup. Existing inline-launch UX271 assertions PASS. Screenshot390 inspected. No native/provider calls, no real keys, paid jobs or financial operations. One initial compressed-response fixture failed before a request; fixed the synthetic gzip body, no guard relaxed. Focused counts overlap and are not summed.

S3/S5 first shell attempts returned unavailable Cloud environment; no changes/commits/tests from them and no provisioning waits/retries/new chats. Chief implemented locally. S1/S2/S4 remained IDLE, S3/S5 returned IDLE. Active0/5, subagents0, DeepSeek IDLE; old1 read-only untouched.

Disk: before cleanup3684581376 bytes, image56562263a2ab had zero containers. Owner separately authorized only this image; exact ID verified and removed without force/prune. Actual free after4336361472 bytes. Currentb705902/previous2eb8a61/basebaaad8a/DB/volumes/backups preserved. Guard4GiB plus backup/build budget remains mandatory and must be rechecked before build; no other cleanup authorized.

Frozen R1-01.05/R1-03.05 and original LX07/applicable EC03/EC06/independent ordinary-user-pair limitations preserved; excluded custom enrollment remains superseded. No additional accounts/devices/private proof requested. Main/frozen118/merge/R1-13/STANDARD/HIGH_PRODUCTION forbidden. Stop after final delivery awaiting auditor.
