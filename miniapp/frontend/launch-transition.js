/* Synthetic tests do not qualify native one-click behavior. No authentication here. */
(() => {
  'use strict';
  const guard = '__flowBridgeResearchTransitionStarted';
  if (window[guard]) return;
  window[guard] = true;
  const status = document.getElementById('transition-status');
  const say = message => { status.textContent = message; };
  const origins = {user: 'https://flowgen.jcmir.ru', admin: 'https://admin.flowgen.jcmir.ru'};
  const match = /^\/_native\/transition\/(user|admin)$/.exec(location.pathname);
  // Telegram owns its launch fragment. Do not read or forward it as input.
  if (!match || location.search || location.origin !== origins[match[1]]) {
    say('Переход остановлен: неподдерживаемый адрес исследования.');
    return;
  }
  const scope = match[1];
  const sdk = window.Telegram?.WebApp;
  if (typeof sdk?.openTelegramLink !== 'function') {
    say('Переход остановлен: Telegram SDK недоступен. Вход не выполнен.');
    return;
  }
  void (async () => {
    try {
      const started = performance.now();
      const response = await fetch(location.pathname + '/config', {
        method: 'GET', credentials: 'omit', cache: 'no-store', redirect: 'error',
        signal: AbortSignal.timeout(5000),
      });
      if (!response.ok) throw Error('research gate');
      const config = await response.json();
      if (!config || Object.keys(config).sort().join(',') !== 'destination,origin,scope,valid_for_ms'
          || config.scope !== scope || config.origin !== location.origin
          || typeof config.destination !== 'string'
          || /\s/.test(config.destination)
          || !/^https:\/\/t\.me\/[A-Za-z][A-Za-z0-9_]{4,31}\/[A-Za-z][A-Za-z0-9_]{0,63}$/.test(config.destination)
          || !Number.isInteger(config.valid_for_ms) || config.valid_for_ms > 86400000
          || config.valid_for_ms <= performance.now() - started) throw Error('research config');
      // Exactly one attempt per document, even if the script is evaluated twice.
      sdk.openTelegramLink(config.destination);
      say('Одна попытка перехода отправлена Telegram. Вход и отсутствие второго действия не подтверждены.');
      // Dispatch is not target-open/authentication evidence. Close only this source
      // WebView, once; allow the SDK event to leave before requesting cleanup.
      if (typeof sdk.close === 'function') {
        setTimeout(() => {
          if (config.valid_for_ms <= performance.now() - started) return;
          try { sdk.close(); } catch {
            say('Переход отправлен Telegram. Исходное окно не закрыто. Вход не подтверждён.');
          }
        }, 250);
      }
    } catch {
      say('Исследовательский переход остановлен: окно истекло, SDK или конфигурация недоступны. Вход не выполнен.');
    }
  })();
})();
