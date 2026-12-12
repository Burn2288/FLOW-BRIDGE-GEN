# WAVE03 CONTRACT CORRECTION R1 — integrated partial checkpoint

`[Burn2288 #8 | MASTER #25 | AD-02] — CONTRACT CORRECTION R1 — FUNCTIONAL_TEST`.

## 1. Outcome and exact scope

**PARTIAL_EC03_EC06_PLATFORM_BLOCKED.** Proposed documentary correction coverage:
**5/7 =71.4%**. EC01/EC02/EC04/EC05/EC07 have concrete integrated corrections;
EC03/EC06 remain open because their requested architecture conclusion was not
obtained. **NOT_READY_FOR_ENROLLMENT_CONTRACT_REAUDIT.** Protocol not approved,
implemented or deployed; code22/25, strict10/25, native0/12 unchanged.

One [current partial contract](CORRECTED_CONTRACT.md),
[seven-item closure matrix](EC_CLOSURE_MATRIX.md) and its
[JSON evidence](ec-closure-matrix.json) replace competing current recommendations.
The target remains full reaudit readiness after the remaining review, not final
R1 audit or merge. The [owner order](../../sources/OWNER_WAVE03_CONTRACT_CORRECTION_R1.md)
accepts prior engineering d4ed430/bc2255a/102 checks but requires contract correction.

## 2. Five existing streams, replacement and actual delivery

| Stream | Published HEAD / TREE | Delivered scope / status |
|---|---|---|
| S1 | dda45774a0c59803de4d3361855622b8c6d0af3b / c5b66263267ecc34f0fa40616518499d8904b984 | EC01/EC02 comparison and six action traces;100% |
| S2 old1 | No correction result | Two platform-blocked review attempts; now read-only by owner |
| New S2 | 70485c07e7e714e43ac5cde0748f50a568a8a1da / 3983ce0739be69d0a5bf3666e4deb41f609c8cc3 | Context/source inventory100% only; EC03/EC06 review NOT delivered |
| S3 | 0924c6ad539feaba52c7a042778f2a0324c89b31 / 72d7f4137746cb289cfd83b2a98dc94f53c2d315 | EC05 lifecycle and10-case matrix;100% |
| S4 | e0a2e4aca5134e161e2600a7ba4dc004f45dd693 / e95438fffd1d88339c4a906441a630acf282123f | EC04 client/storage UX and72 future cells;100% |
| S5 | 23ef943352f1241817581d289c6954a4640aad47 / 43ddf8525c04e21a03d24941f87c084c3ad76a75 | EC07 consistency, seven findings and structural checker;100% |

All correction sources start exact d4ed4302fe9f65b7670a94cac15c6461fe2d7a8e /
TREEbc2255afc41415c7eac0ba4668c5d16063d60e3d. Chief fetched/reviewed/cherry-picked
the actual published sources with isolated ownership. The owner created the new
S2 chat; chief created no chats. Current cloud activity0/5, subagents0. Old S2 is
not a sixth active stream. Neither the replacement nor its successful inventory
is represented as the blocked review having succeeded.

## 3. Selected onboarding recommendation

S1 compares manual-code transfer, keyboard sendData, named/inline/write permission,
Telegram OIDC/PKCE, WebAuthn and cross-origin mechanisms using seven primary sources.
Recommend one qualification-gated keyboard→Connect/sendData→actual sender update→
named return path with the original key, without code copy/type/send. Projected
baseline:3 actions for one panel versus7+ for the previous manual trace; direct
named entry5+, two-panel ADMIN checklist8+, ADMIN-only wizard4+. Add every actual
platform, OS, legal and navigation action. These are design traces, not measurements.

Daily already-connected user/admin remains one reply tap. The wizard unifies
instructions, not credentials or role grants. There is no shared key, parent-domain
secret, silent second-origin enrollment or unverified fallback. Storage continuity
is a hard qualification gate, not inferred from equal URLs or existing Desktop UX.

## 4. Lifecycle correction and current evidence

