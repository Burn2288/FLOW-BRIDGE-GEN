# R1-IMPLEMENTATION-01-CORRECTION-R1 — инженерная коррекция

Статус: **IMPLEMENTED_PENDING_TEST** до интеграции и exact-head CI. I01-D09 пока не объявлен закрытым. Это самопроверка исполнителей, не независимый аудит. Основание — [полное распоряжение](../sources/OWNER_CORRECTION_R1_ORDER.txt), SHA-256 `50f855cbabc6588a4a81f0ae971c16fdd55b5c6debd28d61a21f6872b42f7311`.

Baseline HEAD `87a40548ad196b32c74ae7d2f95f523c61d3280a`, TREE `6becb569bac8197bb8d88ec06236ccc135feb550`. Продолжение ветки dev/r1-implementation-01 в существующем [Draft PR119](https://github.com/Burn2288/FLOW-BRIDGE-GEN/pull/119). Main при старте: `2f57ef221f765a61ee13f725582d05451b282b1a`, TREE `022df97bd738a50597f156d227d815de3ee617fc`; frozen PR118 HEAD `71098478c252841f37e304ebec866be21c4eb4df`, TREE `feff76b8e7c669d04efc58c74d519af505c9b208` подтверждены через GitHub. Дальнейшие HEAD/TREE/CI фиксируются в PR metadata без самоссылочного SHA в Git.

## Координация и границы

| Поток | Единственный writer / состав | Проверяемый результат |
|---|---|---|
| S1 Auth | i1_auth: NATIVE_LAUNCH_REQUEST.md; ROOT | Канонические A/B/C/D/E,LX01–12 NOT_RUN,13 synthetic session/HTTP checks |
| S2 Authority/admission | i1_authority: отдельный worktree r1-correction-authority; r1_access.py,admin_authority.py,admission_store.py,r1_runtime_acl.py,067,newAPI139tests | BC02 API06/API139,immutable original Member,dependentMembershipreplay,currentguards/ACL/upgrade |
| S3 Telegram | i1_telegram: отдельный новый test_r1_correction_telegram.py вROOT | Pendingfirstlogin/revoke,старыеcallbacks/sessions,restart/import,историябезизменений |
| S4 Frontend | i1_frontend: отдельный worktree r1-correction-frontend; admin.js,дваbrowserharness | Pendingreview→API139→server-confirmedrevoked; activeAPI06; protected/error/unknownstates |
| S5 Integration | root: OpenAPI,контрактное дополнение,CI,старыйupgradefixture,отчёт/реестр/evidence; единственный интегратор | Один кандидат,полные exact-head checks,пересчёт25критериев только после evidence |

Общий исходный SHA87a4054; sharedfiles не редактировались конкурирующими writers. Зарезервирована только `067_r1_authority_member_receipts.sql`. Принятые065/066 и исторические001–064 не переписываются. [114 baselineSHA256](CORRECTION_BASELINE_SHA256SUMS) сохраняют исходные112 immutablefiles+обе принятые R1миграции.

## Контрактная коррекция

[API139 v1.0 / BC02 / DM06 / DM07 / A04,A07,A08 / acceptance](API139_V1.md). API06 UUID route сохранён; pending без user UUID использует выделенныйAPI139 с canonicalTelegramID. Один предметный сервис,нет phantom users/кошельков/второйauthority. API01–API138,26 основных задач,130подзадач иDAGнеперенумерованы.

Сопутствующие подтверждённые дефекты: исходный Member/Membership раньше строился из сегодняшнего roster,expected_revision не входил в проверку старого ключа. Новые receipts хранят исходныйDTO и fingerprint; currentactorпроверяется доreplay. Crossroute/API06–139 replay не создаёт второеизменение/audit. Повтор послеfirstlogin/regrant возвращаетстарый user_id/state/revision,не текущийroster.

Старые pre067receipts не содержат исходныйDTO/expected_revision. Они сохраняются безbackfill; такой key failclosed503AUTHORITY_UNAVAILABLE без новоймутации. Это явная граница будущегоupgrade/reconciliation,неPASSисторическоговосстановления. РеальногоR1cutover/VDSопераций здесьнебыло. Наличие такихключейвбудущейцелевойБДпроверяетсядоcutover; неизвестныйисходнеразрешаетслепойповторпобочногоэффекта.

## Проверки и состояние приёмки

Итоговые счётчики,25строк,пересчёт S1–S5 иссылкиexact-headCI добавляются после интеграции. Неуспешные промежуточныепроверки сохраняются; онинеобъявляютсяPASS. Полнаяреализацияпервогопакета не повторяется; выполняется точечнаякоррекция и применимаярегрессия. Nativeне запускается.

## Внешние условия

Все F04-EXT-01–12 сохранены. Immediate gate EXT08/EXT10 иR1-02.01/.02/.05: отдельноеявноеразрешениена LX01–LX12,согласованнаясреда/HTTPSorigins/приватныеaccountsA–E/actualclientsversions. [Исправленный запрос](../NATIVE_LAUNCH_REQUEST.md) использует AGlobal_admin,BADMIN,C/Dдватестировщика,Eнедопущенный; фактическиеID/версии/доступы невыдуманы. ПодготовленныйHTTP/browserharness неявляется nativeevidence.

Actualowner/approvedroster/ключи/FX/targets/placement+recovery/VDS/DNS/HTTPS/cutoverlineage остаются необходимымина соответствующихэтапах,не запрашиваются все секретызаранее. Безопаснаяпередача приватныхвходов — согласованныйприватныйканал/непосредственнаязащищённаяконфигурация; вGitHubтолькоaliases иredactedevidence.

MERGE_AUTHORIZED=NO;VDS_MODIFICATION_AUTHORIZED=NO;LAUNCH_EXPERIMENT_AUTHORIZED=NO;STANDARD_AUTHORIZED=NO;HIGH_PRODUCTION_AUTHORIZED=NO. Historical81/81 иcompleted_level/main неизменны. R1-06/R1-08/следующиепакеты не начинаются. После передачи остановиться.
