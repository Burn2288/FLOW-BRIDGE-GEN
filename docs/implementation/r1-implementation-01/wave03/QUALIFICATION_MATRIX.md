> **Historical d4ed430 WAVE03 submission, CONTRACT_REVIEW_CORRECTION_REQUIRED.**
> The text below records that earlier submission, not the current recommendation
> or readiness. See [current partial correction](correction-r1/CORRECTED_CONTRACT.md)
> and [source index](correction-r1/SOURCE_INDEX.md). EC03/EC06 remain open.

# S5 — qualification matrix — proposed, FUNCTIONAL_TEST

`[Burn2288 #8 | MASTER #25 | AD-02] — WAVE03 enrollment qualification`.

Source: [qualification-matrix.json](qualification-matrix.json). This is a proposed
traceability matrix, not an acceptance registry. No results are promoted.
Read [UX addendum](S5_PROPOSED_UX_ADDENDUM.md) and
[real actor/client plan](REAL_ACTOR_CLIENT_PLAN.md) together.
BASE66c1e91e0a3860c8b246e82f656d82e511a79283 / TREE47dcf380e53a07ba0748bff35202fd1a1d9c8dde.
Chief integration resolves the eight choices as one proposed
[contract](ENROLLMENT_CONTRACT.md) for independent audit. This is documentary
readiness, not protocol approval. Implementation remains unauthorized. Code22/25, strict10/25, native0/12.

## Existing evidence and proposed tests — separate classes

| Class | What it establishes / does not establish |
|---|---|
| HISTORICAL_NATIVE_PARTIAL | WAVE02 A/Desktop named first launches required Telegram Launch confirmation; already consenting A research user/admin/reopens on runtime eafb0a6 used one reply tap and correct standard sessions. No independent device enrollment/first-presenter binding, other actors or mobile coverage. |
| SYNTHETIC_STRUCTURAL | This branch's matrix consistency tests check IDs/deps/coverage/policy separation only. No Telegram/auth implementation tested. |
| SYNTHETIC_MODEL | Future S2 model analysis/tests may expose trust/race defects; a model cannot prove real client or channel behavior. No model test result is claimed by S5. |
| ISOLATED | Future guarded disposable HTTP/PG/state tests can verify implementation atomicity/rollback; cannot replace native actor/channel evidence. No PG is run here. |
| CI | Existing WAVE02 exact runtime/evidence checks were204/204; do not transfer to WAVE03. New exact-head CI must be recorded separately after integration. |
| FRESH_NATIVE | Future observed actual actor/client actions with matching safe server outcomes for all supported scenarios; none performed by S5. |
| INDEPENDENT_AUDIT | Independent chief-auditor verdict on exact integrated contract and later implementation as separately scoped. Author self-check is not this verdict. |

Historical sources: [WAVE02 report](../wave02/REPORT.md) §10/13;
[first-use controls](../wave02/evidence/named-controls-271fbfb.json);
[final A trial](../wave02/evidence/native-trial-eafb0a6.json).
Runtime eafb0a60a17519a0b8867d1734a0b4fd34d057f7 / TREE61e228844622dd5a187281b998bb3a7fbcc620f6
stays separate from this documentation source. Infrastructure qualification is not rerun.

## LX01–LX12 with proposed enrollment exception

Original frozen criteria are retained in [LAUNCH_EXPERIMENT](../../../planning/ftl1-manual-acceptance-r1/LAUNCH_EXPERIMENT.md).
Below is the proposed refinement for future approval, not a changed acceptance result.
Each row requires actual versions from Desktop/Android and iOS if available, with gaps
explicitly BLOCKED. Minimum aliases below do not imply provisioned accounts.

