# R1-06 — FUNCTIONAL_TEST

Task: R1-06-FUNCTIONAL-IMPLEMENTATION. Owner order: [OWNER_ORDER](OWNER_ORDER.md).
Permanent behavior contract: [contract](../../engineering/FUNCTIONAL_LEVEL_BEHAVIOR_CONTRACT.md).

Status: IMPLEMENTED_PENDING_RUNTIME_DEMONSTRATION_AND_FINAL_CI. Achieved level: null; independent audits and authorized merge remain required.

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
- New Mini App browser suite: **45 PASS**, synthetic HTTP/SDK fixtures at320 and1280px. Screenshots visually inspected at320px; no live-auth claim.
- Existing browser regressions after adapting obsolete library-placeholder selectors: inline launch231, shell153, wave04 Mini App517 assertions PASS. Existing four Node fixtures PASS; financial/referral assertions retained.
- Cloud S3 source checks31+5 and45 overlap local checks and are not added into a fictitious total.

Migration068 does not update rows, grant access, bootstrap roles or change session/financial contracts. Worker cleanup retains metadata and clears expired image bytes. Existing music-pilot ledger credit is an administrator test grant; its captured amount remains separate from common wallet allocations.

Deployment must precheck backup/build disk, preserve environment bytes, take a private DB backup and compare all84 non-migration table rowsets; only migration068 may be added to the existing migration log. Runtime and demonstration evidence will be recorded here after actual execution.

## Boundaries and prior checkpoint

No real payment/paid generation, new admission, mobile-account request, custom enrollment, full R1-16/17 studios, STANDARD or HIGH_PRODUCTION. Previous25 task entries/dependencies and all historical acceptance counters remain unchanged; R1-06 has its own five-child namespace in the existing register. LX07, EC03/EC06 and the independent ordinary-user pair remain open. No claim that HTTP/PG/synthetic browser results are native, or that product FUNCTIONAL_TEST is achieved.

S1/S4 Cloud startup failed/stopped before code; S2 returned environment-blocked without code. S3 delivered Telegram and Mini App code, including guarded quote adapter; local chief completed shared kernel/server/settlement integration. All five streams IDLE; subagents0; DeepSeek IDLE.
