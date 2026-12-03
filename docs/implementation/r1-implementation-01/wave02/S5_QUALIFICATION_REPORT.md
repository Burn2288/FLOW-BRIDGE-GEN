# WAVE02 S5 — qualification evidence — FUNCTIONAL_TEST

Task: S5 integration tests/evidence matrix, current R1-IMPLEMENTATION-01-NATIVE-CLOSURE.
BASE `98a2f243959851557d2b1b209da95f21baae2415`, TREE
`f7570af4dff9334ca4fef32a29e52357ff03160b`; remote dev HEAD matched before work.
Branch: `work/burn2288/r1-wave02-s5`. No new PR. Chief integrates into existing PR119.

## Implemented deliverable

[QUALIFICATION_PLAN](QUALIFICATION_PLAN.md) contains all 25 frozen criteria and exact
predecessors, twelve executable native scenario cards, actual prerequisites, evidence
classes, safe result schema, run commands and final readiness boundaries.
`verification/r1_wave02_evidence.py` is a standalone stdlib JSON linter, not a runtime
service/audit framework. It prevents these specific promotion errors:

- Inline A sessions or synthetic/isolated/CI/HTTP evidence labelled as native LX PASS.
- Dropped/duplicate LX rows, stale runtime SHA/TREE, missing actors/client versions,
  missing native observation/artifact digest, extra reply action.
- LX07 accepted solely because a proof was rejected after consumption; both before
  and after consumption claims are required.
- Private extra fields/URLs passed through this public summary or echoed on errors.

Exit0 means structurally reviewable only, even with twelve NOT_RUN results. It never
sets acceptance, fetches evidence, authenticates claims, modifies a registry or makes
network/DB calls. A digest cannot prove artifact content/provenance; human independent
review remains necessary. Arbitrary private information must never be entered into
client/OS version labels. No checker can authenticate the author's claims here.

`tests/test_wave02_evidence_contract.py` includes an independent integration check of
the actual published reply/inline controls. The existing safe events establish both
standard inline sessions A while both reply probes lack valid signatures/sessions.
The checker accepts these as OBSERVED and rejects attempted product PASS promotion.
All generated positive/negative result documents in the tests are SYNTHETIC test data,
not native qualifications, even when exercising the schema's NATIVE enum branch.

## Validation and limits

Python3.12.14. Exact command:

```sh
python -m unittest discover -s tests -p test_wave02_evidence_contract.py -v
```

Result: 11 tests PASS, no skips/errors/failures, including CLI subprocess, read-only
input preservation, redacted diagnostics, real safe-event integration and invalid
classification/runtime/actor/coverage cases. No PG profile or pytest dependency is
needed for this pure evidence seam. pytest is not installed in this runtime; this
stdlib suite was executed rather than claiming a pytest/PG run. No dependencies installed.
`git diff --check` and all local Markdown links checked. Plan has exactly25 task rows
and12 LX rows. Frozen criteria/dependencies copied from unchanged authoritative register.
No full regression/CI/native run was started for this S5 branch. Runtime271fbfb and
reviewed1968944 CI remain historical exact-revision evidence, not this branch's CI.

Only four assigned files are added: this report, QUALIFICATION_PLAN.md,
verification/r1_wave02_evidence.py and tests/test_wave02_evidence_contract.py.
No application code, migration, shared registry/report or frozen file is edited.
Initial local branch named `work` blocked the required branch namespace; it was
preserved by renaming to `s5-preserved-initial-work` before creating this branch at BASE.
Main/dev refs were not moved.

## Exact proposed overlay for chief — not applied

Current top-level/native_closure status at BASE already says
PARTIAL_WITH_NATIVE_LAUNCH_GATE; organization and native authorization are corrected.
Do not reapply the previous read-only wave's obsolete delta.

1. Replace EXECUTION_REGISTER.json `/native_closure/native_control` with:
   `Historical inline observer A verified proof/current authority without session; 2026-12-03 observed inline controls created standard user/admin A sessions; research reply user/admin returned MISSING_SIGNED_INIT_DATA without session; no LX acceptance promoted`.
2. Add a checkpoint-qualified summary under native_closure (chief may use existing
   context_recovery instead of introducing another object):

```json
{
  "native_controls_20261203": {
    "evidence": "vds/evidence/native-closure/native-controls-20261203.json",
    "classification": "NATIVE_DESKTOP_UI_OBSERVED_PLUS_WHITELIST_SERVER_EVENTS",
    "observed_events_in_artifact": 4,
    "inline_standard_session_scopes": ["user", "admin"],
    "actor_alias": "A",
    "reply_signed_sessions": 0,
    "reply_probe_result": "MISSING_SIGNED_INIT_DATA",
    "lx_acceptance_promoted": false
  }
}
```

The existing native_events_observed=1 describes the older observer checkpoint; it
must not be silently read as a current cumulative count. Label it historical rather
than inventing a global event total. Four above means only four events in this artifact.

3. In NATIVE_CLOSURE_REPORT.md mark the main-window geometry failure as historical;
   current input PASS is documented in recovery. Update the two-panel table: actual
   standard inline A user/admin sessions established, while product one-click reply,
   C/D isolation and B revocation remain unqualified. Preserve the earlier non-session
   observer as its own historical observation. Link recovery/control evidence and this
   plan. Do not convert either research reply probe into product LX PASS or platform
   impossibility: the probes opened an explicitly non-authenticating observer.
4. Preserve all25 task records/statuses/deps, denominator25, code22/25,
   strict isolated10/25, LX01–LX12 NOT_RUN, native0/12, ready_for_final_audit=false,
   frozen7109847, historical81/81, completed_level and merge_authorized=false.

## Publication and integration handoff

GitHub transport is available. A real `git push --dry-run origin
HEAD:refs/heads/work/burn2288/r1-wave02-s5` succeeded before committing. Actual commit
SHA/TREE and successful push/remote verification belong to the final handoff in this
chat; no self-referential commit hash is embedded here. Branch destination:
[work/burn2288/r1-wave02-s5](https://github.com/Burn2288/FLOW-BRIDGE-GEN/tree/work/burn2288/r1-wave02-s5).
A successful publication does not mean branch CI or native acceptance passed.

Chief should review/apply this isolated commit, run this targeted command on the
integrated exact candidate and required CI, then serialize actual native qualification.
One-click signed reply and pre-consumption ownership binding remain the first
functional gates; actors/client coverage, API06/API139 and revoke/outage/data retention,
UI/native scenarios and independent acceptance remain. No private material requested.

S5 implementation work is complete for these owned files; total product/S1–S4 progress
is not inferred. Only this stream's activity is observable here; subagents0/new chats0.
Code22/25, strict isolated10/25, native0/12 unchanged. No VDS/bot/account/financial
mutations, main/merge, paid generation, mass sending, next package or level expansion.