| LX | Actors | Phases | EN variants | Proposed qualifying observation | Execution / acceptance |
|---|---|---|---|---|---|
| LX01 | C,D | initial,recurring | EN01,EN02,EN05,EN14 | Свежие C/D проходят явно отдельный enrollment/consent, затем user reply ровно один tap и собственные данные. | NOT_RUN / UNACCEPTED |
| LX02 | A,B | initial,recurring | EN01,EN02,EN07,EN16 | A/B отдельно enroll admin origin; current authority и admin scope; daily admin reply ровно один tap. | NOT_RUN / UNACCEPTED |
| LX03 | C,A | recurring | EN02,EN12,EN15 | Close/reopen/restart на enrolled устройстве: один tap для обеих поверхностей, без команды/подтверждения. | NOT_RUN / UNACCEPTED |
| LX04 | C,A | recurring,recovery | EN08,EN09,EN11,EN15 | Expired/logout session denied; fresh enrolled entry один tap; lost trust только явно маркированный recovery. | NOT_RUN / UNACCEPTED |
| LX05 | C,D,A | negative | EN03,EN05,EN07,EN09 | Tampered/wrong-bot/expired proof и wrong actor/key/origin/scope denied; нет phantom identity. | NOT_RUN / UNACCEPTED |
| LX06 | C,D | negative | EN04,EN06,EN09 | Native exchange/replay/enrollment/session race имеет атомарный результат без непредусмотренного второго binding/session. | NOT_RUN / UNACCEPTED |
| LX07 | C,D,B,E | initial,negative,recovery | EN03,EN04,EN05,EN06,EN07,EN11 | Copied proof до и после consumption; attacker key enrollment и recovery не дают identity жертвы. First-presenter race не заменяет ownership proof. | NOT_RUN / UNACCEPTED |
| LX08 | C,D,E | negative | EN07,EN12,EN13 | User key/session, wrong origin и E не получают admin data; unsupported fail-closed. | NOT_RUN / UNACCEPTED |
| LX09 | A,B | negative,recovery | EN06,EN08,EN16 | Revoke B со старой session/key/клавиатурой в обоих клиентах: немедленный deny; recovery не возвращает ADMIN. | NOT_RUN / UNACCEPTED |
| LX10 | C,D | negative,recovery | EN08,EN10,EN13,EN16 | C excluded, stale callback/outage/cancel: fail-closed; D изолирован, все средства/работы/история сохранены. | NOT_RUN / UNACCEPTED |
| LX11 | C,A | negative | EN03,EN07,EN12,EN13 | Обычный браузер без Telegram/device proof не открывает данные; enrolled cookie один не authority; native comparison отдельно. | NOT_RUN / UNACCEPTED |
| LX12 | A,B,C | initial,recurring,recovery | EN01,EN02,EN10,EN12,EN16 | Ровно 1/2 persistent reply labels по current rights, URL без credential/identity; recovery не становится ежедневным approval. | NOT_RUN / UNACCEPTED |

## Enrollment/negative/lifecycle variants

Each EN is NOT_RUN and requires fresh native evidence later. Actors are eligible
only for their allowed scopes; an ineligible actor tests denial. Both origins are
required except EN14 legal-consent UI, which is user onboarding. No cryptographic
protocol is defined by a success condition below; S1/S2 must supply one for audit.

