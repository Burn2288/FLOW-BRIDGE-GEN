# [Burn2288 #8 | MASTER #25 | AD-02] — WAVE04 S4 Mini App — FUNCTIONAL_TEST

S4 independent functional scope completed; native/overall R1 closure is not claimed.
BASE HEAD `e8251403cce7d377638a00a2b7d739ae0cda052b`, TREE
`04472b41f9cb26eeb30ba3f0639dd13b98863576`; fetched remote matched exactly.
Branch `work/burn2288/r1-wave04-s4`; previous branches preserved.
Direct owner WAVE04 instruction authorizes this small user UI fix and focused tests,
superseding AGENTS' earlier analytical stop. AGENTS, minimal remaining work,
scope TASKLIST/FUNCTIONAL_TEST_SCOPE_MATRIX and frozen OWNER_REQUIREMENTS/ACCEPTANCE
were read. No pending auth/enrollment implementation is undertaken.

## Actual defect and minimal fix

`miniapp/frontend/app.js:renderCatalogue/filterStudios` gives unavailable-provider
notices no operation/category. Previously choosing any specific studio hid those
notices as nonmatching rows, then displayed “В этой студии пока нет доступных
моделей”. Thus known catalogue unavailability was presented as an empty result.

New focused browser suite reproduced this against unchanged BASE: assertion
`unavailable remains visible images.generate` failed. The fix marks availability
notices explicitly and preserves them across studio filters. Genuine model rows
still filter by their existing operation; true empty results still show empty.
Because the backend availability flag has no studio attribution, the UI does not
invent a category-specific provider status. Unknown catalogue availability is
kept visible rather than interpreted as confirmed absence of models.

This changes only user presentation. No new studio/generation, future function,
API, backend state, transport, auth policy or mutation is introduced.

## Mandatory current surfaces and evidence

| Requirement | Executed verification / limit |
|---|---|
| R1-07.01 shared design and honest states | Real existing assets/CSS loaded by synthetic browser. Existing full shell suite exercises both entry points, tokens, focus, dialogs and disabled future sections. New suite separates ready, empty and provider-unavailable instead of false empty |
| R1-07.02 separate surfaces | Existing user/admin suites execute each origin separately. No admin/frontend/backend edits in this branch; no production/native session proof inferred from fixtures |
| R1-07.03 admin home | Existing tests verify shell and unavailable/disabled states. Subtitle mismatch below remains for chief serialization after S1; no dashboard/future admin sections implemented |
| R1-07.04 user navigation | Five top-level cards; studio→catalogue→each of four operation filters; studio→library. Correct filtered fixture rows, empty library, parent Back and home Back visibility checked without generation/mutation |
| R1-07.05 responsive/focus/Back | New user suite sweeps 320/360/390/430/1280 CSS px across ready/empty/unavailable and five top-level screens. Visible heading receives focus; no horizontal overflow; Back adapter returns parent. Existing WAVE02 suite covers both shells/dynamic safe-area adapters/dialog cancellation/focus |
| Current failure/loading/return states | Deferred catalogue keeps selector disabled until ready; 503 gives error/retry; retry reload remains honest; 401 clears saved user session and instructs reopen; missing SDK never shows ready. Peripheral existing routes use controlled503 fixtures, without inventing future service behavior |

Four category filter values demonstrate navigation through the current catalogue,
not full R1-17 studio forms/quote/job/result acceptance. Existing five admin sections
include four intentionally disabled future sections; no fake statistics are added.
Empty, unavailable and loading are not counted as a completed backend function.

## Exact admin subtitle substitution for chief (S1 owns admin files)

File: `miniapp/frontend/admin.html`, existing home lead paragraph, **one occurrence**.
After S1 integration replace exactly:

```html
<p class="lead">Управление и доступ</p>
```

with:

```html
<p class="lead">Управление и аналитика</p>
```

Authority: frozen PR118 `71098478c252841f37e304ebec866be21c4eb4df`,
`docs/planning/ftl1-manual-acceptance-r1/sources/OWNER_REQUIREMENTS.md` §4.0.
This is a serialized text substitution only, not a claim analytics is implemented.
Do not overwrite S1's entire one-line HTML or its ongoing roster changes. This branch
does **not** modify admin.html/admin.js/backend, even for this known correction.

## Commands and observed results

```sh
node miniapp/frontend/tests/wave04-miniapp.spec.cjs
node miniapp/frontend/tests/shell.spec.cjs
node miniapp/frontend/tests/wave02.spec.cjs
git diff --check
```

- New focused suite: **516 assertions PASS** after fix; original BASE fails the
  targeted unavailable/filter assertion. Every browser request intercepted,
  synthetic SDK/auth/data only, no non-session API mutations during navigation.
- Existing full shell suite: **153 assertions PASS**, including synthetic admin
  CRUD review/conflict/unknown/API139. S1's later changes are not in this result.
- Existing WAVE02 suite: **92 checks PASS**, both shells and safe-area/Back/focus.
- Diff whitespace PASS. No PG/full CI/infrastructure/native checks rerun: changed
  behavior is a browser presentation filter, backend contract unchanged.

Classification **SYNTHETIC_BROWSER_CURRENT_SHELL_NOT_NATIVE_NOT_BACKEND_PROOF**.
Tests run against the exact source content committed on this branch; final HEAD/TREE
and verified remote publication are reported after commit in the existing chat.
No production auth/store/identity, actual Telegram SDK or live financial operation
was used. Tests have no private IDs or credentials; all fixture values are synthetic.

## Changed files, dependencies and handoff

Only `miniapp/frontend/app.js`, new `miniapp/frontend/tests/wave04-miniapp.spec.cjs`
and this report changed. Chief can integrate the user filter/test independently of
S1 admin work; then apply the exact subtitle substitution and rerun applicable
integration checks. Shared workflows/register/tasklist/deploy are chief-owned.
Prepared enrollment component, auth protocol, frozen/main/runtime unchanged;
research expiry not renewed. No future Roadmap functions, DeepSeek, new PR,
subagents, new AI sessions/chats or cross-chat tool messages.

Remaining: ordinary supported launch/EC03/EC06 disposition and permitted real
actors/client qualification; native safe-area/Back/focus evidence; S1's mandatory
roster work and serialized subtitle. Synthetic SDK success is not native support.
Counts remain code22/25, strict10/25, native0/12, EC documentary5/7, EC closed0/7;
25 criteria/27 dependencies and achieved_level are not changed. S4's scoped work is
complete, not a claim that the externally blocked overall implementation is100%.
