/* R1-24: User Account Summary (U20), Wallet History (U24), Operation Detail (U25),
 * Profile Metadata (U26), Unavailable Screen (U35), Information / Legal / Help (U36-U38).
 */
'use strict';
(() => {
  const ACCOUNT_DENIED_CODES = new Set([
    'AUTH_REQUIRED',
    'SESSION_EXPIRED',
    'ADMISSION_DENIED',
    'ADMISSION_REVOKED',
    'CONSENT_REQUIRED',
  ]);

  const KIND_LABELS = {
    paid: 'Пополнение',
    manual_credit: 'Ручное промо-начисление',
    referral_reward: 'Реферальное вознаграждение',
    referral_topup_reward: 'Реферальное вознаграждение (V2)',
    referral_reversal: 'Реферальное сторно',
    referral_topup_reversal: 'Реферальное сторно (V2)',
    referral_debt_repay: 'Погашение реферального долга',
    referral_topup_debt_repay: 'Погашение реферального долга (V2)',
    demo_grant: 'Демо-грант',
    task_reserve: 'Резерв задания',
    task_capture: 'Списание задания',
    task_release: 'Возврат резерва',
    task_refund: 'Возврат по заданию',
  };

  const LEGAL_TITLES = {
    terms: 'Пользовательское соглашение',
    privacy: 'Политика конфиденциальности',
  };

  const UNAVAILABLE_MESSAGES = {
    ADMISSION_DENIED: 'Доступ к этой операции временно ограничен.',
    ADMISSION_REVOKED: 'Допуск к аккаунту отозван. Проверьте статус в боте.',
    CONSENT_REQUIRED: 'Необходимо ознакомиться с актуальными документами и принять согласие.',
    SESSION_EXPIRED: 'Сессия истекла. Откройте приложение заново из Telegram.',
    AUTH_REQUIRED: 'Требуется вход через бота Telegram.',
    STUDIO_DISABLED: 'Студия временно отключена администратором.',
    MODEL_DISABLED: 'Выбранная модель временно отключена.',
    GATEWAY_DISABLED: 'Способ пополнения временно отключён.',
    DISPATCH_UNAVAILABLE: 'Отправка задания сейчас недоступна. Повторное подтверждение не выполнялось.',
    DISPATCH_UNCERTAIN: 'Исход запуска уточняется сервером. Не повторяйте операцию автоматически.',
    REPORT_BANNED: 'Создание новых обращений временно ограничено.',
  };

  const DEFAULT_UNIT = 'darkflow_token';
  const HISTORY_PAGE_SIZE = 10;

  let cfg = {
    request: null,
    getToken: null,
    isAuthenticated: null,
    navigate: null,
    selectPanel: null,
    offerConsent: null,
    clearAccess: null,
    applyTheme: null,
    getTheme: null,
    showError: null,
  };

  let accessSeq = 0;
  let accountSeq = 0;
  let historySeq = 0;
  let detailSeq = 0;
  let legalSeq = 0;
  let helpSeq = 0;

  let lastWallet = null;
  let walletFailed = false;
  let lastProfile = null;
  let profileFailed = false;
  let currentTheme = 'dark';

  let historyState = createInitialHistoryState();
  let currentDetailId = null;
  let currentLegalKind = 'terms';
  let legalSource = 'information';
  let unavailableState = null;

  function createInitialHistoryState() {
    return {
      mode: '',
      kind: '',
      cursor: null,
      cursorStack: [],
      items: [],
      nextCursor: null,
      hasMore: false,
      loaded: false,
    };
  }

  const el = id => document.getElementById(id);

  function node(tag, text, className) {
    const elNode = document.createElement(tag);
    if (text !== undefined && text !== null) elNode.textContent = String(text);
    if (className) elNode.className = className;
    return elNode;
  }

  function readToken() {
    if (typeof cfg.getToken === 'function') return cfg.getToken();
    const h = window.__r122UserHost;
    if (h && typeof h.getToken === 'function') return h.getToken();
    try {
      const saved = JSON.parse(sessionStorage.getItem('miniapp.user.session') || 'null');
      return saved?.token || null;
    } catch {
      return null;
    }
  }

  function isAuthed() {
    if (typeof cfg.isAuthenticated === 'function') return cfg.isAuthenticated();
    const h = window.__r122UserHost;
    if (h && typeof h.isAuthenticated === 'function') return h.isAuthenticated();
    return Boolean(readToken());
  }

  function safeErrorCode(error) {
    const raw = error?.code ? String(error.code).trim() : '';
    if (raw && /^[A-Z0-9_.:-]+$/i.test(raw)) return raw;
    if (error?.status) return `HTTP_${error.status}`;
    if (error?.networkError) return 'NETWORK_ERROR';
    return 'OPERATION_UNAVAILABLE';
  }

  function formatSignedValue(raw) {
    if (raw === null || raw === undefined || raw === '') return null;
    const str = String(raw).trim();
    if (/^[+-]?\d+$/.test(str)) {
      if (str.startsWith('+') || str.startsWith('-')) return str;
      try {
        const val = BigInt(str);
        return val > 0n ? `+${str}` : str;
      } catch {
        return str;
      }
    }
    return str;
  }

  function formatKindLabel(kind) {
    if (!kind) return 'Операция';
    if (KIND_LABELS[kind]) return `${KIND_LABELS[kind]} (${kind})`;
    if (String(kind).startsWith('task_')) return `Операция задания (${kind})`;
    return String(kind);
  }

  function formatTimestamp(ts) {
    if (!ts) return '';
    const d = new Date(ts);
    if (Number.isNaN(d.getTime())) return String(ts);
    return d.toLocaleString('ru-RU');
  }

  async function apiFetchJson(path, { allowPublic = false } = {}) {
    if (!allowPublic && !isAuthed()) {
      throw Object.assign(Error('Откройте приложение заново из Telegram.'), { status: 401, code: 'AUTH_REQUIRED' });
    }
    const seqAtStart = accessSeq;
    const tok = readToken();
    const headers = {
      'X-Contract-Version': 'r1',
      'X-Request-ID': (typeof crypto !== 'undefined' && typeof crypto.randomUUID === 'function')
        ? crypto.randomUUID()
        : String(Date.now()),
      ...(!allowPublic && tok ? { Authorization: 'Bearer ' + tok } : {}),
    };
    let response;
    try {
      response = await fetch(path, { method: 'GET', headers });
    } catch (error) {
      if (!(error instanceof TypeError)) throw error;
      throw Object.assign(Error('Нет связи с сервером. Проверьте подключение.'), { networkError: true, code: 'NETWORK_ERROR' });
    }
    if (!allowPublic && seqAtStart !== accessSeq) {
      throw Object.assign(Error('Сессия сброшена.'), { status: 401, code: 'SESSION_EXPIRED' });
    }
    const raw = await response.text();
    if (!allowPublic && seqAtStart !== accessSeq) {
      throw Object.assign(Error('Сессия сброшена.'), { status: 401, code: 'SESSION_EXPIRED' });
    }
    let body = null;
    if (raw) {
      try { body = JSON.parse(raw); } catch { body = null; }
    }
    if (response.status === 428) {
      let docs = body?.data ?? body;
      if (!docs?.documents) {
        const res = await fetch('/api/v1/legal');
        if (!res.ok) throw Error('Актуальные документы недоступны.');
        const val = await res.json();
        docs = val.data ?? val;
      }
      const offer = cfg.offerConsent || window.__r122UserHost?.offerConsent;
      offer?.(docs);
      throw Object.assign(Error('Прочитайте документы и подтвердите согласие.'), { status: 428, code: 'CONSENT_REQUIRED', documents: docs });
    }
    const code = body?.error?.code ?? body?.code ?? (raw && /^[A-Z0-9_]+$/.test(raw.trim()) ? raw.trim() : undefined);
    if (!allowPublic && (response.status === 401 || (response.status === 403 && ACCOUNT_DENIED_CODES.has(code)))) {
      const err = Object.assign(Error(response.status === 401
        ? 'Откройте приложение заново из Telegram.'
        : 'Откройте бот и проверьте доступ к аккаунту.'), { status: response.status, code: code || (response.status === 401 ? 'AUTH_REQUIRED' : 'ADMISSION_DENIED') });
      const clearFn = cfg.clearAccess || window.__r122UserHost?.clearAccess;
      clearFn?.(err);
      throw err;
    }
    if (!response.ok) {
      const msg = body?.error?.message ?? body?.message ?? 'Не удалось загрузить';
      throw Object.assign(Error(msg), { status: response.status, code: code || `HTTP_${response.status}` });
    }
    return body?.data ?? body;
  }

  function renderHomeWallet() {
    const box = el('r124-home-wallet');
    if (!box) return;
    if (!isAuthed() && !walletFailed) {
      box.replaceChildren();
      box.hidden = true;
      return;
    }
    box.replaceChildren();
    if (walletFailed || !lastWallet || lastWallet.available === undefined || lastWallet.available === null) {
      if (!walletFailed && !lastWallet) {
        box.hidden = true;
        return;
      }
      box.hidden = false;
      const p = node('p', 'Баланс: Не удалось загрузить', 'notice');
      p.dataset.error = 'true';
      box.append(p);
      return;
    }
    const unit = lastWallet.unit || DEFAULT_UNIT;
    const avail = String(lastWallet.available);
    const res = lastWallet.reserved !== undefined && lastWallet.reserved !== null ? String(lastWallet.reserved) : 'Не удалось загрузить';
    box.hidden = false;
    const summary = node('p', `Баланс: ${avail} ${unit} · В резерве: ${res} ${unit}`, 'r124-home-wallet-line');
    box.append(summary);
    const debtStr = formatDebtText(lastWallet, unit);
    if (debtStr) {
      box.append(node('p', debtStr, 'muted r124-home-wallet-debt'));
    }
  }

  function formatDebtText(wallet, unit) {
    if (!wallet || typeof wallet !== 'object') return null;
    const hasPay = wallet.payment_debt !== undefined && wallet.payment_debt !== null;
    const hasRef = wallet.referral_debt !== undefined && wallet.referral_debt !== null;
    const hasDebt = wallet.debt !== undefined && wallet.debt !== null;
    if (!hasPay && !hasRef && !hasDebt) return null;
    if (hasPay || hasRef) {
      const parts = [];
      if (hasPay) parts.push(`Платёжный долг: ${String(wallet.payment_debt)} ${unit}`);
      if (hasRef) parts.push(`Реферальный долг: ${String(wallet.referral_debt)} ${unit}`);
      return parts.join(' · ');
    }
    return `Долг: ${String(wallet.debt)} ${unit}`;
  }

  function renderAccountCard() {
    const card = el('r124-account-card');
    if (!card) return;
    card.replaceChildren();
    if (!isAuthed()) return;

    const header = node('h2', 'Сводка кабинета');
    card.append(header);

    // Wallet section inside U20 (available / reserved / debt separately)
    const walletGrid = node('dl', undefined, 'wallet r124-wallet-grid');

    const availWrap = node('div');
    availWrap.append(node('dt', 'Доступно'));
    const availDd = node('dd');
    availDd.id = 'r124-account-available';
    if (walletFailed || !lastWallet || lastWallet.available === undefined || lastWallet.available === null) {
      availDd.textContent = 'Не удалось загрузить';
      availDd.dataset.error = 'true';
    } else {
      availDd.textContent = `${String(lastWallet.available)} ${lastWallet.unit || DEFAULT_UNIT}`;
    }
    availWrap.append(availDd);

    const resWrap = node('div');
    resWrap.append(node('dt', 'В резерве'));
    const resDd = node('dd');
    resDd.id = 'r124-account-reserved';
    if (walletFailed || !lastWallet || lastWallet.reserved === undefined || lastWallet.reserved === null) {
      resDd.textContent = 'Не удалось загрузить';
      resDd.dataset.error = 'true';
    } else {
      resDd.textContent = `${String(lastWallet.reserved)} ${lastWallet.unit || DEFAULT_UNIT}`;
    }
    resWrap.append(resDd);

    const debtWrap = node('div');
    debtWrap.append(node('dt', 'Долг'));
    const debtDd = node('dd');
    debtDd.id = 'r124-account-debt';
    if (walletFailed || !lastWallet) {
      debtDd.textContent = 'Не удалось загрузить';
      debtDd.dataset.error = 'true';
    } else {
      const unit = lastWallet.unit || DEFAULT_UNIT;
      const debtText = formatDebtText(lastWallet, unit);
      debtDd.textContent = debtText ? debtText.replace(/^Долг:\s*/, '') : `н/д (${unit})`;
    }
    debtWrap.append(debtDd);

    walletGrid.append(availWrap, resWrap, debtWrap);
    card.append(walletGrid);

    // Profile & Consent status inside U20
    const metaBox = node('div', undefined, 'r124-account-meta');
    if (profileFailed) {
      const errP = node('p', 'Профиль и согласие: Не удалось загрузить', 'notice');
      errP.dataset.error = 'true';
      metaBox.append(errP);
    } else if (!lastProfile) {
      metaBox.append(node('p', 'Профиль и согласие: ожидают загрузки', 'muted'));
    } else {
      const observedName = extractObservedName(lastProfile);
      const tgId = lastProfile.telegram_id !== undefined && lastProfile.telegram_id !== null
        ? String(lastProfile.telegram_id)
        : 'н/д';
      const consentOk = lastProfile.terms_accepted !== false && lastProfile.consent_current !== false;
      const ver = lastProfile.documents?.version ? ` (версия ${lastProfile.documents.version})` : '';
      metaBox.append(
        node('p', `Пользователь: ${observedName} · Telegram ID: ${tgId}`),
        node('p', `Согласие: ${consentOk ? 'актуально' : 'требуется подтверждение'}${ver}`, consentOk ? 'muted' : 'notice'),
      );
    }
    card.append(metaBox);

    const actions = node('div', undefined, 'actions');
    const refreshBtn = node('button', 'Обновить данные');
    refreshBtn.id = 'r124-account-refresh';
    refreshBtn.type = 'button';
    refreshBtn.onclick = () => { void loadAccount(); };
    actions.append(refreshBtn);
    card.append(actions);
  }

  function extractObservedName(profile) {
    if (!profile || typeof profile !== 'object') return 'Имя не указано';
    const raw = profile.display_name ?? profile.full_name ?? profile.name ?? profile.first_name ?? '';
    const trimmed = String(raw).trim();
    return trimmed || 'Имя не указано';
  }

  async function loadAccount() {
    if (!isAuthed()) return;
    const seq = ++accountSeq;
    const card = el('r124-account-card');
    if (card) {
      card.replaceChildren(node('h2', 'Сводка кабинета'), node('p', 'Загружаем данные кабинета…', 'notice'));
    }
    const [walletRes, profileRes] = await Promise.allSettled([
      apiFetchJson('/api/v1/wallet'),
      apiFetchJson('/api/v1/profile'),
    ]);
    if (seq !== accountSeq || !isAuthed()) return;

    if (walletRes.status === 'fulfilled') {
      const w = walletRes.value;
      if (w && w.available !== undefined && w.available !== null && w.reserved !== undefined && w.reserved !== null) {
        lastWallet = w;
        walletFailed = false;
        const av = el('available');
        const rs = el('reserved');
        if (av) av.textContent = w.available;
        if (rs) rs.textContent = w.reserved;
      } else {
        lastWallet = null;
        walletFailed = true;
      }
    } else {
      lastWallet = null;
      walletFailed = true;
    }

    if (profileRes.status === 'fulfilled' && profileRes.value) {
      lastProfile = profileRes.value;
      profileFailed = false;
    } else {
      lastProfile = null;
      profileFailed = true;
    }

    renderHomeWallet();
    renderAccountCard();
  }

  function updateWallet(wallet) {
    if (wallet && wallet.available !== undefined && wallet.available !== null && wallet.reserved !== undefined && wallet.reserved !== null) {
      lastWallet = wallet;
      walletFailed = false;
    } else {
      lastWallet = null;
      walletFailed = true;
    }
    renderHomeWallet();
    renderAccountCard();
  }

  function updateWalletError() {
    lastWallet = null;
    walletFailed = true;
    renderHomeWallet();
    renderAccountCard();
  }

  function updateThemeState(theme) {
    if (theme === 'dark' || theme === 'light') {
      currentTheme = theme;
      if (lastProfile) renderProfileMeta(lastProfile);
    }
  }

  /* U24: Wallet History & U25: Operation Detail */
  function ensureHistoryMounted() {
    const container = el('r124-history-section');
    if (!container) return null;
    if (el('r124-history-list')) return container;

    const filterForm = node('div', undefined, 'card r124-filter-bar');

    const modeWrap = node('div', undefined, 'form-field');
    const modeLabel = node('label', 'Режим');
    modeLabel.htmlFor = 'r124-history-mode';
    const modeSelect = node('select');
    modeSelect.id = 'r124-history-mode';
    for (const [val, text] of [['', 'Все режимы'], ['live', 'Основной (live)'], ['demo', 'Демо (demo)']]) {
      modeSelect.add(new Option(text, val));
    }
    modeWrap.append(modeLabel, modeSelect);

    const kindWrap = node('div', undefined, 'form-field');
    const kindLabel = node('label', 'Тип операции');
    kindLabel.htmlFor = 'r124-history-kind';
    const kindSelect = node('select');
    kindSelect.id = 'r124-history-kind';
    for (const [val, text] of [
      ['', 'Все операции'],
      ['paid', 'Пополнение (paid)'],
      ['manual_credit', 'Ручное промо-начисление (manual_credit)'],
      ['referral_reward', 'Реферальное вознаграждение (referral_reward)'],
      ['demo_grant', 'Демо-грант (demo_grant)'],
      ['task_reserve', 'Резерв задания (task_reserve)'],
      ['task_capture', 'Списание задания (task_capture)'],
      ['task_release', 'Возврат резерва (task_release)'],
    ]) {
      kindSelect.add(new Option(text, val));
    }
    kindWrap.append(kindLabel, kindSelect);

    const filterActions = node('div', undefined, 'actions');
    const refreshBtn = node('button', 'Обновить');
    refreshBtn.id = 'r124-history-refresh';
    refreshBtn.type = 'button';
    filterActions.append(refreshBtn);

    filterForm.append(modeWrap, kindWrap, filterActions);

    const statusP = node('p', '', 'notice');
    statusP.id = 'r124-history-status';
    statusP.setAttribute('role', 'status');
    statusP.setAttribute('aria-live', 'polite');

    const retryBtn = node('button', 'Повторить чтение');
    retryBtn.id = 'r124-history-retry';
    retryBtn.type = 'button';
    retryBtn.hidden = true;

    const list = node('ul', undefined, 'cards');
    list.id = 'r124-history-list';

    const paging = node('div', undefined, 'paging r124-paging');
    const prevBtn = node('button', 'Предыдущая');
    prevBtn.id = 'r124-history-prev';
    prevBtn.type = 'button';
    prevBtn.hidden = true;
    const nextBtn = node('button', 'Следующая');
    nextBtn.id = 'r124-history-next';
    nextBtn.type = 'button';
    nextBtn.hidden = true;
    paging.append(prevBtn, nextBtn);

    modeSelect.onchange = () => {
      historyState.mode = modeSelect.value;
      historyState.cursor = null;
      historyState.cursorStack = [];
      void fetchHistoryPage();
    };
    kindSelect.onchange = () => {
      historyState.kind = kindSelect.value;
      historyState.cursor = null;
      historyState.cursorStack = [];
      void fetchHistoryPage();
    };
    refreshBtn.onclick = () => { void fetchHistoryPage(); };
    retryBtn.onclick = () => { void fetchHistoryPage(); };
    prevBtn.onclick = () => {
      if (!historyState.cursorStack.length) return;
      historyState.cursor = historyState.cursorStack.pop();
      void fetchHistoryPage();
    };
    nextBtn.onclick = () => {
      if (!historyState.nextCursor) return;
      historyState.cursorStack.push(historyState.cursor);
      historyState.cursor = historyState.nextCursor;
      void fetchHistoryPage();
    };

    container.replaceChildren(filterForm, statusP, retryBtn, list, paging);
    return container;
  }

  function renderHistoryList() {
    ensureHistoryMounted();
    const modeSelect = el('r124-history-mode');
    const kindSelect = el('r124-history-kind');
    if (modeSelect) modeSelect.value = historyState.mode;
    if (kindSelect) kindSelect.value = historyState.kind;

    const list = el('r124-history-list');
    const statusP = el('r124-history-status');
    const retryBtn = el('r124-history-retry');
    const prevBtn = el('r124-history-prev');
    const nextBtn = el('r124-history-next');
    if (!list) return;

    list.replaceChildren();
    if (retryBtn) retryBtn.hidden = true;

    const items = historyState.items || [];
    if (!items.length) {
      if (statusP) {
        statusP.dataset.error = 'false';
        statusP.textContent = 'Операций пока нет.';
      }
    } else if (statusP) {
      statusP.dataset.error = 'false';
      statusP.textContent = '';
    }

    for (const item of items) {
      const li = node('li', undefined, 'r124-history-row');
      const ledgerId = item.ledger_id ?? item.id;
      const btn = node('button', undefined, 'r124-history-item');
      btn.type = 'button';
      if (ledgerId) btn.dataset.ledgerId = String(ledgerId);

      const topRow = node('span', undefined, 'r124-history-top');
      const kindBadge = node('strong', item.label || formatKindLabel(item.kind), 'r124-kind-badge');
      topRow.append(kindBadge);

      const unit = item.unit || DEFAULT_UNIT;
      let amountText = '';
      if (item.signed_amount !== undefined && item.signed_amount !== null) {
        amountText = `${formatSignedValue(item.signed_amount)} ${unit}`;
      } else {
        const parts = [];
        if (item.da !== undefined && item.da !== null && String(item.da) !== '0') {
          parts.push(`Δ доступно: ${formatSignedValue(item.da)} ${unit}`);
        }
        if (item.dr !== undefined && item.dr !== null && String(item.dr) !== '0') {
          parts.push(`Δ резерв: ${formatSignedValue(item.dr)} ${unit}`);
        }
        if (!parts.length && item.da !== undefined && item.da !== null) {
          parts.push(`${String(item.da)} ${unit}`);
        }
        amountText = parts.join(' · ');
      }
      if (amountText) {
        topRow.append(node('span', amountText, 'r124-history-amount'));
      }
      btn.append(topRow);

      const metaParts = [];
      if (item.kind) metaParts.push(`тип: ${item.kind}`);
      if (item.mode) metaParts.push(`режим: ${item.mode}`);
      if (item.source_ref) metaParts.push(`источник: ${item.source_ref}`);
      if (item.created_at) metaParts.push(formatTimestamp(item.created_at));
      if (metaParts.length) {
        btn.append(node('small', metaParts.join(' · '), 'muted'));
      }

      btn.onclick = () => {
        if (ledgerId) void openHistoryDetail(String(ledgerId));
      };
      li.append(btn);
      list.append(li);
    }

    if (prevBtn) prevBtn.hidden = historyState.cursorStack.length === 0;
    if (nextBtn) nextBtn.hidden = !historyState.nextCursor;
  }

  async function fetchHistoryPage() {
    ensureHistoryMounted();
    if (!isAuthed()) return;
    const seq = ++historySeq;
    const statusP = el('r124-history-status');
    const retryBtn = el('r124-history-retry');
    const list = el('r124-history-list');
    const prevBtn = el('r124-history-prev');
    const nextBtn = el('r124-history-next');

    if (statusP) {
      statusP.dataset.error = 'false';
      statusP.textContent = 'Загружаем историю операций…';
    }
    if (retryBtn) retryBtn.hidden = true;
    if (prevBtn) prevBtn.hidden = true;
    if (nextBtn) nextBtn.hidden = true;
    if (list) list.replaceChildren();

    try {
      const qs = new URLSearchParams({ limit: String(HISTORY_PAGE_SIZE) });
      if (historyState.mode) qs.set('mode', historyState.mode);
      if (historyState.kind) qs.set('kind', historyState.kind);
      if (historyState.cursor) qs.set('cursor', historyState.cursor);

      const data = await apiFetchJson('/api/v1/wallet/history?' + qs.toString());
      if (seq !== historySeq || !isAuthed()) return;

      const items = data.items ?? data.entries ?? data.history ?? [];
      historyState.items = Array.isArray(items) ? items : [];
      historyState.nextCursor = data.next_cursor ?? null;
      historyState.hasMore = Boolean(data.next_cursor || data.has_more);
      historyState.loaded = true;
      renderHistoryList();
    } catch (error) {
      if (seq !== historySeq || !isAuthed()) return;
      if (statusP) {
        statusP.dataset.error = 'true';
        statusP.textContent = `Не удалось загрузить историю операций (${safeErrorCode(error)}).`;
      }
      if (retryBtn) retryBtn.hidden = false;
    }
  }

  function loadHistory({ preserveState = false } = {}) {
    ensureHistoryMounted();
    if (!isAuthed()) return;
    if (preserveState && historyState.loaded) {
      renderHistoryList();
      return;
    }
    if (!preserveState) {
      historyState = createInitialHistoryState();
    }
    void fetchHistoryPage();
  }

  function renderHistoryDetailCard(detail) {
    const box = el('r124-history-detail');
    if (!box) return;
    box.replaceChildren();

    const card = node('article', undefined, 'card r124-detail-card');
    card.append(node('h2', 'Сведения об операции'));

    // Strictly render ONLY server-returned fields from the U25 allowlist; zero invented before/after/compensations.
    const fieldSpecs = [
      ['ledger_id', 'ID операции (ledger_id)'],
      ['label', 'Операция'],
      ['signed_amount', 'Сумма'],
      ['unit', 'Единица'],
      ['source_ref', 'Источник (source_ref)'],
      ['created_at', 'Дата и время'],
    ];

    const list = node('dl', undefined, 'r124-kv-list');
    let renderedCount = 0;
    for (const [key, title] of fieldSpecs) {
      if (!Object.hasOwn(detail, key)) continue;
      const val = detail[key];
      if (val === undefined || val === null || val === '') continue;
      const dt = node('dt', title);
      const dd = node('dd', key === 'created_at' ? formatTimestamp(val) : String(val));
      dd.dataset.field = key;
      list.append(dt, dd);
      renderedCount++;
    }

    if (!renderedCount) {
      card.append(node('p', 'Сервер не вернул отображаемых полей.', 'muted'));
    } else {
      card.append(list);
    }

    const actions = node('div', undefined, 'actions');
    const backBtn = node('button', 'Назад');
    backBtn.id = 'r124-history-detail-back';
    backBtn.type = 'button';
    backBtn.onclick = () => {
      returnFromHistoryDetail();
    };
    actions.append(backBtn);
    card.append(actions);
    box.append(card);
  }

  function returnFromHistoryDetail() {
    currentDetailId = null;
    cfg.selectPanel?.('history');
    renderHistoryList();
  }

  async function openHistoryDetail(ledgerId) {
    if (!isAuthed() || !ledgerId) return;
    currentDetailId = String(ledgerId);
    cfg.selectPanel?.('history-detail');

    const box = el('r124-history-detail');
    if (!box) return;
    box.replaceChildren(node('p', 'Загружаем детали операции…', 'notice'));

    const seq = ++detailSeq;
    try {
      const detail = await apiFetchJson('/api/v1/wallet/history/' + encodeURIComponent(currentDetailId));
      if (seq !== detailSeq || !isAuthed()) return;
      renderHistoryDetailCard(detail || {});
    } catch (error) {
      if (seq !== detailSeq || !isAuthed()) return;
      box.replaceChildren();
      const errCard = node('div', undefined, 'card');
      const errP = node('p', `Не удалось загрузить детали операции (${safeErrorCode(error)}).`, 'notice');
      errP.dataset.error = 'true';
      const actions = node('div', undefined, 'actions');
      const retryBtn = node('button', 'Повторить чтение');
      retryBtn.id = 'r124-history-detail-retry';
      retryBtn.type = 'button';
      retryBtn.onclick = () => { void openHistoryDetail(ledgerId); };
      const backBtn = node('button', 'Назад');
      backBtn.id = 'r124-history-detail-back';
      backBtn.type = 'button';
      backBtn.onclick = () => { returnFromHistoryDetail(); };
      actions.append(retryBtn, backBtn);
      errCard.append(errP, actions);
      box.append(errCard);
    }
  }

  /* U26: Profile Metadata & Theme Integration */
  function renderProfileMeta(profile) {
    lastProfile = profile || null;
    profileFailed = !profile;
    const box = el('r124-profile-meta');
    if (!box) return;
    box.replaceChildren();
    if (!isAuthed()) return;

    box.append(node('h2', 'Сведения профиля'));
    if (!profile) {
      const errP = node('p', 'Не удалось загрузить профиль.', 'notice');
      errP.dataset.error = 'true';
      box.append(errP);
      return;
    }

    const tgWrap = node('div', undefined, 'form-field');
    const tgLabel = node('label', 'Telegram ID (только чтение)');
    tgLabel.htmlFor = 'r124-profile-telegram-id';
    const tgInput = node('input');
    tgInput.id = 'r124-profile-telegram-id';
    tgInput.type = 'text';
    tgInput.readOnly = true;
    tgInput.value = profile.telegram_id !== undefined && profile.telegram_id !== null ? String(profile.telegram_id) : 'н/д';
    tgWrap.append(tgLabel, tgInput);

    const nameP = node('p', `Имя: ${extractObservedName(profile)}`);
    nameP.id = 'r124-profile-name';

    const consentOk = profile.terms_accepted !== false && profile.consent_current !== false;
    const ver = profile.documents?.version ? ` · Версия ${profile.documents.version}` : '';
    const consentP = node('p', `Согласие: ${consentOk ? 'Условия приняты' : 'Требуется подтверждение'}${ver}`, consentOk ? 'muted' : 'notice');
    consentP.id = 'r124-profile-consent';

    const themeBar = node('div', undefined, 'r124-profile-theme');
    const activeTheme = (typeof cfg.getTheme === 'function' ? cfg.getTheme() : document.documentElement.dataset.theme) || currentTheme;
    themeBar.append(node('p', `Текущая тема: ${activeTheme === 'light' ? 'Светлая' : 'Тёмная'}`, 'muted'));

    const actions = node('div', undefined, 'actions');
    const darkBtn = node('button', 'Тёмная тема');
    darkBtn.type = 'button';
    darkBtn.id = 'r124-profile-theme-dark';
    darkBtn.setAttribute('aria-pressed', activeTheme === 'dark' ? 'true' : 'false');
    darkBtn.onclick = () => { void switchTheme('dark'); };

    const lightBtn = node('button', 'Светлая тема');
    lightBtn.type = 'button';
    lightBtn.id = 'r124-profile-theme-light';
    lightBtn.setAttribute('aria-pressed', activeTheme === 'light' ? 'true' : 'false');
    lightBtn.onclick = () => { void switchTheme('light'); };

    const settingsBtn = node('button', 'Настройки темы');
    settingsBtn.type = 'button';
    settingsBtn.onclick = () => { cfg.navigate?.('settings'); };

    const termsBtn = node('button', 'Пользовательское соглашение');
    termsBtn.type = 'button';
    termsBtn.onclick = () => { void openLegal('terms', 'profile'); };

    const privacyBtn = node('button', 'Политика конфиденциальности');
    privacyBtn.type = 'button';
    privacyBtn.onclick = () => { void openLegal('privacy', 'profile'); };

    actions.append(darkBtn, lightBtn, settingsBtn, termsBtn, privacyBtn);
    box.append(tgWrap, nameP, consentP, themeBar, actions);
  }

  async function switchTheme(theme) {
    currentTheme = theme;
    if (typeof cfg.applyTheme === 'function') {
      await cfg.applyTheme(theme);
    }
    if (lastProfile) renderProfileMeta(lastProfile);
  }

  function renderProfileError() {
    lastProfile = null;
    profileFailed = true;
    const box = el('r124-profile-meta');
    if (!box) return;
    box.replaceChildren();
    box.append(node('h2', 'Сведения профиля'));
    const errP = node('p', 'Не удалось загрузить', 'notice');
    errP.dataset.error = 'true';
    box.append(errP);
  }

  /* U35: Unavailable Operation Card */
  function showUnavailable({ code = 'OPERATION_UNAVAILABLE', message = '', origin = 'home', onRetryRead = null } = {}) {
    const safeCode = String(code || 'OPERATION_UNAVAILABLE').replace(/[^A-Za-z0-9_.:-]/g, '') || 'OPERATION_UNAVAILABLE';
    unavailableState = { code: safeCode, message, origin: origin || 'home', onRetryRead };
    cfg.selectPanel?.('unavailable');

    const card = el('r124-unavailable-card');
    if (!card) return;
    card.replaceChildren();

    const explanation = UNAVAILABLE_MESSAGES[safeCode] || message || 'Операция сейчас недоступна.';
    card.append(
      node('h2', 'Операция недоступна'),
      node('p', explanation, 'notice'),
      node('p', `Код: ${safeCode}`, 'muted'),
      node('p', 'Повторное подтверждение или списание автоматически не выполняется.', 'muted'),
    );

    const actions = node('div', undefined, 'actions');
    if (typeof onRetryRead === 'function') {
      const retryBtn = node('button', 'Повторить чтение', 'primary');
      retryBtn.id = 'r124-unavailable-retry';
      retryBtn.type = 'button';
      retryBtn.onclick = () => { void onRetryRead(); };
      actions.append(retryBtn);
    }
    if (isAuthed()) {
      const homeBtn = node('button', 'На главную');
      homeBtn.id = 'r124-unavailable-home';
      homeBtn.type = 'button';
      homeBtn.onclick = () => {
        unavailableState = null;
        cfg.navigate?.('home');
      };
      actions.append(homeBtn);
    } else {
      const backBtn = node('button', 'Повторить вход');
      backBtn.id = 'r124-unavailable-home';
      backBtn.type = 'button';
      backBtn.onclick = () => { location.reload(); };
      actions.append(backBtn);
    }
    card.append(actions);
  }

  /* U36: Information Hub, U37: Legal Documents, U38: Help / Test Rules */
  function renderInformation() {
    const sec = el('information');
    if (!sec) return;
    let heading = sec.querySelector('h1');
    if (!heading) {
      heading = node('h1', 'Информация');
      heading.tabIndex = -1;
    }

    const grid = node('div', undefined, 'section-grid r124-info-grid');

    const termsCard = node('div', undefined, 'card');
    termsCard.append(
      node('h2', 'Пользовательское соглашение'),
      node('p', 'Актуальная опубликованная версия пользовательского соглашения.', 'muted'),
    );
    const termsBtn = node('button', 'Открыть соглашение');
    termsBtn.id = 'r124-info-terms-btn';
    termsBtn.type = 'button';
    termsBtn.onclick = () => { void openLegal('terms', 'information'); };
    termsCard.append(termsBtn);

    const privacyCard = node('div', undefined, 'card');
    privacyCard.append(
      node('h2', 'Политика конфиденциальности'),
      node('p', 'Порядок обработки и защиты персональных данных.', 'muted'),
    );
    const privacyBtn = node('button', 'Открыть политику');
    privacyBtn.id = 'r124-info-privacy-btn';
    privacyBtn.type = 'button';
    privacyBtn.onclick = () => { void openLegal('privacy', 'information'); };
    privacyCard.append(privacyBtn);

    const helpCard = node('div', undefined, 'card');
    helpCard.append(
      node('h2', 'Помощь / правила теста'),
      node('p', 'Границы тестового режима FUNCTIONAL_TEST, правила операций и переход в поддержку.', 'muted'),
    );
    const helpBtn = node('button', 'Открыть помощь');
    helpBtn.id = 'r124-info-help-btn';
    helpBtn.type = 'button';
    helpBtn.onclick = () => { void loadHelp(); };
    helpCard.append(helpBtn);

    grid.append(termsCard, privacyCard, helpCard);
    if (heading.parentNode !== sec) sec.prepend(heading);
    Array.from(sec.childNodes).forEach(ch => { if (ch !== heading) ch.remove(); });
    sec.append(grid);
  }

  async function openLegal(kind, sourcePanel = 'information') {
    const safeKind = kind === 'privacy' ? 'privacy' : 'terms';
    currentLegalKind = safeKind;
    legalSource = sourcePanel || 'information';
    cfg.selectPanel?.('legal-doc');

    const titleEl = el('legal-doc-title');
    if (titleEl) titleEl.textContent = LEGAL_TITLES[safeKind];

    const box = el('r124-legal-doc');
    if (!box) return;
    box.replaceChildren(node('p', 'Загружаем документ…', 'notice'));

    const seq = ++legalSeq;
    try {
      const doc = await apiFetchJson('/api/v1/legal/' + encodeURIComponent(safeKind), { allowPublic: true });
      if (seq !== legalSeq) return;
      renderLegalDocumentCard(safeKind, doc || {});
    } catch (error) {
      if (seq !== legalSeq) return;
      box.replaceChildren();
      const card = node('div', undefined, 'card');
      const errP = node('p', `Не удалось загрузить документ (${safeErrorCode(error)}).`, 'notice');
      errP.dataset.error = 'true';
      const actions = node('div', undefined, 'actions');
      const retryBtn = node('button', 'Повторить чтение');
      retryBtn.id = 'r124-legal-retry';
      retryBtn.type = 'button';
      retryBtn.onclick = () => { void openLegal(safeKind, legalSource); };
      const backBtn = node('button', 'Назад');
      backBtn.id = 'r124-legal-back';
      backBtn.type = 'button';
      backBtn.onclick = () => { returnFromLegal(); };
      actions.append(retryBtn, backBtn);
      card.append(errP, actions);
      box.append(card);
    }
  }

  function renderLegalDocumentCard(kind, doc) {
    const box = el('r124-legal-doc');
    if (!box) return;
    box.replaceChildren();

    const card = node('article', undefined, 'card r124-legal-card');
    card.append(node('h2', doc.title || LEGAL_TITLES[kind]));

    const metaParts = [`Вид: ${kind}`];
    if (doc.version_id || doc.version) metaParts.push(`Версия: ${doc.version_id ?? doc.version}`);
    if (doc.effective_at || doc.published_at || doc.effective_date) {
      metaParts.push(`Дата: ${formatTimestamp(doc.effective_at ?? doc.published_at ?? doc.effective_date)}`);
    }
    card.append(node('p', metaParts.join(' · '), 'muted'));

    if (doc.hash || doc.sha256) {
      card.append(node('p', `SHA-256: ${doc.hash ?? doc.sha256}`, 'muted r124-hash-line'));
    }

    const bodyContainer = node('div', undefined, 'legal-copy r124-legal-body');
    if (typeof window.renderLegal === 'function') {
      window.renderLegal(bodyContainer, doc);
    } else {
      const pre = node('pre', doc.markdown ?? doc.text ?? '');
      bodyContainer.append(pre);
    }
    card.append(bodyContainer);

    const actions = node('div', undefined, 'actions');
    const backBtn = node('button', 'Назад');
    backBtn.id = 'r124-legal-back';
    backBtn.type = 'button';
    backBtn.onclick = () => { returnFromLegal(); };
    actions.append(backBtn);
    card.append(actions);

    box.append(card);
  }

  function returnFromLegal() {
    const target = legalSource || 'information';
    if (target === 'consent') {
      cfg.selectPanel?.('consent');
      const nav = document.querySelector('nav');
      if (nav) nav.hidden = true;
      return;
    }
    cfg.navigate?.(target);
  }

  async function loadHelp() {
    cfg.selectPanel?.('help');
    const box = el('r124-help-section');
    if (!box) return;
    box.replaceChildren(node('p', 'Загружаем справку и правила теста…', 'notice'));

    const seq = ++helpSeq;
    try {
      const data = await apiFetchJson('/api/v1/help', { allowPublic: !isAuthed() });
      if (seq !== helpSeq) return;
      renderHelpCard(data || {});
    } catch (error) {
      if (seq !== helpSeq) return;
      box.replaceChildren();
      const card = node('div', undefined, 'card');
      const errP = node('p', `Не удалось загрузить справку (${safeErrorCode(error)}).`, 'notice');
      errP.dataset.error = 'true';
      const actions = node('div', undefined, 'actions');
      const retryBtn = node('button', 'Повторить чтение');
      retryBtn.id = 'r124-help-retry';
      retryBtn.type = 'button';
      retryBtn.onclick = () => { void loadHelp(); };
      if (isAuthed()) {
        const supportBtn = node('button', 'Поддержка', 'primary');
        supportBtn.id = 'r124-help-support-btn';
        supportBtn.type = 'button';
        supportBtn.onclick = () => { cfg.navigate?.('support'); };
        actions.append(supportBtn);
      }
      const backBtn = node('button', 'Назад');
      backBtn.id = 'r124-help-back';
      backBtn.type = 'button';
      backBtn.onclick = () => { cfg.navigate?.('information'); };
      actions.append(retryBtn, backBtn);
      card.append(errP, actions);
      box.append(card);
    }
  }

  function renderHelpCard(data) {
    const box = el('r124-help-section');
    if (!box) return;
    box.replaceChildren();

    const card = node('article', undefined, 'card r124-help-card');
    card.append(node('h2', data.title || 'Помощь и правила тестового режима'));

    const stage = data.stage || data.level || data.environment || 'FUNCTIONAL_TEST';
    const stageBadge = node('p', `Режим проверки: ${stage}`, 'notice');
    stageBadge.id = 'r124-help-stage';
    card.append(stageBadge);

    if (data.version || data.updated_at) {
      const meta = [data.version ? `Версия: ${data.version}` : null, data.updated_at ? `Обновлено: ${formatTimestamp(data.updated_at)}` : null]
        .filter(Boolean).join(' · ');
      if (meta) card.append(node('p', meta, 'muted'));
    }

    const intro = data.summary || data.description || data.text || data.body || data.markdown;
    if (intro) {
      card.append(node('p', String(intro)));
    }

    const boundaries = Array.isArray(data.boundaries) ? data.boundaries : (Array.isArray(data.rules) ? data.rules : null);
    if (boundaries && boundaries.length) {
      card.append(node('h3', 'Границы тестового уровня'));
      const ul = node('ul', undefined, 'r124-help-list');
      for (const item of boundaries) {
        if (typeof item === 'string') {
          ul.append(node('li', item));
        } else if (item && typeof item === 'object') {
          const text = [item.title, item.description || item.text].filter(Boolean).join(': ');
          if (text) ul.append(node('li', text));
        }
      }
      card.append(ul);
    }

    if (Array.isArray(data.sections)) {
      for (const secItem of data.sections) {
        if (!secItem || typeof secItem !== 'object') continue;
        const sub = node('div', undefined, 'r114-subpanel');
        if (secItem.title) sub.append(node('h3', secItem.title));
        if (secItem.body || secItem.text) sub.append(node('p', secItem.body ?? secItem.text));
        if (Array.isArray(secItem.items)) {
          const ul = node('ul', undefined, 'r124-help-list');
          for (const line of secItem.items) ul.append(node('li', String(line)));
          sub.append(ul);
        }
        card.append(sub);
      }
    }

    const actions = node('div', undefined, 'actions');
    const supportBtn = node('button', 'Поддержка', 'primary');
    supportBtn.id = 'r124-help-support-btn';
    supportBtn.type = 'button';
    supportBtn.disabled = !isAuthed();
    supportBtn.onclick = () => { cfg.navigate?.('support'); };

    const backBtn = node('button', 'Назад');
    backBtn.id = 'r124-help-back';
    backBtn.type = 'button';
    backBtn.onclick = () => { cfg.navigate?.('information'); };

    actions.append(supportBtn, backBtn);
    card.append(actions);
    box.append(card);
  }

  function handleBack(activePanel) {
    if (activePanel === 'history-detail') {
      returnFromHistoryDetail();
      return true;
    }
    if (activePanel === 'legal-doc') {
      if (legalSource === 'consent') {
        returnFromLegal();
        return true;
      }
      return legalSource || 'information';
    }
    if (activePanel === 'unavailable') {
      const origin = unavailableState?.origin;
      unavailableState = null;
      return origin || 'home';
    }
    return null;
  }

  function init(hostConfig = {}) {
    cfg = { ...cfg, ...hostConfig };
    renderInformation();
  }

  function reset() {
    accessSeq++;
    accountSeq++;
    historySeq++;
    detailSeq++;
    legalSeq++;
    helpSeq++;
    lastWallet = null;
    walletFailed = false;
    lastProfile = null;
    profileFailed = false;
    historyState = createInitialHistoryState();
    currentDetailId = null;
    unavailableState = null;

    for (const id of [
      'r124-home-wallet',
      'r124-account-card',
      'r124-history-section',
      'r124-history-detail',
      'r124-profile-meta',
      'r124-unavailable-card',
      'r124-legal-doc',
      'r124-help-section',
    ]) {
      const target = el(id);
      if (target) target.replaceChildren();
    }
    const homeWallet = el('r124-home-wallet');
    if (homeWallet) homeWallet.hidden = true;
  }

  window.R124UserSections = {
    init,
    reset,
    updateWallet,
    updateWalletError,
    updateThemeState,
    loadAccount,
    loadHistory,
    openHistoryDetail,
    renderProfileMeta,
    renderProfileError,
    showUnavailable,
    renderInformation,
    openLegal,
    loadHelp,
    handleBack,
  };
})();