| EN | Phase | Actors | Origins | Required result | Execution |
|---|---|---|---|---|---|
| EN01 | initial | C,D,A,B | user,admin | Первое/новое устройство: отдельное явное enrollment подтверждение; Telegram Launch consent сам по себе не привязывает ключ. До завершения нет защищённой сессии. | NOT_RUN |
| EN02 | recurring | C,D,A,B | user,admin | Уже enrolled устройство: user и admin entry по одному reply tap без per-login approval; автоматические проверки не считаются жестами, любой реальный prompt считается. | NOT_RUN |
| EN03 | negative | C,D,B,E | user,admin | Атакующий первым предъявляет скопированный свежий Telegram proof: нет входа или enrollment под чужой identity, включая ещё не enrolled устройство. | NOT_RUN |
| EN04 | negative | C,D,B,E | user,admin | Копия proof/challenge после consumption не создаёт независимую сессию или enrollment; legitimate fresh launch отдельно от replay. | NOT_RUN |
| EN05 | initial | C,D,B,E | user,admin | Атакующий подменяет/сам генерирует key при stolen proof; его собственная подпись не подтверждает право привязать этот key жертве. Сессия и enrollment denied. | NOT_RUN |
| EN06 | negative | A,B,C,D,E | user,admin | Гонки двух enrollment confirmations, first-presenter exchange и revoke/recovery: одна согласованная durable история, без второго binding/прав после revoke; неизвестный исход не повторяется новым intent. | NOT_RUN |
| EN07 | negative | A,B,C,D,E | user,admin | Неверные origin/scope/actor/key/intent отвергаются, включая user key/session на admin origin; enrolment не переносит ADMIN. Обе поверхности проходят отдельно. | NOT_RUN |
| EN08 | recovery | A,B,C,D | user,admin | Lost/revoked key/device: старые sessions, key и незавершённые challenge не восстанавливают доступ; потерянный key не служит единственным recovery основанием. | NOT_RUN |
| EN09 | negative | A,B,C,D | user,admin | Challenge expiry/late confirm: durable deny без binding/session; fresh recovery/enrollment intent требует нового независимого подтверждения. TTL численно задаёт S2 до аудита. | NOT_RUN |
| EN10 | recovery | A,B,C,D | user,admin | Cancel/Back/close/restart в enrollment/recovery: нет silent success или auto retry; старый confirm не активирует отменённый intent; исход сверяется безопасно. | NOT_RUN |
| EN11 | recovery | A,B,C,D,E | user,admin | Recovery/новое устройство требует определённого независимого подтверждения; повторный daily entry после завершения опять один tap. Replacement/old-device revoke semantics явно выбираются S2. | NOT_RUN |
| EN12 | negative | A,B,C,D | user,admin | Unsupported client, нет key storage/crypto, storage cleared или proof отсутствует: понятный fail-closed экран без профиля; нет bearer URL, /miniapp или per-login approval fallback. | NOT_RUN |
| EN13 | negative | A,B,C,D,E | user,admin | Current authority/admission/DB outage fail-closed; enrollment key не заменяет Telegram proof, consent или текущую роль; deny не удаляет wallet/jobs/media/history. | NOT_RUN |
| EN14 | initial | C,D | user | Legal consent U02/TG02 отдельно от enrollment и Telegram Launch: отказ/неактуальные документы не считаются согласием на device binding или открытием защищённых операций. | NOT_RUN |
| EN15 | recurring | A,B,C,D | user,admin | Logout отзывает session; device revoke/forget отдельно. На still enrolled device fresh entry один tap; logout не скрывает per-login re-enrollment. Lost trust объявляется recovery, не daily success. | NOT_RUN |
| EN16 | negative | A,B,C | user,admin | Revoke B/admin role или pilot C: немедленный deny старых controls/session/key; восстановление device не возвращает удалённую роль/допуск, A protected и API06/API139 сохранены. | NOT_RUN |

## All25 children — original criteria/dependencies and extra traceability

Code/strict columns are unchanged historical snapshots. A mapped LX does not replace
any full child or parent criterion. R1-03/04 strict PASS remains isolated, not native.
The extra enrollment variants apply through each LX link; exact task criteria remain
machine-readable in the JSON and frozen ROADMAP line references.

