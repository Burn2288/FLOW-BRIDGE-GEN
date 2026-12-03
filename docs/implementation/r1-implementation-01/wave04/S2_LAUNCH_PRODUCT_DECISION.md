# [Burn2288 #8 | MASTER #25 | AD-02] — S2 launch product decision — FUNCTIONAL_TEST

R1-FUNCTIONAL-CLOSURE-WAVE04. Status: PRODUCT_OPTIONS_FOR_OWNER; no implementation authorization or native acceptance supplied by this document.

Source HEAD `e8251403cce7d377638a00a2b7d739ae0cda052b`; TREE `04472b41f9cb26eeb30ba3f0639dd13b98863576`. Branch `work/burn2288/r1-wave04-s2`. Current direct WAVE04 assignment supersedes the earlier analytical stop for this product-option deliverable only. No protocol or enrollment/device framework is designed here; EC03/EC06 review is not retried.

## Binding product requirement and existing evidence

- `docs/planning/ftl1-manual-acceptance-r1/sources/OWNER_REQUIREMENTS.md`, §2: ordinary USER and ADMIN must reach their authorized respective panels from reply «Приложение» / «Админ панель» in one tap, without /miniapp, manual token or hidden second click. One bot/common database, separate origins and session scopes; current ADMIN authority remains required. If unsupported, present BLOCKED_PLATFORM_CONSTRAINT and owner options rather than silently changing the criterion.
- `docs/planning/ftl1-manual-acceptance-r1/ACCEPTANCE.md`, launch/LX acceptance, and `docs/implementation/r1-implementation-01/scope-realignment/MINIMAL_REMAINING_WORK.md`, points1/4: retain LX01–LX12 and Android/Desktop, iOS when available. Initial consent and recurring launch are distinct. Ordinary actors and required negative outcomes cannot be replaced by owner-only observations.
- `docs/implementation/r1-implementation-01/scope-realignment/TASKLIST.md`, R1-02.01–05, and `FUNCTIONAL_TEST_SCOPE_MATRIX.json`: launch remains blocked; 25 task IDs /27 dependencies persist. This document does not change the graph or counters.
- `docs/implementation/r1-implementation-01/scope-realignment/S2_SUPPORTED_LAUNCH_SCOPE.md`, documented platform boundary: historical protected-A Desktop observations after prior consent are partial evidence only. Ordinary ADMIN/USER coverage and mobile support remain UNKNOWN. Existing research is not a production login path.

## Current official source check — 2026-12-03

Official pages were retrieved through web search/open, without a browser session, client trial or native study:

