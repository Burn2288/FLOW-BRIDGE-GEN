# Remaining functional blockers

`[Burn2288 #8 | MASTER #25 | AD-02] — R1-FUNCTIONAL-FINAL-QUALIFICATION-01 — FUNCTIONAL_TEST`.

Status: **PARTIAL_WITH_EXPLICIT_FUNCTIONAL_BLOCKERS**. Describing a blocker does not implement its missing behavior. No whole EC or LX is closed by a source-consistency check.

| Blocker | Concrete remaining condition | Evidence already available / limit |
|---|---|---|
| FQ-B01 / LX07 | No admissible evidence that another presenter cannot first exchange a still-valid unused signed proof under its signed actor. Signature/age/admission/current-role checks and post-consumption refusal are distinct guarantees | Real consumed-proof replays409/409, native-derived tampering401 and scope/origin403 do not establish holder binding. No C/D first-presenter test or new defense is claimed. Existing login uses the signed payload to identify the actor; this source fact is not a new independent architecture verdict |
| FQ-B02 / LX01/LX07/LX10 and affected children | Independent admitted ordinary C/D pair and isolation/control coverage unavailable | Owner confirms only protected A and one X. X role phases do not create independent people; A USER scope is not silently relabelled an ordinary C/D actor. One further ordinary actor would enable the specified pair, not itself resolve LX07 |
| FQ-B03 / LX04 | Full real logout/old-data/fresh-launch sequence not run natively | Controlled exact-one-X-session expiry, native denial/clearing and legitimate relaunch observed. Not natural600-second wait or logout. Existing API03 repeat204/disposable regression retained; closing WebView is not logout |
| FQ-B04 / remaining LX06/LX08/LX10 details | Fresh-native-proof simultaneous first-exchange race, native USER-bearer-to-ADMIN API case and full outage/independent-user/data matrix remain incomplete | Existing isolated real-PG guarantees reused; actual consumed native proof/scope checks and pilot/stale-callback denial are narrower. No native bearer extracted, no fake identity, no forced authority outage on shared VDS |
| Final acceptance gate (not an audit-entry defect) | Two independent product-level audits on the final candidate and separately authorized actual main merge | achieved_level remains null; this engineering handoff does not authorize merge |

## Explicit current-run owner choices

[Owner clarification](../sources/OWNER_DESKTOP_ONLY_QUALIFICATION.md) limits this run to the existing PC/Desktop and confirms only A/X. Android exists but access was declined: NOT_RUN_BY_OWNER_DECISION, no Android support PASS. iOS is unconfirmed/not tested; current run is Desktop only. Do not request device access again or make it a prerequisite for the available Desktop work. Frozen original client clauses remain historical alongside this explicit delta; these choices do not close LX07.

Exclusively abandoned custom-device clauses are accepted SUPERSEDED_BY_OPTION_B in [matrix](FINAL_ACCEPTANCE_MATRIX.json); whole EC01–EC07 remain distinct and surviving guarantees are not waived.

## One combined owner instruction, only if missing inputs later become available

No additional owner action is required to complete the currently available work. If the owner later supplies an independent ordinary account, use one agreed private alias for that new account on the current client, start the standard bot/consent flow, and qualify its own USER data beside X without sharing raw proof in chat. Existing A/X identifiers must not be requested again. Separate auditor disposition is needed for the unproved LX07 guarantee; do not reroute the prior blocked architecture operation or design a new device/enrollment system under this task.
