# R1-12 — FUNCTIONAL_TEST

[Owner order and separate authorization](OWNER_ORDER.md); permanent [behavior contract](../../engineering/FUNCTIONAL_LEVEL_BEHAVIOR_CONTRACT.md); [implemented BC05/API/data/UX delta](CONTRACT_DELTA.md).

**READY_FOR_R1_12_FUNCTIONAL_TEST_AUDIT**, effective only after final exact-head CI SUCCESS in the [PR119 delivery receipt](https://github.com/Burn2288/FLOW-BRIDGE-GEN/pull/119). Engineering5/5,100%; PRODUCT_STATUS=PARTIAL_WITH_EXPLICIT_FUNCTIONAL_BLOCKERS, achieved_level=null. Independent audit1/audit2 and authorized merge remain separate. Final RESULT_HEAD/TREE and final CI authority are in that receipt, avoiding a self-referential commit hash. No live-provider or native qualification claimed.

## Five criteria

| Criterion | Weight | Implemented and functionally qualified |
| --- | --- | --- |
| R1-12.01 |20%| Sync JSON, async create/poll and multipart templates; finite typed request/response mappings; actual three HTTP wire shapes through injected isolated transport. Unknown keys/code/expressions rejected. |
| R1-12.02 |20%| Existing server secret references bound to original provider origins; no values in UI/previews/receipts/logs, reflected values denied. Common HTTPS/public DNS/pinned-IP/TLS/actual peer/redirect/time/size policy for probes/results; internal/link-local/metadata/rebinding denied. |
| R1-12.03 |20%| Persistent create/save/reopen/edit immutable draft; schema errors, safe request preview, synthetic fixture bound to exact version/hash, explicit publication confirmation. No provider generation/network in fixture, no paid job. |
| R1-12.04 |20%| Existing ProviderRegistry resolves canonical provider_lifecycle PG binding; CAS/idempotency/current ADMIN/audit, publish/disable/enable/archive/history/rollback. Rollback copies verified content into a new version; old versions stay immutable. No new paid launcher or second catalogue/registry. |
| R1-12.05 |20%| Bounded catalogue/balance observations and guarded result bytes; zero distinct from missing/unsupported/unavailable, timestamps/version recorded. ADMIN → Настройки ИИ и API → API-агрегаторы works at320/390/1280, published connection/list/history and disable/enable verified against actual HTTP/PG. |

## Evidence and limits

- Local54 tests PASS/one prior aiohttp warning: OpenAPI, new network/template tests and old provider manifest/lifecycle. Session/security selection28 tests PASS/two prior warnings; overlaps are not summed. Synthetic R112 UI PASS, old R111 UI PASS, inline-launch UX271 assertions PASS. Screenshot390 visually inspected. No raw real secret/provider call or native evidence.
- Initialbc2425f R1 bundle:472 tests+51 subtests PASS, then real HTTP/PG browser failed on an ambiguous new text selector across hidden sections. Scoped waits and pending mutation feedback fixed it. Initial HTTPS journey expected the old disabled API card; updated to assert enabled because R112 implements that card. No test/check removed, and no access/financial/secret/network guard relaxed.
- Deployed code0fb5934:102/102 checks,90/90 workflow runs SUCCESS. Both R1 bundles472 passed+51 subtests each, both browser runs71 actual loopback HTTP/disposable-PG assertions PASS, both HTTPS preflights PASS. Both full regressions1117 passed+57 subtests each, plus each existing18-test recovery subset PASS. Warnings are prior aiohttp NotAppKey warnings. Source CI one workflow47448521936 had attempt2: first Docker startup could not bind port55432, before any test; only that job retried. Failed/cancelled superseded-head evidence remains historical, not counted as current SUCCESS.142 cancellation requests applied only to unfinished superseded4888902/16c5a66 runs to free the queue; current-head checks untouched.
- Final exact-head CI is the receipt authority, separate from deployed-code CI. Finalization changes documentation/register only; production source equals deployed source. Synthetic/SDK/HTTP/PG are not native tests. Fixture data was confined to disposable schemas/roles/DB services; no synthetic provider config/observation was imported to VDS.

This is a bounded constructor, not compatibility with every API. Three fixed server env references only; no secret upload/rotation/master-key migration. Finite mappings use configured key/index paths; conflicting synthetic paths fail closed. Real read-only refresh is limited to installed discovery /v1/models routes; no real balance endpoint is established, so unapproved paths display unavailable/н/д without a request. The balance adapter is tested with synthetic zero/missing cases, not a fabricated live financial balance. Catalogue is one bounded page≤100 items, explicitly incomplete; it does not approve models/prices. Result download uses the same guard and configured bound≤2MiB; other hosts, signed-query URLs or special auth need a reviewed adapter/policy. No live test switch, paid generation, top-up, real delivery or automatic routing change.

## Checkpoint and runtime

BASE_HEAD `be9af231c8242388bd13dab569595e3acd59e2e6`; BASE_TREE `5919e156ecc0b968e6742819abd80a441e4d8840`. Base102/102 checks and90/90 workflow SUCCESS preserved from R111 delivery; R111 first-auditor PASS_FOR_R1_11_IMPLEMENTED_SCOPE recorded from the new owner order, audit2/merge separate. Main remote `2f57ef221f765a61ee13f725582d05451b282b1a`, local main `a889d8306c743c0046b710b950608052eabfdc78`, frozen118 `71098478c252841f37e304ebec866be21c4eb4df` unchanged.

Cutover2026-12-05T00:01:05Z: RUNTIME_HEAD `0fb59346cb2e997fdcd3f9bc25faac5995f3d3be`, RUNTIME_TREE `32869f84f481a8cb1590b83bc896b3d2d0f6ca67`, IMAGE `sha256:e47f63a30c3f6b918b2d533bafb265ec9c64a85a514570cb7b641433b886ed19`, archive SHA256 `99eb6238ee5b9c020126de56f9a8e4d482c9c0f241b07dd0f864724de169ac38`. Private pg_dump;123 prior table/column sets and122 non-manifest rowsets exactly preserved, old migration receipts retained, only076 added,6 new empty tables:129 total. Environment bytes preserved; no Global_admin bootstrap or research expiry renewal. Three services source-attested/Running/restarts0, no source mounts; previousb705902 retained for rollback, older2eb8a61/basebaaad8a/DB/volumes/backups preserved.

Postcheck2026-12-05T00:01:32Z: runtime SELECT/INSERT and narrow head UPDATE allowed, immutable DELETE/audit UPDATE/head-owner UPDATE denied. Both public HTTPS health200, unauthenticated providers/status401, admin asset200, original13KB session413. Published legal hashes preserved, legacy consent evidence3/new consents0/events0. All6 provider tables0. Generation/payments disabled. No real key or authenticated provider call was needed.

Disk: owner separately authorized only unused historical56562263a2ab, ID/no containers rechecked, removed without force/prune. Free before3684581376, after4336361472 bytes. Mandatory guard after source transfers4318654464≥4294967296 passed before build; after deployment3642937344. Future4GiB+backup/build guard stays enforced and would currently block another build; no other image cleanup authorized or performed. Current and necessary rollback images/data/backups retained.

## Disposition

Frozen R1-01.05/R1-03.05 formal dependencies remain separate; no automatic global acceptance. Existing LX07/applicable EC03/EC06/independent ordinary-user-pair blockers and superseded custom enrollment dispositions preserved. No new accounts/devices/private proofs requested.

S3/S5 first shell attempts returned unavailable Cloud environment, no changes/commits/tests from either; no provisioning waits/retries/new chats. Chief completed locally. Fresh five-chat snapshots confirm S1–S5 IDLE, active0/5, subagents0, DeepSeek IDLE; old1 read-only untouched. Historical functional checkpoint runtime retained separately when current runtime metadata was refreshed. PR119 Draft/unmerged; no main/frozen118/merge/R1-13/STANDARD/HIGH_PRODUCTION work. Stop after final receipt awaiting auditor.
