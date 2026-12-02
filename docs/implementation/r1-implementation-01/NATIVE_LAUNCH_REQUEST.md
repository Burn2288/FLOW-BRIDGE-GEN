# Запрос главному аудитору: LX01–LX12, не разрешение исполнения

Состояние PREPARED_NOT_RUN; LAUNCH_EXPERIMENT_AUTHORIZED=NO. Блокируются R1-02.01/.02/.05 и зависимая финальная приёмка R1-02.03/.04,R1-05,R1-07. Продолжена независимая auth/authority/admission/UI работа; итоговый кандидат и доказательства передаются вPR119.

Просится отдельное явное разрешение владельца на минимальный LX01–LX12 по принятому [протоколу](../../planning/ftl1-manual-acceptance-r1/LAUNCH_EXPERIMENT.md), **только после** согласования нижеследующего. Отсутствующие значения не заполнены выдуманными IDs/версиями.

| Вход/действие | Конкретная граница и критерий |
|---|---|
| Кандидат | ExactHEAD/TREE инженерногоPR119, зафиксированные в его итоговом отчёте; не менять во время прогона |
| Среда | Изолированный тестовый bot/backend/disposablePG, два HTTPS origin flowgen.jcmir.ru/admin.flowgen.jcmir.ru либо отдельно явно согласованные test origins; подтверждение фактического DNS/HTTPS и hosted revision до запуска |
| Accounts | Приватно согласованные A protectedGlobalAdmin,B ordinaryADMIN,C tester,D denied,E stranger; фактическиеTelegramIDs/roster/credentials отсутствуют, вGit толькоaliases |
| Устройства | Реальные Android+Desktop Telegram с точными app/OS версиями; iOS если включён в согласованный обязательный набор. Сейчас device/version inventory NOT_PROVIDED |
| Разрешаемые операции | Reply taps поПриложение/Админ панель; bounded signed proof exchange; consent; expiry/logout/replay/forwardedURL/cross-origin negatives; disposable role/admission revoke и повтор старыхcallback/session |
| Измеряемый успех | Ровно один reply tap, verified identity и правильная поверхность/scope; нет обязательного/start или/miniapp; forwardedURL/unsignedID/replay/stale role не авторизуют |
| Evidence | LX01–12 отдельно PASS/FAIL/BLOCKED, exactcandidate/clientversion/correlationID, редактированные UI/HTTP/DB outcomes; не сохранять raw initData/bearer/keys/private IDs |
| Запрещено | ИзменятьVDS/DNS/Cloudflare/BotFather без отдельной команды, реальныеpayments/paidgeneration/broadcast, merge, productiondata/migrations |
| Stop condition | Любой небезопасный/неподтверждённыйlaunchmode→остановка, фиксироватьgate; не подменять вторымкликом/URLbearer/fixtures |

Безопасная передача — приватный согласованный канал или непосредственная защищённая конфигурация; секреты вGitHub не требуются. Утверждённые два домена не доказывают техническую возможность reply-native identity. Этот запрос не меняет полномочия и не запускает эксперимент.