S3 separates ordinary session logout, ADD, remove one, replace selected lost key,
unknown lost-key handling, ADMIN revoke and effective admission loss. Only the
selected slot generation changes for normal removal/replacement; other healthy
devices survive. Actual access-right loss uses the relevant authorization epoch.
No hidden all-origin recovery reset, auto eviction, phantom revocation, wallet/
work deletion, role resurrection or Global_admin bootstrap is introduced.

Source11 structural tests PASS; no redundant PG replay. Existing WAVE03 source
42-case real HTTP/disposable-PG evidence remains historical evidence of current
ADMIN/pilot semantics, not proof of proposed device generations. API03/API06/API139
requirements stay intact; the missing EC06 transition review is explicitly open.

## 5. Clients and UX

S4 distinguishes historical A/Desktop7.4.7.0/Windows10.0.19045.0 research launch
from UNKNOWN/NOT_RUN enrollment on Desktop, Android and iOS. It specifies72 future
cells for keyboard/named continuity, close/restart, account/origin isolation,
eviction/clear/update and same-key retention. Source6 structural checks PASS.
Dispatch/close is not receipt, bound device or login; unsupported/unknown/cancel
states are honest. Existing presentation and production shells are unchanged.

## 6. Consistency, provenance and local verification

S5 preserves all25 criteria/statuses,27 dependencies, LX01–LX12 and16 original
EN scenarios; refinements are separate and remain NOT_RUN. Five entries have
canonical current references; EC03/EC06 have explicit blockers and prevent READY.
Prior WAVE03 docs/JSON/models are identified as historical d4ed430 artifacts.
Their earlier manual direction, global recovery and READY label are not current.

Chief corrected UTF-8 reads and Windows POSIX Git paths. An initial local lifecycle
check exposed mojibake; after explicit UTF-8 all11 passed. One temporary indentation
error in the new provenance helper was caught at collection and corrected before
publication. The public11-file pinned baseline fixture supports `.git`-free test
containers without mounting private repository metadata, weakening checks or network
fetches. A dedicated test exercises that fallback; missing/changed evidence fails.
Source8 S5 checks and combined26 structural tests+2 subtests passed before the final
open-item guard; final correction result:27 PASS plus2 subtests. Including the
unchanged historical model/matrix modules:78 PASS plus27 subtests; completion
register14 tests PASS and126 Markdown files checked. The114 protected baseline
files match canonical Git bytes with no working diff (Windows CRLF is not used
as the canonical byte source). Exact-head CI is recorded in the
[single partial receipt](https://github.com/Burn2288/FLOW-BRIDGE-GEN/pull/119#issuecomment-7381835701).

No new auth/security model is produced in place of blocked S2. Historical model
tests do not verify the correction or a real protocol. Source inspection,
structural checks, historical PG/native, exact CI and independent audit are separate.
Required R1 CI explicitly includes all three correction test modules.

## 7. Preserved runtime and boundaries

Deployed eafb0a60a17519a0b8867d1734a0b4fd34d057f7 / TREE
61e228844622dd5a187281b998bb3a7fbcc620f6 is unchanged. No repeated bootstrap,
infrastructure qualification, native study, deploy, migration, live grant/revoke,
paid generation or financial action. Research expiry2026-12-04T12:34:57Z is not
extended and is not a permanent production mechanism. Main/frozen PR118, historical81
and all25 task records are preserved; completed_level remains unchanged. Existing
untracked owner diagnostic stays excluded. No new package, merge or level increase.

## 8. Blocking condition and handoff

[EXECUTION_LIMITS](EXECUTION_LIMITS.md) records exact platform error and both failed
old-S2 attempts, reduced scope, human replacement and the new inventory-only task.
The old failure was a content-risk flag, not a confirmed context overflow. The
blocked assignment is not rerouted or represented as a result from another stream.

All unblocked source integration, documentary work and applicable CI are completed
for this partial candidate. Final exact HEAD/TREE/checks/workflows and publication
proof are recorded in its single PR119 receipt. The missing allowed architecture
review of EC03/EC06 is the real remaining dependency. Successful CI cannot close
that absence or permit protocol implementation. No routine owner approval is
requested to redo already authorized operations.
