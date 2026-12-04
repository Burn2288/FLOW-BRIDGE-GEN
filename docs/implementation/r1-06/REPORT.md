# R1-06 — FUNCTIONAL_TEST

Task: R1-06-FUNCTIONAL-IMPLEMENTATION. Owner order: [OWNER_ORDER](OWNER_ORDER.md).
Permanent behavior contract: [contract](../../engineering/FUNCTIONAL_LEVEL_BEHAVIOR_CONTRACT.md).

Implementation and Desktop demonstration complete. Final exact-result CI and READY/PARTIAL disposition are recorded in the R1-06 PR119 receipt. No final architectural/product acceptance is asserted. Achieved level: null; independent audits and authorized merge remain required.

BASE_HEAD `6755d91611ca614d1ccc64de57decdb97702e9ef`; BASE_TREE `edbcb6695b850bb071f504a0a563cf51271313f1`.
The final exact RESULT_HEAD/TREE and GitHub CI receipt will be attached to existing PR119 after publication, avoiding a self-referential commit hash.

| Child | Implemented behavior | Evidence |
| --- | --- | --- |
| R1-06.01 | Shared owned image/video/audio/music projection over existing records and media IDs; no new media store | Four-category disposable-PG/HTTP tests |
| R1-06.02 | At most five newest-first, stable ID tie-break, signed owner/category snapshot cursor; UI Back restores prior page | 0/1/5/6/10/11 per category, timestamp ties and concurrent insert; browser page/Back checks |
| R1-06.03 | 32 extended Unicode graphemes; actual historical settled amount/unit/funding; unknown differs from zero | Five Unicode fixtures; paid/grant/mixed/free/unknown settlement fixtures; tariff change independence |
| R1-06.04 | Full prompt/available parameters, owned preview/download, fresh repeat draft, separate explicit quote; view/repeat creates no job/reserve | Disposable-PG/HTTP ownership and side-effect assertions; synthetic Telegram and browser controls |
| R1-06.05 | Reads retained immutable settlement/funding records; missing legacy values remain unknown; expiry removes bytes while preserving metadata | Actual ledger/accounting fixtures and expiry cleanup test; migration068 only permits NULL image bytes |

## Verification completed before deployment

- `tests/test_r106_kernel.py`: **12 PASS**, real disposable PostgreSQL16.15 and HTTP; synthetic actors/media, no live provider call. Four parameterized category tests each exercise all six page boundaries. HTTP fresh-quote adapter positive test mocks the pricing bridge; it is not native/live generation evidence.
- `tests/test_r106_telegram_library.py tests/test_library_projection.py -k 'not http'`: **22 PASS,1 deselected**. Synthetic Telegram transport; not native Telegram evidence.
- `tests/test_openapi_viewer.py tests/test_library_projection.py`: **11 PASS**; legacy library and route/OpenAPI compatibility.
- New Mini App browser suite: **45 PASS**, synthetic HTTP/SDK fixtures at320 and1280px. Screenshots visually inspected at320 and1280px; no live-auth claim.
- Existing browser regressions after adapting obsolete library-placeholder selectors: inline launch231, shell153, wave04 Mini App517 assertions PASS. Existing four Node fixtures PASS; financial/referral assertions retained.
- Cloud S3 source checks31+5 and45 overlap local checks and are not added into a fictitious total.

Migration068 does not update rows, grant access, bootstrap roles or change session/financial contracts. Worker cleanup retains metadata and clears expired image bytes. Existing music-pilot ledger credit is an administrator test grant; its captured amount remains separate from common wallet allocations.

Deployment must precheck backup/build disk, preserve environment bytes, take a private DB backup and compare all84 non-migration table rowsets; only migration068 may be added to the existing migration log.

## Deployed runtime and demonstration

Runtime HEAD `30d0665b881f04512844c05cf48900c9968470f3`; TREE `946ec37f6604db040f2211c14656560a19c8292e`; image `sha256:efeeee596f8c7873057c47b2c18f31560460f97bd470cd8ed11016cc81b00ba1`. Attested2026-12-04T10:55:45Z: bot/worker/miniapp source hashes equal exact packaged source; all Running, restart count0. Later publication changes are documentation/register only.

Each build passed the4,294,967,296-byte resource guard: initial free5,679,853,568, compatibility build4,765,364,224, presentation build4,735,754,240, CSP build4,706,422,784, final capability build4,668,575,744. Environment bytes retained, no WAVE02 expiry renewal/bootstrap. First cutover stopped before migration because Compose run did not support `--no-build`; ERR trap restored old services. Helper corrected to existing image with `--pull never`; fresh uniquely named backup used. Initial successful cutover retained85 tables, all84 non-migration rowsets identical; existing migration checksums unchanged and only068 added. Subsequent corrections independently backed up and preserved all84 non-migration rowsets, migration068 verified with0 new migrations. Private backups retained. Only recreatable build cache and guarded unused intermediate9f8d303/3646938/e9c0f1c images were removed for space; current/original rollback images, DB, volumes and backups retained.

Permitted test data on the actual VDS: existing protected owner A, six `[ТЕСТ R1-06]` images and one each video/speech/music. Media generated locally without providers; music uses an explicitly synthetic provider, no settlement. No new identities, admission, authority, wallet, allocations or accounting changes (aggregate equality checked in the fixture transaction). All categories/card/result bytes/repeat and image second page passed against actual deployed PostgreSQL and Service. Historical cost correctly remains unknown for these unsettled fixtures, even for the music fixture's nominal quote. Existing settled prices/funding are covered by the disposable-PG financial fixtures above. Generation and payments flags remain false. These direct Service/operator observations are not native/SDK or transport-permission evidence. Existing music-pilot capabilities still govern real user file access; a synthetic provider fixture does not obtain a pilot capability.

