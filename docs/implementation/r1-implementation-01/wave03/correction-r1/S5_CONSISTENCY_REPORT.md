# S5 — EC07 consistency report — FUNCTIONAL_TEST

`[Burn2288 #8 | MASTER #25 | AD-02] — WAVE03 CONTRACT CORRECTION R1`.

## Source scope and delivered correction

BASE remote dev HEAD d4ed4302fe9f65b7670a94cac15c6461fe2d7a8e matched before work;
TREE bc2255afc41415c7eac0ba4668c5d16063d60e3d. Isolated branch
`work/burn2288/r1-wave03-ec-s5`, separate worktree; WAVE02/WAVE03 branches preserved.
AGENTS/CONTRIBUTING/ROADMAP, integrated WAVE03 contract/report, S1/S2 specifications,
S1 requirement map, original S5 addendum/matrix and relevant frozen/API139 boundaries
were inspected. No new interpretation of unavailable full auditor remarks is invented.
The EC01–07 summaries are supplied by the owner's correction order, not verbatim audit.

[EC_CLOSURE_MATRIX](EC_CLOSURE_MATRIX.md) and
[ec-closure-matrix.json](ec-closure-matrix.json) give seven exact source findings,
source clauses/hashes, dependency owners, recommended reconciliation, affected
contracts, future checks, actual evidence classification and remaining limits.
They preserve original25 task records/27 edges, LX12/EN16 and all NOT_RUN states.
Proposed scenario refinements are additional traceability, not replacement results.

Source handoff: **PENDING_INTEGRATION**. Chief will add canonical correction refs
and actual integration evidence for every EC before PROPOSED_FOR_REAUDIT and target
READY_FOR_ENROLLMENT_CONTRACT_REAUDIT. No S1/S2/S3/S4 correction output is claimed
integrated here. One minimally complex canonical proposal remains chief responsibility;
this matrix lists reconciliation requirements rather than five competing protocols.

## Substantive BASE consistency findings

| Finding | Exact BASE source | Reconciliation dependency |
|---|---|---|
| First onboarding is not one physical extra action: minimum7 plus prompts/legal; recovery minimum8. UX-SCOPE-01 remains explicitly open. | S1_TELEGRAM_UX_CONTRACT.md UX-04; S1_REQUIREMENT_MAP.json first/recovery action formulas; ENROLLMENT_CONTRACT.md §2 | EC01/S1 supplies one simplified journey and revised counted budget; no unchanged7/8-action budget presented as simplified. |
| BOT→APP is already discarded. Claiming it is a live alternative would be wrong; current selected direction is PANEL→PRIVATE BOT. | S1 UX-03 and S1_REQUIREMENT_MAP.json direction/discarded_non_normative_direction | EC01/EC07 ensure correction picks one direction and explicitly supersedes old normative formulas/maps only where changed. |
| Separate origins/keys/sessions are specified; unified understandable ADMIN journey still needs correction. | Integrated contract §2/UX-SCOPE-01 | EC02/S1+S2: one visible ADMIN journey without shared credentials or user→ADMIN upgrade. |
| Protocol already states social-engineering/first-relay limits; standard primitives do not equal an approved standard enrollment protocol. | Integrated §3/§5; S2 §7 | EC03/S2 must preserve explicit limits and specify trusted ingress sender versus untrusted payload/client fields. |
| CryptoKey/IndexedDB persistence is proposed, not measured on supported clients. A/Desktop research transitions prove neither enrollment storage nor Android/iOS support. | Integrated §8; S2 §3; actor/client plan | EC04/S1+S2+S4: concrete support gate with actual versions and NOT_RUN/BLOCKED variants; no invented measurements. |
| Ordinary BASE recovery revokes all actor/origin keys via epoch. EN11 still says semantics are to be chosen. This contradicts proposed selected-device replacement preserving other healthy devices. | Integrated §6; S2 §8; qualification-matrix.json EN11 | EC05/S2: selected-binding revision/lineage vs exceptional actor/scope reset; update receipts, model and UX together. |
| Old S5 addendum merges cancel/Back/close/timeout. S1 permits continuing same context after close; integrated rules require stopped/unknown reconciliation and separate explicit cancel. | S5 addendum lifecycle row; S1 UX-05; integrated §5 Cancellation and close | EC05/S1+S2+S4 choose one lifecycle; no guaranteed server cancel on close or silent finalization; active-before-cancel outcome explicit. |
| API03 cleanup exception is already explicit in BASE, including lost key/role/admission and repeat204. It is not a new defect fixed by S5. | Integrated §5 API03; S2 §6/API03 | EC06/S3+S2 preserve revocation-only behavior, fence legacy auth/data paths and keep API06/API139 semantics. |
| BASE NOT_REVIEWED/old READY is historical after correction order's CONTRACT_REVIEW_CORRECTION_REQUIRED. | WAVE03 REPORT.md §1; qualification-matrix.json authority | EC07/chief supersedes common status without product promotion and fills all7 canonical closure refs. |