| Child | Mandatory predecessors | Frozen criterion | Code snapshot | Strict snapshot | LX coverage |
|---|---|---|---|---|---|
| R1-02.01 | R1-01.05 | Протокол LX01–LX12 и согласованные native клиенты без выполнения сейчас; критерий: LX01–LX12 имеют реальные client/version и negative expected, исполнения сейчас нет. | IMPLEMENTED_PENDING_TEST | BLOCKED | LX01,LX02,LX07,LX12 |
| R1-02.02 | R1-02.01 | Доказательство signed identity реального reply launch обоих приложений; критерий: ровно один reply tap авторизует signed user; forwarded URL не авторизует. | BLOCKED | BLOCKED | LX01,LX02,LX03,LX07 |
| R1-02.03 | R1-02.02 | Раздельный user/admin session scope, expiry, logout и revoke; критерий: user scope не открывает admin API; expired/revoked session даёт отказ. | PASS | BLOCKED | LX04,LX06,LX08,LX09,LX11 |
| R1-02.04 | R1-02.03 | Trusted onboarding без обязательной команды /start; критерий: новый signed user создаётся без /start, unsigned user ID отвергается. | PASS | BLOCKED | LX01,LX05,LX07 |
| R1-02.05 | R1-02.04 | Native replay/forward/cross-origin отказ и честный итог launch gate; критерий: replay/cross-origin отказ; недоступный безопасный mode даёт BLOCKED, не PASS. | IMPLEMENTED_PENDING_TEST | BLOCKED | LX05,LX06,LX07,LX08,LX11 |
| R1-03.01 | R1-01.05 | Подтверждённый migration roster и additive схема единой ADMIN; критерий: ограниченные legacy роли не получают ADMIN вне утверждённого roster. | PASS | PASS | LX02,LX09 |
| R1-03.02 | R1-03.01 | Идемпотентный bootstrap защищённого Global_admin; критерий: второй запуск не меняет protected owner; изменение env не переносит его. | PASS | PASS | LX02,LX09 |
| R1-03.03 | R1-03.02 | Текущая PostgreSQL authority и fail-closed на всех старых и новых путях; критерий: DB outage и старый парольный route не дают admin actions. | PASS | PASS | LX08,LX09,LX10 |
| R1-03.04 | R1-03.03 | CRUD администраторов с CAS, аудитом и немедленным revoke; критерий: stale expected revision отвергается; отозванный admin теряет доступ сразу. | PASS | PASS | LX09 |
| R1-03.05 | R1-03.04 | Upgrade/restart и конкурентная защита владельца без env resurrection; критерий: SQL/UI/API и две гоняющиеся операции не снимают Global_admin. | PASS | PASS | LX09,LX10 |
| R1-04.01 | R1-03.05 | Однократный импорт pilot membership отдельно от admin role; критерий: pilot membership не создаёт admin role; повтор import не воскрешает удалённого. | PASS | PASS | LX01,LX10 |
| R1-04.02 | R1-04.01 | DB CRUD тестировщиков с current authority и аудитом; критерий: invalid/duplicate numeric ID не создаёт вторую membership; audit actor сохранён. | PASS | PASS | LX01,LX10 |
| R1-04.03 | R1-04.02 | Переключение всех admission readers без env resurrection; критерий: удалённый из DB tester не возвращается из прежней env allowlist. | PASS | PASS | LX10 |
| R1-04.04 | R1-04.03 | Admin UI списков, поиска, подтверждения ID и ошибок; критерий: поиск показывает подтверждаемый numeric ID; ошибка не рисует успешное добавление. | PASS | PASS | LX02,LX09,LX10 |
| R1-04.05 | R1-04.04 | Revoke в двух клиентах без удаления кошельков, работ и истории; критерий: старый callback и HTTP session denied, wallet/jobs/media hashes сохранены. | PASS | PASS | LX09,LX10 |
| R1-05.01 | R1-02.05,R1-03.05 | Пять главных inline разделов и вложенные студия/библиотека; критерий: ровно пять top-level пунктов, библиотека только внутри студии. | PASS | BLOCKED | LX03,LX12 |
| R1-05.02 | R1-05.01 | Сохранение согласованной анимации и brand asset identity; критерий: согласованный hash/identity анимации сохранён; новый случайный GIF не принят. | PASS | BLOCKED | LX03 |
| R1-05.03 | R1-05.02 | Кнопки success/primary/danger с текстовым fallback; критерий: supported style сериализуется; unsupported client видит понятный text fallback. | PASS | BLOCKED | LX03,LX12 |
| R1-05.04 | R1-05.03 | Reply клавиатура Приложение и Админ панель по текущей роли; критерий: C видит одну reply кнопку, A/B две; revoke удаляет admin entry. | PASS | BLOCKED | LX02,LX09,LX12 |
| R1-05.05 | R1-05.04 | Все parent/page Back, stale callbacks и GIF↔текст переходы; критерий: Back возвращает category/page, stale message не выполняет действие с прежними правами. | PASS | BLOCKED | LX03,LX09,LX10 |
| R1-07.01 | R1-02.05,R1-03.05 | Общие design tokens, компоненты и состояния из референса; критерий: palette/type/spacing/components едины; числа макета помечены демонстрационными. | PASS | BLOCKED | LX03 |
| R1-07.02 | R1-07.01 | Отдельные user/admin origins и shell при одном backend; критерий: user entry не предоставляет admin scope, оба клиента используют общую DB identity. | PASS | BLOCKED | LX01,LX02,LX08,LX11 |
| R1-07.03 | R1-07.02 | Admin главная FLOW BRIDGE и пять разделов без demo-метрик; критерий: FLOW BRIDGE и пять разделов, нет @ITHRONIC и reference fake metrics. | PASS | BLOCKED | LX02,LX09 |
| R1-07.04 | R1-07.03 | User главная с пятью разделами и вложенной библиотекой; критерий: пять главных пунктов, четыре студии и вложенная библиотека reachable. | PASS | BLOCKED | LX01,LX03 |
| R1-07.05 | R1-07.04 | Responsive 320/360/390/430/Desktop, safe areas, focus и BackButton; критерий: на 320/360/390/430/Desktop нет horizontal scroll; focus/Back/safe-area работают. | PASS | BLOCKED | LX03,LX12 |

