# WAVE02 S5 — qualification plan — FUNCTIONAL_TEST

BASE `98a2f243959851557d2b1b209da95f21baae2415`, TREE
`f7570af4dff9334ca4fef32a29e52357ff03160b`. Runtime evidence: `271fbfbc6fb312fac245b3fd4c859096b86cd0c2`,
TREE `8fd82be40a9de7651467cc097ddaebb1f2ad0270`.
Frozen [PR118 Roadmap](../../../planning/ftl1-manual-acceptance-r1/ROADMAP.md),
[launch protocol](../../../planning/ftl1-manual-acceptance-r1/LAUNCH_EXPERIMENT.md),
[API139](../corrections/API139_V1.md) and current signature/authority contracts remain unchanged.
Code22/25, strict isolated10/25, native0/12. This plan grants no acceptance.

## Actual starting point and ownership

[Recovery](../CONTEXT_RECOVERY_20261203.md) and
[redacted controls](../vds/evidence/native-closure/native-controls-20261203.json)
establish working Telegram input, standard inline user/admin sessions A, and
research reply user/admin controls returning MISSING_SIGNED_INIT_DATA without sessions.
Do not reuse the older tool geometry blocker or say that all standard sessions are unobserved.
Inline is control evidence, not product reply qualification. Main app is unconfigured;
named apps have not been inspected. LX07 before first consumption is still unproven.

Chief alone operates VDS, bot, accounts, roles and shared files. Streams supply owned
patches; chief integrates and records one exact candidate. S5 runs no native actions,
private credentials, PG, grants, network probes or product mutations in this package.
B/C/D/E aliases below are prerequisites, not provisioned identities. Chief obtains
necessary real actors at their scenario, without inventing identities or publishing IDs.

## Evidence classes and order of execution

- NATIVE: observed real client action plus correlated redacted server outcome. Client
  telemetry alone is untrusted. Record actual client, OS, SDK versions and launch mode.
- SYNTHETIC: generated signatures, mocks or DOM fixtures. Security regressions only.
- ISOLATED: guarded disposable PostgreSQL/HTTP/migration/ACL checks. Require the
  existing disposable DSN guard/profile; never point them at a source/VDS database.
- CI: exact SHA workflow/job outcomes, with historical failures/cancellations retained.
  CI is not evidence that a native scenario ran.
- HTTP: real anonymous browser/HTTP denials. Does not alone close native LX11.

1. Integrate reviewed stream deltas on exact SHA/TREE, run their targeted tests and
   applicable CI. Confirm deployed source/image binding before native qualification.
2. Resolve signed one-click reply launch and LX07 ownership binding. No bearer/identity
   URL, plain client ID or silent inline/menu UX substitution. An official platform
   statement requires actual version-specific reproduction to establish a platform blocker.
3. Chief qualifies both panels with A, then necessary B/C/D/E and negative scenarios.
   Continue independent isolated work while native prerequisites are unavailable.
4. Capture each LX row below with safe digest-referenced evidence. Keep blocked/unrun rows.
5. Reconcile all 25 child criteria and predecessors, UI/native and API06/API139 boundaries;
   only chief updates shared reports. Independent audit and owner merge gates remain separate.

## Executable 25-task checklist

Every row retains its frozen criterion and mandatory predecessors. PASS in strict column
means existing isolated engineering evidence, not native/final acceptance. For each row,
record exact candidate, evidence class/digest, observed outcome and remaining blocker in
chief's existing reporting path. No duplicate acceptance registry is introduced.