Desktop native observation on existing A,2026-12-04T10:17–10:27Z, runtime3646938: Studio→My Library→four categories; actual labeled rows visible in image/video/audio/music. Photo pages5+1, full card/prompt/unknown historical price, Open delivered the actual320×180 test image; Download delivered `test.png`616 bytes. Repeat opened a new draft without generation; explicit Recalculate correctly denied the unsupported synthetic model and retained the draft. Back returned through the card to the same photo page2 with the same single work. Geometry was restored manually by owner before these observations. Initial `/menu` diagnostics reused only the owner's existing plain navigation event; no proof/token/payload was exported. They are diagnostic replays, not native evidence. Genuine later button actions above supply native R1-06 observations; no earlier LX/native counter is changed. Full positive live provider generation remains forbidden/NOT_RUN.

Native inspection exposed an unnecessarily technical model dictionary. Final code displays its title and presents prompt/parameters in the draft; canonical full draft remains available as a file when long. Focused Telegram suite16 PASS; following final text change, relevant page/draft cases7 PASS,9 deselected. These are overlapping checks, not additive totals.

Initial candidate2f5e837 CI exposed legacy download filename/404 compatibility, loss of a visible path to retained job history and an upgrade fixture that excluded only067. Fixed production behavior preserves `darkflow.*` and ordinary404 for corrupt/missing legacy media; Studio retains “Задания и история”. The upgrade assertion still compares all pre067 hashes exactly and explicitly permits only067/068; authority/replay assertions retained. Final exact-result CI must confirm the corrected source; failures are not relabeled PASS.

Native Mini App on final-core runtimee9c0f1c: ordinary inline launch→Connected→Studio→My Works→four categories→five owned photo entries→full card→new draft with the exact source prompt and available JSON parameters→Back through the card to the same page1. No SDK proof was extracted. Its real CSP blocked newly introduced inline style attributes, exposing a horizontal overflow in parameters. Those three styles were moved into the existing external CSS; security headers unchanged. The browser suite now applies `style-src 'self'` and checks card overflow/newline preservation: **47 PASS** (supersedes45, overlapping). Post-fix native inline launch and the full card were observed on34c19a7 at2026-12-04T10:37–10:38Z: parameters and prompt wrap, newlines retained, no horizontal document scrollbar. Actual available Open/Download/Repeat controls remain visible.

Post-native server/PG comparison against the final pre-cutover backup: all16 selected finance/authority/work table rowsets unchanged, including quotes/jobs/dispatch; no generation/charge/automatic quote occurred. Read-only health2026-12-04T10:39:06Z: DB/bot/worker healthy, miniapp Running, PostgreSQL not in recovery. Build cache cleared;3.6GiB free. A future build must again meet the4GiB minimum guard; no current/rollback image or data was sacrificed to claim headroom.

Disposable fixture DB/container/volume removed only after task labels matched; exact task-owned SSH tunnel stopped. All114 protected canonical blobs and previous25 task entries are unchanged. Final required CI is checked on the published result; old baseline CI102/102 is not claimed for this new result.


## Boundaries and prior checkpoint

No real payment/paid generation, new admission, mobile-account request, custom enrollment, full R1-16/17 studios, STANDARD or HIGH_PRODUCTION. Previous25 task entries/dependencies and all historical acceptance counters remain unchanged; R1-06 has its own five-child namespace in the existing register. LX07, EC03/EC06 and the independent ordinary-user pair remain open. No claim that HTTP/PG/synthetic browser results are native, or that product FUNCTIONAL_TEST is achieved.

S1/S4 Cloud startup failed/stopped before code; S2 returned environment-blocked without code. S3 delivered Telegram and Mini App code, including guarded quote adapter; local chief completed shared kernel/server/settlement integration. All five streams IDLE; subagents0; DeepSeek IDLE.

## Final music-capability correction

Candidate8c770e4 passed other checks but its two HTTPS preflight jobs exposed a real regression: new music file handling omitted the established process-bound pilot capability. The original expiry denial assertion was retained. Corrected HTTP byte reads require the existing clodex music capability; unsupported registered-provider HTTP access remains closed. New owned list/card metadata honestly marks inaccessible bytes `restricted` with no download path; history and draft remain available. Telegram reads reuse the existing clodex/registered-pilot owner+current-admin checks, including direct stale/forged download actions. No new proof/session/authority mechanism was introduced.

The existing HTTPS journey now also checks new list/card restriction after genuine disposable-pilot proof expiry, retaining its original denial/restoration, financial equality and single-generation assertions. Positive four-category Telegram fixture explicitly provides the pre-existing music capability; a new negative case confirms ownership alone cannot deliver bytes. Final focused Telegram/OpenAPI run: **21 PASS** (17 transport+4 OpenAPI, overlaps earlier counts). No original guard/assertion was removed to obtain a pass. These changes do not resolve LX07/EC03/EC06 or promote historical acceptance counters.

Final native USER Mini App on30d0665 during2026-12-04T10:57:08Z–11:00:02Z: fresh inline entry Connected; the synthetic non-pilot music card retains history/full prompt/Repeat while Open and Download are disabled. This is a real UI observation for a non-admitted synthetic provider, not a native pilot-proof expiry test. An older USER session naturally expired and cleared private controls; only ordinary fresh inline entry was used, no lifetime extension. Final health11:00:02Z: DB/bot/worker healthy, miniapp Running;3.6GiB free after build-cache cleanup. Final publication changes documentation/register only.
