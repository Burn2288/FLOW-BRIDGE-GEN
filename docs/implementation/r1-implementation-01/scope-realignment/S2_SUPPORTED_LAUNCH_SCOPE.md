# [Burn2288 #8 | MASTER #25 | AD-02] — Supported launch scope — FUNCTIONAL_TEST

R1-FUNCTIONAL-SCOPE-REALIGNMENT-01 / S2. Analytical mapping of published sources at BASE `26b476c2b255717410e4f220e7d977764878ed46`, TREE `be0de1a511c7e1dc9b0ede03aa7b10afaf880b91`. Latest owner assignment supersedes repeating the correction wave; this document authorizes no implementation or execution.

## Source authority and requirements

Paths below are repository-relative and refer to BASE. Frozen sources under `docs/planning/ftl1-manual-acceptance-r1/` remain unchanged.

| Published source / section | Requirement carried into ordinary launch scope |
|---|---|
| `docs/planning/ftl1-manual-acceptance-r1/CONTRACT_INDEX.md`, Sources of truth and terminology | Preserve current authority, common account identity and distinction between proposed, synthetic and runtime evidence. Historical document-stage permissions are not new execution authorization. |
| `docs/planning/ftl1-manual-acceptance-r1/TELEGRAM_UX_CONTRACT.md`, reply/navigation contract; `LAUNCH_EXPERIMENT.md`, LX01–LX12 | USER and authorized ADMIN enter their respective panels from reply buttons; ordinary recurring entry is one reply tap. Telegram prompts must be counted separately. Preserve the existing LX denominator. |
| `docs/implementation/r1-implementation-01/IMPLEMENTATION_PLAN.md`, Plan of implementation and checks, R1-02.01–05 | Signed identity, separate session scopes, expiry/logout/revoke, onboarding without mandatory /start, refusal of invalid/forwarded/replayed/cross-origin entry remain requirements, not newly proven results. |
| Same plan, R1-03.01–05 and R1-04.01–05 | Current ADMIN and pilot membership remain separate; protected Global_admin, immediate revocation, no environment resurrection and preservation of data remain required. |
| Same plan, R1-05.04–05 and R1-07.02–05; frozen `USER_MINIAPP_UX_CONTRACT.md` and `ADMIN_MINIAPP_UX_CONTRACT.md`, screen registers/general rules | Role-appropriate reply entries, separate origins/shells, correct panel and Back navigation, safe areas/focus, responsive 320/360/390/430/Desktop. Opening a shell alone does not establish launch qualification. |

## Documented Telegram/platform boundary and evidence

`docs/implementation/r1-implementation-01/wave03/correction-r1/S4_CLIENT_STORAGE_UX.md` §§2–3 records Telegram Mini Apps documentation and historical observations. Keyboard `sendData` is keyboard-only, with a documented 4096-byte bound; a named/direct launch must not be assumed to provide that channel. An SDK method/version or successful page load does not establish identity, storage continuity or full client support. These are source statements, not probes performed for this task.

Historical evidence: `docs/implementation/r1-implementation-01/wave02/evidence/native-trial-eafb0a6.json`, interpreted by the S4 report §2: protected actor A on Telegram Desktop 7.4.7.0 / Windows 10.0.19045.0 had user/admin reply and reopen observations at runtime eafb0a6, one reply tap after prior consent, correct named panels. Classification is partial owner-only native UI plus selected server events. Initial Telegram Launch consent was separately required for the two panels. This is neither ordinary ADMIN B coverage nor ordinary USER C/D coverage and establishes no minimum supported Desktop version.

Android and iOS versions/builds/native results are UNKNOWN / NOT_RUN. Desktop proposed enrollment/storage transition support is also UNKNOWN / NOT_RUN. The S4 proposal remains NOT_APPROVED; this mapping does not endorse its mechanism. Storage/key capability research is outside this task. WAVE02 research expiry is not extended.

## Minimum remaining ordinary USER/ADMIN qualification

This is a remaining-evidence checklist for Chief, not permission to run it now and not a replacement for frozen acceptance:

1. Identify exact candidate/runtime HEAD/TREE, intended supported client/version and each USER/ADMIN origin. Keep unavailable client rows UNKNOWN/BLOCKED with reason; do not infer mobile support from Desktop or remove required coverage.
2. Obtain existing approved ordinary USER and ordinary ADMIN evidence separately from protected A. USER must reach the user panel and receive no ADMIN access; ADMIN must reach the admin panel under current authority. No real identifiers belong in public receipts.
3. For each required available client and applicable role/origin, distinguish initial Telegram consent from recurring entry. Record actual prompts/taps and correct destination; recurring one-tap success requires one reply tap without an additional confirmation. An initial consent observation cannot prove recurring launch or vice versa.
4. Account for the existing R1-02/LX expected outcomes: valid identity, scope separation, expiry/logout/revoke and invalid entry refusal. Reference already valid evidence before requesting anything additional. Missing evidence remains missing; this document supplies no EC03/EC06 architecture judgment or substitute proof.
5. Confirm ordinary navigation and shell usability using existing R1-05/R1-07 evidence: role-appropriate buttons, correct origin/title, Back/focus/safe areas and required widths. Preserve the distinction between synthetic responsive evidence and native launch evidence.

A minimal public receipt identifies actor alias/role, client and OS version, origin, initial versus recurring state, prompts/taps, expected/observed outcome, exact tested SHA/TREE and sanitized artifact reference. No credentials, identity proofs or private screenshots are requested. Existing valid evidence should be reused; no infrastructure, native-study or full-CI repetition is prescribed here. `wave03/REAL_ACTOR_CLIENT_PLAN.md`, Actor roles and Client/version inputs, is used only for evidence availability/role distinctions; its historical enrollment design is not renewed.

## Preserved limits and source consistency

Preserve 25 task IDs / 27 dependencies; code22/25, strict10/25, native0/12, EC documentary5/7 and EC closed0/7. This file changes neither task graph nor acceptance counters. Chief owns register/tasklist/integration. External block and UNKNOWN remain; no EC03/EC06 conclusion or closure is supplied.

Only this document is changed. No auth/enrollment protocol, implementation, models, native studies, research renewal, DeepSeek, subagents or new sessions; no main/frozen/runtime/shared-PR changes. Verification is source consistency only: exact BASE/TREE, referenced paths and single-file diff, without full CI.