| Task | Required predecessors | Code | Strict isolated | Result to qualify |
|---|---|---|---|---|
| R1-02.01 | R1-01.05 | IMPLEMENTED_PENDING_TEST | BLOCKED | Протокол LX01–LX12 и согласованные native клиенты без выполнения сейчас; критерий: LX01–LX12 имеют реальные client/version и negative expected, исполнения сейчас нет. |
| R1-02.02 | R1-02.01 | BLOCKED | BLOCKED | Доказательство signed identity реального reply launch обоих приложений; критерий: ровно один reply tap авторизует signed user; forwarded URL не авторизует. |
| R1-02.03 | R1-02.02 | PASS | BLOCKED | Раздельный user/admin session scope, expiry, logout и revoke; критерий: user scope не открывает admin API; expired/revoked session даёт отказ. |
| R1-02.04 | R1-02.03 | PASS | BLOCKED | Trusted onboarding без обязательной команды /start; критерий: новый signed user создаётся без /start, unsigned user ID отвергается. |
| R1-02.05 | R1-02.04 | IMPLEMENTED_PENDING_TEST | BLOCKED | Native replay/forward/cross-origin отказ и честный итог launch gate; критерий: replay/cross-origin отказ; недоступный безопасный mode даёт BLOCKED, не PASS. |
| R1-03.01 | R1-01.05 | PASS | PASS | Подтверждённый migration roster и additive схема единой ADMIN; критерий: ограниченные legacy роли не получают ADMIN вне утверждённого roster. |
| R1-03.02 | R1-03.01 | PASS | PASS | Идемпотентный bootstrap защищённого Global_admin; критерий: второй запуск не меняет protected owner; изменение env не переносит его. |
| R1-03.03 | R1-03.02 | PASS | PASS | Текущая PostgreSQL authority и fail-closed на всех старых и новых путях; критерий: DB outage и старый парольный route не дают admin actions. |
| R1-03.04 | R1-03.03 | PASS | PASS | CRUD администраторов с CAS, аудитом и немедленным revoke; критерий: stale expected revision отвергается; отозванный admin теряет доступ сразу. |
| R1-03.05 | R1-03.04 | PASS | PASS | Upgrade/restart и конкурентная защита владельца без env resurrection; критерий: SQL/UI/API и две гоняющиеся операции не снимают Global_admin. |
| R1-04.01 | R1-03.05 | PASS | PASS | Однократный импорт pilot membership отдельно от admin role; критерий: pilot membership не создаёт admin role; повтор import не воскрешает удалённого. |
| R1-04.02 | R1-04.01 | PASS | PASS | DB CRUD тестировщиков с current authority и аудитом; критерий: invalid/duplicate numeric ID не создаёт вторую membership; audit actor сохранён. |
| R1-04.03 | R1-04.02 | PASS | PASS | Переключение всех admission readers без env resurrection; критерий: удалённый из DB tester не возвращается из прежней env allowlist. |
| R1-04.04 | R1-04.03 | PASS | PASS | Admin UI списков, поиска, подтверждения ID и ошибок; критерий: поиск показывает подтверждаемый numeric ID; ошибка не рисует успешное добавление. |
| R1-04.05 | R1-04.04 | PASS | PASS | Revoke в двух клиентах без удаления кошельков, работ и истории; критерий: старый callback и HTTP session denied, wallet/jobs/media hashes сохранены. |
| R1-05.01 | R1-02.05, R1-03.05 | PASS | BLOCKED | Пять главных inline разделов и вложенные студия/библиотека; критерий: ровно пять top-level пунктов, библиотека только внутри студии. |
| R1-05.02 | R1-05.01 | PASS | BLOCKED | Сохранение согласованной анимации и brand asset identity; критерий: согласованный hash/identity анимации сохранён; новый случайный GIF не принят. |
| R1-05.03 | R1-05.02 | PASS | BLOCKED | Кнопки success/primary/danger с текстовым fallback; критерий: supported style сериализуется; unsupported client видит понятный text fallback. |
| R1-05.04 | R1-05.03 | PASS | BLOCKED | Reply клавиатура Приложение и Админ панель по текущей роли; критерий: C видит одну reply кнопку, A/B две; revoke удаляет admin entry. |
| R1-05.05 | R1-05.04 | PASS | BLOCKED | Все parent/page Back, stale callbacks и GIF↔текст переходы; критерий: Back возвращает category/page, stale message не выполняет действие с прежними правами. |
| R1-07.01 | R1-02.05, R1-03.05 | PASS | BLOCKED | Общие design tokens, компоненты и состояния из референса; критерий: palette/type/spacing/components едины; числа макета помечены демонстрационными. |
| R1-07.02 | R1-07.01 | PASS | BLOCKED | Отдельные user/admin origins и shell при одном backend; критерий: user entry не предоставляет admin scope, оба клиента используют общую DB identity. |
| R1-07.03 | R1-07.02 | PASS | BLOCKED | Admin главная FLOW BRIDGE и пять разделов без demo-метрик; критерий: FLOW BRIDGE и пять разделов, нет @ITHRONIC и reference fake metrics. |
| R1-07.04 | R1-07.03 | PASS | BLOCKED | User главная с пятью разделами и вложенной библиотекой; критерий: пять главных пунктов, четыре студии и вложенная библиотека reachable. |
| R1-07.05 | R1-07.04 | PASS | BLOCKED | Responsive 320/360/390/430/Desktop, safe areas, focus и BackButton; критерий: на 320/360/390/430/Desktop нет horizontal scroll; focus/Back/safe-area работают. |

All 27 incoming edges remain: 20 within parent chains, five between parents, two from
R1-01.05. R1-03 can proceed independently from R1-02; R1-04 requires R1-03.05.
R1-05.01 and R1-07.01 require both R1-02.05 and R1-03.05. Prepared UI cannot bypass them.
Full parent TASKLIST/ACCEPTANCE criteria remain broader than these child summaries.

## LX12 execution cards

All rows remain NOT_RUN for product acceptance. Actor requirements here are minimum
coverage; expand to every approved supported client/version in the frozen protocol.
Click count means actions for each launch, not the sum of repeated trials.