## Scenario refinements and guarantees

EN03/05/06 use a currently eligible C/D user victim and currently eligible ADMIN B
victim, with E in separate attacker context. This requirement already exists in BASE;
retain it rather than replace it with trivial non-admin denial. EN07 explicitly
partitions reply label, named GEN/ADMIN, exact origin, actor, scope and key. Public
routing and SDK/web_app_data payload fields authenticate nobody by themselves.

EN08/11 require selected-device replacement to deny old selected credentials while
preserving a healthy same-origin second device and the opposite origin. An explicit
all-device/actor reset is separate. EN06 covers their races and correct revision
boundaries. EN10 distinguishes delivered cancel, close/crash, unknown commit and
status-only reconciliation. EN15 preserves API03 sole cleanup exception; EN16
preserves current-role/admission denial and no recovery resurrection. All remain
NOT_RUN; no auth, storage, lifecycle or bot implementation is added.

## Validation and evidence classifications

Run on Python3.12.14:

```sh
python -m unittest discover -s tests -p test_wave03_ec_contract.py -v
python .github/check_docs.py
git diff --cached --check
```

Targeted result: **8 tests PASS,0 skipped/errors/failures**. The tests validate
seven complete entries/source evidence hashes; accept a synthetic structurally complete
PROPOSED_FOR_REAUDIT document; reject missing canonical refs/evidence, bad hashes,
unknown/duplicate ECs, fake verbatim provenance, protocol approval and implementation
promotion. They compare qualification records exactly to BASE Git objects and check
scenario refinements, expiry and Markdown/JSON agreement. Real source evidence resolves
an exact Git commit/path and hash. A synthetic readiness fixture is explicitly only
SYNTHETIC_STRUCTURAL and does not attest a real historical source revision or protocol.

Current S5 classifications: SOURCE_INSPECTION and SYNTHETIC_STRUCTURAL only. No
SYNTHETIC_MODEL, REAL_ISOLATED_PG, FRESH_NATIVE, new EXACT_HEAD_CI or INDEPENDENT_AUDITOR
result is claimed. Historical WAVE03 model/real-PG/CI and WAVE02 A/Desktop observations
retain their own provenance; none validates this proposed changed recovery policy.
Source/structural completeness does not prove semantic agreement, crypto, platform,
actual concurrency or auditor acceptance. Chief's review must resolve those limits.

Only four owned files are added: EC_CLOSURE_MATRIX.md, ec-closure-matrix.json,
S5_CONSISTENCY_REPORT.md and tests/test_wave03_ec_contract.py. Existing common WAVE03,
WAVE02, frozen files, registry, workflows, runtime and application code are unchanged.
No dependencies installed, PG/native/infrastructure study repeated, or live operation.

## Handoff and next step

Publish only [work/burn2288/r1-wave03-ec-s5](https://github.com/Burn2288/FLOW-BRIDGE-GEN/tree/work/burn2288/r1-wave03-ec-s5).
Final source HEAD/TREE, tested revision, actual push/remote verification and docs-check
count are in the final chat handoff; avoid embedding a self-referential commit hash.
No new PR or shared-branch push is made by this stream. Chief is authorized to integrate
through existing PR119, not blocked by this stream's publishing restriction.

Next: chief reconciles the named clauses with S1/S2/S3/S4 corrections, fills all7
canonical refs/evidence/limits, runs targeted tests on exact integrated revision and
required CI, then submits READY_FOR_ENROLLMENT_CONTRACT_REAUDIT. Do not equate that
with protocol approval or implementation authorization.

S5 owned scope complete; activity of other streams is not inferred. Subagents0,
new chats0. Code22/25 strict10/25 native0/12 unchanged. Runtime eafb0a6 unchanged;
WAVE02 research expiry **2026-12-04T12:34:57Z** must not be renewed automatically.
No main/merge, live VDS/bot/account/financial/paid/mass actions or frozen edits.
