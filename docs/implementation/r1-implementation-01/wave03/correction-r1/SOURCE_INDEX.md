# Current and historical contract sources

## Current correction

The single active integration is [CORRECTED_CONTRACT](CORRECTED_CONTRACT.md),
status PARTIAL_EC03_EC06_PLATFORM_BLOCKED. Supporting correction sources are
[S1 comparison](S1_ONBOARDING_COMPARISON.md), [S3 lifecycle](S3_ACCESS_LIFECYCLE.md),
[S4 clients](S4_CLIENT_STORAGE_UX.md), [S5 closure](EC_CLOSURE_MATRIX.md) and the
[new S2 context inventory](S2_CONTEXT_CHECKPOINT.md). No S2 review result exists.

## Historical WAVE03 submission

Files in the parent wave03 directory describe the d4ed430 submission reviewed as
CONTRACT_REVIEW_CORRECTION_REQUIRED. In particular S1 manual-code UX, S2 signing/
recovery proposal, old scope-wide recovery and the previous READY_FOR_AUDIT label
are historical evidence, not competing current recommendations or permissions.
The old qualification-matrix.json and S1_REQUIREMENT_MAP.json remain exact baseline
snapshots; their statuses refer to their source submission. The correction's status
and refinements are in its separate JSON matrix. Historical abstract-model tests
remain historical, not verification of the corrected lifecycle.

Exact public baseline bytes are preserved in
[the pinned fixture](../../../../../verification/fixtures/wave03_d4_contract_sources.json)
for source-provenance checks when `.git` is deliberately absent. Their SHA256 values
must match the independently pinned source claims in the correction matrix. This
is document-integrity evidence only. Frozen product files and all25 task records
are not rewritten or accepted by this catalog.
