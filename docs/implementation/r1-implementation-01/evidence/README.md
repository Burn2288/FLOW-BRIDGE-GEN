# Синтетические browser evidence — не native Telegram

Архив evidence исходного пакета до API139 (baseline87a4054). Изображения сохранены без замены. Актуальная коррекция и новые pending-revoke screenshots: [CORRECTION_R1_REPORT](../corrections/CORRECTION_R1_REPORT.md).

Все числовые IDs100/101/103 и отображённые значения — синтетические fixtures, не пользователи проекта. Скриншоты не содержат credentials/proofs. Native Telegram/one-click эксперимент NOT_RUN.

- `screenshots/user-*-synthetic-home.png`, `admin-*-synthetic-home.png`:320/360/390/430/1280CSSpx,85 scripted assertions с синтетическими responses.
- [Настоящий loopbackHTTP/PG, pending admin](screenshots/synthetic-real-http-pg-admin-pending.png).
- [Настоящий loopbackHTTP/PG, policy](screenshots/synthetic-real-http-pg-policy-success.png).
- [Настоящий loopbackHTTP/PG, stale409](screenshots/synthetic-real-http-pg-stale-error.png).
- [Редактированный результат15 HTTP/PG assertions](http-browser-result.json):толькоmethods/paths/statuses,безURLquery/proof/bearer.

Воспроизведение: `node miniapp/frontend/tests/shell.spec.cjs`; дляреальногоHTTP/PG сначала `python verification/r1_http_fixture.py` с exact disposable DSN guard,затем `node miniapp/frontend/tests/http-pg.spec.cjs`. При завершении SIGINT fixture удаляет только свой randomschema. CI workflow `r1-implementation-01.yml` повторяет обе проверки; pinned run/HEAD вPR119. Для исходного baseline этот artifact snapshot содержал тот же frontendcode. Исправленный frontend API139 подтверждается отдельными коррекционными screenshots и exact-head CI вPR119.