| Source / exact section | Documented fact relevant to the product choice |
|---|---|
| [Telegram Mini Apps — Keyboard Button](https://core.telegram.org/bots/webapps#keyboard-button-mini-apps) | A web_app keyboard button opens a URL; sendData returns data through a service message. |
| [WebAppInitData](https://core.telegram.org/bots/webapps#webappinitdata) | The object is empty for keyboard-button and inline-mode launches. Inline mode is distinct from an inline keyboard button. |
| [Inline Button Mini Apps](https://core.telegram.org/bots/webapps#inline-button-mini-apps) | Inline web_app launch supplies basic user information and a query identifier. |
| [Menu Button](https://core.telegram.org/bots/webapps#launching-mini-apps-from-the-menu-button) | Menu launch works like inline-button launch; the bot can customize its label and URL globally or per user. |
| [Main Mini App](https://core.telegram.org/bots/webapps#launching-the-main-mini-app) | A profile Launch app button and startapp link are documented entry points. |

Source freshness does not establish our implementation/client compatibility or guarantee absence of Telegram consent prompts. No newly documented entry point is treated as proof of the frozen one-reply-tap combination. This is a launch-surface comparison, not a security-mechanism verdict.

## Simple options for ordinary USER and ADMIN

| Option | Visible USER/ADMIN path | Relation to frozen criterion | Product limitation / decision |
|---|---|---|---|
| A. Retain exact reply requirement | Keep separate reply entries as required; do not label an unauthorized shell as successful login | Preserves criterion; supported authorized combination remains unproven | Keep R1-02 blocked. This deliverable supplies no ordinary launch solution. Independent roster/UI work can continue. |
| B. Use two inline web_app entries in a bot message | «Приложение» and, for authorized ADMIN, «Админ панель» open their respective origins | Direct panel selection, but the controls are inline, not reply; Telegram prompts may add actions | Recommended smallest product exception if owner prioritizes a conventional Telegram entry. Requires explicit amendment of entry location, plus later implementation/qualification within authorized scope. No claim that this implementation exists. |
| C. Use the bot menu for one destination | Menu «Приложение» opens USER; ADMIN uses a separate inline «Админ панель» entry | Menu is not reply; it does not provide two simultaneous menu destinations | Optional convenience, less symmetric than B. Per-user menu customization does not grant ADMIN authority. Not the minimal default recommendation. |
| D. Reply text followed by an inline launch button | Reply «Приложение» / «Админ панель» requests a message, then user taps its launch button | At least two user actions; explicitly fails one-tap | Offer only if owner values keeping reply labels more than action count. Never hide the second tap or count it as enrollment once per device. |
| E. Profile/main-app or direct-link entry | USER opens from profile/link; ADMIN still needs an explicit appropriate destination | Different entry surface; not the two required reply buttons | Optional alternative, not needed for the minimal two-panel choice. Additional navigation/consent must be counted. |

B–E are product choices for documented Telegram entry surfaces, not approved bypasses or assertions of secure authentication. All retain backend identity checks, current role/admission, origin/scope separation and revocation requirements. Changing entry location alone proves none of those guarantees. No URL-token, manual-token, enrollment or device workaround is proposed.

## Minimal owner decision and honest UX

Recommendation: choose **B** if a small explicit product exception is acceptable: two clearly labelled inline entry buttons in the bot message, ADMIN visible only to eligible administrators; keep USER and ADMIN destinations separate. Keep first-use Telegram consent visible and count actual prompts. A later recurring-entry claim must name its surface: «one inline tap after prior consent», never «one reply tap». No mandatory /miniapp or manual token is introduced by this recommendation.

Suggested decision text for owner: “Allow inline web_app entries for ordinary USER/ADMIN instead of the frozen reply-button location; retain separate destinations, current permissions and all applicable launch acceptance. First-use Telegram consent is counted separately. Implementation and qualification require the existing authorized workflow.” This is proposed text, **not recorded approval**. Chief/auditor must record the explicit delta and affected R1-02/R1-05.04 acceptance mapping before claiming compliance; frozen files are not edited here and LX cases are not silently waived.

If owner retains the exact reply requirement, choose **A**: report **BLOCKED_PLATFORM_CONSTRAINT for the currently unproven ordinary combination**. The official keyboard limitation supports this blocker; it does not prove that every possible mechanism is impossible. No full correction-wave repeat, EC03/EC06 retry or replacement device framework follows from this decision. Independent S1/S3/S4 work remains independent.

Unsupported-client message proposal: «Этот способ входа пока не поддерживается в вашем клиенте Telegram. Доступ не открыт». Offer another route only after it is explicitly approved and supported; do not expose data or report a successful login. No automatic research-expiry extension, native rerun or assumption about Android/iOS versions.

## Verification and limits

Focused checks: exact source HEAD/TREE; 25 unique task IDs /27 dependency edges and baseline counters from the scope matrix; cited repository paths exist; only this document changed; git diff whitespace check. No code tests apply to this documentation-only change; no full CI, models or native study were run. Public official documentation is platform evidence, not client execution evidence.

Preserve code22/25, strict10/25, native0/12, EC documentary5/7 and closed0/7; achieved_level remains null. External platform block/UNKNOWN remain. No EC03/EC06 conclusion, no blocked implementation presented as complete. Main/frozen/runtime/auth protocol unchanged; no research renewal, paid/financial/mass operations, DeepSeek, subagents or new chats. Chief owns integration/deploy/register; this stream publishes only its own branch, without a new PR.