| Case | Actual prerequisites | Required result / minimum checks | Current status |
|---|---|---|---|
| LX01 | Approved C/D, fresh private-chat keyboard, qualified signed reply path, user origin | One tap; signed_user, own_data, user_scope for both actors | NOT_RUN |
| LX02 | A/B current admins, admin origin, qualified signed reply path | One tap; signed_admin, admin_origin, current_authority | NOT_RUN |
| LX03 | C, qualified reply path, fresh and existing session | close_reopen, no_command, no_extra_action; one tap per launch | NOT_RUN |
| LX04 | C, recorded real TTL, disposable native session/logout | expired_denied, logout_denied, fresh_launch with one tap | NOT_RUN |
| LX05 | C, native-derived proof held privately, wrong-bot/age/tamper trials | tamper_denied, wrong_bot_denied, expired_denied; no private data | NOT_RUN |
| LX06 | C, native-derived exchange, controlled concurrency | replay_denied, atomic_exchange; no impermissible second session | NOT_RUN |
| LX07 | Distinct C/D, privately controlled fresh and consumed proof, ownership binding | copy_before_consumption_denied AND copy_after_consumption_denied; URL alone never credential | NOT_RUN |
| LX08 | C/E and user-scope session, current authority | unauthorized_denied, user_to_admin_denied on admin origin/API | NOT_RUN |
| LX09 | A can revoke B, B open native session/stale controls; approved reversible trial | revoked_session_denied, stale_controls_denied, both_clients immediately | NOT_RUN |
| LX10 | C/D, approved exclusion/outage/stale trial, before/after fingerprints | excluded_denied, stale_callback_denied, outage_denied, data_preserved; D unaffected | NOT_RUN |
| LX11 | C native comparison and ordinary clean browser with no proof | native_comparison, browser_without_proof_denied; no account/admin data | NOT_RUN |
| LX12 | A/B/C roles, qualified persistent reply path, revoke and menu restoration | persistent_keyboard, one_two_labels, current_authority, safe_url; one tap | NOT_RUN |

For LX09/10 chief schedules mutations serially and preserves data. Missing actors,
client versions or permissions are BLOCKED prerequisites; no synthetic replacement.
API06 materialized and API139 pending targets must both be exercised; verify CAS409,
replay across routes, revoked-actor denial, outage503, protected-owner denial and
first-login/revoke race. Existing isolated evidence remains isolated until real trials.
UI qualification also includes exact menus/Back/asset identity, 320/360/390/430/Desktop,
safe areas/focus/BackButton, authenticated loading/empty/error and no fake backend states.

## Safe LX result schema and executable lint

Use one JSON object with only `results`, containing exactly LX01–LX12 once each.
Every record has exactly these fields:

```json
{
  "case": "LX01", "status": "NOT_RUN", "classification": "NATIVE",
  "runtime_head": "271fbfbc6fb312fac245b3fd4c859096b86cd0c2",
  "runtime_tree": "8fd82be40a9de7651467cc097ddaebb1f2ad0270",
  "launch_mode": "none", "actors": [], "client": "UNRECORDED", "os": "UNRECORDED",
  "clicks": 0, "checks": [], "native_observed": false, "evidence_sha256": null
}
```

Allowed statuses: NOT_RUN/BLOCKED/OBSERVED/FAIL/PASS. Classifications are listed above.
Launch modes: reply/inline/native-negative/browser-comparison/none. Checks are only
case-specific names from the LX table; actors are unique A–E aliases. Artifact reference
is SHA256 of sanitized evidence bytes, never URL. Store/review those sanitized artifacts
in chief's existing evidence path; the checker does not fetch or authenticate them.
Do not put IDs, raw proof, session cookies, bearer tokens, URLs, usernames or private
notes into this format. Version labels are short product/OS labels, not arbitrary text.
Keep timestamps, scopes, SDK and per-client/per-actor results inside the referenced safe
artifact; aggregate `checks` claim all listed trials passed, not just one actor's trial.

```sh
python verification/r1_wave02_evidence.py /tmp/redacted-lx-results.json \
  --runtime-head 271fbfbc6fb312fac245b3fd4c859096b86cd0c2 \
  --runtime-tree 8fd82be40a9de7651467cc097ddaebb1f2ad0270
python -m unittest discover -s tests -p test_wave02_evidence_contract.py -v
```

Use newly attested SHA/TREE arguments after an actual deployment; never relabel old
artifacts as a new runtime. Exit0 means STRUCTURALLY_VALID_ONLY, including all-NOT_RUN
matrices. Exit1 rejects incomplete coverage, wrong runtime, unsafe extra fields,
inline/synthetic/isolated/CI promotion, missing actors/client versions, extra launch
actions and LX07 with only post-consumption replay. It prints constant diagnostics,
not rejected input, and never writes acceptance or modifies a result file.
Passing this lint cannot establish signatures, provenance, ownership binding,
click counts, scope/authority, artifact content, full task completion or final readiness.
Those require review of actual observations. No new audit service or runtime hook exists.