All27 incoming edges preserved:20 sequential,5 internal inter-parent,2 from R1-01.05.
R1-02 and R1-03 independent after R1-01.05; R1-04 after R1-03.05; R1-05/07 require
both R1-02.05 and R1-03.05. No preparatory UI or enrollment design removes launch gate.

## Integrated choices submitted for independent audit

| Decision | Owner | Selected proposed resolution | Status |
|---|---|---|---|
| W03-A01 | S1 | Own-panel code to private bot; immutable actor/key/origin/scope/intent before code display; no blind approve. S1 counts all initial gestures and platform/legal prompts; per-origin ceremony is explicit UX-SCOPE-01 audit choice. | PROPOSED_FOR_INDEPENDENT_AUDIT |
| W03-A02 | S2 | Authenticated private sender confirms the exact prepared tuple; final original-key PoP precedes binding/session. Copied HMAC alone and attacker-key possession do not provide the victim bot update. Active code-transfer deception is an explicit excluded assumption for audit. | PROPOSED_FOR_INDEPENDENT_AUDIT |
| W03-A03 | S2 | Separate non-extractable P-256 origin keys persisted by IndexedDB structured clone; RFC9421 SHA-256 request proofs, RFC7638 key identifiers. No hardware/non-clonability claim; unsupported persistence fails closed. | PROPOSED_FOR_INDEPENDENT_AUDIT |
| W03-A04 | S2 | Transaction300s; code128 bits/base32; nonce32 bytes/60s and30s time skew; exact request digest/purpose/key/scope/epoch; atomic compare-and-consume. Signed cancel and terminal cleanup receipt specified by chief integration. | PROPOSED_FOR_INDEPENDENT_AUDIT |
| W03-A05 | S2 | Private-bot-confirmed recovery with new local key, selected-origin epoch increment and revocation of all old scoped keys/sessions/pending/nonces; one recovery winner, finalized-receipt retry cannot increment again. No role resurrection or lost-key-only recovery. | PROPOSED_FOR_INDEPENDENT_AUDIT |
| W03-A06 | S1 | Proposed client support is fail-closed pending native persistence/return/one-tap qualification. Existing A/Desktop research observations remain partial; initial per-origin action budget is explicit, daily exactly one reply tap. | PROPOSED_FOR_INDEPENDENT_AUDIT |
| W03-A07 | S2 | Fixed600s bound sessions, fresh HMAC plus key for API01 and protected data, no unbound compatibility path at cutover. API03 hash-only repeat204 cleanup remains available after trust/role loss; unknown results reconcile without new mutation. | PROPOSED_FOR_INDEPENDENT_AUDIT |
| W03-A08 | S1+S2 | One integrated proposal references reconciled S1 UX, S2 auth/threat profile, S4 presentation and complete S5 matrix. Own-code intention assumption and UX-SCOPE-01 remain precise independent-auditor decisions; implementation remains unauthorized. | PROPOSED_FOR_INDEPENDENT_AUDIT |

All8 choices now have concrete proposed values/flows in the integrated contract.
The10 documentary entry checks have evidence references in JSON and the integrated
report. Independent approval, finding resolution and explicit subsequent
implementation authorization remain separate gates. No LX/EN execution or product
acceptance is promoted by this completion.

## Reproduction / S5 result

```sh
python -m unittest discover -s tests -p test_wave03_qualification_matrix.py -v
```

Tests are SYNTHETIC_STRUCTURAL and read only docs/frozen register, with no fixtures,
credentials, endpoints, DB or native actions. They check exact25-task criteria/deps,
27 edges, complete LX/EN links, both recurring one-tap scopes, no acceptance promotion,
and Markdown/JSON agreement. Real native/model/PG/audit results remain unexecuted.
Final tested commit/TREE, actual test count and publication proof are in this chat's
handoff; a self-referential Git hash is not embedded into these documents.

## Chief integration: eligible proof-holder victims

EN03/04/05/06/11 and LX07 use eligible C/D victims for user scope and a current
ADMIN B victim for admin scope, with E on a separate attacker device/key. The
attacker presents the victim-signed proof; server identity therefore resolves to
the eligible victim. A simple denial for C/D lacking ADMIN is separate coverage
and cannot qualify admin-origin holder binding. No real B/E is fabricated and
all these executions remain NOT_RUN.
