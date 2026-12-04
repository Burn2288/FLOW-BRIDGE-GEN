# R1-11 — FUNCTIONAL_TEST

Owner order and separate permission: [OWNER_ORDER](OWNER_ORDER.md). Permanent [behavior contract](../../engineering/FUNCTIONAL_LEVEL_BEHAVIOR_CONTRACT.md).

IMPLEMENTED_PENDING_FINAL_CI_AND_RUNTIME. BASE_HEAD `5af49ec014833990b5614fe8ececd28013cc8ebf`, BASE_TREE `46de739ae063f430cb7d9112a36e5ea08ef49c0e`; baseline102/102 checks and90/90 workflow runs verified SUCCESS. R1-10 first-auditor PASS_FOR_R1_10_IMPLEMENTED_SCOPE recorded, achieved_level remains null.

| Criterion | Weight | Current work |
| --- | --- | --- |
| R1-11.01 | 20% | Versioned editor: text/entities, owned library photo/video/album, stable inline buttons. |
| R1-11.02 | 20% | Exact safe preview, saved R109 snapshot/audience revision, explicit isolated confirmation. |
| R1-11.03 | 20% | Same queue/fence; stage ledger album/companion, accepted stage never replayed. |
| R1-11.04 | 20% | Opaque saved destinations, verified attributed clicks distinct from unverified visits, total/unique/CTR. |
| R1-11.05 | 20% | ADMIN history/results/stage failures/stop/retry; focused tests and integration pending. |

New synthetic UI passed message/entities, owned album, buttons, draft versions, explicit confirmation, history/CTR, responsive layout and denial cleanup. These are synthetic browser results, not native evidence. PostgreSQL/real HTTP integration and final CI/runtime remain pending. Current [official sendMediaGroup](https://core.telegram.org/bots/api#sendmediagroup) checked:2–10 items, no inline-keyboard parameter; companion must be separate. [MessageEntity](https://core.telegram.org/bots/api#messageentity) offsets/length use UTF16 code units. No unsafe HTML/arbitrary URL fetching or open redirect.

Runtime still HEAD `2eb8a616579993104570b62c3a2e31b4f2b894d8`, TREE `e9334cac4a4fbdfd44dc52880ca171bde61039bd`; three services use the same pinned image. Initial read-only disk4377587712 bytes, above4GiB; guard will be rerun before build. No image cleanup authorized or executed in R111, no historical deletion permission reused. Data/volumes/backups/current/needed rollback preserved.

S3 alone implements core/schema/staged transport and tests; S1/S2/S4/S5 IDLE. No subagents/new AI/DeepSeek. Main/frozen118/merge/R1-12/STD/HIGH/real messages/money/paid generation forbidden. R1-07.05/R1-09.05 and existing functional blocker registry remain, no automatic dependency closure. Stop after final PR119 delivery for auditor disposition.

## Integrated candidate

S3 core commit3cd9d169e875989f549666a034624cbbb5a31a58:12 passed/14.23s, PostgreSQL16.15, no warnings/skips; schema/roles/container cleaned. Chief integrated campaign kind routing, SDK-typed message/photo/video/album payloads, existing worker hook and queue continuation, stage history/stop, generated runtime ACL and opaque click landing. Actual SDK request models validate payloads in the isolated factory; no Bot or network client is created.

Click landing uses only an already existing USER session for attributed capture; no bootstrap or ADMIN session sharing. Without verified proof, redirect is an unverified visit and excluded from total/unique human clicks and CTR. Target is saved server-side and restricted to canonical HTTPS app hosts; no caller URL/redirect parameter. Known isolated delivery and verified attributed counters are named explicitly; read/block statistics remain unavailable.

Local new editor and landing browser fixtures passed. Existing R110 UI and inline-launch UX251 assertions passed. The landing fixture initially attempted sessionStorage on about:blank; fixture origin guard corrected, product flow unchanged. Existing OpenAPI route parity passed after adding typed broadcast operations. Only campaign draft POST/PUT has bounded128KiB JSON envelope; session and other existing12KiB budgets are preserved. Integrated HTTP/PG and minimal regression completed as recorded below; runtime/CI and final receipt pending.

Integration qualification on66c68251312a4a1077c2bcab469f7b072e89b3ac/TREE714ac832598a4d9cf51378a48efd61890936ea54:67 passed/1 failed/62.09s. GET redirect lost Location through the existing exception envelope; new handler now returns a redirect response. Fixture filename changed to existing allowed test.png; no file/URL policy relaxed. Minimal fixb555dd2b5ba58836276e998f759874755f292e72:3 R111 integration tests passed/7.00s; final real HTTP/PG browser54 assertions PASS. Two prior aiohttp warnings/no skips. Overlapping focused counts are not added into a fictitious68-pass run. Disposable schemas/roles/DB/container cleaned and fixture stopped.

The runtime isolated factory discards in-memory raw transport call payload history (unit fixtures may retain it), preventing one batch from retaining repeated media bytes. Preview blob URLs are revoked on completion/error/logout. No additional persistence/queue/cache framework introduced.
