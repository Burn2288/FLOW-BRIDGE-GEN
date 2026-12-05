/* Real SDK observer. No identity from URL/initDataUnsafe, no session exchange. */
(async () => {
  const status = document.querySelector('#probe-status');
  const output = document.querySelector('#probe-result');
  const tg = window.Telegram?.WebApp;
  tg?.ready();
  const probeCase = new URLSearchParams(location.search).get('case');
  const allowed = ['reply-user', 'reply-admin', 'inline-user', 'inline-admin'];
  if (!allowed.includes(probeCase)) {
    status.textContent = 'Неизвестный сценарий проверки.';
    return;
  }
  try {
    const response = await fetch('/api/v1/native/launch-probe', {
      method: 'POST', headers: {'Content-Type': 'application/json'},
      body: JSON.stringify({case: probeCase, init_data: tg?.initData || '',
        platform: tg?.platform || '', sdk_version: tg?.version || ''}),
    });
    const result = await response.json();
    output.textContent = JSON.stringify(result, null, 2);
    status.textContent = response.ok ? 'Наблюдение записано. Это не авторизация.' : 'Proof отклонён. Вход не выполнен.';
  } catch {
    status.textContent = 'Не удалось получить серверный результат. Вход не выполнен.';
  }
})();
